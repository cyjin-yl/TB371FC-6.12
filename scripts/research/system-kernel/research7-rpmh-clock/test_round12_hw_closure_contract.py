#!/usr/bin/env python3
"""Unit tests for Round 12: CTN730 WLC-HCI framing, SMB1396/PM8150B charging
safety profile, NT36532 AP500U 14-byte pen packet decoder, camera topology,
wakeup sources, Round 12 DTS `cpp`/`dtc` build (0 warnings), dry-run Android
boot v2 packager, and strict add-only provenance (PR #62 through PR #71).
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
import round12_hw_closure_validators as val


class TestRound12HwClosureContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_round12_contract_c11_patches_dts_and_packer_pass(self) -> None:
        r11.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round12_contract(self.contract, val.REPO_ROOT)
        self.assertTrue(report["host_c"]["host_c_ok"])
        self.assertTrue(report["patches"]["nvt_patch_ok"])
        self.assertTrue(report["patches"]["ctn_patch_ok"])
        self.assertTrue(report["dts"]["round12_dtb_ok"])
        self.assertGreater(report["dts"]["round12_dtb_bytes"], 20000)
        self.assertTrue(report["packer"]["packer_ok"])

    def test_boot_packer_rejects_bad_magic_tampered_sha_and_wrong_offset(self) -> None:
        packer = val.load_boot_packer(val.REPO_ROOT)
        with self.assertRaisesRegex(ValueError, "Invalid boot image magic"):
            packer.parse_and_verify_boot_v2(b"NOTBOOT!" + b"\x00" * 4096)

        bad_off = packer.pack_boot_v2_bytes(b"K" * 64, b"R" * 32, b"D" * 64, dtb_offset=0x0)
        with self.assertRaisesRegex(ValueError, "dtb_addr mismatch"):
            packer.parse_and_verify_boot_v2(bad_off, require_tb371fc_offsets=True)

        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "dump.bin"
            p.write_bytes(b"ABCD")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                packer.verify_stock_dump_sha256(p, "0" * 64)

    def test_rejects_overclaims_and_safety_bound_regressions(self) -> None:
        overclaim = copy.deepcopy(self.contract)
        overclaim["scope_flags"]["ctn730_cn_test_invoked"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round12_contract(overclaim, val.REPO_ROOT)

        hall_claim = copy.deepcopy(self.contract)
        hall_claim["scope_flags"]["hall_sensor_bound_in_stock"] = True
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round12_contract(hall_claim, val.REPO_ROOT)

        bad_fv = copy.deepcopy(self.contract)
        bad_fv["charging_and_thermal_profile"]["pm8150b_smb5"]["fv_max_uv"] = 5000000
        with self.assertRaisesRegex(ValueError, "float voltage"):
            val.validate_round12_contract(bad_fv, val.REPO_ROOT)

        bad_cam = copy.deepcopy(self.contract)
        bad_cam["camera_topology"]["sensors"][0]["i2c_addr_7bit_hex"] = "0x20"
        with self.assertRaisesRegex(ValueError, "Camera sensor table"):
            val.validate_round12_contract(bad_cam, val.REPO_ROOT)

    def test_readme_exists_and_is_sanitized(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        text = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(text, str(val.README_PATH))
        for token in (
            "tb371fc-ctn730-proto.h",
            "0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch",
            "0002-misc-add-ctn730-wireless-stylus-charger-skeleton.patch",
            "sm8250-lenovo-tb371fc-round12-peripherals-6.12.dts",
            "pack-tb371fc-boot-v2.py",
            "SMB1398_V3",
            "4,490,000",
            "18400",
            "0x487b",
            "0x08a3",
            "0x1339",
            "17EF:6175",
            "OCH8801",
            "1a5952f1bda7b14a4be6bf17d53d54d86bd431f250f94d7862a3e0e2f04b45bc",
        ):
            self.assertIn(token, text)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70/#71 anchors"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound12HwClosureContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
