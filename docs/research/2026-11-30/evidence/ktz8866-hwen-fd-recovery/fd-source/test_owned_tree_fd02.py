#!/usr/bin/env python3
"""Four isolated pidfd cases with bounded startup readiness; no construction."""
from __future__ import annotations
import time
CONTROLLER_MODULE_ENTERED = time.monotonic()
import argparse
import contextlib
import errno
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import resource
import select
import signal
import subprocess
import sys
import traceback
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
MODULE_SHA = "5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"
CASES = ("sequential_churn_rlimit64", "exit_is_not_reap_and_live_adoption",
         "missing_handle_and_invalid_fd", "scan_error_signal_and_final_close")
CASE_SECONDS = dict(zip(CASES, (150, 120, 60, 120)))
GLOBAL_WORK_SECONDS = 450
CLEANUP_RESERVE_SECONDS = 10
CASE_DEADLINE = GLOBAL_DEADLINE = None
CLEANUP = []
SPAWNED = []
PROGRESS = {"current_operation": "module-import", "current_ipc_phase": None,
            "observed_leaf_start_acks": 0, "observed_leaf_reap_acks": 0,
            "helper_ready": None, "unacknowledged_leaf_state_inferred": False}

def require(ok, message):
    if not ok:
        raise AssertionError(message)

