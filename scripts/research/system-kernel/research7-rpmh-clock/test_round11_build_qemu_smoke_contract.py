#!/usr/bin/env python3
"""Unit tests for Round 11: Linux 6.12.114 ARM64 cross-compile receipt,
TFA98xx Linux 6.12 compatibility patch, live QEMU virt zero-taint 5-module
`finit_module()` boot smoke log, mkbootimg v2 dry-run sizing, and strict
add-only provenance against PR #62 through PR #70.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as val


class TestRound11BuildQemuSmokeContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_contract_is_sanitized_and_fully_valid(self) -> None:
        val.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round11_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["applied_patches_verified"], 21)
        self.assertEqual(report["copied_sources_verified"], 5)
        self.assertTrue(report["compat_patch"]["compat_patch_ok"])
        self.assertTrue(report["qemu_serial"]["serial_log_ok"])
        self.assertEqual(report["qemu_serial"]["tainted"], 0)
        self.assertEqual(len(report["qemu_serial"]["proc_modules"]), 5)

    def test_rejects_overclaims_and_regressions(self) -> None:
        overclaim_hw = copy.deepcopy(self.contract)
        overclaim_hw["scope_flags"]["physical_hardware_tested"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round11_contract(overclaim_hw, val.REPO_ROOT)

        overclaim_tb371fc = copy.deepcopy(self.contract)
        overclaim_tb371fc["scope_flags"]["custom_qemu_tb371fc_machine_executed"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round11_contract(overclaim_tb371fc, val.REPO_ROOT)

        bad_machine = copy.deepcopy(self.contract)
        bad_machine["qemu_smoke_test"]["qemu_machine"] = "tb371fc"
        with self.assertRaisesRegex(ValueError, "qemu_machine"):
            val.validate_round11_contract(bad_machine, val.REPO_ROOT)

        bad_tfa = copy.deepcopy(self.contract)
        bad_tfa["build_outputs"]["dtbs"]["round8_round10_fixups"]["verified_fixes"][
            "tfa9894_slot_order"
        ][1]["addr"] = "0x35"
        with self.assertRaisesRegex(ValueError, "TFA9894"):
            val.validate_round11_contract(bad_tfa, val.REPO_ROOT)

        bad_1c = copy.deepcopy(self.contract)
        bad_1c["build_outputs"]["dtbs"]["round8_round10_fixups"]["verified_fixes"][
            "ps5169_old_1c_nodes"
        ] = ["/soc@0/geniqup@8c0000/i2c@888000/typec-mux@1c"]
        with self.assertRaisesRegex(ValueError, "@1c"):
            val.validate_round11_contract(bad_1c, val.REPO_ROOT)

        bad_boot = copy.deepcopy(self.contract)
        bad_boot["mkbootimg_v2_dry_run"]["signed_initrd_boot_img"]["boot_img_bytes"] = 104857600
        with self.assertRaisesRegex(ValueError, "96 MiB"):
            val.validate_round11_contract(bad_boot, val.REPO_ROOT)

        bad_log_sha = copy.deepcopy(self.contract)
        bad_log_sha["qemu_smoke_test"]["signed_zero_taint_run"]["serial_log_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            val.validate_round11_contract(bad_log_sha, val.REPO_ROOT)

    def test_rejects_sensitive_or_host_path_leaks(self) -> None:
        for sample in (
            "/home/exampleuser/secret",
            "/tank/private/path",
            "serial=dev_0123456789abcdef0123456789abcdef",
            "host=localhost-0000",
            "persist.adb.wifi.guid=demo",
        ):
            with self.assertRaises(ValueError):
                val.check_sanitized(sample, "synthetic")

    def test_readme_exists_and_is_sanitized(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        text = val.README_PATH.read_text(encoding="utf-8")
        val.check_sanitized(text, str(val.README_PATH))
        for token in (
            "6.12.114-tb371fc-round11",
            "0001-asoc-tfa98xx-linux-6.12-compat.patch",
            "snd_soc_component_get_dapm",
            "snd-soc-tas2783-sdw-y",
            "3058c5b056bb4f461a33ed5551dd4265a7e406ab7e7c3f2e696eee03fada4dbc",
            "a7a74ae37545e906cabd53ed8439850a789a35389f5872df816f38a652f28e25",
            "128,722",
            "TFA98XX driver version v6.7.14",
            "TB371FC_R11_EL0_READY",
            "16,330,752",
            "-machine virt",
            "Permission denied",
        ):
            self.assertIn(token, text)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70 anchors"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound11BuildQemuSmokeContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
