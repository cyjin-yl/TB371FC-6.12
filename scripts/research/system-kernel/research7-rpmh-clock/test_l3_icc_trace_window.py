#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned trace-window fixtures; no live tracefs, QEMU, device or firmware input.

The host C fixture compiles actual new functions and the actual CPUFreq observer
against explicit syscall/sysfs answers. Complete AArch64 ELF files are compiled,
never executed. Existing owned Venus builders supply authored format/signature
bytes and inert ELF input; production builders, decoders and retainers still run.
The projection helper below has no I/O or execution and is import-safe for older
historical C tests. Project imports occur only when a fixture is requested.
"""
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
INIT_NAME = "mm8013_ktz_consumer_init.c"
TRACE_C = (191091, "500ec9aa0d8e9170822eded74b21de82f8f689826e51e90b4eecf05df73ec90e")
PARENT_C = (170003, "35e8cecb2fe88e12d5fc0e3b258ea2366fa96e7c4648008ff47b1c17f4d713c3")
PROJECTION_SLICES = (
    ["macro","/* TB371FC_L3_ICC_TRACE_WINDOW_MACRO_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_MACRO_END */\n",491,"5a8bcf16618c36b3964a807cf33d8e726e86e073d1a7d211d0f2cfbbda236fad"],
    ["block","/* TB371FC_L3_ICC_TRACE_WINDOW_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_END */\n\n",19440,"965fe2130c1d85a22ac06135b18454b9a1af39fd262dc88aaf29a79dfb485515"],
    ["PREPARE","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END */\n",150,"de24b71d0c73bbadd18a13d34c349a8de3bca34e18cc651c4cbe7a62797bca95"],
    ["PREPARE_BEGIN","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_BEGIN_END */\n",212,"41ed520c715475905318a8cc26a5d0ad6b5cbe6908dcc9429a1a450c69f86d77"],
    ["PREPARE_END","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_PREPARE_END_END */\n",208,"b675d5194b287d9274a3295dc1953b95e09cda559e8d4e2a611938a4b4fd4118"],
    ["TRANSITION_BEGIN","/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_BEGIN_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_BEGIN_END */\n",222,"2189c11940321e6c767c18827f6bb62fbb27e9b8c81d16a8d38ab0c6a6bc86ae"],
    ["TRANSITION_END","/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_END_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_TRANSITION_END_END */\n",218,"4bf3bf8feb3791152d956ac8ce4213ece5e7cacb4140b7436304445658c61254"],
    ["FINISH","/* TB371FC_L3_ICC_TRACE_WINDOW_FINISH_BEGIN */\n","/* TB371FC_L3_ICC_TRACE_WINDOW_FINISH_END */\n",147,"34ccaa8748885aa04216b4b5759c0e8b2fa3bbb292fdd345f7e25a3c18db9193"],
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def project_trace_window_source(text):
    """Authenticate the complete new C, remove exactly eight pinned additions."""
    if type(text) is not str:
        raise ValueError("trace-window projection requires exact source text")
    raw = text.encode("utf-8")
    if (len(raw), digest(raw)) != TRACE_C:
        raise ValueError("trace-window full source identity differs")
    for name, first, last, size, wanted in PROJECTION_SLICES:
        if text.count(first) != 1 or text.count(last) != 1:
            raise ValueError("trace-window projection boundary differs: " + name)
        begin, end = text.index(first), text.index(last) + len(last)
        segment = text[begin:end].encode("utf-8")
        if end <= begin or (len(segment), digest(segment)) != (size, wanted):
            raise ValueError("trace-window projection exact slice differs: " + name)
        text = text[:begin] + text[end:]
    raw = text.encode("utf-8")
    if (len(raw), digest(raw)) != PARENT_C:
        raise ValueError("trace-window projection did not restore exact 3c65 C")
    return text


FIXTURE_PIN = "a" * 64
FIXTURE_PATH = "epss_l3_master-epss_l3_slave"
FIXTURE_NODES = ("epss_l3_master", "epss_l3_slave")
FIXTURE_CPUS = ("cpu0", "cpu4", "cpu7")
FIXTURE_KHZ = ((403200, 518400, 614400, 691200),
               (710400, 825600, 940800, 1056000),
               (844800, 960000, 1075200, 1190400))
FIXTURE_WINDOWS = tuple(
    [{"kind": "prepare", "seq": d, "domain": d, "index": 0, "khz": FIXTURE_KHZ[d][0]}
     for d in range(3)] +
    [{"kind": "transition", "seq": s, "domain": s // 2, "index": 0 if s % 2 else 3,
      "khz": FIXTURE_KHZ[s // 2][0 if s % 2 else 3]} for s in range(6)])
FIXTURE_ROLES = (
    "format_bw_before", "format_end_before", "control_before",
    *(f"stats_initial_cpu{i}" for i in range(8)),
    *(f"stats_stop_cpu{i}" for i in range(8)),
    "trace", "format_bw_after", "format_end_after", "control_after",
    *(f"stats_final_cpu{i}" for i in range(8)),
)
FIXTURE_CONTROL_PATHS = (
    "current_tracer", "trace_clock", "buffer_size_kb", "tracing_cpumask", "tracing_on",
    "options/context-info", "options/raw", "options/hex", "options/bin", "options/verbose",
    "options/latency-format", "options/irq-info", "options/annotate", "options/userstacktrace",
    "options/stacktrace", "options/overwrite", "options/markers", "options/record-tgid",
    "trace_options", "set_event_pid", "set_event_notrace_pid", "set_event",
    "events/interconnect/icc_set_bw/filter", "events/interconnect/icc_set_bw_end/filter",
    "events/interconnect/icc_set_bw/enable", "events/interconnect/icc_set_bw_end/enable",
    "options/pause-on-trace", "buffer_subbuf_size_kb",
)


def event_format(event):
    rows = [("unsigned short", "common_type", 0, 2, 0),
            ("unsigned char", "common_flags", 2, 1, 0),
            ("unsigned char", "common_preempt_count", 3, 1, 0),
            ("int", "common_pid", 4, 4, 1),
            ("__data_loc char[]", "path_name", 8, 4, 1),
            ("__data_loc char[]", "dev", 12, 4, 1)]
    if event == "icc_set_bw":
        rows += [("__data_loc char[]", "node_name", 16, 4, 1),
                 ("u32", "avg_bw", 20, 4, 0), ("u32", "peak_bw", 24, 4, 0),
                 ("u32", "node_avg_bw", 28, 4, 0), ("u32", "node_peak_bw", 32, 4, 0)]
        fmt = ('"path=%s dev=%s node=%s avg_bw=%u peak_bw=%u agg_avg=%u agg_peak=%u", '
               '__get_str(path_name), __get_str(dev), __get_str(node_name), '
               'REC->avg_bw, REC->peak_bw, REC->node_avg_bw, REC->node_peak_bw')
    elif event == "icc_set_bw_end":
        rows += [("int", "ret", 16, 4, 1)]
        fmt = '"path=%s dev=%s ret=%d", __get_str(path_name), __get_str(dev), REC->ret'
    else:
        raise ValueError("owned event name")
    text = f"name: {event}\nID: {410 if event == 'icc_set_bw' else 411}\nformat:\n"
    text += "".join("\tfield:%s %s;\toffset:%d;\tsize:%d;\tsigned:%d;\n" % row for row in rows)
    return (text + "\nprint fmt: " + fmt + "\n").encode("ascii")


def control_values(after=False, tgid=False):
    values = [b"0\n"] * 28
    for number, value in {0: b"nop\n", 1: b"local [global] counter mono\n", 2: b"19\n",
                          3: b"ff\n", 5: b"1\n", 16: b"1\n",
                          17: b"1\n" if tgid else b"0\n",
                          18: b"noprintk-msg-only\n", 19: b"", 20: b"",
                          21: b"" if after else b"interconnect:icc_set_bw\ninterconnect:icc_set_bw_end\n",
                          22: b"none\n", 23: b"none\n",
                          24: b"0\n" if after else b"1\n", 25: b"0\n" if after else b"1\n",
                          27: b"4\n"}.items():
        values[number] = value
    return values


def control_packet(values):
    return "".join(f"id={i} rc={len(raw)} data={raw.hex() if raw else '-'}\n"
                   for i, raw in enumerate(values)).encode("ascii")


def stats_bytes(entries=0, *, phase=0, overrun=0, commit=0, dropped=0, read=0):
    # now ts intentionally changes after stop. These are separate reads, not an
    # atomic tracefs snapshot; only stable event/loss counters should be compared.
    return (f"entries: {entries}\noverrun: {overrun}\ncommit overrun: {commit}\n"
            f"bytes: {entries * 64}\noldest event ts: 1.000000\n"
            f"now ts: {2 + phase}.000001\ndropped events: {dropped}\nread events: {read}\n").encode("ascii")


def marker(window, edge, stamp, cpu=0):
    text = "tracing_mark_write: TB371FC_L3_ICC_WINDOW_V1 " + " ".join(
        f"{key}={value}" for key, value in
        (("kind", window["kind"]), ("edge", edge), ("seq", window["seq"]),
         ("domain", window["domain"]), ("index", window["index"]), ("khz", window["khz"]), ("tid", 1)))
    return {"stamp": stamp, "cpu": cpu, "tid": 1, "body": text}


def group_rows(window, stamp, *, tid=42, cpu=1, ret=0, path=FIXTURE_PATH, dev=None, peak=1234):
    dev = dev or FIXTURE_CPUS[window["domain"]]
    rows = []
    for index, node in enumerate(FIXTURE_NODES):
        rows.append({"stamp": stamp + index, "cpu": cpu, "tid": tid,
                     "body": (f"icc_set_bw: path={path} dev={dev} node={node}"
                              f" avg_bw=0 peak_bw={peak} agg_avg=0 agg_peak=2147483647")})
    rows.append({"stamp": stamp + 2, "cpu": cpu, "tid": tid,
                 "body": f"icc_set_bw_end: path={path} dev={dev} ret={ret}"})
    return rows


def trace_rows():
    rows = []
    for i, window in enumerate(FIXTURE_WINDOWS):
        start = 1000000 + 100 * i
        rows.append(marker(window, "begin", start))
        rows.extend(group_rows(window, start + 10, tid=42 + window["domain"]))
        rows.append(marker(window, "end", start + 80))
    return rows


def trace_bytes(rows, tgid=False):
    counts = [sum(row["cpu"] == i for row in rows) for i in range(8)]
    head = ("# tracer: nop\n#\n"
            f"# entries-in-buffer/entries-written: {len(rows)}/{len(rows)}   #P:8\n#\n"
            "#           TASK-PID    " + ("   TGID   " if tgid else "") +
            " CPU#     TIMESTAMP  FUNCTION\n"
            "#              | |      " + ("     |    " if tgid else "") +
            "   |         |         |\n")
    body = "".join(f"{'owned-worker':>16}-{row['tid']} " +
                   (f"({row['tid']:7}) " if tgid else "") +
                   f"[{row['cpu']:03}] {row['stamp'] // 1000000}.{row['stamp'] % 1000000:06}: {row['body']}\n"
                   for row in rows)
    return (head + body).encode("ascii"), counts


def capture_blobs(rows=None, *, tgid=False):
    trace, counts = trace_bytes(trace_rows() if rows is None else rows, tgid)
    blobs = {"format_bw_before": event_format("icc_set_bw"),
             "format_end_before": event_format("icc_set_bw_end"),
             "control_before": control_packet(control_values(False, tgid)), "trace": trace,
             "format_bw_after": event_format("icc_set_bw"),
             "format_end_after": event_format("icc_set_bw_end"),
             "control_after": control_packet(control_values(True, tgid))}
    for phase, label in enumerate(("initial", "stop", "final")):
        for cpu in range(8):
            blobs[f"stats_{label}_cpu{cpu}"] = stats_bytes(0 if phase == 0 else counts[cpu], phase=phase)
    return blobs


def wire_capture(blobs=None, *, pin=FIXTURE_PIN, status=None, returns=None):
    blobs = capture_blobs() if blobs is None else blobs
    state = dict(setup_done=1, marker_writes=18, stop_done=1, trace_same=1, cleanup_done=1,
                 second_read_rc=len(blobs["trace"]), stage="none", rc=0, control_id=-1)
    state.update(status or {})
    output = []
    def emit(kind, **values):
        output.append(("TB371FC_L3_ICC_TRACE_WINDOW_V1 record=" + kind + "".join(
            " " + key + "=" + str(value) for key, value in values.items()) + "\n").encode("ascii"))
    emit("begin", version=1, blobs=31, windows=9, expected_markers=18, manifest_sha256=pin)
    emit("status", **state)
    total = 0
    for number, role in enumerate(FIXTURE_ROLES):
        raw = blobs[role]
        total += len(raw)
        emit("blob", id=number, role=role, rc=(returns or {}).get(role, len(raw)),
             bytes=len(raw), chunks=(len(raw) + 383) // 384)
        for seq, offset in enumerate(range(0, len(raw), 384)):
            value = raw[offset:offset + 384]
            emit("chunk", id=number, seq=seq, offset=offset, bytes=len(value), data=value.hex())
    emit("end", blobs=31, payload_bytes=total, records_before_end=len(output))
    return b"".join(output)


def actual_function(source, name):
    found = re.search(r"^static [^\n]*\b" + re.escape(name) + r"\([^;\n]*\)\n\{", source, re.M)
    if found is None:
        raise ValueError("actual C function missing: " + name)
    end = source.index("\n}\n", found.end()) + 3
    return source[found.start():end] + "\n"



class TraceWindowDecoderTests(unittest.TestCase):
    def setUp(self):
        import l3_icc_trace_window
        self.decoder = l3_icc_trace_window
        self.source = (HERE / "l3_icc_trace_window.py").read_bytes()
        self.addCleanup(lambda: self.assertEqual((HERE / "l3_icc_trace_window.py").read_bytes(), self.source))

    def decode(self, rows=None, *, blobs=None, status=None, returns=None, tgid=False):
        blobs = blobs if blobs is not None else capture_blobs(rows, tgid=tgid)
        return self.decoder.decode_l3_icc_trace_window(wire_capture(blobs, status=status, returns=returns))

    def test_exact_nine_windows_all_worker_tids_and_rounded_microseconds(self):
        for tgid in (False, True):
            with self.subTest(tgid=tgid):
                decoded = self.decode(tgid=tgid)
                report = decoded["report"]
                self.assertTrue(report["capture_complete"])
                self.assertTrue(report["observation_complete"])
                self.assertEqual(len(report["windows"]), 9)
                self.assertEqual(len(report["target_groups"]), 9)
                self.assertEqual(report["capture_status"]["marker_writes"], 18)
                self.assertEqual(report["trace_clock"], "global")
                self.assertEqual(report["timestamp_unit"], "rounded-microseconds")
                self.assertEqual(report["windows"][0]["begin"]["timestamp_us"], 1000000)
                for group in report["target_groups"]:
                    self.assertEqual(group["pairing"], "complete")
                    self.assertEqual(group["classification"], "contained")
                    self.assertFalse(group["same_tid_as_marker"])
                    self.assertFalse(group["request_association_proven"])
                    self.assertEqual(group["nodes"][0]["agg_peak"], 2147483647)
                    self.assertEqual(group["end"]["ret"], 0)
                for field in self.decoder.FALSE_SCOPE:
                    self.assertFalse(report[field])
                self.assertLessEqual(len(self.decoder.report_bytes(report)), 128 * 1024)
                self.assertNotEqual(report["per_cpu_stats"]["stop"][0]["now ts"],
                                    report["per_cpu_stats"]["final"][0]["now ts"])
                self.assertEqual(decoded["trace"], capture_blobs(tgid=tgid)["trace"])

    def test_zero_and_multiple_groups_per_window_with_interleaved_unlocked_end(self):
        rows = trace_rows()
        rows[1:4] = []
        start = 1000100
        first = group_rows(FIXTURE_WINDOWS[1], start + 10, tid=71)
        first[-1]["stamp"] = start + 35
        second = group_rows(FIXTURE_WINDOWS[1], start + 12, tid=72, cpu=2)
        # Drop the old window-1 group; its begin/end stay independent markers.
        rows = [row for row in rows if not (start < row["stamp"] < start + 80)]
        rows += first + second
        rows.sort(key=lambda row: row["stamp"])
        report = self.decode(rows)["report"]
        self.assertTrue(report["observation_complete"])
        self.assertEqual(report["windows"][0]["contained_group_ids"], [])
        self.assertEqual(len(report["windows"][1]["contained_group_ids"]), 2)
        groups = [group for group in report["target_groups"] if group["tid"] in (71, 72)]
        self.assertEqual({group["tid"] for group in groups}, {71, 72})
        self.assertTrue(all(group["pairing"] == "complete" for group in groups))

    def test_pending_orphan_reentrant_and_wrong_node_sequences_remain_incomplete(self):
        original = trace_rows()
        variants = {}
        value = copy.deepcopy(original)
        value[1]["tid"] = value[2]["tid"] = 999  # no later call reuses this pending key
        value.pop(3)
        variants["pending-at-stop"] = value
        value = copy.deepcopy(original)
        value[1:3] = []
        variants["orphan-end"] = value
        value = copy.deepcopy(original)
        duplicate = copy.deepcopy(value[1])
        duplicate["stamp"] = value[2]["stamp"] + 1
        value[3:4] = [duplicate]  # no end for either same-key candidate
        variants["same-key-before-end"] = value
        value = copy.deepcopy(original)
        value[2]["body"] = value[2]["body"].replace("node=epss_l3_slave", "node=other")
        variants["node-sequence-or-request-differs"] = value
        for pairing, rows in variants.items():
            with self.subTest(pairing=pairing):
                report = self.decode(rows)["report"]
                self.assertTrue(report["capture_complete"])
                self.assertFalse(report["observation_complete"])
                group = report["target_groups"][0]
                self.assertEqual(group["pairing"], pairing)
                self.assertEqual(group["classification"],
                                 "pending-at-stop" if pairing == "pending-at-stop" else "ambiguous-order")

    def test_complete_crossing_and_between_window_calls_do_not_acquire_request_causality(self):
        for relation, stamps in (("cross-window", (1000078, 1000079, 1000082)),
                                 ("between-windows", (999990, 999991, 999992))):
            rows = trace_rows()
            for row, stamp in zip(rows[1:4], stamps):
                row["stamp"] = stamp
            rows.sort(key=lambda row: row["stamp"])
            report = self.decode(rows)["report"]
            group = report["target_groups"][0]
            self.assertEqual(group["pairing"], "complete")
            self.assertEqual(group["classification"], relation)
            self.assertFalse(group["request_association_proven"])
            self.assertFalse(report["observation_complete"])

    def test_cross_cpu_microsecond_ties_on_both_outside_edges_are_ambiguous(self):
        for side in ("before-begin", "after-end", "inside-begin"):
            for cpu in (0, 1):
                with self.subTest(side=side, cpu=cpu):
                    rows = trace_rows()
                    call = rows[1:4]
                    rest = [rows[0], rows[4], *rows[5:]]
                    stamp = 1000080 if side == "after-end" else 1000000
                    for row in call:
                        row["stamp"], row["cpu"] = stamp, cpu
                    rows = (call + rest if side == "before-begin" else
                            [rest[0], *call, *rest[1:]] if side == "inside-begin" else
                            [*rest[:2], *call, *rest[2:]])
                    rows.sort(key=lambda row: row["stamp"])
                    report = self.decode(rows)["report"]
                    group = report["target_groups"][0]
                    expected = ("ambiguous-order" if cpu else
                                "contained" if side == "inside-begin" else "between-windows")
                    self.assertEqual(group["classification"], expected)
                    self.assertEqual(group["boundary_order_ambiguous"], bool(cpu))
                    self.assertFalse(group["request_association_proven"])
                    self.assertEqual(report["observation_complete"], not cpu and side == "inside-begin")

    def test_other_paths_have_no_fabricated_node_count_or_complete_call(self):
        rows = trace_rows()
        other = group_rows(FIXTURE_WINDOWS[0], 1000040, tid=99, path="unrelated-a-unrelated-b")
        other[0]["body"] = other[0]["body"].replace("node=epss_l3_master", "node=unrelated-a")
        other[1]["body"] = other[1]["body"].replace("node=epss_l3_slave", "node=unrelated-b")
        # A lone observed end is kept without inventing a two-node other-path call.
        rows += other[:1] + other[2:]
        rows.sort(key=lambda row: row["stamp"])
        report = self.decode(rows)["report"]
        self.assertTrue(report["observation_complete"])
        self.assertEqual(report["competition"]["other_path_event_count"], 2)
        self.assertEqual(len(report["competition"]["other_path_ends"]), 1)
        self.assertFalse(report["competition"]["other_path_call_completeness_proven"])

    def test_missing_events_or_tracefs_report_unavailable_and_format_changes_reject(self):
        empty = {role: b"" for role in FIXTURE_ROLES}
        result = self.decode(blobs=empty, returns={role: -125 for role in FIXTURE_ROLES},
            status=dict(setup_done=0, marker_writes=0, stop_done=0, trace_same=0,
                        second_read_rc=-125, stage="mount-tracefs", rc=-19))["report"]
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["tracefs_available"])
        self.assertFalse(result["observation_complete"])
        self.assertTrue(result["transport_complete"])
        for old, new in ((b"offset:4;", b"offset:5;"),
                         (b"field:int common_pid", b"field:unsigned int common_pid"),
                         (b"agg_peak=%u", b"aggregate=%u")):
            blobs = capture_blobs()
            blobs["format_bw_before"] = blobs["format_bw_before"].replace(old, new)
            blobs["format_bw_after"] = blobs["format_bw_before"]
            with self.subTest(format_change=new):
                report = self.decode(blobs=blobs)["report"]
                self.assertFalse(report["event_schema_verified"])
                self.assertFalse(report["capture_complete"])
        blobs = capture_blobs()
        blobs["format_end_after"] = blobs["format_end_after"].replace(b"ID: 411", b"ID: 412")
        self.assertIn("l3-icc-trace-window:event-format-retention", self.decode(blobs=blobs)["report"]["errors"])

    def test_controls_clock_filters_and_text_precision_are_explicit(self):
        for number, value in ((1, b"[local] global\n"), (4, b"1\n"), (6, b"1\n"),
                              (11, b"1\n"), (18, b"printk-msg-only\n"), (19, b"42\n"),
                              (21, b"interconnect:icc_set_bw\nsched:sched_switch\n")):
            blobs = capture_blobs()
            controls = control_values()
            controls[number] = value
            blobs["control_before"] = control_packet(controls)
            with self.subTest(control=number):
                self.assertFalse(self.decode(blobs=blobs)["report"]["capture_complete"])
        blobs = capture_blobs()
        blobs["trace"] = blobs["trace"].replace(b"1.000010:", b"1.000010001:", 1)
        self.assertFalse(self.decode(blobs=blobs)["report"]["capture_complete"])
        rows = trace_rows()
        rows[1]["tid"] = 1  # worker group no longer has one common TID
        self.assertFalse(self.decode(rows)["report"]["observation_complete"])

    def test_stopped_and_final_loss_read_counts_entries_and_initial_buffer_are_checked(self):
        counts = [18, 27, 0, 0, 0, 0, 0, 0]
        for field in ("overrun", "commit", "dropped", "read", "entries", "initial", "late"):
            blobs = capture_blobs()
            if field == "initial":
                blobs["stats_initial_cpu0"] = stats_bytes(1)
            elif field == "late":
                blobs["stats_final_cpu0"] = stats_bytes(counts[0] + 1, phase=2)
            elif field == "entries":
                for phase, label in ((1, "stop"), (2, "final")):
                    blobs[f"stats_{label}_cpu0"] = stats_bytes(counts[0] + 1, phase=phase)
            else:
                for phase, label in ((1, "stop"), (2, "final")):
                    blobs[f"stats_{label}_cpu0"] = stats_bytes(counts[0], phase=phase, **{field: 1})
            with self.subTest(field=field):
                report = self.decode(blobs=blobs)["report"]
                self.assertFalse(report["capture_complete"])
                self.assertFalse(report["observation_complete"])

    def test_negative_return_missing_target_and_marker_mismatch_keep_finite_evidence(self):
        rows = trace_rows()
        rows[3]["body"] = rows[3]["body"].replace("ret=0", "ret=-5")
        report = self.decode(rows)["report"]
        self.assertTrue(report["target_returns_complete"])
        self.assertFalse(report["target_returns_zero"])
        self.assertEqual(report["target_groups"][0]["end"]["ret"], -5)
        self.assertFalse(report["observation_complete"])
        rows = [row for row in trace_rows() if "TB371FC_L3_ICC_WINDOW_V1" in row["body"]]
        report = self.decode(rows)["report"]
        self.assertTrue(report["capture_complete"])
        self.assertFalse(report["target_activity_observed"])
        self.assertFalse(report["observation_complete"])
        rows[0]["body"] = rows[0]["body"].replace("seq=0", "seq=1")
        self.assertFalse(self.decode(rows)["report"]["marker_windows_complete"])

    def test_transport_is_exact_bounded_and_kernel_prefix_is_only_decoration(self):
        good = wire_capture()
        prefixed = b"kernel unrelated\n" + b"".join(
            b"<6>[    1.234567] " + row + b"\r\n" for row in good.splitlines())
        decoded = self.decoder.decode_l3_icc_trace_window(prefixed)
        self.assertEqual(decoded["wire"], good)
        self.assertTrue(decoded["report"]["observation_complete"])
        bad = (good[:-1], good + good.splitlines(keepends=True)[-1],
               good.replace(b"version=1", b"version=1 version=1", 1),
               good.replace(b"offset=0", b"offset=1", 1),
               good.replace(b"data=", b"data=zz", 1),
               b"unrecognized " + good, good + b"TB371FC_L3_ICC_TRACE_WINDOW_V1 " + b"x" * 1024 + b"\n")
        for value in bad:
            with self.subTest(size=len(value)), self.assertRaises(ValueError):
                self.decoder.decode_l3_icc_trace_window(value)
        with self.assertRaisesRegex(ValueError, "pretty-report-budget"):
            self.decoder.report_bytes({"owned": [{"small": 1}] * 10000})
        self.assertLess(len(json.dumps({"owned": [{"small": 1}] * 10000}, separators=(",", ":"))),
                        128 * 1024)


    def test_buffer_capacity_requires_the_exact_subbuffer_and_usable_size_pair(self):
        report = self.decode()["report"]
        self.assertTrue(report["observation_complete"])
        for phase in ("before", "after"):
            controls = report["controls"][phase]
            self.assertEqual(len(controls), 28)
            self.assertEqual(controls[2]["value"], "19\n")
            self.assertEqual(controls[27], {"path": "buffer_subbuf_size_kb", "rc": 2, "value": "4\n"})
        for subbuffer, capacity, missing in ((b"8\n", b"19\n", False),
                                            (b"4\n", b"16\n", False),
                                            (b"4\n", b"20\n", False),
                                            (b"4\n", b"19\n", True)):
            with self.subTest(subbuffer=subbuffer, capacity=capacity, missing=missing):
                blobs = capture_blobs()
                controls = control_values()
                controls[2], controls[27] = capacity, subbuffer
                if missing:
                    controls.pop()
                blobs["control_before"] = control_packet(controls)
                report = self.decode(blobs=blobs)["report"]
                self.assertTrue(report["transport_complete"])
                self.assertFalse(report["capture_complete"])
                self.assertFalse(report["observation_complete"])
                code = ("control-count" if missing else
                        "control-value-27" if subbuffer != b"4\n" else "control-value-2")
                self.assertIn("l3-icc-trace-window:" + code, report["errors"])

    def test_buffer_capacity_changes_keep_both_control_observations_and_reject(self):
        for number, changed in ((27, b"8\n"), (2, b"20\n")):
            with self.subTest(control=number):
                blobs = capture_blobs()
                before = blobs["control_before"]
                controls = control_values(True)
                controls[number] = changed
                blobs["control_after"] = control_packet(controls)
                wire = wire_capture(blobs)
                decoded = self.decoder.decode_l3_icc_trace_window(wire)
                retained, descriptions, _, _, _ = self.decoder._transport(wire)
                self.assertEqual(retained["control_before"], before)
                self.assertEqual(retained["control_after"], blobs["control_after"])
                for role in ("control_before", "control_after"):
                    raw = blobs[role]
                    self.assertEqual(descriptions[role]["identity"], {"bytes": len(raw), "sha256": digest(raw)})
                self.assertTrue(decoded["report"]["transport_complete"])
                self.assertFalse(decoded["report"]["capture_complete"])
                self.assertFalse(decoded["report"]["observation_complete"])
                self.assertIn("l3-icc-trace-window:control-value-" + str(number),
                              decoded["report"]["errors"])


HOST_PREFIX = r"""#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long usize;
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define CONSUMER_L3_ICC_TRACE_WINDOW 1
#define CONSUMER_VENUS_MANIFEST_SHA "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
static long console_fd = 900;
static const char *mode;
static unsigned root_created, mounted, instance_created, removed_instance, unmounted, removed_root;
static unsigned trace_on, ever_on, bw_enabled, end_enabled, clear_calls, trace_reads;
static unsigned marker_attempts, marker_accepted, console_attempts, max_write, reads, writes, closes;
static unsigned sysfs_writes, prepared, transitions, feedback, last_record, last_domain;
static unsigned control_eintrs, marker_eintrs, read_eintrs, console_eintrs;
static unsigned stop_seen, stats_opens[3], format_opens[2];
static unsigned subbuf_read_opens, buffer_requests;
static unsigned active[128], opened[128];
static usize offsets[128];
static const char *fd_data[128];
static unsigned char output[131072];
static usize output_used;
static unsigned long tick = 1000, frequency[3], minimum[3], maximum[3];
static const char *const cpufreq_paths[3] = {"owned-policy0", "owned-policy4", "owned-policy7"};
static const unsigned long cpufreq_rates[3][4] = {
    {403200, 518400, 614400, 691200}, {710400, 825600, 940800, 1056000},
    {844800, 960000, 1075200, 1190400}
};
static char overflow_trace[16386];
static int is(const char *value) { return !strcmp(mode, value); }
static __attribute__((noreturn)) void die(const char *what)
{
    fprintf(stderr, "owned C boundary rejected: %s\n", what); exit(91);
}
#define CHECK(value) do { if (!(value)) die(#value); } while (0)
static long owned_syscall(long number, long a, long b, long c, long d, long e);
#define S1(n,a) owned_syscall((n),(long)(a),0,0,0,0)
#define S2(n,a,b) owned_syscall((n),(long)(a),(long)(b),0,0,0)
#define S3(n,a,b,c) owned_syscall((n),(long)(a),(long)(b),(long)(c),0,0)
#define S4(n,a,b,c,d) owned_syscall((n),(long)(a),(long)(b),(long)(c),(long)(d),0)
#define S5(n,a,b,c,d,e) owned_syscall((n),(long)(a),(long)(b),(long)(c),(long)(d),(long)(e))
"""

HOST_BOUNDARY = r"""
static long owned_syscall(long number, long a, long b, long c, long d, long e)
{
    const char root[] = "/tb371fc-l3-icc-trace";
    const char instance[] = "/tb371fc-l3-icc-trace/instances/tb371fc-l3-icc-v1";
    if (number == 34) {
        CHECK(a == AT_FDCWD && c == 0700 && d == 0 && e == 0);
        if (!strcmp((const char *)b, root)) {
            CHECK(!root_created && !mounted); root_created++;
            return is("root-exists") ? -17 : 0;
        }
        CHECK(!strcmp((const char *)b, instance) && mounted && !instance_created);
        instance_created++;
        return is("instance-exists") ? -17 : 0;
    }
    if (number == 40) {
        CHECK(!strcmp((const char *)a, "tracefs") && !strcmp((const char *)b, root));
        CHECK(!strcmp((const char *)c, "tracefs") && d == 14 && e == 0 && root_created && !mounted);
        if (is("mount-unavailable")) return -19;
        mounted = 1; return 0;
    }
    if (number == 39) {
        CHECK(!strcmp((const char *)a, root) && b == 0 && c == 0 && d == 0 && e == 0);
        CHECK(mounted && !unmounted); unmounted = 1; return is("cleanup-error") ? -16 : 0;
    }
    if (number == 35) {
        CHECK(a == AT_FDCWD && c == 0x200 && d == 0 && e == 0);
        if (!strcmp((const char *)b, instance)) {
            CHECK(instance_created && !removed_instance && !is("instance-exists"));
            for (unsigned i = 0; i < 128; i++) CHECK(!active[i]);
            removed_instance = 1; return 0;
        }
        CHECK(!strcmp((const char *)b, root) && root_created && !removed_root && !is("root-exists"));
        removed_root = 1; return 0;
    }
    if (number == 178) { CHECK(a == 0 && b == 0 && c == 0 && d == 0 && e == 0); return 1; }
    if (number == 56) {
        CHECK(a == AT_FDCWD && d == 0 && e == 0 && instance_created && !removed_instance);
        CHECK(!strncmp((const char *)b, instance, strlen(instance)));
        const char *leaf = (const char *)b + strlen(instance);
        CHECK(*leaf++ == '/');
        long fd = -1;
        const char *raw = NULL;
        for (unsigned i = 0; i < 28; i++) if (!strcmp(leaf, fixture_control_paths[i])) {
            fd = 10 + (long)i;
            raw = (ever_on && !trace_on) ? fixture_control_after[i] : fixture_control_before[i];
            if (i == 4) raw = trace_on ? "1\n" : "0\n";
            if (i == 1 && is("clock-readback")) raw = "[local] global\n";
            if (i == 2 && is("buffer-request-echo")) raw = "16\n";
            if (i == 2 && (is("buffer-physical-pages") ||
                          (is("buffer-late-capacity") && ever_on && !trace_on))) raw = "20\n";
            if (i == 27) {
                CHECK(c == O_RDONLY); subbuf_read_opens++;
                if (is("subbuf-eight") ||
                    (is("subbuf-late-eight") && ever_on && !trace_on)) raw = "8\n";
            }
            if (i == 24 && is("event-unavailable")) return -2;
            break;
        }
        if (!strcmp(leaf, "events/interconnect/icc_set_bw/format")) {
            fd = 50; raw = fixture_format_bw;
            if (is("format-change") && format_opens[0]) raw = fixture_format_changed;
            format_opens[0]++;
        }
        if (!strcmp(leaf, "events/interconnect/icc_set_bw_end/format")) {
            fd = 51; raw = fixture_format_end; format_opens[1]++;
        }
        for (unsigned cpu = 0; cpu < 8; cpu++) {
            char name[64]; snprintf(name, sizeof(name), "per_cpu/cpu%u/stats", cpu);
            if (!strcmp(leaf, name)) {
                unsigned phase = !ever_on ? 0 : trace_reads < 2 ? 1 : 2;
                CHECK(phase == 0 ? clear_calls == 1 && !trace_on : stop_seen && !trace_on &&
                      !bw_enabled && !end_enabled);
                stats_opens[phase]++;
                fd = 60 + (long)cpu; raw = fixture_stats[phase][cpu];
                if (phase == 2 && cpu == 0 && is("late-loss")) raw = fixture_late_loss;
            }
        }
        if (!strcmp(leaf, "trace")) {
            fd = 70;
            if (c & 0x200) { CHECK(!ever_on && !clear_calls); clear_calls++; raw = ""; }
            else {
                CHECK(stop_seen && !trace_on && !bw_enabled && !end_enabled && stats_opens[1] == 8);
                CHECK(trace_reads < 2); trace_reads++; raw = fixture_trace;
                if (is("trace-change") && trace_reads == 2) raw = fixture_trace_changed;
                if (is("trace-overflow")) raw = overflow_trace;
            }
        }
        if (!strcmp(leaf, "trace_marker")) { fd = 71; raw = ""; }
        CHECK(fd >= 0 && fd < 128 && raw != NULL && !active[fd]);
        if (c != O_RDONLY) CHECK((c & (0x80000 | 0x20000)) == (0x80000 | 0x20000));
        else CHECK(!(c & 0x200));
        active[fd] = 1; opened[fd]++; offsets[fd] = 0; fd_data[fd] = raw;
        return fd;
    }
    if (number == 63) {
        CHECK(a >= 0 && a < 128 && active[a] && c > 0 && d == 0 && e == 0);
        reads++;
        if (a == 37 && is("subbuf-read-error")) return -5;
        if (is("read-eintr") && read_eintrs < 3) { read_eintrs++; return -4; }
        if (is("read-eintr-exhausted") && a == 50) { read_eintrs++; return -4; }
        usize left = strlen(fd_data[a]) - offsets[a], amount = left < (usize)c ? left : (usize)c;
        if (is("short-reads") && amount > 97) amount = 97;
        memcpy((void *)b, fd_data[a] + offsets[a], amount); offsets[a] += amount;
        return (long)amount;
    }
    if (number == 57) {
        CHECK(a >= 0 && a < 128 && active[a] && b == 0 && c == 0 && d == 0 && e == 0);
        active[a] = 0; closes++;
        return is("clear-close-error") && a == 70 && !ever_on ? -5 : 0;
    }
    if (number == 64) {
        CHECK(c > 0 && d == 0 && e == 0); writes++;
        if (a == console_fd) {
            CHECK(removed_root || is("root-exists"));
            CHECK(c <= 960); console_attempts++;
            if ((unsigned)c > max_write) max_write = (unsigned)c;
            if (is("console-eintr") && console_eintrs < 3) { console_eintrs++; return -4; }
            if (is("console-short")) {
                CHECK(console_attempts == 1); c--;
            }
            CHECK((usize)c <= sizeof(output) - output_used);
            memcpy(output + output_used, (const void *)b, (usize)c); output_used += (usize)c; return c;
        }
        CHECK(a >= 0 && a < 128 && active[a]);
        if (a == 71) {
            CHECK(trace_on && bw_enabled && end_enabled && marker_accepted < 18);
            marker_attempts++;
            if (is("marker-eintr") && marker_eintrs < 3) { marker_eintrs++; return -4; }
            CHECK((usize)c == strlen(fixture_markers[marker_accepted]));
            CHECK(!memcmp((const void *)b, fixture_markers[marker_accepted], (usize)c));
            if (is("marker-short")) { CHECK(marker_attempts == 1); return c - 1; }
            marker_accepted++; return c;
        }
        CHECK(a >= 10 && a < 37);
        unsigned id = (unsigned)a - 10U;
        CHECK(id != 0 && id != 17 && id != 18 && id != 19 && id != 20 &&
              id != 21 && id != 22 && id != 23); /* no global flags or task filters */
        if (is("control-eintr") && control_eintrs < 3) { control_eintrs++; return -4; }
        if (id == 2) {
            CHECK(c == 3 && !memcmp((const void *)b, "16\n", 3)); buffer_requests++;
        }
        if (id == 4) {
            CHECK(c == 2 && ((const char *)b)[1] == '\n');
            trace_on = ((const char *)b)[0] == '1';
            if (trace_on) { CHECK(clear_calls && stats_opens[0] == 8); ever_on = 1; }
            else if (ever_on) { CHECK(feedback == 18 && sysfs_writes == 18); stop_seen = 1; }
        } else if (id == 24) bw_enabled = ((const char *)b)[0] == '1';
        else if (id == 25) end_enabled = ((const char *)b)[0] == '1';
        return c;
    }
    die("unexpected syscall"); return -1;
}
struct cpufreq_sample { unsigned long minimum, maximum, actual, completed, polls; };
static void cpufreq_check_chosen(void) {}
static u32 cpufreq_provider(const char *name, const char *driver, const char *node)
{
    CHECK(driver[0] == '/' && node[0] == '/'); return !strcmp(name, "cpufreq") ? 1U : 2U;
}
static void cpufreq_inventory(u32 first, u32 second) { CHECK(first == 1 && second == 2); }
static __attribute__((noreturn)) void cpufreq_abort(const char *stage, long rc)
{
    (void)rc; die(stage);
}
static unsigned long cpufreq_now(void) { return ++tick; }
static unsigned policy(const char *path)
{
    for (unsigned i = 0; i < 3; i++) if (!strcmp(path, cpufreq_paths[i])) return i;
    die("unknown owned policy"); return 0;
}
static unsigned long cpufreq_number(const char *path, const char *attribute)
{
    unsigned d = policy(path);
    if (!strcmp(attribute, "scaling_min_freq")) return minimum[d];
    if (!strcmp(attribute, "scaling_max_freq")) return maximum[d];
    CHECK(!strcmp(attribute, "cpuinfo_cur_freq")); return frequency[d];
}
static void cpufreq_write_number(const char *path, const char *attribute, unsigned long value)
{
    unsigned domain = policy(path), operation = sysfs_writes / 2, index = operation < 3 ? 0 :
        ((operation - 3) % 2 ? 0 : 3);
    CHECK(operation < 9 && domain == (operation < 3 ? operation : (operation - 3) / 2));
    CHECK(value == cpufreq_rates[domain][index]);
    const char *expected = ((sysfs_writes % 2) == (index == 3)) ? "scaling_min_freq" : "scaling_max_freq";
    CHECK(!strcmp(attribute, expected));
    if (!strcmp(attribute, "scaling_min_freq")) minimum[domain] = value; else maximum[domain] = value;
    if (minimum[domain] == maximum[domain]) frequency[domain] = value;
    sysfs_writes++;
}
static void cpufreq_begin(const char *kind)
{
    last_record = !strcmp(kind, "prepared") ? 1U : !strcmp(kind, "begin") ? 2U :
                  !strcmp(kind, "transition") ? 3U : !strcmp(kind, "feedback") ? 4U : 0U;
    CHECK(last_record); last_domain = 0;
}
static void adc5_integer(const char *name, unsigned long value)
{
    if (!strcmp(name, "domain")) { CHECK(value < 3); last_domain = (unsigned)value; }
}
static void adc5_end(void)
{
    if (last_record == 1) { CHECK(last_domain == prepared); prepared++; }
    if (last_record == 3) transitions++;
    if (last_record == 4) feedback++;
}
"""

HOST_MAIN = r"""
int main(int argc, char **argv)
{
    CHECK(argc == 3); mode = argv[1];
    memset(overflow_trace, 'x', sizeof(overflow_trace) - 1); overflow_trace[sizeof(overflow_trace)-1] = 0;
    for (unsigned d = 0; d < 3; d++) minimum[d] = maximum[d] = frequency[d] = cpufreq_rates[d][0];
    observe_cpufreq_reference();
    CHECK(sysfs_writes == 18 && prepared == 3 && transitions == 6 && feedback == 18);
    for (unsigned i = 0; i < 128; i++) CHECK(!active[i]);
    FILE *output_file = fopen(argv[2], "wb"); CHECK(output_file != NULL);
    CHECK(fwrite(output, 1, output_used, output_file) == output_used && fclose(output_file) == 0);
    printf("{\"sysfs_writes\":%u,\"prepared\":%u,\"transitions\":%u,\"feedback\":%u,"
           "\"marker_attempts\":%u,\"marker_accepted\":%u,\"trace_reads\":%u,\"stats\":[%u,%u,%u],"
           "\"root_removed\":%u,\"instance_removed\":%u,\"unmounted\":%u,"
           "\"wire_bytes\":%lu,\"max_write\":%u,\"console_attempts\":%u,"
           "\"read_eintrs\":%u,\"control_eintrs\":%u,\"marker_eintrs\":%u,\"console_eintrs\":%u,"
           "\"subbuf_read_opens\":%u,\"buffer_requests\":%u}\n",
           sysfs_writes, prepared, transitions, feedback, marker_attempts, marker_accepted,
           trace_reads, stats_opens[0], stats_opens[1], stats_opens[2], removed_root,
           removed_instance, unmounted, (unsigned long)output_used, max_write, console_attempts,
           read_eintrs, control_eintrs, marker_eintrs, console_eintrs, subbuf_read_opens, buffer_requests);
    return 0;
}
"""


def host_fixture_source(source):
    # Authentication precedes slicing: this compiles the actual C helper, the
    # real bounded reader/writer and the real nine-window observer/call sites.
    project_trace_window_source(source)
    values = capture_blobs()
    def literal(raw):
        return json.dumps(raw.decode("ascii"))
    def array(name, raws):
        return "static const char *const " + name + "[] = {\n" + ",\n".join(literal(x) for x in raws) + "\n};\n"
    declarations = array("fixture_control_paths", [x.encode("ascii") for x in FIXTURE_CONTROL_PATHS])
    declarations += array("fixture_control_before", control_values())
    declarations += array("fixture_control_after", control_values(True))
    declarations += "static const char *const fixture_stats[3][8] = {\n" + ",\n".join(
        "{" + ",".join(literal(values[f"stats_{phase}_cpu{cpu}"]) for cpu in range(8)) + "}"
        for phase in ("initial", "stop", "final")) + "\n};\n"
    for name, raw in (
            ("fixture_format_bw", values["format_bw_before"]),
            ("fixture_format_end", values["format_end_before"]),
            ("fixture_format_changed", values["format_bw_before"].replace(b"ID: 410", b"ID: 419")),
            ("fixture_trace", values["trace"]), ("fixture_trace_changed", values["trace"] + b"# changed\n"),
            ("fixture_late_loss", stats_bytes(18, phase=2, overrun=1))):
        declarations += "static const char *const " + name + " = " + literal(raw) + ";\n"
    markers = []
    for window in FIXTURE_WINDOWS:
        for edge in ("begin", "end"):
            text = marker(window, edge, 0)["body"].split(": ", 1)[1] + "\n"
            markers.append(text.encode("ascii"))
    declarations += array("fixture_markers", markers)
    actual = "".join(actual_function(source, name) for name in
                     ("protocol_record_write", "length", "equal", "open_path", "adc5_read_all"))
    begin = source.index("/* TB371FC_L3_ICC_TRACE_WINDOW_BEGIN */\n")
    end_marker = "/* TB371FC_L3_ICC_TRACE_WINDOW_END */\n\n"
    end = source.index(end_marker, begin) + len(end_marker)
    actual += source[begin:end]
    actual += "".join(actual_function(source, name) for name in
                      ("cpufreq_wait", "cpufreq_clamp", "observe_cpufreq_reference"))
    return HOST_PREFIX + declarations + HOST_BOUNDARY + actual + HOST_MAIN


class TraceWindowCFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import l3_icc_trace_window
        cls.decoder = l3_icc_trace_window
        cls.temporary = tempfile.TemporaryDirectory(prefix="tb371fc-l3-trace-c-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.source_raw = (HERE / INIT_NAME).read_bytes()
        cls.source = cls.source_raw.decode("utf-8")
        cls.baseline = project_trace_window_source(cls.source)
        compiler = shutil.which("cc")
        if compiler is None:
            raise AssertionError("host C compiler is required, not skipped")
        cpath = cls.root / "actual-window-functions.c"
        cpath.write_text(host_fixture_source(cls.source))
        cls.binary = cls.root / "actual-window-functions"
        result = subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                                 str(cpath), "-o", str(cls.binary)],
                                capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise AssertionError("actual trace-window C fixture compile failed:\n" + result.stderr[-8192:])
        cls.sequence = 0

    def run_c(self, mode):
        type(self).sequence += 1
        output = self.root / ("wire-" + str(type(self).sequence))
        child = subprocess.run([str(self.binary), mode, str(output)],
                               capture_output=True, text=True, timeout=10)
        self.assertEqual(child.returncode, 0, child.stderr[-8192:])
        self.assertEqual(child.stderr, "")
        summary = json.loads(child.stdout)
        wire = output.read_bytes()
        self.assertEqual(summary["wire_bytes"], len(wire))
        self.assertEqual(summary["sysfs_writes"], 18)
        self.assertEqual((summary["prepared"], summary["transitions"], summary["feedback"]), (3, 6, 18))
        self.assertLessEqual(summary["max_write"], 960)
        self.assertLessEqual(len(wire), 128 * 1024)
        self.assertEqual((HERE / INIT_NAME).read_bytes(), self.source_raw)
        return summary, wire

    def test_actual_c_nine_windows_markers_controls_double_trace_and_twenty_four_stats(self):
        for mode in ("success", "short-reads", "read-eintr", "control-eintr", "marker-eintr", "console-eintr"):
            with self.subTest(mode=mode):
                summary, wire = self.run_c(mode)
                report = self.decoder.decode_l3_icc_trace_window(wire)["report"]
                self.assertTrue(report["observation_complete"], report.get("errors"))
                self.assertEqual(summary["marker_accepted"], 18)
                self.assertEqual(summary["trace_reads"], 2)
                self.assertEqual(summary["stats"], [8, 8, 8])
                self.assertEqual((summary["root_removed"], summary["instance_removed"], summary["unmounted"]),
                                 (1, 1, 1))
                if mode.endswith("eintr"):
                    self.assertEqual(summary[mode.replace("-", "_") + "s"], 3)

    def test_actual_c_unavailable_short_marker_overflow_and_cleanup_keep_old_cpu_operations(self):
        for mode in ("root-exists", "mount-unavailable", "instance-exists", "event-unavailable",
                     "clock-readback", "clear-close-error", "read-eintr-exhausted",
                     "marker-short", "trace-change", "trace-overflow", "format-change",
                     "late-loss", "cleanup-error"):
            with self.subTest(mode=mode):
                summary, wire = self.run_c(mode)
                report = self.decoder.decode_l3_icc_trace_window(wire)["report"]
                self.assertFalse(report["observation_complete"])
                self.assertFalse(report["capture_complete"])
                if mode == "root-exists":
                    self.assertEqual(summary["root_removed"], 0)
                if mode == "instance-exists":
                    self.assertEqual(summary["instance_removed"], 0)
                if mode == "read-eintr-exhausted":
                    self.assertEqual(summary["read_eintrs"], 256)
                if mode == "marker-short":
                    self.assertEqual(summary["marker_attempts"], 1)
                    self.assertEqual(summary["marker_accepted"], 0)
                if mode == "late-loss":
                    self.assertEqual(summary["stats"], [8, 8, 8])
                    self.assertFalse(report["loss_counters_zero"])
                    self.assertEqual(report["capture_status"]["stage"], "none")

    def test_actual_c_partial_console_record_has_no_tail_retry_or_success_receipt(self):
        summary, wire = self.run_c("console-short")
        self.assertEqual(summary["console_attempts"], 1)
        self.assertFalse(wire.endswith(b"\n"))
        with self.assertRaises(ValueError):
            self.decoder.decode_l3_icc_trace_window(wire)

    def test_new_to_parent_projection_exactly_preserves_old_cpu_operations_and_deadline(self):
        self.assertEqual((len(self.baseline.encode()), digest(self.baseline.encode())), PARENT_C)
        for text in (self.source + " ", self.source.replace("l3w_prepare();", "l3w_prepare(); ", 1),
                     self.source.replace("3000000000UL", "3000000001UL", 1)):
            with self.assertRaises(ValueError):
                project_trace_window_source(text)
        old = actual_function(self.baseline, "observe_cpufreq_reference")
        current = actual_function(self.source, "observe_cpufreq_reference")
        self.assertLess(current.index("l3w_prepare();"), current.index("for (unsigned domain"))
        self.assertGreater(current.index("l3w_finish();"), current.index('cpufreq_begin("feedback")'))
        projected = current
        for name, first, last, size, wanted in PROJECTION_SLICES:
            if first in projected:
                begin, end = projected.index(first), projected.index(last) + len(last)
                projected = projected[:begin] + projected[end:]
        self.assertEqual(projected, old)
        self.assertEqual(actual_function(self.source, "cpufreq_wait"),
                         actual_function(self.baseline, "cpufreq_wait"))
        self.assertEqual(actual_function(self.source, "cpufreq_clamp"),
                         actual_function(self.baseline, "cpufreq_clamp"))


    def test_actual_c_reads_subbuffer_without_writing_it_and_keeps_the_sixteen_kib_request(self):
        summary, wire = self.run_c("success")
        decoded = self.decoder.decode_l3_icc_trace_window(wire)
        report = decoded["report"]
        self.assertTrue(report["observation_complete"])
        self.assertEqual(summary["subbuf_read_opens"], 2)
        self.assertEqual(summary["buffer_requests"], 1)
        self.assertEqual(len(report["blobs"]), 31)
        for phase in ("before", "after"):
            controls = report["controls"][phase]
            self.assertEqual(len(controls), 28)
            self.assertEqual(controls[2]["value"], "19\n")
            self.assertEqual(controls[27]["value"], "4\n")
            self.assertLessEqual(report["blobs"]["control_" + phase]["identity"]["bytes"], 4096)
        self.assertEqual(summary["marker_accepted"], 18)
        self.assertEqual(summary["trace_reads"], 2)
        self.assertEqual(summary["stats"], [8, 8, 8])
        self.assertEqual(report["capture_status"]["cleanup_done"], 1)

    def test_actual_c_wrong_capacity_pair_or_subbuffer_read_error_stops_before_markers(self):
        for mode, control, stage, rc in (
                ("subbuf-eight", 27, "control-value", 2),
                ("buffer-request-echo", 2, "control-value", 3),
                ("buffer-physical-pages", 2, "control-value", 3),
                ("subbuf-read-error", 27, "control-read", -5)):
            with self.subTest(mode=mode):
                summary, wire = self.run_c(mode)
                report = self.decoder.decode_l3_icc_trace_window(wire)["report"]
                status = report["capture_status"]
                self.assertTrue(report["transport_complete"])
                self.assertFalse(report["capture_complete"])
                self.assertFalse(report["observation_complete"])
                self.assertEqual((status["control_id"], status["stage"], status["rc"]), (control, stage, rc))
                self.assertEqual((status["setup_done"], status["marker_writes"], status["cleanup_done"]),
                                 (0, 0, 1))
                self.assertEqual(summary["subbuf_read_opens"], 1)
                self.assertEqual(summary["buffer_requests"], 1)
                self.assertEqual((summary["marker_accepted"], summary["trace_reads"], summary["stats"]),
                                 (0, 0, [0, 0, 0]))
                self.assertEqual((summary["root_removed"], summary["instance_removed"], summary["unmounted"]),
                                 (1, 1, 1))
                if mode == "subbuf-read-error":
                    retained, _, _, _, _ = self.decoder._transport(wire)
                    self.assertIn(b"id=27 rc=-5 data=-\n", retained["control_before"])

    def test_actual_c_late_capacity_changes_are_retained_and_never_mark_capture_complete(self):
        for mode, control, value in (("subbuf-late-eight", 27, b"8\n"),
                                     ("buffer-late-capacity", 2, b"20\n")):
            with self.subTest(mode=mode):
                summary, wire = self.run_c(mode)
                report = self.decoder.decode_l3_icc_trace_window(wire)["report"]
                retained, _, _, _, _ = self.decoder._transport(wire)
                before, after = control_values(), control_values(True)
                after[control] = value
                self.assertEqual(retained["control_before"], control_packet(before))
                self.assertEqual(retained["control_after"], control_packet(after))
                status = report["capture_status"]
                self.assertEqual((status["setup_done"], status["marker_writes"], status["cleanup_done"]),
                                 (1, 18, 1))
                self.assertEqual((status["control_id"], status["stage"]), (control, "control-value"))
                self.assertEqual(summary["subbuf_read_opens"], 2)
                self.assertEqual(summary["buffer_requests"], 1)
                self.assertEqual(summary["trace_reads"], 2)
                self.assertEqual(summary["stats"], [8, 8, 8])
                self.assertFalse(report["capture_complete"])
                self.assertFalse(report["observation_complete"])
                self.assertIn("l3-icc-trace-window:control-value-" + str(control), report["errors"])


class TraceWindowRuntimeTests(unittest.TestCase):
    def setUp(self):
        import mm8013_ktz_consumer
        import l3_icc_trace_window
        import test_native_venus_runtime
        import test_cpufreq_consumer
        self.consumer, self.decoder = mm8013_ktz_consumer, l3_icc_trace_window
        self.runtime_module = test_native_venus_runtime
        self.case = test_native_venus_runtime.NativeVenusRuntimeTests("runTest")
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.root = self.case.root
        self.real_loader = self.consumer.load_guard
        self.copy_decoder()
        self.strict_serial = self.consumer.validate_cpufreq_log(
            test_cpufreq_consumer.serial_fixture(),
            self.consumer.check_cpufreq_dtb(test_cpufreq_consumer.dt_nodes(), test_cpufreq_consumer.strings))
        self.strict_trace = b"\n".join(
            line.replace(b"value 0x1 ", b"value 0x3 ").replace(b"value 0x2 ", b"value 0x3 ")
            if b"qcom-devfreq-fw-performance" in line else line
            for line in test_cpufreq_consumer.trace_fixture().splitlines()) + b"\n"
        with self.assertRaises(ValueError) as failure:
            self.real_strict()
        self.strict_error = str(failure.exception)
        self.assertTrue(self.strict_error.startswith("selected CPU transition lacks the derived L3 request;"))
        self.assertIn('"expected_l3_index":1', self.strict_error.replace(" ", ""))

    def real_strict(self, *args, **kwargs):
        return self.consumer.validate_cpufreq_trace(
            Path("UNUSED_OWNED_TRACE"), self.strict_serial, snapshot=self.strict_trace)

    def copy_decoder(self):
        target = self.consumer.HERE / self.consumer.L3_ICC_TRACE_WINDOW_DECODER
        target.write_bytes((HERE / target.name).read_bytes())
        self.assertEqual(self.consumer.identity(target), self.consumer.L3_ICC_TRACE_WINDOW_SOURCES[target.name])

    def add_selection(self, artifacts, build, case=None):
        case = case or self.case
        build["l3_icc_trace_window_configuration"] = self.consumer.l3_icc_trace_window_configuration(
            True, self.consumer.CPUFREQ_PROFILE, native_venus=True)
        build["l3_icc_trace_window_init"] = dict(build["artifacts"]["init"])
        command = next(row for row in build["commands"] if row["name"] == "compile-init")
        command["argv"].insert(1, "-D" + self.consumer.L3_ICC_TRACE_WINDOW_MACRO + "=1")
        case.save_build(artifacts, build)

    @contextlib.contextmanager
    def instrument(self, owned, *, strict=True, blobs=None, after_decode=None):
        consumer = self.consumer
        owned.args.l3_icc_trace_window = True
        if strict:
            # The original strict algorithm executes on the old authored MMIO
            # fixture; no new observation replaces or relaxes its exception.
            owned.verdict.side_effect = self.real_strict
        wire = wire_capture(blobs, pin=owned.build["icc_kernel_bundle"]["manifest"]["sha256"])
        previous_guest = consumer.subprocess.run.side_effect
        previous_loader = consumer.load_guard
        calls = []
        def guest(argv, stdout, **kwargs):
            try:
                return previous_guest(argv, stdout, **kwargs)
            finally:
                # Even failure-time serial contains a valid trace transport.
                # The production observer must still refuse to borrow that tuple.
                stdout.write(wire.decode("ascii"))
        def loader(name, raw, path):
            if name != "consumer_l3_icc_trace_window":
                return previous_loader(name, raw, path)
            self.assertEqual(path, consumer.HERE / consumer.L3_ICC_TRACE_WINDOW_DECODER)
            self.assertEqual({"bytes": len(raw), "sha256": consumer.sha(raw)},
                             consumer.L3_ICC_TRACE_WINDOW_SOURCES[path.name])
            module = self.real_loader(name, raw, path)
            actual = module.decode_l3_icc_trace_window
            def decode(serial):
                calls.append(serial)
                result = actual(serial)
                if after_decode is not None:
                    after_decode(result, owned)
                return result
            module.decode_l3_icc_trace_window = decode
            return module
        with mock.patch.object(consumer.subprocess, "run", side_effect=guest), \
                mock.patch.object(consumer, "load_guard", side_effect=loader):
            yield SimpleNamespace(owned=owned, calls=calls, wire=wire)

    @contextlib.contextmanager
    def run_case(self, label, *, strict=True, timeout=False, nonzero=False, blobs=None, after_decode=None):
        with self.case.run_fixture(label, strict=strict, timeout=timeout, nonzero=nonzero) as owned:
            self.add_selection(owned.args.artifacts, owned.build)
            with self.instrument(owned, strict=strict, blobs=blobs, after_decode=after_decode) as result:
                yield result

    def run_record(self, owned):
        error = None
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                self.consumer.run_guest(owned.args)
            except ValueError as exc:
                error = str(exc)
        report = json.loads((owned.args.output / "run.json").read_bytes(),
                            object_pairs_hook=self.consumer.unique_json_fields)
        return report, error

    @contextlib.contextmanager
    def build_boundary(self):
        import test_native_venus_firmware_build
        helper = test_native_venus_firmware_build.NativeVenusFirmwareBuildTests("runTest")
        helper.case = self.case
        with helper.compiler_boundary() as commands:
            yield commands

    def test_selector_is_strict_boolean_and_default_off_does_not_read_decoder_or_emit_fields(self):
        consumer = self.consumer
        with mock.patch.object(consumer, "l3_icc_trace_window_capture",
                               side_effect=AssertionError("off must not read new sources")):
            self.assertIsNone(consumer.l3_icc_trace_window_configuration(
                False, consumer.PROFILE, native_venus=False))
            self.assertIsNone(consumer.bind_l3_icc_trace_window(
                False, consumer.PROFILE, {}, self.root / "missing", native_venus=False))
            for field in consumer.L3_ICC_TRACE_WINDOW_FIELDS:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    consumer.bind_l3_icc_trace_window(
                        False, consumer.PROFILE, {field: None}, self.root / "missing", native_venus=False)
            with self.build_boundary():
                consumer.build(self.case.build_args(output=self.root / "default-off"))
        build = json.loads((self.root / "default-off/build.json").read_bytes())
        self.assertFalse(set(consumer.L3_ICC_TRACE_WINDOW_FIELDS).intersection(build))
        commands = [row for row in build["commands"] if row["name"] == "compile-init"]
        self.assertEqual(len(commands), 1)
        self.assertFalse(any(consumer.L3_ICC_TRACE_WINDOW_MACRO in word for word in commands[0]["argv"]))
        for value in (None, 0, 1, "", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                consumer.l3_icc_trace_window_configuration(value, consumer.CPUFREQ_PROFILE, native_venus=True)
        for profile, selected in ((consumer.PROFILE, True), (consumer.CPUFREQ_PROFILE, False),
                                  (consumer.CPUFREQ_PROFILE, 1)):
            with self.assertRaises(ValueError):
                consumer.l3_icc_trace_window_configuration(True, profile, native_venus=selected)
        for value in ("-D" + consumer.L3_ICC_TRACE_WINDOW_MACRO + "=1",
                      "-D" + consumer.L3_ICC_TRACE_WINDOW_MACRO + "=0",
                      "-U" + consumer.L3_ICC_TRACE_WINDOW_MACRO):
            with self.assertRaises(ValueError):
                consumer.build(self.case.build_args(cc_arg=[value]))

    def test_actual_build_and_full_checker_bind_one_macro_same_n32_and_selected_archive(self):
        consumer = self.consumer
        args = self.case.build_args(output=self.root / "trace-built", l3_icc_trace_window=True)
        with self.build_boundary():
            consumer.build(args)
        build = json.loads((args.output / "build.json").read_bytes())
        self.assertTrue(build["build_completed"])
        self.assertEqual(build["native_venus_plan"]["selected_module_count"], 32)
        self.assertEqual(build["l3_icc_trace_window_init"], build["artifacts"]["init"])
        self.assertEqual(build["l3_icc_trace_window_configuration"]["source_identities"],
                         consumer.L3_ICC_TRACE_WINDOW_SOURCES)
        command = next(row for row in build["commands"] if row["name"] == "compile-init")
        self.assertEqual([word for word in command["argv"] if consumer.L3_ICC_TRACE_WINDOW_MACRO in word],
                         ["-D" + consumer.L3_ICC_TRACE_WINDOW_MACRO + "=1"])
        self.assertEqual(set(build["artifacts"]),
                         {"Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb"})
        self.case.payload(args.output, build, l3_icc_trace_window=True)
        for mutate in ("off", "missing-macro", "duplicate-macro", "count", "init"):
            bad = copy.deepcopy(build)
            if mutate == "missing-macro":
                next(row for row in bad["commands"] if row["name"] == "compile-init")["argv"].remove(
                    "-D" + consumer.L3_ICC_TRACE_WINDOW_MACRO + "=1")
            elif mutate == "duplicate-macro":
                next(row for row in bad["commands"] if row["name"] == "compile-init")["argv"].insert(
                    1, "-D" + consumer.L3_ICC_TRACE_WINDOW_MACRO + "=1")
            elif mutate == "count":
                bad["native_venus_plan"]["selected_module_count"] = 31
            elif mutate == "init":
                bad["l3_icc_trace_window_init"]["sha256"] = "0" * 64
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                self.case.payload(args.output, bad, l3_icc_trace_window=mutate != "off")
        with mock.patch.object(consumer, "l3_icc_trace_window_capture", wraps=consumer.l3_icc_trace_window_capture):
            captured = consumer.l3_icc_trace_window_capture(args.output, build)
        consumer.verify_l3_icc_trace_window_capture(captured, artifacts=args.output, build_record=build)
        build["owned_unpublished_field"] = 1
        with self.assertRaisesRegex(ValueError, "build record"):
            consumer.verify_l3_icc_trace_window_capture(captured, artifacts=args.output, build_record=build)

    def test_actual_run_keeps_real_strict_failure_and_retains_only_the_normal_tuple(self):
        for strict in (True, False):
            with self.subTest(strict=strict), self.run_case("normal-" + str(strict), strict=strict) as case:
                record, error = self.run_record(case.owned)
                self.assertEqual(error, self.strict_error if strict else None)
                if strict:
                    self.assertEqual(record["error"], self.strict_error)
                    self.assertFalse(record["guest_checks_completed"])
                else:
                    self.assertTrue(record["guest_checks_completed"])
                result = record["l3_icc_trace_window_result"]
                self.assertTrue(result["diagnostic_available"])
                self.assertTrue(result["verification_completed"])
                self.assertTrue(result["retained_inputs_verified"])
                self.assertTrue(result["retained_serial_verified"])
                self.assertTrue(result["retained_outputs_verified"])
                self.assertEqual(len(case.calls), 1)
                serial = (case.owned.args.output / "serial.log").read_bytes()
                self.assertEqual(case.calls[0], serial)
                self.assertEqual((case.owned.args.output / self.consumer.L3_ICC_TRACE_WINDOW_WIRE).read_bytes(), case.wire)
                self.assertEqual((case.owned.args.output / self.consumer.L3_ICC_TRACE_WINDOW_TRACE).read_bytes(),
                                 capture_blobs()["trace"])
                self.assertFalse(result["qualified"])
                self.assertFalse(result["icc_causality_proven"])
                self.assertFalse(result["strict_l3_qualified"])
                self.case.assert_seven_closed(case.owned.args)

    def test_failure_time_valid_wire_is_never_borrowed_and_old_error_has_priority(self):
        for kind in ("timeout", "nonzero"):
            with self.subTest(kind=kind), self.run_case(
                    "early-" + kind, timeout=kind == "timeout", nonzero=kind == "nonzero") as case:
                record, error = self.run_record(case.owned)
                self.assertTrue(error)
                self.assertEqual(error, record["error"])
                self.assertIn("deadline" if kind == "timeout" else "QEMU exited", error)
                self.assertEqual(case.calls, [])
                self.assertEqual(record["l3_icc_trace_window_result"]["error"]["code"],
                                 "original-normal-runtime-serial-unavailable")
                self.assertIn(case.wire, (case.owned.args.output / "serial.log").read_bytes())
                self.assertFalse((case.owned.args.output / self.consumer.L3_ICC_TRACE_WINDOW_WIRE).exists())
                self.assertEqual(case.owned.verdict.call_count, 0)
                self.case.assert_seven_closed(case.owned.args)

    def test_unavailable_selected_observation_only_changes_an_old_success(self):
        blobs = capture_blobs()
        blobs["format_bw_before"] = blobs["format_bw_before"].replace(b"offset:4;", b"offset:5;")
        blobs["format_bw_after"] = blobs["format_bw_before"]
        for strict in (True, False):
            with self.subTest(strict=strict), self.run_case(
                    "unavailable-" + str(strict), strict=strict, blobs=blobs) as case:
                record, error = self.run_record(case.owned)
                expected = (self.strict_error if strict else
                            "selected L3 ICC trace-window observation is unavailable or incomplete")
                self.assertEqual(error, expected)
                self.assertEqual(record["error"], expected)
                self.assertFalse(record["guest_checks_completed"])
                result = record["l3_icc_trace_window_result"]
                self.assertTrue(result["diagnostic_available"])
                self.assertTrue(result["retained_outputs_verified"])
                self.assertFalse(result["verification_completed"])
                self.assertFalse(result["observation"]["event_schema_verified"])
                self.assertEqual(len(case.calls), 1)

    def test_late_helper_or_serial_inode_change_fails_retention_without_replacing_strict(self):
        consumer = self.consumer
        for cut in ("helper", "serial"):
            for strict in (True, False):
                with self.subTest(cut=cut, strict=strict):
                    source_path = consumer.HERE / consumer.L3_ICC_TRACE_WINDOW_DECODER
                    source_raw = source_path.read_bytes()
                    def serial_replacement(decoded, owned):
                        path = owned.args.output / "serial.log"
                        replacement = path.with_name("owned-replacement")
                        replacement.write_bytes(path.read_bytes())
                        replacement.replace(path)
                    try:
                        with self.run_case("late-" + cut + str(strict), strict=strict,
                                after_decode=serial_replacement if cut == "serial" else None) as case:
                            previous = consumer.retain_native_venus
                            calls = []
                            def after_old(*args, **kwargs):
                                result = previous(*args, **kwargs)
                                calls.append(result)
                                if cut == "helper" and len(calls) == (1 if strict else 2):
                                    source_path.write_bytes(source_raw + b"# owned late mutation\n")
                                return result
                            with mock.patch.object(consumer, "retain_native_venus", side_effect=after_old):
                                record, error = self.run_record(case.owned)
                            self.assertEqual(error, self.strict_error if strict else
                                "selected L3 ICC trace-window observation is unavailable or incomplete")
                            self.assertFalse(record["l3_icc_trace_window_result"]["verification_completed"])
                            self.assertIn("retention-rejected",
                                          record["l3_icc_trace_window_result"]["error"]["code"])
                            self.assertEqual(len(case.calls), 0 if cut == "helper" else 1)
                    finally:
                        source_path.write_bytes(source_raw)

    def test_real_decode_precedes_pretty_budget_gate_and_final_output_comparison(self):
        consumer = self.consumer
        for cut in ("pretty-budget", "earlier-output", "earlier-output-link"):
            with self.subTest(cut=cut):
                def enlarge(decoded, owned):
                    self.assertTrue(decoded["report"]["observation_complete"])
                    decoded["report"]["owned_extra"] = [{"small": 1}] * 10000
                with self.run_case("late-" + cut, after_decode=enlarge if cut == "pretty-budget" else None) as case:
                    previous = consumer._l3_icc_trace_window_read
                    changed = []
                    def captured(path, maximum, *, wanted=None, normal_serial=False):
                        result = previous(path, maximum, wanted=wanted, normal_serial=normal_serial)
                        if (cut.startswith("earlier-output") and
                                path == case.owned.args.output / consumer.L3_ICC_TRACE_WINDOW_TRACE and not changed):
                            target = path.with_name(consumer.L3_ICC_TRACE_WINDOW_WIRE)
                            if cut == "earlier-output-link":
                                os.link(target, target.with_name("owned-late-output-link"))
                            else:
                                target.write_bytes(target.read_bytes() + b"owned late append\n")
                            changed.append(True)
                        return result
                    with mock.patch.object(consumer, "_l3_icc_trace_window_read", side_effect=captured):
                        record, error = self.run_record(case.owned)
                    self.assertEqual(error, self.strict_error)
                    self.assertEqual(len(case.calls), 1)
                    result = record["l3_icc_trace_window_result"]
                    self.assertFalse(result["verification_completed"])
                    self.assertLessEqual(len(consumer._l3_icc_trace_window_report_bound(result)), 128 * 1024)
                    if cut == "pretty-budget":
                        self.assertIn("pretty report", result["error"]["detail"])
                        self.assertNotIn("owned_extra", json.dumps(result))
                        self.assertFalse((case.owned.args.output / consumer.L3_ICC_TRACE_WINDOW_WIRE).exists())
                    else:
                        self.assertEqual(changed, [True])

    def test_firmware_on_keeps_real_archive_admission_verifier_and_runtime_retention(self):
        import test_native_venus_firmware_runtime
        firmware = test_native_venus_firmware_runtime.NativeVenusFirmwareRuntimeTests("runTest")
        firmware.setUp()
        try:
            self.copy_decoder()
            consumer = self.consumer
            directory = firmware.directory("trace-window")
            args = firmware.case.build_args(output=firmware.root / "trace-firmware-built",
                l3_icc_trace_window=True, **firmware.options(directory))
            with firmware.private_continuation():
                with firmware.builder.compiler_boundary():
                    consumer.build(args)
                build = firmware.read_build(args.output)
                with firmware.payload_boundary():
                    consumer.check_cpufreq_runtime_payloads(
                        args.output, build, firmware.case.pin, **self.runtime_module.OPTIONS,
                        l3_icc_trace_window=True, **firmware.options(directory))
                    verified = consumer.verify_native_venus_firmware_runtime_inputs(
                        args.output, build, firmware.case.pin, native_videocc=True,
                        l3_icc_trace_window=True, **firmware.options(directory))
                self.assertTrue(verified["verification_completed"])
                self.assertEqual(verified["selected_gzip"], build["artifacts"]["initramfs.cpio.gz"])
                self.assertNotEqual(verified["selected_gzip"], verified["selected_newc"])
                with firmware.run_case("trace-firmware-run") as (owned, selected):
                    self.add_selection(owned.args.artifacts, owned.build, firmware.case)
                    with self.instrument(owned) as case:
                        record, error = self.run_record(owned)
                        self.assertEqual(error, self.strict_error)
                        self.assertTrue(record["native_venus_firmware_retention"]["verification_completed"])
                        self.assertTrue(record["l3_icc_trace_window_result"]["verification_completed"])
                        self.assertEqual(len(case.calls), 1)
                        self.assertEqual(record["native_venus_firmware_inputs"]["archive_identity"],
                                         owned.build["native_venus_firmware_inputs"]["archive_identity"])
                        firmware.case.assert_seven_closed(owned.args)
        finally:
            firmware.doCleanups()


    def test_independent_bridge_baseline_passes_the_explicit_trace_selector(self):
        import test_native_venus_firmware_runtime
        import test_native_venus_firmware_build
        firmware = test_native_venus_firmware_runtime.NativeVenusFirmwareRuntimeTests("runTest")
        firmware.setUp()
        try:
            self.copy_decoder()
            bridge = test_native_venus_firmware_build.bridge
            directory = firmware.directory("independent-trace")
            args = firmware.case.build_args(output=firmware.root / "independent-selected",
                                            l3_icc_trace_window=True)
            completed = []
            baseline = bridge._baseline
            def checked(*values, **options):
                result = baseline(*values, **options)
                completed.append((options, result))
                return result
            # Public fixed admission still rejects synthetic firmware. Its
            # completed baseline proves the selector reached the real checker.
            with firmware.builder.compiler_boundary(), mock.patch.object(bridge, "_baseline", side_effect=checked):
                with self.assertRaises(ValueError):
                    bridge.build_native_venus_firmware(args, firmware_directory=directory)
            self.assertEqual(len(completed), 1)
            self.assertIs(completed[0][0]["l3_icc_trace_window"], True)
            build = firmware.read_build(args.output / "baseline")
            self.assertIn("l3_icc_trace_window_configuration", build)
            with firmware.payload_boundary():
                with self.assertRaisesRegex(ValueError, "explicit selection"):
                    baseline(args.output / "baseline", firmware.case.pin, None)
                baseline(args.output / "baseline", firmware.case.pin, None, l3_icc_trace_window=True)
        finally:
            firmware.doCleanups()


    def test_preexisting_hardlinks_are_rejected_for_every_new_capture_role(self):
        consumer = self.consumer
        artifacts = self.root / "hardlink-inputs"
        build, _ = self.case.owned_build(artifacts)
        self.add_selection(artifacts, build)
        paths = [consumer.HERE / name for name in consumer.L3_ICC_TRACE_WINDOW_SOURCES]
        paths += [artifacts / name for name in ("init", "build.json", "initramfs.cpio.gz")]
        for number, path in enumerate(paths):
            alias = self.root / ("owned-input-alias-" + str(number))
            os.link(path, alias)
            try:
                with self.subTest(path=path.name), self.assertRaisesRegex(ValueError, "single-link"):
                    consumer.l3_icc_trace_window_capture(artifacts, build)
            finally:
                alias.unlink()
        capture = consumer.l3_icc_trace_window_capture(artifacts, build)
        self.assertEqual(len(capture), 5)
        self.assertTrue(all(value["stat"]["st_nlink"] == 1 for value in capture.values()))
        for name in ("serial.log", consumer.L3_ICC_TRACE_WINDOW_WIRE, consumer.L3_ICC_TRACE_WINDOW_TRACE):
            path, alias = self.root / name, self.root / (name + "-alias")
            path.write_bytes(b"owned\n")
            os.link(path, alias)
            try:
                with self.subTest(path=name), self.assertRaisesRegex(ValueError, "single-link"):
                    if name == "serial.log":
                        consumer.l3_icc_trace_window_serial_capture(path, b"owned\n")
                    else:
                        consumer._l3_icc_trace_window_read(path, 128 * 1024,
                            wanted={"bytes": 6, "sha256": consumer.sha(b"owned\n")})
            finally:
                alias.unlink()

    def test_late_selected_archive_bytes_inode_and_links_and_serial_links_fail_the_final_gate(self):
        consumer = self.consumer
        for cut in ("archive-bytes", "archive-inode", "archive-link", "serial-link", "source-link"):
            strict = cut != "archive-inode"
            link = None
            def change_after_real_decode(decoded, owned):
                nonlocal link
                self.assertTrue(decoded["report"]["observation_complete"])
                path = (owned.args.output / "serial.log" if cut == "serial-link" else
                        consumer.HERE / consumer.L3_ICC_TRACE_WINDOW_DECODER if cut == "source-link" else
                        owned.args.artifacts / "initramfs.cpio.gz")
                if cut == "archive-bytes":
                    path.write_bytes(path.read_bytes() + b"owned post-decoder archive change\n")
                elif cut == "archive-inode":
                    replacement = path.with_name("owned-selected-replacement")
                    replacement.write_bytes(path.read_bytes())
                    replacement.replace(path)
                else:
                    link = self.root / ("owned-runtime-" + cut)
                    os.link(path, link)
            try:
                with self.subTest(cut=cut), self.run_case(
                        "late-selected-" + cut, strict=strict, after_decode=change_after_real_decode) as case:
                    record, error = self.run_record(case.owned)
                    self.assertEqual(error, self.strict_error if strict else
                        "selected L3 ICC trace-window observation is unavailable or incomplete")
                    self.assertEqual(len(case.calls), 1)
                    result = record["l3_icc_trace_window_result"]
                    self.assertFalse(result["verification_completed"])
                    self.assertFalse(result["retained_inputs_verified"])
                    self.assertIn("retention-rejected", result["error"]["code"])
                    self.assertFalse(record["guest_checks_completed"])
            finally:
                if link is not None:
                    link.unlink()


    def test_normal_serial_receipt_names_its_original_fd_and_new_link_failure_does_not_preempt_strict(self):
        consumer = self.consumer
        for cut in ("replace-after-original-read", "hardlink-at-original-read"):
            link = self.root / ("owned-initial-" + cut)
            seen = []
            try:
                with self.subTest(cut=cut), self.run_case("initial-serial-" + cut) as case:
                    previous = consumer._l3_icc_trace_window_read
                    def read(path, maximum, *, wanted=None, normal_serial=False):
                        if normal_serial and cut == "hardlink-at-original-read":
                            os.link(path, link)
                        value = previous(path, maximum, wanted=wanted, normal_serial=normal_serial)
                        if normal_serial:
                            seen.append(copy.deepcopy(value[1]))
                            if cut == "replace-after-original-read":
                                replacement = path.with_name("owned-after-original")
                                replacement.write_bytes(value[0])
                                replacement.replace(path)
                        return value
                    with mock.patch.object(consumer, "_l3_icc_trace_window_read", side_effect=read):
                        record, error = self.run_record(case.owned)
                    self.assertEqual(error, self.strict_error)
                    self.assertEqual(case.owned.verdict.call_count, 1)
                    self.assertEqual(len(seen), 1)
                    result = record["l3_icc_trace_window_result"]
                    self.assertEqual(result["serial_capture"], seen[0])
                    self.assertFalse(result["verification_completed"])
                    self.assertEqual(case.calls, [])
                    if cut == "replace-after-original-read":
                        self.assertNotEqual(seen[0]["stat"]["st_ino"],
                                            (case.owned.args.output / "serial.log").stat().st_ino)
                    else:
                        self.assertEqual(seen[0]["stat"]["st_nlink"], 2)
                        self.assertIn("capture_error", seen[0])
            finally:
                if link.exists():
                    link.unlink()



class TraceWindowCompileTests(unittest.TestCase):
    def test_complete_n32_parent_default_explicit_off_equal_and_on_compiles(self):
        import struct
        import mm8013_ktz_consumer as consumer
        import test_native_venus_runtime as runtime
        compiler = shutil.which("aarch64-linux-gnu-gcc")
        self.assertIsNotNone(compiler, "AArch64 compiler is required, never skipped")
        source_raw = (HERE / INIT_NAME).read_bytes()
        source = source_raw.decode("utf-8")
        baseline = project_trace_window_source(source)
        tracked = {name: (HERE / name).read_bytes() for name in
                   (INIT_NAME, "mm8013_ktz_consumer.py", "l3_icc_trace_window.py", Path(__file__).name)}
        with tempfile.TemporaryDirectory(prefix="tb371fc-l3-trace-full-c-") as temporary:
            root = Path(temporary)
            bundle = root / "authored-N32"
            manifest, pin = runtime.make_bundle(bundle)
            plan = consumer.native_venus_root_plan(manifest, pin)
            self.assertEqual(plan["selected_module_count"], 32)
            probe = consumer.native_qbw_elf(runtime.native.dummy_elf())
            compiled = consumer.native_venus_compile_headers(manifest, plan, pin, probe)
            headers = compiled["headers"]
            self.assertEqual(set(headers), {"usb-module-plan.h", "native-qce-bwmon-plan.h",
                                            "native-mdss-plan.h", "native-venus-plan.h"})
            for name, raw in headers.items():
                (root / name).write_bytes(raw)
            definitions = [
                "-DCONSUMER_PDC_LEGACY=1", "-DCONSUMER_LLCC_REFERENCE=1",
                "-DCONSUMER_ADC5_MULTI_EVENTS=1", "-DCONSUMER_ADC5_28_INVENTORY=1",
                "-DCONSUMER_TSENS_REFERENCE=1", "-DCONSUMER_CPUFREQ_REFERENCE=1",
                "-DCONSUMER_UFS_REFERENCE=1", "-DCONSUMER_USB_REFERENCE=1",
                "-DCONSUMER_NATIVE_QCE_BWMON=1", "-DCONSUMER_NATIVE_MDSS=1",
                "-DCONSUMER_L3_ICC_MEMORY_EXTRACT=1", "-DCONSUMER_NATIVE_VENUS=1",
                *[word for name in headers for word in ("-include", str(root / name))],
                "-DCONSUMER_TSENS_REFERENCE_VERSION=0x20030000",
                "-DCONSUMER_TSENS_REFERENCE_TEMPERATURE=25000",
                "-DCONSUMER_TSENS_REFERENCE_BOOT_MASK=0xffff",
                '-DCONSUMER_PROFILE="' + consumer.CPUFREQ_PROFILE + '"',
                '-DCONSUMER_MODEL="' + consumer.CPUFREQ_MODEL + '"',
            ]
            compiler_options = [
                "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fno-builtin",
                "-fno-stack-protector", "-fno-pie", "-nostdlib", "-static", "-no-pie",
                "-Wl,--build-id=none", "-Wl,-e,_start",
            ]
            binaries, preprocess, captures = {}, {}, {}
            for label, text, flags in (
                    ("parent", baseline, []), ("default", source, []),
                    ("explicit-off", source, ["-DCONSUMER_L3_ICC_TRACE_WINDOW=0"]),
                    ("selected", source, ["-DCONSUMER_L3_ICC_TRACE_WINDOW=1"])):
                target = root / label
                target.mkdir()
                cpath, elf = target / INIT_NAME, target / "init"
                cpath.write_text(text)
                # Same basename keeps ELF STT_FILE identical for the byte proof.
                result = subprocess.run([compiler, *definitions, *compiler_options, *flags,
                                         str(cpath), "-o", str(elf)],
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr[-8192:])
                raw = elf.read_bytes()
                consumer.native_qbw_elf(raw)
                self.assertEqual(raw[:7], b"\x7fELF\x02\x01\x01")
                entry, phoff = struct.unpack_from("<QQ", raw, 24)
                phentsize, phnum = struct.unpack_from("<HH", raw, 54)
                self.assertEqual(phentsize, 56)
                self.assertGreater(phnum, 0)
                self.assertLessEqual(phnum, 64)
                self.assertLessEqual(phoff + phnum * phentsize, len(raw))
                mapped = False
                for i in range(phnum):
                    kind, flags_word, offset, vaddr, paddr, filesz, memsz, alignment = struct.unpack_from(
                        "<IIQQQQQQ", raw, phoff + i * phentsize)
                    self.assertNotIn(kind, (2, 3), "no dynamic table or interpreter")
                    if kind == 1:
                        self.assertLessEqual(filesz, memsz)
                        self.assertLessEqual(offset + filesz, len(raw))
                        mapped |= bool(flags_word & 1 and vaddr <= entry < vaddr + filesz)
                self.assertTrue(mapped, "entry must belong to a file-backed executable load segment")
                self.assertEqual(cpath.read_text(), text)
                binaries[label] = raw
                captures[label] = consumer.native_qbw_snapshot(elf, consumer.native_qbw_elf(raw))
                if label != "selected":
                    pp = subprocess.run([compiler, *definitions, *flags, "-std=c11", "-ffreestanding",
                                         "-fno-builtin", "-E", "-P", str(cpath)],
                                        capture_output=True, text=True, timeout=120)
                    self.assertEqual(pp.returncode, 0, pp.stderr[-8192:])
                    preprocess[label] = pp.stdout
            self.assertEqual(preprocess["parent"], preprocess["default"])
            self.assertEqual(preprocess["parent"], preprocess["explicit-off"])
            self.assertEqual(binaries["parent"], binaries["default"])
            self.assertEqual(binaries["parent"], binaries["explicit-off"])
            self.assertNotEqual(binaries["default"], binaries["selected"])
            self.assertNotIn(b"TB371FC_L3_ICC_TRACE_WINDOW_V1 ", binaries["default"])
            self.assertIn(b"TB371FC_L3_ICC_TRACE_WINDOW_V1 ", binaries["selected"])
            for flags in (["-DCONSUMER_L3_ICC_TRACE_WINDOW=2"],
                          ["-DCONSUMER_L3_ICC_TRACE_WINDOW=1", "-UCONSUMER_NATIVE_VENUS",
                           "-DCONSUMER_NATIVE_VENUS=0"]):
                rejected = subprocess.run([compiler, *definitions, *flags, "-E", "-P",
                                          str(root / "selected" / INIT_NAME)],
                                         capture_output=True, text=True, timeout=120)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn("L3 ICC trace window", rejected.stderr)
            for name, raw in headers.items():
                self.assertEqual((root / name).read_bytes(), raw)
            for name, raw in tracked.items():
                self.assertEqual((HERE / name).read_bytes(), raw)
            for name, raw in binaries.items():
                self.assertEqual(consumer.native_qbw_snapshot(root / name / "init",
                                 consumer.native_qbw_elf(raw)), captures[name])
            report = {
                "schema": "tb371fc-l3-icc-trace-window-compile-v1",
                "parent_source": {"bytes": PARENT_C[0], "sha256": PARENT_C[1]},
                "candidate_source": {"bytes": TRACE_C[0], "sha256": TRACE_C[1]},
                "source_inputs": {name: {"bytes": len(raw), "sha256": digest(raw)}
                                  for name, raw in tracked.items()},
                "headers": {name: {"bytes": len(raw), "sha256": digest(raw)} for name, raw in headers.items()},
                "elf": {name: {"bytes": len(raw), "sha256": digest(raw)} for name, raw in binaries.items()},
                "full_n32_four_header_cohort": True, "default_off_preprocessed_equal": True,
                "default_off_elf_equal": True, "explicit_off_elf_equal": True,
                "source_headers_and_elf_retained": True, "aarch64_executed": False,
                "tracefs_availability_proven": False, "real_bundle_qualified": False,
                "guest_or_device_qualified": False, "icc_causality_proven": False,
            }
            encoded = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii")
            self.assertLessEqual(len(encoded), 128 * 1024)
            print("TB371FC_L3_ICC_TRACE_WINDOW_COMPILE_V1 " + json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
