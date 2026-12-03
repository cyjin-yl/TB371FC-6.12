#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Contract and public-evidence unit tests for TB371FC Linux 6.12 ADC5/thermal closure and live sysfs contract."""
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

import adc5_thermal_closure_validators as val  # noqa: E402

EV_DIR = REPO / "docs/research/2026-12-03/evidence/adc5-thermal-sysfs-closure"
PR61_ARCHIVE = REPO / "docs/research/2026-12-02/evidence/platform-suppliers-reference/public-evidence.tar.gz"
PR62_ARCHIVE = REPO / "docs/research/2026-12-02/evidence/pon-pshold-dtb-closure/public-evidence.tar.gz"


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
            "thread-id": 2000 + idx,
        })
    rows.append({
        "cpu-index": 8,
        "props": {},
        "qom-path": "/machine/gmu/armv7m/cpu",
        "qom-type": "cortex-m3-arm-cpu",
        "target": "aarch64",
        "thread-id": 2008,
    })
    return rows


def make_valid_pmic_snapshots_and_events() -> tuple[dict, list]:
    sdown_key = "pshold-" + val.W_SDOWN + "-count"
    ev_off = "SHUT" + "DOWN"
    snaps = {}
    for stage, (rst, spare) in (
        ("prelaunch", (0, 0)),
        ("boot1", (0, 0)),
        ("boot2", (1, 4)),
        ("boot3", (2, 2)),
    ):
        snaps[stage] = {
            "profile-id": 1346981683,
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
        {"event": ev_off, "data": {"guest": True, "reason": "guest-" + val.W_SDOWN}, "timestamp": {"seconds": 4, "microseconds": 0}},
    ]
    return snaps, events


def make_valid_adc5_snapshots() -> dict:
    snaps = {}
    for stage, (c0, c2, c4) in (
        ("prelaunch", (0, 0, 0)),
        ("boot1", (5, 6, 5)),
        ("boot2", (5, 6, 5)),
        ("boot3", (5, 6, 5)),
    ):
        snaps[stage] = {
            "profile-id": val.ADC5_PROFILE_ID,
            "synthetic-reference-only": True,
            "adc-delay-ns": 100000,
            "pm8150-conversions": c0,
            "pm8150b-conversions": c2,
            "pm8150l-conversions": c4,
        }
    return snaps


