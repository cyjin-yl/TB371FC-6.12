#!/usr/bin/env python3
"""UNBOUND v2 preparation: explicit owned-child events and exception-safe finalization."""
import argparse,base64,datetime,errno,hashlib,json,os,re,select,selectors,signal,stat,subprocess,sys,time,traceback
from pathlib import Path

ROOT=Path("/work/fedora-input-system-v5/rootfs")
PARENTS=(Path("/"),Path("/work"),Path("/work/fedora-input-system-v5"),ROOT)
JOURNAL=ROOT/"var/log/journal"
JOURNAL_PARENTS=(ROOT/"var",ROOT/"var/log",JOURNAL)
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
EXPECTED_ROOT_STAT={"st_dev":60,"st_ino":16601489,"st_mode":16749,"st_uid":0,"st_gid":0,"st_nlink":18,"st_size":23,"st_mtime_ns":1795409170558910190,"st_ctime_ns":1795409170558910190}
EXPECTED_BYTES=1323141120
EXPECTED_SHA="1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96"
ACL_NAMES=("system.posix_acl_access","system.posix_acl_default")
ACL_SHA="fc742256255ddf9fd3878c1a93c0a2f49b1f9cf2793a30b23ea9d64ea5740aff"
REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA="d5f20ce1a955705265b55e66138903960b3e2ad16094a6ddee7531198ae076a0"
FIXED_CONTAINER_ID="1b1381050decaa1cb54724e4cdd719b9bb5740898c374b5092b645c3e7b6c1a1"
WORK_SECONDS=1800
TERM_SECONDS=10
FINAL_WAIT_SECONDS=1
STDERR_LIMIT=65536
RESULT_LIMIT=262144
MOUNTINFO_LIMIT=262144
EVENT_SCHEMA="tb371fc-fedora-v5-qualification-event-v2"
EVENT_LIMIT=64
EVENT_LOG_LIMIT=524288
PROGRESS_INTERVAL_SECONDS=30
PROGRESS_LIMIT=60
EVENT_WRITE_SECONDS=2
TAR_ARGV=["tar","--sort=name","--format=posix",
 "--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime",
 "--numeric-owner","--acls","--selinux","--xattrs","--xattrs-include=*",
 "-cf","-","-C",str(ROOT),"."]
TAR_ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC"}
cancelled=None
sealed=False
proc=None
pidfd=None
selector=None
row={}
started=time.monotonic()
deadline=started+WORK_SECONDS
stderr=bytearray()
stderr_observed_bytes=0
digest=hashlib.sha256()
stream_bytes=0
event_sequence=0
event_bytes=0
progress_count=0
last_progress_at=None
alarm_observed=False
alarm_blocked_mask=None
alarm_pending_consumed=False
worker_identity=None

def require(ok,message):
 if not ok:raise RuntimeError(message)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(path):
 s=Path(path).lstat();return {k:getattr(s,k) for k in KEYS}
def check():
 require(time.monotonic()<deadline,"canonical tree qualification working deadline exceeded")
 require(cancelled is None,"canonical tree qualification cancelled")
def handle(number,frame):
 global cancelled
 if not sealed and cancelled is None:cancelled=number
def alarm(number,frame):
 global alarm_observed
 alarm_observed=True
 raise TimeoutError("canonical qualification 1800-second working alarm")
def ordinary_dir(path):
 before=stamp(path)
 require(stat.S_ISDIR(before["st_mode"]) and not stat.S_ISLNK(before["st_mode"])
         and path.resolve(strict=True)==path,"ordinary canonical directory required: "+str(path))
 return before
