from pathlib import Path
import ast,base64,datetime,hashlib,json,os,signal,subprocess,time,traceback
os.umask(0o077)
ROOT=Path("/home/ezra/tmp/tb371fc-publish-91bf")
OUT=ROOT/"hwen-public-input-receipts-capture01"
SOURCE=ROOT/"hwen-public-input-receipts-capture01.py"
PARENT=ROOT/"hwen-owned-tree-fd-selfcheck02-host.py"
BODY='from pathlib import Path\nimport base64,datetime,hashlib,json,os,stat,time\nROOT=Path("/build-hwen-91bf/hwen-control-recovery-01")\nFILES={\n "public-copy-result.json":(ROOT/"public-inputs/copy-result.json",9351,"a4bb2ceb3d2c0dc58a74a8f1299bc1b456e4853ba6ce2e033657e42f01f095a7"),\n "historical-audit-result.json":(ROOT/"historical-public-inputs-audit01/result.json",64808,"b46aae34b372f5977d887b2ba4999439b3af8024cd293272bdebfbe2295c7a13")}\nKEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")\nstart=time.monotonic();deadline=start+90\ndef require(ok,message):\n if not ok:raise ValueError(message)\ndef check():require(time.monotonic()<deadline,"90 second read-only capture bound")\ndef stamp(path):\n s=path.lstat();return {k:getattr(s,k) for k in KEYS}\nrequire(os.geteuid()==0,"fixed root metadata reader required")\nrows={}\nfor name,(path,size,sha) in FILES.items():\n check();before=stamp(path)\n require(path.resolve(strict=True)==path and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1\n         and before["st_uid"]==before["st_gid"]==0 and before["st_size"]==size and size<128*1024,\n         "ordinary exact small public receipt required")\n fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);data=bytearray()\n try:\n  require({k:getattr(os.fstat(fd),k) for k in KEYS}==before,"opened receipt metadata differs")\n  while True:\n   check();part=os.read(fd,min(65536,size-len(data)+1))\n   if not part:break\n   data.extend(part);require(len(data)<=size,"receipt exceeded exact size")\n  require({k:getattr(os.fstat(fd),k) for k in KEYS}==before,"receipt fd metadata changed")\n finally:os.close(fd)\n raw=bytes(data)\n require(len(raw)==size and hashlib.sha256(raw).hexdigest()==sha and stamp(path)==before,\n         "public receipt byte/hash/stat differs")\n rows[name]={"path":str(path),"bytes":len(raw),"sha256":sha,"stat_before":before,\n             "stat_after":stamp(path),"raw_base64":base64.b64encode(raw).decode()}\nfor name,(path,_,__) in FILES.items():\n check();require(stamp(path)==rows[name]["stat_before"],"public receipt changed at final observation")\nresult={"schema":"tb371fc-public-input-receipts-readonly-capture-v1","passed":True,\n "observed_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"worker_budget_seconds":90,\n "elapsed_seconds":time.monotonic()-start,"rows":rows,"receipt_references_opened":False,\n "directory_or_source_scan_performed":False,"source_mutation_performed":False}\nraw=(json.dumps(result,sort_keys=True)+"\\n").encode()\nrequire(len(raw)<=256*1024,"256 KiB result transport bound")\nos.write(1,raw)\n'
raw=PARENT.read_bytes()
if len(raw)!=17337 or hashlib.sha256(raw).hexdigest()!="3c77d28d4c3c4232b7feb37768ba369f2d5229f591d66152b13e1890d00ade08":raise ValueError("fixed host helper changed")
tree=ast.parse(raw)
for name in ("require","now","proc_identity","run_client"):
 node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
 exec(compile(ast.Module(body=[node],type_ignores=[]),str(PARENT),"exec"),globals())
require(os.geteuid()==1000 and ROOT.resolve(strict=True)==ROOT,"fixed ezra host root required")
OUT.mkdir(mode=0o700);started=time.monotonic();deadline=started+300
source_before=SOURCE.read_bytes()
record={"schema":"tb371fc-public-input-receipts-capture-host-v1","passed":False,"started_utc":now(),"commands":[],
 "host_budget_seconds":300,"client_budget_seconds":180,"worker_budget_seconds":90,"transport_limit_bytes":262144,
 "source":{"path":str(SOURCE),"bytes":len(source_before),"sha256":hashlib.sha256(source_before).hexdigest()},
 "worker":{"bytes":len(BODY.encode()),"sha256":hashlib.sha256(BODY.encode()).hexdigest()},"automatic_retry_permitted":False}
PREFIX=["sudo","-n","/usr/sbin/pct","exec","102","--"]
CID="c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
EXPECTED=[CID,True,"2026-11-25T18:00:08.385204118Z",2043602,"sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"]
def new(name,raw):
 with (OUT/name).open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def inspect(label):
 fmt='{"Id":{{json .Id}},"Running":{{json .State.Running}},"StartedAt":{{json .State.StartedAt}},"Pid":{{json .State.Pid}},"Image":{{json .Image}}}'
 row={"label":label};record["commands"].append(row)
 v=json.loads(run_client(PREFIX+["docker","inspect","--format",fmt,CID],None,row,30))
 require([v[k] for k in ("Id","Running","StartedAt","Pid","Image")]==EXPECTED,"fixed C1 instance differs")
 return v
try:
 record["container_before"]=inspect("fixed-instance-before")
 row={"label":"two-fixed-public-receipts"};record["commands"].append(row)
 raw=run_client(PREFIX+["docker","exec","-i","-w","/build-hwen-91bf/hwen-control-recovery-01",CID,"python3","-B","-"],BODY,row,180)
 require(len(raw)<=262144,"256 KiB capture transport exceeded")
 v=json.loads(raw);require(v["passed"] is True and v["elapsed_seconds"]<90,"worker read did not pass")
 require(set(v["rows"])=={"public-copy-result.json","historical-audit-result.json"},"exact two original receipts required")
 record["captured"]={}
 for name,item in v["rows"].items():
  b=base64.b64decode(item["raw_base64"],validate=True)
  require(len(b)==item["bytes"] and hashlib.sha256(b).hexdigest()==item["sha256"] and item["stat_before"]==item["stat_after"],"raw receipt changed")
  new(name,b);record["captured"][name]={k:item[k] for k in ("path","bytes","sha256","stat_before","stat_after")}
 new("capture.json",raw);record["capture"]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
 record["container_after"]=inspect("fixed-instance-after")
 require(record["container_before"]==record["container_after"],"fixed instance changed")
 require(SOURCE.read_bytes()==source_before,"host capture source changed")
 require(time.monotonic()<deadline,"300 second host deadline expired")
 record["passed"]=True
except BaseException:record["error"]=traceback.format_exc()
finally:
 record.update(finished_utc=now(),elapsed_seconds=time.monotonic()-started)
 raw=(json.dumps(record,sort_keys=True,indent=2)+"\n").encode();new("host-result.json",raw)
 print(json.dumps({"passed":record["passed"],"result":str(OUT/"host-result.json"),"bytes":len(raw),
 "sha256":hashlib.sha256(raw).hexdigest(),"captured":record.get("captured"),"error":record.get("error")},sort_keys=True),flush=True)
raise SystemExit(0 if record["passed"] else 1)
