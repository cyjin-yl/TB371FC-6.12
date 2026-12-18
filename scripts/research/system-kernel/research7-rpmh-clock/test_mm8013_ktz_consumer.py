#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Negative acceptance tests; generated marker strings are not guest evidence."""
import contextlib
import copy
import errno
import fcntl
import hashlib
import io
import json
import os
import re
import subprocess
import struct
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

    def test_generic_bad_marker_preserves_finite_first_line_and_tail_identities(self):
        # Synthetic text only. Neither its contents nor a guessed cause are evidence.
        bad_tail = "private-fixture=/private/marker-\u6e29"
        for prefix in ("", "[   12.397817] "):
            with self.subTest(prefix=prefix):
                bad_line = prefix + consumer.MARKER + bad_tail
                later_line = consumer.MARKER + "another-private-fixture"
                text = ("boot\u2028banner\r" + self.lines[0] + "\r\n" +
                        self.lines[1] + "\n" + bad_line + "\r\n" + later_line + "\n")
                with self.assertRaises(ValueError) as caught:
                    consumer.validate_log(text)
                message = str(caught.exception)
                self.assertTrue(message.isascii())
                self.assertLessEqual(len(message), 240)
                match = re.fullmatch(
                    r"malformed or failing guest marker; physical_line=(\d+) record_index=(\d+) "
                    r"line=(\d+):([0-9a-f]{64}) tail=(\d+):([0-9a-f]{64})", message)
                self.assertIsNotNone(match, message)
                self.assertEqual(match.groups(), (
                    "3", "2", str(len(bad_line.encode("utf-8"))),
                    hashlib.sha256(bad_line.encode("utf-8")).hexdigest(),
                    str(len(bad_tail.encode("utf-8"))),
                    hashlib.sha256(bad_tail.encode("utf-8")).hexdigest()))
                for private in (bad_tail, later_line, "/private/", "\u6e29"):
                    self.assertNotIn(private, message)

    def test_multi_record_channel_executes_actual_writer_and_admission(self):
        # Compile portable source excerpts with syscall stubs. This does not run
        # AArch64, a device, printk or a guest; normal source CI still builds PID1.
        source = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_text()
        writer = re.search(r"^#if [^\n]+\n/\*\n \* /dev/kmsg.*?^#endif\n",
                           source, re.M | re.S)
        self.assertIsNotNone(writer)
        def function(name):
            found = re.search(r"^static [^\n]*\b" + name + r"\([^)]*\)\n\{.*?^\}",
                              source, re.M | re.S)
            self.assertIsNotNone(found, name)
            return found.group(0)
        start = source.split("__attribute__((noreturn)) void _start(void)\n{\n", 1)[1]
        admission = start.split('\tcheck("pid1",', 1)[0]
        portable = r"""
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8;
typedef unsigned long usize;
#define O_WRONLY 1
static long console_fd = -1;
static char line_buffer[256], adc5_line[1024];
static usize line_length, adc5_line_used;
static jmp_buf stopped;
static unsigned calls, opens, reads, mounts;
static int write_mode;
static long record_open = 43;
static const char *mode_text = "on\n";
static char captured[1024];
static usize captured_size;
static __attribute__((noreturn)) void poweroff(void) { longjmp(stopped, 1); }
static long fake_write(long nr, long fd, const char *record, usize size)
{
    if (nr != 64 || fd != console_fd || size > sizeof(captured)) abort();
    calls++;
    memcpy(captured, record, size); captured_size = size;
    if (write_mode == 1 || (write_mode == 4 && calls == 1)) return -4;
    if (write_mode == 2) return (long)size - 1;
    if (write_mode == 3) return -5;
    return (long)size;
}
static long fake_mount(void) { mounts++; return 0; }
static long open_path(const char *path, long flags)
{
    if (flags != O_WRONLY) abort();
    if (!strcmp(path, "/dev/ttyMSM0")) { opens |= 1; return 41; }
    if (!strcmp(path, "/dev/console")) { opens |= 2; return 42; }
    if (!strcmp(path, "/dev/kmsg")) { opens |= 4; return record_open; }
    abort();
}
static long read_file(const char *path, char *buffer, usize size)
{
    if (strcmp(path, "/proc/sys/kernel/printk_devkmsg") || strlen(mode_text) >= size) abort();
    reads++; strcpy(buffer, mode_text); return (long)strlen(mode_text);
}
#define S3(n, a, b, c) fake_write(n, (long)(a), (const char *)(b), (usize)(c))
#define S5(n, a, b, c, d, e) fake_mount()
""" + writer.group(0) + "\n" + "\n".join(function(name) for name in (
            "equal", "output", "adc5_output_failure", "adc5_append", "adc5_end")) + r"""
static void start_records(void)
{
""" + admission + r"""
}
static void reset_fixture(void)
{
    calls = opens = reads = mounts = 0;
    line_length = adc5_line_used = captured_size = 0;
    write_mode = 0; console_fd = 41; record_open = 43; mode_text = "on\n";
}
int main(void)
{
    reset_fixture(); start_records();
    if (console_fd != 43 || opens != 5 || reads != 1 || mounts != 3) return 1;
    output("a"); if (calls) return 2;
    output("b\n");
    if (calls != 1 || captured_size != 3 || memcmp(captured, "ab\n", 3)) return 3;
    reset_fixture(); write_mode = 4;
    if (!protocol_record_write("ok\n", 3) || calls != 2) return 4;
    reset_fixture(); write_mode = 1;
    if (protocol_record_write("ok\n", 3) || calls != 128) return 5;
    reset_fixture(); write_mode = 2;
    if (protocol_record_write("ok\n", 3) || calls != 1) return 6;
    reset_fixture(); write_mode = 3;
    if (protocol_record_write("ok\n", 3) || calls != 1) return 7;
    reset_fixture();
    if (protocol_record_write("", 0) || protocol_record_write("no", 2) ||
        protocol_record_write("a\t\n", 3) || protocol_record_write("x\n", 961) || calls) return 8;
    reset_fixture(); write_mode = 2;
    if (!setjmp(stopped)) { output("ok\n"); return 9; }
    if (calls != 1) return 10;
    reset_fixture(); adc5_append("record=fixture"); adc5_end();
    if (calls != 1 || captured_size != 15 || memcmp(captured, "record=fixture\n", 15)) return 11;
    reset_fixture(); write_mode = 2; adc5_append("record=fixture");
    if (!setjmp(stopped)) { adc5_end(); return 12; }
    if (calls != 2 || captured_size != sizeof("TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n") - 1 ||
        memcmp(captured, "TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n", captured_size)) return 13;
    static const char *const bad_modes[] = { "off\n", "on", "ratelimit\n" };
    for (volatile unsigned i = 0; i < 3; i++) {
        reset_fixture(); mode_text = bad_modes[i];
        if (!setjmp(stopped)) { start_records(); return 14; }
        if (console_fd != 41 || opens != 5 || reads != 1 || calls != 1) return 15;
#if CONSUMER_TSENS_REFERENCE
        if (captured_size != sizeof("TB371FC_TSENS_REFERENCE_V1 FAIL\n") - 1 ||
            memcmp(captured, "TB371FC_TSENS_REFERENCE_V1 FAIL\n", captured_size)) return 16;
#else
        if (captured_size != sizeof("TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n") - 1 ||
            memcmp(captured, "TB371FC_ADC5_MULTI_EVENTS_V1 FAIL\n", captured_size)) return 17;
#endif
    }
    reset_fixture(); record_open = -6;
    if (!setjmp(stopped)) { start_records(); return 18; }
    if (console_fd != 41 || opens != 5 || reads || calls != 1) return 19;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record-channel.c"
            path.write_text(portable)
            for tsens in (0, 1):
                with self.subTest(tsens=tsens):
                    binary = Path(directory) / f"record-channel-{tsens}"
                    compiled = subprocess.run([
                        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-DCONSUMER_ADC5_MULTI_EVENTS=1", f"-DCONSUMER_TSENS_REFERENCE={tsens}",
                        str(path), "-o", str(binary)], capture_output=True, timeout=30)
                    self.assertEqual(compiled.returncode, 0, compiled.stderr.decode(errors="replace"))
                    result = subprocess.run([str(binary)], capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, 0, "record-channel fixture code identifies the failing contract")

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

    def _pdc_serial(self):
        extra = [f"{consumer.PDC_MARKER}step={name} actual={value} expected={value}"
                 for name, value in consumer.pdc_expected_steps()]
        return (consumer.BOOT_BANNER + "\n" + "\n".join(self.lines[:6] + extra[:-1] + self.lines[6:-1] + extra[-1:] + self.lines[-1:]))

    def _pdc_trace(self):
        def event(op, address, value):
            return (f"memory_region_ops_{op} cpu 0 mr 0x1234 addr 0x{address:x} "
                    f"value 0x{value:x} size 4 name 'qcom-pdc-registers'")
        rows = [event("read", 0x0b221000, 0x20000)]
        for pin in range(138):
            addr = 0x0b220010 + pin // 32 * 4
            rows += [event("read", addr, 0), event("write", addr, 0)]
        rows += [event("read", 0x0b220114, 0), event("write", 0x0b220114, 4),
                 event("read", 0x0b220010, 0), event("write", 0x0b220010, 2),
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
            with self.assertRaises((OSError, ValueError)):
                consumer.run_guest(args)
            result = json.loads((args.output / "run.json").read_text())
            self.assertFalse(result["guest_checks_completed"])
            self.assertFalse(result["pdc_trace_artifact"].get("qualified", True))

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
            with mock.patch.object(consumer, "validate_pdc_trace", return_value={}), self.assertRaises((OSError, ValueError)):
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

    def _adc5_serial(self):
        # Authored parser fixture only: no guest, sysfs or IRQ was executed.
        marker = consumer.ADC5_MARKER
        rows = []
        def line(text):
            rows.append(marker + text)
        def check(name, value):
            line(f"step={name} actual={value} expected={value}")
        device = "/sys/devices/platform/soc@0/c440000.spmi/spmi-0/0-00/0-00:adc@3100/iio:device7"
        parent = os.path.dirname(device)
        node = "/sys/firmware/devicetree/base" + consumer.ADC5_NODE
        metadata = {"iio-device": "iio:device7", "iio-name": "0-00:adc@3100",
                    "iio-link": os.path.relpath(device, "/sys/bus/iio/devices"),
                    "iio-of-node": os.path.relpath(node, device),
                    "parent-driver": os.path.relpath("/sys/bus/platform/drivers/qcom-spmi-adc5", parent),
                    "parent-of-node": os.path.relpath(node, parent),
                    "ref0-attribute": "in_voltage_ref_gnd_input", "ref1-attribute": "in_voltage_vref_1p25_input",
                    "ref0-label": "ref_gnd", "ref1-label": "vref_1p25"}
        for key, value in metadata.items():
            line(f"record=metadata key={key} value={value}")
        check("iio-identity", 1)
        check("reference-attributes", 1)
        clock = 1000000000
        counts = [0, 0, 0, 7, 0, 0, 0, 0]
        def snapshot(phase, sample):
            nonlocal clock
            start = clock
            clock += 1000
            line(f"record=irq phase={phase} sample={sample} start_ns={start} end_ns={clock} "
                 f"virq=173 hwirq=51380242 sid=0 periph=49 irq=0 apid=18 cpus=8 total={sum(counts)}")
            for cpu, count in enumerate(counts):
                line(f"record=irq-cpu phase={phase} sample={sample} cpu={cpu} count={count}")
        snapshot("baseline", 0)
        check("irq-identity", 1)
        for sample in range(1, 11):
            clock += 10000000
            snapshot("baseline-quiet", sample)
        check("baseline-quiet", 1)
        for sequence, value in enumerate((0, 1250021)):
            clock += 1000
            line(f"record=conversion-begin seq={sequence} channel={sequence} mono_ns={clock}")
            clock += 200000
            raw = f"{value}\n".encode()
            line(f"record=value seq={sequence} channel={sequence} mono_ns={clock} bytes={len(raw)} text_hex={raw.hex()}")
            check(f"ref{sequence}-value", value)
            counts[3] += 1
            clock += 1000
            snapshot(f"ref{sequence}-after", 0)
            check(f"ref{sequence}-irq-delta", 1)
        for sample in range(1, 11):
            clock += 10000000
            snapshot("final-quiet", sample)
        check("final-quiet", 1)
        check("complete", 0)
        return self._llcc_serial() + "\n" + "\n".join(rows) + "\n"

    def _adc5_trace(self, *, split=True, poll=False, data_before_finish=True):
        # Mainline-shaped, synthetic trace used only to challenge validators.
        rows = []
        def event(op, address, value, label, cpu=1):
            rows.append(f"memory_region_ops_{op} cpu {cpu} mr 0x1234 addr 0x{address:x} "
                        f"value 0x{value:x} size 4 name 'qcom-spmi-pmic-arb/{label}'")
        def tx(write, offset, data, cpu=1):
            base, label = (0x0c720000, "chnls") if write else (0x0e600900, "obsrvr")
            packed = bytes(data) + bytes((-len(data)) % 4)
            if write:
                for index in range(0, len(packed), 4):
                    event("write", base + 0x10 + index, int.from_bytes(packed[index:index + 4], "little"), label, cpu)
            command = (0 if write else 1 << 27) | offset << 4 | (len(data) - 1)
            event("write", base, command, label, cpu)
            event("read", base + 8, 0, label, cpu)
            event("read", base + 8, 1, label, cpu)
            if not write:
                for index in range(0, len(packed), 4):
                    event("read", base + 0x18 + index, int.from_bytes(packed[index:index + 4], "little"), label, cpu)
        def gic(name, register, direction, value):
            rows.append(f"{name} GICv3 {register} {direction} cpu 0x300 value 0x{value:x}")
        event("read", 0x0c440948, 0x01003100, "core")
        event("read", 0x0c40a748, 0, "cnfg")
        event("write", 0x0c720100, 1, "chnls")
        gic("gicv3_icc_ctlr_write", "ICC_CTLR", "write", 2 if split else 0)
        tx(False, 0x11, [0, 0, 0])
        tx(True, 0x11, [1, 1, 0])
        tx(True, 0x16, [1])
        tx(True, 0x14, [1])
        tx(False, 0x15, [0])
        tx(True, 0x14, [1, 1])
        before = [0] * 6
        for channel, code in ((0, 0), (1, 0x4b43)):
            tx(False, 0x42, before)
            tx(True, 0x42, [0x28, 0, channel, 0, 0x80, 0x80])
            gic("gicv3_icc_iar1_read", "ICC_IAR1", "read", 513)
            if split:
                gic("gicv3_icc_eoir_write", "ICC_EOIR1", "write", 513)
            event("read", 0x0e700000, 1 << 18, "intr", 3)
            event("read", 0x0c720100, 1, "chnls", 3)
            event("read", 0x0c720104, 1, "chnls", 3)
            event("write", 0x0c720108, 1, "chnls", 3)
            tx(True, 0x14, [1], cpu=3)
            def finish():
                if split:
                    gic("gicv3_icc_dir_write", "ICC_DIR", "write", 513)
                else:
                    gic("gicv3_icc_eoir_write", "ICC_EOIR1", "write", 513)
            if not data_before_finish:
                finish()
            if poll:
                tx(False, 8, [1], cpu=5)
            tx(False, 0x50, [code & 0xff], cpu=5)
            tx(False, 0x51, [code >> 8], cpu=5)
            if data_before_finish:
                finish()
            before = [0x28, 0, channel, 0, 0x80, 0]
        return "\n".join(rows + ["qemu_system_shutdown_request reason=6"]) + "\n"

    def _adc5_accept(self, directory, trace=None, serial=None):
        path = Path(directory) / "adc5-trace"
        path.write_text(self._adc5_trace() if trace is None else trace)
        observed = consumer.validate_adc5_log(self._adc5_serial() if serial is None else serial)
        return consumer.validate_adc5_trace(path, observed)

    def test_adc5_directory_open_uses_target_aarch64_flags(self):
        # Exercise the actual portable directory-open function with an open_path
        # stub. This never opens sysfs, invokes guest code, or uses host O_* ABI.
        # Independent oracle: Linux v6.12.114 arch/arm64/include/uapi/asm/fcntl.h
        # SHA256 6d43602d5db08d4f4acda256ba09009c43b9d93b9283ad9dd75ce7c9dd2b6864.
        source = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_text()
        body = re.search(r"static long adc5_dir_open\([^)]*\)\n\{.*?^\}", source, re.M | re.S)
        self.assertIsNotNone(body)
        definitions = "\n".join(re.findall(r"^#define ADC5_ARM64_O_[A-Z_]+[^\n]*", source, re.M))
        portable = """
