#!/usr/bin/env python3
"""Unexecuted fixed-C1 public bootstrap-tool qualification; no compilation."""
import argparse,datetime,errno,hashlib,json,os,selectors,signal,stat,subprocess,sys,time,traceback
from pathlib import Path

KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC"}
SIGNALS=(signal.SIGTERM,signal.SIGINT,signal.SIGHUP)
cancelled=None
sealed=False
started=None
deadline=None
record={}
bytes_read=0

def require(ok,message):
 if not ok:raise RuntimeError(message)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(path):
 s=Path(path).lstat();return {key:getattr(s,key) for key in KEYS}
def check():
 require(cancelled is None,"qualification cancelled")
 require(time.monotonic()<deadline,"qualification working deadline")
def handler(number,unused):
 global cancelled
 if not sealed and cancelled is None:cancelled=number
def alarm(number,unused):raise TimeoutError("qualification working alarm")
def begin(seconds,schema):
 global started,deadline,record
 require(sys.flags.optimize==0,"unoptimized qualification worker required")
 started=time.monotonic();deadline=started+seconds
 identity=globals().get("_ACTUAL_RECIPE_ID")
 require(isinstance(identity,dict) and type(identity.get("bytes")) is int
         and len(identity.get("sha256",""))==64,"host-pinned source identity missing")
 record={"schema":schema,"complete":False,"passed":False,"terminal":False,
         "started_utc":utc(),"working_budget_seconds":seconds,"recipe":identity,
         "commands":[],"no_compile":True,"old_initramfs_archives_read":False,
         "private_key_read":False,"guest_executed":False}
 for number in SIGNALS:signal.signal(number,handler)
 signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,seconds)
def regular(path,max_bytes,expected=None):
 global bytes_read
 check();path=Path(path);before=stamp(path)
 require(path.resolve(strict=True)==path and stat.S_ISREG(before["st_mode"])
         and before["st_uid"]==0 and before["st_size"]<=max_bytes,
         "bounded canonical root-owned public file required: "+str(path))
 digest=hashlib.sha256();observed=0
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
 try:
  with os.fdopen(fd,"rb",closefd=False) as f:
   while True:
    check();chunk=f.read(min(1048576,max_bytes-observed+1))
    if not chunk:break
    observed+=len(chunk);bytes_read+=len(chunk)
    require(observed<=max_bytes and bytes_read<=64*1024**2,"public-file read budget")
    digest.update(chunk)
  require({k:getattr(os.fstat(fd),k) for k in KEYS}==before and stamp(path)==before,
          "public file metadata changed")
 finally:os.close(fd)
 require(observed==before["st_size"],"public-file length differs")
 value=digest.hexdigest()
 require(expected is None or value==expected,"public-file SHA differs: "+str(path))
 return {"path":str(path),"bytes":observed,"sha256":value,"stat":before}
def tool_identity(path,expected=None):
 check();initial=Path(path);current=initial;chain=[];seen=set()
 for unused in range(17):
  require(current.is_absolute() and ".." not in current.parts and str(current) not in seen,
          "tool symlink cycle or noncanonical target")
  require(str(current).startswith("/usr/bin/") or str(current).startswith("/usr/libexec/qemu-binfmt/"),
          "tool target outside explicit public prefixes")
  seen.add(str(current));before=stamp(current)
  if not stat.S_ISLNK(before["st_mode"]):break
  target=os.readlink(current)
  require(stamp(current)==before,"tool link changed")
  chain.append({"path":str(current),"target":target,"stat":before})
  current=Path(os.path.normpath(str(current.parent/target))) if not target.startswith("/") else Path(target)
 else:raise RuntimeError("tool symlink hop limit")
 require(len(chain)<=16,"tool symlink hop limit")
 payload=regular(current,32*1024**2,expected)
 for item in chain:
  require(stamp(item["path"])==item["stat"] and os.readlink(item["path"])==item["target"],
          "tool symlink chain changed")
 return {"invoked_path":str(initial),"symlinks":chain,"resolved_file":payload}
