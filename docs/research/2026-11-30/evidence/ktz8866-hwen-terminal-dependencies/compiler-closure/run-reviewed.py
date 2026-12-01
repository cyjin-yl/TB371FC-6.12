#!/usr/bin/env python3
import base64,hashlib,json,os,signal,stat,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf/hwen-compiler-closure-construction01-host")
CID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
NAME="/tb371fc-build-ssd-20261123"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
PREP="/build-hwen-91bf/hwen-control-recovery-01/hwen-compiler-closure-preparation01"
CONSTRUCTOR_SHA="ca3077a3fc363b7ed73e67e8f38679eade4f9a3bd66a3b00a0a12fc154c15f28"
CLOSURE={"bytes":10058,"sha256":"d95416b747a11486e5696c7929504b6c194a3a9447a86e0fbb4db87ba4691c28"}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
started=time.monotonic();deadline=started+480;cancelled=None
record={"schema":"tb371fc-hwen-compiler-closure-construction-host-v1","complete":False,"passed":False,
 "started_utc":datetime.now(timezone.utc).isoformat(),"host_budget_seconds":480,
 "constructor_client_seconds":300,"commands":[],"no_automatic_retry":True,"fixed_container":CID,
 "production_gates_bound":False,"whole_recovery_or_build_qualification_claimed":False,
 "compiler_namespace_scope":"fixed-current-C1-only","new_container_live_qualification":False,
 "baseline_recovery_qualification_claimed":False}
def utc():return datetime.now(timezone.utc).isoformat()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def ident(path):
 a=path.lstat();raw=path.read_bytes();b=path.lstat()
 require({k:getattr(a,k) for k in KEYS}=={k:getattr(b,k) for k in KEYS},"host source changed")
 return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":{k:getattr(b,k) for k in KEYS}}
def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def save():
 temp=ROOT/"host-result.json.writing";write_new(temp,(json.dumps(record,indent=2,sort_keys=True)+"\n").encode())
 os.replace(temp,ROOT/"host-result.json")
def cancel(sig,frame):
 global cancelled
 if cancelled is None:cancelled=sig
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,cancel)
def check():
 if cancelled is not None:raise InterruptedError("host cancelled")
 if time.monotonic()>=deadline:raise TimeoutError("host 480-second budget")
def run(name,args,seconds,limit=1024*1024):
 check();row={"name":name,"argv":args,"timeout_seconds":seconds,"child_started":False,"child_reaped":False,
  "exit_code":None,"forced_cleanup":False,"started_utc":utc()};record["commands"].append(row);save()
 proc=None;logpath=ROOT/(name+".log");begin=time.monotonic()
 with logpath.open("xb") as log:
  try:
   proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
   row.update(pid=proc.pid,child_started=True);save()
   end=min(deadline,begin+seconds)
   while proc.poll() is None:
    check()
    if time.monotonic()>=end:raise TimeoutError(name+" client deadline")
    if log.tell()>limit:raise ValueError(name+" log limit")
    time.sleep(.1)
   row["exit_code"]=proc.wait(timeout=1);row["wait_calls"]=[{"called":"Popen.wait","timeout_seconds":1,"returned_exit_code":row["exit_code"]}]
   row["child_reaped"]=True
   try:os.waitpid(proc.pid,os.WNOHANG)
   except ChildProcessError:row["already_reaped_ECHILD"]=True
   else:raise ValueError("host client wait/reap evidence differs")
  except BaseException as error:
   row["error"]=repr(error)
   if proc is not None and proc.returncode is None:
    row["forced_cleanup"]=True;row["remote_state_requires_inspection"]=True
    for sig,seconds_wait in ((signal.SIGTERM,5),(signal.SIGKILL,5)):
     if proc.returncode is not None:break
     try:os.killpg(proc.pid,sig)
     except ProcessLookupError:pass
     row.setdefault("signal_events",[]).append(signal.Signals(sig).name)
     try:proc.wait(timeout=seconds_wait)
     except subprocess.TimeoutExpired:pass
   raise
  finally:
   if proc is not None:
    row.update(exit_code=proc.returncode,child_reaped=proc.returncode is not None)
    if proc.returncode is not None:
     try:os.waitpid(proc.pid,os.WNOHANG)
     except ChildProcessError:row["already_reaped_ECHILD"]=True
   log.flush();os.fsync(log.fileno());row.update(finished_utc=utc(),elapsed_seconds=time.monotonic()-begin)
   row["log"]=ident(logpath);save()
  require(logpath.stat().st_size<=limit,"completed log limit")
 return row,logpath.read_bytes()
