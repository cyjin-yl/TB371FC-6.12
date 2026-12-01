#!/usr/bin/env python3
"""Small real-process checks only; never constructs media or opens private keys."""
from pathlib import Path
import hashlib,json,os,runpy,signal,sys,time,types
BASE=Path(__file__).resolve().parent
SOURCE=BASE/"run_media.py"
data=SOURCE.read_bytes()
EXPECTED_WRAPPER="b581e744c0389cac7e9c1439f7dbe8ae778afe8e78b40a2e66202f8d7f071ae0"
assert hashlib.sha256(data).hexdigest()==EXPECTED_WRAPPER
ns=runpy.run_path(str(SOURCE),run_name="hwen_outer02_lifecycle_checks")
g=ns["Launch"].__init__.__globals__
ROOT=BASE/"selfcheck-01"
ROOT.mkdir(mode=0o700)
# Only the imported test module gets shorter cleanup intervals. Production
# bytes retain 7200 / 60 / 10 / 1 and every admission/data gate is unchanged.
g["TERM_GRACE"]=.2
g["KILL_GRACE"]=1.0
g["FINAL_WAIT"]=.2
WORKER=r'''
import json,os,signal,subprocess,sys,time
from pathlib import Path
mode,marker=sys.argv[1:]
m=Path(marker);ready=m.with_suffix(".grand-ready")
grand=r"""
import os,signal,sys,time
from pathlib import Path
mode,ready=sys.argv[1:]
signal.signal(signal.SIGTERM,signal.SIG_IGN)
Path(ready).write_text(str(os.getpid()))
print("independent-session-grandchild-ready",flush=True)
time.sleep(.4 if mode=="normal" else 30)
"""
p=subprocess.Popen([sys.executable,"-c",grand,mode,str(ready)],start_new_session=True)
end=time.monotonic()+2
while not ready.exists():
    if time.monotonic()>=end:raise RuntimeError("grandchild did not become ready")
    time.sleep(.01)
m.write_text(json.dumps({"parent_pid":os.getpid(),"grandchild_pid":p.pid}))
if mode=="abrupt":
    os._exit(7)
elif mode=="normal":
    raise SystemExit(p.wait(timeout=3))
else:
    time.sleep(30)
'''
def stamp(p):
    s=p.stat();return {k:getattr(s,k) for k in ("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns")}
def identity(p):
    b=p.read_bytes();return {"path":str(p),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"stat":stamp(p)}
def put(path,obj):
    with path.open("x") as f:json.dump(obj,f,indent=2,sort_keys=True);f.write("\n")
before={"wrapper":identity(SOURCE),"test":identity(Path(__file__).resolve())}
report={"schema":"tb371fc-hwen-outer02-lifecycle-selfcheck-v1","passed":False,
        "media_constructed":False,"large_payloads_opened":False,"private_key_accessed":False,
        "source_before":before,"cases":[]}
try:
    for mode in ("normal","abrupt","timeout","checkpoint"):
        work=ROOT/mode;work.mkdir()
        marker=work/"child-pids.json"
        g["LOG"]=work/"stdout.log"
        g["RESULT"]=work/"wrapper-result.json"
        class CheckLaunch(ns["Launch"]):
            def checkpoint(self,*,first=False):
                if self.record["child_started"] and not first and not getattr(self,"barrier_seen",False):
                    end=time.monotonic()+2
                    while not marker.exists():
                        if time.monotonic()>=end:raise RuntimeError("tiny child barrier failed")
                        time.sleep(.01)
                    self.barrier_seen=True
                    if mode=="checkpoint":
                        raise OSError(28,"injected first post-Popen checkpoint ENOSPC")
                return super().checkpoint(first=first)
        launch=CheckLaunch(types.SimpleNamespace())
        launch.deadline=time.monotonic()+(.5 if mode=="timeout" else 4)
        launch.checkpoint(first=True)
        error=None
        try:
            launch.run_child([sys.executable,"-B","-c",WORKER,mode,str(marker)])
        except BaseException as exc:
            error=repr(exc)
        assert (error is None)==(mode=="normal"),(mode,error)
        rec=launch.record
        assert rec["child_started"] and rec["child_reaped"] and rec["already_reaped_ECHILD"]
        assert rec["owned_tree_recovered"] and not rec["process_tree"]["remaining_owned"]
        pids=json.loads(marker.read_bytes())
        assert all(not Path("/proc/%d"%pid).exists() for pid in pids.values())
        nodes=rec["process_tree"]["observed_owned_processes"]
        grand=[r for r in nodes if r["identity"]["pid"]==pids["grandchild_pid"]]
        assert len(grand)==1 and grand[0]["identity"]["sid"]==pids["grandchild_pid"]
        assert grand[0]["identity"]["pgid"]==pids["grandchild_pid"]
        if mode!="normal":
            assert rec["termination_requested"] and rec["process_tree"]["signals"]
            assert any(r["pid"]==pids["grandchild_pid"] for r in rec["process_tree"]["adopted_actual_reaps"])
            assert any(r["pid"]==pids["grandchild_pid"] and r["signal"]=="SIGKILL"
                       for r in rec["process_tree"]["signals"])
        if mode=="abrupt":
            assert rec["exit_code"]==7
            assert "descendants remained" in error
        if mode=="timeout":assert "deadline" in error
        if mode=="checkpoint":assert "ENOSPC" in error
        case={"name":mode,"passed":True,"expected_failure":mode!="normal","error":error,
              "pids":pids,"both_processes_gone":True,"record":rec}
        if mode=="normal":
            # A real SIGTERM is raised during the actual terminal receipt write
            # while masked. It must turn a provisional success into failure.
            launch.record.update(complete=True,passed=True)
            original=launch.checkpoint
            injected=[False]
            def publish_with_signal(*,first=False):
                original(first=first)
                if not injected[0]:
                    injected[0]=True
                    signal.raise_signal(signal.SIGTERM)
            launch.checkpoint=publish_with_signal
            def latch(number,unused):
                if not launch.terminal_sealed and launch.cancelled is None:
                    launch.cancelled=number
            old=signal.signal(signal.SIGTERM,latch)
            try:
                assert launch.publish_terminal()
            finally:
                signal.signal(signal.SIGTERM,old)
            final=json.loads(g["RESULT"].read_bytes())
            assert injected[0] and launch.terminal_sealed
            assert final["passed"] is False and final["complete"] is False
            assert final["cancelled_signal"]==signal.SIGTERM
            assert launch.record["passed"] is False
            case["real_signal_during_terminal_write_rejected"]=True
            case["terminal_receipt"]=identity(g["RESULT"])
        put(work/"case-result.json",case)
        report["cases"].append(case)
    report["source_after"]={"wrapper":identity(SOURCE),"test":identity(Path(__file__).resolve())}
    assert report["source_after"]==before
    assert len(report["cases"])==4
    report["passed"]=True
except BaseException as error:
    report["error"]=repr(error)
    raise
finally:
    put(ROOT/"result.json",report)
print(json.dumps({"passed":report["passed"],"cases":len(report["cases"]),
                  "result":identity(ROOT/"result.json"),"no_media_constructed":True},sort_keys=True))
