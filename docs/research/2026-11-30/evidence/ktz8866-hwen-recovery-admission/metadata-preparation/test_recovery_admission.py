#!/usr/bin/env python3
"""Finite recovery-v3 metadata tests. No builder, compiler, namespace worker or guest."""
from __future__ import annotations
import argparse
import ast
import contextlib
import copy
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import select
import signal
import stat
import subprocess
import sys
import time
import traceback
import types

CONTROL = Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP = CONTROL / "hwen-continuation-preparation03"
STAGE = PREP / "revision02"
REPO = CONTROL / "ktz-sync-repo02"
PARENT = Path("/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01")
PREVIOUS = Path("/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01")
KEYS = ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
INPUTS = {
 "producer": (STAGE/"continue_hwen.py", 138935, "8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"),
 "outer": (STAGE/"run_continuation.py", 43289, "595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"),
 "formal_producer": (PREP/"continue_hwen.py", 104920, "f0fecd66bed00fa39009577fce2dec36b4981c1cc86b63244d07bf12b3e4f7c3"),
 "formal_outer": (PREP/"run_continuation.py", 43289, "595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"),
 "origin_producer": (PREP/"origin/continue_hwen-v2-unbound.py",64701,"e7225b7cd3a5419c4593c822815746ce765ee415cc811315783aef8d9dc77b8d"),
 "origin_outer": (PREP/"origin/run_continuation-v2-unbound.py",43849,"853fc024968bdb56ed43aa7fda4bd6bcd4fd6c6c47174044e279ae130a617519"),
 "parent": (PARENT/"build-result.json",25644,"281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"),
 "parent_outer": (CONTROL/"public-inputs/parent-wrapper.json",4836,"2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092"),
 "previous": (PREVIOUS/"build-result.json",22067,"b53e8ee8e03b2bdabe4b92f63b84d19d3686eff956050593ef18f2002cca0d0a"),
 "previous_outer": (PARENT.parent/"hwen-continuation01-wrapper-result.json",437647,"3007731c1bea37a1362250b640a55d0eb1b7712e1bac93aed313fa84bccdef86"),
 "previous_launch": (PARENT.parent/"hwen-continuation01-launch.json",875,"934395931c2071ef604ab11360b35e8d1b667d947cfaeb92d010f1bce8590970"),
 "previous_host": (CONTROL/"public-inputs/continuation01-host-result.json",7107,"c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1"),
 "module_paths": (REPO/"scripts/research/system-kernel/research7-rpmh-clock/hwen-module-paths.json",4104,"475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"),
 "tools_probe": (CONTROL/"hwen-compiler-tools-closure-read01/result.json",29202,"33d94ff8c4acf9e00eda0f3012c2fe9e10972b5cafb3a63ecedd43bbe3362bbe"),
 "partial_scan": (CONTROL/"compiler-evidence01/kernel-userprogs-public-inputs.json",2822526,"b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"),
 "difference_stream": (CONTROL/"compiler-evidence01/construction-difference-events.jsonl",2136347,"f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3"),
 "difference_terminal": (CONTROL/"compiler-evidence01/worker-terminal.json",58169,"3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41"),
 "compiler_sources": (REPO/"docs/research/2026-11-30/evidence/ktz8866-hwen-fd-recovery/recovery-inputs/compiler-public-inputs.json",402982,"7381cf5be1f4a310fa7cb11ce79da45cf23180f43efd2147c390cdf7b50e64ab"),
 "configuration": (CONTROL/"public-inputs/baseline-kernel.config",223595,"db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"),
 "root_kbuild": (CONTROL/"compiler-evidence01/Kbuild",2573,"339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd"),
 "bpf_makefile": (CONTROL/"compiler-evidence01/bpf-Makefile",1999,"ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd"),
}
PROTECTED = (
 PARENT.parent/"r7-rpmh-clock-display-hwen-continuation-91bf-03",
 PARENT.parent/"hwen-continuation03-launch.json",
 PARENT.parent/"hwen-continuation03-wrapper-result.json")
CHECKS = []
REJECTED = []
AUDIT = {"spawn_attempts":0,"forbidden_open_attempts":0,"write_attempts":0}
ALLOWED_READS = {str(row[0]) for row in INPUTS.values()}

def insist(ok, message):
    if not ok:
        raise AssertionError(message)

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def clone(value):
    return json.loads(json.dumps(value))

def snapshot(path, expected=None):
    insist(str(path) in ALLOWED_READS, "test read outside explicit public-input allowlist")
    insist(path.is_absolute() and path.resolve(strict=True)==path and not path.is_symlink(),
           "test input must be ordinary canonical public file")
    before=path.lstat()
    insist(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_size<=4*1024**2,
           "bounded public input only")
    raw=path.read_bytes()
    after=path.lstat()
    a={k:getattr(before,k) for k in KEYS}
    insist(a=={k:getattr(after,k) for k in KEYS},"test input changed while read")
    row={"path":str(path),"bytes":len(raw),"sha256":sha(raw),"stat":a}
    if expected is not None:
        insist((len(raw),row["sha256"])==expected,"test input pin mismatch: "+str(path))
    return raw,row

def audit(event,args):
    if event in ("subprocess.Popen","os.system","os.posix_spawn","os.posix_spawnp","os.fork","os.forkpty"):
        AUDIT["spawn_attempts"]+=1
        raise AssertionError("test body must never spawn: "+event)
    if event in ("os.mkdir","os.remove","os.rename","os.rmdir","os.link","os.symlink","os.truncate"):
        AUDIT["write_attempts"]+=1
        raise AssertionError("metadata body must not mutate a namespace: "+event)
    if event=="open":
        path,mode,flags=args
        readonly=type(flags) is int and not flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)
        if not isinstance(path,(str,bytes)) or os.fsdecode(path) not in ALLOWED_READS or not readonly:
            AUDIT["forbidden_open_attempts"]+=1
            raise AssertionError("test body forbidden open")

def project(raw, *, outer=False):
    tree=ast.parse(raw.decode(),filename="<frozen-metadata-source>")
    wanted=[]
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id.isupper():
            wanted.append(node)
        elif isinstance(node,ast.FunctionDef):
            wanted.append(node)
        elif isinstance(node,ast.ClassDef) and node.name in (("Launch",) if outer else ("RecoveryResolver",)):
            wanted.append(node)
    env={"__name__":"metadata_only_ast_projection","__file__":str(INPUTS["outer" if outer else "producer"][0]),
         "Path":Path,"hashlib":hashlib,"json":json,"stat":stat,"math":math,"re":re,"select":select,
         "subprocess":subprocess,"os":os,"sys":sys,"time":time,"signal":signal,"importlib":importlib,
         "copy":copy,"argparse":argparse,"types":types,"require":require}
    exec(compile(ast.fix_missing_locations(ast.Module(body=wanted,type_ignores=[])),
                 "<frozen-metadata-definitions-only>","exec"),env)
    return env,tree

