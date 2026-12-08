#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Cross-repo hardware contract validators for TB371FC Round 5 peripherals.

Validates alignment across:
  1. Sanitized physical Lenovo TB371FC read-only Android sysfs/PMIC observations
  2. Mainline Linux 6.12 DTS (`mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts`)
  3. `cyjin-yl/qemu-tb371fc` reference models (PR #118 TFA9894, PR #119 Keyboard I2C-HID, PM8150 RTC)
  4. `cyjin-yl/UniXNU-tb371fc` PM8150 SPMI v5 RTC backend (PR #89)

This validates static DTS and live hardware contract alignment only; it does not
claim physical Linux 6.12 boot, CoolFlux DSP acoustics, or Adreno 650 rendering.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

CONTRACT_SCHEMA = "tb371fc-live-audio-kbd-rtc-gpu-contract-v1"
MAINLINE_DTS_REL = Path("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts")

SENSITIVE_PATTERNS = (
    re.compile(r"mrclaim_", re.I),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.I),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
    re.compile(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", re.I),
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _extract_dts_block(dts_text: str, header_regex: str) -> str:
    match = re.search(header_regex, dts_text, re.MULTILINE)
    require(match is not None, f"DTS block not found for pattern: {header_regex}")
    start = match.end()
    depth = 1
    pos = start
    while pos < len(dts_text) and depth > 0:
        ch = dts_text[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        pos += 1
    require(depth == 0, f"unclosed DTS block for pattern: {header_regex}")
    return dts_text[match.start():pos]


def validate_no_sensitive_identifiers(raw_text: str) -> None:
    for pattern in SENSITIVE_PATTERNS:
        require(pattern.search(raw_text) is None, f"sensitive pattern matched: {pattern.pattern}")


def validate_contract_against_dts(contract: dict, dts_text: str) -> dict:
    validate_no_sensitive_identifiers(json.dumps(contract, sort_keys=True))

    require(contract.get("schema") == CONTRACT_SCHEMA, "unexpected contract schema")
    flags = contract.get("scope_flags", {})
    require(flags.get("owner_android_readonly_sysfs_observed") is True, "must record readonly Android observation")
    for must_be_false in (
        "audio_acoustics_verified",
        "default_board_profile_qualified",
        "dsp_firmware_verified",
        "gpu_rendering_verified",
        "kernel_recompiled",
        "kernel_resigned",
        "physical_device_modified",
        "physical_device_tested",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        require(flags.get(must_be_false) is False, f"scope flag {must_be_false} must remain false")

    kb = contract["kernel_and_board"]
    require(kb["board_compatible"] == ["lenovo,tb371fc", "qcom,sm8250"], "unexpected board_compatible")
    require(kb["ro_product_model"] == "TB371FC" and kb["ro_board_platform"] == "kona", "unexpected board identity")
    for sha_key in ("live_sysfs_dump_sha256", "live_pmic_dump_sha256"):
        require(bool(re.fullmatch(r"[0-9a-f]{64}", kb[sha_key])), f"invalid sha256 in {sha_key}")

    periph = contract["peripherals"]

    # 1. Quad TFA9894 on &i2c15 (GENI SE15 0x00884000)
    tfa = periph["tfa9894_quad_amps"]
    require(tfa["controller_mmio"] == "0x00884000" and tfa["geni_se_index"] == 15, "TFA9894 bus mismatch")
    require(tfa["smmu_wrapper_sid"] == "0x63", "SE15 SMMU SID must be 0x63")
    require(tfa["qemu_profile_id"] == "0x47493238" and tfa["qemu_revision_id"] == "0x1a94", "TFA9894 QEMU identity mismatch")
    i2c15_block = _extract_dts_block(dts_text, r"^&i2c15\s*\{")
    require(f"clock-frequency = <{tfa['clock_frequency_hz']}>;" in i2c15_block, "i2c15 clock-frequency mismatch")
    channels = tfa["channels"]
    require(len(channels) == 4, "expected 4 TFA9894 channels")
    seen_addrs = set()
    seen_gpios = set()
    for ch in channels:
        addr = ch["i2c_address"]
        gpio = ch["reset_tlmm_gpio"]
        require(addr not in seen_addrs and gpio not in seen_gpios, "duplicate TFA9894 addr or GPIO")
        seen_addrs.add(addr)
        seen_gpios.add(gpio)
        node_block = _extract_dts_block(i2c15_block, rf"{re.escape(ch['mainline_label'])}:\s*amplifier@{addr[2:]}\s*\{{")
        require(f'compatible = "{tfa["mainline_compatible"]}";' in node_block, f"TFA9894 compatible mismatch on {addr}")
        require(f"reg = <{addr}>;" in node_block, f"TFA9894 reg mismatch on {addr}")
        require(f"reset-gpios = <&tlmm {gpio} {tfa['reset_gpio_polarity']}>;" in node_block,
                f"TFA9894 reset GPIO mismatch on {addr}")
        require(f'sound-name-prefix = "{ch["sound_name_prefix"]}";' in node_block,
                f"TFA9894 sound-name-prefix mismatch on {addr}")
        require(f'status = "{tfa["mainline_dts_status"]}";' in node_block,
                f"TFA9894 status mismatch on {addr}")

    # 2. Lenovo Keyboard Cover hid-over-i2c@60 on &i2c13 (GENI SE13 0x00a94000)
    kbd = periph["keyboard_cover_i2c_hid"]
    require(kbd["controller_mmio"] == "0x00a94000" and kbd["geni_se_index"] == 13, "keyboard bus mismatch")
    require(kbd["smmu_wrapper_sid"] == "0x43", "SE13 SMMU SID must be 0x43")
    require(kbd["qemu_profile_id"] == "0x47493239", "keyboard QEMU profile ID mismatch")
    require(kbd["physical_driver"] == "i2c_hid" and kbd["physical_bus_address"] == "5-0060", "live i2c_hid mismatch")
    i2c13_block = _extract_dts_block(dts_text, r"^&i2c13\s*\{")
    require(f"clock-frequency = <{kbd['clock_frequency_hz']}>;" in i2c13_block, "i2c13 clock-frequency mismatch")
    kbd_block = _extract_dts_block(i2c13_block, r"keyboard-cover@60\s*\{")
    require(f'compatible = "{kbd["mainline_compatible"]}";' in kbd_block, "keyboard compatible mismatch")
    require(f"reg = <{kbd['i2c_address']}>;" in kbd_block, "keyboard reg mismatch")
    require(f"interrupts = <{kbd['irq_tlmm_gpio']} {kbd['irq_type']}>;" in kbd_block, "keyboard IRQ mismatch")
    require(f"reset-gpios = <&tlmm {kbd['reset_tlmm_gpio']} {kbd['reset_gpio_polarity']}>;" in kbd_block,
            "keyboard reset GPIO mismatch")
    require(f"wake-gpios = <&tlmm {kbd['wake_tlmm_gpio']} {kbd['wake_gpio_polarity']}>;" in kbd_block,
            "keyboard wake GPIO mismatch")
    require(f"post-reset-deassert-delay-ms = <{kbd['post_reset_deassert_delay_ms']}>;" in kbd_block,
            "keyboard post-reset delay mismatch")

    # 3. ON Semi nb7vpq904m@1c sharing &i2c15
    nb = periph["nb7vpq904m_redriver"]
    require(nb["controller_mmio"] == "0x00884000" and nb["geni_se_index"] == 15, "nb7vpq904m bus mismatch")
    nb_block = _extract_dts_block(i2c15_block, r"typec-mux@1c\s*\{")
    require(f'compatible = "{nb["mainline_compatible"]}";' in nb_block, "nb7vpq904m compatible mismatch")
    require(f"reg = <{nb['i2c_address']}>;" in nb_block, "nb7vpq904m reg mismatch")

    # 4. PM8150 SPMI RTC 4-aperture contract (shared with QEMU & UniXNU PR #89)
    rtc = periph["pm8150_spmi_rtc"]
    require(rtc["physical_driver"] == "rtc-pm8xxx", "live RTC driver mismatch")
    require(rtc["ppid_rtc_rw"] == "0x060" and rtc["ppid_alarm"] == "0x061", "PM8150 RTC PPIDs mismatch")
    require(rtc["spmi_sid"] == 0 and rtc["spmi_apps_ee"] == 0, "PM8150 SPMI SID/EE mismatch")
    expected_ap = {
        "core": ("0x0c440000", "0x1100"),
        "chnls": ("0x0c600000", "0x2000000"),
        "obsrvr": ("0x0e600000", "0x100000"),
        "cnfg": ("0x0c40a000", "0x26000"),
    }
    for name, (exp_b, exp_s) in expected_ap.items():
        ap = rtc["spmi_apertures"][name]
        require(ap["base"] == exp_b and ap["size"] == exp_s, f"SPMI aperture {name} mismatch")

    # 5. Adreno 650 GPU & zap shader DTS + live KGSL alignment
    gpu = periph["adreno650_gpu"]
    require(gpu["live_gpu_model"] == "Adreno650v3" and gpu["live_max_gpuclk_hz"] == 683000000,
            "live Adreno 650 KGSL contract mismatch")
    zap_block = _extract_dts_block(dts_text, r"^&gpu_zap_shader\s*\{")
    require(f'firmware-name = "{gpu["mainline_zap_firmware"]}";' in zap_block, "GPU zap firmware mismatch")
    gpu_block = _extract_dts_block(dts_text, r"^&gpu\s*\{")
    require('status = "okay";' in gpu_block, "&gpu status mismatch")
    gmu_block = _extract_dts_block(dts_text, r"^&gmu\s*\{")
    require('status = "okay";' in gmu_block, "&gmu status mismatch")

    return {
        "schema": CONTRACT_SCHEMA,
        "verified_peripherals": sorted(periph.keys()),
        "tfa9894_channels": len(channels),
        "dts_aligned": True,
        "physical_device_tested": False,
    }
