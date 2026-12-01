#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Construct media from the fresh SSD kernel and its new signed module cohort.

This is a new receipt contract. Historical candidate/rootfs allowlists are not
changed or used to admit the HWEN build. Only independently sourced initramfs
payloads and a fresh, byte-bound copy of the sealed labelled ext4 are used.
No existing initramfs archive, private signing key, mounted filesystem or VM is
read or launched by this recipe.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
from contextlib import ExitStack
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import sys
import subprocess
import time
from hwen_recipe_support import (Runner, canonical_dir, identity, pin, read_json,
                                 require, save, stamp, utc)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SCHEMA = "tb371fc-native-display-fresh-hwen-media-v2"
PROFILE = "r7-native-display-hwen-fresh-ssd-v2"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
OUTPUT_PARENTS = frozenset((Path("/build-hwen-ssd-91bf"),))
FRESH_CONTROL = Path("/build-hwen-ssd-91bf/control-source02-1c9330")
FRESH_QUALIFIER = FRESH_CONTROL / "build_fresh_kernel.py"
FRESH_KERNEL_WORK = FRESH_CONTROL.parent / "kernel-build02-1c9330"
FRESH_TEMPLATE_SHA = "d1c9a45a281075b7b3ae1e502cebe76c56cfc1150cc854df3c515b52bb38c564"
FRESH_QUALIFICATION_SCHEMA = "tb371fc-hwen-fresh-ssd-kernel-qualification-v2"
FRESH_SOURCE_ID = {"bytes": 17407395, "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
FRESH_BASELINE_ID = {"bytes": 17407164, "sha256": "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"}
OLD_CERTIFICATES = frozenset((
    "8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893",
    "738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d",
))
DT_RECIPE_SHA = "0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
MEDIA_HELPER_SHA = "53354a2ceb186308c4ae4596f90e6ab8a47e6d8621c2916ba57bc1ea6ec90efa"
WHITELIST_SHA = "05ba45b3633167f7f02b760587123cb6550a472ab79801effe12cd48b59d0352"
ARCHIVE_HELPER_SHA = "f3396fc9806cbf637025e03055ed75d613fdf24b91437fa300610ac99f6162a5"
BOOTSTRAP_WORK = Path("/work/continue-91bf-linux/early-suppliers-display01")
BOOTSTRAP_SHA = "7e77943cf5593954552b0c694b1e6cb6197634bbe15c11d74aecc96aa8ad0bb5"
SUPPLIER_RECIPE_SHA = "33503b8474fb580d7c3148d835351ad5ec72e0b1e6cdbd736b988c554c1333c9"
RUNTIME_DTB_ID = {"bytes": 127416, "sha256": "80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476"}
DT_RECEIPT_SHA = "0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db"
ROOT_BASE_SHA = "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21"
BUILD_PREFIX = "staging/lib/modules/" + RELEASE + "/"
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
    require(work.is_absolute() and work.parent in OUTPUT_PARENTS
            and work.name.startswith("native-display-fresh-hwen-media-v2-"),
            "fresh-generation media must be directly under /build-hwen-ssd-91bf")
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

def validate_fresh_template(raw):
    """Only the two reviewed input bindings may differ from source05."""
    text = raw.decode("utf-8")
    for name in ("REVIEWED_OUTER_SHA", "REVIEWED_INPUT_BINDING_SHA"):
        pattern = r"(?m)^" + name + r" = (.+)$"
        matches = list(re.finditer(pattern, text))
        require(len(matches) == 1, "fresh qualifier binding assignment differs")
        digest(ast.literal_eval(matches[0].group(1)))
        text = re.sub(pattern, name + " = None", text)
    require(hashlib.sha256(text.encode()).hexdigest() == FRESH_TEMPLATE_SHA,
            "fresh qualifier differs beyond the two reviewed bindings")


def load_fresh_candidate(args, track):
    require(args.kernel_work == FRESH_KERNEL_WORK, "exact fresh SSD kernel output required")
    digest(args.fresh_producer_sha256)
    require(FRESH_QUALIFIER.resolve(strict=True) == FRESH_QUALIFIER,
            "canonical fresh qualifier required")
    track(FRESH_QUALIFIER, args.fresh_producer_sha256)
    raw = FRESH_QUALIFIER.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == args.fresh_producer_sha256,
            "fresh qualifier changed during admission")
    validate_fresh_template(raw)
    previous_path = list(sys.path)
    try:
        sys.path.insert(0, str(FRESH_CONTROL))
        candidate = load_pinned(FRESH_QUALIFIER, args.fresh_producer_sha256,
                                "fresh_hwen_media_candidate")
    finally:
        sys.path[:] = previous_path
    require(candidate.WORK == FRESH_KERNEL_WORK and candidate.PROFILE == PROFILE
            and candidate.PREFIX == BUILD_PREFIX,
            "fresh qualifier namespace differs")
    return candidate