def mounts():
 check()
 p=Path("/proc/self/mountinfo")
 with p.open("rb") as f:raw=f.read(MOUNTINFO_LIMIT+1)
 require(len(raw)<=MOUNTINFO_LIMIT,"bounded own mountinfo required")
 entries=[]
 def unescape(value):
  return re.sub(r"\\([0-7]{3})",lambda match:chr(int(match.group(1),8)),value)
 for line in raw.decode("utf-8","strict").splitlines():
  fields=line.split(" ")
  require(len(fields)>=10 and "-" in fields,"mountinfo grammar")
  point=unescape(fields[4])
  require(point.startswith("/"),"absolute mountpoint required")
  entries.append({"mount_id":int(fields[0]),"parent_id":int(fields[1]),
                  "device":fields[2],"root":unescape(fields[3]),"point":point})
 root=str(ROOT)
 nested=[r for r in entries if r["point"]==root or r["point"].startswith(root+"/")]
 covering=[r for r in entries if root==r["point"] or root.startswith(r["point"].rstrip("/")+"/")]
 require(not nested,"nested or root mount within the canonical tree is not permitted")
 require(covering and max(covering,key=lambda r:len(r["point"]))["point"]=="/work",
         "declared /work volume must be the containing mount")
 owner=max(covering,key=lambda r:len(r["point"]))
 require("//deleted" not in owner["root"] and "(deleted)" not in owner["root"],
         "deleted source mount is not an available ancestor")
 return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
         "containing_mount":owner,"nested_mounts":nested,
         "directory_contents_enumerated":False}
def acls():
 check()
 parents={str(p):ordinary_dir(p) for p in JOURNAL_PARENTS}
 values={}
 for name in ACL_NAMES:
  check()
  raw=os.getxattr(JOURNAL,name,follow_symlinks=False)
  require(len(raw)==52 and hashlib.sha256(raw).hexdigest()==ACL_SHA,
          "historical journal ACL identity differs: "+name)
  values[name]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                "raw_base64":base64.b64encode(raw).decode("ascii")}
 require({str(p):ordinary_dir(p) for p in JOURNAL_PARENTS}==parents,
         "journal parent metadata changed during ACL read")
 return {"path":str(JOURNAL),"directory_metadata":parents,"values":values}
def wait_owned(seconds):
 event={"called":"Popen.wait","timeout_seconds":seconds}
 row.setdefault("wait_calls",[]).append(event)
 try:code=proc.wait(timeout=seconds)
 except BaseException as error:
  event["error"]=repr(error);raise
 event["returned_exit_code"]=code
 row.update(exit_code=code,child_reaped=True)
 return code
def signal_owned(number):
 event={"signal":number}
 row.setdefault("cleanup_signals",[]).append(event)
 if proc.returncode is not None:
  event["result"]="skipped-already-reaped";return
 try:
  if pidfd is not None:
   signal.pidfd_send_signal(pidfd,number,None,0)
   event["result"]="sent-via-owned-pidfd"
  else:
   # The sole direct Popen child has not been polled/reaped. Its PID remains
   # ours until Popen.wait; no numeric process-group signal is used.
   proc.send_signal(number)
   event["result"]="sent-to-unreaped-direct-Popen-child"
 except ProcessLookupError:event["result"]="owned-child-gone"
def cleanup_owned():
 if proc is None:return
 if row.get("child_reaped") is True:return
 errors=[]
 if proc.returncode is None:
  try:signal_owned(signal.SIGTERM)
  except BaseException as error:errors.append(repr(error))
 try:wait_owned(FINAL_WAIT_SECONDS if proc.returncode is not None else TERM_SECONDS)
 except subprocess.TimeoutExpired:
  if proc.returncode is None:
   try:signal_owned(signal.SIGKILL)
   except BaseException as error:errors.append(repr(error))
  try:wait_owned(FINAL_WAIT_SECONDS)
  except BaseException as error:errors.append(repr(error))
 except BaseException as error:errors.append(repr(error))
 if errors:row["cleanup_error"]="; ".join(errors)
 if row.get("child_reaped") is not True:
  row.update(child_reaped=False,exit_code=None)
  row.setdefault("cleanup_error","direct tar child not reaped within final bounded wait")
def snapshot_stream():
 return {"bytes":stream_bytes,"sha256":digest.hexdigest(),
         "expected_bytes":EXPECTED_BYTES,"expected_sha256":EXPECTED_SHA,
         "archive_stream_persisted":False,"streaming_chunk_limit":1024*1024}

