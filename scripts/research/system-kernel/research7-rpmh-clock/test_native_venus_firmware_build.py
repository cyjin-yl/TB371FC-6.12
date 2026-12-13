#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored bridge wiring tests, without real firmware, compiler or guest execution.

The public off path calls the real consumer build. Compiler/DT operations use
the existing explicit host-fixture boundaries; N32 admission, all four headers,
complete newc checking and retention are real. Public on admission rejects the
authored firmware. Private continuation tests use the already reviewed private
synthetic input primitive; they do not replace a production identity/predicate.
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
import test_native_venus_runtime as runtime
import test_native_venus_firmware_inputs as inputs

HERE = Path(__file__).resolve().parent
BRIDGE_IDENTITY = {
    "bytes": 21238, "sha256": "87dcd651b4a0473114cfcce29de235e9beb6caeb4bc4a9f307bcbbf808a216e7"}
BRIDGE_PATH = HERE / "native_venus_firmware_build.py"
BRIDGE_RAW = consumer.read_verified_bytes(BRIDGE_PATH)
if {"bytes": len(BRIDGE_RAW), "sha256": consumer.sha(BRIDGE_RAW)} != BRIDGE_IDENTITY:
    raise ValueError("firmware bridge fixture requires its fixed actual caller source")
bridge = consumer.load_guard("tested_native_venus_firmware_build", BRIDGE_RAW, BRIDGE_PATH)

FULL_DT = {"tsens_reference": {"configuration": runtime.usb.tsens.CONFIG},
           "cpufreq_reference": {}}


