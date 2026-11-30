#!/usr/bin/env python3
"""Reviewed-source host controller. Preparation only until root launches one job."""
import argparse,ast,base64,datetime,hashlib,json,os,signal,stat,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
PREP=ROOT/"hwen-bootstrap-dependencies-preparation01"
SELF=PREP/"qualify-bootstrap-dependencies-host.py"
ID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
NAME="/tb371fc-build-ssd-20261123"
EXPECTED_PID=2043602
EXPECTED_START="2026-11-25T18:00:08.385204118Z"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}},"Mounts":{{json .Mounts}}}'
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
JOBS={
 "tools":{"file":"qualify_tools.py","sha256":"6a0cb34d364b578b492a3d1af99e4a6ab3a021bb3643ba59cbb6e4540ac3cd05","host_seconds":420,"client_seconds":300,"worker_seconds":180,"receipt_limit":1048576,
          "output":"hwen-bootstrap-tools-qualification01","schema":"tb371fc-bootstrap-public-tools-qualification-v1"},
 "headers":{"file":"qualify_headers.py","sha256":"ef5d35f0b9a0659946bd5b0262b63b5f77fb1da1771e95c41f5f6d9584e11219","host_seconds":330,"client_seconds":210,"worker_seconds":90,"receipt_limit":262144,
          "output":"hwen-bootstrap-headers-qualification01","schema":"tb371fc-seven-selinux-headers-qualification-v1"}}
record={}
OUT=None
cancelled=None
sealed=False
deadline=None

def require(ok,message):
 if not ok:raise RuntimeError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save():
 raw=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
 tmp=OUT/'host-result.json.writing'
 with tmp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(tmp,OUT/'host-result.json')

def wait_client(proc,row,timeout):
 event={'called':'Popen.wait','timeout_seconds':timeout}
 row.setdefault('wait_calls',[]).append(event)
 try:code=proc.wait(timeout=timeout)
 except BaseException as error:
  event['error']=repr(error);raise
 event['returned_exit_code']=code
 row.update(exit_code=code,child_reaped=True)
 return code

def signal_client(proc,row,number):
 event={'signal':number}
 row.setdefault('signal_events',[]).append(event)
 if proc.returncode is not None:
  event['result']='skipped-already-reaped';return
 try:os.killpg(proc.pid,number);event['result']='sent'
 except ProcessLookupError:event['result']='group-gone'

def finish_client(proc,row):
 errors=[]
 try:signal_client(proc,row,signal.SIGTERM)
 except BaseException as error:errors.append(repr(error))
 try:wait_client(proc,row,1 if proc.returncode is not None else 5)
 except subprocess.TimeoutExpired:
  try:signal_client(proc,row,signal.SIGKILL)
  except BaseException as error:errors.append(repr(error))
  try:wait_client(proc,row,1)
  except BaseException as error:errors.append(repr(error))
 except BaseException as error:errors.append(repr(error))
 if errors:row['cleanup_error']='; '.join(errors)
 if row.get('child_reaped') is not True:
  row.update(child_reaped=False,exit_code=None)
  row.setdefault('cleanup_error','owned host client was not reaped within bounded waits')

def run(name,argv,*,input_text=None,timeout=45):
 row={'name':name,'argv':argv,'started_utc':now(),'timeout_seconds':timeout,
      'child_started':False,'child_reaped':False,'exit_code':None}
 record['commands'].append(row);save()
 log=OUT/(name+'.log');proc=None;inp=None
 try:
  if input_text is not None:
   input_path=OUT/(name+'.input.py')
   with input_path.open('xb') as f:f.write(input_text.encode());f.flush();os.fsync(f.fileno())
   inp=input_path.open('rb')
  with log.open('xb') as stream:
   proc=subprocess.Popen(argv,stdin=inp if inp is not None else subprocess.DEVNULL,
                         stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   row.update(child_started=True,pid=proc.pid);save()
   deadline=time.monotonic()+timeout
   # Polling does the ordinary waitpid without accumulating repeated one-second
   # timeout rows. One explicit bounded Popen.wait confirms the final status.
   while proc.poll() is None:
    if time.monotonic()>=deadline:raise TimeoutError('owned host client deadline exceeded')
    if os.fstat(stream.fileno()).st_size>64*1024**2:raise RuntimeError('host client log exceeded 64 MiB')
    time.sleep(0.2)
   wait_client(proc,row,1)
   stream.flush();os.fsync(stream.fileno())
  require(row['exit_code']==0,'host orchestration command failed: '+name)
  raw=log.read_bytes()
  require(len(raw)<=64*1024**2,'bounded host output required')
  row.update(stdout_bytes=len(raw),stdout_sha256=hashlib.sha256(raw).hexdigest())
  return raw
 except BaseException as error:
  row['error']=repr(error)
  if proc is not None:
   row['remote_state_requires_inspection']=True
   finish_client(proc,row)
  raise
 finally:
  if inp is not None:inp.close()
  row['finished_utc']=now();save()

def stamp(path):
 s=Path(path).lstat();return {k:getattr(s,k) for k in KEYS}
def identity(path,wanted,limit=131072):
 p=Path(path);before=stamp(p)
 require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"])
         and before["st_nlink"]==1 and before["st_size"]<=limit,"bounded reviewed public source")
 raw=p.read_bytes();require(stamp(p)==before and hashlib.sha256(raw).hexdigest()==wanted,
                           "reviewed source changed")
 return raw,{"path":str(p),"bytes":len(raw),"sha256":wanted,"stat":before}
