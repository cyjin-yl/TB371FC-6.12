#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Continue only the owned, unqualified HWEN output from failed attempt 01.

Historical receipts and source are immutable. Only attempt01/out is a mutable
cache. No private key is inspected, hashed or copied; Kbuild alone consumes its own key.
This producer requires the separately reviewed, live bounded outer launcher.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import selectors
import subprocess
from pathlib import Path
import shutil
import signal
import stat
import sys
import time

sys.dont_write_bytecode = True
PREP = Path("/work/continue-91bf-linux/hwen-continuation-preparation01")
SELF = PREP / "continue_hwen.py"
OUTER = PREP / "run_continuation.py"
REPO = Path("/work/continue-91bf-linux/ktz-sync-repo")
HERE = REPO / "scripts/research/system-kernel/research7-rpmh-clock"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
ORIGINAL_RECIPE_SHA = "66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15"
# Pin before import; the import has no build action and bytecode is disabled.
require_support = hashlib.sha256((HERE / "hwen_recipe_support.py").read_bytes()).hexdigest()
if require_support != SUPPORT_SHA:
    raise RuntimeError("frozen public support recipe differs")
sys.path.insert(0, str(HERE))
from hwen_recipe_support import (Runner, canonical_dir, identity, legacy, pin,
                                 read_json, require, save, stamp, utc)
pin(HERE / "hwen_recipe_support.py", SUPPORT_SHA)

SCHEMA = "tb371fc-rpmh-hwen-continuation-v1"
PROFILE = "r7-native-display-hwen-continuation-v1"
LARGE = Path("/build-hwen-91bf")
PARENT = LARGE / "r7-rpmh-clock-display-hwen-91bf-01"
SOURCE = PARENT / "linux"
CACHE = PARENT / "out"
WORK = LARGE / "r7-rpmh-clock-display-hwen-continuation-91bf-01"
CLAIM = LARGE / "hwen-continuation01-launch.json"
OUTER_RESULT = LARGE / "hwen-continuation01-wrapper-result.json"
PARENT_OUTER = Path("/work/continue-91bf-linux/hwen-full-build-wrapper01-result.json")
PARENT_ID = {"bytes": 25644, "sha256": "281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"}
PARENT_LOG_ID = {"bytes": 174274, "sha256": "be4eea809d9f510a9497080f31eb3464c168528423b0c7dd5f6907aca5577c1d"}
PARENT_OUTER_ID = {"bytes": 4836, "sha256": "2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092"}
SOURCE_ID = {"bytes": 17407395, "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
ATTEMPT_CERT_ID = {"bytes": 1324, "sha256": "738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d"}
TOTAL_SECONDS = 10800
PHASE_SECONDS = 7200
SPACE_FLOOR = 12 * 1024**3
PARENT_PHASES = [
 "toolchain-clang", "toolchain-ld-lld", "toolchain-pahole", "verify-frozen-source",
 "copy-source", "verify-copied-source", "prepare-hwen-delta", "verify-patched-source",
 "olddefconfig", "kernel-modules"]

RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
BASE_WORK = Path("/work/r7-rpmh-clock-display-91bf-01")
OUTPUT_PARENTS = frozenset((Path("/work"), Path("/build-hwen-91bf")))
BASE_RECEIPT_SHA = "69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b"
BASE_INVENTORY_SHA = "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"
CONFIG_SHA = "db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"
OLD_CERT_SHA = "8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893"
MODULE_PATHS_SHA = "475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"
SIGNATURE_SHA = "8e7fb179b500bf13cfadd3843fdb3104a5740005f1cd394f2be8112732ee0082"
ABI_SHA = "3006bbbe427c512cf118f9fd7ffc9c08ae2957f9f629cab19b6c00a9f0bc7bbb"
PREPARE_SHA = "66c5997e570d4d2f61a9a74ef53a8158732f7a62964cedac0f6d0fb6bcc6c593"
PATCH = "mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch"
PATCH_SHA = "139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"
DTS_NAME = "sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"
DTS_REL = "arch/arm64/boot/dts/qcom/" + DTS_NAME
DTS_SOURCE = "mainline-port/backports/linux-6.12/" + DTS_NAME
DTS_ID = {"bytes": 1492, "sha256": "a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"}
DTB_TARGET = "qcom/" + DTS_NAME[:-4] + ".dtb"
DTB_ID = {"bytes": 127320, "sha256": "6739976f03cb2969283f185be821f611c5e6c0714bd1673fd0839374ad68116d"}
CHANGED = {
 "drivers/video/backlight/tb371fc-ktz8866.c":
  {"bytes": 6172, "sha256": "eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"},
 "drivers/video/backlight/Kconfig":
  {"bytes": 14544, "sha256": "c293ee45e23f5d117f457d06d2b99a60772202fbc1d71c98105ec150ecec7f4c"},
}
BASE_DRIVER = {"bytes": 5311, "sha256": "5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59"}
BASE_KCONFIG = {"bytes": 14531, "sha256": "3923e7bb7be44bef64c1eb5241101cf4d7b1dd95710e5c5ee6ea7e59a72df5d6"}
PREFIX = "modules/lib/modules/" + RELEASE + "/"
KTZ_MODULE = "kernel/drivers/video/backlight/tb371fc-ktz8866.ko"
REGULATOR_IMPORT = "devm_regulator_get_enable_optional"
METADATA = ("modules.builtin", "modules.builtin.modinfo", "modules.order")
ARTIFACTS = {"Image", "board.dtb", "kernel.config", "kernel.release", "Module.symvers",
             "System.map", "signing-cert.der", "kernel.btf", *METADATA}
EXPECTED_PHASES = [
 "toolchain-clang", "toolchain-ld-lld", "toolchain-pahole", "verify-continuation-source",
 "continue-kernel-modules", "diagnostic-dtb", "modules-install",
 "module-signatures", "module-abi", "ktz-regulator-import", "extract-kernel-btf",
 "verify-final-source", "verify-retained-source"]
TOOLCHAIN = {"clang": "Debian clang version 19.1.7 (3+b1)",
             "ld.lld": "Debian LLD 19.1.7 (compatible with GNU linkers)", "pahole": "v1.30"}

def file_row(value):
    return {"type": "file", "executable": False, **value}

def expected_inventory(original):
    require(original.get("drivers/video/backlight/tb371fc-ktz8866.c") == file_row(BASE_DRIVER)
            and original.get("drivers/video/backlight/Kconfig") == file_row(BASE_KCONFIG),
            "ancestral backlight files differ")
    require(DTS_REL not in original, "HWEN DTS already present in ancestor")
    result = dict(original)
    for rel, wanted in {**CHANGED, DTS_REL: DTS_ID}.items():
        result[rel] = file_row(wanted)
    return result

def check_inventory_delta(original, actual):
    expected = expected_inventory(original)
    require(actual == expected, "source delta exceeds the exact HWEN three-file change")
    return sorted([*CHANGED, DTS_REL])

def module_paths_from_receipt(receipt):
    require(receipt.get("passed") is True and receipt.get("construction_profile") == "r7-native-display-v1"
            and receipt.get("kernel_release") == RELEASE and receipt.get("module_count") == 84
            and receipt.get("source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and receipt.get("candidate_config", {}).get("sha256") == CONFIG_SHA
            and receipt.get("new_signing_certificate", {}).get("sha256") == OLD_CERT_SHA,
            "exact completed native-display ancestor required")
    rows = receipt["modules"]
    require(len(rows) == 84 and all(x.startswith(PREFIX + "kernel/") and x.endswith(".ko")
            and ".." not in Path(x).parts for x in rows), "ancestral module namespace differs")
    return sorted(x[len(PREFIX):] for x in rows)


def digest(value):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value), "explicit lowercase SHA256 required")
    return value

