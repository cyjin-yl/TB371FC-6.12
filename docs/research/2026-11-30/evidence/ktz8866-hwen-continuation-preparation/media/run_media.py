#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bound one completed HWEN continuation and its outer to matching media; no auto-launch.

Run only inside the existing Linux development Docker, after root has accepted
the final candidate and its outer wrapper. The CLI must name the exact final
build-result and continuation-outer SHA256 values. Incomplete receipts are rejected before
Popen. This wrapper never opens an old initramfs or private signing key.
"""
from __future__ import annotations
import argparse
import ctypes
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode = True
REPO = Path("/work/continue-91bf-linux/ktz-sync-repo")
HERE = REPO / "scripts/research/system-kernel/research7-rpmh-clock"
PREP = Path("/work/continue-91bf-linux/hwen-continuation-media-preparation01")
SELF = PREP / "run_media.py"
PLAN = PREP / "plan.json"
PLAN_SHA = "008aab73ab8657cb2a3c75826d72ad5f9d22da30f6b3eb20ad972313acf0a196"
LARGE = Path("/build-hwen-91bf")
KERNEL = LARGE / "r7-rpmh-clock-display-hwen-continuation-91bf-01"
DT_WORK = LARGE / "native-display-hwen-dt-91bf-01"
MEDIA_WORK = LARGE / "native-display-hwen-continuation-media-91bf-01"
LOG = LARGE / "hwen-continuation-media01.log"
RESULT = LARGE / "hwen-continuation-media01-wrapper-result.json"
CLAIM = LARGE / "hwen-continuation-media01-launch.json"
PLACEHOLDER = "UNBOUND_COMPLETED_BUILD_RESULT_SHA256"
MEDIA_SHA = "1fa12bd965446c71de7a94537f2a682f5e2b0fd36dd6dd7a8c1b90ac1941582d"
CANDIDATE_SHA = "9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"
CANDIDATE_RECIPE = Path("/work/continue-91bf-linux/hwen-continuation-preparation01/continue_hwen.py")
CANDIDATE_OUTER = CANDIDATE_RECIPE.with_name("run_continuation.py")
CANDIDATE_OUTER_SHA = "c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"
CANDIDATE_OUTER_RESULT = LARGE / "hwen-continuation01-wrapper-result.json"
MEDIA_RECIPE = PREP / "build_native_display_hwen_continuation_media.py"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
DT_RECEIPT_SHA = "0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db"
ROOT_BASE_SHA = "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21"
BUDGET = 7200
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
    """The sole Popen's descendants, including independently created sessions.

    A dedicated wrapper has no existing children. PR_SET_CHILD_SUBREAPER makes
    orphaned descendants become its direct children; a new PPID==wrapper edge
    therefore proves adoption from this attempt. Other processes are never
    admitted through a shared PGID alone. A pidfd pins each observed identity.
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

    @staticmethod
    def key(row):
        return row["pid"], row["starttime_ticks"]

    def enable(self):
        require(hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"),
                "Linux pidfd ownership APIs are required before Popen")
        before = process_snapshot()
        require(not any(r["ppid"] == self.parent for r in before.values()),
                "dedicated wrapper must start without existing children")
        # Prove the pidfd operation is permitted without signalling anything.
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

    def add(self, row, evidence):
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
                    # There is one Popen and no pre-existing child. This edge is
                    # the root or a real kernel subreaper adoption, not a guess.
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
        return True

    def signal_current(self, number, sent):
        for row in self.scan():
            key = self.key(row)
            if key in sent or row["state"] == "Z":
                continue
            # The handle was opened against this exact PID/starttime. Signal
            # through it, never a potentially reused numeric PID or PGID.
            try:
                signal.pidfd_send_signal(self.handles[key], number, None, 0)
                self.signals.append({"pid": row["pid"], "starttime_ticks": key[1],
                                     "pgid": row["pgid"], "sid": row["sid"],
                                     "signal": signal.Signals(number).name,
                                     "via": "pidfd_send_signal"})
            except ProcessLookupError:
                pass
            sent.add(key)

    def evidence(self):
        return {"backend": "Linux-subreaper-and-pidfd",
                "preexisting_children": [],
                "root_pid": self.root, "root_waits": list(self.root_waits),
                "root_actually_reaped": self.root_reaped,
                "observed_owned_processes": list(self.nodes.values()),
                "signals": list(self.signals), "adopted_actual_reaps": list(self.reaps),
                "remaining_owned": self.scan(),
                "signals_to_preexisting_processes": False}

    def close(self):
        remaining = self.scan()
        for fd in self.handles.values():
            os.close(fd)
        self.handles.clear()
        # A failed bounded recovery keeps subreaper ownership until this
        # wrapper exits; it does not pretend a still-live tool was recovered.
        if self.enabled and not remaining:
            require(self.libc.prctl(36, self.old_subreaper, 0, 0, 0) == 0,
                    "could not restore subreaper state")

