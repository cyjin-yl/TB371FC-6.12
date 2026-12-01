#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the same reference diagnostic with a separately qualified record-logging PID1."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

B=Path("/build-hwen-ssd-91bf")
HERE=B/"minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
MINIMAL=B/"fresh-minimal-record-initrd-01-1c9330"
RECORD_PRODUCER=B/"minimal-record-inputs01-1c9330/build_fresh_minimal_record_initrd.py"
RECORD_PRODUCER_SHA="96fa3aaeff39681da11672e228fba6329112a248f0d5e28f1b5754b9ca595111"
BUILD_SHA="97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
KERNEL_RESULT_SHA="ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68"
RESTART_HELPER=B/"qualify-restarted-kernel02.py"
RESTART_SHA="4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88"
MARKER="TB371FC_FRESH_MINIMAL_V1 "
PROFILES={
 "tb371fc":{"bundle":B/"qemu-pr111-runtime01-1c9330",
    "preparation":B/"qemu111-prepare01-1c9330/runtime-result.json",
    "schema":"tb371fc-qemu111-c2-board-runtime-preparation-v1",
    "manifest_sha":"6e037ba4c46d05952d9dbf0a89f034e0f6726d277afcf3ba94bb8b30521fcc0d",
    "binary_sha":"e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8",
    "memory_mib":8192,"cpus":8,"machine_args":["-M","tb371fc,ufs-enabled=off,hyp-timer-ppi=10,spmi-profile=reference",
      "-global","qcom-pdc.reference-version=0x20000",
      "-global","qcom-sm8250-llcc.enabled-reference=on"],
    "console_args":["earlycon=qcom_geni,0xa90000","console=ttyMSM0,115200n8"]},
 "virt":{"bundle":B/"qemu-pr114-a77-runtime01-1c9330",
    "preparation":B/"qemu114-a77-prepare01-1c9330/runtime-result.json",
    "schema":"tb371fc-qemu114-c2-a77-runtime-preparation-v1",
    "manifest_sha":"9fee48310e444b531840598e87ff9f5f889da40956caa7fda9a2368e5b1f9080",
    "binary_sha":"c57704914d6188472d099f9340a6771e0542df7d80b81abd105968b87d2918f3",
    "memory_mib":1024,"cpus":2,"machine_args":["-M","virt,gic-version=3","-cpu","cortex-a77"],
    "console_args":["earlycon=pl011,0x9000000","console=ttyAMA0,115200n8"]},
}


def require(value,message):
 if not value:raise ValueError(message)


def qualify_qmp_cpu_inventory(machine,cpus):
 """Account for every realized CPU, including the fixed native GMU core."""
 require(type(cpus) is list,"QMP CPU inventory must be a list")
 expected=[]
 if machine=="virt":
  application_count=2
  for index in range(2):
   expected.append((index,"/machine/unattached/device["+str(index)+"]",
      "cortex-a77-arm-cpu",{"cluster-id":0,"core-id":index,"socket-id":0,"thread-id":0}))
 elif machine=="tb371fc":
  application_count=8
  for index in range(8):
   expected.append((index,"/machine/cpu"+str(index),
      "cortex-a55-arm-cpu" if index<4 else "cortex-a77-arm-cpu",
      {"core-id":index,"socket-id":0,"thread-id":0}))
  expected.append((8,"/machine/gmu/armv7m/cpu","cortex-m3-arm-cpu",{}))
 else:raise ValueError("unqualified QMP machine")
 require(len(cpus)==len(expected),"QMP realized CPU set size differs")
 required_fields={"cpu-index","props","qom-path","qom-type","target","thread-id"}
 by_index={};threads=set()
 for row in cpus:
  require(type(row) is dict and set(row)==required_fields,"QMP CPU fields differ")
  index=row["cpu-index"];thread=row["thread-id"]
  require(type(index) is int and index not in by_index,"QMP CPU index is invalid or duplicated")
  require(type(thread) is int and thread>0 and thread not in threads,
          "QMP host CPU thread is invalid or duplicated")
  require(type(row["props"]) is dict and
          all(type(value) is int for value in row["props"].values()),
          "QMP topology properties must be exact integers")
  # QMP target names the emulator target; the GMU remains an ARMv7-M Cortex-M3.
  require(row["target"]=="aarch64","QMP target differs from the fixed binaries")
  by_index[index]=row;threads.add(thread)
 require(set(by_index)=={row[0] for row in expected},"QMP CPU index set differs")
 for index,path,qom_type,props in expected:
  row=by_index[index]
  require(row["qom-path"]==path and row["qom-type"]==qom_type and row["props"]==props,
          "QMP CPU role, path, type or topology differs at index "+str(index))
 return {"application_cpu_count":application_count,
         "auxiliary_cpu_count":len(expected)-application_count,
         "application_cpus":[by_index[i] for i in range(application_count)],
         "auxiliary_cpus":[by_index[i] for i in range(application_count,len(expected))],
         "all_realized_cpus_accounted_for":True}