def public(path, wanted=None):
    path = Path(path)
    require(path.resolve(strict=True) == path and not path.is_symlink(),
            "canonical public path required: " + str(path))
    return pin(path, wanted) if wanted is not None else identity(path)

def parent_identity():
    return {"path": str(PARENT / "build-result.json"), **PARENT_ID}

def validate_parent(parent, outer):
    require(parent.get("schema") == "tb371fc-rpmh-hwen-candidate-v1"
            and parent.get("construction_profile") == "r7-native-display-hwen-v1"
            and parent.get("complete") is False and parent.get("passed") is False
            and bool(parent.get("finished_utc")) and parent.get("cancelled_signal") is None,
            "exact completed failed attempt required")
    rows = parent.get("commands", [])
    require([r.get("name") for r in rows] == PARENT_PHASES,
            "parent must retain the exact ten real phases")
    require(all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0
                and "error" not in r for r in rows[:9]),
            "nine historical successes not proved")
    failed = rows[-1]
    require(failed.get("child_started") is True and failed.get("child_reaped") is True
            and failed.get("exit_code") == -15 and failed.get("termination_requested") is True
            and failed.get("timeout_seconds") == 7200 and failed.get("log") == PARENT_LOG_ID
            and type(failed.get("error")) is str and failed["error"].startswith("TimeoutExpired(")
            and parent.get("error") == failed["error"],
            "historical timeout/-15 must remain a real failure")
    require(parent.get("recipe", {}).get("sha256") == ORIGINAL_RECIPE_SHA
            and parent.get("support_recipe", {}).get("sha256") == SUPPORT_SHA
            and parent.get("source_inventory") == SOURCE_ID
            and parent.get("candidate_config", {}).get("sha256") == CONFIG_SHA
            and parent.get("baseline_build", {}).get("sha256") == BASE_RECEIPT_SHA
            and parent.get("baseline_source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and parent.get("candidate_source_delta") == sorted([*CHANGED, DTS_REL]),
            "parent source/config lineage differs")
    require(parent.get("copy_isolation", {}).get("all_inventory_entries_have_distinct_input_inodes") is True
            and parent.get("old_objects_copied") is False and parent.get("old_private_key_copied") is False
            and parent.get("private_key_read") is False and parent.get("source_inputs_reverified") is False
            and "modules" not in parent and "artifacts" not in parent,
            "parent is not the exact unqualified fresh-output attempt")
    require(outer.get("schema") == "tb371fc-hwen-fullbuild-wrapper-v1"
            and outer.get("passed") is False and outer.get("child_exit_code") == 1
            and outer.get("child_reaped") is True and bool(outer.get("finished_utc"))
            and outer.get("work") == str(PARENT)
            and {k: outer.get("candidate_result", {}).get(k) for k in ("bytes", "sha256")} == PARENT_ID
            and outer.get("input_before") == outer.get("input_after"),
            "parent outer failure/reap/source proof differs")

def load_parent():
    public(PARENT / "build-result.json", PARENT_ID)
    public(PARENT / "kernel-modules.log", PARENT_LOG_ID)
    public(PARENT_OUTER, PARENT_OUTER_ID)
    parent, outer = read_json(PARENT / "build-result.json"), read_json(PARENT_OUTER)
    validate_parent(parent, outer)
    return parent, outer

def validate_lineage(record, parent):
    require(record.get("parent_failure") == parent_identity()
            and record.get("parent_outer_failure") == {"path": str(PARENT_OUTER), **PARENT_OUTER_ID}
            and record.get("historical_successful_phases") == PARENT_PHASES[:9]
            and record.get("historical_failed_phase") == parent["commands"][-1],
            "continuation erased or rewrote failed history")
    require(record.get("source_path") == str(SOURCE) and record.get("mutable_output_cache") == str(CACHE)
            and record.get("unqualified_attempt_output_reused") is True
            and record.get("prior_qualified_output_reused") is False
            and record.get("output_cache_copied") is False
            and record.get("signing_key_copied") is False,
            "only this owned unqualified output may be reused in place")
    require(record.get("source_inventory") == SOURCE_ID
            and record.get("public_signing_certificate_before") == ATTEMPT_CERT_ID
            and record.get("new_signing_certificate") == ATTEMPT_CERT_ID
            and record.get("artifacts", {}).get("signing-cert.der") == ATTEMPT_CERT_ID
            and record.get("signing_certificate_origin") == "parent-attempt-Kbuild-generated",
            "continuation source or original attempt public certificate changed")
    require(record.get("copy_isolation") == parent["copy_isolation"]
            and record.get("copy_isolation_provenance") == parent_identity()
            and record.get("preserved_parent_inputs_unchanged") is True
            and record.get("source_inputs_reverified") is True
            and record.get("construction_budget_seconds") == TOTAL_SECONDS
            and record.get("space_floor_bytes") == SPACE_FLOOR,
            "historical copy proof or continuation bounds missing")

def make_argv():
    return ["make", "-C", SOURCE, "O=" + str(CACHE), "KCONFIG_CONFIG=.config",
            "ARCH=arm64", "LLVM=1", "CC=clang --sysroot=/work/research5-services/target-sysroot"]

def phase_argv():
    inventory = lambda source, output: ["python3", "-B", HERE / "hwen_recipe_support.py",
        "inventory", "--legacy", HERE / "build_rpmh_candidate.py",
        "--source", source, "--output", WORK / output]
    installed = WORK / PREFIX
    return [
        ["clang", "--version"], ["ld.lld", "--version"], ["pahole", "--version"],
        inventory(SOURCE, "source-inventory.json"),
        make_argv() + ["Image", "modules"],
        make_argv() + [DTB_TARGET],
        make_argv() + ["INSTALL_MOD_PATH=" + str(WORK / "modules"), "INSTALL_MOD_STRIP=1", "modules_install"],
        ["python3", "-B", REPO / "scripts/research/display/verify_module_signatures.py",
         "--modules", WORK / "modules", "--certificate", CACHE / "certs/signing_key.x509",
         "--expected-count", "84", "--output", WORK / "module-signatures.json"],
        ["python3", "-B", HERE / "verify_module_abi.py", "--modules", installed,
         "--release", RELEASE, "--symvers", CACHE / "Module.symvers",
         "--expected-paths", WORK / "expected-module-paths.json", "--expected-count", "84",
         "--output", WORK / "module-abi.json"],
        ["llvm-nm", "--undefined-only", installed / KTZ_MODULE],
        ["llvm-objcopy", "--dump-section", ".BTF=" + str(WORK / "artifacts/kernel.btf"),
         CACHE / "vmlinux", "/dev/null"],
        inventory(SOURCE, "final-source-inventory.json"),
        inventory(BASE_WORK / "linux", "retained-source-inventory.json"),
    ]

def process_identity(pid):
    raw = Path("/proc/%d/stat" % pid).read_text()
    parts = raw[raw.rindex(")") + 2:].split()
    return {"pid": pid, "starttime_ticks": int(parts[19])}

class ContinuationRunner(Runner):
    def __init__(self, work, record, env, deadline_ns):
        super().__init__(work, record, env)
        self.deadline_ns = deadline_ns
        self.terminal_sealed = False

    def install(self):
        def latch(number, unused):
            if not self.terminal_sealed and self.cancelled is None:
                self.cancelled = number
        self.handlers = {s: signal.signal(s, latch) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def check(self):
        super().check()
        if time.monotonic_ns() >= self.deadline_ns:
            self.record["deadline_trigger"] = "shared-total-deadline"
            raise TimeoutError("continuation total deadline expired")
        require(shutil.disk_usage(LARGE).free >= SPACE_FLOOR, "12 GiB continuation running floor reached")

    def run(self, name, argv, timeout=7200, limit=64 * 1024**2):
        self.check()
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "unsafe phase name")
        require(isinstance(argv, (list, tuple)) and argv and all("\0" not in str(x) for x in argv),
                "explicit argv required")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= PHASE_SECONDS
                and type(limit) is int and 0 < limit <= 64 * 1024**2, "positive finite phase limits required")
        row = {"name": name, "argv": list(map(str, argv)), "started_utc": utc(),
               "timeout_seconds": timeout, "log_limit_bytes": limit,
               "child_started": False, "child_reaped": False, "exit_code": None}
        require(not any(old["name"] == name for old in self.record["commands"]), "duplicate phase")
        row["phase_deadline_monotonic_ns"] = time.monotonic_ns() + int(timeout * 10**9)
        deadline = row["phase_deadline_monotonic_ns"] / 10**9
        self.record["commands"].append(row)
        self.checkpoint()
        path, proc = self.work / (name + ".log"), None
        try:
            with path.open("xb") as log:
                proc = subprocess.Popen(row["argv"], cwd=self.work, env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                try:
                    # Ownership begins immediately after successful Popen.
                    # Even receipt publication or deadline setup can fail.
                    row.update(pid=proc.pid, child_started=True)
                    self.checkpoint()
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stdout, selectors.EVENT_READ)
                        while poller.get_map():
                            self.check()
                            if time.monotonic() >= deadline:
                                row["deadline_trigger"] = "phase-deadline"
                                raise subprocess.TimeoutExpired(row["argv"], timeout)
                            for key, unused in poller.select(min(0.25, max(0, deadline-time.monotonic()))):
                                chunk = os.read(key.fd, 65536)
                                if not chunk:
                                    poller.unregister(key.fileobj)
                                    continue
                                kept = chunk[:max(0, limit-log.tell())]
                                log.write(kept); log.flush()
                                if self.echo and kept:
                                    os.write(1, kept)
                                require(len(kept) == len(chunk), name + " exceeded log limit")
                    while proc.poll() is None:
                        self.check()
                        if time.monotonic() >= deadline:
                            row["deadline_trigger"] = "phase-deadline"
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(0.25, max(0.001, deadline-time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                    proc.wait(timeout=1)
                    self.check()
                except BaseException:
                    row["termination_requested"] = True
                    row["cleanup_started_utc"] = utc()
                    row["cleanup_grace_seconds"] = {"term":10, "final_wait":1}
                    cleanup_start = time.monotonic()
                    row["cleanup_signals"] = []
                    if self.record.get("deadline_trigger"):
                        row["deadline_trigger"] = self.record["deadline_trigger"]
                    try:
                        # An unreaped direct child reserves this numeric PID.
                        # Once reaped, only the outer's identity-pinned tree may
                        # signal surviving descendants; the old PGID may be reused.
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGTERM)
                                row["cleanup_signals"].append("SIGTERM")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGTERM-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGTERM-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            row["kill_required"] = True
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGKILL)
                                row["cleanup_signals"].append("SIGKILL")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGKILL-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGKILL-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=1)
                        except subprocess.TimeoutExpired as error:
                            row["cleanup_error"] = repr(error)
                            row["direct_child_unreaped"] = True
                    finally:
                        row["cleanup_finished_utc"] = utc()
                        row["cleanup_elapsed_seconds"] = time.monotonic()-cleanup_start
                        row["remaining_descendants_delegated_to_bounded_outer"] = True
                    raise
                finally:
                    proc.stdout.close()
                    if proc.returncode is not None:
                        row.update(exit_code=proc.returncode, child_reaped=True)
                require(proc.returncode == 0, name + " failed")
        except BaseException as error:
            row["error"] = repr(error)
            raise
        finally:
            row["finished_utc"] = utc()
            if path.exists():
                row["log"] = identity(path)
            self.checkpoint()
            if self.echo:
                print(json.dumps(row), flush=True)
        return path

