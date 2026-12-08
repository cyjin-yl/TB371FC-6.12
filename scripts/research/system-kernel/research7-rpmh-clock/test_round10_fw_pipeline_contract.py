#!/usr/bin/env python3
"""Unit tests for Round 10: Linux 6.12 firmware staging & pure-Python ELF32/ELF64
pil-squasher, Round 10 audio/touch/companion DTS patch + dtc verification, build
readiness & Android boot v2 checklist, and strict add-only provenance (PR #62-#69).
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

import round9_dtb_and_patches_validators as r9
import round10_fw_pipeline_validators as val


class TestRound10FwPipelineContract(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = json.loads(val.CONTRACT_PATH.read_text(encoding="utf-8"))

    def test_round10_contract_stager_and_dts_patch_validate(self) -> None:
        report = val.validate_round10_contract(self.contract, val.REPO_ROOT)
        self.assertTrue(report["stager"]["elf32_ok"])
        self.assertTrue(report["stager"]["elf64_ok"])
        self.assertGreaterEqual(report["stager"]["staged_verified_count"], 21)
        self.assertTrue(report["dts"]["round10_dts_patch_ok"])
        self.assertGreater(report["dts"]["round10_patched_dtb_bytes"], 20000)

    def test_pil_squasher_rejects_bad_magic_missing_and_wrong_size_segments(self) -> None:
        stager = val.load_stager_module(val.REPO_ROOT)
        with self.assertRaisesRegex(ValueError, "Invalid ELF magic"):
            stager.squash_mdt_bytes("bad", b"NOPE" + b"\x00" * 64, {})

        mdt, segs, _ = val.build_synthetic_elf32_mdt([(0x1000, b"ABCD" * 4)])
        with self.assertRaises(FileNotFoundError):
            stager.squash_mdt_bytes("miss", mdt, {0: segs[0]})

        with self.assertRaisesRegex(ValueError, "Segment size mismatch"):
            stager.squash_mdt_bytes("short", mdt, {0: segs[0], 1: b"TOO_SHORT"})

    def test_stager_verify_only_catches_tampered_staged_file(self) -> None:
        stager = val.load_stager_module(val.REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fw = root / "out"
            fw.mkdir()
            (fw / "tfa98xx.cnt").write_bytes(b"ORIGINAL")
            man = root / "manifest.json"
            man.write_text(
                json.dumps(
                    {
                        "schema": "tb371fc-linux-6.12-staged-firmware-manifest-v1",
                        "entries": [
                            {
                                "dst_rel": "tfa98xx.cnt",
                                "bytes": 8,
                                "sha256": stager.sha256_bytes(b"ORIGINAL"),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(stager.verify_staged_directory(fw, man), 1)
            (fw / "tfa98xx.cnt").write_bytes(b"TAMPERED")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                stager.verify_staged_directory(fw, man)

    def test_rejects_overclaim_and_tfa_or_touch_regression(self) -> None:
        overclaim = copy.deepcopy(self.contract)
        overclaim["scope_flags"]["boot_slot_flashed"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round10_contract(overclaim, val.REPO_ROOT)

        bad_tfa = copy.deepcopy(self.contract)
        bad_tfa["driver_and_dts_alignment"]["quad_tfa9894_audio"]["amp_slots"][1]["addr"] = "0x35"
        with self.assertRaisesRegex(ValueError, "slot/GPIO mapping mismatch"):
            val.validate_round10_contract(bad_tfa, val.REPO_ROOT)

        bad_boot = copy.deepcopy(self.contract)
        bad_boot["linux_6_12_build_readiness_and_boot_checklist"]["stock_android_boot_v2_layout"][
            "dtb_offset_hex"
        ] = "0x00000000"
        with self.assertRaisesRegex(ValueError, "boot v2 header"):
            val.validate_round10_contract(bad_boot, val.REPO_ROOT)

    def test_readme_exists_and_is_sanitized(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        text = val.README_PATH.read_text(encoding="utf-8")
        r9.check_no_sensitive_leaks(text, str(val.README_PATH))
        for token in (
            "stage-tb371fc-firmware.py",
            "pil-squasher",
            "9fa3242134d6070c4facba48bb5c5ef2206d92995035aec7daff01198e853299",
            "0001-arm64-dts-tb371fc-round10-audio-touch-companion-readiness.patch",
            "tfa98xx_QS.cnt",
            "novatek_ts_tm_fw_6.bin",
            "0x7B",
            "0x01f00000",
            "fastboot boot",
            "Round 11",
        ):
            self.assertIn(token, text)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print("OK: strict add-only provenance verified against PR #62/#63/#64/#65/#66/#67/#68/#69 anchors")
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound10FwPipelineContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
