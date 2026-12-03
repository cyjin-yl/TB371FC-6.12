#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Contract and public-evidence unit tests for TB371FC Linux 6.12 board-peripherals 3-boot closure."""
from __future__ import annotations

import copy
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import board_peripherals_closure_validators as val  # noqa: E402
import build_board_peripherals_lifecycle_initrd as ib  # noqa: E402

EV_DIR = REPO / "docs/research/2026-12-03/evidence/board-peripherals-sysfs-closure"
PR61_ARCHIVE = REPO / "docs/research/2026-12-02/evidence/platform-suppliers-reference/public-evidence.tar.gz"
PR62_ARCHIVE = REPO / "docs/research/2026-12-02/evidence/pon-pshold-dtb-closure/public-evidence.tar.gz"
PR63_ARCHIVE = REPO / "docs/research/2026-12-03/evidence/adc5-thermal-sysfs-closure/public-evidence.tar.gz"


def identity(raw: bytes) -> dict:
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def short(row: dict) -> dict:
    return {k: row[k] for k in ("bytes", "sha256")}


def verify_git_add_only() -> None:
    for base_commit in (
        "6a88659f20eb8243d2a6459ce092137213af6bd7",
        "af5b336e2965a943f9017cf90c9d8bb1cfac60e8",
    ):
        probe = subprocess.run(
            ["git", "-C", str(REPO), "cat-file", "-e", f"{base_commit}^{{commit}}"],
            capture_output=True,
        )
        if probe.returncode == 0:
            diff_out = subprocess.check_output(
                ["git", "-C", str(REPO), "diff", "--name-status", base_commit, "HEAD"],
                text=True,
            ).splitlines()
            for line in diff_out:
                status, _, _ = line.partition("\t")
                if status != "A":
                    raise AssertionError(f"Strict add-only provenance violated vs {base_commit}: {line}")


