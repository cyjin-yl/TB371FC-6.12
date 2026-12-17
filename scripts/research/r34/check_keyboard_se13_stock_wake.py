#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare only the keyboard-facing FDT topology, not GPIO/rail state."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native_dt import MAX_FDT_BYTES, _parse_tree

STOCK_CLIENT = "/soc/i2c@a94000/mouse@60"
LINUX_CLIENT = "/soc@0/geniqup@ac0000/i2c@a94000/keyboard-cover@60"
STOCK_TLMM = "/soc/pinctrl@f000000"
LINUX_TLMM = "/soc@0/pinctrl@f100000"
STOCK_RPMH = "/soc/rsc@18200000/rpmh-regulator-ldoc10"
STOCK_RAIL = STOCK_RPMH + "/regulator-pm8150a-l10"
LINUX_RPMH = "/soc@0/rsc@18200000/regulators-1"
LINUX_RAIL = LINUX_RPMH + "/ldo10"
TRIAL_SHA = "ded653742cbf42c0587b85a9263f1808c552ba5d91f0283bae6a801bcdec2fe9"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def cells(raw):
    require(len(raw) % 4 == 0, "invalid FDT cell extent")
    return struct.unpack(">" + "I" * (len(raw) // 4), raw)


def tree(path, expected, *, stock):
    require(re.fullmatch(r"[0-9a-f]{64}", expected) is not None, "expected SHA-256 required")
    with path.open("rb") as f:
        raw = f.read(MAX_FDT_BYTES + 1)
    require(len(raw) <= MAX_FDT_BYTES and sha256(raw).hexdigest() == expected,
            "unexpected stock DTB identity" if stock else "unexpected Linux DTB identity")
    # Exact archived stock blob has nonzero property padding. The repository
    # parser's diagnostic mode retains all structural bounds checks.
    return _parse_tree(raw, allow_nonzero_padding=stock)[0]


def require_cells(node, prop, expected):
    require(prop in node and cells(node[prop]) == expected, "unexpected cells: " + prop)


def check_cover(nodes, *, stock):
    path, tlmm = (STOCK_CLIENT, STOCK_TLMM) if stock else (LINUX_CLIENT, LINUX_TLMM)
    node = nodes[path]
    phandle, = cells(nodes[tlmm]["phandle"])
    require(node.get("compatible") == b"hid-over-i2c\0", "unexpected cover binding")
    require_cells(node, "reg", (0x60,))
    require_cells(node, "hid-descr-addr", (1,))
    require_cells(node, "interrupt-parent", (phandle,))
    require_cells(node, "interrupts", (110, 0 if stock else 8))
    require_cells(node, "post-power-on-delay-ms", (100,))
    require_cells(nodes[path.rsplit("/", 1)[0]], "clock-frequency",
                  (1_000_000 if stock else 400_000,))
    if stock:
        require_cells(node, "mcu_resume_gpio", (phandle, 108, 0))
        require_cells(node, "mcu_rst_gpio", (phandle, 114, 0))
    else:
        require_cells(node, "wake-gpios", (phandle, 108, 0))
        require_cells(node, "reset-gpios", (phandle, 114, 1))
        require_cells(node, "post-reset-deassert-delay-ms", (120,))
    for prop in ("vdd-supply", "vddl-supply", "enable-gpios"):
        require(prop not in node, "unexpected cover control: " + prop)
    for key, values in nodes.items():
        if key.startswith(tlmm + "/") and "gpio-hog" in values:
            raw = values.get("gpios", b"")
            require(108 not in cells(raw)[::2], "unexpected bank-relative GPIO108 hog")


def check_rail(stock, linux):
    rail = stock[STOCK_RAIL]
    require(stock[STOCK_RPMH].get("qcom,resource-name") == b"ldoc10\0",
            "wrong stock RPMh resource")
    require(rail.get("regulator-name") == b"pm8150a_l10\0" and
            rail.get("regulator-always-on") == b"", "wrong stock rail name or policy")
    for prop in ("regulator-min-microvolt", "regulator-max-microvolt", "qcom,init-voltage"):
        require_cells(rail, prop, (3_312_000,))
    require(linux[LINUX_RPMH].get("qcom,pmic-id") == b"c\0" and
            linux[LINUX_RPMH].get("compatible") == b"qcom,pm8150l-rpmh-regulators\0",
            "wrong mainline RPMh PMIC")
    rail = linux[LINUX_RAIL]
    require(rail.get("regulator-name") == b"vreg_l10c_3p0\0", "wrong Linux rail node")
    require_cells(rail, "regulator-min-microvolt", (3_000_000,))
    require_cells(rail, "regulator-max-microvolt", (3_312_000,))
    require("regulator-always-on" not in rail and "regulator-boot-on" not in rail,
            "unexpected mainline rail policy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_dtb", type=Path, help="locally retained approved stock DTB; never exported")
    parser.add_argument("--stock-sha256", required=True, help="operator-pinned exact stock input digest")
    parser.add_argument("linux_dtb", type=Path, help="exact 400 kHz + 100 ms diagnostic DTB")
    args = parser.parse_args()
    stock = tree(args.stock_dtb, args.stock_sha256, stock=True)
    linux = tree(args.linux_dtb, TRIAL_SHA, stock=False)
    check_cover(stock, stock=True)
    check_cover(linux, stock=False)
    check_rail(stock, linux)
    print("Stock/Linux cover GPIO and ldoc10 DT contracts matched; no voltage or runtime state tested")


if __name__ == "__main__":
    main()
