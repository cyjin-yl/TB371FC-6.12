#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Receipt/input negatives and real small-child cleanup, never a kernel build."""
from __future__ import annotations
import copy
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import select
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import build_rpmh_hwen_candidate as candidate
import hwen_recipe_support as support

HERE = Path(__file__).resolve().parent
PATHS = json.loads((HERE / "hwen-module-paths.json").read_bytes())
if hashlib.sha256((HERE / "hwen-module-paths.json").read_bytes()).hexdigest() != candidate.MODULE_PATHS_SHA:
    raise ValueError("test cohort differs from the qualified 84-module manifest")

def positive_receipts():
    payload = {"bytes": 17, "sha256": "a" * 64}
    cert = {"bytes": 99, "sha256": "b" * 64}
    artifacts = {name: dict(payload) for name in candidate.ARTIFACTS}
    artifacts["board.dtb"] = candidate.DTB_ID.copy()
    artifacts["kernel.config"] = {"bytes": 223595, "sha256": candidate.CONFIG_SHA}
    artifacts["signing-cert.der"] = cert.copy()
    modules = {candidate.PREFIX + path: dict(payload) for path in PATHS}
    record = {
        "schema": candidate.SCHEMA, "construction_profile": candidate.PROFILE,
        "complete": True, "passed": True, "kernel_release": candidate.RELEASE,
        "module_count": 84, "candidate_config": artifacts["kernel.config"],
        "candidate_source_delta": sorted([*candidate.CHANGED, candidate.DTS_REL]),
        "baseline_source_inventory": {"sha256": candidate.BASE_INVENTORY_SHA},
        "baseline_build": {"sha256": candidate.BASE_RECEIPT_SHA},
        "source_inputs_reverified": True,
        "old_objects_copied": False, "old_private_key_copied": False, "private_key_read": False,
        "guest_executed": False, "runtime_signature_enforcement_verified": False,
        "runtime_board_model_dtb_replaced": False,
        "diagnostic_dtb_role": "diagnostic-only-not-native-board-model",
        "commands": [{"name": name, "child_started": True, "child_reaped": True, "exit_code": 0}
                     for name in candidate.EXPECTED_PHASES],
        "artifacts": artifacts,
        "module_metadata": {name: {"installed": dict(payload)} for name in candidate.METADATA},
        "new_signing_certificate": cert.copy(), "public_certificate_found_in_image": True,
        "modules": modules, "expected_module_paths": list(PATHS), "ktz_regulator_import_verified": True,
        "copy_isolation": {"all_inventory_entries_have_distinct_input_inodes": True},
    }
    signatures = {
        "passed": True, "input_snapshot_stable": True, "private_key_accessed": False,
        "module_count": 84, "public_certificate": {"der_sha256": cert["sha256"]},
        "modules": [{"path": "lib/modules/" + candidate.RELEASE + "/" + path, **payload,
                     "passed": True, "verified_content_matches": True,
                     "verified_signer_der_sha256": cert["sha256"]} for path in PATHS],
    }
    abi = {
        "passed": True, "input_snapshot_stable": True, "module_count": 84,
        "kernel_release": candidate.RELEASE, "module_symvers": artifacts["Module.symvers"],
        "modules": [{"path": path, **payload, "imported_symbol_crcs_match": True,
                     "debug_info_stripped": True} for path in PATHS],
    }
    return record, signatures, abi