@contextlib.contextmanager
def patched(env,values):
    old={k:env.get(k) for k in values}
    absent={k for k in values if k not in env}
    env.update(values)
    try:
        yield
    finally:
        for k,v in old.items():
            if k in absent:env.pop(k,None)
            else:env[k]=v

def rejects(label,action,contains=None):
    try:
        action()
    except ValueError as error:
        if contains is not None:
            insist(contains in str(error),"rejection came from the wrong predicate: "+label+" / "+str(error))
        REJECTED.append({"name":label,"error":str(error)})
    else:
        raise AssertionError("accepted invalid metadata: "+label)

def fake_id(label,size=16):
    return {"bytes":size,"sha256":sha(("synthetic-metadata:"+label).encode())}

def fake_descriptor(path,identity,number=1):
    return {"path":str(path),**clone(identity),
        "stat":{"st_dev":321,"st_ino":100000+number,"st_mode":stat.S_IFREG|0o600,
                "st_uid":0,"st_gid":0,"st_nlink":1,"st_size":identity["bytes"],
                "st_mtime_ns":1796030000123456789+number,
                "st_ctime_ns":1796030000123456791+number}}

class Fixture:
    def __init__(self,raws,p,o):
        self.raws,self.p,self.o=raws,p,o
        self.parent=json.loads(raws["parent"])
        self.parent_outer=json.loads(raws["parent_outer"])
        self.previous={name:json.loads(raws[key]) for name,key in (
            ("producer","previous"),("outer","previous_outer"),("host","previous_host"),("launch","previous_launch"))}
        self.paths=json.loads(raws["module_paths"])
        self.probe=json.loads(raws["tools_probe"])
        self.partial=json.loads(raws["partial_scan"])
        self.events=[json.loads(line) for line in raws["difference_stream"].decode().splitlines()]
        self.terminal=json.loads(raws["difference_terminal"])
        self.public=json.loads(raws["compiler_sources"])
        # The selected rows are actual; only irrelevant inventory envelope
        # entries are synthetic. This is NOT the actual 17 MiB/7a6 inventory.
        self.inventory={row["relative_path"]:clone(row["inventory_row"]) for row in self.events[0]["selected_regular"]}
        for row in self.partial["construction_inputs"]:
            rel=row.get("relative_path")
            if rel is not None and rel not in self.inventory:
                self.inventory[rel]={"type":"file","bytes":row["bytes"],"sha256":row["sha256"],
                                     "executable":bool(row["stat_before"]["st_mode"]&0o111)}
        for rel,row in self.public["source_files"].items():
            if rel not in self.inventory:
                self.inventory[rel]={"type":"file","bytes":row["bytes"],"sha256":row["sha256"],
                                     "executable":bool(row["stat_before"]["st_mode"]&0o111)}
        counter=0
        while len(self.inventory)<92484:
            key="__synthetic_nonconstruction_envelope__/item-%06d"%counter
            insist(key not in self.inventory,"synthetic fixture path collision")
            self.inventory[key]={"type":"directory"}
            counter+=1
        self.manifest=self.make_manifest()
        self.projection=self.make_projection()
        self.record,self.signatures,self.abi=self.make_construction()

    def make_manifest(self):
        p=self.p
        by_path={};bindings={}
        for origin,spec in p["ORIGIN_BINDINGS"].items():
            actual=None
            if spec["actual_path"] is not None:
                path=spec["actual_path"]
                if path not in by_path:
                    by_path[path]=fake_descriptor(path,spec["identity"],len(by_path)+1)
                insist(p["payload_id"](by_path[path])==spec["identity"],"conflicting fixture origin pins")
                actual=clone(by_path[path])
            bindings[origin]={"origin_path":origin,"historical_identity":clone(spec["identity"]),
                "resolution":spec["resolution"],"actual_file":actual}
        baseline={
          "qualifier":fake_descriptor(p["BASELINE_QUALIFIER"],fake_id("qualifier",100),80),
          "producer_receipt":fake_descriptor(p["BASELINE_RESULT"],fake_id("baseline-producer",200),81),
          "outer_receipt":fake_descriptor(p["BASELINE_OUTER_RESULT"],fake_id("baseline-outer",300),82),
          "inventory":fake_descriptor(p["BASELINE_INVENTORY"],{"bytes":17407164,"sha256":p["BASE_INVENTORY_SHA"]},83),
          "source_path":str(p["RECONSTRUCTED_BASELINE"]),"original_baseline_directory_preserved":False}
        return {"schema":"tb371fc-hwen-recovered-public-inputs-v3","complete":True,"passed":True,
          "control_root":str(p["CONTROL_ROOT"]),"repository":str(p["REPO"]),"source":str(p["SOURCE"]),
          "mutable_cache":str(p["CACHE"]),"original_namespace_continuity_claimed":False,
          "original_receipts_modified":False,"private_key_read":False,"attempt02_executed":False,
          "origin_bindings":bindings,"unavailable_inputs":[p["historical_certificate_loss"]()],
          "baseline_source_recovery":baseline}

    def make_projection(self):
        p=self.p
        compiler={"schema":"tb371fc-hwen-compiler-admission-v2",
          "current_tools":clone(self.probe["resolved_tools_after"]),
          "include_directories":clone(self.probe["include_directories_after"]),
          "tool_byte_hashes_actually_computed_by_probe":True,
          "tool_binary_bytes_rehashed_at_live_admission":False,
          "version_checks_remain_required_construction_phases":clone(p["EXPECTED_PHASES"][:3]),
          "full_recompilation_claimed":False}
        self.live={"tools":clone(compiler["current_tools"]),"include_directories":clone(compiler["include_directories"]),
                   "missing_sysroot":"ENOENT","tool_binary_bytes_read":False,
                   "include_file_contents_read":False,"compiler_queries_executed":False}
        return {"schema":"tb371fc-hwen-recovery-admission-v3",
          "recovery_manifest":fake_descriptor(p["RECOVERY_INPUTS"],fake_id("manifest",100),90),
          "compiler_closure":fake_descriptor(p["SYSROOT_CLOSURE"],fake_id("closure",100),91),
          "compiler_admission":compiler,"compiler_live_metadata":clone(self.live),
          "origin_bindings":clone(self.manifest["origin_bindings"]),
          "unavailable_inputs":clone(self.manifest["unavailable_inputs"]),
          "baseline_source_recovery":clone(self.manifest["baseline_source_recovery"]),
          "baseline_joint_producer_outer_qualified":True,
          "historical_paths_are_origins_not_current_namespace_claims":True,
          "original_namespace_continuity_claimed":False,"old_certificate_payload_reverified":False,
          "baseline_receipt_bytes_reverified":True,"old_baseline_module_payloads_reverified":False,
          "current_signature_certificate":clone(p["ATTEMPT_CERT_ID"]),
          "incremental_unqualified_cache_reused":True,"full_recompilation_claimed":False}

    @contextlib.contextmanager
    def synthetic_bound(self):
        with patched(self.p,{
            "REVIEWED_OUTER_SHA":"a"*64,
            "REVIEWED_RECOVERY_SHA":self.projection["recovery_manifest"]["sha256"],
            "REVIEWED_SYSROOT_CLOSURE_SHA":self.projection["compiler_closure"]["sha256"],
            "verify_live_compiler_metadata":lambda admission:clone(self.live)}):
            yield

    def make_construction(self):
        p=self.p
        record={"schema":p["SCHEMA"],"construction_profile":p["PROFILE"],"complete":True,"passed":True,
          "kernel_release":p["RELEASE"],"module_count":84,
          "candidate_config":{"bytes":223595,"sha256":p["CONFIG_SHA"]},
          "candidate_source_delta":sorted([*p["CHANGED"],p["DTS_REL"]]),
          "baseline_source_inventory":{"bytes":17407164,"sha256":p["BASE_INVENTORY_SHA"]},
          "baseline_build":{"bytes":36127,"sha256":p["BASE_RECEIPT_SHA"]},
          "current_source_and_available_inputs_reverified":True,
          "parent_failure":p["parent_identity"](),
          "parent_outer_failure":{"path":str(p["PARENT_OUTER"]),**clone(p["PARENT_OUTER_ID"])},
          "historical_successful_phases":clone(p["PARENT_PHASES"][:9]),
          "historical_failed_phase":clone(self.parent["commands"][-1]),
          "previous_failed_continuation":p["previous_failure_identity"](self.previous),
          "available_previous_inputs_unchanged":True,"available_parent_inputs_unchanged":True,
          "source_path":str(p["SOURCE"]),"mutable_output_cache":str(p["CACHE"]),
          "unqualified_attempt_output_reused":True,"prior_qualified_output_reused":False,
          "output_cache_copied":False,"signing_key_copied":False,
          "source_inventory":clone(p["SOURCE_ID"]),
          "public_signing_certificate_before":clone(p["ATTEMPT_CERT_ID"]),
          "new_signing_certificate":clone(p["ATTEMPT_CERT_ID"]),
          "signing_certificate_origin":"parent-attempt-Kbuild-generated",
          "copy_isolation":clone(self.parent["copy_isolation"]),"copy_isolation_provenance":p["parent_identity"](),
          "copy_isolation_is_historical_parent_fact":True,"original_namespace_continuity_claimed":False,
          "recovered_baseline_inventory":{"bytes":17407164,"sha256":p["BASE_INVENTORY_SHA"]},
          "construction_budget_seconds":32400,"space_floor_bytes":12*1024**3,
          "old_objects_copied":False,"old_private_key_copied":False,"private_key_read":False,
          "guest_executed":False,"runtime_signature_enforcement_verified":False,
          "runtime_board_model_dtb_replaced":False,
          "diagnostic_dtb_role":"diagnostic-only-not-native-board-model",
          "recovery":clone(self.projection),"public_certificate_found_in_image":True,
          "ktz_regulator_import_verified":True,"expected_module_paths":clone(self.paths)}
        record["commands"]=[{"name":name,"argv":list(map(str,argv)),"child_started":True,
            "child_reaped":True,"exit_code":0,"timeout_seconds":7200,"log_limit_bytes":64*1024**2}
            for name,argv in zip(p["EXPECTED_PHASES"],p["phase_argv"]())]
        artifacts={name:fake_id("artifact:"+name) for name in p["ARTIFACTS"]}
        artifacts["kernel.config"]={"bytes":223595,"sha256":p["CONFIG_SHA"]}
        artifacts["board.dtb"]=clone(p["DTB_ID"])
        artifacts["signing-cert.der"]=clone(p["ATTEMPT_CERT_ID"])
        record["artifacts"]=artifacts
        record["module_metadata"]={name:{"installed":clone(artifacts[name])} for name in p["METADATA"]}
        record["modules"]={p["PREFIX"]+rel:fake_id("module:"+rel,100+i) for i,rel in enumerate(self.paths)}
        signatures={"passed":True,"input_snapshot_stable":True,"private_key_accessed":False,
          "module_count":84,"public_certificate":{"der_sha256":p["ATTEMPT_CERT_ID"]["sha256"]},"modules":[]}
        abi={"passed":True,"input_snapshot_stable":True,"module_count":84,
          "kernel_release":p["RELEASE"],"module_symvers":clone(artifacts["Module.symvers"]),"modules":[]}
        for rel in self.paths:
            ident=record["modules"][p["PREFIX"]+rel]
            signatures["modules"].append({"path":"lib/modules/"+p["RELEASE"]+"/"+rel,**clone(ident),
                "passed":True,"verified_content_matches":True,
                "verified_signer_der_sha256":p["ATTEMPT_CERT_ID"]["sha256"]})
            abi["modules"].append({"path":rel,**clone(ident),
                "imported_symbol_crcs_match":True,"debug_info_stripped":True})
        return record,signatures,abi

    def validate(self,record=None,signatures=None,abi=None):
        with self.synthetic_bound():
            return self.p["validate_evidence"](
                self.record if record is None else record,
                self.signatures if signatures is None else signatures,
                self.abi if abi is None else abi,self.parent,self.parent_outer,self.previous,
                recovery=(self.record if record is None else record)["recovery"])

    def resolver_without_io(self,reader):
        obj=object.__new__(self.p["RecoveryResolver"])
        obj.reader=reader;obj.actual_reads={};obj.origins_read=set()
        obj.manifest=clone(self.manifest)
        return obj


