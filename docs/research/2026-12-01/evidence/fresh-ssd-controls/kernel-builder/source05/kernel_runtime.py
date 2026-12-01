#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exact reviewed bounded phase/process publication logic, new fixed work constants."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import selectors
import shutil
import signal
import subprocess
import time
LARGE=Path("/build-hwen-ssd-91bf")
WORK=LARGE/"kernel-build02-1c9330"
SPACE_FLOOR=12*1024**3
PHASE_SECONDS=7200
SUPPORT=LARGE/"control-source02-1c9330/hwen_recipe_support.py"
if hashlib.sha256(SUPPORT.read_bytes()).hexdigest()!="9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e":
    raise ValueError("pinned base support differs")
from hwen_recipe_support import Runner, require, identity, stamp, utc

def process_identity(pid):
    raw = Path("/proc/%d/stat" % pid).read_text()
    parts = raw[raw.rindex(")") + 2:].split()
    return {"pid": pid, "starttime_ticks": int(parts[19])}

class ContinuationRunner(Runner):
    def __init__(self, work, record, env, deadline_ns):
        super().__init__(work, record, env)
        self.deadline_ns = deadline_ns
        self.terminal_sealed = False

    def install(self):
        def latch(number, unused):
            if not self.terminal_sealed and self.cancelled is None:
                self.cancelled = number
        self.handlers = {s: signal.signal(s, latch) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def check(self):
        super().check()
        if time.monotonic_ns() >= self.deadline_ns:
            self.record["deadline_trigger"] = "shared-total-deadline"
            raise TimeoutError("continuation total deadline expired")
        require(shutil.disk_usage(LARGE).free >= SPACE_FLOOR, "12 GiB continuation running floor reached")

    def run(self, name, argv, timeout=7200, limit=64 * 1024**2):
        self.check()
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "unsafe phase name")
        require(isinstance(argv, (list, tuple)) and argv and all("\0" not in str(x) for x in argv),
                "explicit argv required")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= PHASE_SECONDS
                and type(limit) is int and 0 < limit <= 64 * 1024**2, "positive finite phase limits required")
        row = {"name": name, "argv": list(map(str, argv)), "started_utc": utc(),
               "timeout_seconds": timeout, "log_limit_bytes": limit,
               "child_started": False, "child_reaped": False, "exit_code": None}
        require(not any(old["name"] == name for old in self.record["commands"]), "duplicate phase")
        row["phase_deadline_monotonic_ns"] = time.monotonic_ns() + int(timeout * 10**9)
        deadline = row["phase_deadline_monotonic_ns"] / 10**9
        self.record["commands"].append(row)
        self.checkpoint()
        path, proc = self.work / (name + ".log"), None
        try:
            with path.open("xb") as log:
                proc = subprocess.Popen(row["argv"], cwd=self.work, env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                try:
                    # Ownership begins immediately after successful Popen.
                    # Even receipt publication or deadline setup can fail.
                    row.update(pid=proc.pid, child_started=True)
                    self.checkpoint()
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stdout, selectors.EVENT_READ)
                        while poller.get_map():
                            self.check()
                            if time.monotonic() >= deadline:
                                row["deadline_trigger"] = "phase-deadline"
                                raise subprocess.TimeoutExpired(row["argv"], timeout)
                            for key, unused in poller.select(min(0.25, max(0, deadline-time.monotonic()))):
                                chunk = os.read(key.fd, 65536)
                                if not chunk:
                                    poller.unregister(key.fileobj)
                                    continue
                                kept = chunk[:max(0, limit-log.tell())]
                                log.write(kept); log.flush()
                                if self.echo and kept:
                                    os.write(1, kept)
                                require(len(kept) == len(chunk), name + " exceeded log limit")
                    while proc.poll() is None:
                        self.check()
                        if time.monotonic() >= deadline:
                            row["deadline_trigger"] = "phase-deadline"
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(0.25, max(0.001, deadline-time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                    proc.wait(timeout=1)
                    self.check()
                except BaseException:
                    row["termination_requested"] = True
                    row["cleanup_started_utc"] = utc()
                    row["cleanup_grace_seconds"] = {"term":10, "final_wait":1}
                    cleanup_start = time.monotonic()
                    row["cleanup_signals"] = []
                    if self.record.get("deadline_trigger"):
                        row["deadline_trigger"] = self.record["deadline_trigger"]
                    try:
                        # An unreaped direct child reserves this numeric PID.
                        # Once reaped, only the outer's identity-pinned tree may
                        # signal surviving descendants; the old PGID may be reused.
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGTERM)
                                row["cleanup_signals"].append("SIGTERM")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGTERM-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGTERM-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            row["kill_required"] = True
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGKILL)
                                row["cleanup_signals"].append("SIGKILL")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGKILL-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGKILL-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=1)
                        except subprocess.TimeoutExpired as error:
                            row["cleanup_error"] = repr(error)
                            row["direct_child_unreaped"] = True
                    finally:
                        row["cleanup_finished_utc"] = utc()
                        row["cleanup_elapsed_seconds"] = time.monotonic()-cleanup_start
                        row["remaining_descendants_delegated_to_bounded_outer"] = True
                    raise
                finally:
                    proc.stdout.close()
                    if proc.returncode is not None:
                        row.update(exit_code=proc.returncode, child_reaped=True)
                require(proc.returncode == 0, name + " failed")
        except BaseException as error:
            row["error"] = repr(error)
            raise
        finally:
            row["finished_utc"] = utc()
            if path.exists():
                row["log"] = identity(path)
            self.checkpoint()
            if self.echo:
                print(json.dumps(row), flush=True)
        return path

