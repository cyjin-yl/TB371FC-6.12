#!/usr/bin/env python3
"""Unexecuted fixed public RPM/seven-header qualification; no package installation."""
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

import lzma,struct,urllib.request,zlib

ROOT=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-bootstrap-headers-01")
URL="https://kojipkgs.fedoraproject.org/packages/libselinux/3.11/5.fc45/aarch64/libselinux-devel-3.11-5.fc45.aarch64.rpm"
RPM_BYTES=128120
RPM_SHA="60383ef415eee73f0f2cad12e81010f6a6c2bf810dfed7b3c61f585ea772e6da"
PAYLOAD_LIMIT=4*1024**2
RESULT_LIMIT=262144
HEADERS={
 "avc.h": [
  16786,
  "b8cbacb883bcfd10b5827d24da47d21f1974f4de160b787210d35471a5ebd524"
 ],
 "context.h": [
  1456,
  "bba43da28c95e6018673550318a679e501c9e659851ed3ef106337e99bf44827"
 ],
 "get_context_list.h": [
  2902,
  "e8d9129bf8fc5bb1cb7df250e684b8116f424a743f76e98a63db880243e73c28"
 ],
 "get_default_type.h": [
  638,
  "b41c8ffe702794f3e481e2b9b199ee407fe12102eb1ecab9256dc08865a7982b"
 ],
 "label.h": [
  6421,
  "cc6c7ef62dee069d0206f045551e31e884eee1f707de7ca5af8741973313c2c1"
 ],
 "restorecon.h": [
  8351,
  "452ba2e89e89397a5388acdf4b83954e9b1b7161a11ed69a14a50304a9512bd8"
 ],
 "selinux.h": [
  29296,
  "7e306b900740bacb51f25228cde66cbed277e196ef561cc1feefbd4ddda86ae5"
 ]
}
published=False
def new_bytes(path,data,mode=0o444):
 require(path.parent.resolve(strict=True)==path.parent and not os.path.lexists(path),
         "exclusive canonical public output required")
 with path.open("xb") as stream:
  stream.write(data);stream.flush();os.fsync(stream.fileno())
 path.chmod(mode)
 require(path.read_bytes()==data and path.lstat().st_nlink==1,"public output readback")
 return regular(path,max(len(data),1),hashlib.sha256(data).hexdigest())
def checkpoint():
 raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
 require(len(raw)<=RESULT_LIMIT,"header receipt cap")
 new_bytes(ROOT/"result.json",raw,0o600)
def decode_rpm(rpm):
 def end(offset):
  require(0<=offset<=len(rpm)-16 and rpm[offset:offset+4]==b"\x8e\xad\xe8\x01","RPM header")
  count,size=struct.unpack_from(">II",rpm,offset+8)
  value=offset+16+count*16+size
  require(value<=len(rpm),"RPM header bounded")
  return value
 offset=end((end(96)+7)&~7);compressed=rpm[offset:]
 require(compressed,"nonempty fixed RPM payload")
 if compressed.startswith(b"\x1f\x8b"):
  decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
  payload=decoder.decompress(compressed,PAYLOAD_LIMIT+1)
  require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,"bounded single gzip member")
  record["rpm_compression"]="gzip"
 elif compressed.startswith(b"\xfd7zXZ"):
  decoder=lzma.LZMADecompressor(format=lzma.FORMAT_XZ,memlimit=64*1024**2)
  payload=decoder.decompress(compressed,max_length=PAYLOAD_LIMIT+1)
  require(decoder.eof and not decoder.unused_data,"bounded single xz stream")
  record["rpm_compression"]="xz"
 elif compressed.startswith(b"\x28\xb5\x2f\xfd"):
  record["zstd_before"]=tool_identity("/usr/bin/zstd")
  payload,error=run_owned("decode-fixed-public-header-rpm",
                          ["/usr/bin/zstd","-q","-d","-c"],15,
                          input_data=compressed,stdout_limit=PAYLOAD_LIMIT,stderr_limit=65536,retain_text=False)
  require(not error,"fixed RPM decoder stderr")
  record["zstd_after"]=tool_identity("/usr/bin/zstd")
  require(record["zstd_before"]==record["zstd_after"],"zstd identity changed")
  record["rpm_compression"]="zstd"
 else:raise RuntimeError("unsupported fixed RPM compression")
 require(len(payload)<=PAYLOAD_LIMIT,"fixed RPM decompressed bound")
 record["decompressed_public_payload"]={"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),
                                      "persisted":False}
 return payload