def dock(args):return ["sudo","-n","/usr/sbin/pct","exec","102","--","docker",*args]
fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Image":{{json .Image}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}}}'
def inspect(name):
 row,raw=run(name,dock(["inspect","--format",fmt,CID]),45)
 require(row["exit_code"]==0,"container inspect failed");value=json.loads(raw)
 require(value["Id"]==CID and value["Name"]==NAME and value["Image"]==IMAGE and value["Running"] is True
         and type(value["Pid"]) is int and value["Pid"]==2043602
         and value["StartedAt"]=="2026-11-25T18:00:08.385204118Z","fixed C1 instance differs")
 return value
sources=[ROOT/"run-reviewed.py",ROOT/"capture.py"]
record["source_before"]={str(path):ident(path) for path in sources}
for name in ("execution-start.json","host-result.json","host-result.json.writing","actual-evidence",
             "c1-before.log","compiler-closure-constructor.log","capture-originals.log","c1-after.log"):
 require(not os.path.lexists(ROOT/name),"fresh host execution namespace required: "+name)
write_new(ROOT/"execution-start.json",(json.dumps({"schema":"tb371fc-hwen-compiler-closure-host-start-v1",
 "started_utc":utc(),"host_pid":os.getpid(),"constructor_sha256":CONSTRUCTOR_SHA,
 "expected_closure":CLOSURE},sort_keys=True)+"\n").encode())
