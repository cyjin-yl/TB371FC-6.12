#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Finite data analysis of one diagnostic-image CPU-to-L3 request window.

This module never reads files, launches a program, or grants guest qualification.
The caller authenticates the original run, bundle and observation snapshots and
retains their original bytes. It supplies the exact five-field observation
identities, the original run error and the same-run DT/configuration contracts.

The existing validate_profile_run is the outer runtime-data gate. Only its exact
structured L3 refusal can reach the additional kernel-record analysis. All earlier
refusals propagate unchanged. The producer declaration is checked with the existing
explicit diagnostic-input checker; its private preflight/44-operation receipts,
kernel bytes, CMS and dependency graph are not independently reverified here.

Fixed interpretation sources:
  Linux v6.12.114, 85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e:
    drivers/interconnect/core.c:269-297 (raw aggregation and unsynced init floor)
    drivers/interconnect/qcom/osm-l3.c:18-20,94-95,126-148,207-226
    drivers/cpufreq/qcom-cpufreq-hw.c:72-90,113-130
  Diagnostic patch, published 69fa0bae3fe1440a32c9e9bf9f7811e836de5517:
    mainline-port/backports/linux-6.12/icc-bundle/
      0007-interconnect-observe-l3-init-floor.patch
    2992 bytes, SHA256 82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c
  Consumer parent ff9c3eb91e1267a849915567a19f7489e3771145:
    mm8013_ktz_consumer.py: 419857 bytes,
    SHA256 c18f80f0751def30825098bed3e2ad706df85c2f11891b97adf654ecf27ef883

A matched single before/after pair and single MMIO write support only the local
software aggregation/index relationship. Generic write traces precede the device
callback. There is no caller-PC observation, effective-clock measurement, proof
of why ICC has not synchronized, or qualification of the full guest.
"""
import json
from pathlib import Path
import re

import mm8013_ktz_consumer as consumer


MARKER = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 "
FAILURE = ("selected CPU transition lacks the derived L3 request; "
           "unresolved ICC sync floor is not a pass")
FAILURE_PREFIX = FAILURE + "; diagnostic="
FAILED_WINDOW_SCHEMA = "tb371fc-cpufreq-l3-failed-window-v1"
SCHEMA = "tb371fc-l3-icc-seq0-analysis-v1"
REPORT_LIMIT = 16 * 1024
KERNEL_RECORD_LIMIT = 257
KERNEL_LINE_LIMIT = 1024
INT_MAX = 2147483647
BEFORE_KEYS = (
    "phase", "units", "call", "src", "dst", "request_dev", "request_tag",
    "request_enabled", "request_peak", "raw_peak", "maximum_dev",
    "maximum_tag", "scanned", "enabled", "scan_complete", "init_peak",
    "synced", "aggregate_peak",
)
AFTER_KEYS = ("phase", "call", "src", "dst", "set_rc", "aggregate_peak")
BUDGET_KEYS = ("phase", "limit", "complete")
MMIO = re.compile(
    r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
    r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'"
)


def require(condition, label):
    consumer.require(condition, "L3 ICC analysis: " + label)


def identity(raw, supplied, label):
    require(type(raw) is bytes, label + " must be immutable bytes")
    actual = consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES)
    require(type(supplied) is dict and set(supplied) == set(actual),
            label + " identity field set differs")
    require(all(type(supplied[k]) is type(v) for k, v in actual.items()) and
            supplied == actual, label + " complete snapshot identity differs")
    require(0 < len(raw) < consumer.PDC_TRACE_MAX_BYTES, label + " exceeds the complete-snapshot budget")
    return actual


def wire_lines(raw):
    """Keep physical LF positions and the original validator's splitlines ordinal."""
    offset = 0
    physical = 0
    logical = 0
    while offset < len(raw):
        end = raw.find(b"\n", offset)
        end = len(raw) if end < 0 else end + 1
        wire = raw[offset:end]
        physical += 1
        fragments = wire.decode("utf-8", errors="strict").splitlines()
        first = logical + 1
        logical += len(fragments)
        yield wire, {
            "lf_line": physical, "validator_line": first, "byte_offset": offset,
            "wire_bytes": len(wire), "wire_sha256": consumer.sha(wire),
        }, len(fragments)
        offset = end