class InputAndReceiptTests(unittest.TestCase):
    def test_exact_output_roots_and_outside_paths(self):
        name = "r7-rpmh-clock-display-hwen-check"
        for root in (Path("/work"), Path("/build-hwen-91bf")):
            self.assertEqual(candidate.output_parent(root / name), root)
        for path in (Path("/tmp") / name, Path("/work/nested") / name,
                     Path("/build-hwen-91bf/nested") / name, Path(name),
                     Path("/work") / "wrong-profile", Path("/work/alias/..") / name):
            with self.subTest(path=str(path)):
                with self.assertRaises(ValueError): candidate.output_parent(path)

    def test_existing_destination_and_real_symlink_alias_are_rejected(self):
        # Tiny negative fixtures only; neither path is used for a construction.
        fd, name = tempfile.mkstemp(prefix="r7-rpmh-clock-display-hwen-location-", dir="/work")
        os.close(fd)
        existing = Path(name)
        alias = existing.with_name(existing.name + "-alias")
        alias.symlink_to(existing)
        for path in (existing, alias):
            with self.assertRaisesRegex(ValueError, "fresh ordinary"):
                candidate.validate_output_location(path)
        root = Path(tempfile.mkdtemp(prefix="hwen-parent-canonical-"))
        (root / "real").mkdir(); (root / "alias").symlink_to(root / "real", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "canonical"):
            candidate.canonical_dir(root / "alias")
        print("retained path-negative fixtures:", existing, alias, root)

    def test_positive_contract_is_not_a_build(self):
        self.assertEqual(candidate.validate_evidence(*positive_receipts()), PATHS)

    def test_old_or_incomplete_profiles_are_rejected(self):
        for field, value in [("schema", "tb371fc-backlight-hwen-source-delta-v1"),
                             ("construction_profile", "r7-native-display-v1"),
                             ("complete", False), ("passed", False)]:
            with self.subTest(field=field):
                r, s, a = positive_receipts(); r[field] = value
                with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)

    def test_exit_failure_missing_reap_and_boolean_exit_are_rejected(self):
        for field, value in [("exit_code", 7), ("exit_code", False),
                             ("child_reaped", False), ("child_started", False),
                             ("error", "output truncated")]:
            with self.subTest(field=field, value=value):
                r, s, a = positive_receipts(); r["commands"][9][field] = value
                with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)
        r, s, a = positive_receipts(); r["commands"].pop()
        with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)

    def test_ancestry_config_and_dt_are_bound(self):
        for key in ("baseline_build", "baseline_source_inventory", "candidate_config"):
            with self.subTest(key=key):
                r, s, a = positive_receipts(); r[key] = {"sha256": "0"*64}
                with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)
        r, s, a = positive_receipts(); r["artifacts"]["board.dtb"] = {"bytes": 126965, "sha256": "0"*64}
        with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)

    def test_new_public_cert_and_per_module_signature_binding(self):
        for mutation in ("old-cert", "different-signer", "different-payload", "foreign-namespace",
                         "unverified-content", "missing-image-cert", "private-key-read"):
            with self.subTest(mutation=mutation):
                r, s, a = positive_receipts()
                if mutation == "old-cert":
                    r["artifacts"]["signing-cert.der"]["sha256"] = candidate.OLD_CERT_SHA
                    r["new_signing_certificate"]["sha256"] = candidate.OLD_CERT_SHA
                elif mutation == "different-signer": s["modules"][0]["verified_signer_der_sha256"] = "c"*64
                elif mutation == "different-payload": s["modules"][0]["bytes"] += 1
                elif mutation == "foreign-namespace": s["modules"][0]["path"] = "foreign/" + s["modules"][0]["path"]
                elif mutation == "unverified-content": s["modules"][0]["verified_content_matches"] = False
                elif mutation == "missing-image-cert": r["public_certificate_found_in_image"] = False
                else: s["private_key_accessed"] = True
                with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)

    def test_abi_and_exact_module_cohort_are_bound(self):
        r, s, a = positive_receipts(); a["modules"][0]["imported_symbol_crcs_match"] = False
        with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)
        r, s, a = positive_receipts(); a["modules"][0]["sha256"] = "c"*64
        with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)
        r, s, a = positive_receipts()
        old = PATHS[0]; new = "kernel/foreign-but-consistent.ko"
        r["modules"][candidate.PREFIX + new] = r["modules"].pop(candidate.PREFIX + old)
        r["expected_module_paths"] = sorted([new, *PATHS[1:]])
        s["modules"][0]["path"] = "lib/modules/" + candidate.RELEASE + "/" + new
        a["modules"][0]["path"] = new
        with self.assertRaisesRegex(ValueError, "pinned 84-module"): candidate.validate_evidence(r, s, a)

    def test_no_runtime_claim_or_unbound_copy_import(self):
        for key, value in [("guest_executed", True), ("private_key_read", True),
                           ("runtime_board_model_dtb_replaced", True),
                           ("source_inputs_reverified", False),
                           ("ktz_regulator_import_verified", False)]:
            with self.subTest(key=key):
                r, s, a = positive_receipts(); r[key] = value
                with self.assertRaises(ValueError): candidate.validate_evidence(r, s, a)

    def test_exact_three_file_delta(self):
        original = {
            "drivers/video/backlight/tb371fc-ktz8866.c": candidate.file_row(candidate.BASE_DRIVER),
            "drivers/video/backlight/Kconfig": candidate.file_row(candidate.BASE_KCONFIG),
            "untouched/source.c": {"type": "file", "executable": False, "bytes": 3, "sha256": "d"*64},
        }
        wanted = candidate.expected_inventory(original)
        self.assertEqual(candidate.check_inventory_delta(original, wanted),
                         sorted([*candidate.CHANGED, candidate.DTS_REL]))
        for mode in ("extra", "unrelated-change", "missing", "wrong-patch"):
            with self.subTest(mode=mode):
                changed = copy.deepcopy(wanted)
                if mode == "extra": changed["extra"] = {"type": "directory"}
                elif mode == "unrelated-change": changed["untouched/source.c"]["bytes"] += 1
                elif mode == "missing": changed.pop("untouched/source.c")
                else: changed[candidate.DTS_REL]["sha256"] = "0"*64
                with self.assertRaises(ValueError): candidate.check_inventory_delta(original, changed)

    def test_copy_inode_alias_and_ns_integer_preservation(self):
        root = Path(tempfile.mkdtemp(prefix="hwen-copy-contract-"))
        source, good, bad = (root / name for name in ("source", "good", "bad"))
        for p in (source, good, bad): p.mkdir()
        (source / "file").write_bytes(b"abc"); (good / "file").write_bytes(b"abc")
        os.link(source / "file", bad / "file")
        inv = {"file": {"type": "file", "executable": False, **support.identity(source / "file")}}
        self.assertTrue(support.isolated_copy(source, good, inv)["all_inventory_entries_have_distinct_input_inodes"])
        with self.assertRaises(ValueError): support.isolated_copy(source, bad, inv)
        p = root / "nanoseconds.json"
        wanted = 1796008322540690102
        support.save(p, {"mtime_ns": wanted, "ctime_ns": wanted + 1})
        observed = support.read_json(p)
        self.assertIs(type(observed["mtime_ns"]), int)
        self.assertEqual(observed, {"mtime_ns": wanted, "ctime_ns": wanted + 1})

class RealChildTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="hwen-owned-child-"))
        self.record = {"complete": False, "passed": False, "commands": []}
        self.runner = support.Runner(self.work, self.record, echo=False)

    def check_reaped(self):
        row = self.record["commands"][-1]
        self.assertTrue(row["child_started"]); self.assertTrue(row["child_reaped"])
        self.assertIs(type(row["exit_code"]), int)
        with self.assertRaises(ChildProcessError): os.waitpid(row["pid"], os.WNOHANG)
        saved = support.read_json(self.work / "build-result.json")
        self.assertEqual(saved["commands"], self.record["commands"])
        self.assertFalse(saved["complete"]); self.assertFalse(saved["passed"])
        return row

    def test_success_and_actual_exit(self):
        self.runner.run("success", [sys.executable, "-c", "print('owned child')"], timeout=5)
        self.assertEqual(self.check_reaped()["exit_code"], 0)
        with self.assertRaisesRegex(ValueError, "failed"):
            self.runner.run("nonzero", [sys.executable, "-c", "raise SystemExit(7)"], timeout=5)
        self.assertEqual(self.check_reaped()["exit_code"], 7)

    def test_spawn_failure_is_not_fabricated_reap(self):
        with self.assertRaises(FileNotFoundError):
            self.runner.run("missing", [str(self.work / "absent-executable")], timeout=5)
        row = support.read_json(self.work / "build-result.json")["commands"][-1]
        self.assertFalse(row["child_started"]); self.assertFalse(row["child_reaped"])
        self.assertIsNone(row["exit_code"]); self.assertIn("error", row)

    def test_log_limit_stops_and_reaps(self):
        with self.assertRaisesRegex(ValueError, "log limit"):
            self.runner.run("overflow", [sys.executable, "-c", "import os,time;os.write(1,b'x'*1000);time.sleep(5)"],
                            timeout=5, limit=9)
        row = self.check_reaped()
        self.assertEqual(row["log"]["bytes"], 9); self.assertIn("error", row)
        self.assertTrue(row["termination_requested"])

    def test_timeout_stops_and_reaps(self):
        with self.assertRaises(Exception):
            self.runner.run("timeout", [sys.executable, "-c", "import time;time.sleep(5)"],
                            timeout=0.05)
        row = self.check_reaped()
        self.assertTrue(row["termination_requested"]); self.assertIn("TimeoutExpired", row["error"])

    def test_cancel_during_child_stops_and_reaps(self):
        timer = threading.Timer(0.05, lambda: setattr(self.runner, "cancelled", signal.SIGTERM))
        timer.start()
        try:
            with self.assertRaises(InterruptedError):
                self.runner.run("cancel", [sys.executable, "-c", "import time;time.sleep(5)"], timeout=5)
        finally:
            timer.join()
        self.assertTrue(self.check_reaped()["termination_requested"])

    def test_checkpoint_failure_after_spawn_reaps_and_closes_descendant_pipe(self):
        ready = self.work / "grandchild-ready"
        program = ("import subprocess,sys,time,pathlib;"
                   "subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)']);"
                   "print('child and descendant alive',flush=True);"
                   "pathlib.Path(sys.argv[1]).write_text('ready');time.sleep(10)")
        original_checkpoint = self.runner.checkpoint
        original_popen = support.subprocess.Popen
        calls, owned, duplicate = 0, [], []
        def capture(*args, **kwargs):
            proc = original_popen(*args, **kwargs)
            owned.append(proc)
            duplicate.append(os.dup(proc.stdout.fileno()))
            return proc
        def checkpoint():
            nonlocal calls
            calls += 1
            if calls == 2:
                deadline = time.monotonic() + 3
                while not ready.exists():
                    if time.monotonic() >= deadline:
                        raise RuntimeError("child did not create descendant in time")
                    time.sleep(0.005)
                raise OSError(errno.ENOSPC, "injected first post-spawn receipt failure")
            original_checkpoint()
        self.runner.checkpoint = checkpoint
        try:
            with mock.patch.object(support.subprocess, "Popen", side_effect=capture):
                with self.assertRaises(OSError) as raised:
                    self.runner.run("checkpoint-error", [sys.executable, "-c", program, str(ready)], timeout=5)
            self.assertEqual(raised.exception.errno, errno.ENOSPC)
            row = self.check_reaped()
            self.assertTrue(row["termination_requested"])
            self.assertTrue(owned[0].stdout.closed)
            # A separate read FD must reach EOF: no descendant keeps the
            # inherited stdout write side alive after owned-group cleanup.
            deadline, eof = time.monotonic() + 3, False
            while time.monotonic() < deadline:
                if select.select([duplicate[0]], [], [], 0.1)[0]:
                    if not os.read(duplicate[0], 65536):
                        eof = True
                        break
            self.assertTrue(eof, "descendant stdout write end survived cleanup")
        finally:
            for fd in duplicate:
                os.close(fd)
            for proc in owned:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()

    def test_cancel_before_spawn_and_nonfinite_limit(self):
        self.runner.cancelled = signal.SIGINT
        with self.assertRaises(InterruptedError):
            self.runner.run("never-start", [sys.executable, "-c", "raise SystemExit(0)"])
        self.assertEqual(self.record["commands"], [])
        self.runner.cancelled = None
        with self.assertRaises(ValueError):
            self.runner.run("nonfinite", [sys.executable, "-c", "pass"], timeout=float("inf"))
        self.assertEqual(self.record["commands"], [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
