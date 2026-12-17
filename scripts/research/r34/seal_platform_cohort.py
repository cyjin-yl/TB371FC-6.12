#!/usr/bin/env python3
"""Seal the R34 signed cohort with the Wi-Fi roots plus RTC, PMIC, charger and Bluetooth modules.

Reuses the pinned Wi-Fi seal script; the list of root modules grows and the
producer commit it accepts is replaced by the one given on the command line.
The Wi-Fi seal pins producer bf6038b, which cannot build the PM8150B charger:
that driver and ``CONFIG_CHARGER_QCOM_PM8150B=m`` come from a later producer
revision selected with ``--pm8150b-charger``.  All other added modules are
already ``=m`` in the baseline configuration.  Image, configuration and
signing key are those of the one build being sealed. The keyboard diagnostic
is a separate opt-in; it does not change the base platform cohort.
"""
import argparse
import importlib.util
from pathlib import Path
import re

EXTRA_ROOTS = {
    "rtc_pm8xxx",            # PM8150 RTC (rtc@6000)
    "qcom_stats",            # RPMh sleep statistics
    "nvmem_qcom_spmi_sdam",  # PMIC SDAM (reboot reason storage)
    "nvmem_reboot_mode",
    "qcom_pon",              # PMIC power-on / reboot mode
    "qcom_spmi_adc_tm5",     # PMIC ADC thermal monitor
    "lmh",                   # limits management hardware
    "hci_uart", "btqca", "bluetooth",  # QCA6390 Bluetooth over UART
    "qcom_pm8150b_charger",  # PM8150B battery charger (charger@1000)
    "qcom_refgen_regulator",  # DSI PHY PLL bias reference (regulator@88e7000)
}


def keyboard_roots(config):
    # Pin the reviewed producer profile. hid-multitouch is built in, unlike
    # arm64 defconfig. The OF transport pulls i2c-hid via modules.dep.
    required = {
        "CONFIG_I2C_QCOM_GENI=y", "CONFIG_I2C_HID_CORE=m", "CONFIG_I2C_HID_OF=m",
        "CONFIG_HID_MULTITOUCH=y", "CONFIG_INPUT_EVDEV=y", "CONFIG_QCOM_GPI_DMA=m",
    }
    missing = required.difference(config.splitlines())
    if missing:
        raise ValueError("keyboard profile requires " + ", ".join(sorted(missing)))
    # GENI requests DMA channels only if the firmware disabled its FIFO.
    # That runtime supplier is not a link-time dependency of i2c-hid-of.
    return {"gpi", "i2c_hid_of"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wifi-seal", type=Path, required=True,
                        help="scripts/seal-r34-wifi-cohort.py from the pinned Wi-Fi commit")
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--producer", type=Path, required=True)
    parser.add_argument("--producer-commit", required=True,
                        help="full commit of the producer checkout that made --build")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keyboard-cover", action="store_true",
                        help="include the SE13 keyboard transport and its DMA supplier")
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("wifi_seal", args.wifi_seal)
    seal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seal)
    if not re.fullmatch(r"[0-9a-f]{40}", args.producer_commit):
        parser.error("--producer-commit must be a full lowercase commit id")
    # The seal checks the checkout's HEAD and the build receipt against this.
    seal.PRODUCER = args.producer_commit
    seal.ROOTS = set(seal.ROOTS) | EXTRA_ROOTS
    if args.keyboard_cover:
        # The pinned sealer independently verifies this config against Image.
        seal.ROOTS.update(keyboard_roots((args.build / "public/config").read_text()))
    seal.seal(args.build, args.producer, args.output)


if __name__ == "__main__":
    main()
