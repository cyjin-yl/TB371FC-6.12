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
DEPENDENCY_TARGET = "tb371fc-adc5-declarations"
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


class _ImmutableDtb:
    """Reuse the existing FDT reader against the same bytes used for its hash."""
    def __init__(self, data):
        self.data = data

    def read_bytes(self):
        return self.data


def fdt_metadata(data):
    """Retain semantic header fields and the bounded memory reservation map."""
    require(len(data) >= 40, "short FDT header")
    magic, total, structure, strings, reserve, version, compatible, boot_cpu, slen, size = \
        struct.unpack_from(">10I", data)
    require(magic == 0xD00DFEED and version >= 17 and 40 <= total <= len(data),
            "unexpected FDT header")
    blocks = ((structure, structure + size), (strings, strings + slen))
    require(all(40 <= start <= end <= total for start, end in blocks)
            and reserve >= 40 and reserve % 8 == 0, "invalid FDT block bounds")
    reservations = []
    while reserve + 16 <= total:
        require(all(reserve + 16 <= start or reserve >= end for start, end in blocks),
                "FDT reservation map overlaps a data block")
        address, length = struct.unpack_from(">2Q", data, reserve)
        reserve += 16
        if address == length == 0:
            return {"version": version, "last_comp_version": compatible,
                    "boot_cpuid_phys": boot_cpu, "memory_reservations": reservations}
        reservations.append({"address": address, "size": length})
    raise ValueError("unterminated FDT reservation map")


def read_snapshot(path, *, baseline=False):
    with Path(path).open("rb") as stream:
        data = stream.read(DTB_LIMIT + 1)
    require(len(data) <= DTB_LIMIT, "DTB exceeds the bounded static input size")
    ident = identity_bytes(data)
    if baseline:
        require(ident == {"bytes": BASE_DTB_BYTES, "sha256": BASE_DTB_SHA256},
                "baseline DTB identity differs from the frozen multi input")
    metadata = fdt_metadata(data)
    nodes, _ = consumer.read_dtb(_ImmutableDtb(data))
    return nodes, ident, metadata


def check_files(baseline, candidate):
    before, base_identity, base_metadata = read_snapshot(baseline, baseline=True)
    after, candidate_identity, candidate_metadata = read_snapshot(candidate)
    require(candidate_metadata == base_metadata, "FDT semantic header or reservations changed")
    return {**check_nodes(before, after), "baseline_dtb": base_identity,
            "declaration_dtb": candidate_identity, "fdt_metadata": candidate_metadata,
            "semantic_header_and_reservations_unchanged": True}


def cpp_dependencies(text):
    """Decode the single fixed-target Make rule emitted by CPP, without a shell."""
    rule = text.replace("\\\n", " ").removesuffix("\n")
    prefix = DEPENDENCY_TARGET + ":"
    require(rule.startswith(prefix) and "\n" not in rule,
            "expected one CPP dependency rule with the fixed target")
    body, paths, word, index = rule[len(prefix):], [], [], 0
    while index < len(body):
        char = body[index]
        if char in (" ", "\t"):
            if word:
                paths.append("".join(word))
                word = []
            index += 1
        elif char == "$":
            require(body[index:index + 2] == "$$", "unexpected CPP Make variable syntax")
            word.append("$")
            index += 2
        elif char == "\\":
            end = index
            while end < len(body) and body[end] == "\\":
                end += 1
            count = end - index
            following = body[end:end + 1]
            if following in (" ", "\t"):
                word.append("\\" * (count // 2))
                if count % 2:
                    word.append(following)
                    end += 1
            elif following == "#":
                # GCC quotes '#' with one backslash, retaining earlier ones.
                word.append("\\" * (count - 1) + "#")
                end += 1
            else:
                word.append("\\" * count)
            index = end
        else:
            require(char != "#", "unquoted comment in CPP dependency rule")
            word.append(char)
            index += 1
    if word:
        paths.append("".join(word))
    require(paths, "CPP dependency rule has no inputs")
    return paths


def build(args):
    # Check before creating anything, and never rebuild the comparison profile.
    before, baseline_identity, baseline_metadata = read_snapshot(args.baseline_dtb, baseline=True)
    source = args.linux_source.resolve()
    header = source / "include/dt-bindings/iio/qcom,spmi-vadc.h"
    require(identity(header)["sha256"] == ADC5_BINDING_HEADER_SHA256,
            "ADC channel header differs from Linux v6.12.114")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    record = {"schema": "tb371fc-adc5-28-declarations-build-v1", "declarations_only": True,
              "build_completed": False, "guest_started": False, "runtime_qualified": False,
              "kernel_init_or_modules_built": False, "old_profiles_rebuilt": False,
              "baseline_dtb": {"path": str(args.baseline_dtb.resolve()), **baseline_identity},
              "tools": {}, "commands": []}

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
        record["static_builder"] = identity(Path(__file__).resolve())
        record["existing_consumer_helper"] = identity(HERE / "mm8013_ktz_consumer.py")
        cpp = Path(shutil.which(str(args.cpp)) or args.cpp).resolve()
        dtc = args.dtc.resolve()
        record["tools"]["cpp"] = identity(cpp)
        record["tools"]["dtc"] = identity(dtc)
        overlay = out / "overlay"
        overlay.mkdir()
        originals = sorted((REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"))
        record["copied_dts_sources"] = [identity(path) for path in originals]
        for path in originals:
            shutil.copyfile(path, overlay / path.name)
        consumer.normalize_overlay(overlay)
        run("preprocess-dtb", [cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                               "-MD", "-MF", out / "declarations.d", "-MT", DEPENDENCY_TARGET,
                               "-I" + str(source / "scripts/dtc/include-prefixes"),
                               "-I" + str(source / "include"),
                               "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
                               overlay / DTS, "-o", out / "declarations.dts.pp"])
        dependencies = cpp_dependencies((out / "declarations.d").read_text())
        record["preprocessor_dependencies"] = [identity(Path(path))
                                                for path in dependencies]
        run("compile-dtb", [dtc, "-I", "dts", "-O", "dtb", "-o",
                            out / "declarations.dtb", out / "declarations.dts.pp"])
        after, new_identity, new_metadata = read_snapshot(out / "declarations.dtb")
        require(new_metadata == baseline_metadata, "FDT semantic header or reservations changed")
        record["dt_contract"] = {**check_nodes(before, after), "baseline_dtb": baseline_identity,
                                 "declaration_dtb": new_identity, "fdt_metadata": new_metadata,
                                 "semantic_header_and_reservations_unchanged": True}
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