def own_process_identity(pid):
 # Only this interpreter and its current, unreaped direct Popen child.
 require(type(pid) is int and (pid==os.getpid() or (proc is not None and pid==proc.pid
         and proc.returncode is None)),"only current worker or unreaped direct child metadata")
 path=Path("/proc")/str(pid)/"stat"
 with path.open("rb") as f:raw=f.read(4097)
 require(len(raw)<=4096 and raw.endswith(b"\n"),"bounded named process stat")
 at=raw.rfind(b") ")
 require(at>0 and raw[:raw.index(b"(")].strip()==str(pid).encode(),"named process stat identity")
 fields=raw[at+2:].split()
 require(len(fields)>=20,"named process starttime field")
 return {"pid":pid,"starttime_ticks":int(fields[19]),"ppid":int(fields[1]),
         "pgrp":int(fields[2]),"session":int(fields[3]),
         "pid_namespace":"fixed-docker-container","fixed_container_id":FIXED_CONTAINER_ID,
         "stat_bytes":len(raw),"stat_sha256":hashlib.sha256(raw).hexdigest()}
def disarm_work_alarm():
 global alarm_blocked_mask,alarm_pending_consumed
 if alarm_blocked_mask is None:
  alarm_blocked_mask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM})
 signal.setitimer(signal.ITIMER_REAL,0)
 if signal.SIGALRM in signal.sigpending():
  event=signal.sigtimedwait({signal.SIGALRM},0)
  require(event is not None and event.si_signo==signal.SIGALRM,"consume only pending own work alarm")
  alarm_pending_consumed=True
def remember_failure(record,error):
 # Disarm and block BEFORE any repr or traceback formatting can run Python.
 disarm_work_alarm()
 record.update(complete=False,passed=False)
 try:record["error"]=repr(error)
 except BaseException:record["error"]="exception repr failed"
 try:record["traceback"]=traceback.format_exc()
 except BaseException as nested:record["traceback_format_error"]=type(nested).__name__
def emit_event(kind,payload):
 global event_sequence,event_bytes
 require(kind in ("worker-start","child-start","progress","cleanup","terminal"),"finite event kind")
 require(event_sequence<EVENT_LIMIT,"bounded qualification event count")
 frame={"schema":EVENT_SCHEMA,"sequence":event_sequence,"kind":kind,
        "elapsed_seconds":time.monotonic()-started,"data":payload}
 raw=(json.dumps(frame,sort_keys=True,separators=(",",":"))+"\n").encode()
 require(len(raw)<=(RESULT_LIMIT if kind=="terminal" else 4096),"bounded event frame")
 require(event_bytes+len(raw)<=EVENT_LOG_LIMIT,"bounded complete event log")
 # Pipes are nonblocking and each write is small; no blocked output waits forever.
 fd=sys.stdout.fileno();blocking=os.get_blocking(fd)
 end=time.monotonic()+EVENT_WRITE_SECONDS
 try:
  os.set_blocking(fd,False);position=0
  while position<len(raw):
   remaining=end-time.monotonic()
   require(remaining>0,"bounded event write deadline")
   unused,writable,unused_error=select.select([], [fd], [], remaining)
   require(writable,"event output not writable")
   try:count=os.write(fd,raw[position:position+4096])
   except BlockingIOError:continue
   require(count>0,"event output made no progress");position+=count
 finally:os.set_blocking(fd,blocking)
 event_bytes+=len(raw);event_sequence+=1
def maybe_progress():
 global progress_count,last_progress_at
 current=time.monotonic()
 if last_progress_at is None:last_progress_at=current;return
 if current-last_progress_at<PROGRESS_INTERVAL_SECONDS:return
 require(progress_count<PROGRESS_LIMIT,"bounded periodic progress count")
 emit_event("progress",{"bytes":stream_bytes,"prefix_sha256":digest.copy().hexdigest(),
                       "tar_stderr_observed_bytes":stderr_observed_bytes,
                       "content_qualified":False,"whole_stream_complete":False})
 progress_count+=1;last_progress_at=current