def load_component():
    path = ROOT / "owned_tree.py"
    raw = path.read_bytes()
    require(len(raw) == 13904 and hashlib.sha256(raw).hexdigest() == MODULE_SHA,
            "reviewed component bytes differ")
    spec = importlib.util.spec_from_file_location("tested_owned_tree", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

m = load_component()

def fd_count():
    return len(list(Path("/proc/self/fd").iterdir()))

def echild(pid):
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        return True
    return False

def no_children():
    try:
        pid, status = os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        return True
    raise AssertionError("unexpected remaining child or unaccounted reap: %r" % ((pid, status),))

def work_deadline(timeout=None):
    require(CASE_DEADLINE is not None and GLOBAL_DEADLINE is not None,
            "validated case/global deadline required")
    end = min(CASE_DEADLINE, GLOBAL_DEADLINE) - CLEANUP_RESERVE_SECONDS
    now = time.monotonic()
    if now >= end:
        raise TimeoutError("case work deadline reached; ten seconds reserved for cleanup")
    if timeout is not None:
        require(type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0,
                "finite positive local wait bound required")
        end = min(end, now + timeout)
    return end


def wait_until(fn, timeout=5):
    PROGRESS["current_operation"] = "wait-until:" + getattr(fn, "__name__", "condition")
    deadline = work_deadline(timeout)
    while time.monotonic() < deadline:
        if fn():
            return
        time.sleep(min(.002, max(0, deadline-time.monotonic())))
    raise TimeoutError("bounded fixture condition did not occur")

def invalid_fd(fd):
    try:
        os.fstat(fd)
    except OSError as error:
        require(error.errno == errno.EBADF, "different fstat failure")
        return True
    return False

class Reader:
    def __init__(self, proc):
        self.proc, self.buffer, self.total = proc, bytearray(), 0
    def line(self, phase, *, startup=False):
        PROGRESS.update(current_operation="IPC-read", current_ipc_phase=phase,
                        last_ipc_wait_started_monotonic=time.monotonic())
        # Only the first readiness response may consume the remaining work
        # budget. Ordinary messages retain five seconds, and every wait stops
        # ten seconds before the shared case/global deadline.
        deadline = work_deadline(None if startup else 5)
        PROGRESS["last_ipc_wait_deadline_monotonic"] = deadline
        poller = select.poll()
        poller.register(self.proc.stdout.fileno(), select.POLLIN | select.POLLHUP)
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("bounded IPC read: " + phase)
            if not poller.poll(max(1, int(min(.1, remaining) * 1000))):
                continue
            if time.monotonic() >= deadline:
                raise TimeoutError("bounded IPC read: " + phase)
            chunk = os.read(self.proc.stdout.fileno(), 4096)
            if not chunk:
                raise EOFError("owned fixture process closed IPC early: " + phase)
            self.total += len(chunk)
            require(self.total <= 65536, "small IPC byte budget")
            self.buffer.extend(chunk)
        raw, unused, rest = self.buffer.partition(b"\n")
        self.buffer = bytearray(rest)
        value = json.loads(raw)
        PROGRESS.update(last_ipc_message=value,
                        last_ipc_received_monotonic=time.monotonic())
        return value
    def send(self, text, phase):
        PROGRESS.update(current_operation="IPC-write", current_ipc_phase=phase,
                        last_ipc_send_monotonic=time.monotonic())
        work_deadline()
        self.proc.stdin.write(text.encode())
        self.proc.stdin.flush()


def helper_ready(reader, role):
    value = reader.line(role + ":ready", startup=True)
    require(type(value) is dict and value.get("ready") is True
            and value.get("import_complete") is True
            and value.get("pid") == reader.proc.pid,
            "helper ready identity differs")
    when = value.get("ready_monotonic")
    require(type(when) in (int, float) and math.isfinite(when) and when > 0,
            "helper ready timestamp differs")
    received = time.monotonic()
    require(when <= received, "helper readiness is in the future")
    PROGRESS["helper_ready"] = {"role": role, "pid": reader.proc.pid,
                                "reported_monotonic": when,
                                "received_monotonic": received}
    return value

@contextlib.contextmanager
def owned(script, role):
    tree, proc, lease = m.OwnedTree(), None, None
    tree.enable()
    try:
        work_deadline()
        PROGRESS.update(current_operation="helper-Popen", helper_role=role,
                        helper_popen_started_monotonic=time.monotonic())
        proc = subprocess.Popen([sys.executable, "-B", "-u", "-c", script],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True,
                                bufsize=0)
        PROGRESS.update(helper_popen_pid=proc.pid,
                        helper_popen_returned_monotonic=time.monotonic())
        # Independent test-only lease permits failure cleanup even when the
        # fault-injected class has already finalized its own handle.
        lease = os.pidfd_open(proc.pid, 0)
        SPAWNED.append({"pid": proc.pid, "kind": "actual Popen fixture root"})
        tree.attach(proc)
        yield tree, proc, Reader(proc)
    finally:
        cleanup = {"pid": proc.pid if proc is not None else None,
                   "emergency_signal": False, "errors": []}
        if proc is not None:
            if proc.returncode is None:
                cleanup["emergency_signal"] = True
                for number, timeout in ((signal.SIGTERM, 2), (signal.SIGKILL, 1)):
                    if proc.returncode is not None:
                        break
                    try:
                        signal.pidfd_send_signal(lease, number, None, 0)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        continue
                if proc.returncode is None:
                    cleanup["errors"].append("fixture root not reaped within TERM2/KILL1")
            cleanup.update(exit_code=proc.returncode,
                           actually_waited_and_reaped=proc.returncode is not None,
                           already_reaped_ECHILD=echild(proc.pid) if proc.returncode is not None else False)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
        try:
            if not tree._closed:
                tree.close()
            elif tree.enabled and no_children():
                # D deliberately makes class.close unable to prove liveness.
                # This explicit fixture-only restoration is not component proof.
                require(tree.libc.prctl(36, tree.old_subreaper, 0, 0, 0) == 0,
                        "fixture subreaper restore failed")
                tree.enabled = False
                cleanup["fixture_only_subreaper_restore"] = True
        except BaseException as error:
            cleanup["errors"].append(repr(error))
        finally:
            if lease is not None:
                os.close(lease)
            CLEANUP.append(cleanup)

BROKER = r'''
import json,os,signal,sys,time
def emit(value): print(json.dumps(value),flush=True)
emit({"ready":True,"import_complete":True,"pid":os.getpid(),"ready_monotonic":time.monotonic()})
def waited(pid,timeout):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  got,status=os.waitpid(pid,os.WNOHANG)
  if got:return os.waitstatus_to_exitcode(status)
  time.sleep(.002)
 raise TimeoutError("broker actual wait deadline")
pid=None;release=None;count=0
try:
 for line in sys.stdin.buffer:
  op=line.strip()
  if op==b"S":
   if pid is not None:raise ValueError("one active leaf only")
   gate_r,gate_w=os.pipe();ready_r,ready_w=os.pipe()
   pid=os.fork()
   if pid==0:
    os.close(gate_w);os.close(ready_r);os.setsid()
    os.write(ready_w,b"r");os.close(ready_w)
    os.read(gate_r,1);os.close(gate_r);os._exit(0)
   os.close(gate_r);os.close(ready_w)
   if os.read(ready_r,1)!=b"r":raise ValueError("leaf readiness")
   os.close(ready_r);release=gate_w;count+=1
   emit({"pid":pid,"pgid":os.getpgid(pid),"sid":os.getsid(pid),"count":count})
  elif op==b"R":
   if pid is None:raise ValueError("no leaf")
   current=pid;os.write(release,b"x");os.close(release);release=None
   code=waited(current,2);pid=None
   emit({"pid":current,"exit_code":code,"actual_waitpid":True})
  elif op==b"Q":
   if pid is not None:raise ValueError("cannot exit with live leaf")
   emit({"finished":True,"count":count});break
  else:raise ValueError("unknown IPC")
finally:
 if release is not None:os.close(release)
 if pid is not None:
  for number,seconds in ((signal.SIGTERM,2),(signal.SIGKILL,1)):
   try:os.kill(pid,number)
   except ProcessLookupError:pass
   try:waited(pid,seconds);pid=None;break
   except TimeoutError:pass
 if pid is not None:os._exit(4)
'''

ORPHAN = r'''
import json,os,signal,sys,time
ready_r,ready_w=os.pipe()
pid=os.fork()
if pid==0:
 os.close(ready_r);os.setsid();os.write(ready_w,b"r");os.close(ready_w)
 while True:signal.pause()
os.close(ready_w)
if os.read(ready_r,1)!=b"r":raise ValueError("leaf not ready")
os.close(ready_r)
print(json.dumps({"ready":True,"import_complete":True,"pid":os.getpid(),"ready_monotonic":time.monotonic(),"leaf":pid,"pgid":os.getpgid(pid),"sid":os.getsid(pid)}),flush=True)
if sys.stdin.buffer.readline().strip()!=b"X":raise ValueError("parent release")
os._exit(0)
'''

WAIT_FOR_SIGNAL = r'''
import json,os,signal,time
print(json.dumps({"ready":True,"import_complete":True,"pid":os.getpid(),"ready_monotonic":time.monotonic()}),flush=True)
while True:signal.pause()
'''

def successful_evidence(tree):
    proof = tree.evidence()
    counters = proof["pidfd_lifecycle"]
    require(proof["root_actually_reaped"] is True and not proof["remaining_owned"],
            "normal owned process proof incomplete")
    require(proof["open_owned_pidfd_count"] == 0
            and counters["owned_opened"] == counters["owned_closed"] == proof["historical_node_count"],
            "normal handle accounting")
    require(counters["retired_on_poll_exit"] + counters["retired_after_actual_wait"]
            == counters["owned_closed"] and counters["closed_at_finalization"] == 0,
            "normal final-close must not repair active handle accounting")
    require(not proof["pidfd_errors"] and not proof["scan_errors"], "normal proof contains lifecycle errors")
    return proof

def sequential_churn_rlimit64():
    original = resource.getrlimit(resource.RLIMIT_NOFILE)
    require(original[0] == resource.RLIM_INFINITY or original[0] >= 64, "isolated test limit too low")
    require(original[1] == resource.RLIM_INFINITY or original[1] >= 64, "hard limit too low")
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, original[1]))
    baseline = fd_count()
    peak, waits = baseline, []
    with owned(BROKER, "A-broker") as (tree, proc, reader):
        helper_ready(reader, "A-broker")
        for index in range(128):
            reader.send("S\n", "A:leaf-%d:start-request" % (index + 1))
            leaf = reader.line("A:leaf-%d:start-ack" % (index + 1))
            require(leaf["count"] == index + 1 and leaf["pgid"] == leaf["sid"] == leaf["pid"],
                    "actual independent leaf identity")
            PROGRESS["observed_leaf_start_acks"] += 1
            rows = tree.scan()
            row = next(r for r in rows if r["pid"] == leaf["pid"])
            key = tree.key(row)
            require(key in tree.handles, "live leaf must retain its handle")
            tree.retire_exited_handles()
            require(key in tree.handles and key not in tree.retired_exit_keys,
                    "live leaf retired early")
            peak = max(peak, fd_count())
            reader.send("R\n", "A:leaf-%d:release-request" % (index + 1))
            reaped = reader.line("A:leaf-%d:reap-ack" % (index + 1))
            require(reaped == {"pid": leaf["pid"], "exit_code": 0, "actual_waitpid": True},
                    "broker did not actually reap the leaf")
            PROGRESS["observed_leaf_reap_acks"] += 1
            waits.append(reaped)
            tree.scan()
            require(key not in tree.handles and key in tree.retired_exit_keys,
                    "exited leaf handle was not retired")
            require(tree.nodes[key]["actually_reaped_by_outer"] is False,
                    "pidfd retirement incorrectly became outer wait proof")
            require(len(tree.nodes) == index + 2, "historical node removed")
            peak = max(peak, fd_count())
            require(peak <= baseline + 10, "descriptor use grows with historical churn")
        reader.send("Q\n", "A:broker-finish-request")
        require(reader.line("A:broker-finish-ack") == {"finished": True, "count": 128},
                "broker final IPC")
        require(tree.wait_root(proc, 1) and proc.returncode == 0 and echild(proc.pid),
                "actual broker wait")
        proof = successful_evidence(tree)
        require(proof["historical_node_count"] == 129
                and proof["pidfd_lifecycle"]["peak_owned_handles"] <= 2,
                "live handle set did not stay bounded")
    require(no_children(), "churn descendants remained")
    return {"rlimit_changed_only_in_isolated_controller": True,
            "original_nofile": list(original), "isolated_soft_nofile": 64,
            "sequential_fork_leaves": 128, "maximum_simultaneous_owned_descendants": 2,
            "fd_count_baseline": baseline, "fd_count_peak": peak,
            "actual_broker_waitpid_events": waits, "process_tree": proof,
            "fixture_descendants_created": 129}

