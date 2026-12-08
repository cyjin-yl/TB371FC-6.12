#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests and strict add-only provenance guard for TB371FC Round 7 contracts."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import stock_dt_driver_analysis_validators as val  # noqa: E402

CONTRACT_PATH = HERE / "tb371fc_round7_stock_dt_driver_contract.json"
DTS_PATH = REPO / val.MAINLINE_DTS_REL
BASELINE_PATH = REPO / val.LIVE_BASELINE_REL
PANEL_C_PATH = REPO / val.BACKPORT_PANEL_REL
PS5169_DTS_PATH = REPO / val.BACKPORT_PS5169_DTS_REL
README_PATH = REPO / "docs/research/2026-12-08/README-round7-stock-dt-driver-analysis.md"

ANCHOR_COMMITS = (
    "6a88659f20eb8243d2a6459ce092137213af6bd7",  # PR #62
    "af5b336e2965a943f9017cf90c9d8bb1cfac60e8",  # PR #63
    "3176bad56e1ace84a7f9000e106b30dab9c00e5e",  # PR #64
    "af7d8b924a607f4a160a554e73c998bc2967c8a1",  # PR #65
    "df8f25aa25bf67d0422d9282309547f72414011e",  # PR #66
)


def verify_git_add_only() -> None:
    checked = 0
    for base in ANCHOR_COMMITS:
        probe = subprocess.run(
            ["git", "-C", str(REPO), "cat-file", "-e", f"{base}^{{commit}}"],
            capture_output=True,
        )
        if probe.returncode == 0:
            checked += 1
            diff_out = subprocess.check_output(
                ["git", "-C", str(REPO), "diff", "--name-status", base, "HEAD"],
                text=True,
            ).splitlines()
            for line in diff_out:
                status, _, _ = line.partition("\t")
                if status != "A":
                    raise AssertionError(
                        f"Strict add-only provenance violated vs {base}: {line}"
                    )
    if checked == 0:
        raise AssertionError("No anchor commits present in git history to verify add-only provenance")


class TestRound7StockDtDriverAnalysisContract(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT_PATH.read_text())
        self.dts_text = DTS_PATH.read_text()
        self.baseline_text = BASELINE_PATH.read_text()
        self.panel_c_text = PANEL_C_PATH.read_text()
        self.ps5169_dts_text = PS5169_DTS_PATH.read_text()

    def _validate(self, contract: dict) -> dict:
        return val.validate_round7_contract(
            contract,
            self.dts_text,
            self.baseline_text,
            self.panel_c_text,
            self.ps5169_dts_text,
        )

    def test_round7_contract_validates_all_subsystems(self):
        res = self._validate(self.contract)
        self.assertFalse(res["physical_device_tested"])
        self.assertEqual(res["tianma_refresh_modes_hz"], [120, 144, 60, 30])
        self.assertEqual(res["tfa9894_container"], "tfa98xx_QS.cnt")
        self.assertEqual(res["tfa9894_swapped_mainline_addrs"], ["0x35", "0x37"])
        self.assertEqual(
            res["camera_regulator_conflicts"],
            [
                "front_hi1339.cam_vdig:vreg_l2c_1p2",
                "rear_s5k4h7.cam_vaf:vreg_l7c_2p9",
                "rear_s5k4h7.cam_vana:vreg_l13a_3p0",
            ],
        )

    def test_readme_exists_and_contains_key_findings_without_sensitive_data(self):
        self.assertTrue(README_PATH.is_file())
        text = README_PATH.read_text()
        val.validate_no_sensitive_identifiers(text)
        for needle in (
            "Tianma NT36532",
            "tfa98xx_QS.cnt",
            "GPIO 71",
            "PRI_TDM_RX_0",
            "0x35",
            "0x37",
            "PS5169",
            "ssusb redriver hq",
            "CTN730",
            "SMB1396",
            "RTC6226",
            "S5K4H7",
            "HI1339",
        ):
            self.assertIn(needle, text)

    def test_rejects_tianma_timing_or_dsc_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["tianma_nt36532_dual_dsi_panel"]["dsc"]["slice_width"] = 720
        with self.assertRaisesRegex(ValueError, "slice_width"):
            self._validate(bad)

        bad2 = copy.deepcopy(self.contract)
        bad2["subsystems"]["tianma_nt36532_dual_dsi_panel"]["supported_refresh_modes"][1]["pen_refresh_reg_b3_hex"] = "0x40"
        with self.assertRaisesRegex(ValueError, "0xb3"):
            self._validate(bad2)

    def test_rejects_tfa9894_gpio71_or_slot_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["quad_tfa9894_smart_amps"]["speaker_id_selection"]["observed_gpio_level"] = 0
        with self.assertRaisesRegex(ValueError, "does not match GPIO-71"):
            self._validate(bad)

        bad2 = copy.deepcopy(self.contract)
        bad2["subsystems"]["quad_tfa9894_smart_amps"]["amplifiers"][1]["tdm_unique_slot_0x24_15_12"] = 0
        with self.assertRaisesRegex(ValueError, "must cover 0..3"):
            self._validate(bad2)

    def test_rejects_ps5169_or_camera_regulator_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["ssusb_redriver_ps5169_vs_nb7vpq904m"]["orphaned_nb7vpq904m"]["stock_bound_driver"] = "nb7vpq904m"
        with self.assertRaisesRegex(ValueError, "unbound"):
            self._validate(bad)

        bad2 = copy.deepcopy(self.contract)
        bad2["subsystems"]["cameras_s5k4h7_and_hi1339"]["front_hi1339"]["supplies"]["cam_vdig"]["mainline_min_uv"] = 1100000
        with self.assertRaisesRegex(ValueError, "min-uV drift"):
            self._validate(bad2)

    def test_rejects_overclaimed_scope_flags_and_sensitive_leaks(self):
        for flag in ("physical_device_tested", "vendor_binaries_committed", "quad_tfa9894_audio_playback_verified"):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "must remain false"):
                self._validate(bad)

        bad_leak = copy.deepcopy(self.contract)
        bad_leak["anchors"]["leak"] = "androidboot.serialno=TEST1234"
        with self.assertRaisesRegex(ValueError, "sensitive pattern"):
            self._validate(bad_leak)


if __name__ == "__main__":
    if "--verify-git-add-only" in sys.argv:
        verify_git_add_only()
        print("OK: strict add-only provenance verified against PR #62/#63/#64/#65/#66 anchors")
        sys.exit(0)
    unittest.main()
