#!/usr/bin/env python3
"""Seal the R34 signed cohort with the Wi-Fi roots plus RTC, PMIC, charger, Bluetooth and audio modules.

Reuses the pinned Wi-Fi seal script; the list of root modules grows and the
producer commit it accepts is replaced by the one given on the command line.
The Wi-Fi seal pins producer bf6038b, which cannot build the PM8150B charger:
that driver and ``CONFIG_CHARGER_QCOM_PM8150B=m`` come from a later producer
revision selected with ``--pm8150b-charger``.  All other added modules are
already ``=m`` in the baseline configuration.  Image, configuration and
signing key are those of the one build being sealed.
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
    # Speaker path, docs/research/audio-speaker-prep-20261216.md. Each of these
    # binds on its own alias, so none is pulled in by another one's dependencies.
    # snd_soc_tfa98xx is already in the baseline module list.
    "qcom_q6v5_pas",         # ADSP loader (remoteproc@17300000)
    "qcom_pd_mapper",        # in-kernel protection-domain mapper
    "qrtr_smd",              # QRTR over the ADSP GLINK edge
    "apr",                   # APR bus for the q6 audio services
    "q6core", "q6afe", "q6afe_dai", "q6afe_clocks",
    "q6asm", "q6asm_dai", "q6adm", "q6routing",
    "pinctrl_sm8250_lpass_lpi",  # holds the LPASS hardware votes
    "snd_soc_sm8250",        # sound card (needs backport 0031 for the TDM port)
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wifi-seal", type=Path, required=True,
                        help="scripts/seal-r34-wifi-cohort.py from the pinned Wi-Fi commit")
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--producer", type=Path, required=True)
    parser.add_argument("--producer-commit", required=True,
                        help="full commit of the producer checkout that made --build")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("wifi_seal", args.wifi_seal)
    seal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seal)
    if not re.fullmatch(r"[0-9a-f]{40}", args.producer_commit):
        parser.error("--producer-commit must be a full lowercase commit id")
    # The seal checks the checkout's HEAD and the build receipt against this.
    seal.PRODUCER = args.producer_commit
    seal.ROOTS = set(seal.ROOTS) | EXTRA_ROOTS
    seal.seal(args.build, args.producer, args.output)


if __name__ == "__main__":
    main()