def exit_is_not_reap_and_live_adoption():
    with owned(ORPHAN, "B-orphan-parent") as (tree, proc, reader):
        info = helper_ready(reader, "B-orphan-parent")
        require(info["pgid"] == info["sid"] == info["leaf"], "leaf session")
        rows = tree.scan()
        root_row = next(r for r in rows if r["pid"] == proc.pid)
        leaf_row = next(r for r in rows if r["pid"] == info["leaf"])
        root_key, leaf_key = tree.key(root_row), tree.key(leaf_row)
        tree.retire_exited_handles()
        require(root_key in tree.handles and leaf_key in tree.handles, "live pidfd retired")
        reader.send("X\n", "B:parent-exit-request")
        wait_until(tree.root_waitable)
        tree.retire_exited_handles()
        require(root_key not in tree.handles and root_key in tree.retired_exit_keys,
                "waitable root handle not retired")
        require(not tree.root_reaped and proc.returncode is None
                and tree.nodes[root_key]["actually_reaped_by_outer"] is False,
                "readiness was incorrectly recorded as reap")
        stale = dict(root_row, state="R")
        with mock.patch.object(tree, "scan", return_value=[stale]), \
             mock.patch.object(m.signal, "pidfd_send_signal",
                               side_effect=AssertionError("retired stale row must not signal")) as signals:
            tree.signal_current(signal.SIGTERM, set())
            require(signals.call_count == 0, "stale retired row signalled")
        rows = tree.scan()
        current_leaf = next(r for r in rows if r["pid"] == info["leaf"])
        require(current_leaf["ppid"] == os.getpid() and leaf_key in tree.handles,
                "live independent leaf did not remain pinned after adoption")
        require(tree.wait_root(proc, 1) and proc.returncode == 0 and echild(proc.pid),
                "root actual Popen.wait")
        tree.signal_current(signal.SIGTERM, set())
        def reaped_leaf():
            tree.reap_adopted()
            return any(event["pid"] == info["leaf"] for event in tree.reaps)
        wait_until(reaped_leaf)
        require(tree.reaps == [{"pid": info["leaf"], "starttime_ticks": leaf_key[1],
                               "called": "os.waitpid(WNOHANG)", "exit_code": -signal.SIGTERM}],
                "adopted actual wait proof")
        proof = successful_evidence(tree)
        require(len(proof["signals"]) == 1 and proof["signals"][0]["pid"] == info["leaf"],
                "only pinned live leaf should be signalled")
    require(no_children(), "adoption descendants remained")
    return {"readiness_before_wait_did_not_claim_reap": True,
            "stale_retired_row_signal_calls": 0, "process_tree": proof,
            "fixture_descendants_created": 2}

