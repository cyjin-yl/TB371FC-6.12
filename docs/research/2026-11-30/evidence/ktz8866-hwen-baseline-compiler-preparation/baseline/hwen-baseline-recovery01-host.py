#!/usr/bin/env python3
"""Single bounded launch of the reviewed baseline recovery; no automatic retry."""
from pathlib import Path
import argparse,base64,datetime,hashlib,json,os,re,signal,subprocess,time,traceback
os.umask(0o077)
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
SELF=ROOT/"hwen-baseline-recovery01-host.py"
OUT=ROOT/"hwen-baseline-recovery01-host"
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
CID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
EXPECTED=[CID,"/tb371fc-build-ssd-20261123",True,"2026-11-25T18:00:08.385204118Z",2043602,
 "sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"]
CONTROL="/build-hwen-91bf/hwen-control-recovery-01"
PREP=CONTROL+"/hwen-baseline-recovery-preparation01"
PRODUCER_SHA="0c85e739463d70b6ce30d182b8c7b2c34c7acbd350a678eaccdea2112801bb3c"
OUTER_SHA="1bd653745c3321a0fc2a3f7bcb160d4237a57dff44cbcb93567cb2cc5d6a3963"
BODY_SECONDS=21600
HOST_SECONDS=21900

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


def inspect(label):
    fmt='{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},"Pid":{{json .State.Pid}},"Image":{{json .Image}}}'
    row={"label":label};record["commands"].append(row)
    raw=run_client(PREFIX+["docker","inspect","--format",fmt,CID],None,row,30)
    value=json.loads(raw)
    require([value[k] for k in ("Id","Name","Running","StartedAt","Pid","Image")]==EXPECTED,
            "fixed Linux container instance changed")
    return value

TERMINAL_READER=r'''
from pathlib import Path
import base64,hashlib,importlib.util,json,os,stat,sys
sys.dont_write_bytecode=True
ROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP=ROOT/"hwen-baseline-recovery-preparation01"
SOURCE=PREP/"recover_baseline.py"
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
def require(ok,msg):
 if not ok:raise ValueError(msg)
def stamp(p):
 s=p.lstat();return {k:getattr(s,k) for k in KEYS}
def read(p,wanted=None,limit=1024**2):
 before=stamp(p)
 require(p.resolve(strict=True)==p and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
         and before["st_uid"]==before["st_gid"]==0 and 0<before["st_size"]<=limit,"ordinary bounded public receipt required")
 raw=p.read_bytes()
 require(stamp(p)==before and len(raw)==before["st_size"],"terminal input changed while reading")
 sha=hashlib.sha256(raw).hexdigest()
 require(wanted is None or sha==wanted,"reviewed producer source pin changed")
 return raw,{"path":str(p),"bytes":len(raw),"sha256":sha,"stat":before}
require(os.geteuid()==0 and len(sys.argv)==2,"fixed root reader and exact producer SHA required")
raw,source_id=read(SOURCE,sys.argv[1])
spec=importlib.util.spec_from_file_location("terminal_baseline_recovery_validator",SOURCE)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
items={}
for name,path in (("producer",ROOT/"recovered-baseline01/recovery-result.json"),
                  ("outer",ROOT/"recovered-baseline01-wrapper-result.json")):
 raw,info=read(path);items[name]={"identity":info,"raw_base64":base64.b64encode(raw).decode(),"value":json.loads(raw)}
source_receipt={k:items["producer"]["identity"][k] for k in ("path","bytes","sha256")}
contract=module.validate_recovery(items["producer"]["value"],items["outer"]["value"],source_receipt)
require(stamp(SOURCE)==source_id["stat"],"validator changed during terminal admission")
for row in items.values():
 require(stamp(Path(row["identity"]["path"]))==row["identity"]["stat"],"terminal receipt changed")
 del row["value"]
print(json.dumps({"schema":"tb371fc-hwen-baseline-recovery-terminal-capture-v1","passed":True,
 "metadata_only":True,"inventory_or_copy_started_by_reader":False,"contract":contract,
 "source":source_id,"receipts":items},sort_keys=True))
'''
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--recipe-sha256",required=True)
args=parser.parse_args()
require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256) is not None,"exact host source SHA required")
require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT and Path(__file__).resolve(strict=True)==SELF,
        "fixed ezra host orchestration path required")
require(hashlib.sha256(SELF.read_bytes()).hexdigest()==args.recipe_sha256,"host source changed")
started=time.monotonic();deadline=started+HOST_SECONDS
OUT.mkdir(mode=0o700)
record={"schema":"tb371fc-hwen-baseline-source-recovery-host-v1","started_utc":now(),
 "recipe_sha256":args.recipe_sha256,"producer_sha256":PRODUCER_SHA,"outer_sha256":OUTER_SHA,
 "body_budget_seconds":BODY_SECONDS,"host_client_budget_seconds":HOST_SECONDS,
 "automatic_retry_permitted":False,"commands":[],"launched":False,"passed":False}
def write_new(name,raw):
 with (OUT/name).open("xb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
try:
    record["container_before"]=inspect("fixed-instance-before")
    argv=PREFIX+["docker","exec","-i","-w",CONTROL,CID,"python3","-u","-B",PREP+"/run_recovery.py",
          "--recipe-sha256",PRODUCER_SHA,"--wrapper-sha256",OUTER_SHA]
    row={"label":"bounded-baseline-source-recovery"};record["commands"].append(row)
    record.update(launched=True,launch_requested_utc=now(),argv=argv)
    write_new("launch.json",(json.dumps(record,sort_keys=True,indent=2)+"\n").encode())
    raw=run_client(argv,None,row,21840)
    summary=json.loads(raw)
    require(summary.get("passed") is True and summary.get("complete") is True
            and summary.get("receipt_written") is True and summary.get("child_reaped") is True
            and summary.get("already_reaped_ECHILD") is True and summary.get("exit_code")==0,
            "actual bounded recovery did not succeed")
    record["outer_summary"]=summary
    record["container_after"]=inspect("fixed-instance-after")
    require(record["container_after"]==record["container_before"],"container instance changed")
    row={"label":"terminal-public-receipts"};record["commands"].append(row)
    raw=run_client(PREFIX+["docker","exec","-i","-w",CONTROL,CID,"python3","-B","-",PRODUCER_SHA],
                   TERMINAL_READER,row,45)
    value=json.loads(raw)
    require(value.get("passed") is True and value.get("metadata_only") is True
            and value.get("inventory_or_copy_started_by_reader") is False,"terminal metadata admission failed")
    write_new("terminal-capture.json",raw)
    record["terminal_capture"]={"path":str(OUT/"terminal-capture.json"),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
    record["receipts"]={name:row["identity"] for name,row in value["receipts"].items()}
    record["passed"]=True
except BaseException:
    record["error"]=traceback.format_exc()
finally:
    record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)
    raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode()
    write_new("host-result.json",raw)
    print(json.dumps({"passed":record["passed"],"launched":record["launched"],
       "host_result":str(OUT/"host-result.json"),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
       "receipts":record.get("receipts"),"error":record.get("error")}),flush=True)
raise SystemExit(0 if record["passed"] else 1)
