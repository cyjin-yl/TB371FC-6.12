#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Consume the sealed kernel02 after the one observed C2 restart.

This is a separate consumption contract. The historical live-tool predicate
still fails. Only the observed root-filesystem device transition 171 -> 236 is
accepted; all other tool/link/include metadata and all historical bytes remain
fixed. No compiler, signer, old producer, VM, or private key is invoked.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import stat
import sys

B=Path("/build-hwen-ssd-91bf")
CONTROL=B/"control-source02-1c9330"
HERE=B/"minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
MINIMAL=B/"fresh-minimal-initrd-03-1c9330/minimal-result.json"
HOST=B/"restart-host-snapshot03-1c9330.json"
OBSERVATION=B/"restart-tool-observation01-1c9330.json"
BUILD_SHA="97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
MINIMAL_SHA="de7b6850084c5643be192823ce587751e80dcaffe456f5221134bd4724d3fb61"
KERNEL_SHA="ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68"
HOST_SHA="59799837a3b785da8852e31ff1044b097bbfc7df5435379c1d0cf2b6ed1336bf"
OBSERVATION_SHA="a9708a13d52d42588a9a9c701d363869bec6cbf6b155da6d5c116ecd70bcddab"
CONTAINER="72ff4ed1b843c9cfea90d80f0033759a7ead32cb67db2d9c63de4257891e6ed8"
IMAGE="sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20"
STARTED="2026-12-01T10:06:00.346636863Z"
INIT_PID=18169
INIT_START_TICKS=140505
OLD_DEVICE=171
CURRENT_DEVICE=236
HOST_BOOT_ID="33b8c58c-0a7d-4e13-929c-4d1f89f4121b"
CONTAINER_BOOT_ID="6623c151-2461-46db-9417-d5edbfc80fb6"
HOST_BIND="/tank/hot/tb371fc-ct102-ssd-20261130-91bf/tb371fc-recovery-ssd-20261130-91bf-02"
STAT_KEYS=("st_dev","st_ino","st_mode","st_nlink","st_uid","st_gid","st_size","st_mtime_ns","st_ctime_ns")
SCHEMA="tb371fc-sealed-kernel-after-c2-restart-consumption-v1"


def require(ok,message):
 if not ok:raise ValueError(message)


def stamp(path):
 s=Path(path).lstat()
 return {k:getattr(s,k) for k in STAT_KEYS}


