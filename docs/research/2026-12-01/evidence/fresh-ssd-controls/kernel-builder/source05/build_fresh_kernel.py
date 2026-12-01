#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh SSD Kbuild. Only Kbuild accesses its newly generated private signing key."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import time

REVIEWED_OUTER_SHA = None
REVIEWED_INPUT_BINDING_SHA = None
PROFILE_SHA = '21a96f1e5addd6c68616a10ad0c1b2659a701c695f8d0c46821aeee6acdbe88d'
RUNTIME_SHA = 'a9d5daac0f682ec463d2d61ebb371dbf16ad277824f9c9f19c209ae73a6a1d42'
CONTROL = Path("/build-hwen-ssd-91bf/control-source02-1c9330")
SELF = CONTROL / "build_fresh_kernel.py"
OUTER = CONTROL / "run_fresh_kernel.py"
sys.dont_write_bytecode = True
if hashlib.sha256((CONTROL/"fresh_profile.py").read_bytes()).hexdigest()!=PROFILE_SHA:
    raise ValueError("fixed fresh profile source differs")
from fresh_profile import *
if public(CONTROL/"kernel_runtime.py",RUNTIME_SHA)["sha256"]!=RUNTIME_SHA:
    raise ValueError("reviewed bounded runtime differs")
public(PATHS["support"],FIXED["support"]); public(PATHS["owned_tree"],FIXED["owned_tree"])
from kernel_runtime import ContinuationRunner, process_identity, publish_producer, validate_pidfd_lifecycle
from hwen_recipe_support import identity, pin, save, utc

CONTROL_NAMES = ("build_fresh_kernel.py","run_fresh_kernel.py","fresh_profile.py",
                 "kernel_runtime.py","kernel_outer_runtime.py","owned_tree.py","hwen_recipe_support.py")

def write_new(path, raw):
    require(type(raw) is bytes,"explicit raw bytes required")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())

def reviewed():
    digest(REVIEWED_OUTER_SHA); digest(REVIEWED_INPUT_BINDING_SHA)

def producer_argv(producer_sha,outer_sha,binding_sha):
    return ["nice","-n","10","ionice","-c","2","-n","7","python3","-B",str(SELF),
            "--producer-sha256",digest(producer_sha),"--outer-sha256",digest(outer_sha),
            "--binding-sha256",digest(binding_sha)]

def control_sources(producer_sha,outer_sha):
    wanted={"build_fresh_kernel.py":digest(producer_sha),"run_fresh_kernel.py":digest(outer_sha),
            "fresh_profile.py":PROFILE_SHA,"kernel_runtime.py":RUNTIME_SHA,
            "owned_tree.py":FIXED["owned_tree"],"hwen_recipe_support.py":FIXED["support"]}
    rows={name:public(CONTROL/name,wanted.get(name),1024**2) for name in CONTROL_NAMES}
    return rows

def admit(args):
    reviewed()
    require(Path(__file__).resolve()==SELF and os.geteuid()==0 and os.getpriority(os.PRIO_PROCESS,0)==10,
            "exact root/nice-10 builder context required")
    require(args.outer_sha256==REVIEWED_OUTER_SHA and args.binding_sha256==REVIEWED_INPUT_BINDING_SHA,
            "explicit reviewed source/input binding required")
    source_id=public(SELF,digest(args.producer_sha256),1024**2)
    outer_id=public(OUTER,digest(args.outer_sha256),1024**2)
    claim,claim_id=read_json(CLAIM,limit=1024**2)
    require(claim.get("schema")=="tb371fc-hwen-fresh-ssd-launch-v2"
            and claim.get("producer")==identifier(source_id) and claim.get("outer")==identifier(outer_id)
            and claim.get("binding_sha256")==args.binding_sha256
            and claim.get("work")==str(WORK) and claim.get("construction_budget_seconds")==TOTAL_SECONDS
            and claim.get("outer_process")==process_identity(os.getppid())
            and type(claim.get("deadline_monotonic_ns")) is int
            and time.monotonic_ns()<claim["deadline_monotonic_ns"]<=time.monotonic_ns()+TOTAL_SECONDS*10**9,
            "owned bounded outer launch claim differs")
    require(all(os.environ.get(k)==str(B/"tmp") for k in ("TMPDIR","TMP","TEMP")),
            "explicit SSD controller temporary root required")
    canonical_dir(B/"tmp")
    require(not os.path.lexists(WORK) and shutil.disk_usage(B).free>=SPACE_FLOOR,
            "fresh work and 12 GiB admission required")
    inputs=Inputs(args.binding_sha256)
    require(claim.get("input_qualification")==inputs.projection(),"outer/producer input qualification mismatch")
    return inputs,claim,claim_id,control_sources(args.producer_sha256,args.outer_sha256)

