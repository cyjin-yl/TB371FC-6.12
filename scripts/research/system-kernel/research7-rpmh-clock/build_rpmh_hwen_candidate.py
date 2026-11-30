#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh, exact HWEN kernel construction; no old receipt profile is extended."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import time
from hwen_recipe_support import (Runner, canonical_dir, identity, legacy, pin,
                                 read_json, require, save, stamp, utc)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SCHEMA = "tb371fc-rpmh-hwen-candidate-v1"
PROFILE = "r7-native-display-hwen-v1"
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
 "toolchain-clang", "toolchain-ld-lld", "toolchain-pahole", "verify-frozen-source",
 "copy-source", "verify-copied-source", "prepare-hwen-delta", "verify-patched-source",
 "olddefconfig", "kernel-modules", "diagnostic-dtb", "modules-install",
 "module-signatures", "module-abi", "ktz-regulator-import", "extract-kernel-btf",
 "verify-final-source", "verify-retained-source"]
TOOLCHAIN = {"clang": "Debian clang version 19.1.7 (3+b1)",
             "ld.lld": "Debian LLD 19.1.7 (compatible with GNU linkers)", "pahole": "v1.30"}

def output_parent(work):
    require(work.is_absolute() and work.parent in OUTPUT_PARENTS
            and work.name.startswith("r7-rpmh-clock-display-hwen-"),
            "dedicated HWEN output must be directly under /work or /build-hwen-91bf")
    return work.parent

def validate_output_location(work):
    canonical_dir(output_parent(work))
    require(not os.path.lexists(work), "fresh ordinary HWEN output path required")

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

def validate_evidence(record, signatures, abi, *, terminal=True):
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
                    and "error" not in r for r in rows),
            "all owned phases must actually succeed and be reaped")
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

def qualify_candidate(repo, work, receipt_sha):
    """For a future dedicated media constructor; old constructors stay unchanged."""
    canonical_dir(repo); canonical_dir(work)
    pin(work / "build-result.json", receipt_sha)
    record = read_json(work / "build-result.json")
    pin(Path(__file__), record["recipe"])
    pin(HERE / "hwen_recipe_support.py", record["support_recipe"])
    pin(work / "module-signatures.json", record["offline_signature_result"])
    pin(work / "module-abi.json", record["offline_abi_result"])
    pin(work / "expected-module-paths.json", MODULE_PATHS_SHA)
    relative = validate_evidence(record, read_json(work / "module-signatures.json"),
                                 read_json(work / "module-abi.json"))
    inventory = read_json(work / "source-inventory.json")
    pin(work / "source-inventory.json", record["source_inventory"])
    baseline = read_json(work / "baseline-source-inventory.json")
    pin(work / "baseline-source-inventory.json", BASE_INVENTORY_SHA)
    check_inventory_delta(baseline, inventory)
    files = {}
    for name, wanted in record["modules"].items():
        pin(work / name, wanted)
        files[name] = {**wanted, "mode": stat.S_IMODE((work / name).lstat().st_mode)}
    actual = sorted(str(p.relative_to(work / PREFIX)) for p in (work / PREFIX).rglob("*.ko"))
    require(actual == relative, "installed module closure changed")
    for name, wanted in record["artifacts"].items():
        pin(work / "artifacts" / name, wanted)
    for name in METADATA:
        path = work / PREFIX / name
        pin(path, record["module_metadata"][name]["installed"])
        files[PREFIX + name] = {**identity(path), "mode": stat.S_IMODE(path.lstat().st_mode)}
    require((work / "artifacts/kernel.release").read_bytes() == (RELEASE + "\n").encode(),
            "release payload differs")
    cert = (work / "artifacts/signing-cert.der").read_bytes()
    require(cert in (work / "artifacts/Image").read_bytes(), "public certificate absent from Image")
    return record, {"release": RELEASE, "files": files, "relative_modules": relative,
                    "diagnostic_dtb_role": record["diagnostic_dtb_role"]}

