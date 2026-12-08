#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round 7 hardware contract validators for TB371FC stock DT and kernel-module analysis.

Cross-verifies sanitized read-only live Android DT, Huaqin hw_info, /proc/kallsyms,
and stock audio_tfa98xx.ko / audio_machine_kona.ko / tfa98xx_QS.cnt findings against
pinned mainline Linux 6.12 DTS and backport driver anchors.
Does not claim physical Linux 6.12 boot or hardware bring-up validation.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re

CONTRACT_SCHEMA = "tb371fc-round7-stock-dt-driver-analysis-contract-v1"
MAINLINE_DTS_REL = Path("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts")
LIVE_BASELINE_REL = Path("docs/evidence/2026-11-24-live-android-baseline.json")
BACKPORT_PANEL_REL = Path("mainline-port/backports/linux-6.12/panel-novatek-nt36523.c")
BACKPORT_PS5169_DTS_REL = Path("mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-ps5169-test-6.12.dts")

SENSITIVE_PATTERNS = (
    re.compile(r"mrclaim_", re.I),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.I),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
    re.compile(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", re.I),
    re.compile(r"androidboot\.serialno=", re.I),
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


def _extract_regulator_min_uv(dts_text: str, label: str) -> int:
    block = _extract_dts_block(dts_text, rf"\b{re.escape(label)}:\s*[a-z0-9_-]+\s*\{{")
    m = re.search(r"regulator-min-microvolt\s*=\s*<(\d+)>", block)
    require(m is not None, f"regulator-min-microvolt not found in {label}")
    return int(m.group(1))


def validate_round7_contract(
    contract: dict,
    dts_text: str,
    baseline_text: str,
    panel_c_text: str,
    ps5169_dts_text: str,
) -> dict:
    validate_no_sensitive_identifiers(json.dumps(contract, sort_keys=True))
    require(contract.get("schema") == CONTRACT_SCHEMA, "unexpected Round 7 contract schema")

    flags = contract.get("scope_flags", {})
    for must_be_true in (
        "owner_android_readonly_observation",
        "stock_dt_and_ko_readonly_analysis",
        "mainline_dts_static_delta_verified",
    ):
        require(flags.get(must_be_true) is True, f"scope flag {must_be_true} must be true")

    for must_be_false in (
        "physical_device_tested",
        "physical_device_modified",
        "native_dual_dsi_panel_verified",
        "quad_tfa9894_audio_playback_verified",
        "ps5169_dp_alt_mode_verified",
        "ctn730_charging_verified",
        "smb1396_charging_verified",
        "rtc6226_fm_audio_verified",
        "camera_streaming_verified",
        "vendor_binaries_committed",
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        require(flags.get(must_be_false) is False, f"scope flag {must_be_false} must remain false")

    anchors = contract["anchors"]
    expected_hashes = (
        ("mainline_dts_sha256", dts_text),
        ("live_baseline_json_sha256", baseline_text),
        ("backport_panel_driver_sha256", panel_c_text),
        ("backport_ps5169_dts_sha256", ps5169_dts_text),
    )
    for key, text in expected_hashes:
        actual = hashlib.sha256(text.encode("utf-8")).hexdigest()
        require(anchors[key] == actual, f"anchor SHA-256 mismatch for {key}")

    subs = contract["subsystems"]

    # 1. Tianma NT36532 dual-DSI timing, DSC 1.1, backport driver alignment & base DTS delta
    panel = subs["tianma_nt36532_dual_dsi_panel"]
    require(panel["combined_hactive"] == panel["per_link_hactive"] * 2, "combined_hactive must be 2x per_link_hactive")
    htotal_link = (
        panel["per_link_hactive"]
        + panel["per_link_hfp"]
        + panel["per_link_hpw"]
        + panel["per_link_hbp"]
    )
    require(panel["per_link_htotal"] == htotal_link, "per_link_htotal arithmetic mismatch")
    require(panel["combined_htotal"] == htotal_link * 2, "combined_htotal arithmetic mismatch")

    dsc = panel["dsc"]
    require(dsc["dsc_version_raw"] == ((dsc["dsc_version_major"] << 4) | dsc["dsc_version_minor"]),
            "DSC version raw encoding mismatch")
    require(dsc["bits_per_component"] == 8 and dsc["bits_per_pixel"] == 8, "DSC 8bpc/8bpp mismatch")
    require(dsc["slice_width"] * dsc["slices_per_link"] == panel["per_link_hactive"],
            "DSC slice_width * slices_per_link must equal per_link_hactive")
    require(panel["vactive"] % dsc["slice_height"] == 0, "vactive must be divisible by DSC slice_height")

    comp_active = math.ceil(panel["per_link_hactive"] * dsc["bits_per_pixel"] / 24)
    require(panel["compressed_active_per_link"] == comp_active, "compressed_active_per_link mismatch")
    comp_htotal = comp_active + panel["per_link_hfp"] + panel["per_link_hpw"] + panel["per_link_hbp"]
    require(panel["compressed_htotal_per_link"] == comp_htotal, "compressed_htotal_per_link mismatch")
    require(panel["base_byte_clock_hz"] * 8 == panel["base_bit_clock_hz"], "base byte/bit clock ratio mismatch")

    seen_hz = []
    for mode in panel["supported_refresh_modes"]:
        hz = mode["refresh_hz"]
        seen_hz.append(hz)
        vtot = panel["vactive"] + mode["vfp"] + panel["vpw"] + panel["vbp"]
        require(mode["vtotal"] == vtot, f"vtotal mismatch for {hz} Hz")
        uncomp_khz = (panel["combined_htotal"] * vtot * hz) // 1000
        require(mode["uncompressed_dual_pclk_khz"] == uncomp_khz, f"uncompressed pclk mismatch for {hz} Hz")
        comp_hz_total = comp_htotal * 2 * vtot * hz
        require(mode["compressed_dual_pclk_khz"] == round(comp_hz_total / 1000),
                f"compressed dual pclk mismatch for {hz} Hz")
        bitclk_exact = (comp_htotal * vtot * hz * 24) // panel["lanes_per_link"]
        require(mode["required_bit_clock_hz_exact"] == bitclk_exact, f"exact bitclock mismatch for {hz} Hz")
        expected_b3 = "0x00" if hz == 144 else "0x40"
        require(mode["pen_refresh_reg_b3_hex"] == expected_b3, f"0xb3 pen refresh register mismatch for {hz} Hz")
        require(f"TB371FC_MODE({hz}, {mode['vfp']})" in panel_c_text,
                f"panel-novatek-nt36523.c missing TB371FC_MODE({hz}, {mode['vfp']})")
    require(sorted(seen_hz) == [30, 60, 120, 144], "refresh mode set must be {30, 60, 120, 144}")

    require(f".slice_width = {dsc['slice_width']}" in panel_c_text, "backport driver slice_width mismatch")
    require(f".slice_height = {dsc['slice_height']}" in panel_c_text, "backport driver slice_height mismatch")
    require(panel["commands_and_reset"]["backport_driver_tianma_packet_mismatches"] == 0,
            "Tianma ON packet mismatch count must remain 0")

    dsi0_block = _extract_dts_block(dts_text, r"^&mdss_dsi0\s*\{")
    panel_block = _extract_dts_block(dsi0_block, r"display_panel:\s*panel@0\s*\{")
    delta_panel = panel["mainline_dts_delta"]
    require(f'"{delta_panel["current_base_dts_compatible"]}"' in panel_block,
            "base mainline DTS BOE panel default anchor drifted")
    require(delta_panel["current_base_dts_compatible"] != delta_panel["required_fitted_compatible"]
            and delta_panel["mismatch_confirmed"] is True,
            "Tianma vs BOE mainline DTS delta flag inconsistent")

    # 2. Quad TFA9894 speaker-ID GPIO-71, PRI_TDM math, and 0x35/0x37 swap detection
    tfa = subs["quad_tfa9894_smart_amps"]
    spk = tfa["speaker_id_selection"]
    require(spk["tlmm_gpiochip_base"] + spk["speaker_id_tlmm_gpio"] == spk["linux_global_gpio"],
            "speaker-ID Linux global GPIO arithmetic mismatch")
    expected_cnt = spk["level_1_container"] if spk["observed_gpio_level"] else spk["level_0_container"]
    require(spk["observed_container"] == expected_cnt, "observed TFA98xx container does not match GPIO-71 level")
    require(anchors["fitted_hardware_inventory"]["hw_info_tfa98xx_cnt"] == spk["observed_container"],
            "hw_info tfa98xx container anchor mismatch")

    tdm = tfa["tdm_bus_config"]
    require(tdm["tdm_slots"] * tdm["slot_width_bits"] == tdm["bck_per_fs"], "TDM BCK/fs mismatch")
    require(tdm["sample_rate_hz"] * tdm["bck_per_fs"] == tdm["bclk_hz"], "TDM BCLK Hz mismatch")
    require(tdm["pri_tdm_rx_byte_offsets"] == [0, 4, 8, 12], "PRI_TDM RX byte offsets mismatch")

    i2c15_block = _extract_dts_block(dts_text, r"^&i2c15\s*\{")
    amps = tfa["amplifiers"]
    require(len(amps) == 4, "must define exactly 4 TFA9894 amplifiers")
    slots = sorted(a["tdm_unique_slot_0x24_15_12"] for a in amps)
    require(slots == [0, 1, 2, 3], "TFA9894 unique TDM slots must cover 0..3")
    swapped_addrs = []
    stock_to_prefix = {
        "pri_l": "Primary Left",
        "pri_r": "Primary Right",
        "sec_l": "Secondary Left",
        "sec_r": "Secondary Right",
    }
    for amp in amps:
        hex_addr = amp["i2c_address"][2:]
        amp_block = _extract_dts_block(
            i2c15_block,
            rf"{re.escape(amp['mainline_dts_label'])}:\s*amplifier@{hex_addr}\s*\{{",
        )
        require(f"reg = <{amp['i2c_address']}>;" in amp_block, f"TFA9894 reg mismatch at {amp['i2c_address']}")
        require(f"reset-gpios = <&tlmm {amp['reset_tlmm_gpio']} GPIO_ACTIVE_HIGH>;" in amp_block,
                f"TFA9894 reset GPIO mismatch at {amp['i2c_address']}")
        require(f'sound-name-prefix = "{amp["mainline_dts_prefix"]}";' in amp_block,
                f"TFA9894 sound-name-prefix mismatch at {amp['i2c_address']}")
        is_swapped = amp["mainline_dts_prefix"] != stock_to_prefix[amp["stock_cnt_name"]]
        require(amp["mainline_dts_label_swapped"] is is_swapped,
                f"TFA9894 swap flag mismatch at {amp['i2c_address']}")
        if is_swapped:
            swapped_addrs.append(amp["i2c_address"])
    require(sorted(swapped_addrs) == ["0x35", "0x37"],
            "base mainline DTS must record exact 0x35/0x37 Primary/Secondary Right swap")

    # 3. Fitted PS5169 (3-0028 on &i2c9) vs orphaned NB7VPQ904M (6-001c on &i2c15)
    redrv = subs["ssusb_redriver_ps5169_vs_nb7vpq904m"]
    ps = redrv["fitted_ps5169"]
    nb7 = redrv["orphaned_nb7vpq904m"]
    require(ps["stock_bound_driver"] == "ssusb redriver hq", "PS5169 stock driver mismatch")
    require(nb7["stock_bound_driver"] is None, "6-001c redriver must be recorded as unbound")
    require("typec-mux@1c" in i2c15_block and 'compatible = "onnn,nb7vpq904m";' in i2c15_block,
            "base mainline DTS NB7VPQ904M anchor drifted")
    i2c9_ps_block = _extract_dts_block(ps5169_dts_text, r"^&i2c9\s*\{")
    require("typec-retimer@28" in i2c9_ps_block and f"reg = <{ps['i2c_address']}>;" in i2c9_ps_block,
            "backport PS5169 DTS missing &i2c9 typec-retimer@28")
    for compat in ps["backport_candidate_compatibles"]:
        require(f'"{compat}"' in i2c9_ps_block, f"backport PS5169 DTS missing compatible {compat}")

    # 4. I2C peripherals live DT cross-checks against base DTS & baseline JSON
    periphs = subs["i2c_peripherals_live_dt"]
    ctn = periphs["ctn730_pen_charger"]
    require("ctn730" not in dts_text and ctn["mainline_dts_node_present"] is False, "CTN730 gap drifted")
    smb = periphs["smb1396_charge_pump"]
    require("smb1396" not in dts_text and smb["mainline_dts_node_present"] is False, "SMB1396 gap drifted")
    require(smb["child_div2_cp_compatible"] in baseline_text, "live baseline missing smb1396 div2_cp child")
    rtc = periphs["rtc6226_fm_radio"]
    require("rtc6226" not in dts_text and rtc["mainline_dts_node_present"] is False, "RTC6226 gap drifted")
    mm = periphs["mm8013_fuel_gauge"]
    i2c3_block = _extract_dts_block(dts_text, r"^&i2c3\s*\{")
    require(f"reg = <{mm['i2c_address']}>;" in i2c3_block and mm["mainline_dts_node_present"] is True,
            "MM8013 mainline DTS node mismatch")

    # 5. Cameras S5K4H7 (rear) & HI1339 (front) + mainline regulator min-voltage conflicts
    cams = subs["cameras_s5k4h7_and_hi1339"]
    conflicts_verified = []
    for cam_key in ("rear_s5k4h7", "front_hi1339"):
        cam = cams[cam_key]
        require(cam["mclk_hz"] == 24000000, f"{cam_key} MCLK must be 24 MHz")
        for rail_name, rail in cam["supplies"].items():
            if rail.get("voltage_conflict"):
                actual_min = _extract_regulator_min_uv(dts_text, rail["mainline_label"])
                require(actual_min == rail["mainline_min_uv"],
                        f"mainline regulator min-uV drift on {rail['mainline_label']}")
                require(actual_min > rail["target_uv"],
                        f"expected voltage conflict on {rail['mainline_label']} (min {actual_min} <= target {rail['target_uv']})")
                conflicts_verified.append(f"{cam_key}.{rail_name}:{rail['mainline_label']}")
    require(len(conflicts_verified) == 3, f"expected 3 camera regulator voltage conflicts, got {conflicts_verified}")

    return {
        "schema": CONTRACT_SCHEMA,
        "physical_device_tested": False,
        "tianma_refresh_modes_hz": seen_hz,
        "tfa9894_container": spk["observed_container"],
        "tfa9894_swapped_mainline_addrs": sorted(swapped_addrs),
        "camera_regulator_conflicts": sorted(conflicts_verified),
    }
