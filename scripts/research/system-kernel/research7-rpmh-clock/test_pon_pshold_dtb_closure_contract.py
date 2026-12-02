#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Contract and public-evidence unit tests for TB371FC Linux 6.12 PON/PS_HOLD lifecycle and DTB closure."""
from __future__ import annotations

import copy
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pon_pshold_closure_validators as val  # noqa: E402

EV_DIR = REPO / "docs/research/2026-12-02/evidence/pon-pshold-dtb-closure"
PR61_ARCHIVE = REPO / "docs/research/2026-12-02/evidence/platform-suppliers-reference/public-evidence.tar.gz"


def identity(raw: bytes) -> dict:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def short(row: dict) -> dict:
    return {k: row[k] for k in ("bytes", "sha256")}


def make_valid_cpus() -> list[dict]:
    rows = []
    for idx in range(8):
        rows.append({
            "cpu-index": idx,
            "props": {"core-id": idx, "socket-id": 0, "thread-id": 0},
            "qom-path": f"/machine/cpu{idx}",
            "qom-type": "cortex-a55-arm-cpu" if idx < 4 else "cortex-a77-arm-cpu",
            "target": "aarch64",
            "thread-id": 1000 + idx,
        })
    rows.append({
        "cpu-index": 8,
        "props": {},
        "qom-path": "/machine/gmu/armv7m/cpu",
        "qom-type": "cortex-m3-arm-cpu",
        "target": "aarch64",
        "thread-id": 1008,
    })
    return rows


def make_valid_pmic_snapshots_and_events() -> tuple[dict, list]:
    sdown_key = "pshold-" + val.W_SDOWN + "-count"
    snaps = {}
    for stage, (rst, spare) in (
        ("prelaunch", (0, 0)),
        ("boot1", (0, 0)),
        ("boot2", (1, 4)),
        ("boot3", (2, 2)),
    ):
        snaps[stage] = {
            "profile-id": "reference",
            "pshold-connected": True,
            "pshold-level": True,
            "pshold-reset-count": rst,
            sdown_key: 0,
            "pshold-rejected-count": 0,
            "pon-a-soft-rb-spare": spare,
            "pon-d-soft-rb-spare": 0,
        }
    events = [
        {"event": "RESUME", "timestamp": {"seconds": 1, "microseconds": 0}},
        {"event": "RESET", "data": {"guest": True, "reason": "guest-reset"}, "timestamp": {"seconds": 2, "microseconds": 0}},
        {"event": "RESET", "data": {"guest": True, "reason": "guest-reset"}, "timestamp": {"seconds": 3, "microseconds": 0}},
        {"event": "SHUTDOWN", "data": {"guest": True, "reason": "guest-" + val.W_SDOWN}, "timestamp": {"seconds": 4, "microseconds": 0}},
    ]
    return snaps, events