def publish_producer(record, runner, started):
    """Same private-draft publication order as reviewed outer03; no success rewrite."""
    watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)
    target = WORK / "build-result.json"
    published = False
    def outcome():
        pending = set(signal.sigpending()) & watched
        if runner.cancelled is None and pending:
            runner.cancelled = min(map(int, pending))
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        if runner.cancelled is not None or time.monotonic_ns() >= runner.deadline_ns:
            record.update(complete=False, passed=False)
            record.setdefault("error", "cancelled or deadline expired before producer seal")
    try:
        before = stamp(target)
        outcome()
        for number in range(1, 4):
            state = (record["complete"], record["passed"], runner.cancelled, record.get("error"))
            draft = target.with_name(target.name + ".terminal-draft-%02d" % number)
            raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
            fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            require(stamp(target) == before, "owned producer checkpoint changed")
            outcome()
            if state != (record["complete"], record["passed"], runner.cancelled, record.get("error")):
                continue
            runner.terminal_sealed = True
            os.replace(draft, target)
            published = True
            break
        require(published, "producer terminal state did not stabilize")
    except BaseException as error:
        record.update(complete=False, passed=False, receipt_write_error=repr(error))
        runner.terminal_sealed = True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
    return published

def validate_evidence(record, signatures, abi, parent, parent_outer, *, terminal=True):
    validate_parent(parent, parent_outer)
    validate_lineage(record, parent)
    require(record.get("schema") == SCHEMA and record.get("construction_profile") == PROFILE,
            "dedicated HWEN construction contract required")
    if terminal:
        require(record.get("complete") is True and record.get("passed") is True,
                "incomplete HWEN construction")
    require(record.get("kernel_release") == RELEASE and record.get("module_count") == 84
            and record.get("candidate_config", {}).get("sha256") == CONFIG_SHA,
            "HWEN release/config/module count differs")
    require(record.get("candidate_source_delta") == sorted([*CHANGED, DTS_REL])
            and record.get("baseline_source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and record.get("baseline_build", {}).get("sha256") == BASE_RECEIPT_SHA
            and record.get("source_inputs_reverified") is True,
            "HWEN ancestry/source delta not verified")
    for key in ("old_objects_copied", "old_private_key_copied", "private_key_read",
                "guest_executed", "runtime_signature_enforcement_verified",
                "runtime_board_model_dtb_replaced"):
        require(record.get(key) is False, "unsupported construction claim: " + key)
    require(record.get("diagnostic_dtb_role") == "diagnostic-only-not-native-board-model",
            "diagnostic DT must not masquerade as runtime board-model input")
    rows = record.get("commands", [])
    require([r.get("name") for r in rows] == EXPECTED_PHASES
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                    and type(r.get("exit_code")) is int and r["exit_code"] == 0
                    and "error" not in r and type(r.get("timeout_seconds")) in (int, float)
                    and math.isfinite(r["timeout_seconds"]) and 0 < r["timeout_seconds"] <= PHASE_SECONDS
                    and type(r.get("log_limit_bytes")) is int
                    and 0 < r["log_limit_bytes"] <= 64 * 1024**2 for r in rows),
            "all 13 continuation phases must actually succeed and be reaped")
    require([r["argv"] for r in rows] == [list(map(str, x)) for x in phase_argv()],
            "continuation command paths or arguments differ")
    require(set(record["artifacts"]) == ARTIFACTS and set(record["module_metadata"]) == set(METADATA),
            "artifact/metadata inventory differs")
    require(record["artifacts"]["kernel.config"]["sha256"] == CONFIG_SHA
            and record["artifacts"]["board.dtb"] == DTB_ID,
            "config or qualified diagnostic DT differs")
    cert = record["artifacts"]["signing-cert.der"]
    require(record.get("new_signing_certificate") == cert and cert["sha256"] != OLD_CERT_SHA
            and record.get("public_certificate_found_in_image") is True,
            "new public certificate/Image binding missing")
    require(signatures.get("passed") is True and signatures.get("input_snapshot_stable") is True
            and signatures.get("private_key_accessed") is False
            and signatures.get("module_count") == 84
            and signatures.get("public_certificate", {}).get("der_sha256") == cert["sha256"],
            "fresh public signature verification required")
    require(all(row["path"].startswith("lib/modules/" + RELEASE + "/kernel/")
                and ".." not in Path(row["path"]).parts for row in signatures["modules"]),
            "signature module namespace differs")
    signed = {"modules/" + row["path"]: {k: row[k] for k in ("bytes", "sha256")}
              for row in signatures["modules"]}
    require(len(signed) == len(signatures["modules"]) == 84 and signed == record["modules"]
            and all(row.get("passed") is True and row.get("verified_content_matches") is True
                    and row.get("verified_signer_der_sha256") == cert["sha256"]
                    for row in signatures["modules"]), "signature payload/signer binding differs")
    require(abi.get("passed") is True and abi.get("input_snapshot_stable") is True
            and abi.get("module_count") == 84 and abi.get("kernel_release") == RELEASE
            and abi.get("module_symvers") == record["artifacts"]["Module.symvers"],
            "fresh ABI verification required")
    abis = {PREFIX + row["path"]: {k: row[k] for k in ("bytes", "sha256")} for row in abi["modules"]}
    require(len(abis) == len(abi["modules"]) == 84 and abis == record["modules"]
            and all(row.get("imported_symbol_crcs_match") is True and row.get("debug_info_stripped") is True
                    for row in abi["modules"]), "ABI payload/import binding differs")
    relative = sorted(name[len(PREFIX):] for name in record["modules"])
    require(all(name.startswith(PREFIX + "kernel/") and name.endswith(".ko")
                and ".." not in Path(name).parts for name in record["modules"])
            and relative == record["expected_module_paths"] and len(set(relative)) == 84,
            "exact installed module path set differs")
    path_bytes = (json.dumps(relative, indent=2, sort_keys=True) + "\n").encode()
    require(hashlib.sha256(path_bytes).hexdigest() == MODULE_PATHS_SHA,
            "module path set is not the pinned 84-module cohort")
    require(record.get("ktz_regulator_import_verified") is True
            and record.get("copy_isolation", {}).get("all_inventory_entries_have_distinct_input_inodes") is True,
            "import or independent source-copy proof missing")
    for name in METADATA:
        require(record["module_metadata"][name]["installed"] == record["artifacts"][name],
                "installed metadata differs: " + name)
    return relative