def missing_handle_and_invalid_fd():
    # These are explicit fake ownership rows. No child is created or signalled.
    row = dict(m.process_info(os.getpid()), state="R")
    key = m.OwnedTree.key(row)
    tree = m.OwnedTree()
    tree.nodes[key] = {"identity": row, "ownership_evidence": "explicit-fake-negative-row",
                       "actually_reaped_by_outer": False}
    with mock.patch.object(tree, "scan", return_value=[row]), \
         mock.patch.object(m.signal, "pidfd_send_signal",
                           side_effect=AssertionError("no handle must not signal")) as calls:
        try:
            tree.signal_current(signal.SIGTERM, set())
        except ValueError:
            pass
        else:
            raise AssertionError("missing unretired handle accepted")
        require(calls.call_count == 0, "fallback numeric or pidfd signal unexpectedly attempted")
    fd = os.pidfd_open(os.getpid(), 0)
    tree.handles[key] = fd
    os.close(fd)
    # Nothing opens a descriptor between close and poll/fstat/removal. Remove
    # the invalid number before any later scan could allocate and reuse it.
    try:
        try:
            tree.retire_exited_handles()
        except OSError as error:
            require(error.errno == errno.EBADF, "POLLNVAL did not fail with EBADF")
        else:
            raise AssertionError("invalid pidfd accepted as exit")
        require(invalid_fd(fd) and key not in tree.retired_exit_keys
                and tree.nodes[key]["actually_reaped_by_outer"] is False,
                "invalid descriptor invented exit or reap")
    finally:
        tree.handles.pop(key, None)
    with mock.patch.object(m, "process_snapshot", return_value={}):
        tree.close()
    require(no_children(), "fake negative case created a child")
    return {"fake_ownership_only": True, "actual_small_pidfd_closed": True,
            "invalid_number_removed_before_any_new_fd": True,
            "signal_calls": 0, "reap_claimed": False,
            "fixture_descendants_created": 0}

