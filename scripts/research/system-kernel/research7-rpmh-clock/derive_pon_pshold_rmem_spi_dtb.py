#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive reproducible TB371FC Linux 6.12 DTB fixes for static reserved-memory, SPI pin-40 and PS_HOLD."""
from __future__ import annotations

import argparse
import copy
import hashlib
import os
from pathlib import Path
import struct
import sys
import time

B = Path("/build-hwen-ssd-91bf")
ISOLATED_WORKSPACE = B / "gemini-linux612-r2-20261202"
OLD_HERE = B / "minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
OLD_REPO = OLD_HERE.parents[3]
BASE_DTB = B / "minimal-inputs03-1c9330/runtime-dt/board-model-geni-console-rpmh-cx-hwen-v1.dtb"
BASE_DTB_ID = {
    "bytes": 127416,
    "sha256": "80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476",
}
DTC = B / "kernel-build02-1c9330/out/scripts/dtc/dtc"
DTC_ID = {
    "bytes": 176504,
    "sha256": "2c4d60b8b42128d9d225f8748fa620253fd0624bd1f668fe29616ace8521e66c",
}
READER_REL = "scripts/research/build/qualify_dt_profiles.py"
READER_SHA = "ca71975e0b54efb4335aaa9af667941751ac20215cdbb6d60cec477ebbc48a26"
SCHEMA = "tb371fc-pon-pshold-rmem-spi-dtb-v1"
OUTPUT_NAME = "board-model-geni-console-rpmh-cx-hwen-pon-rmem-spi-v1.dtb"
PHASES = ("decompile-hwen-runtime-dtb", "compile-pon-rmem-spi-runtime-dtb")

TLMM = "/soc@0/pinctrl@f100000"
SPI14 = "/soc@0/geniqup@8c0000/spi@880000"
SPI14_DEFAULT = TLMM + "/qup14-spi-default-state"
SPI14_SLEEP = TLMM + "/qup14-spi-sleep-state"
PON_NODE = "/soc@0/spmi@c440000/pmic@0/pon@800"
PWRKEY_NODE = PON_NODE + "/pwrkey"
RESIN_NODE = PON_NODE + "/resin"
OLD_SPLASH = "/reserved-memory/memory@9c000000"
NEW_RESTART = "/soc@0/restart@c264000"
NEW_SYSCON_NODE = NEW_RESTART + "/reboot-pshold"
SYSCON_COMPAT = "syscon-reboot"

