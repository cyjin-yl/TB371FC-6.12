#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Unit tests and strict add-only provenance guard for TB371FC Round 5 hardware contracts."""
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

import audio_kbd_rtc_gpu_contract_validators as val  # noqa: E402

CONTRACT_PATH = HERE / "tb371fc_live_audio_kbd_rtc_gpu_contract.json"
DTS_PATH = REPO / val.MAINLINE_DTS_REL
README_PATH = REPO / "docs/research/2026-12-08/README-audio-kbd-rtc-gpu-contract.md"

ANCHOR_COMMITS = (
    "6a88659f20eb8243d2a6459ce092137213af6bd7",  # PR #62
    "af5b336e2965a943f9017cf90c9d8bb1cfac60e8",  # PR #63
    "3176bad56e1ace84a7f9000e106b30dab9c00e5e",  # PR #64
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


class TestAudioKbdRtcGpuContract(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads(CONTRACT_PATH.read_text())
        self.dts_text = DTS_PATH.read_text()

    def test_live_contract_aligns_with_mainline_dts(self):
        res = val.validate_contract_against_dts(self.contract, self.dts_text)
        self.assertTrue(res["dts_aligned"])
        self.assertFalse(res["physical_device_tested"])
        self.assertEqual(res["tfa9894_channels"], 4)
        self.assertEqual(
            res["verified_peripherals"],
            [
                "adreno650_gpu",
                "ctn730_pen_charger",
                "keyboard_cover_i2c_hid",
                "nb7vpq904m_redriver",
                "pm8150_spmi_rtc",
                "tfa9894_quad_amps",
            ],
        )

    def test_readme_exists_and_contains_no_sensitive_identifiers(self):
        self.assertTrue(README_PATH.is_file())
        text = README_PATH.read_text()
        val.validate_no_sensitive_identifiers(text)
        self.assertIn("TFA9894", text)
        self.assertIn("hid-over-i2c", text)
        self.assertIn("PM8150", text)
        self.assertIn("Adreno650v3", text)

    def test_rejects_tfa9894_gpio_or_address_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["peripherals"]["tfa9894_quad_amps"]["channels"][0]["reset_tlmm_gpio"] = 119
        with self.assertRaisesRegex(ValueError, "reset GPIO mismatch"):
            val.validate_contract_against_dts(bad, self.dts_text)

        bad2 = copy.deepcopy(self.contract)
        bad2["peripherals"]["tfa9894_quad_amps"]["channels"][1]["i2c_address"] = "0x34"
        with self.assertRaisesRegex(ValueError, "duplicate TFA9894"):
            val.validate_contract_against_dts(bad2, self.dts_text)

    def test_rejects_keyboard_irq_or_wake_gpio_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["peripherals"]["keyboard_cover_i2c_hid"]["irq_tlmm_gpio"] = 111
        with self.assertRaisesRegex(ValueError, "keyboard IRQ mismatch"):
            val.validate_contract_against_dts(bad, self.dts_text)

        bad2 = copy.deepcopy(self.contract)
        bad2["peripherals"]["keyboard_cover_i2c_hid"]["wake_tlmm_gpio"] = 109
        with self.assertRaisesRegex(ValueError, "keyboard wake GPIO mismatch"):
            val.validate_contract_against_dts(bad2, self.dts_text)

    def test_rejects_spmi_aperture_or_gpu_firmware_drift(self):
        bad = copy.deepcopy(self.contract)
        bad["peripherals"]["pm8150_spmi_rtc"]["spmi_apertures"]["obsrvr"]["base"] = "0x0e500000"
        with self.assertRaisesRegex(ValueError, "SPMI aperture obsrvr mismatch"):
            val.validate_contract_against_dts(bad, self.dts_text)

        bad2 = copy.deepcopy(self.contract)
        bad2["peripherals"]["adreno650_gpu"]["mainline_zap_firmware"] = "wrong.mbn"
        with self.assertRaisesRegex(ValueError, "GPU zap firmware mismatch"):
            val.validate_contract_against_dts(bad2, self.dts_text)

    def test_rejects_scope_overclaims_and_sensitive_tokens(self):
        bad = copy.deepcopy(self.contract)
        bad["scope_flags"]["physical_device_tested"] = True
        with self.assertRaisesRegex(ValueError, "must remain false"):
            val.validate_contract_against_dts(bad, self.dts_text)

        bad2 = copy.deepcopy(self.contract)
        bad2["kernel_and_board"]["ro_product_model"] = "Bearer secret_token_123"
        with self.assertRaisesRegex(ValueError, "sensitive pattern"):
            val.validate_contract_against_dts(bad2, self.dts_text)


if __name__ == "__main__":
    if "--verify-git-add-only" in sys.argv:
        verify_git_add_only()
        print("ADD_ONLY_PROVENANCE_OK")
        sys.exit(0)
    unittest.main()
