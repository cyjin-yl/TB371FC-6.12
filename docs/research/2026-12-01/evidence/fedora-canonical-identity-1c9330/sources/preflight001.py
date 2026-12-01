#!/usr/bin/env python3
"""Bounded read-only Fedora receipt, namespace and tool-closure observation.
No tree enumeration, tar stream, build, signer or guest is executed.
"""
import ctypes, datetime, hashlib, json, os, pathlib, resource, selectors, signal
import stat, struct, subprocess, sys, time

WORK=pathlib.Path("/work")
OUT=WORK/"preflight001"
BASE=pathlib.Path("/inputs/fedora-base")
ORIGIN="/work/fedora-system-integration-v1"
PINNED={
 "fedora-system-integration.json":"66ac854b2bc938aed147afe0355b57fcbba856c874e9d82cec4cad663b1c87d9",
 "runtime.json":"10a373bfc3291aabe564c8f7af90265900763eadfe3167a7384cc4dcd596544b",
 "vm-verify-01/result.json":"223f73b253a48995dd238575e64aad055e11f311c658aa03534b49c570095675",
}
FIELDS=("st_dev","st_ino","st_mode","st_nlink","st_uid","st_gid","st_size","st_mtime_ns","st_ctime_ns")
MAX_BYTES=96*1024**2
READ_BYTES=0
TRACKED={}
RAW={}
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp(path): return {k:getattr(os.lstat(path),k) for k in FIELDS}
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
OUT.mkdir(mode=0o700)
record={"schema":"tb371fc-fedora-canonical-small-admission-v1","started_utc":utc(),
 "source_origin":ORIGIN,"source_view":str(BASE),"complete":False,"passed":False,
 "canonical_tar_executed":False,"source_tree_enumerated":False,"source_payloads_written":False,
 "build_executed":False,"signing_executed":False,"guest_executed":False,"errors":[],"receipts":{}}
exit_code=1
try:
 self_raw,self_id=payload(WORK/"preflight001.py",1024**2)
 record["self_before"]=self_id
 record["namespace"]={"uid":os.getuid(),"euid":os.geteuid(),"gid":os.getgid(),"egid":os.getegid(),
  "uid_map":pathlib.Path("/proc/self/uid_map").read_text(),"gid_map":pathlib.Path("/proc/self/gid_map").read_text(),
  "self_user_namespace":os.readlink("/proc/self/ns/user"),"pid1_user_namespace":os.readlink("/proc/1/ns/user"),
  "hostname":pathlib.Path("/etc/hostname").read_text().strip(),
  "status":{line.split(":",1)[0]:line.split(":",1)[1].strip() for line in pathlib.Path("/proc/self/status").read_text().splitlines()
   if line.startswith(("CapInh:","CapPrm:","CapEff:","CapBnd:","CapAmb:","NoNewPrivs:","Seccomp:"))},
  "input_mountinfo":[line for line in pathlib.Path("/proc/self/mountinfo").read_text().splitlines()
   if line.split()[4] in ("/inputs/fedora-base","/work")]}
 paths=[BASE,BASE/"rootfs",BASE/"rootfs/var/log/journal"]
 record["source_metadata_before"]={}
 for path in paths:
  try:record["source_metadata_before"][str(path)]=directory(path)
  except Exception as e:record["errors"].append({"stage":"source-metadata","path":str(path),"type":type(e).__name__,"error":str(e)})
 for i,(name,wanted) in enumerate(PINNED.items()):
  row={"origin":ORIGIN+"/"+name,"view_path":str(BASE/name),"expected_sha256":wanted,"passed":False}
  try:
   raw,ident=payload(BASE/name,2*1024**2)
   row["identity"]=ident
   with (OUT/("receipt-"+str(i)+".original.json")).open("xb") as f:f.write(raw)
   data=json.loads(raw)
   if ident["sha256"]!=wanted:raise ValueError("receipt SHA mismatch")
   if name=="vm-verify-01/result.json":
    row["historical_vm_gate"]={"passed":data.get("passed"),"guest_gates_match":data.get("guest_gates_match"),
     "selinux":data.get("guest_result",{}).get("selinux")}
    if row["historical_vm_gate"]!={"passed":True,"guest_gates_match":True,"selinux":"Enforcing"}:
     raise ValueError("historical VM gate differs")
   row["passed"]=True
  except Exception as e:
   row["error"]={"type":type(e).__name__,"message":str(e)}
   record["errors"].append({"stage":"receipt","path":name,**row["error"]})
  record["receipts"][name]=row
 record["tool_seeds"]={}
 for path in ("/usr/bin/python3.13","/usr/bin/tar"):
  raw,info=payload(path,allow_links=True);record["tool_seeds"][path]=info
 if record["errors"]:raise ValueError("small input admission failed; no closure or canonical stream")
 record["static_execution_closure"]=closure()
 record["source_metadata_after"]={str(path):directory(path) for path in paths}
 if record["source_metadata_after"]!=record["source_metadata_before"]:raise ValueError("source metadata changed")
 for path,expected in list(TRACKED.items()):
  raw,actual=payload(path,allow_links=not str(path).startswith(str(BASE)))
  if actual!=expected:raise ValueError("input bytes changed: "+path)
 record["inputs_unchanged"]=True
 record["self_after"]=TRACKED[str(WORK/"preflight001.py")]
 record["complete"]=record["passed"]=True
 exit_code=0
except BaseException as e:
 record["error"]={"type":type(e).__name__,"message":str(e)}
finally:
 record["read_bytes_charged"]=READ_BYTES
 record["finished_utc"]=utc()
 record["observer_exit_code"]=exit_code
 save(OUT/"result.json",record)
 print(json.dumps({"passed":record["passed"],"error":record.get("error"),"receipt_passes":{k:v["passed"] for k,v in record["receipts"].items()},
  "read_bytes_charged":READ_BYTES,"canonical_tar_executed":False}),flush=True)
sys.exit(exit_code)
