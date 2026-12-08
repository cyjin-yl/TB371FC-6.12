#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round 8 hardware contract & fixup DTS overlay validators for TB371FC.

Cross-verifies:
1. SPI14 NT36532 touch + stylus protocol and live input axis ranges against
   `mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch`.
2. Exact 10 stock PS5169 register sequences (`ps5169_*_seq`) extracted read-only
   from the stock 4.19.157-perf+ kernel against `mainline-port/drivers/usb/typec/mux/ps5169.c`.
3. CTN730 notifier/wakeup, SMB1396 + SMB5 dual-charger policy, and RPMh/wakeup stats.
4. Structural and semantic completeness of the strictly add-only Round 8 candidate
   fixup DTS overlay `sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts`.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

CONTRACT_SCHEMA = "tb371fc-round8-hw-fixups-ps5169-touch-wake-contract-v1"
MAINLINE_DTS_REL = Path("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts")
PS5169_C_REL = Path("mainline-port/drivers/usb/typec/mux/ps5169.c")
NT36523_PATCH_REL = Path("mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch")
ROUND7_CONTRACT_REL = Path(
    "scripts/research/system-kernel/research7-rpmh-clock/tb371fc_round7_stock_dt_driver_contract.json"
)
ROUND8_DTS_REL = Path("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts")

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


def _strip_dts_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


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


def validate_dts_brace_balance(dts_text: str) -> None:
    cleaned = _strip_dts_comments(dts_text)
    depth = 0
    for ch in cleaned:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            require(depth >= 0, "unmatched closing brace in Round 8 fixup DTS")
    require(depth == 0, f"unclosed brace(s) in Round 8 fixup DTS: depth={depth}")