def remaining(cap):
 require(cancelled is None,"host cancelled")
 left=deadline-time.monotonic();require(left>0,"host working deadline")
 return min(left,cap)
def handle(number,unused):
 global cancelled
 if not sealed and cancelled is None:
  cancelled=number;raise InterruptedError("host cancelled")
def alarm(number,unused):raise TimeoutError("host overall deadline")
def inspect(name):
 raw=run(name,PREFIX+["docker","inspect","--type","container","--format",INSPECT_FORMAT,ID],
         timeout=remaining(45))
 require(len(raw)<=65536,"bounded fixed-instance inspection")
 value=json.loads(raw)
 require(set(value)=={"Id","Name","Running","Pid","StartedAt","Image","Mounts"}
         and value["Id"]==ID and value["Name"]==NAME and value["Running"] is True
         and type(value["Pid"]) is int and value["Pid"]==EXPECTED_PID
         and value["StartedAt"]==EXPECTED_START and value["Image"]==IMAGE,
         "fixed C1 identity differs; no fallback")
 require(isinstance(value["Mounts"],list),"actual mounts required")
 return value
def save_worker(raw,limit):
 require(len(raw)<=limit,"bounded original worker receipt")
 p=OUT/"worker-result.json"
 with p.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==raw,"worker receipt copy differs")
 return {"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":stamp(p)}
def validate_worker(body,job,worker_id):
 require(body.get("schema")==job["schema"] and body.get("complete") is True
         and body.get("passed") is True and body.get("terminal") is True
         and body.get("cancelled_signal") is None and not body.get("error")
         and not body.get("publication_error"),"actual worker must complete normally")
 require(body.get("recipe")=={k:worker_id[k] for k in ("path","bytes","sha256")},
         "actual worker source descriptor")
 require(type(body.get("elapsed_seconds")) in (int,float)
         and 0<=body["elapsed_seconds"]<job["worker_seconds"]
         and body.get("working_budget_seconds")==job["worker_seconds"],"worker deadline proof")
 commands=body.get("commands")
 require(isinstance(commands,list),"actual command records")
 require(all(r.get("child_started") is True and r.get("child_reaped") is True
             and r.get("already_reaped_ECHILD") is True and r.get("exit_code")==0
             and not r.get("forced_cleanup") and not r.get("cleanup_error") and not r.get("error")
             and r.get("pidfd_opened") is True and r.get("pidfd_closed") is True for r in commands),
         "every actual owned query must be reaped without forced cleanup")
 require(body.get("old_initramfs_archives_read") is False and body.get("private_key_read") is False
         and body.get("guest_executed") is False and body.get("no_compile") is True,"bounded qualification scope")
 if job["schema"]=="tb371fc-bootstrap-public-tools-qualification-v1":
  require(len(commands)==3 and body.get("source_identities_unchanged") is True
          and body.get("tools_before")==body.get("tools_after") and body.get("new_elf_built") is False,
          "tool query/input closure")
 else:
  require(len(commands) in (0,1) and body.get("header_count")==7 and body.get("header_bytes_total")==65850
          and body.get("input_identities_unchanged") is True
          and body.get("rpm")==body.get("rpm_after") and body.get("headers_before")==body.get("headers_after")
          and body.get("terminal_publication",{}).get("published") is True
          and body.get("package_installed") is False and body.get("rpm_gpg_signature_verified") is False,
          "fixed public header qualification closure")