def mutate(value,path,replacement):
    result=clone(value);cursor=result
    for key in path[:-1]:cursor=cursor[key]
    cursor[path[-1]]=replacement
    return result

def compiler_header(f):
    p=f.p
    return {"schema":"tb371fc-hwen-compiler-sysroot-closure-v2","complete":True,"passed":True,
        "decision":"retain-exact-original-cc-argument","cc_argument":p["COMPILER_CC"],
        "source_path":str(p["SOURCE"]),"source_inventory":clone(p["SOURCE_ID"]),
        "config":{"bytes":223595,"sha256":p["CONFIG_SHA"]},"toolchain":clone(p["TOOLCHAIN"]),
        "kernel_targets":["Image","modules",p["DTB_TARGET"],"modules_install"],
        "missing_sysroot_path":str(p["COMPILER_MISSING_SYSROOT"]),"missing_sysroot_recreated":False,
        "target_userprogs_reachable":False,"target_headers_from_missing_sysroot":False,
        "target_libraries_from_missing_sysroot":False,"private_key_read":False,"evidence":{}}

def group_origin_set(f):
    p=f.p;m=f.manifest
    insist(p["validate_recovery_manifest"](m) is m,"closed synthetic manifest positive")
    insist(len(m["origin_bindings"])==43 and sum(r["actual_file"] is not None for r in m["origin_bindings"].values())==42,
           "43 origins with precisely one unavailable")
    available=next(k for k,v in p["ORIGIN_BINDINGS"].items() if v["actual_path"] is not None)
    extra=clone(m);extra["origin_bindings"]["/work/unknown-public-input.json"]=clone(m["origin_bindings"][available])
    rejects("unknown added origin",lambda:p["validate_recovery_manifest"](extra),"exact closed")
    omitted=clone(m);del omitted["origin_bindings"][available]
    rejects("omitted origin",lambda:p["validate_recovery_manifest"](omitted),"exact closed")
    for key in ("control_root","repository","source","mutable_cache"):
        rejects("wrong "+key,lambda key=key:p["validate_recovery_manifest"](mutate(m,[key],"/unapproved")))

