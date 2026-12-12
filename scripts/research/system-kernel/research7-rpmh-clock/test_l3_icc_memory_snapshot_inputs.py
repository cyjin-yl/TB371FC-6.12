#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned memory-snapshot input fixtures; no snapshot, compiler or guest runs.

Real manifest/config/Image checks, DAGs, generated headers, newc payloads and
named-file retention are exercised. Compiler/DT and QEMU/source boundaries in
the two control-flow fixtures are explicit substitutes, not runtime evidence.
The preflight, source inventory and upstream source rows are declarations.
"""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_consumer as cpu
import test_usb_consumer as usb
import test_cpufreq_qce_hash_bundle as hash22
import test_cpufreq_bwmon_bundle as bwmon
import test_cpufreq_msm_bundle as msm
import test_native_mdss_consumer as mdss
import test_native_qce_bwmon_consumer as native
import test_mm8013_ktz_consumer as legacy
import test_l3_icc_diagnostic_inputs as diagnostic

PROFILE = "icc-l3-floor-memory-snapshot-v1"
KEY = "l3_icc_memory_snapshot_inputs"
CONFIG = {"CONFIG_DEBUG_FS": "y", "CONFIG_DEBUG_FS_ALLOW_ALL": "y",
          "CONFIG_DEBUG_FS_DISALLOW_MOUNT": "n", "CONFIG_DEBUG_FS_ALLOW_NONE": "n"}
SOURCES = {
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 118640, "sha256": "65daa9da6b14b3d360a5e99a7b1df3d3eeb280dcf92d20f7c7c8d176ceb48179",
        "mode": "0644"},
    "scripts/research/build/icc_kernel_bundle.json": {
        "bytes": 40118, "sha256": "cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499",
        "mode": "0644"},
    "mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch": {
        "bytes": 7754, "sha256": "a5e309a7481996eb0e7d63527b6eee812c55c07d952bec573be050520df1e973",
        "mode": "0644"},
}
DEBUGFS_SOURCES = {
    "lib/Kconfig.debug": {
        "bytes": 102474, "sha256": "34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942",
        "mode": "0644"},
    "fs/debugfs/inode.c": {
        "bytes": 28962, "sha256": "f1bd82eac1ef786cfb153db4a41b9cd16a7eaa949a42bd25dfdbf4f7528a255e",
        "mode": "0644"},
}
FALSE_FIELDS = (
    "consumer_producer_source_bytes_read", "consumer_debugfs_source_bytes_read",
    "consumer_private_baseline_read", "consumer_preflight_receipt_read",
    "consumer_operation_receipts_reverified", "consumer_kernel_source_reverified",
    "runtime_cmdline_checked", "debugfs_mount_checked", "snapshot_capture_observed",
    "consumer_extraction_qualified", "native_l3_diagnostic_observed",
    "live_seq0_window_associated", "synchronous_console_cause_proven",
    "physical_or_guest_qualification",
)


def memory_claim(config):
    """Literal effective receipt for authored public bytes, not a producer run."""
    return {
        "schema": "tb371fc-l3-memory-snapshot-inputs-v1",
        "diagnostic_profile": PROFILE,
        "transport": "debugfs-readonly-per-open-committed-prefix",
        "configuration_phase": "effective",
        "config": {"bytes": len(config), "sha256": consumer.sha(config)},
        "configuration": {key: {"present": True, "value": value} for key, value in CONFIG.items()},
        "requested_config_change": False,
        "source_identities": copy.deepcopy(DEBUGFS_SOURCES),
        "relative_debugfs_path": "interconnect/tb371fc_l3_memory_snapshot",
        "file_mode": "0400",
        "limits": {"callback_pairs": 128, "records": 257, "request_scan": 64,
                   "payload_bytes": 73728, "record_buffer_bytes": 512,
                   "max_record_payload_bytes": 511, "snapshot_header_bytes": 256},
        "snapshot_semantics": "fixed committed prefix per open; no reset or replay timestamp",
        "consumer_checks_pending": [
            "actual command line permits debugfs API and filesystem registration",
            "debugfs mount and selected regular read endpoint are available",
            "snapshot header, bounds, capture failure and retained input identity",
        ],
        "runtime_cmdline_checked": False, "debugfs_mount_checked": False,
        "snapshot_capture_observed": False, "consumer_extraction_qualified": False,
        "synchronous_console_cause_proven": False, "physical_or_guest_qualification": False,
    }


def select_memory(record, config):
    record["diagnostic_profile"] = PROFILE
    record["producer"].setdefault("files", {}).update(copy.deepcopy(SOURCES))
    # Both patch files may be inventoried. Presence of 0007 is not application.
    old_patch = "mainline-port/backports/linux-6.12/icc-bundle/0007-interconnect-observe-l3-init-floor.patch"
    record["producer"]["files"][old_patch] = copy.deepcopy(diagnostic.SOURCES[old_patch])
    record["source_only_preflight"] = {
        "bytes": 2345, "sha256": consumer.sha(b"authored private preflight not supplied"), "mode": "0644"}
    record["source_only_inventory_sha256"] = consumer.sha(b"authored inventory declaration")
    record["l3_memory_snapshot"] = memory_claim(config)
    record["config_dependency_sources"]["fixed_sources"]["lib/Kconfig.debug"] = copy.deepcopy(
        DEBUGFS_SOURCES["lib/Kconfig.debug"])


class MemorySnapshotInputTests(unittest.TestCase):
    def setUp(self):
        # Reuse only the owned fixture setup, not its TestCase inheritance/tests.
        diagnostic.L3IccDiagnosticInputTests.setUp(self)
        prefixes = tuple(key.encode("ascii") + b"=" for key in CONFIG)
        disabled = {("# " + key + " is not set").encode("ascii") for key in CONFIG}
        lines = (self.bundle / "config").read_bytes().splitlines()
        config = b"\n".join(line for line in lines
                            if not line.startswith(prefixes) and line not in disabled) + b"\n"
        config += "".join(key + "=y\n" if value == "y" else "# " + key + " is not set\n"
                          for key, value in CONFIG.items()).encode("ascii")
        msm.replace_config(self.bundle, self.record, config)
        self.pin = hash22.save_record(self.bundle, self.record)

    def enable(self):
        select_memory(self.record, (self.bundle / "config").read_bytes())
        self.pin = hash22.save_record(self.bundle, self.record)

    def read(self, enabled=True):
        return consumer.read_cpufreq_bundle(self.bundle, self.pin, msm_inputs=True,
                                             l3_icc_memory_snapshot_inputs=enabled)

    def plans(self):
        usb_plan = consumer.usb_module_plan(self.record, native_qce_bwmon=True,
                                           native_mdss=True, l3_icc_memory_snapshot_inputs=True)
        native_plan = consumer.native_qbw_plan(self.record, usb_plan, native_mdss=True,
                                              l3_icc_memory_snapshot_inputs=True)
        whole = consumer.msm_module_plan(self.record, l3_icc_memory_snapshot_inputs=True)
        plan = consumer.native_mdss_plan(self.record, usb_plan, native_plan,
                                         l3_icc_memory_snapshot_inputs=True)
        return usb_plan, native_plan, whole, plan

    def owned_build(self, out):
        # This helper calls this class's read/plans; actual headers/newc stay shared.
        return diagnostic.L3IccDiagnosticInputTests.owned_build(self, out)

    def build_args(self, **changes):
        values = dict(l3_icc_diagnostic_inputs=False, l3_icc_memory_snapshot_inputs=True)
        values.update(changes)
        return diagnostic.L3IccDiagnosticInputTests.build_args(self, **values)

    def test_default_five_cohorts_and_prior_printk_profile_keep_their_receipts(self):
        for label, maker, options, count in (
                ("legacy", cpu.bundle_fixture, {}, 15),
                ("usb", usb.bundle_fixture, {"usb_reference": True}, 21),
                ("hash", hash22.bundle_fixture, {"qce_hash_inputs": True}, 22),
                ("bwmon", bwmon.fixture, {"bwmon_inputs": True}, 23),
                ("msm", msm.fixture, {"msm_inputs": True}, 28)):
            path = self.root / label; path.mkdir()
            record, pin = maker(path)
            with self.subTest(label=label), mock.patch.object(
                    consumer, "check_l3_icc_memory_snapshot_inputs",
                    side_effect=AssertionError("unselected memory checker must not run")):
                default, raw = consumer.read_cpufreq_bundle(path, pin, **options)
                explicit, same = consumer.read_cpufreq_bundle(
                    path, pin, **options, l3_icc_memory_snapshot_inputs=False)
            self.assertEqual((default, raw), (explicit, same))
            self.assertEqual(default["new_signed_module_count"], count)
            self.assertNotIn(KEY, default)
            record["l3_memory_snapshot"] = None
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, **options)
        record = copy.deepcopy(self.record)
        diagnostic.select_diagnostic(record)
        pin = hash22.save_record(self.bundle, record)
        before, _ = consumer.read_cpufreq_bundle(
            self.bundle, pin, msm_inputs=True, l3_icc_diagnostic_inputs=True)
        after, _ = consumer.read_cpufreq_bundle(self.bundle, pin, msm_inputs=True,
            l3_icc_diagnostic_inputs=True, l3_icc_memory_snapshot_inputs=False)
        self.assertEqual(before, after)
        self.assertNotIn(KEY, after)
        self.assertEqual(after["l3_icc_diagnostic_inputs"]["diagnostic_profile"], diagnostic.PROFILE)

    def test_strict_exclusive_boolean_and_exact_profile_are_not_auto_detected(self):
        with self.assertRaises(ValueError):
            self.read()
        self.enable()
        for value in (False, None, 0, 1, "true", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.read(value)
            with self.assertRaises(ValueError):
                consumer.msm_module_plan(self.record, l3_icc_memory_snapshot_inputs=value)
        with self.assertRaises(ValueError):
            consumer.cpufreq_bundle_record(self.record, msm_inputs=True,
                l3_icc_diagnostic_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for old in (None, 0, 1, "false"):
            with self.subTest(old=old), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, msm_inputs=True,
                    l3_icc_diagnostic_inputs=old, l3_icc_memory_snapshot_inputs=True)
        for options in ({}, {"usb_reference": True}, {"qce_hash_inputs": True},
                        {"bwmon_inputs": True}, {"msm_inputs": True, "usb_reference": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options, l3_icc_memory_snapshot_inputs=True)
        for value in (None, False, "", diagnostic.PROFILE, PROFILE + " "):
            record = copy.deepcopy(self.record); record["diagnostic_profile"] = value
            with self.subTest(profile=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)

    def test_producer_sources_preflight_and_inventory_are_exact_declarations(self):
        self.enable()
        for path in SOURCES:
            for key, value in (("bytes", True), ("bytes", SOURCES[path]["bytes"] + 1),
                               ("sha256", "0" * 64), ("mode", "0600"), ("extra", 1)):
                record = copy.deepcopy(self.record); record["producer"]["files"][path][key] = value
                with self.subTest(path=path, key=key), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
            record = copy.deepcopy(self.record); del record["producer"]["files"][path]
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for key, value in (("bytes", True), ("bytes", 0), ("bytes", 16*1024*1024+1),
                           ("sha256", "X"*64), ("mode", "644"), ("extra", False)):
            record = copy.deepcopy(self.record); record["source_only_preflight"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for value in (None, "", "g"*64):
            record = copy.deepcopy(self.record); record["source_only_inventory_sha256"] = value
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        # A different well-formed receipt identity is allowed, not a guessed artifact pin.
        self.record["source_only_preflight"] = {"bytes": 3456, "sha256": "7"*64, "mode": "0600"}
        self.pin = hash22.save_record(self.bundle, self.record)
        summary, raw = self.read()
        self.assertEqual(summary[KEY]["producer_source_only_preflight"], self.record["source_only_preflight"])
        self.assertNotIn("source-only-preflight.json", raw)
        self.assertFalse(summary[KEY]["consumer_operation_receipts_reverified"])

    def test_effective_memory_receipt_is_exact_typed_and_never_a_runtime_observation(self):
        self.enable()
        changes = (
            (("configuration_phase",), "baseline"), (("configuration_phase",), None),
            (("requested_config_change",), 0), (("runtime_cmdline_checked",), True),
            (("snapshot_capture_observed",), True), (("consumer_extraction_qualified",), 0),
            (("physical_or_guest_qualification",), True), (("transport",), "printk"),
            (("file_mode",), "0444"), (("relative_debugfs_path",), "../snapshot"),
            (("configuration", "CONFIG_DEBUG_FS", "present"), 1),
            (("configuration", "CONFIG_DEBUG_FS_ALLOW_ALL", "value"), "m"),
            (("config", "bytes"), float(self.record["public_files"]["config"]["bytes"])),
            (("limits", "records"), 257.0), (("limits", "callback_pairs"), 129),
            (("limits", "request_scan"), True), (("limits", "payload_bytes"), 73729),
            (("limits", "record_buffer_bytes"), 513), (("limits", "max_record_payload_bytes"), 512),
            (("limits", "snapshot_header_bytes"), 257), (("consumer_checks_pending",), []),
        )
        for path, value in changes:
            record = copy.deepcopy(self.record); target = record["l3_memory_snapshot"]
            for name in path[:-1]:
                target = target[name]
            target[path[-1]] = value
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for name in self.record["l3_memory_snapshot"]:
            record = copy.deepcopy(self.record); del record["l3_memory_snapshot"][name]
            with self.subTest(missing=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for name, value in (("unexpected", False), ("baseline_verified", True)):
            record = copy.deepcopy(self.record); record["l3_memory_snapshot"][name] = value
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for key in CONFIG:
            record = copy.deepcopy(self.record); record["config_delta"][key] = {"from": "n", "to": "y"}
            with self.subTest(delta=key), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)

    def test_repeated_manifest_field_cannot_hide_an_earlier_value(self):
        self.enable()
        path = self.bundle / "bundle.json"
        field = b'"requested_config_change": false'
        manifest = path.read_bytes()
        self.assertEqual(manifest.count(field), 1)
        changed = manifest.replace(field, b'"requested_config_change": true, ' + field)
        path.write_bytes(changed)
        self.pin = consumer.sha(changed)
        with self.assertRaisesRegex(ValueError, "duplicate JSON field: requested_config_change"):
            self.read()

    def test_rebound_config_allows_comments_but_counts_empty_assignments(self):
        original = (self.bundle / "config").read_bytes()
        line = b"CONFIG_DEBUG_FS=y\n"
        self.assertEqual(original.count(line), 1)
        commented = original + b"# unrelated comment\n"
        msm.replace_config(self.bundle, self.record, commented)
        self.enable()
        self.assertEqual(self.read()[1]["config"], commented)
        for name in (b"CONFIG_DEBUG_FS", b"CONFIG_mixedCase"):
            if name == b"CONFIG_DEBUG_FS":
                changed = original.replace(line, line + name + b"=\n")
            else:
                changed = original + b"# " + name + b" is not set\n" + name + b"=\n"
            msm.replace_config(self.bundle, self.record, changed)
            self.enable()
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "duplicate kernel configuration symbol"):
                    self.read()
                with self.assertRaisesRegex(ValueError, "duplicate hash22 kernel configuration symbol"):
                    consumer.hash_bundle_config_values(changed)

    def test_actual_config_presence_values_duplicates_and_ikconfig_are_checked(self):
        self.enable()
        original = (self.bundle / "config").read_bytes()
        for key, wanted in CONFIG.items():
            line = (key + "=y\n" if wanted == "y" else "# " + key + " is not set\n").encode("ascii")
            replacements = (b"", (key + "=m\n").encode("ascii"),
                            (key + "=n\n").encode("ascii"), line + line)
            for replacement in replacements:
                record = copy.deepcopy(self.record)
                config = original.replace(line, replacement)
                self.assertNotEqual(config, original)
                msm.replace_config(self.bundle, record, config)
                select_memory(record, config)  # Even matching manifest/Image bytes cannot hide wrong capability.
                pin = hash22.save_record(self.bundle, record)
                with self.subTest(key=key, replacement=replacement), self.assertRaises(ValueError):
                    consumer.read_cpufreq_bundle(self.bundle, pin, msm_inputs=True,
                                                 l3_icc_memory_snapshot_inputs=True)
        msm.replace_config(self.bundle, self.record, original)
        self.enable()
        image = (self.bundle / "Image").read_bytes()
        # Public Image SHA now agrees with these bytes, but its embedded config is different.
        start, end = image.index(b"IKCFG_ST") + 8, image.index(b"IKCFG_ED")
        bad = image[:start] + gzip.compress(original + b"# authored mismatch\n", mtime=0) + image[end:]
        hash22.replace_public(self.bundle, self.record, "Image", bad)
        self.pin = hash22.save_record(self.bundle, self.record)
        with self.assertRaisesRegex(ValueError, "Image/config binding"):
            self.read()

    def test_actual_config_bytes_must_match_both_manifest_and_effective_declaration(self):
        self.enable()
        config = (self.bundle / "config").read_bytes()
        for field, value in (("bytes", len(config) + 1), ("bytes", True),
                             ("sha256", "0"*64), ("mode", "0600")):
            record = copy.deepcopy(self.record); record["public_files"]["config"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                consumer.check_l3_icc_memory_snapshot_inputs(record, {"config": config}, msm_inputs=True)
        for actual in (config + b"# changed\n", b"", None, bytearray(config)):
            with self.subTest(actual_type=type(actual).__name__), self.assertRaises(ValueError):
                consumer.check_l3_icc_memory_snapshot_inputs(self.record, {"config": actual}, msm_inputs=True)
        declaration = consumer.check_l3_icc_memory_snapshot_inputs(self.record, msm_inputs=True)
        self.assertFalse(declaration["consumer_effective_config_reverified"])
        self.assertFalse(declaration["consumer_image_ikconfig_reverified"])

    def test_debugfs_sources_are_declarations_and_duplicate_kconfig_must_agree(self):
        self.enable()
        for path in DEBUGFS_SOURCES:
            for field, value in (("bytes", True), ("sha256", "0"*64), ("mode", "644"), ("extra", 1)):
                record = copy.deepcopy(self.record)
                record["l3_memory_snapshot"]["source_identities"][path][field] = value
                with self.subTest(path=path, field=field), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
            record = copy.deepcopy(self.record); del record["l3_memory_snapshot"]["source_identities"][path]
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        for value in (None, {}, dict(DEBUGFS_SOURCES["lib/Kconfig.debug"], mode="0600"),
                      dict(DEBUGFS_SOURCES["lib/Kconfig.debug"], bytes=True)):
            record = copy.deepcopy(self.record)
            record["config_dependency_sources"]["fixed_sources"]["lib/Kconfig.debug"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        summary, _ = self.read()
        self.assertEqual(summary[KEY]["producer_memory_snapshot"]["source_identities"], DEBUGFS_SOURCES)
        self.assertFalse(summary[KEY]["consumer_debugfs_source_bytes_read"])

    def test_owned_35_leaves_and_declared_plans_require_no_new_public_endpoint(self):
        original_plans = self.usb, self.native, self.whole, self.plan
        self.enable()
        before = copy.deepcopy(self.record)
        with mock.patch.object(consumer.subprocess, "run") as execute, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            summary, raw = self.read()
            plans = self.plans()
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        execute.assert_not_called(); popen.assert_not_called()
        self.assertEqual(self.record, before)
        self.assertEqual(plans, original_plans)
        self.assertEqual((len(raw), len(summary["public_files"]), summary["new_signed_module_count"]), (35, 34, 28))
        self.assertNotIn("l3_icc_diagnostic_inputs", summary)
        self.assertTrue(summary[KEY]["consumer_effective_config_reverified"])
        self.assertTrue(summary[KEY]["consumer_image_ikconfig_reverified"])
        self.assertEqual(summary[KEY]["producer_source_declarations"], SOURCES)
        self.assertEqual(summary[KEY]["producer_memory_snapshot"], memory_claim(raw["config"]))
        self.assertEqual((summary[KEY]["producer_contract_base_operations"],
                          summary[KEY]["producer_contract_total_operations"],
                          summary[KEY]["producer_contract_appended_sequence"]), (43, 44, 44))
        for field in FALSE_FIELDS:
            self.assertIs(summary[KEY][field], False)
        for operation in (
                lambda: consumer.msm_module_plan(self.record),
                lambda: consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True),
                lambda: consumer.native_qbw_plan(self.record, self.usb, native_mdss=True),
                lambda: consumer.native_mdss_plan(self.record, self.usb, self.native)):
            with self.assertRaises(ValueError):
                operation()

    def test_cli_explicit_input_read_and_mutually_exclusive_selectors(self):
        self.enable()
        argv = ["consumer", "check-msm-bundle", "--icc-kernel-bundle", str(self.bundle),
                "--icc-bundle-sha256", self.pin, "--l3-icc-memory-snapshot-inputs"]
        output = io.StringIO()
        with mock.patch("sys.argv", argv), contextlib.redirect_stdout(output):
            consumer.main()
        result = json.loads(output.getvalue())
        self.assertTrue(result["input_bytes_verified"])
        self.assertTrue(result["retained_input_bytes_verified"])
        self.assertFalse(result["guest_started"])
        self.assertEqual(result["bundle"][KEY]["diagnostic_profile"], PROFILE)
        for action, required in (
                ("build", ["--linux-source", "linux", "--dtc", "dtc", "--output", "out"]),
                ("run", ["--qemu", "qemu", "--qemu-source", "src", "--artifacts", "build", "--output", "out"]),
                ("check-msm-bundle", argv[2:-1])):
            args = ["consumer", action, *required, "--l3-icc-diagnostic-inputs", "--l3-icc-memory-snapshot-inputs"]
            stderr = io.StringIO()
            with self.subTest(action=action), mock.patch("sys.argv", args), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as raised:
                    consumer.main()
                self.assertEqual(raised.exception.code, 2)
                self.assertIn("argument --l3-icc-memory-snapshot-inputs: not allowed with argument "
                              "--l3-icc-diagnostic-inputs", stderr.getvalue())
        for action in ("check-qce-hash-bundle", "check-bwmon-bundle"):
            args = argv[:]; args[1] = action
            with self.subTest(action=action), mock.patch("sys.argv", args), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                consumer.main()
            self.assertEqual(raised.exception.code, 2)

    def test_late_file_changes_or_extra_leaves_prevent_a_retained_input_receipt(self):
        self.enable()
        _, raw = self.read()
        config = self.bundle / "config"; original = config.read_bytes()
        config.write_bytes(original + b"# late mutation\n")
        with self.assertRaises(ValueError):
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        config.write_bytes(original)
        extra = self.bundle / "l3-memory-snapshot"; extra.write_bytes(b"not a public payload\n")
        with self.assertRaises(ValueError):
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        extra.unlink()
        verify = consumer.verify_cpufreq_bundle_retained
        def replace_leaf(directory, captured):
            target = directory / "config"
            target.unlink()
            target.symlink_to(self.root / "not-a-config")
            return verify(directory, captured)
        output = io.StringIO()
        with mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=replace_leaf), \
             contextlib.redirect_stdout(output), self.assertRaises(ValueError):
            consumer.inspect_msm_bundle(SimpleNamespace(
                icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin,
                l3_icc_memory_snapshot_inputs=True))
        self.assertEqual(output.getvalue(), "")

    def test_payload_revalidation_requires_same_selection_and_summary(self):
        self.enable()
        build, raw = self.owned_build(self.root)
        options = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True,
                       l3_icc_memory_snapshot_inputs=True)
        summary, actual = consumer.check_cpufreq_runtime_payloads(self.root, build, self.pin, **options)
        self.assertEqual(actual, raw)
        self.assertEqual(summary, build["icc_kernel_bundle"])
        for enabled in (False, 1, None):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                consumer.check_cpufreq_runtime_payloads(
                    self.root, build, self.pin, **dict(options, l3_icc_memory_snapshot_inputs=enabled))
        for mdss_enabled in (False, 1):
            with self.subTest(native_mdss=mdss_enabled), self.assertRaises(ValueError):
                consumer.check_cpufreq_runtime_payloads(
                    self.root, build, self.pin, **dict(options, native_mdss=mdss_enabled))
        stale = copy.deepcopy(build)
        del stale["icc_kernel_bundle"]["l3_icc_memory_snapshot_inputs"]
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, stale, self.pin, **options)
        stale = copy.deepcopy(build)
        stale["icc_kernel_bundle"]["l3_icc_memory_snapshot_inputs"]["producer_contract_total_operations"] = 43
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, stale, self.pin, **options)
        header = self.root / "native-mdss-plan.h"; header.write_bytes(header.read_bytes() + b"changed\n")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, build, self.pin, **options)

    def test_retained_build_rejects_equal_values_of_different_json_types(self):
        self.enable()
        build, _ = self.owned_build(self.root)
        path = self.root / "build.json"
        for keys, value in ((("consumer_effective_config_reverified",), 1),
                            (("producer_memory_snapshot", "limits", "records"), 257.0)):
            changed = copy.deepcopy(build)
            target = changed["icc_kernel_bundle"][KEY]
            for name in keys[:-1]:
                target = target[name]
            self.assertEqual(target[keys[-1]], value)
            self.assertIsNot(type(target[keys[-1]]), type(value))
            target[keys[-1]] = value
            path.write_text(json.dumps(changed, sort_keys=True) + "\n")
            with self.subTest(keys=keys):
                with self.assertRaisesRegex(ValueError, "native build/bundle/plan/probe differs"):
                    consumer.check_cpufreq_runtime_payloads(
                        self.root, json.loads(path.read_text()), self.pin, usb_reference=True,
                        native_qce_bwmon=True, native_mdss=True, **{KEY: True})
                with self.assertRaisesRegex(ValueError, "native retained build record differs"):
                    consumer.native_qbw_capture(self.root, build)

    def test_run_missing_or_wrong_selection_rejects_before_executable_snapshot(self):
        self.enable()
        build, _ = self.owned_build(self.root)
        for index, enabled in enumerate((False, 1, None)):
            args = SimpleNamespace(
                output=self.root / ("rejected-run-" + str(index)), artifacts=self.root,
                ufs_reference=True, usb_reference=True, usb_synthetic_model_inputs=True,
                native_qce_bwmon=True, native_mdss=True, native_qce_smmu_sid=native.SID,
                l3_icc_memory_snapshot_inputs=enabled, icc_bundle_sha256=self.pin, timeout=600,
                qemu_contract=self.root / "authored-contract", qemu_contract_sha256="2"*64)
            with self.subTest(enabled=enabled), mock.patch.object(
                    consumer, "read_qemu_contract", return_value={
                        "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}), \
                 mock.patch.object(consumer, "snapshot_qemu") as snapshot, self.assertRaises(ValueError):
                consumer.run_guest(args)
            snapshot.assert_not_called()
            result = json.loads((args.output / "run.json").read_text())
            self.assertFalse(result["guest_checks_completed"])
            self.assertNotIn("qemu_launch_attempted", result)
            self.assertFalse((args.output / "launch.json").exists())

    def test_build_rejects_implicit_or_non_mdss_diagnostic_modes_before_compiling(self):
        self.enable()
        with mock.patch.object(consumer, "build_cpufreq") as selected:
            for values in ({"l3_icc_memory_snapshot_inputs": 1},
                           {"cpufreq_reference": False}, {"native_mdss": False}):
                with self.subTest(values=values), self.assertRaises(ValueError):
                    consumer.build(self.build_args(**values))
            selected.assert_not_called()
            consumer.build(self.build_args())
            self.assertIs(selected.call_args.args[0].l3_icc_memory_snapshot_inputs, True)
        with mock.patch.object(consumer.subprocess, "run") as compile_boundary, self.assertRaises(ValueError):
            consumer.build_cpufreq(self.build_args(l3_icc_memory_snapshot_inputs=False))
        compile_boundary.assert_not_called()

    def test_build_final_revalidation_retains_diagnostic_selection_without_new_compile_flags(self):
        plain_bundle = self.root / "ordinary-bundle"
        shutil.copytree(self.bundle, plain_bundle)
        plain_args = self.build_args(
            output=self.root / "compiled-ordinary", icc_kernel_bundle=plain_bundle,
            l3_icc_memory_snapshot_inputs=False)
        self.enable()
        args = self.build_args()
        def compile_fixture(argv, *, stdout, env=None, **kwargs):
            # No compiler/DT tool is executed. Produce inert bytes at its boundary.
            if "-o" in argv:
                target = Path(argv[argv.index("-o") + 1])
                target.write_bytes(native.dummy_elf() if target.name in ("init", consumer.NATIVE_QBW_PROBE)
                                   else b"authored DT output")
            elif env and "OUTPUT_DTB" in env:
                Path(env["OUTPUT_DTB"]).write_bytes(b"authored baseline DT")
            return SimpleNamespace(returncode=0)
        dt = {"tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=compile_fixture))
            stack.enter_context(mock.patch.object(consumer, "cpufreq_dt_sources", return_value={"authored": True}))
            stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value=dt))
            for name in ("check_usb_reference_dtb", "check_native_qbw_dtb", "check_native_mdss_dtb"):
                stack.enter_context(mock.patch.object(consumer, name, return_value={"authored": True}))
            payload_gate = stack.enter_context(mock.patch.object(
                consumer, "check_native_qbw_payloads", wraps=consumer.check_native_qbw_payloads))
            retention = stack.enter_context(mock.patch.object(
                consumer, "verify_cpufreq_bundle_retained", wraps=consumer.verify_cpufreq_bundle_retained))
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.build_cpufreq(plain_args)
                consumer.build_cpufreq(args)
        plain = json.loads((plain_args.output / "build.json").read_text())
        build = json.loads((args.output / "build.json").read_text())
        self.assertTrue(build["build_completed"])
        self.assertFalse(build["guest_started"])
        def commands(record, output):
            return [(call["name"], [word.replace(str(output), "<output>") for word in call["argv"]])
                    for call in record["commands"]]
        self.assertEqual(commands(build, args.output), commands(plain, plain_args.output))
        self.assertNotIn(KEY, plain["icc_kernel_bundle"])
        self.assertEqual(build["inputs"]["init_source"], plain["inputs"]["init_source"])
        self.assertEqual(build["inputs"]["new_signed_modules"], 28)
        self.assertEqual(build["icc_kernel_bundle"]["l3_icc_memory_snapshot_inputs"]["diagnostic_profile"], PROFILE)
        self.assertIs(payload_gate.call_args.kwargs["l3_icc_memory_snapshot_inputs"], True)
        self.assertEqual([call.args[0] for call in retention.call_args_list],
                         [plain_bundle, plain_args.output / "icc-bundle",
                          self.bundle, args.output / "icc-bundle"])
        self.assertFalse(any("l3-icc-memory-snapshot" in value or "L3_ICC_MEMORY" in value
                             for call in build["commands"] for value in call["argv"]))
        consumer.check_cpufreq_runtime_payloads(args.output, build, self.pin, usb_reference=True,
            native_qce_bwmon=True, native_mdss=True, l3_icc_memory_snapshot_inputs=True)
        path = args.output / "icc-bundle/bundle.json"; path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(args.output, build, self.pin, usb_reference=True,
                native_qce_bwmon=True, native_mdss=True, l3_icc_memory_snapshot_inputs=True)

    def test_run_launch_and_failure_retention_bind_input_without_command_or_fd_changes(self):
        self.enable()
        usb_plan, native_plan, whole, plan = self.plans()
        serial = mdss.serial_fixture(usb_plan, native_plan, whole, plan, self.pin, self.probe)
        old = legacy.ConsumerAcceptanceTests(); old.setUp()
        self.addCleanup(old.doCleanups)
        harness = self.root / "run-harness"; harness.mkdir()
        # This existing fixture replaces QEMU, guard/source qualification and DT.
        source_loader = consumer.load_guard
        args = old._run_fixture(harness, serial.decode("ascii"))
        qemu_guard_loader = consumer.load_guard
        args.timeout = 600
        for key in ("ufs_reference", "usb_reference", "usb_synthetic_model_inputs",
                    "native_qce_bwmon", "native_mdss", "l3_icc_memory_snapshot_inputs"):
            setattr(args, key, True)
        args.native_qce_smmu_sid = native.SID
        args.icc_bundle_sha256 = self.pin
        args.qemu_contract = harness / "contract.json"; args.qemu_contract_sha256 = "2" * 64
        build, _ = self.owned_build(args.artifacts)
        source_raw = b"authored source identity fixture\n"
        for name in ("hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c",
                     "hw/misc/qcom-devfreq-fw.c", "hw/intc/qcom-pdc.c",
                     "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
                     "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                     "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events",
                     "hw/misc/qcom-sm8250-qce-bam-sha256.c", "hw/misc/qcom-sm8250-bwmon.c",
                     "hw/misc/qcom-sm8250-dispcc.c", "hw/misc/qcom-mdss-gdsc.c",
                     "hw/misc/qcom-sm8250-mdss-ubwc.c", "hw/misc/qcom-sm8250-mdss-rsc.c",
                     "hw/display/qcom-sm8250-dp-host.c", "hw/display/qcom-sm8250-dp-host-core.c",
                     "include/hw/display/qcom-sm8250-dp-host.h",
                     "include/hw/display/qcom-sm8250-dp-host-core.h"):
            path = args.qemu_source / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source_raw)
        parser_inputs = []
        def load_fixture(name, raw, path):
            if name == "consumer_model_only":
                return qemu_guard_loader(name, raw, path)
            self.assertEqual(name, "consumer_native_qce_probe")
            self.assertEqual(path, consumer.HERE / "qce_native_hash_probe.py")
            parser_inputs.append({"bytes": len(raw), "sha256": consumer.sha(raw)})
            return source_loader(name, raw, path)
        with contextlib.ExitStack() as stack:
            # Preserve both final-retention calls into the actual verified AF parser.
            stack.enter_context(mock.patch.object(consumer, "load_guard", side_effect=load_fixture))
            for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                stack.enter_context(mock.patch.object(consumer, key, consumer.sha(source_raw)))
            stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={
                "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
            for function, key in (("check_usb_reference_dtb", "usb_dt_contract"),
                                  ("check_native_qbw_dtb", "native_qce_bwmon_dt"),
                                  ("check_native_mdss_dtb", "native_mdss_dt")):
                stack.enter_context(mock.patch.object(consumer, function, return_value=build[key]))
            prior = consumer.subprocess.run.side_effect
            def guest_fixture(argv, stdout, **kwargs):
                (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                return prior(argv, stdout, **kwargs)
            executed = stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=guest_fixture))
            # This deliberate control-flow verdict is not the real trace validator.
            stack.enter_context(mock.patch.object(consumer, "validate_profile_run", side_effect=ValueError(
                "selected CPU transition lacks the derived L3 request; authored control-flow rejection")))
            command_gate = stack.enter_context(mock.patch.object(consumer, "command", wraps=consumer.command))
            payload_gate = stack.enter_context(mock.patch.object(
                consumer, "check_cpufreq_runtime_payloads", wraps=consumer.check_cpufreq_runtime_payloads))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "derived L3 request"):
                consumer.run_guest(args)
        executed.assert_called_once()
        launch = json.loads((args.output / "launch.json").read_text())
        result = json.loads((args.output / "run.json").read_text())
        self.assertEqual(launch["icc_kernel_bundle"], build["icc_kernel_bundle"])
        self.assertEqual(result["icc_kernel_bundle"], build["icc_kernel_bundle"])
        self.assertFalse(result["guest_checks_completed"])
        self.assertEqual(parser_inputs, [build["native_qce_bwmon_sources"]["qce_native_hash_probe.py"]] * 2)
        self.assertTrue(result["qce_native_hash"]["observation"]["probe"]["verification_completed"])
        self.assertTrue(result["qce_native_hash"]["retained_inputs_verified"])
        self.assertTrue(result["bwmon_native"]["retained_inputs_verified"])
        self.assertTrue(result["mdss_native"]["retained_bundle_verified"])
        self.assertTrue(result["mdss_native"]["retained_inputs_verified"])
        self.assertIn("authored control-flow rejection", result["error"])
        self.assertIs(payload_gate.call_args.kwargs["l3_icc_memory_snapshot_inputs"], True)
        self.assertNotIn("l3_icc_memory_snapshot_inputs", command_gate.call_args.kwargs)
        self.assertNotIn("l3_icc_diagnostic_inputs", command_gate.call_args.kwargs)
        self.assertFalse(any("l3-icc-memory-snapshot" in value for value in result["argv"]))
        fds = args.boundary_observations["pass_fds"]
        self.assertEqual(len(fds), 7)
        self.assertEqual(len(set(fds)), 7)
        for fd in fds:
            with self.assertRaises(OSError):
                os.fstat(fd)
        for field in FALSE_FIELDS:
            self.assertIs(result["icc_kernel_bundle"][KEY][field], False)
        self.assertFalse(any(name.startswith("l3-memory") or "snapshot-envelope" in name
                             for name in result))

if __name__ == "__main__":
    unittest.main()
