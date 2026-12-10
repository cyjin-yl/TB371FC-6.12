#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Negative acceptance tests; generated marker strings are not guest evidence."""
import contextlib
import copy
import io
import json
import os
import struct
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer


class ConsumerAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.lines = [f"{consumer.MARKER}step={step} actual={value} expected={value}"
                      for step, value in consumer.expected_steps()]

    def test_definition_is_accepted_without_promoting_battery_binding(self):
        # Synthetic parser fixture only. It must not populate runtime receipts.
        result = consumer.validate_log("\n".join(self.lines))
        self.assertTrue(result["guest_checks_completed"])
        self.assertEqual((result["checks"], result["observations"], result["metadata_request_checks"]),
                         (184, 159, 25))
        self.assertFalse(result["mm8013_power_supply_bound"])
        self.assertFalse(result["mm8013_samples_injected"])
        self.assertFalse(result["gpio54_settle_time_measured"])

    def test_complete_marker_alone_is_rejected(self):
        with self.assertRaises(ValueError):
            consumer.validate_log(self.lines[-1])

    def test_missing_secondary_readback_is_rejected(self):
        index = next(i for i, line in enumerate(self.lines) if "step=ktz-register-read " in line)
        del self.lines[index:index + 6]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_duplicate_or_reordered_marker_is_rejected(self):
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines + self.lines[-1:]))
        self.lines[0], self.lines[1] = self.lines[1], self.lines[0]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_foreign_driver_errno_is_not_the_mainline_contract(self):
        log = "\n".join(self.lines).replace("actual=-6 expected=-6", "actual=-107 expected=-107", 1)
        with self.assertRaises(ValueError):
            consumer.validate_log(log)

    def test_nack_without_preceding_batid_exchange_is_rejected(self):
        index = next(i for i, line in enumerate(self.lines) if "step=mm-batid-command " in line)
        del self.lines[index:index + 3]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_fake_successful_sample_or_battery_binding_is_rejected(self):
        for old, new in (("actual=-6 expected=-6", "actual=2 expected=2"),
                         ("step=mm-driver-unbound actual=0 expected=0", "step=mm-driver-unbound actual=1 expected=1"),
                         ("step=mm-batid-command actual=1 expected=1", "step=mm-batid-command actual=-6 expected=-6")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                consumer.validate_log("\n".join(self.lines).replace(old, new, 1))

    def test_failed_value_and_kernel_fault_are_rejected(self):
        log = "\n".join(self.lines)
        with self.assertRaises(ValueError):
            consumer.validate_log(log.replace("step=ktz5-bound actual=1", "step=ktz5-bound actual=0"))
        for fault in (consumer.MARKER + "FAIL", "Kernel panic - not syncing", "Internal error: Oops"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                consumer.validate_log(log + "\n" + fault)

    def test_run_requires_boot_banner_before_parser_acceptance(self):
        with self.assertRaisesRegex(ValueError, "boot banner"):
            consumer.validate_run_log("\n".join(self.lines))
        accepted = consumer.validate_run_log(consumer.BOOT_BANNER + "\n" + "\n".join(self.lines))
        self.assertTrue(accepted["guest_checks_completed"])

    def _read_across_path_replacement(self, target):
        """Read through target while its directory entry is replaced and restored."""
        target = Path(target)
        actual = Path(os.readlink(target)) if str(target).startswith("/proc/self/fd/") else target
        saved = actual.with_name(actual.name + ".boundary-backup")
        os.replace(actual, saved)
        try:
            actual.write_bytes(b"replacement at subprocess boundary")
            return target.read_bytes()
        finally:
            actual.unlink(missing_ok=True)
            os.replace(saved, actual)

    def _run_fixture(self, root, serial, replace_source=False, replace_launch_paths=False,
                     replace_qemu_path=False, replace_guard=False):
        artifacts, source, run_out = root / "artifacts", root / "qemu-source", root / "run"
        artifacts.mkdir()
        source.mkdir()
        qemu = root / "qemu-system-aarch64"
        qemu.write_bytes(b"not executed")
        guard = source / "tb371fc/scripts/model_only.py"
        guard.parent.mkdir(parents=True)
        validation_marker = root / "guard-validated"
        guard.write_text("# pinned guard fixture\n" if not replace_guard else
                         "from pathlib import Path\n"
                         "def validate_command(argv):\n"
                         f"    Path({str(validation_marker)!r}).write_text('validated')\n")
        names = ("Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
        for name in names:
            (artifacts / name).write_bytes(name.encode())
        build = {"build_completed": True, "profile": consumer.PROFILE,
                 "artifacts": {name: consumer.identity(artifacts / name) for name in names}}
        (artifacts / "build.json").write_text(json.dumps(build))
        args = SimpleNamespace(output=run_out, artifacts=artifacts, qemu=qemu,
                               qemu_source=source, timeout=5, diagnostics=False)
        observations = {}
        args.boundary_observations = observations
        original_guard_identity = consumer.identity(guard)
        def fake_verify(*verify_args, **verify_kwargs):
            if replace_guard:
                # The run path must have captured the verified bytes already.
                guard.write_bytes(b"def validate_command(argv):\n    pass\n")
            return {"qemu": consumer.identity(qemu), "model_only_guard": original_guard_identity,
                    "qemu_board_source": {"sha256": "fixture", "bytes": 1},
                    "qemu_source_commit": consumer.QEMU_SOURCE_COMMIT}
        def fake_run(argv, stdout, **kwargs):
            if replace_launch_paths:
                for flag in ("-kernel", "-dtb", "-initrd"):
                    observations[flag] = self._read_across_path_replacement(argv[argv.index(flag) + 1])
            if replace_qemu_path:
                observations["qemu"] = self._read_across_path_replacement(argv[0])
            observations["pass_fds"] = kwargs.get("pass_fds")
            if replace_source:
                # Simulate a boundary replacement after the launch copies were made.
                (artifacts / "consumer.dtb").write_bytes(b"replaced after snapshot")
            stdout.write(serial)
            return SimpleNamespace(returncode=0)
        patches = [mock.patch.object(consumer, "IMAGE_SHA", consumer.sha(b"Image")),
                   mock.patch.object(consumer, "check_dtb", return_value={}),
                   mock.patch.object(consumer, "verify_qemu_identity", side_effect=fake_verify),
                   mock.patch.object(consumer.subprocess, "run", side_effect=fake_run)]
        if not replace_guard:
            def validate_fixture(argv):
                self.assertFalse(any(str(value).startswith("/proc/self/fd/") for value in argv))
                argv[1:1] = [flag for flag in ("-no-user-config", "-nodefaults") if flag not in argv]
            patches.append(mock.patch.object(
                consumer, "load_guard", return_value=SimpleNamespace(validate_command=validate_fixture)))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return args

    def test_run_level_marker_only_success_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self._run_fixture(Path(directory), "\n".join(self.lines))
            with self.assertRaisesRegex(ValueError, "boot banner"):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertFalse(record["guest_checks_completed"])
            self.assertFalse(record["guest_kernel_boot_observed"])

    def test_launch_copies_survive_source_replacement_at_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(Path(directory), serial, replace_source=True)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertTrue(record["guest_checks_completed"])
            self.assertEqual((args.output / "launch-artifacts/consumer.dtb").read_bytes(), b"consumer.dtb")
            self.assertNotEqual(args.artifacts.joinpath("consumer.dtb").read_bytes(), b"consumer.dtb")

    def test_launch_descriptors_survive_path_replacement_at_subprocess_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(Path(directory), serial, replace_launch_paths=True)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertEqual(args.boundary_observations["-kernel"], b"Image")
            self.assertEqual(args.boundary_observations["-dtb"], b"consumer.dtb")
            self.assertEqual(args.boundary_observations["-initrd"], b"initramfs.cpio.gz")
            for flag in ("-kernel", "-dtb", "-initrd"):
                self.assertTrue(record["argv"][record["argv"].index(flag) + 1].startswith("/proc/self/fd/"))
            self.assertEqual(set(args.boundary_observations["pass_fds"]),
                             {record["qemu_fd"], *record["launch_fds"].values()})

    def test_guard_insertions_survive_descriptor_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(Path(directory), serial)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertIn("-no-user-config", record["guard_validated_argv"])
            self.assertIn("-nodefaults", record["guard_validated_argv"])
            self.assertEqual(record["argv"][1:3], ["-no-user-config", "-nodefaults"])
            self.assertTrue(record["argv"][0].startswith("/proc/self/fd/"))
            self.assertFalse(str(record["guard_validated_argv"][0]).startswith("/proc/self/fd/"))

    def test_qemu_descriptor_survives_executable_path_replacement_at_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(Path(directory), serial, replace_qemu_path=True)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertEqual(args.boundary_observations["qemu"], b"not executed")
            self.assertTrue(record["argv"][0].startswith("/proc/self/fd/"))
            self.assertIn(record["qemu_fd"], args.boundary_observations["pass_fds"])
            self.assertEqual(record["qemu"]["sha256"], consumer.sha(b"not executed"))
            self.assertTrue(record["qemu_binary_unchanged"])

    def test_guard_executes_the_verified_bytes_after_source_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(root, serial, replace_guard=True)
            guard = args.qemu_source / "tb371fc/scripts/model_only.py"
            expected = consumer.identity(guard)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertEqual((root / "guard-validated").read_text(), "validated")
            self.assertEqual(record["model_only_guard"], expected)
            self.assertNotEqual(consumer.identity(guard), expected)

    def test_launch_copy_path_replacement_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts = root / "artifacts"
            artifacts.mkdir()
            expected = {}
            for name in ("Image", "initramfs.cpio.gz", "consumer.dtb"):
                (artifacts / name).write_bytes(name.encode())
                expected[name] = consumer.identity(artifacts / name)
            out = root / "run"
            out.mkdir()
            snapshots = consumer.snapshot_artifacts(artifacts, out, expected)
            try:
                snapshots["Image"]["path"].unlink()
                snapshots["Image"]["path"].write_bytes(b"Image")
                with self.assertRaisesRegex(ValueError, "replaced"):
                    consumer.verify_snapshots(snapshots)
            finally:
                for item in snapshots.values():
                    consumer.os.close(item["fd"])

    def test_pinned_qemu_source_guard_and_artifact_are_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qemu, source, guard = root / "qemu", root / "source", root / "source/tb371fc/scripts/model_only.py"
            guard.parent.mkdir(parents=True)
            board = source / "hw/arm/lenovo-tb371fc.c"
            board.parent.mkdir(parents=True)
            qemu.write_bytes(b"qemu")
            guard.write_bytes(b"guard")
            board.write_bytes(b"board")
            identities = [(consumer, "QEMU_SHA", consumer.identity(qemu)["sha256"]),
                          (consumer, "MODEL_ONLY_SHA", consumer.identity(guard)["sha256"]),
                          (consumer, "QEMU_BOARD_SHA", consumer.identity(board)["sha256"])]
            correct = {name: digest for _, name, digest in identities}
            with contextlib.ExitStack() as stack:
                for name, digest in correct.items():
                    stack.enter_context(mock.patch.object(consumer, name, digest))
                stack.enter_context(mock.patch.object(consumer.subprocess, "run", return_value=SimpleNamespace(
                    stdout=consumer.QEMU_SOURCE_COMMIT + "\n")))
                result = consumer.verify_qemu_identity(qemu, source, guard)
                self.assertEqual(result["qemu_source_commit"], consumer.QEMU_SOURCE_COMMIT)
            for name in ("QEMU_SHA", "MODEL_ONLY_SHA", "QEMU_BOARD_SHA"):
                wrong = dict(correct, **{name: "0" * 64})
                with contextlib.ExitStack() as stack:
                    for key, digest in wrong.items():
                        stack.enter_context(mock.patch.object(consumer, key, digest))
                    stack.enter_context(mock.patch.object(consumer.subprocess, "run", return_value=SimpleNamespace(
                        stdout=consumer.QEMU_SOURCE_COMMIT + "\n")))
                    with self.assertRaises(ValueError):
                        consumer.verify_qemu_identity(qemu, source, guard)
            with mock.patch.object(consumer, "QEMU_SHA", consumer.identity(qemu)["sha256"]), \
                 mock.patch.object(consumer, "MODEL_ONLY_SHA", consumer.identity(guard)["sha256"]), \
                 mock.patch.object(consumer, "QEMU_BOARD_SHA", consumer.identity(board)["sha256"]), \
                 mock.patch.object(consumer.subprocess, "run", return_value=SimpleNamespace(stdout="0" * 40 + "\n")), \
                 self.assertRaisesRegex(ValueError, "source commit"):
                consumer.verify_qemu_identity(qemu, source, guard)

    def test_requested_profile_and_model_are_exact(self):
        def nodes(profile, model, fsa):
            result = {"/": {"model": model.encode() + b"\0"},
                      "/chosen": {"tb371fc,qemu-consumer-profile": profile.encode() + b"\0"}}
            parts = consumer.FSA4480_NODE.strip("/").split("/")
            for i in range(1, len(parts) + 1):
                result["/" + "/".join(parts[:i])] = {}
            result[consumer.FSA4480_NODE]["status"] = fsa
            return result
        def strings(raw):
            return raw.rstrip(b"\0").decode().split("\0")
        with self.assertRaisesRegex(ValueError, "requested profile"):
            consumer.check_profile_identity(nodes(consumer.PROFILE, consumer.MODEL, b"okay\0"), strings,
                                            consumer.COMPONENT_PROFILE)
        with self.assertRaisesRegex(ValueError, "model identity"):
            consumer.check_profile_identity(nodes(consumer.PROFILE, "wrong", b"okay\0"), strings, consumer.PROFILE)
        with self.assertRaisesRegex(ValueError, "must remain enabled"):
            consumer.check_profile_identity(nodes(consumer.PROFILE, consumer.MODEL, b"disabled\0"), strings,
                                            consumer.PROFILE)
        with self.assertRaisesRegex(ValueError, "must be isolated"):
            consumer.check_profile_identity(nodes(consumer.COMPONENT_PROFILE, consumer.COMPONENT_MODEL, b"okay\0"),
                                            strings, consumer.COMPONENT_PROFILE)
        self.assertEqual(consumer.check_profile_identity(
            nodes(consumer.PROFILE, consumer.MODEL, b"okay\0"), strings, consumer.PROFILE),
            (consumer.PROFILE, False))
        default_enabled = nodes(consumer.PROFILE, consumer.MODEL, b"okay\0")
        del default_enabled[consumer.FSA4480_NODE]["status"]
        self.assertEqual(consumer.check_profile_identity(default_enabled, strings, consumer.PROFILE),
                         (consumer.PROFILE, False))
        self.assertEqual(consumer.check_profile_identity(
            nodes(consumer.COMPONENT_PROFILE, consumer.COMPONENT_MODEL, b"disabled\0"), strings,
            consumer.COMPONENT_PROFILE), (consumer.COMPONENT_PROFILE, True))

    def _artifact_contract(self):
        # Synthetic identity only: no executable, build or guest result follows.
        return {"schema": consumer.QEMU_CONTRACT_SCHEMA, "repository": "cyjin-yl/qemu-tb371fc",
                "source_commit": "1" * 40, "source_tree": "2" * 40,
                "qemu_sha256": consumer.sha(b"new-qemu"), "qemu_bytes": 8,
                "board_sha256": consumer.sha(b"new-board"), "model_only_sha256": consumer.MODEL_ONLY_SHA}

    def test_explicit_artifact_contract_is_bound_to_its_complete_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.json"
            raw = (json.dumps(self._artifact_contract()) + "\n").encode()
            path.write_bytes(raw)
            selected = consumer.read_qemu_contract(path, consumer.sha(raw))
            self.assertEqual(selected, {"sha256": consumer.sha(raw), "bytes": len(raw),
                                        "contract": self._artifact_contract()})
            for digest in (None, "", "0" * 64, consumer.sha(raw)[:-1]):
                with self.subTest(digest=digest), self.assertRaises(ValueError):
                    consumer.read_qemu_contract(path, digest)
            path.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "SHA256 differs"):
                consumer.read_qemu_contract(path, consumer.sha(raw))

    def test_artifact_contract_rejects_ambiguous_or_overbroad_identities(self):
        good = self._artifact_contract()
        invalid = [dict(good, repository="another/qemu"), dict(good, schema="other-v1"),
                   dict(good, qemu_bytes=True), dict(good, qemu_bytes=8.0), dict(good, qemu_bytes=0),
                   dict(good, source_commit="HEAD"), dict(good, source_tree="short"),
                   dict(good, qemu_sha256="0" * 63), dict(good, board_sha256="0" * 40),
                   dict(good, model_only_sha256="0" * 64), dict(good, allow_any=True),
                   {k: v for k, v in good.items() if k != "source_tree"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.json"
            for i, payload in enumerate(invalid):
                raw = json.dumps(payload).encode()
                path.write_bytes(raw)
                with self.subTest(case=i), self.assertRaises(ValueError):
                    consumer.read_qemu_contract(path, consumer.sha(raw))
            raw = (json.dumps(good)[:-1] + ',"qemu_bytes":8}').encode()
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                consumer.read_qemu_contract(path, consumer.sha(raw))
            raw = json.dumps(good).encode() + b" " * 16385
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "16 KiB"):
                consumer.read_qemu_contract(path, consumer.sha(raw))

    def test_new_artifact_matches_elf_size_board_commit_tree_and_fixed_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qemu, source = root / "qemu", root / "source"
            guard, board = source / "tb371fc/scripts/model_only.py", source / "hw/arm/lenovo-tb371fc.c"
            guard.parent.mkdir(parents=True)
            board.parent.mkdir(parents=True)
            qemu.write_bytes(b"new-qemu")
            board.write_bytes(b"new-board")
            guard.write_bytes(b"fixed-guard-fixture")
            with mock.patch.object(consumer, "MODEL_ONLY_SHA", consumer.sha(guard.read_bytes())):
                contract = self._artifact_contract()
                raw = json.dumps(contract).encode()
                path = root / "artifact.json"
                path.write_bytes(raw)
                selected = consumer.read_qemu_contract(path, consumer.sha(raw))
                def git_revision(argv, **kwargs):
                    self.assertEqual(argv[:4], ["git", "-C", str(source), "rev-parse"])
                    return SimpleNamespace(stdout=contract["source_tree" if argv[-1] == "HEAD^{tree}" else
                                                           "source_commit"] + "\n")
                with mock.patch.object(consumer.subprocess, "run", side_effect=git_revision):
                    result = consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=selected)
                    self.assertEqual(result["qemu_source_tree"], contract["source_tree"])
                    self.assertEqual(result["qemu_artifact_contract"], selected)
                    for key, value in (("qemu_sha256", "0" * 64), ("qemu_bytes", 9),
                                       ("board_sha256", "0" * 64), ("source_commit", "3" * 40),
                                       ("source_tree", "4" * 40)):
                        wrong = dict(selected, contract=dict(contract, **{key: value}))
                        with self.subTest(field=key), self.assertRaises(ValueError):
                            consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=wrong)
                    guard.write_bytes(b"changed-guard")
                    with self.assertRaisesRegex(ValueError, "canonical model-only"):
                        consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=selected)

    def test_artifact_contract_options_must_be_paired_before_any_launch(self):
        for path, digest in ((Path("unused.json"), None), (None, "0" * 64), (None, "")):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as directory:
                args = self._run_fixture(Path(directory), consumer.BOOT_BANNER + "\n" + "\n".join(self.lines))
                args.qemu_contract, args.qemu_contract_sha256 = path, digest
                with self.assertRaisesRegex(ValueError, "required together"):
                    consumer.run_guest(args)
                self.assertFalse(json.loads((args.output / "run.json").read_text())["guest_checks_completed"])

    def test_fsa_effective_status_includes_disabled_parent_bus(self):
        def nodes(profile, model, fsa):
            result = {"/": {"model": model.encode() + b"\0"},
                      "/chosen": {"tb371fc,qemu-consumer-profile": profile.encode() + b"\0"}}
            parts = consumer.FSA4480_NODE.strip("/").split("/")
            for i in range(1, len(parts) + 1):
                result["/" + "/".join(parts[:i])] = {}
            result[consumer.FSA4480_NODE]["status"] = fsa
            return result
        def strings(raw):
            return raw.rstrip(b"\0").decode().split("\0")
        parent = consumer.FSA4480_NODE.rsplit("/", 1)[0]
        main = nodes(consumer.PROFILE, consumer.MODEL, b"okay\0")
        main[parent]["status"] = b"disabled\0"
        with self.assertRaisesRegex(ValueError, "must remain enabled"):
            consumer.check_profile_identity(main, strings, consumer.PROFILE)
        component = nodes(consumer.COMPONENT_PROFILE, consumer.COMPONENT_MODEL, b"okay\0")
        component[parent]["status"] = b"disabled\0"
        self.assertEqual(consumer.check_profile_identity(component, strings, consumer.COMPONENT_PROFILE),
                         (consumer.COMPONENT_PROFILE, True))

    def _pdc_serial(self):
        extra = [f"{consumer.PDC_MARKER}step={name} actual={value} expected={value}"
                 for name, value in consumer.pdc_expected_steps()]
        return consumer.BOOT_BANNER + "\n" + "\n".join(self.lines + extra)

    def _pdc_trace(self):
        def event(op, address, value):
            return (f"memory_region_ops_{op} cpu 0 mr 0x1234 addr 0x{address:x} "
                    f"value 0x{value:x} size 4 name 'qcom-pdc-registers'")
        rows = [event("read", 0x0b221000, 0x20000)]
        for pin in range(138):
            addr = 0x0b220010 + pin // 32 * 4
            rows += [event("read", addr, 0), event("write", addr, 0)]
        rows += [event("read", 0x0b220114, 0), event("write", 0x0b220114, 4),
                 event("read", 0x0b220010, 0x10), event("write", 0x0b220010, 0x12),
                 "qemu_system_shutdown_request reason=6"]
        return "\n".join(rows) + "\n"

    def test_pdc_profile_keeps_original_counts_and_requires_separate_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "pdc.log"
            trace.write_text(self._pdc_trace())
            result = consumer.validate_profile_run(self._pdc_serial(), consumer.PDC_PROFILE, trace)
            self.assertEqual((result["checks"], result["observations"], result["metadata_request_checks"]),
                             (184, 159, 25))
            self.assertEqual(result["pdc_checks"], 5)
            self.assertFalse(result["pdc_ram_shim_retained"])
            self.assertFalse(result["pdc_irq_delivery_verified"])
            self.assertEqual(result["pdc_mmio"]["pdc_initial_disable_pins"], 138)
            self.assertEqual(result["pdc_mmio"]["trace"]["line_count"], 282)
            self.assertEqual(result["pdc_mmio"]["trace"]["sha256"], consumer.sha(trace.read_bytes()))
            self.assertEqual(result["pdc_mmio"]["guest_shutdown_trace_line"], 282)
            with self.assertRaises(ValueError):
                consumer.validate_profile_run(self._pdc_serial(), consumer.PDC_PROFILE)
            with self.assertRaises(ValueError):
                consumer.validate_profile_run(consumer.BOOT_BANNER + "\n" + "\n".join(self.lines),
                                              consumer.PDC_PROFILE, trace)

    def test_pdc_rejects_incomplete_or_wrong_domain_trace(self):
        valid = self._pdc_trace()
        rows = valid.splitlines()
        variants = ["\n".join(rows[1:]) + "\n", "\n".join(rows[:277]) + "\n",
                    "\n".join(rows[:-1]) + "\n",
                    valid.replace("reason=6", "reason=4"), valid + rows[-1] + "\n",
                    rows[-1] + "\n" + "\n".join(rows[:-1]) + "\n",
                    valid.replace("cpu 0", "cpu -1", 1), valid.replace("size 4", "size 8", 1),
                    valid.replace("value 0x20000", "value 0x30200", 1), valid.rstrip("\n"),
                    valid.replace("addr 0xb220114", "addr 0xb220118"),
                    valid + "qcom-pdc: unsupported read offset 0x1234\n",
                    valid + "memory_region_ops_read cpu 0 mr 0x1 addr 0x17c000f0 value 0x0 size 4 name 'qcom-pdc-spi-config'\n"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            for raw in variants:
                with self.subTest(trace=raw[-120:]):
                    path.write_text(raw)
                    with self.assertRaises(ValueError):
                        consumer.validate_pdc_trace(path)
            path.write_text(valid)
            with mock.patch.object(consumer, "PDC_TRACE_MAX_BYTES", 32), self.assertRaises(ValueError):
                consumer.validate_pdc_trace(path)
            with self.assertRaises(ValueError):
                consumer.validate_pdc_trace(path, file_limit=len(valid))

    def test_pdc_marker_sequence_is_independent_and_strict(self):
        valid = self._pdc_serial()
        for changed in (valid.replace("pdc-driver-link actual=1", "pdc-driver-link actual=0"),
                        valid + "\n" + consumer.PDC_MARKER + "step=complete actual=0 expected=0",
                        valid + "\n" + consumer.PDC_MARKER + "FAIL"):
            with self.subTest(changed=changed[-120:]), self.assertRaises(ValueError):
                consumer.validate_pdc_log(changed)

    def test_pdc_command_is_explicit_and_old_commands_do_not_gain_reference(self):
        old = consumer.command(Path("qemu"), Path("inputs"))
        self.assertNotIn("qcom-pdc.reference-version=0x20000", old)
        argv = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.PDC_PROFILE,
                                pdc_trace=Path("output/pdc-mmio.log"))
        self.assertIn("qcom-pdc.reference-version=0x20000", argv)
        self.assertIn("trace:memory_region_ops_read", argv[argv.index("-d") + 1])
        self.assertIn("trace:qemu_system_shutdown_request", argv[argv.index("-d") + 1])
        self.assertEqual(argv[argv.index("-D") + 1], "output/pdc-mmio.log")
        self.assertEqual(argv[argv.index("-accel") + 1], "tcg,thread=single")
        self.assertFalse(any(value in argv for value in ("-qmp", "-qtest", "-gdb")))
        with self.assertRaises(ValueError):
            consumer.command(Path("qemu"), Path("inputs"), profile=consumer.PDC_PROFILE)

    def test_pdc_missing_trace_cannot_leave_a_success_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self._run_fixture(Path(directory), self._pdc_serial())
            build = json.loads((args.artifacts / "build.json").read_text())
            build["profile"] = consumer.PDC_PROFILE
            (args.artifacts / "build.json").write_text(json.dumps(build))
            source = args.qemu_source / "hw/intc/qcom-pdc.c"
            source.parent.mkdir(parents=True)
            source.write_text("/* identity-only test fixture; never executed */\n")
            with self.assertRaises(OSError):
                consumer.run_guest(args)
            result = json.loads((args.output / "run.json").read_text())
            self.assertFalse(result["guest_checks_completed"])
            self.assertIn("error", result["pdc_trace_artifact"])

    def _llcc_serial(self):
        extra = [f"{consumer.LLCC_MARKER}step={name} actual={value} expected={value}"
                 for name, value in consumer.llcc_expected_steps()]
        return self._pdc_serial() + "\n" + "\n".join(extra)

    def _llcc_trace(self):
        # Fixed v6.12.114 sm8250_data/programming fixture. Leaf intervals are
        # independently listed, so a per-word-name bug cannot self-validate.
        attr_leaves = ((0x21008, 0x10), (0x21030, 8), (0x21050, 0x20),
                       (0x21078, 0x18), (0x210b0, 0x18), (0x210e0, 8), (0x210f0, 0x10))
        def event(op, address, value):
            if address == 0x0923000c:
                name = "qcom-sm8250-llcc.bank0.3000c"
            else:
                offset = address - 0x09600000
                if offset < 0x20000:
                    leaf = offset & ~0xfff
                elif offset in (0x21f00, 0x21f04):
                    leaf = 0x21f00
                elif offset == 0x30000:
                    leaf = offset
                else:
                    leaf = next(start for start, size in attr_leaves if start <= offset < start + size)
                name = f"qcom-sm8250-llcc.broadcast.{leaf:05x}"
            return (f"memory_region_ops_{op} cpu 0 mr 0x1234 addr 0x{address:x} "
                    f"value 0x{value:x} size 4 name '{name}'")
        rows = [event("read", 0x0923000c, 0x40000000), event("read", 0x09630000, 0)]
        # SID17 precedes22 in the mainline source; zero CAD writes are omitted.
        table = ((1, 0x30000018), (2, 0x08000038), (6, 0x10000010), (10, 0x10000010),
                 (11, 0x10000018), (12, 0x10000010), (13, 0x10000018), (15, 0x10000010),
                 (16, 0x30000018), (17, 0x08000010), (22, 0x10000018), (23, 0x30000018),
                 (24, 0x10000010), (28, 0x04000038), (30, 0x02000031), (31, 0x04000018))
        retained = {1, 2, 11, 12, 15, 16, 17, 22, 23, 24, 28, 30}
        pcb = 0
        for sid, attr1 in table:
            rows += [event("write", 0x09621004 + sid * 8, attr1),
                     event("write", 0x09621000 + sid * 8, 3 if sid == 30 else 0x0fff0000),
                     event("read", 0x09621f00, 0), event("read", 0x09621f04, pcb)]
            if sid in retained:
                pcb |= 1 << sid
                rows.append(event("write", 0x09621f04, pcb))
            if sid in (1, 13, 31):
                rows += [event("write", 0x09600000 + sid * 0x1000, 3),
                         event("write", 0x09600000 + sid * 0x1000, 2),
                         event("read", 0x09600004 + sid * 0x1000, 2),
                         event("read", 0x09600004 + sid * 0x1000, 1)]
        return "\n".join(rows + ["qemu_system_shutdown_request reason=6"]) + "\n"

    def _combined_llcc_trace(self):
        return "\n".join(self._pdc_trace().splitlines()[:-1]) + "\n" + self._llcc_trace()

    def test_llcc_preserves_old_counts_and_adds_independent_metadata_and_status(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            path.write_text(self._combined_llcc_trace())
            result = consumer.validate_profile_run(self._llcc_serial(), consumer.LLCC_PROFILE, path)
            self.assertEqual((result["checks"], result["observations"], result["metadata_request_checks"]),
                             (184, 159, 25))
            self.assertEqual((result["pdc_checks"], result["llcc_checks"]), (5, 5))
            self.assertEqual(result["llcc_metadata_observations"], 4)
            self.assertEqual([a["sid"] for a in result["llcc_mmio"]["activations"]], [1, 13, 31])
            self.assertTrue(all(a["final_observed_status"] == 1 for a in result["llcc_mmio"]["activations"]))
            self.assertEqual(result["llcc_mmio"]["final_programmed_pcb"], 0x51c39806)
            self.assertFalse(result["llcc_mmio"]["hardware_version_known"])
            self.assertFalse(result["llcc_mmio"]["shutdown_state_readback_performed"])
            self.assertFalse(result["llcc_edac_driver_bound"])

    def test_llcc_command_removes_only_its_blacklist_entry(self):
        old = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.PDC_PROFILE,
                               pdc_trace=Path("output/trace"))
        new = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.LLCC_PROFILE,
                               pdc_trace=Path("output/trace"))
        expected = list(old)
        at = expected.index("-append") + 1
        expected[at] = expected[at].replace("initcall_blacklist=qcom_llcc_driver_init,", "initcall_blacklist=")
        expected += ["-global", "qcom-sm8250-llcc.enabled-reference=on"]
        self.assertEqual(new, expected)
        for profile in (consumer.PROFILE, consumer.COMPONENT_PROFILE, consumer.PDC_PROFILE):
            cmd = consumer.command(Path("qemu"), Path("inputs"), profile=profile,
                                   pdc_trace=Path("trace") if profile == consumer.PDC_PROFILE else None)
            self.assertIn("qcom_llcc_driver_init", cmd[cmd.index("-append") + 1])
            self.assertNotIn("qcom-sm8250-llcc.enabled-reference=on", cmd)

    def test_llcc_zero_status_and_later_mutation_cannot_pass(self):
        valid = self._llcc_trace()
        active = "addr 0x9601004 value 0x1"
        rows = valid.splitlines()
        variants = [valid.replace(active, "addr 0x9601004 value 0x0"),
                    valid.replace(active, "addr 0x9601004 value 0x2"),
                    valid.replace("addr 0x9601000 value 0x3", "addr 0x9601000 value 0x5"),
                    "\n".join(rows[:-1] + [rows[2], rows[-1]]) + "\n",
                    "\n".join(rows[:-1] + [rows[-3].replace("_read ", "_write ").replace("0x961f004", "0x961f000"), rows[-1]]) + "\n"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            for raw in variants:
                path.write_text(raw)
                with self.subTest(raw=raw[-250:]), self.assertRaises(ValueError):
                    consumer.validate_llcc_trace(path)

    def test_llcc_source_order_globals_and_full_tail_are_required(self):
        valid = self._llcc_trace()
        rows = valid.splitlines()
        first = next(i for i, line in enumerate(rows) if "addr 0x962108c " in line)
        last = next(i for i, line in enumerate(rows[first:], first) if "addr 0x96210b4 " in line)
        vendor_order = rows[:first] + rows[last:-1] + rows[first:last] + rows[-1:]
        variants = ["\n".join(vendor_order) + "\n", valid.replace("0x30000018", "0x30010018", 1),
                    valid.replace("addr 0x9621f00 value 0x0", "addr 0x9621f00 value 0x2", 1),
                    valid.replace("addr 0x9621f04 value 0x2", "addr 0x9621f04 value 0x0", 1),
                    "\n".join(rows[:-1]) + "\n", valid.replace("reason=6", "reason=4"),
                    valid + rows[-1] + "\n", rows[-1] + "\n" + "\n".join(rows[:-1]) + "\n",
                    valid.rstrip("\n"), valid + "qcom-sm8250-llcc: rejected read\n"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            for raw in variants:
                path.write_text(raw)
                with self.subTest(raw=raw[-120:]), self.assertRaises(ValueError):
                    consumer.validate_llcc_trace(path)
            path.write_text(valid)
            with self.assertRaises(ValueError):
                consumer.validate_llcc_trace(path, file_limit=len(valid))

    def test_llcc_trace_domains_and_contiguous_leaf_names_are_checked(self):
        self.assertEqual(consumer.llcc_trace_leaf(0x0962100c), "qcom-sm8250-llcc.broadcast.21008")
        self.assertEqual(consumer.llcc_trace_leaf(0x09621014), "qcom-sm8250-llcc.broadcast.21008")
        self.assertEqual(consumer.llcc_trace_leaf(0x09601004), "qcom-sm8250-llcc.broadcast.01000")
        self.assertEqual(consumer.llcc_trace_leaf(0x09621f04), "qcom-sm8250-llcc.broadcast.21f00")
        valid = self._llcc_trace()
        variants = [valid.replace("broadcast.21008", "broadcast.2100c", 1),
                    valid.replace("addr 0x9630000", "addr 0x9230000"),
                    valid.replace("bank0.3000c", "broadcast.3000c"),
                    valid.replace("name 'qcom-sm8250-llcc.bank0.3000c'", "name 'unassigned'"),
                    valid.replace("cpu 0", "cpu -1", 1), valid.replace("size 4", "size 8", 1)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            for raw in variants:
                path.write_text(raw)
                with self.subTest(raw=raw[:150]), self.assertRaises(ValueError):
                    consumer.validate_llcc_trace(path)

    def test_llcc_metadata_is_independent_and_strict(self):
        valid = self._llcc_serial()
        for changed in (valid.replace("llcc-of-node actual=1", "llcc-of-node actual=0"),
                        valid.replace(consumer.LLCC_MARKER + "step=edac-child-parent", "wrong-prefix step=edac-child-parent"),
                        valid + "\n" + consumer.LLCC_MARKER + "step=complete actual=0 expected=0",
                        valid + "\n" + consumer.LLCC_MARKER + "FAIL"):
            with self.assertRaises(ValueError):
                consumer.validate_llcc_log(changed)

    def test_llcc_missing_trace_after_pdc_validation_cannot_leave_success(self):
        with tempfile.TemporaryDirectory() as directory:
            args = self._run_fixture(Path(directory), self._llcc_serial())
            build = json.loads((args.artifacts / "build.json").read_text())
            build["profile"] = consumer.LLCC_PROFILE
            (args.artifacts / "build.json").write_text(json.dumps(build))
            for name in ("intc/qcom-pdc.c", "misc/qcom-sm8250-llcc.c", "misc/qcom-sm8250-llcc-data.inc"):
                source = args.qemu_source / "hw" / name
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text("/* source identity fixture; never executed */\n")
            with mock.patch.object(consumer, "validate_pdc_trace", return_value={}), self.assertRaises(OSError):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertFalse(record["guest_checks_completed"])
            self.assertNotIn("llcc_mmio", record)

    def test_llcc_dtb_requires_the_unchanged_five_resources(self):
        pack = lambda *x: struct.pack(">" + "I" * len(x), *x)
        bases = (0x09200000, 0x09280000, 0x09300000, 0x09380000, 0x09600000)
        nodes = {"/": {}, "/soc@0": {}, consumer.LLCC_NODE: {
            "compatible": b"qcom,sm8250-llcc\0",
            "reg": b"".join(pack(0, base, 0, 0x50000) for base in bases),
            "reg-names": b"llcc0_base\0llcc1_base\0llcc2_base\0llcc3_base\0llcc_broadcast_base\0"}}
        strings = lambda raw: raw.rstrip(b"\0").decode().split("\0")
        self.assertEqual(consumer.check_llcc_dtb(nodes, strings)["bank_bases"], list(bases[:4]))
        variants = []
        bad = copy.deepcopy(nodes); bad[consumer.LLCC_NODE]["interrupts"] = pack(0, 1, 4); variants.append(bad)
        bad = copy.deepcopy(nodes); bad[consumer.LLCC_NODE]["reg"] = b"".join(pack(0, base, 0, 0x50000) for base in reversed(bases)); variants.append(bad)
        bad = copy.deepcopy(nodes); bad["/soc@0"]["status"] = b"disabled\0"; variants.append(bad)
        bad = copy.deepcopy(nodes); bad[consumer.LLCC_NODE + "/child"] = {}; variants.append(bad)
        for bad in variants:
            with self.assertRaises(ValueError):
                consumer.check_llcc_dtb(bad, strings)

    def _pdc_nodes(self):
        pack = lambda *x: struct.pack(">" + "I" * len(x), *x)
        before = {"/": {}, "/soc@0": {}, "/reserved-memory": {},
                  "/soc@0/intc": {"compatible": b"arm,gic-v3\0", "phandle": pack(2), "#interrupt-cells": pack(3)},
                  "/soc@0/clock": {"phandle": pack(11)},
                  consumer.PDC_OLD_NODE: {"compatible": b"qcom,sm8250-pdc\0qcom,pdc\0",
                    "reg": pack(0, 0x808c0000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60),
                    "qcom,pdc-ranges": pack(0, 480, 94, 94, 609, 31, 125, 63, 1, 126, 716, 12),
                    "#interrupt-cells": pack(2), "interrupt-parent": pack(2), "interrupt-controller": b"", "phandle": pack(1)},
                  consumer.PDC_SHIM_NODE: {"reg": pack(0, 0x808c0000, 0, 0x30000), "no-map": b""},
                  "/soc@0/spmi": {"compatible": b"qcom,spmi-pmic-arb\0", "interrupts-extended": pack(1, 1, 4)},
                  "/soc@0/tlmm": {"compatible": b"qcom,sm8250-pinctrl\0", "wakeup-parent": pack(1), "post-init-providers": pack(1)},
                  "/soc@0/usb": {"interrupts-extended": pack(2, 0, 3, 4, 1, 17, 4)}}
        after = copy.deepcopy(before)
        after[consumer.PDC_NODE] = after.pop(consumer.PDC_OLD_NODE)
        del after[consumer.PDC_SHIM_NODE]
        after[consumer.PDC_NODE]["reg"] = pack(0, 0x0b220000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60)
        after[consumer.PDC_NODE]["phandle"] = pack(3)
        after["/soc@0/spmi"]["interrupts-extended"] = pack(3, 1, 4)
        after["/soc@0/tlmm"].update({"wakeup-parent": pack(3), "post-init-providers": pack(3)})
        after["/soc@0/usb"]["interrupts-extended"] = pack(2, 0, 3, 4, 3, 17, 4)
        strings = lambda raw: raw.rstrip(b"\0").decode().split("\0") if raw else []
        return before, after, strings

    def test_pdc_dt_typed_references_preserve_non_provider_irq_cells(self):
        before, after, strings = self._pdc_nodes()
        normalized, contract = consumer.pdc_comparison_nodes(after, before, strings)
        self.assertEqual(normalized, before)
        self.assertEqual(contract["spmi_parent_intid"], 513)
        self.assertFalse(contract["physical_version_observed"])

    def test_pdc_dt_rejects_aliases_wrong_mapping_and_extra_nodes(self):
        before, after, strings = self._pdc_nodes()
        variants = []
        bad = copy.deepcopy(after); bad[consumer.PDC_NODE]["phandle"] = struct.pack(">I", 11); variants.append(bad)
        bad = copy.deepcopy(after); bad[consumer.PDC_NODE]["phandle"] = b"\0\1"; variants.append(bad)
        bad = copy.deepcopy(after); bad[consumer.PDC_NODE]["reg"] = before[consumer.PDC_OLD_NODE]["reg"]; variants.append(bad)
        bad = copy.deepcopy(after); bad["/soc@0/spmi"]["interrupts-extended"] = struct.pack(">III", 3, 2, 4); variants.append(bad)
        bad = copy.deepcopy(after); bad["/new-unrelated-node"] = {}; variants.append(bad)
        for value in variants:
            with self.subTest(nodes=value), self.assertRaises(ValueError):
                consumer.pdc_comparison_nodes(value, before, strings)


if __name__ == "__main__":
    unittest.main()
