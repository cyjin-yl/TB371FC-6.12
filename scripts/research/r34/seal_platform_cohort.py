#!/usr/bin/env python3
"""Seal the R34 signed cohort with the Wi-Fi roots plus RTC, PMIC and Bluetooth modules.

Reuses the pinned Wi-Fi seal script unchanged; only the list of root modules
grows.  Every added module is already ``=m`` in the producer's configuration,
so Image, configuration and signing key are the ones the Wi-Fi cohort uses.
"""
import argparse
import importlib.util
from pathlib import Path

EXTRA_ROOTS = {
    "rtc_pm8xxx",            # PM8150 RTC (rtc@6000)
    "qcom_stats",            # RPMh sleep statistics
    "nvmem_qcom_spmi_sdam",  # PMIC SDAM (reboot reason storage)
    "nvmem_reboot_mode",
    "qcom_pon",              # PMIC power-on / reboot mode
    "qcom_spmi_adc_tm5",     # PMIC ADC thermal monitor
    "lmh",                   # limits management hardware
    "hci_uart", "btqca", "bluetooth",  # QCA6390 Bluetooth over UART
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wifi-seal", type=Path, required=True,
                        help="scripts/seal-r34-wifi-cohort.py from the pinned Wi-Fi commit")
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--producer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("wifi_seal", args.wifi_seal)
    seal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seal)
    seal.ROOTS = set(seal.ROOTS) | EXTRA_ROOTS
    seal.seal(args.build, args.producer, args.output)


if __name__ == "__main__":
    main()