def group_actual_mapping(f):
    p=f.p;origin=next(k for k,v in p["ORIGIN_BINDINGS"].items() if v["actual_path"] is not None)
    row=f.manifest["origin_bindings"][origin]
    for path,value in ((["actual_file","path"],"relative/public.json"),
                       (["actual_file","path"],row["actual_file"]["path"]+"/../alias"),
                       (["actual_file","sha256"],"0"*64),
                       (["actual_file","bytes"],row["actual_file"]["bytes"]+1),
                       (["historical_identity","sha256"],"0"*64)):
        wrong=clone(f.manifest);cursor=wrong["origin_bindings"][origin]
        for key in path[:-1]:cursor=cursor[key]
        cursor[path[-1]]=value
        rejects("mapping "+"/".join(path)+" "+str(value)[:16],
                lambda wrong=wrong:p["validate_recovery_manifest"](wrong))
    calls=[]
    def reader(path,wanted):
        calls.append(str(path))
        return b"explicit fake read",clone(row["actual_file"])
    obj=f.resolver_without_io(reader)
    raw,observed=obj.read_origin(origin,p["ORIGIN_BINDINGS"][origin]["identity"])
    insist(raw==b"explicit fake read" and observed==row and len(calls)==1,"actual-copy adapter positive")
    altered=clone(row["actual_file"]);altered["stat"]["st_ino"]+=1
    obj=f.resolver_without_io(lambda path,wanted:(b"fake",altered))
    rejects("same bytes but wrong current inode",lambda:obj.read_origin(origin,p["ORIGIN_BINDINGS"][origin]["identity"]),
            "full stat changed")
    rejects("aliased origin",lambda:obj.read_origin(origin+"/../alias",p["ORIGIN_BINDINGS"][origin]["identity"]),
            "unknown or aliased")

def group_exact_loss(f):
    p=f.p;loss=p["historical_certificate_loss"]()
    origin=loss["origin_path"]
    def forbidden_reader(*unused):raise AssertionError("lost historical certificate must never be opened")
    obj=f.resolver_without_io(forbidden_reader)
    raw,seen=obj.read_origin(origin,loss["historical_identity"])
    insist(raw is None and seen==loss and obj.origins_read=={origin},"explicit loss avoids reader")
    rejects("loss cannot be parsed as JSON",lambda:obj.json_origin(origin,loss["historical_identity"]),"not readable")
    for field in ("payload_bytes_read_this_attempt","payload_sha256_recomputed_this_attempt",
                  "cryptographic_reverification_this_attempt","original_namespace_stat_reproduced",
                  "replacement_payload_used","required_by_current_module_signature_algorithm"):
        wrong=clone(f.manifest);wrong["unavailable_inputs"][0][field]=True
        rejects("false lost-certificate claim "+field,lambda wrong=wrong:p["validate_recovery_manifest"](wrong),
                "exactly the old")
    wrong=clone(f.manifest);wrong["unavailable_inputs"].append(clone(loss))
    rejects("second unavailable payload",lambda:p["validate_recovery_manifest"](wrong),"exactly the old")
    wrong=clone(f.manifest);wrong["unavailable_inputs"]=[]
    rejects("omitted loss",lambda:p["validate_recovery_manifest"](wrong),"exactly the old")
    wrong=clone(f.manifest)
    wrong["origin_bindings"][origin]["actual_file"]=fake_descriptor(CONTROL/"replacement.der",loss["historical_identity"])
    rejects("replacement old certificate",lambda:p["validate_recovery_manifest"](wrong),"cannot be replaced")
    for old_id in (p["BASE_RECEIPT_SHA"],p["PARENT_OUTER_ID"]["sha256"]):
        item=next(v for v in f.manifest["origin_bindings"].values() if v["historical_identity"]["sha256"]==old_id)
        insist(item["actual_file"] is not None,"69d5 and 2828 must remain readable inputs")

def group_full_stat(f):
    p=f.p;row=next(v["actual_file"] for v in f.manifest["origin_bindings"].values() if v["actual_file"] is not None)
    insist(clone(row)["stat"]==row["stat"] and row["stat"]["st_mtime_ns"]>2**53,"Python JSON preserves integer nanoseconds")
    for key,value in (("st_mtime_ns",float(row["stat"]["st_mtime_ns"])),("st_ctime_ns",True),
                      ("st_nlink",2),("st_mode",stat.S_IFLNK|0o777),("st_uid",1000),
                      ("st_gid",1000),("st_size",row["bytes"]+1)):
        bad=clone(row);bad["stat"][key]=value
        rejects("invalid actual stat "+key,lambda bad=bad:p["validate_descriptor"](bad,row["path"],p["payload_id"](row)))
    bad=clone(row);bad["historical_stat"]=clone(row["stat"])
    rejects("historical-stat wrapper is not current descriptor",
            lambda:p["validate_descriptor"](bad,row["path"],p["payload_id"](row)),"exact current")
    bad=clone(row);del bad["stat"]["st_ctime_ns"]
    rejects("truncated full stat",lambda:p["validate_descriptor"](bad,row["path"],p["payload_id"](row)))

