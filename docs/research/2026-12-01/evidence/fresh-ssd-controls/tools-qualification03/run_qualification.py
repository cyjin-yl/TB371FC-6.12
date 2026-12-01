#!/usr/bin/env python3
"""Unbound one-time new-SSD five-query host envelope; no source build or guest."""
from pathlib import Path
import argparse,ast,base64,datetime,hashlib,importlib.util,json,os,re,signal,stat,subprocess,sys,time,traceback
sys.dont_write_bytecode=True
os.umask(0o077)
HOSTROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
STAT_KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
REMOTE_PROGRAM='from pathlib import Path\nimport ast,base64,contextlib,hashlib,io,json,os,runpy,stat,sys,traceback\nsys.dont_write_bytecode=True\nB=Path("/build-hwen-ssd-91bf")\nKEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")\nNAMES=["result.json"]+[name+"."+kind for name in\n ("clang-version","ld-lld-version","pahole-version","main-cc-include","compat-cc-include") for kind in ("stdout","stderr")]\nTARGETS={\n "qualify_tools.py":B/"control/qualify_tools.py",\n "owned_tree.py":B/"control/owned_tree.py",\n "compiler-admission-result.json":B/"control/public-inputs/compiler-admission-result.json",\n "compiler-admission-parent-result.json":B/"control/public-inputs/compiler-admission-parent-result.json",\n "compiler-admission-root-review.json":B/"control/public-inputs/compiler-admission-root-review.json",\n "historical-compiler-validator.py":B/"control/public-inputs/historical-compiler-validator.py",\n "provision-result.json":B/"control/public-inputs/provision-result.json"}\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef stamp(p):return {k:getattr(p.lstat(),k) for k in KEYS}\ndef write(p,raw):\n fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)\n with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())\ndef fixed_read(p,wanted,limit=1048576):\n before=stamp(p)\n require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1\n         and 0<=before["st_size"]<=limit,"fixed bounded ordinary file required")\n raw=p.read_bytes()\n require(stamp(p)==before and len(raw)==before["st_size"]==wanted["bytes"]\n         and hashlib.sha256(raw).hexdigest()==wanted["sha256"],"fixed file bytes/stat differ")\n return raw,{"path":str(p),"bytes":len(raw),"sha256":wanted["sha256"],"stat":before}\npayload=json.loads(sys.stdin.read(1048577))\nrequire(len(json.dumps(payload))<=1048576,"stage packet exceeds one MiB")\nbinding=payload["binding"];files=payload["files"]\nrequire(os.geteuid()==0 and Path.cwd()==B and B.resolve(strict=True)==B,"fixed new namespace/cwd required")\nroot=stamp(B)\nrequire({k:root[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")}==binding["ssd_root_identity"],\n        "new SSD root identity differs")\nfor p in (B/"control",B/"control/public-inputs"):\n require(p.resolve(strict=True)==p and stat.S_ISDIR(p.lstat().st_mode),"canonical provisioned control directories required")\nrequire(set(files)==set(TARGETS),"exact seven source/input files required")\nwork=B/"tool-qualification01";claim=B/"control/tool-qualification-launch01.json"\nrequire(not os.path.lexists(work) and not os.path.lexists(claim),"one-time tool qualification was already claimed")\nrequire(all(not os.path.lexists(p) for p in TARGETS.values()),"preserve any pre-existing tool qualification input")\ndecoded={};total=0\nfor name,row in files.items():\n raw=base64.b64decode(row["base64"],validate=True);total+=len(raw)\n require(len(raw)==row["bytes"] and 0<len(raw)<=262144 and total<=1048576\n         and hashlib.sha256(raw).hexdigest()==row["sha256"],"bounded stage input byte identity differs")\n decoded[name]=raw\nsource=decoded["qualify_tools.py"];tree=ast.parse(source)\nnodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="BINDING" for t in n.targets)]\nrequire(len(nodes)==1 and ast.literal_eval(nodes[0].value)==binding,"bound recipe literal differs")\ncompile(tree,str(TARGETS["qualify_tools.py"]),"exec")\nwrite(claim,(json.dumps({"schema":"tb371fc-hwen-ssd-tools-one-time-claim-v1",\n "worker":{"bytes":len(source),"sha256":hashlib.sha256(source).hexdigest()},\n "instance":binding["instance"],"automatic_retry_permitted":False},sort_keys=True,indent=2)+"\\n").encode())\nbefore={};after={};summary_text="";code=1;error=None;body_started=False;created=[];capture={};capture_errors={}\ntry:\n for name,p in TARGETS.items():\n  write(p,decoded[name]);created.append(str(p))\n  ignored,before[name]=fixed_read(p,files[name])\n out=io.StringIO()\n sys.argv=[str(TARGETS["qualify_tools.py"]),"--recipe-sha256",files["qualify_tools.py"]["sha256"]]\n body_started=True\n with contextlib.redirect_stdout(out):\n  try:runpy.run_path(str(TARGETS["qualify_tools.py"]),run_name="__main__")\n  except SystemExit as exc:\n   require(type(exc.code) is int,"actual worker exit must be an integer");code=exc.code\n  else:code=0\n summary_text=out.getvalue()\nexcept BaseException:\n error=traceback.format_exc();code=1\nfinally:\n if "out" in locals():summary_text=out.getvalue()\n total=0\n for name in NAMES:\n  p=work/name\n  if not os.path.lexists(p):continue\n  try:\n   s=stamp(p);limit=1048576 if name=="result.json" else 65536\n   require(p.resolve(strict=True)==p and stat.S_ISREG(s["st_mode"]) and s["st_nlink"]==1\n           and 0<=s["st_size"]<=limit,"only fixed original small outputs may be captured")\n   raw=p.read_bytes();total+=len(raw)\n   require(stamp(p)==s and len(raw)==s["st_size"] and total<=1048576,"original output changed or total cap exceeded")\n   capture[name]={"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),\n                  "stat":s,"base64":base64.b64encode(raw).decode()}\n  except BaseException as exc:capture_errors[name]=repr(exc);code=1\n for name,p in TARGETS.items():\n  try:ignored,after[name]=fixed_read(p,files[name])\n  except BaseException as exc:capture_errors["source_after:"+name]=repr(exc);code=1\n try:summary=json.loads(summary_text)\n except BaseException as exc:summary=None;capture_errors["worker_summary"]=repr(exc);code=1\n if before!=after:capture_errors["source_before_after"]="not equal";code=1\n packet={"schema":"tb371fc-hwen-ssd-tools-inline-capture-v1","body_exit_code":code,"body_started":body_started,\n         "worker_summary_raw":summary_text,"worker_summary":summary,\n         "source_before":before,"source_after":after,"created_files":created,\n         "files":capture,"capture_errors":capture_errors,"error":error,\n         "one_time_claim":str(claim),"automatic_retry_permitted":False}\n print(json.dumps(packet,sort_keys=True),flush=True)\nraise SystemExit(code)\n'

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

