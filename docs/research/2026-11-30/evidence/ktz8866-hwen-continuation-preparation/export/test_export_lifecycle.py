#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Limited terminal/client regression tests; no Docker, real media or worker transport."""
from __future__ import annotations
import argparse
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace
from unittest import mock

SOURCE = Path("/work/continue-91bf-linux/hwen-continuation-media-preparation01/export_native_hwen_continuation_media.py")
SOURCE_SHA = "d3c3d41d092369634fc06ac0c05cb10f3abc510cd77a73e4b8e115649f346a84"
STAT_KEYS = ("st_dev","st_ino","st_mode","st_uid","st_gid","st_nlink","st_size","st_mtime_ns","st_ctime_ns")
WORK = Path("/build-hwen-91bf/hwen-continuation-export-lifecycle-selfcheck-01")

def need(ok, message):
    if not ok:
        raise AssertionError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def identity(path):
    path = Path(path)
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "ordinary single-link test source required")
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": sha(raw),
            "stat": {key: getattr(s,key) for key in STAT_KEYS}}

def write_json(path, value):
    with Path(path).open("x") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())

def load_export():
    need(sys.flags.optimize == 0, "tests must not run with Python optimization")
    need(os.environ.get("PYTHONOPTIMIZE") == "0", "explicit PYTHONOPTIMIZE=0 required")
    need(identity(SOURCE)["sha256"] == SOURCE_SHA, "export source pin differs")
    spec = importlib.util.spec_from_file_location("export_lifecycle_target", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def terminal_case(kind, work):
    e = load_export()
    work.mkdir(mode=0o700)
    destination = work / "synthetic-export"
    e.DESTINATION = destination
    payloads = {key: ("tiny-fixture:" + key + "\n").encode() for key in e.FILES}
    receipt_raw = {name: (json.dumps({"fixture_only": True, "name": name},
                                   sort_keys=True)+"\n").encode() for name in e.RECEIPTS}
    required = {name: sha(raw) for name,raw in receipt_raw.items()}
    def synthetic_stat(size, number):
        return dict(st_dev=99,st_ino=number,st_mode=0o100600,st_uid=0,st_gid=0,st_nlink=1,
                    st_size=size,st_mtime_ns=1000000000000000001,st_ctime_ns=1000000000000000003)
    before = {key: {"path": e.FILES[key], "bytes": len(raw), "sha256": sha(raw),
                    "stat": synthetic_stat(len(raw), 100+number)}
              for number,(key,raw) in enumerate(payloads.items())}
    receipt_rows = {name: {"raw_utf8": raw.decode(), "bytes": len(raw), "sha256": sha(raw),
                           "stat": synthetic_stat(len(raw), 200+number)}
                    for number,(name,raw) in enumerate(receipt_raw.items())}
    inspect = [
        {"Id": "1"*64,"Name": "/"+e.SOURCE,"Running": True,"Pid": 1001,
         "StartedAt": "fixture-only","Mounts": []},
        {"Id": "2"*64,"Name": "/"+e.CONSUMER,"Running": True,"Pid": 1002,
         "StartedAt": "fixture-only","Mounts": [
             {"Destination": "/work","Type": "volume","Name": "qemu-tb371fc-build",
              "Source": str(e.VOLUME),"RW": True}]}
    ]
    holder = {}
    real_runner = e.Runner
    real_write = e.write_new
    real_replace = os.replace
    real_signal = signal.signal
    events = {"real_sigterm_sent": 0, "terminal_draft_attempts": 0,
              "terminal_atomic_publishes": 0, "injected_enospc": False}
    callbacks = {}
    class SyntheticTransportRunner(real_runner):
        def __init__(self, record, directory=None):
            super().__init__(record, directory)
            record["schema"] = "tb371fc-export-terminal-synthetic-transport-fixture-v1"
            record["fixture_only"] = True
            record["transport_was_stubbed_not_executed"] = True
            holder["runner"] = self
        def run(self, name, argv, *, container=None, copy_name=None, limit=1024**2, timeout=1900):
            self.check()
            row = {"name": name, "container": container, "child_started": True,
                   "child_reaped": True, "exit_code": 0,
                   "fixture_simulated_protocol_status": True}
            if container is not None:
                row.update(remote_completion_observed=True,remote_work_authorized=True)
            self.record["commands"].append(row)
            self.checkpoint()
            if name in {"inspect-before","inspect-after"}:
                return ("\n".join(json.dumps(value) for value in inspect)+"\n").encode()
            mode, packet = argv[-2], json.loads(argv[-1])
            if mode == "source-admit":
                need(packet == required, "synthetic receipt admission packet differs")
                return json.dumps({"qualified": True, "files": before, "receipts": receipt_rows,
                                   "qualification": {"both_bounded_outers_qualified": True,
                                                     "fixture_only": True}}).encode()
            if mode == "source-copy":
                key = packet["key"]
                need(packet["expected"] == before[key] and limit == len(payloads[key]),
                     "synthetic copy packet differs")
                real_write(destination / copy_name, payloads[key])
                return before[key]
            if mode == "consumer-verify":
                files = {key: {"path": str(e.CONSUMER_ROOT / e.NAMES[key]),
                               "bytes": len(raw), "sha256": sha((destination/e.NAMES[key]).read_bytes()),
                               "stat": e.stamp(destination/e.NAMES[key])}
                         for key,raw in payloads.items()}
                receipts = {name: {"bytes": len(raw),"sha256": sha(raw),
                                   "stat": e.stamp(destination/name)}
                            for name,raw in receipt_raw.items()}
                return json.dumps({"files": files, "receipts": receipts}).encode()
            if mode == "source-final":
                return json.dumps({"files": before, "receipts": packet["receipts"]}).encode()
            raise AssertionError("unexpected synthetic transport mode")
    def fresh():
        need(not os.path.lexists(destination), "test output must be fresh")
        destination.mkdir(mode=0o700)
    def checked_write(path, raw):
        path = Path(path)
        if path.name.startswith(".export-result.json.terminal-draft-"):
            events["terminal_draft_attempts"] += 1
            need(holder["runner"].record["fixture_only"], "only test-owned record may reach hook")
            if events["terminal_draft_attempts"] == 1:
                holder["before_draft"] = (destination/"export-result.json").read_bytes()
                need(holder["runner"].record["passed"] is True,
                     "signal must target the after-success-check window")
                if kind in {"cancel","cancel-enospc"}:
                    need(signal.SIGTERM in signal.pthread_sigmask(signal.SIG_BLOCK, set()),
                         "actual signal must be sent inside blocked finalization window")
                    os.kill(os.getpid(), signal.SIGTERM)
                    events["real_sigterm_sent"] += 1
                if kind == "cancel-enospc":
                    events["injected_enospc"] = True
                    raise OSError(errno.ENOSPC, "fixture: terminal draft storage exhausted")
        return real_write(path, raw)
    def checked_replace(src, dst):
        if Path(src).name.startswith(".export-result.json.terminal-draft-"):
            need(Path(dst) == destination/"export-result.json", "unexpected publication target")
            events["terminal_atomic_publishes"] += 1
        return real_replace(src,dst)
    def checked_signal(number, handler):
        if callable(handler) and getattr(handler,"__name__","") == "cancel":
            callbacks[number] = handler
        return real_signal(number,handler)
    argv = [str(SOURCE),
        "--build-result-sha256", required["kernel-build.json"],
        "--media-result-sha256", required["media-result.json"],
        "--dt-result-sha256", required["runtime-dt.json"],
        "--continuation-outer-sha256", required["continuation-build-wrapper.json"],
        "--media-outer-sha256", required["media-wrapper.json"],
        "--recipe-sha256", SOURCE_SHA]
    caught = None
    with mock.patch.object(e,"Runner",SyntheticTransportRunner), \
         mock.patch.object(e,"fresh_destination",fresh), \
         mock.patch.object(e,"write_new",checked_write), \
         mock.patch.object(e.os,"replace",checked_replace), \
         mock.patch.object(e.signal,"signal",checked_signal), \
         mock.patch.object(sys,"argv",argv):
        try:
            e.main()
        except BaseException as error:
            caught = error
        runtime = holder["runner"].record
        if kind == "success":
            need(caught is None, "successful seal raised: "+repr(caught))
            frozen = json.dumps(runtime,sort_keys=True)
            callbacks[signal.SIGTERM](signal.SIGTERM,None)
            need(json.dumps(runtime,sort_keys=True) == frozen,
                 "sealed callback changed terminal success")
            events["sealed_callback_ignored"] = True
    disk_raw = (destination/"export-result.json").read_bytes()
    disk = json.loads(disk_raw)
    if kind == "success":
        need(events["terminal_atomic_publishes"] == 1 and disk["complete"] is True
             and disk["passed"] is True and disk["cancelled_signal"] is None,
             "success did not publish exactly once")
        expected_exit = 0
    elif kind == "cancel":
        need(isinstance(caught,ValueError), "cancel must make actual CLI entrypoint fail")
        need(events["real_sigterm_sent"] == 1 and events["terminal_draft_attempts"] == 2
             and events["terminal_atomic_publishes"] == 1, "cancel finalization sequence differs")
        need(disk["complete"] is False and disk["passed"] is False
             and disk["cancelled_signal"] == signal.SIGTERM,
             "pending actual SIGTERM did not become a failure receipt")
        expected_exit = 1
    else:
        need(isinstance(caught,ValueError), "draft ENOSPC must make CLI entrypoint fail")
        need(events["real_sigterm_sent"] == 1 and events["injected_enospc"]
             and events["terminal_atomic_publishes"] == 0, "ENOSPC unexpectedly published")
        need(disk_raw == holder["before_draft"] and disk["complete"] is False
             and disk["passed"] is False, "failed draft replaced the previous incomplete receipt")
        need(runtime["complete"] is False and runtime["passed"] is False
             and "receipt_write_error" in runtime, "in-memory publication failure was hidden")
        expected_exit = 1
    result = {
        "case": kind, "passed": True, "nature": "real own-process signal; synthetic transport",
        "actual_entrypoint": "export.main with real argument parsing",
        "expected_process_exit": expected_exit,
        "scope": "Only finalization/CLI outcome tested; all 9 transport phases are explicit stubs.",
        "events": events, "caught_error": repr(caught) if caught else None,
        "runtime": {key: runtime.get(key) for key in
                    ("complete","passed","cancelled_signal","error","receipt_write_error")},
        "disk": {"bytes": len(disk_raw),"sha256": sha(disk_raw),
                 "complete": disk["complete"],"passed": disk["passed"],
                 "cancelled_signal": disk.get("cancelled_signal")},
        "actual_docker_processes": 0, "actual_remote_workers": 0,
        "real_media_read_or_exported": False, "sys_flags_optimize": sys.flags.optimize,
        "pythonoptimize": os.environ.get("PYTHONOPTIMIZE")}
    write_json(work/"case-result.json",result)
    return expected_exit

def run_terminal_process(kind, work):
    argv = [sys.executable,"-B",str(Path(__file__).resolve()),"--terminal-case",kind,
            "--case-work",str(work)]
    env = dict(os.environ,PYTHONOPTIMIZE="0")
    started = time.monotonic()
    proc = subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            start_new_session=True,env=env)
    row = {"case": kind, "nature": "real owned Python child", "argv": argv,
           "pid": proc.pid, "child_started": True, "child_reaped": False,
           "expected_exit": 0 if kind == "success" else 1, "emergency_cleanup": False}
    try:
        out,err = proc.communicate(timeout=30)
        row["exit_code"] = proc.wait(timeout=1)
        row["actual_wait_called"] = True
        row["child_reaped"] = True
    except BaseException:
        row["emergency_cleanup"] = True
        if proc.returncode is None:
            os.killpg(proc.pid,signal.SIGKILL)
        try:
            row["exit_code"] = proc.wait(timeout=1)
            row["child_reaped"] = True
        except BaseException as error:
            row["cleanup_error"] = repr(error)
        raise
    finally:
        for stream in (proc.stdout,proc.stderr):
            if stream is not None:
                stream.close()
    (work/"stdout.log").write_bytes(out)
    (work/"stderr.log").write_bytes(err)
    row["elapsed_seconds"] = time.monotonic()-started
    try:
        value = os.waitpid(proc.pid,os.WNOHANG)
    except ChildProcessError:
        row["waitpid_after_wait"] = "ECHILD"
    else:
        raise AssertionError("child was not already reaped: "+repr(value))
    need(row["exit_code"] == row["expected_exit"] and not row["emergency_cleanup"],
         "terminal fixture actual process result differs")
    case = json.loads((work/"case-result.json").read_bytes())
    need(case["passed"] is True, "terminal child did not qualify")
    row["case_result"] = identity(work/"case-result.json")
    row["observation"] = case
    row["passed"] = True
    return row

