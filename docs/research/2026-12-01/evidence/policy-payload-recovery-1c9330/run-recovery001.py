#!/usr/bin/env python3
"""Reproduce one pinned policy payload in a fresh CT102-only generation."""
import ctypes, datetime, errno, hashlib, json, os, pathlib, signal, subprocess, time
ROOT=pathlib.Path("/work")
BASE=ROOT/"selinux-oomd-journal-cf805-20261129"
RECIPE=BASE/"recipe-recovery-1c9330-001"
BUILD=BASE/"recovery-1c9330-20261201-001"
EXPECTED_SHA="250a1e13c712ac62ec60638fd208062cb1164a809a5e12b3cb6f85206b698f75"
FIELDS=("st_dev","st_ino","st_mode","st_nlink","st_uid","st_gid","st_size","st_mtime_ns","st_ctime_ns")
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def statrow(p):
 s=p.lstat();return {k:getattr(s,k) for k in FIELDS}
def identity(p):
 before=statrow(p)
 with p.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
 if statrow(p)!=before:raise RuntimeError("input changed while hashing: "+str(p))
 return {"bytes":before["st_size"],"sha256":h,"stat":before}
def save(p,o):
 with p.open("x") as f:json.dump(o,f,sort_keys=True,indent=2);f.write("\n")
def group_members(pgid):
 rows=[]
 for p in pathlib.Path("/proc").iterdir():
  if not p.name.isdigit():continue
  try:
   raw=(p/"stat").read_text();fields=raw[raw.rfind(")")+2:].split()
   if int(fields[2])==pgid:rows.append({"pid":int(p.name),"ppid":int(fields[1]),"state":fields[0],"starttime":int(fields[19])})
  except (FileNotFoundError,ProcessLookupError,PermissionError):pass
 return rows
def reap_adopted():
 rows=[]
 while True:
  try:pid,status=os.waitpid(-1,os.WNOHANG)
  except ChildProcessError:return rows,True
  if pid==0:return rows,False
  rows.append({"pid":pid,"status":status})
libc=ctypes.CDLL(None,use_errno=True)
if libc.prctl(36,1,0,0,0)!=0:raise OSError(ctypes.get_errno(),"subreaper setup")
record={"schema":"tb371fc-exact-policy-payload-recovery-v1","started_utc":utc(),
 "container_name":"tb371fc-policy-recovery-1c9330",
 "container_id":"62d92dbfe90d4d43ea5a92a8f603f7b5a163f9c64cab7b5e5ef458ea15923b51",
 "container_image":"sha256:1634de814c5ab5dbcc333384cec85c94632bcf17878f77a45cdfb427a7dfaf20",
 "source_ref":"d46c87844519738eea80080169de460f3eface18",
 "historical_expected_policy":{"bytes":3835480,"sha256":EXPECTED_SHA},
 "complete":False,"passed":False,"policy_payload_recovered":False,
 "old_receipts_rewritten":False,"historical_qualification_recreated":False,
 "c2_kernel_qualified":False,"kernel_policy_loaded":False,"rootfs_booted":False,
 "physical_device_actions":False,"child_started":False,"child_reaped":False}
controls=[pathlib.Path(__file__),RECIPE/"build_policy.py",RECIPE/"tb371fc_oomd_journal.cil",
 ROOT/"expected-tool-closure.json",ROOT/"records/prepared-inputs.json",pathlib.Path("/usr/bin/qemu-aarch64")]