class NativeVenusFirmwareBuildTests(unittest.TestCase):
    def setUp(self):
        # Compose only old fixture helpers; do not inherit/re-run its 13 tests.
        self.case = runtime.NativeVenusRuntimeTests(methodName="runTest")
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.root = self.case.root
        self.synthetic, self.policy = inputs.synthetic_inputs()

    @contextlib.contextmanager
    def compiler_boundary(self):
        def compile_only(argv, *, stdout, env=None, **kwargs):
            if "-o" in argv:
                target = Path(argv[argv.index("-o") + 1])
                target.write_bytes(runtime.native.dummy_elf()
                    if target.name in ("init", consumer.NATIVE_QBW_PROBE) else b"AUTHORED DT OUTPUT")
            elif env and "OUTPUT_DTB" in env:
                Path(env["OUTPUT_DTB"]).write_bytes(b"AUTHORED BASELINE DT")
            return SimpleNamespace(returncode=0)
        with contextlib.ExitStack() as stack:
            called = stack.enter_context(mock.patch.object(
                consumer.subprocess, "run", side_effect=compile_only))
            stack.enter_context(mock.patch.object(
                consumer, "cpufreq_dt_sources", return_value={"authored_source_boundary": True}))
            stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value=copy.deepcopy(FULL_DT)))
            stack.enter_context(self.case.dt_boundary())
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            yield called

    def directory(self, name):
        directory = self.root / name
        directory.mkdir()
        for filename, raw in self.synthetic.items():
            (directory / filename).write_bytes(raw)
        return directory

    @contextlib.contextmanager
    def synthetic_operation(self, name):
        """The only substituted boundary is visibly synthetic private admission.

        Public build/check keep firmware._fixed_inputs, its fixed table, and
        every production predicate. Here the same actual continuation receives
        bytes from the real private _retained_inputs with authored identities.
        """
        root = self.root / name
        directory = self.directory(name + "-SYNTHETIC-FIRMWARE")
        args = self.case.build_args(output=root)
        bridge._isolation(root, directory, (args.icc_kernel_bundle, args.linux_source))
        with bridge._retained_sources() as (firmware, sources), self.compiler_boundary():
            consumer.output_dir(root)
            args.output = root / "baseline"
            consumer.build(args)
            baseline = bridge._baseline(args.output, args.icc_bundle_sha256, None)
            with bridge._retained_baseline(baseline, args.icc_kernel_bundle):
                with firmware._retained_inputs(directory, self.policy) as selected:
                    payloads, capture, public_sources = selected
                    yield root, directory, baseline, firmware, sources, payloads, capture, public_sources

    def publish(self, state):
        root, _, baseline, firmware, sources, payloads, capture, public_sources = state
        return bridge._publish_selected(root, baseline, firmware, payloads, capture, public_sources, sources)

    def check(self, state, wanted):
        root, _, baseline, firmware, sources, payloads, capture, public_sources = state
        return bridge._check_selected(root, wanted, baseline, firmware, payloads, capture, public_sources, sources)

    def test_default_off_runs_the_actual_old_build_and_preserves_all_five_artifact_bytes(self):
        direct = self.case.build_args(output=self.root / "direct")
        off = self.case.build_args(output=self.root / "off")
        with self.compiler_boundary() as commands:
            consumer.build(direct)
            with mock.patch.object(bridge, "_retained_sources", side_effect=AssertionError("new source I/O")), \
                    mock.patch.object(bridge, "_isolation", side_effect=AssertionError("new directory I/O")), \
                    mock.patch.object(consumer, "build", wraps=consumer.build) as actual:
                self.assertIsNone(bridge.build_native_venus_firmware(off))
                actual.assert_called_once_with(off)
            self.assertEqual(commands.call_count, 10)
        for name in bridge.ARTIFACT_NAMES:
            self.assertEqual((direct.output / name).read_bytes(), (off.output / name).read_bytes())
        record = json.loads((off.output / "build.json").read_bytes())
        self.assertIs(record["native_venus_configuration"]["external_firmware_input_added"], False)
        self.assertEqual(record["inputs"]["new_signed_modules"], 32)
        self.assertFalse((off.output / bridge.RECEIPT).exists())
        self.assertFalse((off.output / bridge.ARCHIVE).exists())

    def test_public_on_reaches_real_build_baseline_and_rejects_synthetic_fixed_inputs(self):
        directory = self.directory("public-not-stock")
        args = self.case.build_args(output=self.root / "public-on")
        initial_output = args.output
        with self.compiler_boundary() as commands, \
                mock.patch.object(consumer, "check_cpufreq_runtime_payloads",
                                  wraps=consumer.check_cpufreq_runtime_payloads) as checked:
            with self.assertRaisesRegex(ValueError, "firmware input size differs"):
                bridge.build_native_venus_firmware(args, firmware_directory=directory)
            self.assertEqual(commands.call_count, 5)
            self.assertEqual(checked.call_count, 1)
            baseline = bridge._baseline(args.output / "baseline", self.case.pin, None)
            self.assertEqual(baseline["plan"]["selected_module_count"], 32)
        self.assertEqual(set(path.name for path in args.output.iterdir()), {"baseline"})
        self.assertEqual(len(list((args.output / "baseline" / "icc-bundle").rglob("*.ko"))), 32)
        self.assertNotEqual(self.policy[0][2], inputs.firmware._FILES[0][2])
        self.assertIs(args.output, initial_output)
        self.assertNotEqual(args.output.name, "baseline")

    def test_n32_full_dt_and_path_isolation_precede_any_firmware_read(self):
        directory = self.directory("never-opened-firmware")
        for mode in ("n30", "full-dt", "overlap", "source-alias", "selector"):
            with self.subTest(mode=mode):
                args = self.case.build_args(output=self.root / ("gate-" + mode))
                if mode == "n30":
                    bundle = self.root / "n30"
                    _, args.icc_bundle_sha256 = runtime.make_bundle(bundle, helper_count=1)
                    args.icc_kernel_bundle = bundle
                elif mode == "overlap":
                    args.output = directory / "would-overlap"
                elif mode == "source-alias":
                    actual = self.root / "owned-linux-source"
                    actual.mkdir()
                    alias = self.root / "linux-source-alias"
                    alias.symlink_to(actual, target_is_directory=True)
                    args.linux_source = alias
                    args.output = actual / "must-not-be-created"
                elif mode == "selector":
                    args.native_venus = 1
                with self.compiler_boundary(), \
                        mock.patch.object(inputs.firmware, "_read_directory",
                                          side_effect=AssertionError("premature firmware read")):
                    # The actual loaded fixed module is a distinct namespace.
                    # Poisoning os.open for exactly the selected directory proves
                    # the bound before admission without replacing a validator.
                    original_open = os.open
                    def guarded_open(path, flags, *positional, **keywords):
                        if str(path) == directory.name and "dir_fd" in keywords:
                            raise AssertionError("firmware directory was opened before gate")
                        return original_open(path, flags, *positional, **keywords)
                    with mock.patch.object(os, "open", side_effect=guarded_open):
                        if mode == "full-dt":
                            with mock.patch.object(consumer, "check_dtb",
                                                   side_effect=ValueError("AUTHORED FULL DT REJECTION")):
                                with self.assertRaisesRegex(ValueError, "AUTHORED FULL DT REJECTION"):
                                    bridge.build_native_venus_firmware(args, firmware_directory=directory)
                        else:
                            wanted = ("N32" if mode == "n30" else "overlap" if mode in ("overlap", "source-alias")
                                      else "explicit native Venus")
                            with self.assertRaisesRegex(ValueError, wanted):
                                bridge.build_native_venus_firmware(args, firmware_directory=directory)
                self.assertFalse((args.output / bridge.ARCHIVE).exists())

    def test_private_synthetic_continuation_keeps_baseline_and_reconstructs_complete_extension(self):
        with self.synthetic_operation("synthetic-positive") as state:
            result = self.publish(state)
            root, _, baseline, firmware, _, payloads, _, _ = state
            again = self.check(state, result["receipt_identity"])
            self.assertEqual(result, again)
            self.assertFalse(result["launch_input_validation_completed"])
            self.assertFalse(result["final_named_inputs_reverified"])
            self.assertTrue(all(result[key] is False for key in bridge.FALSE_SCOPE))
            self.assertEqual(result["additional_launch_fds"], 0)
            self.assertEqual(result["artifacts"]["initramfs.cpio.gz"]["path"], str(root / bridge.ARCHIVE))
            self.assertEqual(result["artifacts"]["init"]["path"], str(root / "baseline" / "init"))
            original = consumer.parse_newc(baseline["archive"])
            extended = consumer.cpufreq_gunzip((root / bridge.ARCHIVE).read_bytes(),
                                               consumer.CPUFREQ_BUNDLE_MAX_BYTES, "synthetic extended")
            expected, directories = firmware._append_firmware_payloads(baseline["archive"], payloads)
            self.assertEqual(extended, expected)
            added = set(directories) | {
                firmware.TARGET_DIRECTORY + "/" + row[3] for row in firmware._FILES}
            self.assertEqual([row for row in consumer.parse_newc(extended) if row[0] not in added], original)
            self.assertEqual(len([row for row in consumer.parse_newc(extended) if row[0].endswith(".ko")]), 32)
            self.assertEqual(bridge._tree(root / "baseline"), baseline["capture"])
            self.assertLessEqual((root / bridge.RECEIPT).stat().st_size, bridge.MAX_REPORT_BYTES)
            bridge_record = json.loads((root / bridge.RECEIPT).read_bytes())
            self.assertEqual(bridge_record["source_identities"]["native_venus_firmware_build.py"], BRIDGE_IDENTITY)
            self.assertEqual(len(bridge_record["firmware_input_declaration"]["input_capture"]["files"]), 11)
            self.assertFalse(bridge_record["firmware_input_declaration"]["final_named_inputs_reverified"])
            self.assertFalse(bridge_record["firmware_input_declaration"]["enclosing_final_checks_completed"])
        # After the private test lifetime closes, deliberately alter an owned
        # baseline. The unchanged real old runtime checker must reject it.
        (root / "baseline" / "initramfs.cpio.gz").write_bytes(gzip.compress(extended, mtime=0))
        with self.compiler_boundary(), self.assertRaisesRegex(ValueError, "changed or additional skeleton entries"):
            consumer.check_cpufreq_runtime_payloads(
                root / "baseline", baseline["record"], self.case.pin, **runtime.OPTIONS)

    def test_private_checker_rejects_cross_receipt_json_and_whole_archive_changes(self):
        for mode in ("identity", "duplicate", "typed", "archive", "extra-root"):
            with self.subTest(mode=mode):
                with self.synthetic_operation("check-" + mode) as state:
                    result = self.publish(state)
                    root = state[0]
                    receipt = root / bridge.RECEIPT
                    old_receipt = receipt.read_bytes()
                    old_archive = (root / bridge.ARCHIVE).read_bytes()
                    wanted = copy.deepcopy(result["receipt_identity"])
                    if mode == "identity":
                        wanted["bytes"] += 1
                    elif mode == "duplicate":
                        changed = b'{"schema":"duplicate",' + old_receipt[1:]
                        receipt.write_bytes(changed)
                        wanted = bridge._identity(changed)
                    elif mode == "typed":
                        record = json.loads(old_receipt)
                        record["guest_started"] = 0
                        changed = bridge._encode(record)
                        receipt.write_bytes(changed)
                        wanted = bridge._identity(changed)
                    elif mode == "archive":
                        raw = gzip.decompress(old_archive)
                        entries = consumer.parse_newc(raw)
                        changed = consumer.append_native_payload_entries(
                            entries, [("AUTHORED-UNEXPECTED-ENTRY", b"NOT FIRMWARE", 0o100644)])
                        (root / bridge.ARCHIVE).write_bytes(gzip.compress(changed, mtime=0))
                    else:
                        (root / "unexpected-output").write_bytes(b"AUTHORED")
                    with self.assertRaises(ValueError):
                        self.check(state, wanted)
                    # This private test did not start a root output-retention
                    # lifetime around post-publication mutation. The baseline
                    # and actual fixed source/input lifetimes remain enforced.
                    self.assertEqual(bridge._tree(root / "baseline"), state[2]["capture"])

    def test_actual_final_lifetimes_reject_late_output_input_and_source_mutations(self):
        for mode in ("archive", "sidecar", "baseline", "input-bytes", "input-inode", "source"):
            with self.subTest(mode=mode):
                original_check = bridge._check_selected
                source = self.case.sources / "mm8013_ktz_consumer_init.c"
                old_source = source.read_bytes()
                try:
                    with self.assertRaises(ValueError):
                        with self.synthetic_operation("late-" + mode) as state:
                            def after_real_check(*args):
                                result = original_check(*args)
                                root, directory = state[:2]
                                if mode in ("archive", "sidecar"):
                                    target = root / (bridge.ARCHIVE if mode == "archive" else bridge.RECEIPT)
                                    target.write_bytes(target.read_bytes() + b"\n")
                                elif mode == "baseline":
                                    (root / "baseline" / "native-venus-plan.h").unlink()
                                elif mode == "input-bytes":
                                    leaf = directory / inputs.firmware._NAMES[0]
                                    leaf.write_bytes(b"X" + leaf.read_bytes()[1:])
                                elif mode == "input-inode":
                                    leaf = directory / inputs.firmware._NAMES[0]
                                    replacement = self.root / "replacement-input"
                                    replacement.write_bytes(leaf.read_bytes())
                                    os.replace(replacement, leaf)
                                else:
                                    source.write_bytes(old_source + b"\n")
                                return result
                            with mock.patch.object(bridge, "_check_selected", side_effect=after_real_check) as actual:
                                self.publish(state)
                                self.assertEqual(actual.call_count, 1)
                finally:
                    source.write_bytes(old_source)
                sidecar = self.root / ("late-" + mode) / bridge.RECEIPT
                if mode != "sidecar":
                    declaration = json.loads(sidecar.read_bytes())["firmware_input_declaration"]
                    self.assertIs(declaration["final_named_inputs_reverified"], False)
                    self.assertIs(declaration["enclosing_final_checks_completed"], False)

    def test_existing_outputs_and_primary_error_are_preserved_without_baseline_rewrite(self):
        with self.synthetic_operation("occupied") as state:
            root = state[0]
            occupied = root / bridge.ARCHIVE
            occupied.write_bytes(b"AUTHORED PREEXISTING OUTPUT")
            with self.assertRaises(FileExistsError):
                self.publish(state)
            self.assertEqual(occupied.read_bytes(), b"AUTHORED PREEXISTING OUTPUT")
            self.assertFalse((root / bridge.RECEIPT).exists())
            self.assertEqual(bridge._tree(root / "baseline"), state[2]["capture"])
        real_check = bridge._check_selected
        with self.assertRaisesRegex(ValueError, "AUTHORED EARLIER REJECTION") as caught:
            with self.synthetic_operation("primary") as state:
                def reject_after_real_check(*args):
                    real_check(*args)
                    (state[0] / bridge.ARCHIVE).unlink()
                    (state[0] / "baseline" / "native-venus-plan.h").unlink()
                    (state[1] / inputs.firmware._NAMES[0]).unlink()
                    raise ValueError("AUTHORED EARLIER REJECTION")
                with mock.patch.object(bridge, "_check_selected", side_effect=reject_after_real_check):
                    self.publish(state)
        notes = " ".join(getattr(caught.exception, "__notes__", ()))
        self.assertIn("bridge extension output final retention failed", notes)
        self.assertIn("firmware input final retention failed", notes)
        self.assertIn("bridge baseline final retention failed", notes)

    def test_public_launch_check_rejects_synthetic_admission_and_private_capture_has_finite_bounds(self):
        with self.synthetic_operation("launch-boundary") as state:
            result = self.publish(state)
            root, directory = state[:2]
        with self.compiler_boundary(), self.assertRaisesRegex(ValueError, "firmware input size differs"):
            bridge.check_native_venus_firmware_launch_inputs(
                root, result["receipt_identity"], self.case.pin, firmware_directory=directory)
        with self.assertRaisesRegex(ValueError, "128 KiB"):
            bridge._encode({"explicit_oversized_negative_fixture": "X" * bridge.MAX_REPORT_BYTES})
        oversized = self.root / "bounded-inventory"
        oversized.mkdir()
        for index in range(bridge.MAX_TREE_ENTRIES + 1):
            (oversized / ("file-" + str(index))).write_bytes(b"AUTHORED")
        with self.assertRaisesRegex(ValueError, "inventory exceeds"):
            bridge._tree(oversized)
        unsafe = self.root / "output-symlink"
        unsafe.mkdir()
        (unsafe / "link").symlink_to(self.case.bundle / "Image")
        with self.assertRaisesRegex(ValueError, "direct single-link"):
            bridge._tree(unsafe)


if __name__ == "__main__":
    unittest.main()