def main():
 global OUT,record,deadline,sealed,cancelled
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--job",choices=tuple(JOBS),required=True)
 parser.add_argument("--recipe-sha256",required=True)
 args=parser.parse_args();job=JOBS[args.job]
 require(len(args.recipe_sha256)==64 and all(c in "0123456789abcdef" for c in args.recipe_sha256),
         "explicit reviewed host source digest")
 unused,self_id=identity(SELF,args.recipe_sha256)
 source,worker_id=identity(PREP/job["file"],job["sha256"])
 compile(source,str(PREP/job["file"]),"exec")
 require(not os.path.lexists(ROOT/job["output"]),"exclusive new host output; no retry")
 OUT=ROOT/job["output"];OUT.mkdir(mode=0o700)
 started=time.monotonic();deadline=started+job["host_seconds"]
 record={"schema":"tb371fc-bootstrap-dependency-host-v1","job":args.job,"complete":False,"passed":False,
         "launched":None,"started_utc":now(),"host_budget_seconds":job["host_seconds"],"commands":[],
         "source_before":{"host":self_id,"worker":worker_id},"commands_retried":False,
         "fixed_container_id":ID,"remote_output_root":"/build-hwen-91bf/hwen-control-recovery-01/hwen-bootstrap-headers-01" if args.job=="headers" else None,
         "old_initramfs_archives_read":False,"guest_executed":False}
 for number in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(number,handle)
 signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,job["host_seconds"])
 published=False
 try:
  save();before=inspect("fixed-instance-before");record["instance_before"]=before;save()
  # The remote bootstrap hashes actual full worker bytes before executing them.
  input_program=(
   "import base64,hashlib,json\n"
   "raw=base64.b64decode("+repr(base64.b64encode(source).decode("ascii"))+",validate=True)\n"
   "wanted="+repr({k:worker_id[k] for k in ("path","bytes","sha256")})+"\n"
   "if len(raw)!=wanted['bytes'] or hashlib.sha256(raw).hexdigest()!=wanted['sha256']:raise RuntimeError('worker transport identity')\n"
   "scope={'__name__':'__main__','__file__':'<host-pinned-"+args.job+"-worker>','_ACTUAL_RECIPE_ID':wanted}\n"
   "exec(compile(raw,scope['__file__'],'exec'),scope)\n")
  record["remote_bootstrap"]={"bytes":len(input_program.encode()),"sha256":hashlib.sha256(input_program.encode()).hexdigest()}
  raw=run("qualify-"+args.job,PREFIX+["docker","exec","-i","-w","/",ID,
                                   "env","PYTHONOPTIMIZE=0","python3","-u","-B","-"],
          input_text=input_program,timeout=remaining(job["client_seconds"]))
  record["worker_result"]=save_worker(raw,job["receipt_limit"])
  body=json.loads(raw);validate_worker(body,job,worker_id)
  record["worker_qualified"]=True
  after=inspect("fixed-instance-after");record["instance_after"]=after
  require(before==after,"fixed instance/mounts changed")
  unused,host_after=identity(SELF,args.recipe_sha256)
  unused,worker_after=identity(PREP/job["file"],job["sha256"])
  record["source_after"]={"host":host_after,"worker":worker_after}
  require(record["source_after"]==record["source_before"],"reviewed source identities changed")
  remaining(1);record.update(complete=True,passed=True)
 except BaseException as exc:
  signal.setitimer(signal.ITIMER_REAL,0)
  record.update(complete=False,passed=False,error=repr(exc))
 finally:
  signal.setitimer(signal.ITIMER_REAL,0)
  # Preserve a failed worker's already existing output; never execute it again.
  log=OUT/("qualify-"+args.job+".log")
  if "worker_result" not in record and log.is_file():
   try:
    st=stamp(log);require(st["st_size"]<=job["receipt_limit"],"failed worker log bounded")
    raw=log.read_bytes();require(stamp(log)==st,"failed worker log changed")
    record["worker_original_log"]={"path":str(log),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":st}
    body=json.loads(raw)
    record["worker_result"]=save_worker(raw,job["receipt_limit"])
    record["worker_failed_status"]={"complete":body.get("complete"),"passed":body.get("passed"),"error":body.get("error")}
   except BaseException as exc:record["worker_original_log_capture_error"]=repr(exc)
  record["launched"]=any(r.get("name")=="qualify-"+args.job and r.get("child_started") is True for r in record["commands"])
  record["elapsed_seconds"]=time.monotonic()-started;record["finished_utc"]=now()
  oldmask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT,signal.SIGHUP})
  pending=signal.sigpending()&{signal.SIGTERM,signal.SIGINT,signal.SIGHUP}
  number=cancelled if cancelled is not None else (min(pending) if pending else None)
  record["cancelled_signal"]=number
  if number is not None or record["elapsed_seconds"]>=job["host_seconds"]:
   record.update(complete=False,passed=False);record.setdefault("error","host cancellation/deadline before seal")
  record["terminal_sealed"]=True;sealed=True
  try:save();published=True
  finally:signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
  raw=(OUT/"host-result.json").read_bytes()
  print(json.dumps({"path":str(OUT/"host-result.json"),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                    "complete":record["complete"],"passed":record["passed"],"published":published,
                    "error":record.get("error")},sort_keys=True),flush=True)
 return 0 if published and record["complete"] and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
