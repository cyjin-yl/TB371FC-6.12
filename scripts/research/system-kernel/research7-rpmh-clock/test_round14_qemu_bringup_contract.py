#!/usr/bin/env python3
"""Unit tests for Round 14: live QEMU `-M virt` 12-module signed load/unload
evidence, Round 14 bring-up DTS (`ramoops@b0100000`, dual-channel PM8150L
flash LED, GT9772 VCM, 27 W fixed USB-PD PDOs, 4-lane DP, wakeup metadata),
`DRM_DISPLAY_DP_HELPER` Kconfig patch, non-destructive preflight checker &
runbook, and strict add-only provenance against PR #62..PR #73 anchors.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round14_qemu_bringup_validators as val


class TestRound14QemuBringupContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_round14_contract_qemu_log_dts_preflight_and_kconfig_pass(self) -> None:
        r11.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round14_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 6)
        self.assertEqual(report["qemu"]["modules_loaded_and_unloaded"], 12)
        self.assertEqual(report["qemu"]["tainted_loaded"], 0)
        self.assertEqual(report["qemu"]["tainted_final"], 0)
        self.assertTrue(report["qemu"]["clean_power_down"])
        self.assertTrue(report["kconfig_patch"]["kconfig_patch_ok"])
        self.assertTrue(report["dts_and_preflight"]["round14_dtb_ok"])
        self.assertTrue(report["dts_and_preflight"]["boot_v2_preflight_ok"])

    def test_preflight_rejects_destructive_flash_commands_and_bad_backups(self) -> None:
        pf = val.load_preflight_module(val.REPO_ROOT)
        with self.assertRaisesRegex(ValueError, "Forbidden destructive command"):
            pf.verify_non_destructive_command_plan(["fastboot flash boot_a boot.img"])
        with self.assertRaisesRegex(ValueError, "Forbidden destructive command"):
            pf.verify_non_destructive_command_plan(["dd if=boot.img of=/dev/block/boot_a"])
        with self.assertRaisesRegex(ValueError, "RAM-only"):
            pf.verify_non_destructive_command_plan(["adb reboot bootloader"])
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "Missing stock backup dump"):
                pf.verify_backup_dir(pathlib.Path(td))

    def test_rejects_overclaims_and_hardware_regressions(self) -> None:
        for flag in (
            "device_flashed_or_modified",
            "booted_on_physical_tb371fc",
            "fastboot_boot_executed_on_hardware",
            "ramoops_verified_on_physical_warm_reboot",
            "qemu_custom_tb371fc_machine_used",
        ):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round14_contract(bad, val.REPO_ROOT)

        bad_ramoops = copy.deepcopy(self.contract)
        bad_ramoops["peripheral_and_ramoops_closure"]["ramoops_reserved_memory"]["ramoops_base_hex"] = "0xb0000000"
        with self.assertRaisesRegex(ValueError, "ramoops base"):
            val.validate_round14_contract(bad_ramoops, val.REPO_ROOT)

        bad_flash = copy.deepcopy(self.contract)
        bad_flash["peripheral_and_ramoops_closure"]["pm8150l_rear_flash_leds"]["torch_max_ma"] = 1000
        with self.assertRaisesRegex(ValueError, "PM8150L flash"):
            val.validate_round14_contract(bad_flash, val.REPO_ROOT)

        bad_pd = copy.deepcopy(self.contract)
        bad_pd["peripheral_and_ramoops_closure"]["usb_c_and_dp_alt_mode"]["max_sink_power_mw"] = 60000
        with self.assertRaisesRegex(ValueError, "USB-PD sink"):
            val.validate_round14_contract(bad_pd, val.REPO_ROOT)

    def test_readme_and_runbook_exist_and_are_sanitized(self) -> None:
        for path in (val.README_PATH, val.RUNBOOK_PATH):
            self.assertTrue(path.is_file(), f"Missing doc: {path}")
            text = path.read_text(encoding="utf-8")
            r11.check_sanitized(text, str(path))
        readme = val.README_PATH.read_text(encoding="utf-8")
        for token in (
            "6.12.114-tb371fc-round14",
            "round14-qemu-boot-serial.log",
            "sm8250-lenovo-tb371fc-round14-bringup-6.12.dts",
            "0001-drm-panel-nt36523-select-drm-display-dp-helper.patch",
            "tb371fc-bringup-preflight.py",
            "tb371fc-non-destructive-bringup-runbook.md",
            "0xb0100000",
            "0xb0000000",
            "500 mA",
            "1500 mA",
            "27 W",
            "8-0042",
            "L11C",
            "96ce49ad7256a7243f39be9ff6d2c5cc76b10a18fcb7aaf0708f37fa56b4d8d7",
            "63e54528072b3d2abddddf66003625aea77911db8a81f4387643de2ec84eed4b",
        ):
            self.assertIn(token, readme)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70/#71/#72/#73 anchors"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound14QemuBringupContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
