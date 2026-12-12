#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned QFPROM input/retention fixtures; no guest, compiler or hardware runs.

Only the new input selection and source-retention contract is under test.
Real bundle/header/AF parsers operate on the existing authored fixtures.
Subprocess, executable qualification and DT decoding are explicit boundaries.
"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_l3_icc_diagnostic_inputs as inputs
import test_native_mdss_consumer as mdss
import test_native_qce_bwmon_consumer as native
import test_mm8013_ktz_consumer as legacy
import test_usb_consumer as usb
import test_cpufreq_consumer as cpu

WORD = "0x40000000"
KEY = "native_qfprom_word_reference"
RUNTIME_KEYS = (KEY + "_sources", KEY + "_retention")
SOURCES = {
    "hw/misc/qcom-sm8250-qfprom-gpu.c": {
        "bytes": 14206, "sha256": "b8f73818274494fb5cd095494cbcc62ec69019fdfb5480f8d5565b7415985bfc"},
    "include/hw/misc/qcom-sm8250-qfprom-gpu.h": {
        "bytes": 667, "sha256": "e504ecec5d8bfec64baa2985e68a7e65947f6547795a6e22376b053906767620"},
    "tb371fc/docs/qfprom-gpu-physical-observation-20261129.json": {
        "bytes": 2049, "sha256": "fd6a36c4777cfd04da04ac01c279134854b20a2ddc9d5921690a3dad2054648a"},
    "tb371fc/docs/qfprom-gpu-mainline-word-reference-policy.json": {
        "bytes": 2989, "sha256": "7aede0d7ee51979955c975313d8ab6c677b9a81cd727b4e0a006ecd06cd97367"},
}
FALSE_FIELDS = (
    "automatic_word_generation_or_padding", "historical_policy_native_value_selected",
    "legacy_byte_or_slope_selected", "physical_word_observed", "calibration_observed",
    "native_gpu_qualified", "physical_hardware_tested",
    "word_mode_migration_or_snapshots_supported", "actual_pre_word_compatibility_qualified",
)