#include <string.h>
#define O_RDONLY 0
struct adc5_directory { long fd; unsigned long at, used; unsigned reads; };
static long captured_flags;
static const char *captured_path;
static long open_path(const char *path, long flags)
{
    captured_path = path;
    captured_flags = flags;
    return 41;
}
""" + definitions + "\n" + body.group(0) + """
int main(void)
{
    struct adc5_directory dir = { -1, 9, 11, 3 };
    if (adc5_dir_open(&dir, "/sys/bus/iio/devices") != 41) return 1;
    if (strcmp(captured_path, "/sys/bus/iio/devices")) return 2;
    /* AArch64 DIRECTORY=040000, DIRECT=0200000, CLOEXEC=02000000. */
    if (captured_flags != (040000 | 02000000)) return 3;
    if (captured_flags & 0200000) return 4;
    if (dir.fd != 41 || dir.at || dir.used || dir.reads) return 5;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            source_path, binary = Path(directory) / "directory-abi.c", Path(directory) / "directory-abi"
            source_path.write_text(portable)
            compiled = subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                       str(source_path), "-o", str(binary)], capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr.decode(errors="replace"))
            result = subprocess.run([str(binary)], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, "directory open must use AArch64 DIRECTORY, never DIRECT")

    def test_adc5_serial_keeps_dynamic_iio_irq_and_per_conversion_counts(self):
        result = consumer.validate_adc5_log(self._adc5_serial())
        self.assertEqual(result["linux_virq"], 173)
        self.assertEqual(result["metadata"]["iio-device"], "iio:device7")
        self.assertEqual(len(result["irq_snapshots"]), 23)
        self.assertEqual([item["value"] for item in result["conversions"]], [0, 1250021])
        self.assertEqual([item["irq_delta"] for item in result["conversions"]], [1, 1])
        self.assertFalse(result["physical_samples_obtained"])
        self.assertFalse(result["permanent_quiescence_proven"])

    def test_adc5_both_eoi_modes_and_cross_cpu_data_interleaving_are_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            for split in (False, True):
                for data_before in (False, True):
                    with self.subTest(split=split, data_before=data_before):
                        result = self._adc5_accept(directory, self._adc5_trace(split=split, data_before_finish=data_before))
                        self.assertEqual([c["reference_code"] for c in result["conversions"]], [0, 0x4b43])
                        self.assertTrue(result["spmi_pdc_gic_reference_delivery_observed"])
                        self.assertFalse(result["polling_fallback_accepted"])
                        for item in result["conversions"]:
                            self.assertEqual((item["gic"]["cpu"], item["gic"]["affinity"]), (3, 0x300))
                            self.assertEqual(item["gic"]["mode"], int(split))
                            self.assertLess(item["access_enable_read_line"], item["pending_line"])

    def test_adc5_full_profile_requires_all_old_consumers_and_new_trace(self):
        trace = "\n".join(self._combined_llcc_trace().splitlines()[:-1]) + "\n" + self._adc5_trace()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            path.write_text(trace)
            result = consumer.validate_profile_run(self._adc5_serial(), consumer.ADC5_PROFILE, path)
            self.assertEqual((result["checks"], result["pdc_checks"], result["llcc_checks"]), (184, 5, 5))
            self.assertEqual(result["adc5_events"]["checks"], 10)
            path.write_text(self._combined_llcc_trace())
            with self.assertRaises(ValueError):
                consumer.validate_profile_run(self._adc5_serial(), consumer.ADC5_PROFILE, path)

    def test_adc5_correct_values_and_irq_totals_do_not_accept_polling_fallback(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "STATUS1"):
            self._adc5_accept(directory, self._adc5_trace(poll=True))

    def test_adc5_identity_counter_and_quiet_corruption_is_rejected(self):
        valid = self._adc5_serial()
        variants = [valid.replace("iio:device7", "iio:device0", 1),
                    valid.replace("pmic@0/adc@3100", "pmic@2/adc@3100", 1),
                    valid.replace("qcom-spmi-adc5", "another-driver", 1),
                    valid.replace("in_voltage_ref_gnd_input", "in_voltage0_ref_gnd_input", 1),
                    valid.replace("hwirq=51380242", "hwirq=51380243", 1),
                    valid.replace("virq=173", "virq=174", 1),
                    valid.replace("phase=ref0-after sample=0 cpu=3 count=8", "phase=ref0-after sample=0 cpu=3 count=9"),
                    valid.replace("phase=final-quiet sample=10 cpu=3 count=9", "phase=final-quiet sample=10 cpu=3 count=10"),
                    valid.replace("count=7", "count=4294967296", 1),
                    valid.replace("text_hex=313235303032310a", "text_hex=313235303030300a"),
                    valid + consumer.ADC5_MARKER + "step=complete actual=0 expected=0\n",
                    valid + consumer.ADC5_MARKER + "FAIL\n"]
        for raw in variants:
            with self.subTest(change=raw[-100:]), self.assertRaises(ValueError):
                consumer.validate_adc5_log(raw)
        lines = valid.splitlines()
        removed = next(i for i, line in enumerate(lines) if "phase=baseline-quiet sample=3 cpu=5 " in line)
        with self.assertRaises(ValueError):
            consumer.validate_adc5_log("\n".join(lines[:removed] + lines[removed + 1:]))

    def test_adc5_two_total_increments_cannot_replace_two_separate_increments(self):
        raw = self._adc5_serial()
        lines = []
        for line in raw.splitlines():
            if "record=irq phase=ref0-after " in line:
                line = line.replace("total=8", "total=7")
            if "record=irq-cpu phase=ref0-after sample=0 cpu=3 " in line:
                line = line.replace("count=8", "count=7")
            lines.append(line)
        with self.assertRaisesRegex(ValueError, "independently"):
            consumer.validate_adc5_log("\n".join(lines))

    def test_adc5_aggregate_access_pending_and_two_layer_ack_are_all_required(self):
        valid = self._adc5_trace()
        snippets = ("addr 0xe700000 value 0x40000", "addr 0xc720100 value 0x1", "addr 0xc720104 value 0x1",
                    "addr 0xc720108 value 0x1")
        variants = []
        for snippet in snippets:
            rows = valid.splitlines()
            index = next(i for i, row in enumerate(rows) if snippet in row and "cpu 3 " in row)
            variants.append("\n".join(rows[:index] + rows[index + 1:]) + "\n")
        variants += [valid.replace("addr 0xc720108 value 0x1", "addr 0xc720108 value 0x0", 1),
                     valid.replace("addr 0xe700000 value 0x40000", "addr 0xe700000 value 0x80000", 1)]
        with tempfile.TemporaryDirectory() as directory:
            for raw in variants:
                with self.subTest(snippet=raw[-120:]), self.assertRaises(ValueError):
                    self._adc5_accept(directory, raw)

    def test_adc5_gic_mode_affinity_and_lifecycle_cannot_be_faked_by_eoi(self):
        valid = self._adc5_trace()
        variants = [valid.replace("gicv3_icc_dir_write GICv3 ICC_DIR write cpu 0x300 value 0x201\n", "", 1),
                    valid.replace("gicv3_icc_ctlr_write GICv3 ICC_CTLR write cpu 0x300 value 0x2\n", ""),
                    valid.replace("GICv3 ICC_DIR write cpu 0x300", "GICv3 ICC_DIR write cpu 0x200", 1),
                    valid.replace("cpu 0x300", "cpu 0x3"),
                    valid.replace("gicv3_icc_iar1_read GICv3", "GICv3", 1),
                    valid.replace("ICC_EOIR1", "ICC_EOIR0", 1),
                    valid.replace("value 0x201", "value 0x202", 1)]
        with tempfile.TemporaryDirectory() as directory:
            for raw in variants:
                with self.subTest(raw=raw[:100]), self.assertRaises(ValueError):
                    self._adc5_accept(directory, raw)
            # Valid trace but the counter increment was attributed to another CPU.
            serial = self._adc5_serial().replace("cpu=3", "cpu=99").replace("cpu=4", "cpu=3").replace("cpu=99", "cpu=4")
            # Keep online-header order canonical while changing counter delivery CPU.
            rows = serial.splitlines()
            for i in range(len(rows) - 1):
                if "record=irq-cpu" in rows[i] and "cpu=4 " in rows[i] and "cpu=3 " in rows[i + 1]:
                    rows[i], rows[i + 1] = rows[i + 1], rows[i]
            with self.assertRaisesRegex(ValueError, "CPU delta"):
                self._adc5_accept(directory, valid, "\n".join(rows))

    def test_adc5_success_status_data_order_and_target_domain_are_required(self):
        valid = self._adc5_trace()
        variants = [valid.replace("addr 0xc720008 value 0x1", "addr 0xc720008 value 0x3", 1),
                    valid.replace("addr 0xe600908 value 0x1", "addr 0xe600908 value 0x9", 1),
                    valid.replace("addr 0xe600918 value 0x43", "addr 0xe600918 value 0x42", 1),
                    valid.replace("name 'qcom-spmi-pmic-arb/obsrvr'", "name 'qcom-spmi-pmic-arb/chnls'", 1),
                    valid.replace("addr 0xc440948 value 0x1003100", "addr 0xc440948 value 0x1003200"),
                    valid.replace("addr 0xc40a748 value 0x0", "addr 0xc40a748 value 0x1"),
                    valid.replace("addr 0xe600900 value 0x8000500", "addr 0xe600900 value 0x8000510", 1),
                    valid.replace("cpu 5 mr", "cpu -1 mr", 1)]
        with tempfile.TemporaryDirectory() as directory:
            for raw in variants:
                with self.subTest(raw=raw[:100]), self.assertRaises(ValueError):
                    self._adc5_accept(directory, raw)

    def test_adc5_whole_trace_tail_and_late_mutation_are_required(self):
        valid = self._adc5_trace()
        rows = valid.splitlines()
        variants = ["\n".join(rows[:-1]) + "\n", valid.rstrip("\n"), valid + rows[-1] + "\n",
                    valid.replace("reason=6", "reason=4"), rows[-1] + "\n" + "\n".join(rows[:-1]) + "\n",
                    valid + "qcom-spmi-adc5: rejected write\n",
                    "\n".join(rows[:-1] + ["memory_region_ops_write cpu 3 mr 0x1234 addr 0xc720108 value 0x1 size 4 name 'qcom-spmi-pmic-arb/chnls'", rows[-1]]) + "\n",
                    "\n".join(rows[:-1] + ["memory_region_ops_write cpu 1 mr 0x1234 addr 0xc720010 value 0x1 size 4 name 'qcom-spmi-pmic-arb/chnls'", rows[-1]]) + "\n"]
        with tempfile.TemporaryDirectory() as directory:
            for raw in variants:
                with self.subTest(raw=raw[-120:]), self.assertRaises(ValueError):
                    self._adc5_accept(directory, raw)
            path = Path(directory) / "trace"
            path.write_text(valid)
            with self.assertRaises(ValueError):
                consumer.validate_adc5_trace(path, consumer.validate_adc5_log(self._adc5_serial()), file_limit=len(valid))

    def test_adc5_command_adds_only_existing_trace_events_to_llcc_profile(self):
        old = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.LLCC_PROFILE, pdc_trace=Path("trace"))
        new = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.ADC5_PROFILE, pdc_trace=Path("trace"))
        expected = list(old)
        expected[expected.index("-d") + 1] += ",trace:gicv3_icc_ctlr_write,trace:gicv3_icc_iar1_read,trace:gicv3_icc_eoir_write,trace:gicv3_icc_dir_write"
        self.assertEqual(new, expected)
        self.assertIn("tcg,thread=single", new)
        self.assertIn("stdio", new)
        self.assertNotIn("-qtest", new)

    def test_adc5_dt_requires_source_labels_irq_and_unchanged_scaling(self):
        nodes = {"/": {}}
        parts = consumer.ADC5_NODE.strip("/").split("/")
        for i in range(1, len(parts) + 1):
            nodes["/" + "/".join(parts[:i])] = {}
        nodes[consumer.ADC5_NODE] = {"compatible": b"qcom,spmi-adc5\0", "reg": struct.pack(">I", 0x3100),
            "#address-cells": struct.pack(">I", 1), "#size-cells": struct.pack(">I", 0),
            "#io-channel-cells": struct.pack(">I", 1), "interrupts": struct.pack(">4I", 0, 0x31, 0, 1),
            "phandle": struct.pack(">I", 0x102)}
        for channel, label in ((0, "ref_gnd"), (1, "vref_1p25")):
            nodes[consumer.ADC5_NODE + "/channel@" + str(channel)] = {"reg": struct.pack(">I", channel),
                "qcom,pre-scaling": struct.pack(">2I", 1, 1), "label": label.encode() + b"\0"}
        strings = lambda raw: raw.decode().strip("\0").split("\0")
        self.assertEqual(consumer.check_adc5_dtb(nodes, strings)["channels"], [0, 1])
        for node, key, value in ((consumer.ADC5_NODE, "interrupts", struct.pack(">4I", 2, 0x31, 0, 1)),
                                 (consumer.ADC5_NODE + "/channel@0", "qcom,pre-scaling", struct.pack(">2I", 1, 3)),
                                 (consumer.ADC5_NODE + "/channel@1", "label", b"incorrect\0")):
            changed = copy.deepcopy(nodes)
            changed[node][key] = value
            with self.assertRaises(ValueError):
                consumer.check_adc5_dtb(changed, strings)

    def test_adc5_each_quiet_gap_and_check_placement_are_required(self):
        valid = self._adc5_serial()
        # The total quiet duration is unchanged; just one per-sample gap is lost.
        changed = valid.replace("phase=baseline-quiet sample=1 start_ns=1010001000",
                                "phase=baseline-quiet sample=1 start_ns=1000001000")
        self.assertNotEqual(changed, valid)
        with self.assertRaisesRegex(ValueError, "10ms"):
            consumer.validate_adc5_log(changed)
        rows = valid.splitlines()
        index = next(i for i, row in enumerate(rows) if "step=ref0-irq-delta " in row)
        check = rows.pop(index)
        begin = next(i for i, row in enumerate(rows) if "record=conversion-begin seq=1 " in row)
        rows.insert(begin + 1, check)
        with self.assertRaisesRegex(ValueError, "ordering"):
            consumer.validate_adc5_log("\n".join(rows))

    def test_joint_domains_receive_one_identical_immutable_trace_snapshot(self):
        raw = ("\n".join(self._combined_llcc_trace().splitlines()[:-1]) + "\n" + self._adc5_trace()).encode()
        # A second hypothetical read would have different bytes but equivalent
        # device events. It must never be selected by another domain parser.
        other = raw.replace(b"mr 0x1234", b"mr 0x9999", 1)
        with mock.patch.object(consumer, "read_pdc_trace", side_effect=[
                (raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES)),
                (other, consumer.observation_identity(other, consumer.PDC_TRACE_MAX_BYTES))]) as reads:
            result = consumer.validate_profile_run(self._adc5_serial(), consumer.ADC5_PROFILE, Path("unused-trace-path"))
        self.assertEqual(reads.call_count, 1)
        for domain in ("pdc_mmio", "llcc_mmio", "adc5_event_trace"):
            self.assertEqual(result[domain]["trace"]["sha256"], consumer.sha(raw))
        with self.assertRaisesRegex(ValueError, "immutable"):
            consumer.qualified_trace_snapshot(None, snapshot=bytearray(raw))

    def test_no_domain_accepts_unrelated_events_after_shutdown(self):
        suffix = ("memory_region_ops_write cpu 0 mr 0x1234 addr 0xa90000 value 0x1 size 4 "
                  "name 'unrelated-guest-mmio'\n")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            for validator, raw in ((consumer.validate_pdc_trace, self._pdc_trace()),
                                   (consumer.validate_llcc_trace, self._llcc_trace())):
                path.write_text(raw + suffix)
                with self.subTest(domain=validator.__name__), self.assertRaisesRegex(ValueError, "terminal"):
                    validator(path)
            path.write_text(self._adc5_trace() + suffix)
            with self.assertRaisesRegex(ValueError, "terminal"):
                consumer.validate_adc5_trace(path, consumer.validate_adc5_log(self._adc5_serial()))

    def _llcc_observation_fixture(self, root):
        args = self._run_fixture(root, self._llcc_serial())
        build = json.loads((args.artifacts / "build.json").read_text())
        build["profile"] = consumer.LLCC_PROFILE
        (args.artifacts / "build.json").write_text(json.dumps(build))
        for name in ("intc/qcom-pdc.c", "misc/qcom-sm8250-llcc.c", "misc/qcom-sm8250-llcc-data.inc"):
            path = args.qemu_source / "hw" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("/* source-identity fixture; no QEMU is executed */\n")
        prior = consumer.subprocess.run.side_effect
        def with_trace(argv, stdout, **kwargs):
            (args.output / "pdc-mmio.log").write_text(self._combined_llcc_trace())
            return prior(argv, stdout=stdout, **kwargs)
        return args, with_trace

    def test_honest_run_qualifies_snapshot_hashes_then_verifies_retained_files(self):
        with tempfile.TemporaryDirectory() as directory:
            args, simulate = self._llcc_observation_fixture(Path(directory))
            with mock.patch.object(consumer.subprocess, "run", side_effect=simulate), \
                    contextlib.redirect_stdout(io.StringIO()):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertTrue(record["guest_checks_completed"])
            self.assertTrue(record["observation_artifacts_verified_unchanged"])
            self.assertNotIn("failure_observation_artifacts", record)
            self.assertEqual(record["serial"]["sha256"], consumer.sha(self._llcc_serial().encode()))
            expected = consumer.sha(self._combined_llcc_trace().encode())
            for ident in (record["pdc_trace_artifact"], record["observation_snapshot_identities"]["trace"],
                          record["pdc_mmio"]["trace"], record["llcc_mmio"]["trace"]):
                self.assertEqual(ident["sha256"], expected)

    def _reject_changed_retained_observation(self, name, remove):
        with tempfile.TemporaryDirectory() as directory:
            args, simulate = self._llcc_observation_fixture(Path(directory))
            original_validate = consumer.validate_profile_run
            target = args.output / ("serial.log" if name == "serial" else "pdc-mmio.log")
            def change_after_validation(*positional, **keywords):
                result = original_validate(*positional, **keywords)
                if remove:
                    target.unlink()
                else:
                    target.write_bytes(b"different retained artifact\n")
                return result
            with mock.patch.object(consumer.subprocess, "run", side_effect=simulate), \
                    mock.patch.object(consumer, "validate_profile_run", side_effect=change_after_validation), \
                    self.assertRaises((OSError, ValueError)):
                consumer.run_guest(args)
            record = json.loads((args.output / "run.json").read_text())
            self.assertFalse(record["guest_checks_completed"])
            self.assertNotIn("observation_artifacts_verified_unchanged", record)
            for key in ("checks", "pdc_checks", "llcc_checks", "pdc_mmio", "llcc_mmio", "adc5_events"):
                self.assertNotIn(key, record)
            captured = record["observation_snapshot_identities"][name]
            expected = self._llcc_serial().encode() if name == "serial" else self._combined_llcc_trace().encode()
            self.assertEqual(captured["sha256"], consumer.sha(expected))
            diagnostic = record["failure_observation_artifacts"][name]
            self.assertFalse(diagnostic["qualified"])
            if remove:
                self.assertIn("error", diagnostic)
            else:
                self.assertNotEqual(diagnostic["sha256"], captured["sha256"])

    def test_receipt_time_changed_serial_cannot_leave_a_guest_pass(self):
        self._reject_changed_retained_observation("serial", False)

    def test_receipt_time_missing_serial_cannot_leave_a_guest_pass(self):
        self._reject_changed_retained_observation("serial", True)

    def test_receipt_time_changed_trace_cannot_leave_a_guest_pass(self):
        self._reject_changed_retained_observation("trace", False)

    def test_receipt_time_missing_trace_cannot_leave_a_guest_pass(self):
        self._reject_changed_retained_observation("trace", True)

    def test_observation_snapshot_requires_regular_nofollow_bounded_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "log"
            path.write_bytes(b"example\n")
            raw, ident = consumer.read_observation_snapshot(path, 64, "fixture")
            self.assertEqual(raw, b"example\n")
            self.assertEqual(ident["sha256"], consumer.sha(raw))
            link = Path(directory) / "link"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                consumer.read_observation_snapshot(link, 64, "fixture")
            with self.assertRaises(ValueError):
                consumer.read_observation_snapshot(path, 3, "fixture")
            with self.assertRaises((OSError, ValueError)):
                consumer.read_observation_snapshot(Path(directory), 64, "fixture")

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

    def test_pdc_shadow_state_line_separators_terminal_tail_and_serial_order(self):
        valid_trace = self._pdc_trace()
        rows = valid_trace.splitlines()
        ev = lambda op, addr, val: (f"memory_region_ops_{op} cpu 0 mr 0x1234 addr 0x{addr:x} "
                                    f"value 0x{val:x} size 4 name 'qcom-pdc-registers'")
        impossible_enable_read = "\n".join(rows[:-3] + [ev("read", 0x0b220010, 0x10), ev("write", 0x0b220010, 0x12), rows[-1]]) + "\n"
        impossible_cfg_read = "\n".join(rows[:277] + [ev("read", 0x0b220114, 4), ev("write", 0x0b220114, 4)] + rows[279:]) + "\n"
        unpaired_leading_read = "\n".join(rows[:277] + [ev("read", 0x0b220114, 0)] + rows[277:]) + "\n"
        unpaired_trailing_read = "\n".join(rows[:-1] + [ev("read", 0x0b220010, 2), rows[-1]]) + "\n"
        unicode_sep = "\n".join(rows[:-1]) + "\njunk\u2028qemu_system_shutdown_request reason=6\n"
        trailing_junk = valid_trace + "unrelated later event\n"
        with tempfile.TemporaryDirectory() as directory:
            tpath = Path(directory) / "pdc.log"
            for label, bad in (("impossible-enable", impossible_enable_read),
                               ("impossible-cfg", impossible_cfg_read),
                               ("unpaired-leading", unpaired_leading_read),
                               ("unpaired-trailing", unpaired_trailing_read),
                               ("unicode-sep", unicode_sep),
                               ("trailing-junk", trailing_junk)):
                tpath.write_bytes(bad.encode("utf-8"))
                with self.subTest(case=label), self.assertRaises(ValueError):
                    consumer.validate_pdc_trace(tpath)

            tpath.write_text(valid_trace)
            with self.assertRaisesRegex(ValueError, "markers require profile-aware"):
                consumer.validate_log(self._pdc_serial())
            with self.assertRaisesRegex(ValueError, "markers require profile-aware"):
                consumer.validate_profile_run(self._pdc_serial(), consumer.PROFILE)

            extra = [f"{consumer.PDC_MARKER}step={name} actual={value} expected={value}"
                     for name, value in consumer.pdc_expected_steps()]
            before_identity = consumer.BOOT_BANNER + "\n" + "\n".join(extra + self.lines)
            after_complete = consumer.BOOT_BANNER + "\n" + "\n".join(self.lines + extra)
            for bad_serial in (before_identity, after_complete):
                with self.assertRaisesRegex(ValueError, "out of order"):
                    consumer.validate_profile_run(bad_serial, consumer.PDC_PROFILE, tpath)

    def test_pdc_trace_replacement_or_missing_after_validation_is_rejected(self):
        for mutate in ("missing-at-verify", "replace"):
            with self.subTest(mutate=mutate), tempfile.TemporaryDirectory() as directory:
                args = self._run_fixture(Path(directory), self._pdc_serial())
                build = json.loads((args.artifacts / "build.json").read_text())
                build["profile"] = consumer.PDC_PROFILE
                (args.artifacts / "build.json").write_text(json.dumps(build))
                source = args.qemu_source / "hw/intc/qcom-pdc.c"
                source.parent.mkdir(parents=True)
                source.write_text("/* identity-only test fixture */\n")
                valid_bytes = self._pdc_trace().encode("utf-8")
                orig_validate = consumer.validate_profile_run
                def mutating_validate(*v_args, **v_kwargs):
                    res = orig_validate(*v_args, **v_kwargs)
                    target = args.output / "pdc-mmio.log"
                    if mutate == "missing-at-verify":
                        os.rename(target, args.output / "moved-away.log")
                    else:
                        target.write_bytes(valid_bytes + b"extra\n")
                    return res
                real_read = consumer.read_pdc_trace
                def seed_then_read(path):
                    if not Path(path).exists():
                        Path(path).write_bytes(valid_bytes)
                    return real_read(path)
                with mock.patch.object(consumer, "read_pdc_trace", side_effect=seed_then_read), \
                     mock.patch.object(consumer, "validate_profile_run", side_effect=mutating_validate), \
                     self.assertRaises((OSError, ValueError)):
                    consumer.run_guest(args)
                receipt = json.loads((args.output / "run.json").read_text())
                self.assertFalse(receipt["guest_checks_completed"])

    def test_retained_trace_output_descriptor_rejects_post_exit_path_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = self._run_fixture(root, self._llcc_serial())
            build = json.loads((args.artifacts / "build.json").read_text())
            build["profile"] = consumer.LLCC_PROFILE
            (args.artifacts / "build.json").write_text(json.dumps(build))
            for rel in ("hw/intc/qcom-pdc.c", "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc"):
                f = args.qemu_source / rel
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("/* fixture */\n")
            valid_combined = self._combined_llcc_trace().encode("utf-8")
            def attacking_qemu(argv, stdout, **kwargs):
                trace_arg = argv[argv.index("-D") + 1]
                self.assertTrue(trace_arg.startswith("/proc/self/fd/"))
                trace_fd = int(Path(trace_arg).name)
                self.assertIn(trace_fd, kwargs["pass_fds"])
                os.write(trace_fd, b"incomplete trace\n")
                # Attacker replaces out/pdc-mmio.log with a new inode containing valid combined trace
                replaced = args.output / "forged.log"
                replaced.write_bytes(valid_combined)
                os.replace(replaced, args.output / "pdc-mmio.log")
                stdout.write(self._llcc_serial())
                return SimpleNamespace(returncode=0)
            with mock.patch.object(consumer.subprocess, "run", side_effect=attacking_qemu), \
                 self.assertRaisesRegex(ValueError, "trace output path was replaced"):
                consumer.run_guest(args)
            receipt = json.loads((args.output / "run.json").read_text())
            self.assertFalse(receipt["guest_checks_completed"])

    def test_forged_initramfs_with_updated_build_json_is_rejected_by_build_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = self._run_fixture(root, consumer.BOOT_BANNER + "\n" + "\n".join(self.lines))
            orig_build_bytes = (args.artifacts / "build.json").read_bytes()
            orig_build_sha = consumer.sha(orig_build_bytes)
            # 1. Tampering build.json + initramfs fails --build-sha256
            (args.artifacts / "initramfs.cpio.gz").write_bytes(b"forged-arbitrary-bytes")
            tampered = json.loads(orig_build_bytes.decode("utf-8"))
            tampered["artifacts"]["initramfs.cpio.gz"] = consumer.identity(args.artifacts / "initramfs.cpio.gz")
            (args.artifacts / "build.json").write_text(json.dumps(tampered))
            args.build_sha256 = orig_build_sha
            with self.assertRaisesRegex(ValueError, "build.json digest differs"):
                consumer.run_guest(args)
            # 2. Even without --build-sha256, when build.json carries inputs, arbitrary forged initramfs fails archive/module verification
            args.build_sha256 = None
            args.output = root / "run2"
            tampered["inputs"] = {"round17_kernel": consumer.sha(b"Image"),
                                  "round17_initramfs": consumer.INITRD_SHA,
                                  "ktz_module": consumer.KTZ_SHA}
            (args.artifacts / "build.json").write_text(json.dumps(tampered))
            with mock.patch.object(consumer, "IMAGE_SHA", consumer.sha(b"Image")), \
                 self.assertRaises((OSError, ValueError)):
                consumer.run_guest(args)

    def _adc5_multi_rejection_fields(self, text, *, stage="top-level"):
        with self.assertRaises(ValueError) as caught:
            consumer.validate_adc5_multi_log(text)
        message = str(caught.exception)
        self.assertLessEqual(len(message), 240)
        self.assertTrue(message.isascii())
        match = re.fullmatch(
            r"malformed or failing multi ADC5 record; stage=" + re.escape(stage) + " "
            r"physical_line=(\d+) record_index=(\d+) bytes=(\d+) "
            r"sha256=([0-9a-f]{64}) kind=([a-z-]+)", message)
        self.assertIsNotNone(match, message)
        line, index, size, digest, kind = match.groups()
        return {"physical_line": int(line), "record_index": int(index),
                "bytes": int(size), "sha256": digest, "kind": kind}, message

    def test_adc5_multi_rejection_diagnostic_locates_same_payload(self):
        marker = consumer.ADC5_MULTI_MARKER
        rows = self._adc5_multi_serial().splitlines()
        at = next(i for i, row in enumerate(rows) if marker + "record=snapshot id=0 " in row)
        payload = "record=snapshot"
        prefix = ["ordinary kernel fixture", "another non-record line"]
        text = "\n".join(prefix + rows[:at] + [marker + payload] + rows[at + 1:]) + "\n"
        fields, _ = self._adc5_multi_rejection_fields(text)
        self.assertEqual(fields, {
            "physical_line": len(prefix) + at + 1,
            "record_index": sum("TB371FC_ADC5_MULTI_EVENTS_V1" in row for row in rows[:at]),
            "bytes": len(payload.encode()), "sha256": hashlib.sha256(payload.encode()).hexdigest(),
            "kind": "snapshot"})

    def test_adc5_multi_rejection_physical_lines_count_lf_not_other_separators(self):
        marker = consumer.ADC5_MULTI_MARKER
        payload = "record=value"
        text = ("ordinary line\n" + marker + "step=sid0-iio-identity actual=1 expected=1\r\n"
                "kernel fragment\u2028same physical line\rmore text\n" +
                "[   12.397817] " + marker + payload + "\n")
        fields, _ = self._adc5_multi_rejection_fields(text)
        self.assertEqual((fields["physical_line"], fields["record_index"], fields["kind"]), (4, 1, "value"))
        self.assertEqual(fields["sha256"], hashlib.sha256(payload.encode()).hexdigest())

    def test_adc5_multi_rejection_kind_is_allowlisted(self):
        cases = [("record=" + kind, kind) for kind in
                 ("metadata", "conversion-begin", "value", "snapshot", "irq", "irq-cpu", "error")]
        cases += [("step=complete", "step"), ("FAIL", "fail"),
                  ("record=private-fixture-kind value=/private/fixture-only", "other")]
        for payload, kind in cases:
            with self.subTest(kind=kind):
                fields, message = self._adc5_multi_rejection_fields(consumer.ADC5_MULTI_MARKER + payload + "\n")
                self.assertEqual((fields["physical_line"], fields["record_index"], fields["kind"]), (1, 0, kind))
                self.assertEqual(fields["sha256"], hashlib.sha256(payload.encode()).hexdigest())
                self.assertNotIn("private-fixture-kind", message)
                self.assertNotIn("/private/fixture-only", message)

    def test_adc5_multi_rejection_hashes_utf8_without_disclosing_payload(self):
        prefix = "record=private-fixture-kind "
        payload = prefix + "\u6e29" * (1024 - len(prefix))
        fields, message = self._adc5_multi_rejection_fields(consumer.ADC5_MULTI_MARKER + payload + "\n")
        self.assertEqual(fields["bytes"], len(payload.encode("utf-8")))
        self.assertEqual(fields["sha256"], hashlib.sha256(payload.encode("utf-8")).hexdigest())
        self.assertEqual(fields["kind"], "other")
        self.assertNotIn("private-fixture-kind", message)
        self.assertNotIn("\u6e29", message)

    def test_adc5_multi_rejection_diagnostic_is_not_used_on_success(self):
        with mock.patch.object(consumer, "adc5_multi_record_error", side_effect=AssertionError("diagnostic on success")):
            result = consumer.validate_adc5_multi_log(self._adc5_multi_serial())
        self.assertEqual((result["checks"], result["metadata_records"], result["serial_records"]), (30, 30, 828))
        self.assertEqual((len(result["irq_snapshots"]), len(result["conversions"])), (27, 6))

    def test_adc5_multi_rejection_diagnostic_does_not_replace_nested_error(self):
        serial = self._adc5_multi_serial().replace("record=irq snapshot=0 ", "record=irq snapshot=1 ", 1)
        with mock.patch.object(consumer, "adc5_multi_record_error", side_effect=AssertionError("wrong rejection point")):
            with self.assertRaisesRegex(ValueError, "multi ADC5 child identity or snapshot association differs"):
                consumer.validate_adc5_multi_log(serial)

    def test_adc5_multi_child_rejection_locates_and_hashes_exact_tail(self):
        marker = consumer.ADC5_MULTI_MARKER
        original = self._adc5_multi_serial().splitlines()
        for stage, target in (("child-irq", "record=irq snapshot=0 sid=0 "),
                              ("child-cpu", "record=irq-cpu snapshot=0 sid=0 cpu=0 ")):
            for payload, kind in (("record=irq", "irq"),
                                  ("record=private-fixture-kind value=/private/fixture-child " +
                                   "\u6e29" * 900, "other")):
                with self.subTest(stage=stage, kind=kind):
                    at = next(i for i, row in enumerate(original) if marker + target in row)
                    rows = list(original)
                    rows[at] = "[   12.397817] " + marker + payload
                    prefix = "ordinary line\nfragment\u2028same physical line\rmore text\n"
                    text = prefix + "\n".join(rows) + "\n"
                    fields, message = self._adc5_multi_rejection_fields(text, stage=stage)
                    self.assertEqual(fields, {
                        "physical_line": prefix.count("\n") + at + 1,
                        "record_index": sum("TB371FC_ADC5_MULTI_EVENTS_V1" in row
                                            for row in original[:at]),
                        "bytes": len(payload.encode("utf-8")),
                        "sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                        "kind": kind})
                    self.assertNotIn("private-fixture-kind", message)
                    self.assertNotIn("/private/fixture-child", message)
                    self.assertNotIn("\u6e29", message)

    def _adc5_multi_serial(self, *, delta_overrides=None, deliveries=(3, 4, 6, 1, 2, 7)):
        # Entirely authored text: no guest, IIO getter or interrupt is executed.
        endpoints = ((0, 18, 0x03100012, 173, 7),
                     (2, 16, 0x23100010, 281, 12),
                     (4, 19, 0x43100013, 92, 3))
        sequence = ((0, 0), (0, 1), (2, 0), (2, 1), (4, 0), (4, 1))
        rows, counts = [], {sid: [10 * (sid + 1) + cpu for cpu in range(8)]
                            for sid, _, _, _, _ in endpoints}
        def line(text):
            rows.append(consumer.ADC5_MULTI_MARKER + text)
        def check(name, value):
            line(f"step={name} actual={value} expected={value}")
        for sid, _, _, _, number in endpoints:
            device = (f"/sys/devices/platform/soc@0/c440000.spmi/spmi-0/0-0{sid}/"
                      f"0-0{sid}:adc@3100/iio:device{number}")
            parent = os.path.dirname(device)
            node = f"/sys/firmware/devicetree/base/soc@0/spmi@c440000/pmic@{sid}/adc@3100"
            metadata = {"iio-device": f"iio:device{number}", "iio-name": f"0-0{sid}:adc@3100",
                        "iio-link": os.path.relpath(device, "/sys/bus/iio/devices"),
                        "iio-of-node": os.path.relpath(node, device),
                        "parent-driver": os.path.relpath("/sys/bus/platform/drivers/qcom-spmi-adc5", parent),
                        "parent-of-node": os.path.relpath(node, parent)}
            check(f"sid{sid}-iio-identity", 1)
            for key, value in metadata.items():
                line(f"record=metadata sid={sid} key={key} value={value}")
            check(f"sid{sid}-reference-attributes", 1)
            for key, value in (("ref0-attribute", "in_voltage_ref_gnd_input"),
                               ("ref1-attribute", "in_voltage_vref_1p25_input"),
                               ("ref0-label", "ref_gnd"), ("ref1-label", "vref_1p25")):
                line(f"record=metadata sid={sid} key={key} value={value}")
        clock = 1000000000
        def snapshot(number, phase, sample):
            nonlocal clock
            start = clock
            clock += 1000
            line(f"record=snapshot id={number} phase={phase} sample={sample} "
                 f"start_ns={start} end_ns={clock} cpus=8 endpoints=3")
            for sid, apid, hwirq, virq, _ in endpoints:
                line(f"record=irq snapshot={number} sid={sid} virq={virq} hwirq={hwirq} "
                     f"periph=49 irq=0 apid={apid} total={sum(counts[sid])}")
                for cpu, count in enumerate(counts[sid]):
                    line(f"record=irq-cpu snapshot={number} sid={sid} cpu={cpu} count={count}")
        snapshot(0, "baseline", 0)
        for sid, _, _, _, _ in endpoints:
            check(f"sid{sid}-irq-identity", 1)
        for sample in range(1, 11):
            clock += 10000000
            snapshot(sample, "baseline-quiet", sample)
        check("baseline-quiet", 1)
        for seq, (sid, channel) in enumerate(sequence):
            clock += 1000
            line(f"record=conversion-begin seq={seq} sid={sid} channel={channel} mono_ns={clock}")
            clock += 200000
            value = 0 if channel == 0 else 1250021
            raw = f"{value}\n".encode()
            line(f"record=value seq={seq} sid={sid} channel={channel} mono_ns={clock} "
                 f"bytes={len(raw)} text_hex={raw.hex()}")
            check(f"sid{sid}-ref{channel}-value", value)
            changes = (delta_overrides or {}).get(seq, {sid: {deliveries[seq]: 1}})
            for changed_sid, cpus in changes.items():
                for cpu, amount in cpus.items():
                    counts[changed_sid][cpu] += amount
            clock += 1000
            snapshot(11 + seq, "conversion-after", seq)
            check(f"sid{sid}-ref{channel}-irq-delta", 1)
            check(f"sid{sid}-ref{channel}-peer-quiet", 1)
        for sample in range(1, 11):
            clock += 10000000
            snapshot(16 + sample, "final-quiet", sample)
        check("final-quiet", 1)
        check("complete", 0)
        return self._llcc_serial() + "\n" + "\n".join(rows) + "\n"

    def _adc5_multi_trace(self, *, split=True, poll=False, data_before_finish=True,
                          unrelated=True, non_selected=None, mutation=None,
                          revision_counts=None, revision_data=(3, 5), revision_after_read=False,
                          non_selected_channel=6):
        # Synthetic parser fixture, never a model/guest execution receipt.
        endpoints = ((0, 18), (2, 16), (4, 19))
        sequence = ((0, 0), (0, 1), (2, 0), (2, 1), (4, 0), (4, 1))
        apids = dict(endpoints)
        deliveries = (3, 4, 6, 1, 2, 7)
        rows, previous = [], {apid: [0] * 6 for _, apid in endpoints}
        def event(op, address, value, label, cpu=0):
            rows.append(f"memory_region_ops_{op} cpu {cpu} mr 0x1234 addr 0x{address:x} "
                        f"value 0x{value:x} size 4 name 'qcom-spmi-pmic-arb/{label}'")
        def tx(apid, write, offset, data, cpu=0, wdata_apid=None):
            base, label = ((0x0c600000 + apid * 0x10000, "chnls") if write else
                           (0x0e600000 + apid * 0x80, "obsrvr"))
            packed = bytes(data) + bytes((-len(data)) % 4)
            if write:
                destination = base if wdata_apid is None else 0x0c600000 + wdata_apid * 0x10000
                for index in range(0, len(packed), 4):
                    event("write", destination + 0x10 + index,
                          int.from_bytes(packed[index:index + 4], "little"), label, cpu)
            event("write", base, (0 if write else 1 << 27) | offset << 4 | (len(data) - 1), label, cpu)
            event("read", base + 8, 0, label, cpu)
            event("read", base + 8, 1, label, cpu)
            if not write:
                for index in range(0, len(packed), 4):
                    event("read", base + 0x18 + index,
                          int.from_bytes(packed[index:index + 4], "little"), label, cpu)
        def gic(name, register, direction, value, cpu):
            rows.append(f"{name} GICv3 {register} {direction} cpu 0x{cpu << 8:x} value 0x{value:x}")
        def iar(cpu):
            gic("gicv3_icc_iar1_read", "ICC_IAR1", "read", 513, cpu)
            if split:
                gic("gicv3_icc_eoir_write", "ICC_EOIR1", "write", 513, cpu)
        def finish(cpu):
            if split:
                gic("gicv3_icc_dir_write", "ICC_DIR", "write", 513, cpu)
            else:
                gic("gicv3_icc_eoir_write", "ICC_EOIR1", "write", 513, cpu)
        for cpu in range(8):
            gic("gicv3_icc_ctlr_write", "ICC_CTLR", "write", 2 if split else 0, cpu)
        for sid, apid in endpoints:
            event("read", 0x0c440900 + 4 * apid, 0x01000000 | ((sid << 8 | 0x31) << 8), "core")
            event("read", 0x0c40a700 + 4 * apid, 0, "cnfg")
            event("write", 0x0c600100 + apid * 0x10000, 1, "chnls")
            revisions = (revision_counts or {}).get(sid, 0)
            for _ in range(revisions - int(revision_after_read and revisions > 0)):
                tx(apid, False, 0, revision_data)
            tx(apid, False, 0x11, [0, 0, 0])
            if revision_after_read and revisions:
                tx(apid, False, 0, revision_data)
            tx(apid, True, 0x11, [1, 1, 0])
            tx(apid, True, 0x16, [1])
            tx(apid, True, 0x14, [1])
            tx(apid, False, 0x15, [0])
            tx(apid, True, 0x14, [1, 1])
        if unrelated:
            iar(0)
            event("read", 0x0e700000, 1 << 6, "intr", 0)
            finish(0)
        def conversion(sid, channel, code, cpu, *, selected=False, first=False, polling_only=False):
            apid = apids[sid]
            channel_base = 0x0c600000 + apid * 0x10000
            tx(apid, False, 0x42, previous[apid])
            tx(apid, True, 0x42, [0x28, 0, channel, 0, 0x80, 0x80],
               wdata_apid=16 if first and mutation == "cross-apid-wdata" else None)
            if not polling_only:
                iar(cpu)
                mask = 1 << apid
                if first and mutation == "peer-aggregate":
                    mask |= 1 << 16
                event("read", 0x0e700000, mask, "intr", cpu)
                event("read", channel_base + 0x100, 1, "chnls", cpu)
                event("read", channel_base + 0x104, 1, "chnls", cpu)
                if not (first and mutation == "missing-clear"):
                    event("write", channel_base + 0x108, 1, "chnls", cpu)
                if first and mutation == "late-pending":
                    event("read", channel_base + 0x104, 1, "chnls", cpu)
                if first and mutation == "late-aggregate":
                    event("read", 0x0e700000, 1 << apid, "intr", cpu)
                if not (first and mutation == "missing-ack"):
                    tx(apid, True, 0x14, [1], cpu=cpu)
                if not data_before_finish and not (first and mutation == "missing-dir"):
                    finish(cpu)
            if polling_only or selected and poll:
                tx(apid, False, 8, [1], cpu=5)
            data_apid = 16 if first and mutation == "cross-apid-data" else apid
            tx(data_apid, False, 0x50, [code & 0xff], cpu=5)
            tx(data_apid, False, 0x51, [code >> 8], cpu=5)
            if not polling_only and data_before_finish and not (first and mutation == "missing-dir"):
                finish(cpu)
            previous[apid] = [0x28, 0, channel, 0, 0x80, 0]
        if non_selected is not None:
            conversion(4, non_selected_channel, 0x24bf, 0, polling_only=non_selected == "poll")
        for seq, (sid, channel) in enumerate(sequence):
            conversion(sid, channel, 0 if channel == 0 else 0x4b43, deliveries[seq], selected=True, first=seq == 0)
        if mutation == "extra-target-cycle":
            iar(0)
            event("read", 0x0e700000, 1 << 18, "intr", 0)
            event("read", 0x0c720104, 1, "chnls", 0)
            finish(0)
        if mutation == "duplicate-ref":
            conversion(0, 0, 0, 3, selected=True)
        return "\n".join(rows + ["qemu_system_shutdown_request reason=6"]) + "\n"

    def _adc5_multi_accept(self, directory, trace=None, serial=None):
        path = Path(directory) / "adc5-multi-trace"
        path.write_text(self._adc5_multi_trace() if trace is None else trace)
        observed = consumer.validate_adc5_multi_log(self._adc5_multi_serial() if serial is None else serial)
        return consumer.validate_adc5_multi_trace(path, observed)

    def test_adc5_multi_serial_has_27_complete_three_child_vectors(self):
        serial = self._adc5_multi_serial()
        result = consumer.validate_adc5_multi_log(serial)
        self.assertEqual((result["checks"], result["metadata_records"], result["serial_records"]), (30, 30, 828))
        self.assertEqual(len(result["irq_snapshots"]), 27)
        self.assertEqual(result["cpu_ids"], list(range(8)))
        self.assertEqual([e["linux_virq"] for e in result["endpoints"]], [173, 281, 92])
        self.assertEqual([e["metadata"]["iio-device"] for e in result["endpoints"]],
                         ["iio:device7", "iio:device12", "iio:device3"])
        self.assertEqual([e["total_irq_delta"] for e in result["endpoints"]], [2, 2, 2])
        self.assertTrue(all(e["total"] > 0 for e in result["irq_snapshots"][0]["endpoints"]))
        self.assertFalse(result["proc_snapshot_is_hardware_atomic"])
        self.assertFalse(result["physical_samples_obtained"])
        self.assertFalse(result["permanent_quiescence_proven"])

    def test_adc5_multi_records_reject_unexpected_console_prefixes(self):
        valid = self._adc5_multi_serial()
        marker = consumer.ADC5_MULTI_MARKER
        for kind in ("step=", "record=metadata ", "record=snapshot ", "record=irq ",
                     "record=irq-cpu ", "record=conversion-begin ", "record=value "):
            row = next(line for line in valid.splitlines() if line.startswith(marker + kind))
            for prefix in (" ", "console: ", "[   12.397817] console: ", "[   12.x] ", "[\t12.397817] "):
                with self.subTest(kind=kind, prefix=prefix), self.assertRaisesRegex(ValueError, "serial marker"):
                    consumer.validate_adc5_multi_log(valid.replace(row, prefix + row, 1))

    def test_adc5_multi_marker_requires_one_name_and_its_space_delimiter(self):
        valid = self._adc5_multi_serial()
        marker = consumer.ADC5_MULTI_MARKER
        for replacement in (marker.rstrip(" "), marker.rstrip(" ") + "\t", marker + marker):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "serial marker"):
                consumer.validate_adc5_multi_log(valid.replace(marker, replacement, 1))

    def test_adc5_multi_six_cross_cpu_deliveries_do_not_claim_unrelated_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            for before in (False, True):
                with self.subTest(data_before_dir=before):
                    trace = self._adc5_multi_trace(data_before_finish=before)
                    result = self._adc5_multi_accept(directory, trace)
                    self.assertEqual((result["selected_gic513_lifecycles"], result["gic513_lifecycles_total"],
                                      result["unrelated_gic513_lifecycles"]), (6, 7, 1))
                    self.assertEqual([x["gic"]["cpu"] for x in result["conversions"]], [3, 4, 6, 1, 2, 7])
                    self.assertEqual([x["reference_apid"] for x in result["conversions"]], [18, 18, 16, 16, 19, 19])
                    self.assertEqual([x["reference_code"] for x in result["conversions"]], [0, 0x4b43] * 3)
                    for conversion in result["conversions"]:
                        self.assertIn("cpu 5 ", trace.splitlines()[conversion["data0_line"] - 1])
                        self.assertEqual(conversion["gic"]["mode"], 1)
                        self.assertLess(conversion["gic"]["eoir_line"], conversion["arbiter_clear_line"])
                        self.assertLess(conversion["peripheral_ack_line"], conversion["gic"]["dir_line"])
                    self.assertEqual(result["gic513_cycle_classification"][0]["classification"], "other-parent-cycle")
                    self.assertFalse(result["physical_adc_accuracy_or_latency_verified"])

    def test_adc5_multi_non_selected_polling_is_reported_outside_six_refs(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self._adc5_multi_accept(directory, self._adc5_multi_trace(non_selected="poll"))
        self.assertEqual(result["selected_status1_poll_transactions"], 0)
        self.assertEqual(result["non_selected_status1_poll_transactions"], 1)
        self.assertEqual(result["polling_contract_scope"], "six selected reference conversions")
        self.assertEqual(len(result["non_selected_adc5_conversions"]), 1)
        other = result["non_selected_adc5_conversions"][0]
        self.assertEqual((other["sid"], other["channel"], other["status1_poll_transactions"]), (4, 6, 1))
        self.assertIsNone(other["gic"])
        self.assertFalse(other["qualified_as_selected_reference"])

    def test_adc5_multi_non_selected_irq_cycle_is_classified_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self._adc5_multi_accept(directory, self._adc5_multi_trace(non_selected="irq"))
        self.assertEqual((result["selected_gic513_lifecycles"], result["non_selected_adc5_gic513_lifecycles"],
                          result["unrelated_gic513_lifecycles"], result["gic513_lifecycles_total"]), (6, 1, 1, 8))
        self.assertEqual(result["gic513_cycle_classification"][1]["classification"], "non-selected-adc5")
        self.assertFalse(result["non_selected_adc5_conversions"][0]["qualified_as_selected_reference"])

    def _adc5_multi_change_once(self, raw, old, new):
        self.assertIn(old, raw, "negative fixture mutation must change real text")
        return raw.replace(old, new, 1)

    def test_adc5_multi_two_then_zero_increments_cannot_replace_one_each(self):
        # Endpoint totals still end at +2; the first individual request is wrong.
        serial = self._adc5_multi_serial(delta_overrides={0: {0: {3: 2}}, 1: {}})
        with self.assertRaisesRegex(ValueError, "target must increase once"):
            consumer.validate_adc5_multi_log(serial)

    def test_adc5_multi_peer_increment_is_rejected_even_with_correct_final_totals(self):
        # Move SID2's first increment into SID0's first request. Final totals
        # remain +2 for every SID, but the same-buffer peer vector exposes it.
        serial = self._adc5_multi_serial(delta_overrides={0: {0: {3: 1}, 2: {6: 1}}, 2: {}})
        with self.assertRaisesRegex(ValueError, "peer CPU vectors"):
            consumer.validate_adc5_multi_log(serial)

    def test_adc5_multi_snapshot_rows_and_cpu_vectors_cannot_cross_associate(self):
        valid = self._adc5_multi_serial()
        cases = [
            ("child-snapshot", "record=irq snapshot=11 sid=2", "record=irq snapshot=10 sid=2"),
            ("cpu-snapshot", "record=irq-cpu snapshot=11 sid=2 cpu=0", "record=irq-cpu snapshot=12 sid=2 cpu=0"),
            ("cpu-sid", "record=irq-cpu snapshot=11 sid=2 cpu=0", "record=irq-cpu snapshot=11 sid=0 cpu=0"),
            ("cpu-alias", "record=irq-cpu snapshot=0 sid=4 cpu=7", "record=irq-cpu snapshot=0 sid=4 cpu=6"),
        ]
        for name, old, new in cases:
            with self.subTest(name=name), self.assertRaises(ValueError):
                consumer.validate_adc5_multi_log(self._adc5_multi_change_once(valid, old, new))
        rows = valid.splitlines()
        remove = next(i for i, row in enumerate(rows) if "record=irq-cpu snapshot=0 sid=4 cpu=7 " in row)
        with self.assertRaises(ValueError):
            consumer.validate_adc5_multi_log("\n".join(rows[:remove] + rows[remove + 1:]))

    def test_adc5_multi_identity_is_not_inferred_from_shared_action_or_value(self):
        valid = self._adc5_multi_serial()
        cases = [
            ("mainline-driver", "drivers/qcom-spmi-adc5", "drivers/qcom-spmi-adc5.c"),
            ("wrong-sid-node", "pmic@2/adc@3100", "pmic@0/adc@3100"),
            ("numeric-attribute", "in_voltage_ref_gnd_input", "in_voltage0_input"),
            ("wrong-label", "key=ref1-label value=vref_1p25", "key=ref1-label value=ref_gnd"),
            ("irq-alias", "sid=2 virq=281 hwirq=588251152", "sid=2 virq=173 hwirq=588251152"),
            ("wrong-apid", "hwirq=588251152 periph=49 irq=0 apid=16", "hwirq=588251152 periph=49 irq=0 apid=18"),
            ("late-virq-change", "snapshot=11 sid=2 virq=281", "snapshot=11 sid=2 virq=282"),
        ]
        for name, old, new in cases:
            with self.subTest(name=name), self.assertRaises(ValueError):
                consumer.validate_adc5_multi_log(self._adc5_multi_change_once(valid, old, new))
        with self.assertRaisesRegex(ValueError, "alias"):
            consumer.validate_adc5_multi_log(valid.replace("iio:device12", "iio:device7"))

    def test_adc5_multi_rejects_time_cpu_overflow_and_incomplete_boundaries(self):
        valid = self._adc5_multi_serial()
        cases = [
            ("cpu-count", "cpus=8 endpoints=3", "cpus=9 endpoints=3"),
            ("counter-overflow", "snapshot=0 sid=0 cpu=0 count=10", "snapshot=0 sid=0 cpu=0 count=4294967296"),
            ("cpu-range", "snapshot=0 sid=0 cpu=7 count=17", "snapshot=0 sid=0 cpu=8 count=17"),
            ("time-range", "start_ns=1000000000", "start_ns=9223372036854775808"),
            ("duplicate-snapshot", "record=snapshot id=11 phase=", "record=snapshot id=10 phase="),
            ("result-bytes", "text_hex=300a", "text_hex=310a"),
        ]
        for name, old, new in cases:
            with self.subTest(name=name), self.assertRaises(ValueError):
                consumer.validate_adc5_multi_log(self._adc5_multi_change_once(valid, old, new))

    def test_adc5_multi_quiet_gaps_and_peer_check_order_are_required(self):
        valid = self._adc5_multi_serial()
        match = re.search(r"record=snapshot id=1 phase=baseline-quiet sample=1 start_ns=(\d+)", valid)
        self.assertIsNotNone(match)
        too_short = self._adc5_multi_change_once(valid, match.group(0),
                                               match.group(0).replace(match.group(1), str(int(match.group(1)) - 1)))
        with self.assertRaisesRegex(ValueError, "quiet gaps"):
            consumer.validate_adc5_multi_log(too_short)
        rows = valid.splitlines()
        index = next(i for i, row in enumerate(rows) if "step=sid0-ref0-peer-quiet " in row)
        check = rows.pop(index)
        following = next(i for i, row in enumerate(rows) if "record=conversion-begin seq=1 " in row)
        rows.insert(following + 1, check)
        with self.assertRaisesRegex(ValueError, "peer isolation check"):
            consumer.validate_adc5_multi_log("\n".join(rows))

    def test_adc5_multi_record_budget_and_exclusive_marker_are_enforced(self):
        valid = self._adc5_multi_serial()
        marker = consumer.ADC5_MULTI_MARKER
        self.assertEqual(sum(marker in line for line in valid.splitlines()), 828)
        over = valid + (marker + "step=complete actual=0 expected=0\n") * 197
        with self.assertRaisesRegex(ValueError, "budget"):
            consumer.validate_adc5_multi_log(over)
        with self.assertRaisesRegex(ValueError, "budget"):
            consumer.validate_adc5_multi_log(valid + marker + "record=metadata sid=0 key=extra value=" + "x" * 1025)
        with self.assertRaisesRegex(ValueError, "old two-conversion"):
            consumer.validate_adc5_multi_log(valid + consumer.ADC5_MARKER + "step=complete actual=0 expected=0\n")
        with self.assertRaises(ValueError):
            consumer.validate_adc5_multi_log(valid + marker + "FAIL\n")

    def test_adc5_multi_selected_status1_polling_is_rejected_with_correct_values(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "STATUS1"):
            self._adc5_multi_accept(directory, self._adc5_multi_trace(poll=True))

    def test_adc5_multi_both_ack_layers_and_final_dir_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            for mutation in ("missing-clear", "missing-ack", "missing-dir"):
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    self._adc5_multi_accept(directory, self._adc5_multi_trace(mutation=mutation))

    def test_adc5_multi_after_clear_pending_or_aggregate_cannot_be_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            for mutation in ("late-pending", "late-aggregate"):
                with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, "aggregate/access/pending"):
                    self._adc5_multi_accept(directory, self._adc5_multi_trace(mutation=mutation))

    def test_adc5_multi_selected_mode0_is_outside_its_limited_contract(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "mode1"):
            self._adc5_multi_accept(directory, self._adc5_multi_trace(split=False))

    def test_adc5_multi_apid_state_and_peer_pending_cannot_be_mixed(self):
        with tempfile.TemporaryDirectory() as directory:
            for mutation in ("cross-apid-wdata", "cross-apid-data", "peer-aggregate"):
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    self._adc5_multi_accept(directory, self._adc5_multi_trace(mutation=mutation))

    def test_adc5_multi_reference_map_owner_access_and_observer_ee_are_required(self):
        valid = self._adc5_multi_trace()
        cases = [
            ("map", "addr 0xc440940 value 0x1023100", "addr 0xc440940 value 0x1003100"),
            ("owner", "addr 0xc40a740 value 0x0", "addr 0xc40a740 value 0x1"),
            ("wrong-ee", "addr 0xe600980", "addr 0xe610980"),
            ("wrong-domain", "addr 0xc720010", "addr 0xe600910"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for name, old, new in cases:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self._adc5_multi_accept(directory, self._adc5_multi_change_once(valid, old, new))
            rows = valid.splitlines()
            index = next(i for i, row in enumerate(rows) if "ops_write cpu 0 " in row and
                         "addr 0xc730100 value 0x1 " in row)
            with self.assertRaisesRegex(ValueError, "map/owner/access"):
                self._adc5_multi_accept(directory, "\n".join(rows[:index] + rows[index + 1:]) + "\n")

    def test_adc5_multi_child_delta_must_match_delivery_cpu_not_request_or_data_cpu(self):
        serial = self._adc5_multi_serial(deliveries=(5, 4, 6, 1, 2, 7))
        # This serial vector is internally valid; the trace delivers on CPU3.
        self.assertEqual(consumer.validate_adc5_multi_log(serial)["conversions"][0]["irq_delta_by_cpu"]["5"], 1)
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "GIC delivery"):
            self._adc5_multi_accept(directory, serial=serial)

    def test_adc5_multi_failed_status_or_data1_without_data0_cannot_pass(self):
        valid = self._adc5_multi_trace()
        cases = [
            ("failed-status", "addr 0xe600908 value 0x1", "addr 0xe600908 value 0x2"),
            ("data1-first", "addr 0xe600900 value 0x8000500", "addr 0xe600900 value 0x8000510"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for name, old, new in cases:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self._adc5_multi_accept(directory, self._adc5_multi_change_once(valid, old, new))

    def test_adc5_multi_extra_target_activity_is_not_an_unrelated_parent_cycle(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "admitted conversion"):
            self._adc5_multi_accept(directory, self._adc5_multi_trace(mutation="extra-target-cycle"))

    def test_adc5_multi_duplicate_reference_request_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "selected ref requests"):
            self._adc5_multi_accept(directory, self._adc5_multi_trace(mutation="duplicate-ref"))

    def test_adc5_multi_requires_complete_bounded_trace_and_terminal_shutdown(self):
        valid = self._adc5_multi_trace()
        variants = [valid.rstrip("\n"), valid.replace("qemu_system_shutdown_request reason=6\n", ""),
                    valid + "gicv3_icc_iar1_read GICv3 ICC_IAR1 read cpu 0x300 value 0x201\n",
                    valid.replace("qemu_system_shutdown_request reason=6",
                                  "qcom-spmi-adc5: rejected write\nqemu_system_shutdown_request reason=6")]
        with tempfile.TemporaryDirectory() as directory:
            for index, raw in enumerate(variants):
                with self.subTest(index=index), self.assertRaises(ValueError):
                    self._adc5_multi_accept(directory, raw)
            path = Path(directory) / "budget-trace"
            path.write_text(valid)
            with self.assertRaisesRegex(ValueError, "size-limited"):
                consumer.validate_adc5_multi_trace(path, consumer.validate_adc5_multi_log(self._adc5_multi_serial()),
                                                   file_limit=len(valid))

    def test_adc5_multi_full_profile_retains_old_counts_and_one_trace_snapshot(self):
        raw = ("\n".join(self._combined_llcc_trace().splitlines()[:-1]) + "\n" + self._adc5_multi_trace()).encode()
        other = raw.replace(b"mr 0x1234", b"mr 0x9999", 1)
        with mock.patch.object(consumer, "read_pdc_trace", side_effect=[
                (raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES)),
                (other, consumer.observation_identity(other, consumer.PDC_TRACE_MAX_BYTES))]) as reads:
            result = consumer.validate_profile_run(self._adc5_multi_serial(), consumer.ADC5_MULTI_PROFILE,
                                                   Path("unused-multi-trace-path"))
        self.assertEqual(reads.call_count, 1)
        self.assertEqual((result["checks"], result["pdc_checks"], result["llcc_checks"]), (184, 5, 5))
        self.assertEqual(result["adc5_multi_events"]["checks"], 30)
        self.assertNotIn("adc5_events", result)
        for domain in ("pdc_mmio", "llcc_mmio", "adc5_multi_event_trace"):
            self.assertEqual(result[domain]["trace"]["sha256"], consumer.sha(raw))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "incomplete-trace"
            path.write_text(self._combined_llcc_trace())
            with self.assertRaises(ValueError):
                consumer.validate_profile_run(self._adc5_multi_serial(), consumer.ADC5_MULTI_PROFILE, path)

    def test_adc5_multi_command_reuses_guarded_single_profile_machine_and_trace_events(self):
        common = {"pdc_trace": Path("trace")}
        single = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.ADC5_PROFILE, **common)
        multi = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.ADC5_MULTI_PROFILE, **common)
        expected = list(single)
        at = expected.index("-append") + 1
        expected[at] = expected[at].replace(" keep_bootcon ", " ", 1) + " printk.devkmsg=on"
        self.assertEqual(multi, expected)
        self.assertEqual(multi[multi.index("-smp") + 1], "8")
        for name in consumer.ADC5_GIC_TRACE:
            self.assertIn("trace:" + name, multi[multi.index("-d") + 1])

    def test_adc5_multi_explicit_build_flags_are_mutually_exclusive_before_compile(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(consumer.subprocess, "run", side_effect=AssertionError("must not build or launch")):
            args = SimpleNamespace(output=Path(directory) / "out", component_only=False,
                                   adc5_events=True, adc5_multi_events=True)
            with self.assertRaisesRegex(ValueError, "exclusive"):
                consumer.build(args)

    def test_adc5_multi_dtb_requires_all_three_sids_and_unchanged_reference_channels(self):
        nodes = {"/": {}, "/soc@0": {}, "/soc@0/spmi@c440000": {}}
        for sid in (0, 2, 4):
            parent = f"/soc@0/spmi@c440000/pmic@{sid}"
            node = parent + "/adc@3100"
            nodes[parent] = {}
            nodes[node] = {"compatible": b"qcom,spmi-adc5\0", "reg": struct.pack(">I", 0x3100),
                           "#address-cells": struct.pack(">I", 1), "#size-cells": struct.pack(">I", 0),
                           "#io-channel-cells": struct.pack(">I", 1), "interrupts": struct.pack(">4I", sid, 49, 0, 1),
                           "phandle": struct.pack(">I", sid + 1)}
            for channel, label in ((0, "ref_gnd"), (1, "vref_1p25")):
                nodes[node + f"/channel@{channel}"] = {"reg": struct.pack(">I", channel),
                    "qcom,pre-scaling": struct.pack(">2I", 1, 1), "label": label.encode() + b"\0"}
        strings = lambda value: value.rstrip(b"\0").decode().split("\0") if value else []
        result = consumer.check_adc5_multi_dtb(nodes, strings)
        self.assertEqual([x["sid"] for x in result["endpoints"]], [0, 2, 4])
        self.assertTrue(result["apids_are_model_reference_mapping"])
        self.assertFalse(result["physical_adc_samples_verified"])
        cases = [
            ("/soc@0/spmi@c440000/pmic@2/adc@3100", "interrupts", struct.pack(">4I", 0, 49, 0, 1)),
            ("/soc@0/spmi@c440000/pmic@4/adc@3100/channel@1", "qcom,pre-scaling", struct.pack(">2I", 1, 3)),
            ("/soc@0/spmi@c440000/pmic@4", "status", b"disabled\0"),
        ]
        for node, key, value in cases:
            changed = copy.deepcopy(nodes)
            changed[node][key] = value
            with self.subTest(node=node, key=key), self.assertRaises(ValueError):
                consumer.check_adc5_multi_dtb(changed, strings)
        missing = copy.deepcopy(nodes)
        del missing["/soc@0/spmi@c440000/pmic@2/adc@3100"]
        with self.assertRaises(ValueError):
            consumer.check_adc5_multi_dtb(missing, strings)

    def _adc5_28_serial(self):
        # Authored metadata, never a sysfs or ADC read. Existing multi records
        # are preserved, with the new metadata before the shared IRQ baseline.
        serial = self._adc5_multi_serial()
        multi = consumer.validate_adc5_multi_log(serial)
        for endpoint in multi["endpoints"]:
            sid, device = endpoint["sid"], endpoint["metadata"]["iio-device"]
            channels = [row for row in consumer.ADC5_28_CHANNELS if row[0] == sid]
            rows = [consumer.ADC5_28_MARKER +
                    f"record=channel sid={sid} selector={selector} iio={device} type={kind} "
                    f"input=in_{kind}_{label}_input label_attribute=in_{kind}_{label}_label label={label}"
                    for _, selector, kind, label in channels]
            rows.append(consumer.ADC5_28_MARKER +
                        f"record=endpoint sid={sid} iio={device} inputs={len(channels)} labels={len(channels)}")
            anchor = consumer.ADC5_MULTI_MARKER + f"record=metadata sid={sid} key=ref1-label value=vref_1p25\n"
            self.assertEqual(serial.count(anchor), 1)
            serial = serial.replace(anchor, anchor + "\n".join(rows) + "\n", 1)
        anchor = consumer.ADC5_MULTI_MARKER + "record=snapshot id=0 phase=baseline "
        complete = consumer.ADC5_28_MARKER + \
            "record=complete endpoints=3 channels=28 label_reads=28 added_input_reads=0\n"
        return serial.replace(anchor, complete + anchor, 1)

    def _adc5_28_accept(self, trace=None):
        raw = self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3}) if trace is None else trace
        serial = consumer.validate_adc5_multi_log(self._adc5_28_serial())
        return consumer.validate_adc5_multi_trace(Path("unused-28-trace"), serial,
                                                   snapshot=raw.encode(), inventory28=True)

    def test_adc5_28_metadata_qualifies_28_names_and_labels_but_only_six_getters(self):
        serial = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(serial)
        result = consumer.validate_adc5_28_inventory(serial, multi)
        self.assertEqual((result["metadata_records"], result["channel_records"],
                          result["endpoint_records"], result["completion_markers"]), (32, 28, 3, 1))
        self.assertEqual([item["input_files"] for item in result["endpoints"]], [8, 13, 7])
        self.assertEqual([item["linux_virq"] for item in result["endpoints"]], [173, 281, 92])
        self.assertEqual((result["inventory_label_values_read"], result["added_input_getters_requested"],
                          result["selected_reference_getters"]), (28, 0, 6))
        self.assertEqual((multi["checks"], len(multi["conversions"]), len(multi["irq_snapshots"])), (30, 6, 27))
        self.assertFalse(result["physical_adc_values_or_calibration_verified"])

    def test_adc5_28_record_boundaries_preserve_transport_and_source_line_numbers(self):
        valid = self._adc5_28_serial()
        expected = consumer.validate_adc5_28_inventory(valid, consumer.validate_adc5_multi_log(valid))
        for prefix in ("", "[   12.397817] "):
            for ending in ("\n", "\r\n"):
                with self.subTest(prefix=prefix, ending=ending):
                    rows = [prefix + line if line.startswith("TB371FC_") else line
                            for line in valid.splitlines()]
                    serial = ending.join(["unrelated boot log"] + rows) + ending
                    multi = consumer.validate_adc5_multi_log(serial)
                    result = consumer.validate_adc5_28_inventory(serial, multi)
                    self.assertEqual((multi["checks"], multi["metadata_records"], multi["serial_records"]),
                                     (30, 30, 828))
                    self.assertEqual(result["metadata_records"], 32)
                    for kind in ("channels", "endpoints"):
                        self.assertEqual([item["serial_line"] for item in result[kind]],
                                         [item["serial_line"] + 1 for item in expected[kind]])

    def test_adc5_28_records_reject_unexpected_console_prefixes(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        marker = consumer.ADC5_28_MARKER
        for kind in ("channel", "endpoint", "complete"):
            row = next(line for line in valid.splitlines() if line.startswith(marker + "record=" + kind + " "))
            for prefix in (" ", "console: ", "[   12.397817] console: ", "[   12.x] ", "[\t12.397817] "):
                with self.subTest(kind=kind, prefix=prefix), self.assertRaisesRegex(ValueError, "serial marker"):
                    consumer.validate_adc5_28_inventory(valid.replace(row, prefix + row, 1), multi)

    def test_adc5_28_marker_requires_one_name_and_its_space_delimiter(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        marker = consumer.ADC5_28_MARKER
        for replacement in (marker.rstrip(" "), marker.rstrip(" ") + "\t", marker + marker):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "serial marker"):
                consumer.validate_adc5_28_inventory(valid.replace(marker, replacement, 1), multi)

    def test_adc5_28_identity_and_baseline_use_the_same_record_boundaries(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        for payload in ("record=metadata sid=0 key=parent-of-node ", "record=snapshot id=0 phase=baseline "):
            row = consumer.ADC5_MULTI_MARKER + payload
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, "serial marker"):
                consumer.validate_adc5_28_inventory(valid.replace(row, "console: " + row, 1), multi)

    def test_adc5_28_metadata_rejects_missing_duplicate_and_extra_records(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        row = next(line + "\n" for line in valid.splitlines() if "record=channel sid=0 selector=131 " in line)
        variants = [valid.replace(row, "", 1), valid.replace(row, row + row, 1),
                    valid.replace(row, row + consumer.ADC5_28_MARKER + "record=unknown\n", 1)]
        for index, raw in enumerate(variants):
            with self.subTest(index=index), self.assertRaises(ValueError):
                consumer.validate_adc5_28_inventory(raw, multi)

    def test_adc5_28_metadata_rejects_wrong_dynamic_identity_type_label_and_counts(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        changes = [
            ("selector=131 iio=iio:device7", "selector=131 iio=iio:device12"),
            ("selector=131 iio=iio:device7 type=voltage", "selector=131 iio=iio:device7 type=temp"),
            ("label_attribute=in_voltage_vph_pwr_label label=vph_pwr", "label_attribute=in_voltage_vph_pwr_label label=vcoin"),
            ("record=endpoint sid=2 iio=iio:device12 inputs=13", "record=endpoint sid=2 iio=iio:device12 inputs=12"),
            ("channels=28 label_reads=28 added_input_reads=0", "channels=28 label_reads=28 added_input_reads=1"),
        ]
        for old, new in changes:
            with self.subTest(new=new), self.assertRaises(ValueError):
                consumer.validate_adc5_28_inventory(self._adc5_multi_change_once(valid, old, new), multi)

    def test_adc5_28_metadata_must_follow_identity_and_precede_irq_baseline(self):
        valid = self._adc5_28_serial()
        multi = consumer.validate_adc5_multi_log(valid)
        rows = valid.splitlines()
        complete = next(line for line in rows if consumer.ADC5_28_MARKER + "record=complete " in line)
        early = next(line for line in rows if consumer.ADC5_28_MARKER + "record=channel " in line)
        variants = [valid.replace(complete + "\n", "", 1) + complete + "\n",
                    early + "\n" + valid.replace(early + "\n", "", 1),
                    valid.replace(early, early + " " * 1024, 1)]
        for index, raw in enumerate(variants):
            with self.subTest(index=index), self.assertRaises(ValueError):
                consumer.validate_adc5_28_inventory(raw, multi)

    def test_adc5_28_revision_reads_have_exact_counts_data_and_transport_evidence(self):
        result = self._adc5_28_accept()
        probe = result["declaration_probe"]
        self.assertEqual(probe["revision_reads_total"], 10)
        self.assertEqual([(item["sid"], item["revision_reads"]) for item in probe["endpoints"]],
                         [(0, 3), (2, 4), (4, 3)])
        self.assertEqual(probe["trace"], result["trace"])
        for endpoint in probe["endpoints"]:
            for transaction in endpoint["transactions"]:
                self.assertEqual(transaction["reference_data"], [3, 5])
                self.assertEqual(transaction["transport_busy_reads"], 1)
                self.assertLess(transaction["command_line"], transaction["transport_done_line"])
                self.assertLess(transaction["transport_done_line"], transaction["end_line"])
                self.assertLess(transaction["end_line"], endpoint["first_irq_setup_or_conversion_line"])
        self.assertEqual(result["selected_gic513_lifecycles"], 6)
        self.assertEqual(result["selected_status1_poll_transactions"], 0)
        self.assertFalse(probe["transport_status_is_adc_status1"])
        self.assertFalse(probe["physical_revision_or_calibration_verified"])

    def test_adc5_28_revision_missing_or_repeated_probe_reads_are_rejected(self):
        for counts in ({0: 3, 2: 1, 4: 3}, {0: 3, 2: 5, 4: 3},
                       {0: 2, 2: 4, 4: 3}, {0: 3, 2: 4, 4: 4}):
            with self.subTest(counts=counts), self.assertRaisesRegex(ValueError, "revision read count"):
                self._adc5_28_accept(self._adc5_multi_trace(revision_counts=counts))

    def test_adc5_28_revision_reference_bytes_and_transport_failure_are_not_ignored(self):
        for data in ((0, 0), (5, 3), (3, 4)):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "revision data/order"):
                self._adc5_28_accept(self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3},
                                                           revision_data=data))
        valid = self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3})
        failed = self._adc5_multi_change_once(valid, "addr 0xe600908 value 0x1", "addr 0xe600908 value 0x2")
        with self.assertRaises(ValueError):
            self._adc5_28_accept(failed)

    def test_adc5_28_revision_after_first_configuration_read_is_not_probe(self):
        raw = self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3}, revision_after_read=True)
        # The old profile did not constrain revision order. The new contract
        # must reject even the interval before the first configuration write.
        serial = consumer.validate_adc5_multi_log(self._adc5_multi_serial())
        consumer.validate_adc5_multi_trace(Path("unused-old-trace"), serial, snapshot=raw.encode())
        with self.assertRaisesRegex(ValueError, "revision data/order"):
            self._adc5_28_accept(raw)

    def test_adc5_28_inventory_does_not_expand_the_seventeen_channel_conversion_scope(self):
        raw = self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3},
                                     non_selected="irq", non_selected_channel=0x83)
        with self.assertRaisesRegex(ValueError, "fixed 17-channel DT"):
            self._adc5_28_accept(raw)
        valid = self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3}, non_selected="poll")
        result = self._adc5_28_accept(valid)
        self.assertEqual(result["selected_status1_poll_transactions"], 0)
        self.assertEqual(result["non_selected_status1_poll_transactions"], 1)
        self.assertFalse(result["non_selected_adc5_conversions"][0]["qualified_as_selected_reference"])

    def test_adc5_28_full_profile_shares_one_immutable_trace_across_all_domains(self):
        raw = ("\n".join(self._combined_llcc_trace().splitlines()[:-1]) + "\n" +
               self._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3})).encode()
        with mock.patch.object(consumer, "read_pdc_trace", return_value=(
                raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))) as reads:
            result = consumer.validate_profile_run(self._adc5_28_serial(), consumer.ADC5_28_PROFILE,
                                                   Path("unused-28-trace"))
        self.assertEqual(reads.call_count, 1)
        self.assertEqual((result["checks"], result["pdc_checks"], result["llcc_checks"]), (184, 5, 5))
        self.assertEqual(result["adc5_multi_events"]["checks"], 30)
        self.assertEqual(result["adc5_28_inventory"]["metadata_records"], 32)
        for domain in ("pdc_mmio", "llcc_mmio", "adc5_multi_event_trace", "adc5_28_probe_trace"):
            self.assertEqual(result[domain]["trace"]["sha256"], consumer.sha(raw))
        self.assertNotIn("declaration_probe", result["adc5_multi_event_trace"])

    def test_adc5_28_profile_and_inventory_markers_cannot_be_mixed(self):
        with self.assertRaisesRegex(ValueError, "marker/profile"):
            consumer.validate_profile_run(self._adc5_28_serial(), consumer.ADC5_MULTI_PROFILE)
        with self.assertRaisesRegex(ValueError, "marker/profile"):
            consumer.validate_profile_run(self._adc5_multi_serial(), consumer.ADC5_28_PROFILE)

    def test_adc5_28_only_removes_exact_added_properties_from_comparison_copy(self):
        declarations = consumer.load("adc5_28_test_declarations", consumer.HERE / "adc5_dt_declarations.py")
        nodes = {"/unrelated": {"unchanged-by-normalizer": b"\x12\x34"}}
        for sid, selector, _, label in consumer.ADC5_28_CHANNELS:
            nodes[f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100/channel@{selector:x}"] = {
                "reg": struct.pack(">I", selector), "label": label.encode() + b"\0"}
        nodes.update(declarations.added_nodes())
        original = copy.deepcopy(nodes)
        compared, contract = consumer.adc5_28_comparison_nodes(nodes)
        self.assertEqual(nodes, original)
        self.assertEqual(compared, {key: value for key, value in nodes.items() if key not in declarations.added_nodes()})
        self.assertEqual(contract["counts_by_sid"], {0: 8, 2: 13, 4: 7})
        parent = "/soc@0/spmi@c440000/pmic@2/adc@3100"
        cases = []
        bad = copy.deepcopy(nodes); bad[parent + "/channel@4b"]["qcom,hw-settle-time"] = struct.pack(">I", 100); cases.append(bad)
        bad = copy.deepcopy(nodes); bad[parent + "/channel@4b"].pop("qcom,ratiometric"); cases.append(bad)
        bad = copy.deepcopy(nodes); bad[parent + "/channel@7"]["qcom,decimation"] = struct.pack(">I", 512); cases.append(bad)
        bad = copy.deepcopy(nodes); del bad[parent + "/channel@99"]; cases.append(bad)
        bad = copy.deepcopy(nodes); bad[parent + "/extra"] = {}; cases.append(bad)
        for index, bad in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                consumer.adc5_28_comparison_nodes(bad)

    def test_adc5_28_machine_is_unchanged_and_build_flag_is_exclusive(self):
        common = {"pdc_trace": Path("trace")}
        self.assertEqual(consumer.command(Path("qemu"), Path("inputs"), profile=consumer.ADC5_28_PROFILE, **common),
                         consumer.command(Path("qemu"), Path("inputs"), profile=consumer.ADC5_MULTI_PROFILE, **common))
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(consumer.subprocess, "run", side_effect=AssertionError("must not compile or launch")):
            args = SimpleNamespace(output=Path(directory) / "out", component_only=False,
                                   adc5_multi_events=True, adc5_28_multi_events=True)
            with self.assertRaisesRegex(ValueError, "exclusive"):
                consumer.build(args)



    def test_adc5_28_c_init_inventory_matches_python_and_declarations(self):
        c_src = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_text(encoding="utf-8")
        block = re.search(
            r"adc5_inventory_channels\[\]\s*=\s*\{(.*?)\};",
            c_src,
            re.S,
        )
        self.assertIsNotNone(block)
        parsed = [
            (int(sid, 0), int(sel, 0), kind, label)
            for sid, sel, kind, label in re.findall(
                r'\{\s*(\d+)\s*,\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\}',
                block.group(1),
            )
        ]
        self.assertEqual(tuple(parsed), consumer.ADC5_28_CHANNELS)
        declarations = consumer.load("adc5_28_cross_check", consumer.HERE / "adc5_dt_declarations.py")
        decl_pairs = {(sid, ch) for sid, chans in declarations.OLD_CHANNELS.items() for ch in chans}
        decl_pairs |= {(row[0], row[1]) for row in declarations.ADDITIONS}
        self.assertEqual({(sid, sel) for sid, sel, _, _ in parsed}, decl_pairs)

    def test_adc5_28_run_guest_verifies_adc5_declarations_helper_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts = root / "artifacts"
            artifacts.mkdir()
            (artifacts / "build.json").write_text(json.dumps({
                "build_completed": True,
                "profile": consumer.ADC5_28_PROFILE,
                "inputs": {
                    "adc5_declarations_helper": {"path": "fake", "bytes": 1, "sha256": "0" * 64},
                },
                "artifacts": {},
            }))
            args = SimpleNamespace(output=root / "run", artifacts=artifacts,
                                   qemu=root / "qemu", qemu_source=root / "qemu-src",
                                   diagnostics=False, timeout=5)
            with self.assertRaisesRegex(ValueError, "adc5_dt_declarations.py"):
                consumer.run_guest(args)


if __name__ == "__main__":
    unittest.main()
