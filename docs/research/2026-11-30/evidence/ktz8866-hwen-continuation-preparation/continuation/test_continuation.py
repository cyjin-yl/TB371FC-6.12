#!/usr/bin/env python3
"""Narrow continuation checks; no build/media/source inventory is executed.

Metadata cases are synthetic contracts, not qualified artifacts. Fake-child
cases prove branch bookkeeping only. Real children exercise the new inner
bounded run. Producer publication touches fixture files only.
"""
import copy
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time
from unittest import mock

sys.dont_write_bytecode=True
PREP=Path("/work/continue-91bf-linux/hwen-continuation-preparation01")
ROOT=Path("/build-hwen-91bf/hwen-continuation-selfcheck-01")
PRODUCER=PREP/"continue_hwen.py"
PRODUCER_SHA="9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"
OUTER=PREP/"run_continuation.py"
OUTER_SHA="c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"
RESULT=ROOT/"result.json"
checks=[]

def check(value,message):
    if not value: raise AssertionError(message)
def identity(path):
    raw=path.read_bytes()
    return {"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    spec.loader.exec_module(module)
    return module
def case(name,kind,fn):
    started=time.monotonic()
    result={"name":name,"kind":kind,"passed":False}
    try:
        result["evidence"]=fn()
        result["passed"]=True
    except BaseException as error:
        result["error"]=repr(error)
        raise
    finally:
        result["elapsed_seconds"]=time.monotonic()-started
        checks.append(result)
        print(json.dumps(result,sort_keys=True),flush=True)
def rejected(fn):
    try: fn()
    except (ValueError,KeyError,TypeError): return
    raise AssertionError("negative contract accepted")
def echild(pid):
    try: os.waitpid(pid,os.WNOHANG)
    except ChildProcessError: return True
    return False
def keep_small_json(path,obj):
    raw=(json.dumps(obj,sort_keys=True,indent=2)+"\n").encode()
    with path.open("xb") as f: f.write(raw);f.flush();os.fsync(f.fileno())

check(identity(PRODUCER)["sha256"]==PRODUCER_SHA,"producer pin changed")
check(identity(OUTER)["sha256"]==OUTER_SHA,"outer pin changed")
check(ROOT.is_dir() and ROOT.resolve()==ROOT and not RESULT.exists(),"fresh owned fixture root required")
m=load("continuation_under_test",PRODUCER)
before={str(p):{"identity":identity(p),"stat":m.stamp(p)} for p in
        (PRODUCER,OUTER,m.HERE/"hwen_recipe_support.py",Path(__file__))}
record={"schema":"tb371fc-hwen-continuation-narrow-selfcheck-v1","passed":False,
        "make_executed":False,"media_export_executed":False,"inventory_executed":False,
        "real_candidate_work_claim_or_result_written":False,"private_key_read":False,
        "source_before":before,"checks":checks}
started=time.monotonic()

def fixtures():
    parent=json.loads((m.PARENT/"build-result.json").read_bytes())
    parent_outer=json.loads(m.PARENT_OUTER.read_bytes())
    check(identity(m.PARENT/"build-result.json")==m.PARENT_ID,"fixed failed parent changed")
    check(identity(m.PARENT_OUTER)==m.PARENT_OUTER_ID,"fixed failed outer changed")
    m.validate_parent(parent,parent_outer)
    paths=json.loads((m.HERE/"hwen-module-paths.json").read_bytes())
    check(identity(m.HERE/"hwen-module-paths.json")["sha256"]==m.MODULE_PATHS_SHA,"cohort changed")
    modules={m.PREFIX+p:{"bytes":100+i,"sha256":hashlib.sha256(p.encode()).hexdigest()}
             for i,p in enumerate(paths)}
    artifacts={n:{"bytes":100,"sha256":hashlib.sha256(n.encode()).hexdigest()} for n in m.ARTIFACTS}
    artifacts["kernel.config"]={"bytes":223595,"sha256":m.CONFIG_SHA}
    artifacts["board.dtb"]=copy.deepcopy(m.DTB_ID)
    artifacts["signing-cert.der"]=copy.deepcopy(m.ATTEMPT_CERT_ID)
    r={"schema":m.SCHEMA,"construction_profile":m.PROFILE,"complete":True,"passed":True,
       "parent_failure":m.parent_identity(),
       "parent_outer_failure":{"path":str(m.PARENT_OUTER),**m.PARENT_OUTER_ID},
       "historical_successful_phases":m.PARENT_PHASES[:9],
       "historical_failed_phase":copy.deepcopy(parent["commands"][-1]),
       "source_path":str(m.SOURCE),"mutable_output_cache":str(m.CACHE),
       "unqualified_attempt_output_reused":True,"prior_qualified_output_reused":False,
       "output_cache_copied":False,"signing_key_copied":False,
       "source_inventory":copy.deepcopy(m.SOURCE_ID),
       "public_signing_certificate_before":copy.deepcopy(m.ATTEMPT_CERT_ID),
       "new_signing_certificate":copy.deepcopy(m.ATTEMPT_CERT_ID),
       "signing_certificate_origin":"parent-attempt-Kbuild-generated",
       "copy_isolation":copy.deepcopy(parent["copy_isolation"]),
       "copy_isolation_provenance":m.parent_identity(),
       "preserved_parent_inputs_unchanged":True,"source_inputs_reverified":True,
       "construction_budget_seconds":m.TOTAL_SECONDS,"space_floor_bytes":m.SPACE_FLOOR,
       "kernel_release":m.RELEASE,"module_count":84,"candidate_config":artifacts["kernel.config"],
       "candidate_source_delta":sorted([*m.CHANGED,m.DTS_REL]),
       "baseline_source_inventory":{"sha256":m.BASE_INVENTORY_SHA},
       "baseline_build":{"sha256":m.BASE_RECEIPT_SHA},
       "diagnostic_dtb_role":"diagnostic-only-not-native-board-model",
       "public_certificate_found_in_image":True,"modules":modules,"expected_module_paths":paths,
       "artifacts":artifacts,"module_metadata":{n:{"installed":artifacts[n]} for n in m.METADATA},
       "ktz_regulator_import_verified":True,
       "recipe":identity(PRODUCER),"support_recipe":identity(m.HERE/"hwen_recipe_support.py"),
       "bounded_outer_recipe":{"path":str(OUTER),**identity(OUTER)},
       "outer_launch":{"path":str(m.CLAIM),"bytes":3,"sha256":"1"*64},
       "commands":[{"name":n,"argv":list(map(str,a)),"child_started":True,
                    "child_reaped":True,"exit_code":0,"timeout_seconds":m.PHASE_SECONDS,
                    "log_limit_bytes":64*1024**2} for n,a in zip(m.EXPECTED_PHASES,m.phase_argv())]}
    for n in ("old_objects_copied","old_private_key_copied","private_key_read","guest_executed",
              "runtime_signature_enforcement_verified","runtime_board_model_dtb_replaced"):
        r[n]=False
    sig={"passed":True,"input_snapshot_stable":True,"private_key_accessed":False,"module_count":84,
         "public_certificate":{"der_sha256":m.ATTEMPT_CERT_ID["sha256"]},
         "modules":[{"path":p[len("modules/"):],**v,"passed":True,"verified_content_matches":True,
                     "verified_signer_der_sha256":m.ATTEMPT_CERT_ID["sha256"]} for p,v in modules.items()]}
    abi={"passed":True,"input_snapshot_stable":True,"module_count":84,"kernel_release":m.RELEASE,
         "module_symvers":artifacts["Module.symvers"],
         "modules":[{"path":p[len(m.PREFIX):],**v,"imported_symbol_crcs_match":True,
                     "debug_info_stripped":True} for p,v in modules.items()]}
    rid={"path":str(m.WORK/"build-result.json"),"bytes":10,"sha256":"2"*64}
    outer={"schema":"tb371fc-hwen-continuation-outer-v1","complete":True,"passed":True,
           "cancelled_signal":None,"child_started":True,"child_reaped":True,"exit_code":0,
           "already_reaped_ECHILD":True,"owned_tree_recovered":True,
           "process_tree":{"backend":"Linux-subreaper-and-pidfd","root_actually_reaped":True,
                           "remaining_owned":[],"signals_to_preexisting_processes":False},
           "construction_budget_seconds":m.TOTAL_SECONDS,"elapsed_seconds":1,
           "source_before_after_equal":True,"parent_inputs_unchanged":True,
           "completed_continuation_receipt":rid,"wrapper_recipe":r["bounded_outer_recipe"],
           "argv":m.producer_argv(PRODUCER_SHA,OUTER_SHA,r["outer_launch"]["sha256"]),
           "phase_count":13,"continuation_contract_validated":True}
    return parent,parent_outer,r,sig,abi,outer,rid

def metadata():
    parent,parent_outer,r,sig,abi,outer,rid=fixtures()
    check(m.validate_evidence(r,sig,abi,parent,parent_outer)==r["expected_module_paths"],"positive metadata")
    m.validate_outer(r,outer,rid)
    negatives=[]
    def reject_record(name,change):
        x=copy.deepcopy(r);change(x)
        rejected(lambda:m.validate_evidence(x,sig,abi,parent,parent_outer));negatives.append(name)
    reject_record("historical-failure-must-remain-minus15",lambda x:x["historical_failed_phase"].update(exit_code=0))
    reject_record("new13-cannot-omit-phase",lambda x:x["commands"].pop())
    reject_record("new-phase-actual-reap-required",lambda x:x["commands"][4].update(child_reaped=False))
    reject_record("new-phase-success-required",lambda x:x["commands"][4].update(exit_code=-15))
    reject_record("unqualified-cache-path-exact",lambda x:x.update(mutable_output_cache=str(m.BASE_WORK/"out")))
    reject_record("no-prior-qualified-cache",lambda x:x.update(prior_qualified_output_reused=True))
    reject_record("attempt-certificate-immutable",lambda x:x["public_signing_certificate_before"].update(sha256="0"*64))
    reject_record("source-inventory-immutable",lambda x:x["source_inventory"].update(sha256="0"*64))
    reject_record("total-budget-exact",lambda x:x.update(construction_budget_seconds=7200))
    reject_record("runtime-floor-exact",lambda x:x.update(space_floor_bytes=1024**3))
    reject_record("exact-command-cache-and-flags",lambda x:x["commands"][4]["argv"].append("-j64"))
    changed=copy.deepcopy(sig);changed["modules"][0]["verified_signer_der_sha256"]="0"*64
    rejected(lambda:m.validate_evidence(r,changed,abi,parent,parent_outer));negatives.append("every-module-signer-bound")
    changed=copy.deepcopy(abi);changed["modules"][0]["imported_symbol_crcs_match"]=False
    rejected(lambda:m.validate_evidence(r,sig,changed,parent,parent_outer));negatives.append("every-module-ABI-bound")
    for name,change in (
      ("outer-completed-required",lambda x:x.update(complete=False)),
      ("outer-direct-reap-required",lambda x:x.update(child_reaped=False)),
      ("outer-ECHILD-required",lambda x:x.update(already_reaped_ECHILD=False)),
      ("outer-no-owned-descendants",lambda x:x["process_tree"].update(remaining_owned=[{"pid":1}])),
      ("outer-deadline-cannot-be-relabelled",lambda x:x.update(elapsed_seconds=10800))):
        value=copy.deepcopy(outer);change(value)
        rejected(lambda:m.validate_outer(r,value,rid));negatives.append(name)
    rejected(lambda:m.validate_outer(r,{},rid));negatives.append("absent-outer-rejected")
    return {"synthetic_only":True,"actual_failed_parent_sha256":m.PARENT_ID["sha256"],
            "actual_parent_outer_sha256":m.PARENT_OUTER_ID["sha256"],
            "positive_13_phase_contract":True,"positive_completed_outer_contract":True,
            "negative_cases":negatives,"negative_count":len(negatives),
            "no_artifact_bytes_qualified":True}

def runner_for(work):
    work.mkdir()
    r=m.ContinuationRunner(work,{"commands":[]},dict(os.environ),time.monotonic_ns()+90*10**9)
    r.echo=False
    return r

def real_child(ignore_term):
    name="inner-timeout" if ignore_term else "inner-success"
    work=ROOT/name;r=runner_for(work)
    body=("import json,os,signal,time\n"
          +("signal.signal(signal.SIGTERM,signal.SIG_IGN)\n" if ignore_term else "")
          +"fields=open('/proc/self/stat').read().split(') ',1)[1].split()\n"
          +"print(json.dumps({'pid':os.getpid(),'pgid':os.getpgrp(),'sid':os.getsid(0),"
          "'starttime_ticks':int(fields[19]),'ignores_term':"
          +("True" if ignore_term else "False")+"}),flush=True)\n"
          +("time.sleep(40)\n" if ignore_term else ""))
    start=time.monotonic();failure=None
    try:
        r.run(name,[sys.executable,"-B","-c",body],timeout=1 if ignore_term else 5,limit=4096)
    except BaseException as error:
        failure=repr(error)
        if not ignore_term: raise
    row=r.record["commands"][0]
    raw=(work/(name+".log")).read_text()
    witness=json.loads(raw.splitlines()[0])
    check(witness["pid"]==row["pid"]==witness["pgid"]==witness["sid"],"actual owned child identity")
    check(witness["ignores_term"] is ignore_term,"child readiness witness")
    check(row["child_reaped"] is True and echild(row["pid"]),"actual direct child not reaped")
    check(not Path("/proc/%d"%row["pid"]).exists(),"actual child remains")
    if ignore_term:
        check(row["exit_code"]==-9 and row.get("deadline_trigger")=="phase-deadline","timeout/kill result")
        check(row.get("kill_required") is True and row["cleanup_signals"]==["SIGTERM","SIGKILL"],"actual signal sequence")
        check(9.9<=row["cleanup_elapsed_seconds"]<14 and time.monotonic()-start<17,"bounded cleanup timing")
        check(failure and failure.startswith("TimeoutExpired("),"original timeout preserved")
    else:
        check(row["exit_code"]==0 and "termination_requested" not in row,"normal child exit")
    return {"witness":witness,"row":row,"actual_wait_ECHILD":True,"proc_absent":True,
            "elapsed_seconds":time.monotonic()-start,"failure":failure}

def fake_child(already_reaped):
    work=ROOT/("fake-reaped" if already_reaped else "fake-unreaped");r=runner_for(work)
    rd,wr=os.pipe();os.close(wr)
    class Fake:
        pid=999999991
        returncode=0 if already_reaped else None
        stdout=os.fdopen(rd,"rb")
        waits=[]
        def wait(self,timeout=None):
            self.waits.append(timeout)
            if self.returncode is None:
                raise m.subprocess.TimeoutExpired(["synthetic-child"],timeout)
            return self.returncode
    fake=Fake();calls=[];original=r.checkpoint;count=0
    def checkpoint():
        nonlocal count
        count+=1
        if count==2: raise OSError(errno.ENOSPC,"injected post-Popen checkpoint")
        return original()
    r.checkpoint=checkpoint
    with mock.patch.object(m.subprocess,"Popen",return_value=fake),mock.patch.object(m.os,"killpg",side_effect=lambda pid,sig:calls.append([pid,int(sig)])):
        try:r.run("fake-child",["synthetic-child"],timeout=2,limit=4096)
        except OSError as error:check(error.errno==errno.ENOSPC,"original checkpoint error")
        else:raise AssertionError("fake child checkpoint accepted")
    row=r.record["commands"][0]
    check(fake.waits==[10,1],"every cleanup wait has exact finite timeout")
    if already_reaped:
        check(calls==[] and row["child_reaped"] is True and row["exit_code"]==0,"no signal to reaped numeric PID")
    else:
        check(calls==[[fake.pid,15],[fake.pid,9]],"unreaped fake signal branch")
        check(row["child_reaped"] is False and row["exit_code"] is None
              and row.get("direct_child_unreaped") is True and "cleanup_error" in row,"unreaped is not fabricated")
    return {"synthetic_child_only":True,"no_actual_process_or_signal":True,"wait_timeouts":fake.waits,
            "signal_calls":calls,"row":row}

def producer_terminal(enospc):
    work=ROOT/("terminal-enospc" if enospc else "terminal-cancel");r=runner_for(work)
    target=work/"build-result.json"
    original=b'{"complete":false,"passed":false,"fixture":"owned-incomplete"}\n'
    with target.open("xb") as f:f.write(original);f.flush();os.fsync(f.fileno())
    r.record.update(complete=True,passed=True)
    real_fsync=m.os.fsync;real_open=m.os.open;real_replace=m.os.replace
    fired=False;replaces=[];pending=[]
    def fsync(fd):
        nonlocal fired
        real_fsync(fd)
        if not fired:
            fired=True;os.kill(os.getpid(),signal.SIGTERM)
            pending.append(signal.SIGTERM in signal.sigpending())
    def opened(path,flags,*args,**kwargs):
        if enospc and Path(path).name.endswith(".terminal-draft-02"):
            raise OSError(errno.ENOSPC,"injected failure private draft")
        return real_open(path,flags,*args,**kwargs)
    def replace(src,dst):
        replaces.append([str(src),str(dst)]);return real_replace(src,dst)
    r.install()
    try:
        with mock.patch.object(m,"WORK",work),mock.patch.object(m.os,"fsync",side_effect=fsync),mock.patch.object(m.os,"open",side_effect=opened),mock.patch.object(m.os,"replace",side_effect=replace):
            published=m.publish_producer(r.record,r,time.monotonic())
    finally:r.close()
    check(fired and pending==[True],"real SIGTERM was pending during blocked seal")
    check(r.cancelled==15 and r.record["complete"] is False and r.record["passed"] is False,"late cancellation classified")
    if enospc:
        check(published is False and replaces==[] and target.read_bytes()==original,"ENOSPC retained incomplete bytes")
        check("receipt_write_error" in r.record,"terminal write failure retained")
    else:
        actual=json.loads(target.read_bytes())
        check(published is True and len(replaces)==1 and actual["complete"] is False and actual["passed"] is False
              and actual["cancelled_signal"]==15,"single final failure publication")
    return {"actual_SIGTERM_pending":True,"terminal_published":published,"replace_count":len(replaces),
            "canonical_identity":identity(target),"canonical_original_bytes_unchanged":target.read_bytes()==original,
            "record":r.record,"fixture_only":True}

try:
    case("continuation-metadata","synthetic-metadata",metadata)
    case("inner-normal-child","actual-process",lambda:real_child(False))
    case("inner-deadline-TERM-KILL","actual-process",lambda:real_child(True))
    case("inner-final-wait-unreaped","synthetic-child",lambda:fake_child(False))
    case("inner-reaped-PGID-not-signalled","synthetic-child",lambda:fake_child(True))
    case("producer-late-signal-failure","actual-signal-fixture",lambda:producer_terminal(False))
    case("producer-late-signal-ENOSPC","actual-signal-fixture",lambda:producer_terminal(True))
    record["passed"]=True
except BaseException as error:
    record["error"]=repr(error)
finally:
    record["source_after"]={name:{"identity":identity(Path(name)),"stat":m.stamp(Path(name))}
                            for name in before}
    record["source_before_after_equal"]=record["source_after"]==before
    if not record["source_before_after_equal"]:
        record.update(passed=False,error="source changed during narrow selfcheck")
    record["elapsed_seconds"]=time.monotonic()-started
    record["checks_passed"]=sum(x["passed"] for x in checks)
    record["checks_total"]=len(checks)
    keep_small_json(RESULT,record)
    print(json.dumps({"passed":record["passed"],"checks_passed":record["checks_passed"],
                      "checks_total":record["checks_total"],"result":str(RESULT)}),flush=True)
raise SystemExit(0 if record["passed"] else 1)