ADDED_RMEM_SPECS = {
    "/reserved-memory/res_xbl_uefi_log_region@80880000": {
        "base": 0x80880000,
        "size": 0x00014000,
        "no_map": True,
        "compatible": ["removed-dma-pool"],
        "label": None,
    },
    "/reserved-memory/disp_rdump_region@9c000000": {
        "base": 0x9C000000,
        "size": 0x00800000,
        "no_map": True,
        "compatible": None,
        "label": "disp_rdump_region",
    },
    "/reserved-memory/cont_splash_region@9c800000": {
        "base": 0x9C800000,
        "size": 0x01B00000,
        "no_map": True,
        "compatible": None,
        "label": "cont_splash_region",
    },
    "/reserved-memory/dfps_data_region@9e300000": {
        "base": 0x9E300000,
        "size": 0x00100000,
        "no_map": False,
        "compatible": None,
        "label": "dfps_data_region",
    },
    "/reserved-memory/boot_log_region@b0000000": {
        "base": 0xB0000000,
        "size": 0x00080000,
        "no_map": True,
        "compatible": ["removed-dma-pool"],
        "label": None,
    },
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def cells(raw):
    require(isinstance(raw, (bytes, bytearray)) and len(raw) % 4 == 0, "unaligned DT cells")
    return list(struct.unpack(">" + str(len(raw) // 4) + "I", raw))

def packed(*values):
    return struct.pack(">" + str(len(values)) + "I", *values)

def strings(raw):
    require(isinstance(raw, (bytes, bytearray)) and (not raw or raw.endswith(b"\x00")), "unterminated DT string")
    return bytes(raw)[:-1].decode("ascii").split("\x00") if raw else []

def strlist(*values):
    return b"".join(v.encode("ascii") + b"\x00" for v in values)

def fdt_layout(raw):
    require(isinstance(raw, (bytes, bytearray)) and len(raw) >= 40, "short FDT header")
    magic, total, off_struct, off_strings, off_mem, version, compat, boot, slen, ssize = struct.unpack_from(">10I", raw)
    require(magic == 0xD00DFEED and total == len(raw) and version == 17 and compat == 16, "unexpected FDT header")
    require(off_mem >= 40 and off_mem % 8 == 0 and off_struct >= 40 and off_struct % 4 == 0 and off_strings >= 40 and off_struct + ssize <= total and off_strings + slen <= total, "FDT block out of bounds")
    offset, entries = off_mem, []
    limit = min(off_struct, off_strings)
    while True:
        require(offset + 16 <= limit, "unterminated FDT memreserve map")
        address, size = struct.unpack_from(">QQ", raw, offset)
        offset += 16
        if address == 0 and size == 0:
            break
        entries.append([address, size])
    return {"version": version, "last_compatible_version": compat, "boot_cpuid_phys": boot, "memory_reservations": entries}

def parse_fdt_nodes(raw):
    fdt_layout(raw)
    _, total, off_struct, off_strings, _, _, _, _, slen, ssize = struct.unpack_from(">10I", raw)
    sblock = bytes(raw[off_strings : off_strings + slen])
    def prop_name(noff):
        end = sblock.index(0, noff)
        return sblock[noff:end].decode("ascii")
    pos = off_struct
    end_struct = off_struct + ssize
    stack = []
    nodes = {}
    while pos < end_struct:
        (tok,) = struct.unpack_from(">I", raw, pos)
        pos += 4
        if tok == 1:
            nend = raw.index(0, pos)
            name = bytes(raw[pos:nend]).decode("ascii")
            pos = (nend + 4) & ~3
            stack.append(name)
            path = "/" + "/".join(x for x in stack if x) if len(stack) > 1 else "/"
            require(path not in nodes, "duplicate FDT node path: " + path)
            nodes[path] = {}
        elif tok == 2:
            require(bool(stack), "unbalanced FDT END_NODE")
            stack.pop()
        elif tok == 3:
            plen, noff = struct.unpack_from(">2I", raw, pos)
            pos += 8
            val = bytes(raw[pos : pos + plen])
            pos = (pos + plen + 3) & ~3
            path = "/" + "/".join(x for x in stack if x) if len(stack) > 1 else "/"
            pname = prop_name(noff)
            require(pname not in nodes[path], f"duplicate property {pname} on {path}")
            nodes[path][pname] = val
        elif tok == 4:
            continue
        elif tok == 9:
            break
        else:
            raise ValueError(f"unknown FDT token {tok}")
    require(not stack, "unclosed FDT node stack")
    return nodes

def collect_phandles(nodes):
    result = {}
    for name, props in nodes.items():
        if "phandle" not in props:
            continue
        val = cells(props["phandle"])
        require(len(val) == 1 and 0 < val[0] < 0xFFFFFFFF and val[0] not in result, "invalid/duplicate phandle")
        result[val[0]] = name
    return result

def static_rmem_inventory(nodes):
    entries = []
    for path, props in sorted(nodes.items()):
        if not path.startswith("/reserved-memory/") or path.count("/") != 2:
            continue
        require("reg" in props, "expected static reg property on " + path)
        reg = cells(props["reg"])
        require(len(reg) == 4 and reg[0] == 0 and reg[2] == 0, "expected 64-bit static reg on " + path)
        base, size = reg[1], reg[3]
        require(base >= 0x80000000 and size > 0 and base % 0x1000 == 0 and size % 0x1000 == 0, "unaligned reserved-memory window: " + path)
        entries.append({"path": path, "base": base, "end_exclusive": base + size, "size": size, "no_map": "no-map" in props})
    entries.sort(key=lambda r: (r["base"], r["end_exclusive"], r["path"]))
    for prev, curr in zip(entries, entries[1:]):
        require(prev["end_exclusive"] <= curr["base"], f"overlapping reserved-memory regions: {prev['path']} vs {curr['path']}")
    return entries

def validate_base_dtb(nodes):
    for required_node in ("/", "/reserved-memory", OLD_SPLASH, TLMM, SPI14, SPI14_DEFAULT, SPI14_SLEEP, PON_NODE, PWRKEY_NODE, RESIN_NODE):
        require(required_node in nodes, "missing required base DTB node: " + required_node)
    require(NEW_RESTART not in nodes and NEW_SYSCON_NODE not in nodes, "PS_HOLD node already present in base DTB")
    for added in ADDED_RMEM_SPECS:
        require(added not in nodes, "added reserved-memory node already present: " + added)
    require("phandle" not in nodes[OLD_SPLASH], "memory@9c000000 unexpectedly referenced by phandle")
    require(cells(nodes[OLD_SPLASH]["reg"]) == [0, 0x9C000000, 0, 0x02300000] and "no-map" in nodes[OLD_SPLASH], "unexpected memory@9c000000 aperture in base DTB")
    require(cells(nodes[TLMM].get("gpio-reserved-ranges", b"")) == [40, 4], "expected stale donor gpio-reserved-ranges = <40 4> on base TLMM")
    require(strings(nodes[SPI14_DEFAULT]["pins"]) == ["gpio40", "gpio41", "gpio42", "gpio43"] and strings(nodes[SPI14_DEFAULT]["function"]) == ["qup14"] and cells(nodes[SPI14_DEFAULT]["drive-strength"]) == [6] and "bias-disable" in nodes[SPI14_DEFAULT], "unexpected qup14-spi-default-state properties in base DTB")
    require(strings(nodes[PON_NODE]["compatible"]) == ["qcom,pm8998-pon"] and cells(nodes[PON_NODE]["mode-bootloader"]) == [2] and cells(nodes[PON_NODE]["mode-recovery"]) == [1], "unexpected PM8150 PON contract in base DTB")
    old_rmem = static_rmem_inventory(nodes)
    require(len(old_rmem) == 19, "expected 19 static reserved-memory nodes in base DTB")
    return {"old_phandles": collect_phandles(nodes), "old_rmem_count": len(old_rmem)}

def build_dts_overlay():
    child_name = "reboot-pshold"
    return f"""
&{{/reserved-memory}} {{
    /delete-node/ memory@9c000000;

    res_xbl_uefi_log_region@80880000 {{
        compatible = "removed-dma-pool";
        reg = <0x00 0x80880000 0x00 0x14000>;
        no-map;
    }};

    disp_rdump_region@9c000000 {{
        reg = <0x00 0x9c000000 0x00 0x800000>;
        label = "disp_rdump_region";
        no-map;
    }};

    cont_splash_region@9c800000 {{
        reg = <0x00 0x9c800000 0x00 0x1b00000>;
        label = "cont_splash_region";
        no-map;
    }};

    dfps_data_region@9e300000 {{
        reg = <0x00 0x9e300000 0x00 0x100000>;
        label = "dfps_data_region";
    }};

    boot_log_region@b0000000 {{
        compatible = "removed-dma-pool";
        reg = <0x00 0xb0000000 0x00 0x80000>;
        no-map;
    }};
}};

&{{{TLMM}}} {{
    /delete-property/ gpio-reserved-ranges;
}};

&{{/soc@0}} {{
    pshold_syscon_r2: restart@c264000 {{
        compatible = "qcom,pshold", "syscon", "simple-mfd";
        reg = <0x00 0x0c264000 0x00 0x04>;

        {child_name} {{
            compatible = "{SYSCON_COMPAT}";
            regmap = <&pshold_syscon_r2>;
            offset = <0x00>;
            mask = <0xffffffff>;
            value = <0x00>;
            priority = <192>;
        }};
    }};
}};
"""

def expected_derived_nodes(before, pshold_phandle):
    info = validate_base_dtb(before)
    require(0 < pshold_phandle < 0xFFFFFFFF and pshold_phandle not in info["old_phandles"], "new pshold syscon phandle collides")
    after = copy.deepcopy(before)
    del after[OLD_SPLASH]
    for path, spec in ADDED_RMEM_SPECS.items():
        props = {"reg": packed(0, spec["base"], 0, spec["size"])}
        if spec["no_map"]:
            props["no-map"] = b""
        if spec["compatible"] is not None:
            props["compatible"] = strlist(*spec["compatible"])
        if spec["label"] is not None:
            props["label"] = strlist(spec["label"])
        after[path] = props
    require("gpio-reserved-ranges" in after[TLMM], "missing gpio-reserved-ranges before removal")
    del after[TLMM]["gpio-reserved-ranges"]
    after[NEW_RESTART] = {
        "compatible": strlist("qcom,pshold", "syscon", "simple-mfd"),
        "reg": packed(0, 0x0C264000, 0, 0x04),
        "phandle": packed(pshold_phandle),
    }
    after[NEW_SYSCON_NODE] = {
        "compatible": strlist(SYSCON_COMPAT),
        "regmap": packed(pshold_phandle),
        "offset": packed(0),
        "mask": packed(0xFFFFFFFF),
        "value": packed(0),
        "priority": packed(192),
    }
    return after

def compare_derived_dtb(before, after, old_layout, new_layout):
    require(old_layout == new_layout, "FDT header layout or memreserve map changed")
    require(NEW_RESTART in after and "phandle" in after[NEW_RESTART], "new restart@c264000 phandle missing")
    pshold_ph = cells(after[NEW_RESTART]["phandle"])
    require(len(pshold_ph) == 1, "invalid restart@c264000 phandle width")
    wanted = expected_derived_nodes(before, pshold_ph[0])
    require(set(after) == set(wanted), "derived DTB node set differs from exact contract")
    for path, props in wanted.items():
        require(after[path] == props, "unapproved property difference on node " + path)
    new_rmem = static_rmem_inventory(after)
    require(len(new_rmem) == 23, "derived DTB must contain all 23 physical static reserved-memory windows")
    require("gpio-reserved-ranges" not in after[TLMM], "stale gpio-reserved-ranges still present on TLMM")
    return {
        "old_node_count": len(before),
        "new_node_count": len(after),
        "removed_nodes": [OLD_SPLASH],
        "added_nodes": sorted([*ADDED_RMEM_SPECS.keys(), NEW_RESTART, NEW_SYSCON_NODE]),
        "modified_nodes": {TLMM: ["deleted:gpio-reserved-ranges"]},
        "old_phandles_byte_identical": True,
        "new_phandles": {"restart_syscon": pshold_ph[0]},
        "static_reserved_memory_count_before": 19,
        "static_reserved_memory_count_after": 23,
        "splash_aperture_partitioned_no_overlap": {
            "disp_rdump_region": ["0x9c000000", "0x00800000", True],
            "cont_splash_region": ["0x9c800000", "0x01b00000", True],
            "combined_no_map_bytes": 0x02300000,
        },
        "gpio40_43_unreserved_qup14": True,
        "pshold_syscon_priority": 192,
        "all_other_nodes_byte_identical": True,
    }

def derive(args):
    require(
        args.work.is_absolute()
        and args.work.parent == ISOLATED_WORKSPACE
        and args.work.name.startswith("pon-rmem-spi-dt-")
        and not os.path.lexists(args.work),
        "fresh isolated DTB output directory required under gemini-linux612-r2-20261202",
    )
    sys.path.insert(0, str(OLD_HERE))
    import hwen_recipe_support as sup
    os.umask(0o077)
    args.work.mkdir(mode=0o700)
    record = {
        "schema": SCHEMA,
        "complete": False,
        "passed": False,
        "started_utc": sup.utc(),
        "commands": [],
        "guest_executed": False,
        "physical_device_tested": False,
        "physical_device_modified": False,
        "default_board_profile_qualified": False,
        "kernel_recompiled": False,
        "kernel_resigned": False,
        "private_key_read": False,
        "base_runtime_dtb_modified": False,
    }
    class DTRunner(sup.Runner):
        def checkpoint(self):
            sup.save(self.work / "dt-result.json", self.record)
    started = time.monotonic()
    runner = DTRunner(args.work, record)
    runner.install()
    try:
        source_inputs = {
            str(BASE_DTB): {"identity": sup.pin(BASE_DTB, BASE_DTB_ID), "stat": sup.stamp(BASE_DTB)},
            str(DTC): {"identity": sup.pin(DTC, DTC_ID), "stat": sup.stamp(DTC)},
            str(OLD_REPO / READER_REL): {"identity": sup.pin(OLD_REPO / READER_REL, READER_SHA), "stat": sup.stamp(OLD_REPO / READER_REL)},
            str(Path(__file__)): {"identity": sup.identity(Path(__file__)), "stat": sup.stamp(Path(__file__))},
        }
        record["inputs"] = source_inputs
        record["base_dtb"] = {"path": str(BASE_DTB), **BASE_DTB_ID}
        record["recipe"] = sup.identity(Path(__file__))
        raw_before = BASE_DTB.read_bytes()
        before_nodes = parse_fdt_nodes(raw_before)
        old_layout = fdt_layout(raw_before)
        validate_base_dtb(before_nodes)
        decompiled = args.work / "hwen-v1.decompiled.dts"
        runner.run("decompile-hwen-runtime-dtb", [DTC, "-I", "dtb", "-O", "dts", "-o", decompiled, BASE_DTB], timeout=120, limit=2 * 1024 ** 2)
        overlay_text = build_dts_overlay()
        generated_dts = args.work / "runtime-pon-rmem-spi.dts"
        with generated_dts.open("xb") as stream:
            stream.write(decompiled.read_bytes())
            stream.write(overlay_text.encode("ascii"))
        out_dtb = args.work / OUTPUT_NAME
        runner.run("compile-pon-rmem-spi-runtime-dtb", [DTC, "-I", "dts", "-O", "dtb", "-V", str(old_layout["version"]), "-b", str(old_layout["boot_cpuid_phys"]), "-o", out_dtb, generated_dts], timeout=120, limit=2 * 1024 ** 2)
        raw_after = out_dtb.read_bytes()
        after_nodes = parse_fdt_nodes(raw_after)
        new_layout = fdt_layout(raw_after)
        record["contract"] = compare_derived_dtb(before_nodes, after_nodes, old_layout, new_layout)
        record["overlay_dts"] = {"bytes": len(overlay_text.encode("ascii")), "sha256": hashlib.sha256(overlay_text.encode("ascii")).hexdigest()}
        record["generated_dts"] = sup.identity(generated_dts)
        record["dtb"] = {"path": str(out_dtb), **sup.identity(out_dtb), "stat": sup.stamp(out_dtb)}
        for name, wanted in source_inputs.items():
            require(sup.stamp(Path(name)) == wanted["stat"] and sup.identity(Path(name)) == wanted["identity"], "DT derivation input mutated: " + name)
        record["inputs_unchanged"] = True
        require([r["name"] for r in record["commands"]] == list(PHASES) and all(r["child_started"] is True and r["child_reaped"] is True and type(r["exit_code"]) is int and r["exit_code"] == 0 for r in record["commands"]), "DT derivation child commands incomplete")
        runner.check()
        record.update(complete=True, passed=True)
    except BaseException as exc:
        record.update(complete=False, passed=False, error=repr(exc))
        raise
    finally:
        record["finished_utc"] = sup.utc()
        record["elapsed_seconds"] = time.monotonic() - started
        record["cancelled_signal"] = runner.cancelled
        runner.close()
        sup.save(args.work / "dt-result.json", record)
    return record

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    derive(parser.parse_args())

if __name__ == "__main__":
    main()
