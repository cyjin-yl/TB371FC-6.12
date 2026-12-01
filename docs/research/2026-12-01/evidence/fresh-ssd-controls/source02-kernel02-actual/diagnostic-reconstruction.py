#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reconstruct the pinned TB371FC source in an independent, retained generation.

This source-only diagnostic does not manufacture a v1 source-outer receipt and
is not automatically admitted by the fixed-path kernel builder.
"""
from __future__ import annotations
import ast
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import signal
import stat
import sys
import tarfile
import time

B = Path("/build-hwen-ssd-91bf")
CONTROL = B / "control"
WORK = B / "seed-repair-1c9330"
BASELINE = WORK / "baseline-linux"
CANDIDATE = WORK / "hwen-linux"
ARCHIVE = B / "public-download01/linux-6.12.114.tar.xz"
PUBLIC = CONTROL / "public-source-inputs"
BASELINE_ID = {"bytes": 17407164, "sha256": "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"}
SOURCE_ID = {"bytes": 17407395, "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
ARCHIVE_ID = {"bytes": 148721296, "sha256": "7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3"}
PINS = {
    CONTROL / "source_contract.py": {"bytes": 25888, "sha256": "9d5c3b03cbe5fc9f548b23d683a16c8b2c7d80abe9eaf5673963b61ee8b0523e"},
    CONTROL / "source_profile.py": {"bytes": 3265, "sha256": "72d6e7e590af0604e0ec122173272e1e72c3eb2f46c9ccf5b071fdc5494482f2"},
    CONTROL / "hwen_recipe_support.py": {"bytes": 9459, "sha256": "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"},
    CONTROL / "build_rpmh_candidate.py": {"bytes": 33925, "sha256": "de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"},
    B / "public-download01/result.json": {"bytes": 1998, "sha256": "62db21806e1410e63718c95f2fc182177afed1f06b8fa974b34dc0ffd905ed1c"},
    B / "source-reconstruction01/result.json": {"bytes": 75149, "sha256": "1574a1c8d2a90d51f7546dc5c1b5bd44d10265f2b13eeb1da8599b0191e03d17"},
}
MAX_SECONDS = 1800
DEADLINE = time.monotonic() + MAX_SECONDS
SPACE_FLOOR = 12 * 1024**3
SYMLINK = "tools/testing/selftests/powerpc/primitives/asm/asm-compat.h"
EXPECTED_LINK = "../../../../../../arch/powerpc/include/asm/asm-compat.h"
ENV = {"PATH": "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
       "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1",
       "TMPDIR": str(B / "tmp"), "TMP": str(B / "tmp"), "TEMP": str(B / "tmp")}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def identity(path):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode), "ordinary public file required: " + str(path))
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.lstat()
    require(before == after, "public file changed while hashing: " + str(path))
    return {"bytes": after.st_size, "sha256": sha}

def pin(path, expected):
    actual = identity(path)
    require(actual == expected, "fixed public identity differs: " + str(path))
    return {"path": str(path), **actual}

def check():
    require(time.monotonic() < DEADLINE, "source repair deadline expired")
    require(shutil.disk_usage(B).free >= SPACE_FLOOR, "12 GiB source repair disk floor")

def alarm_handler(signum, frame):
    raise TimeoutError("source repair shared 1800 second deadline")

def safe_relative(root, relative):
    parts = PurePosixPath(relative).parts
    require(parts and not relative.startswith("/") and ".." not in parts, "unsafe public relative path")
    path = root / relative
    require(path.parent.resolve(strict=True).is_relative_to(root), "parent escapes new source root")
    require(not path.is_symlink(), "ordinary patch or copy target required")
    return path

def read_steps():
    tree = ast.parse((CONTROL / "source_contract.py").read_bytes())
    assignments = [node for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "STEPS" for t in node.targets)]
    require(len(assignments) == 1, "one fixed public STEPS literal required")
    value = assignments[0].value
    require(isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
            and isinstance(value.func.value, ast.Name) and value.func.value.id == "json"
            and value.func.attr == "loads" and len(value.args) == 1 and not value.keywords,
            "public STEPS must remain a json.loads literal")
    steps = json.loads(ast.literal_eval(value.args[0]))
    require([s["order"] for s in steps] == list(range(1, 31)), "exact 30 public steps required")
    return steps

def inventory(runner, name, root, output_name, expected):
    output = WORK / output_name
    runner.run(name, ["python3", "-B", str(CONTROL / "hwen_recipe_support.py"),
                     "inventory", "--legacy", str(CONTROL / "build_rpmh_candidate.py"),
                     "--source", str(root), "--output", str(output)],
               timeout=min(600, max(0.001, DEADLINE - time.monotonic())))
    pin(output, expected)
    return json.loads(output.read_bytes())

def main():
    require(os.geteuid() == 0 and B.resolve(strict=True) == B, "fixed C2 writable bind required")
    require(not os.path.lexists(WORK), "retain existing generation; never replay into it")
    for path, expected in PINS.items():
        pin(path, expected)
    steps = read_steps()
    public_pins = {PUBLIC / s["source"]["path"]: {k: s["source"][k] for k in ("bytes", "sha256")}
                   for s in steps if "source" in s}
    for path, expected in public_pins.items():
        require(path.resolve(strict=True) == path, "public patch input may not be a symlink")
        pin(path, expected)
    pin(ARCHIVE, ARCHIVE_ID)
    check()
    support_path = CONTROL / "hwen_recipe_support.py"
    spec = importlib.util.spec_from_file_location("seed_repair_pinned_support", support_path)
    support = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(support)
    pin(support_path, PINS[support_path])
    WORK.mkdir(mode=0o700)
    record = {
        "schema": "tb371fc-historical-extraction-reconstruction-v1",
        "complete": False, "passed": False, "started_utc": utc(),
        "work": str(WORK), "baseline_source": str(BASELINE), "candidate_source": str(CANDIDATE),
        "recipe": {"path": str(Path(__file__).resolve()), **identity(Path(__file__))},
        "archive": {"path": str(ARCHIVE), **ARCHIVE_ID},
        "input_download_receipt": {"path": str(B / "public-download01/result.json"), **PINS[B / "public-download01/result.json"]},
        "preserved_failed_source_receipt": {"path": str(B / "source-reconstruction01/result.json"), **PINS[B / "source-reconstruction01/result.json"]},
        "construction_budget_seconds": MAX_SECONDS, "space_floor_bytes": SPACE_FLOOR,
        "source_controls_before": {str(p): expected for p, expected in PINS.items()},
        "public_patch_inputs": {str(p): expected for p, expected in public_pins.items()},
        "generation_steps": [], "kernel_or_modules_built": False, "guest_executed": False,
        "private_key_read": False, "historical_source_tree_read": False,
        "original_v1_source_outer_admission": False,
        "scope": "actual public source reconstruction; explicit new builder binding still required",
        "python_version": sys.version, "commands": [],
    }
    runner = support.Runner(WORK, record, ENV)
    started = time.monotonic()
    runner.install()
    signal.signal(signal.SIGALRM, alarm_handler)
    signal.alarm(MAX_SECONDS)
    baseline_inventory = None
    try:
        for step in steps:
            check()
            runner.check()
            n = step["order"]
            root = CANDIDATE if n >= 28 else BASELINE
            row = {"order": n, "operation": step["operation"], "started_utc": utc(), "passed": False}
            record["generation_steps"].append(row)
            runner.checkpoint()
            print(json.dumps({"step": n, "operation": step["operation"]}), flush=True)
            if n == 1:
                extraction = WORK / "seed-extraction"
                extraction.mkdir(mode=0o700)
                seen = set()
                with tarfile.open(ARCHIVE) as stream:
                    members = stream.getmembers()
                    regular_bytes = 0
                    for member in members:
                        name = member.name.rstrip("/")
                        p = PurePosixPath(name)
                        require(name and not p.is_absolute() and ".." not in p.parts
                                and p.parts[0] == "linux-6.12.114", "archive member outside fixed prefix")
                        require(name not in seen, "duplicate archive member")
                        seen.add(name)
                        require(member.isdir() or member.isfile() or member.issym() or member.islnk(),
                                "special archive member")
                        require(not member.mode & 0o6000, "set-ID archive member")
                        if member.isfile():
                            regular_bytes += member.size
                        if member.issym() or member.islnk():
                            link = member.linkname
                            require(link and not PurePosixPath(link).is_absolute(), "absolute archive link")
                            joined = posixpath.normpath(posixpath.join(posixpath.dirname(name), link)
                                                       if member.issym() else link)
                            require(PurePosixPath(joined).parts[0] == "linux-6.12.114"
                                    and ".." not in PurePosixPath(joined).parts, "escaping archive link")
                    require(len(members) == 92472 and regular_bytes == 1480791965,
                            "exact previously admitted archive header totals differ")
                    check()
                    stream.extractall(extraction, filter="data")
                (extraction / "linux-6.12.114").rename(BASELINE)
                target = os.readlink(BASELINE / SYMLINK)
                row.update(extraction_filter="data", archive_member_count=len(members),
                           archive_regular_bytes=regular_bytes,
                           canonical_symlink={"path": SYMLINK, "target": target})
                require(target == EXPECTED_LINK, "historical data filter must preserve canonical link")
                pin(ARCHIVE, ARCHIVE_ID)
            elif step["operation"] == "copy specified public file":
                source = PUBLIC / step["source"]["path"]
                pin(source, public_pins[source])
                target = safe_relative(root, step["target"])
                with source.open("rb") as incoming, target.open("wb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
                row["target"] = pin(target, public_pins[source])
            elif step["operation"] == "append exact text":
                target = safe_relative(root, step["target"])
                extra = step["text"].encode()
                old = target.read_bytes()
                require(extra.startswith(b"\n") and extra.endswith(b"\n") and extra.strip() not in old,
                        "fixed historical newline append required")
                with target.open("ab") as stream:
                    stream.write(extra)
                require(target.read_bytes() == old + extra, "exact append differs")
            elif step["operation"] == "apply specified public patch":
                patch = PUBLIC / step["source"]["path"]
                pin(patch, public_pins[patch])
                options = step["historical_tool_options"]
                if options.startswith("git apply:"):
                    args = ["git", "-C", str(root), "apply"]
                    if "--recount" in options:
                        args.append("--recount")
                    runner.run("source-%02d-check" % n, args + ["--check", str(patch)],
                               timeout=min(60, max(0.001, DEADLINE-time.monotonic())))
                    runner.run("source-%02d-apply" % n, args + [str(patch)],
                               timeout=min(60, max(0.001, DEADLINE-time.monotonic())))
                else:
                    args = ["patch", "--batch", "--fuzz=0"]
                    if "--no-backup-if-mismatch" in options:
                        args.append("--no-backup-if-mismatch")
                    runner.run("source-%02d-apply" % n, args + ["-p1", "-d", str(root), "-i", str(patch)],
                               timeout=min(60, max(0.001, DEADLINE-time.monotonic())))
            elif n == 24:
                row["panel"] = pin(BASELINE / "drivers/gpu/drm/panel/panel-novatek-nt36523.c", step["expected"])
            elif n == 26:
                row["mmu"] = pin(BASELINE / "arch/arm64/mm/mmu.c", step["mmu"])
                baseline_inventory = inventory(runner, "verify-baseline-source", BASELINE,
                                               "baseline-source-inventory.json", BASELINE_ID)
                record["baseline_inventory"] = {"path": str(WORK / "baseline-source-inventory.json"), **BASELINE_ID}
                record["baseline_entry_count"] = len(baseline_inventory)
            elif n == 27:
                require(baseline_inventory is not None and not os.path.lexists(CANDIDATE),
                        "qualified baseline and new candidate required")
                runner.run("copy-qualified-baseline", ["cp", "-a", "--reflink=auto", str(BASELINE), str(CANDIDATE)],
                           timeout=min(600, max(0.001, DEADLINE-time.monotonic())))
                row["copy_isolation"] = support.isolated_copy(BASELINE, CANDIDATE, baseline_inventory)
            elif n == 30:
                candidate = inventory(runner, "verify-hwen-source", CANDIDATE,
                                      "source-inventory.json", SOURCE_ID)
                retained = inventory(runner, "verify-retained-baseline", BASELINE,
                                     "retained-baseline-source-inventory.json", BASELINE_ID)
                require(retained == baseline_inventory, "retained baseline changed")
                added = sorted(set(candidate) - set(baseline_inventory))
                removed = sorted(set(baseline_inventory) - set(candidate))
                changed = sorted(k for k in baseline_inventory if candidate.get(k) != baseline_inventory[k])
                require(added == step["added"] and not removed and changed == sorted(step["changed"]),
                        "exact three-path source delta differs")
                record["source_inventory"] = {"path": str(WORK / "source-inventory.json"), **SOURCE_ID}
                record["retained_inventory"] = {"path": str(WORK / "retained-baseline-source-inventory.json"), **BASELINE_ID}
                record["exact_three_path_delta"] = {"added": added, "changed": changed, "removed": removed,
                                                   "all_other_entries_equal": True}
            else:
                raise ValueError("unsupported pinned generation step")
            row.update(passed=True, finished_utc=utc())
            runner.checkpoint()
        check()
        runner.check()
        for path, expected in {**PINS, **public_pins}.items():
            pin(path, expected)
        pin(ARCHIVE, ARCHIVE_ID)
        record.update(complete=True, passed=True,
                      source_controls_after={str(p): expected for p, expected in PINS.items()})
    except BaseException as error:
        record.update(complete=False, passed=False, error=repr(error))
    finally:
        signal.alarm(0)
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        runner.checkpoint()
        with (WORK / "result.json").open("x") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        runner.close()
        print(json.dumps({k: record.get(k) for k in ("complete", "passed", "error", "elapsed_seconds")}), flush=True)
    return 0 if record["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
