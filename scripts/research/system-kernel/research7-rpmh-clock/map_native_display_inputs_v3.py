#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fixed public-input mapping for the fresh C2 media generation.

This file qualifies copies; it neither changes the v1/v2 media recipes nor
admits another kernel container. Historical receipt bytes and their origin
paths remain distinct from the new ordinary payload paths. A payload mapping
does not qualify the host/target dynamic tool closure or a completed media
build. Missing old pins remain blocking inputs.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
B = Path("/build-hwen-ssd-91bf")
ROOT = B / "media-inputs03-1c9330"
SCHEMA = "tb371fc-native-media-input-map-v3"
PROFILE = "source02-kernel02-fixed-public-inputs-v3"
WHITELIST_SHA = "05ba45b3633167f7f02b760587123cb6550a472ab79801effe12cd48b59d0352"
BOOTSTRAP = Path("/work/continue-91bf-linux/early-suppliers-display01")
DT_ORIGIN = Path("/build-hwen-91bf/native-display-hwen-dt-91bf-01")
BASE_ORIGIN = Path("/work/native-pgtable-diagnostic-cf805-01/inputs/gpucc-rpmh-cx-parent-cf805-01/board-model-geni-console-rpmh-cx-v1.dtb")
DT_NAME = "board-model-geni-console-rpmh-cx-hwen-v1.dtb"
BASE_ID = {"bytes": 126965, "sha256": "e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1"}
DT_ID = {"bytes": 127416, "sha256": "80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476"}
BOOTSTRAP_ID = {"bytes": 5007, "sha256": "7e77943cf5593954552b0c694b1e6cb6197634bbe15c11d74aecc96aa8ad0bb5"}
DT_RECEIPT_ID = {"bytes": 7181, "sha256": "0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db"}
DT_RECIPE_SHA = "0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
C2_ID = "72ff4ed1b843c9cfea90d80f0033759a7ead32cb67db2d9c63de4257891e6ed8"
C2_IMAGE = "sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20"
KERNEL_BINDING_SHA = "42cbceaef1279271b61092153e05d877283a3a73897816429d0fa3614ff44987"
VOLUME = Path("/tank/docker/doescontainer/docker/volumes/tb371fc-build-20261123/_data")
OLD_UPPER = Path("/tank/docker/doescontainer/docker/overlay2/af1e8d1b0b43bd828ff8759c878c17f267180be32717537b0249777b15c15390/diff")
OLD_HOT = Path("/tank/hot/tb371fc-build-20261123")
MEDIA_HOST = Path("/tank/hot/tb371fc-media-profile-1c9330")
RECOVERED_BASE = MEDIA_HOST / "dt-restore-attempt03-1c9330/base-recompiled.dtb"
STAT_FIELDS = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_uid", "st_gid",
               "st_size", "st_mtime_ns", "st_ctime_ns")


def require(value, message):
    if not value:
        raise ValueError(message)


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def ordinary(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode), "ordinary file required: " + str(path))
    return {name: getattr(info, name) for name in STAT_FIELDS}


def identity(path):
    before = ordinary(path)
    with path.open("rb") as stream:
        value = {"bytes": before["st_size"], "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
    require(ordinary(path) == before, "input changed while hashing: " + str(path))
    return value


def bounded_probe_identity(path, budget):
    """Read at most the snapshotted size and charge every returned byte."""
    before = ordinary(path)
    require(before["st_size"] <= budget["remaining"], "probe hash budget exhausted")
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    def fd_stat():
        info = os.fstat(fd)
        return {name: getattr(info, name) for name in STAT_FIELDS}
    digest = hashlib.sha256()
    consumed = 0
    try:
        require(fd_stat() == before, "probe input changed before read")
        while consumed < before["st_size"]:
            size = min(128 * 1024, before["st_size"]-consumed, budget["remaining"])
            require(size > 0, "probe hash budget exhausted")
            raw = os.read(fd, size)
            budget["read"] += len(raw)
            budget["remaining"] -= len(raw)
            consumed += len(raw)
            require(raw and consumed <= before["st_size"] and budget["remaining"] >= 0,
                    "probe input ended early or exceeded read limit")
            digest.update(raw)
        require(fd_stat() == before and ordinary(path) == before,
                "probe input changed during bounded read")
    finally:
        os.close(fd)
    return {"bytes": consumed, "sha256": digest.hexdigest()}


def matches(actual, wanted):
    return actual.get("sha256") == wanted["sha256"] and (
        "bytes" not in wanted or actual.get("bytes") == wanted["bytes"])


def pin(path, wanted):
    actual = identity(path)
    require(matches(actual, wanted), "input identity differs: " + str(path))
    return actual


def relative(value):
    p = PurePosixPath(value)
    require(isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_./+@,-]+", value))
            and not p.is_absolute() and str(p) == value and p.parts
            and all(x not in ("", ".", "..") for x in p.parts), "unsafe mapped relative path")
    return value


