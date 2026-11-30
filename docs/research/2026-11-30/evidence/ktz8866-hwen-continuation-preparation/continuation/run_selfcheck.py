#!/usr/bin/env python3
"""Run only approved tiny continuation checks under the retained owned-tree loop."""
import hashlib,importlib.util,json,os,signal,sys,time
from pathlib import Path
from types import SimpleNamespace
sys.dont_write_bytecode=True
PREP=Path("/work/continue-91bf-linux/hwen-continuation-preparation01")
ROOT=Path("/build-hwen-91bf/hwen-continuation-selfcheck-01")
TEST=PREP/"test_continuation.py"
TEST_SHA="1ecfa69b60de1ac63bdd18cc9e8c666b82605fbf47cf746f63e1eefe2a92ef0a"
OUTER=PREP/"run_continuation.py"
OUTER_SHA="c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"
PRODUCER=PREP/"continue_hwen.py"
PRODUCER_SHA="9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"
def pin(path,wanted):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=wanted:raise ValueError("selfcheck source changed: "+str(path))
    return {"bytes":len(raw),"sha256":wanted}
pin(OUTER,OUTER_SHA);pin(TEST,TEST_SHA);pin(PRODUCER,PRODUCER_SHA)
if os.path.lexists(ROOT):raise ValueError("fresh exclusive selfcheck directory required")
ROOT.mkdir(mode=0o700)
spec=importlib.util.spec_from_file_location("selfcheck_outer",OUTER)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.LOG=ROOT/"outer.log";m.RESULT=ROOT/"outer-result.json"
runner=m.Launch(SimpleNamespace())
runner.deadline=runner.started+120
runner.record.update(schema="tb371fc-hwen-continuation-selfcheck-outer-v1",
                     construction_budget_seconds=120,fixture_only=True,
                     real_candidate_admission_or_make_executed=False)
paths=[OUTER,PRODUCER,TEST,Path(__file__)]
before={str(p):{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"stat":m.stamp(p)} for p in paths}
runner.record["source_before"]=before
handlers={}
def cancelled(number,frame):
    if not runner.terminal_sealed and runner.cancelled is None:runner.cancelled=number
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):handlers[sig]=signal.signal(sig,cancelled)
published=False
try:
    runner.checkpoint(first=True)
    runner.run_child([sys.executable,"-B","-O",str(TEST)])
    raw=(ROOT/"result.json").read_bytes()
    result=json.loads(raw)
    m.require(result.get("passed") is True and result.get("checks_passed")==7
              and result.get("checks_total")==7 and result.get("source_before_after_equal") is True,
              "tiny checks did not all complete")
    runner.record["test_result"]={"path":str(ROOT/"result.json"),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
    runner.record.update(complete=True,passed=True)
except BaseException as error:
    runner.record.update(complete=False,passed=False,error=repr(error))
finally:
    after={str(p):{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"stat":m.stamp(p)} for p in paths}
    runner.record.update(source_after=after,source_before_after_equal=before==after)
    if before!=after:runner.record.update(complete=False,passed=False,error="fixture source changed")
    published=runner.publish_terminal()
    for sig,handler in handlers.items():signal.signal(sig,handler)
    print(json.dumps({"passed":runner.record["passed"],"published":published,
          "exit_code":runner.record.get("exit_code"),"child_reaped":runner.record.get("child_reaped"),
          "already_reaped_ECHILD":runner.record.get("already_reaped_ECHILD"),
          "owned_tree_recovered":runner.record.get("owned_tree_recovered"),
          "result":str(m.RESULT),"test_result":runner.record.get("test_result"),
          "error":runner.record.get("error")}),flush=True)
raise SystemExit(0 if runner.record["passed"] and published else 1)
