#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reviewed outer lifecycle; only the controller temporary environment is adapted."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time
from fresh_profile import require,payload,stamp,public,FIXED,PATHS
public(PATHS["owned_tree"],FIXED["owned_tree"],1024**2)
from owned_tree import OwnedTree,process_info,utc
LARGE=Path("/build-hwen-ssd-91bf")
RESULT=LARGE/"kernel-build02-1c9330-wrapper-result.json"
LOG=LARGE/"kernel-build02-1c9330-wrapper.log"
BUDGET=32400
TERM_GRACE=10
KILL_GRACE=5
FINAL_WAIT=2
LOG_LIMIT=64*1024**2
READ_LIMIT=32*1024**2

def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())

class LaunchBase:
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
                   "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1",
                   **{k:str(LARGE/"tmp") for k in ("TMPDIR","TMP","TEMP")}}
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
