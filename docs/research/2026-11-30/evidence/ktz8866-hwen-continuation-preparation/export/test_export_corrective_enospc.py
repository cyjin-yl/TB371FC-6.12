#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One corrective-draft ENOSPC case; no rerun of the prior nine cases."""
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
WORK = Path("/build-hwen-91bf/hwen-continuation-export-corrective-selfcheck-02")


ANCESTOR_TEST_SHA = "e4007ae3b791c3260463c0d3c27684a503094cd670333e9dd0e7bfc1c8ddfea8"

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

def corrective_case(work):
    kind = "corrective-enospc"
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
        if not path.name.startswith(".export-result.json.terminal-draft-"):
            return real_write(path, raw)
        events["terminal_draft_attempts"] += 1
        need(holder["runner"].record["fixture_only"], "only test-owned record may reach hook")
        candidate = json.loads(raw)
        if events["terminal_draft_attempts"] == 1:
            holder["before_draft"] = (destination/"export-result.json").read_bytes()
            need(candidate["complete"] is True and candidate["passed"] is True
                 and candidate["cancelled_signal"] is None,
                 "first private draft must contain the completed success candidate")
            real_write(path, raw)
            need(path.read_bytes() == raw, "first successful draft bytes differ after fsync")
            events["first_success_draft_write_fsync_completed"] = True
            events["first_draft"] = identity(path)
            events["first_draft_complete"] = candidate["complete"]
            events["first_draft_passed"] = candidate["passed"]
            need(signal.SIGTERM in signal.pthread_sigmask(signal.SIG_BLOCK, set()),
                 "actual signal must be sent inside blocked finalization window")
            os.kill(os.getpid(), signal.SIGTERM)
            events["real_sigterm_sent"] += 1
            events["signal_sent_after_first_draft_fsync"] = True
            return
        need(events["terminal_draft_attempts"] == 2, "unexpected extra terminal draft")
        need(candidate["complete"] is False and candidate["passed"] is False
             and candidate["cancelled_signal"] == signal.SIGTERM,
             "second corrective draft must already reflect actual pending SIGTERM")
        events["corrective_draft_complete"] = candidate["complete"]
        events["corrective_draft_passed"] = candidate["passed"]
        events["corrective_draft_cancelled_signal"] = candidate["cancelled_signal"]
        events["corrective_draft_identity"] = {"bytes":len(raw),"sha256":sha(raw)}
        events["injected_enospc"] = True
        raise OSError(errno.ENOSPC, "fixture: corrective terminal draft storage exhausted")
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
    disk_raw = (destination/"export-result.json").read_bytes()
    disk = json.loads(disk_raw)
    need(isinstance(caught,ValueError), "corrective draft ENOSPC must fail actual CLI entrypoint")
    need(events["real_sigterm_sent"] == 1
         and events["first_success_draft_write_fsync_completed"] is True
         and events["signal_sent_after_first_draft_fsync"] is True
         and events["terminal_draft_attempts"] == 2
         and events["terminal_atomic_publishes"] == 0
         and events["injected_enospc"] is True,
         "corrective draft finalization sequence differs")
    need(events["first_draft_complete"] is True and events["first_draft_passed"] is True
         and events["corrective_draft_complete"] is False and events["corrective_draft_passed"] is False
         and events["corrective_draft_cancelled_signal"] == signal.SIGTERM,
         "success-to-failure candidate transition was not observed")
    need(disk_raw == holder["before_draft"] and disk["complete"] is False and disk["passed"] is False,
         "corrective draft failure replaced the original incomplete receipt")
    need(runtime["complete"] is False and runtime["passed"] is False
         and runtime["cancelled_signal"] == signal.SIGTERM
         and "receipt_write_error" in runtime,
         "actual pending signal or corrective publication error was hidden")
    need(not (destination/".export-result.json.terminal-draft-02").exists(),
         "injected ENOSPC unexpectedly created a corrective draft")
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

