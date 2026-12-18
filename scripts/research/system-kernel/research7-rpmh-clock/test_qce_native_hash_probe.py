#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Authored serial-format fixtures only; no AF_ALG, module, guest or probe run."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import qce_native_hash_probe as probe

MARKER = b"TB371FC_QCE_NATIVE_HASH_V1 "
VECTORS = (
    ("sha256-qce", 0, 3,
     "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    ("hmac-sha256-qce", 4, 28,
     "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
    ("hmac-sha256-qce", 131, 54,
     "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
)


def fields(record, **values):
    return {"record": record, **{key: str(value) for key, value in values.items()}}


def fixture():
    rows = [
        fields("start", parent_pid=41, cases=3, required_outer_qemu_timeout_seconds=600,
               local_deadline_enforced=0),
        fields("worker", pid=42, parent_pid=41),
        fields("phase", stage="identity"),
        fields("module", name="qcrypto", state="live", driver="qcrypto",
               device="1dfa000.crypto", of="/soc@0/crypto@1dfa000"),
    ]
    for index, (driver, _, _, _) in enumerate(VECTORS[:2]):
        rows.append(fields("algorithm", index=index, driver=driver,
                           name="sha256" if index == 0 else "hmac(sha256)",
                           module="qcrypto", type="ahash", async_=1,
                           digest_bytes=32, block_bytes=64))
        rows[-1]["async"] = rows[-1].pop("async_")
    now = 1000
    for index, (driver, key_bytes, size, digest) in enumerate(VECTORS):
        rows.append(fields("case", index=index, driver=driver, key_bytes=key_bytes,
                           message_bytes=size, salg_feature=4096, salg_mask=4096,
                           send_flags=0))
        operations = [("socket", 5), ("bind", 0)]
        if key_bytes:
            operations.append(("setkey", 0))
        operations += [("accept", 6), ("send", size), ("recv", 32),
                       ("close_operation", 0), ("close_transform", 0)]
        for stage, result in operations:
            rows.append(fields("syscall_begin", case=index, stage=stage, at_ns=now))
            rows.append(fields("syscall_end", case=index, stage=stage, rc=result,
                               errno=0, elapsed_ns=100))
            now += 200
            if stage == "recv":
                rows.append(fields("digest", case=index, actual=digest,
                                   expected=digest, match=1))
    rows += [
        fields("worker_end", exit_code=0),
        fields("process", pid=42, wait_result=42, wait_status=0, exited=1,
               exit_code=0, signal=0, wait_eintr_retries=0),
        fields("end", exit_code=0),
    ]
    return rows


def encode(rows, *, crlf=False, prefix=False):
    newline = b"\r\n" if crlf else b"\n"
    output = [b"unrelated kernel line" + newline]
    for row in rows:
        payload = " ".join(key + "=" + value for key, value in row.items()).encode("ascii")
        output.append((b"[   12.123456] " if prefix else b"") + MARKER + payload + newline)
    return b"".join(output)


def row_index(rows, record, **values):
    return next(i for i, row in enumerate(rows) if row["record"] == record and
                all(row.get(key) == str(value) for key, value in values.items()))


class NativeQceProbeRecordTests(unittest.TestCase):
    def rejected(self, rows):
        report = probe.inspect_probe(encode(rows))
        self.assertIs(report["verification_completed"], False)
        self.assertIs(report["userspace_vectors_completed"], False)
        self.assertIs(report["worker_reaped_success"], False)
        self.assertIsInstance(report["error"], str)
        return report

    def test_complete_three_vectors_require_full_records_and_wait4(self):
        raw = encode(fixture())
        report = probe.inspect_probe(raw)
        self.assertIs(report["verification_completed"], True)
        self.assertEqual(len(report["records"]), 61)
        self.assertEqual(report["records"][3]["fields"]["of"],
                         "/soc@0/crypto@1dfa000")
        self.assertEqual(len(report["syscalls"]), 23)
        self.assertEqual([case["digest"] for case in report["cases"]],
                         [row[3] for row in VECTORS])
        self.assertEqual(report["worker"], {
            "parent_pid": 41, "pid": 42, "wait_status": 0, "exit_code": 0,
            "waited_and_reaped": True, "wait_eintr_retries": 0})
        self.assertEqual(report["serial"], probe.identity(raw))
        for key in ("physical_hardware_tested", "full_dt_qualified",
                    "qemu_dma_trace_verified", "qemu_irq_delivery_verified",
                    "signed_module_bytes_independently_verified",
                    "parent_process_exit_observed", "external_manifest_linked",
                    "local_deadline_enforced"):
            self.assertIs(report[key], False)

    def test_exact_driver_only_bind_contract_has_no_generic_fallback(self):
        for changes in (
                {"driver": "sha256"}, {"driver": "sha256-generic"},
                {"salg_feature": "0"}, {"salg_mask": "0"},
                {"send_flags": "32768"}, {"message_bytes": "0"}):
            rows = fixture()
            rows[row_index(rows, "case", index=0)].update(changes)
            with self.subTest(changes=changes):
                self.rejected(rows)

    def test_module_of_and_both_registered_driver_records_are_required(self):
        for record, selector, key, value in (
                ("module", {}, "name", "sha256_generic"),
                ("module", {}, "state", "coming"),
                ("module", {}, "driver", "other"),
                ("module", {}, "of", "/soc@0/crypto@0"),
                ("algorithm", {"index": 1}, "driver", "hmac-sha256-generic"),
                ("algorithm", {"index": 0}, "module", "kernel"),
                ("algorithm", {"index": 0}, "type", "shash"),
                ("algorithm", {"index": 0}, "async", "0"),
                ("algorithm", {"index": 0}, "digest_bytes", "64")):
            rows = fixture()
            rows[row_index(rows, record, **selector)][key] = value
            with self.subTest(record=record, key=key):
                self.rejected(rows)
        rows = fixture()
        del rows[row_index(rows, "algorithm", index=1)]
        self.rejected(rows)

    def test_real_syscall_error_short_io_and_fd_alias_cannot_complete(self):
        for case, stage, changes in (
                (0, "socket", {"rc": "-2", "errno": "2"}),
                (1, "setkey", {"rc": "-22", "errno": "22"}),
                (2, "send", {"rc": "53"}),
                (0, "recv", {"rc": "31"}),
                (0, "recv", {"errno": "4"}),
                (0, "accept", {"rc": "5"}),
                (1, "close_transform", {"rc": "-4", "errno": "4"})):
            rows = fixture()
            rows[row_index(rows, "syscall_end", case=case, stage=stage)].update(changes)
            with self.subTest(case=case, stage=stage):
                self.rejected(rows)

    def test_complete_digest_is_independently_compared_not_only_match_flag(self):
        for changes in ({"actual": "0" * 64}, {"expected": "0" * 64},
                        {"actual": VECTORS[0][3][:-2]}, {"match": "0"},
                        {"actual": VECTORS[0][3].upper()}):
            rows = fixture()
            rows[row_index(rows, "digest", case=0)].update(changes)
            with self.subTest(changes=changes):
                self.rejected(rows)

    def test_process_conclusion_requires_matching_actual_child_wait_status(self):
        for changes in ({"pid": "43"}, {"wait_result": "-4"},
                        {"wait_status": "256"}, {"exit_code": "1"},
                        {"exited": "0", "signal": "9", "exit_code": "-1", "wait_status": "9"}):
            rows = fixture()
            rows[row_index(rows, "process")].update(changes)
            with self.subTest(changes=changes):
                self.rejected(rows)
        for kind in ("worker_end", "process", "end"):
            rows = fixture()
            del rows[row_index(rows, kind)]
            self.rejected(rows)
        rows = fixture()
        rows[1]["pid"] = "41"
        self.rejected(rows)
        # Child worker created via clone() in the same PID namespace cannot be PID 1.
        rows = fixture()
        rows[row_index(rows, "worker")]["pid"] = "1"
        rows[row_index(rows, "process")].update({"pid": "1", "wait_result": "1"})
        self.rejected(rows)
        # Parent itself may be PID 1 when child worker has PID >= 2.
        rows = fixture()
        rows[row_index(rows, "start")]["parent_pid"] = "1"
        rows[row_index(rows, "worker")].update({"pid": "2", "parent_pid": "1"})
        rows[row_index(rows, "process")].update({"pid": "2", "wait_result": "2"})
        pid1_report = probe.inspect_probe(encode(rows))
        self.assertIs(pid1_report["verification_completed"], True)
        self.assertIs(pid1_report["worker_reaped_success"], True)
        self.assertEqual(pid1_report["worker"]["parent_pid"], 1)
        self.assertEqual(pid1_report["worker"]["pid"], 2)

    def test_syscall_order_duplicates_and_second_invocation_are_rejected(self):
        rows = fixture()
        send = row_index(rows, "syscall_begin", case=0, stage="send")
        rows[send], rows[send + 1] = rows[send + 1], rows[send]
        self.rejected(rows)
        rows = fixture()
        rows.insert(8, copy.deepcopy(rows[8]))
        self.rejected(rows)
        self.rejected(fixture() + fixture())

    def test_failure_errno_and_incomplete_blocking_stage_remain_observations(self):
        rows = fixture()
        index = row_index(rows, "syscall_begin", case=2, stage="setkey")
        waiting = probe.inspect_probe(encode(rows[:index + 1]))
        self.assertFalse(waiting["verification_completed"])
        self.assertEqual(waiting["records"][-1]["fields"],
                         rows[index])
        self.assertFalse(waiting["local_deadline_enforced"])
        rows = rows[:index + 1] + [
            fields("syscall_end", case=2, stage="setkey", rc=-5, errno=5, elapsed_ns=20),
            fields("failure", stage="setkey", rc=-5, errno=5),
            fields("cleanup", role="transform", rc=0, errno=0),
            fields("worker_end", exit_code=1),
            fields("process", pid=42, wait_result=42, wait_status=256, exited=1,
                   exit_code=1, signal=0, wait_eintr_retries=0),
            fields("end", exit_code=1),
        ]
        report = self.rejected(rows)
        self.assertEqual(report["declared_failures"][0]["fields"],
                         fields("failure", stage="setkey", rc=-5, errno=5))

    def test_printk_prefix_crlf_and_physical_line_identity(self):
        raw = encode(fixture(), prefix=True, crlf=True)
        report = probe.inspect_probe(raw)
        self.assertTrue(report["verification_completed"])
        self.assertEqual(report["records"][0]["physical_line"], 2)
        payload = raw.split(b"\r\n")[1].split(MARKER)[1]
        self.assertEqual(report["records"][0]["payload"], probe.identity(payload))
        self.assertFalse(probe.inspect_probe(
            raw.replace(b"[   12.123456] ", b"unknown-prefix ", 1))["verification_completed"])

    def test_canonical_numbers_and_monotonic_intervals_are_required(self):
        for key, value in (("at_ns", "01000"), ("at_ns", "-1"),
                           ("at_ns", str(1 << 64))):
            rows = fixture()
            rows[row_index(rows, "syscall_begin", case=0, stage="socket")][key] = value
            self.rejected(rows)
        rows = fixture()
        rows[row_index(rows, "syscall_end", case=0, stage="socket")]["elapsed_ns"] = "300"
        self.rejected(rows)
        rows = fixture()
        rows[row_index(rows, "process")]["wait_eintr_retries"] = "-1"
        self.rejected(rows)

    def test_record_format_and_size_limits_fail_closed(self):
        raw = encode(fixture())
        of_value = b"of=/soc@0/crypto@1dfa000"
        for suffix in (b" ", b"|", b"\x00", b"\xff"):
            with self.subTest(of_suffix=suffix), self.assertRaises(ValueError):
                probe.read_records(raw.replace(of_value, of_value + suffix, 1))
        invalid = (
            raw[:-1], raw + b"x" * probe.MAX_SERIAL,
            raw.replace(b"record=start", b"record=start record=start", 1),
            raw.replace(b"record=start", b"record=start unknown=x", 1),
            raw.replace(MARKER, b"prefix " + MARKER, 1),
            raw.replace(b"record=start", b"record=" + b"x" * 1024, 1),
        )
        for item in invalid:
            with self.subTest(bytes=len(item)):
                self.assertFalse(probe.inspect_probe(item)["verification_completed"])
        with self.assertRaises(ValueError):
            probe.read_records(encode(fixture() * 3))

    def test_cli_only_reads_and_requires_final_unchanged_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "serial.log"
            path.write_bytes(encode(fixture()))
            output = io.StringIO()
            with mock.patch("subprocess.run", side_effect=AssertionError("no process")), \
                 mock.patch("subprocess.Popen", side_effect=AssertionError("no process")), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(probe.main(["--serial", str(path)]), 0)
            report = json.loads(output.getvalue())
            self.assertTrue(report["retained_serial_bytes_verified"])
            self.assertFalse(report["external_manifest_linked"])
            original = probe.read_snapshot
            calls = []
            def changed_second_read(candidate):
                data = original(candidate)
                calls.append(candidate)
                return data if len(calls) == 1 else data + b"changed\n"
            output = io.StringIO()
            with mock.patch.object(probe, "read_snapshot", side_effect=changed_second_read), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(probe.main(["--serial", str(path)]), 1)
            report = json.loads(output.getvalue())
            self.assertFalse(report["verification_completed"])
            self.assertFalse(report["retained_serial_bytes_verified"])
            self.assertNotIn("worker", report)

    def test_snapshot_does_not_follow_symlink_or_overwrite_input_as_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "serial.log"
            raw = encode(fixture())
            path.write_bytes(raw)
            link = root / "alias"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                probe.read_snapshot(link)
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(FileExistsError):
                probe.main(["--serial", str(path), "--output", str(path)])
            self.assertEqual(path.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
