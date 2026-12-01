#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Closed admission for a fresh SSD HWEN build; no old profile is extended."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import sys

B = Path("/build-hwen-ssd-91bf")
CONTROL = B / "control-source02-1c9330"
PUBLIC_CONTROL = B / "control"
WORK = B / "kernel-build02-1c9330"
SOURCE = B / "reconstructed-hwen02-1c9330/linux"
BASELINE = B / "reconstructed-baseline02-1c9330/linux"
OUT = WORK / "out"
STAGING = WORK / "staging"
TMP = WORK / "tmp"
CLAIM = B / "kernel-build02-1c9330-launch.json"
OUTER_RESULT = B / "kernel-build02-1c9330-wrapper-result.json"
OUTER_LOG = B / "kernel-build02-1c9330-wrapper.log"
BINDING = CONTROL / "kernel-inputs.json"
CT_BIND_SOURCE = "/tank/hot/tb371fc-ct102-ssd-20261130-91bf/tb371fc-recovery-ssd-20261130-91bf-02"
SCHEMA = "tb371fc-hwen-fresh-ssd-kernel-v2"
PROFILE = "r7-native-display-hwen-fresh-ssd-v2"
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
TOTAL_SECONDS = 32400
PHASE_SECONDS = 7200
SPACE_FLOOR = 12 * 1024**3
CC_LITERAL = "CC=clang --sysroot=/work/research5-services/target-sysroot"
SYSROOT = Path("/work/research5-services/target-sysroot")
PATH_ENV = "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
STAT_KEYS = ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
ROOT_KEYS = ("st_dev","st_ino","st_mode","st_uid","st_gid")
SOURCE_ID = {"bytes":17407395,"sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
BASE_ID = {"bytes":17407164,"sha256":"e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"}
CONFIG_ID = {"bytes":223595,"sha256":"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"}
MODULE_PATHS_ID = {"bytes":4104,"sha256":"475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"}
CONFIG_SHA = CONFIG_ID["sha256"]
BASE_INVENTORY_SHA = BASE_ID["sha256"]
MODULE_PATHS_SHA = MODULE_PATHS_ID["sha256"]
OLD_CERT_SHA = "8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893"
OLD_CERTS = {OLD_CERT_SHA,"738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d"}
DTS_NAME = "sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"
DTS_REL = "arch/arm64/boot/dts/qcom/" + DTS_NAME
DTB_TARGET = "qcom/" + DTS_NAME[:-4] + ".dtb"
DTS_ID = {"bytes":1492,"sha256":"a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"}
DTB_ID = {"bytes":127320,"sha256":"6739976f03cb2969283f185be821f611c5e6c0714bd1673fd0839374ad68116d"}
CHANGED = {
 "drivers/video/backlight/tb371fc-ktz8866.c":{"bytes":6172,"sha256":"eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"},
 "drivers/video/backlight/Kconfig":{"bytes":14544,"sha256":"c293ee45e23f5d117f457d06d2b99a60772202fbc1d71c98105ec150ecec7f4c"}}
BASE_DRIVER = {"bytes":5311,"sha256":"5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59"}
BASE_KCONFIG = {"bytes":14531,"sha256":"3923e7bb7be44bef64c1eb5241101cf4d7b1dd95710e5c5ee6ea7e59a72df5d6"}
PREFIX = "staging/lib/modules/" + RELEASE + "/"
KTZ_MODULE = "kernel/drivers/video/backlight/tb371fc-ktz8866.ko"
REGULATOR_IMPORT = "devm_regulator_get_enable_optional"
METADATA = ("modules.builtin","modules.builtin.modinfo","modules.order")
ARTIFACTS = {"Image","board.dtb","kernel.config","kernel.release","Module.symvers","System.map","signing-cert.der","kernel.btf",*METADATA}
TOOLCHAIN = {"clang":"Debian clang version 19.1.7 (3+b1)",
 "ld.lld":"Debian LLD 19.1.7 (compatible with GNU linkers)","pahole":"v1.30"}
EXPECTED_PHASES = ["toolchain-clang","toolchain-ld-lld","toolchain-pahole","verify-current-source",
 "olddefconfig","kernel-modules","diagnostic-dtb","modules-install","module-signatures","module-abi",
 "ktz-regulator-import","extract-kernel-btf","verify-final-source","verify-retained-source"]
RESOURCE_POLICY = {"precreate_disk_admission_bytes":32*1024**3,
 "running_disk_floor_bytes":SPACE_FLOOR,"new_container_memory_limit_bytes":12*1024**3,
 "container_memory_limit_is_new_policy":True,"rootfs_read_only":True,"single_writable_bind_target":str(B)}
PATHS = {
 "source_qualifier":CONTROL/"reconstruct_source.py",
 "source_profile":CONTROL/"source_profile.py",
 "source_runtime":CONTROL/"source_runtime.py",
 "source_contract":CONTROL/"source_contract.py",
 "source_outer_runtime":CONTROL/"source_outer_runtime.py",
 "source_outer_qualifier":CONTROL/"run_source_reconstruction.py",
 "tool_qualifier":PUBLIC_CONTROL/"qualify_tools.py",
 "source_receipt":B/"source-reconstruction02-1c9330/result.json",
 "source_outer":B/"source-reconstruction02-1c9330-wrapper-result.json",
 "provision_receipt":PUBLIC_CONTROL/"public-inputs/provision-result.json",
 "tool_receipt":B/"tool-qualification01/result.json",
 "tool_host_receipt":PUBLIC_CONTROL/"public-inputs/tools-host-result.json",
 "source_inventory":B/"source-reconstruction02-1c9330/source-inventory.json",
 "baseline_inventory":B/"source-reconstruction02-1c9330/baseline-source-inventory.json",
 "support":CONTROL/"hwen_recipe_support.py","legacy":CONTROL/"build_rpmh_candidate.py",
 "signature":CONTROL/"verify_module_signatures.py","abi":CONTROL/"verify_module_abi.py",
 "config":CONTROL/"public-inputs/kernel.config","module_paths":CONTROL/"public-inputs/module-paths.json",
 "owned_tree":CONTROL/"owned_tree.py"}
FIXED = {
 "source_inventory":SOURCE_ID,"baseline_inventory":BASE_ID,"config":CONFIG_ID,"module_paths":MODULE_PATHS_ID,
 "support":{"bytes":9459,"sha256":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"},
 "legacy":{"bytes":33925,"sha256":"de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"},
 "signature":{"bytes":13706,"sha256":"8e7fb179b500bf13cfadd3843fdb3104a5740005f1cd394f2be8112732ee0082"},
 "abi":{"bytes":8756,"sha256":"3006bbbe427c512cf118f9fd7ffc9c08ae2957f9f629cab19b6c00a9f0bc7bbb"},
 "owned_tree":{"bytes":13904,"sha256":"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"}}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}",value), "explicit lowercase SHA256 required")
    return value

def payload(value):
    require(type(value) is dict and type(value.get("bytes")) is int and value["bytes"] >= 0,"ordinary payload identity required")
    return {"bytes":value["bytes"],"sha256":digest(value["sha256"])}

def identifier(value):
    require(type(value.get("path")) is str and Path(value["path"]).is_absolute(),"absolute descriptor path required")
    return {"path":value["path"],**payload(value)}

def stamp(path):
    info=Path(path).lstat()
    return {k:getattr(info,k) for k in STAT_KEYS}

def full_stat(value):
    require(type(value) is dict and set(value)==set(STAT_KEYS)
            and all(type(value[k]) is int for k in STAT_KEYS),"exact nine integer stat fields required")
    return value

def canonical_dir(path):
    require(path.is_absolute() and path.resolve(strict=True)==path and stat.S_ISDIR(path.lstat().st_mode),
            "canonical ordinary directory required: "+str(path))
    return path

def public(path, wanted=None, limit=None):
    path=Path(path)
    require(path.is_absolute() and path.resolve(strict=True)==path,"canonical public input required")
    before=stamp(path)
    require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1 and before["st_uid"]==0,
            "root-owned single-link ordinary public file required")
    if limit is not None:
        require(before["st_size"]<=limit,"public file exceeds read limit")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        require({k:getattr(os.fstat(fd),k) for k in STAT_KEYS}==before,"opened public input changed")
        with os.fdopen(fd,"rb",closefd=False) as stream:
            sha=hashlib.file_digest(stream,"sha256").hexdigest()
        require(stamp(path)==before and {k:getattr(os.fstat(fd),k) for k in STAT_KEYS}==before,
                "public input changed while hashing")
    finally:
        os.close(fd)
    row={"path":str(path),"bytes":before["st_size"],"sha256":sha,"stat":before}
    if wanted is not None:
        require(payload(row)==payload(wanted) if type(wanted) is dict else sha==digest(wanted),"public input hash differs")
    return row

