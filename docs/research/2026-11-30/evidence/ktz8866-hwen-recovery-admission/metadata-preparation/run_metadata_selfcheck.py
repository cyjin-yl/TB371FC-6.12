#!/usr/bin/env python3
"""One owned child for twelve recovery-v3 metadata groups; no production launcher."""
from __future__ import annotations
import argparse,ast,hashlib,json,math,os,re,select,selectors,shutil,signal,stat,subprocess,sys,time,types
from pathlib import Path
from datetime import datetime,timezone

CONTROL=Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP=CONTROL/"hwen-continuation03-metadata-preparation01"
SELF=PREP/"run_metadata_selfcheck.py"
BODY=PREP/"test_recovery_admission.py"
STAGE=CONTROL/"hwen-continuation-preparation03/revision02"
PRODUCER=STAGE/"continue_hwen.py"
SUPPORT=CONTROL/"ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py"
WORK=CONTROL/"hwen-continuation03-metadata-selfcheck-01"
BUDGET=240
CHILD_TIMEOUT=210
LOG_LIMIT=1024*1024
BODY_ID={"bytes":52717,"sha256":"cc7fc9e7d9c1ee71a787b128b22a56416fd240c1dfc35a8afadad01e36d9f2fa"}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
SOURCES={
 BODY:BODY_ID,
 PRODUCER:{"bytes":138935,"sha256":"8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"},
 SUPPORT:{"bytes":9459,"sha256":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"},
 CONTROL/"hwen-continuation-preparation03/continue_hwen.py":
  {"bytes":104920,"sha256":"f0fecd66bed00fa39009577fce2dec36b4981c1cc86b63244d07bf12b3e4f7c3"},
 CONTROL/"hwen-continuation-preparation03/run_continuation.py":
  {"bytes":43289,"sha256":"595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"}}
SOURCES.update({
 STAGE/"run_continuation.py":{"bytes":43289,"sha256":"595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"},
 CONTROL/"hwen-continuation-preparation03/origin/continue_hwen-v2-unbound.py":
  {"bytes":64701,"sha256":"e7225b7cd3a5419c4593c822815746ce765ee415cc811315783aef8d9dc77b8d"},
 CONTROL/"hwen-continuation-preparation03/origin/run_continuation-v2-unbound.py":
  {"bytes":43849,"sha256":"853fc024968bdb56ed43aa7fda4bd6bcd4fd6c6c47174044e279ae130a617519"}})
sys.dont_write_bytecode=True
def must(ok,msg):
 if not ok:raise ValueError(msg)
def full(path,wanted=None):
 must(path.is_absolute() and path.resolve(strict=True)==path and not path.is_symlink(),"canonical source")
 a=path.lstat();must(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==a.st_gid==0 and a.st_size<=1024*1024,"ordinary bounded source")
 raw=path.read_bytes();b=path.lstat()
 before={k:getattr(a,k) for k in KEYS};must(before=={k:getattr(b,k) for k in KEYS},"source changed")
 row={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
 if wanted is not None:must({k:row[k] for k in ("bytes","sha256")}==wanted,"source pin mismatch")
 return raw,row
def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def no_child():
 try:os.waitpid(-1,os.WNOHANG)
 except ChildProcessError:return True
 raise ValueError("fresh dedicated harness must have no existing children")
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--harness-sha256",required=True);a=ap.parse_args()
 must(re.fullmatch("[0-9a-f]{64}",a.harness_sha256) and Path(__file__).resolve()==SELF and os.geteuid()==0,"fixed reviewed harness")
 must(sys.flags.optimize==0 and PREP.resolve(strict=True)==PREP and CONTROL.resolve(strict=True)==CONTROL,"canonical preparation / optimize zero")
 must(not os.path.lexists(WORK),"fresh metadata selfcheck namespace only")
 must(no_child(),"no preexisting child")
 start=time.monotonic();deadline_ns=time.monotonic_ns()+BUDGET*10**9
 before={};sources={}
 for path,wanted in SOURCES.items():
  raw,row=full(path,wanted);before[str(path)]=row;sources[path]=raw
 own,row=full(SELF);must(row["sha256"]==a.harness_sha256,"harness pin");before[str(SELF)]=row
 tree=ast.parse(sources[PRODUCER].decode())
 names={"ContinuationRunner","publish_producer"}
 selected=[node for node in tree.body if isinstance(node,(ast.ClassDef,ast.FunctionDef)) and node.name in names]
 must(len(selected)==2,"exact reviewed Runner and publisher definitions required")
 must("hwen_recipe_support" not in sys.modules,"support already loaded")
 support=types.ModuleType("hwen_recipe_support");support.__file__=str(SUPPORT);sys.modules[support.__name__]=support
 exec(compile(sources[SUPPORT],str(SUPPORT),"exec"),support.__dict__)
 ns=dict(globals());ns.update(support.__dict__)
 ns.update(WORK=WORK,LARGE=Path("/build-hwen-91bf"),SPACE_FLOOR=12*1024**3,
           PHASE_SECONDS=7200,TOTAL_SECONDS=BUDGET)
 exec(compile(ast.fix_missing_locations(ast.Module(body=selected,type_ignores=[])),
              "<unchanged-reviewed-one-child-lifecycle>","exec"),ns)
 WORK.mkdir(mode=0o700)
 record={"schema":"tb371fc-hwen-recovery-v3-metadata-execution-v1","complete":False,"passed":False,
  "started_utc":datetime.now(timezone.utc).isoformat(),"commands":[],"source_before":before,
  "harness_budget_seconds":BUDGET,"child_timeout_seconds":CHILD_TIMEOUT,"log_limit_bytes":LOG_LIMIT,
  "compiler_source":before[str(PRODUCER)],"production_sources_replaced":False,
  "production_gates_bound":False,"recovery_or_build_launched":False,"only_one_owned_child":True,
  "lifecycle_reuse":"exact ContinuationRunner and publish_producer AST; globals bound to this fixture only"}
 env={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C","TZ":"UTC",
      "PYTHONDONTWRITEBYTECODE":"1","PYTHONOPTIMIZE":"0"}
 runner=ns["ContinuationRunner"](WORK,record,env,deadline_ns);runner.echo=False;runner.install()
 published=False
 try:
  runner.checkpoint()
  path=runner.run("metadata-tests",["python3","-u","-B",str(BODY),"--self-sha256",BODY_ID["sha256"]],
                  timeout=CHILD_TIMEOUT,limit=LOG_LIMIT)
  raw=path.read_bytes();body=json.loads(raw)
  must(body.get("schema")=="tb371fc-hwen-recovery-v3-metadata-selfcheck-v1"
       and body.get("complete") is True and body.get("passed") is True
       and body.get("cancelled_signal") is None and body.get("optimize")==0
       and body.get("actual_groups")==body.get("completed_group_count")==12
       and len(body.get("checks",[]))==12 and all(row.get("passed") is True for row in body["checks"])
       and body.get("source_before_after_equal") is True
       and body.get("no_children_before_ECHILD") is True and body.get("no_children_after_ECHILD") is True
       and not any(body.get("audit",{"missing":1}).values()),"twelve metadata groups did not pass")
  must(all(body.get(k) is False for k in (
       "actual_recovery_or_build_qualification_claimed","actual_baseline_qualification_claimed",
       "actual_signature_or_abi_verification_claimed","current_tool_metadata_checked",
       "complete_source_inventory_performed","compiler_query_executed",
       "production_claim_or_work_created","none_gates_bound","media_or_guest_executed",
       "private_key_or_media_payload_read")),"metadata fixture scope expanded")
  write_new(WORK/"result.json",raw)
  record["body_result"]=full(WORK/"result.json")[1]
  command=record["commands"][0]
  must(command.get("child_started") is True and command.get("child_reaped") is True
       and type(command.get("exit_code")) is int and command["exit_code"]==0
       and not command.get("error"),"actual child success/reap required")
  try:os.waitpid(command["pid"],os.WNOHANG)
  except ChildProcessError:record["actual_child_already_reaped_ECHILD"]=True
  else:raise ValueError("metadata child is not already reaped")
  record["body_pid_absent"]=not Path("/proc/%d"%command["pid"]).exists()
  must(record["body_pid_absent"],"metadata body PID remains")
  record["source_after"]={}
  for path,row in before.items():
   runner.check();record["source_after"][path]=full(Path(path),{k:row[k] for k in ("bytes","sha256")})[1]
  must(record["source_after"]==before,"source changed across metadata test execution")
  record["source_before_after_equal"]=True
  runner.check();record.update(complete=True,passed=True)
 except BaseException as error:
  record.update(complete=False,passed=False,error=repr(error))
 finally:
  # The canonical harness checkpoint remains incomplete if final publication fails.
  try:
   if not (WORK/"build-result.json").exists():runner.checkpoint()
   published=ns["publish_producer"](record,runner,start)
  finally:runner.close()
  print(json.dumps({"complete":record["complete"],"passed":record["passed"],
   "terminal_published":published,"result_path":str(WORK/"build-result.json"),
   "error":record.get("error")}),flush=True)
 return 0 if published and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
