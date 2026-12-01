#!/usr/bin/env python3
"""UNBOUND v2 controller preparation; original remote ownership remains unresolved."""
import argparse,ast,datetime,hashlib,json,os,re,signal,stat,subprocess,sys,time,traceback
from pathlib import Path

ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
PREP=ROOT/"hwen-fedora-ancestor-qualification02-bound-preparation01"
ORIGINAL_PREP=ROOT/"hwen-fedora-ancestor-qualification-preparation01"
REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA="d5f20ce1a955705265b55e66138903960b3e2ad16094a6ddee7531198ae076a0"
EVENT_LOG_LIMIT=524288
EVENT_SCHEMA="tb371fc-fedora-v5-qualification-event-v2"
SELF=PREP/"qualify_v5_v2_host.py"
WORKER=PREP/"qualify_v5_v2.py"
WORKER_SHA="805208186d80243e5aacad3ef7b00db7b4f7896e3e12797d578a3416b1435614"
OUT=ROOT/"hwen-fedora-ancestor-qualification02"
ORIGIN=ROOT/"hwen-fedora-ancestor-read01/host-result.json"
ORIGIN_SHA="561c93feb1799bb4dd8f3b1f2385fced2c52527b6bbe3bb249f6ddd84987a753"
REFERENCE=ORIGINAL_PREP/"reference/stage_r5_fedora.py"
REFERENCE_SHA="4a4f8ea16a154b6ef2cfcb49766412c99df5d3ca3945cfc691841f3a8060fbfb"
HISTORY=ORIGINAL_PREP/"reference/fedora-source-copy-quiescent.json"
HISTORY_SHA="c385dc8b5cab3a068ba18d4cb385f31beb401f8e51e83d8adfd9e2008955d75f"
ID="1b1381050decaa1cb54724e4cdd719b9bb5740898c374b5092b645c3e7b6c1a1"
NAME="/tb371fc-build-20261123"
EXPECTED_PID=2053325
EXPECTED_START="2026-11-25T18:03:17.129124046Z"
IMAGE="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
VOLUME="/tank/docker/doescontainer/docker/volumes/tb371fc-build-20261123/_data"
TARGET="/work/fedora-input-system-v5/rootfs"
EXPECTED_BYTES=1323141120
EXPECTED_SHA="1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96"
ACL_SHA="fc742256255ddf9fd3878c1a93c0a2f49b1f9cf2793a30b23ea9d64ea5740aff"
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}},"Mounts":{{json .Mounts}}}'
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
HOST_SECONDS=2100
WORKER_CLIENT_SECONDS=1950
record={}
cancelled=None
sealed=False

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
   last_synced_size=0
   # Polling does the ordinary waitpid without accumulating repeated one-second
   # timeout rows. One explicit bounded Popen.wait confirms the final status.
   while proc.poll() is None:
    if cancelled is not None:raise InterruptedError('qualification host cancelled')
    size=os.fstat(stream.fileno()).st_size
    if name=='v5-canonical-qualification':
     require(size<=EVENT_LOG_LIMIT,'bounded worker JSONL log')
     if size!=last_synced_size:
      stream.flush();os.fsync(stream.fileno());last_synced_size=size
      row['event_log_bytes_last_synced']=size;save()
    if time.monotonic()>=deadline:raise TimeoutError('owned host client deadline exceeded')
    if os.fstat(stream.fileno()).st_size>64*1024**2:raise RuntimeError('host client log exceeded 64 MiB')
    time.sleep(0.2)
   wait_client(proc,row,1)
   stream.flush();os.fsync(stream.fileno())
  require(row['exit_code']==0,'host orchestration command failed: '+name)
  limit=EVENT_LOG_LIMIT if name=='v5-canonical-qualification' else 64*1024**2
  require(log.stat().st_size<=limit,'bounded host log before reading')
  raw=log.read_bytes()
  require(len(raw)<=limit,'bounded host output required')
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
def identity(path,wanted,max_bytes=262144):
 path=Path(path);before=stamp(path)
 require(path.resolve(strict=True)==path and stat.S_ISREG(before["st_mode"])
         and before["st_nlink"]==1 and before["st_size"]<=max_bytes,"fixed bounded host source")
 raw=path.read_bytes()
 require(stamp(path)==before and hashlib.sha256(raw).hexdigest()==wanted,
         "host preparation source or origin identity changed")
 return raw,{"path":str(path),"bytes":len(raw),"sha256":wanted,"stat":before}