def group_histories(f):
    p=f.p
    p["validate_parent"](f.parent,f.parent_outer)
    p["validate_previous_failure"](f.previous,f.parent,f.parent_outer)
    bad=clone(f.parent);bad["commands"][-1]["exit_code"]=0
    rejects("parent timeout relabelled success",lambda:p["validate_parent"](bad,f.parent_outer))
    bad=clone(f.parent);bad["commands"][0]["argv"][0]="rewritten-command"
    rejects("historical parent argv rewritten",lambda:p["validate_parent"](bad,f.parent_outer),"original parent argv")
    bad=clone(f.previous);bad["producer"]["commands"][4]["error"]="TimeoutExpired()"
    rejects("previous signal conflated with timeout",lambda:p["validate_previous_failure"](bad,f.parent,f.parent_outer),
            "SIGTERM/-15")
    bad=clone(f.previous);bad["outer"]["error"]="TimeoutExpired()"
    rejects("previous EMFILE conflated with timeout",lambda:p["validate_previous_failure"](bad,f.parent,f.parent_outer),
            "EMFILE")
    bad=clone(f.previous);bad["producer"]["commands"][4]["argv"][0]="rewritten-command"
    rejects("previous argv rewritten",lambda:p["validate_previous_failure"](bad,f.parent,f.parent_outer),
            "paths or arguments")
    bad=clone(f.previous);bad["outer"]["process_tree"]["observed_owned_processes"].pop()
    rejects("previous owned history truncated",lambda:p["validate_previous_failure"](bad,f.parent,f.parent_outer),
            "full previous owned history")
    bad=clone(f.record);bad["commands"][4]=clone(f.previous["producer"]["commands"][0])
    rejects("borrowed old success for fresh phase",lambda:f.validate(bad),"13 continuation")
    bad=clone(f.manifest);bad["attempt02_executed"]=True
    rejects("unexecuted attempt02 called failure",lambda:p["validate_recovery_manifest"](bad))

def group_baseline_pair(f,producer_tree):
    p=f.p
    for field,value in (("source_path","/work/deleted-baseline/linux"),
                        ("original_baseline_directory_preserved",True)):
        bad=clone(f.manifest);bad["baseline_source_recovery"][field]=value
        rejects("baseline "+field,lambda bad=bad:p["validate_recovery_manifest"](bad),"original baseline")
    bad=clone(f.manifest);del bad["baseline_source_recovery"]["outer_receipt"]
    rejects("producer-only baseline",lambda:p["validate_recovery_manifest"](bad))
    bad=clone(f.manifest);bad["baseline_source_recovery"]["inventory"]["sha256"]="0"*64
    rejects("wrong reconstructed inventory",lambda:p["validate_recovery_manifest"](bad))
    bad=clone(f.manifest);bad["baseline_source_recovery"]["qualifier"]["path"]="/tmp/qualifier.py"
    rejects("unreviewed qualifier path",lambda:p["validate_recovery_manifest"](bad))
    # Exercise the unchanged init tail with an explicitly fake qualifier/reader.
    # This proves pair delegation and failure propagation, NOT baseline success.
    cls=next(n for n in producer_tree.body if isinstance(n,ast.ClassDef) and n.name=="RecoveryResolver")
    init=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="__init__")
    start=next(i for i,n in enumerate(init.body) if isinstance(n,ast.Assign)
               and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="baseline")
    fn=ast.FunctionDef(name="baseline_tail_fixture",args=ast.arguments(posonlyargs=[],args=[ast.arg(arg="self")],
         vararg=None,kwonlyargs=[],kw_defaults=[],kwarg=None,defaults=[]),
         body=copy.deepcopy(init.body[start:])+[ast.Return(value=ast.Attribute(value=ast.Name(id="self",ctx=ast.Load()),
         attr="baseline_jointly_qualified",ctx=ast.Load()))],decorator_list=[])
    calls=[];documents={"producer_receipt":{"complete":True,"passed":True},
                       "outer_receipt":{"complete":True,"passed":True}}
    baseline=f.manifest["baseline_source_recovery"]
    def qualifier(producer,outer,identity):
        calls.append({"producer":clone(producer),"outer":clone(outer),"identity":clone(identity)})
        require(producer.get("complete") is True and producer.get("passed") is True
                and outer.get("complete") is True and outer.get("passed") is True,
                "fake paired qualifier rejects incomplete pair")
        require(identity=={"path":str(p["BASELINE_RESULT"]),**p["payload_id"](baseline["producer_receipt"])},
                "fake qualifier actual identity mismatch")
    def load_module(mod):mod.validate_recovery=qualifier
    util=types.SimpleNamespace(
        spec_from_file_location=lambda name,path:types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=load_module)),
        module_from_spec=lambda spec:types.SimpleNamespace())
    fake_sys=types.SimpleNamespace(modules={})
    env=dict(p);env.update(importlib=types.SimpleNamespace(util=util),sys=fake_sys)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),
                 "<unchanged-baseline-pair-tail-with-fake-adapter>","exec"),env)
    def reader(path,wanted):
        name=next(k for k in ("qualifier","producer_receipt","outer_receipt","inventory")
                  if baseline[k]["path"]==str(path))
        raw=json.dumps(documents[name]).encode() if name in documents else b"explicit fake adapter bytes"
        return raw,clone(baseline[name])
    obj=f.resolver_without_io(reader)
    insist(env["baseline_tail_fixture"](obj) is True and len(calls)==1,
           "both documents reach explicitly fake paired qualifier")
    for missing in ("producer_receipt","outer_receipt"):
        documents[missing]["complete"]=False
        rejects("pair delegate "+missing,lambda:env["baseline_tail_fixture"](f.resolver_without_io(reader)),
                "fake paired qualifier")
        documents[missing]["complete"]=True
    insist(len(calls)==3 and fake_sys.modules=={},"pair qualifier called and cleanup preserved")

def group_unbound(f):
    p,o=f.p,f.o
    insist(p["REVIEWED_OUTER_SHA"] is p["REVIEWED_RECOVERY_SHA"] is p["REVIEWED_SYSROOT_CLOSURE_SHA"] is None
           and o["OWNED_TREE_REVIEW"] is None,"four original None gates remain")
    def forbidden(*args,**kwargs):raise AssertionError("unbound entry crossed into input/open/launch")
    with patched(p,{"public":forbidden,"canonical_dir":forbidden,"read_current":forbidden}):
        rejects("unbound producer",lambda:p["build"](types.SimpleNamespace(wrapper_sha256="a"*64)),"unbound preparation")
        rejects("unbound qualifier",lambda:p["qualify_candidate"](p["REPO"],p["WORK"],"b"*64),"unbound preparation")
        rejects("unbound resolver",lambda:p["RecoveryResolver"](),"unbound preparation")
        with patched(p,{"REVIEWED_OUTER_SHA":"a"*64}):
            rejects("outer only cannot bind recovery",lambda:p["require_reviewed_outer"](),"recovery inputs")
        with patched(p,{"REVIEWED_OUTER_SHA":"a"*64,"REVIEWED_RECOVERY_SHA":"b"*64}):
            rejects("missing compiler gate",lambda:p["require_reviewed_outer"](),"compiler/sysroot")
    rejects("unbound bounded outer",lambda:o["Launch"].preflight(object.__new__(o["Launch"])),"unbound preparation")
    header=compiler_header(f)
    for field,value in (("schema","old-compiler-v1"),("kernel_targets",["Image"]),
                        ("config",{"bytes":223595,"sha256":"0"*64}),
                        ("cc_argument","clang")):
        bad=clone(header);bad[field]=value
        rejects("closure "+field,lambda bad=bad:p["validate_sysroot_closure"](bad,{}),"configuration-specific")
    bad=clone(header);bad["evidence"]=[{"arbitrary":"nonempty"}]
    rejects("arbitrary nonempty evidence list",lambda:p["validate_sysroot_closure"](bad,{}),"exact compiler evidence")
    rejects("missing evidence roles",lambda:p["validate_sysroot_closure"](header,{}),"exact compiler evidence")

