#!/usr/bin/env python3
"""Construct only the independently qualified compiler closure.

No source promotion, baseline recovery, gate binding, compiler query or build.
The all-None strong producer copy in this preparation is a proposal only.
"""
from __future__ import annotations
import argparse,ast,fcntl,hashlib,json,math,os,re,select,selectors,shutil,signal,stat,subprocess,sys,time,types
from pathlib import Path
from datetime import datetime,timezone

CONTROL=Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP=CONTROL/"hwen-compiler-closure-preparation01"
SELF=PREP/"construct_compiler_closure.py"
WORK=CONTROL/"hwen-compiler-closure-construction01"
TARGET=CONTROL/"compiler-closure.json"
DRAFT=WORK/"compiler-closure.publication-draft.json"
PROPOSAL=PREP/"continue_hwen.unbound-proposal.py"
PRODUCER=CONTROL/"hwen-continuation-preparation03/revision02/continue_hwen.py"
FORMAL=CONTROL/"hwen-continuation-preparation03/continue_hwen.py"
OUTER=CONTROL/"hwen-continuation-preparation03/run_continuation.py"
SUPPORT=CONTROL/"ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py"
ADMISSION=CONTROL/"hwen-compiler-admission01/result.json"
EXECUTION=CONTROL/"hwen-compiler-admission01/build-result.json"
BODY=CONTROL/"hwen-compiler-admission-preparation01/revision02/qualify_compiler_only.py"
HARNESS=CONTROL/"hwen-compiler-admission-preparation01/revision02/run_compiler_admission.py"
PRODUCER_ID={"bytes":138935,"sha256":"8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"}
CLOSURE_ID={"bytes":10058,"sha256":"d95416b747a11486e5696c7929504b6c194a3a9447a86e0fbb4db87ba4691c28"}
INPUTS={
 PRODUCER:PRODUCER_ID,PROPOSAL:PRODUCER_ID,
 FORMAL:{"bytes":104920,"sha256":"f0fecd66bed00fa39009577fce2dec36b4981c1cc86b63244d07bf12b3e4f7c3"},
 OUTER:{"bytes":43289,"sha256":"595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"},
 SUPPORT:{"bytes":9459,"sha256":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"},
 BODY:{"bytes":10810,"sha256":"d8b6eb6e22b36e911f146362b77a5b6ec4e4df4a5b2700894157fab8a1fafa0f"},
 HARNESS:{"bytes":8104,"sha256":"a726a303f8156da21efc6cbc443be517940a01e7eed543783ee714f70eb6c04d"},
 ADMISSION:{"bytes":47278,"sha256":"8a25cbd8e1b7e1db394176dfffdc77aba87f071894611a8e7db29f39d32af5e7"},
 EXECUTION:{"bytes":10237,"sha256":"5e06d4d4a90a4b3c4c40767425e65bb3d475e1ec5330bdea53a758576e2aae23"}}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
BUDGET=180
LIMIT=32*1024**2
sys.dont_write_bytecode=True

def require(ok,msg):
 if not ok:raise ValueError(msg)
def stamp(path):
 s=Path(path).lstat();return {k:getattr(s,k) for k in KEYS}
def payload(raw):return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def read_public(path,wanted=None):
 require(path.is_absolute() and path.resolve(strict=True)==path and not path.is_symlink(),"canonical public file")
 a=stamp(path)
 require(stat.S_ISREG(a["st_mode"]) and a["st_uid"]==a["st_gid"]==0 and a["st_nlink"]==1 and a["st_size"]<=LIMIT,"ordinary bounded public file")
 raw=path.read_bytes();require(stamp(path)==a and len(raw)==a["st_size"],"public input changed while read")
 ident={"path":str(path),**payload(raw),"stat":a}
 if wanted is not None:require(payload(raw)==wanted,"public byte identity differs: "+str(path))
 return raw,ident
def write_new(path,raw):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
def no_children():
 try:os.waitpid(-1,os.WNOHANG)
 except ChildProcessError:return True
 raise ValueError("compiler closure constructor must not own any child")
def load_public(name,path,raw):
 require(name not in sys.modules,"public module name already loaded")
 module=types.ModuleType(name);module.__file__=str(path);sys.modules[name]=module
 exec(compile(raw,str(path),"exec"),module.__dict__)
 return module
def none_assignments(raw,names):
 assignments={n.targets[0].id:n.value for n in ast.parse(raw).body
  if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
 return all(name in assignments and isinstance(assignments[name],ast.Constant)
            and assignments[name].value is None for name in names)

def validate_prior_admission(body,execution,before):
 require(body.get("schema")=="tb371fc-hwen-compiler-only-admission-v1"
  and body.get("complete") is True and body.get("passed") is True
  and body.get("cancelled_signal") is None and body.get("source_before")==body.get("source_after")
  and body.get("source_before_after_equal") is True
  and body.get("evidence_before")==body.get("evidence_after")
  and body.get("evidence_before_after_equal") is True
  and body.get("all_four_production_gates_remain_unbound") is True
  and body.get("allowed_readonly_fd_wraps")==22
  and body.get("audit")=={"forbidden_calls":0,"forbidden_opens":0,"spawn_attempts":0,"writes":0}
  and body.get("no_children_before_ECHILD") is True and body.get("no_children_after_ECHILD") is True,
  "exact actual compiler-only body qualification required")
 require(execution.get("schema")=="tb371fc-hwen-compiler-only-admission-execution-v1"
  and execution.get("complete") is True and execution.get("passed") is True
  and execution.get("source_before")==execution.get("source_after")
  and execution.get("source_before_after_equal") is True
  and execution.get("actual_child_already_reaped_ECHILD") is True
  and execution.get("body_pid_absent") is True and execution.get("cancelled_signal") is None
  and execution.get("body_result")==before[str(ADMISSION)],
  "actual bounded parent/body identity and wait proof required")
 rows=execution.get("commands")
 require(type(rows) is list and len(rows)==1
  and rows[0].get("name")=="compiler-admission" and rows[0].get("pid")==body.get("pid")
  and rows[0].get("child_started") is True and rows[0].get("child_reaped") is True
  and type(rows[0].get("exit_code")) is int and rows[0]["exit_code"]==0
  and rows[0].get("timeout_seconds")==240 and not rows[0].get("error"),
  "actual compiler-only child did not qualify")
 for record in (body,execution):
  for path,row in record["source_before"].items():
   require(path in before and before[path]==row,"admission source changed since actual execution: "+path)

def construct(args,runtime,started,deadline):
 require(re.fullmatch("[0-9a-f]{64}",args.recipe_sha256)
  and args.expected_closure_sha256==CLOSURE_ID["sha256"],"explicit reviewed recipe/canonical closure pins required")
 require(os.geteuid()==0 and sys.flags.optimize==0 and Path(__file__).resolve(strict=True)==SELF
  and CONTROL.resolve(strict=True)==CONTROL and PREP.resolve(strict=True)==PREP,
  "run only the fixed reviewed constructor in current C1")
 require(not os.path.lexists(WORK) and not os.path.lexists(TARGET),"fresh closure construction and absent canonical target required")
 require(no_children(),"no preexisting children")
 require(shutil.disk_usage("/build-hwen-91bf").free>=12*1024**3,"12 GiB constructor admission floor")
 before={};raws={}
 for path,wanted in INPUTS.items():
  raw,row=read_public(path,wanted);before[str(path)]=row;raws[path]=raw
 own,row=read_public(SELF);require(row["sha256"]==args.recipe_sha256,"constructor source pin");before[str(SELF)]=row
 require(raws[PROPOSAL]==raws[PRODUCER],"add-only unbound promotion proposal differs")
 gates=("REVIEWED_OUTER_SHA","REVIEWED_RECOVERY_SHA","REVIEWED_SYSROOT_CLOSURE_SHA")
 require(none_assignments(raws[PRODUCER],gates) and none_assignments(raws[FORMAL],gates)
  and none_assignments(raws[OUTER],("OWNED_TREE_REVIEW",)),"all four production gates must remain unbound")
 support=load_public("hwen_recipe_support",SUPPORT,raws[SUPPORT])
 producer=load_public("compiler_closure_reviewed_producer",PRODUCER,raws[PRODUCER])
 tree=ast.parse(raws[PRODUCER])
 selected=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))
           and n.name in ("ContinuationRunner","publish_producer")]
 require(len(selected)==2,"reviewed local lifecycle definitions missing")
 ns=dict(globals());ns.update(support.__dict__)
 ns.update(WORK=WORK,LARGE=Path("/build-hwen-91bf"),SPACE_FLOOR=12*1024**3,
           PHASE_SECONDS=7200,TOTAL_SECONDS=BUDGET)
 exec(compile(ast.fix_missing_locations(ast.Module(body=selected,type_ignores=[])),
              "<unchanged-compiler-closure-receipt-lifecycle>","exec"),ns)
 WORK.mkdir(mode=0o700)
 record={"schema":"tb371fc-hwen-compiler-closure-construction-v1","complete":False,"passed":False,
  "started_utc":datetime.now(timezone.utc).isoformat(),"budget_seconds":BUDGET,"commands":[],
  "source_before":before,"source_after":{},"evidence_before":{},"evidence_final":{},
  "recipe":{"path":str(SELF),**payload(own)},"target":str(TARGET),
  "compiler_closure_published":False,"production_sources_promoted":False,"production_gates_bound":False,
  "recovery_manifest_created":False,"baseline_qualifier_invoked":False,
  "kernel_build_or_compiler_query_invoked":False,"fresh_source_tree_inventory_performed":False,
  "module_key_media_or_guest_payload_read":False,"whole_recovery_or_kernel_qualification_claimed":False,
  "evidence_bytes_read_once_then_final_full9stat_only":True,
  "source_bytes_rehashed_at_final_checks":True,"no_child_before_ECHILD":True}
 runner=ns["ContinuationRunner"](WORK,record,{"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"},deadline)
 runtime["runner"]=runner
 runner.install();published=False
 forbidden={"spawn":0,"file_access":0,"production_entrypoint":0};allowed_reads=set(before)|{str(TARGET),str(DRAFT)}
 receipt=WORK/"build-result.json"
 writable={str(receipt),str(receipt.with_name(receipt.name+".writing")),str(DRAFT)}
 writable|={str(receipt.with_name(receipt.name+".terminal-draft-%02d"%n)) for n in (1,2,3)}
 allowed_reads|=writable
 def audit(event,values):
  if event in ("subprocess.Popen","os.system","os.fork","os.forkpty","os.posix_spawn","os.posix_spawnp") or event.startswith("os.exec"):
   forbidden["spawn"]+=1;raise AssertionError("compiler closure must never start children")
  if event=="open":
   target,mode,flags=values
   write=type(flags) is int and bool(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
   if type(target) is int:
    try:
     path=os.readlink("/proc/self/fd/%d"%target)
     actual=fcntl.fcntl(target,fcntl.F_GETFL)&os.O_ACCMODE
     require(path in (writable if write else allowed_reads)
      and actual in ((os.O_WRONLY,os.O_RDWR) if write else (os.O_RDONLY,)),
      "unexpected descriptor access")
     fd_stat=os.fstat(target)
     require(stat.S_ISREG(fd_stat.st_mode) and fd_stat.st_uid==fd_stat.st_gid==0 and fd_stat.st_nlink==1
      and stamp(Path(path))=={k:getattr(fd_stat,k) for k in KEYS},"descriptor inode differs")
     return
    except (OSError,ValueError):
     forbidden["file_access"]+=1;raise AssertionError("unapproved constructor descriptor")
   if not isinstance(target,(str,bytes)) or os.fsdecode(target) not in (writable if write else allowed_reads):
    forbidden["file_access"]+=1;raise AssertionError("unapproved compiler closure file access")
  if event=="os.link":
   if tuple(map(os.fsdecode,values[:2]))!=(str(DRAFT),str(TARGET)):
    forbidden["file_access"]+=1;raise AssertionError("unapproved link")
  elif event=="os.remove":
   if os.fsdecode(values[0])!=str(DRAFT):
    forbidden["file_access"]+=1;raise AssertionError("unapproved unlink")
  elif event=="os.rename":
   if os.fsdecode(values[0]) not in writable or os.fsdecode(values[1])!=str(receipt):
    forbidden["file_access"]+=1;raise AssertionError("unapproved receipt rename")
  elif event in ("os.mkdir","os.rmdir","os.symlink","os.truncate"):
   forbidden["file_access"]+=1;raise AssertionError("unapproved namespace mutation")
 def profile(frame,event,arg):
  if event=="call" and frame.f_code.co_filename==str(PRODUCER) and frame.f_code.co_name in {
   "build","main","qualify_candidate","admit_launch","load_parent","load_previous_failure","__init__","run"}:
   forbidden["production_entrypoint"]+=1
   raise AssertionError("compiler closure must not enter recovery/build entrypoints")
 try:
  runner.checkpoint()
  sys.setprofile(profile)
  allowed_reads.update(str(row[0]) for row in producer.COMPILER_EVIDENCE_SPECS.values())
  sys.addaudithook(audit)
  body,execution=json.loads(raws[ADMISSION]),json.loads(raws[EXECUTION])
  validate_prior_admission(body,execution,before)
  proposed=body["validated_closure_metadata"]
  raw=(json.dumps(proposed,indent=2,sort_keys=True)+"\n").encode()
  require(payload(raw)==CLOSURE_ID,"canonical closure differs from reviewed proposal")
  evidence={}
  for role,(path,size,sha) in producer.COMPILER_EVIDENCE_SPECS.items():
   runner.check();evidence[role],item=producer.read_current(path,{"bytes":size,"sha256":sha})
   require(item==body["evidence_before"][role]==proposed["evidence"][role],"current evidence copy/stat differs")
   record["evidence_before"][role]=item
  admission=producer.validate_sysroot_closure(proposed,evidence)
  require(admission==body["compiler_admission"],"independent current compiler projection differs")
  live=producer.verify_live_compiler_metadata(admission)
  require(live==body["live_metadata"],"current compiler live metadata changed since admission")
  record.update(compiler_admission=admission,compiler_live_metadata=live,
    prior_body=before[str(ADMISSION)],prior_execution=before[str(EXECUTION)],
    intended_closure_identity=CLOSURE_ID,only_compiler_qualification_constructed=True)
  runner.check();write_new(DRAFT,raw)
  require(read_public(DRAFT,CLOSURE_ID)[0]==raw,"private closure readback differs")
  for role,(path,size,sha) in producer.COMPILER_EVIDENCE_SPECS.items():
   runner.check()
   require(path.resolve(strict=True)==path and not path.is_symlink()
           and stamp(path)==record["evidence_before"][role]["stat"],"compiler evidence final metadata changed")
   record["evidence_final"][role]=dict(record["evidence_before"][role])
  require(producer.verify_live_compiler_metadata(admission)==live,"compiler live metadata changed before publication")
  for path,row in before.items():
   runner.check();unused,now=read_public(Path(path),{k:row[k] for k in ("bytes","sha256")})
   require(now==row,"frozen source/admission changed before publication")
  runner.check()
  # link is an exclusive no-overwrite publication. A failure after this point
  # preserves the artifact and remains unqualified; no retry or rollback.
  os.link(DRAFT,TARGET,follow_symlinks=False)
  record["canonical_link_created"]=True
  os.unlink(DRAFT)
  final_raw,final=read_public(TARGET,CLOSURE_ID)
  require(final_raw==raw and final["stat"]["st_nlink"]==1,"canonical closure final identity differs")
  record.update(compiler_closure=final,compiler_closure_published=True,
    evidence_before_final_equal=record["evidence_before"]==record["evidence_final"])
  for path,row in before.items():
   runner.check();unused,record["source_after"][path]=read_public(Path(path),{k:row[k] for k in ("bytes","sha256")})
  require(record["source_after"]==before,"source changed during closure construction")
  require(producer.verify_live_compiler_metadata(admission)==live,"compiler metadata changed after publication")
  record["source_before_after_equal"]=True
  record["no_child_after_ECHILD"]=no_children()
  require(not any(forbidden.values()) and record["commands"]==[],"constructor scope expanded")
  runner.check();record.update(complete=True,passed=True)
 except BaseException as error:
  record.update(complete=False,passed=False,error=repr(error))
 finally:
  record["audit"]=forbidden
  try:published=ns["publish_producer"](record,runner,started)
  finally:
   sys.setprofile(None)
   runner.close()
  print(json.dumps({"complete":record["complete"],"passed":record["passed"],
    "terminal_published":published,"result_path":str(WORK/"build-result.json"),
    "compiler_closure_published":record["compiler_closure_published"],"error":record.get("error")}),flush=True)
 return 0 if published and record["complete"] and record["passed"] else 1

def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--recipe-sha256",required=True)
 ap.add_argument("--expected-closure-sha256",required=True)
 args=ap.parse_args()
 runtime={"runner":None}
 started=time.monotonic();deadline=time.monotonic_ns()+BUDGET*10**9
 def interrupt(sig,frame):
  runner=runtime["runner"]
  if runner is not None and runner.terminal_sealed:return
  if sig==signal.SIGALRM:raise TimeoutError("compiler closure 180-second total budget")
  raise InterruptedError("compiler closure interrupted before lifecycle admission")
 watched=(signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGALRM)
 old={sig:signal.signal(sig,interrupt) for sig in watched}
 signal.setitimer(signal.ITIMER_REAL,BUDGET)
 try:return construct(args,runtime,started,deadline)
 finally:
  signal.setitimer(signal.ITIMER_REAL,0)
  for sig,handler in old.items():signal.signal(sig,handler)

if __name__=="__main__":raise SystemExit(main())
