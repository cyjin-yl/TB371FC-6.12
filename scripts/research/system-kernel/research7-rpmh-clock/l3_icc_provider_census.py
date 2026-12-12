# SPDX-License-Identifier: GPL-2.0-only
"""Pure, finite decoder for the post-extraction ICC provider census.

Contract: mm8013_ktz_consumer_init.c at
7079d6e173cd2b4d06dba04d29eb0e593856b487 (154686 bytes,
d5e8ff4633837b499376ecd179ccba22c8b18d20646742884b7c1ca8244b7342).
Accept retained serial bytes only. No file, device, process or runtime APIs are
used. The complete serial input is scanned through EOF, including after END.
Unrelated serial lines follow the existing memory transport's physical-LF rules.

This verifies encoded observations and their internal consistency. It cannot
re-read sysfs, authenticate a producer, infer a completed probe or sync callback,
associate the census with seq0, or turn missing attributes into zero.
"""
import hashlib
import json
import re

MARKER = b"TB371FC_L3_ICC_CENSUS_V1"
SERIAL_LIMIT = 64 * 1024 * 1024
PHYSICAL_LINE_LIMIT = 1000000
PHYSICAL_RECORD_LIMIT = 1024
WIRE_LIMIT = 960
PROTOCOL_LIMIT = 128 * 1024
REPORT_LIMIT = 128 * 1024
RECORD_LIMIT = 165
TARGET_LIMIT = 14
LINK_LIMIT = 128
SAMPLE_LIMIT = 16
DIRECTORY_ENTRY_LIMIT = 64 * (4096 // 24)
I64_MIN, I64_MAX = -(2**63), 2**63 - 1
U32_MAX = 2**32 - 1
UNREAD = -125
OF_ROOT = "/sys/firmware/devicetree/base"
DRIVER_ROOT = "/sys/bus/platform/drivers/"
DEVLINK_ROOT = "/sys/devices/virtual/devlink/"
OF_NODES = (
    "/interconnect-qup-virt", "/soc@0/interconnect@1500000",
    "/soc@0/interconnect@1620000", "/soc@0/interconnect@163d000",
    "/soc@0/interconnect@16e0000", "/soc@0/interconnect@1700000",
    "/soc@0/interconnect@1733000", "/soc@0/interconnect@1740000",
    "/soc@0/interconnect@90c0000", "/soc@0/interconnect@9100000",
    "/soc@0/interconnect@9990000", "/soc@0/interconnect@18590000",
    "/soc@0/video-codec@aa00000", "/soc@0/clock-controller@abf0000",
)
DRIVERS = ("qnoc-sm8250",) * 11 + ("osm-l3", "qcom-venus", "sm8250-videocc")
STATUS_TOKENS = ("not tracked\n", "dormant\n", "available\n", "consumer probing\n",
                 "active\n", "supplier unbinding\n", "unknown\n")
REMOVE_TOKENS = ("never\n", "consumer unbind\n", "supplier unbind\n")
BINARY_TOKENS = ("0\n", "1\n")
STATUS_KEYS = ("status_not_tracked", "status_dormant", "status_available", "status_probing",
               "status_active", "status_unbinding", "status_unknown", "status_unparsed")
SCOPE_KEYS = ("atomic_snapshot", "managed_flag_observed", "state_callback_proven",
              "icc_global_synced_observed", "pending_set_complete", "snapshot_time_associated",
              "seq0_associated", "icc_cause_proven", "runtime_qualified", "physical_qualified")
SCHEMAS = {
    "begin": ("targets", "link_limit", "sample_limit", "record_limit", "byte_limit",
              "post_extract_call", "platform_open_rc", "platform_read_rc", "platform_close_rc",
              "platform_eof", "platform_entries", "platform_errors"),
    "node": ("index", "matches", "expected_of", "expected_driver", "of_before_matches",
             "of_after_matches", "of_link_equal", "driver_before_matches", "driver_after_matches",
             "driver_link_equal", "link_open_rc", "link_read_rc", "link_close_rc", "link_eof",
             "link_entries", "link_references", "link_errors"),
    "node_attributes": ("index", "state_before_rc", "state_before", "state_after_rc", "state_after",
                        "waiting_before_rc", "waiting_before", "waiting_after_rc", "waiting_after"),
    "node_path": ("index", "kind", "rc", "path"),
    "links": ("unique", "limit_hit", *STATUS_KEYS, "attribute_errors", "endpoint_errors",
              "relation_errors", "nonactive", "samples", "omitted"),
    "link_sample": ("index", "origin_supplier_mask", "origin_consumer_mask", "relation_errors",
                    "status_rc", "status", "sync_only_rc", "sync_only", "runtime_pm_rc",
                    "runtime_pm", "auto_remove_rc", "auto_remove"),
    "link_path": ("index", "kind", "rc", "path"),
    "end": ("records", "collection_finished", *SCOPE_KEYS),
}
TEXT_FIELDS = {"kind", "path", "expected_of", "expected_driver"}
SIGNED_VALUES = {"state_before", "state_after", "waiting_before", "waiting_after",
                 "status", "sync_only", "runtime_pm", "auto_remove"}
PRINTK_PREFIX = rb"(?:<[0-7]>)?(?:\[[ ]{0,12}[0-9]{1,10}\.[0-9]{1,9}\] )?"
RECORD = re.compile(PRINTK_PREFIX + re.escape(MARKER) + rb" (.+)")
INTEGER = re.compile(r"(?:0|-?[1-9][0-9]{0,19})\Z")


def _identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


class CensusError(ValueError):
    """Closed labels and byte identities; never raw serial, paths or values."""
    def __init__(self, code, row=None):
        self.details = {"code": code}
        if row is not None:
            self.details["physical_lf"] = row["identity"]["physical_lf"]
            self.details["record_identity"] = _identity(row["wire"])
        super().__init__(code)


def _need(condition, code, row=None):
    if not condition:
        raise CensusError(code, row)


def _physical_lines(raw):
    at, line = 0, 0
    while at < len(raw):
        end = raw.find(b"\n", at)
        end = len(raw) if end < 0 else end + 1
        line += 1
        yield line, raw[at:end]
        at = end


def _parse_fields(body, row):
    parts = body.decode("ascii").split(" ")
    pairs = [part.split("=") for part in parts]
    _need(all(len(pair) == 2 and pair[0] and pair[1] for pair in pairs),
          "census-field-format", row)
    _need(pairs[0][0] == "record" and pairs[0][1] in SCHEMAS,
          "census-record-kind", row)
    kind = pairs[0][1]
    _need(tuple(pair[0] for pair in pairs) == ("record", *SCHEMAS[kind]),
          "census-field-set-or-order", row)
    fields = {"record": kind}
    for name, value in pairs[1:]:
        if name in TEXT_FIELDS:
            _need(len(value) <= 511, "census-token-budget", row)
            fields[name] = value
            continue
        _need(INTEGER.fullmatch(value) is not None, "census-integer-format", row)
        number = int(value)
        if name == "rc" or name.endswith("_rc") or name in SIGNED_VALUES:
            _need(I64_MIN <= number <= I64_MAX, "census-signed-range", row)
        else:
            _need(0 <= number <= U32_MAX, "census-unsigned-range", row)
        fields[name] = number
    return fields


def _scan(raw):
    _need(type(raw) is bytes and len(raw) <= SERIAL_LIMIT, "census-serial-budget")
    rows, physical, protocol_bytes, tail_cr, largest, ended = [], 0, 0, 0, 0, False
    for number, wire in _physical_lines(raw):
        physical = number
        _need(number <= PHYSICAL_LINE_LIMIT, "census-physical-line-budget")
        if MARKER not in wire:
            continue
        row = {"identity": {"physical_lf": number, **_identity(wire)}, "wire": wire}
        _need(not ended, "census-record-after-end", row)
        _need(len(rows) < RECORD_LIMIT, "census-record-budget", row)
        _need(len(wire) <= PHYSICAL_RECORD_LIMIT and wire.endswith(b"\n"),
              "census-physical-record", row)
        body = wire[:-1]
        if body.endswith(b"\r"):
            body = body[:-1]
            tail_cr += 1
        _need(wire.count(MARKER) == 1 and all(32 <= byte < 127 for byte in body),
              "census-record-ascii", row)
        match = RECORD.fullmatch(body)
        _need(match is not None, "census-record-prefix", row)
        size = len(MARKER) + 1 + len(match[1]) + 1
        _need(size <= WIRE_LIMIT, "census-wire-budget", row)
        protocol_bytes += size
        _need(protocol_bytes <= PROTOCOL_LIMIT, "census-total-wire-budget", row)
        largest = max(largest, size)
        row["fields"] = _parse_fields(match[1], row)
        rows.append(row)
        ended = row["fields"]["record"] == "end"
    _need(rows and ended, "census-missing-envelope-or-end")
    return rows, {"physical_lines": physical, "protocol_bytes": protocol_bytes,
                  "largest_wire_record_bytes": largest, "tail_cr_removed_only_for_matching": tail_cr}


def _path(row):
    fields = row["fields"]
    rc, path = fields["rc"], fields["path"]
    _need(rc == 1 or rc < 0, "census-path-return", row)
    if rc == 1:
        _need(path.startswith("/") and (path == "/" or
              (not path.endswith("/") and all(part not in ("", ".", "..")
                                             for part in path[1:].split("/")))),
              "census-path-canonical", row)
    else:
        _need(path == "unavailable", "census-error-path-not-unavailable", row)
    return {"rc": rc, "value": path, "record": row["identity"]}


def _attribute(rc, value, tokens, row, *, unobserved=False):
    _need(I64_MIN <= rc <= 31 and -1 <= value < len(tokens), "census-attribute-range", row)
    if unobserved:
        _need((rc, value) == (UNREAD, -1), "census-unobserved-attribute", row)
        interpretation = "not_observed"
    elif value >= 0:
        _need(rc == len(tokens[value]), "census-attribute-value-length", row)
        interpretation = "parsed_value"
    elif rc == -2:
        interpretation = "missing"
    elif rc < 0:
        interpretation = "unavailable_error"
    else:
        interpretation = "invalid_format"
    return {"rc": rc, "value": value, "interpretation": interpretation}


def _directory(fields, prefix, row, *, references=False, ineligible=False):
    opened, read, closed = (fields[prefix + suffix] for suffix in ("open_rc", "read_rc", "close_rc"))
    eof, entries, errors = (fields[prefix + suffix] for suffix in ("eof", "entries", "errors"))
    refs = fields[prefix + "references"] if references else 0
    _need(opened <= 0 and closed <= 0 and eof in (0, 1) and
          0 <= errors <= entries <= DIRECTORY_ENTRY_LIMIT and 0 <= refs <= entries,
          "census-directory-range", row)
    if opened < 0 or ineligible:
        _need((read, closed, eof, entries, refs, errors) == (UNREAD, UNREAD, 0, 0, 0, 0),
              "census-unopened-directory", row)
        if ineligible:
            _need(opened == UNREAD, "census-ineligible-directory", row)
    else:
        _need(read <= (1 if references else 0) and eof == int(read == 0),
              "census-directory-eof", row)
    return {"open_rc": opened, "read_rc": read, "close_rc": closed, "eof": bool(eof),
            "entries": entries, "references": refs, "errors": errors}


def _payload_fields(row):
    return {key: value for key, value in row["fields"].items() if key != "record"}


def decode_census(raw):
    """Validate one complete census; return a bounded observation-only report."""
    rows, wire_info = _scan(raw)
    at = 0

    def take(kind, index=None, part=None):
        nonlocal at
        _need(at < len(rows), "census-record-order")
        row = rows[at]
        fields = row["fields"]
        _need(fields["record"] == kind and (index is None or fields.get("index") == index) and
              (part is None or fields.get("kind") == part), "census-record-order", row)
        at += 1
        return row

    begin = take("begin")
    b = begin["fields"]
    _need(tuple(b[key] for key in ("targets", "link_limit", "sample_limit", "record_limit",
                                  "byte_limit", "post_extract_call")) == (14, 128, 16, 165, 131072, 1),
          "census-begin-constants", begin)
    platform = _directory(b, "platform_", begin)
    nodes, node_rows, total_matches, cap_nodes = [], [], 0, []
    path_kinds = ("first_match", "of_before", "of_after", "driver_before", "driver_after")
    for index in range(TARGET_LIMIT):
        node_row, attr_row = take("node", index), take("node_attributes", index)
        n, a = node_row["fields"], attr_row["fields"]
        paths = {kind: _path(take("node_path", index, kind)) for kind in path_kinds}
        _need(n["expected_of"] == OF_ROOT + OF_NODES[index] and n["expected_driver"] == DRIVERS[index],
              "census-target-identity", node_row)
        _need(n["matches"] <= platform["entries"], "census-match-count", node_row)
        total_matches += n["matches"]
        first = paths["first_match"]
        if n["matches"]:
            _need(first["rc"] == 1 and first["value"].startswith("/sys/devices/"),
                  "census-first-device-path", node_row)
        else:
            _need(first["rc"] == UNREAD, "census-missing-first-match", node_row)
        unobserved = n["matches"] != 1
        if unobserved:
            _need(all(paths[kind]["rc"] == UNREAD for kind in path_kinds[1:]),
                  "census-ambiguous-node-observed", node_row)
        expected = {}
        for phase in ("before", "after"):
            of, driver = paths["of_" + phase], paths["driver_" + phase]
            expected["of_" + phase + "_matches"] = int(of["rc"] == 1 and of["value"] == n["expected_of"])
            expected["driver_" + phase + "_matches"] = int(
                driver["rc"] == 1 and driver["value"] == DRIVER_ROOT + n["expected_driver"])
        for name in ("of", "driver"):
            before, after = paths[name + "_before"], paths[name + "_after"]
            expected[name + "_link_equal"] = int(before["rc"] == after["rc"] == 1 and
                                                before["value"] == after["value"])
        _need(all(n[key] == value for key, value in expected.items()),
              "census-comparison-bits", node_row)
        state, waiting = {}, {}
        for phase in ("before", "after"):
            state[phase] = _attribute(a["state_" + phase + "_rc"], a["state_" + phase],
                                     BINARY_TOKENS, attr_row, unobserved=unobserved)
            waiting[phase] = _attribute(a["waiting_" + phase + "_rc"], a["waiting_" + phase],
                                       BINARY_TOKENS, attr_row, unobserved=unobserved)
        ineligible = unobserved or not expected["of_before_matches"]
        directory = _directory(n, "link_", node_row, references=True, ineligible=ineligible)
        if directory["read_rc"] == 1:
            cap_nodes.append(index)
        nodes.append({
            "index": index, "producer_match_count": n["matches"], "expected_of": n["expected_of"],
            "expected_driver": n["expected_driver"], "comparison_bits": expected,
            "paths": paths, "state_synced": state, "waiting_for_supplier": waiting,
            "link_directory": directory, "node_record": node_row["identity"],
            "attributes_record": attr_row["identity"],
        })
        node_rows.append(node_row)
    _need(total_matches <= platform["entries"], "census-total-match-count", begin)
    summary_row = take("links")
    s = summary_row["fields"]
    unique, nonactive, samples = s["unique"], s["nonactive"], s["samples"]
    total_refs = sum(node["link_directory"]["references"] for node in nodes)
    total_dir_errors = sum(node["link_directory"]["errors"] for node in nodes)
    _need(0 <= unique <= LINK_LIMIT and s["limit_hit"] in (0, 1) and
          sum(s[key] for key in STATUS_KEYS) == unique and
          nonactive == unique - s["status_active"] and samples == min(nonactive, SAMPLE_LIMIT) and
          s["omitted"] == nonactive - samples and unique <= total_refs,
          "census-link-summary-counts", summary_row)
    _need(s["attribute_errors"] <= 4 * unique and s["endpoint_errors"] <= 2 * unique and
          s["relation_errors"] <= min(total_dir_errors, total_refs),
          "census-link-summary-errors", summary_row)
    _need((len(cap_nodes), s["limit_hit"]) in ((0, 0), (1, 1)),
          "census-link-limit-flag", summary_row)
    if cap_nodes:
        _need(unique == LINK_LIMIT and total_refs >= LINK_LIMIT + 1,
              "census-link-limit-count", summary_row)
        for index in range(cap_nodes[0] + 1, TARGET_LIMIT):
            d = nodes[index]["link_directory"]
            _need((d["open_rc"], d["read_rc"], d["close_rc"], d["entries"], d["references"],
                   d["errors"], d["eof"]) == (UNREAD, UNREAD, UNREAD, 0, 0, 0, False),
                  "census-link-limit-continuation", node_rows[index])
    observed, ids, seen_paths = [], [], set()
    sample_status = [0] * 8
    sample_attributes = sample_endpoints = sample_relations = 0
    for _ in range(samples):
        row = take("link_sample")
        f = row["fields"]
        index = f["index"]
        _need(index < unique and (not ids or index > ids[-1]), "census-sample-index-order", row)
        ids.append(index)
        paths = {kind: _path(take("link_path", index, kind))
                 for kind in ("devlink", "supplier", "consumer")}
        devlink = paths["devlink"]
        _need(devlink["rc"] == 1 and devlink["value"].startswith(DEVLINK_ROOT) and
              devlink["value"] not in seen_paths, "census-sample-devlink-identity", row)
        seen_paths.add(devlink["value"])
        mask_s, mask_c = f["origin_supplier_mask"], f["origin_consumer_mask"]
        _need(0 < (mask_s | mask_c) < (1 << TARGET_LIMIT) and mask_c & ~0x3000 == 0,
              "census-origin-mask", row)
        minimum_relations = 0
        for bit in range(TARGET_LIMIT):
            for mask, endpoint in ((mask_s, "supplier"), (mask_c, "consumer")):
                if not mask & (1 << bit):
                    continue
                node = nodes[bit]
                _need(node["producer_match_count"] == 1 and node["comparison_bits"]["of_before_matches"] == 1 and
                      node["link_directory"]["open_rc"] == 0 and node["link_directory"]["references"] > 0,
                      "census-origin-node", row)
                p = paths[endpoint]
                minimum_relations += p["rc"] != 1 or p["value"] != node["paths"]["first_match"]["value"]
        _need(minimum_relations <= f["relation_errors"] <= total_refs, "census-relation-count", row)
        attrs = {}
        for name, tokens in (("status", STATUS_TOKENS), ("sync_only", BINARY_TOKENS),
                             ("runtime_pm", BINARY_TOKENS), ("auto_remove", REMOVE_TOKENS)):
            attrs[name] = _attribute(f[name + "_rc"], f[name], tokens, row)
        _need(f["status"] != 4, "census-active-in-nonactive-sample", row)
        sample_status[f["status"] if f["status"] >= 0 else 7] += 1
        sample_attributes += sum(attr["value"] < 0 for attr in attrs.values())
        sample_endpoints += sum(paths[kind]["rc"] != 1 or
                                not paths[kind]["value"].startswith("/sys/devices/")
                                for kind in ("supplier", "consumer"))
        sample_relations += f["relation_errors"]
        observed.append({"index": index, "origin_supplier_mask": mask_s, "origin_consumer_mask": mask_c,
                         "relation_errors": f["relation_errors"], "attributes": attrs,
                         "paths": paths, "record": row["identity"]})
    for index, key in enumerate(STATUS_KEYS):
        if index == 4:
            continue
        _need(sample_status[index] <= s[key] and
              (s["omitted"] > 0 or sample_status[index] == s[key]),
              "census-sample-status-counts", summary_row)
    _need(sample_attributes <= s["attribute_errors"] <= sample_attributes + 4 * (unique - samples) and
          sample_endpoints <= s["endpoint_errors"] <= sample_endpoints + 2 * (unique - samples) and
          sample_relations <= s["relation_errors"], "census-sample-error-counts", summary_row)
    if samples == unique:
        _need(sample_relations == s["relation_errors"], "census-all-sample-relations", summary_row)
    if s["omitted"]:
        _need(len(ids) == 16 and ids[8] - ids[7] - 1 >= s["omitted"],
              "census-first-last-sample-gap", summary_row)
    end = take("end")
    e = end["fields"]
    _need(at == len(rows) and e["records"] == len(rows) == 101 + 4 * samples and
          e["collection_finished"] == 1, "census-end-count", end)
    _need(all(e[key] == 0 for key in SCOPE_KEYS), "census-scope-escalation", end)
    report = {
        "schema": "tb371fc-l3-icc-provider-census-observation-v1",
        "protocol_complete": True, "observation_consistent": True, "qualified": False,
        "serial_identity": {**_identity(raw), "physical_lines": wire_info["physical_lines"],
                            "ends_with_newline": raw.endswith(b"\n")},
        "records": len(rows), "records_limit": RECORD_LIMIT,
        "protocol_bytes": wire_info["protocol_bytes"], "protocol_bytes_limit": PROTOCOL_LIMIT,
        "largest_wire_record_bytes": wire_info["largest_wire_record_bytes"],
        "wire_record_bytes_limit": WIRE_LIMIT, "physical_record_bytes_limit": PHYSICAL_RECORD_LIMIT,
        "tail_cr_removed_only_for_matching": wire_info["tail_cr_removed_only_for_matching"],
        "begin": begin["identity"], "platform_directory": platform,
        "post_extract_call_reported": True, "nodes": nodes,
        "producer_link_summary": _payload_fields(summary_row), "links_record": summary_row["identity"],
        "output_link_samples": observed,
        "sample_verification": {
            "sample_count": samples, "nonactive_status_counts": sample_status,
            "attribute_error_count": sample_attributes, "endpoint_error_count": sample_endpoints,
            "relation_error_count": sample_relations, "omitted_nonactive_count": s["omitted"],
            "unreported_unique_link_count": unique - samples,
            "all_nonactive_details_output": s["omitted"] == 0,
            "all_unique_link_details_output": samples == unique,
            "hidden_link_fields_independently_verified": False,
            "first_last_selection_fully_verified": s["omitted"] == 0,
        },
        "end": end["identity"], "collection_finished_reported": True,
        "scope": {key: False for key in SCOPE_KEYS},
        "source_or_binary_identity_authenticated": False, "sysfs_reread": False,
        "driver_probe_succeeded_inferred": False, "nonactive_is_a_blocker_set": False,
        "raw_serial_in_report": False, "report_bytes_limit": REPORT_LIMIT,
    }
    rendered = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    _need(len(rendered) <= REPORT_LIMIT, "census-report-budget")
    return report