def real_client_case(e, name, work, eof):
    work.mkdir(mode=0o700)
    record = {"schema":"tb371fc-export-own-child-fixture-v1",
              "fixture_only":True,"complete":False,"passed":False,"commands":[]}
    runner = e.Runner(record,work)
    source = ("import os,time; os.write(2,b'before-EOF\\n'); os.close(1); os.close(2); time.sleep(60)"
              if eof else
              "import os,time; os.write(2,b'client-ready\\n'); time.sleep(60)")
    argv = [sys.executable,"-u","-c",source]
    owned = []
    real_popen = subprocess.Popen
    def capture(*args,**kwargs):
        proc = real_popen(*args,**kwargs)
        owned.append(proc)
        return proc
    caught = None
    emergency = []
    started = time.monotonic()
    try:
        with mock.patch.object(e.subprocess,"Popen",capture):
            try:
                runner.run(name,argv,timeout=0.3)
            except BaseException as error:
                caught = error
    finally:
        for proc in owned:
            if proc.returncode is None:
                emergency.append(proc.pid)
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait(timeout=1)
    need(len(owned) == 1 and not emergency, "actual Runner left an owned child")
    need(isinstance(caught,ValueError) and "phase deadline" in str(caught),
         "real child did not fail at the intended phase timeout: "+repr(caught))
    row = record["commands"][0]
    need(row["child_started"] is True and row["child_reaped"] is True
         and row["exit_code"] == -signal.SIGTERM, "actual terminated child was not reaped")
    need(row["wait_calls"][-1]["returned_exit_code"] == -signal.SIGTERM,
         "no recorded actual Popen.wait result")
    need(row["signal_events"] == [{"signal":signal.SIGTERM,"result":"sent"}],
         "real timeout used unexpected cleanup signals")
    need(("before-EOF" if eof else "client-ready") in row["stderr"],
         "actual child did not reach its intended fixture boundary")
    try:
        value = os.waitpid(owned[0].pid,os.WNOHANG)
    except ChildProcessError:
        echild = True
    else:
        raise AssertionError("owned Runner child still waitable: "+repr(value))
    return {"case":name,"nature":"real owned Python child; no Docker/worker",
            "passed":True,"elapsed_seconds":time.monotonic()-started,"error":repr(caught),
            "row":row,"waitpid_after_wait":"ECHILD" if echild else None,
            "emergency_cleanup_pids":emergency,"remaining_owned_pids":[]}