# Bind only after the new instance and the completed provision raw are reviewed.
ADMISSION=None
BUDGET=900
B=Path("/build-hwen-ssd-91bf")
BUNDLE=HOSTROOT/"hwen-ssd-tools-qualification-bound01"
HOST_SOURCE=BUNDLE/"run_qualification.py"
OUT=HOSTROOT/"hwen-ssd-tools-qualification01"
RESULT=OUT/"host-result.json"
CAPTURE_NAMES=["result.json"]+[n+"."+k for n in ("clang-version","ld-lld-version","pahole-version","main-cc-include","compat-cc-include") for k in ("stdout","stderr")]
FIXED_INPUTS={
 "owned_tree.py":("owned_tree.py",13904,"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),
 "compiler-admission-result.json":("public-inputs/compiler-admission-result.json",47278,"8a25cbd8e1b7e1db394176dfffdc77aba87f071894611a8e7db29f39d32af5e7"),
 "compiler-admission-parent-result.json":("public-inputs/compiler-admission-parent-result.json",10237,"5e06d4d4a90a4b3c4c40767425e65bb3d475e1ec5330bdea53a758576e2aae23"),
 "compiler-admission-root-review.json":("public-inputs/compiler-admission-root-review.json",6476,"f862ce2150e8c769d67a94db1de5209a00cea1db57419e8aa6587bbeca603701"),
 "historical-compiler-validator.py":("public-inputs/historical-compiler-validator.py",138935,"8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c")}
INSPECT_FORMAT='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Image":{{json .Image}},"Mounts":{{json .Mounts}},"ReadonlyRootfs":{{json .HostConfig.ReadonlyRootfs}},"Memory":{{json .HostConfig.Memory}},"MemorySwap":{{json .HostConfig.MemorySwap}},"NetworkMode":{{json .HostConfig.NetworkMode}},"Privileged":{{json .HostConfig.Privileged}},"RestartPolicy":{{json .HostConfig.RestartPolicy}}}'

def admitted():
 require(type(ADMISSION) is dict and set(ADMISSION)=={"binding","worker","provision_origin"},
         "new instance, final source and completed provisioning are still unbound")
 for row in (ADMISSION["worker"],ADMISSION["provision_origin"]):
  require(type(row.get("bytes")) is int and row["bytes"]>0
          and type(row.get("sha256")) is str and re.fullmatch("[0-9a-f]{64}",row["sha256"]),"explicit final input identity required")
 p=ADMISSION["provision_origin"].get("path")
 require(type(p) is str and str(Path(p))==p and Path(p).is_relative_to(HOSTROOT),"fixed public host provision path required")
 require({k:ADMISSION["provision_origin"][k] for k in ("bytes","sha256")}==ADMISSION["binding"].get("provision_receipt"),
         "provision origin and worker binding differ")

def read_public(path,wanted):
 before=stamp(path)
 require(path.resolve(strict=True)==path and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
         and 0<before["st_size"]<=262144,"bounded canonical single-link public input required")
 raw=path.read_bytes()
 require(stamp(path)==before and len(raw)==before["st_size"]==wanted["bytes"]
         and hashlib.sha256(raw).hexdigest()==wanted["sha256"],"exact reviewed public input differs")
 return raw,{"path":str(path),"bytes":len(raw),"sha256":wanted["sha256"],"stat":before}

def inputs_snapshot(host_sha):
 specs={name:(BUNDLE/rel,{"bytes":n,"sha256":h}) for name,(rel,n,h) in FIXED_INPUTS.items()}
 specs["qualify_tools.py"]=(BUNDLE/"qualify_tools.py",ADMISSION["worker"])
 specs["provision-result.json"]=(Path(ADMISSION["provision_origin"]["path"]),ADMISSION["provision_origin"])
 raw={};ids={}
 for name,(path,wanted) in specs.items():raw[name],ids[name]=read_public(path,wanted)
 p=HOST_SOURCE;s=stamp(p);b=p.read_bytes()
 require(p.resolve(strict=True)==p and stat.S_ISREG(s["st_mode"]) and s["st_nlink"]==1
         and len(b)<=131072 and s==stamp(p) and hashlib.sha256(b).hexdigest()==host_sha,"host source changed")
 ids["host"]={"path":str(p),"bytes":len(b),"sha256":host_sha,"stat":s}
 return raw,ids

def inspect_instance(call,label):
 binding=ADMISSION["binding"]
 raw=call(label,PREFIX+["docker","inspect","--type","container","--format",INSPECT_FORMAT,
                       binding["instance"]["Id"],binding["container_name"]],None,60)
 rows=[json.loads(x) for x in raw.decode().splitlines()]
 require(len(rows)==2 and rows[0]==rows[1],"fixed ID/name do not select the same instance")
 row=rows[0]
 require({k:row[k] for k in binding["instance"]}==binding["instance"]
         and row["Name"]=="/"+binding["container_name"] and row["Running"] is True,
         "new instance changed or is not running")
 require(row["ReadonlyRootfs"] is True and row["Memory"]==12*1024**3 and row["MemorySwap"]==12*1024**3
         and row["NetworkMode"]=="bridge" and row["Privileged"] is False
         and row["RestartPolicy"]["Name"]=="no","new instance resource policy differs")
 mounts=row["Mounts"]
 require(len(mounts)==1 and mounts[0]["Type"]=="bind" and mounts[0]["Source"]==binding["ct_root"]
         and mounts[0]["Destination"]==str(B) and mounts[0]["RW"] is True,"sole reviewed SSD bind differs")
 return row

def preserve_packet(raw):
 """Preserve same-attempt originals even if its worker or final admission failed."""
 packet=json.loads(raw)
 require(packet.get("schema")=="tb371fc-hwen-ssd-tools-inline-capture-v1","actual returned packet schema differs")
 write_new(OUT/"inline-capture.json",raw)
 originals=packet.get("files")
 require(type(originals) is dict and set(originals).issubset(set(CAPTURE_NAMES)),"fixed capture names required")
 directory=OUT/"actual-evidence";directory.mkdir(mode=0o700)
 copies={};total=0
 for name,row in originals.items():
  b=base64.b64decode(row["base64"],validate=True);total+=len(b)
  require(len(b)==row["bytes"] and len(b)<=(1048576 if name=="result.json" else 65536)
          and total<=1048576 and hashlib.sha256(b).hexdigest()==row["sha256"],"original capture bytes differ")
  p=directory/name;write_new(p,b)
  copies[name]={"origin":{k:row[k] for k in ("path","bytes","sha256","stat")},
                "copy":{"path":str(p),"bytes":len(b),"sha256":row["sha256"],"stat":stamp(p)}}
 return packet,copies

def main():
 global started,deadline
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--reviewed-source-sha256",required=True);args=parser.parse_args()
 # A preparation with None cannot create output, inspect Docker or launch anything.
 admitted()
 require(type(args.reviewed_source_sha256) is str and re.fullmatch("[0-9a-f]{64}",args.reviewed_source_sha256),
         "reviewed host SHA required")
 require(os.geteuid()==1000 and HOSTROOT.resolve(strict=True)==HOSTROOT
         and Path(__file__).resolve(strict=True)==HOST_SOURCE,"fixed host execution source required")
 started=time.monotonic();deadline=started+BUDGET
 raw_inputs,before=inputs_snapshot(args.reviewed_source_sha256)
 source=raw_inputs["qualify_tools.py"]
 nodes=ast.parse(source)
 binding_nodes=[n for n in nodes.body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=="BINDING" for t in n.targets)]
 require(len(binding_nodes)==1 and ast.literal_eval(binding_nodes[0].value)==ADMISSION["binding"],
         "final worker binding literal differs")
 spec=importlib.util.spec_from_file_location("reviewed_new_ssd_tools",BUNDLE/"qualify_tools.py")
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 require(module.require_bound()==ADMISSION["binding"],"fixed worker binding contract differs")
 require(json.loads(raw_inputs["provision-result.json"]).get("complete") is True
         and json.loads(raw_inputs["provision-result.json"]).get("passed") is True,"completed provision raw required")
 packet={"binding":ADMISSION["binding"],"files":{name:{"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
            "base64":base64.b64encode(b).decode()} for name,b in raw_inputs.items()}}
 payload=json.dumps(packet,separators=(",",":"))
 require(len(payload.encode())<=1048576,"bounded source-only deployment packet required")
 OUT.mkdir(mode=0o700)
 record={"schema":"tb371fc-hwen-ssd-tools-qualification-host-v1","complete":False,"passed":False,
         "started_utc":now(),"host_budget_seconds":BUDGET,"worker_budget_seconds":600,"worker_client_timeout_seconds":720,
         "commands":[],"instance":ADMISSION["binding"]["instance"],"source_before":before,
         "new_query_count_expected":5,"automatic_retry_permitted":False,"probe_execution_requested":False,
         "remote_state_unknown":False,"historical_compiler_admission_executed":False,
         "source_factory_or_build_executed":False,"D1_or_rootfs_accessed":False,
         "execution_payload_sha256":hashlib.sha256(REMOTE_PROGRAM.encode()).hexdigest()}
 publication=Publication(record)
 for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(number,publication.latch)
 def call(label,argv,payload=None,limit=60):
  publication.check();row={"label":label};record["commands"].append(row);publication.checkpoint()
  try:
   b=run_client(argv,payload,row,limit);publication.check();return b
  finally:publication.checkpoint()
 received=None;capture_saved=False;published=False
 try:
  publication.checkpoint()
  record["instance_before"]=inspect_instance(call,"new-instance-before")
  record["probe_execution_requested"]=True
  received=call("single-five-query-qualification",PREFIX+["docker","exec","-i","-w",str(B),
               ADMISSION["binding"]["instance"]["Id"],"python3","-u","-B","-c",REMOTE_PROGRAM],payload,720)
  packet,copies=preserve_packet(received);capture_saved=True
  record["original_output_copies"]=copies
  require(packet["body_started"] is True and packet["body_exit_code"]==0
          and packet["capture_errors"]=={} and packet["error"] is None
          and packet["source_before"]==packet["source_after"]
          and set(packet["source_before"])==set(raw_inputs),"actual worker execution/source closure differs")
  for name,b in raw_inputs.items():
   row=packet["source_before"][name]
   require(row["bytes"]==len(b) and row["sha256"]==hashlib.sha256(b).hexdigest(),"remote installed source differs")
  require(set(packet["files"])==set(CAPTURE_NAMES),"exact original result plus ten query logs required")
  actual_raw=(OUT/"actual-evidence/result.json").read_bytes();actual=json.loads(actual_raw)
  result_id=copies["result.json"]["origin"]
  summary=packet["worker_summary"]
  require(summary==json.loads(packet["worker_summary_raw"]) and summary["complete"] is True
          and summary["passed"] is True and summary["published"] is True and summary["query_count"]==5
          and summary["bytes"]==len(actual_raw) and summary["sha256"]==hashlib.sha256(actual_raw).hexdigest(),
          "actual worker summary and terminal raw differ")
  proof=module.validate_tools_qualification(actual,result_id)
  record["worker_result"]=result_id;record["qualification"]=proof;record["worker_summary"]=summary
  record["instance_after"]=inspect_instance(call,"new-instance-after")
  require(record["instance_before"]==record["instance_after"],"instance/mount changed during new tool qualification")
  ignored,after=inputs_snapshot(args.reviewed_source_sha256)
  record["source_after"]=after
  require(after==before,"host source/input closure changed")
  require([r["label"] for r in record["commands"]]==["new-instance-before","single-five-query-qualification","new-instance-after"]
          and all(r["child_started"] is True and r["child_reaped"] is True and r["already_reaped_ECHILD"] is True
                  and type(r["exit_code"]) is int and r["exit_code"]==0 and r["forced_cleanup"] is False
                  and not r.get("error") and not r.get("cleanup_errors") for r in record["commands"]),
          "three actual host clients did not exit/wait/reap cleanly")
  publication.check()
  record.update(complete=True,passed=True,source_before_after_equal=True,
                fixed_instance_before_after_equal=True,five_query_worker_and_host_jointly_qualified=True)
 except BaseException:
  record.update(complete=False,passed=False,error=traceback.format_exc())
  record["remote_state_unknown"]=any(r.get("remote_state_requires_inspection") for r in record["commands"])
  if not capture_saved:
   try:
    candidates=[r for r in record["commands"] if r["label"]=="single-five-query-qualification"]
    if candidates and candidates[0].get("stdout"):
     packet,copies=preserve_packet(candidates[0]["stdout"].encode())
     capture_saved=True;record["original_output_copies"]=copies
     record["failed_worker_summary"]=packet.get("worker_summary")
   except BaseException as error:record["failure_capture_error"]=repr(error)
 finally:
  if "source_after" not in record:
   try:
    ignored,after=inputs_snapshot(args.reviewed_source_sha256);record["source_after"]=after
    record["source_before_after_equal"]=after==before
   except BaseException as error:record["source_after_error"]=repr(error)
  if record.get("source_before_after_equal") is not True:record.update(complete=False,passed=False)
  published=publication.publish()
  terminal=RESULT.read_bytes()
  print(json.dumps({"schema":record["schema"],"complete":record["complete"],"passed":record["passed"],
      "published":published,"result":{"path":str(RESULT),"bytes":len(terminal),"sha256":hashlib.sha256(terminal).hexdigest()},
      "worker_result":record.get("worker_result"),"remote_state_unknown":record["remote_state_unknown"],
      "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")},sort_keys=True),flush=True)
 return 0 if published and record["complete"] and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
