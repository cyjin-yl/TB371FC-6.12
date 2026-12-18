#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile/check only the opt-in ADC5 declaration DT, never a guest or init.

The fixed 17-channel multi-consumer DT is an immutable comparison input.  This
entry point does not add a runtime profile or relax mm8013_ktz_consumer.py.
"""
import argparse
import hashlib
import json
import os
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


def parse_make_dependencies(raw_text):
    """Parse a single CPP -MD/-MF Make dependency rule without shell or Unicode whitespace splitting."""
    text = raw_text.replace("\\\n", " ").rstrip("\r\n")
    target_escapes = " \t#:\\"

    def find_rule_colon(value):
        index = 0
        while index < len(value):
            if value[index] == "\\" and index + 1 < len(value) and value[index + 1] in target_escapes:
                index += 2
                continue
            if value[index] == ":":
                return index
            index += 1
        return None

    colon = find_rule_colon(text)
    require(colon is not None and "\n" not in text, "missing or multi-rule CPP dependency target")

    body = text[colon + 1:]
    words, current = [], []
    index = 0
    while index < len(body):
        char = body[index]
        if char in (" ", "\t"):
            if current:
                words.append("".join(current))
                current = []
            index += 1
        elif char == "$":
            require(body[index:index + 2] == "$$", "unexpected unescaped $ in CPP dependency rule")
            current.append("$")
            index += 2
        elif char == "\\":
            end = index
            while end < len(body) and body[end] == "\\":
                end += 1
            count = end - index
            following = body[end:end + 1]
            if following in (" ", "\t"):
                current.append("\\" * (count // 2))
                if count % 2 == 1:
                    current.append(following)
                    end += 1
            elif following == "#":
                current.append("\\" * (count - 1) + "#")
                end += 1
            else:
                require(following != "", "trailing escape in CPP dependencies")
                current.append("\\" * count)
            index = end
        else:
            require(char != "#", "unquoted comment in CPP dependency rule")
            current.append(char)
            index += 1
    if current:
        words.append("".join(current))
    require(words, "empty CPP dependency list")
    return words


cpp_dependencies = parse_make_dependencies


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

    blocks = ((off_struct, off_struct + size_struct), (off_strings, off_strings + size_strings))
    reservations = []
    offset = off_reservations
    while True:
        require(offset + 16 <= total, "unterminated FDT reservation map")
        require(all(offset + 16 <= start or offset >= end for start, end in blocks),
                "FDT reservation map overlaps structure or string block")
        address, size = struct.unpack_from(">2Q", data, offset)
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
            if not stack:
                require(name == "", "FDT root node name must be empty")
                node = "/"
            else:
                require(name != "", "FDT child node name must be non-empty")
                node = stack[-1].rstrip("/") + "/" + name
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
            require(offset == limit, "trailing bytes after FDT_END in structure block")
            return {"nodes": nodes, "reservation_map": reservations,
                    "version": version,
                    "boot_cpuid_phys": boot_cpuid_phys,
                    "last_comp_version": last_comp_version}
        else:
            raise ValueError(f"unexpected FDT token: {token}")
    raise ValueError("missing FDT end")


def check_fdt_contract(before, after):
    """Require the complete declaration delta, including semantic FDT headers."""
    result = check_nodes(before["nodes"], after["nodes"])
    for field in ("version", "reservation_map", "boot_cpuid_phys", "last_comp_version"):
        require(before[field] == after[field], f"FDT {field} changed")
    return {**result, "fdt_version_unchanged": True,
            "fdt_reservation_map_unchanged": True,
            "fdt_boot_cpuid_phys_unchanged": True,
            "fdt_last_comp_version_unchanged": True}


def read_snapshot(path, *, baseline=False, rebuilt_baseline=False):
    with Path(path).open("rb") as stream:
        data = stream.read(DTB_LIMIT + 1)
    require(len(data) <= DTB_LIMIT, "DTB exceeds the bounded static input size")
    ident = identity_bytes(data)
    if baseline and not rebuilt_baseline:
        require(ident == {"bytes": BASE_DTB_BYTES, "sha256": BASE_DTB_SHA256},
                "baseline DTB identity differs from the frozen multi input")
    snapshot = read_fdt_snapshot(data)
    if baseline and rebuilt_baseline:
        for sid, channels in OLD_CHANNELS.items():
            parent = adc_path(sid)
            require(parent in snapshot["nodes"], f"rebuilt baseline missing {parent}")
            present = {name for name in snapshot["nodes"] if name.startswith(parent + "/channel@")}
            expected = {f"{parent}/channel@{ch:x}" for ch in channels}
            require(present == expected, f"rebuilt baseline SID {sid} channels differ from multi baseline")
    return snapshot, ident


def check_files(baseline, candidate, *, rebuilt_baseline=False):
    before, base_identity = read_snapshot(baseline, baseline=True, rebuilt_baseline=rebuilt_baseline)
    after, candidate_identity = read_snapshot(candidate)
    return {**check_fdt_contract(before, after), "baseline_dtb": base_identity,
            "baseline_frozen_identity_enforced": not rebuilt_baseline,
            "declaration_dtb": candidate_identity}


def resolve_tool_executable(spec):
    """Resolve the exact tool path used for both identity recording and subprocess execution."""
    raw = str(spec)
    if os.sep in raw or (os.altsep and os.altsep in raw):
        candidate = Path(raw).resolve()
        if not candidate.exists():
            raise FileNotFoundError(f"tool path does not exist: {raw}")
        if candidate.is_dir():
            raise IsADirectoryError(f"tool path is a directory: {raw}")
        return candidate
    path_env = os.environ.get("PATH", "")
    found = shutil.which(raw, path=path_env)
    if found is None:
        raise FileNotFoundError(f"executable not found in PATH: {raw}")
    return Path(found).resolve()


def write_receipt_atomic(target, record):
    payload = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
    tmp = target.parent / f".{target.name}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        written = 0
        while written < len(payload):
            n = os.write(fd, payload[written:])
            if n <= 0:
                raise OSError("short write while persisting build receipt")
            written += n
        os.fsync(fd)
    except Exception:
        try:
            os.close(fd)
        finally:
            try:
                os.replace(tmp, tmp)  # no-op check
                tmp.unlink()
            except OSError:
                pass
        raise
    os.close(fd)
    os.replace(tmp, target)


def build(args):
    # Check before creating anything, and never rebuild the comparison profile.
    rebuilt_baseline = bool(getattr(args, "rebuilt_baseline", False))
    before, baseline_identity = read_snapshot(
        args.baseline_dtb, baseline=True, rebuilt_baseline=rebuilt_baseline)
    source = args.linux_source.resolve()
    header = source / "include/dt-bindings/iio/qcom,spmi-vadc.h"
    require(identity(header)["sha256"] == ADC5_BINDING_HEADER_SHA256,
            "ADC channel header differs from Linux v6.12.114")
    out = args.output.resolve()
    cpp_path = resolve_tool_executable(args.cpp)
    dtc_path = resolve_tool_executable(args.dtc)
    tools = {"cpp": identity(cpp_path), "dtc": identity(dtc_path)}
    record = {"schema": "tb371fc-adc5-28-declarations-build-v1", "declarations_only": True,
              "build_completed": False, "guest_started": False, "runtime_qualified": False,
              "kernel_init_or_modules_built": False, "old_profiles_rebuilt": False,
              "baseline_dtb": {"path": str(args.baseline_dtb.resolve()), **baseline_identity},
              "baseline_frozen_identity_enforced": not rebuilt_baseline,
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

    primary_exc = None
    try:
        overlay = out / "overlay"
        overlay.mkdir()
        originals = sorted((REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"))
        record["copied_dts_sources"] = [identity(path) for path in originals]
        for path in originals:
            shutil.copyfile(path, overlay / path.name)
        consumer.normalize_overlay(overlay)
        run("preprocess-dtb", [cpp_path, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                               "-MD", "-MF", out / "declarations.d", "-MT", "tb371fc-adc5-declarations",
                               "-I" + str(source / "scripts/dtc/include-prefixes"),
                               "-I" + str(source / "include"),
                               "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
                               overlay / DTS, "-o", out / "declarations.dts.pp"])
        dependencies = (out / "declarations.d").read_text()
        record["preprocessor_dependencies"] = [identity(Path(path))
                                                for path in parse_make_dependencies(dependencies)]
        run("compile-dtb", [dtc_path, "-I", "dts", "-O", "dtb", "-o",
                            out / "declarations.dtb", out / "declarations.dts.pp"])
        after, new_identity = read_snapshot(out / "declarations.dtb")
        record["dt_contract"] = {**check_fdt_contract(before, after), "baseline_dtb": baseline_identity,
                                 "baseline_frozen_identity_enforced": not rebuilt_baseline,
                                 "declaration_dtb": new_identity}
        record["declaration_dtb"] = {"path": str(out / "declarations.dtb"), **new_identity}
        record["build_completed"] = True
    except Exception as exc:
        primary_exc = exc
        record["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        try:
            write_receipt_atomic(out / "build.json", record)
        except OSError:
            if primary_exc is None:
                raise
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
    build_parser.add_argument("--rebuilt-baseline", action="store_true",
                              help="validate freshly compiled baseline DTB semantics instead of frozen binary SHA256")
    build_parser.add_argument("--output", type=Path, required=True)
    check_parser = commands.add_parser("check", help="compare a candidate declaration DTB with the multi baseline")
    check_parser.add_argument("--baseline-dtb", type=Path, required=True)
    check_parser.add_argument("--rebuilt-baseline", action="store_true",
                              help="validate freshly compiled baseline DTB semantics instead of frozen binary SHA256")
    check_parser.add_argument("--dtb", type=Path, required=True)
    check_parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args)
        return
    result = check_files(args.baseline_dtb, args.dtb, rebuilt_baseline=args.rebuilt_baseline)
    encoded = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded)
    print(encoded, end="")


if __name__ == "__main__":
    main()