def target_body(wire, fragments, label):
    require(wire.endswith(b"\n"), label + " lacks its physical LF")
    body = wire[:-1]
    if body.endswith(b"\r"):
        body = body[:-1]
    require(fragments == 1 and 0 < len(body) <= KERNEL_LINE_LIMIT and
            all(32 <= c < 127 for c in body), label + " has a split, control byte or oversized line")
    return body


def decimal(value, low, high, label, signed=False):
    pattern = r"0|-?[1-9][0-9]*" if signed else r"0|[1-9][0-9]*"
    require(type(value) is str and re.fullmatch(pattern, value) is not None,
            label + " is not a canonical decimal")
    number = int(value)
    require(low <= number <= high, label + " is outside its fixed source range")
    return number


def kernel_record(body):
    require(body.count(MARKER) == 1, "kernel marker is duplicated")
    prefix, payload = body.split(MARKER)
    require(re.fullmatch(rb"(?:\[\s*[0-9]+\.[0-9]+\]\s+)?", prefix) is not None,
            "kernel console prefix differs")
    fields = {}
    order = []
    for token in payload.decode("ascii").split(" "):
        key, separator, value = token.partition("=")
        require(separator == "=" and key not in fields and value and "=" not in value,
                "kernel field token is malformed or duplicated")
        fields[key] = value
        order.append(key)
    phase = fields.get("phase")
    expected = {"before": BEFORE_KEYS, "after": AFTER_KEYS,
                "budget_exhausted": BUDGET_KEYS}.get(phase)
    require(expected is not None and tuple(order) == expected, "kernel phase/ordered field set differs")
    if phase == "budget_exhausted":
        require(fields == {"phase": phase, "limit": "128", "complete": "0"},
                "kernel budget declaration differs")
        return {"phase": phase, "limit": 128, "complete": 0}
    result = {"phase": phase}
    for key, value in fields.items():
        if key == "phase":
            continue
        if key == "units":
            require(value == "kBps", "kernel bandwidth units differ")
            result[key] = value
        elif key in ("request_dev", "maximum_dev"):
            require(0 < len(value) <= 24 and all(32 < ord(c) < 127 and c != "=" for c in value),
                    "kernel device name differs from the bounded source format")
            result[key] = value
        elif key == "set_rc":
            result[key] = decimal(value, -(1 << 31), (1 << 31) - 1, key, signed=True)
        elif key == "call":
            result[key] = decimal(value, 1, 128, key)
        elif key in ("request_enabled", "scan_complete", "synced"):
            result[key] = decimal(value, 0, 1, key)
        elif key in ("scanned", "enabled"):
            result[key] = decimal(value, 0, 64, key)
        else:
            result[key] = decimal(value, 0, (1 << 32) - 1, key)
    require(result["src"] == 10000 and result["dst"] == 10001, "kernel target is not the EPSS L3 edge")
    if phase == "before":
        require(result["enabled"] <= result["scanned"], "kernel enabled count exceeds scanned requests")
    return result


def serial_records(raw):
    cpu_lines = {}
    kernel = []
    for wire, locator, fragments in wire_lines(raw):
        is_cpu = consumer.CPUFREQ_MARKER.encode("ascii") in wire
        is_kernel = b"TB371FC_L3_ICC_DIAGNOSTIC" in wire
        if not is_cpu and not is_kernel:
            continue
        body = target_body(wire, fragments, "target serial record")
        require(not (is_cpu and is_kernel), "CPU and kernel markers share a physical line")
        if is_cpu:
            require(body.count(consumer.CPUFREQ_MARKER.encode("ascii")) == 1,
                    "CPU marker shares a physical line")
            require(len(cpu_lines) < 56, "CPU physical-record budget exceeded")
            cpu_lines[locator["validator_line"]] = locator
        else:
            require(len(kernel) < KERNEL_RECORD_LIMIT, "kernel record budget exceeded")
            kernel.append({"fields": kernel_record(body), "line": locator})
    return cpu_lines, kernel


def paired_records(records):
    pairs = []
    pending = None
    expected = 1
    exhausted = False
    for record in records:
        row = record["fields"]
        if row["phase"] == "budget_exhausted":
            if exhausted or pending is not None or expected != 129:
                return pairs, exhausted, "misplaced_or_duplicate_budget_record"
            exhausted = True
            continue
        if exhausted:
            return pairs, exhausted, "kernel_record_after_budget_exhaustion"
        if row["phase"] == "before":
            if pending is not None or row["call"] != expected:
                return pairs, exhausted, "missing_duplicate_or_reordered_before"
            pending = record
        else:
            if pending is None or row["call"] != expected:
                return pairs, exhausted, "missing_duplicate_or_reordered_after"
            pairs.append({"before": pending, "after": record})
            pending = None
            expected += 1
    if pending is not None:
        return pairs, exhausted, "unpaired_kernel_before"
    return pairs, exhausted, None


