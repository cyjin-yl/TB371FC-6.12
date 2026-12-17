#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic tests for the offline stock pen reviewer; not device captures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from review_stock_tb371fc_pen import FW, LOG_LIMIT, SHA256, review

START = [
    ("update_firmware_request", f"filename is {FW}"),
    ("nvt_update_firmware", "Update firmware success! <201002 us>"),
    ("nvt_get_fw_info",
     "fw_ver=0x1A, fw_type=0x01, PID=0x6068, ABS_X_MAX=1840, ABS_Y_MAX=2944"),
]
ENTER = [("nvt_check_stylus_state", "Enter PEN mode")]
READY = ("nvt_support_pen_store", "The pen is ready!")
CHARGING = ("nvt_support_pen_store", "The pen is chargering!")
LEAVE = ("nvt_check_stylus_state", "Leave PEN mode")


def request(generation):
    return "nvt_support_pen_store", f"support pen state 1, {generation}!"


def ack(generation, enabled=1):
    return "nvt_support_pen_set", f"send Cmd 0x7B 0x0{enabled} 0x0{generation} success, tried 0 times"


def trace(rows):
    # Both native dmesg timestamp prefixes and a level-prefixed export.
    return "\n".join(f"<6>[ {n}.000123] [NVT-ts] {f} 123: {m}"
                     for n, (f, m) in enumerate(rows))


class Review(unittest.TestCase):
    def test_both_generations_and_lift(self):
        for generation in (0, 1):
            with self.subTest(generation=generation):
                rows = [*START, request(generation), READY, ack(generation), *ENTER, LEAVE]
                self.assertEqual(review(trace(rows)), (generation, "matched_stock_sequence"))

    def test_matching_dcs_and_correct_hash_are_not_an_ack(self):
        ready = [*START, request(1), READY]
        for suffix in ([], ENTER, [ack(0), *ENTER],
                       [ack(0, enabled=0), *ENTER],
                       [("nvt_support_pen_set", "send Cmd 0x7B 0x01 0x01 failed, buf[1]=0x7B"), *ENTER]):
            with self.subTest(suffix=suffix):
                self.assertIsNone(review(trace(ready + suffix))[0])

    def test_explicit_request_must_be_ready_and_causally_before_ack(self):
        for ordered in ([ack(1), request(1), READY],
                        [request(1), CHARGING, ack(1)], [ack(1)],
                        [request(1), READY, *ENTER, ack(1)]):
            with self.subTest(ordered=ordered):
                self.assertIsNone(review(trace([*START, *ordered]))[0])
        rows = [*START, request(1), READY, ack(1), ("nvt_check_stylus_state", "Detect stylus mode")]
        self.assertEqual(review(trace(rows)), (None, "no_enter_mode_after_ack"))

    def test_contradiction_cannot_be_hidden_by_latest_success(self):
        rows = [*START, request(0), READY, ack(0), *ENTER, request(1), READY, ack(1), *ENTER]
        self.assertEqual(review(trace(rows)), (None, "conflicting_generation_requests"))

    def test_do_not_carry_active_state_across_reset_or_bad_identity(self):
        old = [*START, request(1), READY, ack(1), *ENTER]
        for reset in (("nvt_ts_work_func", "Recover for fw reset, FD"),
                      ("nvt_ts_suspend", "start"), ("nvt_ts_resume", "start"), START[0],
                      ("update_firmware_request", "filename is novatek_ts_fw_boe_6.bin"),
                      ("nvt_get_fw_info", "fw_ver=0x18, fw_type=0x01, PID=0x6068"),
                      ("nvt_update_firmware", "Download Firmware failed. (-1)")):
            with self.subTest(reset=reset):
                self.assertIsNone(review(trace([*old, reset, *ENTER]))[0])

    def test_wrong_module_or_reordered_logs_cannot_select_generation(self):
        data = trace([*START, request(1), READY, ack(1), *ENTER])
        self.assertIsNone(review(data.replace("NVT-ts", "another-driver"))[0])
        self.assertEqual(review("\n".join(reversed(data.splitlines()))),
                         (None, "nonmonotonic_stock_trace"))

    def test_cli_requires_identity_and_explicit_attestation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.log"
            path.write_text(trace([*START, request(1), READY, ack(1), *ENTER]) +
                            "\nnot provenance: private-sample-marker")
            cmd = [sys.executable, "-B"] + (["-O"] if sys.flags.optimize else [])
            cmd += [str(Path(__file__).with_name("review_stock_tb371fc_pen.py")), str(path)]
            identity = ["--model", "TB371FC", "--firmware-sha256"]
            attest = ["--attest-stock-test"]

            def check(extra, code, candidate, reason):
                result = subprocess.run([*cmd, *extra], text=True, capture_output=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertFalse(result.stderr)
                self.assertNotIn("private-sample-marker", result.stdout)
                self.assertEqual(json.loads(result.stdout), {
                    "decision": "candidate_for_manual_review" if code == 0 else "passive_only",
                    "candidate_generation": candidate,
                    "reason": reason,
                })

            check([*identity, SHA256], 2, None, "no_stock_test_attestation")
            check([*identity, "0" * 64, *attest], 2, None, "stock_identity_mismatch")
            check([*identity, SHA256, *attest], 0, 1, "matched_stock_sequence")
            path.write_bytes(b"\xff")
            check([*identity, SHA256, *attest], 2, None, "unreadable_or_oversized_trace")
            with path.open("wb") as stream:
                stream.truncate(LOG_LIMIT + 1)
            check([*identity, SHA256, *attest], 2, None, "unreadable_or_oversized_trace")


if __name__ == "__main__":
    unittest.main()
