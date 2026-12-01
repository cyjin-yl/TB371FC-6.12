#!/usr/bin/env python3
"""One owned metadata child; bounded, source-frozen, no production path writes."""
from __future__ import annotations
import argparse,ast,hashlib,json,os,re,signal,subprocess,sys,time,traceback,types
from pathlib import Path
PREP=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-fresh-ssd-builder-tests02")
SOURCE=Path("/build-hwen-91bf/hwen-control-recovery-01/hwen-fresh-ssd-kernel-preparation04")
WORK=Path("/build-hwen-91bf/hwen-fresh-ssd-builder-selfcheck-01")
SELF=PREP/"run_tests.py";BODY=PREP/"test_fresh_builder.py"
K=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
PARENT_SECONDS=90
def require(v,m):
 if not v:raise ValueError(m)
def utc():return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def stamp(p):
 s=Path(p).lstat();return {k:getattr(s,k) for k in K}
def identity(p):
 before=stamp(p);b=Path(p).read_bytes();require(stamp(p)==before,"source changed")
 return {"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"stat":before}
def save(p,value):
 temp=p.with_name(p.name+".writing")
 with temp.open("x") as f:json.dump(value,f,sort_keys=True,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
 os.replace(temp,p)
def main():
 parser=argparse.ArgumentParser()
 parser.add_argument("--harness-sha256",required=True)
 parser.add_argument("--body-sha256",required=True)
 args=parser.parse_args()
 for value in (args.harness_sha256,args.body_sha256):require(re.fullmatch("[0-9a-f]{64}",value),"explicit source digest")
 require(identity(SELF)["sha256"]==args.harness_sha256 and identity(BODY)["sha256"]==args.body_sha256,"harness/body source pin")
 require(Path(__file__).resolve()==SELF and os.geteuid()==0 and sys.flags.optimize==0,
         "fixed actual test harness with assertions enabled")
 require(not os.path.lexists(WORK),"preserve any previous fixture")
 WORK.mkdir(mode=0o700)
 started=time.monotonic();deadline=started+PARENT_SECONDS
 prod=[Path("/build-hwen-ssd-91bf/kernel-build01"),Path("/build-hwen-ssd-91bf/kernel-build01-launch.json"),
       Path("/build-hwen-ssd-91bf/kernel-build01-wrapper-result.json")]
 watched=[SELF,BODY,PREP/"module-paths-reference.json",*(SOURCE/n for n in (
       "fresh_profile.py","build_fresh_kernel.py","run_fresh_kernel.py","kernel_runtime.py",
       "kernel_outer_runtime.py","owned_tree.py","hwen_recipe_support.py"))]
 before={str(p):identity(p) for p in watched}
 require(before[str(SOURCE/"kernel_runtime.py")]["sha256"]=="674b5e1f783da765498cb080a2f2fd49ea78f8912e299cae832672eccf76ac41","reviewed publisher source pin")
 runtime=ast.parse((SOURCE/"kernel_runtime.py").read_bytes())
 publisher=next(n for n in runtime.body if isinstance(n,ast.FunctionDef) and n.name=="publish_producer")
 ns={"WORK":WORK,"signal":signal,"time":time,"stamp":stamp,"utc":utc,"require":require,"json":json,"os":os}
 exec(compile(ast.Module(body=[publisher],type_ignores=[]),"<exact-reviewed-producer-publisher>","exec"),ns)
 runner=types.SimpleNamespace(cancelled=None,deadline_ns=int(deadline*10**9),terminal_sealed=False)
 def latch(number,unused):
  if not runner.terminal_sealed and runner.cancelled is None:runner.cancelled=number
 handlers={s:signal.signal(s,latch) for s in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
 record={"schema":"tb371fc-hwen-fresh-ssd-builder-selfcheck-parent-v1","complete":False,"passed":False,
    "started_utc":utc(),"source_before":before,"production_paths_before":{str(p):os.path.lexists(p) for p in prod},
    "parent_budget_seconds":90,"child_budget_seconds":75,"body_budget_seconds":60,"log_limit_bytes":1024**2,
    "actual_child_started":False,"actual_child_reaped":False,"actual_exit_code":None,"forced_cleanup":False,
    "actual_build_or_query_started":False,"commands":[]}
 proc=None;published=False
 try:
  require(not any(record["production_paths_before"].values()),"production paths already exist in C1 test namespace")
  save(WORK/"build-result.json",record)
  env={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC",
       "PYTHONDONTWRITEBYTECODE":"1","PYTHONOPTIMIZE":"0"}
  argv=["python3","-B",str(BODY),"--body-sha256",args.body_sha256]
  row={"argv":argv,"child_started":False,"child_reaped":False,"exit_code":None}
  record["commands"].append(row)
  with (WORK/"tests.log").open("xb") as log:
   proc=subprocess.Popen(argv,cwd=WORK,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
   try:
    row.update(pid=proc.pid,child_started=True);record["actual_child_started"]=True
    save(WORK/"build-result.json",record)
    child_deadline=min(deadline,time.monotonic()+75)
    while proc.poll() is None:
     if runner.cancelled is not None:raise InterruptedError("metadata harness cancelled")
     if time.monotonic()>=child_deadline:raise TimeoutError("metadata child deadline")
     require((WORK/"tests.log").stat().st_size<=1024**2,"metadata child log limit")
     try:proc.wait(timeout=min(.25,max(.001,child_deadline-time.monotonic())))
     except subprocess.TimeoutExpired:pass
    proc.wait(timeout=1)
   except BaseException:
    record["forced_cleanup"]=True;record["cleanup_signals"]=[]
    for number,grace in ((signal.SIGTERM,3),(signal.SIGKILL,2)):
     if proc.returncode is None:
      try:os.killpg(proc.pid,number);record["cleanup_signals"].append(int(number))
      except ProcessLookupError:pass
     try:proc.wait(timeout=grace)
     except subprocess.TimeoutExpired:continue
     break
    raise
   finally:
    if proc.returncode is not None:
     row.update(child_reaped=True,exit_code=proc.returncode)
     record.update(actual_child_reaped=True,actual_exit_code=proc.returncode)
     try:os.waitpid(proc.pid,os.WNOHANG)
     except ChildProcessError:record["already_reaped_ECHILD"]=True
     else:record["already_reaped_ECHILD"]=False
     record["owned_child_proc_absent"]=not Path("/proc/%d"%proc.pid).exists()
    else:record["unreaped_child_identity"]={"pid":proc.pid}
   log.flush();os.fsync(log.fileno())
  require(proc.returncode==0 and record.get("already_reaped_ECHILD") is True,"actual metadata child failed/unreaped")
  require((WORK/"tests.log").stat().st_size<=1024**2,"final metadata log limit")
  child=identity(WORK/"result.json");require(child["bytes"]<=1024**2,"bounded metadata result")
  result=json.loads((WORK/"result.json").read_bytes())
  record["child_result"]=child
  require(result.get("complete") is True and result.get("passed") is True and len(result.get("groups",[]))==7
          and result.get("optimize")==0 and result.get("source_before_after_equal") is True
          and not any(result.get("audit_counts",{}).values()),"seven synthetic groups did not pass")
  record["source_after"]={str(p):identity(p) for p in watched}
  record["production_paths_after"]={str(p):os.path.lexists(p) for p in prod}
  require(record["source_after"]==before and record["production_paths_after"]==record["production_paths_before"],
          "fixture inputs or C1 production paths changed")
  record.update(complete=True,passed=True,actual_group_count=7,negative_count=result["negative_count"],
                source_before_after_equal=True)
 except BaseException as error:
  record.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())
  record["source_after"]={str(p):identity(p) for p in watched}
  record["production_paths_after"]={str(p):os.path.lexists(p) for p in prod}
 finally:
  published=ns["publish_producer"](record,runner,started)
  for number,handler in handlers.items():signal.signal(number,handler)
 print(json.dumps({"complete":record.get("complete"),"passed":record.get("passed"),
       "published":published,"result":str(WORK/"build-result.json")}),flush=True)
 return 0 if published and record.get("complete") and record.get("passed") else 1
if __name__=="__main__":raise SystemExit(main())