def make_valid_cpus() -> list[dict]:
    rows = []
    for idx in range(8):
        rows.append({
            "cpu-index": idx,
            "props": {"core-id": idx, "socket-id": 0, "thread-id": 0},
            "qom-path": f"/machine/cpu{idx}",
            "qom-type": "cortex-a55-arm-cpu" if idx < 4 else "cortex-a77-arm-cpu",
            "target": "aarch64",
            "thread-id": 3000 + idx,
        })
    rows.append({
        "cpu-index": 8,
        "props": {},
        "qom-path": "/machine/gmu/armv7m/cpu",
        "qom-type": "cortex-m3-arm-cpu",
        "target": "aarch64",
        "thread-id": 3008,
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


def make_valid_board_peripherals_snapshots() -> dict:
    snaps = {}
    for stage in ("prelaunch", "boot1", "boot2", "boot3"):
        is_pre = stage == "prelaunch"
        ktz_row = {
            "address": 17,
            "vin-present": True,
            "hwen-high": not is_pre,
            "i2c-ready": not is_pre,
            "latched-brightness-code": 2047 if is_pre else 1027,
            "brightness-lsb": 7 if is_pre else 3,
            "brightness-msb": 255 if is_pre else 128,
            "enable-register": 63 if is_pre else 127,
            "backlight-enable-bit": not is_pre,
            "sink-enable-mask": 63,
            "register-writes": 0 if is_pre else 6,
            "tx-bytes": 0 if is_pre else 12,
            "rx-bytes": 0,
            "software-resets": 0,
            "analog-output-modeled": False,
        }
        nvt_row = {
            "width": 1840,
            "height": 2944,
            "firmware-executed": False,
            "reset-held": False,
            "spi14_cs_active": False,
            "spi14_command_active": False,
        }
        if is_pre:
            nvt_row["report-pending"] = False
        else:
            nvt_row["report_pending_before_host_touch"] = False
            nvt_row["report_pending_after_host_touch"] = True
        snaps[stage] = {
            "mm8013": {
                "address": 85,
                "realized": True,
                "raw-samples": val.MM8013_RAW_SAMPLES,
                "se3_profile": "data-bus-v1",
                "se3_bus_held": False,
                "se3_firmware_executed": False,
                "se3_tx_payload_bytes": 0 if is_pre else 26,
                "se3_rx_payload_bytes": 0 if is_pre else 34,
                "se3_dma_write_bytes": 0,
                "se3_dma_read_bytes": 0,
            },
            "dio4480": {
                "address": 66,
                "device-id": 241,
                "firmware-powered": True,
                "enable-register": 152,
                "select-register": 24,
                "switch-status0": 5,
                "switch-status1": 0,
                "register-writes": 0 if is_pre else 11,
                "tx-bytes": 0 if is_pre else 23,
                "rx-bytes": 0 if is_pre else 1,
                "software-resets": 0,
                "mic-slow-setting-valid": is_pre,
                "analog-output-modeled": False,
                "analog-timing-modeled": False,
                "automatic-detection-modeled": False,
                "se19_profile": "dio4480-bus-v1",
                "se19_bus_held": False,
            },
            "ps5169": {
                "address": 40,
                "powered": False,
                "handoff-loaded": False,
                "i2c-ready": False,
                "analog-output-modeled": False,
                "register-writes": 0,
                "tx-bytes": 0,
                "rx-bytes": 0,
                "se9_profile": "ps5169-bus-v1",
                "se9_bus_held": False,
            },
            "ktz8866_se5": copy.deepcopy(ktz_row),
            "ktz8866_se11": copy.deepcopy(ktz_row),
            "nt36532": nvt_row,
        }
    return snaps


class BoardPeripheralsSysfsClosureContractTests(unittest.TestCase):
    def test_expected_lifecycle_markers_exact_55_sequence(self):
        seq = val.expected_lifecycle_markers()
        self.assertEqual(len(seq), 55)
        for phase, exp_val in (
            ("signed-modules-live", 4),
            ("spmi-adc5-iio-verified", 10),
            ("pmic-thermal-zones-verified", 32007),
            ("typec-mux-fsa4480-verified", 2),
            ("fuel-gauge-mm8013-verified", 64),
            ("dual-backlight-ktz8866-verified", 1027),
            ("spi-touch-nt36532-verified", 222514),
        ):
            self.assertEqual([r for r in seq if r[1] == phase], [
                (1, phase, exp_val),
                (2, phase, exp_val),
                (3, phase, exp_val),
            ])
        self.assertEqual([r for r in seq if r[1] == "pon-spare-observed"], [
            (1, "pon-spare-observed", 0),
            (2, "pon-spare-observed", 4),
            (3, "pon-spare-observed", 2),
        ])
        self.assertEqual(seq[17], (1, "request-warm-restart-bootloader", 4))
        self.assertEqual(seq[35], (2, "request-warm-restart-recovery", 2))
        self.assertEqual(seq[53], (3, "passed-tb371fc-board-peripherals-lifecycle", 84))
        self.assertEqual(seq[54], (3, "request-guest-" + val.W_POFF, 0))

    def test_marker_ledger_accepts_chunked_stream_and_rejects_negatives(self):
        ledger = val.LifecycleMarkerLedger()
        lines = []
        for idx, (boot, phase, value) in enumerate(val.expected_lifecycle_markers()):
            row = json.dumps({"boot": boot, "phase": phase, "passed": True, "value": value})
            lines.append(f"[    2.{idx:06d}] {val.MARKER}{row}\n".encode())
            if idx in (12, 31):
                lines.append(f"[    2.{idx:06d}] {val.MARKER}{row}\n".encode())
        payload = b"".join(lines)
        for pos in range(0, len(payload), 73):
            ledger.feed(payload[pos : pos + 73])
        self.assertTrue(ledger.complete)
        self.assertEqual(len(ledger.rows), 55)
        self.assertEqual(ledger.duplicates, 2)

        with self.assertRaisesRegex(ValueError, "unexpected extra lifecycle marker"):
            ledger.feed((val.MARKER + json.dumps({"boot": 3, "phase": "extra", "passed": True, "value": 1}) + "\n").encode())

        bad_dup = val.LifecycleMarkerLedger()
        bad_dup.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 1}) + "\n").encode())
        with self.assertRaisesRegex(ValueError, "contradictory duplicate"):
            bad_dup.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": 2}) + "\n").encode())

        bad_fail = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "guest rejected phase"):
            bad_fail.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": False, "value": -1}) + "\n").encode())

        bad_order = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "order/value mismatch"):
            bad_order.feed((val.MARKER + json.dumps({"boot": 1, "phase": "typec-mux-fsa4480-verified", "passed": True, "value": 2}) + "\n").encode())

        bad_bool = val.LifecycleMarkerLedger()
        with self.assertRaisesRegex(ValueError, "malformed lifecycle marker"):
            bad_bool.feed((val.MARKER + json.dumps({"boot": 1, "phase": "pid1", "passed": True, "value": True}) + "\n").encode())

    def test_qmp_cpu_pmic_adc5_and_board_peripherals_snapshots_and_negatives(self):
        cpus = make_valid_cpus()
        self.assertEqual(val.qualify_qmp_cpu_inventory(cpus), {
            "application_cpu_count": 8,
            "auxiliary_cpu_count": 1,
            "all_realized_cpus_accounted_for": True,
        })
        pmic_snaps, events = make_valid_pmic_snapshots_and_events()
        self.assertEqual(val.validate_pmic_io_qom_snapshots(pmic_snaps, events), {
            "pshold_warm_reset_count": 2,
            "guest_reset_events": 2,
            "guest_off_events": 1,
        })
        adc5_snaps = make_valid_adc5_snapshots()
        self.assertEqual(val.validate_adc5_qom_snapshots(adc5_snaps), {
            "profile_id": val.ADC5_PROFILE_ID,
            "stage_total_conversions": {"prelaunch": 0, "boot1": 16, "boot2": 16, "boot3": 16},
        })

        snaps = make_valid_board_peripherals_snapshots()
        summary = val.validate_board_peripherals_qom_snapshots(snaps)
        self.assertEqual(summary, {
            "verified_stages": ["prelaunch", "boot1", "boot2", "boot3"],
            "ktz8866_latched_brightness": {
                "prelaunch": (2047, 2047),
                "boot1": (1027, 1027),
                "boot2": (1027, 1027),
                "boot3": (1027, 1027),
            },
            "dio4480_register_writes": {"prelaunch": 0, "boot1": 11, "boot2": 11, "boot3": 11},
        })

        bad_mm = copy.deepcopy(snaps)
        bad_mm["boot1"]["mm8013"]["se3_rx_payload_bytes"] = 4
        with self.assertRaisesRegex(ValueError, "expected active mm8013 SMBus word traffic"):
            val.validate_board_peripherals_qom_snapshots(bad_mm)

        bad_dio = copy.deepcopy(snaps)
        bad_dio["boot2"]["dio4480"]["register-writes"] = 0
        with self.assertRaisesRegex(ValueError, "expected exact fsa4480 probe state"):
            val.validate_board_peripherals_qom_snapshots(bad_dio)

        bad_ps = copy.deepcopy(snaps)
        bad_ps["boot3"]["ps5169"]["i2c-ready"] = True
        with self.assertRaisesRegex(ValueError, "ps5169 dormant boundary violated"):
            val.validate_board_peripherals_qom_snapshots(bad_ps)

        bad_ktz = copy.deepcopy(snaps)
        bad_ktz["boot2"]["ktz8866_se11"]["latched-brightness-code"] = 128
        with self.assertRaisesRegex(ValueError, "ktz8866_se11 synchronized brightness state mismatch"):
            val.validate_board_peripherals_qom_snapshots(bad_ktz)

        bad_nvt_fw = copy.deepcopy(snaps)
        bad_nvt_fw["boot1"]["nt36532"]["firmware-executed"] = True
        with self.assertRaisesRegex(ValueError, "nt36532 invariant failed"):
            val.validate_board_peripherals_qom_snapshots(bad_nvt_fw)

        bad_nvt_touch = copy.deepcopy(snaps)
        bad_nvt_touch["boot3"]["nt36532"]["report_pending_after_host_touch"] = False
        with self.assertRaisesRegex(ValueError, "nt36532 host touch injection/warm-reset cycle mismatch"):
            val.validate_board_peripherals_qom_snapshots(bad_nvt_touch)

    def test_live_board_peripherals_contract_and_negative_guards(self):
        contract_path = HERE / "tb371fc_live_board_peripherals_contract.json"
        contract = json.loads(contract_path.read_bytes())
        self.assertEqual(val.validate_live_board_peripherals_contract(contract), {
            "verified_peripheral_families": 5,
            "backlight_max_brightness": 2047,
            "spi_input_device_count": 2,
        })

        for fkey in (
            "physical_device_tested",
            "physical_device_modified",
            "default_board_profile_qualified",
            "pmic_analog_behavior_verified",
            "battery_electrochemical_accuracy_verified",
            "panel_optical_output_verified",
            "kernel_recompiled",
            "kernel_resigned",
            "private_key_read",
            "sensitive_identifiers_included",
        ):
            mutated = copy.deepcopy(contract)
            mutated["scope_flags"][fkey] = True
            with self.assertRaisesRegex(ValueError, f"flag {fkey} must be False"):
                val.validate_live_board_peripherals_contract(mutated)

        mutated_obs = copy.deepcopy(contract)
        mutated_obs["scope_flags"]["owner_android_readonly_sysfs_observed"] = False
        with self.assertRaisesRegex(ValueError, "owner_android_readonly_sysfs_observed must be True"):
            val.validate_live_board_peripherals_contract(mutated_obs)

        with_mac = copy.deepcopy(contract)
        with_mac["leak"] = ":".join(["11", "22", "33", "44", "55", "66"])
        with self.assertRaisesRegex(ValueError, "MAC forbidden"):
            val.validate_live_board_peripherals_contract(with_mac)

        with_serial = copy.deepcopy(contract)
        with_serial["leak"] = "androidboot." + "serialno=secret"
        with self.assertRaisesRegex(ValueError, "secret/serialno forbidden"):
            val.validate_live_board_peripherals_contract(with_serial)

        with_tok = copy.deepcopy(contract)
        with_tok["leak"] = "github_pat_" + ("B" * 28)
        with self.assertRaisesRegex(ValueError, "token forbidden"):
            val.validate_live_board_peripherals_contract(with_tok)

    def test_initrd_receipt_validator_and_pid1_source_pin(self):
        c_raw = (HERE / "board_peripherals_lifecycle_init.c").read_bytes()
        c_txt = c_raw.decode("utf-8")
        self.assertEqual(ib.expected_c_id(), identity(c_raw))
        for needle in (
            "verify_typec_mux_fsa4480",
            "verify_fuel_gauge_mm8013",
            "verify_dual_backlight_ktz8866",
            "verify_spi_touch_nt36532",
            "tb371fc-ktz8866.ko",
            "nt36523_ts.ko",
            "/sys/class/backlight/tb371fc-panel-backlight/brightness",
            "/dev/i2c-3",
            "/dev/spidev14.0",
        ):
            self.assertIn(needle, c_txt)

        run_txt = (HERE / "run_board_peripherals_lifecycle_closure.py").read_text(encoding="utf-8")
        for needle in (
            '"mm8013-reference=on"',
            '"dio4480-reference=on"',
            '"ps5169-reference=on"',
            '"ktz8866-reference=on"',
            '"nt36532-reference=on"',
            '"dio4480-reference.firmware-powered=on"',
            '"/machine/ktz8866-se5"',
            '"/machine/ktz8866-se11"',
            '"/machine/nt36532"',
        ):
            self.assertIn(needle, run_txt)

    def test_public_evidence_bundle_four_generation_serial_audit_and_hygiene(self):
        manifest_path = EV_DIR / "manifest.json"
        archive_path = EV_DIR / "public-evidence.tar.gz"
        self.assertTrue(manifest_path.is_file(), "manifest.json must exist")
        self.assertTrue(archive_path.is_file(), "public-evidence.tar.gz must exist")

        manifest = json.loads(manifest_path.read_bytes())
        self.assertEqual(manifest["schema"], "tb371fc-board-peripherals-sysfs-closure-public-evidence-v1")
        self.assertEqual(manifest["publication_base_commit"], "af5b336e2965a943f9017cf90c9d8bb1cfac60e8")
        self.assertEqual(manifest["publication_base_tree"], "a4a250f40bd006d57aa387aec9060371e5e8f223")
        self.assertIs(manifest["executables_or_kernel_or_initrd_or_dtb_payloads_published"], False)
        self.assertIs(manifest["owner_android_readonly_sysfs_observed"], True)
        self.assertTrue(all(v is False for v in manifest["unqualified_scopes"].values()))
        for fkey in (
            "physical_device_tested",
            "default_board_profile_qualified",
            "pmic_analog_behavior_verified",
            "battery_electrochemical_accuracy_verified",
            "panel_optical_output_verified",
        ):
            self.assertIs(manifest["unqualified_scopes"][fkey], False)

        archive_raw = archive_path.read_bytes()
        self.assertEqual(identity(archive_raw), short(manifest["archive"]))

        entries = {row["path"]: row for row in manifest["members"]}
        self.assertEqual(len(entries), len(manifest["members"]))
        self.assertEqual(len(entries), 18)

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
                self.assertFalse(raw.startswith((b"\x7fELF", b"\xd0\x0d\xfe\xed", b"\x1f\x8b", b"070701")))
                self.assertNotIn(b"\x00", raw)
                self.assertIsNone(token_re.search(raw), f"token leak in {row.name}")
                self.assertIsNone(key_re.search(raw), f"key leak in {row.name}")
                self.assertIsNone(mac_re.search(raw), f"MAC leak in {row.name}")
                raw.decode("utf-8")
                contents[row.name] = raw

        for rel_path, expected in manifest["public_sources"].items():
            self.assertEqual(identity((REPO / rel_path).read_bytes()), expected, rel_path)
        for doc_key in ("readme", "workflow"):
            row = manifest[doc_key]
            self.assertEqual(identity((REPO / row["path"]).read_bytes()), short(row), doc_key)

        initrd_rec = json.loads(contents["lifecycle-initrd/initrd-result.json"])
        self.assertTrue(ib.validate_completed_initrd_receipt(initrd_rec, initrd_rec["recipe"]["sha256"]))
        bad_initrd = copy.deepcopy(initrd_rec)
        bad_initrd["battery_electrochemical_accuracy_verified"] = True
        with self.assertRaisesRegex(ValueError, "battery_electrochemical_accuracy_verified must be False"):
            ib.validate_completed_initrd_receipt(bad_initrd, initrd_rec["recipe"]["sha256"])

        converged = json.loads(contents["converged-closure/guest-result.json"])
        self.assertTrue(val.validate_completed_closure_receipt(converged))
        self.assertEqual(identity(contents["converged-closure/serial.log"]), short(converged["serial"]))
        self.assertEqual(identity(contents["converged-closure/stderr.log"]), short(converged["stderr"]))
        self.assertEqual(contents["converged-closure/stderr.log"], b"")
        self.assertIn(b"0", contents["converged-closure/outer.exit"])

        for fkey in (
            "physical_device_tested",
            "default_board_profile_qualified",
            "pmic_analog_behavior_verified",
            "battery_electrochemical_accuracy_verified",
            "panel_optical_output_verified",
            "touch_sensor_firmware_executed",
            "kernel_recompiled",
        ):
            bad = copy.deepcopy(converged)
            bad[fkey] = True
            with self.assertRaisesRegex(ValueError, fkey):
                val.validate_completed_closure_receipt(bad)

        with tarfile.open(fileobj=io.BytesIO(PR61_ARCHIVE.read_bytes()), mode="r:gz") as pr61_tar:
            pr61_serial = pr61_tar.extractfile("converged-reference/serial.log").read()
        with tarfile.open(fileobj=io.BytesIO(PR62_ARCHIVE.read_bytes()), mode="r:gz") as pr62_tar:
            pr62_serial = pr62_tar.extractfile("converged-closure/serial.log").read()
        with tarfile.open(fileobj=io.BytesIO(PR63_ARCHIVE.read_bytes()), mode="r:gz") as pr63_tar:
            pr63_serial = pr63_tar.extractfile("converged-closure/serial.log").read()

        pr61_audit = val.audit_board_peripherals_serial_log(pr61_serial)
        pr62_audit = val.audit_board_peripherals_serial_log(pr62_serial)
        pr63_audit = val.audit_board_peripherals_serial_log(pr63_serial)
        cur_audit = val.audit_board_peripherals_serial_log(contents["converged-closure/serial.log"])
        cmp_res = val.validate_board_peripherals_serial_comparison(pr61_audit, pr62_audit, pr63_audit, cur_audit)
        self.assertEqual(cmp_res, {
            "pr61_i2c_missing_endpoint_errors": 1,
            "pr62_i2c_missing_endpoint_errors": 6,
            "pr63_i2c_missing_endpoint_errors": 6,
            "current_fsa4480_enodev_errors": 0,
            "current_mm8013_enxio_errors": 0,
            "current_i2c_missing_endpoint_errors": 0,
            "current_adc5_thermal_errors": 0,
            "verified_boots": 3,
        })

        injected_fsa = contents["converged-closure/serial.log"] + b"[    5.815050] fsa4480 19-0042: error -ENODEV: FSA4480 not found\n"
        with self.assertRaisesRegex(ValueError, "expected zero fsa4480_enodev_not_found"):
            val.validate_board_peripherals_serial_comparison(
                pr61_audit, pr62_audit, pr63_audit, val.audit_board_peripherals_serial_log(injected_fsa)
            )

        injected_mm = contents["converged-closure/serial.log"] + b"[    6.837974] mm8013 3-0055: error -ENXIO: MM8013 not found\n"
        with self.assertRaisesRegex(ValueError, "expected zero mm8013_enxio_not_found"):
            val.validate_board_peripherals_serial_comparison(
                pr61_audit, pr62_audit, pr63_audit, val.audit_board_peripherals_serial_log(injected_mm)
            )

        verify_git_add_only()


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--verify-git-add-only":
        verify_git_add_only()
        print("Verified strict add-only provenance against PR #62 and PR #63 anchors.")
    else:
        unittest.main()