def ordinary_payload(path,wanted=None,limit=32*1024**2):
 path=Path(path)
 require(path.is_absolute() and path.resolve(strict=True)==path,"canonical ordinary public file required")
 before=stamp(path)
 require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1 and before["st_uid"]==0
         and 0<=before["st_size"]<=limit,"bounded root-owned single-link public file required")
 with path.open("rb") as stream:raw=stream.read(before["st_size"]+1)
 require(len(raw)==before["st_size"] and stamp(path)==before,"public file changed during read")
 identity={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
 if wanted is not None:
  require(identity["sha256"]==(wanted if isinstance(wanted,str) else wanted["sha256"])
      and (isinstance(wanted,str) or identity["bytes"]==wanted["bytes"]),"public byte pin differs")
 return raw,{"path":str(path),"identity":identity,"stat":before}


def fixed_device_transition(old,current):
 require(set(old)==set(current)==set(STAT_KEYS)
      and all(type(x) is int for row in (old,current) for x in row.values()),
      "exact nine integer stat fields required")
 require(old["st_dev"]==OLD_DEVICE and current["st_dev"]==CURRENT_DEVICE,
         "only the observed device 171 to 236 transition is admitted")
 require(all(old[k]==current[k] for k in STAT_KEYS if k!="st_dev"),
         "non-device metadata changed")
 return {"st_dev":[OLD_DEVICE,CURRENT_DEVICE]}


def validate_host_snapshot(host,live):
 require(host.get("schema")=="tb371fc-c2-post-restart-host-snapshot-v3"
      and host["observer_namespace"]=="CT102 docker host"
      and host["host_boot_id"]==HOST_BOOT_ID and host["host_boot_id_path"]=="/proc/sys/kernel/random/boot_id"
      and host["container_boot_id"]==CONTAINER_BOOT_ID
      and host["container_boot_id_path"]=="/proc/18169/root/proc/sys/kernel/random/boot_id",
      "explicit observer and container boot-ID namespaces required")
 c=host["container"];s=c["State"]
 require(c["Id"]==CONTAINER and c["Image"]==IMAGE and c["ReadonlyRootfs"] is True
      and c["Memory"]==c["MemorySwap"]==12884901888,"original C2 identity/image/resources required")
 require(s["Running"] is True and s["Status"]=="running" and s["Pid"]==INIT_PID
      and s["StartedAt"]==STARTED and not any(s[k] for k in ("Dead","Paused","Restarting","OOMKilled"))
      and s["Error"]=="" and s["ExitCode"]==0,"fixed restarted C2 instance required")
 require(c["Mounts"]==[{"Type":"bind","Source":HOST_BIND,"Destination":str(B),
      "Mode":"","Propagation":"rprivate","RW":True}],"original sole SSD bind required")
 require(host["init_start_ticks"]==live["init_start_ticks"]==INIT_START_TICKS
      and live["boot_id"]==host["container_boot_id"] and live["root_stat"]==host["container_root_stat"]
      and live["root_stat"]["st_dev"]==CURRENT_DEVICE and live["root_readonly"] is True
      and live["memory_max"]==12884901888 and live["memory_swap_max"]==0,
      "current consumption epoch differs from the observed restart")
 return {"container_id":c["Id"],"image":c["Image"],"started_at":s["StartedAt"],
         "host_init_pid":s["Pid"],"init_start_ticks":live["init_start_ticks"],
         "container_boot_id":live["boot_id"],"host_boot_id":host["host_boot_id"],
         "observer_namespace":host["observer_namespace"],"root_stat":live["root_stat"],
         "root_readonly":True,"memory_max":live["memory_max"],"memory_swap_max":0,
         "mounts":c["Mounts"]}


def live_epoch():
 text=Path("/proc/1/stat").read_text()
 fields=text[text.rfind(")")+2:].split()
 return {"init_start_ticks":int(fields[19]),"boot_id":Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
         "root_stat":stamp(Path("/")),"root_readonly":bool(os.statvfs("/").f_flag & os.ST_RDONLY),
         "memory_max":int(Path("/sys/fs/cgroup/memory.max").read_text()),
         "memory_swap_max":int(Path("/sys/fs/cgroup/memory.swap.max").read_text())}


def resumed_tools(c,info,observation):
 require(info["versions"]==c.TOOLCHAIN and set(info["tools"])==set(c.TOOLCHAIN),"exact historical tool cohort required")
 rows={}
 for name,row in sorted(info["tools"].items()):
  require(row["name"]==name and row["PATH"]==c.PATH_ENV
       and row["selected_path"]==row["requested_path"],"historical tool selection differs")
  path=Path(row["canonical_path"])
  raw,current=ordinary_payload(path,{"bytes":row["bytes"],"sha256":row["sha256"]})
  require(os.access(path,os.X_OK),"current canonical tool is not executable")
  rows[name]={"name":name,"path":str(path),"old_stat":row["stat"],"current_stat":current["stat"],
       "identity":current["identity"],"delta":fixed_device_transition(row["stat"],current["stat"])}
  selected=Path(row["selected_path"])
  for link in row["symlink_chain"]:
   require(str(selected)==link["path"] and selected.is_symlink()
        and os.readlink(selected)==link["target"],"historical tool symlink target differs")
   current_stat=stamp(selected)
   rows[name+"-link"]={"name":name+"-link","path":str(selected),"old_stat":link["stat"],
       "current_stat":current_stat,"target":os.readlink(selected),
       "delta":fixed_device_transition(link["stat"],current_stat)}
   target=Path(link["target"]);selected=target if target.is_absolute() else selected.parent/target
  require(selected==path and Path(row["selected_path"]).resolve(strict=True)==path,
          "historical tool canonical resolution differs")
 require(set(info["include_directories"])=={"main-cc-include","compat-cc-include"},"both historical include lookups required")
 for name,row in sorted(info["include_directories"].items()):
  path=Path(row["canonical_path"])
  argv=["clang","--sysroot="+str(c.SYSROOT)]
  if name=="compat-cc-include":argv.append("--target=arm-linux-gnueabi")
  argv.append("-print-file-name=include")
  require(row["lookup_argv"]==argv and row["requested_path"]==str(path) and row["symlink_chain"]==[]
       and path.resolve(strict=True)==path and path.is_dir(),"historical include resolution differs")
  current=stamp(path)
  rows[name]={"name":name,"path":str(path),"old_stat":row["stat"],"current_stat":current,
              "delta":fixed_device_transition(row["stat"],current)}
 require(not os.path.lexists(c.SYSROOT)
      and info["sysroot"]=={"path":str(c.SYSROOT),"absent":True,"alias_created":False},
      "absent historical sysroot was recreated")
 require(observation["schema"]=="tb371fc-c2-restart-tool-observation-v1"
      and observation["historical_full_stat_qualification_passed"] is False
      and observation["current_tool_bytes_match_historical_pins"] is True
      and {r["name"]:r for r in observation["rows"]}==rows,
      "current tool metadata differs from the independently observed exact transition")
 return rows


def loaded_python_elfs():
 # The actual mapped interpreter/DSOs are recorded as a current-only binding.
 # Future dlopen/plugins are outside this diagnostic contract.
 paths=set()
 for line in Path("/proc/self/maps").read_text().splitlines():
  fields=line.split(None,5)
  if len(fields)!=6 or not fields[5].startswith("/"):continue
  require(not fields[5].endswith(" (deleted)"),"mapped deleted consumer file")
  path=Path(fields[5]).resolve(strict=True)
  with path.open("rb") as stream:magic=stream.read(4)
  if magic==b"\x7fELF":
   require(path.is_relative_to("/usr") and stamp(path)["st_dev"]==CURRENT_DEVICE,
           "consumer ELF outside the fixed read-only image")
   paths.add(path)
 executable=Path("/proc/self/exe").resolve(strict=True)
 require(executable in paths and paths,"actual Python executable mapping required")
 return {str(path):ordinary_payload(path)[1] for path in sorted(paths)}


@contextmanager
def control_namespace():
 previous=list(sys.path)
 try:
  sys.path.insert(0,str(CONTROL));yield
 finally:sys.path[:]=previous


def qualify(candidate,v2,minimal):
 with control_namespace():
  return _qualify(candidate,v2,minimal)


def _qualify(c,v2,minimal):
 require(Path(c.__file__).resolve()==CONTROL/"build_fresh_kernel.py","fixed historical producer module required")
 sealed_raw,sealed_id=ordinary_payload(MINIMAL,MINIMAL_SHA)
 require(json.loads(sealed_raw)==minimal and minimal["complete"] is True and minimal["passed"] is True,
         "exact completed minimal03 receipt required")
 historical=minimal["fresh_kernel_qualification"]
 record,record_id=c.read_json(c.WORK/"build-result.json",KERNEL_SHA)
 require(record["recipe"]==c.identifier(c.public(c.SELF,limit=1024**2))
      and record["outer_recipe"]==c.identifier(c.public(c.OUTER,c.REVIEWED_OUTER_SHA,1024**2))
      and record["control_sources"]==c.control_sources(record["recipe"]["sha256"],c.REVIEWED_OUTER_SHA),
      "historical producer/control bytes or metadata differ")
 require(record["input_qualification"]==historical["source_tool_namespace_qualification"],
         "sealed historical input contract differs")
 snap=record["input_qualification"]
 binding,binding_id=c.read_json(c.BINDING,c.REVIEWED_INPUT_BINDING_SHA,1024**2)
 require(snap["binding"]==c.identifier(binding_id)
      and binding["instance"]==snap["instance"] and binding["instance"]["Id"]==CONTAINER
      and binding["instance"]["Image"]==IMAGE and binding["instance"]["StartedAt"]!=STARTED
      and binding["ssd_root_identity"]==snap["ssd_root_identity"]
      and binding["resource_policy"]==snap["resource_policy"]==c.RESOURCE_POLICY
      and binding["inputs"]==snap["inputs"]==record["public_inputs_before"]==record["public_inputs_after"],
      "sealed build/source/tool binding differs")
 require({k:c.stamp(c.B)[k] for k in c.ROOT_KEYS}==binding["ssd_root_identity"],
         "SSD namespace changed")
 require(set(snap["inputs"])==set(c.PATHS),"complete historical public role set required")
 for role,path in c.PATHS.items():
  require(c.public(path,snap["inputs"][role],32*1024**2)==snap["inputs"][role],
          "historical public role changed: "+role)
 tool=c.load_public("restart_sealed_tool_checks",c.PATHS["tool_qualifier"],snap["inputs"]["tool_qualifier"])
 source=c.load_public("restart_sealed_source_checks",c.PATHS["source_qualifier"],snap["inputs"]["source_qualifier"])
 records={name:c.read_json(c.PATHS[name],snap["inputs"][name])[0] for name in
          ("provision_receipt","tool_receipt","tool_host_receipt","source_receipt","source_outer")}
 provision=tool.validate_provision(records["provision_receipt"],snap["inputs"]["provision_receipt"])
 tool_info=tool.validate_tools_qualification(records["tool_receipt"],snap["inputs"]["tool_receipt"])
 tool_host=tool.validate_tools_host_qualification(records["tool_host_receipt"],records["tool_receipt"],
                  snap["inputs"]["tool_host_receipt"],snap["inputs"]["tool_receipt"])
 source_info=source.validate_source_reconstruction(records["source_receipt"],records["source_outer"],
                  c.identifier(snap["inputs"]["source_receipt"]))
 require(provision=={"instance":binding["instance"],"ssd_root_identity":binding["ssd_root_identity"],
          "resource_policy":c.RESOURCE_POLICY}
      and tool_info==binding["tool_qualification"]==snap["tool_qualification"]
      and tool_host==binding["tool_host_qualification"]==snap["tool_host_qualification"]
      and source_info==binding["source_qualification"]==snap["source_qualification"],
      "historical pure source/tool/provision qualification differs")
 require(c.stamp(c.SOURCE)==source_info["candidate_root_stat"]
      and c.stamp(c.BASELINE)==source_info["baseline_root_stat"],
      "retained source namespace metadata changed")
 signatures,_=c.read_json(c.WORK/"module-signatures.json",record["offline_signature_result"])
 abi,_=c.read_json(c.WORK/"module-abi.json",record["offline_abi_result"])
 expected=c.validate_artifact_evidence(record,signatures,abi)
 installed=c.WORK/c.PREFIX
 require(sorted(str(p.relative_to(installed)) for p in installed.rglob("*.ko"))==expected,
         "sealed installed module cohort differs")
 for rel,wanted in record["modules"].items():c.public(c.WORK/rel,wanted)
 for name,wanted in record["artifacts"].items():c.public(c.WORK/"artifacts"/name,wanted)
 for name,wanted in (("source-inventory.json",c.SOURCE_ID),("final-source-inventory.json",c.SOURCE_ID),
          ("baseline-source-inventory.json",c.BASE_ID),("retained-source-inventory.json",c.BASE_ID)):
  c.public(c.WORK/name,wanted,32*1024**2)
 c.public(c.WORK/"expected-module-paths.json",c.MODULE_PATHS_ID,65536)
 cert=c.OUT/"certs/signing_key.x509"
 c.public(cert,record["new_signing_certificate"],1024**2)
 require(cert.read_bytes() in (c.WORK/"artifacts/Image").read_bytes(),"sealed Image/public certificate binding differs")
 c.public(c.OUT/".config",c.CONFIG_ID,1024**2)
 claim,claim_id=c.read_json(c.CLAIM,historical["joint"]["claim"],1024**2)
 outer,outer_id=c.read_json(c.OUTER_RESULT,historical["bounded_outer"],32*1024**2)
 joint=c.validate_outer(record,outer,c.identifier(record_id),claim,c.identifier(claim_id))
 require(historical["build_receipt"]==c.identifier(record_id)
      and historical["bounded_outer"]==c.identifier(outer_id) and historical["joint"]==joint,
      "sealed joint outer/producer chain differs")
 # The old contract is consumed as historical evidence, never reissued as a
 # successful current live-tool qualification.
 v2.module_contract(record,historical,c.WORK)
 host_raw,host_id=ordinary_payload(HOST,HOST_SHA)
 observed_raw,observed_id=ordinary_payload(OBSERVATION,OBSERVATION_SHA)
 epoch=validate_host_snapshot(json.loads(host_raw),live_epoch())
 tools=resumed_tools(c,tool_info,json.loads(observed_raw))
 consumer=loaded_python_elfs()
 return record,{"schema":SCHEMA,"historical_qualification":historical,
      "historical_live_qualification_passed":False,"historical_live_gate_failure":"live canonical tool metadata differs",
      "historical_process_continuity":False,"original_producer_reexecuted":False,
      "sealed_artifacts_unchanged":True,"current_consumer_binding_valid":True,
      "historical_pure_source_tool_outer_validators_reexecuted":True,
      "historical_public_role_bytes_and_full_stat_reverified":True,
      "current_tool_bytes_rehashed":True,"current_tools":tools,"current_epoch":epoch,
      "host_snapshot":host_id,"transition_observation":observed_id,"minimal_receipt":sealed_id,
      "current_python_mapped_elfs":consumer,
      "consumer_elf_scope":"Actual mapped interpreter and DSOs only; no future dlopen/plugin coverage is inherited.",
      "source_contents_rescanned":False,"private_key_read":False,"guest_executed":False}


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--output",type=Path,required=True)
 args=parser.parse_args()
 require(args.output.parent==B and args.output.name.startswith("restart-consumption-preflight-")
         and not args.output.exists(),"fresh diagnostic preflight receipt required")
 ordinary_payload(HERE/"build_fresh_minimal_initrd.py",BUILD_SHA)
 sys.path.insert(0,str(HERE))
 spec=importlib.util.spec_from_file_location("restart_minimal_inputs",HERE/"build_fresh_minimal_initrd.py")
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 v2=m.load(HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA,"restart_historical_media")
 candidate=v2.load_fresh_candidate(argparse.Namespace(kernel_work=m.KERNEL,fresh_producer_sha256=m.PRODUCER_SHA),
            lambda path,wanted=None:ordinary_payload(path,wanted)[1]["identity"])
 minimal=json.loads(ordinary_payload(MINIMAL,MINIMAL_SHA)[0])
 result={"schema":"tb371fc-restart-consumption-preflight-v1","complete":False,"passed":False,"guest_started":False}
 try:
  _,contract=qualify(candidate,v2,minimal)
  result.update(complete=True,passed=True,qualification=contract)
 except BaseException as error:
  result["error"]=repr(error);raise
 finally:
  with args.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
  print("RESTART_PREFLIGHT",result["complete"],result["passed"])


if __name__=="__main__":main()
