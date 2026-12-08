#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round 6 hardware contract validators for TB371FC Type-C/DP, Dual-DSI, Touch/Pen,
QCA6390 connectivity, remoteprocs, and remaining unported hardware gaps.

Validates static graph alignment between the pinned mainline Linux 6.12 DTS
(`mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts`), the
sanitized live Android baseline (`docs/evidence/2026-11-24-live-android-baseline.json`),
and upstream Linux 6.12 driver contracts (`nb7vpq904m.c`, `fsa4480`, `nt36523`,
`qca6390-bt`). Does not claim physical Linux 6.12 boot or hardware validation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

CONTRACT_SCHEMA = "tb371fc-round6-typec-dsi-touch-connectivity-contract-v1"
MAINLINE_DTS_REL = Path("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts")
LIVE_BASELINE_REL = Path("docs/evidence/2026-11-24-live-android-baseline.json")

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


def validate_round6_contract(contract: dict, dts_text: str, baseline_text: str) -> dict:
    validate_no_sensitive_identifiers(json.dumps(contract, sort_keys=True))
    require(contract.get("schema") == CONTRACT_SCHEMA, "unexpected Round 6 contract schema")

    flags = contract.get("scope_flags", {})
    require(flags.get("owner_android_readonly_observation") is True, "must record readonly observation")
    require(flags.get("mainline_dts_static_graph_verified") is True, "must record static DTS graph check")
    for must_be_false in (
        "physical_device_tested",
        "physical_device_modified",
        "dp_alt_mode_link_verified",
        "native_dual_dsi_panel_verified",
        "touch_pen_interactive_verified",
        "wifi_bt_rf_verified",
        "ctn730_charging_verified",
        "smb1396_charging_verified",
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        require(flags.get(must_be_false) is False, f"scope flag {must_be_false} must remain false")

    anchors = contract["anchors"]
    actual_dts_sha = hashlib.sha256(dts_text.encode("utf-8")).hexdigest()
    actual_base_sha = hashlib.sha256(baseline_text.encode("utf-8")).hexdigest()
    require(anchors["mainline_dts_sha256"] == actual_dts_sha, "mainline DTS SHA-256 anchor mismatch")
    require(anchors["live_baseline_json_sha256"] == actual_base_sha, "live baseline JSON SHA-256 anchor mismatch")

    subs = contract["subsystems"]

    # 1. Type-C / NB7VPQ904M / FSA4480 / DWC3 / QMP PHY reciprocal graph
    tc = subs["typec_dp_sbu_graph"]
    pm_tc = tc["pm8150b_typec"]
    pm_block = _extract_dts_block(dts_text, r"^&pm8150b_typec\s*\{")
    require(f'status = "{pm_tc["status"]}";' in pm_block, "pm8150b_typec status mismatch")
    require(f"vdd-pdphy-supply = <&{pm_tc['vdd_pdphy_supply']}>;" in pm_block, "pm8150b_typec supply mismatch")
    require(f"svid = /bits/ 16 <{pm_tc['dp_svid']}>;" in pm_block, "DP altmode SVID mismatch")
    require(f"vdo = <{pm_tc['dp_vdo']}>;" in pm_block, "DP altmode VDO mismatch")
    for ep in pm_tc["endpoints"].values():
        require(f"remote-endpoint = <&{ep}>;" in pm_block, f"pm8150b_typec missing remote-endpoint {ep}")

    nb7 = tc["nb7vpq904m_redriver"]
    i2c15_block = _extract_dts_block(dts_text, r"^&i2c15\s*\{")
    nb7_block = _extract_dts_block(i2c15_block, rf"typec-mux@{nb7['i2c_address'][2:]}\s*\{{")
    require(f'compatible = "{nb7["mainline_compatible"]}";' in nb7_block, "nb7vpq904m compatible mismatch")
    require(f"reg = <{nb7['i2c_address']}>;" in nb7_block, "nb7vpq904m reg mismatch")
    require(f"vcc-supply = <&{nb7['vcc_supply']}>;" in nb7_block, "nb7vpq904m vcc-supply mismatch")
    require("retimer-switch;" in nb7_block and "orientation-switch;" in nb7_block,
            "nb7vpq904m missing retimer-switch or orientation-switch")
    lanes_str = " ".join(str(x) for x in nb7["data_lanes"])
    require(f"data-lanes = <{lanes_str}>;" in nb7_block, "nb7vpq904m data-lanes mismatch")
    for ep in nb7["remote_endpoints"].values():
        require(f"remote-endpoint = <&{ep}>;" in nb7_block, f"nb7vpq904m missing remote-endpoint {ep}")

    fsa = tc["fsa4480_sbu_switch"]
    i2c19_block = _extract_dts_block(dts_text, r"^&i2c19\s*\{")
    fsa_block = _extract_dts_block(i2c19_block, rf"typec-mux@{fsa['i2c_address'][2:]}\s*\{{")
    require(f'compatible = "{fsa["mainline_compatible"]}";' in fsa_block, "fsa4480 compatible mismatch")
    require(f"reg = <{fsa['i2c_address']}>;" in fsa_block, "fsa4480 reg mismatch")
    require(f"remote-endpoint = <&{fsa['remote_endpoint']}>;" in fsa_block, "fsa4480 remote-endpoint mismatch")

    usb = tc["usb_dwc3_and_qmpphy"]
    require(f'dr_mode = "{usb["dr_mode"]}";' in _extract_dts_block(dts_text, r"^&usb_1_dwc3\s*\{"),
            "usb_1_dwc3 dr_mode mismatch")
    require(f"remote-endpoint = <&{usb['hs_remote_endpoint']}>;" in _extract_dts_block(dts_text, r"^&usb_1_dwc3_hs_out\s*\{"),
            "usb_1_dwc3_hs_out endpoint mismatch")
    require(f"remote-endpoint = <&{usb['qmp_dp_in_remote_endpoint']}>;" in _extract_dts_block(dts_text, r"^&usb_1_qmpphy_dp_in\s*\{"),
            "usb_1_qmpphy_dp_in endpoint mismatch")
    require(f"remote-endpoint = <&{usb['qmp_out_remote_endpoint']}>;" in _extract_dts_block(dts_text, r"^&usb_1_qmpphy_out\s*\{"),
            "usb_1_qmpphy_out endpoint mismatch")

    # 2. Dual-DSI 2944x1840 panel + SPI14 NT36532 touch/pen
    disp = subs["dual_dsi_panel_and_nt36532_touch"]
    panel = disp["dual_dsi_panel"]
    dsi0_block = _extract_dts_block(dts_text, r"^&mdss_dsi0\s*\{")
    dsi1_block = _extract_dts_block(dts_text, r"^&mdss_dsi1\s*\{")
    require("qcom,dual-dsi-mode;" in dsi0_block and "qcom,sync-dual-dsi;" in dsi0_block and "qcom,master-dsi;" in dsi0_block,
            "mdss_dsi0 dual-DSI properties mismatch")
    require("qcom,dual-dsi-mode;" in dsi1_block and "qcom,sync-dual-dsi;" in dsi1_block,
            "mdss_dsi1 dual-DSI properties mismatch")
    panel_block = _extract_dts_block(dsi0_block, r"display_panel:\s*panel@0\s*\{")
    for compat in panel["panel_compatibles"]:
        require(f'"{compat}"' in panel_block, f"panel missing compatible {compat}")
    require(f"reset-gpios = <&tlmm {panel['reset_tlmm_gpio']} {panel['reset_polarity']}>;" in panel_block,
            "panel reset GPIO mismatch")
    require(f"rotation = <{panel['rotation_degrees']}>;" in panel_block, "panel rotation mismatch")
    require(f"vddio-supply = <&{panel['vddio_supply']}>;" in panel_block, "panel vddio supply mismatch")
    require(f'status = "{panel["mainline_dts_status"]}";' in panel_block, "panel status mismatch")

    touch = disp["nt36532_spi_touch_pen"]
    spi14_block = _extract_dts_block(dts_text, r"^&spi14\s*\{")
    ts_block = _extract_dts_block(spi14_block, r"touchscreen:\s*touchscreen@0\s*\{")
    require(f'compatible = "{touch["mainline_compatible"]}";' in ts_block, "touch compatible mismatch")
    require(f"spi-max-frequency = <{touch['spi_max_frequency_hz']}>;" in ts_block, "touch SPI frequency mismatch")
    require(f"reset-gpios = <&tlmm {touch['reset_tlmm_gpio']} GPIO_ACTIVE_LOW>;" in ts_block, "touch reset GPIO mismatch")
    require(f"irq-gpios = <&tlmm {touch['irq_tlmm_gpio']} GPIO_ACTIVE_HIGH>;" in ts_block, "touch IRQ GPIO mismatch")
    require(f"panel-id-gpios = <&tlmm {touch['panel_id_tlmm_gpio']} GPIO_ACTIVE_HIGH>;" in ts_block,
            "touch panel-id GPIO mismatch")
    require(f"novatek,swrst-n8-addr = <{touch['swrst_n8_addr']}>;" in ts_block, "touch swrst addr mismatch")
    require(touch["boe_firmware"] in ts_block and touch["tianma_firmware"] in ts_block,
            "touch BOE/Tianma firmware names mismatch")
    tlmm_block = _extract_dts_block(dts_text, r"^&tlmm\s*\{")
    for pin in touch["tlmm_spi_pins"]:
        require(f'"{pin}"' in tlmm_block, f"tlmm missing SPI pin {pin}")

    # 3. QCA6390 Wi-Fi/BT & Remoteprocs
    conn = subs["qca6390_connectivity_and_remoteprocs"]
    pcie1_block = _extract_dts_block(dts_text, r"^&pcie1\s*\{")
    require(f"wake-gpios = <&tlmm {conn['pcie1_wifi']['wake_tlmm_gpio']} GPIO_ACTIVE_HIGH>;" in pcie1_block,
            "pcie1 wake GPIO mismatch (must stay remapped to GPIO81 to free CTN730 GPIO84)")
    require(f'compatible = "{conn["pcie1_wifi"]["pmu_compatible"]}";' in dts_text, "qca6390-pmu missing")
    require(f'pins = "gpio{conn["pcie1_wifi"]["wlan_en_tlmm_gpio"]}";' in tlmm_block, "wlan_en GPIO mismatch")
    require(f'pins = "gpio{conn["uart6_bluetooth"]["bt_en_tlmm_gpio"]}";' in tlmm_block, "bt_en GPIO mismatch")
    uart6_block = _extract_dts_block(dts_text, r"^&uart6\s*\{")
    require(f'compatible = "{conn["uart6_bluetooth"]["mainline_compatible"]}";' in uart6_block,
            "uart6 bluetooth compatible mismatch")
    for rproc, fw in conn["remoteprocs"].items():
        block = _extract_dts_block(dts_text, rf"^&{rproc}\s*\{{")
        require(f'firmware-name = "{fw}";' in block, f"{rproc} firmware-name mismatch")

    # 4. Open porting gaps cross-checked against live Android baseline JSON
    gaps = subs["open_porting_gaps"]
    ctn = gaps["ctn730_pen_charger"]
    require(ctn["reset_tlmm_gpio"] == conn["pcie1_wifi"]["remapped_from_gpio"],
            "CTN730 reset GPIO must match freed PCIe1 wake GPIO84")
    require("ctn730" not in dts_text and ctn["mainline_dts_node_present"] is False,
            "CTN730 DTS gap flag out of sync")

    smb = gaps["smb1396_charge_pump"]
    require(smb["live_modalias"] in baseline_text, "live baseline missing smb1396 modalias")
    require(smb["live_child_compatible"] in baseline_text, "live baseline missing smb1396 div2_cp child")
    require("smb1396" not in dts_text and smb["mainline_dts_node_present"] is False,
            "SMB1396 DTS gap flag out of sync")

    return {
        "schema": CONTRACT_SCHEMA,
        "dts_aligned": True,
        "physical_device_tested": False,
        "verified_groups": sorted(subs.keys()),
        "remoteprocs_verified": sorted(conn["remoteprocs"].keys()),
        "open_gap_count": len(gaps),
    }