def read_public(path,wanted=None,limit=32*1024**2):
    row=public(path,wanted,limit)
    raw=Path(path).read_bytes()
    require(len(raw)==row["bytes"] and hashlib.sha256(raw).hexdigest()==row["sha256"]
            and stamp(path)==row["stat"],"public input changed during read")
    return raw,row

def read_json(path,wanted=None,limit=32*1024**2):
    raw,row=read_public(path,wanted,limit)
    return json.loads(raw),row

def load_public(name,path,wanted):
    before=public(path,wanted,1024**2)
    if name in sys.modules:
        module=sys.modules[name]
        require(Path(module.__file__).resolve()==path and public(path,wanted,1024**2)==before,
                "preloaded public module identity differs")
        return module
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    require(public(path,wanted,1024**2)==before,"qualification source changed during import")
    return module

def check_live_tools(info):
    require(info.get("versions")==TOOLCHAIN,"actual version evidence differs")
    tools=info.get("tools",{})
    require(set(tools)==set(TOOLCHAIN),"exact three current tools required")
    for name,row in tools.items():
        require(row.get("name")==name and row.get("PATH")==PATH_ENV
                and row.get("selected_path")==row.get("requested_path"),"tool selection differs")
        canonical=Path(row["canonical_path"])
        require(canonical.is_absolute() and canonical.resolve(strict=True)==canonical
                and stat.S_ISREG(canonical.lstat().st_mode) and os.access(canonical,os.X_OK)
                and stamp(canonical)==full_stat(row["stat"])
                and payload(row)["bytes"]==row["stat"]["st_size"],"live canonical tool metadata differs")
        current=Path(row["selected_path"])
        for link in row["symlink_chain"]:
            require(str(current)==link["path"] and current.is_symlink()
                    and stamp(current)==full_stat(link["stat"]) and os.readlink(current)==link["target"],
                    "live tool link changed")
            target=Path(link["target"])
            current=target if target.is_absolute() else current.parent/target
        require(current==canonical and Path(row["selected_path"]).resolve(strict=True)==canonical,
                "live tool resolution differs")
    directories=info.get("include_directories",{})
    require(set(directories)=={"main-cc-include","compat-cc-include"},"both compiler lookups required")
    for name,row in directories.items():
        argv=["clang","--sysroot="+str(SYSROOT)]
        if name=="compat-cc-include":
            argv.append("--target=arm-linux-gnueabi")
        argv.append("-print-file-name=include")
        path=Path(row["canonical_path"])
        require(row.get("lookup_argv")==argv and row.get("requested_path")==str(path)
                and row.get("symlink_chain")==[] and canonical_dir(path)==path
                and stamp(path)==full_stat(row["stat"]),"live compiler include directory differs")
    require(info.get("sysroot")=={"path":str(SYSROOT),"absent":True,"alias_created":False}
            and not os.path.lexists(SYSROOT),"old absent sysroot must not be recreated")
    coverage=info.get("source_coverage",{})
    require(coverage.get("source_inventory")==SOURCE_ID and coverage.get("config")==CONFIG_ID
            and coverage.get("image_modules_sysroot_dependency_excluded") is True
            and coverage.get("cc_literal")==CC_LITERAL and coverage.get("old_namespace_recreated") is False,
            "historical source closure does not cover this exact source/config/CC")
    return {"tool_byte_hashes_computed_by_probe":True,
            "live_admission_rehashes_tool_binaries":False,
            "live_full_stat_and_link_chain_rechecked":True,
            "versions_rechecked_by_actual_build_phases":True}