def producer_argv(recipe_sha, wrapper_sha, launch_sha):
    return ["nice", "-n", "10", "ionice", "-c", "2", "-n", "7",
            "python3", "-u", "-B", str(SELF),
            "--recipe-sha256", digest(recipe_sha), "--wrapper-sha256", digest(wrapper_sha),
            "--launch-sha256", digest(launch_sha)]

def validate_outer(record, outer, receipt_id):
    require(outer.get("schema") == "tb371fc-hwen-continuation-outer-v1"
            and outer.get("complete") is True and outer.get("passed") is True
            and "error" not in outer and outer.get("cancelled_signal") is None
            and outer.get("child_started") is True and outer.get("child_reaped") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"] == 0
            and outer.get("already_reaped_ECHILD") is True
            and outer.get("owned_tree_recovered") is True,
            "completed bounded outer is required for continuation admission")
    tree = outer.get("process_tree", {})
    require(tree.get("backend") == "Linux-subreaper-and-pidfd"
            and tree.get("root_actually_reaped") is True and tree.get("remaining_owned") == []
            and tree.get("signals_to_preexisting_processes") is False
            and outer.get("construction_budget_seconds") == TOTAL_SECONDS
            and type(outer.get("elapsed_seconds")) in (int, float)
            and math.isfinite(outer["elapsed_seconds"]) and 0 <= outer["elapsed_seconds"] < TOTAL_SECONDS
            and outer.get("source_before_after_equal") is True
            and outer.get("parent_inputs_unchanged") is True,
            "outer ownership/time/immutable-input proof missing")
    require(outer.get("completed_continuation_receipt") == receipt_id
            and outer.get("wrapper_recipe") == record["bounded_outer_recipe"]
            and outer.get("argv") == producer_argv(record["recipe"]["sha256"],
                 record["bounded_outer_recipe"]["sha256"], record["outer_launch"]["sha256"]),
            "outer/producer/launch identity binding differs")
    require(outer.get("phase_count") == 13 and outer.get("continuation_contract_validated") is True,
            "outer did not validate all continuation phases")

