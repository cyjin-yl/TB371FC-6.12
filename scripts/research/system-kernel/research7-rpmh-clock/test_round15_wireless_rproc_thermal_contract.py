#!/usr/bin/env python3
"""Unit tests for Round 15: QCA6390 PCIe0 Wi-Fi & &uart6 BT DTS closure,
18/18 upstream SM8250 PIL reserved-memory alignment + XBL UEFI log carveout,
metadata-only stock firmware inventory (zero MAC/NV/persist/blobs), quad-TFA9894
PRI_TDM_RX_0 + WCD938x SoundWire capture/headset UCM2 companion, 3-PMIC ADC5
thermal zones + cooling/s2idle/PDC audit, and strict add-only provenance
against all 13 anchors (PR #62..PR #74).
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round15_wireless_rproc_thermal_validators as val


class TestRound15WirelessRprocThermalContract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_contract = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw_contract)

    def test_round15_contract_dts_manifest_and_ucm2_pass(self) -> None:
        r11.check_sanitized(self.raw_contract, str(val.CONTRACT_PATH))
        report = val.validate_round15_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 3)
        self.assertTrue(report["firmware_inventory"]["firmware_manifest_ok"])
        self.assertEqual(report["firmware_inventory"]["total_entries"], 18)
        self.assertTrue(report["ucm2_capture"]["ucm2_capture_companion_ok"])
        self.assertTrue(report["dts_build"]["round15_dtb_ok"])
        self.assertTrue(report["dts_build"]["r14_audit_preserved"])
        self.assertEqual(report["dts_build"]["thermal_trips_verified"], 16)

    def test_rejects_overclaims_and_hardware_regressions(self) -> None:
        for flag in (
            "device_flashed_or_modified",
            "booted_on_physical_tb371fc",
            "wifi_or_bt_runtime_tested_on_mainline",
            "adsp_cdsp_slpi_booted_on_mainline",
            "audio_capture_or_playback_tested_on_mainline",
            "s2idle_suspend_tested_on_mainline",
            "calibration_mac_or_nv_files_read_or_committed",
            "proprietary_firmware_blobs_committed",
        ):
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round15_contract(bad, val.REPO_ROOT)

        bad_pcie = copy.deepcopy(self.contract)
        bad_pcie["qca6390_wireless_closure"]["wifi_pcie_root_complex"] = 1
        with self.assertRaisesRegex(ValueError, "QCA6390 wireless"):
            val.validate_round15_contract(bad_pcie, val.REPO_ROOT)

        bad_pil = copy.deepcopy(self.contract)
        bad_pil["remoteproc_and_firmware_inventory"]["pil_delete_node_overrides_needed"] = 2
        with self.assertRaisesRegex(ValueError, "Remoteproc/PIL"):
            val.validate_round15_contract(bad_pil, val.REPO_ROOT)

        bad_audio = copy.deepcopy(self.contract)
        bad_audio["audio_topology_closure"]["mic_capture_dai"] = "VA_CDC_DMA_TX_0"
        with self.assertRaisesRegex(ValueError, "Audio topology"):
            val.validate_round15_contract(bad_audio, val.REPO_ROOT)

        bad_therm = copy.deepcopy(self.contract)
        bad_therm["thermal_cooling_and_sleep_audit"]["adc5_board_thermistors_wired"] = 3
        with self.assertRaisesRegex(ValueError, "Thermal/sleep"):
            val.validate_round15_contract(bad_therm, val.REPO_ROOT)

    def test_add_only_anchor_count_covers_pr62_through_pr74(self) -> None:
        self.assertEqual(len(val.ADD_ONLY_ANCHORS), 13)
        self.assertEqual(val.ADD_ONLY_ANCHORS[0][0], "PR #62")
        self.assertEqual(val.ADD_ONLY_ANCHORS[-1], ("PR #74", "38adb71488c54be1bb33bcb6c442a70a35725405"))

    def test_readme_exists_is_sanitized_and_cites_receipts(self) -> None:
        self.assertTrue(val.README_PATH.is_file(), f"Missing README: {val.README_PATH}")
        readme = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(readme, str(val.README_PATH))
        for token in (
            "sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts",
            "tb371fc-firmware-inventory-manifest.json",
            "HiFi-capture-wcd938x-draft.conf",
            "17cb:1101",
            "1c00000",
            "GPIO 124",
            "3200000",
            "0x80880000",
            "18/18",
            "PRI_TDM_RX_0",
            "TX_CDC_DMA_TX_3",
            "RX_CDC_DMA_RX_0",
            "wcd938x-slave.d01170223",
            "s2idle [deep]",
            "78b316f1ff31850a49e56b2512a9459ccb13865b73f5ffaf89b249eeb42e567a",
            "136,439",
            "1,140",
        ):
            self.assertIn(token, readme)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_add_only_provenance(val.REPO_ROOT)
        print(
            "OK: strict add-only provenance verified against "
            "PR #62/#63/#64/#65/#66/#67/#68/#69/#70/#71/#72/#73/#74 anchors (13/13)"
        )
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound15WirelessRprocThermalContract)
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
