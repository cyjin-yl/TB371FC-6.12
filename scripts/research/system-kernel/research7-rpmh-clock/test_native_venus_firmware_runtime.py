#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned firmware-runtime wiring fixtures, never captured firmware or a guest.

The public fixed eleven-file admission must reject the visibly synthetic bytes.
Positive continuations replace only the private acquisition boundary with the
real private named-input lifetime primitive and an explicitly authored policy.
All complete bundle/header/newc checks, source and archive captures, actual
consumer build/run control flow, seven-descriptor binding, the old protocol
parsers and memory decoder remain production functions. Compiler/DT/QEMU and
the global strict verdict use the previously reviewed external fixture seams.
"""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_native_venus_runtime as runtime
import test_native_venus_firmware_inputs as inputs
import test_native_venus_firmware_build as builder

SOURCE_FILE = Path(consumer.__file__).resolve()
REAL_LOAD_GUARD = consumer.load_guard
BASELINE = consumer.NATIVE_VENUS_FIRMWARE_BASELINE
FIRMWARE_FIELDS = consumer.NATIVE_VENUS_FIRMWARE_BUILD_FIELDS
RETENTION = "native_venus_firmware_retention"


class NativeVenusFirmwareRuntimeTests(unittest.TestCase):
    def setUp(self):
        # Compose helpers only: no inheritance/repetition of the old 13 or 8 tests.
        self.builder = builder.NativeVenusFirmwareBuildTests("runTest")
        self.builder.setUp()
        self.addCleanup(self.builder.doCleanups)
        self.case = self.builder.case
        self.root = self.case.root
        self.synthetic, self.policy = inputs.synthetic_inputs()
        self.fixed_table = tuple(inputs.firmware._FILES)
        self.exit_hook = None

    def directory(self, label):
        return self.builder.directory(label + "-SYNTHETIC-FIRMWARE")

    def options(self, directory):
        return {"native_venus_firmware_inputs": True,
                "native_venus_firmware_directory": directory}

    def read_build(self, output):
        return json.loads((output / "build.json").read_text(),
                          object_pairs_hook=consumer.unique_json_fields)

    @contextlib.contextmanager
    def synthetic_admission(self, directory):
        """Private acquisition continuation, not a production selector or table."""
        with consumer._native_venus_firmware_module() as (module, loaded_sources):
            self.assertEqual(tuple(module._FILES), self.fixed_table)
            with module._retained_inputs(directory, self.policy) as (payloads, captured, sources):
                try:
                    yield {"module": module, "payloads": payloads, "inputs": captured,
                           "public_sources": sources, "loaded_sources": loaded_sources}
                finally:
                    if self.exit_hook is not None:
                        hook, self.exit_hook = self.exit_hook, None
                        hook()
            self.assertEqual(tuple(module._FILES), self.fixed_table)

    @contextlib.contextmanager
    def private_continuation(self):
        with mock.patch.object(consumer, "_native_venus_firmware_admission",
                               side_effect=self.synthetic_admission):
            yield
        self.assertEqual(tuple(inputs.firmware._FILES), self.fixed_table)

    def build_selected(self, label, directory=None):
        directory = directory or self.directory(label)
        output = self.root / label
        args = self.case.build_args(output=output, **self.options(directory))
        with self.builder.compiler_boundary():
            consumer.build(args)
        return output, self.read_build(output), directory

    @contextlib.contextmanager
    def payload_boundary(self):
        with self.case.dt_boundary(), mock.patch.object(
                consumer, "check_dtb", return_value=copy.deepcopy(builder.FULL_DT)):
            yield

    def check(self, output, build, directory):
        with self.payload_boundary():
            return consumer.check_cpufreq_runtime_payloads(
                output, build, self.case.pin, **runtime.OPTIONS, **self.options(directory))

    def verify(self, output, build, directory):
        with self.payload_boundary():
            return consumer.verify_native_venus_firmware_runtime_inputs(
                output, build, self.case.pin, native_videocc=True, **self.options(directory))

    @staticmethod
    def replace_inode(path):
        raw = path.read_bytes()
        mode = path.stat().st_mode & 0o777
        replacement = path.with_name(path.name + ".owned-replacement")
        replacement.write_bytes(raw)
        replacement.chmod(mode)
        os.replace(replacement, path)

    @contextlib.contextmanager
    def owned_source_paths(self):
        """Actual candidate bytes copied to a disposable source path for late writes."""
        source_root = self.root / "owned-public-sources"
        source_root.mkdir()
        for relative, size, digest in inputs.firmware._SOURCE_IDENTITIES:
            raw = (consumer.REPO / relative).read_bytes()
            self.assertEqual((len(raw), consumer.sha(raw)), (size, digest))
            target = source_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        caller = source_root / inputs.firmware._SOURCE_IDENTITIES[3][0]
        helper = caller.with_name(consumer.NATIVE_VENUS_FIRMWARE_MODULE)
        helper.write_bytes(SOURCE_FILE.with_name(consumer.NATIVE_VENUS_FIRMWARE_MODULE).read_bytes())
        # This changes only the owned source location used by the real capture;
        # neither executed functions, admission checks nor the fixed table change.
        with mock.patch.object(consumer, "__file__", str(caller)):
            yield caller, helper

    @contextlib.contextmanager
    def run_case(self, label, *, strict=True, timeout=False, nonzero=False):
        with self.case.run_fixture(label, strict=strict, timeout=timeout, nonzero=nonzero) as case:
            prior_loader = consumer.load_guard
            def actual_loader(name, raw, path):
                if name == "native_venus_runtime_firmware_inputs":
                    self.assertEqual(path, Path(consumer.__file__).resolve().with_name(
                        consumer.NATIVE_VENUS_FIRMWARE_MODULE))
                    return REAL_LOAD_GUARD(name, raw, path)
                return prior_loader(name, raw, path)
            with mock.patch.object(consumer, "load_guard", side_effect=actual_loader):
                directory = self.directory(label)
                case.args.native_venus_firmware_inputs = True
                case.args.native_venus_firmware_directory = directory
                case.build[runtime.CONFIG] = self.case.selection(firmware_inputs=True)
                # The old owned build authors sub-DT joins. This new full-DT
                # declaration is the same explicit external boundary as run_fixture.
                case.build["dt_contract"] = copy.deepcopy(builder.FULL_DT)
                base = consumer._native_venus_payload_base(
                    case.args.artifacts, case.build, self.case.pin,
                    native_videocc=True, firmware_inputs=True)
                old = (case.args.artifacts / "initramfs.cpio.gz").read_bytes()
                self.assertEqual(gzip.decompress(old), base["archive"])
                # This is a private run-input fixture; the actual one-write build
                # path is exercised separately below, never inferred from this edit.
                (case.args.artifacts / "initramfs.cpio.gz").unlink()
                consumer._build_native_venus_firmware(
                    case.args.artifacts, case.build, base, directory)
                self.case.save_build(case.args.artifacts, case.build)
                yield case, directory

    def test_default_off_real_build_and_closed_selector_contract(self):
        normal = self.case.build_args(output=self.root / "default")
        explicit = self.case.build_args(output=self.root / "explicit-off",
                                        native_venus_firmware_inputs=False,
                                        native_venus_firmware_directory=None)
        with self.builder.compiler_boundary(), \
                mock.patch.object(consumer, "_native_venus_firmware_admission",
                                  side_effect=AssertionError("unselected firmware read")), \
                mock.patch.object(consumer, "_native_venus_firmware_source_capture",
                                  side_effect=AssertionError("unselected source read")):
            consumer.build(normal)
            consumer.build(explicit)
            left, right = self.read_build(normal.output), self.read_build(explicit.output)
            self.assertEqual(left["artifacts"], right["artifacts"])
            for name in left["artifacts"]:
                self.assertEqual((normal.output / name).read_bytes(), (explicit.output / name).read_bytes())
            self.assertNotIn(BASELINE, {path.name for path in explicit.output.iterdir()})
            self.assertFalse(right[runtime.CONFIG]["external_firmware_input_added"])
            self.assertTrue(all(key not in right for key in
                                (*FIRMWARE_FIELDS, *consumer.NATIVE_VENUS_FIRMWARE_RUNTIME_FIELDS)))
            self.assertIsNone(consumer.verify_native_venus_firmware_runtime_inputs(
                explicit.output, right, self.case.pin))
            for key in (*FIRMWARE_FIELDS, *consumer.NATIVE_VENUS_FIRMWARE_RUNTIME_FIELDS):
                with self.subTest(orphan=key):
                    altered = {**right, key: {}}
                    with self.assertRaisesRegex(ValueError, "explicit selector"):
                        consumer.check_cpufreq_runtime_payloads(
                            explicit.output, altered, self.case.pin, **runtime.OPTIONS)
                    with self.assertRaisesRegex(ValueError, "explicit selector"):
                        consumer.verify_native_venus_firmware_runtime_inputs(
                            explicit.output, altered, self.case.pin)
        for enabled, directory, native in ((0, None, True), (1, self.root, True),
                                            ("yes", self.root, True), (True, None, True),
                                            (False, self.root, True), (True, self.root, False)):
            with self.subTest(enabled=enabled, directory=directory, native=native):
                with self.assertRaises(ValueError):
                    consumer.native_venus_firmware_options(enabled, directory, native_venus=native)
        with self.assertRaisesRegex(ValueError, "directory requires"):
            consumer.build(self.case.build_args(output=self.root / "must-not-exist",
                native_venus_firmware_directory=self.root / "nonexistent"))
        self.assertFalse((self.root / "must-not-exist").exists())

    def test_public_fixed_admission_rejects_synthetic_after_n32_and_full_dt(self):
        directory = self.directory("public-rejection")
        output = self.root / "public-rejection"
        with self.builder.compiler_boundary(), mock.patch.object(
                consumer, "_native_venus_firmware_admission",
                wraps=consumer._native_venus_firmware_admission) as admitted:
            with self.assertRaisesRegex(ValueError, "firmware input size differs"):
                consumer.build(self.case.build_args(output=output, **self.options(directory)))
            self.assertEqual(admitted.call_count, 1)
        failed = self.read_build(output)
        self.assertFalse(failed["build_completed"])
        self.assertTrue((output / BASELINE).is_file())
        self.assertFalse((output / "initramfs.cpio.gz").exists())
        self.assertNotIn("native_venus_firmware_inputs", failed)
        self.assertEqual(tuple(inputs.firmware._FILES), self.fixed_table)
        wrong_bundle = self.root / "N30"
        _, wrong_pin = runtime.make_bundle(wrong_bundle, helper_count=1)
        with self.builder.compiler_boundary(), mock.patch.object(
                consumer, "_native_venus_firmware_admission",
                side_effect=AssertionError("N32 must precede firmware acquisition")):
            with self.assertRaisesRegex(ValueError, "N32"):
                consumer.build(self.case.build_args(output=self.root / "wrong-N",
                    icc_kernel_bundle=wrong_bundle, icc_bundle_sha256=wrong_pin, **self.options(directory)))
        with self.builder.compiler_boundary(), mock.patch.object(
                consumer, "check_dtb", side_effect=ValueError("authored full-DT boundary refusal")), \
                mock.patch.object(consumer, "_native_venus_firmware_admission",
                                  side_effect=AssertionError("full DT must precede firmware acquisition")):
            with self.assertRaisesRegex(ValueError, "full-DT boundary refusal"):
                consumer.build(self.case.build_args(output=self.root / "wrong-DT", **self.options(directory)))
        with self.builder.compiler_boundary(), self.assertRaisesRegex(ValueError, "overlap"):
            consumer.build(self.case.build_args(output=directory / "inside-input", **self.options(directory)))
        self.assertFalse((directory / "inside-input").exists())

    def test_private_build_writes_selected_once_and_rebuilds_complete_archive(self):
        output = self.root / "actual-build"
        writes = []
        original_open = Path.open
        def observe_open(path, mode="r", *args, **kwargs):
            if path in (output / "initramfs.cpio.gz", output / BASELINE) and any(c in mode for c in "wax+"):
                writes.append((path.name, mode))
            return original_open(path, mode, *args, **kwargs)
        with self.private_continuation(), mock.patch.object(Path, "open", observe_open):
            output, build, directory = self.build_selected("actual-build")
            summary, payload = self.check(output, build, directory)
            verified = self.verify(output, build, directory)
        self.assertEqual(writes, [(BASELINE, "xb"), ("initramfs.cpio.gz", "xb")])
        self.assertTrue(build["build_completed"])
        self.assertTrue(build[runtime.CONFIG]["external_firmware_input_added"])
        self.assertEqual(set(build["artifacts"]), set(builder.bridge.ARTIFACT_NAMES))
        self.assertEqual(summary["new_signed_module_count"], 32)
        self.assertEqual(summary, build["icc_kernel_bundle"])
        self.assertEqual(len(payload), 39)
        self.assertEqual(json.loads(payload["bundle.json"]), self.case.manifest)
        self.assertEqual({name for name in payload if name.endswith(".ko")},
                         {"modules/" + row["filename"] for row in self.case.manifest["modules"]})
        baseline_raw = (output / BASELINE).read_bytes()
        selected_raw = (output / "initramfs.cpio.gz").read_bytes()
        self.assertNotEqual(baseline_raw, selected_raw)
        self.assertEqual(consumer.identity(output / "initramfs.cpio.gz"), build["artifacts"]["initramfs.cpio.gz"])
        baseline, selected = gzip.decompress(baseline_raw), gzip.decompress(selected_raw)
        before, after = consumer.parse_newc(baseline), consumer.parse_newc(selected)
        old = {name: (fields, raw) for name, fields, raw in before if name != "TRAILER!!!"}
        current = {name: (fields, raw) for name, fields, raw in after if name != "TRAILER!!!"}
        self.assertTrue(all(current[name] == value for name, value in old.items()))
        for name, _, _, target in self.fixed_table:
            self.assertEqual(current[inputs.firmware.TARGET_DIRECTORY + "/" + target][1], self.synthetic[name])
        self.assertEqual(sum(name.endswith(".ko") for name in current), 32)
        self.assertEqual(verified["selected_gzip"], build["artifacts"]["initramfs.cpio.gz"])
        self.assertEqual(verified["selected_newc"], {"bytes": len(selected), "sha256": consumer.sha(selected)})
        self.assertEqual(verified["baseline"], build["native_venus_firmware_baseline"])
        self.assertTrue(verified["verification_completed"])
        for key in ("source_authentication_verified", "runtime_fd_inode_independently_reverified",
                    "runtime_pass_fds_independently_observed", "firmware_loading_qualified",
                    "pas9_qualified", "hfi_initialization_qualified", "native_probe_qualified",
                    "physical_or_guest_qualification"):
            self.assertIs(verified[key], False)
        rendered = (json.dumps({"native_venus_firmware_runtime_inputs": verified}, indent=2) + "\n").encode("ascii")
        self.assertLessEqual(len(rendered), 128 * 1024)
        contract = inputs.firmware.native_venus_firmware_contract()
        self.assertEqual(contract["schema"], "tb371fc-native-venus-firmware-contract-v2")
        self.assertEqual(contract["metadata_source_commit"], "52ace76cf705c8ecf2e24ef39c5a77c2ec8c56a1")
        self.assertNotIn("source_commit", contract)
        self.assertEqual(contract["consumer_source_identity"]["sha256"], consumer.sha(SOURCE_FILE.read_bytes()))

    def test_selected_checker_rejects_receipt_selector_and_all_extra_archive_bytes(self):
        with self.private_continuation():
            output, build, directory = self.build_selected("mutations")
            for key in FIRMWARE_FIELDS:
                with self.subTest(missing=key):
                    altered = copy.deepcopy(build)
                    del altered[key]
                    with self.assertRaises(ValueError):
                        self.check(output, altered, directory)
            altered = copy.deepcopy(build)
            altered["native_venus_firmware_inputs"]["firmware_inputs_added"] = 1
            with self.assertRaisesRegex(ValueError, "input receipt"):
                self.check(output, altered, directory)
            altered = copy.deepcopy(build)
            altered["native_venus_firmware_sources"]["mm8013_ktz_consumer.py"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "source declaration"):
                self.check(output, altered, directory)
            with self.assertRaisesRegex(ValueError, "explicit selector"):
                consumer.check_cpufreq_runtime_payloads(output, build, self.case.pin, **runtime.OPTIONS)
            raw = (output / "initramfs.cpio.gz").read_bytes()
            entries = consumer.parse_newc(gzip.decompress(raw))
            mutations = []
            extra = [row for row in entries if row[0] != "TRAILER!!!"]
            extra.append(inputs.entry("lib/firmware/undeclared.bin", b"SYNTHETIC EXTRA", 0o100644, 99999))
            extra.append(entries[-1])
            mutations.append(extra)
            changed = copy.deepcopy(entries)
            name = inputs.firmware.TARGET_DIRECTORY + "/venus.mbn"
            index = next(i for i, row in enumerate(changed) if row[0] == name)
            changed[index] = (changed[index][0], changed[index][1], b"SYNTHETIC DIFFERENT FIRMWARE")
            mutations.append(changed)
            changed = copy.deepcopy(entries)
            index = next(i for i, row in enumerate(changed) if row[0].endswith(".ko"))
            changed[index][1][1] ^= 0o001
            mutations.append(changed)
            for index, rows in enumerate(mutations):
                with self.subTest(archive=index):
                    encoded = gzip.compress(inputs.authored_newc(rows), mtime=0)
                    (output / "initramfs.cpio.gz").write_bytes(encoded)
                    altered = copy.deepcopy(build)
                    altered["artifacts"]["initramfs.cpio.gz"] = {
                        "bytes": len(encoded), "sha256": consumer.sha(encoded)}
                    with self.assertRaisesRegex(ValueError, "selected gzip identity differs"):
                        self.check(output, altered, directory)
                    (output / "initramfs.cpio.gz").write_bytes(raw)
            baseline_raw = (output / BASELINE).read_bytes()
            (output / BASELINE).write_bytes(b"changed baseline")
            with self.assertRaisesRegex(ValueError, "archive inode/content differs"):
                self.check(output, build, directory)
            (output / BASELINE).write_bytes(baseline_raw)

    def test_admission_exit_same_bytes_inode_replacement_cannot_become_the_first_capture(self):
        with self.private_continuation():
            for name in (BASELINE, "initramfs.cpio.gz"):
                with self.subTest(stage="build", name=name):
                    label = "build-exit-" + ("baseline" if name == BASELINE else "selected")
                    output = self.root / label
                    self.exit_hook = lambda path=output / name: self.replace_inode(path)
                    with self.assertRaisesRegex(ValueError, "written archive changed during admission finalization"):
                        self.build_selected(label)
                    self.assertIsNone(self.exit_hook)
                    failed = self.read_build(output)
                    self.assertFalse(failed["build_completed"])
                    self.assertNotIn("native_venus_firmware_inputs", failed)
            for api in ("payload", "verifier"):
                for name in (BASELINE, "initramfs.cpio.gz"):
                    with self.subTest(stage=api, name=name):
                        label = api + "-" + ("baseline" if name == BASELINE else "selected")
                        output, build, directory = self.build_selected(label)
                        self.exit_hook = lambda path=output / name: self.replace_inode(path)
                        with self.assertRaisesRegex(ValueError, "current named source/archive capture changed"):
                            (self.check if api == "payload" else self.verify)(output, build, directory)
                        self.assertIsNone(self.exit_hook)

    def test_actual_run_uses_selected_fd_bytes_and_keeps_original_strict_failure(self):
        with self.private_continuation():
            for strict in (True, False):
                with self.subTest(strict=strict):
                    with self.run_case("run-" + str(strict), strict=strict) as (case, directory):
                        selected = (case.args.artifacts / "initramfs.cpio.gz").read_bytes()
                        baseline = (case.args.artifacts / BASELINE).read_bytes()
                        prior = consumer.subprocess.run.side_effect
                        observed = []
                        def inspect_selected(argv, stdout, **kwargs):
                            fd = int(Path(argv[argv.index("-initrd") + 1]).name)
                            self.assertIn(fd, kwargs["pass_fds"])
                            self.assertEqual(len(kwargs["pass_fds"]), 7)
                            self.assertEqual(consumer.fd_bytes(fd), selected)
                            self.assertNotEqual(consumer.fd_bytes(fd), baseline)
                            observed.append(fd)
                            return prior(argv, stdout, **kwargs)
                        with mock.patch.object(consumer.subprocess, "run", side_effect=inspect_selected), \
                                contextlib.redirect_stdout(io.StringIO()):
                            if strict:
                                with self.assertRaisesRegex(ValueError, "derived L3 request"):
                                    consumer.run_guest(case.args)
                            else:
                                consumer.run_guest(case.args)
                        self.assertEqual(len(observed), 1)
                    launch = json.loads((case.args.output / "launch.json").read_text())
                    result = json.loads((case.args.output / "run.json").read_text())
                    expected = case.build["artifacts"]["initramfs.cpio.gz"]
                    self.assertEqual(launch["artifacts"]["initramfs.cpio.gz"], expected)
                    self.assertEqual(launch["launch_artifacts"]["initramfs.cpio.gz"], expected)
                    self.assertEqual(result["artifacts"]["initramfs.cpio.gz"], expected)
                    self.assertEqual(result["launch_artifacts"]["initramfs.cpio.gz"], expected)
                    self.assertEqual((case.args.output / "launch-artifacts/initramfs.cpio.gz").read_bytes(), selected)
                    self.assertTrue(result[RETENTION]["verification_completed"])
                    self.assertFalse(result[RETENTION]["qualified"])
                    self.assertNotIn(RETENTION, launch)
                    self.assertEqual(launch["native_venus_firmware_input_capture"],
                                     result["native_venus_firmware_input_capture"])
                    self.assertTrue(result[runtime.RESULT]["verification_completed"])
                    self.assertTrue(result[runtime.extraction.RESULT_KEY]["diagnostic_available"])
                    for child in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native", "mdss_native"):
                        self.assertTrue(result[child]["passed"], child)
                    self.assertIs(result["guest_checks_completed"], not strict)
                    if strict:
                        self.assertEqual(result["error"], runtime.STRICT_ERROR)
                    else:
                        self.assertNotIn("error", result)
                    encoded = (json.dumps({RETENTION: result[RETENTION]}, indent=2) + "\n").encode("ascii")
                    self.assertLessEqual(len(encoded), 128 * 1024)
                    self.case.assert_seven_closed(case.args)

    def test_timeout_nonzero_and_pre_tuple_input_failure_do_not_borrow_diagnostics(self):
        with self.private_continuation():
            for mode in ("timeout", "nonzero", "early-input"):
                with self.subTest(mode=mode):
                    with self.run_case(mode, timeout=mode == "timeout", nonzero=mode == "nonzero") as (case, directory):
                        prior = consumer.subprocess.run.side_effect
                        def before_snapshot(argv, stdout, **kwargs):
                            result = prior(argv, stdout, **kwargs)
                            if mode == "early-input":
                                self.replace_inode(directory / "venus.mdt")
                            return result
                        with mock.patch.object(consumer.subprocess, "run", side_effect=before_snapshot), \
                                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                            consumer.run_guest(case.args)
                        case.verdict.assert_not_called()
                        case.parser.assert_not_called()
                    result = json.loads((case.args.output / "run.json").read_text())
                    self.assertFalse(result["guest_checks_completed"])
                    self.assertFalse(result[runtime.RESULT]["diagnostic_available"])
                    self.assertFalse(result[runtime.extraction.RESULT_KEY]["diagnostic_available"])
                    self.assertIn("serial", result["failure_observation_artifacts"])
                    self.assertIs(result[RETENTION]["verification_completed"], mode != "early-input")
                    if mode == "timeout":
                        self.assertIn("600 seconds", result["error"])
                    elif mode == "nonzero":
                        self.assertIn("exited unsuccessfully", result["error"])
                    else:
                        self.assertIn("input receipt", result["error"])
                    self.case.assert_seven_closed(case.args)

    def test_late_output_input_and_owned_helper_changes_never_replace_the_primary_error(self):
        with self.owned_source_paths() as (_, helper), self.private_continuation():
            original_helper = helper.read_bytes()
            for mode, strict in (("selected", True), ("baseline", True), ("input", True),
                                 ("source", True), ("source", False)):
                with self.subTest(mode=mode, strict=strict):
                    with self.run_case("late-" + mode + "-" + str(strict), strict=strict) as (case, directory):
                        prior = case.verdict.side_effect
                        changed = []
                        def late_change(*args, **kwargs):
                            if not changed:
                                changed.append(True)
                                if mode == "source":
                                    helper.write_bytes(original_helper + b"\n# owned late source change\n")
                                elif mode == "input":
                                    self.replace_inode(directory / "venus.mdt")
                                else:
                                    path = case.args.artifacts / (
                                        "initramfs.cpio.gz" if mode == "selected" else BASELINE)
                                    self.replace_inode(path)
                            return prior(*args, **kwargs)
                        case.verdict.side_effect = late_change
                        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                            consumer.run_guest(case.args)
                        self.assertEqual(changed, [True])
                    result = json.loads((case.args.output / "run.json").read_text())
                    self.assertFalse(result["guest_checks_completed"])
                    self.assertFalse(result[RETENTION]["verification_completed"])
                    if strict:
                        self.assertEqual(result["error"], runtime.STRICT_ERROR)
                    else:
                        self.assertIn("retention", result["error"])
                    self.case.assert_seven_closed(case.args)
                    helper.write_bytes(original_helper)


if __name__ == "__main__":
    unittest.main()
