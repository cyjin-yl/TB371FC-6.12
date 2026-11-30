#!/usr/bin/env python3
"""Actual finite compiler admission only; never constructs a kernel or recovery."""
from __future__ import annotations
import argparse,fcntl,hashlib,importlib.util,json,math,os,re,select,selectors,shutil,signal,stat,subprocess,sys,time,traceback,types
from pathlib import Path
from datetime import datetime,timezone

CONTROL=Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP=CONTROL/"hwen-compiler-admission-preparation01/revision02"
SELF=PREP/"qualify_compiler_only.py"
PRODUCER=CONTROL/"hwen-continuation-preparation03/revision02/continue_hwen.py"
SUPPORT=CONTROL/"ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py"
PRODUCER_ID={"bytes":138935,"sha256":"8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c"}
SUPPORT_ID={"bytes":9459,"sha256":"9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"}
KEYS=("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
READ_LIMIT=32*1024**2
BUDGET=225
sys.dont_write_bytecode=True
started=time.monotonic()
cancelled=None
allowed=set()
audit_counts={"forbidden_opens":0,"writes":0,"spawn_attempts":0,"forbidden_calls":0}
allowed_readonly_fd_wraps=0
def check(ok,msg):
 if cancelled is not None:raise InterruptedError("compiler admission cancelled")
 if time.monotonic()-started>=BUDGET:raise TimeoutError("compiler-only body deadline")
 if not ok:raise ValueError(msg)
def utc():return datetime.now(timezone.utc).isoformat()
def identity(path,wanted=None):
 check(path.is_absolute() and path.resolve(strict=True)==path and not path.is_symlink(),"canonical public evidence")
 a=path.lstat()
 check(stat.S_ISREG(a.st_mode) and a.st_uid==a.st_gid==0 and a.st_nlink==1 and a.st_size<=READ_LIMIT,"bounded ordinary public evidence")
 raw=path.read_bytes();b=path.lstat()
 before={k:getattr(a,k) for k in KEYS}
 check(before=={k:getattr(b,k) for k in KEYS} and len(raw)==a.st_size,"public evidence changed")
 row={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
 if wanted is not None:check({k:row[k] for k in ("bytes","sha256")}==wanted,"actual public byte pin differs")
 return raw,row
def cancelled_signal(sig,unused):
 global cancelled
 cancelled=sig
 raise InterruptedError("compiler-only signal "+str(sig))
def audit(event,args):
 global allowed_readonly_fd_wraps
 if event in ("subprocess.Popen","os.system","os.posix_spawn","os.posix_spawnp","os.fork","os.forkpty") or event.startswith("os.exec"):
  audit_counts["spawn_attempts"]+=1;raise AssertionError("compiler-only body forbids subprocesses")
 if event in ("os.mkdir","os.remove","os.rename","os.rmdir","os.link","os.symlink","os.truncate"):
  audit_counts["writes"]+=1;raise AssertionError("compiler-only body forbids filesystem writes")
 if event=="open":
  path,mode,flags=args
  safe_flags=type(flags) is int and not flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)
  if type(path) is int and path>=0 and safe_flags:
   # os.fdopen used by the frozen read_current emits a second open event.
   # Admit only a read-only fd for the exact same currently allowed inode.
   try:
    descriptor_flags=fcntl.fcntl(path,fcntl.F_GETFL)
    target=os.readlink("/proc/self/fd/%d"%path)
    file_stat=os.fstat(path)
    target_stat=Path(target).lstat() if target in allowed else None
    accepted=(descriptor_flags&os.O_ACCMODE)==os.O_RDONLY and target_stat is not None
    accepted=accepted and stat.S_ISREG(file_stat.st_mode) and file_stat.st_uid==file_stat.st_gid==0 and file_stat.st_nlink==1
    accepted=accepted and {k:getattr(file_stat,k) for k in KEYS}=={k:getattr(target_stat,k) for k in KEYS}
   except (OSError,ValueError):
    accepted=False
   if accepted:
    allowed_readonly_fd_wraps+=1
    return
  elif isinstance(path,(str,bytes)) and os.fsdecode(path) in allowed and safe_flags:
   return
  audit_counts["forbidden_opens"]+=1;raise AssertionError("compiler-only body forbidden open")
def profile(frame,event,arg):
 if event=="call" and frame.f_code.co_filename==str(PRODUCER) and frame.f_code.co_name in {
    "build","main","qualify_candidate","admit_launch","load_parent","load_previous_failure","__init__","run"}:
  audit_counts["forbidden_calls"]+=1
  raise AssertionError("compiler-only body must not enter recovery/build/lifecycle")
def no_children():
 try:os.waitpid(-1,os.WNOHANG)
 except ChildProcessError:return True
 raise AssertionError("compiler-only body unexpectedly owns a child")
def load_public(name,path,raw):
 check(name not in sys.modules,"public module name already loaded")
 mod=types.ModuleType(name);mod.__file__=str(path);sys.modules[name]=mod
 exec(compile(raw,str(path),"exec"),mod.__dict__)
 return mod
def main():
 parser=argparse.ArgumentParser()
 parser.add_argument("--self-sha256",required=True)
 args=parser.parse_args()
 check(re.fullmatch("[0-9a-f]{64}",args.self_sha256) and Path(__file__).resolve()==SELF and os.geteuid()==0,"fixed actual compiler body")
 check(sys.flags.optimize==0,"body requires PYTHONOPTIMIZE=0")
 record={"schema":"tb371fc-hwen-compiler-only-admission-v1","complete":False,"passed":False,
  "started_utc":utc(),"body_budget_seconds":BUDGET,"pid":os.getpid(),"source_before":{},"source_after":{},
  "evidence_before":{},"evidence_after":{},"recovery_resolver_invoked":False,
  "baseline_qualifier_invoked":False,"compiler_query_or_build_invoked":False,
  "production_claim_or_work_created":False,"production_json_created":False,
  "private_key_or_media_read":False,"tool_binary_bytes_rehashed_by_body":False,
  "all_four_production_gates_remain_unbound":True}
 old_handlers={s:signal.signal(s,cancelled_signal) for s in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGALRM)}
 signal.setitimer(signal.ITIMER_REAL,BUDGET)
 try:
  record["no_children_before_ECHILD"]=no_children()
  own,row=identity(SELF);check(row["sha256"]==args.self_sha256,"body identity changed");record["source_before"][str(SELF)]=row
  source,sid=identity(PRODUCER,PRODUCER_ID);record["source_before"][str(PRODUCER)]=sid
  support,hid=identity(SUPPORT,SUPPORT_ID);record["source_before"][str(SUPPORT)]=hid
  # Only exact already-reviewed full public modules are imported. Main guards
  # are false. The profile independently prohibits any production entrypoint.
  sys.setprofile(profile)
  h=load_public("hwen_recipe_support",SUPPORT,support)
  p=load_public("hwen_compiler_admission_reviewed_producer",PRODUCER,source)
  check(p.REVIEWED_OUTER_SHA is p.REVIEWED_RECOVERY_SHA is p.REVIEWED_SYSROOT_CLOSURE_SHA is None,"producer gates changed")
  formal_outer=CONTROL/"hwen-continuation-preparation03/run_continuation.py"
  outer,oid=identity(formal_outer,{"bytes":43289,"sha256":"595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369"})
  record["source_before"][str(formal_outer)]=oid
  formal_producer=CONTROL/"hwen-continuation-preparation03/continue_hwen.py"
  unused,fid=identity(formal_producer,{"bytes":104920,"sha256":"f0fecd66bed00fa39009577fce2dec36b4981c1cc86b63244d07bf12b3e4f7c3"})
  record["source_before"][str(formal_producer)]=fid
  check(b"OWNED_TREE_REVIEW = None\n" in outer,"outer gate changed")
  allowed.update(record["source_before"])
  allowed.update(str(v[0]) for v in p.COMPILER_EVIDENCE_SPECS.values())
  sys.addaudithook(audit)
  raws={}
  for role,(path,size,sha) in p.COMPILER_EVIDENCE_SPECS.items():
   raw,descriptor=p.read_current(path,{"bytes":size,"sha256":sha})
   raws[role]=raw;record["evidence_before"][role]=descriptor
  inv=json.loads(raws["source_inventory"])
  partial=json.loads(raws["partial_scan"])
  events=[json.loads(line) for line in raws["difference_stream"].decode().splitlines()]
  terminal=json.loads(raws["difference_terminal"])
  coverage=p.validate_compiler_coverage(partial,events,terminal,inv)
  source_scope=p.validate_compiler_source_texts(json.loads(raws["compiler_sources"]),
   partial,inv,raws["configuration"],raws["root_kbuild"],raws["bpf_makefile"])
  proposed={"schema":"tb371fc-hwen-compiler-sysroot-closure-v2","complete":True,"passed":True,
   "decision":"retain-exact-original-cc-argument","cc_argument":p.COMPILER_CC,
   "source_path":str(p.SOURCE),"source_inventory":p.SOURCE_ID,
   "config":{"bytes":223595,"sha256":p.CONFIG_SHA},"toolchain":p.TOOLCHAIN,
   "kernel_targets":["Image","modules",p.DTB_TARGET,"modules_install"],
   "missing_sysroot_path":str(p.COMPILER_MISSING_SYSROOT),"missing_sysroot_recreated":False,
   "target_userprogs_reachable":False,"target_headers_from_missing_sysroot":False,
   "target_libraries_from_missing_sysroot":False,"private_key_read":False,
   "evidence":record["evidence_before"],"coverage":coverage,"source_scope":source_scope}
  admission=p.validate_sysroot_closure(proposed,raws)
  live=p.verify_live_compiler_metadata(admission)
  for role,(path,size,sha) in p.COMPILER_EVIDENCE_SPECS.items():
   unused,descriptor=p.read_current(path,{"bytes":size,"sha256":sha})
   record["evidence_after"][role]=descriptor
  check(record["evidence_before"]==record["evidence_after"],"compiler evidence changed across validation")
  check(p.verify_live_compiler_metadata(admission)==live,"live compiler metadata changed")
  record.update(compiler_admission=admission,live_metadata=live,
   validated_closure_metadata=proposed,actual_complete_source_inventory_performed=False,
   evidence_before_after_equal=True,complete=True,passed=True)
 except BaseException as error:
  record.update(complete=False,passed=False,error=repr(error),traceback=traceback.format_exc())
 finally:
  try:
   for path,row in record["source_before"].items():
    unused,after=identity(Path(path),{k:row[k] for k in ("bytes","sha256")});record["source_after"][path]=after
   record["source_before_after_equal"]=record["source_before"]==record["source_after"]
   if not record["source_before_after_equal"]:record.update(complete=False,passed=False,error="compiler source changed")
   record["no_children_after_ECHILD"]=no_children()
  except BaseException as error:record.update(complete=False,passed=False,final_check_error=repr(error))
  record.update(audit=audit_counts,allowed_readonly_fd_wraps=allowed_readonly_fd_wraps,
   readonly_fd_self_metadata_checks_performed=True,finished_utc=utc(),elapsed_seconds=time.monotonic()-started,cancelled_signal=cancelled)
  if cancelled is not None or record["elapsed_seconds"]>=BUDGET or any(audit_counts.values()):record.update(complete=False,passed=False)
  signal.setitimer(signal.ITIMER_REAL,0)
  sys.setprofile(None)
  for sig,handler in old_handlers.items():signal.signal(sig,handler)
  # This is stdout to a bounded parent, not a canonical production receipt.
  print(json.dumps(record,sort_keys=True,indent=2),flush=True)
 return 0 if record["complete"] and record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