def selected_headers(payload):
 position=0;found={};count=0
 while True:
  check();count+=1;require(count<=4096,"bounded public RPM member count")
  raw=payload[position:position+110]
  require(len(raw)==110 and raw[:6]==b"070701","newc header in fixed public RPM")
  fields=[int(raw[6+i*8:14+i*8],16) for i in range(13)]
  size,namesize=fields[6],fields[11]
  require(1<=namesize<=4096 and position+110+namesize<=len(payload),"public RPM member name")
  encoded=payload[position+110:position+110+namesize]
  require(encoded[-1:]==b"\0" and b"\0" not in encoded[:-1],"public RPM member terminator")
  name=encoded[:-1].decode("utf-8","strict")
  start=(position+110+namesize+3)&~3
  require(start+size<=len(payload),"public RPM member bound")
  data=payload[start:start+size];position=(start+size+3)&~3
  if name=="TRAILER!!!":
   require(size==0 and not payload[position:].strip(b"\0"),"public RPM trailer/padding")
   break
  name=name.removeprefix("./")
  if not name.startswith("usr/include/selinux/") or not name.endswith(".h"):continue
  leaf=name[len("usr/include/selinux/"):]
  require(leaf in HEADERS and leaf not in found and stat.S_ISREG(fields[1]) and fields[4]==1,
          "exact unique ordinary singlelink selected header")
  wanted_size,wanted_sha=HEADERS[leaf]
  require(len(data)==wanted_size and hashlib.sha256(data).hexdigest()==wanted_sha,"selected header byte identity")
  found[leaf]=data
 require(set(found)==set(HEADERS) and sum(map(len,found.values()))==65850,"exact complete seven-header set")
 record["rpm_members_observed"]=count
 return found
def publish_terminal():
 global sealed,published
 # No completed canonical result exists until the final atomic replacement.
 record["terminal_publication"]={"published":True,"protocol":"private draft, pending check, one atomic replace"}
 def draft(number):
  raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
  require(len(raw)<=RESULT_LIMIT,"header terminal receipt cap")
  path=ROOT/("result.terminal-"+str(number)+".json")
  with path.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
  return path,raw
 path,raw=draft(1)
 pending=signal.sigpending()&set(SIGNALS)
 number=cancelled if cancelled is not None else (min(pending) if pending else None)
 if number is not None or time.monotonic()>=deadline:
  record.update(passed=False,complete=False,cancelled_signal=number,
                elapsed_seconds=time.monotonic()-started,finished_utc=utc())
  record.setdefault("error","cancellation/deadline before terminal publication")
  path,raw=draft(2)
 # A failure draft cannot turn back into success. Success is sealed only here.
 sealed=True
 os.replace(path,ROOT/"result.json")
 require((ROOT/"result.json").read_bytes()==raw,"canonical header terminal readback")
 published=True
 return raw
def main():
 global sealed
 begin(90,"tb371fc-seven-selinux-headers-qualification-v1")
 root_created=False;oldmask=None
 try:
  for path in (Path("/"),Path("/build-hwen-91bf"),ROOT.parent):
   st=stamp(path)
   require(stat.S_ISDIR(st["st_mode"]) and path.resolve(strict=True)==path and st["st_uid"]==0,
           "fixed recovery parent required")
  require(not os.path.lexists(ROOT),"fresh header output required")
  ROOT.mkdir(mode=0o700);root_created=True
  record.update(scope="one fixed public Fedora RPM and seven developer headers",
                output_root=str(ROOT),rpm_url=URL,rpm_gpg_signature_verified=False,
                package_installed=False,compiler_executed=False)
  checkpoint()
  request=urllib.request.Request(URL,headers={"User-Agent":"tb371fc-public-header-qualification/1"})
  # Use the fixed HTTPS origin directly, not ambient proxy credentials.
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  with opener.open(request,timeout=30) as response:
   require(response.geturl()==URL,"unexpected header RPM redirect")
   rpm=response.read(RPM_BYTES+1)
  check()
  require(len(rpm)==RPM_BYTES and hashlib.sha256(rpm).hexdigest()==RPM_SHA,"fixed header RPM bytes/SHA")
  rpm_path=ROOT/"libselinux-devel-3.11-5.fc45.aarch64.rpm"
  rpm_before=new_bytes(rpm_path,rpm)
  contents=selected_headers(decode_rpm(rpm))
  (ROOT/"headers").mkdir(mode=0o700);(ROOT/"headers/selinux").mkdir(mode=0o700)
  rows={}
  for leaf,data in sorted(contents.items()):
   check();rows["selinux/"+leaf]=new_bytes(ROOT/"headers/selinux"/leaf,data,0o600)
  after={name:regular(Path(row["path"]),131072,row["sha256"]) for name,row in rows.items()}
  rpm_after=regular(rpm_path,RPM_BYTES,RPM_SHA)
  require(rows==after and rpm_before==rpm_after,"public RPM/header identities changed")
  record.update(rpm=rpm_before,rpm_after=rpm_after,headers_before=rows,headers_after=after,
                header_count=7,header_bytes_total=65850,input_identities_unchanged=True,complete=True,passed=True)
 except BaseException as exc:
  signal.setitimer(signal.ITIMER_REAL,0)
  record.update(complete=False,passed=False,error=repr(exc))
 try:
  oldmask=final_record(seal=False)
  if root_created:raw=publish_terminal()
  else:
   sealed=True;raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
  sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
 except BaseException as exc:
  sealed=True;record.update(complete=False,passed=False,publication_error=repr(exc))
  record["terminal_publication"]={"published":published}
  raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
  sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
 finally:
  if oldmask is not None:signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
 return 0 if published and record["complete"] and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