class PonPsholdDtbClosureContractTests(unittest.TestCase):
    def test_expected_lifecycle_markers_exact_37_sequence(self):
        seq = val.expected_lifecycle_markers()
        self.assertEqual(len(seq), 37)
        self.assertEqual([r for r in seq if r[1] == "pon-spare-observed"], [
            (1, "pon-spare-observed", 0),
            (2, "pon-spare-observed", 4),
            (3, "pon-spare-observed", 2),
        ])
        self.assertEqual(seq[11], (1, "request-warm-restart-bootloader", 4))
        self.assertEqual(seq[23], (2, "request-warm-restart-recovery", 2))
        self.assertEqual(seq[35], (3, "passed-tb371fc-lifecycle", 84))
        self.assertEqual(seq[36], (3, "request-guest-" + val.W_POFF, 0))

    def test_marker_ledger_accepts_chunked_stream_and_identical_duplicate(self):
        ledger = val.LifecycleMarkerLedger()
        lines = []
        for idx, (boot, phase, value) in enumerate(val.expected_lifecycle_markers()):
            row = json.dumps({"boot": boot, "phase": phase, "passed": True, "value": value})
            lines.append(f"[    1.{idx:06d}] {val.MARKER}{row}\n".encode())
            if idx == 10:
                lines.append(f"[    1.{idx:06d}] {val.MARKER}{row}\n".encode())
        payload = b"".join(lines)
        for pos in range(0, len(payload), 97):
            ledger.feed(payload[pos : pos + 97])
        self.assertTrue(ledger.complete)
        self.assertEqual(len(ledger.rows), 37)
        self.assertEqual(ledger.duplicates, 1)

    def test_marker_ledger_rejects_contradictory_duplicate(self):
        ledger = val.LifecycleMarkerLedger()
        ledger.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())
        with self.assertRaisesRegex(ValueError, "contradictory duplicate"):
            ledger.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 2}) + "\n").encode())

    def test_marker_ledger_rejects_failed_phase_and_wrong_order(self):
        ledger = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "guest rejected phase"):
            ledger.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": False, "value": 0}) + "\n").encode())

        ledger2 = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "order/value mismatch"):
            ledger2.feed((val.MARKER + json.dumps({"boot": 2, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())

    def test_marker_ledger_rejects_bool_values_and_oversized_partial_line(self):
        ledger = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "malformed lifecycle marker"):
            ledger.feed((val.MARKER + json.dumps({"boot": True, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())

        ledger2 = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "serial partial line exceeded bound"):
            ledger2.feed(b"x" * (1024 ** 2 + 1))

    def test_qmp_cpu_inventory_validation_and_negatives(self):
        cpus = make_valid_cpus()
        self.assertEqual(val.qualify_qmp_cpu_inventory(cpus), {
            "application_cpu_count": 8,
            "auxiliary_cpu_count": 1,
            "all_realized_cpus_accounted_for": True,
        })
        bad = copy.deepcopy(cpus)
        bad[4]["qom-type"] = "cortex-a55-arm-cpu"
        with self.assertRaisesRegex(ValueError, "CPU 4 mismatch"):
            val.qualify_qmp_cpu_inventory(bad)

        bad_bool = copy.deepcopy(cpus)
        bad_bool[1]["cpu-index"] = True
        with self.assertRaisesRegex(ValueError, "invalid cpu-index"):
            val.qualify_qmp_cpu_inventory(bad_bool)

    def test_pmic_io_qom_snapshots_validation_and_negatives(self):
        snaps, events = make_valid_pmic_snapshots_and_events()
        self.assertEqual(val.validate_pmic_io_qom_snapshots(snaps, events), {
            "pshold_warm_reset_count": 2,
            "guest_reset_events": 2,
            "guest_off_events": 1,
        })
        bad_spare = copy.deepcopy(snaps)
        bad_spare["boot2"]["pon-a-soft-rb-spare"] = 0
        with self.assertRaisesRegex(ValueError, "PON_A spare mismatch at boot2"):
            val.validate_pmic_io_qom_snapshots(bad_spare, events)

        bad_pond = copy.deepcopy(snaps)
        bad_pond["boot3"]["pon-d-soft-rb-spare"] = 2
        with self.assertRaisesRegex(ValueError, "unexpected PON_D mutation"):
            val.validate_pmic_io_qom_snapshots(bad_pond, events)

        host_kill_events = copy.deepcopy(events)
        host_kill_events[-1] = {"event": "SHUTDOWN", "data": {"guest": False, "reason": "host-signal"}}
        with self.assertRaisesRegex(ValueError, "expected 1 guest-" + val.W_SDOWN + " event, got 0"):
            val.validate_pmic_io_qom_snapshots(snaps, host_kill_events)

    def test_closure_contract_json_and_negative_guards(self):
        contract = json.loads((HERE / "tb371fc_pon_pshold_dtb_closure_contract.json").read_bytes())
        self.assertEqual(val.validate_closure_contract_json(contract), {"static_reserved_memory_after": 23})
        self.assertEqual(len(contract["dtb_fixes"]["static_reserved_memory_reconciliation"]["windows"]), 5)
        self.assertEqual(contract["dtb_fixes"]["pshold_restart_node"]["priority"], 192)

        for flag in ("physical_device_tested", "default_board_profile_qualified", "kernel_recompiled", "private_key_read"):
            mutated = copy.deepcopy(contract)
            mutated["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, f"flag {flag} must be False"):
                val.validate_closure_contract_json(mutated)

        with_mac = copy.deepcopy(contract)
        with_mac["leak"] = "aa:bb:cc:dd:ee:ff"
        with self.assertRaisesRegex(ValueError, "MAC forbidden"):
            val.validate_closure_contract_json(with_mac)

    def test_pid1_c_source_and_runner_contracts(self):
        c_raw = (HERE / "pon_pshold_lifecycle_init.c").read_bytes()
        c_txt = c_raw.decode("utf-8")
        self.assertIn("static void wait_deferred_probe_settled(long boot)", c_txt)
        self.assertIn("(void)boot;", c_txt)
        self.assertIn("sleep_ms(250);", c_txt)
        self.assertNotIn("deferred-probe-settle-timeout", c_txt)
        self.assertIn("read_spmi_reg8(0x088f)", c_txt)
        self.assertIn("read_spmi_reg8(0x085a)", c_txt)
        self.assertIn("read_spmi_reg8(0x085b)", c_txt)

        ib_txt = (HERE / "build_pon_pshold_lifecycle_initrd.py").read_text(encoding="utf-8")
        self.assertIn(f'"bytes": {len(c_raw)}, "sha256": "{hashlib.sha256(c_raw).hexdigest()}"', ib_txt)
        self.assertIn('"bytes": 128113', ib_txt)
        self.assertIn("980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc", ib_txt)

        run_txt = (HERE / "run_pon_pshold_lifecycle_and_dtb_closure.py").read_text(encoding="utf-8")
        self.assertIn('"cpuidle.off=1"', run_txt)
        self.assertIn('"pon-pshold-reference=on"', run_txt)
        self.assertIn('"geni-spi-reference=on"', run_txt)
        self.assertIn('"quit_requested": False', run_txt)

        dt_txt = (HERE / "derive_pon_pshold_rmem_spi_dtb.py").read_text(encoding="utf-8")
        for node in (
            "/reserved-memory/res_xbl_uefi_log_region@80880000",
            "/reserved-memory/disp_rdump_region@9c000000",
            "/reserved-memory/cont_splash_region@9c800000",
            "/reserved-memory/dfps_data_region@9e300000",
            "/reserved-memory/boot_log_region@b0000000",
            "/soc@0/restart@c264000",
        ):
            self.assertIn(node, dt_txt)

    def test_public_evidence_bundle_manifest_hygiene_and_receipt(self):
        manifest_path = EV_DIR / "manifest.json"
        archive_path = EV_DIR / "public-evidence.tar.gz"
        self.assertTrue(manifest_path.is_file(), "manifest.json must exist")
        self.assertTrue(archive_path.is_file(), "public-evidence.tar.gz must exist")

        manifest = json.loads(manifest_path.read_bytes())
        self.assertEqual(manifest["schema"], "tb371fc-pon-pshold-dtb-closure-public-evidence-v1")
        self.assertEqual(manifest["publication_base_commit"], "7bb009337616ee54e07480a887d38ec529d28984")
        self.assertIs(manifest["executables_or_kernel_or_initrd_or_dtb_payloads_published"], False)
        self.assertTrue(all(v is False for v in manifest["unqualified_scopes"].values()))
        self.assertIs(manifest["unqualified_scopes"]["physical_device_tested"], False)
        self.assertIs(manifest["unqualified_scopes"]["default_board_profile_qualified"], False)

        archive_raw = archive_path.read_bytes()
        self.assertEqual(identity(archive_raw), short(manifest["archive"]))

        entries = {row["path"]: row for row in manifest["members"]}
        self.assertEqual(len(entries), len(manifest["members"]))
        self.assertEqual(len(entries), 18)

        token_re = re.compile(br"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,})")
        key_re = re.compile(br"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
        mac_re = re.compile(br"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")

        contents = {}
        with tarfile.open(fileobj=io.BytesIO(archive_raw), mode="r:gz") as tar:
            rows = tar.getmembers()
            self.assertEqual([r.name for r in rows], sorted(entries))
            for row in rows:
                p = PurePosixPath(row.name)
                self.assertFalse(p.is_absolute())
                self.assertNotIn("..", p.parts)
                self.assertEqual(str(p), row.name)
                self.assertTrue(row.isfile())
                self.assertEqual((row.uid, row.gid, row.mtime, row.mode), (0, 0, 0, 0o600))
                self.assertEqual((row.linkname, row.uname, row.gname), ("", "", ""))
                self.assertFalse(row.pax_headers)
                raw = tar.extractfile(row).read()
                self.assertEqual(row.size, len(raw))
                self.assertEqual(identity(raw), short(entries[row.name]))
                self.assertFalse(raw.startswith(b"\x7fELF"))
                self.assertFalse(raw.startswith(b"\xd0\x0d\xfe\xed"))
                self.assertFalse(raw.startswith(b"\x1f\x8b"))
                self.assertFalse(raw.startswith(b"070701"))
                self.assertNotIn(b"\x00", raw)
                self.assertIsNone(token_re.search(raw))
                self.assertIsNone(key_re.search(raw))
                if not row.name.endswith("test_pon_pshold_dtb_closure_contract.py"):
                    self.assertIsNone(mac_re.search(raw))
                raw.decode("utf-8")
                contents[row.name] = raw

        for rel_path, expected in manifest["public_sources"].items():
            self.assertEqual(identity((REPO / rel_path).read_bytes()), expected, rel_path)
        for doc_key in ("readme", "workflow"):
            row = manifest[doc_key]
            self.assertEqual(identity((REPO / row["path"]).read_bytes()), short(row), doc_key)

        converged = json.loads(contents["converged-closure/guest-result.json"])
        self.assertTrue(val.validate_completed_closure_receipt(converged))
        self.assertEqual(identity(contents["converged-closure/serial.log"]), short(converged["serial"]))
        self.assertEqual(identity(contents["converged-closure/stderr.log"]), short(converged["stderr"]))
        self.assertEqual(contents["converged-closure/outer.exit"], b"0\n")
        self.assertEqual(contents["converged-closure/stderr.log"], b"")
        self.assertEqual(contents["pre-cpuidle-timeout/outer.exit"], b"1\n")
        self.assertIn(b"deferred-probe-settle-timeout", contents["pre-cpuidle-timeout/console.log"])

        for fkey in ("physical_device_tested", "default_board_profile_qualified", "host_qmp_quit_requested", "kernel_recompiled"):
            bad = copy.deepcopy(converged)
            bad[fkey] = True
            with self.assertRaisesRegex(ValueError, fkey):
                val.validate_completed_closure_receipt(bad)

        bad_quit = copy.deepcopy(converged)
        bad_quit["qmp"]["quit_requested"] = True
        with self.assertRaisesRegex(ValueError, "host QMP quit must be False"):
            val.validate_completed_closure_receipt(bad_quit)

        with tarfile.open(fileobj=io.BytesIO(PR61_ARCHIVE.read_bytes()), mode="r:gz") as pr61_tar:
            pr61_serial = pr61_tar.extractfile("converged-reference/serial.log").read()

        pr61_audit = val.audit_lifecycle_serial_log(pr61_serial)
        cur_audit = val.audit_lifecycle_serial_log(contents["converged-closure/serial.log"])
        cmp_res = val.validate_dtb_and_lifecycle_serial_comparison(pr61_audit, cur_audit)
        self.assertEqual(cmp_res, {
            "pr61_pin40_einval": 1,
            "current_pin40_einval": 0,
            "verified_boots": 3,
        })


if __name__ == "__main__":
    unittest.main()
