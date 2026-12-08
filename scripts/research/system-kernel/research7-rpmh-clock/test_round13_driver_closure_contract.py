#!/usr/bin/env python3
"""Unit tests for Round 13: NT36523 stylus battery power_supply, CTN730 WLC-HCI
state machine & power_supply, Giantec GT9772 VCM + SK Hynix HI-1339 skeleton +
S5K4H7 Linux 6.12 compat fix, ALSA UCM2 quad-TFA9894 draft, read-only stock
A-slot SHA-256 baseline, real Linux 6.12.114 ARM64 build receipts, and strict
add-only provenance against PR #62..PR #72 anchors.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round13_driver_closure_validators as val


class TestRound13DriverClosureContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_round13_contract_patches_host_c11_cameras_ucm2_and_baseline_pass(self) -> None:
        r11.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round13_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 9)
        self.assertTrue(report["patches"]["nvt_standalone_and_full_ok"])
        self.assertTrue(report["patches"]["ctn730_state_machine_ok"])
        self.assertTrue(report["patches"]["media_kbuild_wiring_ok"])
        self.assertTrue(report["patches"]["s5k4h7_6_12_compat_ok"])
        self.assertTrue(report["host_c11"]["host_c11_werror_ok"])
        self.assertTrue(report["cameras"]["gt9772_ok"])
        self.assertTrue(report["cameras"]["hi1339_ok"])
        self.assertTrue(report["ucm2_and_baseline"]["ucm2_ok"])
        self.assertTrue(report["ucm2_and_baseline"]["stock_a_slot_baseline_ok"])
        self.assertEqual(report["build_receipt"]["dtb_bytes"], 131021)
        self.assertEqual(report["build_receipt"]["modules_count"], 5)

    def test_rejects_overclaims_and_hardware_regressions(self) -> None:
        for flag in (
            "device_flashed_or_modified",
            "ctn730_flash_write_enabled",
            "ctn730_cn_test_invoked",
            "hi1339_streaming_implemented",
            "ucm2_runtime_verified_on_mainline_tb371fc",
        ):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round13_contract(bad, val.REPO_ROOT)

        bad_gt = copy.deepcopy(self.contract)
        bad_gt["camera_driver_closure"]["gt9772_vcm"]["dac_max"] = 4095
        with self.assertRaisesRegex(ValueError, "GT9772"):
            val.validate_round13_contract(bad_gt, val.REPO_ROOT)

        bad_ucm = copy.deepcopy(self.contract)
        bad_ucm["audio_ucm2_draft"]["tfa9894_slots"][1]["i2c_addr_7bit_hex"] = "0x35"
        with self.assertRaisesRegex(ValueError, "TFA9894 slot table"):
            val.validate_round13_contract(bad_ucm, val.REPO_ROOT)

        bad_part = copy.deepcopy(self.contract)
        bad_part["stock_a_slot_baseline"]["partitions"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "baseline manifest mismatch"):
            val.validate_round13_contract(bad_part, val.REPO_ROOT)

    def test_readme_exists_and_is_sanitized(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        text = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(text, str(val.README_PATH))
        for token in (
            "0001-input-nt36523-stylus-battery-power-supply.patch",
            "0002-misc-ctn730-wlc-power-supply-state-machine.patch",
            "0003-media-i2c-wire-gt9772-vcm-and-hi1339-skeleton.patch",
            "0004-media-i2c-s5k4h7-linux-6.12-clk-get-compat.patch",
            "gt9772.c",
            "hi1339.c",
            "TB371FC.conf",
            "HiFi.conf",
            "tb371fc-stock-a-slot-sha256-baseline.json",
            "devm_v4l2_sensor_clk_get",
            "devm_clk_get",
            "131,021",
            "af35bebe6a53a2a60a68726cdf7881ad4418b47edee2a457272e1c77668923a0",
            "78ba0f4f75bec85a80155a9e9ea8fa19546bbd88598a7923a16b069404899a9a",
            "0x015e",
            "0x1339",
            "PRI_TDM_RX_0",
        ):
            self.assertIn(token, text)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70/#71/#72 anchors"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound13DriverClosureContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