def scan_error_signal_and_final_close():
    with owned(WAIT_FOR_SIGNAL, "D-signal-root") as (tree, proc, reader):
        helper_ready(reader, "D-signal-root")
        key = next(iter(tree.handles));fd = tree.handles[key]
        fault = OSError(errno.EMFILE, "controlled fixture scan failure")
        with mock.patch.object(tree, "scan", side_effect=fault):
            try:
                tree.signal_current(signal.SIGTERM, set())
            except OSError as error:
                require(error.errno == errno.EMFILE, "original scan error not retained")
            else:
                raise AssertionError("scan failure became cleanup success")
            wait_until(tree.root_waitable)
            require(proc.returncode is None and not tree.root_reaped,
                    "fixture readiness unexpectedly reaped root")
            try:
                tree.close()
            except OSError as error:
                require(error.errno == errno.EMFILE, "close must retain scan failure")
            else:
                raise AssertionError("close swallowed injected scan failure")
            require(invalid_fd(fd) and not tree.handles and tree._closed,
                    "scan failure bypassed final descriptor close")
        require(len(tree.signals) == 1 and tree.signals[0]["pid"] == proc.pid
                and tree.signals[0].get("existing_pin_after_scan_error") is True,
                "best-effort signal was not through the existing exact pidfd")
        require(not tree.root_reaped and tree.nodes[key]["actually_reaped_by_outer"] is False,
                "final-close must not invent an actual wait")
        # The class rethrows scan errors. This explicit fixture wait does not
        # claim c704 stop_owned recovered from a permanently failing scan.
        code = proc.wait(timeout=1)
        require(code == -signal.SIGTERM and echild(proc.pid), "explicit actual fixture wait failed")
        proof = {"signals": tree.signals, "scan_errors": tree.scan_errors,
                 "pidfd_lifecycle": tree.fd_lifecycle, "pidfd_errors": tree.fd_errors,
                 "class_root_reaped": tree.root_reaped,
                 "explicit_fixture_wait": {"called": "Popen.wait", "timeout_seconds": 1,
                                           "exit_code": code, "already_reaped_ECHILD": True}}
    require(no_children(), "fault case descendants remained")
    return {"injected_scan_failure": True, "close_finally_released_real_pidfd": True,
            "whole_wrapper_recovery_tested": False, "proof": proof,
            "fixture_descendants_created": 1}