class FakeProcess:
    def __init__(self, already, communicate_error=False):
        self.pid = 99999991
        self.returncode = 0 if already else None
        self.stdout = io.BytesIO()
        self.stderr = io.BytesIO()
        self.wait_timeouts = []
        self.communicate_timeouts = []
        self.already = already
        self.communicate_error = communicate_error
    def wait(self,timeout=None):
        self.wait_timeouts.append(timeout)
        if self.already:
            return self.returncode
        raise subprocess.TimeoutExpired(["explicit-fake-client"],timeout)
    def communicate(self,timeout=None):
        self.communicate_timeouts.append(timeout)
        if self.already:
            raise OSError(errno.EIO,"fixture: communication failed after child was reaped")
        raise subprocess.TimeoutExpired(["explicit-fake-client"],timeout)

def fake_client_case(e, kind, remote):
    already = kind == "already-reaped"
    proc = FakeProcess(already)
    runner = e.Runner({"commands":[]})
    row = {"child_started":True,"child_reaped":False,"exit_code":None} if not remote else {}
    signals = []
    def no_actual_signal(pid,number):
        signals.append({"pid":pid,"signal":number})
    with mock.patch.object(e.os,"killpg",no_actual_signal):
        if remote:
            with mock.patch.object(e.subprocess,"Popen",return_value=proc) as factory:
                runner.remote_stop("never-executed-fake-container",
                                   {"pid":1234,"starttime_ticks":5678},row)
                need(factory.call_count == 1,"unexpected fake direct-client spawn count")
            child = row["remote_cleanup"]
            need("remote_cleanup_error" in row and proc.communicate_timeouts == [15],
                 "remote direct-client error was hidden")
            need(proc.stdout.closed and proc.stderr.closed,"fake direct-client streams remain open")
            expected_waits = [1]
        else:
            runner._finish_client(proc,row)
            child = row
            expected_waits = [1] if already else [10,1]
    need(proc.wait_timeouts == expected_waits,"bounded fake wait sequence differs")
    if already:
        need(not signals and child["child_reaped"] is True and child["exit_code"] == 0,
             "already-reaped client was signalled or misrecorded")
        need(child["signal_events"][0]["result"] == "skipped-already-reaped",
             "missing numeric-PGID skip evidence")
    else:
        expected_signals = [signal.SIGKILL] if remote else [signal.SIGTERM,signal.SIGKILL]
        need([row["signal"] for row in signals] == expected_signals,
             "fake unreaped client signal sequence differs")
        need(child["child_reaped"] is False and child["exit_code"] is None
             and "cleanup_error" in child,"unreaped fake client was falsely marked reaped")
    return {"case":("remote-stop-" if remote else "finish-client-")+kind,
            "nature":"explicit fake Popen state; no process or signal actually created",
            "passed":True,"row":row,"wait_timeouts":proc.wait_timeouts,
            "communicate_timeouts":proc.communicate_timeouts,
            "simulated_signals":signals,"actual_children_created":0}

