#!/usr/bin/env python3
"""Second bounded FD fixture with startup deadlines; original attempt retained."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import resource
import signal
import stat
import subprocess
import sys
import time
import traceback

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
WORK = Path("/build-hwen-91bf/hwen-owned-tree-fd-selfcheck-02")
CASES = (("sequential_churn_rlimit64", 150, 129),
         ("exit_is_not_reap_and_live_adoption", 120, 2),
         ("missing_handle_and_invalid_fd", 60, 0),
         ("scan_error_signal_and_final_close", 120, 1))
PINS = {
    "owned_tree.py": (13904, "5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"),
    "owned-tree-c704.txt": (7258, "6f1d56385f0022e77e40e4ec6568c4c94ed74b63567a10785888d08404c8ab9d"),
    "owned-tree.diff": (12209, "f8931d4d0b323e2ce9136c8c484ad7a4e1debb219115b753d2b4081e030fecd5"),
    "prepared-source01.json": (1594, "3fa471a5835d9d6a25dba8003e11a135720f1c9b2f8e8abf315e6e845e9c5593"),
    "test_owned_tree_fd.py": (20986, "fe63ea4606fa6647a1cef1c8d458542ff63bae3ff169553ffe81de3e58fdab9f"),
    "run_tests.py": (15651, "0ae5a5edc57a63cfde3428404521f5cdf002068549ae3bfb0336be983b8f29bb"),
    "prepared-tests01.json": (5672, "f891f59ebff8e9a39314d5877ca64fa7cd2022cea42d98ae5fa14f088b8ee0f6"),
    "test_owned_tree_fd02.py": (26505, "bda301fb7f214781cb1b4f40a13496c53a9220ee3237ac4e2c38aed5be199015"),
}
TOTAL_SECONDS = 480
TOTAL_RESERVE_SECONDS = 30
LOG_LIMIT = 65536
cancelled = None
sealed = False

def require(ok, message):
    if not ok:
        raise ValueError(message)

def signal_handler(number, frame):
    global cancelled
    if not sealed:
        cancelled = number

def stamp(path):
    value = path.lstat()
    return {key: getattr(value, key) for key in
            ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")}

def identity(path, wanted=None):
    path = Path(path)
    before = stamp(path)
    require(path.resolve(strict=True) == path and stat.S_ISREG(before["st_mode"]),
            "canonical ordinary small source required")
    require(0 < before["st_size"] <= 1048576, "small source or receipt limit")
    raw = path.read_bytes()
    require(stamp(path) == before and len(raw) == before["st_size"],
            "small file changed while reading")
    digest = hashlib.sha256(raw).hexdigest()
    if wanted is not None:
        require((len(raw), digest) == wanted, "frozen source pin differs: " + str(path))
    return {"path": str(path), "bytes": len(raw), "sha256": digest, "stat": before}

def echild(pid):
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        return True
    return False

def load_supervisor():
    # The supervisor uses the original audited class, independently of the
    # retirement implementation under test. At most 136 case children exist
    # over the entire run, and its unchanged soft limit must be at least 256.
    # This is lifecycle supervision, not an extra legacy-comparison test.
    spec = importlib.util.spec_from_file_location("fd_fixture_helpers", ROOT / "owned_tree.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    namespace = dict(module.__dict__)
    text = (ROOT / "owned-tree-c704.txt").read_text()
    exec(compile(text, str(ROOT / "owned-tree-c704.txt"), "exec"), namespace)
    return namespace["OwnedTree"]

def checkpoint(record):
    raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
    path = WORK / ("checkpoint-%d.json" % time.monotonic_ns())
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(path, WORK / "execution-checkpoint.json")

def log_bytes():
    return sum(path.stat().st_size for path in WORK.glob("*/case.log"))

def check(deadline):
    require(cancelled is None, "fixture supervisor received cancellation")
    require(time.monotonic() < deadline, "fixture bounded runtime expired")
    require(log_bytes() <= LOG_LIMIT, "fixture aggregate log byte bound exceeded")

def cleanup(tree, proc, row):
    row["forced_cleanup"] = True
    errors = row.setdefault("cleanup_errors", [])
    for number, seconds in ((signal.SIGTERM, 2), (signal.SIGKILL, 1)):
        sent = set()
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                tree.signal_current(number, sent)
                tree.reap_adopted()
                if not tree.root_reaped and tree.root_waitable():
                    tree.wait_root(proc, min(.2, max(.001, end-time.monotonic())))
                remaining = tree.scan()
                if tree.root_reaped and not remaining:
                    return
            except BaseException as error:
                errors.append(repr(error))
                break
            time.sleep(.01)
    if not tree.root_reaped:
        try:
            tree.wait_root(proc, 1)
        except BaseException as error:
            errors.append(repr(error))

def close_supervisor(tree, row):
    try:
        tree.close()
    except BaseException as error:
        row.setdefault("cleanup_errors", []).append("supervisor close: " + repr(error))
        # Do not let a failed diagnostic /proc scan bypass release of the
        # supervisor's own descriptors. No reap or recovery claim follows.
        for key, fd in list(tree.handles.items()):
            tree.handles.pop(key, None)
            try:
                os.close(fd)
            except OSError as close_error:
                row["cleanup_errors"].append("supervisor fd close: " + repr(close_error))

def run_case(kind, seconds, descendants, record, Supervisor, run_deadline):
    directory = WORK / kind
    directory.mkdir(mode=0o700)
    row = {"case": kind, "expected_exit_code": 0, "passed": False,
           "forced_cleanup": False, "cleanup_errors": [],
           "stage_budget_seconds": seconds,
           "planned_fixture_descendants": descendants}
    record["cases"].append(row)
    record["case_count"] = len(record["cases"])
    tree, proc = Supervisor(), None
    started = time.monotonic()
    stage_deadline = min(run_deadline, started + seconds)
    row.update(case_deadline_monotonic=stage_deadline,
               global_work_deadline_monotonic=run_deadline,
               case_cleanup_reserve_seconds=10)
    with (directory / "case.log").open("xb") as log:
        tree.enable()
        try:
            row["controller_popen_started_monotonic"] = time.monotonic()
            proc = subprocess.Popen(
                [sys.executable, "-B", str(ROOT / "test_owned_tree_fd02.py"),
                 "--case", kind, "--output", str(directory),
                 "--case-deadline", repr(stage_deadline),
                 "--global-deadline", repr(run_deadline)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True, env={**os.environ, "PYTHONOPTIMIZE": "0"})
            # All post-Popen operations, including the first checkpoint,
            # are inside this exact child's cleanup ownership.
            row.update(pid=proc.pid, argv=proc.args, process_started=True,
                       controller_popen_returned_monotonic=time.monotonic())
            tree.attach(proc)
            checkpoint(record)
            peak = 1
            while True:
                check(stage_deadline)
                rows = tree.scan()
                peak = max(peak, 1 + len(rows))
                require(peak <= 4, "more than four related concurrent processes observed")
                tree.reap_adopted()
                if tree.root_waitable():
                    require(tree.wait_root(proc, 1), "bounded controller wait failed")
                    require(proc.returncode == 0, "case controller returned failure")
                    require(not tree.scan(), "case controller exited with owned descendants")
                    break
                time.sleep(.05)
            row["observed_maximum_related_processes_including_supervisor"] = peak
        except BaseException:
            row["error"] = traceback.format_exc()
        finally:
            if proc is not None:
                try:
                    remaining = tree.scan()
                except BaseException as error:
                    row["cleanup_errors"].append("final scan: " + repr(error))
                    remaining = None
                if not tree.root_reaped or remaining != []:
                    cleanup(tree, proc, row)
                try:
                    row["process_tree"] = tree.evidence()
                except BaseException as error:
                    row["cleanup_errors"].append("final evidence: " + repr(error))
                row.update(exit_code=proc.returncode,
                           actually_waited_and_reaped=tree.root_reaped,
                           already_reaped_ECHILD=echild(proc.pid) if tree.root_reaped else False)
            close_supervisor(tree, row)
    row["elapsed_seconds"] = time.monotonic() - started
    row["log"] = identity(directory / "case.log") if (directory / "case.log").stat().st_size else {
        "path": str(directory / "case.log"), "bytes": 0,
        "sha256": hashlib.sha256(b"").hexdigest(), "stat": stamp(directory / "case.log")}
    require("error" not in row and not row["forced_cleanup"] and not row["cleanup_errors"],
            "case failed or required emergency cleanup: " + kind)
    require(row.get("actually_waited_and_reaped") is True and row["exit_code"] == 0
            and row["already_reaped_ECHILD"] is True
            and row["process_tree"]["remaining_owned"] == [],
            "case controller process proof incomplete")
    result_path = directory / "result.json"
    row["result_identity"] = identity(result_path)
    value = json.loads(result_path.read_bytes())
    require(identity(result_path) == row["result_identity"], "case result changed")
    require(value.get("schema") == "tb371fc-owned-tree-fd-case-v2"
            and value.get("case") == kind and value.get("passed") is True
            and value.get("optimize") == 0 and value.get("build_or_media_executed") is False
            and value.get("component_sha256") == PINS["owned_tree.py"][1],
            "case result contract differs")
    require(value["evidence"]["fixture_descendants_created"] == descendants,
            "planned child count changed")
    progress = value["progress"]
    require(progress["case_deadline_monotonic"] == stage_deadline
            and progress["global_work_deadline_monotonic"] == run_deadline
            and progress["cleanup_reserve_seconds"] == 10
            and progress["unacknowledged_leaf_state_inferred"] is False,
            "case deadline/progress contract differs")
    if kind == "sequential_churn_rlimit64":
        require(progress["observed_leaf_start_acks"] == 128
                and progress["observed_leaf_reap_acks"] == 128,
                "complete observed leaf ACK cohort differs")
    require(all(item["actually_waited_and_reaped"] is True
                and item["already_reaped_ECHILD"] is True
                and item["emergency_signal"] is False and item["errors"] == []
                for item in value["fixture_cleanup"]), "inner fixture cleanup proof incomplete")
    row["passed"] = True
    row["case_evidence"] = value
    checkpoint(record)

def publish(record, started):
    global sealed, cancelled
    blocked = {signal.SIGTERM, signal.SIGINT}
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, blocked)
    try:
        for index in range(3):
            pending = signal.sigpending() & blocked
            if pending and cancelled is None:
                cancelled = min(pending)
            if cancelled is not None or time.monotonic()-started >= TOTAL_SECONDS:
                record["passed"] = False
                record["complete"] = False
                record.setdefault("error", "late cancellation or total time limit")
            record["cancelled_signal"] = cancelled
            record["elapsed_seconds"] = time.monotonic()-started
            raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
            draft = WORK / ("terminal-private-%d.json" % index)
            with draft.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            pending = signal.sigpending() & blocked
            new_cancel = min(pending) if pending and cancelled is None else cancelled
            became_failed = record["passed"] and time.monotonic()-started >= TOTAL_SECONDS
            if new_cancel != cancelled or became_failed:
                cancelled = new_cancel
                continue
            require(not os.path.lexists(WORK / "result.json"), "terminal already exists")
            os.replace(draft, WORK / "result.json")
            sealed = True
            return
        raise RuntimeError("terminal state did not stabilize")
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True)
    args = parser.parse_args()
    require(Path(args.work) == WORK, "fixed fresh selfcheck output required")
    require(sys.flags.optimize == 0 and os.environ.get("PYTHONOPTIMIZE") == "0",
            "explicit unoptimized fixture supervisor required")
    require(not os.path.lexists(WORK) and WORK.parent.resolve(strict=True) == WORK.parent,
            "preserve any prior selfcheck attempt")
    unchanged_limit = resource.getrlimit(resource.RLIMIT_NOFILE)
    require(unchanged_limit[0] == resource.RLIM_INFINITY or unchanged_limit[0] >= 256,
            "unchanged supervisor descriptor allowance must cover at most 136 children")
    before = {name: identity(ROOT / name, wanted) for name, wanted in PINS.items()}
    before["run_tests02.py"] = identity(Path(__file__).resolve())
    Supervisor = load_supervisor()
    WORK.mkdir(mode=0o700)
    started = time.monotonic()
    record = {"schema": "tb371fc-owned-tree-fd-selfcheck-v2", "complete": False,
              "passed": False, "tests_executed": False,
              "expected_case_count": 4, "case_count": 0,
              "preserved_failed_attempt": "/build-hwen-91bf/hwen-owned-tree-fd-selfcheck-01",
              "global_cleanup_and_terminal_reserve_seconds": TOTAL_RESERVE_SECONDS,
              "total_budget_seconds": TOTAL_SECONDS, "log_limit_bytes": LOG_LIMIT,
              "planned_case_child_count": 136, "planned_maximum_related_processes": 4,
              "supervisor_rlimit_unchanged": list(unchanged_limit),
              "source_before": before, "cases": [],
              "kernel_media_or_export_executed": False,
              "whole_wrapper_scan_failure_recovery_tested": False}
    old_handlers = {}
    for number in (signal.SIGTERM, signal.SIGINT):
        old_handlers[number] = signal.signal(number, signal_handler)
    try:
        checkpoint(record)
        # Preserve thirty seconds for bounded owned cleanup and terminal evidence.
        for kind, seconds, descendants in CASES:
            check(started + TOTAL_SECONDS - TOTAL_RESERVE_SECONDS)
            record["tests_executed"] = True
            run_case(kind, seconds, descendants, record, Supervisor,
                     started + TOTAL_SECONDS - TOTAL_RESERVE_SECONDS)
        check(started + TOTAL_SECONDS - TOTAL_RESERVE_SECONDS)
        record["source_after"] = {name: identity(Path(row["path"]))
                                  for name, row in before.items()}
        require(record["source_after"] == before, "frozen source changed")
        require(resource.getrlimit(resource.RLIMIT_NOFILE) == unchanged_limit,
                "supervisor resource limit changed")
        record["actual_case_child_count"] = len(record["cases"]) + sum(
            row["case_evidence"]["evidence"]["fixture_descendants_created"]
            for row in record["cases"])
        require(record["actual_case_child_count"] == 136, "actual planned cohort differs")
        record["log_bytes"] = log_bytes()
        record["passed"] = True
        record["complete"] = True
    except BaseException:
        record["error"] = traceback.format_exc()
        record["source_after"] = {}
        for name, row in before.items():
            try:
                record["source_after"][name] = identity(Path(row["path"]))
            except BaseException as error:
                record["source_after"][name] = {"error": repr(error)}
    finally:
        try:
            publish(record, started)
        finally:
            for number, handler in old_handlers.items():
                signal.signal(number, handler)
    raw = (WORK / "result.json").read_bytes()
    print(json.dumps({"passed": record["passed"], "complete": record["complete"],
                      "case_count": len(record["cases"]), "bytes": len(raw),
                      "sha256": hashlib.sha256(raw).hexdigest(),
                      "output": str(WORK / "result.json")}), flush=True)
    return 0 if sealed and record["complete"] and record["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())