def write_exact(path,raw):
 with path.open("xb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 require(path.read_bytes()==raw,"new receipt copy differs")
 return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":stamp(path)}
def remaining(cap):
 require(cancelled is None,"qualification host cancelled")
 left=deadline-time.monotonic();require(left>0,"host 2100-second budget exceeded")
 return min(cap,left)
def handle(number,frame):
 global cancelled
 if sealed:return
 if cancelled is None:
  cancelled=number
  # The bounded run loop checks this; terminal/finally state is not asynchronously interrupted.
def inspect(name):
 raw=run(name,PREFIX+["docker","inspect","--type","container","--format",INSPECT_FORMAT,ID],
         timeout=remaining(45))
 require(len(raw)<=65536,"bounded fixed-instance inspection")
 value=json.loads(raw)
 require(set(value)=={"Id","Name","Running","Pid","StartedAt","Image","Mounts"}
         and value["Id"]==ID and value["Name"]==NAME and value["Running"] is True
         and type(value["Pid"]) is int and value["Pid"]==EXPECTED_PID
         and value["StartedAt"]==EXPECTED_START and value["Image"]==IMAGE,
         "fixed historical container changed; no fallback or restart")
 mounts=[r for r in value["Mounts"] if r.get("Destination")=="/work"]
 require(len(mounts)==1 and mounts[0].get("Source")==VOLUME
         and mounts[0].get("Type")=="volume" and mounts[0].get("Name")=="tb371fc-build-20261123",
         "independent historical work volume differs")
 return value
def static_tar_argv(text,variable):
 tree=ast.parse(text)
 assignment=None
 for node in ast.walk(tree):
  if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==variable for t in node.targets):
   if variable=="TAR_ARGV" or isinstance(node.value,ast.List) and any(isinstance(x,ast.Constant) and x.value=="--sort=name" for x in node.value.elts):
    require(assignment is None,"one canonical tar argv assignment");assignment=node.value
 require(assignment is not None,"canonical tar argv is present")
 class ReplaceTarget(ast.NodeTransformer):
  def visit_Call(self,node):
   require(isinstance(node.func,ast.Name) and node.func.id=="str" and len(node.args)==1
           and isinstance(node.args[0],ast.Name) and node.args[0].id in ("ROOT","tree"),
           "only canonical target conversion in argv")
   return ast.Constant(TARGET)
 return ast.literal_eval(ReplaceTarget().visit(assignment))
def parse_events(raw,*,strict):
 require(len(raw)<=EVENT_LOG_LIMIT,"bounded full event log")
 frames=[];terminal_raw=None;terminal=None;parse_error=None
 for line in raw.splitlines(keepends=True):
  try:
   require(line.endswith(b"\n"),"incomplete event frame")
   frame=json.loads(line)
   require(isinstance(frame,dict) and frame.get("schema")==EVENT_SCHEMA
           and type(frame.get("sequence")) is int and frame["sequence"]==len(frames)
           and len(frames)<64,"strict event sequence/schema/count")
   kind=frame.get("kind")
   require(kind in ("worker-start","child-start","progress","cleanup","terminal"),"finite event kind")
   require(len(line)<=(262144 if kind=="terminal" else 4096),"bounded event frame")
   require(terminal is None,"event after terminal")
   require(isinstance(frame.get("data"),dict),"event data object")
   frames.append(frame)
   if kind=="terminal":terminal_raw=line;terminal=frame["data"]
  except BaseException as error:
   parse_error=repr(error)
   if strict:raise
   break
 if strict:
  require(frames and frames[0]["kind"]=="worker-start" and terminal is not None
          and frames[-1]["kind"]=="terminal" and parse_error is None,"complete ordered terminal event stream")
  counts={kind:sum(f["kind"]==kind for f in frames) for kind in
          ("worker-start","child-start","progress","cleanup","terminal")}
  require(counts["worker-start"]==counts["child-start"]==counts["cleanup"]==counts["terminal"]==1
          and counts["progress"]<=60,"finite successful event shape")
  require(frames[1]["kind"]=="child-start" and frames[-2]["kind"]=="cleanup"
          and all(f["kind"]=="progress" for f in frames[2:-2]),"strict successful event order")
  ids=[frames[0]["data"],next(f["data"]["identity"] for f in frames if f["kind"]=="child-start")]
  require(all(isinstance(i,dict) and type(i.get("pid")) is int and i["pid"]>0
              and type(i.get("starttime_ticks")) is int and i["starttime_ticks"]>0
              and i.get("fixed_container_id")==ID and i.get("pid_namespace")=="fixed-docker-container"
              for i in ids),"actual worker/child identity frames")
  require(terminal.get("worker_identity")==ids[0] and terminal.get("tar",{}).get("identity")==ids[1],
          "terminal process identities must equal first flushed frames")
  require(terminal.get("qualification_event_records_before_terminal")==len(frames)-1,
          "terminal event count")
 return {"frames":frames,"terminal":terminal,"terminal_raw":terminal_raw,"parse_error":parse_error}