def suite():
    e = load_export()
    need(not WORK.exists(),"fresh test work required; failed attempts cannot be reused")
    WORK.mkdir(mode=0o700)
    (WORK/"terminal").mkdir()
    record = {"schema":"tb371fc-hwen-export-lifecycle-selfcheck-v1",
        "complete":False,"passed":False,"argv":sys.argv,
        "sys_flags_optimize":sys.flags.optimize,"pythonoptimize":os.environ.get("PYTHONOPTIMIZE"),
        "source_before":identity(SOURCE),"test_source":identity(Path(__file__)),
        "scope":{"docker_executed":False,"remote_worker_executed":False,
                 "real_media_read_or_exported":False,"full_transport_tested":False,
                 "terminal_transport_is_explicit_stub":True},
        "cases":[],"remaining_owned_pids":[]}
    started = time.monotonic()
    try:
        for name in ("cancel","cancel-enospc","success"):
            record["cases"].append(run_terminal_process(name,WORK/"terminal"/name))
        for name,eof in (("real-client-timeout",False),("real-client-eof-timeout",True)):
            record["cases"].append(real_client_case(e,name,WORK/name,eof))
        for remote in (False,True):
            for name in ("never-reaped","already-reaped"):
                record["cases"].append(fake_client_case(e,name,remote))
        record["source_after"] = identity(SOURCE)
        record["test_source_after"] = identity(Path(__file__))
        need(record["source_after"] == record["source_before"],"export source changed")
        need(record["test_source_after"] == record["test_source"],"test source changed")
        need(len(record["cases"]) == 9 and all(row["passed"] for row in record["cases"]),
             "nine exact limited cases required")
        record.update(complete=True,passed=True,checks=9,
                      actual_owned_children=5,explicit_fake_cases=4,
                      actual_child_expected_exits=[1,1,0,-15,-15],
                      all_actual_children_waited_reaped=True)
    except BaseException as error:
        record.update(complete=True,passed=False,error=repr(error),traceback=traceback.format_exc())
    finally:
        record["elapsed_seconds"] = time.monotonic()-started
        write_json(WORK/"result.json",record)
    print(json.dumps({"passed":record["passed"],"result":identity(WORK/"result.json"),
                      "checks":record.get("checks"),"error":record.get("error")}),flush=True)
    return 0 if record["passed"] else 1

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terminal-case",choices=("cancel","cancel-enospc","success"))
    parser.add_argument("--case-work",type=Path)
    args = parser.parse_args()
    if args.terminal_case:
        need(args.case_work is not None,"private terminal fixture work required")
        return terminal_case(args.terminal_case,args.case_work)
    return suite()

if __name__ == "__main__":
    raise SystemExit(main())
