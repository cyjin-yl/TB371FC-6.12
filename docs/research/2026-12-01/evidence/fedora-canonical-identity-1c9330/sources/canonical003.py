#!/usr/bin/env python3
"""One bounded canonical tar identity check of the retained Fedora source.
No root copy, build, signer, policy load, guest or source-file mutation.
"""
import ctypes, datetime, hashlib, json, os, pathlib, re, resource, select, selectors, signal
import stat, struct, subprocess, sys, time

WORK=pathlib.Path("/work")
OUT=WORK/"canonical003"
BASE=pathlib.Path("/inputs/fedora-base")
ORIGIN="/work/fedora-system-integration-v1"
PREFLIGHT=WORK/"preflight001/result.json"
PREFLIGHT_ID={"bytes":226073,"sha256":"cd823632c188b8135161ce36993f04e23c976a025db5bb71e0ce13a9960533b0"}
CONTROL_ID={"bytes":29533,"sha256":"3f48227c9224dff529dcebd2ad55bf6a07d7c5aa5377acfaea3d4f136a11746e"}
# Attempt 002 and all its failed evidence remain immutable.
PRIOR_FAILURE_IDS=json.loads("{\"canonical002.py\":{\"bytes\":25755,\"sha256\":\"f99eac2e0dd9a9ea1bbadd4f5be5339e887d5bfc62381255685f7a630e7d2821\"},\"canonical-controller002.py\":{\"bytes\":10732,\"sha256\":\"7e99328ad7445d965bd21e236c75af167920d0a72908abb263afa583fb1b5daa\"},\"canonical002/result.json\":{\"bytes\":477754,\"sha256\":\"7de7ee4c26a393554daab61edc91cc5ed1f5393ed2e6bddcd30056d50429bad4\"},\"canonical-controller002/result.json\":{\"bytes\":29540,\"sha256\":\"f9175d66e98fb8cb37c1b54ae8d13f046963314ca694b7fe31047636560f7fb3\"},\"canonical002/canonical-stream.stderr\":{\"bytes\":121,\"sha256\":\"62d8a59afe782b03300836ce45940c935e85f91187726a43f3c055ff30023e2d\"}}")
EXPECTED_PROCESS_STATUS=json.loads("{\"CapInh\":\"0000000000000000\",\"CapPrm\":\"0000000000000004\",\"CapEff\":\"0000000000000004\",\"CapBnd\":\"0000000000000004\",\"CapAmb\":\"0000000000000000\",\"NoNewPrivs\":\"1\"}")
EXPECTED_BYTES=1323141120
EXPECTED_SHA="1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","LANG":"C","TZ":"UTC"}
LOADER="/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2"
LOADER_PREFIX=[LOADER,"--inhibit-cache","--glibc-hwcaps-mask","","--library-path","/usr/lib/x86_64-linux-gnu"]
TAR_OPTIONS=["--sort=name","--format=posix",
 "--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime",
 "--numeric-owner","--acls","--selinux","--xattrs","--xattrs-include=*",
 "-cf","-","-C",str(BASE/"rootfs"),"."]
FIELDS=("st_dev","st_ino","st_mode","st_nlink","st_uid","st_gid","st_size","st_mtime_ns","st_ctime_ns")
MAX_BYTES=96*1024**2
READ_BYTES=0
TRACKED={}
RAW={}
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(path):
 value=os.lstat(path)
 return {k:getattr(value,k) for k in FIELDS}
def save(path,value):
 with path.open("x") as f: json.dump(value,f,sort_keys=True,indent=2);f.write("\n")
def path_trace(path):
 path=pathlib.Path(path)
 if not path.is_absolute(): raise ValueError("absolute path required")
 pending=list(path.parts[1:]); current=pathlib.Path("/"); links=[]; parents=[]; seen=0
 while pending:
  part=pending.pop(0)
  if part in ("","."): continue
  if part=="..": current=current.parent;continue
  current=current/part; s=stamp(current)
  if stat.S_ISLNK(s["st_mode"]):
   target=os.readlink(current);links.append({"path":str(current),"stat":s,"target":target})
   seen+=1
   if seen>32: raise ValueError("link limit")
   q=pathlib.Path(target)
   pending=list(q.parts[1:] if q.is_absolute() else q.parts)+pending
   current=pathlib.Path("/") if q.is_absolute() else current.parent
  elif pending:
   if not stat.S_ISDIR(s["st_mode"]): raise ValueError("non-directory ancestor")
   parents.append({"path":str(current),"stat":s})
 return {"requested":str(path),"resolved":str(current),"links":links,"parents":parents}
