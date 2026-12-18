#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only direct-ABL cover source and sealer dispatch tests. No device I/O."""
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DIAG = ROOT / "mainline-port/backports/linux-6.12"
PREFIX = "sm8250-lenovo-tb371fc-direct-abl-"
CONFIG = """CONFIG_I2C_QCOM_GENI=y
CONFIG_I2C_HID_CORE=m
CONFIG_I2C_HID_OF=m
CONFIG_HID_MULTITOUCH=y
CONFIG_INPUT_EVDEV=y
CONFIG_QCOM_GPI_DMA=m
"""


class KeyboardCover(unittest.TestCase):
    def test_existing_board_wiring(self):
        # Reuse the hardware contract, not the superseded R153 DT edits.
        contracts = HERE.parent / "system-kernel/research7-rpmh-clock"
        validator = runpy.run_path(str(contracts / "audio_kbd_rtc_gpu_contract_validators.py"))
        contract = json.loads((contracts / "tb371fc_live_audio_kbd_rtc_gpu_contract.json").read_text())
        board = (ROOT / validator["MAINLINE_DTS_REL"]).read_text()
        validator["validate_contract_against_dts"](contract, board)
        self.assertRegex(board, r"&qupv3_id_1\s*\{\s*status\s*=\s*\"okay\";")
        self.assertRegex(board, r"&gpi_dma1\s*\{\s*status\s*=\s*\"okay\";")

    def test_only_enable_inherited_bus(self):
        def source(layer):
            raw = (DIAG / (PREFIX + layer + "-diag-6.12.dts")).read_text()
            return re.sub(r"/\*.*?\*/|//[^\n]*", "", raw, flags=re.S)

        self.assertRegex(source("display"), r'&i2c13\s*\{\s*status\s*=\s*"disabled";')
        self.assertNotIn("&i2c13", source("platform"))
        self.assertRegex(source("keyboard"), (
            r'^\s*#include\s+"sm8250-lenovo-tb371fc-direct-abl-platform-diag-6\.12\.dts"'
            r'\s*&i2c13\s*\{\s*status\s*=\s*"okay"\s*;\s*\};\s*$'
        ))

    def dispatch(self, config=None):
        # Only observe CLI root selection; do not simulate a signed artifact.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            wifi = work / "capture.py"
            wifi.write_text(
                "ROOTS = {'ath11k'}\n"
                "def seal(build, producer, output):\n"
                "    print(' '.join(sorted(ROOTS)))\n"
            )
            cmd = [sys.executable, *(["-O"] * sys.flags.optimize), "-B",
                   str(HERE / "seal_platform_cohort.py"), "--wifi-seal", str(wifi),
                   "--build", tmp, "--producer", tmp, "--producer-commit", "a" * 40,
                   "--output", str(work / "unused")]
            if config is not None:
                (work / "public").mkdir()
                (work / "public/config").write_text(config)
                cmd.append("--keyboard-cover")
            return subprocess.run(cmd, text=True, capture_output=True, check=False)

    def test_cli_adds_only_transport_and_dma(self):
        base, selected = self.dispatch(), self.dispatch(CONFIG)
        self.assertEqual(base.returncode, 0, base.stderr)
        self.assertEqual(selected.returncode, 0, selected.stderr)
        before = set(base.stdout.split())
        self.assertTrue({"ath11k", "qcom_refgen_regulator"} <= before)
        self.assertTrue(before.isdisjoint({"i2c_hid_of", "gpi", "hid_multitouch"}))
        self.assertEqual(set(selected.stdout.split()), before | {"i2c_hid_of", "gpi"})

    def test_profile_mismatch_fails_before_sealing(self):
        for setting in CONFIG.splitlines():
            with self.subTest(setting=setting):
                result = self.dispatch(CONFIG.replace(setting, ""))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("keyboard profile requires " + setting, result.stderr)
                self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
