#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored data fixtures only; no kernel, QEMU, module, CMS or guest execution.

The full existing PDC/LLCC/ADC/TSENS/CPUFreq fixture is reused. Positive cases
execute the actual original validators, not a substituted success verdict.
Kernel observation lines and declarations are authored, not runtime evidence.
"""
import copy
import json
from pathlib import Path
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import l3_icc_floor_analysis as analysis
import test_cpufreq_consumer as cpu
import test_tsens_consumer as tsens
import test_mm8013_ktz_consumer as legacy


def before(call=1, **changes):
    values = {
        "phase": "before", "units": "kBps", "call": call, "src": 10000, "dst": 10001,
        "request_dev": "cpu0", "request_tag": 0, "request_enabled": 1,
        "request_peak": 19660800, "raw_peak": 19660800,
        "maximum_dev": "cpu4", "maximum_tag": 0, "scanned": 3, "enabled": 3,
        "scan_complete": 1, "init_peak": 2147483647, "synced": 0,
        "aggregate_peak": 2147483647,
    }
    values.update(changes)
    return analysis.MARKER.decode() + " ".join(str(k) + "=" + str(v) for k, v in values.items()) + "\n"


def after(call=1, **changes):
    values = {"phase": "after", "call": call, "src": 10000, "dst": 10001,
              "set_rc": 0, "aggregate_peak": 2147483647}
    values.update(changes)
    return analysis.MARKER.decode() + " ".join(str(k) + "=" + str(v) for k, v in values.items()) + "\n"


class L3IccFloorAnalysisTests(unittest.TestCase):
    def setUp(self):
        old = legacy.ConsumerAcceptanceTests()
        old.setUp()
        self.serial_base = (old._adc5_28_serial() + "\n" + tsens.serial_fixture() + "\n" +
                            cpu.serial_fixture() + "Linux version 6.12.114-tb371fc-icc1 fixture\n")
        self.trace_prefix = ("\n".join(old._combined_llcc_trace().splitlines()[:-1]) + "\n" +
                             "\n".join(old._adc5_multi_trace(
                                 revision_counts={0: 3, 2: 4, 4: 3}).splitlines()[:-1]) + "\n" +
                             "\n".join(tsens.trace_fixture().splitlines()[:-1]) + "\n").encode()
        self.tsens_dt = consumer.check_tsens_dtb(tsens.dt_nodes(), tsens.strings)
        self.cpu_dt = consumer.check_cpufreq_dtb(cpu.dt_nodes(), cpu.strings)
        # Explicit source declarations only. This is not a public bundle fixture
        # or an independent preflight/44-operation/CMS qualification.
        self.bundle = {
            "module_profile": consumer.MSM_MODULE_PROFILE,
            "diagnostic_profile": consumer.L3_ICC_DIAGNOSTIC_PROFILE,
            "producer": {"files": copy.deepcopy(consumer.L3_ICC_DIAGNOSTIC_SOURCES)},
            "source_only_preflight": {"bytes": 1234, "sha256": consumer.sha(b"authored absent preflight"),
                                      "mode": "0644"},
            "source_only_inventory_sha256": consumer.sha(b"authored absent inventory"),
        }

    def serial(self, records=None, *, boot="", prefix=""):
        records = before() + after() if records is None else records
        result = []
        inserted = 0
        for line in self.serial_base.splitlines(keepends=True):
            result.append(line)
            if line.startswith(cpu.MARKER + "record=begin seq=0 "):
                result.append(records)
                inserted += 1
        self.assertEqual(inserted, 1)
        return (prefix + boot + "".join(result)).encode()

    def trace(self, first_index=3, *, extra=(), remove_first=False, later_wrong=None,
              execution_cpu=7, boot_writes=0):
        raw = cpu.trace_fixture()
        first_cpu = cpu.mmio("write", 0x18591320, 3, "qcom-cpufreq-hw-epss-performance-state", 0) + "\n"
        changed_cpu = cpu.mmio("write", 0x18591320, 3,
                               "qcom-cpufreq-hw-epss-performance-state", execution_cpu) + "\n"
        self.assertEqual(raw.count(first_cpu.encode()), 1)
        raw = raw.replace(first_cpu.encode(), changed_cpu.encode(), 1)
        first_vote = cpu.mmio("write", 0x18590320, 1, "qcom-devfreq-fw-performance", 0) + "\n"
        changed_vote = "" if remove_first else cpu.mmio(
            "write", 0x18590320, first_index, "qcom-devfreq-fw-performance", execution_cpu) + "\n"
        changed_vote += "".join(cpu.mmio("write", 0x18590320, value,
                                         "qcom-devfreq-fw-performance", execution_cpu) + "\n" for value in extra)
        self.assertEqual(raw.count(first_vote.encode()), 1)
        raw = raw.replace(first_vote.encode(), changed_vote.encode(), 1)
        if later_wrong is not None:
            line = cpu.mmio("write", 0x18590320, 1, "qcom-devfreq-fw-performance", 1) + "\n"
            replacement = cpu.mmio("write", 0x18590320, later_wrong, "qcom-devfreq-fw-performance", 1) + "\n"
            self.assertEqual(raw.count(line.encode()), 1)
            raw = raw.replace(line.encode(), replacement.encode(), 1)
        if boot_writes:
            boot_vote = cpu.mmio("write", 0x18590320, 3, "qcom-devfreq-fw-performance") + "\n"
            raw = raw.replace(boot_vote.encode(), (boot_vote * (boot_writes + 1)).encode(), 1)
        return self.trace_prefix + raw

    def strict_error(self, serial, trace, limit=consumer.PDC_TRACE_MAX_BYTES):
        try:
            result = consumer.validate_profile_run(
                serial.decode("utf-8"), consumer.CPUFREQ_PROFILE, Path("unused-full-fixture-trace"), limit,
                trace_snapshot=trace, tsens_configuration=tsens.CONFIG,
                tsens_dt_contract=self.tsens_dt, cpufreq_dt_contract=self.cpu_dt)
        except ValueError as error:
            return str(error)
        self.assertEqual(result["checks"], 184)
        self.assertEqual(result["cpufreq_reference"]["records"], 56)
        return None

    def invoke(self, serial=None, trace=None, **changes):
        serial = self.serial() if serial is None else serial
        trace = self.trace() if trace is None else trace
        limit = changes.get("trace_file_limit_bytes", consumer.PDC_TRACE_MAX_BYTES)
        values = {
            "serial_identity": consumer.observation_identity(serial, consumer.PDC_TRACE_MAX_BYTES),
            "trace_identity": consumer.observation_identity(trace, consumer.PDC_TRACE_MAX_BYTES),
            "original_error": self.strict_error(serial, trace, limit),
            "trace_file_limit_bytes": limit, "tsens_configuration": tsens.CONFIG,
            "tsens_dt_contract": self.tsens_dt, "cpufreq_dt_contract": self.cpu_dt,
            "diagnostic_bundle_record": self.bundle,
        }
        values.update(changes)
        return analysis.analyze_l3_icc_seq0(serial, trace, **values)

    def assert_scope(self, report):
        for key in ("raw_observations_modified", "runtime_result_modified", "guest_pass_granted",
                    "qualified", "physical_hardware_tested", "effective_l3_clock_verified",
                    "unsynced_cause_proven", "global_icc_convergence_proven", "caller_pc_observed",
                    "consumer_crypto_or_depmod_reverified"):
            self.assertIs(report[key], False, key)
        self.assertIs(report["generic_writes_precede_callback_return"], True)
        encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        self.assertLessEqual(len(encoded), analysis.REPORT_LIMIT)
        self.assertNotIn(b"memory_region_ops_", encoded)
        self.assertNotIn(b"Linux version ", encoded)

    def test_real_full_gate_preserves_strict_success_without_qualification(self):
        serial, trace = self.serial(records=""), self.trace(first_index=1)
        self.assertIsNone(self.strict_error(serial, trace))
        report = self.invoke(serial, trace, original_error="authored independent later failure",
                             diagnostic_bundle_record=None)
        self.assertTrue(report["analysis_completed"])
        self.assertEqual(report["analysis_status"], "strict_validator_returned_no_failure")
        self.assertEqual(report["original_error"], "authored independent later failure")
        self.assertFalse(report["local_init_floor_applied"])
        self.assertNotIn("kernel_pair", report)
        self.assert_scope(report)

    def test_same_window_int_max_floor_keeps_actual_domain_and_tied_maximum(self):
        for maximum in ("cpu4", "cpu7"):
            with self.subTest(maximum=maximum):
                serial = self.serial(before(maximum_dev=maximum, request_tag=4294967295,
                                            maximum_tag=4294967295) + after())
                trace = self.trace(execution_cpu=7)
                original = self.strict_error(serial, trace)
                self.assertTrue(original.startswith(analysis.FAILURE_PREFIX))
                report = self.invoke(serial, trace)
                self.assertTrue(report["analysis_completed"])
                self.assertTrue(report["local_init_floor_applied"])
                self.assertTrue(report["int_max_floor_explains_index_difference"])
                self.assertEqual(report["strict_validator_error"], original)
                self.assertEqual(report["original_error"], original)
                self.assertFalse(report["strict_failure"]["qualified"])
                relation = report["local_relationship"]
                self.assertEqual((relation["source_domain"], relation["execution_vcpu"]), (0, 7))
                self.assertEqual((relation["request_dev"], relation["maximum_dev"]), ("cpu0", maximum))
                self.assertEqual((relation["raw_lut_index"], relation["aggregate_lut_index"],
                                  relation["observed_write_index"]), (1, 3, 3))
                self.assertEqual((relation["raw_rate_hz"], relation["aggregate_rate_hz"]),
                                 (614400000, 67108863968))
                self.assertEqual(report["mmio_evidence"]["l3_lut_hz"],
                                 [307200000, 614400000, 1228800000, 1843200000])
                self.assertEqual(len(report["mmio_evidence"]["l3_lut_reads"]), 5)
                self.assert_scope(report)

    def test_crlf_and_unrelated_unicode_keep_raw_identities_and_two_line_numberings(self):
        serial = self.serial(prefix="authored\u2028unrelated\rtext\n").replace(b"\n", b"\r\n")
        trace = self.trace()
        report = self.invoke(serial, trace)
        self.assertTrue(report["int_max_floor_explains_index_difference"])
        self.assertEqual(report["serial"], consumer.observation_identity(serial, consumer.PDC_TRACE_MAX_BYTES))
        self.assertEqual(report["trace"], consumer.observation_identity(trace, consumer.PDC_TRACE_MAX_BYTES))
        locators = [report["seq0_serial_window"]["begin"], report["seq0_serial_window"]["transition"],
                    report["kernel_pair"]["before"]["line"], report["kernel_pair"]["after"]["line"]]
        for locator in locators:
            wire = serial[locator["byte_offset"]:locator["byte_offset"] + locator["wire_bytes"]]
            self.assertTrue(wire.endswith(b"\r\n"))
            self.assertEqual(consumer.sha(wire), locator["wire_sha256"])
            self.assertEqual(serial[:locator["byte_offset"]].count(b"\n") + 1, locator["lf_line"])
            self.assertGreater(locator["validator_line"], locator["lf_line"])
        self.assert_scope(report)

    def test_raw_peak_can_already_select_index_three_without_an_int_max_explanation(self):
        for synced, initial in ((1, 0), (0, 2147483647)):
            with self.subTest(synced=synced):
                raw_peak = 64000000
                aggregate = raw_peak if synced else initial
                serial = self.serial(before(raw_peak=raw_peak, maximum_dev="other-client",
                                            synced=synced, init_peak=initial, aggregate_peak=aggregate) +
                                     after(aggregate_peak=aggregate))
                report = self.invoke(serial)
                self.assertTrue(report["analysis_completed"])
                self.assertEqual(report["classification"], "raw_peak_already_selects_the_observed_index")
                self.assertEqual(report["local_init_floor_applied"], not bool(synced))
                self.assertFalse(report["int_max_floor_explains_index_difference"])
                self.assertEqual(report["local_relationship"]["raw_lut_index"], 3)
                self.assert_scope(report)

    def test_earlier_184_and_other_original_refusals_propagate_unchanged(self):
        serial, trace = self.serial(), self.trace()
        early = serial.replace((consumer.MARKER + "step=complete actual=0 expected=0\n").encode(), b"", 1)
        self.assertNotEqual(early, serial)
        malformed_trace = trace.replace(b"qcom-pdc-registers", b"qcom-pdc-unknown", 1)
        self.assertNotEqual(malformed_trace, trace)
        for candidate_serial, candidate_trace in ((early, trace), (serial, malformed_trace)):
            with self.subTest(serial_bytes=len(candidate_serial), trace_sha=consumer.sha(candidate_trace)):
                expected = self.strict_error(candidate_serial, candidate_trace)
                self.assertIsNotNone(expected)
                self.assertFalse(expected.startswith(analysis.FAILURE_PREFIX))
                # The original validators still execute. Only the added parser
                # is a sentinel proving that it was never reached.
                with mock.patch.object(analysis, "serial_records",
                                       side_effect=AssertionError("added parser must not run")) as parser:
                    with self.assertRaises(ValueError) as caught:
                        self.invoke(candidate_serial, candidate_trace, diagnostic_bundle_record=None)
                self.assertEqual(str(caught.exception), expected)
                parser.assert_not_called()

    def test_source_and_complete_snapshot_bindings_fail_without_reclassifying(self):
        serial, trace = self.serial(), self.trace()
        original = self.strict_error(serial, trace)
        malformed = []
        record = copy.deepcopy(self.bundle); record.pop("diagnostic_profile"); malformed.append(record)
        record = copy.deepcopy(self.bundle); record["module_profile"] = consumer.BWMON_MODULE_PROFILE; malformed.append(record)
        record = copy.deepcopy(self.bundle)
        first = next(iter(record["producer"]["files"]))
        record["producer"]["files"][first]["sha256"] = "0" * 64
        malformed.append(record)
        for record in malformed:
            with self.subTest(record=record.get("module_profile")):
                with self.assertRaises(ValueError) as caught:
                    self.invoke(serial, trace, diagnostic_bundle_record=record)
                self.assertIn(original, str(caught.exception))
        bad_identity = consumer.observation_identity(serial, consumer.PDC_TRACE_MAX_BYTES)
        bad_identity["bytes"] += 1
        with self.assertRaisesRegex(ValueError, "snapshot identity differs"):
            self.invoke(serial, trace, serial_identity=bad_identity)
        bad_identity = consumer.observation_identity(trace, consumer.PDC_TRACE_MAX_BYTES)
        bad_identity["line_count"] = True
        with self.assertRaisesRegex(ValueError, "snapshot identity differs"):
            self.invoke(serial, trace, trace_identity=bad_identity)
        with self.assertRaisesRegex(ValueError, "original run error differs"):
            self.invoke(serial, trace, original_error="unrelated older run failure")
        for candidate in (trace[:-1], trace[:-len(b"qemu_system_shutdown_request reason=6\n")],
                          trace + b"post-shutdown event\n"):
            expected = self.strict_error(serial, candidate)
            with self.assertRaises(ValueError) as caught:
                self.invoke(serial, candidate)
            self.assertEqual(str(caught.exception), expected)
        expected = self.strict_error(serial, trace, len(trace))
        with self.assertRaises(ValueError) as caught:
            self.invoke(serial, trace, trace_file_limit_bytes=len(trace))
        self.assertEqual(str(caught.exception), expected)

    def test_pairing_missing_duplicate_reordered_cross_boundary_and_multiple_are_incomplete(self):
        cases = (
            ("", ""),
            (before(), ""),
            (after(), ""),
            (before() + before() + after(), ""),
            (before(2) + after(2), ""),
            (after() + before(), ""),
            (after(), before()),
            (before() + after() + before(2) + after(2), ""),
        )
        for records, boot in cases:
            with self.subTest(records=records, boot=boot):
                report = self.invoke(self.serial(records, boot=boot))
                self.assertFalse(report["analysis_completed"])
                self.assertFalse(report["local_init_floor_applied"])
                self.assertFalse(report["int_max_floor_explains_index_difference"])
                self.assertEqual(report["analysis_status"], "insufficient_evidence")
                self.assert_scope(report)

    def test_fixed_kernel_fields_and_control_bytes_reject_with_original_error(self):
        valid = before() + after()
        invalid = (
            valid.replace("phase=before", "phase=unknown", 1),
            valid.replace(" units=kBps", " units=bytes", 1),
            valid.replace(" request_tag=0", " request_tag=-1", 1),
            valid.replace(" src=10000", " src=10002", 1),
            valid.replace(" call=1", " call=01", 1),
            valid.replace(" scanned=3", " scanned=65", 1),
            valid.replace(" request_dev=cpu0", " request_dev=cpu0=bad", 1),
            valid.replace(" request_dev=cpu0", " request_dev=cpu0\rsecret", 1),
            valid.replace("\n", "\r\r\n", 1),
            valid.replace(" raw_peak=19660800", " raw_peak=19660800\tprivate", 1),
            valid.replace(" request_tag=0", " request_tag=0 request_tag=0", 1),
            valid.replace("\n", " unknown=private\n", 1),
        )
        for records in invalid:
            with self.subTest(record_bytes=len(records)):
                serial = self.serial(records)
                original = self.strict_error(serial, self.trace())
                self.assertTrue(original.startswith(analysis.FAILURE_PREFIX))
                with self.assertRaises(ValueError) as caught:
                    self.invoke(serial)
                self.assertIn(original, str(caught.exception))
                self.assertNotIn("secret", str(caught.exception))
                self.assertNotIn("private", str(caught.exception))

    def test_event_and_request_budgets_do_not_turn_partial_evidence_into_cause(self):
        boot = "".join(before(call, request_dev="cpu4") + after(call) for call in range(1, 128))
        serial = self.serial(before(128, scanned=64) + after(128), boot=boot)
        trace = self.trace(boot_writes=127)
        report = self.invoke(serial, trace)
        self.assertTrue(report["int_max_floor_explains_index_difference"])
        self.assertEqual(report["kernel_record_summary"]["complete_pairs"], 128)
        self.assertEqual(report["kernel_record_summary"]["records"], 256)
        self.assert_scope(report)
        budget = analysis.MARKER + b"phase=budget_exhausted limit=128 complete=0\n"
        report = self.invoke(serial + budget, trace)
        self.assertFalse(report["analysis_completed"])
        self.assertEqual(report["reason"], "kernel_budget_exhausted")
        self.assertFalse(report["int_max_floor_explains_index_difference"])
        with self.assertRaisesRegex(ValueError, "kernel record budget exceeded"):
            self.invoke(serial + budget + budget, trace)
        report = self.invoke(self.serial(before(scan_complete=0, scanned=64) + after()))
        self.assertFalse(report["analysis_completed"])
        self.assertEqual(report["reason"], "seq0_request_or_complete_scan_not_observed")

    def test_request_and_set_relationship_must_match_before_any_floor_claim(self):
        rows = (
            ({"request_dev": "cpu7"}, {}),
            ({"request_peak": 9600000}, {}),
            ({"request_enabled": 0}, {}),
            ({"scan_complete": 0}, {}),
            ({}, {"set_rc": -5}),
            ({}, {"aggregate_peak": 19660800}),
            ({"aggregate_peak": 19660800}, {"aggregate_peak": 19660800}),
            ({"synced": 1}, {}),
        )
        for before_changes, after_changes in rows:
            with self.subTest(before=before_changes, after=after_changes):
                report = self.invoke(self.serial(before(**before_changes) + after(**after_changes)))
                self.assertFalse(report["analysis_completed"])
                self.assertFalse(report["local_init_floor_applied"])
                self.assertFalse(report["int_max_floor_explains_index_difference"])
                self.assert_scope(report)

    def test_zero_multiple_votes_and_later_failure_cannot_borrow_seq0_cause(self):
        for trace in (self.trace(remove_first=True), self.trace(extra=(3,)), self.trace(extra=(1,))):
            with self.subTest(trace_sha=consumer.sha(trace)):
                report = self.invoke(trace=trace)
                self.assertFalse(report["analysis_completed"])
                self.assertEqual(report["reason"], "seq0_l3_write_is_missing_or_ambiguous")
                self.assertFalse(report["int_max_floor_explains_index_difference"])
                self.assert_scope(report)
        report = self.invoke(trace=self.trace(first_index=1, later_wrong=3))
        self.assertEqual(report["strict_failure"]["seq"], 1)
        self.assertEqual(report["reason"], "first_strict_failure_is_not_seq0")
        self.assertFalse(report["analysis_completed"])
        self.assertNotIn("kernel_pair", report)

    def test_finite_output_and_all_owned_inputs_remain_unchanged(self):
        serial, trace = self.serial(), self.trace()
        before_state = copy.deepcopy((self.bundle, self.tsens_dt, self.cpu_dt, tsens.CONFIG))
        report = self.invoke(serial, trace)
        self.assertEqual(before_state, (self.bundle, self.tsens_dt, self.cpu_dt, tsens.CONFIG))
        self.assertEqual(report["serial"]["sha256"], consumer.sha(serial))
        self.assertEqual(report["trace"]["sha256"], consumer.sha(trace))
        self.assertEqual(report["strict_failure"]["trace"], report["trace"])
        self.assertEqual(report["strict_validator_error"], self.strict_error(serial, trace))
        self.assert_scope(report)
        with self.assertRaisesRegex(ValueError, "finite report exceeds"):
            analysis.bounded({"original_error": report["original_error"], "oversized": "x" * analysis.REPORT_LIMIT})

    def test_single_enabled_request_requires_matching_peak_device_and_tag_while_allowing_disabled_peers(self):
        # Three single-enabled mismatches: maximum_dev, maximum_tag, and raw_peak.
        mismatches = (
            {"scanned": 1, "enabled": 1, "request_dev": "cpu0", "maximum_dev": "cpu4"},
            {"scanned": 3, "enabled": 1, "request_dev": "cpu0", "maximum_dev": "cpu0",
             "request_tag": 0, "maximum_tag": 7},
            {"scanned": 3, "enabled": 1, "request_dev": "cpu0", "maximum_dev": "cpu0",
             "raw_peak": 64000000},
        )
        for changes in mismatches:
            with self.subTest(changes=changes):
                serial = self.serial(before(**changes) + after())
                original = self.strict_error(serial, self.trace())
                self.assertTrue(original.startswith(analysis.FAILURE_PREFIX))
                report = self.invoke(serial)
                self.assertFalse(report["analysis_completed"])
                self.assertEqual(report["analysis_status"], "insufficient_evidence")
                self.assertEqual(report["reason"],
                                 "single_enabled_request_differs_from_reported_raw_maximum_source")
                self.assertFalse(report["local_init_floor_applied"])
                self.assertFalse(report["int_max_floor_explains_index_difference"])
                self.assertEqual(report["strict_validator_error"], original)
                self.assertEqual(report["original_error"], original)
                self.assert_scope(report)
        # Unique enabled request with other disabled requests scanned on the same node is valid.
        sole_serial = self.serial(before(scanned=4, enabled=1, request_dev="cpu0", maximum_dev="cpu0",
                                         request_tag=9, maximum_tag=9) + after())
        sole_report = self.invoke(sole_serial)
        self.assertTrue(sole_report["analysis_completed"])
        self.assertTrue(sole_report["int_max_floor_explains_index_difference"])
        self.assertEqual(sole_report["local_relationship"]["maximum_dev"], "cpu0")
        self.assertEqual(sole_report["local_relationship"]["maximum_tag"], 9)
        self.assert_scope(sole_report)
        # Multiple enabled requests tied at the same positive peak may report another enabled peer as maximum_dev.
        tied_serial = self.serial(before(scanned=3, enabled=2, request_dev="cpu0", maximum_dev="cpu4",
                                         request_tag=5, maximum_tag=5) + after())
        tied_report = self.invoke(tied_serial)
        self.assertTrue(tied_report["analysis_completed"])
        self.assertTrue(tied_report["int_max_floor_explains_index_difference"])
        self.assertEqual(tied_report["local_relationship"]["maximum_dev"], "cpu4")
        self.assert_scope(tied_report)


if __name__ == "__main__":
    unittest.main()
