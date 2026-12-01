#!/usr/bin/env python3
import base64,hashlib,json,os,signal,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf/hwen-fresh-ssd-builder-tests-execution02")
CID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
EXPECTED={"Id":CID,"Pid":2043602,"StartedAt":"2026-11-25T18:00:08.385204118Z","Image":"sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"}
K=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
NUMBER=2
RESULT=ROOT/("batch%02d-host-result.json"%NUMBER)
START=time.monotonic();DEADLINE=START+180
record={"schema":"tb371fc-hwen-fresh-ssd-tests-host-v1","batch":NUMBER,"complete":False,"passed":False,"commands":[],"builder_started":False}
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in K}
def ident(p):
 before=stamp(p);raw=p.read_bytes()
 if stamp(p)!=before:raise ValueError("public source changed")
 return {"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
def write(p,b):
 with p.open("xb") as f:f.write(b);f.flush();os.fsync(f.fileno())
def run(label,argv,stdin=None,limit=4*1024**2):
 remaining=DEADLINE-time.monotonic()
 if remaining<=0:raise TimeoutError("host metadata host deadline")
 row={"label":label,"argv":argv,"child_started":False,"child_reaped":False,"forced_cleanup":False}
 record["commands"].append(row);proc=None
 try:
  proc=subprocess.Popen(argv,stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
       stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  row.update(pid=proc.pid,child_started=True)
  try:out,err=proc.communicate(stdin,timeout=remaining)
  except BaseException:
   row["forced_cleanup"]=True
   if proc.returncode is None:
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:pass
   try:out,err=proc.communicate(timeout=3)
   except subprocess.TimeoutExpired:
    if proc.returncode is None:
     try:os.killpg(proc.pid,signal.SIGKILL)
     except ProcessLookupError:pass
    out,err=proc.communicate(timeout=2)
   raise
  proc.wait(timeout=1)
  row.update(exit_code=proc.returncode,child_reaped=True)
  try:os.waitpid(proc.pid,os.WNOHANG)
  except ChildProcessError:row["already_reaped_ECHILD"]=True
  else:row["already_reaped_ECHILD"]=False
  write(ROOT/(label+".stdout"),out);write(ROOT/(label+".stderr"),err)
  row.update(stdout=ident(ROOT/(label+".stdout")),stderr=ident(ROOT/(label+".stderr")))
  if len(out)>limit or len(err)>1024**2:raise ValueError("bounded source output exceeded")
  if proc.returncode!=0:raise RuntimeError(label+" exit "+str(proc.returncode))
  return out
 except BaseException as e:
  row["error"]=repr(e);record["remote_test_state_requires_inspection"]=True
  raise
 finally:
  if proc is not None:
   if proc.returncode is not None:row.update(exit_code=proc.returncode,child_reaped=True)
   for stream in (proc.stdin,proc.stdout,proc.stderr):
    if stream is not None and not stream.closed:stream.close()
def inspect(label):
 raw=run(label,["sudo","-n","/usr/sbin/pct","exec","102","--","docker","inspect",CID])
 obj=json.loads(raw)[0];got={"Id":obj["Id"],"Pid":obj["State"]["Pid"],"StartedAt":obj["State"]["StartedAt"],"Image":obj["Image"]}
 if got!=EXPECTED or not obj["State"]["Running"]:raise ValueError("fixed author instance changed")
 return got
try:
 payload_path=ROOT/("batch%02d-payload.json"%NUMBER);writer_path=ROOT/("batch%02d-writer.py"%NUMBER)
 record["sources_before"]={str(p):ident(p) for p in (Path(__file__),payload_path,writer_path)}
 payload=json.loads(payload_path.read_bytes())
 record["instance_before"]=inspect("batch%02d-inspect-before"%NUMBER)
 if NUMBER==1:
  specs={
  "owned_tree.py":("19f0dc66361166ba0fa5003bbf03e30c583cb8c7","5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),
  "hwen_recipe_support.py":("3f06871443303a7785efbe50e712f72440ab8441","9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"),
  "candidate66db.py":("e58d1f968769640a0c24f33132e3d63a1c25a063","66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15"),
  "producer8227.py":("26f7412196ad26adc9be5fc2b109bb310e0265d3","8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"),
  "outer595.py":("7174ab1563f1a5f85b5d974a1504789d4014a537","595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369")}
  payload["origins"]={}
  for name,(blob,pin) in specs.items():
   raw=run("batch01-git-"+name,["git","--git-dir=/home/ezra/tmp/tb371fc-publish-91bf/linux-display/repo.git","cat-file","blob",blob])
   if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError("public Git origin changed")
   payload["origins"][name]={"sha256":pin,"git_blob":blob,"raw_utf8":raw.decode()}
 raw=run("batch%02d-c1-metadata-test"%NUMBER,["sudo","-n","/usr/sbin/pct","exec","102","--","docker","exec","-i",CID,
          "python3","-B","-c",writer_path.read_text()],(json.dumps(payload,sort_keys=True)+"\n").encode())
 result=json.loads(raw)
 record["body_result"]={k:result.get(k) for k in ("complete","passed","preparation","work","actual_harness_exit_code","harness_stdout","capture_error","missing","elapsed_seconds","source_before","source_after","actual_kernel_built","all_production_gates_unbound")}
 if NUMBER==2:
  review=ROOT/"actual-evidence";review.mkdir(mode=0o700)
  for name,item in result["capture"].items():
   if Path(name).name!=name:raise ValueError("unsafe captured basename")
   b=item["raw_utf8"].encode()
   if len(b)!=item["identity"]["bytes"] or hashlib.sha256(b).hexdigest()!=item["identity"]["sha256"]:raise ValueError("captured public source differs")
   write(review/name,b)
  record["capture"]={name:{"current_copy":ident(review/name),"source_identity":item["identity"]}
                     for name,item in result["capture"].items()}
 record["instance_after"]=inspect("batch%02d-inspect-after"%NUMBER)
 record["sources_after"]={str(p):ident(p) for p in (Path(__file__),payload_path,writer_path)}
 if record["sources_before"]!=record["sources_after"]:raise ValueError("orchestration inputs changed")
 if result.get("complete") is not True or result.get("passed") is not True:raise ValueError("actual metadata harness did not pass; raw capture retained")
 record.update(complete=True,passed=True)
except BaseException as e:
 record.update(error=repr(e),traceback=traceback.format_exc())
finally:
 record["elapsed_seconds"]=time.monotonic()-START
 write(RESULT,(json.dumps(record,sort_keys=True,indent=2)+"\n").encode())
 print(json.dumps({"complete":record["complete"],"passed":record["passed"],"result":str(RESULT),
                   "bytes":RESULT.stat().st_size,"sha256":hashlib.sha256(RESULT.read_bytes()).hexdigest()}),flush=True)
raise SystemExit(0 if record["passed"] else 1)
