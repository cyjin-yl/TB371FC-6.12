#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored L3 diagnostic input contracts; no compiler, guest or CMS runs.

The existing signed-looking bundle, inert ELF and serial fixtures are owned
test bytes. Real admission, DAG, headers, payload checks, named-file retention
and descriptor bookkeeping operate on them. The build fixture replaces the
compiler and DT/source boundary; the run fixture replaces QEMU, guard/source
qualification, DT decoding and the strict runtime verdict explicitly.
"""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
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

PROFILE = "icc-l3-floor-observation-v1"
SOURCES = {
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 111785, "sha256": "8828e04240bd7707371445579f48b3dfffb2cb11af315e4cc1ad66ba8f1b4411",
        "mode": "0644"},
    "scripts/research/build/icc_kernel_bundle.json": {
        "bytes": 40118, "sha256": "cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499",
        "mode": "0644"},
    "mainline-port/backports/linux-6.12/icc-bundle/0007-interconnect-observe-l3-init-floor.patch": {
        "bytes": 2992, "sha256": "82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c",
        "mode": "0644"},
}
FALSE_FIELDS = (
    "consumer_producer_source_bytes_read", "consumer_preflight_receipt_read",
    "consumer_operation_receipts_reverified", "consumer_kernel_source_reverified",
    "native_l3_diagnostic_observed", "physical_or_guest_qualification",
)


def select_diagnostic(record):
    """Authored declarations only; there is deliberately no preflight payload."""
    record["diagnostic_profile"] = PROFILE
    record["producer"].setdefault("files", {}).update(copy.deepcopy(SOURCES))
    record["source_only_preflight"] = {
        "bytes": 1234, "sha256": consumer.sha(b"authored absent preflight"), "mode": "0644"}
    record["source_only_inventory_sha256"] = consumer.sha(b"authored absent source inventory")


class L3IccDiagnosticInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "icc-bundle"; self.bundle.mkdir()
        (self.record, self.pin, self.usb, self.native, self.whole,
         self.plan, self.probe) = mdss.input_fixture(self.bundle)
        # The native build still requires its existing UFS built-ins.
        keys = tuple(key.encode("ascii") + b"=" for key in consumer.UFS_CONFIG_KEYS)
        disabled = {("# " + key + " is not set").encode("ascii") for key in consumer.UFS_CONFIG_KEYS}
        lines = (self.bundle / "config").read_bytes().splitlines()
        config = b"\n".join(line for line in lines if not line.startswith(keys) and line not in disabled) + b"\n"
        config += "".join(key + "=y\n" for key in consumer.UFS_CONFIG_KEYS).encode("ascii")
        msm.replace_config(self.bundle, self.record, config)
        self.pin = hash22.save_record(self.bundle, self.record)

    def enable(self):
        select_diagnostic(self.record)
        self.pin = hash22.save_record(self.bundle, self.record)

    def read(self, enabled=True):
        return consumer.read_cpufreq_bundle(
            self.bundle, self.pin, msm_inputs=True, l3_icc_diagnostic_inputs=enabled)

    def plans(self):
        usb_plan = consumer.usb_module_plan(
            self.record, native_qce_bwmon=True, native_mdss=True, l3_icc_diagnostic_inputs=True)
        native_plan = consumer.native_qbw_plan(
            self.record, usb_plan, native_mdss=True, l3_icc_diagnostic_inputs=True)
        whole = consumer.msm_module_plan(self.record, l3_icc_diagnostic_inputs=True)
        plan = consumer.native_mdss_plan(
            self.record, usb_plan, native_plan, l3_icc_diagnostic_inputs=True)
        return usb_plan, native_plan, whole, plan

    def owned_build(self, out):
        """Real public bytes/archive/headers; inert ELF and authored DT bytes."""
        out.mkdir(exist_ok=True)
        retained = out / "icc-bundle"
        if retained != self.bundle:
            shutil.copytree(self.bundle, retained)
        summary, raw = self.read()
        usb_plan, native_plan, whole, plan = self.plans()
        summary.update(usb_module_plan=usb_plan, native_qce_bwmon_plan=native_plan, native_mdss_plan=plan)
        headers = mdss.compile_headers(
            self.record, self.pin, usb_plan, native_plan, whole, plan, self.probe)
        original = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        inert = native.dummy_elf()
        archive = consumer.replace_native_qbw_payloads(
            original, inert, {name: raw["modules/" + name] for name in consumer.MSM_MODULES},
            inert, native_mdss=True)
        for name, data in {
                "Image": raw["Image"], "init": inert, consumer.NATIVE_QBW_PROBE: inert,
                "initramfs.cpio.gz": gzip.compress(archive, mtime=0),
                "consumer.dtb": b"authored DT boundary", "round17-baseline.dtb": b"authored baseline DT",
                **headers}.items():
            (out / name).write_bytes(data)
        build = {
            "build_completed": True, "profile": consumer.CPUFREQ_PROFILE,
            "icc_kernel_bundle": summary,
            "tsens_reference_configuration": usb.tsens.CONFIG,
            "usb_reference_configuration": consumer.usb_reference_configuration(
                True, consumer.CPUFREQ_PROFILE, native_qce_bwmon=True, native_mdss=True),
            "ufs_reference_configuration": consumer.ufs_reference_configuration(True, consumer.CPUFREQ_PROFILE),
            "usb_model_input_configuration": consumer.usb_model_input_configuration(
                True, consumer.CPUFREQ_PROFILE, usb_reference=True, ufs_reference=True),
            "usb_model_input": consumer.build_usb_model_input(out),
            "usb_module_plan": usb_plan, "usb_module_header": consumer.identity(out / "usb-module-plan.h"),
            "native_qce_bwmon_configuration": consumer.native_qbw_configuration(
                True, consumer.CPUFREQ_PROFILE, usb=True, ufs=True, model_inputs=True,
                sid=native.SID, native_mdss=True),
            "native_qce_bwmon_plan": native_plan, "native_qce_bwmon_probe": self.probe,
            "native_qce_bwmon_header": consumer.identity(out / "native-qce-bwmon-plan.h"),
            "native_qce_bwmon_sources": consumer.native_qbw_sources(),
            "native_mdss_configuration": consumer.native_mdss_configuration(
                True, consumer.CPUFREQ_PROFILE, native_qce_bwmon=True),
            "native_mdss_plan": plan, "native_mdss_header": consumer.identity(out / "native-mdss-plan.h"),
            "native_mdss_kernel": consumer.check_native_mdss_kernel(raw),
            "usb_dt_contract": {"authored": "USB"}, "native_qce_bwmon_dt": {"authored": "QCE/BWMON"},
            "native_mdss_dt": {"authored": "MDSS"},
            "artifacts": {name: consumer.identity(out / name) for name in (
                "Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")},
        }
        (out / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")
        return build, raw

    def build_args(self, **changes):
        values = dict(output=self.root / "compiled", linux_source=self.root / "linux",
            dtc=self.root / "dtc", cc="fixture-compiler", cc_arg=[], cpp="fixture-cpp",
            cpufreq_reference=True, ufs_reference=True, usb_reference=True,
            usb_synthetic_model_inputs=True, native_qce_bwmon=True, native_mdss=True,
            native_qce_smmu_sid=native.SID, l3_icc_diagnostic_inputs=True,
            icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin,
            tsens_reference_version=usb.tsens.CONFIG["version_word"],
            tsens_reference_temperature_millicelsius=usb.tsens.CONFIG["temperature_millicelsius"],
            tsens_reference_boot_enable_mask=usb.tsens.CONFIG["boot_enable_mask"])
        values.update(changes)
        return SimpleNamespace(**values)

    def test_default_receipts_and_all_five_old_cohorts_remain_unchanged(self):
        for label, maker, options, count in (
                ("legacy", cpu.bundle_fixture, {}, 15),
                ("usb", usb.bundle_fixture, {"usb_reference": True}, 21),
                ("hash", hash22.bundle_fixture, {"qce_hash_inputs": True}, 22),
                ("bwmon", bwmon.fixture, {"bwmon_inputs": True}, 23),
                ("msm", msm.fixture, {"msm_inputs": True}, 28)):
            with self.subTest(label=label):
                path = self.root / label; path.mkdir()
                record, pin = maker(path)
                prior, _ = consumer.read_cpufreq_bundle(path, pin, **options)
                explicit, _ = consumer.read_cpufreq_bundle(
                    path, pin, **options, l3_icc_diagnostic_inputs=False)
                self.assertEqual(prior, explicit)
                self.assertEqual(prior["new_signed_module_count"], count)
                self.assertNotIn("l3_icc_diagnostic_inputs", prior)
                select_diagnostic(record)
                pin = hash22.save_record(path, record)
                with self.assertRaises(ValueError):
                    consumer.read_cpufreq_bundle(path, pin, **options)
                if count != 28:
                    with self.assertRaises(ValueError):
                        consumer.read_cpufreq_bundle(
                            path, pin, **options, l3_icc_diagnostic_inputs=True)

    def test_marker_presence_and_boolean_selection_fail_closed(self):
        with self.assertRaises(ValueError):
            self.read(True)  # An ordinary MSM28 bundle is not the diagnostic input.
        for marker in (None, False, "", "other-diagnostic", PROFILE):
            record = copy.deepcopy(self.record); record["diagnostic_profile"] = marker
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True)
        self.enable()
        for enabled in (0, 1, None, "true", [], {}):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                self.read(enabled)
            with self.assertRaises(ValueError):
                consumer.msm_module_plan(self.record, l3_icc_diagnostic_inputs=enabled)
        for selector in ({}, {"usb_reference": True}, {"qce_hash_inputs": True},
                         {"bwmon_inputs": True}, {"msm_inputs": True, "usb_reference": True}):
            with self.subTest(selector=selector), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, l3_icc_diagnostic_inputs=True, **selector)
        for marker in (None, "unknown", PROFILE + " "):
            record = copy.deepcopy(self.record); record["diagnostic_profile"] = marker
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)

    def test_each_fixed_producer_source_identity_is_exact(self):
        self.enable()
        for path in SOURCES:
            for field, value in (("bytes", True), ("bytes", SOURCES[path]["bytes"] + 1),
                                 ("sha256", "0" * 64), ("mode", "0600"), ("unexpected", 0)):
                record = copy.deepcopy(self.record)
                record["producer"]["files"][path][field] = value
                with self.subTest(path=path, field=field), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)
            record = copy.deepcopy(self.record); del record["producer"]["files"][path]
            with self.subTest(missing=path), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)
        record = copy.deepcopy(self.record); record["producer"]["files"] = []
        with self.assertRaises(ValueError):
            consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)

    def test_preflight_declaration_is_bounded_but_not_an_invented_future_pin(self):
        self.enable()
        for field, value in (("bytes", True), ("bytes", 0), ("bytes", 16*1024*1024+1),
                             ("sha256", "F"*64), ("sha256", "1"*63), ("mode", "644"),
                             ("mode", "0899"), ("unexpected", False)):
            record = copy.deepcopy(self.record); record["source_only_preflight"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)
        for value in (None, "", "g"*64):
            record = copy.deepcopy(self.record); record["source_only_inventory_sha256"] = value
            with self.subTest(inventory=value), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=True)
        self.record["source_only_preflight"] = {"bytes": 2345, "sha256": "7"*64, "mode": "0600"}
        self.pin = hash22.save_record(self.bundle, self.record)
        summary, raw = self.read()
        declaration = summary["l3_icc_diagnostic_inputs"]
        self.assertEqual(declaration["producer_source_only_preflight"], self.record["source_only_preflight"])
        self.assertFalse(declaration["consumer_preflight_receipt_read"])
        self.assertNotIn("source-only-preflight.json", raw)

    def test_owned_bytes_and_all_segmented_plans_keep_the_declared_graph(self):
        original_plans = self.usb, self.native, self.whole, self.plan
        self.enable()
        snapshot = copy.deepcopy(self.record)
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            summary, raw = self.read()
            plans = self.plans()
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        run.assert_not_called(); popen.assert_not_called()
        self.assertEqual(plans, original_plans)
        self.assertEqual(self.record, snapshot)
        self.assertEqual((len(raw), len(summary["public_files"]), summary["new_signed_module_count"]), (35, 34, 28))
        declaration = summary["l3_icc_diagnostic_inputs"]
        self.assertEqual(declaration["producer_source_declarations"], SOURCES)
        self.assertEqual((declaration["producer_contract_base_operations"],
                          declaration["producer_contract_total_operations"],
                          declaration["producer_contract_appended_sequence"]), (43, 44, 44))
        for name in FALSE_FIELDS:
            self.assertIs(declaration[name], False)
        for operation in (
                lambda: consumer.msm_module_plan(self.record),
                lambda: consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True),
                lambda: consumer.native_qbw_plan(self.record, self.usb, native_mdss=True),
                lambda: consumer.native_mdss_plan(self.record, self.usb, self.native)):
            with self.assertRaises(ValueError):
                operation()

    def test_cli_selection_and_final_named_bundle_retention(self):
        self.enable()
        argv = ["consumer", "check-msm-bundle", "--icc-kernel-bundle", str(self.bundle),
                "--icc-bundle-sha256", self.pin, "--l3-icc-diagnostic-inputs"]
        output = io.StringIO()
        with mock.patch("sys.argv", argv), contextlib.redirect_stdout(output):
            consumer.main()
        receipt = json.loads(output.getvalue())
        self.assertTrue(receipt["retained_input_bytes_verified"])
        self.assertEqual(receipt["bundle"]["l3_icc_diagnostic_inputs"]["diagnostic_profile"], PROFILE)
        self.assertFalse(receipt["guest_started"])
        for action in ("check-qce-hash-bundle", "check-bwmon-bundle"):
            changed = argv[:]; changed[1] = action
            with mock.patch("sys.argv", changed), contextlib.redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as raised:
                consumer.main()
            self.assertEqual(raised.exception.code, 2)
        for enabled in (False, 1):
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(ValueError):
                consumer.inspect_msm_bundle(SimpleNamespace(
                    icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin,
                    l3_icc_diagnostic_inputs=enabled))
            self.assertEqual(output.getvalue(), "")
        verify = consumer.verify_cpufreq_bundle_retained
        def changed(directory, raw):
            path = directory / "modules/msm.ko"
            path.write_bytes(path.read_bytes() + b"late change")
            return verify(directory, raw)
        output = io.StringIO()
        with mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=changed), \
             contextlib.redirect_stdout(output), self.assertRaises(ValueError):
            consumer.inspect_msm_bundle(SimpleNamespace(
                icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin, l3_icc_diagnostic_inputs=True))
        self.assertEqual(output.getvalue(), "")

    def test_payload_revalidation_requires_same_selection_and_summary(self):
        self.enable()
        build, raw = self.owned_build(self.root)
        options = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True,
                       l3_icc_diagnostic_inputs=True)
        summary, actual = consumer.check_cpufreq_runtime_payloads(self.root, build, self.pin, **options)
        self.assertEqual(actual, raw)
        self.assertEqual(summary, build["icc_kernel_bundle"])
        for enabled in (False, 1, None):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                consumer.check_cpufreq_runtime_payloads(
                    self.root, build, self.pin, **dict(options, l3_icc_diagnostic_inputs=enabled))
        for mdss_enabled in (False, 1):
            with self.subTest(native_mdss=mdss_enabled), self.assertRaises(ValueError):
                consumer.check_cpufreq_runtime_payloads(
                    self.root, build, self.pin, **dict(options, native_mdss=mdss_enabled))
        stale = copy.deepcopy(build)
        del stale["icc_kernel_bundle"]["l3_icc_diagnostic_inputs"]
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, stale, self.pin, **options)
        stale = copy.deepcopy(build)
        stale["icc_kernel_bundle"]["l3_icc_diagnostic_inputs"]["producer_contract_total_operations"] = 43
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, stale, self.pin, **options)
        header = self.root / "native-mdss-plan.h"; header.write_bytes(header.read_bytes() + b"changed\n")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(self.root, build, self.pin, **options)

    def test_run_missing_or_wrong_selection_rejects_before_executable_snapshot(self):
        self.enable()
        build, _ = self.owned_build(self.root)
        for index, enabled in enumerate((False, 1, None)):
            args = SimpleNamespace(
                output=self.root / ("rejected-run-" + str(index)), artifacts=self.root,
                ufs_reference=True, usb_reference=True, usb_synthetic_model_inputs=True,
                native_qce_bwmon=True, native_mdss=True, native_qce_smmu_sid=native.SID,
                l3_icc_diagnostic_inputs=enabled, icc_bundle_sha256=self.pin, timeout=600,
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
            for values in ({"l3_icc_diagnostic_inputs": 1},
                           {"cpufreq_reference": False}, {"native_mdss": False}):
                with self.subTest(values=values), self.assertRaises(ValueError):
                    consumer.build(self.build_args(**values))
            selected.assert_not_called()
            consumer.build(self.build_args())
            self.assertIs(selected.call_args.args[0].l3_icc_diagnostic_inputs, True)
        with mock.patch.object(consumer.subprocess, "run") as compile_boundary, self.assertRaises(ValueError):
            consumer.build_cpufreq(self.build_args(l3_icc_diagnostic_inputs=False))
        compile_boundary.assert_not_called()

    def test_build_final_revalidation_retains_diagnostic_selection_without_new_compile_flags(self):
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
                consumer.build_cpufreq(args)
        build = json.loads((args.output / "build.json").read_text())
        self.assertTrue(build["build_completed"])
        self.assertFalse(build["guest_started"])
        self.assertEqual(build["inputs"]["new_signed_modules"], 28)
        self.assertEqual(build["icc_kernel_bundle"]["l3_icc_diagnostic_inputs"]["diagnostic_profile"], PROFILE)
        self.assertIs(payload_gate.call_args.kwargs["l3_icc_diagnostic_inputs"], True)
        self.assertEqual([call.args[0] for call in retention.call_args_list],
                         [self.bundle, args.output / "icc-bundle"])
        self.assertFalse(any("l3-icc-diagnostic" in value or "L3_ICC_DIAGNOSTIC" in value
                             for call in build["commands"] for value in call["argv"]))
        consumer.check_cpufreq_runtime_payloads(args.output, build, self.pin, usb_reference=True,
            native_qce_bwmon=True, native_mdss=True, l3_icc_diagnostic_inputs=True)
        path = args.output / "icc-bundle/bundle.json"; path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(args.output, build, self.pin, usb_reference=True,
                native_qce_bwmon=True, native_mdss=True, l3_icc_diagnostic_inputs=True)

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
                    "native_qce_bwmon", "native_mdss", "l3_icc_diagnostic_inputs"):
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
        self.assertIs(payload_gate.call_args.kwargs["l3_icc_diagnostic_inputs"], True)
        self.assertNotIn("l3_icc_diagnostic_inputs", command_gate.call_args.kwargs)
        self.assertFalse(any("l3-icc-diagnostic" in value for value in result["argv"]))
        fds = args.boundary_observations["pass_fds"]
        trace_fd = int(launch["argv"][launch["argv"].index("-D") + 1].rsplit("/", 1)[1])
        self.assertEqual(len(fds), 8)
        self.assertEqual(len(set(fds)), 8)
        self.assertIn(trace_fd, fds[:-1])
        for fd in fds:
            with self.assertRaises(OSError):
                os.fstat(fd)
        self.assertIs(result["icc_kernel_bundle"]["l3_icc_diagnostic_inputs"]["native_l3_diagnostic_observed"], False)


if __name__ == "__main__":
    unittest.main()
