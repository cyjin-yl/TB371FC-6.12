#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile/check only the opt-in ADC5 declaration DT, never a guest or init.

The fixed 17-channel multi-consumer DT is an immutable comparison input.  This
entry point does not add a runtime profile or relax mm8013_ktz_consumer.py.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import time

import mm8013_ktz_consumer as consumer


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
DTS = "sm8250-lenovo-tb371fc-adc5-28-declarations-qemu-6.12.dts"
BASE_COMMIT = "2c97c9b8cecd6f6336539e0fc9005ffdf65711eb"
BASE_TREE = "3eccc343fc9b50001f2f9b20593a25ca068fd072"
BASE_DTB_SHA256 = "75bb32c27841d674155e93b230e97001ea0ee8ef94ca9ce4c7fe418a32c384fd"
BASE_DTB_BYTES = 138529
ADC5_BINDING_HEADER_SHA256 = "de30a5f7f117824e1fc290c4b140f7ca36cbaea1b2bbb20eefd8bb5bd68846ed"
DTB_LIMIT = 2 * 1024 * 1024
OLD_CHANNELS = {
    0: (0, 1, 6, 0x4c, 0x4d, 0x4e),
    2: (0, 1, 6, 9, 0x4f),
    4: (0, 1, 6, 0x4d, 0x4e, 0x4f),
}
# Exact stock-declared properties, not inferred hardware values or samples.
# SID, selector, label, prescaling, optional settle, ratiometric presence.
ADDITIONS = (
    (0, 0x83, "vph_pwr", (1, 3), None, False),
    (0, 0x85, "vcoin", (1, 3), None, False),
    (2, 0x07, "usb_in_i_uv", (1, 1), None, False),
    (2, 0x08, "usb_in_v_div_16", (1, 16), None, False),
    (2, 0x0e, "smb1390_therm", (1, 1), 200, False),
    (2, 0x1e, "chg_mid", (1, 6), None, False),
    (2, 0x4b, "bat_id", (1, 1), 200, True),
    (2, 0x4e, "smb1355_therm", (1, 1), 200, True),
    (2, 0x83, "vph_pwr", (1, 3), None, False),
    (2, 0x99, "chg_sbux", (1, 3), None, False),
    (4, 0x83, "vph_pwr", (1, 3), None, False),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cells(*values):
    return struct.pack(">" + "I" * len(values), *values)


def adc_path(sid):
    return f"/soc@0/spmi@c440000/pmic@{sid:x}/adc@3100"


def added_nodes():
    result = {}
    for sid, channel, label, prescale, settle, ratiometric in ADDITIONS:
        props = {"reg": cells(channel), "label": label.encode("ascii") + b"\0",
                 "qcom,pre-scaling": cells(*prescale)}
        if settle is not None:
            props["qcom,hw-settle-time"] = cells(settle)
        if ratiometric:
            props["qcom,ratiometric"] = b""
        result[f"{adc_path(sid)}/channel@{channel:x}"] = props
    return result


def identity_bytes(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def identity(path):
    return {"path": str(path), **identity_bytes(Path(path).read_bytes())}


def properties_json(props):
    return {key: {"hex": raw.hex(), **identity_bytes(raw)}
            for key, raw in sorted(props.items())}


def inventory(nodes):
    result = {}
    for sid in OLD_CHANNELS:
        parent = adc_path(sid)
        require(parent in nodes, f"missing ADC controller for SID{sid}")
        children = {path: props for path, props in nodes.items()
                    if path.rsplit("/", 1)[0] == parent}
        selectors = []
        for path, props in children.items():
            require(len(props.get("reg", b"")) == 4, f"invalid channel reg: {path}")
            value = struct.unpack(">I", props["reg"])[0]
            require(path == f"{parent}/channel@{value:x}", f"channel name/reg differs: {path}")
            selectors.append(value)
        require(len(selectors) == len(set(selectors)), f"repeated channel selector for SID{sid}")
        result[sid] = sorted(selectors)
    return result


def check_nodes(before, after):
    """Compare the entire tree; there are no ignored nodes or properties."""
    require(inventory(before) == {sid: list(values) for sid, values in OLD_CHANNELS.items()},
            "baseline is not the exact 17-channel inventory")
    expected = added_nodes()
    require(not (before.keys() & expected.keys()), "new declaration already exists in baseline")
    require(after.keys() == before.keys() | expected.keys(), "DT node inventory delta is not exactly eleven")
    for path, props in before.items():
        require(after[path] == props, f"existing DT properties changed: {path}")
    for path, props in expected.items():
        require(after[path] == props, f"new declaration properties differ: {path}")
    counts = {sid: len(channels) for sid, channels in inventory(after).items()}
    require(counts == {0: 8, 2: 13, 4: 7}, "28-channel inventory differs")
    return {
        "schema": "tb371fc-adc5-28-declarations-static-contract-v1",
        "declarations_only": True,
        "base_source_commit": BASE_COMMIT,
        "base_source_tree": BASE_TREE,
        "before_node_count": len(before), "after_node_count": len(after),
        "added_nodes": {path: properties_json(props) for path, props in sorted(expected.items())},
        "removed_nodes": [], "changed_existing_properties": [],
        "channel_counts_by_sid": counts,
        "existing_17_channels": {
            f"{adc_path(sid)}/channel@{channel:x}": properties_json(before[f"{adc_path(sid)}/channel@{channel:x}"])
            for sid, channels in OLD_CHANNELS.items() for channel in channels
        },
        "all_existing_properties_and_phandles_unchanged": True,
        "inherited_runtime_profile": "mm8013-ktz-pdc-llcc-adc5-multi-events-v1",
        "runtime_profile_added": False,
        "runtime_helper_must_reject_this_dtb": True,
        "runtime_qualified": False, "physical_samples_or_calibration_verified": False,
        "physical_supply_irq_or_timing_verified": False,
    }


def parse_make_dependencies(text):
    """Parse the single GCC/CPP Make rule used for -MD/-MF dependencies.

    CPP emits Make syntax, not shell syntax: single quotes are literal, dollars
    are doubled, and Make-special whitespace/#/colon/backslash are escaped.
    """
    text = text.replace("\\\r\n", " ").replace("\\\n", " ")
    make_special = " \t#:\\%"

    def find_rule_colon(value):
        index = 0
        while index < len(value):
            if value[index] == "\\" and index + 1 < len(value) and value[index + 1] in make_special:
                index += 2
                continue
            if value[index] == ":":
                return index
            index += 1
        return None

    colon = find_rule_colon(text)
    require(colon is not None, "missing CPP dependency target")

    words, current = [], []
    index = colon + 1
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in make_special:
            current.append(text[index + 1])
            index += 2
            continue
        if char == "$" and current and current[-1] == "$":
            current[-1] = "$"
        elif char.isspace():
            if current:
                words.append("".join(current))
                current = []
        else:
            current.append(char)
        index += 1
    require(not text.endswith("\\"), "trailing escape in CPP dependencies")
    if current:
        words.append("".join(current))
    require(words, "empty CPP dependency list")
    return words


def read_fdt_snapshot(data):
    """Decode the complete semantic FDT used by the declaration contract."""
    require(len(data) >= 40, "short FDT")
    (magic, total, off_struct, off_strings, off_reservations, version,
     last_comp_version, boot_cpuid_phys, size_strings,
     size_struct) = struct.unpack_from(">10I", data)
    require(magic == 0xD00DFEED, "unexpected FDT magic")
    require(version >= 17 and last_comp_version <= version, "unexpected FDT version")
    require(total == len(data), "FDT total size differs from file size")
    for offset, size, label in ((off_struct, size_struct, "structure"),
                                (off_strings, size_strings, "strings"),
                                (off_reservations, 0, "reservations")):
        require(40 <= offset <= total, f"FDT {label} block outside file")
    require(off_struct + size_struct <= total, "FDT structure block outside file")
    require(off_strings + size_strings <= total, "FDT string block outside file")
    require(size_struct % 4 == 0, "FDT structure block is not word-aligned")

    reservations = []
    offset = off_reservations
    while True:
        require(offset + 16 <= total, "unterminated FDT reservation map")
        address, size = struct.unpack_from(">2I", data, offset)
        offset += 16
        if address == 0 and size == 0:
            break
        reservations.append({"address": address, "size": size})

    limit = off_struct + size_struct
    string_limit = off_strings + size_strings
    nodes, stack = {}, []
    offset = off_struct
    while offset + 4 <= limit:
        token = struct.unpack_from(">I", data, offset)[0]
        offset += 4
        if token == 1:  # FDT_BEGIN_NODE
            end = data.find(b"\0", offset, limit)
            require(end >= 0, "unterminated FDT node name")
            name = data[offset:end].decode("ascii")
            offset = (end + 4) & ~3
            node = (stack[-1].rstrip("/") + "/" + name) if stack else "/"
            require(node not in nodes, f"duplicate FDT node: {node}")
            nodes[node] = {}
            stack.append(node)
        elif token == 2:  # FDT_END_NODE
            require(stack, "unbalanced FDT node")
            stack.pop()
        elif token == 3:  # FDT_PROP
            require(offset + 8 <= limit and stack, "bad FDT property")
            length, nameoff = struct.unpack_from(">2I", data, offset)
            offset += 8
            require(offset + length <= limit and nameoff < size_strings,
                    "FDT property outside block")
            end = data.find(b"\0", off_strings + nameoff, string_limit)
            require(end >= 0, "unterminated FDT property name")
            name = data[off_strings + nameoff:end].decode("ascii")
            require(name not in nodes[stack[-1]], f"duplicate FDT property: {stack[-1]}:{name}")
            nodes[stack[-1]][name] = data[offset:offset + length]
            offset = (offset + length + 3) & ~3
        elif token == 4:  # FDT_NOP
            continue
        elif token == 9:  # FDT_END
            require(not stack, "unclosed FDT node")
            require(offset <= limit, "FDT end outside structure block")
            return {"nodes": nodes, "reservation_map": reservations,
                    "boot_cpuid_phys": boot_cpuid_phys,
                    "last_comp_version": last_comp_version}
        else:
            raise ValueError(f"unexpected FDT token: {token}")
    raise ValueError("missing FDT end")


def check_fdt_contract(before, after):
    """Require the complete declaration delta, including semantic FDT headers."""
    result = check_nodes(before["nodes"], after["nodes"])
    for field in ("reservation_map", "boot_cpuid_phys", "last_comp_version"):
        require(before[field] == after[field], f"FDT {field} changed")
    return {**result, "fdt_reservation_map_unchanged": True,
            "fdt_boot_cpuid_phys_unchanged": True,
            "fdt_last_comp_version_unchanged": True}


def read_snapshot(path, *, baseline=False):
    with Path(path).open("rb") as stream:
        data = stream.read(DTB_LIMIT + 1)
    require(len(data) <= DTB_LIMIT, "DTB exceeds the bounded static input size")
    ident = identity_bytes(data)
    if baseline:
        require(ident == {"bytes": BASE_DTB_BYTES, "sha256": BASE_DTB_SHA256},
                "baseline DTB identity differs from the frozen multi input")
    return read_fdt_snapshot(data), ident


def check_files(baseline, candidate):
    before, base_identity = read_snapshot(baseline, baseline=True)
    after, candidate_identity = read_snapshot(candidate)
    return {**check_fdt_contract(before, after), "baseline_dtb": base_identity,
            "declaration_dtb": candidate_identity}


def build(args):
    # Check before creating anything, and never rebuild the comparison profile.
    before, baseline_identity = read_snapshot(args.baseline_dtb, baseline=True)
    source = args.linux_source.resolve()
    header = source / "include/dt-bindings/iio/qcom,spmi-vadc.h"
    require(identity(header)["sha256"] == ADC5_BINDING_HEADER_SHA256,
            "ADC channel header differs from Linux v6.12.114")
    out = args.output.resolve()
    tools = {"cpp": identity(Path(shutil.which(str(args.cpp)) or args.cpp).resolve()),
             "dtc": identity(args.dtc.resolve())}
    record = {"schema": "tb371fc-adc5-28-declarations-build-v1", "declarations_only": True,
              "build_completed": False, "guest_started": False, "runtime_qualified": False,
              "kernel_init_or_modules_built": False, "old_profiles_rebuilt": False,
              "baseline_dtb": {"path": str(args.baseline_dtb.resolve()), **baseline_identity},
              "static_builder": identity(Path(__file__).resolve()),
              "existing_consumer_helper": identity(HERE / "mm8013_ktz_consumer.py"),
              "tools": tools, "commands": []}
    out.mkdir(parents=True, exist_ok=False)

    def run(name, command):
        command = [str(arg) for arg in command]
        log = out / f"{name}.log"
        started = time.monotonic()
        with log.open("x") as stream:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        record["commands"].append({"name": name, "argv": command, "exit_code": result.returncode,
                                   "elapsed_seconds": round(time.monotonic() - started, 6),
                                   "log": identity(log)})
        require(result.returncode == 0, f"{name} failed; see {log}")

    try:
        overlay = out / "overlay"
        overlay.mkdir()
        originals = sorted((REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"))
        record["copied_dts_sources"] = [identity(path) for path in originals]
        for path in originals:
            shutil.copyfile(path, overlay / path.name)
        consumer.normalize_overlay(overlay)
        run("preprocess-dtb", [args.cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                               "-MD", "-MF", out / "declarations.d",
                               "-I" + str(source / "scripts/dtc/include-prefixes"),
                               "-I" + str(source / "include"),
                               "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
                               overlay / DTS, "-o", out / "declarations.dts.pp"])
        dependencies = (out / "declarations.d").read_text()
        record["preprocessor_dependencies"] = [identity(Path(path))
                                                for path in parse_make_dependencies(dependencies)]
        run("compile-dtb", [args.dtc, "-I", "dts", "-O", "dtb", "-o",
                            out / "declarations.dtb", out / "declarations.dts.pp"])
        after, new_identity = read_snapshot(out / "declarations.dtb")
        record["dt_contract"] = {**check_fdt_contract(before, after), "baseline_dtb": baseline_identity,
                                 "declaration_dtb": new_identity}
        record["declaration_dtb"] = {"path": str(out / "declarations.dtb"), **new_identity}
        record["build_completed"] = True
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        with (out / "build.json").open("x") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
    print(json.dumps({"build_completed": True, "declarations_only": True,
                      "runtime_qualified": False, "output": str(out)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="compile only the new declaration DT")
    build_parser.add_argument("--linux-source", type=Path, required=True)
    build_parser.add_argument("--dtc", type=Path, required=True)
    build_parser.add_argument("--cpp", default="cpp")
    build_parser.add_argument("--baseline-dtb", type=Path, required=True)
    build_parser.add_argument("--output", type=Path, required=True)
    check_parser = commands.add_parser("check", help="compare an already compiled DT to the frozen baseline")
    check_parser.add_argument("--baseline-dtb", type=Path, required=True)
    check_parser.add_argument("--dtb", type=Path, required=True)
    check_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "build":
        build(args)
    else:
        result = check_files(args.baseline_dtb, args.dtb)
        with args.output.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps({"static_contract_passed": True, "runtime_qualified": False,
                          "output": str(args.output)}))


if __name__ == "__main__":
    main()
