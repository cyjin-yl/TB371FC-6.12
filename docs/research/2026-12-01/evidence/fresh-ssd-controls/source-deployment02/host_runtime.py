#!/usr/bin/env python3
"""Host-only bounded client and terminal writer; reviewed provisioning AST reused."""
from pathlib import Path
import datetime,hashlib,json,os,signal,stat,subprocess,time,traceback
STAT_KEYS=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')

def require(ok,message):
 if not ok:raise ValueError(message)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def proc_identity(pid):
 raw=Path('/proc/%d/stat'%pid).read_text();fields=raw[raw.rindex(')')+2:].split()
 return {'pid':pid,'pgid':int(fields[2]),'sid':int(fields[3]),'starttime_ticks':int(fields[19])}

def run_client(argv,payload,row,limit):
 p=None;output=b'';error=b''
 row.update(argv=argv,child_started=False,child_reaped=False,forced_cleanup=False,started_utc=now())
 try:
  remaining=min(limit,deadline-time.monotonic()-4)
  require(remaining>0,'host deadline exhausted before Popen')
  row['actual_timeout_seconds']=remaining
  p=subprocess.Popen(argv,stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  # Every action after Popen belongs to this cleanup try, including identity capture.
  row.update(child_started=True,pid=p.pid)
  own=proc_identity(p.pid);row['owned_identity']=own
  require(own['pgid']==p.pid and own['sid']==p.pid,'owned host client session differs')
  output,error=p.communicate(payload.encode() if payload is not None else None,timeout=remaining)
  row.update(exit_code=p.returncode,child_reaped=True,wait_method='Popen.communicate')
  require(p.returncode==0,'single authorized client returned failure; no automatic retry')
  require(len(output)<=1536*1024 and len(error)<=65536,'bounded host result transport exceeded')
 except BaseException as failure:
  row['remote_state_requires_inspection']=True
  if isinstance(failure,subprocess.TimeoutExpired):output=failure.output or output;error=failure.stderr or error
  if p is not None:
   for number,seconds in ((signal.SIGTERM,2),(signal.SIGKILL,1)):
    if p.returncode is not None:break
    row['forced_cleanup']=True
    try:
     current=proc_identity(p.pid)
     if current==row.get('owned_identity'):os.killpg(p.pid,number)
     else:row.setdefault('cleanup_errors',[]).append('owned host client identity changed')
    except (ProcessLookupError,FileNotFoundError):pass
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
    try:
     code=p.wait(timeout=seconds)
     row.setdefault('cleanup_waits',[]).append({'timeout_seconds':seconds,'exit_code':code})
    except subprocess.TimeoutExpired:continue
    except BaseException as cleanup_error:row.setdefault('cleanup_errors',[]).append(repr(cleanup_error))
  row['error']=traceback.format_exc();raise
 finally:
  if p is not None:
   row.update(exit_code=p.returncode,child_reaped=p.returncode is not None)
   if p.returncode is not None:
    try:os.waitpid(p.pid,os.WNOHANG);row['already_reaped_ECHILD']=False
    except ChildProcessError:row['already_reaped_ECHILD']=True
   else:row.setdefault('cleanup_errors',[]).append('host client remains unreaped after bounded cleanup')
   for stream in (p.stdin,p.stdout,p.stderr):
    if stream is not None:stream.close()
  row.update(stdout=output.decode(errors='replace'),stderr=error.decode(errors='replace'),
             stdout_bytes=len(output),stdout_sha256=hashlib.sha256(output).hexdigest(),
             stderr_bytes=len(error),stderr_sha256=hashlib.sha256(error).hexdigest(),finished_utc=now())
 return output

def stamp(path):
 return {key:getattr(path.lstat(),key) for key in STAT_KEYS}

def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,'wb') as stream:
  stream.write(raw);stream.flush();os.fsync(stream.fileno())

class Publication:
 def __init__(self,record):
  self.record=record;self.cancelled=None;self.sealed=False;self.stamp=None;self.sequence=0
 def latch(self,number,unused):
  if not self.sealed and self.cancelled is None:self.cancelled=number
 def check(self):
  require(self.cancelled is None,'provisioning cancelled')
  require(time.monotonic()<deadline,'provisioning host deadline expired')
 def checkpoint(self):
  require(not self.sealed and self.record['complete'] is False and self.record['passed'] is False,
          'only incomplete checkpoints may be published')
  if self.stamp is not None:require(stamp(RESULT)==self.stamp,'owned incomplete receipt changed')
  else:require(not os.path.lexists(RESULT),'preserve existing provisioning receipt')
  self.sequence+=1
  path=OUT/('checkpoint-%03d.json'%self.sequence)
  write_new(path,(json.dumps(self.record,sort_keys=True,indent=2)+'\n').encode())
  os.replace(path,RESULT);self.stamp=stamp(RESULT)
 def outcome(self):
  pending=set(signal.sigpending())&{signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
  if self.cancelled is None and pending:self.cancelled=min(map(int,pending))
  self.record.update(ended_utc=now(),elapsed_seconds=time.monotonic()-started,cancelled_signal=self.cancelled)
  if self.cancelled is not None or time.monotonic()>=deadline:
   self.record.update(complete=False,passed=False)
   self.record.setdefault('error','cancelled or deadline expired before terminal publication')
 def publish(self):
  watched={signal.SIGINT,signal.SIGTERM,signal.SIGHUP}
  previous=signal.pthread_sigmask(signal.SIG_BLOCK,watched);published=False
  try:
   self.outcome()
   for number in range(1,4):
    state=(self.record['complete'],self.record['passed'],self.cancelled,self.record.get('error'))
    draft=OUT/('terminal-draft-%02d.json'%number)
    write_new(draft,(json.dumps(self.record,sort_keys=True,indent=2)+'\n').encode())
    require(self.stamp is not None and stamp(RESULT)==self.stamp,'owned incomplete receipt changed')
    self.outcome()
    if state!=(self.record['complete'],self.record['passed'],self.cancelled,self.record.get('error')):continue
    # The final decision plus this single replace is the completion boundary.
    self.sealed=True
    os.replace(draft,RESULT);published=True;break
   require(published,'terminal state failed to stabilize')
  except BaseException as error:
   self.record.update(complete=False,passed=False,receipt_write_error=repr(error));self.sealed=True
  finally:signal.pthread_sigmask(signal.SIG_SETMASK,previous)
  return published