def finalize_record(record):
 global pidfd,sealed,cancelled
 # Cleanup and publication live inside the outer finally. No exception handler
 # or normal-return tail must be reached in order to attempt a terminal record.
 disarm_work_alarm()
 cleanup_event_attempted=False
 try:
  try:cleanup_owned()
  except BaseException as error:
   record["cleanup_internal_error"]=type(error).__name__
   row.setdefault("cleanup_error","cleanup helper raised")
  if selector is not None:
   try:selector.close()
   except BaseException as error:record["selector_cleanup_error"]=repr(error)
  if proc is not None:
   for stream in (proc.stdout,proc.stderr):
    if stream is not None:
     try:stream.close()
     except BaseException as error:record.setdefault("pipe_cleanup_errors",[]).append(repr(error))
  if pidfd is not None:
   try:os.close(pidfd);row["pidfd_closed"]=True
   except BaseException as error:record["pidfd_cleanup_error"]=repr(error)
   pidfd=None
  if proc is not None and row.get("child_reaped") is True:
   try:os.waitpid(proc.pid,os.WNOHANG)
   except ChildProcessError:row["already_reaped_ECHILD"]=True
   row["actually_waited_and_reaped"]=any("returned_exit_code" in e for e in row.get("wait_calls",[]))
  row["forced_cleanup"]=any(e.get("result","").startswith("sent-") for e in row.get("cleanup_signals",[]))
  row["finished_utc"]=utc()
  cleanup_event_attempted=True
  emit_event("cleanup",{"tar_pid":row.get("pid"),"tar_starttime_ticks":row.get("identity",{}).get("starttime_ticks"),
                       "child_started":row.get("child_started"),"exit_code":row.get("exit_code"),
                       "child_reaped":row.get("child_reaped"),"already_reaped_ECHILD":row.get("already_reaped_ECHILD"),
                       "actually_waited_and_reaped":row.get("actually_waited_and_reaped"),
                       "forced_cleanup":row.get("forced_cleanup"),"cleanup_error":row.get("cleanup_error"),
                       "pidfd_closed":row.get("pidfd_closed")})
 except BaseException as error:
  record.update(complete=False,passed=False)
  record["finalization_error"]=type(error).__name__
 finally:
  # Even a cleanup/event error takes the same final, bounded publication path.
  disarm_work_alarm()
  record["stream"]=snapshot_stream()
  record["stderr"]={"retained_bytes":len(stderr),"observed_bytes":stderr_observed_bytes,
                   "retained_sha256":hashlib.sha256(stderr).hexdigest(),
                   "retained_prefix_only":stderr_observed_bytes>len(stderr),
                   "raw_base64":base64.b64encode(bytes(stderr)).decode("ascii")}
  oldmask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT})
  try:
   pending=signal.sigpending()&{signal.SIGTERM,signal.SIGINT}
   if cancelled is None and pending:cancelled=min(pending)
   record.update(elapsed_seconds=time.monotonic()-started,cancelled_signal=cancelled,
                 finished_utc=utc(),alarm_observed=alarm_observed,
                 alarm_pending_consumed=alarm_pending_consumed,work_alarm_disarmed=True,
                 progress_records=progress_count,cleanup_event_attempted=cleanup_event_attempted)
   if (cancelled is not None or record["elapsed_seconds"]>=WORK_SECONDS
       or row.get("child_reaped") is not True or row.get("already_reaped_ECHILD") is not True
       or row.get("forced_cleanup") or row.get("cleanup_error") or record.get("cleanup_internal_error")
       or record.get("selector_cleanup_error") or record.get("pipe_cleanup_errors")
       or record.get("pidfd_cleanup_error") or record.get("finalization_error")
       or row.get("pidfd_opened") is not True or row.get("pidfd_closed") is not True):
    record.update(complete=False,passed=False)
   record.update(terminal_sealed=True,post_seal_signals_do_not_rewrite_outcome=True,
                 qualification_event_records_before_terminal=event_sequence,
                 event_log_byte_limit=EVENT_LOG_LIMIT)
   sealed=True
   try:emit_event("terminal",record);record["_terminal_emitted"]=True
   except BaseException as error:
    record.update(complete=False,passed=False,_terminal_emitted=False,
                  terminal_output_error=type(error).__name__)
  finally:
   signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
   if alarm_blocked_mask is not None:
    signal.pthread_sigmask(signal.SIG_SETMASK,alarm_blocked_mask)
 return bool(record.get("_terminal_emitted") and record.get("complete") and record.get("passed")
             and not record.get("error"))