def run_owned(name,argv,seconds,*,input_data=None,stdout_limit=65536,stderr_limit=65536,retain_text=True):
 check();command_deadline=min(deadline,time.monotonic()+seconds)
 row={"name":name,"argv":list(argv),"timeout_seconds":seconds,"started_utc":utc(),
      "child_started":False,"child_reaped":False,"exit_code":None,
      "wait_calls":[],"cleanup_signals":[],"forced_cleanup":False}
 record["commands"].append(row)
 proc=None;pidfd=None;selector=None;out=bytearray();err=bytearray();position=0;failure=None
 def wait_owned(timeout):
  event={"called":"Popen.wait","timeout_seconds":timeout};row["wait_calls"].append(event)
  try:code=proc.wait(timeout=timeout)
  except BaseException as exc:event["error"]=repr(exc);raise
  event["returned_exit_code"]=code;row.update(exit_code=code,child_reaped=True);return code
 def send_owned(number):
  event={"signal":number};row["cleanup_signals"].append(event)
  if proc.returncode is not None:event["result"]="skipped-already-reaped";return
  try:
   if pidfd is not None:signal.pidfd_send_signal(pidfd,number,None,0);event["result"]="owned-pidfd"
   else:proc.send_signal(number);event["result"]="unreaped-direct-child"
   row["forced_cleanup"]=True
  except ProcessLookupError:event["result"]="child-gone"
 try:
  require(type(input_data) in (bytes,type(None)) and (input_data is None or len(input_data)<=128120),
          "bounded fixed public child input")
  proc=subprocess.Popen(list(argv),stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV,cwd="/",start_new_session=True)
  row.update(child_started=True,pid=proc.pid)
  pidfd=os.pidfd_open(proc.pid,0);row["pidfd_opened"]=True
  selector=selectors.DefaultSelector()
  for stream,kind in ((proc.stdout,"stdout"),(proc.stderr,"stderr")):
   os.set_blocking(stream.fileno(),False);selector.register(stream,selectors.EVENT_READ,kind)
  if input_data is not None:
   os.set_blocking(proc.stdin.fileno(),False)
   if input_data:selector.register(proc.stdin,selectors.EVENT_WRITE,"stdin")
   else:proc.stdin.close()
  while selector.get_map():
   check();require(time.monotonic()<command_deadline,"owned query deadline")
   for key,event in selector.select(min(0.1,max(0,command_deadline-time.monotonic()))):
    stream=key.fileobj;kind=key.data
    if kind=="stdin":
     try:count=os.write(stream.fileno(),input_data[position:position+65536])
     except BlockingIOError:continue
     position+=count
     if position==len(input_data):selector.unregister(stream);stream.close()
    else:
     buffer=out if kind=="stdout" else err
     limit=stdout_limit if kind=="stdout" else stderr_limit
     try:data=os.read(stream.fileno(),min(65536,limit-len(buffer)+1))
     except BlockingIOError:continue
     if not data:selector.unregister(stream);stream.close();continue
     buffer.extend(data);require(len(buffer)<=limit,"owned query output cap: "+kind)
   # A poll may reap; the final explicit bounded wait still records its actual return.
   proc.poll()
  require(input_data is None or position==len(input_data),"child input incompletely consumed")
  while proc.poll() is None:
   check();require(time.monotonic()<command_deadline,"owned query deadline")
   time.sleep(0.05)
  check();require(time.monotonic()<command_deadline,"owned query deadline")
  wait_owned(1)
  require(row["exit_code"]==0,"owned query returned nonzero")
 except BaseException as exc:
  signal.setitimer(signal.ITIMER_REAL,0)
  failure=exc;row["error"]=repr(exc)
 finally:
  if proc is not None and not row["child_reaped"]:
   errors=[]
   if proc.returncode is None:
    try:send_owned(signal.SIGTERM)
    except BaseException as exc:errors.append(repr(exc))
   try:wait_owned(1 if proc.returncode is not None else 10)
   except subprocess.TimeoutExpired:
    if proc.returncode is None:
     try:send_owned(signal.SIGKILL)
     except BaseException as exc:errors.append(repr(exc))
    try:wait_owned(1)
    except BaseException as exc:errors.append(repr(exc))
   except BaseException as exc:errors.append(repr(exc))
   if errors:row["cleanup_error"]="; ".join(errors)
   if not row["child_reaped"]:
    row.update(exit_code=None,child_reaped=False)
    row.setdefault("cleanup_error","direct child not reaped within bounded waits")
  if selector is not None:selector.close()
  if proc is not None:
   for stream in (proc.stdin,proc.stdout,proc.stderr):
    if stream is not None and not stream.closed:stream.close()
  if pidfd is not None:os.close(pidfd);row["pidfd_closed"]=True
  if proc is not None and row["child_reaped"]:
   try:os.waitpid(proc.pid,os.WNOHANG);row["already_reaped_ECHILD"]=False
   except ChildProcessError:row["already_reaped_ECHILD"]=True
  row.update(stdout_bytes=len(out),stdout_sha256=hashlib.sha256(out).hexdigest(),
             stderr_bytes=len(err),stderr_sha256=hashlib.sha256(err).hexdigest(),finished_utc=utc())
  if retain_text:row["stdout_utf8"]=bytes(out).decode("utf-8","strict");row["stderr_utf8"]=bytes(err).decode("utf-8","strict")
 if failure is not None:raise failure
 require(row["already_reaped_ECHILD"] is True and not row.get("cleanup_error"),"owned child cleanup proof")
 return bytes(out),bytes(err)
