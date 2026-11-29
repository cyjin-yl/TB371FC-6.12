#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Make a diagnostic initrd with a matched supplier /init and tmpfs waiter.

Every other newc record, payload, mode and link is preserved. This does not
modify the source root/image or confer its generic/native qualification on the
new image. The matching constructor must separately qualify a production root.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import struct
import sys
import zlib

from build_early_suppliers import (PARENT_ELF_SHA, PARENT_PROFILES, SUPPLIERS, STAGE0_SHA,
                                   WAITER_ELF_SHA, WAITER_SOURCE, WAITER_SOURCE_SHA,
                                   derive_waiter, require, sha)

LEGACY_PATH = "scripts/research/rootfs/verify_initramfs.py"
LEGACY_SHA = "263866a1943cd43116e69cb0a8b1081d6ccd1cc93ef98866a4b3eacc00bac58a"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
PREFIX = "usr/lib/modules/" + RELEASE + "/"


def load_legacy(repo):
    path = repo / LEGACY_PATH
    require(path.is_file() and not path.is_symlink() and sha(path.read_bytes()) == LEGACY_SHA,
            "pinned newc parser required")
    spec = importlib.util.spec_from_file_location("early_supplier_newc", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_image(legacy, raw):
    require(len(raw) <= legacy.MAX_ARCHIVE and raw[512:514] == b"\x1f\x8b",
            "bounded early-newc plus gzip-newc image required")
    early = legacy.Newc(raw[:512], "early")
    require(early.records == len(early.entries) and set(early.entries) <= {"."}
            and all(item["kind"] == "directory" and item["size"] == 0
                    for item in early.entries.values()),
            "early archive may contain only its empty root directory")
    decoder = zlib.decompressobj(31)
    expanded = decoder.decompress(raw[512:], legacy.MAX_EXPANDED + 1)
    require(len(expanded) <= legacy.MAX_EXPANDED and decoder.eof
            and not decoder.unconsumed_tail and not decoder.unused_data,
            "bounded complete single gzip member required")
    crc, size = struct.unpack("<II", raw[-8:])
    require(size == len(expanded) and crc == zlib.crc32(expanded), "gzip integrity differs")
    return legacy.Newc(expanded, "main")


def supplier_inventory(archive):
    modules = {name[len(PREFIX):]: item for name, item in archive.entries.items()
               if name.startswith(PREFIX) and name.endswith(".ko") and item["kind"] == "regular"}
    require(modules, "signed loadable module inventory absent")
    builtin = bytes(archive.payload(archive.regular(PREFIX + "modules.builtin"))).decode().splitlines()
    dependencies = bytes(archive.payload(archive.regular(PREFIX + "modules.dep"))).decode().splitlines()
    graph = {}
    for line in dependencies:
        name, sep, deps = line.partition(":")
        require(sep and name not in graph and name in modules, "invalid included modules.dep")
        graph[name] = deps.split()
        require(len(graph[name]) == len(set(graph[name])) and set(graph[name]) <= modules.keys(),
                "missing or duplicate included dependency")
    require(graph.keys() == modules.keys(), "modules.dep does not cover included inventory")
    def module_name(path):
        return Path(path).stem.replace("-", "_")
    result = []
    for requested in SUPPLIERS:
        found = [name for name in modules if module_name(name) == requested]
        built = [name for name in builtin if module_name(name) == requested]
        require(len(found) + len(built) == 1, "supplier must resolve uniquely as loadable or builtin: " + requested)
        if built:
            result.append({"name": requested, "kind": "builtin", "path": built[0]})
            continue
        pending, closure = [found[0]], set()
        while pending:
            name = pending.pop()
            if name in closure:
                continue
            closure.add(name)
            pending.extend(graph[name])
        result.append({"name": requested, "kind": "signed-loadable", "path": found[0],
                       "dependency_closure": [{"path": name, "bytes": modules[name]["size"],
                                               "sha256": modules[name]["sha256"]} for name in sorted(closure)]})
    return {"included_module_count": len(modules), "suppliers": result,
            "modules_dep_sha256": archive.regular(PREFIX + "modules.dep")["sha256"],
            "modules_builtin_sha256": archive.regular(PREFIX + "modules.builtin")["sha256"]}


def replace_init(legacy, archive, replacement, expected_sha=None):
    expected_sha = PARENT_ELF_SHA if expected_sha is None else expected_sha
    return replace_member(legacy, archive, replacement, "init", expected_sha, 72528)


def replace_member(legacy, archive, replacement, member, expected_sha, expected_size):
    original = archive.regular(member)
    require(original["path"] == member and original["nlink"] == 1
            and original["stored_size"] == original["size"] and stat.S_IMODE(original["mode"]) == 0o755
            and original["sha256"] == expected_sha and original["size"] == expected_size,
            "only the fixed ordinary portable init or waiter may be replaced")
    data = archive.data
    offset = 0
    while offset < archive.trailer_offset:
        header = data[offset:offset + 110]
        size = int(header[54:62], 16)
        namesize = int(header[94:102], 16)
        name_end = offset + 110 + namesize
        payload_start = (name_end + 3) & ~3
        end = (payload_start + size + 3) & ~3
        name = legacy.safe_name(data[offset + 110:name_end - 1].decode())
        if name == member:
            require(payload_start == original["payload_offset"] and size == original["stored_size"],
                    "init archive record mismatch")
            changed = bytearray(data[offset:payload_start])
            changed[54:62] = f"{len(replacement):08x}".encode()
            changed.extend(replacement)
            changed.extend(b"\0" * ((-len(changed)) % 4))
            trailer_end = (archive.trailer_offset + 110 + 11 + 3) & ~3
            out = data[:offset] + changed + data[end:trailer_end]
            out += b"\0" * ((-len(out)) % 512)
            candidate = legacy.Newc(bytes(out), "derived")
            require(candidate.entries.keys() == archive.entries.keys(), "archive entry inventory changed")
            fields = ("path", "kind", "mode", "uid", "gid", "nlink", "inode_key", "stored_size",
                      "size", "sha256", "payload_source", "target")
            for path, entry in archive.entries.items():
                expected = {key: entry.get(key) for key in fields}
                if path == member:
                    expected.update(size=len(replacement), stored_size=len(replacement), sha256=sha(replacement))
                require({key: candidate.entries[path].get(key) for key in fields} == expected,
                        "unrelated initrd member changed: " + path)
            return bytes(out)
        offset = end
    raise ValueError("fixed init/waiter record missing")


def derive(args):
    legacy = load_legacy(args.repo)
    raw = legacy.read_regular(args.initrd, legacy.MAX_ARCHIVE)
    require(sha(raw) == args.initrd_sha256, "source initrd pin differs")
    report_raw = legacy.read_regular(args.bootstrap_build_result, 1024 * 1024)
    require(sha(report_raw) == args.bootstrap_build_result_sha256, "bootstrap build receipt pin differs")
    build = json.loads(report_raw)
    here = Path(__file__).resolve().parent
    require(build.get("parent_profile") in PARENT_PROFILES, "fixed parent policy/bootstrap profile required")
    selected = PARENT_PROFILES[build["parent_profile"]]
    if build["parent_profile"] == "native-development-v1":
        require(sha(raw) == selected["initrd_sha256"]
                and build.get("native_media_binding", {}).get("initrd", {}).get("sha256") == sha(raw)
                and build["native_media_binding"].get("kernel", {}).get("sha256") == selected["kernel_sha256"]
                and build["native_media_binding"].get("portable_parent_receipt_claimed") is False,
                "fixed native-development media binding required")
    require(build.get("schema") == "tb371fc-early-suppliers-build-v1" and build.get("completed") is True
            and build.get("inputs_unchanged") is True
            and build.get("parent_source_sha256") == selected["source_sha256"]
            and build.get("parent_recipe_sha256") == selected["recipe_sha256"]
            and build.get("parent_elf_sha256") == selected["elf_sha256"]
            and build.get("candidate_policy", {}).get("sha256") == selected["policy_sha256"]
            and build["candidate_policy"].get("size") == selected["policy_bytes"]
            and build.get("recipe_sha256") == sha((here / "build_early_suppliers.py").read_bytes())
            and build.get("fragment", {}).get("sha256") == sha((here / "early_suppliers.inc").read_bytes()),
            "matching completed supplier bootstrap required")
    artifact = args.bootstrap_build_result.parent / "early-init"
    require(build["artifact"]["path"] == str(artifact), "bootstrap path differs")
    replacement = legacy.read_regular(artifact, 1024 * 1024)
    require({"bytes": len(replacement), "sha256": sha(replacement)} ==
            {key: build["artifact"][key] for key in ("bytes", "sha256")}, "bootstrap bytes differ")
    source = legacy.read_regular(args.bootstrap_build_result.parent / "early_init.c", 256 * 1024)
    require(sha(source) == build["derived_source_sha256"], "bootstrap source differs")
    waiter = args.bootstrap_build_result.parent / "init.tmpfs-wait"
    require(build.get("waiter", {}).get("path") == str(waiter), "matching waiter path differs")
    waiter_raw = legacy.read_regular(waiter, 1024 * 1024)
    waiter_source = legacy.read_regular(args.bootstrap_build_result.parent / "wait_and_exec.c", 128 * 1024)
    require(build["waiter"]["target_init"] == {"bytes": len(replacement), "sha256": sha(replacement)}
            and build["waiter"]["original_source_sha256"] == WAITER_SOURCE_SHA
            and build["waiter"]["original_elf_sha256"] == WAITER_ELF_SHA
            and build["waiter"]["source_sha256"] == sha(waiter_source)
            and waiter_source == derive_waiter(legacy.read_regular(args.repo / WAITER_SOURCE, 128 * 1024),
                                               len(replacement))
            and build["waiter"]["bytes"] == len(waiter_raw) and build["waiter"]["sha256"] == sha(waiter_raw),
            "matching waiter source/artifact/target binding differs")
    archive = parse_image(legacy, raw)
    require(archive.regular("init.tmpfs")["sha256"] == STAGE0_SHA, "fixed tmpfs entry wrapper differs")
    policy = archive.regular("etc/selinux/targeted/policy/policy.35")
    require(policy["sha256"] == selected["policy_sha256"] and policy["size"] == selected["policy_bytes"],
            "initrd policy differs from selected parent/bootstrap")
    kmod = legacy.arm64_elf(archive, "usr/bin/kmod", require_executable=True)
    inventory = supplier_inventory(archive)
    expanded = replace_init(legacy, archive, replacement, selected["elf_sha256"])
    expanded = replace_member(legacy, legacy.Newc(expanded, "new-init"), waiter_raw,
                              "init.tmpfs-wait", WAITER_ELF_SHA, 71872)
    candidate = raw[:512] + gzip.compress(expanded, compresslevel=9, mtime=0)
    after = parse_image(legacy, candidate)
    require(supplier_inventory(after) == inventory, "supplier inventory changed")
    require(legacy.arm64_elf(after, "init", require_executable=True)["elf_machine"] == 183,
            "replacement architecture differs")
    require(legacy.arm64_elf(after, "init.tmpfs-wait", require_executable=True)["elf_machine"] == 183,
            "waiter architecture differs")
    require(not args.out.exists() and not args.out.is_symlink() and args.out.is_absolute(),
            "fresh absolute output directory required")
    args.out.mkdir(mode=0o700)
    target = args.out / "initramfs-early-suppliers.img"
    with target.open("xb") as stream:
        stream.write(candidate)
    require(legacy.read_regular(args.initrd, legacy.MAX_ARCHIVE) == raw, "source initrd changed")
    require(legacy.read_regular(artifact, 1024 * 1024) == replacement, "bootstrap changed")
    require(legacy.read_regular(waiter, 1024 * 1024) == waiter_raw, "waiter changed")
    result = {"schema": "tb371fc-early-suppliers-initrd-v1", "completed": True,
              "scope": "diagnostic initrd only; generic/native acceptance must be executed separately",
              "source_initrd": {"path": str(args.initrd), "bytes": len(raw), "sha256": sha(raw)},
              "candidate": {"path": str(target), "bytes": len(candidate), "sha256": sha(candidate)},
              "bootstrap_build_result": {"bytes": len(report_raw), "sha256": sha(report_raw)},
              "bootstrap": build["artifact"], "waiter": build["waiter"],
              "changed_members": ["init", "init.tmpfs-wait"],
              "parent_profile": build["parent_profile"], "parent_init_sha256": selected["elf_sha256"],
              "policy_unchanged": {"bytes": policy["size"], "sha256": policy["sha256"]},
              "all_other_records_and_payloads_unchanged": True, "original_inputs_unchanged": True,
              "module_inventory": inventory, "kmod": kmod,
              "guest_executed": False, "generic_vm_pass_inherited": False,
              "native_userspace_verified": False, "physical_hardware_tested": False}
    if "native_media_binding" in build:
        result["native_media_binding"] = build["native_media_binding"]
    with (args.out / "receipt.json").open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--initrd", type=Path, required=True)
    parser.add_argument("--initrd-sha256", required=True)
    parser.add_argument("--bootstrap-build-result", type=Path, required=True)
    parser.add_argument("--bootstrap-build-result-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    try:
        result = derive(parser.parse_args())
    except (ValueError, OSError, zlib.error) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, sort_keys=True), flush=True)
