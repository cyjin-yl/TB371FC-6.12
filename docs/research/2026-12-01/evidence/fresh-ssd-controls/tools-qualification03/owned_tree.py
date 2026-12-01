#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned descendant tracking with bounded live pidfd retention.

This is an unbound component prepared for review. It does not start a child,
change limits, read build inputs, or execute construction. Historical process
rows remain complete; only exited process handles are retired. A ready pidfd
is evidence of exit, never evidence that this wrapper called wait.
"""
from __future__ import annotations
import copy
import ctypes
import datetime
import errno
import os
from pathlib import Path
import select
import signal
import subprocess

BASE_WRAPPER_SHA256 = "c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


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