def payload(path,limit=32*1024**2,allow_links=False):
 global READ_BYTES
 trace=path_trace(path)
 if trace["links"] and not allow_links: raise ValueError("receipt path contains a link")
 canonical=trace["resolved"]; before=stamp(canonical)
 if not stat.S_ISREG(before["st_mode"]) or not 0<=before["st_size"]<=limit:
  raise ValueError("bounded ordinary file required: "+str(path))
 if READ_BYTES+before["st_size"]>MAX_BYTES: raise ValueError("global read budget exceeded")
 fd=os.open(canonical,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
 try:
  if {k:getattr(os.fstat(fd),k) for k in FIELDS}!=before: raise ValueError("open identity changed")
  chunks=[];size=0
  while size<before["st_size"]:
   b=os.read(fd,min(1024*1024,before["st_size"]-size))
   READ_BYTES+=len(b);size+=len(b)
   if not b: raise ValueError("short input")
   chunks.append(b)
  if {k:getattr(os.fstat(fd),k) for k in FIELDS}!=before or stamp(canonical)!=before or path_trace(path)!=trace:
   raise ValueError("input changed")
 finally: os.close(fd)
 raw=b"".join(chunks)
 result={"path":str(path),"trace":trace,"stat":before,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
 old=TRACKED.get(str(path))
 if old is not None and old!=result: raise ValueError("repeated input differs")
 TRACKED[str(path)]=result;RAW[canonical]=raw
 return raw,result
def directory(path):
 trace=path_trace(path)
 if trace["links"]: raise ValueError("source directory alias")
 s=stamp(path)
 if not stat.S_ISDIR(s["st_mode"]): raise ValueError("source directory required")
 attrs={}
 for name in sorted(os.listxattr(path,follow_symlinks=False)):
  raw=os.getxattr(path,name,follow_symlinks=False)
  if len(raw)>65536: raise ValueError("xattr bound")
  attrs[name]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
 return {"path":str(path),"trace":trace,"stat":s,"visible_xattrs":attrs,
         "xattr_scope":"Accessible attributes only; no assertion that hidden trusted attributes are absent."}
def elf(raw):
 if len(raw)<64 or raw[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<H",raw,18)[0]!=62:
  raise ValueError("little-endian x86_64 ELF64 required")
 phoff=struct.unpack_from("<Q",raw,32)[0];ents,count=struct.unpack_from("<HH",raw,54)
 if ents!=56 or count>128 or phoff+ents*count>len(raw): raise ValueError("program-header bounds")
 loads=[];dynamic=None;interp=None
 for i in range(count):
  typ,flags,off,va,pa,fs,ms,align=struct.unpack_from("<IIQQQQQQ",raw,phoff+i*ents)
  if off+fs>len(raw): raise ValueError("segment bounds")
  if typ==1: loads.append((va,off,fs))
  if typ==2: dynamic=(off,fs)
  if typ==3:
   b=raw[off:off+fs]
   if not b.endswith(b"\0") or b.count(b"\0")!=1: raise ValueError("interpreter terminator")
   interp=b[:-1].decode("ascii")
 tags={}
 if dynamic:
  off,fs=dynamic
  if fs%16: raise ValueError("dynamic bounds")
  for p in range(off,off+fs,16):
   tag,value=struct.unpack_from("<qQ",raw,p)
   if tag==0:break
   tags.setdefault(tag,[]).append(value)
 def string(v):
  if len(tags.get(5,[]))!=1 or len(tags.get(10,[]))!=1: raise ValueError("string table")
  va=tags[5][0];size=tags[10][0]
  candidates=[o+va-a for a,o,n in loads if a<=va and va+size<=a+n]
  if len(candidates)!=1 or v>=size: raise ValueError("string address")
  start=candidates[0]+v;end=raw.find(b"\0",start,candidates[0]+size)
  if end<0:raise ValueError("string terminator")
  return raw[start:end].decode("ascii")
 needed=[string(v) for v in tags.get(1,[])]
 paths=[string(v) for tag in (15,29) for v in tags.get(tag,[])]
 if any(paths):raise ValueError("unexpected RPATH/RUNPATH")
 if len(needed)!=len(set(needed)) or any("/" in n or not n for n in needed):raise ValueError("NEEDED name")
 return {"interpreter":interp,"needed":needed,"rpath_runpath":paths}
def closure():
 mappings=[]
 for line in pathlib.Path("/proc/self/maps").read_text().splitlines():
  fields=line.split(None,5)
  if len(fields)==6 and fields[5].startswith("/"):
   if fields[5].endswith(" (deleted)"):raise ValueError("deleted interpreter mapping")
   mappings.append(fields[5])
 seeds=sorted(set(["/usr/bin/python3.13","/usr/bin/tar"]+mappings))
 queue=list(seeds);nodes={};aliases={};edges=[]
 while queue:
  requested=queue.pop(0);trace=path_trace(requested);resolved=trace["resolved"]
  aliases[requested]=trace
  if resolved in nodes:continue
  if len(nodes)>=48:raise ValueError("ELF node bound")
  raw,identity=payload(requested,allow_links=True)
  if raw[:4]!=b"\x7fELF":
   if requested in ("/usr/bin/python3.13","/usr/bin/tar"):raise ValueError("tool seed is not ELF")
   nodes[resolved]={"identity":identity,"kind":"mapped-non-ELF-data"};continue
  desc=elf(raw);nodes[resolved]={"identity":identity,"kind":"ELF","elf":desc}
  if desc["interpreter"]:
   queue.append(desc["interpreter"]);edges.append({"from":resolved,"role":"interpreter","requested":desc["interpreter"]})
  for name in desc["needed"]:
   candidates=[]
   for directory_name in ("/lib/x86_64-linux-gnu","/usr/lib/x86_64-linux-gnu"):
    candidate=pathlib.Path(directory_name)/name
    if os.path.lexists(candidate):candidates.append(path_trace(candidate))
   resolved_candidates={x["resolved"] for x in candidates}
   if len(resolved_candidates)!=1:raise ValueError("ambiguous or missing library: "+name)
   chosen=candidates[0]["requested"];queue.append(chosen)
   edges.append({"from":resolved,"role":"needed","soname":name,"requested":chosen,"candidate_paths":candidates})
 return {"seeds":seeds,"nodes":nodes,"aliases":aliases,"edges":edges,
  "scope":"Static recursive NEEDED and interpreter closure of tar and the actually mapped observer Python ELFs, plus mapped non-ELF data identities. No loader --list or tar execution; no future dlopen coverage inferred."}

def check_pin(identity,wanted):
 if {k:identity[k] for k in ("bytes","sha256")}!=wanted:raise ValueError("fixed public pin differs")
def source_projection(data):
 # Container-created /inputs metadata belongs to this new namespace. Preserve
 # the exact old stats of the source directory and its source-side ancestors.
 return {"path":data["path"],"stat":data["stat"],"visible_xattrs":data["visible_xattrs"],
  "source_ancestors":[x for x in data["trace"]["parents"] if x["path"].startswith(str(BASE))],
  "links":data["trace"]["links"],"resolved":data["trace"]["resolved"]}
def closure_projection(data):
 return {"nodes":{p:{"kind":n["kind"],"bytes":n["identity"]["bytes"],"sha256":n["identity"]["sha256"],
   "mode":stat.S_IMODE(n["identity"]["stat"]["st_mode"]),"uid":n["identity"]["stat"]["st_uid"],
   "gid":n["identity"]["stat"]["st_gid"],"elf":n.get("elf")} for p,n in data["nodes"].items()},
  "aliases":{p:{"resolved":v["resolved"],"links":[{"path":s["path"],"target":s["target"]} for s in v["links"]]}
   for p,v in data["aliases"].items()}}
# Exact x86_64 Linux UAPI observed read-only in the own development container:
# /usr/include/x86_64-linux-gnu/asm/unistd_64.h, 10140 bytes,
# SHA256 019a4aeb7b12789500d666d356189874ae8e4edc4d0e2b11b03491bbd7d01821,
# lines 255/256: __NR_ioprio_set 251 / __NR_ioprio_get 252.
# /usr/include/linux/ioprio.h, 4175 bytes,
# SHA256 37b1f1f6d60435bfa95f4873da5c7ff6609f9af4dd1a48b77c66504776a85c31:
# IOPRIO_WHO_PROCESS=1, IOPRIO_CLASS_BE=2, IOPRIO_CLASS_SHIFT=13.
IOPRIO_SET=251
IOPRIO_GET=252
IOPRIO_PROCESS=1
IOPRIO_BE7=(2<<13)|7
def io_priority(pid=0):
 ctypes.set_errno(0)
 value=libc.syscall(ctypes.c_long(IOPRIO_GET),ctypes.c_long(IOPRIO_PROCESS),ctypes.c_long(pid))
 if value<0:raise OSError(ctypes.get_errno(),"ioprio_get")
 return int(value)
def priority_state(pid=0):
 return {"pid":os.getpid() if pid==0 else pid,
  "nice":os.getpriority(os.PRIO_PROCESS,pid),"ioprio_raw":io_priority(pid)}
def set_work_priority():
 if os.uname().machine!="x86_64" or ctypes.sizeof(ctypes.c_long)!=8:
  raise ValueError("fixed x86_64 syscall ABI required")
 libc.syscall.restype=ctypes.c_long
 before=priority_state()
 if not 0<=before["nice"]<=10 or before["ioprio_raw"] not in (0,IOPRIO_BE7):
  raise ValueError("unexpected preexisting helper scheduling priority")
 os.setpriority(os.PRIO_PROCESS,0,10)
 ctypes.set_errno(0)
 code=libc.syscall(ctypes.c_long(IOPRIO_SET),ctypes.c_long(IOPRIO_PROCESS),
  ctypes.c_long(0),ctypes.c_long(IOPRIO_BE7))
 if code!=0:raise OSError(ctypes.get_errno(),"ioprio_set BE7")
 after=priority_state()
 if after["nice"]!=10 or after["ioprio_raw"]!=IOPRIO_BE7:
  raise ValueError("helper priority readback differs")
 return {"before":before,"after":after,"scope":"Only this helper; children inherit. Canonical tar is separately sampled live."}
def process_status(pid=0):
 path="/proc/"+("self" if pid==0 else str(pid))+"/status"
 return {l.split(":",1)[0]:l.split(":",1)[1].strip()
  for l in pathlib.Path(path).read_text().splitlines()
  if l.split(":",1)[0] in EXPECTED_PROCESS_STATUS}
def live_child_priority(pid):
 def state():
  raw=pathlib.Path("/proc/"+str(pid)+"/stat").read_text()
  fields=raw.rsplit(") ",1)[1].split()
  return {"raw_stat":raw,"state":fields[0],"ppid":int(fields[1]),
   "pgrp":int(fields[2]),"session":int(fields[3]),"start_ticks":int(fields[19])}
 try:
  before=state()
  if before["state"] in ("Z","X"):return None
  observed=priority_state(pid);capabilities=process_status(pid);after=state()
 except (FileNotFoundError,ProcessLookupError):return None
 if after["state"] in ("Z","X"):return None
 for item in (before,after):
  if item["ppid"]!=os.getpid() or item["pgrp"]!=pid or item["session"]!=pid:
   raise ValueError("tar PID ownership differs")
 if before["start_ticks"]!=after["start_ticks"]:raise ValueError("tar PID identity changed")
 if observed["nice"]!=10 or observed["ioprio_raw"]!=IOPRIO_BE7:
  raise ValueError("actual tar priority differs")
 if capabilities!=EXPECTED_PROCESS_STATUS:raise ValueError("actual tar capability scope differs")
 return {"priority":observed,"process_status":capabilities,"before":before,"after":after,"live":True}

def run_command(label,argv,seconds,stdout_limit,stream_hash=False):
 row={"label":label,"argv":argv,"environment":ENV,"timeout_seconds":seconds,
  "stdout_limit":stdout_limit,"stdout_saved":not stream_hash,"forced_signals":[],"adopted_reaps":[],
  "started_utc":utc(),"started_monotonic":time.monotonic()}
 record["commands"].append(row)
 row["parent_priority_before"]=priority_state()
 if row["parent_priority_before"]["nice"]!=10 or row["parent_priority_before"]["ioprio_raw"]!=IOPRIO_BE7:
  raise ValueError("parent priority changed before child")
 row["priority_scope"]="Short probes inherit the read-back helper priority; no racy short-child sample is required."
 p=None;pidfd=None;selector=None;failure=None;out_file=None;err_file=None
 counts={"stdout":0,"stderr":0};digests={k:hashlib.sha256() for k in counts};eof={k:False for k in counts}
 def group_exists():
  try:os.killpg(p.pid,0);return True
  except ProcessLookupError:return False
 def reap_adopted():
  if p.poll() is None:return
  while True:
   try:pid,status=os.waitpid(-p.pid,os.WNOHANG)
   except ChildProcessError:return
   if pid==0:return
   row["adopted_reaps"].append({"pid":pid,"wait_status":status})
 def settle(seconds):
  end=time.monotonic()+seconds
  while True:
   p.poll();reap_adopted()
   if not group_exists() or time.monotonic()>=end:return
   time.sleep(0.05)
 try:
  if not stream_hash:out_file=(OUT/(label+".stdout")).open("xb")
  err_file=(OUT/(label+".stderr")).open("xb")
  p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
   start_new_session=True,env=ENV,cwd="/")
  row["pid"]=row["owned_pgid"]=p.pid;pidfd=os.pidfd_open(p.pid)
  selector=selectors.DefaultSelector()
  for name,fd in (("stdout",p.stdout),("stderr",p.stderr)):
   os.set_blocking(fd.fileno(),False);selector.register(fd,selectors.EVENT_READ,name)
  deadline=row["started_monotonic"]+seconds;progress=time.monotonic()
  while selector.get_map():
   now=time.monotonic()
   if now>=deadline:row["timed_out"]=True;raise TimeoutError(label+" deadline")
   for key,unused in selector.select(min(0.5,deadline-now)):
    name=key.data;limit=stdout_limit if name=="stdout" else 65536
    raw=os.read(key.fileobj.fileno(),min(1024*1024,max(1,limit-counts[name]+1)))
    if not raw:eof[name]=True;selector.unregister(key.fileobj);continue
    counts[name]+=len(raw);digests[name].update(raw)
    if name=="stderr":err_file.write(raw);err_file.flush()
    elif out_file is not None:out_file.write(raw)
    if counts[name]>limit:raise ValueError(label+" "+name+" byte bound")
    if stream_hash and name=="stdout" and not row.get("tar_live_priority"):
     sample=live_child_priority(p.pid)
     row["tar_priority_sample_attempts"]=row.get("tar_priority_sample_attempts",0)+1
     if sample is not None:row["tar_live_priority"]=sample
     row["priority_scope"]="Canonical tar requires its own live owned PID priority sample."
    if name=="stderr":
     # The historical canonical gate admits no stderr. A warning is retained
     # as a real failure, without continuing a long source read.
     if stream_hash:raise ValueError("canonical tar emitted stderr")
   if stream_hash and time.monotonic()-progress>=10:
    print(json.dumps({"phase":"canonical-stream","stdout_bytes":counts["stdout"],
     "limit":stdout_limit,"elapsed_seconds":time.monotonic()-row["started_monotonic"]}),flush=True)
    progress=time.monotonic()
  remaining=deadline-time.monotonic()
  if remaining<=0:raise TimeoutError(label+" exit deadline")
  p.wait(timeout=remaining)
 except BaseException as e:
  failure=e;row["execution_error"]={"type":type(e).__name__,"message":str(e)}
 finally:
  if selector is not None:selector.close()
  if p is not None:
   try:
    p.poll();reap_adopted()
    for sig in (signal.SIGTERM,signal.SIGKILL):
     if not group_exists():break
     try:os.killpg(p.pid,sig);row["forced_signals"].append(sig.name)
     except ProcessLookupError:pass
     settle(5)
    if p.poll() is None:p.wait(timeout=5)
    reap_adopted()
    row["exit_code"]=p.poll();row["reaped"]=p.poll() is not None
    row["pidfd_exited"]=pidfd is not None and bool(select.select([pidfd],[],[],0)[0])
    try:os.waitpid(p.pid,os.WNOHANG);row["waitpid_echild"]=False
    except ChildProcessError:row["waitpid_echild"]=True
    try:os.waitpid(-p.pid,os.WNOHANG);row["group_wait_echild"]=False
    except ChildProcessError:row["group_wait_echild"]=True
    row["process_group_empty"]=not group_exists()
    row["other_adopted_reaps"]=[]
    while True:
     try:pid,status=os.waitpid(-1,os.WNOHANG)
     except ChildProcessError:row["all_children_echild"]=True;break
     if pid==0:row["all_children_echild"]=False;break
     row["other_adopted_reaps"].append({"pid":pid,"wait_status":status})
   except BaseException as e:row["cleanup_error"]={"type":type(e).__name__,"message":str(e)}
   for fd in (p.stdout,p.stderr):
    if fd is not None:fd.close()
  if pidfd is not None:os.close(pidfd)
  if out_file is not None:out_file.close()
  if err_file is not None:err_file.close()
  row["streams"]={k:{"bytes":counts[k],"sha256":digests[k].hexdigest()} for k in counts}
  row["stream_eof"]=eof;row["observed_streams_may_be_prefixes"]=not all(eof.values())
  row["limit_probe_bytes"]=1
  row["finished_monotonic"]=time.monotonic();row["finished_utc"]=utc()
  save(OUT/(label+".json"),row)
 if failure is not None:raise failure
 if not (row["exit_code"]==0 and row["reaped"] and row["pidfd_exited"] and row["waitpid_echild"]
  and row["group_wait_echild"] and row["process_group_empty"] and row["all_children_echild"]
  and not row["forced_signals"] and not row["other_adopted_reaps"] and "cleanup_error" not in row
  and counts["stderr"]==0 and (not stream_hash or row.get("tar_live_priority"))):raise ValueError(label+" normal exit/empty-stderr/cleanup/priority gate")
 return row
def verify_loader_list(raw,tools):
 lines=raw.decode("ascii").splitlines();resolved=[];virtual=[]
 for line in lines:
  text=line.strip()
  if re.fullmatch(r"linux-vdso\.so\.1 \(0x[0-9a-fA-F]+\)",text):virtual.append(text);continue
  match=re.fullmatch(r"(?:[^ ]+ => )?(/[^ ]+) \(0x[0-9a-fA-F]+\)",text)
  if not match:raise ValueError("unrecognized loader output: "+text)
  trace=path_trace(match.group(1));resolved.append(trace["resolved"])
 pending=["/usr/bin/tar"];needed=set()
 while pending:
  p=pending.pop()
  if p in needed:continue
  needed.add(p);n=tools["nodes"][p]["elf"]
  if n["interpreter"]:pending.append(tools["aliases"][n["interpreter"]]["resolved"])
  for soname in n["needed"]:
   matches=[e for e in tools["edges"] if e["from"]==p and e.get("soname")==soname]
   if len(matches)!=1:raise ValueError("closure edge differs")
   pending.append(tools["aliases"][matches[0]["requested"]]["resolved"])
 expected=needed-{"/usr/bin/tar"}
 if len(virtual)!=1 or len(resolved)!=len(set(resolved)) or set(resolved)!=expected:
  raise ValueError("actual loader choices differ from the fixed recursive closure")
 return {"expected_paths":sorted(expected),"actual_paths":sorted(resolved),"vdso_line":virtual[0],
  "actual_loader_list_verified":True,"future_dlopen_verified":False}
OUT.mkdir(mode=0o700)
record={"schema":"tb371fc-fedora-canonical-stream-dac-read-search-admission-v1","started_utc":utc(),"passed":False,"complete":False,
 "source_origin":ORIGIN,"source_view":str(BASE),"expected_stream":{"bytes":EXPECTED_BYTES,"sha256":EXPECTED_SHA},
 "canonical_tar_executed":False,"source_tree_enumerated_outside_tar":False,"source_payloads_written":False,
 "root_copied":False,"ext4_created":False,"build_executed":False,"signing_executed":False,
 "policy_load_executed":False,"guest_executed":False,"commands":[],
 "required_process_status":EXPECTED_PROCESS_STATUS,
 "capability_scope":"Only CAP_DAC_READ_SEARCH for the read-only canonical source stream; no source permissions changed and no source contents retained or printed."}
exit_code=1;baseline=None;source_before=None;tools_before=None
def on_signal(number,frame):raise RuntimeError("canonical observer received signal "+str(number))
for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,on_signal)
try:
 raw,identity=payload(WORK/"canonical003.py",1024**2);record["self_before"]=identity
 raw,preflight_identity=payload(PREFLIGHT,1024**2);check_pin(preflight_identity,PREFLIGHT_ID);baseline=json.loads(raw)
 raw,controller_identity=payload(WORK/"controller001/result.json",1024**2);check_pin(controller_identity,CONTROL_ID)
 prior_control=json.loads(raw)
 if not (baseline["passed"] is True and baseline["inputs_unchanged"] is True and prior_control["completed"] is True
  and prior_control["admission_passed"] is True and baseline["canonical_tar_executed"] is False):
  raise ValueError("small admission is not sealed")
 record["small_admission"]={"observation":preflight_identity,"controller":controller_identity}
 historical={};history_inputs={}
 for relative,wanted in PRIOR_FAILURE_IDS.items():
  raw,identity=payload(WORK/relative,1024**2);check_pin(identity,wanted);history_inputs[relative]=identity
  if relative.endswith("/result.json"):historical[relative]=json.loads(raw)
 old=historical["canonical002/result.json"];old_control=historical["canonical-controller002/result.json"]
 if not (old["passed"] is False and old["canonical_tar_executed"] is True
  and old["error"]=={"type":"ValueError","message":"canonical tar emitted stderr"}
  and old_control["completed"] is True and old_control["canonical_passed"] is False
  and old_control["observation_receipt"]==PRIOR_FAILURE_IDS["canonical002/result.json"]):
  raise ValueError("fixed predecessor is not the retained failed attempt")
 record["previous_failed_attempt"]={"inputs":history_inputs,"helper_id":old_control["helper_id"],
  "canonical_passed":False,"canonical_hash_not_completed":True,"retained":True}
 ns={"uid":os.getuid(),"gid":os.getgid(),"uid_map":pathlib.Path("/proc/self/uid_map").read_text(),
  "gid_map":pathlib.Path("/proc/self/gid_map").read_text(),"user_namespace":os.readlink("/proc/self/ns/user"),
  "input_mountinfo":[l for l in pathlib.Path("/proc/self/mountinfo").read_text().splitlines() if l.split()[4]==str(BASE)]}
 status=process_status()
 if ns["uid"]!=0 or ns["gid"]!=0 or ns["uid_map"]!=baseline["namespace"]["uid_map"] or ns["gid_map"]!=baseline["namespace"]["gid_map"]:
  raise ValueError("source UID/GID namespace differs")
 if status!=EXPECTED_PROCESS_STATUS:raise ValueError("read-only helper privilege scope differs")
 if len(ns["input_mountinfo"])!=1 or not {"ro","noatime"}<=set(ns["input_mountinfo"][0].split()[5].split(",")):
  raise ValueError("read-only noatime source view required")
 record["namespace"]=ns;record["process_status"]=status
 libc=ctypes.CDLL(None,use_errno=True)
 if libc.prctl(36,1,0,0,0)!=0:raise OSError(ctypes.get_errno(),"PR_SET_CHILD_SUBREAPER")
 record["child_subreaper_enabled"]=True
 record["helper_priority"]=set_work_priority()
 source_before={p:directory(pathlib.Path(p)) for p in baseline["source_metadata_before"]}
 if {p:source_projection(d) for p,d in source_before.items()}!={p:source_projection(d) for p,d in baseline["source_metadata_before"].items()}:
  raise ValueError("known source directory metadata differs from small admission")
 record["fixed_source_metadata_before"]=source_before
 record["receipts_before"]={}
 for name,wanted in baseline["receipts"].items():
  raw,ident=payload(BASE/name,2*1024**2)
  check_pin(ident,{k:wanted["identity"][k] for k in ("bytes","sha256")})
  if ident["stat"]!=wanted["identity"]["stat"]:raise ValueError("fixed receipt metadata changed")
  record["receipts_before"][name]=ident
 tools_before=closure();record["tool_closure_before"]=tools_before
 if closure_projection(tools_before)!=closure_projection(baseline["static_execution_closure"]):
  raise ValueError("new helper execution closure differs from the admitted bytes/links")
 listrow=run_command("tar-loader-list",LOADER_PREFIX+["--list","/usr/bin/tar"],20,65536)
 record["actual_loader_resolution"]=verify_loader_list((OUT/"tar-loader-list.stdout").read_bytes(),tools_before)
 run_command("tar-version",LOADER_PREFIX+["/usr/bin/tar","--version"],20,65536)
 record["canonical_tar_executed"]=True
 row=run_command("canonical-stream",LOADER_PREFIX+["/usr/bin/tar"]+TAR_OPTIONS,1800,EXPECTED_BYTES,True)
 record["observed_stream"]=row["streams"]["stdout"]
 if record["observed_stream"]!=record["expected_stream"]:raise ValueError("canonical Fedora stream identity mismatch")
 record["stream_identity_matched"]=True
except BaseException as e:
 record["error"]={"type":type(e).__name__,"message":str(e)}
finally:
 try:
  if "process_status" in record:
   record["process_status_after"]=process_status()
   if record["process_status_after"]!=EXPECTED_PROCESS_STATUS:raise ValueError("helper capability scope changed")
  if "helper_priority" in record:
   record["helper_priority_after"]=priority_state()
   if record["helper_priority_after"]!=record["helper_priority"]["after"]:raise ValueError("helper priority changed")
  if source_before is not None:
   after={p:directory(pathlib.Path(p)) for p in source_before};record["fixed_source_metadata_after"]=after
   if after!=source_before:raise ValueError("fixed source metadata changed during observation")
  if tools_before is not None:
   after=closure();record["tool_closure_after"]=after
   if after!=tools_before:raise ValueError("tool bytes/full-stat/closure changed during execution")
  record["tracked_inputs_after"]={}
  for path,wanted in list(TRACKED.items()):
   raw,actual=payload(path,allow_links=not str(path).startswith(str(BASE)))
   if actual!=wanted:raise ValueError("tracked public input changed")
   record["tracked_inputs_after"][path]=actual
  record["tracked_inputs_unchanged"]=True
  if str(WORK/"canonical003.py") in TRACKED:record["self_after"]=TRACKED[str(WORK/"canonical003.py")]
 except BaseException as e:record["after_check_error"]={"type":type(e).__name__,"message":str(e)}
 record["complete"]=True
 record["passed"]=bool(record.get("stream_identity_matched") and "error" not in record and "after_check_error" not in record)
 record["full_tree_mutation_absence_claimed"]=False
 record["source_stability_scope"]="One exact canonical stream plus fixed source-directory/receipt and tool before/after checks. No unobserved subtree mutation history or future root-copy qualification is inferred."
 record["tool_future_dlopen_verified"]=False
 record["metadata_and_tool_read_bytes_charged"]=READ_BYTES
 record["finished_utc"]=utc();exit_code=0 if record["passed"] else 1;record["observer_exit_code"]=exit_code
 save(OUT/"result.json",record)
 print(json.dumps({"passed":record["passed"],"error":record.get("error"),"after_check_error":record.get("after_check_error"),
  "observed_stream":record.get("observed_stream"),"canonical_tar_executed":record["canonical_tar_executed"]}),flush=True)
sys.exit(exit_code)