def fake_live_backend(f,admission,*,mutate_state=None):
    tools=admission["current_tools"];includes=admission["include_directories"]
    resolution={};stamps={};links={};calls=[]
    for row in tools.values():
        resolution[row["selected_path"]]=row["canonical_path"]
        resolution[row["canonical_path"]]=row["canonical_path"]
        stamps[row["canonical_path"]]=clone(row["stat"])
        for link in row["symlink_chain"]:links[link["path"]]=link["target"];stamps[link["path"]]=clone(link["stat"])
    for row in includes.values():
        resolution[row["requested_path"]]=row["canonical_path"];stamps[row["canonical_path"]]=clone(row["stat"])
    state={"resolution":resolution,"stamps":stamps,"links":links,"sysroot_exists":False}
    if mutate_state is not None:mutate_state(state)
    class FakePath:
        def __init__(self,path):self.path=str(path)
        def __str__(self):return self.path
        def __eq__(self,other):return isinstance(other,FakePath) and self.path==other.path
        def resolve(self,strict=True):
            calls.append(["resolve",self.path]);return FakePath(state["resolution"].get(self.path,self.path))
        def is_symlink(self):return self.path in state["links"]
        def lstat(self):
            calls.append(["lstat",self.path])
            if not state["sysroot_exists"]:raise FileNotFoundError(2,"explicit fake ENOENT",self.path)
            return object()
        def read_bytes(self):raise AssertionError("live metadata helper must not read tool/header bytes")
    def fake_stamp(path):calls.append(["stamp",str(path)]);return clone(state["stamps"][str(path)])
    with patched(f.p,{"Path":FakePath,"stamp":fake_stamp,
                     "COMPILER_MISSING_SYSROOT":FakePath(str(f.p["COMPILER_MISSING_SYSROOT"])),
                     "os":types.SimpleNamespace(readlink=lambda path:state["links"][str(path)])}):
        result=f.p["verify_live_compiler_metadata"](admission)
    return result,calls

def group_compiler(f):
    p=f.p
    actual_probe=p["validate_compiler_probe"](f.probe,f.inventory)
    coverage=p["validate_compiler_coverage"](f.partial,f.events,f.terminal,f.inventory)
    scope=p["validate_compiler_source_texts"](f.public,f.partial,f.inventory,
          f.raws["configuration"],f.raws["root_kbuild"],f.raws["bpf_makefile"])
    insist(coverage["regular_construction_files"]==3165 and coverage["prior_regular"]==1701
           and coverage["new_regular"]==1464 and len(coverage["matched_files"])==15
           and coverage["partial01_remains_failed"] is True,"actual selected metadata coverage")
    insist(scope["compat_vdso"]=="enabled-and-separately-resource-probed","compat path retained")
    for label,path,value in (
        ("compat argv",["commands",4,"argv"],["clang","-print-file-name=include"]),
        ("query exit",["commands",4,"exit_code"],1),
        ("query unreaped",["commands",4,"child_reaped"],False),
        ("query wait",["commands",4,"process_tree","root_waits"],[]),
        ("different include result",["commands",4,"stdout","text"],"/work/missing/include\n"),
        ("include final stat",["include_directories_after","compat-cc-include","stat","st_ino"],999),
        ("tool current byte hash",["resolved_tools_after","clang","sha256"],"0"*64),
        ("false full closure",["complete_sysroot_closure_claimed"],True)):
        bad=mutate(f.probe,path,value)
        rejects(label,lambda bad=bad:p["validate_compiler_probe"](bad,f.inventory))
    bad=clone(f.probe);bad["commands"].pop()
    rejects("missing compat query",lambda:p["validate_compiler_probe"](bad,f.inventory))
    bad=clone(f.partial);bad["complete"]=bad["passed"]=True
    rejects("partial01 relabelled completed",lambda:p["validate_compiler_coverage"](bad,f.events,f.terminal,f.inventory))
    rejects("partial-only closure",lambda:p["validate_compiler_coverage"](f.partial,[f.events[0]],f.terminal,f.inventory))
    bad=clone(f.events);bad[0]["selected_regular"].pop()
    rejects("coverage omits inventory member",lambda:p["validate_compiler_coverage"](f.partial,bad,f.terminal,f.inventory))
    bad=clone(f.events);bad[1]["identity"]["stat_after"]["st_ino"]+=1
    rejects("difference source stat changed",lambda:p["validate_compiler_coverage"](f.partial,bad,f.terminal,f.inventory))
    bad=clone(f.events);hit=next(row for row in bad if row.get("matched_userprogs"));hit["raw_utf8"]+="\n"
    rejects("hit text changed",lambda:p["validate_compiler_coverage"](f.partial,bad,f.terminal,f.inventory))
    bad=clone(f.events);bad[-1]["remaining_unread_paths"]=["unread/Makefile"]
    rejects("unread construction source",lambda:p["validate_compiler_coverage"](f.partial,bad,bad[-1],f.inventory))
    bad=clone(f.events);bad[-1]["prior_global_final_stat_claimed"]=True
    rejects("false global finalstat",lambda:p["validate_compiler_coverage"](f.partial,bad,bad[-1],f.inventory))
    admission={"schema":"tb371fc-hwen-compiler-admission-v2","current_tools":actual_probe["tools"],
               "include_directories":actual_probe["include_directories"]}
    live,calls=fake_live_backend(f,admission)
    insist(live["tool_binary_bytes_read"] is False and live["compiler_queries_executed"] is False and calls,
           "explicit fake live backend never reads bytes")
    clang=admission["current_tools"]["clang"]["canonical_path"]
    include=next(iter(admission["include_directories"].values()))["canonical_path"]
    link=admission["current_tools"]["ld.lld"]["symlink_chain"][0]["path"]
    for label,change in (
        ("changed tool live inode",lambda s:s["stamps"][clang].__setitem__("st_ino",999)),
        ("changed include live time",lambda s:s["stamps"][include].__setitem__("st_ctime_ns",99)),
        ("changed ld link",lambda s:s["links"].__setitem__(link,"other-lld")),
        ("old sysroot reappeared",lambda s:s.__setitem__("sysroot_exists",True))):
        rejects(label,lambda change=change:fake_live_backend(f,admission,mutate_state=change))