def trace_evidence(raw, diagnostic, xo_hz):
    """Select bounded evidence from the trace already parsed by the strict validator."""
    wanted = {diagnostic["cpu_request"]["line"],
              diagnostic["l3_writes_sample"][0]["line"]}
    selected = {}
    lut = []
    for wire, locator, fragments in wire_lines(raw):
        body = wire[:-1] if wire.endswith(b"\n") else wire
        if body.endswith(b"\r"):
            body = body[:-1]
        match = MMIO.fullmatch(body.decode("utf-8", errors="strict"))
        if match is None:
            continue
        op, cpu, address, value, size, name = match.groups()
        address, value, cpu, size = int(address, 16), int(value, 16), int(cpu), int(size)
        is_lut = name == "qcom-devfreq-fw-frequency-table" and 0x18590100 <= address <= 0x18590110
        if locator["validator_line"] not in wanted and not is_lut:
            continue
        require(fragments == 1, "selected trace record lacks a unique physical LF")
        item = {"op": op, "cpu": cpu, "address": address, "value": value,
                "size": size, "name": name, "line": locator}
        if is_lut:
            require(len(lut) < 5, "selected LUT evidence exceeds five probe reads")
            lut.append(item)
        if locator["validator_line"] in wanted:
            require(locator["validator_line"] not in selected, "selected trace ordinal is ambiguous")
            selected[locator["validator_line"]] = item
    require(set(selected) == wanted and len(lut) == 5, "strict trace evidence selection is incomplete")
    require(all(row["op"] == "read" and row["size"] == 4 and
                row["address"] == 0x18590100 + 4 * i and row["value"] >> 30 != 0
                for i, row in enumerate(lut)), "observed source LUT cannot use the XO interpretation")
    rates = [(row["value"] & 0xff) * xo_hz for row in lut]
    require(rates[-1] == rates[-2] and len(set(rates[:-1])) == 4,
            "observed LUT duplicate terminator differs")
    return {"cpu_request": selected[diagnostic["cpu_request"]["line"]],
            "l3_write": selected[diagnostic["l3_writes_sample"][0]["line"]],
            "l3_lut_reads": lut, "l3_lut_hz": rates[:-1]}


def bounded(report):
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    require(len(encoded) <= REPORT_LIMIT, "finite report exceeds 16384 bytes")
    return report