def suite():
    e = load_export()
    need(not WORK.exists(),"fresh corrective-only work required")
    WORK.mkdir(mode=0o700)
    record = {"schema":"tb371fc-hwen-export-corrective-write-selfcheck-v1",
        "complete":False,"passed":False,"argv":sys.argv,
        "sys_flags_optimize":sys.flags.optimize,"pythonoptimize":os.environ.get("PYTHONOPTIMIZE"),
        "source_before":identity(SOURCE),"test_source":identity(Path(__file__)),
        "ancestor_test":identity(Path(__file__).with_name("test_export_lifecycle.py")),
        "scope":{"prior_nine_cases_rerun":False,"docker_executed":False,
                 "remote_worker_executed":False,"real_media_read_or_exported":False,
                 "full_transport_tested":False,"terminal_transport_is_explicit_stub":True},
        "remaining_owned_pids":[]}
    need(record["ancestor_test"]["sha256"] == ANCESTOR_TEST_SHA,"frozen earlier test changed")
    started = time.monotonic()
    proc = None
    row = {"child_started":False,"child_reaped":False,"exit_code":None,
           "expected_exit":1,"emergency_cleanup":False}
    record["execution"] = row
    try:
        argv=[sys.executable,"-B",str(Path(__file__).resolve()),"--child"]
        row["argv"]=argv
        proc=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              start_new_session=True,env=dict(os.environ,PYTHONOPTIMIZE="0"))
        row.update(child_started=True,pid=proc.pid)
        out,err=proc.communicate(timeout=30)
        row["exit_code"]=proc.wait(timeout=1)
        row.update(child_reaped=True,actual_wait_called=True)
        (WORK/"stdout.log").write_bytes(out)
        (WORK/"stderr.log").write_bytes(err)
        try:
            value=os.waitpid(proc.pid,os.WNOHANG)
        except ChildProcessError:
            row["waitpid_after_wait"]="ECHILD"
        else:
            raise AssertionError("owned child remained waitable: "+repr(value))
        need(row["exit_code"]==1,"corrective failure must have actual child exit 1")
        child_path=WORK/"case"/"case-result.json"
        child=json.loads(child_path.read_bytes())
        need(child["passed"] is True,"corrective-only child did not qualify")
        record["case_result"]=identity(child_path)
        record["observation"]=child
        record["source_after"]=identity(SOURCE)
        record["test_source_after"]=identity(Path(__file__))
        record["ancestor_test_after"]=identity(Path(__file__).with_name("test_export_lifecycle.py"))
        need(record["source_before"]==record["source_after"]
             and record["test_source"]==record["test_source_after"]
             and record["ancestor_test"]==record["ancestor_test_after"],
             "production, current test or earlier frozen test changed")
        record.update(complete=True,passed=True,checks=1,
                      actual_owned_children=1,all_actual_children_waited_reaped=True)
    except BaseException as error:
        record.update(complete=True,passed=False,error=repr(error),traceback=traceback.format_exc())
        if proc is not None and proc.returncode is None:
            row["emergency_cleanup"]=True
            os.killpg(proc.pid,signal.SIGKILL)
            try:row["exit_code"]=proc.wait(timeout=1);row["child_reaped"]=True
            except BaseException as cleanup:row["cleanup_error"]=repr(cleanup)
    finally:
        if proc is not None:
            for stream in (proc.stdout,proc.stderr):
                if stream is not None:stream.close()
            if proc.returncode is None:record["remaining_owned_pids"].append(proc.pid)
        record["elapsed_seconds"]=time.monotonic()-started
        write_json(WORK/"result.json",record)
    print(json.dumps({"passed":record["passed"],"result":identity(WORK/"result.json"),
                      "error":record.get("error")}),flush=True)
    return 0 if record["passed"] else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child",action="store_true")
    args=parser.parse_args()
    if args.child:
        return corrective_case(WORK/"case")
    return suite()

if __name__ == "__main__":
    raise SystemExit(main())