def build(args):
    repo, baseline, work = args.repo, args.baseline, args.work
    canonical_dir(repo); canonical_dir(baseline); canonical_dir(work.parent)
    require(repo == REPO and baseline == BASE_WORK, "exact repository and frozen ancestor required")
    validate_output_location(work)
    require(os.environ.get("MAKEFLAGS") == "-j2", "two-job admitted environment required")
    require(shutil.disk_usage(work.parent).free >= 12 * 1024**3, "12 GiB free required")
    os.umask(0o077); sys.dont_write_bytecode = True
    work.mkdir(mode=0o700)
    started = time.monotonic()
    record = {"schema": SCHEMA, "construction_profile": PROFILE, "complete": False,
              "passed": False, "started_utc": utc(), "kernel_release": RELEASE,
              "source_inputs_reverified": False, "old_objects_copied": False,
              "old_private_key_copied": False, "private_key_read": False,
              "guest_executed": False, "runtime_signature_enforcement_verified": False,
              "runtime_board_model_dtb_replaced": False,
              "diagnostic_dtb_role": "diagnostic-only-not-native-board-model",
              "commands": [], "inputs": {}}
    # No inherited KBUILD/KCONFIG/INSTALL environment can redirect a fresh build.
    env = {k: os.environ[k] for k in ("HOME", "TMPDIR") if k in os.environ}
    env.update(PATH="/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
               LC_ALL="C", TZ="UTC", PYTHONDONTWRITEBYTECODE="1", MAKEFLAGS="-j2")
    runner = Runner(work, record, env)
    runner.install()
    tracked = {}
    def track(name, path, expected=None):
        value = pin(path, expected) if expected is not None else identity(path)
        tracked[str(path)] = {"identity": value, "stat": stamp(path)}
        record["inputs"][name] = {"path": str(path), **value}
        return value
    try:
        record["recipe"] = track("recipe", Path(__file__))
        support = HERE / "hwen_recipe_support.py"
        record["support_recipe"] = track("support", support)
        old = HERE / "build_rpmh_candidate.py"
        old_api = legacy(old); track("legacy_source_helpers", old, old_api.identity(old)["sha256"])
        prepare = repo / "scripts/research/display/prepare_ktz_hwen.py"
        signature = repo / "scripts/research/display/verify_module_signatures.py"
        abi_tool = HERE / "verify_module_abi.py"
        track("prepare_hwen", prepare, PREPARE_SHA); track("patch", repo / PATCH, PATCH_SHA)
        track("dts", repo / DTS_SOURCE, DTS_ID); track("signature_verifier", signature, SIGNATURE_SHA)
        track("abi_verifier", abi_tool, ABI_SHA)
        record["baseline_build"] = track("baseline_build", baseline / "build-result.json", BASE_RECEIPT_SHA)
        track("baseline_inventory", baseline / "source-inventory.json", BASE_INVENTORY_SHA)
        track("baseline_config", baseline / "out/.config", CONFIG_SHA)
        track("baseline_public_certificate", baseline / "out/certs/signing_key.x509", OLD_CERT_SHA)
        track("baseline_module_paths", baseline / "expected-module-paths.json", MODULE_PATHS_SHA)
        track("hwen_module_paths", HERE / "hwen-module-paths.json", MODULE_PATHS_SHA)
        retained = read_json(baseline / "build-result.json")
        expected_modules = module_paths_from_receipt(retained)
        require(read_json(baseline / "expected-module-paths.json") == expected_modules,
                "baseline module path-set binding differs")
        original = read_json(baseline / "source-inventory.json")
        candidate_inventory = expected_inventory(original)
        record["expected_module_paths"] = expected_modules
        record["public_input_stamps"] = tracked
        versions = {}
        for name in TOOLCHAIN:
            phase = "toolchain-" + name.replace(".", "-")
            log = runner.run(phase, [name, "--version"], timeout=120, limit=65536)
            lines = log.read_text().splitlines()
            require(lines, "empty toolchain version")
            versions[name] = lines[0]
        require(versions == TOOLCHAIN, "toolchain differs")
        record["toolchain"] = versions
        def inventory(phase, source, output):
            runner.run(phase, ["python3", "-B", support, "inventory", "--legacy", old,
                              "--source", source, "--output", output])
            return identity(output)
        record["baseline_source_inventory"] = inventory("verify-frozen-source", baseline / "linux",
                                                        work / "baseline-source-inventory.json")
        require(record["baseline_source_inventory"]["sha256"] == BASE_INVENTORY_SHA,
                "actual frozen source inventory differs")
        target, out = work / "linux", work / "out"
        out.mkdir()
        runner.run("copy-source", ["cp", "-a", "--reflink=auto", "--no-clobber", baseline / "linux", target])
        copied = work / "copied-source-inventory.json"
        require(inventory("verify-copied-source", target, copied)["sha256"] == BASE_INVENTORY_SHA,
                "source copy differs")
        from hwen_recipe_support import isolated_copy
        record["copy_isolation"] = isolated_copy(baseline / "linux", target, original)
        prepared = work / "hwen-delta"
        runner.run("prepare-hwen-delta", ["python3", "-B", prepare, "--repo", repo,
                                         "--kernel-source", target, "--output", prepared], timeout=120)
        preparation = read_json(prepared / "prepare-result.json")
        require(preparation.get("schema") == "tb371fc-backlight-hwen-source-delta-v1"
                and preparation.get("input_files_unchanged") is True
                and preparation.get("replacement_files") == CHANGED
                and preparation.get("dt_entrypoint") == {"path": DTS_REL, **DTS_ID},
                "prepared HWEN source delta differs")
        record["hwen_preparation"] = identity(prepared / "prepare-result.json")
        for rel, wanted in {**CHANGED, DTS_REL: DTS_ID}.items():
            source, dest = prepared / "source-delta" / rel, target / rel
            pin(source, wanted)
            require(dest.parent.resolve(strict=True) == dest.parent, "delta parent aliases")
            if rel in CHANGED:
                before, old_stat = dest.lstat(), (baseline / "linux" / rel).lstat()
                require(stat.S_ISREG(before.st_mode)
                        and (before.st_dev, before.st_ino) != (old_stat.st_dev, old_stat.st_ino),
                        "replacement aliases frozen source")
                with dest.open("wb") as output:
                    output.write(source.read_bytes())
            else:
                with dest.open("xb") as output:
                    output.write(source.read_bytes())
                dest.chmod(0o644)
            pin(dest, wanted)
        record["source_inventory"] = inventory("verify-patched-source", target, work / "source-inventory.json")
        require(read_json(work / "source-inventory.json") == candidate_inventory, "patched inventory differs")
        record["candidate_source_delta"] = check_inventory_delta(original, candidate_inventory)
        config = (baseline / "out/.config").read_bytes()
        with (out / ".config").open("xb") as stream:
            stream.write(config)
        argv = ["make", "-C", target, "O=" + str(out), "KCONFIG_CONFIG=.config",
                "ARCH=arm64", "LLVM=1", "CC=clang --sysroot=/work/research5-services/target-sysroot"]
        runner.run("olddefconfig", argv + ["olddefconfig"])
        require((out / ".config").read_bytes() == config, "olddefconfig changed exact config")
        record["candidate_config"] = identity(out / ".config")
        save(work / "configuration.json", {"schema": "tb371fc-hwen-config-v1", "passed": True,
              "config": record["candidate_config"], "exact_changes": [], "release": RELEASE})
        runner.run("kernel-modules", argv + ["Image", "modules"])
        new_cert = out / "certs/signing_key.x509"
        record["new_signing_certificate"] = identity(new_cert)
        require(record["new_signing_certificate"]["sha256"] != OLD_CERT_SHA, "old signing certificate reused")
        require(new_cert.read_bytes() in (out / "arch/arm64/boot/Image").read_bytes(),
                "new public certificate absent from Image")
        record["public_certificate_found_in_image"] = True
        runner.run("diagnostic-dtb", argv + [DTB_TARGET])
        pin(out / "arch/arm64/boot/dts" / DTB_TARGET, DTB_ID)
        require((out / ".config").read_bytes() == config
                and (out / "include/config/kernel.release").read_bytes() == (RELEASE + "\n").encode(),
                "built config/release differs")
        runner.run("modules-install", argv + ["INSTALL_MOD_PATH=" + str(work / "modules"),
                                              "INSTALL_MOD_STRIP=1", "modules_install"])
        installed = work / PREFIX
        record["module_metadata"] = {}
        for name in METADATA:
            raw = (out / name).read_bytes()
            wanted = old_api.installed_module_order(raw) if name == "modules.order" else raw
            require((installed / name).read_bytes() == wanted, "installed metadata differs: " + name)
            record["module_metadata"][name] = {"built": identity(out / name),
                 "installed": identity(installed / name),
                 "relationship": "Kbuild kernel-prefix and .o-to-.ko transform" if name == "modules.order" else "byte-identical"}
        require(sorted((installed / "modules.order").read_text().splitlines()) == expected_modules,
                "module order differs")
        require(set(old_api.NATIVE_DISPLAY_BUILTINS) <= set((installed / "modules.builtin").read_text().splitlines()),
                "native display builtins absent")
        runner.run("module-signatures", ["python3", "-B", signature, "--modules", work / "modules",
                   "--certificate", new_cert, "--expected-count", "84", "--output", work / "module-signatures.json"])
        save(work / "expected-module-paths.json", expected_modules)
        runner.run("module-abi", ["python3", "-B", abi_tool, "--modules", installed,
                   "--release", RELEASE, "--symvers", out / "Module.symvers",
                   "--expected-paths", work / "expected-module-paths.json", "--expected-count", "84",
                   "--output", work / "module-abi.json"])
        symbols = runner.run("ktz-regulator-import", ["llvm-nm", "--undefined-only", installed / KTZ_MODULE],
                             timeout=120, limit=65536).read_text()
        require(any(line.split() == ["U", REGULATOR_IMPORT] for line in symbols.splitlines()),
                "new KTZ regulator import missing")
        require(any(line.split()[1:3] == [REGULATOR_IMPORT, "vmlinux"]
                    for line in (out / "Module.symvers").read_text().splitlines()), "kernel regulator export missing")
        record["ktz_regulator_import_verified"] = True
        module_files = sorted(installed.rglob("*.ko"))
        require([str(p.relative_to(installed)) for p in module_files] == expected_modules, "module closure changed")
        record["module_count"] = len(module_files)
        record["modules"] = {str(p.relative_to(work)): identity(p) for p in module_files}
        record["offline_signature_result"] = identity(work / "module-signatures.json")
        record["offline_abi_result"] = identity(work / "module-abi.json")
        artifacts = work / "artifacts"; artifacts.mkdir()
        record["vmlinux"] = identity(out / "vmlinux")
        runner.run("extract-kernel-btf", ["llvm-objcopy", "--dump-section", ".BTF=" + str(artifacts / "kernel.btf"),
                                        out / "vmlinux", "/dev/null"], timeout=120)
        require(identity(out / "vmlinux") == record["vmlinux"] and (artifacts / "kernel.btf").stat().st_size > 24,
                "vmlinux changed or empty BTF")
        outputs = {"Image": out / "arch/arm64/boot/Image",
                   "board.dtb": out / "arch/arm64/boot/dts" / DTB_TARGET,
                   "kernel.config": out / ".config", "kernel.release": out / "include/config/kernel.release",
                   "Module.symvers": out / "Module.symvers", "System.map": out / "System.map",
                   "signing-cert.der": new_cert, **{name: installed / name for name in METADATA}}
        for name, source in outputs.items():
            shutil.copyfile(source, artifacts / name)
        record["artifacts"] = {name: identity(artifacts / name) for name in ARTIFACTS}
        require(inventory("verify-final-source", target, work / "final-source-inventory.json") == record["source_inventory"],
                "Kbuild changed source")
        require(inventory("verify-retained-source", baseline / "linux", work / "retained-source-inventory.json")[
                    "sha256"] == BASE_INVENTORY_SHA, "frozen source changed")
        for name, expected in tracked.items():
            require(stamp(Path(name)) == expected["stat"] and identity(Path(name)) == expected["identity"],
                    "public input changed: " + name)
        record["source_inputs_reverified"] = True
        runner.check()
        validate_evidence(record, read_json(work / "module-signatures.json"),
                          read_json(work / "module-abi.json"), terminal=False)
        record.update(complete=True, passed=True)
    except BaseException as error:
        record.update(complete=False, passed=False, error=repr(error))
        raise
    finally:
        record["finished_utc"] = utc()
        record["elapsed_seconds"] = time.monotonic() - started
        record["cancelled_signal"] = runner.cancelled
        runner.close()
        save(work / "build-result.json", record)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--baseline", type=Path, default=BASE_WORK)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    build(args)
if __name__ == "__main__":
    main()