def analyze_l3_icc_seq0(serial_raw, trace_raw, *, serial_identity, trace_identity,
                       original_error, trace_file_limit_bytes, tsens_configuration,
                       tsens_dt_contract, cpufreq_dt_contract, diagnostic_bundle_record):
    """Use exact immutable observations; return data only and preserve the strict error."""
    serial_id = identity(serial_raw, serial_identity, "serial")
    trace_id = identity(trace_raw, trace_identity, "trace")
    require(type(trace_file_limit_bytes) is int and 0 < trace_file_limit_bytes <= consumer.PDC_TRACE_MAX_BYTES,
            "trace file limit must be the same-run positive bounded integer")
    require(original_error is None or (type(original_error) is str and len(original_error.encode("utf-8")) <= 4096),
            "original error exceeds the strict diagnostic budget")
    text = serial_raw.decode("utf-8", errors="strict")
    report = {
        "schema": SCHEMA, "analysis_completed": False, "analysis_status": "not_applicable",
        "original_error": original_error, "serial": serial_id, "trace": trace_id,
        "trace_file_limit_bytes": trace_file_limit_bytes,
        "report_max_bytes": REPORT_LIMIT, "raw_observations_modified": False,
        "runtime_result_modified": False, "guest_pass_granted": False, "qualified": False,
        "physical_hardware_tested": False, "effective_l3_clock_verified": False,
        "unsynced_cause_proven": False, "global_icc_convergence_proven": False,
        "caller_pc_observed": False, "generic_writes_precede_callback_return": True,
        "local_init_floor_applied": False, "int_max_floor_explains_index_difference": False,
        "consumer_crypto_or_depmod_reverified": False,
    }
    try:
        # No earlier gate is bypassed, replaced, mocked or reimplemented here.
        consumer.validate_profile_run(
            text, consumer.CPUFREQ_PROFILE, Path("unused-l3-icc-analysis-trace"),
            trace_file_limit_bytes, trace_snapshot=trace_raw,
            tsens_configuration=tsens_configuration, tsens_dt_contract=tsens_dt_contract,
            cpufreq_dt_contract=cpufreq_dt_contract)
    except ValueError as error:
        strict_error = str(error)
        if not strict_error.startswith(FAILURE_PREFIX):
            raise
        diagnostic = json.loads(strict_error[len(FAILURE_PREFIX):])
        if type(diagnostic) is not dict or diagnostic.get("schema") != FAILED_WINDOW_SCHEMA:
            raise
        require(original_error == strict_error, "original run error differs from the strict validator refusal")
        require(diagnostic.get("qualified") is False and diagnostic.get("trace") == trace_id and
                diagnostic.get("trace_file_limit_bytes") == trace_file_limit_bytes,
                "strict failed-window identity or refusal scope differs")
    else:
        require(serial_raw.endswith(b"\n"), "serial snapshot is missing its final physical LF")
        report.update(analysis_completed=True, analysis_status="strict_validator_returned_no_failure")
        return bounded(report)

    try:
        # This is declaration admission only. The outer artifact reader authenticates
        # the same public bundle; private operation/preflight receipts are not replayed.
        declaration = consumer.check_l3_icc_diagnostic_inputs(
            diagnostic_bundle_record, True, msm_inputs=True)
        report.update(strict_validator_error=strict_error, strict_failure=diagnostic,
                      diagnostic_input_declaration=declaration, analysis_status="insufficient_evidence")
        cpu = consumer.validate_cpufreq_log(text, cpufreq_dt_contract)
        require(serial_raw.endswith(b"\n"), "serial snapshot is missing its final physical LF")
        cpu_lines, records = serial_records(serial_raw)
        require(len(cpu_lines) == cpu["records"] == 56, "validated CPU records lack a complete physical-line mapping")
        pairs, exhausted, problem = paired_records(records)
        report["kernel_record_summary"] = {
            "records": len(records), "complete_pairs": len(pairs), "record_limit": KERNEL_RECORD_LIMIT,
            "event_limit": 128, "request_scan_limit": 64, "budget_exhausted": exhausted,
        }
        if problem is not None or exhausted:
            report["reason"] = problem or "kernel_budget_exhausted"
            return bounded(report)
        if diagnostic["seq"] != 0:
            report["reason"] = "first_strict_failure_is_not_seq0"
            return bounded(report)
        transition = cpu["transitions"][0]
        request = diagnostic["cpu_request"]
        require((transition["seq"], transition["domain"], transition["index"]) == (0, 0, 3) and
                (request["domain"], request["index"], request["before"], request["after"]) ==
                (0, 3, [0, 0, 0], [3, 0, 0]), "strict seq0 domain/request association differs")
        require(transition["begin_line"] in cpu_lines and transition["completion_line"] in cpu_lines,
                "seq0 delimiters lack a physical-line mapping")
        begin = cpu_lines[transition["begin_line"]]
        end = cpu_lines[transition["completion_line"]]
        selected = [pair for pair in pairs if
                    begin["lf_line"] < pair["before"]["line"]["lf_line"] <
                    pair["after"]["line"]["lf_line"] < end["lf_line"]]
        touching = [record for record in records
                    if begin["lf_line"] < record["line"]["lf_line"] < end["lf_line"]]
        report["seq0_serial_window"] = {"begin": begin, "transition": end,
                                        "complete_pairs": len(selected), "kernel_records": len(touching)}
        if len(selected) != 1 or len(touching) != 2:
            report["reason"] = "seq0_kernel_pair_is_missing_or_ambiguous"
            return bounded(report)
        pair = selected[0]
        before, after = pair["before"]["fields"], pair["after"]["fields"]
        report["kernel_pair"] = pair
        if not (before["request_dev"] == "cpu" + str(cpu["policies"][0]["policy"]) and
                before["request_enabled"] == 1 and
                before["request_peak"] == consumer.CPUFREQ_PEAKS[0][3][1] and
                before["scan_complete"] == 1 and
                0 < before["enabled"] <= before["scanned"] <= 64):
            report["reason"] = "seq0_request_or_complete_scan_not_observed"
            return bounded(report)
        if after["set_rc"] != 0 or before["aggregate_peak"] != after["aggregate_peak"]:
            report["reason"] = "provider_set_failed_or_aggregate_changed"
            return bounded(report)
        if not (diagnostic["l3_write_count"] == 1 and diagnostic["l3_samples_complete"] is True and
                diagnostic["l3_omitted_write_count"] == 0 and len(diagnostic["l3_writes_sample"]) == 1):
            report["reason"] = "seq0_l3_write_is_missing_or_ambiguous"
            return bounded(report)
        evidence = trace_evidence(trace_raw, diagnostic, cpufreq_dt_contract["xo_hz"])
        report["mmio_evidence"] = evidence
        require(evidence["cpu_request"]["address"] == 0x18591320 and
                evidence["cpu_request"]["op"] == evidence["l3_write"]["op"] == "write" and
                evidence["cpu_request"]["value"] == 3 and evidence["l3_write"]["address"] == 0x18590320 and
                evidence["l3_write"]["value"] == diagnostic["l3_writes_sample"][0]["index"],
                "selected MMIO lines do not match the strict request/window")
        # The executing vCPU is metadata only; the address and validated policy choose
        # domain0. maximum_dev may be cpu4/cpu7 when several requests share a peak.
        rates = evidence["l3_lut_hz"]
        def index_for(peak):
            rate = peak * 1000 // 32
            return next((index for index, hz in enumerate(rates) if hz >= rate), len(rates) - 1)
        raw_peak = before["raw_peak"]
        aggregate = before["aggregate_peak"]
        expected_aggregate = max(raw_peak, before["init_peak"]) if before["synced"] == 0 else raw_peak
        raw_index, aggregate_index = index_for(raw_peak), index_for(aggregate)
        observed_index = evidence["l3_write"]["value"]
        report["local_relationship"] = {
            "raw_peak_kBps": raw_peak, "init_peak_kBps": before["init_peak"],
            "aggregate_peak_kBps": aggregate, "standard_aggregate_peak_kBps": expected_aggregate,
            "raw_rate_hz": raw_peak * 1000 // 32, "aggregate_rate_hz": aggregate * 1000 // 32,
            "raw_lut_index": raw_index, "aggregate_lut_index": aggregate_index,
            "observed_write_index": observed_index, "strict_expected_index": diagnostic["expected_l3_index"],
            "request_dev": before["request_dev"], "request_tag": before["request_tag"],
            "maximum_dev": before["maximum_dev"], "maximum_tag": before["maximum_tag"],
            "source_domain": 0, "execution_vcpu": request["cpu"],
        }
        if aggregate != expected_aggregate or aggregate_index != observed_index:
            report["reason"] = "observed_aggregate_and_mmio_do_not_form_one_source_consistent_relationship"
            return bounded(report)
        if before["request_peak"] > raw_peak:
            report["reason"] = "enabled_request_exceeds_reported_raw_maximum"
            return bounded(report)
        if (before["enabled"] == 1 and
                (raw_peak != before["request_peak"] or
                 before["maximum_dev"] != before["request_dev"] or
                 before["maximum_tag"] != before["request_tag"])):
            report["reason"] = "single_enabled_request_differs_from_reported_raw_maximum_source"
            return bounded(report)
        floor = before["synced"] == 0 and before["init_peak"] > raw_peak
        explains = (floor and before["init_peak"] == INT_MAX and
                    before["request_peak"] == consumer.CPUFREQ_PEAKS[0][3][1] and
                    raw_peak == diagnostic["aggregate_peak_kBps"] and
                    raw_index == diagnostic["expected_l3_index"] and raw_index != observed_index)
        report.update(analysis_completed=True, analysis_status="local_relationship_observed",
                      local_init_floor_applied=floor, int_max_floor_explains_index_difference=explains)
        if explains:
            report["classification"] = "same_window_int_max_floor_selects_the_observed_index"
        elif raw_index == observed_index:
            report["classification"] = "raw_peak_already_selects_the_observed_index"
        elif floor:
            report["classification"] = "init_floor_applied_without_the_complete_int_max_seq0_explanation"
        else:
            report["classification"] = "source_consistent_relationship_without_an_init_floor"
        return bounded(report)
    except (ValueError, UnicodeError) as error:
        # Preserve the complete original strict refusal even if added evidence
        # is malformed; this is an analysis failure, never guest acceptance.
        raise ValueError("L3 ICC analysis refused: " + str(error)[:240] +
                         "; original_strict_error=" + strict_error) from error
