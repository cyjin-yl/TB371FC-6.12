#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned EXTRACT wiring fixtures; no guest, module or AArch64 program executes.

The fixed reviewed decoder is actually loaded and called. Bundle/Image/config,
DAG/header/newc checks, held input snapshots and named-file retention are real.
Compiler/DT/QEMU boundaries and the deliberate strict-L3 verdict in control-flow
fixtures are authored substitutes. The separate transport tests compile C.
"""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_l3_icc_memory_snapshot_inputs as memory
import test_native_mdss_consumer as mdss
import test_native_qce_bwmon_consumer as native
import test_mm8013_ktz_consumer as legacy
import test_usb_consumer as usb

CONFIG_KEY = "l3_icc_memory_snapshot_extract_configuration"
INIT_KEY = "l3_icc_memory_snapshot_extract_init"
CAPTURE_KEY = "l3_icc_memory_snapshot_extract_capture"
RESULT_KEY = "l3_icc_memory_snapshot_extract_result"
MACRO = "CONSUMER_L3_ICC_MEMORY_EXTRACT"
SNAPSHOT = "l3-icc-memory-snapshot.bin"
TRANSPORT = "l3_icc_memory_transport.py"
SOURCES = {
    "mm8013_ktz_consumer_init.c": {
        "bytes": 138144, "sha256": "8cd0700bf3103d95cd0dc4611e7c490738e1b6d972408aa542a854fe7fffe0b0"},
    TRANSPORT: {
        "bytes": 10107, "sha256": "edde08bf67f7d979ae93e2c576a80444cb77e535d6bec133848287142de3e158"},
}
SCOPE_FALSE = ("qualified", "runtime_qualified", "physical_qualified", "live_seq0_associated",
               "complete_capture_proven", "icc_causality_proven", "synchronous_console_cause_proven")
STRICT_ERROR = "selected CPU transition lacks the derived L3 request; authored control-flow rejection"
MODEL_SOURCE_PATHS = (
    "hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c", "hw/misc/qcom-devfreq-fw.c",
    "hw/intc/qcom-pdc.c", "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
    "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
    "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events",
    "hw/misc/qcom-sm8250-qce-bam-sha256.c", "hw/misc/qcom-sm8250-bwmon.c",
    "hw/misc/qcom-sm8250-dispcc.c", "hw/misc/qcom-mdss-gdsc.c",
    "hw/misc/qcom-sm8250-mdss-ubwc.c", "hw/misc/qcom-sm8250-mdss-rsc.c",
    "hw/display/qcom-sm8250-dp-host.c", "hw/display/qcom-sm8250-dp-host-core.c",
    "include/hw/display/qcom-sm8250-dp-host.h", "include/hw/display/qcom-sm8250-dp-host-core.h",
)


def snapshot_fixture(*, capture_failed=False, payload=b""):
    """Author bytes of a bounded file; no claim that a kernel captured them."""
    return (b"TB371FC_L3_ICC_MEMORY_SNAPSHOT_V1 committed_records=" +
            str(payload.count(b"\n")).encode("ascii") + b" committed_bytes=" +
            str(len(payload)).encode("ascii") + b" capture_failed=" +
            (b"1" if capture_failed else b"0") + b"\n" + payload)


def envelope_fixture(snapshot):
    """Encode one fixture envelope; production decoding is never replaced."""
    marker = b"TB371FC_L3_ICC_MEMORY_HEX_V1 "
    count = (len(snapshot) + 383) // 384
    rows = [marker + f"record=begin bytes={len(snapshot)} chunks={count} chunk_bytes=384\n".encode("ascii")]
    for index, start in enumerate(range(0, len(snapshot), 384)):
        part = snapshot[start:start + 384]
        rows.append(marker + f"record=chunk seq={index} offset={start} bytes={len(part)} data=".encode("ascii") +
                    part.hex().encode("ascii") + b"\n")
    rows.append(marker + f"record=end bytes={len(snapshot)} chunks={count}\n".encode("ascii"))
    return b"".join(rows)


class MemorySnapshotExtractTests(unittest.TestCase):
    def setUp(self):
        # Reuse owned setup, not TestCase inheritance or its fifteen methods.
        memory.MemorySnapshotInputTests.setUp(self)
        memory.MemorySnapshotInputTests.enable(self)
        self.original_here = consumer.HERE
        for name, expected in SOURCES.items():
            self.assertEqual(consumer.identity(self.original_here / name), expected)
        self.sources = self.root / "sources"
        self.sources.mkdir()
        for name in (*consumer.NATIVE_QBW_SOURCES, "adc5_dt_declarations.py", TRANSPORT):
            (self.sources / name).write_bytes((self.original_here / name).read_bytes())
        patch = mock.patch.object(consumer, "HERE", self.sources)
        patch.start()
        self.addCleanup(patch.stop)

    def read(self, enabled=True):
        return memory.MemorySnapshotInputTests.read(self, enabled)

    def plans(self):
        return memory.MemorySnapshotInputTests.plans(self)

    def build_args(self, **changes):
        values = {"l3_icc_memory_snapshot_extract": True}
        values.update(changes)
        return memory.MemorySnapshotInputTests.build_args(self, **values)

    def configuration(self):
        return consumer.l3_icc_memory_extract_configuration(
            True, consumer.CPUFREQ_PROFILE, memory_inputs=True, native_mdss=True)

    def owned_build(self, out, *, selected=True):
        build, raw = memory.MemorySnapshotInputTests.owned_build(self, out)
        if selected:
            build[CONFIG_KEY] = self.configuration()
            build[INIT_KEY] = consumer.native_qbw_elf((out / "init").read_bytes())
            build["inputs"] = {
                "round17_archive_skeleton": consumer.INITRD_SHA,
                "old_modules_reused": 0,
                "init_source": copy.deepcopy(SOURCES["mm8013_ktz_consumer_init.c"]),
            }
            # This is an authored declaration for inert fixture ELF bytes, not
            # evidence that this fixture compiler ran or generated the program.
            build["commands"] = [{"name": "compile-init", "exit_code": 0, "argv": [
                "authored-compiler", "-D" + MACRO + "=1",
                str(consumer.HERE / "mm8013_ktz_consumer_init.c"), "-o", str(out / "init")]}]
            self.save_build(out, build)
        return build, raw

    def save_build(self, out, build):
        (out / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")

    def payload(self, out, build, **changes):
        options = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True,
                       l3_icc_memory_snapshot_inputs=True, l3_icc_memory_snapshot_extract=True)
        options.update(changes)
        return consumer.check_cpufreq_runtime_payloads(out, build, self.pin, **options)

    def retained_fixture(self, label, *, snapshot=None, serial=None):
        artifacts = self.root / (label + "-artifacts")
        build, raw = self.owned_build(artifacts)
        out = self.root / (label + "-run")
        out.mkdir()
        if snapshot is None:
            snapshot = snapshot_fixture()
        if serial is None:
            serial = b"ordinary retained serial\n" + envelope_fixture(snapshot)
        (out / "serial.log").write_bytes(serial)
        observation = consumer.read_observation_snapshot(out / "serial.log", consumer.PDC_TRACE_MAX_BYTES,
                                                        "authored original runtime serial")
        capture = consumer.l3_icc_memory_extract_capture(artifacts, build)
        return artifacts, out, build, raw, observation, capture, snapshot

    def retain(self, fixture, *, observation="original"):
        artifacts, out, build, raw, original, capture, _ = fixture
        record = {"error": STRICT_ERROR, "guest_checks_completed": False}
        selected = original if observation == "original" else observation
        success = consumer.retain_l3_icc_memory_extract(record, selected, out, artifacts, raw, capture)
        self.assertEqual(record["error"], STRICT_ERROR)
        self.assertFalse(record["guest_checks_completed"])
        for name in SCOPE_FALSE:
            self.assertIs(record[RESULT_KEY][name], False)
        return success, record[RESULT_KEY]

    def test_explicit_boolean_prerequisites_and_default_without_reads_or_new_fields(self):
        with mock.patch.object(consumer, "read_observation_snapshot",
                               side_effect=AssertionError("default must not read")):
            self.assertIsNone(consumer.l3_icc_memory_extract_configuration(
                False, consumer.PROFILE, memory_inputs=False, native_mdss=False))
            self.assertIsNone(consumer.bind_l3_icc_memory_extract(
                False, consumer.PROFILE, {}, self.root, memory_inputs=False, native_mdss=False))
            for key in (CONFIG_KEY, INIT_KEY, CAPTURE_KEY, RESULT_KEY):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    consumer.bind_l3_icc_memory_extract(
                        False, consumer.CPUFREQ_PROFILE, {key: None}, self.root,
                        memory_inputs=True, native_mdss=True)
        for enabled in (None, 0, 1, "true", [], {}):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                consumer.l3_icc_memory_extract_configuration(
                    enabled, consumer.CPUFREQ_PROFILE, memory_inputs=True, native_mdss=True)
        for profile, inputs, mdss_on in (
                (consumer.PROFILE, True, True), (consumer.CPUFREQ_PROFILE, False, True),
                (consumer.CPUFREQ_PROFILE, 1, True), (consumer.CPUFREQ_PROFILE, True, False),
                (consumer.CPUFREQ_PROFILE, True, 1)):
            with self.subTest(profile=profile, inputs=inputs, mdss=mdss_on), self.assertRaises(ValueError):
                consumer.l3_icc_memory_extract_configuration(
                    True, profile, memory_inputs=inputs, native_mdss=mdss_on)
        out = self.root / "unselected"
        build, _ = self.owned_build(out, selected=False)
        with mock.patch.object(consumer, "l3_icc_memory_extract_capture",
                               side_effect=AssertionError("unselected cannot capture decoder sources")):
            default = consumer.check_cpufreq_runtime_payloads(
                out, build, self.pin, usb_reference=True, native_qce_bwmon=True,
                native_mdss=True, l3_icc_memory_snapshot_inputs=True)
            explicit = self.payload(out, build, l3_icc_memory_snapshot_extract=False)
        self.assertEqual(default, explicit)
        self.assertFalse(any(key in build for key in (CONFIG_KEY, INIT_KEY, CAPTURE_KEY, RESULT_KEY)))

    def test_reserved_compile_macro_rejects_override_and_early_build_mismatch(self):
        for arguments in (["-D" + MACRO + "=1"], ["-D", MACRO + "=0"],
                          ["-U" + MACRO], ["-U", MACRO], ["-Wp,-D" + MACRO + "=1"]):
            for selected in (False, True):
                with self.subTest(arguments=arguments, selected=selected), mock.patch.object(
                        consumer, "build_cpufreq") as compiler, self.assertRaises(ValueError):
                    consumer.build(self.build_args(cc_arg=arguments,
                                                   l3_icc_memory_snapshot_extract=selected))
                compiler.assert_not_called()
        consumer.reject_l3_icc_memory_compile_override(["-Wall", "-DCONSUMER_NATIVE_MDSS=1"])
        for changes in ({"cpufreq_reference": False}, {"native_mdss": False},
                        {"l3_icc_memory_snapshot_inputs": False},
                        {"l3_icc_memory_snapshot_extract": 1}):
            with self.subTest(changes=changes), mock.patch.object(
                    consumer, "build_cpufreq") as compiler, self.assertRaises(ValueError):
                consumer.build(self.build_args(**changes))
            compiler.assert_not_called()

    def test_cli_flag_is_explicit_in_build_and_run_and_absent_from_input_check(self):
        build_cli = ["consumer", "build", "--linux-source", str(self.root),
                     "--dtc", str(self.root / "dtc"), "--output", str(self.root / "cli-build")]
        run_cli = ["consumer", "run", "--artifacts", str(self.root),
                   "--qemu", str(self.root / "qemu"), "--qemu-source", str(self.root),
                   "--output", str(self.root / "cli-run")]
        for action, argv in (("build", build_cli), ("run_guest", run_cli)):
            for selected in (False, True):
                words = argv + (["--l3-icc-memory-snapshot-extract"] if selected else [])
                with self.subTest(action=action, selected=selected), \
                     mock.patch("sys.argv", words), mock.patch.object(consumer, action) as target:
                    consumer.main()
                self.assertIs(target.call_args.args[0].l3_icc_memory_snapshot_extract, selected)
        with mock.patch("sys.argv", ["consumer", "check-msm-bundle", "--help"]), \
             contextlib.redirect_stdout(io.StringIO()) as stream, self.assertRaises(SystemExit) as raised:
            consumer.main()
        self.assertEqual(raised.exception.code, 0)
        self.assertNotIn("--l3-icc-memory-snapshot-extract", stream.getvalue())

    def test_selected_build_macro_source_elf_manifest_and_newc_are_all_bound(self):
        out = self.root / "payload"
        build, raw = self.owned_build(out)
        summary, actual = self.payload(out, build)
        self.assertEqual(actual, raw)
        self.assertEqual(summary, build["icc_kernel_bundle"])
        mutations = (
            lambda row: row[CONFIG_KEY].__setitem__("post_complete_transport_only", 1),
            lambda row: row[CONFIG_KEY]["source_identities"][TRANSPORT].__setitem__("sha256", "0"*64),
            lambda row: row["inputs"]["init_source"].__setitem__("bytes", True),
            lambda row: row.__setitem__(INIT_KEY, {"bytes": 64, "sha256": "0"*64}),
            lambda row: row["commands"][0].__setitem__("exit_code", False),
            lambda row: row["commands"].append(copy.deepcopy(row["commands"][0])),
            lambda row: row["commands"][0]["argv"].insert(1, "-U" + MACRO),
            lambda row: row["commands"][0]["argv"].insert(1, "-D" + MACRO + "=1"),
            lambda row: row["commands"][0]["argv"].__setitem__(-1, str(out / "other-init")),
            lambda row: row.__setitem__(CAPTURE_KEY, {}),
            lambda row: row.__setitem__(RESULT_KEY, {"diagnostic_available": True}),
        )
        for index, mutate in enumerate(mutations):
            bad = copy.deepcopy(build); mutate(bad)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.payload(out, bad)
        for selection in (False, None, 1):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                self.payload(out, build, l3_icc_memory_snapshot_extract=selection)
        init = (out / "init").read_bytes()
        (out / "init").write_bytes(init + b"changed")
        with self.assertRaises(ValueError):
            self.payload(out, build)
        (out / "init").write_bytes(init)
        archive = gzip.decompress((out / "initramfs.cpio.gz").read_bytes())
        self.assertEqual([data for name, _, data in consumer.parse_newc(archive) if name == "init"], [init])
        skeleton = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        changed = consumer.replace_native_qbw_payloads(
            skeleton, init[:-1] + b"x",
            {name: raw["modules/" + name] for name in consumer.MSM_MODULES},
            (out / consumer.NATIVE_QBW_PROBE).read_bytes(), native_mdss=True)
        (out / "initramfs.cpio.gz").write_bytes(gzip.compress(changed, mtime=0))
        # Even updating the outer compressed-file claim cannot excuse a changed init payload.
        build["artifacts"]["initramfs.cpio.gz"] = consumer.identity(out / "initramfs.cpio.gz")
        with self.assertRaises(ValueError):
            self.payload(out, build)

    def test_fixed_sources_cannot_be_first_seen_trust_or_replaced_in_place(self):
        out = self.root / "source-payload"
        build, _ = self.owned_build(out)
        for name in SOURCES:
            path = consumer.HERE / name
            original = path.read_bytes()
            path.write_bytes(original + b"\n")
            try:
                with self.subTest(name=name), mock.patch.object(consumer, "load_guard") as loader, \
                     self.assertRaises(ValueError):
                    self.payload(out, build)
                loader.assert_not_called()
            finally:
                path.write_bytes(original)
        capture = consumer.l3_icc_memory_extract_capture()
        path = consumer.HERE / TRANSPORT
        replacement = self.sources / "replacement"
        replacement.write_bytes(path.read_bytes())
        os.replace(replacement, path)
        with self.assertRaisesRegex(ValueError, "inode/content"):
            consumer.verify_l3_icc_memory_extract_capture(capture)

    def test_build_flow_keeps_old_commands_and_adds_one_macro_then_rechecks_sources(self):
        def compile_fixture(argv, *, stdout, env=None, **kwargs):
            if "-o" in argv:
                target = Path(argv[argv.index("-o") + 1])
                target.write_bytes(native.dummy_elf() if target.name in ("init", consumer.NATIVE_QBW_PROBE)
                                   else b"authored DT output")
            elif env and "OUTPUT_DTB" in env:
                Path(env["OUTPUT_DTB"]).write_bytes(b"authored baseline DT")
            return SimpleNamespace(returncode=0)
        dt = {"tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}
        plain = self.build_args(output=self.root / "compile-off", l3_icc_memory_snapshot_extract=False)
        selected = self.build_args(output=self.root / "compile-on")
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=compile_fixture))
            stack.enter_context(mock.patch.object(consumer, "cpufreq_dt_sources", return_value={"authored": True}))
            stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value=dt))
            for name in ("check_usb_reference_dtb", "check_native_qbw_dtb", "check_native_mdss_dtb"):
                stack.enter_context(mock.patch.object(consumer, name, return_value={"authored": True}))
            gate = stack.enter_context(mock.patch.object(
                consumer, "check_native_qbw_payloads", wraps=consumer.check_native_qbw_payloads))
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.build_cpufreq(plain)
                consumer.build_cpufreq(selected)
        off = json.loads((plain.output / "build.json").read_text())
        on = json.loads((selected.output / "build.json").read_text())
        self.assertTrue(on["build_completed"])
        self.assertFalse(on["guest_started"])
        self.assertEqual(on[INIT_KEY], consumer.identity(selected.output / "init"))
        self.assertEqual(on["inputs"]["init_source"], SOURCES["mm8013_ktz_consumer_init.c"])
        self.assertFalse(any(key in off for key in (CONFIG_KEY, INIT_KEY, CAPTURE_KEY, RESULT_KEY)))
        def normalized(record, output, remove_macro):
            return [(row["name"], [word.replace(str(output), "<output>") for word in row["argv"]
                                   if not (remove_macro and word == "-D" + MACRO + "=1")])
                    for row in record["commands"]]
        self.assertEqual(normalized(off, plain.output, False), normalized(on, selected.output, True))
        macros = [word for row in on["commands"] for word in row["argv"] if MACRO in word]
        self.assertEqual(macros, ["-D" + MACRO + "=1"])
        self.assertIs(gate.call_args.kwargs["l3_icc_memory_snapshot_extract"], True)
        self.payload(selected.output, on)
        source = consumer.HERE / "mm8013_ktz_consumer_init.c"
        source.write_bytes(source.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.payload(selected.output, on)

    def test_real_decoder_retains_exact_snapshot_and_keeps_capture_failure_unqualified(self):
        for failed in (False, True):
            payload = b"TB371FC_L3_ICC_DIAGNOSTIC_V1 authored=prefix\n"
            snapshot = snapshot_fixture(capture_failed=failed, payload=payload)
            fixture = self.retained_fixture("decode-" + str(failed), snapshot=snapshot)
            with mock.patch.object(consumer, "load_guard", wraps=consumer.load_guard) as loader:
                success, result = self.retain(fixture)
            self.assertTrue(success)
            self.assertEqual(loader.call_count, 1)
            self.assertEqual(loader.call_args.args[0], "consumer_l3_icc_memory_transport")
            self.assertEqual({"bytes": len(loader.call_args.args[1]),
                              "sha256": consumer.sha(loader.call_args.args[1])}, SOURCES[TRANSPORT])
            self.assertEqual((fixture[1] / SNAPSHOT).read_bytes(), snapshot)
            self.assertTrue(result["diagnostic_available"])
            self.assertTrue(result["retained_inputs_verified"])
            self.assertTrue(result["retained_serial_verified"])
            self.assertTrue(result["retained_snapshot_verified"])
            report = result["transport"]
            self.assertIs(report["snapshot"]["capture_failed"], failed)
            self.assertFalse(report["source_or_binary_identity_authenticated"])
            self.assertFalse(report["snapshot"]["request_pairing_checked"])
            self.assertFalse(report["snapshot"]["payload_fields_interpreted"])
            self.assertLess(len(json.dumps(result).encode()), 16 * 1024)

    def test_late_source_serial_and_bundle_changes_cannot_become_retained_success(self):
        for mutation in ("decoder-bytes", "c-inode", "serial", "bundle"):
            fixture = self.retained_fixture("late-" + mutation)
            artifacts, out, _, _, _, _, _ = fixture
            original_verify = consumer.verify_cpufreq_bundle_retained
            changed = []
            path = consumer.HERE / (TRANSPORT if mutation == "decoder-bytes" else "mm8013_ktz_consumer_init.c")
            old_bytes = path.read_bytes()
            def mutate_after_read(*args, **kwargs):
                result = original_verify(*args, **kwargs)
                if not changed:
                    changed.append(True)
                    if mutation == "decoder-bytes":
                        path.write_bytes(old_bytes + b"\n")
                    elif mutation == "c-inode":
                        replacement = self.sources / "late-replacement"
                        replacement.write_bytes(old_bytes); os.replace(replacement, path)
                return result
            try:
                if mutation == "serial":
                    (out / "serial.log").write_bytes(fixture[4][0] + b"late\n")
                elif mutation == "bundle":
                    target = artifacts / "icc-bundle/bundle.json"
                    target.write_bytes(target.read_bytes() + b" ")
                with mock.patch.object(consumer, "verify_cpufreq_bundle_retained", side_effect=mutate_after_read):
                    success, result = self.retain(fixture)
                self.assertFalse(success)
                self.assertFalse(result["diagnostic_available"])
                self.assertFalse(result["retained_inputs_verified"])
                self.assertIn("error", result)
            finally:
                path.write_bytes(old_bytes)

    def test_recovered_snapshot_late_bytes_or_same_bytes_inode_change_are_rejected(self):
        for replace_inode in (False, True):
            fixture = self.retained_fixture("snapshot-change-" + str(replace_inode))
            original = consumer.native_qbw_snapshot
            count = []
            def check(path, wanted):
                if path == fixture[1] / SNAPSHOT:
                    count.append(True)
                    if len(count) == 2:
                        if replace_inode:
                            sibling = path.with_name("snapshot-replacement")
                            sibling.write_bytes(path.read_bytes()); os.replace(sibling, path)
                        else:
                            path.write_bytes(path.read_bytes() + b"x")
                return original(path, wanted)
            with mock.patch.object(consumer, "native_qbw_snapshot", side_effect=check):
                success, result = self.retain(fixture)
            self.assertEqual(len(count), 2)
            self.assertFalse(success)
            self.assertFalse(result["retained_snapshot_verified"])

    def test_absent_original_snapshot_and_malformed_transport_do_not_borrow_new_reads(self):
        fixture = self.retained_fixture("unavailable")
        with mock.patch.object(consumer, "read_observation_snapshot",
                               side_effect=AssertionError("must not reread failure-time serial")), \
             mock.patch.object(consumer, "load_guard") as loader:
            success, result = self.retain(fixture, observation=None)
        self.assertFalse(success)
        self.assertEqual(result["error"], {"code": "original-runtime-serial-snapshot-unavailable"})
        loader.assert_not_called()
        self.assertFalse((fixture[1] / SNAPSHOT).exists())
        malformed = self.retained_fixture("malformed", serial=b"TB371FC_L3_ICC_MEMORY_HEX_V1 record=error stage=mount rc=-19\n")
        success, result = self.retain(malformed)
        self.assertFalse(success)
        self.assertEqual(result["error"]["code"], "extractor-reported-error")
        self.assertEqual(result["error"]["stage"], "mount")
        self.assertEqual(result["error"]["rc"], -19)
        self.assertNotIn("detail", result["error"])
        self.assertFalse((malformed[1] / SNAPSHOT).exists())

    @contextlib.contextmanager
    def run_fixture(self, label, *, timeout=False, late_snapshot=False, late_source=False):
        usb_plan, native_plan, whole, plan = self.plans()
        snapshot = snapshot_fixture()
        serial = mdss.serial_fixture(usb_plan, native_plan, whole, plan, self.pin, self.probe)
        serial += envelope_fixture(snapshot)
        old = legacy.ConsumerAcceptanceTests(); old.setUp()
        harness = self.root / label; harness.mkdir()
        real_loader = consumer.load_guard
        try:
            args = old._run_fixture(harness, serial.decode("ascii"))
            qemu_loader = consumer.load_guard
            args.timeout = 600
            for name in ("ufs_reference", "usb_reference", "usb_synthetic_model_inputs",
                         "native_qce_bwmon", "native_mdss", "l3_icc_memory_snapshot_inputs",
                         "l3_icc_memory_snapshot_extract"):
                setattr(args, name, True)
            args.native_qce_smmu_sid = native.SID
            args.icc_bundle_sha256 = self.pin
            args.qemu_contract = harness / "contract.json"; args.qemu_contract_sha256 = "2" * 64
            build, _ = self.owned_build(args.artifacts)
            model_raw = b"authored source qualification boundary\n"
            for name in MODEL_SOURCE_PATHS:
                path = args.qemu_source / name
                path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(model_raw)
            loaded = []
            def load_fixture(name, raw, path):
                if name == "consumer_model_only":
                    return qemu_loader(name, raw, path)
                expected = {"consumer_native_qce_probe": "qce_native_hash_probe.py",
                            "consumer_l3_icc_memory_transport": TRANSPORT}
                self.assertIn(name, expected)
                self.assertEqual(path, consumer.HERE / expected[name])
                loaded.append((name, {"bytes": len(raw), "sha256": consumer.sha(raw)}))
                module = real_loader(name, raw, path)
                if name == "consumer_l3_icc_memory_transport" and late_source:
                    source = consumer.HERE / "mm8013_ktz_consumer_init.c"
                    source.write_bytes(source.read_bytes() + b"\n")
                return module
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(consumer, "load_guard", side_effect=load_fixture))
                for name in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                    stack.enter_context(mock.patch.object(consumer, name, consumer.sha(model_raw)))
                stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={
                    "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}))
                stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                    "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
                for name, key in (("check_usb_reference_dtb", "usb_dt_contract"),
                                  ("check_native_qbw_dtb", "native_qce_bwmon_dt"),
                                  ("check_native_mdss_dtb", "native_mdss_dt")):
                    stack.enter_context(mock.patch.object(consumer, name, return_value=build[key]))
                prior = consumer.subprocess.run.side_effect
                def guest_boundary(argv, stdout, **kwargs):
                    (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                    result = prior(argv, stdout, **kwargs)
                    if timeout:
                        raise consumer.subprocess.TimeoutExpired(argv, 600)
                    return result
                executed = stack.enter_context(mock.patch.object(
                    consumer.subprocess, "run", side_effect=guest_boundary))
                verdict = stack.enter_context(mock.patch.object(
                    consumer, "validate_profile_run", side_effect=ValueError(STRICT_ERROR)))
                commands = stack.enter_context(mock.patch.object(consumer, "command", wraps=consumer.command))
                payloads = stack.enter_context(mock.patch.object(
                    consumer, "check_cpufreq_runtime_payloads", wraps=consumer.check_cpufreq_runtime_payloads))
                if late_snapshot:
                    original_snapshot = consumer.native_qbw_snapshot
                    writes = []
                    def mutate(path, wanted):
                        if path == args.output / SNAPSHOT:
                            writes.append(True)
                            if len(writes) == 2:
                                path.write_bytes(path.read_bytes() + b"late")
                        return original_snapshot(path, wanted)
                    stack.enter_context(mock.patch.object(consumer, "native_qbw_snapshot", side_effect=mutate))
                yield args, build, serial, snapshot, loaded, executed, verdict, commands, payloads
        finally:
            old.doCleanups()

    def assert_closed_seven_fds(self, args):
        fds = args.boundary_observations["pass_fds"]
        self.assertEqual(len(fds), 8)
        self.assertEqual(len(set(fds)), 8)
        for fd in fds:
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_run_selector_mismatch_rejects_before_qemu_snapshot(self):
        out = self.root / "run-rejected-artifacts"
        self.owned_build(out)
        for index, enabled in enumerate((False, None, 1)):
            args = SimpleNamespace(output=self.root / ("reject-" + str(index)), artifacts=out,
                ufs_reference=True, usb_reference=True, usb_synthetic_model_inputs=True,
                native_qce_bwmon=True, native_mdss=True, native_qce_smmu_sid=native.SID,
                l3_icc_memory_snapshot_inputs=True, l3_icc_memory_snapshot_extract=enabled,
                icc_bundle_sha256=self.pin, timeout=600)
            with self.subTest(enabled=enabled), mock.patch.object(consumer, "snapshot_qemu") as launch, \
                 self.assertRaises(ValueError):
                consumer.run_guest(args)
            launch.assert_not_called()
            record = json.loads((args.output / "run.json").read_text())
            self.assertFalse(record["guest_checks_completed"])
            self.assertNotIn("qemu_launch_attempted", record)
            self.assertFalse((args.output / "launch.json").exists())

    def test_run_real_decoder_and_seven_fd_retention_preserve_original_strict_error(self):
        with self.run_fixture("normal") as (args, build, serial, snapshot, loaded, executed,
                                            verdict, command_gate, payload_gate):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "derived L3 request"):
                consumer.run_guest(args)
            executed.assert_called_once()
            verdict.assert_called_once()
            self.assertIs(payload_gate.call_args.kwargs["l3_icc_memory_snapshot_extract"], True)
            self.assertNotIn("l3_icc_memory_snapshot_extract", command_gate.call_args.kwargs)
        launch = json.loads((args.output / "launch.json").read_text())
        result = json.loads((args.output / "run.json").read_text())
        self.assertEqual(launch[CONFIG_KEY], build[CONFIG_KEY])
        self.assertEqual(result[CONFIG_KEY], build[CONFIG_KEY])
        self.assertEqual(result[INIT_KEY], build[INIT_KEY])
        self.assertEqual(result[CAPTURE_KEY], launch[CAPTURE_KEY])
        self.assertEqual(result["error"], STRICT_ERROR)
        self.assertFalse(result["guest_checks_completed"])
        self.assertTrue(result[RESULT_KEY]["diagnostic_available"])
        self.assertEqual(result[RESULT_KEY]["serial_identity"],
                         result["observation_snapshot_identities"]["serial"])
        self.assertEqual((args.output / SNAPSHOT).read_bytes(), snapshot)
        self.assertEqual((args.output / "serial.log").read_bytes(), serial)
        self.assertEqual(loaded, [
            ("consumer_native_qce_probe", build["native_qce_bwmon_sources"]["qce_native_hash_probe.py"]),
            ("consumer_native_qce_probe", build["native_qce_bwmon_sources"]["qce_native_hash_probe.py"]),
            ("consumer_l3_icc_memory_transport", SOURCES[TRANSPORT])])
        self.assertTrue(result["qce_native_hash"]["observation"]["probe"]["verification_completed"])
        self.assertTrue(result["qce_native_hash"]["retained_inputs_verified"])
        self.assertTrue(result["bwmon_native"]["retained_inputs_verified"])
        self.assertTrue(result["mdss_native"]["retained_inputs_verified"])
        self.assertFalse(any("L3_ICC_MEMORY_EXTRACT" in word or "memory-snapshot-extract" in word
                             for word in result["argv"]))
        self.assert_closed_seven_fds(args)

    def test_run_late_source_or_snapshot_failure_keeps_original_error_and_final_cleanup(self):
        for kind in ("snapshot", "source"):
            with self.subTest(kind=kind), self.run_fixture(
                    "late-run-" + kind, late_snapshot=kind == "snapshot",
                    late_source=kind == "source") as (args, *_):
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "derived L3 request"):
                    consumer.run_guest(args)
            result = json.loads((args.output / "run.json").read_text())
            self.assertEqual(result["error"], STRICT_ERROR)
            self.assertFalse(result["guest_checks_completed"])
            self.assertFalse(result[RESULT_KEY]["diagnostic_available"])
            self.assertFalse(result[RESULT_KEY]["retained_inputs_verified"])
            self.assertFalse(result[RESULT_KEY]["retained_snapshot_verified"])
            self.assertEqual(result[RESULT_KEY]["error"]["code"], "input-or-retention-rejected")
            self.assert_closed_seven_fds(args)

    def test_timeout_failure_time_serial_is_not_a_new_extract_observation(self):
        with self.run_fixture("timeout", timeout=True) as (args, _, _, _, loaded, executed,
                                                          verdict, _, _):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "deadline"):
                consumer.run_guest(args)
            executed.assert_called_once()
            verdict.assert_not_called()
        result = json.loads((args.output / "run.json").read_text())
        self.assertIn("deadline", result["error"])
        self.assertTrue(result["qemu_launch_attempted"])
        self.assertNotIn("qemu_exit_code", result)
        self.assertNotIn("qemu_binary_unchanged", result)
        self.assertTrue((args.output / "serial.log").is_file())
        self.assertFalse((args.output / SNAPSHOT).exists())
        self.assertEqual(result[RESULT_KEY]["error"],
                         {"code": "original-runtime-serial-snapshot-unavailable"})
        self.assertFalse(result[RESULT_KEY]["diagnostic_available"])
        self.assertFalse(any(name == "consumer_l3_icc_memory_transport" for name, _ in loaded))
        self.assert_closed_seven_fds(args)


if __name__ == "__main__":
    unittest.main()