def preserve_worker_events(*,strict=False):
 path=OUT/"v5-canonical-qualification.log"
 if not path.exists():return None
 before=stamp(path);require(stat.S_ISREG(before["st_mode"]) and before["st_size"]<=EVENT_LOG_LIMIT,
                           "bounded ordinary worker event log")
 raw=path.read_bytes();require(stamp(path)==before,"worker event log must be stable after host client completion")
 record["worker_event_log"]={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
 result=parse_events(raw,strict=strict)
 record["captured_event_count"]=len(result["frames"])
 record["captured_process_identity_events"]=[f for f in result["frames"] if f["kind"] in ("worker-start","child-start")]
 record["captured_progress_events"]=[f for f in result["frames"] if f["kind"]=="progress"]
 record["event_parse_error"]=result["parse_error"]
 if result["terminal_raw"] is not None:
  target=OUT/"qualification-result.json"
  if not target.exists():record["qualification_result"]=write_exact(target,result["terminal_raw"])
  else:
   existing=target.read_bytes();require(existing==result["terminal_raw"],"previous terminal byte copy differs")
  record["terminal_record_observed"]=True
 else:record["terminal_record_observed"]=False
 return result

def validate_result(body):
 require(body.get("schema")=="tb371fc-fedora-v5-canonical-qualification-v2"
         and body.get("complete") is True and body.get("passed") is True
         and body.get("root")==TARGET and body.get("cancelled_signal") is None
         and body.get("terminal_sealed") is True and body.get("commands_retried") is False
         and body.get("worker_sha256_as_verified_by_host")==WORKER_SHA
         and body.get("prior_attempt_resolution_sha256")==REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA
         and body.get("work_alarm_disarmed") is True,
         "completed exact ancestor qualification required")
 stream=body.get("stream",{})
 require(stream.get("bytes")==EXPECTED_BYTES and stream.get("sha256")==EXPECTED_SHA
         and stream.get("archive_stream_persisted") is False,
         "exact original canonical byte identity required")
 tar=body.get("tar",{})
 require(tar.get("child_started") is True and tar.get("child_reaped") is True
         and tar.get("actually_waited_and_reaped") is True and tar.get("already_reaped_ECHILD") is True
         and type(tar.get("exit_code")) is int and tar["exit_code"]==0
         and tar.get("forced_cleanup") is False and not tar.get("cleanup_signals")
         and not tar.get("cleanup_error") and tar.get("pidfd_opened") is True
         and tar.get("pidfd_closed") is True
         and tar.get("wait_calls")==[{"called":"Popen.wait","timeout_seconds":1,"returned_exit_code":0}],
         "direct tar process actual wait/reap and closed handles required")
 require(body.get("stderr",{}).get("observed_bytes")==0
         and body["stderr"].get("retained_bytes")==0 and body["stderr"].get("raw_base64")=="",
         "successful canonical tar must have empty stderr")
 require(body.get("root_chain_before")==body.get("root_chain_after")
         and body.get("mountinfo_before")==body.get("mountinfo_after")
         and body.get("journal_acls_before")==body.get("journal_acls_after"),
         "root, mounts or ACL metadata changed")
 acl=body["journal_acls_after"]["values"]
 require(set(acl)=={"system.posix_acl_access","system.posix_acl_default"}
         and all(r.get("bytes")==52 and r.get("sha256")==ACL_SHA for r in acl.values()),
         "both exact historical ACL hashes required")
 require(type(body.get("elapsed_seconds")) in (int,float) and 0<=body["elapsed_seconds"]<1800
         and body.get("historical_ext4_2332_identity_claimed") is False
         and body.get("whole_tree_instantaneous_snapshot_claimed") is False,
         "finite canonical stream scope differs")

def validate_runtime_prerequisites(raw_before,before):
 """Pure checks on five hash-verified original receipts; no namespace access."""
 def ident(value):return {k:value[k] for k in ("bytes","sha256")}
 def host_ok(value,names):
  require(value.get("complete") is True and value.get("passed") is True
          and value.get("terminal_sealed") is True and value.get("cancelled_signal") is None
          and not value.get("error") and value.get("source_before")==value.get("source_after")
          and value.get("instance_before")==value.get("instance_after"),"completed unchanged host evidence")
  rows=value.get("commands",[])
  require([r.get("name") for r in rows]==names and
    all(r.get("child_started") is True and r.get("child_reaped") is True
        and type(r.get("exit_code")) is int and r["exit_code"]==0
        and r.get("wait_calls")==[{"called":"Popen.wait","timeout_seconds":1,"returned_exit_code":0}]
        and not r.get("signal_events") and not r.get("cleanup_error") and not r.get("error")
        for r in rows),"exact normal host wait/reap sequence")
 observation=json.loads(raw_before["current_observation_host"])
 observed=json.loads(raw_before["current_observation_worker"])
 host_ok(observation,["fixed-instance-before","current-process-observation","fixed-instance-after"])
 require(observation.get("schema")=="tb371fc-v5-prior-attempt-resolution-v1"
         and observation.get("measurement_completed") is True
         and observation.get("current_no_matching_task_observed") is True
         and observation.get("fixed_container_id")==ID
         and ident(observation["worker_result"])==ident(before["current_observation_worker"]),
         "actual current D1 observation linkage")
 require(observed.get("schema")=="tb371fc-v5-current-process-observation-v1"
         and observed.get("complete") is True and observed.get("measurement_passed") is True
         and observed.get("terminal_sealed") is True and observed.get("cancelled_signal") is None
         and observed.get("coverage_complete") is True and observed.get("current_no_matching_task_observed") is True
         and observed.get("fixed_container_id")==ID
         and observed.get("host_checked_instance_before")==observation["instance_before"],
         "actual complete bounded current worker observation")
 require(observed.get("initial_pid_queue")==observed.get("closing_pid_queue")
         and len(observed.get("process_rows",[]))==len(observed.get("initial_pid_queue",[]))
         and all(observed.get(k)==[] for k in ("matching_original_task_processes","unclassified_candidates",
                     "new_unobserved_pids","unread_current_pids","read_errors")),
         "no matching/unresolved process in complete observed window")
 for value in (observation,observed):
  require(value.get("historical_wait_reap_verified") is False and value.get("historical_tar_exit_code") is None
          and value.get("authorizes_new_canonical_attempt") is False,"historical cleanup remains unknown")
 fh=json.loads(raw_before["fixture_host"]);fe=json.loads(raw_before["fixture_execution"]);fb=json.loads(raw_before["fixture_body"])
 host_ok(fh,["fixed-C1-before","C1-fixture","fixed-C1-after"])
 require(fh.get("schema")=="tb371fc-v5-finalization-c1-host-v1"
         and fh["instance_before"]["Id"]=="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
         and ident(fh["execution_result"])==ident(before["fixture_execution"]),"fixed C1 actual host chain")
 require(fe.get("schema")=="tb371fc-v5-finalization-c1-execution-v1"
         and fe.get("complete") is True and fe.get("passed") is True and fe.get("body_started") is True
         and fe.get("body_exit_code")==0 and fe.get("publication",{}).get("published") is True
         and fe.get("timed_out") is False and fe.get("cancelled_signal") is None
         and fe.get("watchdog_thread_stopped") is True and fe.get("source_before")==fe.get("source_after")
         and ident(fe["body_result"])==ident(before["fixture_body"]),"actual C1 bounded envelope/body linkage")
 names=["old-race-control","new-disarmed-failure","new-normal-seal"]
 require(fb.get("schema")=="tb371fc-v5-finalization-three-case-selfcheck-v1"
         and fb.get("complete") is True and fb.get("passed") is True
         and fb.get("actual_child_count")==fe.get("actual_owned_child_count")==3
         and fb.get("initial_SIGALRM_unblocked") is True and fb.get("source_before")==fb.get("source_after")
         and [r.get("name") for r in fb.get("cases",[])]==names
         and all(r.get("passed") is True and not r.get("fixture_cleanup_errors") for r in fb["cases"])
         and fh.get("fixture_checks")==fe.get("body_checks")==[{"name":n,"passed":True} for n in names],
         "actual exact three-case fixture")
 owned=fe.get("owned_children",[])
 require(len(owned)==3 and [r.get("exit_code") for r in owned]==[-15,-15,0],"actual three child exit codes")
 for case,outer in zip(fb["cases"],owned):
  child=case["actual_child"]
  require(child.get("pid")==outer["pid"] and child.get("exit_code")==outer["exit_code"]
          and all(v.get("child_started") is True and v.get("child_reaped") is True
                  and v.get("already_reaped_ECHILD") is True for v in (child,outer))
          and child.get("actually_waited_and_reaped") is True
          and child.get("pidfd_opened") is True and child.get("pidfd_closed") is True
          and outer.get("proc_absent_after_reap") is True and outer.get("forced_cleanup") is False
          and not outer.get("cleanup_error"),"fixture actual child reap/identity with no envelope rescue")
 require([r["actual_child"].get("forced_cleanup") for r in fb["cases"]]==[True,True,False]
         and [r.get("production_finalizer_return") for r in fb["cases"]]==[None,False,True]
         and fb["cases"][0].get("old_secondary_exception")=="TimeoutError"
         and any(e.get("event")=="actual-SIGALRM" for e in fb["cases"][0].get("events",[])),
         "old race plus fixed failure/normal controls")
 for value in (fh,fe,fb):
  require(value.get("D1_accessed") is False and value.get("fulltar_executed") is False
          and value.get("original_attempt_cleanup_inferred") is False,"limited C1 fixture scope")
 origins=fe["four_source_origins"]
 require(ident(origins["qualify_v5_v2.py"])=={"bytes":21597,"sha256":"d032cfc7dc368a1b9bdc914c12d2c0894381a657cd2c5eba323820f4c7ccf153"}
         and ident(origins["qualify_v5_v2_host.py"])=={"bytes":22380,"sha256":"efb0c1dd44e74006139dd8bcde73769acc605505e60efa7ada817c3ddd7e19ac"},
         "actual fixture qualifies the reviewed v2 algorithm")
 return {"receipts":{k:before[k] for k in ("current_observation_host","current_observation_worker","fixture_host","fixture_execution","fixture_body")},
         "current_observation_window_finished_utc":observed["finished_utc"],
         "current_no_matching_or_unclassified_process_observed":True,
         "historical_cleanup_status":"unknown: no original tar wait/reap receipt",
         "historical_tar_wait_reap_verified":False,"historical_tar_exit_code":None,
         "fixture_scope":"three owned small Python children in C1; no D1/tar/rootfs",
         "original_failed_attempt_preserved":True,"new_attempt_requires_separate_root_authorization":True}


def main():
 global record,deadline,cancelled,sealed
 p=argparse.ArgumentParser()
 p.add_argument("--recipe-sha256",required=True)
 p.add_argument("--prior-attempt-resolution-sha256",required=True)
 args=p.parse_args()
 require(REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA is not None and
         args.prior_attempt_resolution_sha256==REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA,
         "explicit reviewed current-observation identity required; historical cleanup remains unknown")
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256),"explicit reviewed host SHA required")
 require(os.geteuid()==1000 and Path(__file__).resolve(strict=True)==SELF,"fixed host recipe/uid")
 source_specs={"recipe":(SELF,args.recipe_sha256),"worker":(WORKER,WORKER_SHA),
               "origin_metadata":(ORIGIN,ORIGIN_SHA),"reference_recipe":(REFERENCE,REFERENCE_SHA),
               "historical_quiescent_copy":(HISTORY,HISTORY_SHA)}
 source_specs.update({
  'current_observation_host':(Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-v5-current-process-observation01/host-result.json'),'d5f20ce1a955705265b55e66138903960b3e2ad16094a6ddee7531198ae076a0'),
  'current_observation_worker':(Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-v5-current-process-observation01/worker-result.json'),'b6ea578d5e3bc9e3d20edf0d75ee5a7f7d8344326ce7f967c6706c8f01f22fb1'),
  'fixture_host':(Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-v5-finalization-c1-selfcheck02/host-result.json'),'b18272624af3b2cb08b10276a0c406fbf5857f52f0d95a9cd1d63392419f43ec'),
  'fixture_execution':(Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-v5-finalization-c1-selfcheck02/execution-result.json'),'7d3dc446915ed603d706a8041a631eb2c72045154dddcbd5225bbb986ca1a1f6'),
  'fixture_body':(Path('/home/ezra/tmp/tb371fc-publish-91bf/hwen-v5-finalization-c1-selfcheck02/actual-evidence/fixture-result.json'),'9e8843666cedd53d4add9262502e9d778d14b187cd111b5d5c9f767f145f1c0f')
 })
 raw_before={};before={}
 for key,(path,wanted) in source_specs.items():raw_before[key],before[key]=identity(path,wanted)
 prerequisite_evidence=validate_runtime_prerequisites(raw_before,before)
 original=json.loads(raw_before["origin_metadata"])
 history=json.loads(raw_before["historical_quiescent_copy"])
 require(original["complete"] is True and original["passed"] is True
         and original["instance_before"]==original["instance_after"]
         and original["fixed_instance_id"]==ID,"actual previous metadata attempt required")
 require(history["complete"] is True and history["container"]==NAME.lstrip("/")
         and history["destination_tree"]==TARGET
         and history["canonical_streams"]["destination"]=={
             "bytes":EXPECTED_BYTES,"sha256":EXPECTED_SHA,"exit_code":0},
         "historical target stream record differs")
 worker=raw_before["worker"].decode("utf-8")
 canonical=static_tar_argv(raw_before["reference_recipe"].decode("utf-8"),"argv")
 actual=static_tar_argv(worker,"TAR_ARGV")
 require(canonical[:4]==["timeout","--signal=TERM","--kill-after=10s","1800s"]
         and actual==canonical[4:],"actual tar argv must exactly preserve original canonical algorithm")
 # Compare only literal metadata; do not import or execute worker during admission.
 worker_tree=ast.parse(worker)
 expected=next(ast.literal_eval(n.value) for n in worker_tree.body if isinstance(n,ast.Assign)
               and any(isinstance(t,ast.Name) and t.id=="EXPECTED_ROOT_STAT" for t in n.targets))
 oldroot=[r for r in original["observations"]["paths"] if r["path"]==TARGET]
 require(len(oldroot)==1 and oldroot[0]["stat_before"]==oldroot[0]["stat_after"]==expected,
         "worker root metadata literal differs from actual original observation")
 require(not os.path.lexists(OUT),"fresh output required; failed attempt is never replayed")
 os.umask(0o077);OUT.mkdir(mode=0o700)
 started=time.monotonic();deadline=started+HOST_SECONDS
 record={"schema":"tb371fc-fedora-v5-canonical-qualification-host-v2","started_utc":now(),
  "complete":False,"passed":False,"commands":[],"host_budget_seconds":HOST_SECONDS,
  "worker_client_timeout_seconds":WORKER_CLIENT_SECONDS,"source_before":before,
  "fixed_container_id":ID,"fixed_tree":TARGET,"commands_retried":False,"container_started":False,
  "historical_ext4_2332_identity_claimed":False,"worker_client_started":None,
  "tar_child_started":None,"worker_result_validated":False,
  "original_timeout_wrapper":canonical[:4],"actual_tar_argv":actual,
  "supervision_change":"direct-Popen tar; 1800-second worker window, TERM10/KILL1; host1950/2100",
  "host_client_log_hard_limit_bytes":EVENT_LOG_LIMIT,"worker_result_limit_bytes":262144,
  "prior_attempt_resolution_sha256":args.prior_attempt_resolution_sha256,
  "worker_event_protocol":EVENT_SCHEMA,"original_attempt_replayed":False,
  "prerequisite_evidence":prerequisite_evidence,
  "historical_tar_wait_reap_verified":False,"historical_tar_exit_code":None,
  "current_observation_is_not_historical_cleanup_proof":True}
 for n in (signal.SIGTERM,signal.SIGINT):signal.signal(n,handle)
 published=False
 try:
  save()
  before_instance=inspect("fixed-instance-before")
  require(before_instance==original["instance_after"]
          and before_instance==json.loads(raw_before["current_observation_host"])["instance_after"],
          "fixed instance/mounts differ from original and reviewed current observation")
  record["instance_before"]=before_instance;save()
  raw=run("v5-canonical-qualification",PREFIX+["docker","exec","-i","-w","/",ID,
          "python3","-u","-B","-","--worker-sha256",WORKER_SHA,
          "--prior-attempt-resolution-sha256",args.prior_attempt_resolution_sha256],
          input_text=worker,timeout=remaining(WORKER_CLIENT_SECONDS))
  parsed=preserve_worker_events(strict=True)
  require(parsed is not None and parsed["terminal"] is not None,"actual terminal event required")
  body=parsed["terminal"];record["tar_child_started"]=body.get("tar",{}).get("child_started")
  validate_result(body);record["worker_result_validated"]=True
  record["instance_after"]=inspect("fixed-instance-after")
  require(record["instance_after"]==before_instance,"fixed container or volume changed")
  after={}
  for key,(path,wanted) in source_specs.items():
   unused,after[key]=identity(path,wanted)
  require(after==before,"preparation/source/origin identity changed")
  record["source_after"]=after
  require(all(r.get("child_started") is True and r.get("child_reaped") is True
          and r.get("exit_code")==0 and not r.get("signal_events")
          and not r.get("cleanup_error") and not r.get("error") for r in record["commands"]),
          "all three actual bounded host clients must complete normally")
  remaining(1);record.update(complete=True,passed=True)
 except BaseException:
  record["error"]=traceback.format_exc()
 finally:
  try:preserve_worker_events(strict=False)
  except BaseException as capture_error:
   record["event_capture_error"]=repr(capture_error)
   record.update(complete=False,passed=False)
  record["worker_client_started"]=any(r["name"]=="v5-canonical-qualification" and r.get("child_started")
                                      for r in record["commands"])
  record["elapsed_seconds"]=time.monotonic()-started
  oldmask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT})
  pending=signal.sigpending() & {signal.SIGTERM,signal.SIGINT}
  if cancelled is None and pending:cancelled=min(pending)
  record["cancelled_signal"]=cancelled
  if cancelled is not None or record["elapsed_seconds"]>=HOST_SECONDS:
   record.update(complete=False,passed=False)
  record["terminal_sealed"]=True;record["finished_utc"]=now();sealed=True
  signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
  save();published=True
  final=(OUT/"host-result.json").read_bytes()
  print(json.dumps({"path":str(OUT/"host-result.json"),"bytes":len(final),
        "sha256":hashlib.sha256(final).hexdigest(),"complete":record["complete"],
        "passed":record["passed"],"cancelled_signal":cancelled,
        "published":published,"error":record.get("error")},sort_keys=True),flush=True)
 return 0 if published and record["complete"] and record["passed"] and "error" not in record else 1

if __name__=="__main__":raise SystemExit(main())