def build(args):
    inputs,claim,claim_id,controls=admit(args)
    work=WORK
    os.umask(0o077); sys.dont_write_bytecode=True
    work.mkdir(mode=0o700)
    started=time.monotonic()
    record={"schema":SCHEMA,"construction_profile":PROFILE,"complete":False,"passed":False,
            "started_utc":utc(),"kernel_release":RELEASE,"commands":[],
            "recipe":identifier(controls["build_fresh_kernel.py"]),
            "outer_recipe":identifier(controls["run_fresh_kernel.py"]),
            "launch_claim":identifier(claim_id),"control_sources":controls,
            "input_qualification":inputs.projection(),"public_inputs_before":inputs.rows,
            "construction_budget_seconds":TOTAL_SECONDS,"phase_limit_seconds":PHASE_SECONDS,
            "running_disk_floor_bytes":SPACE_FLOOR,"source_inputs_reverified":False,
            "old_objects_copied":False,"old_private_key_copied":False,"private_key_read":False,
            "old_output_cache_reused":False,"full_recompilation_claimed":False,
            "guest_executed":False,"runtime_signature_enforcement_verified":False,
            "runtime_board_model_dtb_replaced":False,"fresh_output_initially_empty":False,
            "diagnostic_dtb_role":"diagnostic-only-not-native-board-model",
            "temporary_environment":{k:str(TMP) for k in ("TMPDIR","TMP","TEMP")},
            "future_guest_command_line_requirement":"module.sig_enforce=1",
            "fresh_signing_key_generated_by_kbuild":False}
    for directory in (OUT,STAGING,TMP):
        directory.mkdir(mode=0o700)
    require(list(OUT.iterdir())==[] and list(STAGING.iterdir())==[],"fresh output is not empty")
    record["fresh_output_initially_empty"]=True
    env={"PATH":PATH_ENV,"LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1","MAKEFLAGS":"-j2",
         **{k:str(TMP) for k in ("TMPDIR","TMP","TEMP")}}
    runner=ContinuationRunner(work,record,env,claim["deadline_monotonic_ns"])
    runner.install()
    try:
        runner.checkpoint()
        support,old=PATHS["support"],PATHS["legacy"]
        signature,abi_tool=PATHS["signature"],PATHS["abi"]
        old_api=load_public("fresh_legacy_algorithms",old,FIXED["legacy"])
        target,out,baseline=SOURCE,OUT,BASELINE
        expected_modules=inputs.paths
        record["expected_module_paths"]=expected_modules
        record["baseline_source_inventory"]=BASE_ID
        raw,_=read_public(PATHS["baseline_inventory"],BASE_ID)
        write_new(work/"baseline-source-inventory.json",raw)
        raw,_=read_public(PATHS["module_paths"],MODULE_PATHS_ID)
        write_new(work/"expected-module-paths.json",raw)
        record["candidate_source_delta"]=sorted([*CHANGED,DTS_REL])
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
        record["source_inventory"]=inventory("verify-current-source",target,work/"source-inventory.json")
        require(record["source_inventory"]==SOURCE_ID,"current source inventory differs")
        config=inputs.config
        with (out / ".config").open("xb") as stream:
            stream.write(config)
        argv = make_argv()
        runner.run("olddefconfig", argv + ["olddefconfig"])
        require((out / ".config").read_bytes() == config, "olddefconfig changed exact config")
        record["candidate_config"] = identity(out / ".config")
        save(work / "configuration.json", {"schema": "tb371fc-hwen-config-v1", "passed": True,
              "config": record["candidate_config"], "exact_changes": [], "release": RELEASE})
        require(not os.path.lexists(out/"certs/signing_key.x509"),"unexpected pre-build public signing certificate")
        runner.run("kernel-modules", argv + ["Image", "modules"])
        new_cert = out / "certs/signing_key.x509"
        record["new_signing_certificate"] = identity(new_cert)
        require(record["new_signing_certificate"]["sha256"] not in OLD_CERTS,"old signing certificate reused")
        record["fresh_signing_key_generated_by_kbuild"]=True
        require(new_cert.read_bytes() in (out / "arch/arm64/boot/Image").read_bytes(),
                "new public certificate absent from Image")
        record["public_certificate_found_in_image"] = True
        runner.run("diagnostic-dtb", argv + [DTB_TARGET])
        pin(out / "arch/arm64/boot/dts" / DTB_TARGET, DTB_ID)
        require((out / ".config").read_bytes() == config
                and (out / "include/config/kernel.release").read_bytes() == (RELEASE + "\n").encode(),
                "built config/release differs")
        runner.run("modules-install", argv + ["INSTALL_MOD_PATH=" + str(work / "staging"),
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
        runner.run("module-signatures", ["python3", "-B", signature, "--modules", work / "staging",
                   "--certificate", new_cert, "--expected-count", "84", "--output", work / "module-signatures.json"])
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
            write_new(artifacts / name,source.read_bytes())
        record["artifacts"] = {name: identity(artifacts / name) for name in ARTIFACTS}
        record["final_source_inventory"]=inventory("verify-final-source",target,work/"final-source-inventory.json")
        record["retained_source_inventory"]=inventory("verify-retained-source",baseline,work/"retained-source-inventory.json")
        require(record["final_source_inventory"]==SOURCE_ID and record["retained_source_inventory"]==BASE_ID,
                "final source or retained baseline changed")
        require(identity(out/".config")==CONFIG_ID and identity(new_cert)==record["new_signing_certificate"]
                and identity(artifacts/"signing-cert.der")==record["new_signing_certificate"],
                "configuration or public certificate changed after verification")
        record["public_certificate_before_and_after_equal"]=True
        inputs.recheck()
        record["public_inputs_after"]=inputs.rows
        for name,before in controls.items():
            require(public(CONTROL/name,before,1024**2)==before,"builder control source changed")
        record["source_inputs_reverified"]=True
        runner.check()
        validate_artifact_evidence(record,json.loads((work/"module-signatures.json").read_text()),
                                  json.loads((work/"module-abi.json").read_text()),terminal=False)
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        published=publish_producer(record,runner,started)
        runner.close()
    print(json.dumps({"complete":record.get("complete"),"passed":record.get("passed"),
                      "receipt_published":published,"work":str(work)}),flush=True)
    return 0 if published and record.get("complete") and record.get("passed") else 1

def validate_outer(record, outer, record_id, claim, claim_id):
    require(outer.get("schema")=="tb371fc-hwen-fresh-ssd-outer-v2"
            and outer.get("complete") is True and outer.get("passed") is True
            and outer.get("cancelled_signal") is None and not outer.get("error")
            and not outer.get("owned_cleanup_error") and outer.get("child_started") is True
            and outer.get("child_reaped") is True and type(outer.get("exit_code")) is int
            and outer["exit_code"]==0 and outer.get("already_reaped_ECHILD") is True
            and outer.get("owned_tree_recovered") is True and not outer.get("termination_requested"),
            "successful bounded outer with actual wait/reap required")
    tree=outer.get("process_tree",{})
    validate_pidfd_lifecycle(tree)
    require(tree.get("remaining_owned")==[] and tree.get("root_actually_reaped") is True,
            "outer owned tree has remaining or unreaped root")
    require(outer.get("construction_budget_seconds")==TOTAL_SECONDS
            and type(outer.get("elapsed_seconds")) in (int,float)
            and 0<=outer["elapsed_seconds"]<TOTAL_SECONDS
            and outer.get("phase_count")==len(EXPECTED_PHASES)
            and outer.get("build_receipt")==record_id
            and outer.get("launch_claim")==claim_id
            and record.get("launch_claim")==claim_id
            and outer.get("input_qualification")==record.get("input_qualification")
            and outer.get("public_inputs_before")==outer.get("public_inputs_after")
            and outer.get("available_inputs_unchanged") is True,
            "joint outer receipt/input qualification differs")
    require(claim.get("schema")=="tb371fc-hwen-fresh-ssd-launch-v2"
            and claim.get("producer")==record.get("recipe")
            and claim.get("outer")==record.get("outer_recipe")==outer.get("recipe")
            and claim.get("input_qualification")==record.get("input_qualification")
            and claim.get("work")==str(WORK)
            and claim.get("construction_budget_seconds")==TOTAL_SECONDS
            and outer.get("argv")==producer_argv(record["recipe"]["sha256"],
                   record["outer_recipe"]["sha256"],REVIEWED_INPUT_BINDING_SHA),
            "launch/producer/outer identities or exact argv differ")
    return {"receipt":record_id,"outer_recipe":record["outer_recipe"],
            "claim":claim_id,"phase_count":len(EXPECTED_PHASES),
            "actual_wait_reap_and_closed_owned_handles":True}

def qualify_candidate(receipt_sha):
    """Reverify current public outputs plus joint bounded outer; no private-key reads."""
    reviewed()
    inputs=Inputs(REVIEWED_INPUT_BINDING_SHA)
    record,record_id=read_json(WORK/"build-result.json",digest(receipt_sha))
    require(record.get("recipe")==identifier(public(SELF,limit=1024**2))
            and record.get("outer_recipe")==identifier(public(OUTER,REVIEWED_OUTER_SHA,1024**2))
            and record.get("input_qualification")==inputs.projection(),
            "current recipe/input qualification differs")
    controls=control_sources(record["recipe"]["sha256"],REVIEWED_OUTER_SHA)
    require(record.get("control_sources")==controls,"exact producer control closure differs")
    signatures,_=read_json(WORK/"module-signatures.json",record["offline_signature_result"])
    abi,_=read_json(WORK/"module-abi.json",record["offline_abi_result"])
    relative=validate_artifact_evidence(record,signatures,abi)
    require(record.get("public_inputs_before")==inputs.rows==record.get("public_inputs_after"),
            "completed build public input stability differs")
    for name,wanted in (("source-inventory.json",SOURCE_ID),("final-source-inventory.json",SOURCE_ID),
                        ("baseline-source-inventory.json",BASE_ID),("retained-source-inventory.json",BASE_ID)):
        public(WORK/name,wanted,32*1024**2)
    public(WORK/"expected-module-paths.json",MODULE_PATHS_ID,65536)
    installed=WORK/PREFIX
    actual=sorted(str(p.relative_to(installed)) for p in installed.rglob("*.ko"))
    require(actual==relative,"current installed module cohort differs")
    for rel,wanted in record["modules"].items():
        public(WORK/rel,wanted)
    for name,wanted in record["artifacts"].items():
        public(WORK/"artifacts"/name,wanted)
    cert=OUT/"certs/signing_key.x509"
    public(cert,record["new_signing_certificate"],1024**2)
    require(cert.read_bytes() in (WORK/"artifacts/Image").read_bytes(),"current Image public cert binding differs")
    public(OUT/".config",CONFIG_ID,1024**2)
    claim,claim_id=read_json(CLAIM,limit=1024**2)
    outer,outer_id=read_json(OUTER_RESULT,limit=32*1024**2)
    joint=validate_outer(record,outer,identifier(record_id),claim,identifier(claim_id))
    inputs.recheck()
    return record,{"schema":"tb371fc-hwen-fresh-ssd-kernel-qualification-v2",
       "build_receipt":identifier(record_id),"bounded_outer":identifier(outer_id),
       "joint":joint,"module_count":84,"module_payloads":record["modules"],
       "public_certificate":record["new_signing_certificate"],"artifacts":record["artifacts"],
       "source_inventory":SOURCE_ID,"baseline_inventory":BASE_ID,
       "signature_result":record["offline_signature_result"],"abi_result":record["offline_abi_result"],
       "source_tool_namespace_qualification":inputs.projection(),
       "current_public_payload_hashes_reverified":True,
       "offline_verifier_commands_reexecuted_by_qualification":False,
       "private_key_read":False,"guest_executed":False,
       "runtime_signature_enforcement_verified":False,
       "compatible_with_old_media_allowlists":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producer-sha256",required=True)
    parser.add_argument("--outer-sha256",required=True)
    parser.add_argument("--binding-sha256",required=True)
    args=parser.parse_args()
    return build(args)

if __name__=="__main__":
    raise SystemExit(main())