def validate_fresh_qualification(build, contract):
    require(build.get("schema") == "tb371fc-hwen-fresh-ssd-kernel-v2"
            and build.get("construction_profile") == PROFILE
            and build.get("complete") is True and build.get("passed") is True
            and build.get("kernel_release") == RELEASE
            and build.get("diagnostic_dtb_role") == "diagnostic-only-not-native-board-model",
            "completed fresh SSD kernel required")
    require(contract.get("schema") == FRESH_QUALIFICATION_SCHEMA
            and contract.get("current_public_payload_hashes_reverified") is True
            and contract.get("compatible_with_old_media_allowlists") is False
            and contract.get("module_count") == build.get("module_count") == 84,
            "actual fresh-generation qualification required")
    require(contract.get("source_inventory") == FRESH_SOURCE_ID
            and contract.get("baseline_inventory") == FRESH_BASELINE_ID
            and build.get("source_inventory") == FRESH_SOURCE_ID
            and build.get("final_source_inventory") == FRESH_SOURCE_ID
            and build.get("baseline_source_inventory") == FRESH_BASELINE_ID
            and build.get("retained_source_inventory") == FRESH_BASELINE_ID,
            "fresh source ancestry differs")
    require(contract.get("artifacts") == build.get("artifacts")
            and contract.get("module_payloads") == build.get("modules")
            and contract.get("signature_result") == build.get("offline_signature_result")
            and contract.get("abi_result") == build.get("offline_abi_result"),
            "fresh artifact/signature/ABI receipts do not describe one cohort")
    cert = payload_id(build["artifacts"]["signing-cert.der"])
    require(cert["bytes"] > 0 and cert["sha256"] not in OLD_CERTIFICATES
            and contract.get("public_certificate") == cert
            and build.get("new_signing_certificate") == cert
            and build.get("public_certificate_found_in_image") is True,
            "fresh public certificate and Image binding differs")
    for name in ("private_key_read", "guest_executed", "runtime_signature_enforcement_verified"):
        require(contract.get(name) is False and build.get(name) is False,
                "unsupported fresh-kernel claim: " + name)
    return cert


def module_contract(build, contract, kernel_work):
    validate_fresh_qualification(build, contract)
    expected = build["expected_module_paths"]
    require(len(expected) == 84 and len(set(expected)) == 84 and expected == sorted(expected)
            and set(build["modules"]) == {BUILD_PREFIX + n for n in expected},
            "exact fresh staging module cohort required")
    result = {}
    for name in sorted(set(expected) | KBUILD_METADATA):
        require(name and not Path(name).is_absolute() and ".." not in Path(name).parts
                and (name in KBUILD_METADATA or (name.startswith("kernel/") and name.endswith(".ko"))),
                "unsafe module name")
        wanted = payload_id(build["modules"][BUILD_PREFIX + name] if name.endswith(".ko")
                            else build["module_metadata"][name]["installed"])
        if name in KBUILD_METADATA:
            require(wanted == payload_id(build["artifacts"][name]),
                    "fresh installed metadata differs from its artifact")
        path = kernel_work / BUILD_PREFIX / name
        info = path.lstat()
        require(path.resolve(strict=True) == path and stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1, "ordinary fresh staging file required")
        pin(path, wanted)
        # New media uses explicit private staging modes; input bytes stay signed.
        result[name] = dict(wanted, mode=0o600)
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

def media_binding(build, build_receipt, dt_info, dt_receipt):
    require(build["construction_profile"] == PROFILE
            and dt_info["schema"] == "tb371fc-native-hwen-dtb-v1"
            and payload_id(dt_info["dtb"]) == RUNTIME_DTB_ID,
            "dedicated HWEN kernel/runtime DT pair required")
    return {"schema": SCHEMA, "kernel_build": build_receipt, "runtime_dt_derivation": dt_receipt,
            "runtime_dtb": RUNTIME_DTB_ID, "source_runtime_dtb": dt_info["base_dtb"],
            "kernel_image": build["artifacts"]["Image"],
            "public_signing_certificate": build["artifacts"]["signing-cert.der"],
            "module_count": 84, "old_native_acceptance_inherited": False,
            "diagnostic_board_dtb_used_as_runtime_input": False,
            "kernel_construction_profile": PROFILE,
            "kernel_source_inventory": FRESH_SOURCE_ID,
            "baseline_source_inventory": FRESH_BASELINE_ID,
            "installed_module_prefix": BUILD_PREFIX}

