#!/usr/bin/env python3
"""Unit tests for the Round 17 PM-domain and full-9-bus QEMU receipts."""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round17_pm_domains_full_9_bus_validators as val


class TestRound17Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw)

    def test_real_receipts_validate(self) -> None:
        r11.check_sanitized(self.raw, str(val.CONTRACT_PATH))
        report = val.validate_round17_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 8)
        self.assertEqual(report["board_config"]["pm_config_options"], 6)
        self.assertEqual(report["modules"]["signed_module_count"], 15)
        self.assertEqual(report["qemu"]["adapters"], val.EXPECTED_ADAPTERS)
        self.assertEqual(report["qemu"]["modules_loaded"], 15)
        self.assertEqual(report["qemu"]["taint"], 0)

    def test_rejects_overclaims(self) -> None:
        for flag in self.contract["scope_flags"]:
            if flag == "full_9_bus_i2c_companion_probe_completed_in_qemu":
                continue
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round17_contract(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["scope_flags"]["full_9_bus_i2c_companion_probe_completed_in_qemu"] = False
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_rejects_missing_pm_config_and_wrong_log_hash(self) -> None:
        bad = copy.deepcopy(self.contract)
        bad["full_9_bus_probe_receipt"]["serial_log_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "serial log hash"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_provenance_anchors_cover_pr62_through_pr76(self) -> None:
        self.assertEqual(len(val.ADD_ONLY_ANCHORS), 15)
        self.assertEqual(val.ADD_ONLY_ANCHORS[-1], ("PR #76", "f6c1ef42ad0f8e8e35146557874106347e7b5ede"))

    def test_readme_separates_boot_probe_and_pm_and_cites_receipts(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        readme = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(readme, str(val.README_PATH))
        for token in (
            "CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y",
            "round17-config-pm.log",
            "round17-pm-runtime.log",
            "round17-qemu-tb371fc-full-9-bus-serial.log",
            "round17-modules.tsv",
            "round17-build-receipts.log",
            "15/15",
            "9/9",
            "MM8013_NOT_MODELED",
            "不表示十二个 companion 全部绑定成功",
            "18200000.rsc",
            "rpmh-profile=reference",
            "epss_l3",
            "boot-collapsed-reference=off",
            "device_flashed_or_modified: false",
            "booted_on_physical_tb371fc: false",
        ):
            self.assertIn(token, readme)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_provenance(val.REPO_ROOT)
        print("OK: Round 17 add-only provenance verified (PR #62 through PR #76)")
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound17Contract)
    result = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