def qualify_candidate(repo, work, receipt_sha):
    require(repo == REPO and work == WORK, "dedicated continuation namespace required")
    canonical_dir(repo); canonical_dir(work)
    public(work / "build-result.json", digest(receipt_sha))
    record = read_json(work / "build-result.json")
    public(Path(__file__), record["recipe"])
    public(HERE / "hwen_recipe_support.py", record["support_recipe"])
    parent, outer = load_parent()
    public(work / "module-signatures.json", record["offline_signature_result"])
    public(work / "module-abi.json", record["offline_abi_result"])
    relative = validate_evidence(record, read_json(work / "module-signatures.json"),
                                 read_json(work / "module-abi.json"), parent, outer)
    public(work / "source-inventory.json", SOURCE_ID)
    public(work / "final-source-inventory.json", SOURCE_ID)
    public(work / "baseline-source-inventory.json", BASE_INVENTORY_SHA)
    public(work / "retained-source-inventory.json", BASE_INVENTORY_SHA)
    public(work / "expected-module-paths.json", MODULE_PATHS_SHA)
    check_inventory_delta(read_json(work / "baseline-source-inventory.json"),
                          read_json(work / "source-inventory.json"))
    files = {}
    for name, wanted in record["modules"].items():
        public(work / name, wanted)
        files[name] = {**wanted, "mode": stat.S_IMODE((work / name).lstat().st_mode)}
    installed = work / PREFIX
    require(sorted(str(p.relative_to(installed)) for p in installed.rglob("*.ko")) == relative,
            "continuation installed module closure differs")
    for name, wanted in record["artifacts"].items():
        public(work / "artifacts" / name, wanted)
    for name in METADATA:
        public(installed / name, record["module_metadata"][name]["installed"])
        files[PREFIX+name] = {**identity(installed/name), "mode": stat.S_IMODE((installed/name).lstat().st_mode)}
    require((work / "artifacts/kernel.release").read_bytes() == (RELEASE + "\n").encode(),
            "continuation release payload differs")
    require((work / "artifacts/signing-cert.der").read_bytes() in
            (work / "artifacts/Image").read_bytes(), "continuation public certificate absent from Image")
    public(CLAIM, {k: record["outer_launch"][k] for k in ("bytes", "sha256")})
    public(OUTER, {k: record["bounded_outer_recipe"][k] for k in ("bytes", "sha256")})
    outer_id = {"path": str(OUTER_RESULT), **public(OUTER_RESULT)}
    validate_outer(record, read_json(OUTER_RESULT),
                   {"path": str(work/"build-result.json"), **identity(work/"build-result.json")})
    return record, {"release": RELEASE, "files": files, "relative_modules": relative,
                    "diagnostic_dtb_role": record["diagnostic_dtb_role"],
                    "continuation_outer": outer_id}