def manifest():
    path = HERE / "native-display-initramfs-sources.json"
    raw = path.read_bytes()
    require(sha(raw) == WHITELIST_SHA, "reviewed source whitelist required")
    return json.loads(raw)


def payload_plan(source_manifest):
    """All production expectations come from constants or the pinned whitelist."""
    result = {}
    def add(name, origin, target, wanted, mode=0o600):
        relative(target)
        require(name not in result, "duplicate mapping role")
        require(str(origin).startswith("/") and ".." not in Path(origin).parts, "canonical origin required")
        if isinstance(wanted, str):
            wanted = {"sha256": wanted}
        require(re.fullmatch(r"[0-9a-f]{64}", wanted["sha256"]), "exact payload SHA required")
        result[name] = {"origin_path": str(origin), "target": target, "identity": wanted, "mode": mode}

    fedora = Path("/work/fedora-system-integration-v1/rootfs")
    ancestor = Path("/work/fedora-r7-system-oomd-journal-cf805-01")
    add("fedora-receipt", fedora.parent / "fedora-system-integration.json",
        "fedora/fedora-system-integration.json", source_manifest["fedora_source_receipt"])
    for name, mode, kind, original, size, digest in source_manifest["files"]:
        if kind == "fedora":
            relative(original)
            add("fedora:" + original, fedora / original, "fedora/rootfs/" + original,
                {"bytes": size, "sha256": digest}, mode)
    for name, wanted in source_manifest["historical_layout_receipts"].items():
        relative(name)
        add("ancestor:" + name, ancestor / name, "ancestor/" + name, wanted)
    add("ancestor:root", ancestor / "fedora45-research7-rpmh-clock.ext4",
        "ancestor/fedora45-research7-rpmh-clock.ext4",
        {"bytes": 4 * 1024**3, "sha256": "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21"})
    add("bootstrap:receipt", BOOTSTRAP / "build-result.json", "bootstrap/build-result.json", BOOTSTRAP_ID)
    for member, filename in (("init", "early-init"), ("init.tmpfs-wait", "init.tmpfs-wait")):
        rows = [r for r in source_manifest["files"] if r[0] == member]
        require(len(rows) == 1 and rows[0][2:4] == ["bootstrap", filename], "bootstrap whitelist differs")
        row = rows[0]
        add("bootstrap:" + filename, BOOTSTRAP / filename, "bootstrap/" + filename,
            {"bytes": row[4], "sha256": row[5]}, row[1])
    add("bootstrap:source", BOOTSTRAP / "early_init.c", "bootstrap/early_init.c",
        "f46059e485644eeca031d51c55ad278f3983641679af14839b6e48e645ccc01d")
    add("bootstrap:waiter-source", BOOTSTRAP / "wait_and_exec.c", "bootstrap/wait_and_exec.c",
        "c4b6e18e6bd6d8db2ccd59f76701d5a9586d4a61547e8062d5904708888118ab")
    add("policy", Path("/work/selinux-oomd-journal-cf805-20261129/build-001/candidate/etc/selinux/targeted/policy/policy.35"),
        "policy/policy.35", {"bytes": 3835480, "sha256": "250a1e13c712ac62ec60638fd208062cb1164a809a5e12b3cb6f85206b698f75"})
    add("dt:base", BASE_ORIGIN, "runtime-dt/base.dtb", BASE_ID)
    add("dt:runtime", DT_ORIGIN / DT_NAME, "runtime-dt/" + DT_NAME, DT_ID)
    add("dt:receipt", DT_ORIGIN / "dt-result.json", "runtime-dt/dt-result.json", DT_RECEIPT_ID)
    add("tool:proot", Path("/work/fedora-proot-src/src/proot"), "tools/proot",
        {"bytes": 832232, "sha256": "313e45ea76e65687f543c18d873216310969ec204390e2d817bec263d7b3168f"}, 0o755)
    add("tool:qemu-aarch64", Path("/usr/bin/qemu-aarch64"), "tools/qemu-aarch64",
        {"bytes": 16661520, "sha256": "73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943"}, 0o755)
    add("tool:target-ldconfig", fedora / "usr/bin/ldconfig", "fedora/rootfs/usr/bin/ldconfig",
        {"bytes": 951072, "sha256": "db8171dcece4a0ccd94ae76084d9cb2aad008407ed45ccd9c5d48e17622d9b2f"}, 0o755)
    add("tool:libtalloc", Path("/work/fedora-host-tools/unpacked/usr/lib/x86_64-linux-gnu/libtalloc.so.2.4.3"),
        "tools/libs/libtalloc.so.2",
        {"bytes": 51120, "sha256": "c95bf4b804379a751906a41c666bf0aae17dae7c763eeea31fdc5296ad035b75"}, 0o644)
    require(len({row["target"] for row in result.values()}) == len(result), "aliased destination roles")
    return dict(sorted(result.items()))


