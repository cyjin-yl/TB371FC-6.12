#!/usr/bin/env python3
"""Unit tests for Round 9: real cpp+dtc DTB build & FDT property checks,
driver fixup patches (git apply + host C compile), firmware inventory, and
strict add-only provenance against PR #62-#68.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round9_dtb_and_patches_validators as val


class TestRound9DtbAndPatchesContract(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = json.loads(val.CONTRACT_PATH.read_text(encoding="utf-8"))

    def test_round9_contract_dtb_build_and_driver_patches_validate(self) -> None:
        report = val.validate_round9_contract(self.contract, val.REPO_ROOT)
        self.assertGreater(report["dtb"]["base_dtb_bytes"], 10000)
        self.assertGreater(report["dtb"]["round8_dtb_bytes"], report["dtb"]["base_dtb_bytes"])
        self.assertTrue(report["patches"]["ps5169_git_apply_ok"])
        self.assertTrue(report["patches"]["ps5169_existing_host_test_ok"])
        self.assertTrue(report["patches"]["ps5169_r9_probe_soft_reset_lfps_ok"])
        self.assertTrue(report["patches"]["panel_git_apply_ok"])
        self.assertTrue(report["patches"]["panel_stacks_cleanly_with_0022_ok"])
        self.assertTrue(report["patches"]["panel_r9_144hz_b3_host_test_ok"])

    def test_rejects_broken_dtb_property_expectation(self) -> None:
        broken = copy.deepcopy(self.contract)
        broken["dtb_compilation_verification"]["compiled_dtb_assertions"]["camera_regulator_floors_uv"][
            "vreg_l13a_3p0"
        ]["fixed_min_uv"] = 3008000
        with self.assertRaisesRegex(ValueError, "Camera regulator vreg_l13a_3p0"):
            val.validate_round9_contract(broken, val.REPO_ROOT)

        broken2 = copy.deepcopy(self.contract)
        broken2["dtb_compilation_verification"]["compiled_dtb_assertions"]["tfa9894_35_fixed_prefix"] = (
            "Primary Right"
        )
        with self.assertRaisesRegex(ValueError, "0x35 prefix swap fix"):
            val.validate_round9_contract(broken2, val.REPO_ROOT)

    def test_rejects_anchor_sha_tampering(self) -> None:
        tampered = copy.deepcopy(self.contract)
        tampered["anchors"]["round9_ps5169_patch_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Anchor SHA256 mismatch"):
            val.validate_round9_contract(tampered, val.REPO_ROOT)

    def test_rejects_overclaimed_scope_and_sensitive_leaks(self) -> None:
        overclaim = copy.deepcopy(self.contract)
        overclaim["scope_flags"]["native_144hz_scanout_verified"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round9_contract(overclaim, val.REPO_ROOT)

        for bad_sample in (
            "mac=aa:bb:cc:dd:ee:ff",
            "persist.adb.wifi.guid=adb-TEST1234-ABCD",
            "token ghp_0123456789abcdef0123456789",
        ):
            with self.assertRaisesRegex(ValueError, "Sensitive leak"):
                val.check_no_sensitive_leaks(bad_sample, "synthetic-negative-control")

    def test_rejects_missing_required_firmware_or_fake_modem(self) -> None:
        bad_fw = copy.deepcopy(self.contract)
        bad_fw["stock_firmware_and_subsystem_inventory"]["live_msm_subsystems"].append(
            {"subsys": "subsys11", "name": "modem", "state": "ONLINE", "fw_prefix": "modem"}
        )
        with self.assertRaisesRegex(ValueError, "Live msm_subsys inventory mismatch"):
            val.validate_round9_contract(bad_fw, val.REPO_ROOT)

        missing_bt = copy.deepcopy(self.contract)
        missing_bt["stock_firmware_and_subsystem_inventory"]["linux_6_12_boot_firmware_dependencies"] = [
            row
            for row in missing_bt["stock_firmware_and_subsystem_inventory"][
                "linux_6_12_boot_firmware_dependencies"
            ]
            if "Bluetooth" not in row["subsystem"]
        ]
        with self.assertRaisesRegex(ValueError, "Missing required mainline 6.12 firmware path"):
            val.validate_round9_contract(missing_bt, val.REPO_ROOT)

    def test_readme_exists_and_is_sanitized(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        text = val.README_PATH.read_text(encoding="utf-8")
        val.check_no_sensitive_leaks(text, str(val.README_PATH))
        for token in (
            "sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts",
            "0001-usb-typec-ps5169-tb371fc-lfps-and-soft-reset.patch",
            "0002-drm-panel-nt36523-tianma-144hz-b3-selector.patch",
            "parade,fine-tune-lfps-swing",
            "0x9d",
            "0xb3",
            "1030248",
            "17cb:1101",
            "pil-squasher",
            "htbtfw20.tlv",
            "tfa98xx_QS.cnt",
            "novatek_ts_tm_fw_6.bin",
        ):
            self.assertIn(token, text)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print("OK: strict add-only provenance verified against PR #62/#63/#64/#65/#66/#67/#68 anchors")
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound9DtbAndPatchesContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