def admit_launch(args):
    require(Path(__file__).resolve() == SELF and os.geteuid() == 0,
            "reviewed producer inside existing Linux Docker required")
    public(SELF, digest(args.recipe_sha256)); public(OUTER, digest(args.wrapper_sha256))
    public(CLAIM, digest(args.launch_sha256))
    claim = read_json(CLAIM)
    require(claim.get("schema") == "tb371fc-hwen-continuation-launch-v1"
            and claim.get("recipe_sha256") == args.recipe_sha256
            and claim.get("wrapper_sha256") == args.wrapper_sha256
            and claim.get("parent_failure") == parent_identity()
            and claim.get("work") == str(WORK)
            and claim.get("source") == str(SOURCE) and claim.get("mutable_cache") == str(CACHE)
            and claim.get("budget_seconds") == TOTAL_SECONDS,
            "dedicated outer launch claim differs")
    require(claim.get("wrapper_identity") == process_identity(os.getppid()),
            "producer is not a child of the exact live bounded outer")
    require(type(claim.get("deadline_monotonic_ns")) is int
            and time.monotonic_ns() < claim["deadline_monotonic_ns"]
            <= time.monotonic_ns() + TOTAL_SECONDS * 10**9,
            "invalid shared outer deadline")
    require(os.getpriority(os.PRIO_PROCESS, 0) == 10, "producer must inherit nice 10")
    for p in (PREP, REPO, HERE, LARGE, PARENT, SOURCE, CACHE, BASE_WORK):
        canonical_dir(p)
    require(WORK.parent == LARGE and not os.path.lexists(WORK), "fresh fixed continuation work required")
    require(shutil.disk_usage(LARGE).free >= SPACE_FLOOR, "12 GiB admission floor required")
    return claim