def group_fresh_phases(f):
    p=f.p
    insist(f.validate()==f.paths,"synthetic complete 13-phase signature/ABI positive")
    for label,path,value in (
        ("missing fresh phase",["commands"],clone(f.record["commands"][:-1])),
        ("unreaped fresh phase",["commands",4,"child_reaped"],False),
        ("wrong fresh argv",["commands",4,"argv"],["make","unapproved"]),
        ("phase budget enlarged",["commands",4,"timeout_seconds"],7201),
        ("phase log limit enlarged",["commands",4,"log_limit_bytes"],64*1024**2+1),
        ("total budget enlarged",["construction_budget_seconds"],32401),
        ("wrong current source inventory",["source_inventory","sha256"],"0"*64),
        ("wrong recovered baseline inventory",["recovered_baseline_inventory","sha256"],"0"*64)):
        bad=mutate(f.record,path,value);rejects(label,lambda bad=bad:f.validate(bad))
    # Reach the exact qualifier inventory reads using explicit fake public readers.
    # Stop there; no module/image/DT/signature payload is opened by this test.
    for basename in ("final-source-inventory.json","recovered-baseline-source-inventory.json"):
        rec=clone(f.record);rec["recipe"]=fake_id("recipe");rec["support_recipe"]=fake_id("support")
        rec["offline_signature_result"]=fake_id("signature-result");rec["offline_abi_result"]=fake_id("abi-result")
        observed=[];target=p["WORK"]/basename
        def fake_public(path,wanted=None):
            observed.append(str(path))
            if Path(path)==target:raise ValueError("fixture reached mandatory inventory "+basename)
            return fake_id("fake-public")
        class FakeRecovery:
            def read_all(self):pass
            def projection(self):return clone(rec["recovery"])
        def fake_json(path):
            name=Path(path).name
            if name=="build-result.json":return rec
            if name=="module-signatures.json":return f.signatures
            if name=="module-abi.json":return f.abi
            raise AssertionError("qualifier advanced beyond intended inventory sentinel")
        with f.synthetic_bound(),patched(p,{"public":fake_public,"canonical_dir":lambda path:None,
             "RecoveryResolver":FakeRecovery,"load_parent":lambda recovery:(f.parent,f.parent_outer),
             "load_previous_failure":lambda parent,outer,recovery:f.previous,"read_json":fake_json}):
            rejects("mandatory "+basename,lambda:p["qualify_candidate"](p["REPO"],p["WORK"],"c"*64),
                    "fixture reached mandatory inventory "+basename)
        insist(str(target) in observed,"mandatory inventory call must be observed")

def group_crypto_cohort(f):
    p=f.p
    for label,path,value in (
        ("current cert becomes lost cert",["artifacts","signing-cert.der","sha256"],p["OLD_CERT_SHA"]),
        ("Image certificate absence",["public_certificate_found_in_image"],False),
        ("cohort count",["module_count"],83)):
        bad=mutate(f.record,path,value);rejects(label,lambda bad=bad:f.validate(bad))
    for label,path,value in (
        ("signature byte mismatch",["modules",0,"sha256"],"0"*64),
        ("signature wrong signer",["modules",0,"verified_signer_der_sha256"],p["OLD_CERT_SHA"]),
        ("signature not verified",["modules",0,"verified_content_matches"],False),
        ("signature private key claim",["private_key_accessed"],True)):
        bad=mutate(f.signatures,path,value);rejects(label,lambda bad=bad:f.validate(signatures=bad))
    bad=clone(f.signatures);bad["modules"][1]=clone(bad["modules"][0])
    rejects("duplicate signed module",lambda:f.validate(signatures=bad))
    for label,path,value in (
        ("ABI payload mismatch",["modules",0,"bytes"],999),
        ("ABI imported CRC mismatch",["modules",0,"imported_symbol_crcs_match"],False),
        ("ABI wrong symvers",["module_symvers","sha256"],"0"*64)):
        bad=mutate(f.abi,path,value);rejects(label,lambda bad=bad:f.validate(abi=bad))

def group_live_input_drift(f):
    p=f.p
    origin=next(k for k,v in p["ORIGIN_BINDINGS"].items() if v["actual_path"] is not None)
    row=clone(f.manifest["origin_bindings"][origin]["actual_file"]);counter=[0]
    def changing_reader(path,wanted):
        counter[0]+=1;current=clone(row)
        if counter[0]>1:current["stat"]["st_mtime_ns"]+=1
        return b"explicit fake payload",current
    obj=f.resolver_without_io(changing_reader)
    obj.read_origin(origin,p["ORIGIN_BINDINGS"][origin]["identity"])
    rejects("same input later timestamp changed",lambda:obj.read_origin(origin,p["ORIGIN_BINDINGS"][origin]["identity"]),
            "between reads")
    for key,value in (("available_parent_inputs_unchanged",False),
                      ("available_previous_inputs_unchanged",False),
                      ("current_source_and_available_inputs_reverified",False),
                      ("copy_isolation_is_historical_parent_fact",False),
                      ("original_namespace_continuity_claimed",True)):
        bad=clone(f.record);bad[key]=value;rejects("input scope "+key,lambda bad=bad:f.validate(bad))
    for key in ("old_certificate_payload_reverified","original_namespace_continuity_claimed",
                "old_baseline_module_payloads_reverified"):
        bad=clone(f.record);bad["recovery"][key]=True
        rejects("projection claim "+key,lambda bad=bad:f.validate(bad))

def group_scope(f):
    for key in ("full_recompilation_claimed","incremental_unqualified_cache_reused",
                "baseline_joint_producer_outer_qualified"):
        bad=clone(f.record);bad["recovery"][key]=key=="full_recompilation_claimed"
        rejects("projection required scope "+key,lambda bad=bad:f.validate(bad))
    bad=clone(f.record);del bad["recovery"]["full_recompilation_claimed"]
    bad["recovery"]["all_translation_units_recompiled"]=False
    rejects("legacy recompilation field alone",lambda:f.validate(bad))
    for value in ("tb371fc-rpmh-hwen-continuation-v1","tb371fc-rpmh-hwen-continuation-v2"):
        bad=clone(f.record);bad["schema"]=value
        rejects("old qualification schema "+value,lambda bad=bad:f.validate(bad))
    for key in ("guest_executed","runtime_signature_enforcement_verified","runtime_board_model_dtb_replaced",
                "private_key_read","old_private_key_copied"):
        bad=clone(f.record);bad[key]=True;rejects("unsupported runtime/private claim "+key,lambda bad=bad:f.validate(bad))
    bad=clone(f.record);bad["recovery"]["compiler_admission"]["tool_binary_bytes_rehashed_at_live_admission"]=True
    rejects("metadata-only live check called byte rehash",lambda:f.validate(bad))
    bad=clone(f.record);bad["recovery"]["compiler_admission"]["version_checks_remain_required_construction_phases"]=[]
    rejects("probe removes actual version phases",lambda:f.validate(bad))