save()
try:
 record["instance_before"]=inspect("c1-before")
 row,raw=run("compiler-closure-constructor",dock(["exec","-e","PYTHONOPTIMIZE=0","-e","PYTHONDONTWRITEBYTECODE=1",
  CID,"python3","-B",PREP+"/construct_compiler_closure.py","--recipe-sha256",CONSTRUCTOR_SHA,
  "--expected-closure-sha256",CLOSURE["sha256"]]),300)
 record["constructor_exit_code"]=row["exit_code"]
 stdout_id=ident(ROOT/"compiler-closure-constructor.log")
 require(stdout_id["bytes"]==len(raw) and stdout_id["sha256"]==hashlib.sha256(raw).hexdigest(),"original stdout identity differs")
 caprow,capraw=run("capture-originals",dock(["exec",CID,"python3","-B","-c",(ROOT/"capture.py").read_text()]),120,3*1024*1024)
 require(caprow["exit_code"]==0,"original evidence capture failed")
 cap=json.loads(capraw);require(cap["schema"]=="tb371fc-hwen-compiler-closure-original-capture-v1"
  and set(cap["files"])=={"compiler-closure.json","build-result.json"},"capture schema/member set")
 out=ROOT/"actual-evidence";out.mkdir(mode=0o700);saved={}
 for name,item in cap["files"].items():
  if "raw_base64" not in item:saved[name]=item;continue
  data=base64.b64decode(item["raw_base64"],validate=True)
  require(len(data)==item["bytes"] and hashlib.sha256(data).hexdigest()==item["sha256"],"original raw identity mismatch")
  write_new(out/name,data);saved[name]={k:v for k,v in item.items() if k!="raw_base64"}
  saved[name]["namespace"]="fixed-C1"
  saved[name]["local_copy"]=ident(out/name)
 write_new(out/"constructor-stdout.json",raw)
 saved["constructor-stdout.json"]={**stdout_id,"namespace":"doesvm-host","local_copy":ident(out/"constructor-stdout.json")}
 require(sum(item.get("bytes",0) for item in saved.values())<=3*1024*1024,"all three raw originals exceed aggregate")
 record["captured"]=saved;record["all_three_captured"]=cap["all_two_present"] and "constructor-stdout.json" in saved
 record["instance_after"]=inspect("c1-after")
 require(record["instance_before"]==record["instance_after"],"C1 instance changed")
 require(row["exit_code"]==0 and record["all_three_captured"],"compiler closure constructor failed or incomplete evidence")
 require({k:saved["compiler-closure.json"][k] for k in ("bytes","sha256")}==CLOSURE,"formal closure is not exact d954")
 closure=json.loads((out/"compiler-closure.json").read_bytes())
 execution=json.loads((out/"build-result.json").read_bytes());summary=json.loads(raw)
 require(summary.get("complete") is True and summary.get("passed") is True
  and summary.get("terminal_published") is True and summary.get("compiler_closure_published") is True
  and summary.get("result_path")=="/build-hwen-91bf/hwen-control-recovery-01/hwen-compiler-closure-construction01/build-result.json"
  and not summary.get("error"),"constructor stdout does not report qualified terminal")
 require(execution.get("schema")=="tb371fc-hwen-compiler-closure-construction-v1"
  and execution.get("complete") is True and execution.get("passed") is True
  and execution.get("cancelled_signal") is None and execution.get("budget_seconds")==180
  and execution.get("elapsed_seconds",180)<180 and execution.get("commands")==[]
  and execution.get("compiler_closure_published") is True
  and execution.get("no_child_before_ECHILD") is True and execution.get("no_child_after_ECHILD") is True
  and execution.get("audit")=={"spawn":0,"file_access":0,"production_entrypoint":0},
  "constructor terminal lifecycle/scope not qualified")
 require(execution.get("recipe")=={"path":PREP+"/construct_compiler_closure.py","bytes":17022,"sha256":CONSTRUCTOR_SHA},
  "constructor source identity differs")
 require(all(execution.get(k) is False for k in ("production_sources_promoted","production_gates_bound",
  "recovery_manifest_created","baseline_qualifier_invoked","kernel_build_or_compiler_query_invoked",
  "fresh_source_tree_inventory_performed","module_key_media_or_guest_payload_read",
  "whole_recovery_or_kernel_qualification_claimed")),"constructor scope expanded")
 require(execution.get("source_before_after_equal") is True
  and execution.get("source_before")==execution.get("source_after")
  and execution.get("evidence_before_final_equal") is True
  and len(execution.get("evidence_before",{}))==11
  and execution.get("evidence_before")==execution.get("evidence_final"),"constructor input identities changed")
 cid=saved["compiler-closure.json"]
 require(execution.get("compiler_closure")=={"path":cid["path"],"bytes":cid["bytes"],"sha256":cid["sha256"],"stat":cid["stat_before"]}
  and cid["stat_before"]==cid["stat_after"] and cid["stat_after"]["st_nlink"]==1,
  "canonical closure payload/full9stat differs from constructor")
 require(closure.get("schema")=="tb371fc-hwen-compiler-sysroot-closure-v2"
  and closure.get("complete") is True and closure.get("passed") is True
  and closure.get("evidence")==execution["evidence_before"],"actual formal compiler closure differs")
 require(all(r.get("child_reaped") is True and r.get("already_reaped_ECHILD") is True
             and type(r.get("exit_code")) is int and r["exit_code"]==0
             and not r.get("forced_cleanup") for r in record["commands"]),"host client evidence incomplete")
 record["current_C1_compiler_closure"]=execution["compiler_closure"]
 record["constructor_result_identity"]={k:saved["build-result.json"][k] for k in ("path","bytes","sha256")}
 check();record.update(complete=True,passed=True)
except BaseException as error:
 record.update(complete=False,passed=False,error=repr(error))
finally:
 try:
  record["source_after"]={str(path):ident(path) for path in sources}
  record["source_before_after_equal"]=record["source_before"]==record["source_after"]
  require(record["source_before_after_equal"],"host source changed")
 except BaseException as error:record.update(complete=False,passed=False,final_check_error=repr(error))
 record.update(finished_utc=utc(),elapsed_seconds=time.monotonic()-started,cancelled_signal=cancelled)
 if cancelled is not None or time.monotonic()>=deadline:record.update(complete=False,passed=False)
 save();print(json.dumps({"complete":record["complete"],"passed":record["passed"],"error":record.get("error"),"result":ident(ROOT/"host-result.json")},sort_keys=True),flush=True)
raise SystemExit(0 if record["passed"] else 1)
