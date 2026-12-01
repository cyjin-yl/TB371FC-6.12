#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Construct separate HWEN continuation media from qualified kernel and runtime DT.

This is a new receipt contract. Historical candidate/rootfs allowlists are not
changed or used to admit the HWEN build. Only independently sourced initramfs
payloads and a fresh, byte-bound copy of the sealed labelled ext4 are used.
No existing initramfs archive, private signing key, mounted filesystem or VM is
read or launched by this recipe.
"""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import importlib.util
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import time
import sys

sys.dont_write_bytecode = True
HERE = Path("/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock")
REPO = Path("/work/continue-91bf-linux/ktz-sync-repo")
PREP = Path("/work/continue-91bf-linux/hwen-continuation-media-preparation01")
SELF = PREP / "build_native_display_hwen_continuation_media.py"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
if HERE.resolve(strict=True) != HERE or hashlib.sha256((HERE / "hwen_recipe_support.py").read_bytes()).hexdigest() != SUPPORT_SHA:
    raise RuntimeError("canonical frozen support recipe required")
sys.path.insert(0, str(HERE))
from hwen_recipe_support import (Runner, canonical_dir, identity, pin, read_json,
                                 require, save, stamp, utc)

SCHEMA = "tb371fc-native-display-hwen-continuation-media-v1"
PROFILE = "r7-native-display-hwen-continuation-v1"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
OUTPUT_PARENTS = frozenset((Path("/work"), Path("/build-hwen-91bf")))
CANDIDATE_RECIPE = Path("/work/continue-91bf-linux/hwen-continuation-preparation01/continue_hwen.py")
CANDIDATE_SHA = "9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"
CANDIDATE_ID = {"bytes": 47975, "sha256": CANDIDATE_SHA}
CONTINUATION_OUTER_RECIPE = CANDIDATE_RECIPE.with_name("run_continuation.py")
CONTINUATION_OUTER_ID = {"bytes": 35980, "sha256": "c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"}
CONTINUATION_OUTER_RESULT = Path("/build-hwen-91bf/hwen-continuation01-wrapper-result.json")
KERNEL_WORK = Path("/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01")
DT_WORK = Path("/build-hwen-91bf/native-display-hwen-dt-91bf-01")
MEDIA_WORK = Path("/build-hwen-91bf/native-display-hwen-continuation-media-91bf-01")
MEDIA_OUTER_RECIPE = PREP / "run_media.py"
MEDIA_OUTER_RESULT = Path("/build-hwen-91bf/hwen-continuation-media01-wrapper-result.json")
MEDIA_OUTER_SCHEMA = "tb371fc-hwen-continuation-media-outer-v1"
MEDIA_OUTER_BUDGET = 7200
DT_RECIPE_SHA = "0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98"
MEDIA_HELPER_SHA = "53354a2ceb186308c4ae4596f90e6ab8a47e6d8621c2916ba57bc1ea6ec90efa"
WHITELIST_SHA = "05ba45b3633167f7f02b760587123cb6550a472ab79801effe12cd48b59d0352"
ARCHIVE_HELPER_SHA = "f3396fc9806cbf637025e03055ed75d613fdf24b91437fa300610ac99f6162a5"
BOOTSTRAP_WORK = Path("/work/continue-91bf-linux/early-suppliers-display01")
BOOTSTRAP_SHA = "7e77943cf5593954552b0c694b1e6cb6197634bbe15c11d74aecc96aa8ad0bb5"
SUPPLIER_RECIPE_SHA = "33503b8474fb580d7c3148d835351ad5ec72e0b1e6cdbd736b988c554c1333c9"
RUNTIME_DTB_ID = {"bytes": 127416, "sha256": "80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476"}
DT_RECEIPT_SHA = "0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db"
ROOT_BASE_SHA = "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21"
BUILD_PREFIX = "modules/lib/modules/" + RELEASE + "/"
PREFIX = "usr/lib/modules/" + RELEASE + "/"
META = "usr/share/tb371fc/" + RELEASE + "/"
KBUILD_METADATA = frozenset(("modules.builtin", "modules.builtin.modinfo", "modules.order"))
PHASES = ("target-ldconfig", "root-depmod", "initramfs-depmod", "pack-early",
          "pack-main", "gzip-new-main", "source-inodes", "source-context-bytes",
          "copy-root-image", "write-owned-root-image", "readback-owned-root-image",
          "root-fsck", "root-label")
REQUIRED_KERNEL_ARGUMENTS = ["rdinit=/init.tmpfs", "rd.tb371fc.tmpfs-root=1",
                            "rd.tb371fc.early-selinux=1", "module.sig_enforce=1", "enforcing=1"]

def digest(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value),
            "explicit lowercase SHA256 required")
    return value

def payload_id(value):
    require(isinstance(value, dict) and type(value.get("bytes")) is int and value["bytes"] >= 0,
            "regular payload identity required")
    return {"bytes": value["bytes"], "sha256": digest(value["sha256"])}

def output_parent(work):
    require(work == MEDIA_WORK and work.parent in OUTPUT_PARENTS,
            "the dedicated continuation media namespace is required")
    return work.parent

def output_location(work):
    canonical_dir(output_parent(work))
    require(not os.path.lexists(work), "fresh ordinary media output required")
    require(re.fullmatch(r"/[A-Za-z0-9_./+@,-]+", str(work))
            and str(work) == str(Path(os.path.normpath(work))), "safe canonical media path required")

def load_pinned(path, wanted, name):
    pin(path, wanted)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pin(path, wanted)
    return module

class MediaRunner(Runner):
    """File-output runner with the same immediate child-ownership guarantee."""
    def __init__(self, work, record, echo=True):
        super().__init__(work, record, {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
              "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1"}, echo)
        self.index = 0

    def checkpoint(self):
        save(self.work / "media-result.json", self.record)

    def check(self):
        super().check()
        require(shutil.disk_usage(self.work).free >= 5 * 1024**3,
                "five GiB free-space floor reached")

    def run(self, name, argv, *, input_data=None, env=None, timeout=1800, cwd=None,
            stdout_path=None, read_output=True, output_limit=64 * 1024**2):
        self.check()
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "unsafe phase name")
        require(isinstance(argv, (list, tuple)) and argv and all("\0" not in str(x) for x in argv),
                "explicit command argv required")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0
                and type(output_limit) is int and 0 < output_limit <= 256 * 1024**2,
                "positive finite command limits required")
        require(input_data is None or (isinstance(input_data, bytes) and len(input_data) <= 4 * 1024**2),
                "bounded byte input required")
        require(not any(old["name"] == name for old in self.record["commands"]), "duplicate phase")
        self.index += 1
        stem = "%03d-%s" % (self.index, name)
        stdout_path = Path(stdout_path) if stdout_path is not None else self.work / (stem + ".stdout")
        stderr_path = self.work / (stem + ".stderr")
        require(stdout_path.parent == self.work and stdout_path != stderr_path
                and not os.path.lexists(stdout_path), "fresh command output inside work required")
        row = {"name": name, "argv": list(map(str, argv)), "started_utc": utc(),
               "timeout_seconds": timeout, "stdout_limit_bytes": output_limit,
               "stderr_limit_bytes": 64 * 1024**2, "child_started": False,
               "child_reaped": False, "exit_code": None}
        self.record["commands"].append(row)
        self.checkpoint()
        proc = None
        try:
            with ExitStack() as stack:
                input_stream = subprocess.DEVNULL
                if input_data is not None:
                    input_path = self.work / (stem + ".stdin")
                    with input_path.open("xb") as stream:
                        stream.write(input_data)
                    input_stream = stack.enter_context(input_path.open("rb"))
                    row["stdin"] = {"path": str(input_path), **identity(input_path)}
                out = stack.enter_context(stdout_path.open("xb"))
                err = stack.enter_context(stderr_path.open("xb"))
                child_env = dict(self.env)
                # The pinned depmod helper supplies these target-tool settings.
                # Do not inherit arbitrary GZIP, LD_PRELOAD or shell options.
                if env is not None:
                    for key in ("LD_LIBRARY_PATH", "SYSTEMD_OFFLINE", "TMPDIR"):
                        if key in env:
                            child_env[key] = env[key]
                proc = subprocess.Popen(row["argv"], stdin=input_stream, stdout=out, stderr=err,
                            cwd=cwd if cwd is not None else self.work, env=child_env, start_new_session=True)
                try:
                    # Every operation after successful Popen is owned, including
                    # an ENOSPC while first publishing the PID.
                    row.update(pid=proc.pid, child_started=True)
                    self.checkpoint()
                    deadline = time.monotonic() + timeout
                    def limits():
                        self.check()
                        require(stdout_path.stat().st_size <= output_limit
                                and stderr_path.stat().st_size <= row["stderr_limit_bytes"],
                                "command output limit reached")
                    while proc.poll() is None:
                        limits()
                        if time.monotonic() >= deadline:
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(.2, max(.001, deadline-time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                    proc.wait()
                    limits()  # Include a child that exits before the first poll.
                except BaseException:
                    row["termination_requested"] = True
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        row["kill_required"] = True
                    # A descendant may survive after the direct child exited.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
                    raise
                finally:
                    if proc.returncode is not None:
                        row.update(exit_code=proc.returncode, child_reaped=True)
            require(proc.returncode == 0, "command failed: " + name)
        except BaseException as error:
            row["error"] = repr(error)
            raise
        finally:
            row["finished_utc"] = utc()
            for key, path in (("stdout", stdout_path), ("stderr", stderr_path)):
                if path.exists():
                    row[key] = {"path": str(path), **identity(path)}
            self.checkpoint()
            if self.echo:
                print(json.dumps(row), flush=True)
        return stdout_path.read_bytes() if read_output else stdout_path

def module_contract(build, contract):
    require(contract.get("release") == RELEASE
            and contract.get("diagnostic_dtb_role") == "diagnostic-only-not-native-board-model",
            "new candidate release/diagnostic DT contract differs")
    expected = build["expected_module_paths"]
    require(len(expected) == 84 and len(set(expected)) == 84 and expected == sorted(expected)
            and expected == contract["relative_modules"], "exact 84-module cohort required")
    names = set(expected) | KBUILD_METADATA
    require(set(contract["files"]) == {BUILD_PREFIX + n for n in names},
            "candidate installed payload namespace differs")
    result = {}
    for name in sorted(names):
        require(name and not Path(name).is_absolute() and ".." not in Path(name).parts
                and (name in KBUILD_METADATA or (name.startswith("kernel/") and name.endswith(".ko"))),
                "unsafe module name")
        value = contract["files"][BUILD_PREFIX + name]
        require(set(value) == {"bytes", "sha256", "mode"} and value["mode"] == 0o600,
                "candidate module/index mode differs")
        actual = payload_id(value)
        wanted = (build["modules"][BUILD_PREFIX + name] if name.endswith(".ko")
                  else build["module_metadata"][name]["installed"])
        require(actual == payload_id(wanted), "module payload not bound to its candidate")
        result[name] = dict(value)
    return result

def qualify_bootstrap(args, helper, manifest, track):
    require(args.bootstrap_work == BOOTSTRAP_WORK
            and args.bootstrap_result_sha256 == BOOTSTRAP_SHA,
            "exact independent bootstrap required")
    track(args.bootstrap_work / "build-result.json", BOOTSTRAP_SHA)
    bootstrap = read_json(args.bootstrap_work / "build-result.json")
    require(bootstrap.get("completed") is True and bootstrap.get("inputs_unchanged") is True
            and bootstrap.get("parent_profile") == "oomd-journal-v1"
            and bootstrap.get("recipe_sha256") == SUPPLIER_RECIPE_SHA
            and bootstrap.get("candidate_policy", {}).get("sha256") == helper.POLICY_SHA,
            "independently compiled early supplier bootstrap required")
    for member, field, filename in (("init", "artifact", "early-init"),
                                    ("init.tmpfs-wait", "waiter", "init.tmpfs-wait")):
        matches = [row for row in manifest["files"] if row[0] == member]
        require(len(matches) == 1, "bootstrap whitelist member differs")
        row = matches[0]
        actual = track(args.bootstrap_work / filename, {"bytes": row[4], "sha256": row[5]})
        require(payload_id(bootstrap[field]) == actual
                and bootstrap[field]["path"] == str(args.bootstrap_work / filename),
                "bootstrap artifact binding differs")
    track(args.bootstrap_work / "early_init.c", bootstrap["derived_source_sha256"])
    track(args.bootstrap_work / "wait_and_exec.c", bootstrap["waiter"]["source_sha256"])
    return bootstrap

def stage_modules(args, helper, manifest, qualified, tree, overlay, runner):
    (overlay / "lib").symlink_to("usr/lib")
    for name, wanted in qualified.items():
        src = args.kernel_work / BUILD_PREFIX / name
        dst = helper.under(overlay, PREFIX + name)
        helper.copy_checked(src, dst, wanted, wanted["mode"])
        if name in KBUILD_METADATA or name in manifest["initrd_module_paths"]:
            helper.copy_checked(dst, helper.under(tree, PREFIX + name), wanted, wanted["mode"])
    modules = {name for name in qualified if name.endswith(".ko")}
    require(len(modules) == 84 and len(manifest["initrd_module_paths"]) == 24
            and len(set(manifest["initrd_module_paths"])) == 24
            and set(manifest["initrd_module_paths"]) <= modules, "module cohort/subset differs")
    helper.depmod(overlay, runner, "root-depmod")
    helper.depmod(tree, runner, "initramfs-depmod")
    for root, wanted_modules in ((overlay, modules), (tree, set(manifest["initrd_module_paths"]))):
        actual = set()
        for path in (root / PREFIX).rglob("*"):
            require(not path.is_symlink() and (path.is_dir() or path.is_file()), "unexpected module member type")
            if path.is_file():
                actual.add(path.relative_to(root / PREFIX).as_posix())
        require(actual == wanted_modules | helper.INDEX_NAMES, "fresh module/index namespace differs")
    # Regeneration must not alter a signed module or any of Kbuild's three inputs.
    for name, wanted in qualified.items():
        pin(overlay / PREFIX / name, payload_id(wanted))
        if name in KBUILD_METADATA or name in manifest["initrd_module_paths"]:
            pin(tree / PREFIX / name, payload_id(wanted))
    for name in ["usr/lib/modules", *helper.module_directories(
            {PREFIX + n for n in manifest["initrd_module_paths"]} | {PREFIX + n for n in helper.INDEX_NAMES})]:
        (tree / name).chmod(0o755)
    for name in helper.INDEX_NAMES:
        (tree / PREFIX / name).chmod(0o600)
    return {name: identity(tree / PREFIX / name) for name in helper.INDEX_NAMES}

def verify_new_archive(helper, archive, parsed, expected, manifest, qualified):
    contract = helper.verify_archive_map(parsed, expected)
    require(contract["paths"] == 574 and contract["regular_files"] == 409,
            "exact independent archive closure differs")
    inventory = archive.supplier_inventory(parsed)
    require(inventory["included_module_count"] == 24, "24-module initramfs inventory required")
    included = {n[len(PREFIX):]: e for n,e in parsed.entries.items() if n.startswith(PREFIX) and n.endswith(".ko")}
    require(set(included) == set(manifest["initrd_module_paths"]), "initramfs module paths differ")
    for name, entry in included.items():
        require(entry["sha256"] == qualified[name]["sha256"]
                and entry["size"] == qualified[name]["bytes"], "archive module is not from new candidate")
    expected_regular = {row[0] for row in manifest["files"]} | {
        PREFIX + name for name in manifest["initrd_module_paths"]} | {PREFIX + name for name in helper.INDEX_NAMES}
    require({n for n,e in parsed.entries.items() if e["kind"] == "regular"} == expected_regular,
            "unknown new archive regular file")
    return contract, inventory

def update_runtime(original, replacements, binding):
    runtime = dict(original)
    require(isinstance(original.get("runtime_files"), dict), "runtime file map required")
    runtime["runtime_files"] = dict(original["runtime_files"])
    for name, value in runtime["runtime_files"].items():
        digest(value)
        if name in replacements:
            runtime["runtime_files"][name] = identity(replacements[name])["sha256"]
    runtime["input_profile"] = PROFILE
    runtime["previous_runtime_acceptance_inherited"] = False
    runtime["hwen_construction"] = binding
    return runtime

def media_binding(build, build_receipt, dt_info, dt_receipt, continuation_outer):
    require(build.get("schema") == "tb371fc-rpmh-hwen-continuation-v1"
            and build["construction_profile"] == PROFILE
            and build.get("complete") is True and build.get("passed") is True
            and payload_id(build["recipe"]) == CANDIDATE_ID
            and payload_id(build["bounded_outer_recipe"]) == CONTINUATION_OUTER_ID
            and dt_info["schema"] == "tb371fc-native-hwen-dtb-v1"
            and payload_id(dt_info["dtb"]) == RUNTIME_DTB_ID,
            "dedicated HWEN kernel/runtime DT pair required")
    require(set(continuation_outer) == {"path", "bytes", "sha256"}
            and continuation_outer["path"] == str(CONTINUATION_OUTER_RESULT)
            and payload_id(continuation_outer)["bytes"] > 0,
            "completed continuation outer identity required")
    return {"schema": SCHEMA, "kernel_build": build_receipt, "runtime_dt_derivation": dt_receipt,
            "continuation_outer": dict(continuation_outer),
            "continuation_recipe": {"path": str(CANDIDATE_RECIPE), **CANDIDATE_ID},
            "parent_failure": build["parent_failure"],
            "parent_outer_failure": build["parent_outer_failure"],
            "runtime_dtb": RUNTIME_DTB_ID, "source_runtime_dtb": dt_info["base_dtb"],
            "kernel_image": build["artifacts"]["Image"],
            "public_signing_certificate": build["artifacts"]["signing-cert.der"],
            "module_count": 84, "old_native_acceptance_inherited": False,
            "diagnostic_board_dtb_used_as_runtime_input": False}

def update_profile(original, build, bootstrap, binding, runtime_sha):
    profile = dict(original, profile="native-display-hwen-continuation-media-v1", input_profile=PROFILE,
        module_count=84, kernel_image_sha256=build["artifacts"]["Image"]["sha256"],
        kernel_btf_sha256=build["artifacts"]["kernel.btf"]["sha256"],
        kernel_btf_size=build["artifacts"]["kernel.btf"]["bytes"],
        public_signing_certificate_sha256=build["artifacts"]["signing-cert.der"]["sha256"],
        early_bootstrap_sha256=bootstrap["artifact"]["sha256"], early_bootstrap_expected_policy_size=3835480,
        scope="Fresh HWEN continuation media; the failed original build remains failed and prior native acceptance is not inherited",
        historical_other_release_files_outside_contract=True, hwen_construction=binding,
        runtime_board_dtb_sha256=RUNTIME_DTB_ID["sha256"], runtime_manifest_sha256=digest(runtime_sha))
    # The old image contains an unused DT for its historical generic profile.
    # Its filename is not replaced or confused with the new external runtime DT.
    if "board_dtb_sha256" in profile:
        profile["historical_embedded_board_dtb_sha256"] = digest(profile.pop("board_dtb_sha256"))
    for name in ("autofs_module_signature", "staging_receipt_sha256"):
        profile.pop(name, None)
    return profile

def replacement_payloads(args, helper, build, bootstrap, binding, qualified, overlay, initrd):
    replacements = {p.relative_to(overlay).as_posix(): p for p in (overlay / PREFIX).rglob("*") if p.is_file()}
    artifacts = {"Image": "boot/Image-" + RELEASE, "kernel.config": "boot/config-" + RELEASE,
                 "System.map": "boot/System.map-" + RELEASE}
    artifacts.update({n: META + n for n in ("signing-cert.der", "kernel.btf", "Module.symvers", "kernel.release")})
    for name, target in artifacts.items():
        dst = helper.under(overlay, target)
        helper.copy_checked(args.kernel_work / "artifacts" / name, dst, build["artifacts"][name])
        replacements[target] = dst
    for target, source_name in (("research7-build.json","build-result.json"),
            ("module-signatures.json","module-signatures.json"), ("module-abi.json","module-abi.json"),
            ("source-manifest.json","source-inventory.json")):
        src, dst = args.kernel_work / source_name, helper.under(overlay, META + target)
        helper.copy_checked(src, dst, identity(src))
        replacements[META + target] = dst
    sums = "".join(qualified[name]["sha256"] + "  " + name + "\n" for name in sorted(qualified) if name.endswith(".ko"))
    sums_path = helper.under(overlay, META + "modules.SHA256SUMS")
    with sums_path.open("x") as stream:
        stream.write(sums)
    replacements[META + "modules.SHA256SUMS"] = sums_path
    replacements["boot/initramfs-" + RELEASE + ".img"] = initrd
    runtime_name = "usr/share/tb371fc/runtime.json"
    runtime = update_runtime(read_json(helper.ANCESTOR / "runtime.json"), replacements, binding)
    runtime_dst = helper.under(overlay, runtime_name)
    helper.save(runtime_dst, runtime);replacements[runtime_name] = runtime_dst
    profile = update_profile(read_json(helper.ANCESTOR / "system-profile.json"),
                             build,bootstrap,binding,identity(runtime_dst)["sha256"])
    profile_name = "usr/share/tb371fc/system-profile.json"
    dst = helper.under(overlay, profile_name)
    helper.save(dst, profile);replacements[profile_name] = dst
    require(len(replacements) == 113, "exact existing root replacement set required")
    expected = {name: identity(src) for name,src in replacements.items()}
    for name,wanted in qualified.items():
        require(expected[PREFIX + name] == payload_id(wanted), "root module no longer matches new build")
    require(expected[META + "research7-build.json"]["sha256"] == args.build_result_sha256,
            "embedded candidate receipt differs")
    return replacements, expected

def validate_final(record):
    require(record.get("schema")==SCHEMA and record.get("input_profile")==PROFILE,
            "dedicated media receipt schema/profile required")
    binding=record["runtime_dt_binding"]
    require(record["continuation_outer"] == binding["continuation_outer"]
            and record["continuation_recipe"] == binding["continuation_recipe"]
            and record["continuation_recipe"] == {"path": str(CANDIDATE_RECIPE), **CANDIDATE_ID},
            "continuation producer/outer provenance differs")
    require(record["kernel_build"]==binding["kernel_build"]
            and record["runtime_dt_derivation"]==binding["runtime_dt_derivation"]
            and payload_id(record["image"])==payload_id(binding["kernel_image"])
            and record["public_signing_certificate"]==binding["public_signing_certificate"],
            "final media/kernel/public-certificate binding differs")
    require(payload_id(record["rootfs"])["bytes"]==4*1024**3
            and record["rootfs"]["label"]=="tb371fc-r7-f45"
            and payload_id(record["initrd"])["bytes"]>512, "final media dimensions/label differ")
    require([r.get("name") for r in record["commands"]] == list(PHASES)
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0 and "error" not in r
                for r in record["commands"]), "all media phases must actually succeed and be reaped")
    require(record.get("copied_base_verified_before_any_image_write") is True
            and record.get("copied_base_verification") == {"bytes":4*1024**3,"sha256":ROOT_BASE_SHA},
            "fresh root copy not bound to sealed base before write")
    require(record.get("source_inputs_unchanged") is True
            and record.get("kernel_requalified") is True and record.get("runtime_dtb_requalified") is True,
            "final source/kernel/runtime DT binding absent")
    require(record.get("root_module_count") == 84
            and record.get("archive_contract",{}).get("paths") == 574
            and record.get("archive_contract",{}).get("regular_files") == 409
            and record.get("initrd_inventory",{}).get("included_module_count") == 24,
            "new media closure differs")
    require(payload_id(record["dtb"]) == RUNTIME_DTB_ID
            and record["dtb"]["sha256"] != record["runtime_dt_binding"]["source_runtime_dtb"]["sha256"],
            "new runtime DT required")
    for name in ("guest_executed","module_signature_runtime_verified","old_initramfs_archives_read",
                 "private_key_read","old_native_acceptance_inherited",
                 "diagnostic_board_dtb_used_as_runtime_input"):
        require(record.get(name) is False, "unsupported media claim: " + name)


def media_argv(build_receipt_sha):
    """The reviewed producer command, shared by outer admission and export."""
    digest(build_receipt_sha)
    return ["nice", "-n", "10", "ionice", "-c", "2", "-n", "7", "python3", "-B", str(SELF),
            "--repo", str(REPO), "--kernel-work", str(KERNEL_WORK),
            "--build-result-sha256", build_receipt_sha,
            "--dt-work", str(DT_WORK), "--dt-result-sha256", DT_RECEIPT_SHA,
            "--bootstrap-work", str(BOOTSTRAP_WORK), "--bootstrap-result-sha256", BOOTSTRAP_SHA,
            "--work", str(MEDIA_WORK)]

def validate_media_outer(media, outer, media_receipt_id, outer_recipe_id):
    """Admission requires both finished media and its bounded, reaped outer."""
    validate_final(media)
    require(media.get("complete") is True and media.get("passed") is True
            and "error" not in media and media.get("cancelled_signal") is None
            and type(media.get("finished_utc")) is str and bool(media["finished_utc"]),
            "terminal completed media is required")
    require(set(media_receipt_id) == {"path", "bytes", "sha256"}
            and media_receipt_id["path"] == str(MEDIA_WORK / "media-result.json")
            and payload_id(media_receipt_id)["bytes"] > 0,
            "exact continuation media receipt identity required")
    require(set(outer_recipe_id) == {"path", "bytes", "sha256"}
            and outer_recipe_id["path"] == str(MEDIA_OUTER_RECIPE)
            and payload_id(outer_recipe_id)["bytes"] > 0,
            "explicit reviewed media outer recipe identity required")
    require(outer.get("schema") == MEDIA_OUTER_SCHEMA
            and outer.get("complete") is True and outer.get("passed") is True
            and "error" not in outer and outer.get("cancelled_signal") is None
            and type(outer.get("ended_utc")) is str and bool(outer["ended_utc"])
            and outer.get("child_started") is True and outer.get("child_reaped") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"] == 0
            and outer.get("already_reaped_ECHILD") is True
            and outer.get("owned_tree_recovered") is True,
            "completed reaped media outer required")
    tree = outer.get("process_tree", {})
    require(tree.get("backend") == "Linux-subreaper-and-pidfd"
            and tree.get("root_actually_reaped") is True and tree.get("remaining_owned") == []
            and tree.get("signals_to_preexisting_processes") is False
            and outer.get("construction_budget_seconds") == MEDIA_OUTER_BUDGET
            and type(outer.get("elapsed_seconds")) in (int, float)
            and math.isfinite(outer["elapsed_seconds"])
            and 0 <= outer["elapsed_seconds"] < MEDIA_OUTER_BUDGET,
            "media outer ownership or time bound differs")
    require(outer.get("source_before_after_equal") is True
            and type(outer.get("source_before")) is dict and bool(outer["source_before"])
            and outer["source_before"] == outer.get("source_after")
            and outer.get("root_base_metadata_unchanged") is True
            and type(outer.get("root_base_stat_before")) is dict
            and bool(outer["root_base_stat_before"])
            and outer["root_base_stat_before"] == outer.get("root_base_stat_after"),
            "media outer source or sealed-base metadata changed")
    require(outer.get("wrapper_recipe") == outer_recipe_id
            and outer.get("media_receipt_contract_validated") is True
            and outer.get("media_phase_count") == len(PHASES),
            "media outer did not qualify this recipe and complete phase cohort")
    for actual, expected in ((outer.get("media_receipt", {}), media_receipt_id),
                             (outer.get("completed_candidate_receipt", {}), media["kernel_build"]),
                             (outer.get("completed_continuation_outer_receipt", {}), media["continuation_outer"])):
        require(actual.get("path") == expected["path"] and payload_id(actual) == payload_id(expected),
                "media outer paired receipt differs")
    require(outer.get("argv") == media_argv(media["kernel_build"]["sha256"]),
            "media outer ran a different producer command")
    expected_inputs = (outer_recipe_id, {"path": str(SELF), **media["recipe"]},
                       media["kernel_build"], media["continuation_recipe"], media["continuation_outer"])
    for expected in expected_inputs:
        actual = outer["source_before"].get(expected["path"], {})
        require(actual.get("path") == expected["path"] and payload_id(actual) == payload_id(expected),
                "media outer public input identity differs")
    outputs = outer.get("public_outputs", {})
    require(set(outputs) == {"image", "initrd", "rootfs", "dtb"}, "exact four media outputs required")
    for key, actual in outputs.items():
        expected = media[key]
        require(actual.get("path") == expected["path"]
                and payload_id(actual) == payload_id(expected)
                and actual.get("stat") == expected["stat"],
                "media outer output identity/stat differs: " + key)

def build(args):
    canonical_dir(args.repo)
    require(args.repo == REPO and Path(__file__).resolve(strict=True) == SELF,
            "canonical repository and dedicated continuation helper required")
    require(args.kernel_work == KERNEL_WORK and args.dt_work == DT_WORK,
            "fixed continuation kernel and qualified runtime DT are required")
    for path in (args.kernel_work, args.dt_work, args.bootstrap_work):
        canonical_dir(path)
    digest(args.build_result_sha256);digest(args.dt_result_sha256);digest(args.bootstrap_result_sha256)
    require(args.dt_result_sha256 == DT_RECEIPT_SHA, "the independently reviewed runtime DT result is required")
    output_location(args.work)
    require(shutil.disk_usage(args.work.parent).free >= 8 * 1024**3, "eight GiB construction space required")
    os.umask(0o077)
    args.work.mkdir(mode=0o700)
    record = {"schema":SCHEMA,"input_profile":PROFILE,"complete":False,"passed":False,
        "started_utc":utc(),"commands":[],"required_kernel_arguments":REQUIRED_KERNEL_ARGUMENTS,
        "guest_executed":False,"module_signature_runtime_verified":False,
        "old_initramfs_archives_read":False,"private_key_read":False,
        "old_native_acceptance_inherited":False,"diagnostic_board_dtb_used_as_runtime_input":False,
        "historical_other_release_files_outside_contract":True}
    started=time.monotonic();runner=MediaRunner(args.work,record);runner.install()
    tracked={}
    def track(path,wanted=None):
        require(path.resolve(strict=True)==path, "canonical public input required")
        actual=pin(path,wanted) if wanted is not None else identity(path)
        value={"identity":actual,"stat":stamp(path)}
        if str(path) in tracked:
            require(tracked[str(path)]==value, "public input changed during preparation")
        tracked[str(path)]=value
        return actual
    try:
        record["recipe"]=track(Path(__file__))
        for name,wanted in (
            ("hwen_recipe_support.py",SUPPORT_SHA),
            ("derive_native_hwen_dtb.py",DT_RECIPE_SHA),("build_native_display_media.py",MEDIA_HELPER_SHA),
            ("native-display-initramfs-sources.json",WHITELIST_SHA),
            ("derive_early_suppliers_initrd.py",ARCHIVE_HELPER_SHA),
            ("build_early_suppliers.py",SUPPLIER_RECIPE_SHA)):
            track(HERE/name,wanted)
        track(CANDIDATE_RECIPE,CANDIDATE_ID)
        track(CONTINUATION_OUTER_RECIPE,CONTINUATION_OUTER_ID)
        candidate=load_pinned(CANDIDATE_RECIPE,CANDIDATE_SHA,"hwen_continuation_media_candidate")
        dt=load_pinned(HERE/"derive_native_hwen_dtb.py",DT_RECIPE_SHA,"hwen_media_runtime_dt")
        helper=load_pinned(HERE/"build_native_display_media.py",MEDIA_HELPER_SHA,"hwen_media_source_algorithms")
        archive=load_pinned(HERE/"derive_early_suppliers_initrd.py",ARCHIVE_HELPER_SHA,"hwen_media_new_archive_only")
        track(args.repo/archive.LEGACY_PATH,archive.LEGACY_SHA)
        require(helper.RELEASE==RELEASE and helper.PREFIX==PREFIX and helper.HISTORICAL_ROOT_SHA==ROOT_BASE_SHA,
                "pinned source helper contract differs")
        record["support_recipe"]=identity(HERE/"hwen_recipe_support.py")
        record["source_algorithms"]=identity(HERE/"build_native_display_media.py")
        record["source_whitelist"]=identity(HERE/"native-display-initramfs-sources.json")
        build_info,contract=candidate.qualify_candidate(args.repo,args.kernel_work,args.build_result_sha256)
        qualified=module_contract(build_info,contract)
        track(CONTINUATION_OUTER_RESULT,payload_id(contract["continuation_outer"]))
        record["continuation_outer"]=dict(contract["continuation_outer"])
        record["continuation_recipe"]={"path":str(CANDIDATE_RECIPE),**CANDIDATE_ID}
        dt_info,runtime_dtb=dt.qualify_runtime_dtb(args.repo,args.dt_work,args.dt_result_sha256)
        pin(runtime_dtb,RUNTIME_DTB_ID)
        build_receipt={"path":str(args.kernel_work/"build-result.json"),
                       **track(args.kernel_work/"build-result.json",args.build_result_sha256)}
        dt_receipt={"path":str(args.dt_work/"dt-result.json"),
                    **track(args.dt_work/"dt-result.json",args.dt_result_sha256)}
        record["kernel_build"]=build_receipt;record["runtime_dt_derivation"]=dt_receipt
        binding=media_binding(build_info,build_receipt,dt_info,dt_receipt,contract["continuation_outer"])
        record["runtime_dt_binding"]=binding
        track(runtime_dtb,RUNTIME_DTB_ID)
        track(dt.BASE_DTB,dt.BASE_ID)
        manifest=read_json(HERE/"native-display-initramfs-sources.json")
        track(helper.FEDORA.parent/"fedora-system-integration.json",manifest["fedora_source_receipt"])
        for name,wanted in manifest["historical_layout_receipts"].items():
            helper.relative(name)
            track(helper.ANCESTOR/name,wanted)  # JSON only; no referenced archive is opened.
        bootstrap=qualify_bootstrap(args,helper,manifest,track)
        record["bootstrap_build"]={"path":str(args.bootstrap_work/"build-result.json"),
                                  **identity(args.bootstrap_work/"build-result.json")}
        track(helper.POLICY,helper.POLICY_SHA)
        track(helper.PROOT,"313e45ea76e65687f543c18d873216310969ec204390e2d817bec263d7b3168f")
        track(helper.QEMU,"73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943")
        roots={"fedora":helper.FEDORA,"repo":args.repo,"bootstrap":args.bootstrap_work}
        for name,mode,kind,original,size,sha in manifest["files"]:
            if kind in ("literal","cache"):
                continue
            src=helper.POLICY if kind=="policy" else helper.source(roots[kind],original)
            track(src,{"bytes":size,"sha256":sha})
        save(args.work/"public-inputs-before.json",tracked)
        runner.checkpoint()
        tree=helper.prepare_initramfs(args,manifest,bootstrap,runner,args.work)
        overlay=args.work/"root-replacements";overlay.mkdir()
        indexes=stage_modules(args,helper,manifest,qualified,tree,overlay,runner)
        expected=helper.expected_archive_map(manifest,qualified,indexes)
        initrd,parsed=helper.pack(tree,args.work,runner,archive)
        record["archive_contract"],record["initrd_inventory"]=verify_new_archive(
            helper,archive,parsed,expected,manifest,qualified)
        replacements,expected_payloads=replacement_payloads(
            args,helper,build_info,bootstrap,binding,qualified,overlay,initrd)
        image=helper.replace_image(args.work,overlay,replacements,expected_payloads,runner,record)
        require(candidate.qualify_candidate(args.repo,args.kernel_work,args.build_result_sha256)==(build_info,contract),
                "continuation kernel or completed outer contract changed during media construction")
        record["kernel_requalified"]=True
        require(dt.qualify_runtime_dtb(args.repo,args.dt_work,args.dt_result_sha256)==(dt_info,runtime_dtb),
                "runtime DT contract changed during media construction")
        record["runtime_dtb_requalified"]=True
        after={}
        for name,wanted in tracked.items():
            runner.check()
            path=Path(name)
            after[name]={"identity":identity(path),"stat":stamp(path)}
            require(after[name]==wanted,"public source input changed: "+name)
        save(args.work/"public-inputs-after.json",after)
        record["public_inputs"]={"count":len(tracked),
            "before":identity(args.work/"public-inputs-before.json"),
            "after":identity(args.work/"public-inputs-after.json")}
        record["source_inputs_unchanged"]=True
        record.update(image={"path":str(args.kernel_work/"artifacts/Image"),
                             **build_info["artifacts"]["Image"],"stat":stamp(args.kernel_work/"artifacts/Image")},
            initrd={"path":str(initrd),**identity(initrd),"stat":stamp(initrd)},
            rootfs={"path":str(image),**identity(image),"stat":stamp(image),"label":"tb371fc-r7-f45"},
            dtb={"path":str(runtime_dtb),**RUNTIME_DTB_ID,"stat":stamp(runtime_dtb)},
            public_signing_certificate=build_info["artifacts"]["signing-cert.der"],
            root_module_count=84,policy_sha256=helper.POLICY_SHA,
            original_runtime_dtb_unchanged=True,runtime_dtb_is_new_hwen_derivative=True)
        validate_final(record);runner.check()
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
        raise
    finally:
        record.update(finished_utc=utc(),elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        runner.close()
        save(args.work/"media-result.json",record)
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=REPO)
    parser.add_argument("--kernel-work",type=Path,required=True)
    parser.add_argument("--build-result-sha256",required=True)
    parser.add_argument("--dt-work",type=Path,required=True)
    parser.add_argument("--dt-result-sha256",required=True)
    parser.add_argument("--bootstrap-work",type=Path,default=BOOTSTRAP_WORK)
    parser.add_argument("--bootstrap-result-sha256",default=BOOTSTRAP_SHA)
    parser.add_argument("--work",type=Path,required=True)
    build(parser.parse_args())
if __name__=="__main__":
    main()