class Launch:
    def __init__(self, args):
        self.args = args
        self.started = time.monotonic()
        self.deadline = self.started + BUDGET
        self.cancelled = None
        self.tracked = {}
        self.result_stamp = None
        self.output_claimed = False
        self.terminal_sealed = False
        self.record = {"schema": "tb371fc-hwen-continuation-media-outer-v1",
                       "complete": False, "passed": False, "started_utc": utc(),
                       "wrapper_pid": os.getpid(), "child_started": False,
                       "child_reaped": False, "exit_code": None,
                       "construction_budget_seconds": BUDGET,
                       "owned_cleanup_grace_seconds": TERM_GRACE,
                       "owned_kill_grace_seconds": KILL_GRACE,
                       "owned_final_wait_seconds": FINAL_WAIT,
                       "guest_executed": False, "full_media_export_executed": False,
                       "private_key_read_by_wrapper": False,
                       "continuation_outer_wrapper_required": True}

    def check(self, floor=False):
        if self.cancelled is not None:
            raise InterruptedError("media wrapper interrupted by signal " + str(self.cancelled))
        require(time.monotonic() < self.deadline, "total media construction deadline exceeded")
        if floor:
            require(shutil.disk_usage(LARGE).free >= 5 * 1024**3,
                    "five GiB media running floor reached")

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
        digest(self.args.build_result_sha256)
        digest(self.args.continuation_outer_sha256)
        digest(self.args.wrapper_sha256)
        require(os.geteuid() == 0 and Path(__file__).resolve(strict=True) == SELF,
                "run the reviewed continuation media outer inside the Linux development Docker")
        for path in (PREP, REPO, HERE, LARGE, KERNEL, DT_WORK, CANDIDATE_RECIPE.parent):
            canonical_dir(path)
        self.read(SELF, self.args.wrapper_sha256)
        raw, plan_id = self.read(PLAN, PLAN_SHA)
        plan = json.loads(raw)
        require(plan["schema"] == "tb371fc-hwen-continuation-media-launch-preparation-v1"
                and plan["status"] == "prepared-unbound-not-launched"
                and plan["launchable"] is False
                and plan["candidate"]["completed_receipt_sha256"] is None
                and plan["continuation_outer"]["completed_receipt_sha256"] is None,
                "reviewed unbound continuation plan differs")
        require(plan["work"] == str(MEDIA_WORK) and plan["candidate"]["work"] == str(KERNEL)
                and plan["runtime_dt"]["work"] == str(DT_WORK)
                and plan["continuation_outer"]["receipt"] == str(CANDIDATE_OUTER_RESULT),
                "fixed continuation work paths differ")
        proposed = plan["proposed_outer_orchestration"]
        require(proposed["timeout_seconds"] == BUDGET
                and proposed["termination_grace_seconds"] == TERM_GRACE
                and proposed["log"] == str(LOG) and proposed["wrapper_result"] == str(RESULT),
                "reviewed outer limits or paths differ")
        for name, wanted in plan["public_recipe_identities_checked"].items():
            require(Path(name).name == name and wanted["path"] == str(HERE / name),
                    "canonical shared or historical recipe basename required")
            self.read(HERE / name, payload(wanted))
        expected_controls = {
            str(CANDIDATE_RECIPE): {"bytes": 47975, "sha256": CANDIDATE_SHA},
            str(CANDIDATE_OUTER): {"bytes": 35980, "sha256": CANDIDATE_OUTER_SHA},
            str(MEDIA_RECIPE): {"bytes": 41540, "sha256": MEDIA_SHA}}
        require({name: payload(row) for name, row in plan["continuation_control_identities_checked"].items()}
                == expected_controls, "reviewed continuation source set differs")
        for name, wanted in expected_controls.items():
            self.read(Path(name), wanted)
        sys.path.insert(0, str(HERE))
        self.support = self.load("hwen_recipe_support", HERE / "hwen_recipe_support.py", SUPPORT_SHA)
        self.candidate = self.load("outer_hwen_continuation", CANDIDATE_RECIPE, CANDIDATE_SHA)
        self.media = self.load("outer_hwen_continuation_media", MEDIA_RECIPE, MEDIA_SHA)
        candidate = self.candidate
        require(candidate.WORK == KERNEL and candidate.OUTER == CANDIDATE_OUTER
                and candidate.OUTER_RESULT == CANDIDATE_OUTER_RESULT
                and candidate.SCHEMA == "tb371fc-rpmh-hwen-continuation-v1"
                and candidate.PROFILE == self.media.PROFILE == "r7-native-display-hwen-continuation-v1"
                and self.media.SELF == MEDIA_RECIPE and self.media.MEDIA_WORK == MEDIA_WORK
                and self.media.MEDIA_OUTER_RECIPE == SELF
                and self.media.MEDIA_OUTER_RESULT == RESULT
                and self.media.MEDIA_OUTER_SCHEMA == self.record["schema"]
                and self.media.MEDIA_OUTER_BUDGET == BUDGET,
                "continuation producer/media/outer namespaces or contracts differ")
        require(self.media.ROOT_BASE_SHA == ROOT_BASE_SHA == plan["root_base"]["expected_sha256"]
                and self.media.DT_RECEIPT_SHA == DT_RECEIPT_SHA,
                "fixed base/runtime-DT binding differs")

        # This outer admits exact completed metadata and actual bounded process
        # provenance. The pinned media child revalidates all public payload bytes.
        raw, build_id = self.read(KERNEL / "build-result.json", self.args.build_result_sha256)
        build = json.loads(raw)
        require(build.get("complete") is True and build.get("passed") is True and "error" not in build
                and type(build.get("finished_utc")) is str and bool(build["finished_utc"])
                and "cancelled_signal" in build and build["cancelled_signal"] is None,
                "terminal completed continuation required; checkpoints are not admissible")
        require(build["recipe"] == payload(self.tracked[str(CANDIDATE_RECIPE)])
                and build["support_recipe"] == payload(self.tracked[str(HERE / "hwen_recipe_support.py")])
                and build["bounded_outer_recipe"] == {"path": str(CANDIDATE_OUTER),
                                                       **payload(self.tracked[str(CANDIDATE_OUTER)])},
                "continuation source/helper/outer identity differs")
        raw, signature_id = self.read(KERNEL / "module-signatures.json", build["offline_signature_result"])
        signatures = json.loads(raw)
        raw, abi_id = self.read(KERNEL / "module-abi.json", build["offline_abi_result"])
        abi = json.loads(raw)
        raw, unused = self.read(candidate.PARENT / "build-result.json", candidate.PARENT_ID)
        parent = json.loads(raw)
        raw, unused = self.read(candidate.PARENT_OUTER, candidate.PARENT_OUTER_ID)
        parent_outer = json.loads(raw)
        self.read(candidate.PARENT / "kernel-modules.log", candidate.PARENT_LOG_ID)
        relative = candidate.validate_evidence(build, signatures, abi, parent, parent_outer, terminal=True)
        require(len(relative) == 84 and len(build["commands"]) == 13,
                "continuation module or actual phase cohort differs")
        raw, continuation_outer_id = self.read(CANDIDATE_OUTER_RESULT, self.args.continuation_outer_sha256)
        continuation_outer = json.loads(raw)
        candidate.validate_outer(build, continuation_outer,
                                 {"path": str(KERNEL / "build-result.json"), **payload(build_id)})
        dt_path = DT_WORK / "dt-result.json"
        raw, dt_id = self.read(dt_path, DT_RECEIPT_SHA)
        dt = json.loads(raw)
        require(dt.get("complete") is True and dt.get("passed") is True and "error" not in dt,
                "completed pinned runtime DT required")
        self.read(Path(plan["runtime_dt"]["artifact"]["path"]), payload(plan["runtime_dt"]["artifact"]))
        self.read(Path(plan["bootstrap_receipt"]["path"]), payload(plan["bootstrap_receipt"]))
        base = Path(plan["root_base"]["path"])
        require(base.resolve(strict=True) == base and not base.is_symlink()
                and stamp(base) == plan["root_base"]["observed_stat_only"]
                and stat.S_ISREG(stamp(base)["st_mode"]), "sealed root-base metadata changed")
        self.base = base
        self.base_before = stamp(base)
        outputs = [MEDIA_WORK, LOG, RESULT, RESULT.with_name(RESULT.name + ".writing"), CLAIM]
        outputs += [RESULT.with_name(RESULT.name + ".terminal-draft-%02d" % i) for i in range(1, 4)]
        require(not any(os.path.lexists(path) for path in outputs),
                "fresh continuation media attempt required")
        require(shutil.disk_usage(LARGE).free >= 8 * 1024**3,
                "eight GiB media admission space required")
        argv = list(plan["argv_template"])
        require(argv.count(PLACEHOLDER) == 1 and argv[argv.index(PLACEHOLDER) - 1] == "--build-result-sha256",
                "single explicit continuation receipt argument required")
        argv[argv.index(PLACEHOLDER)] = self.args.build_result_sha256
        require(argv == self.media.media_argv(self.args.build_result_sha256),
                "reviewed producer command differs")
        self.plan, self.build, self.build_id, self.dt_id = plan, build, build_id, dt_id
        self.continuation_outer_id = continuation_outer_id
        self.record.update(
            wrapper_recipe={"path": str(SELF), **payload(self.tracked[str(SELF)])},
            plan=plan_id, argv=argv, work=str(MEDIA_WORK), log_path=str(LOG),
            completed_candidate_receipt=build_id,
            completed_continuation_outer_receipt=continuation_outer_id,
            continuation_outer_wrapper_validated_in_preflight=True,
            signature_receipt=signature_id, abi_receipt=abi_id, runtime_dt_receipt=dt_id,
            candidate_metadata_admitted=True,
            full_candidate_byte_validation_delegated_to_pinned_media_recipe=True,
            admitted_candidate_phase_count=len(build["commands"]),
            admitted_candidate_phases=[{k: row[k] for k in
                ("name", "child_started", "child_reaped", "exit_code")} for row in build["commands"]],
            public_signing_certificate=build["artifacts"]["signing-cert.der"],
            root_base_stat_before=self.base_before, source_before=dict(self.tracked))
        self.check()
        return argv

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
        self.check(floor=True)
        raw, media_id = self.read(MEDIA_WORK / "media-result.json", track=False)
        record = json.loads(raw)
        require(record.get("complete") is True and record.get("passed") is True and "error" not in record
                and type(record.get("finished_utc")) is str and bool(record["finished_utc"])
                and "cancelled_signal" in record and record["cancelled_signal"] is None,
                "child exit 0 is insufficient without terminal completed media receipt")
        self.media.validate_final(record)
        expected_build = {"path": str(KERNEL / "build-result.json"), **payload(self.build_id)}
        expected_dt = {"path": str(DT_WORK / "dt-result.json"), **payload(self.dt_id)}
        expected_outer = {"path": str(CANDIDATE_OUTER_RESULT), **payload(self.continuation_outer_id)}
        require(record["kernel_build"] == expected_build and record["runtime_dt_derivation"] == expected_dt
                and record["continuation_outer"] == expected_outer
                and record["continuation_recipe"] == {"path": str(CANDIDATE_RECIPE),
                                                       **payload(self.tracked[str(CANDIDATE_RECIPE)])},
                "media receipt bound to different continuation or runtime inputs")
        for key, path in (("recipe", MEDIA_RECIPE),
                          ("support_recipe", HERE / "hwen_recipe_support.py"),
                          ("source_algorithms", HERE / "build_native_display_media.py"),
                          ("source_whitelist", HERE / "native-display-initramfs-sources.json")):
            require(record[key] == payload(self.tracked[str(path)]), "media algorithm identity differs")
        require(record["public_signing_certificate"] == self.build["artifacts"]["signing-cert.der"],
                "media public certificate differs")
        outputs = {}
        for key, path_string in self.plan["expected_four_public_paths"].items():
            path = Path(path_string)
            now = stamp(path)
            require(record[key]["path"] == path_string and path.resolve(strict=True) == path
                    and stat.S_ISREG(now["st_mode"]) and now["st_nlink"] == 1
                    and now == record[key]["stat"] and now["st_size"] == record[key]["bytes"],
                    "media output namespace/stat differs: " + key)
            outputs[key] = {"path": path_string, **payload(record[key]), "stat": now,
                            "wrapper_verification": "receipt identity plus current stat; no duplicate full payload hash"}
        self.record.update(media_receipt=media_id, media_phase_count=len(record["commands"]),
                           media_receipt_contract_validated=True, public_outputs=outputs)

    def run(self):
        handlers = {}
        receipt_written = False
        def cancel(number, unused):
            if self.terminal_sealed:
                return
            if self.cancelled is None:
                self.cancelled = number
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            handlers[number] = signal.signal(number, cancel)
        try:
            argv = self.preflight()
            os.umask(0o077)
            write_new(CLAIM, (json.dumps({"wrapper_pid": os.getpid(), "started_utc": utc(),
                                         "wrapper_sha256": self.args.wrapper_sha256,
                                         "completed_build_receipt_sha256": self.args.build_result_sha256},
                                        sort_keys=True, indent=2) + "\n").encode())
            self.output_claimed = True
            self.checkpoint(first=True)
            self.run_child(argv)
            self.validate_media()
            after = {}
            for name, wanted in self.tracked.items():
                unused, row = self.read(Path(name), payload(wanted), track=False)
                require(row == wanted, "public source changed during media construction")
                after[name] = row
            require(stamp(self.base) == self.base_before, "sealed root-base source metadata changed")
            self.record.update(source_after=after, source_before_after_equal=after == self.tracked,
                               root_base_stat_after=stamp(self.base), root_base_metadata_unchanged=True)
            self.check(floor=True)
            self.record.update(complete=True, passed=True)
        except BaseException as error:
            self.record.update(complete=False, passed=False, error=repr(error))
        finally:
            # Failure evidence is also collected with Python integers. This is
            # bounded public metadata collection, not another construction phase.
            if self.output_claimed and "source_after" not in self.record:
                after, errors = {}, {}
                for name in self.tracked:
                    try:
                        unused, after[name] = self.read(Path(name), track=False, bounded=False)
                    except BaseException as error:
                        errors[name] = repr(error)
                self.record.update(source_before=dict(self.tracked), source_after=after,
                                   source_before_after_equal=not errors and after == self.tracked)
                if errors:
                    self.record["source_after_errors"] = errors
                try:
                    self.record["root_base_stat_after"] = stamp(self.base)
                    self.record["root_base_metadata_unchanged"] = stamp(self.base) == self.base_before
                except BaseException as error:
                    self.record["root_base_after_error"] = repr(error)
            failed_receipt = MEDIA_WORK / "media-result.json"
            if self.output_claimed and not self.record["passed"] and os.path.lexists(failed_receipt):
                try:
                    raw, info = self.read(failed_receipt, track=False, bounded=False)
                    failed = json.loads(raw)
                    self.record["media_receipt_on_failure"] = info
                    self.record["media_status_on_failure"] = {
                        "complete": failed.get("complete"), "passed": failed.get("passed"),
                        "error": failed.get("error"),
                        "commands": [{k: row.get(k) for k in ("name", "pid", "child_started",
                                     "child_reaped", "exit_code", "error")}
                                     for row in failed.get("commands", [])]}
                except BaseException as error:
                    self.record["failed_media_receipt_read_error"] = repr(error)
            if self.output_claimed:
                try:
                    if LOG.exists():
                        unused, info = self.read(LOG, track=False, bounded=False, limit=LOG_LIMIT)
                        self.record["log_identity"] = info
                except BaseException as error:
                    self.record.update(complete=False, passed=False, log_identity_error=repr(error))
                    self.record.setdefault("error", "outer log identity failed: " + repr(error))
            if self.output_claimed:
                receipt_written = self.publish_terminal()
            else:
                self.terminal_outcome()
            for number, old in handlers.items():
                signal.signal(number, old)
            print(json.dumps({"schema": self.record["schema"], "complete": self.record["complete"],
                              "passed": self.record["passed"], "child_started": self.record["child_started"],
                              "exit_code": self.record["exit_code"], "child_reaped": self.record["child_reaped"],
                              "already_reaped_ECHILD": self.record.get("already_reaped_ECHILD"),
                              "result": str(RESULT) if self.output_claimed else None,
                              "receipt_written": receipt_written, "error": self.record.get("error"),
                              "receipt_write_error": self.record.get("receipt_write_error")}), flush=True)
        return 0 if self.record["passed"] and receipt_written else 1

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-result-sha256", required=True)
    parser.add_argument("--wrapper-sha256", required=True)
    parser.add_argument("--continuation-outer-sha256", required=True)
    args = parser.parse_args()
    raise SystemExit(Launch(args).run())

if __name__ == "__main__":
    main()