def main():
 global proc,pidfd,selector,stream_bytes,row,cancelled,sealed,stderr_observed_bytes,worker_identity,last_progress_at
 p=argparse.ArgumentParser()
 p.add_argument("--worker-sha256",required=True)
 p.add_argument("--prior-attempt-resolution-sha256",required=True)
 args=p.parse_args()
 require(REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA is not None and
         args.prior_attempt_resolution_sha256==REVIEWED_PRIOR_ATTEMPT_RESOLUTION_SHA,
         "reviewed current-process observation must match; historical cleanup remains unknown")
 require(re.fullmatch("[0-9a-f]{64}",args.worker_sha256),"host-bound worker source identity")
 require(os.geteuid()==0 and ROOT==Path("/work/fedora-input-system-v5/rootfs"),
         "fixed container root reader")
 record={"schema":"tb371fc-fedora-v5-canonical-qualification-v2","complete":False,"passed":False,
  "started_utc":utc(),"worker_sha256_as_verified_by_host":args.worker_sha256,
  "prior_attempt_resolution_sha256":args.prior_attempt_resolution_sha256,
  "prior_attempt_cleanup_status":"unknown: no original tar wait/reap receipt",
  "prior_attempt_historical_wait_reap_verified":False,
  "prior_attempt_resolution_scope":"bounded current-process observation, not historical reap",
  "reviewed_current_observation_worker_sha256":"b6ea578d5e3bc9e3d20edf0d75ee5a7f7d8344326ce7f967c6706c8f01f22fb1",
  "reviewed_C1_fixture_host_sha256":"b18272624af3b2cb08b10276a0c406fbf5857f52f0d95a9cd1d63392419f43ec",
  "reviewed_C1_fixture_execution_sha256":"7d3dc446915ed603d706a8041a631eb2c72045154dddcbd5225bbb986ca1a1f6",
  "reviewed_C1_fixture_body_sha256":"9e8843666cedd53d4add9262502e9d778d14b187cd111b5d5c9f767f145f1c0f",
  "event_protocol":EVENT_SCHEMA,"event_log_limit":EVENT_LOG_LIMIT,
  "root":str(ROOT),"work_seconds":WORK_SECONDS,"cleanup_term_seconds":TERM_SECONDS,
  "cleanup_final_wait_seconds":FINAL_WAIT_SECONDS,"stderr_limit_bytes":STDERR_LIMIT,
  "stdout_byte_limit":EXPECTED_BYTES,"single_extra_eof_probe_byte_permitted":True,"worker_result_limit_bytes":RESULT_LIMIT,
  "only_named_tree_qualified":True,"other_trees_scanned":False,"source_write_commands":False,
  "old_initramfs_parsed":False,"archive_stream_persisted":False,
  "individual_payload_bytes_disclosed":False,"historical_ext4_2332_identity_claimed":False,
  "whole_tree_instantaneous_snapshot_claimed":False,"commands_retried":False,
  "tar_options_environment_present":False,"content_scope":"one original canonical tar stream, including opaque regular file bytes and preserved link/ACL/xattr metadata"}
 oldhandlers={n:signal.getsignal(n) for n in (signal.SIGTERM,signal.SIGINT)}
 for n in oldhandlers:signal.signal(n,handle)
 signal.signal(signal.SIGALRM,alarm);signal.alarm(WORK_SECONDS)
 row={"argv":TAR_ARGV,"env":TAR_ENV,"child_started":False,"child_reaped":False,
      "exit_code":None,"actually_waited_and_reaped":False,"already_reaped_ECHILD":False,
      "forced_cleanup":False,"pidfd_opened":False,"pidfd_closed":False}
 record["tar"]=row
 try:
  check()
  require(hasattr(os,"pidfd_open") and hasattr(signal,"pidfd_send_signal")
          and hasattr(signal,"pthread_sigmask") and hasattr(signal,"sigpending")
          and hasattr(signal,"sigtimedwait"),
          "owned pidfd and terminal signal support required before tar launch")
  worker_identity=own_process_identity(os.getpid());record["worker_identity"]=worker_identity
  emit_event("worker-start",worker_identity)
  record["root_chain_before"]={str(p):ordinary_dir(p) for p in PARENTS}
  require(record["root_chain_before"][str(ROOT)]==EXPECTED_ROOT_STAT,
          "v5 root identity changed since exact metadata-only observation")
  record["mountinfo_before"]=mounts()
  record["journal_acls_before"]=acls()
  check()
  proc=subprocess.Popen(TAR_ARGV,cwd="/",env=TAR_ENV,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,close_fds=True)
  row.update(child_started=True,pid=proc.pid,started_utc=utc())
  try:row["identity"]=own_process_identity(proc.pid)
  except BaseException as identity_error:
   row["identity_error"]=type(identity_error).__name__
   emit_event("child-start",{"pid":proc.pid,"identity":None,"identity_error":row["identity_error"],
                             "argv":TAR_ARGV,"pidfd_opened":False,"worker":worker_identity})
   raise
  emit_event("child-start",{"pid":proc.pid,"identity":row["identity"],"argv":TAR_ARGV,
                            "pidfd_opened":False,"worker":worker_identity})
  pidfd=os.pidfd_open(proc.pid,0);row["pidfd_opened"]=True
  last_progress_at=time.monotonic()
  selector=selectors.DefaultSelector()
  for name,stream in (("stdout",proc.stdout),("stderr",proc.stderr)):
   os.set_blocking(stream.fileno(),False);selector.register(stream,selectors.EVENT_READ,name)
  row["controller_owned_handles_max"]=4
  while selector.get_map():
   check();maybe_progress()
   events=selector.select(timeout=min(0.25,max(0,deadline-time.monotonic())))
   for key,mask in events:
    check()
    try:data=os.read(key.fd,min(1024*1024,EXPECTED_BYTES-stream_bytes+1) if key.data=="stdout" else 65536)
    except BlockingIOError:continue
    if not data:
     selector.unregister(key.fileobj);key.fileobj.close();continue
    if key.data=="stdout":
     digest.update(data);stream_bytes+=len(data)
     require(stream_bytes<=EXPECTED_BYTES,"canonical stream exceeds exact historical byte length")
    else:
     stderr_observed_bytes+=len(data)
     stderr.extend(data[:max(0,STDERR_LIMIT-len(stderr))])
     require(stderr_observed_bytes<=STDERR_LIMIT,"tar stderr exceeds fixed 64 KiB limit")
  while proc.poll() is None:
   check();maybe_progress();time.sleep(min(0.1,max(0,deadline-time.monotonic())))
  check()
  code=wait_owned(FINAL_WAIT_SECONDS)
  row["actually_waited_and_reaped"]=True
  try:os.waitpid(proc.pid,os.WNOHANG)
  except ChildProcessError:row["already_reaped_ECHILD"]=True
  require(row["already_reaped_ECHILD"],"direct tar child must already be reaped")
  require(code==0 and not stderr,"canonical tar must exit zero with no stderr")
  require(stream_bytes==EXPECTED_BYTES and digest.hexdigest()==EXPECTED_SHA,
          "original ancestor canonical stream identity differs")
  record["journal_acls_after"]=acls()
  record["mountinfo_after"]=mounts()
  record["root_chain_after"]={str(p):ordinary_dir(p) for p in PARENTS}
  require(record["journal_acls_before"]==record["journal_acls_after"],
          "journal ACL or directory metadata changed during canonical stream")
  require(record["mountinfo_before"]==record["mountinfo_after"],
          "container mount namespace changed during canonical stream")
  require(record["root_chain_before"]==record["root_chain_after"],
          "ancestor root or parent metadata changed during canonical stream")
  check()
  record.update(complete=True,passed=True)
 except BaseException as error:
  remember_failure(record,error)
 finally:
  success=finalize_record(record)
 return 0 if success else 1

if __name__=="__main__":raise SystemExit(main())
