#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests and strict add-only provenance guard for TB371FC Round 8 contracts."""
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

import round8_hw_fixups_validators as val  # noqa: E402

CONTRACT_PATH = HERE / "tb371fc_round8_hw_fixups_ps5169_touch_wake_contract.json"
MAINLINE_DTS_PATH = REPO / val.MAINLINE_DTS_REL
PS5169_C_PATH = REPO / val.PS5169_C_REL
NT36523_PATCH_PATH = REPO / val.NT36523_PATCH_REL
ROUND7_CONTRACT_PATH = REPO / val.ROUND7_CONTRACT_REL
ROUND8_DTS_PATH = REPO / val.ROUND8_DTS_REL
README_PATH = REPO / "docs/research/2026-12-08/README-round8-hw-fixups-ps5169-touch-wake.md"

ANCHOR_COMMITS = (
    "6a88659f20eb8243d2a6459ce092137213af6bd7",  # PR #62
    "af5b336e2965a943f9017cf90c9d8bb1cfac60e8",  # PR #63
    "3176bad56e1ace84a7f9000e106b30dab9c00e5e",  # PR #64
    "af7d8b924a607f4a160a554e73c998bc2967c8a1",  # PR #65
    "df8f25aa25bf67d0422d9282309547f72414011e",  # PR #66
    "d5ac498f3f2f16a2497bcd5190a060bad2704df2",  # PR #67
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


class TestRound8HwFixupsContract(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT_PATH.read_text())
        self.mainline_dts_text = MAINLINE_DTS_PATH.read_text()
        self.ps5169_c_text = PS5169_C_PATH.read_text()
        self.nt36523_patch_text = NT36523_PATCH_PATH.read_text()
        self.round7_contract_text = ROUND7_CONTRACT_PATH.read_text()
        self.round8_dts_text = ROUND8_DTS_PATH.read_text()

    def _validate(self, contract: dict, round8_dts: str | None = None) -> dict:
        return val.validate_round8_contract(
            contract,
            self.mainline_dts_text,
            self.ps5169_c_text,
            self.nt36523_patch_text,
            self.round7_contract_text,
            self.round8_dts_text if round8_dts is None else round8_dts,
        )

    def test_round8_contract_and_fixup_dts_validate(self):
        res = self._validate(self.contract)
        self.assertFalse(res["physical_device_tested"])
        self.assertEqual(res["ps5169_default_entries"], 28)
        self.assertEqual(res["ps5169_mode_sequences"], 9)
        self.assertEqual(res["nvt_fw_ver_hex"], "0x1a")
        self.assertEqual(res["camera_regulator_fixups"], ["vreg_l13a_3p0", "vreg_l2c_1p2", "vreg_l7c_2p9"])
        self.assertEqual(res["staged_disabled_nodes"], 5)

    def test_readme_exists_and_contains_key_findings_without_sensitive_data(self):
        self.assertTrue(README_PATH.is_file())
        text = README_PATH.read_text()
        val.validate_no_sensitive_identifiers(text)
        for needle in (
            "ps5169_default_seq",
            "0x9d",
            "0x8d",
            "0x90",
            "parade,fine-tune-lfps-swing",
            "NVTCapacitiveTouchScreen",
            "NVTCapacitivePen",
            "18400",
            "29440",
            "novatek_ts_tm_fw_6.bin",
            "CTN730",
            "SMB1398_V3",
            "SLPI_ISLAND",
            "sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts",
        ):
            self.assertIn(needle, text)

    def test_rejects_ps5169_sequence_or_lfps_regression(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["ps5169_and_usb3_dp_altmode"]["mode_sequences"]["USB"][1]["val"] = "0x00"
        with self.assertRaisesRegex(ValueError, "50-ohm LFPS"):
            self._validate(bad)

        bad2 = copy.deepcopy(self.contract)
        bad2["subsystems"]["ps5169_and_usb3_dp_altmode"]["ps5169_default_seq"][1]["delay_ms"] = 0
        with self.assertRaisesRegex(ValueError, "soft-reset"):
            self._validate(bad2)

    def test_rejects_nvt_super_resolution_or_upstream_misclaim(self):
        bad = copy.deepcopy(self.contract)
        bad["subsystems"]["spi14_nt36532_touch_and_stylus"]["input_pen"]["abs_y"] = [0, 2944]
        with self.assertRaisesRegex(ValueError, "pen Y max"):
            self._validate(bad)

        bad2 = copy.deepcopy(self.contract)
        bad2["subsystems"]["spi14_nt36532_touch_and_stylus"]["report_protocol"]["upstream_novatek_nvt_ts_compatible"] = True
        with self.assertRaisesRegex(ValueError, "I2C-only"):
            self._validate(bad2)

    def test_rejects_broken_fixup_dts_overlay(self):
        broken_dts = self.round8_dts_text.replace("parade,fine-tune-lfps-swing;", "")
        with self.assertRaisesRegex(ValueError, "fine-tune-lfps-swing"):
            self._validate(self.contract, broken_dts)

        unbalanced_dts = self.round8_dts_text + "\n{\n"
        with self.assertRaisesRegex(ValueError, "unclosed brace"):
            self._validate(self.contract, unbalanced_dts)

    def test_rejects_overclaimed_scope_flags_and_sensitive_leaks(self):
        for flag in ("physical_device_tested", "boot_partition_modified", "ps5169_dp_alt_mode_verified"):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "must remain false"):
                self._validate(bad)

        bad_leak = copy.deepcopy(self.contract)
        bad_leak["anchors"]["leak"] = "aa:bb:cc:dd:ee:ff"
        with self.assertRaisesRegex(ValueError, "sensitive pattern"):
            self._validate(bad_leak)


if __name__ == "__main__":
    if "--verify-git-add-only" in sys.argv:
        verify_git_add_only()
        print("OK: strict add-only provenance verified against PR #62/#63/#64/#65/#66/#67 anchors")
        sys.exit(0)
    unittest.main()