def main():
    global CASE_DEADLINE, GLOBAL_DEADLINE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--output", required=True)
    parser.add_argument("--case-deadline", required=True, type=float)
    parser.add_argument("--global-deadline", required=True, type=float)
    args = parser.parse_args()
    require(sys.flags.optimize == 0, "fixture optimization must remain 0")
    out = Path(args.output)
    require(out.is_absolute() and out.resolve(strict=True) == out
            and not (out / "result.json").exists(), "fresh canonical fixture directory")
    started = time.monotonic()
    PROGRESS.update(controller_pid=os.getpid(),
                    controller_module_entered_monotonic=CONTROLLER_MODULE_ENTERED,
                    controller_main_entered_monotonic=started)
    record = {"schema": "tb371fc-owned-tree-fd-case-v2", "case": args.case,
              "passed": False, "optimize": sys.flags.optimize,
              "component_sha256": MODULE_SHA, "build_or_media_executed": False}
    try:
        for value in (args.case_deadline, args.global_deadline):
            require(math.isfinite(value) and value > 0,
                    "finite positive CLI deadline required")
        require(args.case_deadline <= args.global_deadline,
                "case deadline exceeds the global work deadline")
        require(0 < args.case_deadline - started <= CASE_SECONDS[args.case]
                and 0 < args.global_deadline - started <= GLOBAL_WORK_SECONDS,
                "CLI deadline exceeds or has exhausted its reviewed finite budget")
        CASE_DEADLINE, GLOBAL_DEADLINE = args.case_deadline, args.global_deadline
        PROGRESS.update(case_deadline_monotonic=CASE_DEADLINE,
                        global_work_deadline_monotonic=GLOBAL_DEADLINE,
                        cleanup_reserve_seconds=CLEANUP_RESERVE_SECONDS)
        work_deadline()
        PROGRESS["controller_ready_monotonic"] = time.monotonic()
        record["evidence"] = globals()[args.case]()
        require(all(not row["emergency_signal"] and not row["errors"]
                    and row["actually_waited_and_reaped"] and row["already_reaped_ECHILD"]
                    for row in CLEANUP), "fixture required emergency cleanup")
        record["passed"] = True
    except BaseException as error:
        record["error"] = repr(error)
        record["error_traceback"] = traceback.format_exc()
    finally:
        record.update(elapsed_seconds=time.monotonic()-started,
                      root_fixture_processes=SPAWNED, fixture_cleanup=CLEANUP,
                      progress=PROGRESS)
        raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
        with (out / "result.json").open("xb") as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        print(json.dumps({"case": args.case, "passed": record["passed"],
                          "result_bytes": len(raw), "result_sha256": hashlib.sha256(raw).hexdigest(),
                          "error": record.get("error"),
                          "current_ipc_phase": PROGRESS["current_ipc_phase"],
                          "observed_leaf_start_acks": PROGRESS["observed_leaf_start_acks"],
                          "observed_leaf_reap_acks": PROGRESS["observed_leaf_reap_acks"]}), flush=True)
    return 0 if record["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())