class Inputs:
    def __init__(self,binding_sha):
        digest(binding_sha)
        canonical_dir(B); canonical_dir(CONTROL)
        self.binding,self.binding_id=read_json(BINDING,binding_sha,1024**2)
        b=self.binding
        require(set(b)=={"schema","complete","passed","instance","ssd_root_identity","resource_policy",
                        "inputs","source_qualification","tool_qualification","tool_host_qualification"}
                and b["schema"]=="tb371fc-hwen-fresh-ssd-build-inputs-v2"
                and b["complete"] is True and b["passed"] is True
                and b["resource_policy"]==RESOURCE_POLICY and set(b["inputs"])==set(PATHS),
                "closed fresh SSD input binding required")
        require(set(b["instance"])=={"Id","Pid","StartedAt","Image"}
                and type(b["instance"]["Pid"]) is int and b["instance"]["Pid"]>0
                and re.fullmatch("[0-9a-f]{64}",b["instance"]["Id"])
                and b["instance"]["StartedAt"],"explicit new instance identity required")
        root=stamp(B)
        require(set(b["ssd_root_identity"])==set(ROOT_KEYS)
                and all(type(b["ssd_root_identity"][k]) is int for k in ROOT_KEYS)
                and b["ssd_root_identity"]=={k:root[k] for k in ROOT_KEYS},"SSD root identity differs")
        self.rows={}
        for role,path in PATHS.items():
            wanted=b["inputs"][role]
            require(set(wanted)=={"path","bytes","sha256","stat"} and wanted["path"]==str(path),
                    "foreign/missing public role path: "+role)
            full_stat(wanted["stat"])
            if role in FIXED:
                require(payload(wanted)==FIXED[role],"fixed public role identity differs: "+role)
            row=public(path,wanted,32*1024**2)
            require(row==wanted,"bound public role metadata differs: "+role)
            self.rows[role]=row
        self.provision,_=read_json(PATHS["provision_receipt"],self.rows["provision_receipt"])
        self.tools,_=read_json(PATHS["tool_receipt"],self.rows["tool_receipt"])
        self.tool_host,_=read_json(PATHS["tool_host_receipt"],self.rows["tool_host_receipt"])
        self.source,_=read_json(PATHS["source_receipt"],self.rows["source_receipt"])
        self.source_outer,_=read_json(PATHS["source_outer"],self.rows["source_outer"])
        # Check the complete fixed import closure before either pure qualifier loads.
        self.tool_api=load_public("ssd_tools_qualifier",PATHS["tool_qualifier"],self.rows["tool_qualifier"])
        self.source_api=load_public("ssd_source_qualifier",PATHS["source_qualifier"],self.rows["source_qualifier"])
        provision=self.tool_api.validate_provision(self.provision,self.rows["provision_receipt"])
        self.tool_info=self.tool_api.validate_tools_qualification(self.tools,self.rows["tool_receipt"])
        host_validator=getattr(self.tool_api,"validate_tools_host_qualification",None)
        require(callable(host_validator),"tools host-envelope pure API is not prepared")
        self.tool_host_info=host_validator(self.tool_host,self.tools,
             self.rows["tool_host_receipt"],self.rows["tool_receipt"])
        self.source_info=self.source_api.validate_source_reconstruction(
            self.source,self.source_outer,identifier(self.rows["source_receipt"]))
        require(provision=={"instance":b["instance"],"ssd_root_identity":b["ssd_root_identity"],
                            "resource_policy":RESOURCE_POLICY}
                and self.tool_info==b["tool_qualification"]
                and self.tool_host_info==b["tool_host_qualification"]
                and self.source_info==b["source_qualification"],"joint pure qualification differs")
        for row in (self.source,self.source_outer,self.tool_info,self.source_info,self.tool_host_info):
            require(row.get("instance")==b["instance"],"new source/tools instance mismatch")
        require(self.source_info.get("candidate_source")==str(SOURCE)
                and self.source_info.get("retained_baseline_source")==str(BASELINE)
                and self.source_info.get("source_inventory")==identifier(self.rows["source_inventory"])
                and self.source_info.get("baseline_inventory")==identifier(self.rows["baseline_inventory"])
                and self.source_info.get("provision_receipt")==identifier(self.rows["provision_receipt"])
                and self.source_info.get("tool_qualification")==identifier(self.rows["tool_receipt"])
                and self.source_info.get("tool_host_qualification")==identifier(self.rows["tool_host_receipt"])
                and identifier(self.tool_info.get("provision_receipt"))==identifier(self.rows["provision_receipt"]),
                "fresh source/tool/provision identities do not close")
        mounts=self.tool_host["instance_before"]["Mounts"]
        require(len(mounts)==1 and mounts[0].get("Type")=="bind"
                and mounts[0].get("Source")==CT_BIND_SOURCE and mounts[0].get("Destination")==str(B)
                and mounts[0].get("RW") is True,"actual host qualified SSD bind differs")
        canonical_dir(SOURCE); canonical_dir(BASELINE)
        self.source_stat=full_stat(self.source_info["candidate_root_stat"])
        self.baseline_stat=full_stat(self.source_info["baseline_root_stat"])
        require(stamp(SOURCE)==self.source_stat and stamp(BASELINE)==self.baseline_stat
                and (self.source_stat["st_dev"],self.source_stat["st_ino"])!=
                    (self.baseline_stat["st_dev"],self.baseline_stat["st_ino"]),
                "source roots changed or alias")
        self.source_inventory,_=read_json(PATHS["source_inventory"],SOURCE_ID)
        self.baseline_inventory,_=read_json(PATHS["baseline_inventory"],BASE_ID)
        expected=dict(self.baseline_inventory)
        require(expected.get("drivers/video/backlight/tb371fc-ktz8866.c")==
                {"type":"file","executable":False,**BASE_DRIVER}
                and expected.get("drivers/video/backlight/Kconfig")==
                {"type":"file","executable":False,**BASE_KCONFIG} and DTS_REL not in expected,
                "ancestral three-file delta differs")
        for rel,value in {**CHANGED,DTS_REL:DTS_ID}.items():
            expected[rel]={"type":"file","executable":False,**value}
        require(expected==self.source_inventory,"candidate exceeds exact HWEN source delta")
        self.paths,_=read_json(PATHS["module_paths"],MODULE_PATHS_ID)
        require(type(self.paths) is list and len(self.paths)==len(set(self.paths))==84
                and self.paths==sorted(self.paths)
                and all(type(p) is str and p.startswith("kernel/") and p.endswith(".ko")
                        and ".." not in Path(p).parts for p in self.paths),"84-module cohort differs")
        self.config,_=read_public(PATHS["config"],CONFIG_ID)
        self.live=check_live_tools(self.tool_info)
        self.recheck()

    def recheck(self):
        require(public(BINDING,self.binding_id)==self.binding_id,"input binding changed")
        for role,path in PATHS.items():
            require(public(path,self.rows[role],32*1024**2)==self.rows[role],"public input changed: "+role)
        require(stamp(SOURCE)==self.source_stat and stamp(BASELINE)==self.baseline_stat,"source root metadata changed")
        check_live_tools(self.tool_info)

    def projection(self):
        return {"binding":identifier(self.binding_id),"instance":self.binding["instance"],
                "ssd_root_identity":self.binding["ssd_root_identity"],"resource_policy":RESOURCE_POLICY,
                "inputs":self.rows,"source_qualification":self.source_info,"tool_qualification":self.tool_info,
                "tool_host_qualification":self.tool_host_info,
                "live_metadata":self.live,"current_C1_live_evidence_reused":False}