def plan_document():
    return {"schema": SCHEMA, "profile": PROFILE, "target_root": str(ROOT),
        "container": {"id": C2_ID, "image": C2_IMAGE, "kernel_input_binding_sha256": KERNEL_BINDING_SHA},
        "source_whitelist_sha256": WHITELIST_SHA, "payloads": payload_plan(manifest()),
        "historical_receipts_rewritten": False, "compatibility_symlinks_required": False,
        "kernel_container_mounts_modified": False,
        "copy_target_stat_namespace": "Final target stats must be captured inside the unchanged C2 container.",
        "tool_execution_qualified": False,
        "media_build_ready": False,
        "remaining_execution_gate": "A separately reviewed complete host/target ELF loader closure and fixed mapped media adapter are required."}


def validate_copy_rows(record, expected, root):
    """Pure receipt checks and current bytes; no original namespace rebinding."""
    require(record.get("schema") == SCHEMA and record.get("profile") == PROFILE
            and record.get("complete") is True and record.get("passed") is True,
            "completed explicit mapping receipt required")
    require(record.get("target_root") == str(ROOT), "fixed logical mapping root required")
    for name in ("historical_receipts_rewritten", "compatibility_symlinks_created",
                 "kernel_container_mounts_modified", "private_key_read"):
        require(record.get(name) is False, "unsupported mapping claim: " + name)
    require(record.get("source_whitelist_sha256") == WHITELIST_SHA, "mapping whitelist differs")
    require(record.get("container") == plan_document()["container"], "C2 kernel binding differs")
    rows = record.get("payloads")
    require(isinstance(rows, dict) and set(rows) == set(expected), "exact mapping role set required")
    tracked = {}
    for name, wanted in expected.items():
        row = rows[name]
        path = root / wanted["target"]
        require(row.get("origin_path") == wanted["origin_path"]
                and row.get("target_path") == str(ROOT / wanted["target"]),
                "origin or destination namespace differs: " + name)
        require(row.get("source_kind") in ("ordinary-original", "exact-byte-recovery"),
                "explicit source kind required")
        require(isinstance(row.get("observed_source_path"), str) and
                Path(row["observed_source_path"]).is_absolute(), "actual source locator required")
        before, after = row.get("source_stat_before"), row.get("source_stat_after")
        require(isinstance(before, dict) and set(before) == set(STAT_FIELDS)
                and all(type(v) is int for v in before.values()) and before == after
                and stat.S_ISREG(before["st_mode"]), "stable ordinary copy source required")
        target_stat = row.get("target_stat_after_copy")
        require(isinstance(target_stat, dict) and set(target_stat) == set(STAT_FIELDS)
                and all(type(v) is int for v in target_stat.values())
                and stat.S_ISREG(target_stat["st_mode"]) and target_stat["st_nlink"] == 1
                and (before["st_dev"], before["st_ino"]) !=
                    (target_stat["st_dev"], target_stat["st_ino"]), "independent ordinary copy required")
        actual = row.get("copied_identity")
        require(isinstance(actual, dict) and set(actual) == {"bytes", "sha256"}
                and type(actual["bytes"]) is int and actual["bytes"] >= 0
                and matches(actual, wanted["identity"])
                and before["st_size"] == target_stat["st_size"] == actual["bytes"],
                "copied payload differs from original pin")
        require(path.resolve(strict=True) == path, "mapped path traverses a link")
        current_stat = ordinary(path)
        require(current_stat == target_stat,
                "mapped inode/stat differs from the C2 copy receipt")
        require(current_stat["st_nlink"] == 1 and
                stat.S_IMODE(current_stat["st_mode"]) == wanted["mode"] and
                stat.S_IMODE(target_stat["st_mode"]) == wanted["mode"], "mapped mode or link count differs")
        require(identity(path) == actual, "mapped payload changed after copy")
        tracked[name] = {"path": str(path), "identity": actual, "stat": current_stat}
    return tracked


