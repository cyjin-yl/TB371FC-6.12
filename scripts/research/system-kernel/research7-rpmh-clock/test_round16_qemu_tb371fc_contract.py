#!/usr/bin/env python3
"""Unit tests for Round 16: real Linux 6.12.114 QEMU `-M tb371fc` (PR #123)
live boot receipt, complete board DTS closure (shared KTZ8866 `backlight_hwen`
regulator, PS5169 `parade,soft-reset`, `&sdhc_2` microSD, `&camss`/MCLK/rear
EEPROM, `&usb_1_dwc3` SuperSpeed+, `serial0 = &uart12`), QEMU full-9-bus
overlay DTS (`&epss_l3` disabled fix), `ctn730-wlc` `reset-gpios` + DT IRQ
trigger patch, 11 RSA-SHA512 signed `.ko` build receipts, and strict add-only
provenance against all 14 anchors (PR #62..PR #75).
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
import round16_qemu_tb371fc_validators as val


class TestRound16QemuTb371fcContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_round16_contract_dts_patch_and_serial_log_pass(self) -> None:
        r11.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round16_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 5)
        self.assertTrue(report["ctn730_patch"]["ctn730_patch_ok"])
        self.assertTrue(report["serial_log"]["serial_log_ok"])
        self.assertEqual(report["serial_log"]["lines"], 430)
        self.assertTrue(report["dts_builds"]["round16_complete_dtb_ok"])
        self.assertTrue(report["dts_builds"]["round16_qemu_dtb_ok"])

    def test_rejects_overclaims_and_regressions(self) -> None:
        for flag in (
            "device_flashed_or_modified",
            "booted_on_physical_tb371fc",
            "full_9_bus_i2c_companion_probe_completed_in_qemu",
            "sdcc2_card_io_tested_on_mainline",
            "camera_streaming_tested_on_mainline",
            "ctn730_wireless_charging_tested_on_physical_hardware",
            "backlight_hardware_pwm_tested_on_physical_hardware",
            "proprietary_firmware_blobs_committed",
        ):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round16_contract(bad, val.REPO_ROOT)

        bad_sd2 = copy.deepcopy(self.contract)
        bad_sd2["sdcc2_camera_usb_closure"]["sdhc_2"]["cd_gpio"] = 99
        with self.assertRaisesRegex(ValueError, "hardware closure"):
            val.validate_round16_contract(bad_sd2, val.REPO_ROOT)

        bad_mods = copy.deepcopy(self.contract)
        bad_mods["round16_kernel_and_signed_modules_receipt"]["signed_module_count"] = 10
        with self.assertRaisesRegex(ValueError, "kernel/modules"):
            val.validate_round16_contract(bad_mods, val.REPO_ROOT)

    def test_add_only_anchor_count_covers_pr62_through_pr75(self) -> None:
        self.assertEqual(len(val.ADD_ONLY_ANCHORS), 14)
        self.assertEqual(val.ADD_ONLY_ANCHORS[0][0], "PR #62")
        self.assertEqual(val.ADD_ONLY_ANCHORS[-1], ("PR #75", "e67e3a290da5dba3157a42292f1fae6b317a19bb"))

    def test_readme_exists_is_sanitized_and_cites_receipts(self) -> None:
        self.assertTrue(val.README_PATH.is_file(), f"Missing README: {val.README_PATH}")
        readme = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(readme, str(val.README_PATH))
        for token in (
            "sm8250-lenovo-tb371fc-round16-complete-6.12.dts",
            "sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts",
            "0001-misc-ctn730-wlc-accept-reset-gpios-and-dt-irq-type.patch",
            "round16-qemu-tb371fc-init.c",
            "round16-qemu-tb371fc-boot-serial.log",
            "6.12.114-tb371fc-round16",
            "fdd571ac907aa8fa11d5270a264a628bbc3941a01e1ee335639f71c23e539963",
            "ac453a5b4651f53d48dd11a8767a3ea1faddf6a2583af9669ca69478def15d05",
            "0x8804000",
            "GPIO 14",
            "GPIO 75",
            "GPIO 54",
            "epss_l3",
            "0x96000210",
            "CONFIG_ARM_PSCI_CPUIDLE_DOMAIN",
            "11/11",
        ):
            self.assertIn(token, readme)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70/#71/#72/#73/#74/#75 anchors (14/14)"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound16QemuTb371fcContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