SELF=CONTROL/"hwen-continuation03-metadata-preparation01/test_recovery_admission.py"
BUDGET=180
started=time.monotonic()
cancelled=None

def no_child():
    try:os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:return True
    raise AssertionError("pure metadata body must own no children")

def cancellation(sig,frame):
    global cancelled
    cancelled=sig
    raise InterruptedError("metadata body cancelled by signal "+str(sig))

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--self-sha256",required=True);args=ap.parse_args()
    insist(sys.flags.optimize==0 and os.environ.get("PYTHONOPTIMIZE")=="0","assertions explicitly enabled")
    insist(os.geteuid()==0 and Path(__file__).resolve(strict=True)==SELF
           and re.fullmatch("[0-9a-f]{64}",args.self_sha256),"fixed reviewed metadata body")
    ALLOWED_READS.add(str(SELF))
    before={};raws={};result={"schema":"tb371fc-hwen-recovery-v3-metadata-selfcheck-v1",
        "complete":False,"passed":False,"pid":os.getpid(),"optimize":sys.flags.optimize,
        "budget_seconds":BUDGET,"checks":CHECKS,"negative_cases":REJECTED,
        "source_before":before,"source_after":{},"actual_groups":12,
        "test_nature":{"actual_inputs":"pinned original failed-history and compiler small public records",
          "synthetic":"43-origin current descriptors, baseline pair adapter, nonconstruction inventory envelope, 13-phase build and 84 signature/ABI metadata",
          "live_namespace":"explicit fake metadata backend only",
          "compiler_evidence":"actual selected construction/probe metadata; no full inventory hash qualification",
          "runtime":"one parent-owned Python test body only; no body children"},
        "actual_recovery_or_build_qualification_claimed":False,
        "actual_baseline_qualification_claimed":False,"actual_signature_or_abi_verification_claimed":False,
        "current_tool_metadata_checked":False,"complete_source_inventory_performed":False,
        "compiler_query_executed":False,"production_claim_or_work_created":False,
        "none_gates_bound":False,"media_or_guest_executed":False,
        "private_key_or_media_payload_read":False}
    handlers={sig:signal.signal(sig,cancellation) for sig in (signal.SIGALRM,signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
    signal.setitimer(signal.ITIMER_REAL,BUDGET)
    original_popen=subprocess.Popen
    def forbidden_popen(*args,**kwargs):
        AUDIT["spawn_attempts"]+=1;raise AssertionError("Popen sentinel: metadata body cannot spawn")
    try:
        result["no_children_before_ECHILD"]=no_child()
        result["protected_paths_before"]={str(path):os.path.lexists(path) for path in PROTECTED}
        insist(not any(result["protected_paths_before"].values()),"production claim/work must remain absent")
        sys.addaudithook(audit);subprocess.Popen=forbidden_popen
        own,own_id=snapshot(SELF);insist(own_id["sha256"]==args.self_sha256,"metadata test source pin")
        before[str(SELF)]=own_id
        for role,(path,size,sha256) in INPUTS.items():
            raw,row=snapshot(path,(size,sha256));before[str(path)]=row;raws[role]=raw
        p,ptree=project(raws["producer"]);o,otree=project(raws["outer"],outer=True)
        fixture=Fixture(raws,p,o)
        insist(fixture.validate()==fixture.paths,"synthetic positive control must pass before negative cases")
        cases=[
          ("closed-origin-set",lambda:group_origin_set(fixture)),
          ("actual-copy-path-and-identity",lambda:group_actual_mapping(fixture)),
          ("only-lost-8415-variant",lambda:group_exact_loss(fixture)),
          ("full-integer-current-stat",lambda:group_full_stat(fixture)),
          ("two-real-failure-histories",lambda:group_histories(fixture)),
          ("paired-baseline-delegation-fake-adapter",lambda:group_baseline_pair(fixture,ptree)),
          ("all-unbound-gates-before-effects",lambda:group_unbound(fixture)),
          ("compiler-metadata-and-fake-live-boundaries",lambda:group_compiler(fixture)),
          ("thirteen-fresh-phases-and-inventory-reads",lambda:group_fresh_phases(fixture)),
          ("current-certificate-and-84-payload-relations",lambda:group_crypto_cohort(fixture)),
          ("input-drift-and-historical-namespace",lambda:group_live_input_drift(fixture)),
          ("explicit-new-schema-and-limited-claims",lambda:group_scope(fixture))]
        insist(len(cases)==12,"exact twelve planned groups")
        for name,call in cases:
            begin=time.monotonic();negative_start=len(REJECTED)
            call()
            CHECKS.append({"name":name,"passed":True,"negative_count":len(REJECTED)-negative_start,
                           "elapsed_seconds":time.monotonic()-begin})
            insist(cancelled is None and time.monotonic()-started<BUDGET,"metadata body deadline")
        result.update(complete=True,passed=True)
    except BaseException as error:
        result.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())
    finally:
        subprocess.Popen=original_popen
        try:
            for path,row in before.items():
                unused,actual=snapshot(Path(path),(row["bytes"],row["sha256"]))
                result["source_after"][path]=actual
            result["source_before_after_equal"]=before==result["source_after"]
            insist(result["source_before_after_equal"],"source/history bytes or full stat changed")
            result["protected_paths_after"]={str(path):os.path.lexists(path) for path in PROTECTED}
            insist(result["protected_paths_after"]==result.get("protected_paths_before"),"production namespace changed")
            result["no_children_after_ECHILD"]=no_child()
        except BaseException as error:
            result.update(complete=False,passed=False,final_check_error=repr(error))
        result.update(audit=AUDIT,completed_group_count=len(CHECKS),negative_case_count=len(REJECTED),
                      elapsed_seconds=time.monotonic()-started,cancelled_signal=cancelled)
        if cancelled is not None or result["elapsed_seconds"]>=BUDGET or any(AUDIT.values()):
            result.update(complete=False,passed=False)
        signal.setitimer(signal.ITIMER_REAL,0)
        for sig,old in handlers.items():signal.signal(sig,old)
        print(json.dumps(result,indent=2,sort_keys=True),flush=True)
    return 0 if result["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