def publish_producer(record, runner, started):
    """Same private-draft publication order as reviewed outer03; no success rewrite."""
    watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)
    target = WORK / "build-result.json"
    published = False
    def outcome():
        pending = set(signal.sigpending()) & watched
        if runner.cancelled is None and pending:
            runner.cancelled = min(map(int, pending))
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        if runner.cancelled is not None or time.monotonic_ns() >= runner.deadline_ns:
            record.update(complete=False, passed=False)
            record.setdefault("error", "cancelled or deadline expired before producer seal")
    try:
        before = stamp(target)
        outcome()
        for number in range(1, 4):
            state = (record["complete"], record["passed"], runner.cancelled, record.get("error"))
            draft = target.with_name(target.name + ".terminal-draft-%02d" % number)
            raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
            fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            require(stamp(target) == before, "owned producer checkpoint changed")
            outcome()
            if state != (record["complete"], record["passed"], runner.cancelled, record.get("error")):
                continue
            runner.terminal_sealed = True
            os.replace(draft, target)
            published = True
            break
        require(published, "producer terminal state did not stabilize")
    except BaseException as error:
        record.update(complete=False, passed=False, receipt_write_error=repr(error))
        runner.terminal_sealed = True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
    return published

def validate_pidfd_lifecycle(tree):
    """A successful outer must retire every owned handle before final close."""
    require(type(tree) is dict and tree.get("pidfd_evidence_precedes_final_close") is True
            and type(tree.get("open_owned_pidfd_count")) is int
            and tree["open_owned_pidfd_count"] == 0
            and tree.get("pidfd_errors") == [] and tree.get("scan_errors") == [],
            "normal outer has open pidfds or recorded pidfd/scan errors")
    counts = tree.get("pidfd_lifecycle", {})
    keys = {"owned_opened", "owned_closed", "retired_on_poll_exit",
            "retired_after_actual_wait", "closed_at_finalization", "peak_owned_handles"}
    nodes = tree.get("observed_owned_processes", [])
    require(set(counts) == keys and all(type(counts[k]) is int and counts[k] >= 0 for k in keys)
            and type(tree.get("historical_node_count")) is int
            and tree["historical_node_count"] == len(nodes) == counts["owned_opened"]
            and counts["owned_opened"] > 0 and counts["owned_opened"] == counts["owned_closed"]
            and counts["retired_on_poll_exit"] + counts["retired_after_actual_wait"] == counts["owned_closed"]
            and counts["closed_at_finalization"] == 0
            and 0 < counts["peak_owned_handles"] <= counts["owned_opened"],
            "pidfd lifecycle counts must retain all history and close on proven exit/wait")
    reasons = {"pidfd-poll-exit", "waitpid-reaped", "Popen.wait-reaped"}
    require(all(node.get("pidfd_retirement", {}).get("reason") in reasons for node in nodes),
            "successful owned history lacks exit/wait retirement evidence")
    for node in nodes:
        retired = node["pidfd_retirement"]
        if retired["reason"] == "pidfd-poll-exit":
            events = retired.get("poll_events")
            require(type(events) is int and events >= 0
                    and events & (select.POLLIN | select.POLLHUP)
                    and not events & select.POLLNVAL,
                    "poll retirement needs an actual exit-ready, non-invalid event mask")
    identities = [(node["identity"]["pid"], node["identity"]["starttime_ticks"]) for node in nodes]
    require(len(set(identities)) == len(nodes)
            and sum(node["pidfd_retirement"]["reason"] == "pidfd-poll-exit" for node in nodes)
                == counts["retired_on_poll_exit"]
            and sum(node["pidfd_retirement"]["reason"] in ("waitpid-reaped", "Popen.wait-reaped")
                    for node in nodes) == counts["retired_after_actual_wait"]
            and all(node.get("actually_reaped_by_outer") is True for node in nodes
                    if node["pidfd_retirement"]["reason"] in ("waitpid-reaped", "Popen.wait-reaped")),
            "historical identity/retirement counts or actual-wait evidence differs")