def make_argv():
    return ["make","-C",str(SOURCE),"O="+str(OUT),"KCONFIG_CONFIG=.config","ARCH=arm64","LLVM=1",CC_LITERAL]

def phase_argv():
    inv=lambda src,dst:["python3","-B",str(PATHS["support"]),"inventory","--legacy",str(PATHS["legacy"]),
                        "--source",str(src),"--output",str(dst)]
    make=make_argv()
    installed=WORK/PREFIX
    return {
      "toolchain-clang":["clang","--version"],"toolchain-ld-lld":["ld.lld","--version"],
      "toolchain-pahole":["pahole","--version"],
      "verify-current-source":inv(SOURCE,WORK/"source-inventory.json"),
      "olddefconfig":make+["olddefconfig"],"kernel-modules":make+["Image","modules"],
      "diagnostic-dtb":make+[DTB_TARGET],
      "modules-install":make+["INSTALL_MOD_PATH="+str(STAGING),"INSTALL_MOD_STRIP=1","modules_install"],
      "module-signatures":["python3","-B",str(PATHS["signature"]),"--modules",str(STAGING),
           "--certificate",str(OUT/"certs/signing_key.x509"),"--expected-count","84",
           "--output",str(WORK/"module-signatures.json")],
      "module-abi":["python3","-B",str(PATHS["abi"]),"--modules",str(installed),
           "--release",RELEASE,"--symvers",str(OUT/"Module.symvers"),
           "--expected-paths",str(WORK/"expected-module-paths.json"),"--expected-count","84",
           "--output",str(WORK/"module-abi.json")],
      "ktz-regulator-import":["llvm-nm","--undefined-only",str(installed/KTZ_MODULE)],
      "extract-kernel-btf":["llvm-objcopy","--dump-section",".BTF="+str(WORK/"artifacts/kernel.btf"),
           str(OUT/"vmlinux"),"/dev/null"],
      "verify-final-source":inv(SOURCE,WORK/"final-source-inventory.json"),
      "verify-retained-source":inv(BASELINE,WORK/"retained-source-inventory.json")}