def validate_round8_contract(
    contract: dict,
    mainline_dts_text: str,
    ps5169_c_text: str,
    nt36523_patch_text: str,
    round7_contract_text: str,
    round8_dts_text: str,
) -> dict:
    validate_no_sensitive_identifiers(json.dumps(contract, sort_keys=True))
    validate_no_sensitive_identifiers(round8_dts_text)
    validate_dts_brace_balance(round8_dts_text)
    require(contract.get("schema") == CONTRACT_SCHEMA, "unexpected Round 8 contract schema")

    flags = contract.get("scope_flags", {})
    for must_be_true in (
        "owner_android_readonly_observation",
        "stock_kernel_and_dt_readonly_analysis",
        "round8_fixup_dts_static_verified",
    ):
        require(flags.get(must_be_true) is True, f"scope flag {must_be_true} must be true")

    for must_be_false in (
        "physical_device_tested",
        "physical_device_modified",
        "boot_partition_modified",
        "ps5169_dp_alt_mode_verified",
        "nt36532_touch_pen_linux612_verified",
        "ctn730_charging_verified",
        "smb1396_charging_verified",
        "suspend_resume_linux612_verified",
        "vendor_binaries_committed",
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        require(flags.get(must_be_false) is False, f"scope flag {must_be_false} must remain false")

    anchors = contract["anchors"]
    for key, text in (
        ("mainline_dts_sha256", mainline_dts_text),
        ("ps5169_driver_sha256", ps5169_c_text),
        ("nt36523_spi_patch_sha256", nt36523_patch_text),
        ("round7_contract_sha256", round7_contract_text),
    ):
        actual = hashlib.sha256(text.encode("utf-8")).hexdigest()
        require(anchors[key] == actual, f"anchor SHA-256 mismatch for {key}")

    subs = contract["subsystems"]

    # 1. SPI14 NT36532 touch + stylus
    nvt = subs["spi14_nt36532_touch_and_stylus"]
    fw = nvt["live_proc_nvt_fw_version"]
    require(int(fw["fw_ver_hex"], 16) == fw["fw_ver_dec"] == 26, "NVT fw_ver must equal 26 (0x1a)")
    proto = nvt["report_protocol"]
    require(proto["super_resolution_factor"] == 10, "NVT super-resolution factor must be 10")
    require(nvt["input_touchscreen"]["abs_mt_position_x"] == [0, 1840 * proto["super_resolution_factor"]],
            "touchscreen X max must equal 1840 * super_resolution")
    require(nvt["input_touchscreen"]["abs_mt_position_y"] == [0, 2944 * proto["super_resolution_factor"]],
            "touchscreen Y max must equal 2944 * super_resolution")
    require(nvt["input_pen"]["abs_x"] == [0, 1840 * proto["super_resolution_factor"]],
            "pen X max must equal 1840 * super_resolution")
    require(nvt["input_pen"]["abs_y"] == [0, 2944 * proto["super_resolution_factor"]],
            "pen Y max must equal 2944 * super_resolution")
    require(nvt["input_pen"]["abs_pressure"] == [0, 4095], "pen pressure must be 12-bit 0..4095")
    require(f"#define POINT_DATA_LEN {proto['point_data_len_bytes']}" in nt36523_patch_text,
            "patch missing POINT_DATA_LEN 108")
    require(f"#define PEN_DATA_LEN {proto['pen_data_len_bytes']}" in nt36523_patch_text,
            "patch missing PEN_DATA_LEN 14")
    require("buf[1] = 0x7B;" in nt36523_patch_text, "patch missing 0x7B pen disable host command")
    require(proto["upstream_novatek_nvt_ts_compatible"] is False,
            "upstream novatek-nvt-ts must be recorded as incompatible (I2C-only)")

    # 2. Exact 10 stock PS5169 register sequences + driver cross-check
    ps = subs["ps5169_and_usb3_dp_altmode"]
    dseq = ps["ps5169_default_seq"]
    require(len(dseq) == 28, "ps5169_default_seq must contain 28 3-byte entries (84 bytes)")
    require(dseq[0] == {"reg": "0x9d", "val": "0x80", "delay_ms": 0}
            and dseq[1] == {"reg": "0x00", "val": "0x00", "delay_ms": 10}
            and dseq[2] == {"reg": "0x9d", "val": "0x00", "delay_ms": 0},
            "ps5169_default_seq soft-reset sequence mismatch")
    require(dseq[3] == {"reg": "0x40", "val": "0x80", "delay_ms": 0},
            "ps5169_default_seq must write CONFIG_REG 0x40 = 0x80")

    expected_mode_cfg = {
        "USB": "0xc0",
        "USB_FLIP": "0xd0",
        "USB_remove": "0x80",
        "DP": "0xa0",
        "DP_FLIP": "0xb0",
        "DP_remove": "0x80",
        "USB_AND_DP": "0xe0",
        "USB_AND_DP_FLIP": "0xf0",
        "USB_AND_DP_remove": "0x80",
    }
    mseqs = ps["mode_sequences"]
    require(set(mseqs.keys()) == set(expected_mode_cfg.keys()), "mode_sequences key set mismatch")
    for mode_name, cfg_val in expected_mode_cfg.items():
        seq = mseqs[mode_name]
        require(seq[0]["reg"] == "0x40" and seq[0]["val"] == cfg_val,
                f"PS5169 CONFIG_REG 0x40 mismatch for mode {mode_name}")
        regs_written = {e["reg"]: e["val"] for e in seq}
        if mode_name in ("USB", "USB_FLIP", "USB_AND_DP", "USB_AND_DP_FLIP"):
            require(regs_written.get("0x8d") == "0x01" and regs_written.get("0x90") == "0x01",
                    f"mode {mode_name} must enable 50-ohm LFPS on 0x8d and 0x90")
        if mode_name in ("DP", "DP_FLIP", "USB_AND_DP", "USB_AND_DP_FLIP"):
            require(regs_written.get("0xa0") == "0x00" and regs_written.get("0xa1") == "0x04",
                    f"mode {mode_name} must enable AUX (0xa0=0x00) and HPD HIGH (0xa1=0x04)")

    # Verify ps5169.c defines matching register addresses and skips tune_lfps under firmware_handoff
    for macro_line in (
        "#define PS5169_CONFIG_REG\t\t0x40",
        "#define PS5169_USB_RX1_LFPS_REG\t\t0x8d",
        "#define PS5169_USB_RX2_LFPS_REG\t\t0x90",
        "#define PS5169_AUX_MONITORING_REG\t0xa0",
        "#define PS5169_HPD_LEVEL_REG\t\t0xa1",
    ):
        require(macro_line in ps5169_c_text, f"ps5169.c missing expected register definition: {macro_line}")
    handoff_guard = re.search(
        r"if\s*\(\s*!ps5169->firmware_handoff\s*\)\s*\{[^}]*parade,fine-tune-lfps-swing",
        ps5169_c_text,
        re.S,
    )
    require(handoff_guard is not None and ps["mainline_ps5169_c_gap"]["firmware_handoff_skips_tune_lfps"] is True,
            "ps5169.c firmware_handoff tune_lfps gap anchor drifted")

    # 3. CTN730, SMB1396+SMB5 dual-charger & wakeup sources
    csw = subs["ctn730_smb1396_and_wakeup_sources"]
    require(csw["ctn730"]["reset_tlmm_gpio"] == 84 and csw["ctn730"]["enable_tlmm_gpio"] == 160
            and csw["ctn730"]["irq_tlmm_gpio"] == 111, "CTN730 GPIO contract mismatch")
    chg = csw["dual_charger_smb5_and_smb1396"]
    require(chg["smb5_fastchg_current_ma"] * 1000 == chg["smb5_fcc_max_ua"],
            "SMB5 fastchg mA vs uA mismatch")
    require(chg["smb1396_model_name"] == "SMB1398_V3" and chg["smb1396_chip_version"] == 3,
            "SMB1396 live model/version mismatch")
    require(csw["suspend_and_wakeup_sources"]["mem_sleep_default"] == "deep",
            "expected deep mem_sleep default")

    # 4. Round 8 add-only hardware fixup DTS overlay semantic checks
    ov = subs["round8_fixup_dts_overlay"]
    require(f'#include "{ov["includes_base_dts"]}"' in round8_dts_text,
            "Round 8 fixup DTS must include base sm8250-lenovo-tb371fc.dts")

    disp_block = _extract_dts_block(round8_dts_text, r"^&display_panel\s*\{")
    require(f'"{ov["expected_panel_compatible"]}"' in disp_block,
            "Round 8 DTS missing Tianma panel compatible")
    require('status = "disabled";' in disp_block, "Round 8 DTS display_panel must stay safely disabled")

    i2c15_block = _extract_dts_block(round8_dts_text, r"^&i2c15\s*\{")
    for deleted in ov["expected_deleted_i2c15_nodes"]:
        require(f"/delete-node/ {deleted};" in i2c15_block,
                f"Round 8 DTS &i2c15 missing /delete-node/ {deleted};")
    for addr, spec in ov["expected_tfa9894_fixed_nodes"].items():
        node = _extract_dts_block(i2c15_block, rf"{re.escape(spec['label'])}:\s*amplifier@{addr[2:]}\s*\{{")
        require(f'sound-name-prefix = "{spec["prefix"]}";' in node,
                f"Round 8 DTS TFA9894 {addr} prefix mismatch")
        require(f"reset-gpios = <&tlmm {spec['reset_gpio']} GPIO_ACTIVE_HIGH>;" in node,
                f"Round 8 DTS TFA9894 {addr} reset GPIO mismatch")

    i2c9_block = _extract_dts_block(round8_dts_text, r"^&i2c9\s*\{")
    ps_node = _extract_dts_block(i2c9_block, r"ps5169_redriver:\s*typec-retimer@28\s*\{")
    for compat in ov["expected_ps5169_node"]["compatibles"]:
        require(f'"{compat}"' in ps_node, f"Round 8 DTS PS5169 missing compatible {compat}")
    require("parade,fine-tune-lfps-swing;" in ps_node,
            "Round 8 DTS PS5169 missing parade,fine-tune-lfps-swing")
    require("remote-endpoint = <&ps5169_con_ss>;" in _extract_dts_block(round8_dts_text, r"^&pm8150b_typec_mux_in\s*\{"),
            "Round 8 DTS pm8150b_typec_mux_in endpoint not repointed to ps5169_con_ss")
    require("remote-endpoint = <&ps5169_phy_ss>;" in _extract_dts_block(round8_dts_text, r"^&usb_1_qmpphy_out\s*\{"),
            "Round 8 DTS usb_1_qmpphy_out endpoint not repointed to ps5169_phy_ss")

    for reg_label, expected_min in ov["expected_camera_regulator_mins_uv"].items():
        rblock = _extract_dts_block(round8_dts_text, rf"^&{re.escape(reg_label)}\s*\{{")
        require(f"regulator-min-microvolt = <{expected_min}>;" in rblock,
                f"Round 8 DTS {reg_label} min-microvolt mismatch")

    for staged_label in ov["expected_disabled_staged_nodes"]:
        sblock = _extract_dts_block(round8_dts_text, rf"\b{re.escape(staged_label)}:\s*[a-z0-9_-]+@[0-9a-f]+\s*\{{")
        require('status = "disabled";' in sblock,
                f"Round 8 DTS staged node {staged_label} must remain disabled")

    return {
        "schema": CONTRACT_SCHEMA,
        "physical_device_tested": False,
        "ps5169_default_entries": len(dseq),
        "ps5169_mode_sequences": len(mseqs),
        "nvt_fw_ver_hex": fw["fw_ver_hex"],
        "camera_regulator_fixups": sorted(ov["expected_camera_regulator_mins_uv"].keys()),
        "staged_disabled_nodes": len(ov["expected_disabled_staged_nodes"]),
    }