def update_profile(original, build, bootstrap, binding, runtime_sha):
    profile = dict(original, profile="native-display-fresh-hwen-media-v2", input_profile=PROFILE,
        module_count=84, kernel_image_sha256=build["artifacts"]["Image"]["sha256"],
        kernel_btf_sha256=build["artifacts"]["kernel.btf"]["sha256"],
        kernel_btf_size=build["artifacts"]["kernel.btf"]["bytes"],
        public_signing_certificate_sha256=build["artifacts"]["signing-cert.der"]["sha256"],
        early_bootstrap_sha256=bootstrap["artifact"]["sha256"], early_bootstrap_expected_policy_size=3835480,
        scope="Fresh SSD kernel generation and matching signed modules; prior boot acceptance is not inherited",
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
    qualification=record["fresh_kernel_qualification"]
    require(qualification["schema"]==FRESH_QUALIFICATION_SCHEMA
            and qualification["source_inventory"]==FRESH_SOURCE_ID
            and qualification["baseline_inventory"]==FRESH_BASELINE_ID
            and qualification["public_certificate"]==record["public_signing_certificate"]
            and qualification["build_receipt"]==record["kernel_build"]
            and binding["installed_module_prefix"]==BUILD_PREFIX
            and binding["kernel_construction_profile"]==PROFILE
            and binding["kernel_source_inventory"]==FRESH_SOURCE_ID
            and binding["baseline_source_inventory"]==FRESH_BASELINE_ID,
            "fresh media provenance or signing generation differs")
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

def build(args):
    canonical_dir(args.repo)
    require(args.repo == REPO, "repo must contain this executed dedicated helper")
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
        candidate=load_fresh_candidate(args,track)
        dt=load_pinned(HERE/"derive_native_hwen_dtb.py",DT_RECIPE_SHA,"hwen_media_runtime_dt")
        helper=load_pinned(HERE/"build_native_display_media.py",MEDIA_HELPER_SHA,"hwen_media_source_algorithms")
        archive=load_pinned(HERE/"derive_early_suppliers_initrd.py",ARCHIVE_HELPER_SHA,"hwen_media_new_archive_only")
        track(args.repo/archive.LEGACY_PATH,archive.LEGACY_SHA)
        require(helper.RELEASE==RELEASE and helper.PREFIX==PREFIX and helper.HISTORICAL_ROOT_SHA==ROOT_BASE_SHA,
                "pinned source helper contract differs")
        record["support_recipe"]=identity(HERE/"hwen_recipe_support.py")
        record["source_algorithms"]=identity(HERE/"build_native_display_media.py")
        record["source_whitelist"]=identity(HERE/"native-display-initramfs-sources.json")
        build_info,contract=candidate.qualify_candidate(args.build_result_sha256)
        qualified=module_contract(build_info,contract,args.kernel_work)
        record["fresh_kernel_qualification"]=contract
        dt_info,runtime_dtb=dt.qualify_runtime_dtb(args.repo,args.dt_work,args.dt_result_sha256)
        pin(runtime_dtb,RUNTIME_DTB_ID)
        build_receipt={"path":str(args.kernel_work/"build-result.json"),
                       **track(args.kernel_work/"build-result.json",args.build_result_sha256)}
        dt_receipt={"path":str(args.dt_work/"dt-result.json"),
                    **track(args.dt_work/"dt-result.json",args.dt_result_sha256)}
        record["kernel_build"]=build_receipt;record["runtime_dt_derivation"]=dt_receipt
        binding=media_binding(build_info,build_receipt,dt_info,dt_receipt)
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
        require(candidate.qualify_candidate(args.build_result_sha256)==(build_info,contract),
                "kernel contract changed during media construction")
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
    parser.add_argument("--fresh-producer-sha256",required=True,
                        help="SHA256 of the bound source05 fresh builder; its full qualifier is executed")
    parser.add_argument("--dt-work",type=Path,required=True)
    parser.add_argument("--dt-result-sha256",required=True)
    parser.add_argument("--bootstrap-work",type=Path,default=BOOTSTRAP_WORK)
    parser.add_argument("--bootstrap-result-sha256",default=BOOTSTRAP_SHA)
    parser.add_argument("--work",type=Path,required=True)
    build(parser.parse_args())
if __name__=="__main__":
    main()
