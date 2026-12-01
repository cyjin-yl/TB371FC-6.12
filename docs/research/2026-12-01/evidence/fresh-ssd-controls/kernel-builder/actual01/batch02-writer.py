import contextlib,hashlib,io,json,os,runpy,stat,sys,time,traceback
from pathlib import Path
P=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-fresh-ssd-builder-tests02")
W=Path("/build-hwen-91bf/hwen-fresh-ssd-builder-selfcheck-01")
K=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
data=json.load(sys.stdin)
def check(v,m):
 if not v:raise ValueError(m)
def read(p):
 st={k:getattr(p.lstat(),k) for k in K}
 check(stat.S_ISREG(st["st_mode"]) and st["st_nlink"]==1 and st["st_size"]<=1024**2,"bounded ordinary capture source")
 b=p.read_bytes();check({k:getattr(p.lstat(),k) for k in K}==st,"capture source changed")
 return b,{"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"stat":st}
check(set(data)=={"harness_sha256","body_sha256"},"closed source pins")
source_before={}
for name,key in (("run_tests.py","harness_sha256"),("test_fresh_builder.py","body_sha256")):
 b,row=read(P/name);check(row["sha256"]==data[key],"test source pin differs");source_before[name]=row
check(not os.path.lexists(W),"existing actual selfcheck retained; no rerun")
os.environ["PYTHONOPTIMIZE"]="0";os.environ["PYTHONDONTWRITEBYTECODE"]="1"
sys.dont_write_bytecode=True
sys.argv=[str(P/"run_tests.py"),"--harness-sha256",data["harness_sha256"],"--body-sha256",data["body_sha256"]]
started=time.monotonic();captured=io.StringIO();code=None;error=None
try:
 with contextlib.redirect_stdout(captured):
  try:runpy.run_path(str(P/"run_tests.py"),run_name="__main__")
  except SystemExit as e:
   check(e.code is None or type(e.code) is int,"integer harness exit")
   code=e.code or 0
  else:code=0
except BaseException as e:
 code=1;error={"error":repr(e),"traceback":traceback.format_exc()}
source_after={name:read(P/name)[1] for name in source_before}
capture={};missing=[]
for name in ("result.json","build-result.json","tests.log"):
 p=W/name
 if not p.exists():missing.append(name);continue
 b,row=read(p);capture[name]={"identity":row,"raw_utf8":b.decode("utf-8")}
check(sum(item["identity"]["bytes"] for item in capture.values())<=3*1024**2,"bounded combined raw capture")
parent=json.loads(capture["build-result.json"]["raw_utf8"]) if "build-result.json" in capture else {}
passed=(code==0 and error is None and not missing and source_before==source_after
        and parent.get("complete") is True and parent.get("passed") is True)
print(json.dumps({"complete":passed,"passed":passed,"preparation":str(P),"work":str(W),
 "actual_harness_exit_code":code,"harness_stdout":captured.getvalue(),"capture_error":error,
 "source_before":source_before,"source_after":source_after,"capture":capture,"missing":missing,
 "elapsed_seconds":time.monotonic()-started,"actual_kernel_built":False,"all_production_gates_unbound":True},sort_keys=True))