def validate_fresh_fields(record, *, terminal=True):
    require(record.get("input_qualification",{}).get("current_C1_live_evidence_reused") is False
            and record.get("fresh_output_initially_empty") is True
            and record.get("source_inputs_reverified") is True
            and record.get("temporary_environment")=={k:str(TMP) for k in ("TMPDIR","TMP","TEMP")}
            and record.get("construction_budget_seconds")==TOTAL_SECONDS
            and record.get("phase_limit_seconds")==PHASE_SECONDS
            and record.get("running_disk_floor_bytes")==SPACE_FLOOR,
            "fresh SSD inputs/output/resources not verified")
    for flag in ("old_objects_copied","old_private_key_copied","private_key_read","guest_executed",
                 "runtime_signature_enforcement_verified","runtime_board_model_dtb_replaced",
                 "old_output_cache_reused","full_recompilation_claimed"):
        require(record.get(flag) is False,"unsupported claim: "+flag)
    require(record.get("fresh_signing_key_generated_by_kbuild") is True
            and record.get("future_guest_command_line_requirement")=="module.sig_enforce=1"
            and record.get("public_certificate_before_and_after_equal") is True
            and record.get("new_signing_certificate",{}).get("sha256") not in OLD_CERTS,
            "fresh public signing cohort not bound")
    require(record.get("source_inventory")==SOURCE_ID
            and record.get("baseline_source_inventory")==BASE_ID
            and record.get("final_source_inventory")==SOURCE_ID
            and record.get("retained_source_inventory")==BASE_ID,"source inventory byte identities differ")
    rows=record.get("commands",[])
    require([r.get("name") for r in rows]==EXPECTED_PHASES,"exact fourteen phases required")
    argv=phase_argv()
    for row in rows:
        name=row["name"]
        timeout=120 if name.startswith("toolchain-") or name in ("ktz-regulator-import","extract-kernel-btf") else PHASE_SECONDS
        limit=65536 if name.startswith("toolchain-") or name=="ktz-regulator-import" else 64*1024**2
        require(row.get("argv")==argv[name] and row.get("timeout_seconds")==timeout
                and row.get("log_limit_bytes")==limit and row.get("child_started") is True
                and row.get("child_reaped") is True and type(row.get("exit_code")) is int and row["exit_code"]==0
                and not row.get("termination_requested") and not row.get("cleanup_error")
                and "error" not in row and payload(row["log"])["bytes"]<=limit,
                "phase argv/lifecycle/evidence differs: "+name)
    require(record.get("toolchain")==TOOLCHAIN,"actual build tool versions differ")
    if terminal:
        require(record.get("complete") is True and record.get("passed") is True
                and not record.get("error") and record.get("cancelled_signal") is None
                and type(record.get("elapsed_seconds")) in (int,float)
                and math.isfinite(record["elapsed_seconds"]) and 0<=record["elapsed_seconds"]<TOTAL_SECONDS,
                "successful bounded producer terminal required")

def validate_artifact_evidence(record, signatures, abi, *, terminal=True):
    validate_fresh_fields(record, terminal=terminal)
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
    signed = {"staging/" + row["path"]: {k: row[k] for k in ("bytes", "sha256")}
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
    require(record.get("ktz_regulator_import_verified") is True,
            "new KTZ regulator import proof missing")
    for name in METADATA:
        require(record["module_metadata"][name]["installed"] == record["artifacts"][name],
                "installed metadata differs: " + name)
    return relative
