#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Negative acceptance tests; generated marker strings are not guest evidence."""
import contextlib
import errno
import fcntl
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer


# Independent execution-seal contract.  These are the four seals the README
# promises on every execution object (QEMU, Image, initramfs.cpio.gz,
# consumer.dtb and the baseline DTB): F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK|
# F_SEAL_SEAL forbids in-place rewrite, growth and shrinking by the execution
# UID even after an O_RDWR reopen of the descriptor.
#
# The expectation is defined here, in the test, with the Linux UAPI bit numbers
# spelled out literally.  It is deliberately NOT derived from
# consumer.EXECUTION_SEALS: deriving it would make the expectation track the
# implementation, so a regression dropping F_SEAL_GROW would quietly narrow what
# the suite demands and the no-growth promise would be lost while every test
# still passed.
EXPECTED_SEALS = (
    ("F_SEAL_WRITE", 0x8),
    ("F_SEAL_GROW", 0x4),
    ("F_SEAL_SHRINK", 0x2),
    ("F_SEAL_SEAL", 0x1),
)
EXPECTED_SEAL_LABELS = tuple(label for label, _ in EXPECTED_SEALS)
EXPECTED_SEAL_MASK = sum(value for _, value in EXPECTED_SEALS)


def expected_seal_labels(seals):
    """Labels of an observed seal set, read strictly against the test contract."""
    return tuple(label for label, value in EXPECTED_SEALS if seals & value)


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
        """Read a guard-only regular path while its entry is replaced and restored."""
        target = Path(target)
        self.assertFalse(str(target).startswith("/proc/self/fd/"))
        saved = target.with_name(target.name + ".boundary-backup")
        os.replace(target, saved)
        try:
            target.write_bytes(b"replacement at subprocess boundary")
            return target.read_bytes()
        finally:
            target.unlink(missing_ok=True)
            os.replace(saved, target)

    def _assert_same_inode_write_rejected(self, descriptor, content=None):
        descriptor = str(descriptor)
        self.assertTrue(descriptor.startswith("/proc/self/fd/"))
        fd = int(descriptor.rsplit("/", 1)[1])
        seals = fcntl.fcntl(fd, fcntl.F_GET_SEALS)
        self.assertEqual(seals & EXPECTED_SEAL_MASK, EXPECTED_SEAL_MASK,
                         "execution descriptor lacks the README seal contract")
        self.assertEqual(expected_seal_labels(seals), EXPECTED_SEAL_LABELS)
        if content is not None:
            self.assertEqual(os.pread(fd, os.fstat(fd).st_size, 0), content)
        reopened = os.open(descriptor, os.O_RDWR)
        try:
            with self.assertRaises(OSError) as caught:
                os.pwrite(reopened, b"x", 0)
            self.assertEqual(caught.exception.errno, errno.EPERM)
        finally:
            os.close(reopened)

    def _assert_immutable_execution_bytes(self, fd, content):
        """Assert the seal contract plus WRITE, GROW and SHRINK all being refused.

        A no-growth regression that keeps write-seal testing intact passes
        today's assertions, so the growth and shrink cases are exercised on the
        same descriptor as the exact, already-sealed execution bytes.
        """
        fd = int(fd)
        before = os.pread(fd, os.fstat(fd).st_size, 0)
        self.assertEqual(before, content, "execution bytes differ from the verified source bytes")
        self.assertGreater(len(before), 0)
        seals = fcntl.fcntl(fd, fcntl.F_GET_SEALS)
        self.assertEqual(seals & EXPECTED_SEAL_MASK, EXPECTED_SEAL_MASK)
        self.assertEqual(expected_seal_labels(seals), EXPECTED_SEAL_LABELS)
        # In-place rewrite through an O_RDWR reopen of the same inode.
        self._assert_same_inode_write_rejected(f"/proc/self/fd/{fd}", before)
        # Shrink to zero (F_SEAL_SHRINK), kept next to the growth case so a
        # regression is attributable to a single byte about to be refused.
        with self.assertRaises(OSError) as shrunk:
            os.ftruncate(fd, 0)
        self.assertEqual(shrunk.exception.errno, errno.EPERM)
        # Growth beyond the current length: the F_SEAL_GROW promise.  It fails on
        # its own, so losing the seal cannot be hidden by the write path still
        # being closed.  Both targets must be strictly larger than the object:
        # ftruncate to the current length is not a growth, so a fixed 4096 target
        # would silently succeed (and leave the bytes unchanged) for a legal 4 KiB
        # DTB and turn a valid object into a spurious failure.
        for grown in (len(before) + 1, max(len(before) + 1, 4097)):
            self.assertGreater(grown, len(before))
            with self.subTest(grown=grown):
                with self.assertRaises(OSError) as caught:
                    os.ftruncate(fd, grown)
                self.assertEqual(caught.exception.errno, errno.EPERM)
        if len(before) > 1:
            with self.assertRaises(OSError) as shrunk:
                os.ftruncate(fd, 1)
            self.assertEqual(shrunk.exception.errno, errno.EPERM)
        self.assertEqual(os.pread(fd, os.fstat(fd).st_size, 0), before)
        self.assertEqual(consumer.fd_bytes(fd), before)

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
            launch_record = json.loads((run_out / "launch.json").read_text())
            if replace_launch_paths:
                for flag in ("-kernel", "-dtb", "-initrd"):
                    guard_at = launch_record["guard_validated_argv"].index(flag) + 1
                    self._read_across_path_replacement(launch_record["guard_validated_argv"][guard_at])
                    observations[flag] = Path(argv[argv.index(flag) + 1]).read_bytes()
            if replace_qemu_path:
                self._read_across_path_replacement(launch_record["guard_validated_argv"][0])
                observations["qemu"] = Path(argv[0]).read_bytes()
            inherited = kwargs.get("pass_fds")
            observations["pass_fds"] = inherited
            bound_descriptors = [argv[0], *(argv[argv.index(flag) + 1]
                                           for flag in ("-kernel", "-dtb", "-initrd"))]
            self.assertEqual({int(Path(value).name) for value in bound_descriptors},
                             {launch_record["qemu_fd"],
                              *(launch_record["launch_fds"][name]
                                for name in ("Image", "consumer.dtb", "initramfs.cpio.gz"))})
            self.assertTrue({int(Path(value).name) for value in bound_descriptors}.issubset(inherited))
            for descriptor in bound_descriptors:
                self._assert_same_inode_write_rejected(descriptor)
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

    def test_launch_descriptors_survive_guard_path_replacement_at_subprocess_boundary(self):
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

    def test_launch_memfds_reject_same_inode_modification_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, out = root / "artifacts", root / "run"
            artifacts.mkdir()
            out.mkdir()
            expected = {}
            for name in ("Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb"):
                payload = (b"dtb-" * 1024) if name == "consumer.dtb" else name.encode()
                (artifacts / name).write_bytes(payload)
                expected[name] = consumer.identity(artifacts / name)
            snapshots = consumer.snapshot_artifacts(artifacts, out, expected)
            try:
                for name, item in snapshots.items():
                    with self.subTest(name=name):
                        before = consumer.fd_bytes(item["fd"])
                        self.assertEqual(tuple(item["seals"]), EXPECTED_SEAL_LABELS)
                        self._assert_immutable_execution_bytes(item["fd"],
                                                              (artifacts / name).read_bytes())
                        self.assertEqual(before, (artifacts / name).read_bytes())
                        self._assert_same_inode_write_rejected(item["descriptor"], before)
            finally:
                for item in snapshots.values():
                    os.close(item["fd"])

    def test_sealed_growth_targets_stay_strictly_above_a_4k_object(self):
        # A legal 4 KiB artifact must not be misjudged: a growth target equal to
        # the current length is not a growth, so ftruncate to it succeeds and
        # leaves the bytes unchanged.  Both growth targets must be strictly
        # larger than the object.
        for size in (1, 4095, 4096, 4097, 8192):
            with self.subTest(size=size):
                content = bytes((index * 7 + 3) & 0xff for index in range(size))
                fd, seals = consumer.sealed_memfd(f"boundary-{size}", content)
                try:
                    self.assertEqual(tuple(seals), EXPECTED_SEAL_LABELS)
                    self.assertEqual(fcntl.fcntl(fd, fcntl.F_GET_SEALS), EXPECTED_SEAL_MASK)
                    self._assert_immutable_execution_bytes(fd, content)
                finally:
                    os.close(fd)

    def test_qemu_and_launch_arguments_bind_to_sealed_memfds(self):
        with tempfile.TemporaryDirectory() as directory:
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            args = self._run_fixture(Path(directory), serial)
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "launch.json").read_text())
            inherited = set(args.boundary_observations["pass_fds"])
            self.assertEqual(inherited, {record["qemu_fd"], *record["launch_fds"].values()})
            self.assertEqual(set(record["pass_fds"]), inherited)
            self.assertEqual(tuple(record["qemu_seals"]), EXPECTED_SEAL_LABELS)
            for seals in record["launch_seals"].values():
                self.assertEqual(tuple(seals), EXPECTED_SEAL_LABELS)
            bound = [(record["argv"][0], record["qemu_fd"])]
            bound += [(record["argv"][record["argv"].index(flag) + 1], record["launch_fds"][name])
                      for flag, name in (("-kernel", "Image"), ("-dtb", "consumer.dtb"),
                                         ("-initrd", "initramfs.cpio.gz"))]
            for descriptor, fd in bound:
                self.assertEqual(descriptor, f"/proc/self/fd/{fd}")
                self.assertIn(fd, inherited)
            self.assertFalse(str(record["guard_validated_argv"][0]).startswith("/proc/self/fd/"))
            self.assertIn("guard path/argument validation", record["guard_path_role"])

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
                replacement = snapshots["Image"]["path"].with_name("Image.replacement")
                replacement.write_bytes(b"Image")
                os.replace(replacement, snapshots["Image"]["path"])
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
                    self.assertEqual(argv[:3], ["git", "-C", str(source)])
                    if argv[3:5] == ["cat-file", "blob"]:
                        self.assertEqual(argv[5], f"{contract['source_commit']}:hw/arm/lenovo-tb371fc.c")
                        return SimpleNamespace(stdout=b"new-board")
                    self.assertEqual(argv[3], "rev-parse")
                    if argv[4].endswith("^{tree}"):
                        self.assertEqual(argv[4], f"{contract['source_commit']}^{{tree}}")
                        return SimpleNamespace(stdout=contract["source_tree"] + "\n")
                    self.assertEqual(argv[4], "HEAD")
                    return SimpleNamespace(stdout=contract["source_commit"] + "\n")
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

    def _init_qemu_git_repo(self, source, guard_bytes=b"from pathlib import Path\ndef validate_command(argv):\n    pass\n"):
        import subprocess
        guard = source / "tb371fc/scripts/model_only.py"
        board = source / "hw/arm/lenovo-tb371fc.c"
        guard.parent.mkdir(parents=True, exist_ok=True)
        board.parent.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")
        subprocess.run(["git", "init", "-q"], cwd=source, check=True, env=env)
        guard.write_bytes(guard_bytes)
        board.write_bytes(b"board-commit-a")
        subprocess.run(["git", "add", "."], cwd=source, check=True, env=env)
        subprocess.run(["git", "commit", "-q", "-m", "commit-a"], cwd=source, check=True, env=env)
        commit_a = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
        tree_a = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=source, text=True).strip()
        board.write_bytes(b"board-commit-b")
        subprocess.run(["git", "commit", "-q", "-am", "commit-b"], cwd=source, check=True, env=env)
        commit_b = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
        tree_b = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=source, text=True).strip()
        subprocess.run(["git", "checkout", "-q", commit_a], cwd=source, check=True, env=env)
        return (guard, board), (commit_a, tree_a), (commit_b, tree_b)

    def test_verify_qemu_identity_rejects_head_switch_between_git_queries(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            qemu, source = root / "qemu", root / "source"
            qemu.write_bytes(b"new-qemu")
            (guard, _), (commit_a, _), (commit_b, tree_b) = self._init_qemu_git_repo(source)
            with mock.patch.object(consumer, "MODEL_ONLY_SHA", consumer.sha(guard.read_bytes())):
                # Chimera contract: commit A paired with tree B
                chimera = {"schema": consumer.QEMU_CONTRACT_SCHEMA, "repository": "cyjin-yl/qemu-tb371fc",
                           "source_commit": commit_a, "source_tree": tree_b,
                           "qemu_sha256": consumer.sha(b"new-qemu"), "qemu_bytes": 8,
                           "board_sha256": consumer.sha(b"board-commit-a"),
                           "model_only_sha256": consumer.MODEL_ONLY_SHA}
                raw = json.dumps(chimera).encode()
                cpath = root / "chimera.json"
                cpath.write_bytes(raw)
                selected = consumer.read_qemu_contract(cpath, consumer.sha(raw))
                real_run = subprocess.run
                calls = 0
                def switching_run(argv, **kwargs):
                    nonlocal calls
                    res = real_run(argv, **kwargs)
                    if argv[:4] == ["git", "-C", str(source), "rev-parse"] and argv[4] == "HEAD":
                        calls += 1
                        if calls == 1:
                            real_run(["git", "-C", str(source), "checkout", "-q", commit_b], check=True)
                    return res
                with mock.patch.object(consumer.subprocess, "run", side_effect=switching_run), \
                     self.assertRaisesRegex(ValueError, "source tree differs|checkout changed"):
                    consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=selected)

    def test_run_guest_forwards_explicit_artifact_contract_end_to_end(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, source, run_out = root / "artifacts", root / "source", root / "run"
            artifacts.mkdir()
            qemu = root / "qemu-system-aarch64"
            qemu.write_bytes(b"selected-qemu-elf")
            (guard, board), (commit_a, tree_a), _ = self._init_qemu_git_repo(source)
            names = ("Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
            for name in names:
                (artifacts / name).write_bytes(name.encode())
            (artifacts / "build.json").write_text(json.dumps({
                "build_completed": True, "profile": consumer.PROFILE,
                "artifacts": {name: consumer.identity(artifacts / name) for name in names},
            }))
            serial = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines)
            real_run = subprocess.run
            def selective_run(argv, **kwargs):
                if argv and argv[0] == "git":
                    return real_run(argv, **kwargs)
                kwargs["stdout"].write(serial)
                return SimpleNamespace(returncode=0)
            with mock.patch.object(consumer, "MODEL_ONLY_SHA", consumer.sha(guard.read_bytes())), \
                 mock.patch.object(consumer, "IMAGE_SHA", consumer.sha(b"Image")), \
                 mock.patch.object(consumer, "check_dtb", return_value={}), \
                 mock.patch.object(consumer.subprocess, "run", side_effect=selective_run):
                contract = {"schema": consumer.QEMU_CONTRACT_SCHEMA, "repository": "cyjin-yl/qemu-tb371fc",
                            "source_commit": commit_a, "source_tree": tree_a,
                            "qemu_sha256": consumer.sha(b"selected-qemu-elf"),
                            "qemu_bytes": len(b"selected-qemu-elf"),
                            "board_sha256": consumer.sha(board.read_bytes()),
                            "model_only_sha256": consumer.MODEL_ONLY_SHA}
                cpath = root / "contract.json"
                craw = json.dumps(contract).encode()
                cpath.write_bytes(craw)
                args = SimpleNamespace(output=run_out, artifacts=artifacts, qemu=qemu,
                                       qemu_source=source, qemu_contract=cpath,
                                       qemu_contract_sha256=consumer.sha(craw),
                                       timeout=5, diagnostics=False)
                consumer.run_guest(args)
                receipt = json.loads((run_out / "run.json").read_text())
                self.assertTrue(receipt["guest_checks_completed"])
                self.assertEqual(receipt["qemu_source_commit"], commit_a)
                self.assertEqual(receipt["qemu_source_tree"], tree_a)
                self.assertEqual(receipt["qemu_artifact_contract"]["sha256"], consumer.sha(craw))


if __name__ == "__main__":
    unittest.main()