before={str(p):identity(p) for p in controls}
record["control_inputs_before"]=before
command=["/usr/bin/python3",str(RECIPE/"build_policy.py"),"--source-root","/inputs/fedora-rootfs","--work",str(BUILD),"--module",str(RECIPE/"tb371fc_oomd_journal.cil")]
record["argv"]=command
save(ROOT/"records/recovery001-started.json",record)
child=None
started=time.monotonic()
try:
 with (ROOT/"records/recovery001-driver.log").open("xb") as log:
  child=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  record.update(child_started=True,child_pid=child.pid,child_pgid=os.getpgid(child.pid))
  record["child_process_initial"]=group_members(child.pid)
  print(json.dumps({"phase":"policy-recovery-start","pid":child.pid,"work":str(BUILD)}),flush=True)
  try:record["child_exit_code"]=child.wait(timeout=2100)
  except subprocess.TimeoutExpired:
   record["timed_out"]=True
   os.killpg(child.pid,signal.SIGTERM)
   try:record["child_exit_code"]=child.wait(timeout=8)
   except subprocess.TimeoutExpired:
    os.killpg(child.pid,signal.SIGKILL);record["kill_required"]=True;record["child_exit_code"]=child.wait(timeout=8)
   raise RuntimeError("bounded policy build timed out")
  finally:record["child_reaped"]=child.returncode is not None
 if record["child_exit_code"]!=0:raise RuntimeError("policy builder nonzero exit")
 adopted,no_children=reap_adopted()
 record["adopted_reaped"]=adopted
 record["no_child_processes"]=no_children
 members=group_members(child.pid)
 record["group_members_after_exit"]=members
 if members or not no_children:raise RuntimeError("policy builder left owned processes")
 result_path=BUILD/"result.json"
 result=json.loads(result_path.read_bytes())
 record["builder_result_identity"]=identity(result_path)
 record["builder_status"]=result.get("status")
 record["semodule_exit_code"]=result.get("semodule_exit_code")
 record["source_inventory_unchanged_including_mtime_ctime"]=result.get("source_inventory_unchanged_including_mtime_ctime")
 record["source_complete_content_inventory_sha256"]=result.get("source_complete_content_inventory_sha256")
 expected=json.loads((ROOT/"expected-tool-closure.json").read_bytes())
 record["target_tool_closure_matches_historical"]=result.get("tool_closure")==expected
 if result.get("status")!="built_pending_delta_and_runtime_qualification" or result.get("semodule_exit_code")!=0:
  raise RuntimeError("builder did not complete the actual semodule build")
 if result.get("source_inventory_unchanged_including_mtime_ctime") is not True or result.get("source_complete_content_inventory_sha256")!="c0070c6fb7f209ed7e391d4707a1058caedbaf1ad96c076a17624661e5558b50":
  raise RuntimeError("original complete policy/store source inventory not qualified")
 if record["target_tool_closure_matches_historical"] is not True:raise RuntimeError("target ELF/data tool closure differs")
 if any(not x.get("accepted") or x.get("tool")=="load_policy" for x in result.get("external_tools",[])):
  raise RuntimeError("unexpected external policy helper")
 payload=BUILD/"candidate/etc/selinux/targeted/policy/policy.35"
 actual=identity(payload)
 record["recovered_policy"]={"path":str(payload),**actual}
 if actual["bytes"]!=3835480 or actual["sha256"]!=EXPECTED_SHA:raise RuntimeError("reconstructed policy differs from exact historical payload")
 record["control_inputs_after"]={str(p):identity(p) for p in controls}
 if record["control_inputs_after"]!=before:raise RuntimeError("control input changed")
 record["policy_payload_recovered"]=True
 record["passed"]=True
except Exception as exc:
 record["error"]=repr(exc)
finally:
 if child is not None:
  members=group_members(child.pid)
  if members:
   record["unexpected_live_cleanup"]=members
   record["passed"]=False
   try:os.killpg(child.pid,signal.SIGTERM)
   except ProcessLookupError:pass
   deadline=time.monotonic()+8
   while time.monotonic()<deadline:
    reaped,empty=reap_adopted()
    record.setdefault("cleanup_reaped",[]).extend(reaped)
    if not group_members(child.pid):break
    time.sleep(.1)
   if group_members(child.pid):
    try:os.killpg(child.pid,signal.SIGKILL);record["cleanup_kill_required"]=True
    except ProcessLookupError:pass
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
     reaped,empty=reap_adopted();record.setdefault("cleanup_reaped",[]).extend(reaped)
     if not group_members(child.pid):break
     time.sleep(.1)
  reaped,empty=reap_adopted()
  record.setdefault("cleanup_reaped",[]).extend(reaped)
  record["final_no_child_processes"]=empty
  record["final_group_members"]=group_members(child.pid)
  if not empty or record["final_group_members"]:record["passed"]=False
 record["complete"]=True
 record["finished_utc"]=utc()
 record["elapsed_seconds"]=time.monotonic()-started
 save(ROOT/"records/recovery001-result.json",record)
 print(json.dumps({k:record.get(k) for k in ["complete","passed","policy_payload_recovered","error","elapsed_seconds","child_exit_code","child_reaped","final_no_child_processes","final_group_members","recovered_policy"]}),flush=True)
raise SystemExit(0 if record["passed"] else 1)