def qualify_mapped_bootstrap(root):
    """Validate original bootstrap receipt paths against mapped payload bytes."""
    receipt = root / "bootstrap/build-result.json"
    pin(receipt, BOOTSTRAP_ID)
    bootstrap = json.loads(receipt.read_bytes())
    require(bootstrap.get("completed") is True and bootstrap.get("inputs_unchanged") is True
            and bootstrap.get("parent_profile") == "oomd-journal-v1"
            and bootstrap.get("recipe_sha256") == "33503b8474fb580d7c3148d835351ad5ec72e0b1e6cdbd736b988c554c1333c9",
            "historical bootstrap contract differs")
    for field, filename in (("artifact", "early-init"), ("waiter", "init.tmpfs-wait")):
        require(bootstrap[field]["path"] == str(BOOTSTRAP / filename), "historical bootstrap path rewritten")
        pin(root / "bootstrap" / filename, bootstrap[field])
    return {"historical_bootstrap_receipt_bytes_unchanged": True,
            "bootstrap_origin_paths_preserved": True}


def qualify_mapped_runtime_dt(root, repo):
    """Recheck the original DT structural contract at explicit mapped paths."""
    dt_path = root / "runtime-dt/dt-result.json"
    pin(dt_path, DT_RECEIPT_ID)
    dt = json.loads(dt_path.read_bytes())
    require(dt.get("schema") == "tb371fc-native-hwen-dtb-v1"
            and dt.get("complete") is True and dt.get("passed") is True
            and dt.get("inputs_unchanged") is True
            and dt.get("base_dtb") == {"path": str(BASE_ORIGIN), **BASE_ID}
            and dt["dtb"]["path"] == str(DT_ORIGIN / DT_NAME),
            "historical DT namespace rewritten")
    for name in ("guest_executed", "physical_hardware_tested", "kernel_or_media_built",
                 "old_runtime_dtb_modified"):
        require(dt.get(name) is False, "unsupported historical DT claim")
    helper_path = repo / "scripts/research/system-kernel/research7-rpmh-clock/derive_native_hwen_dtb.py"
    pin(helper_path, {"sha256": DT_RECIPE_SHA})
    pin(helper_path.parent / "hwen_recipe_support.py", {"sha256": SUPPORT_SHA})
    require(matches(dt["recipe"], {"sha256": DT_RECIPE_SHA}) and
            matches(dt["support_recipe"], {"sha256": SUPPORT_SHA}), "original DT recipe binding differs")
    spec = importlib.util.spec_from_file_location("mapped_v3_original_dt", helper_path)
    helper = importlib.util.module_from_spec(spec)
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(helper_path.parent))
        spec.loader.exec_module(helper)
        pin(helper_path, {"sha256": DT_RECIPE_SHA})
        pin(helper_path.parent / "hwen_recipe_support.py", {"sha256": SUPPORT_SHA})
    finally:
        sys.path[:] = previous
    reader = helper.load_reader(repo)
    base, runtime = root / "runtime-dt/base.dtb", root / "runtime-dt" / DT_NAME
    pin(base, BASE_ID); pin(runtime, DT_ID)
    contract = helper.compare(reader.read_fdt(base), reader.read_fdt(runtime),
                              helper.layout(base.read_bytes()), helper.layout(runtime.read_bytes()))
    require(contract == dt["contract"], "mapped DT bytes differ from original structural contract")
    require([r.get("name") for r in dt["commands"]] == list(helper.PHASES) and
            all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0 and "error" not in r
                for r in dt["commands"]), "original DT derivation phases incomplete")
    return {"historical_dt_receipt_bytes_unchanged": True,
            "runtime_dt_origin_paths_preserved": True, "runtime_dt_structure_reverified": True,
            "base_dtb": BASE_ID, "runtime_dtb": DT_ID}


def qualify_mapped_receipts(root, repo):
    return {**qualify_mapped_bootstrap(root), **qualify_mapped_runtime_dt(root, repo)}


def qualify(receipt_sha256):
    require(re.fullmatch("[0-9a-f]{64}", receipt_sha256), "explicit mapping receipt SHA required")
    require(ROOT.resolve(strict=True) == ROOT and ROOT.is_dir(), "fixed ordinary mapped root required")
    receipt = ROOT / "mapping-result.json"
    before = ordinary(receipt)
    receipt_id = pin(receipt, {"sha256": receipt_sha256})
    record = json.loads(receipt.read_bytes())
    tracked = validate_copy_rows(record, payload_plan(manifest()), ROOT)
    semantics = qualify_mapped_receipts(ROOT, REPO)
    for row in tracked.values():
        require(ordinary(Path(row["path"])) == row["stat"] and
                identity(Path(row["path"])) == row["identity"], "mapped input changed during qualification")
    require(ordinary(receipt) == before and identity(receipt) == receipt_id, "mapping receipt changed")
    return {"schema": "tb371fc-native-media-input-map-qualification-v3", "profile": PROFILE,
            "passed": True, "mapping_receipt": receipt_id, "payload_count": len(tracked),
            "payloads": tracked, **semantics, "kernel_requalified": False,
            "tool_execution_qualified": False, "media_build_ready": False}


