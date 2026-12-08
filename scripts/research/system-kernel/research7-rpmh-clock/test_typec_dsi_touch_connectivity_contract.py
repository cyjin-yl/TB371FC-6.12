#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests and strict add-only provenance guard for TB371FC Round 6 contracts."""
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

import typec_dsi_touch_connectivity_validators as val  # noqa: E402

CONTRACT_PATH = HERE / "tb371fc_round6_typec_dsi_touch_connectivity_contract.json"
DTS_PATH = REPO / val.MAINLINE_DTS_REL
BASELINE_PATH = REPO / val.LIVE_BASELINE_REL
README_PATH = REPO / "docs/research/2026-12-08/README-typec-dsi-touch-connectivity-contract.md"

ANCHOR_COMMITS = (
    "6a88659f20eb8243d2a6459ce092137213af6bd7",  # PR #62
    "af5b336e2965a943f9017cf90c9d8bb1cfac60e8",  # PR #63
    "3176bad56e1ace84a7f9000e106b30dab9c00e5e",  # PR #64
    "af7d8b924a607f4a160a554e73c998bc2967c8a1",  # PR #65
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


class TestRound6TypecDsiTouchConnectivityContract(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT_PATH.read_text())
        self.dts_text = DTS_PATH.read_text()
        self.baseline_text = BASELINE_PATH.read_text()

    def test_round6_contract_aligns_with_mainline_dts_and_live_baseline(self):
        res = val.validate_round6_contract(self.contract, self.dts_text, self.baseline_text)
        self.assertTrue(res["dts_aligned"])
        self.assertFalse(res["physical_device_tested"])
        self.assertEqual(res["remoteprocs_verified"], ["adsp", "cdsp", "slpi"])
        self.assertEqual(res["open_gap_count"], 2)

    def test_readme_exists_and_contains_no_sensitive_identifiers(self):
        self.assertTrue(README_PATH.is_file())
        text = README_PATH.read_text()
        val.validate_no_sensitive_identifiers(text)
        for needle in ("NB7VPQ904M", "FSA4480", "NT36532", "QCA6390", "CTN730", "SMB1396"):
            self.assertIn(needle, text)

    def test_rejects_nb7vpq904m_lane_or_address_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["typec_dp_sbu_graph"]["nb7vpq904m_redriver"]["data_lanes"] = [3, 2, 1, 0]
        with self.assertRaisesRegex(ValueError, "data-lanes mismatch"):
            val.validate_round6_contract(bad, self.dts_text, self.baseline_text)

    def test_rejects_pcie1_wake_gpio_collision_with_ctn730(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["qca6390_connectivity_and_remoteprocs"]["pcie1_wifi"]["wake_tlmm_gpio"] = 84
        with self.assertRaisesRegex(ValueError, "pcie1 wake GPIO mismatch"):
            val.validate_round6_contract(bad, self.dts_text, self.baseline_text)

    def test_rejects_overclaimed_scope_flags(self):
        for flag in ("physical_device_tested", "dp_alt_mode_link_verified", "native_dual_dsi_panel_verified"):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "must remain false"):
                val.validate_round6_contract(bad, self.dts_text, self.baseline_text)

    def test_rejects_sensitive_identifier_leak(self):
        bad = copy.deepcopy(self.contract)
        bad["anchors"]["leak"] = "aa:bb:cc:dd:ee:ff"
        with self.assertRaisesRegex(ValueError, "sensitive pattern"):
            val.validate_round6_contract(bad, self.dts_text, self.baseline_text)


if __name__ == "__main__":
    if "--verify-git-add-only" in sys.argv:
        verify_git_add_only()
        print("OK: strict add-only provenance verified against PR #62/#63/#64/#65 anchors")
        sys.exit(0)
    unittest.main()