class NativeQfpromWordReferenceTests(unittest.TestCase):
    def setUp(self):
        # Reuse the owned MSM28 + UFS input fixture, without its diagnostic flag.
        fixture = inputs.L3IccDiagnosticInputTests("runTest")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        for name in ("root", "bundle", "record", "pin", "usb", "native", "whole", "plan", "probe"):
            setattr(self, name, getattr(fixture, name))

    def configuration(self, value=WORD):
        return consumer.native_qfprom_word_configuration(
            value, consumer.CPUFREQ_PROFILE, native_mdss=True)

    def read(self):
        return consumer.read_cpufreq_bundle(self.bundle, self.pin, msm_inputs=True)

    def plans(self):
        usb_plan = consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True)
        native_plan = consumer.native_qbw_plan(self.record, usb_plan, native_mdss=True)
        whole = consumer.msm_module_plan(self.record)
        plan = consumer.native_mdss_plan(self.record, usb_plan, native_plan)
        return usb_plan, native_plan, whole, plan

    def owned_build(self, out, selected=WORD):
        # This existing helper builds actual owned archive/header bytes. Its
        # self.read/self.plans dispatch here keeps the bundle non-diagnostic.
        build, raw = inputs.L3IccDiagnosticInputTests.owned_build(self, out)
        if selected is not None:
            build[KEY] = self.configuration(selected)
        (out / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")
        return build, raw

    def build_args(self, **changes):
        values = dict(l3_icc_diagnostic_inputs=False, native_qfprom_word_reference=WORD)
        values.update(changes)
        return inputs.L3IccDiagnosticInputTests.build_args(self, **values)

    def source_fixture(self, root):
        # The expected source identities are replaced only inside host fixture
        # contexts. No authored bytes masquerade as the four production files.
        expected = {}
        for name in SOURCES:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("authored source fixture " + name + "\n").encode("ascii"))
            expected[name] = consumer.identity(path)
        return expected

    def test_input_requires_exact_literal_and_native_mdss_without_defaults(self):
        self.assertIsNone(self.configuration(None))
        for value in (False, True, 2, 0x40000000, b"0x40000000", "", "0x02", "0x40",
                      "0X40000000", "40000000", "0x040000000", "0x40000000 ",
                      " 0x40000000", "0x40000001", "0x00000000", "0x60000000"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.configuration(value)
        for profile, enabled in ((consumer.PROFILE, True), (consumer.CPUFREQ_PROFILE, False),
                                 (consumer.CPUFREQ_PROFILE, 1), (consumer.CPUFREQ_PROFILE, "true")):
            with self.subTest(profile=profile, enabled=enabled), self.assertRaises(ValueError):
                consumer.native_qfprom_word_configuration(WORD, profile, native_mdss=enabled)
        selected = self.configuration()
        self.assertEqual(selected["schema"], "tb371fc-native-qfprom-word-reference-v1")
        self.assertEqual(selected["word_literal"], WORD)
        self.assertEqual(selected["source_commit"], "4409e9e210450043bd01065cbf1c2e7ce7e553c3")
        self.assertEqual(selected["source_identities"], SOURCES)
        self.assertEqual(selected["known_field_mask"], "0xe0000000")
        self.assertEqual(selected["known_field_value"], WORD)
        self.assertEqual(selected["unknown_physical_mask"], "0x1fffffff")
        self.assertEqual(selected["synthetic_zero_mask"], "0x1fffffff")
        self.assertEqual(selected["decoded_named_cell_value"], 2)
        for key in FALSE_FIELDS:
            self.assertIs(selected[key], False)

    def test_build_run_binding_rejects_orphan_metadata_and_changed_policy(self):
        self.assertIsNone(consumer.bind_native_qfprom_word(
            None, consumer.CPUFREQ_PROFILE, {}, native_mdss=True))
        for key in (KEY, *RUNTIME_KEYS):
            for value in (None, {}, self.configuration()):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    consumer.bind_native_qfprom_word(
                        None, consumer.CPUFREQ_PROFILE, {key: value}, native_mdss=True)
        build = {KEY: self.configuration()}
        self.assertEqual(consumer.bind_native_qfprom_word(
            WORD, consumer.CPUFREQ_PROFILE, build, native_mdss=True), self.configuration())
        changes = (
            ("word_literal", "0x60000000"), ("known_field_mask", "0xffffffff"),
            ("synthetic_zero_mask", "0x00000000"), ("decoded_named_cell_value", True),
            ("historical_policy_native_value_selected", True), ("physical_word_observed", True),
            ("actual_pre_word_compatibility_qualified", True), ("calibration_observed", 0),
        )
        for key, value in changes:
            changed = copy.deepcopy(build)
            changed[KEY][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                consumer.bind_native_qfprom_word(
                    WORD, consumer.CPUFREQ_PROFILE, changed, native_mdss=True)
        for name in SOURCES:
            changed = copy.deepcopy(build)
            changed[KEY]["source_identities"][name]["sha256"] = "0" * 64
            with self.subTest(source=name), self.assertRaises(ValueError):
                consumer.bind_native_qfprom_word(
                    WORD, consumer.CPUFREQ_PROFILE, changed, native_mdss=True)
        for key in RUNTIME_KEYS:
            changed = {**copy.deepcopy(build), key: {}}
            with self.subTest(runtime_only=key), self.assertRaises(ValueError):
                consumer.bind_native_qfprom_word(
                    WORD, consumer.CPUFREQ_PROFILE, changed, native_mdss=True)
        with self.assertRaises(ValueError):
            consumer.bind_native_qfprom_word(WORD, consumer.CPUFREQ_PROFILE, {}, native_mdss=True)

    def test_command_changes_only_two_machine_properties_when_selected(self):
        options = mdss.command_options()
        options["native_mdss"] = True
        old = consumer.command(Path("/qemu"), Path("/inputs"), **options)
        explicit_none = consumer.command(
            Path("/qemu"), Path("/inputs"), **options, native_qfprom_word_reference=None)
        self.assertEqual(old, explicit_none)
        self.assertFalse(any("qfprom" in item for item in old))
        selected = consumer.command(
            Path("/qemu"), Path("/inputs"), **options, native_qfprom_word_reference=WORD)
        machine_index = old.index("-machine") + 1
        suffix = ",qfprom-gpu-enabled=on,qfprom-gpu-speed-bin-word=0x40000000"
        self.assertEqual(selected[machine_index], old[machine_index] + suffix)
        restored = selected[:]
        restored[machine_index] = restored[machine_index].removesuffix(suffix)
        self.assertEqual(restored, old)
        self.assertEqual(selected[machine_index].count("qfprom-gpu-enabled="), 1)
        self.assertEqual(selected[machine_index].count("qfprom-gpu-speed-bin-word="), 1)
        self.assertNotIn("speed-bin-byte=", selected[machine_index])
        self.assertNotIn("isense-slope-word=", selected[machine_index])
        self.assertEqual(selected[selected.index("-append") + 1], old[old.index("-append") + 1])
        options["native_mdss"] = False
        with self.assertRaises(ValueError):
            consumer.command(Path("/qemu"), Path("/inputs"), **options, native_qfprom_word_reference=WORD)

    def test_cli_keeps_literal_as_string_and_default_none_for_build_and_run(self):
        cases = (
            ("build", "build", ["--linux-source", "/linux", "--dtc", "/dtc", "--output", "/out"]),
            ("run", "run_guest", ["--qemu", "/qemu", "--qemu-source", "/source",
                                 "--artifacts", "/inputs", "--output", "/out"]),
        )
        for action, function, required in cases:
            for value in (None, WORD):
                argv = ["consumer", action, *required]
                if value is not None:
                    argv += ["--native-qfprom-word-reference", value]
                with self.subTest(action=action, value=value), \
                     mock.patch.object(consumer.sys, "argv", argv), \
                     mock.patch.object(consumer, function) as called:
                    consumer.main()
                called.assert_called_once()
                actual = called.call_args.args[0].native_qfprom_word_reference
                self.assertEqual(actual, value)
                if value is not None:
                    self.assertIs(type(actual), str)

    def test_actual_source_capture_rejects_content_missing_and_symlink(self):
        for index, mutation in enumerate(("content", "missing", "symlink")):
            root = self.root / ("capture-" + str(index))
            expected = self.source_fixture(root)
            path = root / next(iter(SOURCES))
            with mock.patch.object(consumer, "NATIVE_QFPROM_WORD_SOURCES", expected):
                capture = consumer.native_qfprom_word_capture(root)
                consumer.verify_native_qfprom_word_capture(root, capture)
                raw = path.read_bytes()
                if mutation == "content":
                    path.write_bytes(b"A" + raw[1:])
                elif mutation == "missing":
                    path.unlink()
                else:
                    target = root / "owned-target"; target.write_bytes(raw)
                    path.unlink(); path.symlink_to(target)
                with self.subTest(mutation=mutation), self.assertRaises((OSError, ValueError)):
                    consumer.native_qfprom_word_capture(root)
                record = {"error": "original strict rejection", "guest_checks_completed": False}
                self.assertFalse(consumer.retain_native_qfprom_word(record, root, capture))
                self.assertEqual(record["error"], "original strict rejection")
                self.assertFalse(record["guest_checks_completed"])
                self.assertEqual(record[RUNTIME_KEYS[1]]["source_count"], 4)
                self.assertLessEqual(len(record[RUNTIME_KEYS[1]]["error"]), 240)

    def test_source_retention_rejects_same_bytes_new_inode_and_incomplete_capture(self):
        root = self.root / "source-retention"
        expected = self.source_fixture(root)
        with mock.patch.object(consumer, "NATIVE_QFPROM_WORD_SOURCES", expected):
            capture = consumer.native_qfprom_word_capture(root)
            result = {}
            self.assertTrue(consumer.retain_native_qfprom_word(result, root, capture))
            self.assertEqual(result[RUNTIME_KEYS[1]], {"verified": True, "source_count": 4})
            path = root / list(SOURCES)[-1]
            replacement = path.with_name(path.name + ".owned-replacement")
            replacement.write_bytes(path.read_bytes())
            self.assertNotEqual(path.stat().st_ino, replacement.stat().st_ino)
            os.replace(replacement, path)
            self.assertEqual(consumer.identity(path), expected[list(SOURCES)[-1]])
            self.assertFalse(consumer.retain_native_qfprom_word(result, root, capture))
            for incomplete in (None, {}, {key: value for key, value in capture.items()
                                          if key != next(iter(capture))}):
                with self.subTest(incomplete=incomplete is None):
                    self.assertFalse(consumer.retain_native_qfprom_word(result, root, incomplete))

    def test_payload_revalidation_requires_selection_and_preserves_bundle_and_headers(self):
        out = self.root / "owned-inputs"
        build, raw = self.owned_build(out)
        before = {name: consumer.identity(out / name) for name in (
            "Image", "init", "initramfs.cpio.gz", "native-mdss-plan.h",
            "native-qce-bwmon-plan.h", "usb-module-plan.h")}
        options = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True)
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(out, build, self.pin, **options)
        observed, kept = consumer.check_cpufreq_runtime_payloads(
            out, build, self.pin, **options, native_qfprom_word_reference=WORD)
        self.assertEqual(kept, raw)
        self.assertEqual(observed, build["icc_kernel_bundle"])
        self.assertNotIn("diagnostic_profile", json.loads(raw["bundle.json"]))
        self.assertEqual(before, {name: consumer.identity(out / name) for name in before})
        changed = copy.deepcopy(build); changed[KEY]["source_identities"] = {}
        with self.assertRaises(ValueError):
            consumer.check_native_qbw_payloads(
                out, changed, self.pin, native_mdss=True, native_qfprom_word_reference=WORD)
        old = copy.deepcopy(build); del old[KEY]
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(
                out, old, self.pin, **options, native_qfprom_word_reference=WORD)
        self.assertEqual(consumer.check_cpufreq_runtime_payloads(out, old, self.pin, **options)[1], raw)
        (out / "icc-bundle/bundle.json").write_bytes(raw["bundle.json"] + b" ")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(
                out, build, self.pin, **options, native_qfprom_word_reference=WORD)

    def test_build_records_selection_and_final_revalidation_without_qemu_source(self):
        args = self.build_args()
        self.assertFalse(hasattr(args, "qemu_source"))
        def compile_fixture(argv, *, stdout, env=None, **kwargs):
            # No compiler or DT tool runs; the existing payload/header gates
            # inspect owned inert output bytes after this explicit boundary.
            if "-o" in argv:
                target = Path(argv[argv.index("-o") + 1])
                target.write_bytes(native.dummy_elf() if target.name in ("init", consumer.NATIVE_QBW_PROBE)
                                   else b"authored DT output")
            elif env and "OUTPUT_DTB" in env:
                Path(env["OUTPUT_DTB"]).write_bytes(b"authored baseline DT")
            return SimpleNamespace(returncode=0)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=compile_fixture))
            stack.enter_context(mock.patch.object(consumer, "cpufreq_dt_sources", return_value={"authored": True}))
            stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
            for name in ("check_usb_reference_dtb", "check_native_qbw_dtb", "check_native_mdss_dtb"):
                stack.enter_context(mock.patch.object(consumer, name, return_value={"authored": True}))
            gate = stack.enter_context(mock.patch.object(
                consumer, "check_native_qbw_payloads", wraps=consumer.check_native_qbw_payloads))
            source_capture = stack.enter_context(mock.patch.object(
                consumer, "native_qfprom_word_capture", side_effect=AssertionError("build read QEMU sources")))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                consumer.build(args)
        source_capture.assert_not_called()
        build = json.loads((args.output / "build.json").read_text())
        self.assertTrue(build["build_completed"])
        self.assertFalse(build["guest_started"])
        self.assertEqual(build[KEY], self.configuration())
        self.assertEqual(json.loads(output.getvalue())[KEY], self.configuration())
        self.assertEqual(gate.call_args.kwargs["native_qfprom_word_reference"], WORD)
        for key in RUNTIME_KEYS:
            self.assertNotIn(key, build)
        self.assertFalse(any("qfprom" in value.lower() for row in build["commands"] for value in row["argv"]))
        for changes in ({"cpufreq_reference": False}, {"native_mdss": False},
                        {"native_qfprom_word_reference": 0x40000000}):
            with self.subTest(changes=changes), mock.patch.object(consumer, "build_cpufreq") as started:
                with self.assertRaises(ValueError):
                    consumer.build(self.build_args(**changes))
                started.assert_not_called()

    def test_run_rejects_missing_changed_or_orphan_selection_before_qemu_capture(self):
        out = self.root / "rejected-inputs"
        build, _ = self.owned_build(out)
        changes = (
            (None, copy.deepcopy(build)),
            (WORD, {key: value for key, value in build.items() if key != KEY}),
            (None, {**{key: value for key, value in build.items() if key != KEY}, RUNTIME_KEYS[0]: {}}),
        )
        for index, (value, data) in enumerate(changes):
            (out / "build.json").write_text(json.dumps(data) + "\n")
            args = SimpleNamespace(output=self.root / ("rejected-run-" + str(index)),
                artifacts=out, ufs_reference=True, usb_reference=True, usb_synthetic_model_inputs=True,
                native_qce_bwmon=True, native_mdss=True, native_qce_smmu_sid=native.SID,
                native_qfprom_word_reference=value, timeout=600)
            with self.subTest(value=value), mock.patch.object(consumer, "snapshot_qemu") as captured:
                with self.assertRaisesRegex(ValueError, "QFPROM word"):
                    consumer.run_guest(args)
                captured.assert_not_called()
            result = json.loads((args.output / "run.json").read_text())
            self.assertFalse(result["guest_checks_completed"])
            self.assertNotIn("qemu_launch_attempted", result)

    def test_run_retains_sources_after_strict_failure_and_rejects_late_source_change(self):
        for index, stage in enumerate(("strict-error", "strict-error-with-source-change", "late-only-source-change")):
            change_source = stage == "strict-error-with-source-change"
            late_change = stage == "late-only-source-change"
            usb_plan, native_plan, whole, plan = self.plans()
            serial = (mdss.serial_fixture(usb_plan, native_plan, whole, plan, self.pin, self.probe) +
                      cpu.ufs_serial_fixture())
            old = legacy.ConsumerAcceptanceTests(); old.setUp()
            self.addCleanup(old.doCleanups)
            harness = self.root / ("run-harness-" + str(index)); harness.mkdir()
            source_loader = consumer.load_guard
            args = old._run_fixture(harness, serial.decode("ascii"))
            qemu_guard_loader = consumer.load_guard
            try:
                args.timeout = 600
                for key in ("ufs_reference", "usb_reference", "usb_synthetic_model_inputs",
                            "native_qce_bwmon", "native_mdss"):
                    setattr(args, key, True)
                args.native_qce_smmu_sid = native.SID
                args.native_qfprom_word_reference = WORD
                args.icc_bundle_sha256 = self.pin
                args.qemu_contract = harness / "contract.json"; args.qemu_contract_sha256 = "2" * 64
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
                expected = self.source_fixture(args.qemu_source)
                parser_inputs = []
                def load_fixture(name, raw, path):
                    if name == "consumer_model_only":
                        return qemu_guard_loader(name, raw, path)
                    self.assertEqual(name, "consumer_native_qce_probe")
                    parser_inputs.append({"bytes": len(raw), "sha256": consumer.sha(raw)})
                    return source_loader(name, raw, path)
                with contextlib.ExitStack() as stack:
                    stack.enter_context(mock.patch.object(consumer, "NATIVE_QFPROM_WORD_SOURCES", expected))
                    build, _ = self.owned_build(args.artifacts)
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
                        result = prior(argv, stdout, **kwargs)
                        file_node = json.loads(argv[argv.index("-blockdev") + 1])
                        self.assertEqual(file_node["node-name"], "ufs-reference-file")
                        fd = int(Path(file_node["filename"]).name)
                        self.assertEqual(os.pwrite(fd, consumer.ufs_payload(), consumer.UFS_IO_OFFSET),
                                         consumer.UFS_IO_BYTES)
                        if change_source:
                            path = args.qemu_source / list(expected)[-1]
                            path.write_bytes(path.read_bytes() + b"changed after launch\n")
                        return result
                    executed = stack.enter_context(mock.patch.object(
                        consumer.subprocess, "run", side_effect=guest_fixture))
                    # These are control-flow verdicts, not real CPU/L3
                    # qualification. Every independent child still uses its
                    # actual parser/retention over the authored records.
                    original_error = "selected CPU transition lacks the derived L3 request; authored control-flow rejection"
                    error = "native QFPROM word source retention failed" if late_change else original_error
                    if late_change:
                        stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                                                              return_value={"guest_checks_completed": True}))
                    else:
                        stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                                                              side_effect=ValueError(original_error)))
                    retain_actual = consumer.retain_native_qfprom_word
                    retention_calls = []
                    def retain_then_change(*positional):
                        verified = retain_actual(*positional)
                        retention_calls.append(verified)
                        if late_change and len(retention_calls) == 1:
                            self.assertTrue(verified)
                            path = args.qemu_source / list(expected)[-1]
                            path.write_bytes(path.read_bytes() + b"changed only after first retention\n")
                        return verified
                    stack.enter_context(mock.patch.object(consumer, "retain_native_qfprom_word",
                                                          side_effect=retain_then_change))
                    with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(
                            ValueError, "source retention failed" if late_change else "derived L3 request"):
                        consumer.run_guest(args)
                executed.assert_called_once()
                launch = json.loads((args.output / "launch.json").read_text())
                result = json.loads((args.output / "run.json").read_text())
                self.assertEqual(launch[KEY], build[KEY])
                self.assertEqual(result[KEY], build[KEY])
                self.assertEqual(launch[RUNTIME_KEYS[0]], expected)
                self.assertEqual(result[RUNTIME_KEYS[0]], expected)
                self.assertIs(result[RUNTIME_KEYS[1]]["verified"], not change_source and not late_change)
                self.assertEqual(retention_calls, [True, False] if late_change else [not change_source])
                self.assertEqual(result[RUNTIME_KEYS[1]]["source_count"], 4)
                self.assertEqual(result["error"], error)
                self.assertFalse(result["guest_checks_completed"])
                self.assertEqual(parser_inputs, [build["native_qce_bwmon_sources"]["qce_native_hash_probe.py"]] * 2)
                self.assertTrue(result["qce_native_hash"]["retained_inputs_verified"])
                self.assertTrue(result["mdss_native"]["retained_inputs_verified"])
                for key in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native", "mdss_native"):
                    self.assertTrue(result[key]["passed"])
                machine = result["guard_validated_argv"][result["guard_validated_argv"].index("-machine") + 1]
                self.assertTrue(machine.endswith(",qfprom-gpu-enabled=on,qfprom-gpu-speed-bin-word=0x40000000"))
                fds = args.boundary_observations["pass_fds"]
                self.assertEqual(len(fds), 7); self.assertEqual(len(set(fds)), 7)
                for fd in fds:
                    with self.assertRaises(OSError):
                        os.fstat(fd)
            finally:
                old.doCleanups()


if __name__ == "__main__":
    unittest.main()