def final_record(*,seal=True):
 global sealed
 signal.setitimer(signal.ITIMER_REAL,0)
 oldmask=signal.pthread_sigmask(signal.SIG_BLOCK,set(SIGNALS)|{signal.SIGALRM})
 try:
  pending=signal.sigpending()&set(SIGNALS)
  number=cancelled if cancelled is not None else (min(pending) if pending else None)
  elapsed=time.monotonic()-started
  if number is not None or elapsed>=record["working_budget_seconds"]:
   record.update(passed=False,complete=False)
   record.setdefault("error","pending cancellation or working deadline before terminal seal")
  if any(r.get("child_reaped") is not True or r.get("cleanup_error") for r in record["commands"]):
   record.update(passed=False,complete=False);record.setdefault("error","owned child not cleanly reaped")
  record.update(terminal=True,cancelled_signal=number,elapsed_seconds=elapsed,finished_utc=utc(),
                public_file_bytes_read=bytes_read)
  if seal:sealed=True
  return oldmask
 except BaseException:
  signal.pthread_sigmask(signal.SIG_SETMASK,oldmask);raise

TOOLS=(
 ("/usr/bin/aarch64-linux-gnu-gcc","fb743ca27a77466c91da66047eec879a615993feaabd860aaf3750e7b222b131"),
 ("/usr/bin/qemu-aarch64","73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943"),
 ("/usr/bin/readelf",None),("/usr/bin/dpkg-query",None))
PACKAGES={"binutils-aarch64-linux-gnu":"2.44-3","gcc-14-aarch64-linux-gnu":"14.2.0-19cross1",
          "libc6-dev-arm64-cross":"2.41-11cross1"}
QUERY=["/usr/bin/dpkg-query","-W","-f=${Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n",*PACKAGES]
def main():
 begin(180,"tb371fc-bootstrap-public-tools-qualification-v1")
 try:
  record["scope"]="four named public executable identities and three read-only queries"
  record["tools_before"]={path:tool_identity(path,wanted) for path,wanted in TOOLS}
  text,unused=run_owned("three-installed-packages",QUERY,30)
  rows={}
  for line in text.decode("utf-8").splitlines():
   fields=line.split("\t")
   require(len(fields)==4 and fields[0] not in rows,"unique package query row")
   name,version,arch,status=fields
   require(name in PACKAGES and version==PACKAGES[name] and status.startswith("ii")
           and status[2:] in (""," "),"exact installed package/version required")
   rows[name]={"version":version,"architecture":arch,"status_abbrev":status}
  require(set(rows)==set(PACKAGES),"exact three-package set required")
  record["installed_packages"]=rows
  version,unused=run_owned("cross-gcc-version",["/usr/bin/aarch64-linux-gnu-gcc","--version"],30)
  machine,unused=run_owned("cross-gcc-target",["/usr/bin/aarch64-linux-gnu-gcc","-dumpmachine"],30)
  require(machine==b"aarch64-linux-gnu\n" and version and len(version)<=65536,"cross GCC target/version")
  record["tools_after"]={path:tool_identity(path,wanted) for path,wanted in TOOLS}
  require(record["tools_before"]==record["tools_after"],"tools or links changed across queries")
  record.update(complete=True,passed=True,source_identities_unchanged=True,
                all_package_files_reverified=False,deb_signatures_verified=False,
                new_elf_built=False,current_driver_hash_verified=True,
                qemu_user_executed=False,readelf_executed=False)
 except BaseException as exc:
  signal.setitimer(signal.ITIMER_REAL,0)
  record.update(complete=False,passed=False,error=repr(exc))
 oldmask=final_record()
 try:
  raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
  require(len(raw)<=1048576,"tool receipt cap")
  sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
 finally:signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
 return 0 if record["complete"] and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
