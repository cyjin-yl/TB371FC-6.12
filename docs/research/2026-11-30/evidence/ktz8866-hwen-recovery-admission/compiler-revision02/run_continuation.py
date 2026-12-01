#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bound recovery-v3 continuation after two preserved HWEN build failures.

Only the owned incomplete out cache is mutable. Historical source/receipts/logs
are pinned; no private key is opened. Requires separately reviewed recipe/wrapper hashes.
"""
from __future__ import annotations
import argparse
import copy
import ctypes
import datetime
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
CONTROL_ROOT = Path("/build-hwen-91bf/hwen-control-recovery-01")
REPO = CONTROL_ROOT / "ktz-sync-repo02"
HERE = REPO / "scripts/research/system-kernel/research7-rpmh-clock"
PREP = CONTROL_ROOT / "hwen-continuation-preparation03"
SELF = PREP / "run_continuation.py"
RECIPE = PREP / "continue_hwen.py"
LARGE = Path("/build-hwen-91bf")
PARENT = LARGE / "r7-rpmh-clock-display-hwen-91bf-01"
WORK = LARGE / "r7-rpmh-clock-display-hwen-continuation-91bf-03"
LOG = LARGE / "hwen-continuation03.log"
RESULT = LARGE / "hwen-continuation03-wrapper-result.json"
CLAIM = LARGE / "hwen-continuation03-launch.json"
PARENT_ID = {"bytes":25644, "sha256":"281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"}
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
ORIGINAL_RECIPE_SHA = "66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15"
BUDGET = 32400
# Deliberately unbound until the separately reviewed retiring-pidfd class is integrated.
OWNED_TREE_REVIEW = None
TERM_GRACE = 60
KILL_GRACE = 10
FINAL_WAIT = 1
LOG_LIMIT = 64 * 1024**2
READ_LIMIT = 32 * 1024**2
STAMP_KEYS = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink",
              "st_size", "st_mtime_ns", "st_ctime_ns")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value),
            "explicit lowercase final SHA256 required")
    return value

def stamp(path):
    s = Path(path).lstat()
    return {k: getattr(s, k) for k in STAMP_KEYS}

def payload(row):
    return {"bytes": row["bytes"], "sha256": row["sha256"]}

def canonical_dir(path):
    require(path.is_absolute() and path.is_dir() and path.resolve(strict=True) == path
            and not path.is_symlink(), "canonical existing directory required: " + str(path))

def write_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())

def process_info(pid):
    raw = Path("/proc/%d/stat" % pid).read_text()
    fields = raw[raw.rindex(")") + 2:].split()
    return {"pid": pid, "state": fields[0], "ppid": int(fields[1]),
            "pgid": int(fields[2]), "sid": int(fields[3]),
            "starttime_ticks": int(fields[19])}

def process_snapshot():
    rows = {}
    for item in Path("/proc").iterdir():
        if not item.name.isdigit():
            continue
        try:
            row = process_info(int(item.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
        rows[row["pid"]] = row
    return rows

class OwnedTree:
    """Own exact descendants while retaining pidfds only until proven exit.

    Nodes are the full historical audit, not a liveness table. Handles pin
    identities still requiring a signal capability. POLLIN/POLLHUP or an
    actual wait may retire a handle without deleting its historical node.
    """

    def __init__(self):
        self.parent = os.getpid()
        self.root = None
        self.nodes = {}
        self.handles = {}
        self.signals = []
        self.reaps = []
        self.root_waits = []
        self.root_reaped = False
        self.enabled = False
        self.old_subreaper = None
        self.retired_exit_keys = set()
        self.fd_lifecycle = {"owned_opened": 0, "owned_closed": 0,
                             "retired_on_poll_exit": 0,
                             "retired_after_actual_wait": 0,
                             "closed_at_finalization": 0,
                             "peak_owned_handles": 0}
        self.fd_errors = []
        self.scan_errors = []
        self._closed = False

    @staticmethod
    def key(row):
        return row["pid"], row["starttime_ticks"]

    def enable(self):
        require(not self._closed, "owned tree is already closed")
        require(hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"),
                "Linux pidfd ownership APIs are required before Popen")
        before = process_snapshot()
        require(not any(r["ppid"] == self.parent for r in before.values()),
                "dedicated wrapper must start without existing children")
        own = os.pidfd_open(self.parent, 0)
        os.close(own)
        libc = ctypes.CDLL(None, use_errno=True)
        old = ctypes.c_int()
        if libc.prctl(37, ctypes.byref(old), 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "PR_GET_CHILD_SUBREAPER")
        if libc.prctl(36, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "PR_SET_CHILD_SUBREAPER")
        current = ctypes.c_int()
        require(libc.prctl(37, ctypes.byref(current), 0, 0, 0) == 0 and current.value == 1,
                "subreaper was not enabled")
        self.libc, self.old_subreaper, self.enabled = libc, old.value, True

    def _close_handle(self, key, reason, *, confirmed_exit=False, events=None):
        """Close once; a close error stays a failure, not an invented exit."""
        fd = self.handles.pop(key, None)
        if fd is None:
            return
        try:
            os.close(fd)
        except OSError as error:
            # Do not retry an ambiguous close by numeric fd: that number may
            # already have been released. No exit/reap assertion follows.
            self.fd_errors.append({"pid": key[0], "starttime_ticks": key[1],
                                   "operation": "close", "reason": reason,
                                   "error": repr(error)})
            raise
        self.fd_lifecycle["owned_closed"] += 1
        retirement = {"reason": reason}
        if events is not None:
            retirement["poll_events"] = events
        self.nodes[key]["pidfd_retirement"] = retirement
        if confirmed_exit:
            self.retired_exit_keys.add(key)
        if reason == "pidfd-poll-exit":
            self.fd_lifecycle["retired_on_poll_exit"] += 1
        elif reason in ("waitpid-reaped", "Popen.wait-reaped"):
            self.fd_lifecycle["retired_after_actual_wait"] += 1
        elif reason == "final-close":
            self.fd_lifecycle["closed_at_finalization"] += 1

    def retire_exited_handles(self):
        """Use poll(0), which creates no epoll fd and reads no /proc file."""
        require(not self._closed, "owned tree is already closed")
        if not self.handles:
            return
        poller = select.poll()
        owners = {}
        for key, fd in list(self.handles.items()):
            require(fd not in owners, "two identities share one pidfd")
            owners[fd] = key
            poller.register(fd, select.POLLIN | select.POLLHUP)
        for fd, events in poller.poll(0):
            key = owners[fd]
            if events & select.POLLNVAL:
                raise OSError(errno.EBADF, "owned pidfd became invalid")
            if events & (select.POLLIN | select.POLLHUP):
                self._close_handle(key, "pidfd-poll-exit",
                                   confirmed_exit=True, events=events)
            elif events & select.POLLERR:
                raise OSError(errno.EIO, "owned pidfd error without exit readiness")

    def add(self, row, evidence):
        # Retire before every new descriptor allocation, not just once per
        # potentially large scan. Historical nodes are never deleted.
        self.retire_exited_handles()
        key = self.key(row)
        if key in self.nodes:
            return True
        try:
            fd = os.pidfd_open(row["pid"], 0)
        except ProcessLookupError:
            return False
        try:
            now = process_info(row["pid"])
            if self.key(now) != key:
                return False
            self.nodes[key] = {"identity": dict(row), "ownership_evidence": evidence,
                               "observed_utc": utc(), "actually_reaped_by_outer": False}
            self.handles[key] = fd
            self.fd_lifecycle["owned_opened"] += 1
            self.fd_lifecycle["peak_owned_handles"] = max(
                self.fd_lifecycle["peak_owned_handles"], len(self.handles))
            fd = None
            return True
        except (FileNotFoundError, ProcessLookupError):
            return False
        finally:
            if fd is not None:
                os.close(fd)

    def attach(self, proc):
        self.root = proc.pid
        row = process_info(proc.pid)
        require(row["ppid"] == self.parent and row["pgid"] == row["sid"] == proc.pid,
                "new direct child/session identity differs")
        require(self.add(row, "direct-Popen-child"), "direct child identity vanished")

    def scan(self):
        # Reclaim terminal handles before /proc enumeration itself needs an fd.
        self.retire_exited_handles()
        snap = process_snapshot()
        changed = True
        while changed:
            changed = False
            for row in snap.values():
                key = self.key(row)
                if key in self.nodes or row["pid"] == self.parent:
                    continue
                ancestor = snap.get(row["ppid"])
                if row["ppid"] == self.parent:
                    proof = "direct-Popen-child" if row["pid"] == self.root else "subreaper-adoption"
                elif ancestor is not None and self.key(ancestor) in self.nodes:
                    proof = "observed-PPID-chain:%d:%d" % self.key(ancestor)
                else:
                    continue
                if self.add(row, proof):
                    changed = True
        return [r for r in snap.values() if self.key(r) in self.nodes]

    def reap_adopted(self):
        for row in self.scan():
            if row["pid"] == self.root or row["ppid"] != self.parent:
                continue
            try:
                pid, status = os.waitpid(row["pid"], os.WNOHANG)
            except ChildProcessError:
                continue
            if pid:
                key = self.key(row)
                self.nodes[key]["actually_reaped_by_outer"] = True
                self.reaps.append({"pid": pid, "starttime_ticks": key[1],
                                   "called": "os.waitpid(WNOHANG)",
                                   "exit_code": os.waitstatus_to_exitcode(status)})
                self._close_handle(key, "waitpid-reaped", confirmed_exit=True)

    def root_waitable(self):
        if self.root_reaped:
            return True
        return os.waitid(os.P_PID, self.root, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None

    def wait_root(self, proc, timeout):
        require(timeout > 0, "positive bounded root wait required")
        event = {"called": "Popen.wait", "timeout_seconds": timeout}
        self.root_waits.append(event)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            event["timed_out"] = True
            return False
        event["exit_code"] = code
        self.root_reaped = True
        for key, node in self.nodes.items():
            if key[0] == self.root:
                node["actually_reaped_by_outer"] = True
                self._close_handle(key, "Popen.wait-reaped", confirmed_exit=True)
        return True

    def _signal_key(self, key, number, sent, row=None):
        if key in sent:
            return
        fd = self.handles.get(key)
        if fd is None:
            require(key in self.retired_exit_keys,
                    "current owned identity has no handle or proven-exit retirement")
            return
        try:
            signal.pidfd_send_signal(fd, number, None, 0)
            event = {"pid": key[0], "starttime_ticks": key[1],
                     "signal": signal.Signals(number).name,
                     "via": "pidfd_send_signal"}
            if row is not None:
                event.update(pgid=row["pgid"], sid=row["sid"])
            else:
                event["existing_pin_after_scan_error"] = True
            self.signals.append(event)
        except ProcessLookupError:
            pass
        sent.add(key)

    def signal_current(self, number, sent):
        try:
            rows = self.scan()
        except BaseException as error:
            # Genuine resource exhaustion may leave no spare fd for /proc.
            # Best effort is limited to already-proven pidfds, never numeric
            # PIDs/PGIDs. Preserve the scan failure; this is not cleanup success.
            self.scan_errors.append(repr(error))
            for key in list(self.handles):
                try:
                    self._signal_key(key, number, sent)
                except BaseException as signal_error:
                    self.fd_errors.append({"pid": key[0], "starttime_ticks": key[1],
                                           "operation": "signal-after-scan-error",
                                           "error": repr(signal_error)})
            raise
        for row in rows:
            key = self.key(row)
            if key in sent or row["state"] == "Z":
                continue
            # scan() may have retired a key after obtaining this stale row.
            # Only kernel exit readiness or actual wait proof permits the skip.
            self._signal_key(key, number, sent, row)

    def evidence(self):
        remaining = self.scan()
        return {"backend": "Linux-subreaper-and-pidfd",
                "preexisting_children": [],
                "root_pid": self.root, "root_waits": list(self.root_waits),
                "root_actually_reaped": self.root_reaped,
                "observed_owned_processes": copy.deepcopy(list(self.nodes.values())),
                "signals": list(self.signals), "adopted_actual_reaps": list(self.reaps),
                "remaining_owned": remaining,
                "signals_to_preexisting_processes": False,
                "pidfd_evidence_precedes_final_close": True,
                "historical_node_count": len(self.nodes),
                "open_owned_pidfd_count": len(self.handles),
                "pidfd_lifecycle": dict(self.fd_lifecycle),
                "pidfd_errors": list(self.fd_errors),
                "scan_errors": list(self.scan_errors)}

    def close(self):
        if self._closed:
            return
        remaining, scan_error, close_errors = None, None, []
        try:
            remaining = self.scan()
        except BaseException as error:
            scan_error = error
        finally:
            # A failing scan must not bypass descriptor release.
            for key in list(self.handles):
                try:
                    self._close_handle(key, "final-close")
                except BaseException as error:
                    close_errors.append(error)
            self._closed = True
        if self.enabled and remaining == [] and not close_errors:
            require(self.libc.prctl(36, self.old_subreaper, 0, 0, 0) == 0,
                    "could not restore subreaper state")
            self.enabled = False
        if scan_error is not None:
            raise scan_error
        if close_errors:
            raise close_errors[0]

class Launch:
    def __init__(self, args):
        self.args = args
        self.started_ns = time.monotonic_ns()
        self.started = self.started_ns / 10**9
        self.deadline_ns = self.started_ns + BUDGET * 10**9
        self.deadline = self.deadline_ns / 10**9
        self.cancelled = None
        self.tracked = {}
        self.result_stamp = None
        self.output_claimed = False
        self.terminal_sealed = False
        self.record = {"schema": "tb371fc-hwen-continuation-outer-v3",
                       "complete": False, "passed": False, "started_utc": utc(),
                       "wrapper_pid": os.getpid(), "child_started": False,
                       "child_reaped": False, "exit_code": None,
                       "construction_budget_seconds": BUDGET,
                       "owned_cleanup_grace_seconds": TERM_GRACE,
                       "owned_kill_grace_seconds": KILL_GRACE,
                       "owned_final_wait_seconds": FINAL_WAIT,
                       "guest_executed": False, "full_media_export_executed": False,
                       "private_key_read_by_wrapper": False,
                       "parent_failed_attempt_preserved": True,
                       "previous_failed_continuation_preserved": True,
                       "available_previous_inputs_unchanged": False}

    def check(self, floor=False):
        if self.cancelled is not None:
            raise InterruptedError("continuation wrapper interrupted by signal " + str(self.cancelled))
        require(time.monotonic() < self.deadline, "total continuation construction deadline exceeded")
        if floor:
            require(shutil.disk_usage(LARGE).free >= 12 * 1024**3,
                    "12 GiB continuation running floor reached")

    def read(self, path, wanted=None, *, track=True, bounded=True, limit=READ_LIMIT):
        if bounded:
            self.check()
        require(path.is_absolute() and path.resolve(strict=True) == path
                and not path.is_symlink(), "canonical public input required: " + str(path))
        before = stamp(path)
        require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"] == 1
                and before["st_size"] <= limit, "bounded ordinary public file required")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            require(all(getattr(os.fstat(fd), k) == v for k, v in before.items()), "opened input changed")
            with os.fdopen(fd, "rb", closefd=False) as f:
                raw = f.read(limit + 1)
            require(len(raw) == before["st_size"] and stamp(path) == before
                    and all(getattr(os.fstat(fd), k) == v for k, v in before.items()),
                    "public input changed during read")
        finally:
            os.close(fd)
        row = {"path": str(path), "bytes": len(raw),
               "sha256": hashlib.sha256(raw).hexdigest(), "stat": before}
        if wanted is not None:
            require(payload(row) == wanted if type(wanted) is dict else row["sha256"] == wanted,
                    "public input identity differs: " + str(path))
        if track:
            if str(path) in self.tracked:
                require(self.tracked[str(path)] == row, "public input changed between reads")
            self.tracked[str(path)] = row
        if bounded:
            self.check()
        return raw, row

    def load(self, name, path, wanted):
        unused, before = self.read(path, wanted)
        require(name not in sys.modules, "qualification module already loaded")
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        unused, after = self.read(path, wanted)
        require(before == after, "qualification source changed during import")
        return module

    def preflight(self):
        require(OWNED_TREE_REVIEW == "retiring-pidfds-v1",
                "unbound preparation: reviewed retiring-pidfd ownership class is required")
        digest(self.args.recipe_sha256); digest(self.args.wrapper_sha256)
        require(digest(self.args.parent_failure_sha256) == PARENT_ID["sha256"],
                "exact terminal failed parent SHA is required")
        require(os.geteuid() == 0 and Path(__file__).resolve(strict=True) == SELF,
                "run the reviewed wrapper in the existing Linux development Docker")
        require(os.getpriority(os.PRIO_PROCESS, 0) == 0,
                "outer must start at nice 0; producer is explicitly launched at nice 10")
        for path in (PREP, REPO, HERE, LARGE, CONTROL_ROOT, PARENT, PARENT/"linux", PARENT/"out"):
            canonical_dir(path)
        self.read(SELF, self.args.wrapper_sha256)
        self.read(RECIPE, self.args.recipe_sha256)
        self.read(HERE/"hwen_recipe_support.py", SUPPORT_SHA)
        self.read(HERE/"build_rpmh_hwen_candidate.py", ORIGINAL_RECIPE_SHA)
        self.producer = self.load("bounded_hwen_continuation_recipe", RECIPE, self.args.recipe_sha256)
        p = self.producer
        require(p.require_reviewed_outer() == self.args.wrapper_sha256,
                "all reviewed recovery/sysroot/outer gates must be bound")
        require(p.WORK == WORK and p.CLAIM == CLAIM and p.OUTER_RESULT == RESULT
                and p.OUTER == SELF and p.SELF == RECIPE and p.TOTAL_SECONDS == BUDGET
                and p.PHASE_SECONDS == 7200 and p.SPACE_FLOOR == 12*1024**3
                and p.CONTROL_ROOT == CONTROL_ROOT and p.REPO == REPO
                and p.SCHEMA == "tb371fc-rpmh-hwen-continuation-v3"
                and p.PROFILE == "r7-native-display-hwen-recovered-v3"
                and p.SUPPORT_SHA == SUPPORT_SHA and p.ORIGINAL_RECIPE_SHA == ORIGINAL_RECIPE_SHA,
                "producer namespace/bounds differ")
        self.recovery = p.RecoveryResolver(read=self.read)
        self.recovery.read_all()
        self.parent, self.parent_outer = p.load_parent(self.recovery)
        require(digest(self.args.previous_failure_sha256) == p.PREVIOUS_ID["sha256"]
                and digest(self.args.previous_outer_sha256) == p.PREVIOUS_OUTER_ID["sha256"],
                "both exact terminal previous-continuation failure SHAs are required")
        self.previous = p.load_previous_failure(self.parent, self.parent_outer, self.recovery)
        for row in self.previous["producer"]["inputs"].values():
            self.recovery.read_origin(row["path"], payload(row))
        for row in self.parent["inputs"].values():
            self.recovery.read_origin(row["path"], payload(row))
        canonical_dir(p.RECONSTRUCTED_BASELINE)
        self.read(p.CACHE/".config", p.CONFIG_SHA, track=False)
        self.read(p.CACHE/"certs/signing_key.x509", p.ATTEMPT_CERT_ID, track=False)
        require((p.CACHE/"include/config/kernel.release").read_bytes() == (p.RELEASE+"\n").encode(),
                "owned incomplete cache release differs")
        old_processes = [r for r in process_snapshot().values()
                         if r["pid"] in (369979,371120) or r["pgid"] == 371120 or r["sid"] == 371120]
        require(not old_processes, "prior candidate or phase group remains; no continuation admission")
        previous_keys = {(r["identity"]["pid"], r["identity"]["starttime_ticks"]) for r in
                         self.previous["outer"]["process_tree"]["observed_owned_processes"]}
        previous_live = [r for r in process_snapshot().values()
                         if (r["pid"], r["starttime_ticks"]) in previous_keys
                         or r["pgid"] in (413786, 414298) or r["sid"] in (413786, 414298)]
        require(not previous_live, "previous continuation owned process/group remains")
        outputs = [WORK,LOG,RESULT,RESULT.with_name(RESULT.name+".writing"),CLAIM]
        outputs += [RESULT.with_name(RESULT.name+".terminal-draft-%02d"%i) for i in range(1,4)]
        require(not any(os.path.lexists(path) for path in outputs),
                "fresh fixed continuation paths required; no failed attempt reuse")
        self.check(floor=True)
        self.record.update(
            wrapper_recipe={"path":str(SELF),**payload(self.tracked[str(SELF)])},
            producer_recipe={"path":str(RECIPE),**payload(self.tracked[str(RECIPE)])},
            parent_failure={"path":str(PARENT/"build-result.json"),**PARENT_ID},
            parent_outer_failure={"path":str(p.PARENT_OUTER),**p.PARENT_OUTER_ID},
            work=str(WORK),mutable_output_cache=str(p.CACHE),immutable_source=str(p.SOURCE),
            unqualified_output_reused=True,prior_qualified_output_reused=False,
            private_key_copied=False,space_floor_bytes=12*1024**3,
            original_failed_phase=self.parent["commands"][-1],
            previous_failed_continuation=p.previous_failure_identity(self.previous),
            previous_owned_groups_empty=True,
            public_attempt_certificate=p.ATTEMPT_CERT_ID,
            recovery=self.recovery.projection(),
            original_namespace_continuity_claimed=False,
            source_before=dict(self.tracked),prior_owned_group_empty=True)

    def checkpoint(self, *, first=False):
        raw = (json.dumps(self.record, sort_keys=True, indent=2) + "\n").encode()
        if first:
            write_new(RESULT, raw)
        else:
            require(self.result_stamp is not None and stamp(RESULT) == self.result_stamp,
                    "owned wrapper receipt changed")
            temporary = RESULT.with_name(RESULT.name + ".writing")
            write_new(temporary, raw)
            os.replace(temporary, RESULT)
        self.result_stamp = stamp(RESULT)

    def stop_owned(self, proc, tree):
        self.record["termination_requested"] = True
        for number, grace in ((signal.SIGTERM, TERM_GRACE),
                              (signal.SIGKILL, KILL_GRACE)):
            end = time.monotonic() + grace
            sent = set()
            while True:
                tree.signal_current(number, sent)
                tree.reap_adopted()
                if not tree.root_reaped and tree.root_waitable():
                    tree.wait_root(proc, min(1.0, max(.001, end - time.monotonic())))
                if not tree.scan():
                    break
                if time.monotonic() >= end:
                    break
                time.sleep(min(.05, max(0, end - time.monotonic())))
            if not tree.scan():
                break
        # A final wait is bounded even when a killed process is stuck in D.
        if not tree.root_reaped:
            tree.wait_root(proc, FINAL_WAIT)
        tree.reap_adopted()
        self.record["process_tree"] = tree.evidence()
        self.record["owned_tree_recovered"] = tree.root_reaped and not self.record["process_tree"]["remaining_owned"]
        require(self.record["owned_tree_recovered"],
                "bounded cleanup left an unreaped/live owned process; see exact identities")

    def run_child(self, argv):
        self.check(floor=True)
        env = {"PATH": "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
               "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1"}
        tree, proc = OwnedTree(), None
        tree.enable()  # Before the sole Popen, including orphan-adoption setup.
        try:
            with LOG.open("xb") as log:
                proc = subprocess.Popen(argv, cwd=LARGE, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    # Every post-Popen operation is owned, even receipt ENOSPC.
                    tree.attach(proc)
                    self.record.update(pid=proc.pid, owned_process_group=proc.pid,
                                       child_started=True, child_started_utc=utc())
                    self.checkpoint()
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stdout, selectors.EVENT_READ)
                        while True:
                            self.check(floor=True)
                            tree.scan()
                            if tree.root_waitable():
                                descendants = [r for r in tree.scan() if r["pid"] != proc.pid]
                                require(not descendants,
                                        "direct child exited while owned descendants remained")
                            else:
                                tree.reap_adopted()
                            if not poller.get_map() and tree.root_waitable():
                                break
                            if poller.get_map():
                                ready = poller.select(min(.25, max(0, self.deadline-time.monotonic())))
                                for key, unused in ready:
                                    chunk = os.read(key.fd, 65536)
                                    if not chunk:
                                        poller.unregister(key.fileobj)
                                        continue
                                    kept = chunk[:max(0, LOG_LIMIT-log.tell())]
                                    log.write(kept)
                                    log.flush()
                                    require(len(kept) == len(chunk), "outer media log limit exceeded")
                            else:
                                time.sleep(min(.05, max(0, self.deadline-time.monotonic())))
                    require(tree.wait_root(proc, FINAL_WAIT), "bounded normal child wait failed")
                    self.check(floor=True)
                    require(proc.returncode == 0, "media construction child failed")
                    require(not tree.scan(), "owned descendants remained after normal child exit")
                    self.record["owned_tree_recovered"] = True
                except BaseException:
                    try:
                        self.stop_owned(proc, tree)
                    except BaseException as cleanup_error:
                        self.record["owned_cleanup_error"] = repr(cleanup_error)
                        self.record["owned_tree_recovered"] = False
                    raise
                finally:
                    proc.stdout.close()
                    self.record["process_tree"] = tree.evidence()
                    if tree.root_reaped:
                        self.record.update(exit_code=proc.returncode, child_reaped=True)
                        try:
                            os.waitpid(proc.pid, os.WNOHANG)
                        except ChildProcessError:
                            self.record["already_reaped_ECHILD"] = True
                        else:
                            self.record["already_reaped_ECHILD"] = False
                    else:
                        self.record.update(exit_code=proc.returncode, child_reaped=False,
                                           already_reaped_ECHILD=False)
                    self.record["child_finished_utc"] = utc()
                log.flush()
                os.fsync(log.fileno())
        finally:
            tree.close()
        require(self.record.get("already_reaped_ECHILD") is True
                and self.record.get("owned_tree_recovered") is True
                and not self.record["process_tree"]["remaining_owned"],
                "owned child/descendants not fully recovered")

    def terminal_outcome(self):
        pending = set(signal.sigpending()) & {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
        if self.cancelled is None and pending:
            self.cancelled = min(map(int, pending))
        self.record.update(ended_utc=utc(), elapsed_seconds=time.monotonic()-self.started,
                           cancelled_signal=self.cancelled)
        if self.cancelled is not None:
            self.record.update(complete=False, passed=False)
            self.record.setdefault("error", "cancelled before terminal receipt seal")
        if time.monotonic() >= self.deadline:
            self.record.update(complete=False, passed=False)
            self.record.setdefault("error", "construction deadline expired before terminal receipt seal")

    def publish_terminal(self):
        # RESULT remains the last incomplete checkpoint until a complete
        # private draft has been fsynced and the final cancellation/deadline
        # decision has been made. Never publish success and then correct it.
        require(not self.terminal_sealed, "terminal receipt is already sealed")
        watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)
        published = False
        try:
            self.terminal_outcome()
            # Success can become failure once; cancellation can become known
            # once. Three exclusive drafts cover both monotonic transitions.
            for number in range(1, 4):
                state = (self.record["complete"], self.record["passed"],
                         self.cancelled, self.record.get("error"))
                draft = RESULT.with_name(RESULT.name + ".terminal-draft-%02d" % number)
                raw = (json.dumps(self.record, sort_keys=True, indent=2) + "\n").encode()
                write_new(draft, raw)  # O_EXCL, O_NOFOLLOW, flush and fsync.
                require(self.result_stamp is not None and stamp(RESULT) == self.result_stamp,
                        "owned incomplete wrapper receipt changed")
                self.terminal_outcome()
                decided = (self.record["complete"], self.record["passed"],
                           self.cancelled, self.record.get("error"))
                if decided != state:
                    continue
                # Completion boundary: this final check and the single atomic
                # publication. Later signals cannot revise a completed attempt.
                # No fallible verification/rewrite follows successful replace.
                self.terminal_sealed = True
                os.replace(draft, RESULT)
                published = True
                break
            require(published, "terminal state did not stabilize before publication")
        except BaseException as error:
            self.record.update(complete=False, passed=False, receipt_write_error=repr(error))
            # Every failure before replace leaves RESULT incomplete, including
            # ENOSPC while preparing a cancellation/failure draft.
            self.terminal_sealed = True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
        return published

    def validate_media(self):
        # Name retained so the reviewed orchestration shape remains simple.
        # This checks continuation evidence, never media/archive payloads.
        self.check(floor=True)
        p=self.producer
        p.validate_pidfd_lifecycle(self.record.get("process_tree", {}))
        raw, receipt_id = self.read(WORK/"build-result.json", track=False)
        record=json.loads(raw)
        require(record.get("complete") is True and record.get("passed") is True
                and "error" not in record and bool(record.get("finished_utc"))
                and record.get("cancelled_signal") is None,
                "producer exit 0 is insufficient without completed continuation evidence")
        raw,_=self.read(WORK/"module-signatures.json",record["offline_signature_result"],track=False)
        signatures=json.loads(raw)
        raw,_=self.read(WORK/"module-abi.json",record["offline_abi_result"],track=False)
        abi=json.loads(raw)
        p.validate_evidence(record,signatures,abi,self.parent,self.parent_outer,self.previous,
                            recovery=self.recovery.projection())
        require(record["recipe"] == payload(self.tracked[str(RECIPE)])
                and record["support_recipe"] == payload(self.tracked[str(HERE/"hwen_recipe_support.py")])
                and record["bounded_outer_recipe"] == self.record["wrapper_recipe"],
                "producer/helper/outer source lineage differs")
        self.read(CLAIM,payload(record["outer_launch"]),track=False)
        self.read(WORK/"source-inventory.json",p.SOURCE_ID,track=False)
        self.read(WORK/"final-source-inventory.json",p.SOURCE_ID,track=False)
        self.read(WORK/"recovered-baseline-source-inventory.json",p.BASE_INVENTORY_SHA,track=False)
        self.read(p.CACHE/".config",p.CONFIG_SHA,track=False)
        self.read(p.CACHE/"certs/signing_key.x509",p.ATTEMPT_CERT_ID,track=False)
        artifacts={}
        for name, wanted in record["artifacts"].items():
            path=WORK/"artifacts"/name
            actual=stamp(path)
            require(path.resolve(strict=True)==path and stat.S_ISREG(actual["st_mode"])
                    and actual["st_nlink"]==1 and actual["st_size"]==wanted["bytes"],
                    "ordinary continuation artifact/stat differs")
            artifacts[name]={"path":str(path),**wanted,"stat":actual}
        self.record.update(
            completed_continuation_receipt={"path":str(WORK/"build-result.json"),**payload(receipt_id)},
            phase_count=len(record["commands"]),continuation_contract_validated=True,
            qualified_artifact_stats=artifacts,
            artifact_payload_qualification_delegated_to_pinned_producer=True)

    def run(self):
        handlers={}
        receipt_written=False
        def cancel(number,unused):
            if self.terminal_sealed:
                return
            if self.cancelled is None:
                self.cancelled=number
        for number in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
            handlers[number]=signal.signal(number,cancel)
        try:
            self.preflight()
            os.umask(0o077)
            owner=process_info(os.getpid())
            claim={"schema":"tb371fc-hwen-continuation-launch-v3",
                   "wrapper_identity":{k:owner[k] for k in ("pid","starttime_ticks")},
                   "started_utc":utc(),"deadline_monotonic_ns":self.deadline_ns,
                   "budget_seconds":BUDGET,
                   "recipe_sha256":self.args.recipe_sha256,
                   "wrapper_sha256":self.args.wrapper_sha256,
                   "parent_failure":self.producer.parent_identity(),
                   "previous_failed_continuation":self.producer.previous_failure_identity(self.previous),
                   "work":str(WORK),"source":str(self.producer.SOURCE),"mutable_cache":str(self.producer.CACHE),
                   "recovery":self.recovery.projection()}
            raw=(json.dumps(claim,sort_keys=True,indent=2)+"\n").encode()
            write_new(CLAIM,raw)
            self.output_claimed=True
            claim_sha=hashlib.sha256(raw).hexdigest()
            self.record["launch_claim"]={"path":str(CLAIM),"bytes":len(raw),"sha256":claim_sha}
            argv=self.producer.producer_argv(self.args.recipe_sha256,self.args.wrapper_sha256,claim_sha)
            self.record["argv"]=argv
            self.checkpoint(first=True)
            self.run_child(argv)
            self.validate_media()
            after={}
            for name,wanted in self.tracked.items():
                unused,row=self.read(Path(name),payload(wanted),track=False)
                require(row==wanted,"immutable parent/control input changed")
                after[name]=row
            self.record.update(source_after=after,source_before_after_equal=after==self.tracked,
                               available_parent_inputs_unchanged=True,available_previous_inputs_unchanged=True)
            self.check(floor=True)
            self.record.update(complete=True,passed=True)
        except BaseException as error:
            self.record.update(complete=False,passed=False,error=repr(error))
        finally:
            if self.output_claimed and "source_after" not in self.record:
                after,errors={},{}
                for name in self.tracked:
                    try:
                        unused,after[name]=self.read(Path(name),track=False,bounded=False)
                    except BaseException as error:
                        errors[name]=repr(error)
                unchanged=not errors and after==self.tracked
                self.record.update(source_before=dict(self.tracked),source_after=after,
                                   source_before_after_equal=unchanged,available_parent_inputs_unchanged=unchanged,
                                   available_previous_inputs_unchanged=unchanged)
                if errors:
                    self.record["source_after_errors"]=errors
            child_receipt=WORK/"build-result.json"
            if self.output_claimed and not self.record["passed"] and os.path.lexists(child_receipt):
                try:
                    raw,info=self.read(child_receipt,track=False,bounded=False)
                    failed=json.loads(raw)
                    self.record["producer_receipt_on_failure"]=info
                    self.record["producer_status_on_failure"]={
                        "complete":failed.get("complete"),"passed":failed.get("passed"),"error":failed.get("error"),
                        "commands":[{k:r.get(k) for k in ("name","pid","child_started","child_reaped",
                                    "exit_code","error")} for r in failed.get("commands",[])]}
                except BaseException as error:
                    self.record["failed_producer_receipt_read_error"]=repr(error)
            if self.output_claimed:
                try:
                    if LOG.exists():
                        unused,info=self.read(LOG,track=False,bounded=False,limit=LOG_LIMIT)
                        self.record["log_identity"]=info
                except BaseException as error:
                    self.record.update(complete=False,passed=False,log_identity_error=repr(error))
                    self.record.setdefault("error","outer log identity failed: "+repr(error))
                receipt_written=self.publish_terminal()
            else:
                self.terminal_outcome()
            for number,old in handlers.items():
                signal.signal(number,old)
            print(json.dumps({"schema":self.record["schema"],"complete":self.record["complete"],
                "passed":self.record["passed"],"child_started":self.record["child_started"],
                "exit_code":self.record["exit_code"],"child_reaped":self.record["child_reaped"],
                "already_reaped_ECHILD":self.record.get("already_reaped_ECHILD"),
                "result":str(RESULT) if self.output_claimed else None,
                "receipt_written":receipt_written,"error":self.record.get("error"),
                "receipt_write_error":self.record.get("receipt_write_error")}),flush=True)
        return 0 if self.record["passed"] and receipt_written else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe-sha256",required=True)
    parser.add_argument("--wrapper-sha256",required=True)
    parser.add_argument("--parent-failure-sha256",required=True)
    parser.add_argument("--previous-failure-sha256",required=True)
    parser.add_argument("--previous-outer-sha256",required=True)
    raise SystemExit(Launch(parser.parse_args()).run())
if __name__=="__main__":
    main()