def group_members(group):
 result=[]
 for path in Path("/proc").iterdir():
  if not path.name.isdigit():continue
  try:
   raw=(path/"stat").read_text();fields=raw[raw.rfind(")")+2:].split()
   if int(fields[2])==group:result.append(int(path.name))
  except (FileNotFoundError,ProcessLookupError):continue
 return sorted(result)


class MarkerLedger:
 def __init__(self,machine,suppliers):
  self.expected=[("pid1",1),("kernel-identity",1),("machine-"+machine,1),
    ("signature-enforcement",1),("module-sha256",84),
    ("early-suppliers",suppliers) if machine=="tb371fc" else ("early-suppliers-skipped-virt",0),
    ("unsigned-module-rejection",-129),("signed-module-live",1),("passed-"+machine,84)]
  self.rows=[];self.seen={};self.buffer=b"";self.duplicates=0
 def feed(self,chunk):
  self.buffer+=chunk
  require(len(self.buffer)<=1024**2,"serial partial line exceeded bound")
  while b"\n" in self.buffer:
   line,self.buffer=self.buffer.split(b"\n",1)
   text=line.decode("utf-8",errors="replace")
   if MARKER not in text:continue
   payload=text.split(MARKER,1)[1]
   row=json.loads(payload)
   require(isinstance(row,dict) and set(row)=={"phase","passed","value"}
      and type(row["value"]) is int and isinstance(row["phase"],str),
      "malformed guest marker")
   require(row["passed"] is True,"guest rejected phase "+row["phase"]+": "+str(row["value"]))
   phase=row["phase"]
   if phase in self.seen:
    require(row==self.seen[phase],"contradictory duplicate marker")
    self.duplicates+=1;continue
   require(len(self.rows)<len(self.expected) and
      (phase,row["value"])==self.expected[len(self.rows)],"guest marker order/value differs")
   self.seen[phase]=row;self.rows.append(row)
 @property
 def complete(self):return len(self.rows)==len(self.expected)


class QMP:
 def __init__(self,path,check,record,deadline):
  self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
  self.sock.settimeout(0.25);self.check=check;self.record=record
  self.deadline=deadline;self.buffer=b"";self.sequence=0
  try:
   while True:
    self.guard()
    try:self.sock.connect(str(path));break
    except (FileNotFoundError,ConnectionRefusedError,socket.timeout):time.sleep(0.05)
   greeting=self.read()
   require("QMP" in greeting,"QMP greeting required")
   record["greeting"]=greeting
   self.call("qmp_capabilities")
  except BaseException:
   self.sock.close();raise
 def guard(self):
  self.check()
  require(time.monotonic()<self.deadline,"owned QMP deadline reached")
 def read(self):
  while b"\n" not in self.buffer:
   self.guard()
   try:chunk=self.sock.recv(65536)
   except socket.timeout:continue
   if not chunk:raise EOFError("QMP EOF")
   self.buffer+=chunk
   require(len(self.buffer)<=1024**2,"QMP receive bound exceeded")
  line,self.buffer=self.buffer.split(b"\n",1)
  value=json.loads(line)
  require(isinstance(value,dict),"QMP object required")
  return value
 def call(self,name,arguments=None,quit_eof=False):
  self.guard();self.sequence+=1;tag="fresh-minimal-"+str(self.sequence)
  request={"execute":name,"id":tag}
  if arguments is not None:request["arguments"]=arguments
  self.sock.sendall((json.dumps(request)+"\r\n").encode())
  self.record.setdefault("requests",[]).append(request)
  while True:
   try:row=self.read()
   except EOFError:
    if quit_eof:return {"eof_after_quit":True}
    raise
   self.record.setdefault("messages",[]).append(row)
   require(len(self.record["messages"])<=1024,"QMP message bound exceeded")
   if "event" in row:continue
   require(row.get("id")==tag and "error" not in row and "return" in row,
           "QMP command failed or response identity differs: "+name)
   return row["return"]
 def close(self):self.sock.close()


