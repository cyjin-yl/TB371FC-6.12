#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Finite decoding of the opt-in PID1 ICC trace window transport.

Only caller-supplied bytes are inspected. There are no file, process, network,
tracefs, device, firmware or configuration-changing operations in this module.
A sysfs QoS window is not an ICC completion barrier. Timestamps are rounded
microseconds from one trace clock, never timestamps in the QEMU trace clock.
"""
from __future__ import annotations

import hashlib
import json
import re

SCHEMA = "tb371fc-l3-icc-trace-window-result-v1"
WIRE_MARKER = b"TB371FC_L3_ICC_TRACE_WINDOW_V1 "
POINT_MARKER = "TB371FC_L3_ICC_WINDOW_V1 "
SERIAL_LIMIT = 64 * 1024 * 1024
SERIAL_LINES = 1024 * 1024
WIRE_LIMIT = 128 * 1024
WIRE_RECORDS = 224
TRACE_LIMIT = 16 * 1024
TRACE_LINES = 512
TRACE_LINE_BYTES = 1024
RAW_LIMIT = 44 * 1024
CHUNK_BYTES = 384
REPORT_LIMIT = 128 * 1024
TARGET_PATH = "epss_l3_master-epss_l3_slave"
TARGET_NODES = ("epss_l3_master", "epss_l3_slave")
CPU_DEVICES = ("cpu0", "cpu4", "cpu7")
CPU_KHZ = ((403200, 518400, 614400, 691200),
           (710400, 825600, 940800, 1056000),
           (844800, 960000, 1075200, 1190400))
ROLES = (
    "format_bw_before", "format_end_before", "control_before",
    *(f"stats_initial_cpu{i}" for i in range(8)),
    *(f"stats_stop_cpu{i}" for i in range(8)),
    "trace", "format_bw_after", "format_end_after", "control_after",
    *(f"stats_final_cpu{i}" for i in range(8)),
)
ROLE_LIMITS = {name: (TRACE_LIMIT if name == "trace" else 4096 if name.startswith("control_")
                     else 512 if name.startswith("stats_") else 2048) for name in ROLES}
CONTROL_PATHS = (
    "current_tracer", "trace_clock", "buffer_size_kb", "tracing_cpumask", "tracing_on",
    "options/context-info", "options/raw", "options/hex", "options/bin", "options/verbose",
    "options/latency-format", "options/irq-info", "options/annotate", "options/userstacktrace",
    "options/stacktrace", "options/overwrite", "options/markers", "options/record-tgid",
    "trace_options", "set_event_pid", "set_event_notrace_pid", "set_event",
    "events/interconnect/icc_set_bw/filter", "events/interconnect/icc_set_bw_end/filter",
    "events/interconnect/icc_set_bw/enable", "events/interconnect/icc_set_bw_end/enable",
    "options/pause-on-trace", "buffer_subbuf_size_kb",
)
WINDOWS = tuple(
    [{"kind": "prepare", "seq": d, "domain": d, "index": 0, "khz": CPU_KHZ[d][0]}
     for d in range(3)] +
    [{"kind": "transition", "seq": s, "domain": s // 2, "index": 0 if s % 2 else 3,
      "khz": CPU_KHZ[s // 2][0 if s % 2 else 3]} for s in range(6)]
)
FALSE_SCOPE = (
    "qualified", "runtime_qualified", "physical_qualified", "icc_causality_proven",
    "icc_global_synced_observed", "provider_sync_callback_proven",
    "qemu_mmio_time_associated", "strict_l3_qualified", "firmware_loading_qualified",
    "native_probe_qualified", "path_pointer_identity_observed", "atomic_snapshot",
)
LOSS_FIELDS = ("overrun", "commit overrun", "dropped events")
COUNT_FIELDS = ("entries", "bytes", "read events", *LOSS_FIELDS)
STATS_FIELDS = ("entries", "overrun", "commit overrun", "bytes",
                "oldest event ts", "now ts", "dropped events", "read events")
PRINTK_PREFIX = rb"(?:<[0-7]>)?(?:\[[ ]{0,12}[0-9]{1,10}\.[0-9]{1,9}\] )?"
WIRE = re.compile(PRINTK_PREFIX + re.escape(WIRE_MARKER) + rb"(.+)")
UNSIGNED = re.compile(r"(?:0|[1-9][0-9]{0,19})")
SIGNED = re.compile(r"-?(?:0|[1-9][0-9]{0,18})")
TIME = re.compile(r"([0-9]{1,12})\.([0-9]{6})")
CONTEXT = re.compile(r"(.{16})-([0-9]{1,10}) +(?:\(( *[0-9]{1,10}|-------)\) )?"
                     r"\[([0-9]{3})\] +([0-9]{1,12}\.[0-9]{6}): (.+)")
TOKEN = r"([^ =\t]{1,192})"
BW = re.compile(r"path=" + TOKEN + r" dev=" + TOKEN + r" node=" + TOKEN +
                r" avg_bw=([0-9]{1,10}) peak_bw=([0-9]{1,10})"
                r" agg_avg=([0-9]{1,10}) agg_peak=([0-9]{1,10})")
END = re.compile(r"path=" + TOKEN + r" dev=" + TOKEN + r" ret=(-?[0-9]{1,10})")
POINT = re.compile(r".{1,192}: " + re.escape(POINT_MARKER) +
                   r"kind=(prepare|transition) edge=(begin|end)"
                   r" seq=([0-9]) domain=([0-9]) index=([0-9])"
                   r" khz=([0-9]{1,10}) tid=([0-9]{1,10})")


def _need(condition, code):
    if not condition:
        raise ValueError("l3-icc-trace-window:" + code)


def identity(raw):
    _need(type(raw) is bytes, "identity-bytes")
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def report_bytes(report):
    raw = (json.dumps({"l3_icc_trace_window_result": report}, ensure_ascii=True,
                      sort_keys=True, indent=2, allow_nan=False) + "\n").encode("ascii")
    _need(len(raw) <= REPORT_LIMIT, "pretty-report-budget")
    return raw


def _unsigned(text, maximum=(1 << 64) - 1):
    _need(type(text) is str and UNSIGNED.fullmatch(text) is not None, "unsigned-token")
    value = int(text)
    _need(value <= maximum, "unsigned-range")
    return value


def _signed(text, minimum=-(1 << 63), maximum=(1 << 63) - 1):
    _need(type(text) is str and SIGNED.fullmatch(text) is not None and text != "-0", "signed-token")
    value = int(text)
    _need(minimum <= value <= maximum, "signed-range")
    return value


def _time(text):
    match = TIME.fullmatch(text)
    _need(match is not None, "microsecond-text")
    value = int(match[1]) * 1000000 + int(match[2])
    _need(value <= (1 << 64) - 1, "microsecond-range")
    return value


def _fields(text):
    words = text.split(" ")
    _need(all(word and word.count("=") == 1 for word in words), "record-words")
    pairs = [word.split("=", 1) for word in words]
    _need(len({key for key, _ in pairs}) == len(pairs), "duplicate-field")
    return dict(pairs)


def _keys(row, names):
    _need(set(row) == set(names.split()), "record-field-set")


def _serial_rows(serial):
    _need(type(serial) is bytes and len(serial) <= SERIAL_LIMIT, "serial-budget")
    rows, wire, at, line = [], bytearray(), 0, 0
    while at < len(serial):
        end = serial.find(b"\n", at)
        final = end < 0
        end = len(serial) if final else end
        body = serial[at:end]
        at = end + (not final)
        line += 1
        _need(line <= SERIAL_LINES, "serial-line-budget")
        if WIRE_MARKER not in body:
            if final:
                break
            continue
        _need(not final, "wire-missing-newline")
        if body.endswith(b"\r"):
            body = body[:-1]
        _need(len(body) <= 1024, "wire-line-budget")
        match = WIRE.fullmatch(body)
        _need(match is not None, "wire-prefix")
        raw = WIRE_MARKER + match[1] + b"\n"
        _need(len(raw) <= 960 and len(rows) < WIRE_RECORDS and
              len(wire) + len(raw) <= WIRE_LIMIT, "wire-budget")
        _need(all(32 <= value < 127 for value in match[1]), "wire-ascii")
        wire.extend(raw)
        rows.append((line, _fields(match[1].decode("ascii"))))
    _need(bool(rows), "wire-unavailable")
    return rows, bytes(wire)


def _transport(serial):
    rows, wire = _serial_rows(serial)
    cursor = 0

    def take(kind):
        nonlocal cursor
        _need(cursor < len(rows), "wire-incomplete")
        line, row = rows[cursor]
        cursor += 1
        _need(row.get("record") == kind, "wire-order")
        return line, row

    _, first = take("begin")
    _keys(first, "record version blobs windows expected_markers manifest_sha256")
    _need(first["version"] == "1" and first["blobs"] == "31" and
          first["windows"] == "9" and first["expected_markers"] == "18" and
          re.fullmatch(r"[0-9a-f]{64}", first["manifest_sha256"]) is not None, "wire-declaration")
    _, status = take("status")
    _keys(status, "record setup_done marker_writes stop_done trace_same cleanup_done second_read_rc stage rc control_id")
    for name in ("setup_done", "stop_done", "trace_same", "cleanup_done"):
        status[name] = _unsigned(status[name], 1)
    status["marker_writes"] = _unsigned(status["marker_writes"], 18)
    status["second_read_rc"] = _signed(status["second_read_rc"], -4095, TRACE_LIMIT)
    status["rc"] = _signed(status["rc"])
    status["control_id"] = _signed(status["control_id"], -1, len(CONTROL_PATHS) - 1)
    _need(re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", status["stage"]) is not None, "status-stage")
    blobs, descriptions, total = {}, {}, 0
    for number, role in enumerate(ROLES):
        line, row = take("blob")
        _keys(row, "record id role rc bytes chunks")
        _need(_unsigned(row["id"], 30) == number and row["role"] == role, "blob-order")
        rc = _signed(row["rc"], -4095, ROLE_LIMITS[role])
        size = _unsigned(row["bytes"], ROLE_LIMITS[role])
        count = _unsigned(row["chunks"], (ROLE_LIMITS[role] + CHUNK_BYTES - 1) // CHUNK_BYTES)
        _need(size == max(rc, 0) and count == (size + CHUNK_BYTES - 1) // CHUNK_BYTES, "blob-declaration")
        data = bytearray()
        for seq in range(count):
            _, chunk = take("chunk")
            _keys(chunk, "record id seq offset bytes data")
            wanted = min(CHUNK_BYTES, size - len(data))
            _need(_unsigned(chunk["id"], 30) == number and
                  _unsigned(chunk["seq"], count) == seq and
                  _unsigned(chunk["offset"], size) == len(data) and
                  _unsigned(chunk["bytes"], CHUNK_BYTES) == wanted and
                  re.fullmatch(r"[0-9a-f]{%d}" % (2 * wanted), chunk["data"]) is not None,
                  "chunk-contract")
            data.extend(bytes.fromhex(chunk["data"]))
        total += size
        _need(total <= RAW_LIMIT and len(data) == size, "payload-budget")
        blobs[role] = bytes(data)
        descriptions[role] = {"rc": rc, "identity": identity(bytes(data)), "serial_line": line}
    before_end = cursor
    _, end = take("end")
    _keys(end, "record blobs payload_bytes records_before_end")
    _need(end["blobs"] == "31" and _unsigned(end["payload_bytes"], RAW_LIMIT) == total and
          _unsigned(end["records_before_end"], WIRE_RECORDS) == before_end and cursor == len(rows),
          "wire-end")
    return blobs, descriptions, status, first["manifest_sha256"], wire


def _ascii_lines(raw, maximum):
    _need(type(raw) is bytes and 0 < len(raw) <= maximum and raw.endswith(b"\n"), "text-boundary")
    _need(all(value in (9, 10) or 32 <= value < 127 for value in raw), "text-ascii")
    return raw.decode("ascii").splitlines()


def _format(raw, name):
    lines = _ascii_lines(raw, 2048)
    _need(len(lines) <= 32 and len(lines) >= 5 and lines[0] == "name: " + name and
          re.fullmatch(r"ID: [0-9]{1,10}", lines[1]) is not None and lines[2] == "format:",
          "event-format-header")
    fields, print_fmt = [], None
    pattern = re.compile(r"\s*field:(.+) ([A-Za-z0-9_]+);\s*offset:([0-9]+);"
                         r"\s*size:([0-9]+);\s*signed:([01]);")
    for line in lines[3:]:
        if not line:
            continue
        if line.startswith("print fmt: "):
            _need(print_fmt is None, "duplicate-print-format")
            print_fmt = line[len("print fmt: "):]
        else:
            match = pattern.fullmatch(line)
            _need(match is not None and print_fmt is None, "event-format-field")
            fields.append((match[1], match[2], int(match[3]), int(match[4]), int(match[5])))
    expected = [("unsigned short", "common_type", 0, 2, 0),
                ("unsigned char", "common_flags", 2, 1, 0),
                ("unsigned char", "common_preempt_count", 3, 1, 0),
                ("int", "common_pid", 4, 4, 1)]
    strings = ("path_name", "dev", "node_name") if name == "icc_set_bw" else ("path_name", "dev")
    _need(len(fields) == (11 if name == "icc_set_bw" else 7), "event-format-field-count")
    _need(fields[:4] == expected, "event-format-common-fields")
    for offset, field in enumerate(strings):
        actual = fields[4 + offset]
        _need(actual[:4] == ("__data_loc char[]", field, 8 + 4 * offset, 4) and
              actual[4] in (0, 1), "event-format-string-field")
    if name == "icc_set_bw":
        expected_tail = [("u32", field, 20 + 4 * i, 4, 0) for i, field in enumerate(
            ("avg_bw", "peak_bw", "node_avg_bw", "node_peak_bw"))]
        wanted = ('"path=%s dev=%s node=%s avg_bw=%u peak_bw=%u agg_avg=%u agg_peak=%u", '
                  '__get_str(path_name), __get_str(dev), __get_str(node_name), '
                  'REC->avg_bw, REC->peak_bw, REC->node_avg_bw, REC->node_peak_bw')
    else:
        expected_tail = [("int", "ret", 16, 4, 1)]
        wanted = '"path=%s dev=%s ret=%d", __get_str(path_name), __get_str(dev), REC->ret'
    _need(fields[4 + len(strings):] == expected_tail and print_fmt is not None and
          re.sub(r"\s+", "", print_fmt) == re.sub(r"\s+", "", wanted), "event-print-format")
    return {"name": name, "id": int(lines[1][4:]), "identity": identity(raw)}


def _controls(raw, after):
    lines = _ascii_lines(raw, 4096)
    _need(len(lines) == len(CONTROL_PATHS), "control-count")
    result = []
    for number, line in enumerate(lines):
        row = _fields(line)
        _keys(row, "id rc data")
        _need(_unsigned(row["id"], len(CONTROL_PATHS) - 1) == number, "control-order")
        rc = _signed(row["rc"], -4095, 2048)
        if rc > 0:
            _need(re.fullmatch(r"[0-9a-f]{%d}" % (2 * rc), row["data"]) is not None, "control-hex")
            value = bytes.fromhex(row["data"]).decode("ascii", errors="strict")
        else:
            _need(row["data"] == "-", "control-empty")
            value = ""
        _need(rc >= 0, "control-unavailable")
        _need(len(value) == rc, "control-length")
        path = CONTROL_PATHS[number]
        if number == 0:
            valid = value == "nop\n"
        elif number == 1:
            valid = value.count("[") == value.count("]") == 1 and "[global]" in value.split()
        elif number == 2:
            # With the separately checked 4 KiB subbuffer and 16-byte ARM64
            # header, the 16 KiB request has five pages / 20400 usable bytes.
            valid = value == "19\n"
        elif number == 3:
            valid = re.fullmatch(r"[0-9a-fA-F,]+\n", value) is not None and int(value.replace(",", ""), 16) == 255
        elif number == 17:
            valid = value in ("0\n", "1\n")
        elif number == 18:
            valid = "noprintk-msg-only" in value.split()
        elif number in (19, 20):
            valid = value == ""
        elif number == 21:
            valid = (value == "" if after else len(value.splitlines()) == 2 and
                     set(value.splitlines()) == {"interconnect:icc_set_bw", "interconnect:icc_set_bw_end"})
        elif number in (22, 23):
            valid = value == "none\n"
        elif number in (24, 25):
            valid = value == ("0\n" if after else "1\n")
        elif number == 27:
            valid = value == "4\n"
        else:
            valid = value == ("1\n" if number in (5, 16) else "0\n")
        _need(valid, "control-value-" + str(number))
        result.append({"path": path, "rc": rc, "value": value})
    return result


def _stats(raw):
    lines = _ascii_lines(raw, 512)
    _need(len(lines) == len(STATS_FIELDS), "stats-field-count")
    result = {}
    for line, field in zip(lines, STATS_FIELDS):
        _need(line.startswith(field + ": "), "stats-field-order")
        value = line[len(field) + 2:].strip()
        result[field] = _time(value) if field.endswith(" ts") else _unsigned(value)
    return result


def _trace(raw, tgid):
    lines = _ascii_lines(raw, TRACE_LIMIT)
    _need(len(lines) <= TRACE_LINES and all(len(line) <= TRACE_LINE_BYTES for line in lines),
          "trace-line-budget")
    _need(len(lines) >= 6 and lines[0:2] == ["# tracer: nop", "#"] and lines[3] == "#",
          "trace-header")
    info = re.fullmatch(r"# entries-in-buffer/entries-written: ([0-9]+)/([0-9]+)   #P:8", lines[2])
    _need(info is not None, "trace-count-header")
    _need(lines[4] == "#           TASK-PID    " + ("   TGID   " if tgid else "") +
          " CPU#     TIMESTAMP  FUNCTION" and
          lines[5] == "#              | |      " + ("     |    " if tgid else "") +
          "   |         |         |", "trace-context-header")
    events, markers, per_cpu = [], [], [0] * 8
    previous = None
    for number, line in enumerate(lines[6:], 7):
        match = CONTEXT.fullmatch(line)
        _need(match is not None, "trace-context")
        tid, cpu = int(match[2]), int(match[4])
        _need(tid <= (1 << 31) - 1 and cpu < 8 and (match[3] is not None) == tgid,
              "trace-task-context")
        stamp = _time(match[5])
        _need(previous is None or stamp >= previous, "trace-time-order")
        previous = stamp
        common = {"trace_line": number, "cpu": cpu, "tid": tid, "timestamp_us": stamp}
        if match[3] is not None:
            common["tgid"] = None if match[3] == "-------" else int(match[3])
        payload = match[6]
        if payload.startswith("icc_set_bw_end: "):
            body = END.fullmatch(payload[len("icc_set_bw_end: "):])
            _need(body is not None, "end-event-format")
            row = {**common, "event": "icc_set_bw_end", "path": body[1], "dev": body[2],
                   "ret": _signed(body[3], -(1 << 31), (1 << 31) - 1)}
            events.append(row)
        elif payload.startswith("icc_set_bw: "):
            body = BW.fullmatch(payload[len("icc_set_bw: "):])
            _need(body is not None, "bw-event-format")
            row = {**common, "event": "icc_set_bw", "path": body[1], "dev": body[2], "node": body[3]}
            for key, value in zip(("avg_bw", "peak_bw", "agg_avg", "agg_peak"), body.groups()[3:]):
                row[key] = _unsigned(value, (1 << 32) - 1)
            events.append(row)
        else:
            body = POINT.fullmatch(payload)
            _need(body is not None, "unexpected-trace-event")
            marker = {**common, "kind": body[1], "edge": body[2], "seq": int(body[3]),
                      "domain": int(body[4]), "index": int(body[5]), "khz": int(body[6]),
                      "declared_tid": int(body[7])}
            _need(marker["tid"] == marker["declared_tid"] == 1, "marker-task")
            markers.append(marker)
        per_cpu[cpu] += 1
    _need(int(info[1]) == int(info[2]) == sum(per_cpu), "trace-entry-accounting")
    return {"events": events, "markers": markers, "per_cpu_entries": per_cpu,
            "line_count": len(lines), "event_count": len(events)}


def _windows(markers):
    _need(len(markers) == 18, "marker-count")
    result = []
    for number, expected in enumerate(WINDOWS):
        begin, end = markers[2 * number:2 * number + 2]
        for row, edge in ((begin, "begin"), (end, "end")):
            _need({key: row[key] for key in expected} == expected and row["edge"] == edge,
                  "marker-window-order")
        _need(begin["trace_line"] < end["trace_line"] and
              begin["timestamp_us"] <= end["timestamp_us"], "marker-window-boundary")
        if result:
            _need(result[-1]["end"]["trace_line"] < begin["trace_line"], "overlapping-marker-windows")
        result.append({**expected, "begin": begin, "end": end, "contained_group_ids": [],
                       "crossing_group_ids": [], "request_association_proven": False})
    return result


def _groups(events, windows):
    groups, pending, other_events, other_ends, other_l3_nodes = [], {}, 0, [], 0
    for row in events:
        if row["path"] != TARGET_PATH:
            other_events += 1
            if row["event"] == "icc_set_bw_end":
                other_ends.append({key: row[key] for key in
                                   ("trace_line", "cpu", "tid", "timestamp_us", "path", "dev", "ret")})
            elif row["node"] in TARGET_NODES:
                other_l3_nodes += 1
            continue
        key = (row["tid"], row["path"], row["dev"])
        if row["event"] == "icc_set_bw" and row["node"] == TARGET_NODES[0]:
            ambiguous = key in pending
            if ambiguous:
                groups[pending[key]]["pairing"] = "same-key-before-end"
            group = {"id": len(groups), "tid": row["tid"], "path": row["path"], "dev": row["dev"],
                     "nodes": [row], "end": None,
                     "pairing": "same-key-before-end" if ambiguous else "pending-at-stop"}
            groups.append(group)
            pending[key] = group["id"]
        elif row["event"] == "icc_set_bw":
            if key not in pending:
                group = {"id": len(groups), "tid": row["tid"], "path": row["path"], "dev": row["dev"],
                         "nodes": [row], "end": None, "pairing": "node-without-master"}
                groups.append(group)
                pending[key] = group["id"]
            else:
                group = groups[pending[key]]
                first = group["nodes"][0]
                if (len(group["nodes"]) != 1 or first["node"] != TARGET_NODES[0] or
                        row["node"] != TARGET_NODES[1] or
                        (row["avg_bw"], row["peak_bw"]) != (first["avg_bw"], first["peak_bw"])):
                    group["pairing"] = "node-sequence-or-request-differs"
                group["nodes"].append(row)
        else:
            if key not in pending:
                groups.append({"id": len(groups), "tid": row["tid"], "path": row["path"],
                               "dev": row["dev"], "nodes": [], "end": row, "pairing": "orphan-end"})
            else:
                group = groups[pending.pop(key)]
                group["end"] = row
                if (group["pairing"] == "pending-at-stop" and len(group["nodes"]) == 2 and
                        tuple(node["node"] for node in group["nodes"]) == TARGET_NODES):
                    group["pairing"] = "complete"
                elif group["pairing"] == "pending-at-stop":
                    group["pairing"] = "end-without-two-nodes"
        _need(len(groups) <= 128, "target-group-budget")
    for group in groups:
        rows = [*group["nodes"], *([group["end"]] if group["end"] is not None else [])]
        group["request_association_proven"] = False
        group["window"] = None
        group["same_tid_as_marker"] = None
        group["domain_device_matches"] = False
        if group["pairing"] != "complete":
            group["classification"] = ("pending-at-stop" if group["pairing"] == "pending-at-stop"
                                       else "ambiguous-order")
            continue
        first, last = rows[0], rows[-1]
        # Cross-CPU rounded timestamps cannot order either side of a marker.
        # Check all boundaries before using merge-line containment, including a
        # group immediately before begin or immediately after end.
        tied = any(row["cpu"] != boundary["cpu"] and row["timestamp_us"] == boundary["timestamp_us"]
                   for row in rows for window in windows
                   for boundary in (window["begin"], window["end"]))
        group["boundary_order_ambiguous"] = tied
        contained = [window for window in windows if
                     window["begin"]["trace_line"] < first["trace_line"] and
                     last["trace_line"] < window["end"]["trace_line"]]
        if len(contained) == 1:
            window = contained[0]
            group["classification"] = "ambiguous-order" if tied else "contained"
            group["window"] = {"kind": window["kind"], "seq": window["seq"]}
            group["same_tid_as_marker"] = group["tid"] == window["begin"]["tid"]
            group["domain_device_matches"] = group["dev"] == CPU_DEVICES[window["domain"]]
            window["contained_group_ids"].append(group["id"])
        else:
            crossed = [window for window in windows if
                       first["trace_line"] < window["end"]["trace_line"] and
                       last["trace_line"] > window["begin"]["trace_line"]]
            group["classification"] = ("ambiguous-order" if tied else
                                       "cross-window" if crossed else "between-windows")
            for window in crossed:
                window["crossing_group_ids"].append(group["id"])
    return groups, {"other_path_event_count": other_events, "other_path_ends": other_ends,
                    "other_path_target_node_count": other_l3_nodes,
                    "other_path_call_completeness_proven": False}


def decode_l3_icc_trace_window(serial):
    """Return exact recovered bytes and bounded observations, without I/O.

    Malformed transport raises ValueError. A complete error/unavailable capture
    remains a finite report; it never becomes successful ICC qualification.
    """
    blobs, descriptions, status, manifest_sha, wire = _transport(serial)
    result = {"schema": SCHEMA, "transport_complete": True, "diagnostic_available": True,
              "capture_complete": False, "observation_complete": False,
              "tracefs_available": bool(status["setup_done"]), "event_schema_verified": False,
              "loss_counters_zero": False, "marker_windows_complete": False,
              "target_activity_observed": False, "target_returns_complete": False,
              "target_returns_zero": False, "window_correlations_complete": False,
              "manifest_sha256": manifest_sha, "wire_identity": identity(wire),
              "capture_status": status, "blobs": descriptions,
              "trace_clock": "global", "timestamp_unit": "rounded-microseconds",
              "timestamp_rounding": "(nanoseconds+500)//1000",
              "window_scope": "3 prepare and 6 transition sysfs/getter windows; asynchronous ICC workers",
              "errors": [], **{name: False for name in FALSE_SCOPE}}

    def check(function):
        try:
            return function()
        except (ValueError, UnicodeError, KeyError, TypeError) as exc:
            _need(len(result["errors"]) < 64, "diagnostic-error-budget")
            result["errors"].append(str(exc)[:160])
            return None

    def formats():
        values = {}
        for before, after, event in (("format_bw_before", "format_bw_after", "icc_set_bw"),
                                      ("format_end_before", "format_end_after", "icc_set_bw_end")):
            _need(descriptions[before]["rc"] > 0 and descriptions[after]["rc"] > 0 and
                  blobs[before] == blobs[after], "event-format-retention")
            values[event] = _format(blobs[before], event)
        result["event_schema_verified"] = True
        return values

    format_view = check(formats)
    if format_view is not None:
        result["event_formats"] = format_view
    before = check(lambda: _controls(blobs["control_before"], False))
    after = check(lambda: _controls(blobs["control_after"], True))
    if before is not None and after is not None:
        def stable_controls():
            _need(all(before[i] == after[i] for i in range(len(CONTROL_PATHS)) if i not in (21, 24, 25)),
                  "controls-changed")
            return True
        check(stable_controls)
        result["controls"] = {"before": before, "after": after}
    stats = {}
    for phase in ("initial", "stop", "final"):
        values = []
        for cpu in range(8):
            view = check(lambda phase=phase, cpu=cpu: _stats(blobs[f"stats_{phase}_cpu{cpu}"]))
            values.append(view)
        stats[phase] = values
    result["per_cpu_stats"] = stats

    def stats_contract():
        _need(all(row is not None for rows in stats.values() for row in rows), "stats-unavailable")
        for cpu in range(8):
            initial, stopped, final = (stats[phase][cpu] for phase in ("initial", "stop", "final"))
            _need(all(initial[key] == 0 for key in COUNT_FIELDS), "initial-buffer-not-empty")
            _need(all(stopped[key] == final[key] for key in COUNT_FIELDS), "stopped-counters-changed")
            _need(final["read events"] == 0 and all(final[key] == 0 for key in LOSS_FIELDS),
                  "lost-or-consumed-events")
        result["loss_counters_zero"] = True
        return True
    stats_ok = check(stats_contract)
    trace_view = check(lambda: _trace(blobs["trace"], before[17]["value"] == "1\n")) if before is not None else None
    windows = None
    if trace_view is not None:
        result["trace_identity"] = identity(blobs["trace"])
        result["trace_line_count"] = trace_view["line_count"]
        result["trace_event_count"] = trace_view["event_count"]
        result["per_cpu_trace_entries"] = trace_view["per_cpu_entries"]
        if stats_ok is not None:
            check(lambda: _need(trace_view["per_cpu_entries"] ==
                  [row["entries"] for row in stats["final"]], "per-cpu-entry-accounting"))
        windows = check(lambda: _windows(trace_view["markers"]))
        if windows is not None:
            result["marker_windows_complete"] = True
            paired = check(lambda: _groups(trace_view["events"], windows))
            if paired is not None:
                groups, competition = paired
                result["windows"] = windows
                result["target_groups"] = groups
                result["competition"] = competition
                result["target_activity_observed"] = bool(groups)
                result["target_returns_complete"] = bool(groups) and all(
                    group["pairing"] == "complete" for group in groups)
                result["target_returns_zero"] = result["target_returns_complete"] and all(
                    group["end"]["ret"] == 0 for group in groups)
                result["window_correlations_complete"] = result["target_returns_complete"] and all(
                    group["classification"] == "contained" and group["domain_device_matches"]
                    for group in groups)

    def producer_status():
        _need(all(status[name] == 1 for name in ("setup_done", "stop_done", "trace_same", "cleanup_done")) and
              status["marker_writes"] == 18 and status["second_read_rc"] == len(blobs["trace"]) and
              status["stage"] == "none" and status["rc"] == 0 and status["control_id"] == -1,
              "producer-unavailable-or-incomplete")
        _need(all(description["rc"] > 0 for description in descriptions.values()),
              "capture-role-unavailable")
        return True
    check(producer_status)
    result["capture_complete"] = not result["errors"] and result["marker_windows_complete"]
    result["observation_complete"] = bool(result["capture_complete"] and
        result["target_returns_zero"] and result["window_correlations_complete"])
    result["status"] = ("observed" if result["capture_complete"] else
                        "unavailable" if not result["tracefs_available"] else "incomplete")
    report_bytes(result)
    return {"wire": wire, "trace": blobs["trace"], "report": result}