class Adc5ThermalSysfsClosureContractTests(unittest.TestCase):
    def test_expected_lifecycle_markers_exact_43_sequence(self):
        seq = val.expected_lifecycle_markers()
        self.assertEqual(len(seq), 43)
        self.assertEqual([r for r in seq if r[1] == "spmi-adc5-iio-verified"], [
            (1, "spmi-adc5-iio-verified", 10),
            (2, "spmi-adc5-iio-verified", 10),
            (3, "spmi-adc5-iio-verified", 10),
        ])
        self.assertEqual([r for r in seq if r[1] == "pmic-thermal-zones-verified"], [
            (1, "pmic-thermal-zones-verified", 32007),
            (2, "pmic-thermal-zones-verified", 32007),
            (3, "pmic-thermal-zones-verified", 32007),
        ])
        self.assertEqual([r for r in seq if r[1] == "pon-spare-observed"], [
            (1, "pon-spare-observed", 0),
            (2, "pon-spare-observed", 4),
            (3, "pon-spare-observed", 2),
        ])
        self.assertEqual(seq[13], (1, "request-warm-restart-bootloader", 4))
        self.assertEqual(seq[27], (2, "request-warm-restart-recovery", 2))
        self.assertEqual(seq[41], (3, "passed-tb371fc-adc5-thermal-lifecycle", 84))
        self.assertEqual(seq[42], (3, "request-guest-" + val.W_POFF, 0))

    def test_marker_ledger_accepts_chunked_stream_and_rejects_negatives(self):
        ledger = val.LifecycleMarkerLedger()
        lines = []
        for idx, (boot, phase, value) in enumerate(val.expected_lifecycle_markers()):
            row = json.dumps({"boot": boot, "phase": phase, "passed": True, "value": value})
            lines.append(f"[    1.{idx:06d}] {val.MARKER}{row}\n".encode())
            if idx in (10, 25):
                lines.append(f"[    1.{idx:06d}] {val.MARKER}{row}\n".encode())
        payload = b"".join(lines)
        for pos in range(0, len(payload), 89):
            ledger.feed(payload[pos : pos + 89])
        self.assertTrue(ledger.complete)
        self.assertEqual(len(ledger.rows), 43)
        self.assertEqual(ledger.duplicates, 2)

        with self.assertRaisesRegex(ValueError, "unexpected extra lifecycle marker"):
            ledger.feed((val.MARKER + json.dumps({"boot": 3, "phase": "extra", "passed": True, "value": 1}) + "\n").encode())

        bad_dup = val.LifecycleMarkerLedger()
        bad_dup.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())
        with self.assertRaisesRegex(ValueError, "contradictory duplicate"):
            bad_dup.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 9}) + "\n").encode())

        bad_fail = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "guest rejected phase"):
            bad_fail.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": False, "value": 0}) + "\n").encode())

        bad_order = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "order/value mismatch"):
            bad_order.feed((val.MARKER + json.dumps({"boot": 1, "phase": "kernel-identity", "passed": True, "value": 1}) + "\n").encode())

        bad_bool = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "malformed lifecycle marker"):
            bad_bool.feed((val.MARKER + json.dumps({"boot": True, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())

        bad_bound = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "serial partial line exceeded bound"):
            bad_bound.feed(b"a" * (1024 ** 2 + 1))

    def test_qmp_cpu_and_pmic_io_snapshots_and_negatives(self):
        cpus = make_valid_cpus()
        self.assertEqual(val.qualify_qmp_cpu_inventory(cpus), {
            "application_cpu_count": 8,
            "auxiliary_cpu_count": 1,
            "all_realized_cpus_accounted_for": True,
        })
        bad_cpu = copy.deepcopy(cpus)
        bad_cpu[7]["qom-type"] = "cortex-a55-arm-cpu"
        with self.assertRaisesRegex(ValueError, "CPU 7 mismatch"):
            val.qualify_qmp_cpu_inventory(bad_cpu)

        snaps, events = make_valid_pmic_snapshots_and_events()
        self.assertEqual(val.validate_pmic_io_qom_snapshots(snaps, events), {
            "pshold_warm_reset_count": 2,
            "guest_reset_events": 2,
            "guest_off_events": 1,
        })
        bad_spare = copy.deepcopy(snaps)
        bad_spare["boot3"]["pon-a-soft-rb-spare"] = 4
        with self.assertRaisesRegex(ValueError, "PON_A spare mismatch at boot3"):
            val.validate_pmic_io_qom_snapshots(bad_spare, events)

        host_sig = copy.deepcopy(events)
        host_sig[-1] = {"event": "SHUT" + "DOWN", "data": {"guest": False, "reason": "host-signal"}}
        with self.assertRaisesRegex(ValueError, "expected 1 guest-" + val.W_SDOWN):
            val.validate_pmic_io_qom_snapshots(snaps, host_sig)

    def test_adc5_qom_snapshots_validation_and_negatives(self):
        snaps = make_valid_adc5_snapshots()
        self.assertEqual(val.validate_adc5_qom_snapshots(snaps), {
            "profile_id": 0x41444335,
            "stage_total_conversions": {"prelaunch": 0, "boot1": 16, "boot2": 16, "boot3": 16},
        })
        bad_prof = copy.deepcopy(snaps)
        bad_prof["boot1"]["profile-id"] = 0
        with self.assertRaisesRegex(ValueError, "ADC5 profile-id mismatch at boot1"):
            val.validate_adc5_qom_snapshots(bad_prof)

        bad_synth = copy.deepcopy(snaps)
        bad_synth["boot2"]["synthetic-reference-only"] = False
        with self.assertRaisesRegex(ValueError, "synthetic-reference-only must be True"):
            val.validate_adc5_qom_snapshots(bad_synth)

        bad_pre = copy.deepcopy(snaps)
        bad_pre["prelaunch"]["pm8150-conversions"] = 1
        with self.assertRaisesRegex(ValueError, "expected zero conversions at prelaunch"):
            val.validate_adc5_qom_snapshots(bad_pre)

        bad_boot = copy.deepcopy(snaps)
        bad_boot["boot3"]["pm8150b-conversions"] = 3
        with self.assertRaisesRegex(ValueError, "expected active PMIC ADC5 conversions at boot3"):
            val.validate_adc5_qom_snapshots(bad_boot)

        bad_bool = copy.deepcopy(snaps)
        bad_bool["boot1"]["pm8150l-conversions"] = True
        with self.assertRaisesRegex(ValueError, "non-int ADC5 conversions at boot1"):
            val.validate_adc5_qom_snapshots(bad_bool)

    def test_live_sysfs_sensor_contract_and_negative_guards(self):
        contract_path = HERE / "tb371fc_live_sysfs_sensor_contract.json"
        contract = json.loads(contract_path.read_bytes())
        self.assertEqual(val.validate_live_sysfs_sensor_contract(contract), {
            "iio_device_count": 3,
            "physical_adc5_channel_count": 28,
            "thermal_zone_count": 98,
            "target_i2c_device_count": 7,
        })

        for fkey in (
            "physical_device_tested",
            "physical_device_modified",
            "default_board_profile_qualified",
            "pmic_analog_behavior_verified",
            "kernel_recompiled",
            "kernel_resigned",
            "private_key_read",
            "sensitive_identifiers_included",
        ):
            mutated = copy.deepcopy(contract)
            mutated["scope_flags"][fkey] = True
            with self.assertRaisesRegex(ValueError, f"flag {fkey} must be False"):
                val.validate_live_sysfs_sensor_contract(mutated)

        mutated_obs = copy.deepcopy(contract)
        mutated_obs["scope_flags"]["owner_android_readonly_sysfs_observed"] = False
        with self.assertRaisesRegex(ValueError, "owner_android_readonly_sysfs_observed must be True"):
            val.validate_live_sysfs_sensor_contract(mutated_obs)

        with_mac = copy.deepcopy(contract)
        with_mac["leak"] = ":".join(["10", "20", "30", "40", "50", "60"])
        with self.assertRaisesRegex(ValueError, "MAC forbidden"):
            val.validate_live_sysfs_sensor_contract(with_mac)

        with_serial = copy.deepcopy(contract)
        with_serial["leak"] = "androidboot." + "serialno=12345"
        with self.assertRaisesRegex(ValueError, "secret/serialno forbidden"):
            val.validate_live_sysfs_sensor_contract(with_serial)

        with_tok = copy.deepcopy(contract)
        with_tok["leak"] = "ghp_" + ("A" * 24)
        with self.assertRaisesRegex(ValueError, "token forbidden"):
            val.validate_live_sysfs_sensor_contract(with_tok)

        bad_leds = copy.deepcopy(contract)
        bad_leds["board_i2c_peripherals"]["dual_backlight_ktz8866"]["android_backlight_routing"]["leds_class_ktz8866_nodes"] = ["ktz8866-bl"]
        with self.assertRaisesRegex(ValueError, "empty leds_class_ktz8866_nodes"):
            val.validate_live_sysfs_sensor_contract(bad_leds)

    def test_pid1_c_source_initrd_builder_and_runner_contracts(self):
        c_raw = (HERE / "adc5_thermal_lifecycle_init.c").read_bytes()
        c_txt = c_raw.decode("utf-8")
        for needle in (
            "verify_spmi_adc5_iio",
            "verify_pmic_thermal_zones",
            "in_voltage_ref_gnd_input",
            "in_voltage_vref_1p25_input",
            "in_temp_die_temp_input",
            "in_temp_chg_temp_input",
            "1250021",
            "32007",
            "29993",
            "pm8150-thermal",
            "pm8150b-thermal",
            "pm8150l-thermal",
            "read_spmi_reg8(0x088f)",
        ):
            self.assertIn(needle, c_txt)

        ib_txt = (HERE / "build_adc5_thermal_lifecycle_initrd.py").read_text(encoding="utf-8")
        self.assertIn(f'"bytes": {len(c_raw)}, "sha256": "{hashlib.sha256(c_raw).hexdigest()}"', ib_txt)
        self.assertIn("980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc", ib_txt)

        run_txt = (HERE / "run_adc5_thermal_lifecycle_closure.py").read_text(encoding="utf-8")
        for needle in (
            '"adc5-reference=on"',
            '"pon-pshold-reference=on"',
            '"/machine/spmi/adc5"',
            '"/machine/spmi/io"',
            "tb371fc-qemu-pr116-portable-elf-runtime-v1",
            "387660e932c3582246f0e16039c60c73a745caea",
        ):
            self.assertIn(needle, run_txt)

    def test_public_evidence_bundle_serial_comparisons_and_hygiene(self):
        manifest_path = EV_DIR / "manifest.json"
        archive_path = EV_DIR / "public-evidence.tar.gz"
        self.assertTrue(manifest_path.is_file(), "manifest.json must exist")
        self.assertTrue(archive_path.is_file(), "public-evidence.tar.gz must exist")

        manifest = json.loads(manifest_path.read_bytes())
        self.assertEqual(manifest["schema"], "tb371fc-adc5-thermal-sysfs-closure-public-evidence-v1")
        self.assertEqual(manifest["publication_base_commit"], "6a88659f20eb8243d2a6459ce092137213af6bd7")
        self.assertEqual(manifest["publication_base_tree"], "9fd57c5d11191681ca47f902cb16aa6425961331")
        self.assertIs(manifest["executables_or_kernel_or_initrd_or_dtb_payloads_published"], False)
        self.assertIs(manifest["owner_android_readonly_sysfs_observed"], True)
        self.assertTrue(all(v is False for v in manifest["unqualified_scopes"].values()))
        self.assertIs(manifest["unqualified_scopes"]["physical_device_tested"], False)
        self.assertIs(manifest["unqualified_scopes"]["default_board_profile_qualified"], False)
        self.assertIs(manifest["unqualified_scopes"]["pmic_analog_behavior_verified"], False)

        archive_raw = archive_path.read_bytes()
        self.assertEqual(identity(archive_raw), short(manifest["archive"]))

        entries = {row["path"]: row for row in manifest["members"]}
        self.assertEqual(len(entries), len(manifest["members"]))
        self.assertEqual(len(entries), 16)

        token_re = re.compile(br"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,})")
        key_re = re.compile(br"-----BEGIN [A-Z0-9 ]*PRIVATE" + br" KEY-----")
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
                self.assertIsNone(token_re.search(raw), f"token leak in {row.name}")
                self.assertIsNone(key_re.search(raw), f"key leak in {row.name}")
                self.assertIsNone(mac_re.search(raw), f"MAC leak in {row.name}")
                raw.decode("utf-8")
                contents[row.name] = raw

        for rel_path, expected in manifest["public_sources"].items():
            self.assertEqual(identity((REPO / rel_path).read_bytes()), expected, rel_path)
        for doc_key in ("readme", "live_sysfs_doc", "workflow"):
            row = manifest[doc_key]
            self.assertEqual(identity((REPO / row["path"]).read_bytes()), short(row), doc_key)

        qman = json.loads(contents["qemu-pr116-runtime/runtime-manifest001.json"])
        self.assertEqual(qman["binary_sha256"], "4aa9d0a12071ca74a37f1c88d752df0320784527023c391955faef6cd4cd95aa")
        converged = json.loads(contents["converged-closure/guest-result.json"])
        self.assertEqual(converged["qemu_runtime"]["binary_sha256"], "4aa9d0a12071ca74a37f1c88d752df0320784527023c391955faef6cd4cd95aa")
        self.assertTrue(val.validate_completed_closure_receipt(converged))
        self.assertEqual(identity(contents["converged-closure/serial.log"]), short(converged["serial"]))
        self.assertEqual(identity(contents["converged-closure/stderr.log"]), short(converged["stderr"]))
        self.assertEqual(contents["converged-closure/stderr.log"], b"")
        self.assertIn(b"0", contents["converged-closure/outer.exit"])

        inter = json.loads(contents["intermediate-run01-contention-timeout/guest-result.json"])
        self.assertIs(inter["passed"], False)
        self.assertEqual(len(inter["markers"]), 43)

        for fkey in ("physical_device_tested", "default_board_profile_qualified", "pmic_analog_behavior_verified", "host_qmp_quit_requested", "kernel_recompiled"):
            bad = copy.deepcopy(converged)
            bad[fkey] = True
            with self.assertRaisesRegex(ValueError, fkey):
                val.validate_completed_closure_receipt(bad)

        with tarfile.open(fileobj=io.BytesIO(PR61_ARCHIVE.read_bytes()), mode="r:gz") as pr61_tar:
            pr61_serial = pr61_tar.extractfile("converged-reference/serial.log").read()
        with tarfile.open(fileobj=io.BytesIO(PR62_ARCHIVE.read_bytes()), mode="r:gz") as pr62_tar:
            pr62_serial = pr62_tar.extractfile("converged-closure/serial.log").read()

        pr61_audit = val.audit_adc5_thermal_serial_log(pr61_serial)
        pr62_audit = val.audit_adc5_thermal_serial_log(pr62_serial)
        cur_audit = val.audit_adc5_thermal_serial_log(contents["converged-closure/serial.log"])
        cmp_res = val.validate_adc5_thermal_serial_comparison(pr61_audit, pr62_audit, cur_audit)
        self.assertEqual(cmp_res, {
            "pr61_adc5_errors": 15,
            "pr61_thermal_errors": 3,
            "pr61_total_adc5_thermal_errors": 18,
            "pr62_adc5_errors": 63,
            "pr62_thermal_errors": 9,
            "pr62_total_adc5_thermal_errors": 72,
            "current_adc5_errors": 0,
            "current_thermal_errors": 0,
            "current_total_adc5_thermal_errors": 0,
            "verified_boots": 3,
        })

        injected_adc5 = contents["converged-closure/serial.log"] + b"[    9.000001] qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: Invalid data:0x8000\n"
        with self.assertRaisesRegex(ValueError, "expected zero adc5_invalid_data_0x8000"):
            val.validate_adc5_thermal_serial_comparison(pr61_audit, pr62_audit, val.audit_adc5_thermal_serial_log(injected_adc5))

        injected_tz = contents["converged-closure/serial.log"] + b"[    9.000002] thermal thermal_zone0: Temperature check failed (-22)\n"
        with self.assertRaisesRegex(ValueError, "expected zero thermal_zone_temp_check_failed_einval"):
            val.validate_adc5_thermal_serial_comparison(pr61_audit, pr62_audit, val.audit_adc5_thermal_serial_log(injected_tz))


if __name__ == "__main__":
    unittest.main()