def build(args):
    claim = admit_launch(args)
    parent, parent_outer = load_parent()
    os.umask(0o077)
    WORK.mkdir(mode=0o700)
    started = time.monotonic()
    record = {
        "schema": SCHEMA, "construction_profile": PROFILE, "complete": False, "passed": False,
        "started_utc": utc(), "kernel_release": RELEASE, "commands": [], "inputs": {},
        "parent_failure": parent_identity(),
        "parent_outer_failure": {"path": str(PARENT_OUTER), **PARENT_OUTER_ID},
        "historical_successful_phases": PARENT_PHASES[:9],
        "historical_failed_phase": parent["commands"][-1],
        "source_path": str(SOURCE), "mutable_output_cache": str(CACHE),
        "unqualified_attempt_output_reused": True, "prior_qualified_output_reused": False,
        "output_cache_copied": False, "signing_key_copied": False,
        "signing_key_handling": "Kbuild-only consumption in original owned out; not inspected/copied",
        "signing_certificate_origin": "parent-attempt-Kbuild-generated",
        "construction_budget_seconds": TOTAL_SECONDS, "space_floor_bytes": SPACE_FLOOR,
        "old_objects_copied": False, "old_private_key_copied": False, "private_key_read": False,
        "guest_executed": False, "runtime_signature_enforcement_verified": False,
        "runtime_board_model_dtb_replaced": False,
        "diagnostic_dtb_role": "diagnostic-only-not-native-board-model",
        "copy_isolation": parent["copy_isolation"], "copy_isolation_provenance": parent_identity(),
        "source_inputs_reverified": False, "preserved_parent_inputs_unchanged": False,
        "outer_launch": {"path": str(CLAIM), **identity(CLAIM)},
        "bounded_outer_recipe": {"path": str(OUTER), **identity(OUTER)},
    }
    env = {"PATH": "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1", "MAKEFLAGS": "-j2"}
    runner = ContinuationRunner(WORK, record, env, claim["deadline_monotonic_ns"])
    runner.install()
    tracked = {}
    def track(name, path, wanted):
        value = public(path, wanted)
        tracked[str(path)] = {"identity": value, "stat": stamp(path)}
        record["inputs"][name] = {"path": str(path), **value}
        return value
    published = False
    try:
        runner.checkpoint()
        record["recipe"] = track("recipe", SELF, args.recipe_sha256)
        record["support_recipe"] = track("support", HERE/"hwen_recipe_support.py", SUPPORT_SHA)
        track("bounded_outer", OUTER, args.wrapper_sha256)
        track("parent_failure", PARENT/"build-result.json", PARENT_ID)
        track("parent_outer_failure", PARENT_OUTER, PARENT_OUTER_ID)
        for row in parent["commands"]:
            track("historical-log-"+row["name"], PARENT/(row["name"]+".log"), row["log"])
        for name,row in parent["inputs"].items():
            track("parent-input-"+name, Path(row["path"]), {k:row[k] for k in ("bytes","sha256")})
        for name,wanted in (("baseline-source-inventory.json", BASE_INVENTORY_SHA),
                            ("copied-source-inventory.json", BASE_INVENTORY_SHA),
                            ("source-inventory.json", SOURCE_ID)):
            track("historical-"+name, PARENT/name, wanted)
        track("historical-hwen-preparation", PARENT/"hwen-delta/prepare-result.json", parent["hwen_preparation"])
        public(CACHE/".config", CONFIG_SHA)
        require((CACHE/"include/config/kernel.release").read_bytes() == (RELEASE+"\n").encode(),
                "owned cache release differs")
        record["public_signing_certificate_before"] = public(CACHE/"certs/signing_key.x509", ATTEMPT_CERT_ID)
        require(ATTEMPT_CERT_ID["sha256"] != OLD_CERT_SHA, "old qualified certificate cannot be reused")
        original = read_json(PARENT/"baseline-source-inventory.json")
        expected = expected_inventory(original)
        require(read_json(PARENT/"source-inventory.json") == expected, "historical source inventory delta differs")
        record["baseline_build"] = parent["baseline_build"]
        record["baseline_source_inventory"] = parent["baseline_source_inventory"]
        record["candidate_config"] = identity(CACHE/".config")
        record["candidate_source_delta"] = sorted([*CHANGED, DTS_REL])
        record["expected_module_paths"] = module_paths_from_receipt(read_json(BASE_WORK/"build-result.json"))
        require(record["expected_module_paths"] == parent["expected_module_paths"], "module cohort drift")
        shutil.copyfile(PARENT/"baseline-source-inventory.json", WORK/"baseline-source-inventory.json")
        public(WORK/"baseline-source-inventory.json", BASE_INVENTORY_SHA)
        save(WORK/"expected-module-paths.json", record["expected_module_paths"])
        public(WORK/"expected-module-paths.json", MODULE_PATHS_SHA)
        old_api = legacy(HERE/"build_rpmh_candidate.py")
        commands = phase_argv()
        def run(index, timeout=PHASE_SECONDS, limit=64*1024**2):
            return runner.run(EXPECTED_PHASES[index], commands[index], timeout=timeout, limit=limit)
        versions = {}
        for i,name in enumerate(TOOLCHAIN):
            lines = run(i, timeout=120, limit=65536).read_text().splitlines()
            require(lines, "empty toolchain version")
            versions[name] = lines[0]
        require(versions == TOOLCHAIN, "fresh continuation toolchain differs")
        record["toolchain"] = versions
        run(3)
        record["source_inventory"] = public(WORK/"source-inventory.json", SOURCE_ID)
        require(read_json(WORK/"source-inventory.json") == expected, "actual continuation source delta differs")
        run(4)
        record["new_signing_certificate"] = public(CACHE/"certs/signing_key.x509", ATTEMPT_CERT_ID)
        require((CACHE/"certs/signing_key.x509").read_bytes() in
                (CACHE/"arch/arm64/boot/Image").read_bytes(), "attempt certificate missing from new Image")
        record["public_certificate_found_in_image"] = True
        run(5)
        public(CACHE/"arch/arm64/boot/dts"/DTB_TARGET, DTB_ID)
        public(CACHE/".config", CONFIG_SHA)
        require((CACHE/"include/config/kernel.release").read_bytes() == (RELEASE+"\n").encode(),
                "completed release differs")
        run(6)
        installed = WORK/PREFIX
        record["module_metadata"] = {}
        for name in METADATA:
            raw = (CACHE/name).read_bytes()
            wanted = old_api.installed_module_order(raw) if name == "modules.order" else raw
            require((installed/name).read_bytes() == wanted, "installed metadata differs: "+name)
            record["module_metadata"][name] = {"built":identity(CACHE/name), "installed":identity(installed/name),
                "relationship":"Kbuild kernel-prefix and .o-to-.ko transform" if name=="modules.order" else "byte-identical"}
        require(sorted((installed/"modules.order").read_text().splitlines()) == record["expected_module_paths"],
                "installed module order differs")
        require(set(old_api.NATIVE_DISPLAY_BUILTINS) <= set((installed/"modules.builtin").read_text().splitlines()),
                "native display builtins absent")
        run(7);run(8)
        symbols = run(9,timeout=120,limit=65536).read_text()
        require(any(line.split()==["U",REGULATOR_IMPORT] for line in symbols.splitlines()),
                "KTZ supplier import missing")
        require(any(line.split()[1:3]==[REGULATOR_IMPORT,"vmlinux"]
                    for line in (CACHE/"Module.symvers").read_text().splitlines()),
                "regulator API absent from completed kernel exports")
        record["ktz_regulator_import_verified"] = True
        modules = sorted(installed.rglob("*.ko"))
        require([str(p.relative_to(installed)) for p in modules] == record["expected_module_paths"],
                "installed 84-module closure differs")
        record["module_count"] = len(modules)
        record["modules"] = {str(p.relative_to(WORK)):identity(p) for p in modules}
        record["offline_signature_result"] = identity(WORK/"module-signatures.json")
        record["offline_abi_result"] = identity(WORK/"module-abi.json")
        artifacts = WORK/"artifacts";artifacts.mkdir()
        record["vmlinux"] = identity(CACHE/"vmlinux")
        run(10,timeout=120)
        require(identity(CACHE/"vmlinux")==record["vmlinux"] and (artifacts/"kernel.btf").stat().st_size>24,
                "vmlinux changed during BTF extraction")
        outputs={"Image":CACHE/"arch/arm64/boot/Image", "board.dtb":CACHE/"arch/arm64/boot/dts"/DTB_TARGET,
                 "kernel.config":CACHE/".config", "kernel.release":CACHE/"include/config/kernel.release",
                 "Module.symvers":CACHE/"Module.symvers", "System.map":CACHE/"System.map",
                 "signing-cert.der":CACHE/"certs/signing_key.x509", **{n:installed/n for n in METADATA}}
        for name,path in outputs.items():
            shutil.copyfile(path,artifacts/name)
        record["artifacts"]={name:identity(artifacts/name) for name in ARTIFACTS}
        run(11);run(12)
        public(WORK/"final-source-inventory.json",SOURCE_ID)
        public(WORK/"retained-source-inventory.json",BASE_INVENTORY_SHA)
        public(CACHE/".config",CONFIG_SHA)
        public(CACHE/"certs/signing_key.x509",ATTEMPT_CERT_ID)
        after={}
        for name,wanted in tracked.items():
            runner.check()
            after[name]={"identity":identity(Path(name)),"stat":stamp(Path(name))}
            require(after[name]==wanted,"immutable parent/control input changed: "+name)
        record["public_inputs_before"]=tracked
        record["public_inputs_after"]=after
        record["source_inputs_reverified"]=True
        record["preserved_parent_inputs_unchanged"]=True
        runner.check()
        validate_evidence(record,read_json(WORK/"module-signatures.json"),
                          read_json(WORK/"module-abi.json"),parent,parent_outer,terminal=False)
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        # Existing canonical checkpoint remains incomplete if terminal writing fails.
        if not (WORK/"build-result.json").exists():
            try: runner.checkpoint()
            except BaseException as error:record["checkpoint_failure"]=repr(error)
        try:
            published=publish_producer(record,runner,started)
        finally:
            runner.close()
        print(json.dumps({"schema":SCHEMA,"complete":record["complete"],"passed":record["passed"],
                          "terminal_published":published,"error":record.get("error"),
                          "receipt_write_error":record.get("receipt_write_error")}),flush=True)
    return 0 if published and record["passed"] else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe-sha256",required=True)
    parser.add_argument("--wrapper-sha256",required=True)
    parser.add_argument("--launch-sha256",required=True)
    raise SystemExit(build(parser.parse_args()))
if __name__=="__main__":
    main()