def candidates(name, row, c2_root=None):
    origin = Path(row["origin_path"])
    paths = []
    if origin.is_relative_to("/work"):
        tail = origin.relative_to("/work")
        paths.extend([VOLUME / tail, OLD_HOT / tail, OLD_UPPER / "work" / tail])
    elif origin.is_relative_to(DT_ORIGIN):
        paths.append(OLD_UPPER / origin.relative_to("/"))
    elif name == "tool:qemu-aarch64" and c2_root is not None:
        paths.append(c2_root / "usr/bin/qemu-aarch64")
    if name == "dt:base":
        paths.append(RECOVERED_BASE)
    if name == "dt:runtime":
        paths.extend([MEDIA_HOST / "dt-restore-attempt03-1c9330/hwen-recompiled.dtb",
                      MEDIA_HOST / "dt-restore-inputs-1c9330" / DT_NAME])
    if name == "dt:receipt":
        paths.append(MEDIA_HOST / "dt-restore-inputs-1c9330/dt-result.json")
    if name == "bootstrap:receipt":
        paths.append(REPO / "docs/research/2026-11-30/evidence/native-display-media-91bf/early-suppliers-build-result.json")
    return paths


def probe_host(c2_pid=None, hash_budget=8 * 1024**2):
    """Read only exact public candidates. Budget exhaustion is never a match."""
    require(type(hash_budget) is int and 0 <= hash_budget <= 128 * 1024**2, "bounded read budget required")
    c2_root = None
    if c2_pid is not None:
        require(type(c2_pid) is int and c2_pid > 1, "positive host PID required")
        proc = Path("/proc") / str(c2_pid)
        require(C2_ID in (proc / "cgroup").read_text(), "PID does not belong to qualified C2")
        c2_root = proc / "root"
    rows = {}
    budget = {"remaining": hash_budget, "read": 0}
    expected = payload_plan(manifest())
    for name, wanted in expected.items():
        seen = []
        for path in candidates(name, wanted, c2_root):
            row = {"path": str(path)}
            try:
                st = ordinary(path)
                row["stat"] = st
                if "bytes" in wanted["identity"] and st["st_size"] != wanted["identity"]["bytes"]:
                    row["status"] = "size-mismatch"
                elif st["st_size"] <= min(4 * 1024**2, budget["remaining"]):
                    actual = bounded_probe_identity(path, budget)
                    row.update(identity=actual, status="exact-match" if matches(actual, wanted["identity"]) else "hash-mismatch")
                else:
                    row["status"] = "present-identity-unread"
            except FileNotFoundError:
                row["status"] = "unavailable"
            except (OSError, ValueError) as error:
                row.update(status="not-qualified", error=repr(error))
            seen.append(row)
        rows[name] = {**wanted, "candidates": seen,
                      "verified_available": any(r["status"] == "exact-match" for r in seen)}
    missing = [name for name, row in rows.items()
               if not any(x["status"] in ("exact-match", "present-identity-unread") for x in row["candidates"])]
    return {"schema": "tb371fc-native-media-source-availability-v3", "profile": PROFILE,
            "observed_utc": utc(), "read_only": True, "hash_budget_bytes": hash_budget,
            "hashed_bytes": budget["read"], "complete_inventory": True,
            "all_payloads_verified": all(x["verified_available"] for x in rows.values()),
            "missing_roles": missing, "payloads": rows,
            "kernel_container_mounts_modified": False, "historical_pins_changed": False,
            "tool_execution_qualified": False, "media_build_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("plan")
    check = sub.add_parser("qualify")
    check.add_argument("--receipt-sha256", required=True)
    probe = sub.add_parser("probe-host")
    probe.add_argument("--c2-host-pid", type=int)
    probe.add_argument("--hash-budget", type=int, default=8 * 1024**2)
    args = parser.parse_args()
    if args.action == "plan":
        value = plan_document()
    elif args.action == "qualify":
        value = qualify(args.receipt_sha256)
    else:
        value = probe_host(args.c2_host_pid, args.hash_budget)
    print(json.dumps(value, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
