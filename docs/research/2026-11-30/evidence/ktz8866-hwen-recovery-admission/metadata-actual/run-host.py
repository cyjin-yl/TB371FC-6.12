#!/usr/bin/env python3
import base64,hashlib,json,os,signal,stat,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf/hwen-continuation03-metadata-selfcheck01-host")
CID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
NAME="/tb371fc-build-ssd-20261123"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
PREP="/build-hwen-91bf/hwen-control-recovery-01/hwen-continuation03-metadata-preparation01"
HARNESS_SHA="388d4bf0c7cdf3dba65549e1885b2095ff38ba55eb04d654a886e9bc3b7673a9"
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
started=time.monotonic();deadline=started+600;cancelled=None
record={"schema":"tb371fc-hwen-recovery-v3-metadata-admission-host-v1","complete":False,"passed":False,
 "started_utc":datetime.now(timezone.utc).isoformat(),"host_budget_seconds":600,
 "harness_client_seconds":420,"commands":[],"no_automatic_retry":True,"fixed_container":CID,
 "production_gates_bound":False,"whole_recovery_or_build_qualification_claimed":False}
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
 if time.monotonic()>=deadline:raise TimeoutError("host 600-second budget")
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
         and type(value["Pid"]) is int and value["Pid"]>0 and bool(value["StartedAt"]),"fixed C1 instance differs")
 return value
sources=[ROOT/"run.py",ROOT/"capture.py"]
record["source_before"]={str(path):ident(path) for path in sources};save()
try:
 record["instance_before"]=inspect("c1-before")
 row,raw=run("recovery-v3-metadata-harness",dock(["exec","-e","PYTHONOPTIMIZE=0","-e","PYTHONDONTWRITEBYTECODE=1",
  CID,"python3","-B",PREP+"/run_metadata_selfcheck.py","--harness-sha256",HARNESS_SHA]),420)
 record["harness_exit_code"]=row["exit_code"]
 caprow,capraw=run("capture-originals",dock(["exec",CID,"python3","-B","-c",(ROOT/"capture.py").read_text()]),120,5*1024*1024)
 require(caprow["exit_code"]==0,"original evidence capture failed")
 cap=json.loads(capraw);require(cap["schema"]=="tb371fc-hwen-recovery-v3-metadata-original-capture-v1","capture schema")
 out=ROOT/"actual-evidence";out.mkdir(mode=0o700);saved={}
 for name,item in cap["files"].items():
  require(name in {"result.json","build-result.json","metadata-tests.log"},"capture member set")
  if "raw_base64" not in item:saved[name]=item;continue
  data=base64.b64decode(item["raw_base64"],validate=True)
  require(len(data)==item["bytes"] and hashlib.sha256(data).hexdigest()==item["sha256"],"original raw identity mismatch")
  write_new(out/name,data);saved[name]={k:v for k,v in item.items() if k!="raw_base64"}
  saved[name]["local_copy"]=ident(out/name)
 record["captured"]=saved;record["all_three_captured"]=cap["all_three_present"]
 record["instance_after"]=inspect("c1-after")
 require(record["instance_before"]==record["instance_after"],"C1 instance changed")
 require(row["exit_code"]==0 and cap["all_three_present"],"recovery-v3-metadata harness failed or incomplete evidence")
 body=json.loads((out/"result.json").read_bytes());execution=json.loads((out/"build-result.json").read_bytes())
 require(body.get("complete") is True and body.get("passed") is True
         and body.get("completed_group_count")==12 and len(body.get("checks",[]))==12
         and all(v.get("passed") is True for v in body["checks"]) and body.get("optimize")==0
         and execution.get("complete") is True and execution.get("passed") is True,"recovery-v3-metadata terminal not qualified")
 require(execution.get("body_result",{}).get("sha256")==saved["result.json"]["sha256"]
         and execution.get("actual_child_already_reaped_ECHILD") is True
         and execution.get("body_pid_absent") is True and execution.get("source_before_after_equal") is True,
         "body/execution identity or actual wait evidence differs")
 require(all(r.get("child_reaped") is True and r.get("already_reaped_ECHILD") is True
             and r.get("exit_code")==0 and not r.get("forced_cleanup") for r in record["commands"]),"host client evidence incomplete")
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