def resources(memory_mib):
 root=Path("/sys/fs/cgroup")
 limit=int((root/"memory.max").read_text());swap=int((root/"memory.swap.max").read_text())
 current=int((root/"memory.current").read_text())
 stats=dict(line.split() for line in (root/"memory.stat").read_text().splitlines())
 inactive=int(stats["inactive_file"])
 available=int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                    if line.startswith("MemAvailable:")))*1024
 requested=memory_mib*1024**2
 require(limit==12*1024**3 and swap==0,"original C2 memory/swap policy differs")
 require(requested<=limit-2*1024**3 and available>=requested+1024**3,
         "logical guest RAM admission exceeds available memory")
 require(max(0,current-inactive)+requested<=limit-1024**3,
         "nonreclaimable C2 use leaves insufficient guest headroom")
 return {"memory_max":limit,"swap_max":swap,"memory_current":current,
  "inactive_file":inactive,"host_mem_available":available,"logical_guest_ram":requested,
  "ram_preallocated":False,"cpu_max":(root/"cpu.max").read_text().strip()}


def run(args):
 require(args.machine=="tb371fc","PDC, LLCC and SPMI reference entry point requires the tb371fc machine")
 require(args.machine in PROFILES and PROFILES[args.machine] is not None,
         "machine-specific artifact is not qualified")
 profile=PROFILES[args.machine]
 require(args.work.parent==B and args.work.is_absolute() and
         args.work.name.startswith("fresh-minimal-qemu-record-tb371fc-pdc-llcc-spmi-reference-") and
         not os.path.lexists(args.work),"fresh record-PID1 PDC, LLCC and SPMI reference output directly under B required")
 require(30<=args.timeout<=900,"bounded guest deadline required")
 require(re.fullmatch("[0-9a-f]{64}",args.minimal_result_sha256) and
         re.fullmatch("[0-9a-f]{64}",args.runtime_result_sha256),"explicit receipt pins required")
 sys.path.insert(0,str(HERE))
 import hashlib
 require(hashlib.sha256((HERE/"build_fresh_minimal_initrd.py").read_bytes()).hexdigest()==BUILD_SHA,
         "reviewed minimal producer differs")
 spec=importlib.util.spec_from_file_location("fresh_minimal_guest_inputs",HERE/"build_fresh_minimal_initrd.py")
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 v2=m.load(HERE/"build_native_display_fresh_hwen_media_v2.py",m.V2_SHA,"fresh_minimal_guest_runner")
 os.umask(0o077);args.work.mkdir(mode=0o700)
 record={"schema":"tb371fc-fresh-minimal-record-pdc-llcc-spmi-reference-guest-v1","complete":False,"passed":False,
  "started_utc":v2.utc(),"machine":args.machine,"commands":[],"qmp":{},
  "diagnostic_profile":"tb371fc-pdc-llcc-spmi-reference",
   "pid1_logging_generation":"single-kmsg-record-v1",
  "pdc_version_observed_on_physical_device":False,"emulated_pdc_reference_version":131072,
  "llcc_reference_enabled":True,"llcc_hardware_version_observed":False,
  "cache_coherence_verified":False,"default_board_profile_qualified":False,
  "spmi_profile":"reference","emulated_spmi_reference_version":1342177280,
  "spmi_version_observed_on_physical_device":False,
  "spmi_apid_map_observed_on_physical_device":False,"spmi_owners_observed_on_physical_device":False,
  "pmic_revision_observed_on_physical_device":False,
  "pmic_children_verified":False,"pmic_analog_behavior_verified":False,
  "spmi_usb_reference_requested":False,"spmi_io_reference_requested":False,
  "spmi_test_peripheral_requested":False,
  "physical_device_tested":False,"fedora_qualified":False,"selinux_qualified":False,
  "native_platform_probe_verified":False,"native_display_verified":False,
  "native_clock_power_verified":False,"private_key_read":False,
  "historical_live_qualification_passed":False,"historical_process_continuity":False}
 class GuestRunner(v2.MediaRunner):
  coordinator=None
  def checkpoint(self):v2.save(self.work/"guest-result.json",self.record)
  def base_check(self):super().check()
  def check(self):
   self.base_check()
   if self.coordinator is not None:self.coordinator.tick()
 runner=GuestRunner(args.work,record);runner.install()
 tracked={};ledger=None;stdout=args.work/"serial.log";stderr=args.work/"001-guest-qemu.stderr"
 def track(path,wanted=None):
  raw,entry=m.read_payload(path,wanted)
  require(str(path) not in tracked or tracked[str(path)]==entry,"tracked input changed between reads")
  tracked[str(path)]=entry;return raw
 try:
  record["recipe"]=m.pid(track(Path(__file__)))
  track(RECORD_PRODUCER,RECORD_PRODUCER_SHA)
  record_builder=m.load(RECORD_PRODUCER,RECORD_PRODUCER_SHA,"fresh_minimal_record_producer")
  minimal=json.loads(track(MINIMAL/"minimal-result.json",args.minimal_result_sha256))
  anchor=json.loads(track(record_builder.OLD_MINIMAL,record_builder.OLD_MINIMAL_ID))
  candidate=v2.load_fresh_candidate(argparse.Namespace(kernel_work=m.KERNEL,
          fresh_producer_sha256=m.PRODUCER_SHA),lambda p,w=None:m.pid(track(p,w)))
  track(RESTART_HELPER,RESTART_SHA)
  restart=m.load(RESTART_HELPER,RESTART_SHA,"fresh_minimal_sealed_restart")
  info,contract=restart.qualify(candidate,v2,anchor)
  record_builder.validate_completed(minimal,anchor,contract,RECORD_PRODUCER_SHA)
  require(minimal["archive"]["path"]==str(MINIMAL/"initramfs.cpio.gz"),
          "new record-initrd namespace differs")
  for name,old in minimal["public_inputs"].items():
   track(Path(name),old["identity"])
   require(tracked[name]==old,"record-initrd construction input or intermediate changed")
  record["minimal03_anchor"]=minimal["anchor_minimal03"]
  record["record_initrd_producer"]={"path":str(RECORD_PRODUCER),"sha256":RECORD_PRODUCER_SHA}
  record["record_initrd_public_inputs_rechecked"]=True
  record["sealed_kernel_qualification"]=contract
  record["minimal_result"]={"path":str(MINIMAL/"minimal-result.json"),"sha256":args.minimal_result_sha256}
  runtime=json.loads(track(profile["preparation"],args.runtime_result_sha256))
  require(runtime.get("schema")==profile["schema"] and runtime.get("complete") is True and
      runtime.get("passed") is True and runtime.get("public_inputs_unchanged") is True and
      all(r.get("child_reaped") is True and r.get("exit_code")==0 for r in runtime["commands"]),
      "actual runtime preparation required")
  bundle=profile["bundle"]
  manifest=json.loads(track(bundle/"runtime-manifest001.json",profile["manifest_sha"]))
  require((manifest["binary"]["sha256"] if args.machine=="virt" else manifest["binary_sha256"])==profile["binary_sha"],"machine-specific QEMU binary differs")
  for row in manifest["members"]:
   path=bundle/row["member"]
   require(path.resolve(strict=True)==path and path.is_relative_to(bundle),"runtime namespace differs")
   track(path,{"bytes":row["bytes"],"sha256":row["sha256"]})
  for name,old in runtime["public_inputs"].items():
   raw,current=m.read_payload(Path(name),old["identity"])
   require(current==old,"prepared runtime changed")
   tracked[name]=current
  image=m.KERNEL/"artifacts/Image";initrd=MINIMAL/"initramfs.cpio.gz"
  track(image,info["artifacts"]["Image"]);track(initrd,minimal["archive"]["compressed"])
  dt=m.DT_INPUTS/"runtime-dt/board-model-geni-console-rpmh-cx-hwen-v1.dtb"
  track(dt,minimal["runtime_dtb"])
  record["runtime_result"]={"path":str(profile["preparation"]),"sha256":args.runtime_result_sha256}
  record["resources_before"]=resources(profile["memory_mib"])
  sock=args.work/"qmp.sock";require(len(os.fsencode(sock))<104,"short owned QMP socket required")
  prefix=runtime["invocation_prefix"]
  expected_prefix=[str(bundle/"runtime-libs001/ld-linux-x86-64.so.2"),"--inhibit-cache",
      "--library-path",str(bundle/"runtime-libs001"),str(bundle/"qemu-system-aarch64")]
  require(prefix==expected_prefix,"explicit runtime loader invocation differs")
  commandline=profile["console_args"]+["rdinit=/init","module.sig_enforce=1",
       "rd.tb371fc.fresh-minimal="+args.machine,"loglevel=7","panic=-1","nokaslr"]
  argv=prefix+profile["machine_args"]+["-accel","tcg,thread=multi","-m",str(profile["memory_mib"]),
       "-smp",str(profile["cpus"]),"-display","none","-monitor","none","-serial","stdio",
       "-nic","none","-no-reboot","-kernel",str(image),"-initrd",str(initrd),
       "-append"," ".join(commandline),"-S","-qmp","unix:"+str(sock)+",server=on,wait=off"]
  if args.machine=="tb371fc":argv+=["-dtb",str(dt)]
  record["guest"]={"argv":argv,"started":False,"reaped":False,"exit_code":None,
      "ufs_enabled":False,"disk_attached":False,"guest_deadline_seconds":args.timeout}
  ledger=MarkerLedger(args.machine,len(minimal["dependency_contract"]["load_order"]))
  class Coordinator:
   def __init__(self):
    self.qmp=None;self.offset=0;self.deadline=None;self.ended=False;self.quit_deadline=None
   def bounded_check(self):
    runner.base_check()
    require(self.deadline is None or time.monotonic()<self.deadline,"guest deadline reached")
    require(not stderr.exists() or stderr.stat().st_size<=8*1024**2,"guest stderr bound reached")
   def tick(self):
    if not record["commands"] or record["commands"][-1]["name"]!="guest-qemu":return
    command=record["commands"][-1]
    if command.get("child_started") is not True:return
    pid=command["pid"];process=Path("/proc")/str(pid)
    self.bounded_check()
    if self.ended:
     require(not process.exists() or time.monotonic()<self.quit_deadline,"QEMU did not exit after owned QMP quit")
     if not process.exists():
      require(not group_members(pid),"owned QEMU process group remains after direct child exited")
     return
    require(process.exists(),"QEMU exited before its complete guest ledger")
    # The selected builtin TCG profiles do not need external helper processes.
    # A surprise descendant fails inside the existing runner's ownership scope.
    for task in (process/"task").iterdir():
     try:children=(task/"children").read_text().strip()
     except FileNotFoundError:continue
     require(not children,"unexpected QEMU helper process")
    if self.qmp is None:
     record["guest"].update(started=True,pid=pid,started_utc=command["started_utc"])
     self.deadline=time.monotonic()+args.timeout
     self.qmp=QMP(sock,self.bounded_check,record["qmp"],min(self.deadline,time.monotonic()+20))
     before=self.qmp.call("query-status")
     require(before.get("status") in ("prelaunch","paused") and before.get("running") is False,
             "guest must start stopped")
     cpus=self.qmp.call("query-cpus-fast")
     record["qmp"]["initial_status"]=before;record["qmp"]["cpus"]=cpus
     cpu_contract=qualify_qmp_cpu_inventory(args.machine,cpus)
     require(cpu_contract["application_cpu_count"]==profile["cpus"],"QMP application vCPU count differs")
     record["qmp"]["cpu_inventory_contract"]=cpu_contract
     self.qmp.deadline=self.deadline;self.qmp.call("cont")
    with stdout.open("rb") as log:
     log.seek(self.offset);chunk=log.read(65536);self.offset+=len(chunk)
    old=len(ledger.rows)
    if chunk:ledger.feed(chunk)
    record["markers"]=ledger.rows;record["duplicate_markers"]=ledger.duplicates
    if len(ledger.rows)!=old:runner.checkpoint()
    if ledger.complete:
     record["qmp"]["terminal_status"]=self.qmp.call("query-status")
     require(record["qmp"]["terminal_status"].get("running") is True,
             "guest PID1 marker must precede QMP termination")
     record["qmp"]["quit_requested"]=True
     record["qmp"]["quit_response"]=self.qmp.call("quit",quit_eof=True)
     self.ended=True;self.quit_deadline=time.monotonic()+10
  coordinator=Coordinator();runner.coordinator=coordinator
  try:
   runner.run("guest-qemu",argv,timeout=args.timeout+20,stdout_path=stdout,
              read_output=False,output_limit=32*1024**2)
  finally:
   runner.coordinator=None
   if coordinator.qmp is not None:coordinator.qmp.close()
   command=record["commands"][-1]
   record["guest"].update(reaped=command.get("child_reaped",False),
       exit_code=command.get("exit_code"),finished_utc=command.get("finished_utc"),
       owned_group_empty=not group_members(command["pid"]) if command.get("pid") else True)
  require(record["guest"]["reaped"] is True and record["guest"]["exit_code"]==0 and
          record["guest"]["owned_group_empty"] and coordinator.ended,
          "actual QMP termination, wait/reap and empty owned group required")
  require(ledger.complete,"complete guest marker ledger required")
  require(restart.qualify(candidate,v2,anchor)==(info,contract),
          "sealed kernel or current restart consumption binding changed during guest execution")
  for name,old in tracked.items():
   runner.check();_,now=m.read_payload(Path(name),old["identity"]);require(now==old,"public input changed during guest")
  record.update(complete=True,passed=True,guest_executed=True,public_inputs_unchanged=True,
      public_inputs=tracked,module_signature_runtime_verified=True,
      unsigned_module_errno=129,signed_autofs_live=True,
      early_supplier_modules_loaded=args.machine=="tb371fc",
      interpretation="New single-record PID1 logging generation; kernel/PID1, supplier module insertion and signed-module enforcement under the unchanged explicit QEMU PDC v2.0, four-bank LLCC and SPMI v5 references only; SPMI VERSION/APID/owners and PMIC revisions remain reference data; no default-board, physical-silicon, PMIC-child/analog, cache/coherence, Fedora, SELinux, platform-probe, clock/power or display qualification.")
 except BaseException as error:
  record["error"]=repr(error);raise
 finally:
  if ledger is not None:record["markers"]=ledger.rows;record["duplicate_markers"]=ledger.duplicates
  for name,path in (("serial",stdout),("stderr",stderr)):
   if path.exists():record[name]={"path":str(path),**v2.identity(path)}
  record["finished_utc"]=v2.utc();runner.close();runner.checkpoint()
 return record


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--machine",choices=("tb371fc",),required=True)
 parser.add_argument("--work",type=Path,required=True)
 parser.add_argument("--minimal-result-sha256",required=True)
 parser.add_argument("--runtime-result-sha256",required=True)
 parser.add_argument("--timeout",type=int,default=600)
 run(parser.parse_args())


if __name__=="__main__":main()
