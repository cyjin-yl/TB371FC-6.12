#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reconstruct the historical public baseline from the surviving HWEN source.

This is a new, separately qualified source tree. It does not resume a build,
copy an output cache, inspect a private key, construct media, or start a guest.
The original source is read only. A separately pinned bounded outer is required.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import math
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
ROOT = Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP = ROOT / "hwen-baseline-recovery-preparation01"
SELF = PREP / "recover_baseline.py"
OUTER = PREP / "run_recovery.py"
REPO = ROOT / "ktz-sync-repo02"
HERE = REPO / "scripts/research/system-kernel/research7-rpmh-clock"
LARGE = Path("/build-hwen-91bf")
PARENT = LARGE / "r7-rpmh-clock-display-hwen-91bf-01"
SOURCE = PARENT / "linux"
WORK = ROOT / "recovered-baseline01"
TARGET = WORK / "linux"
CLAIM = ROOT / "recovered-baseline01-launch.json"
OUTER_RESULT = ROOT / "recovered-baseline01-wrapper-result.json"
FD_SOURCE = ROOT / "hwen-owned-tree-fd-preparation01/owned_tree.py"
FD_PROOF = LARGE / "hwen-owned-tree-fd-selfcheck-02/result.json"
SCHEMA = "tb371fc-hwen-baseline-source-recovery-v1"
OUTER_SCHEMA = "tb371fc-hwen-baseline-source-recovery-outer-v1"
CLAIM_SCHEMA = "tb371fc-hwen-baseline-source-recovery-launch-v1"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
LEGACY_SHA = "de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"
SUPPORT_ID = {"bytes":9459, "sha256":SUPPORT_SHA}
LEGACY_ID = {"bytes":33925, "sha256":LEGACY_SHA}
FD_SOURCE_ID = {"bytes":13904, "sha256":"5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"}
FD_PROOF_ID = {"bytes":138884, "sha256":"c4702b3e1fe10745ffbcda2739458bd03d48062e5ea37a4b8bb49974a4387afe"}
PARENT_ID = {"bytes":25644, "sha256":"281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"}
SOURCE_ID = {"bytes":17407395, "sha256":"7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
BASELINE_ID = {"bytes":17407164, "sha256":"e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"}
PATCH_REL = "mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch"
PATCH = REPO / PATCH_REL
PATCH_ID = {"bytes":5513, "sha256":"139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"}
PREPARE_REFERENCE = REPO / "scripts/research/display/prepare_ktz_hwen.py"
PREPARE_ID = {"bytes":5951, "sha256":"66c5997e570d4d2f61a9a74ef53a8158732f7a62964cedac0f6d0fb6bcc6c593"}
DTS_REL = "arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"
DTS_ID = {"bytes":1492, "sha256":"a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"}
CHANGED = {
 "drivers/video/backlight/tb371fc-ktz8866.c":
  {"bytes":6172, "sha256":"eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"},
 "drivers/video/backlight/Kconfig":
  {"bytes":14544, "sha256":"c293ee45e23f5d117f457d06d2b99a60772202fbc1d71c98105ec150ecec7f4c"},
}
RESTORED = {
 "drivers/video/backlight/tb371fc-ktz8866.c":
  {"bytes":5311, "sha256":"5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59"},
 "drivers/video/backlight/Kconfig":
  {"bytes":14531, "sha256":"3923e7bb7be44bef64c1eb5241101cf4d7b1dd95710e5c5ee6ea7e59a72df5d6"},
}
TOTAL_SECONDS = 21600
PHASE_SECONDS = 7200
PATCH_SECONDS = 60
SPACE_FLOOR = 12 * 1024**3
LOG_LIMIT = 64 * 1024**2
PHASES = ["verify-source", "copy-source", "verify-copy-isolation",
          "reverse-hwen-patch", "verify-baseline"]
GROUPS = {"source":{"seconds":7200, "phases":["verify-source"]},
          "copy":{"seconds":7200, "phases":["copy-source","verify-copy-isolation"]},
          "patch":{"seconds":60, "phases":["reverse-hwen-patch"]},
          "final":{"seconds":7200, "phases":["verify-baseline"]}}

# The frozen support is imported only for its public helpers. Its unbounded
# Runner.run implementation is not used: the reviewed bounded override follows.
if hashlib.sha256((HERE/"hwen_recipe_support.py").read_bytes()).hexdigest() != SUPPORT_SHA:
    raise RuntimeError("frozen public support recipe differs")
sys.path.insert(0, str(HERE))
from hwen_recipe_support import (Runner as FrozenRunner, canonical_dir, identity,
    isolated_copy, pin, read_json, require, save, stamp, utc)
pin(HERE/"hwen_recipe_support.py", SUPPORT_ID)

class Runner(FrozenRunner):
    def checkpoint(self):
        save(self.work/"recovery-result.json", self.record)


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
    target = WORK / "recovery-result.json"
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


def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value),
            "explicit lowercase SHA256 is required")
    return value

def payload(value):
    return {key:value[key] for key in ("bytes","sha256")}

def public(path, wanted=None, limit=32*1024**2):
    path=Path(path)
    before=stamp(path)
    require(path.is_absolute() and path.resolve(strict=True)==path and not path.is_symlink()
            and stat.S_ISREG(before["st_mode"]) and before["st_nlink"]==1
            and before["st_uid"]==before["st_gid"]==0
            and 0<=before["st_size"]<=limit, "bounded canonical ordinary public input required")
    raw=path.read_bytes()
    require(stamp(path)==before and len(raw)==before["st_size"], "public input changed while reading")
    row={"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":before}
    if wanted is not None:
        require(payload(row)==wanted if type(wanted) is dict else row["sha256"]==wanted,
                "public input pin differs: "+str(path))
    return raw,row

def descriptor(path, wanted):
    return {"path":str(path),**wanted}

def process_identity(pid):
    raw=Path("/proc/%d/stat"%pid).read_text()
    fields=raw[raw.rindex(")")+2:].split()
    return {"pid":pid,"starttime_ticks":int(fields[19])}

def write_new_json(path,value):
    raw=(json.dumps(value,sort_keys=True,indent=2)+"\n").encode()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    return {"path":str(path),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"stat":stamp(path)}

def fixed_root():
    canonical_dir(ROOT)
    row=stamp(ROOT)
    require([row[k] for k in ("st_dev","st_ino","st_mode","st_uid","st_gid")]
            ==[113,21981681,16832,0,0], "fixed recovery root instance changed")
    return row

def control_inputs():
    return {
      str(SELF):None, str(OUTER):None,
      str(HERE/"hwen_recipe_support.py"):SUPPORT_ID,
      str(HERE/"build_rpmh_candidate.py"):LEGACY_ID,
      str(PATCH):PATCH_ID, str(PREPARE_REFERENCE):PREPARE_ID,
      str(FD_SOURCE):FD_SOURCE_ID, str(FD_PROOF):FD_PROOF_ID,
      str(PARENT/"build-result.json"):PARENT_ID,
    }

def qualify_controls(recipe_sha,wrapper_sha):
    rows={}
    for name,wanted in control_inputs().items():
        if name==str(SELF):wanted=digest(recipe_sha)
        elif name==str(OUTER):wanted=digest(wrapper_sha)
        raw,row=public(Path(name),wanted)
        rows[name]=row
        if name==str(PARENT/"build-result.json"):
            parent=json.loads(raw)
            require(parent.get("passed") is False and parent.get("complete") is False
                    and parent.get("source_inventory")==SOURCE_ID
                    and parent.get("baseline_source_inventory",{}).get("sha256")==BASELINE_ID["sha256"],
                    "historical failed parent/source lineage differs")
        if name==str(FD_PROOF):
            proof=json.loads(raw)
            require(proof.get("passed") is True and proof.get("complete") is True
                    and proof.get("case_count")==4, "exact actual four-case FD qualification is required")
    return rows

def expected_baseline(source_inventory):
    require(type(source_inventory) is dict and 0<len(source_inventory)<200000,
            "source inventory shape differs")
    for rel,wanted in {**CHANGED,DTS_REL:DTS_ID}.items():
        require(source_inventory.get(rel)=={"type":"file","executable":False,**wanted},
                "inverse delta input differs: "+rel)
    baseline=dict(source_inventory)
    for rel,wanted in RESTORED.items():
        baseline[rel]={"type":"file","executable":False,**wanted}
    del baseline[DTS_REL]
    # The exact frozen writer serializes this way; this is only a metadata
    # inverse check. It never substitutes for the final real filesystem walk.
    raw=(json.dumps(baseline,sort_keys=True,indent=2)+"\n").encode()
    require({"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}==BASELINE_ID,
            "three-file metadata inverse does not yield the pinned baseline")
    return baseline

def phase_argv(name, *, producer=None, copy_admission_sha=None):
    inventory=lambda source,output:["python3","-B",str(HERE/"hwen_recipe_support.py"),
        "inventory","--legacy",str(HERE/"build_rpmh_candidate.py"),
        "--source",str(source),"--output",str(WORK/output)]
    if name=="verify-source":
        return inventory(SOURCE,"source-before.json")
    if name=="copy-source":
        return ["cp","-a","--reflink=auto","--",str(SOURCE),str(TARGET)]
    if name=="verify-copy-isolation":
        require(type(producer) is dict and set(producer)=={"pid","starttime_ticks"},
                "exact producer process identity required")
        return ["python3","-B",str(SELF),"--verify-copy-isolation",
                "--producer-pid",str(producer["pid"]),
                "--producer-starttime",str(producer["starttime_ticks"]),
                "--copy-admission-sha256",digest(copy_admission_sha)]
    if name=="reverse-hwen-patch":
        return ["patch","--batch","--fuzz=0","--no-backup-if-mismatch","--reverse",
                "--directory",str(TARGET),"-p1","-i",str(PATCH)]
    if name=="verify-baseline":
        return inventory(TARGET,"baseline-source-inventory.json")
    raise ValueError("unsupported recovery phase")

def producer_argv(recipe_sha,wrapper_sha,launch_sha):
    return ["nice","-n","10","ionice","-c","2","-n","7","python3","-u","-B",str(SELF),
            "--recipe-sha256",digest(recipe_sha),"--wrapper-sha256",digest(wrapper_sha),
            "--launch-sha256",digest(launch_sha)]

def admit_launch(args):
    require(Path(__file__).resolve(strict=True)==SELF and os.geteuid()==0,
            "reviewed recovery producer in the fixed development container required")
    public(SELF,digest(args.recipe_sha256));public(OUTER,digest(args.wrapper_sha256))
    raw,_=public(CLAIM,digest(args.launch_sha256),limit=65536);claim=json.loads(raw)
    require(claim.get("schema")==CLAIM_SCHEMA
            and claim.get("recipe_sha256")==args.recipe_sha256
            and claim.get("wrapper_sha256")==args.wrapper_sha256
            and claim.get("work")==str(WORK) and claim.get("source")==str(SOURCE)
            and claim.get("target")==str(TARGET) and claim.get("budget_seconds")==TOTAL_SECONDS
            and claim.get("source_inventory")==SOURCE_ID and claim.get("baseline_inventory")==BASELINE_ID,
            "dedicated recovery outer claim differs")
    require(claim.get("wrapper_identity")==process_identity(os.getppid()),
            "producer is not a child of the exact live bounded outer")
    require(type(claim.get("deadline_monotonic_ns")) is int
            and time.monotonic_ns()<claim["deadline_monotonic_ns"]
            <=time.monotonic_ns()+TOTAL_SECONDS*10**9, "invalid shared outer deadline")
    require(os.getpriority(os.PRIO_PROCESS,0)==10,"producer must inherit nice 10")
    fixed_root()
    for path in (PREP,REPO,HERE,LARGE,PARENT,SOURCE):canonical_dir(path)
    require(WORK.parent==ROOT and not os.path.lexists(WORK),"fresh exclusive recovery work required")
    require(shutil.disk_usage(LARGE).free>=SPACE_FLOOR,"12 GiB admission floor required")
    return claim

def verify_copy_worker(args):
    require(Path(__file__).resolve(strict=True)==SELF and os.geteuid()==0,
            "fixed reviewed isolation worker required")
    who={"pid":args.producer_pid,"starttime_ticks":args.producer_starttime}
    require(who==process_identity(os.getppid()),"isolation worker must belong to its live producer")
    raw,_=public(WORK/"copy-admission.json",digest(args.copy_admission_sha256),limit=1024**2)
    record=json.loads(raw)
    require(record.get("schema")=="tb371fc-hwen-baseline-copy-admission-v1"
            and record.get("producer_identity")==who
            and record.get("source_before_copy_qualified") is True
            and record.get("source")==str(SOURCE) and record.get("target")==str(TARGET)
            and record.get("source_inventory")==SOURCE_ID,
            "isolation worker requires the immutable copy admission")
    copied=record.get("copy_command",{})
    require(copied.get("name")=="copy-source" and copied.get("argv")==phase_argv("copy-source")
            and copied.get("child_started") is True and copied.get("child_reaped") is True
            and type(copied.get("exit_code")) is int and copied["exit_code"]==0
            and "error" not in copied, "copy must really finish before isolation")
    raw,_=public(CLAIM,record["outer_launch"]["sha256"],limit=65536);claim=json.loads(raw)
    require(claim.get("schema")==CLAIM_SCHEMA
            and claim.get("wrapper_identity")==process_identity(record["outer_identity"]["pid"])
            and claim.get("deadline_monotonic_ns")==record["deadline_monotonic_ns"],
            "live recovery outer is required during isolation")
    raw,_=public(WORK/"source-before.json",SOURCE_ID)
    inventory=json.loads(raw)
    expected_baseline(inventory)
    before=stamp(SOURCE);target_before=stamp(TARGET)
    result=isolated_copy(SOURCE,TARGET,inventory)
    require(stamp(SOURCE)==before and stamp(TARGET)==target_before,
            "source/target root metadata changed during isolation")
    require(process_identity(who["pid"])==who,"producer disappeared during isolation")
    value={"schema":"tb371fc-hwen-baseline-copy-isolation-v1",
           "complete":True,"passed":True,"source":str(SOURCE),"target":str(TARGET),
           "source_inventory":SOURCE_ID,"inventory_entry_count":len(inventory),
           **result,"source_root":before,"target_root":target_before,
           "frozen_helper":descriptor(HERE/"hwen_recipe_support.py",SUPPORT_ID),
           "finished_utc":utc()}
    write_new_json(WORK/"copy-isolation.json",value)
    print(json.dumps({"passed":True,"inventory_entry_count":len(inventory),
                      "ordinary_files":result["ordinary_files_with_distinct_input_inodes"]}),flush=True)
    return 0

def validate_owned_tree(tree):
    require(type(tree) is dict and tree.get("backend")=="Linux-subreaper-and-pidfd"
            and tree.get("root_actually_reaped") is True and tree.get("preexisting_children")==[]
            and tree.get("remaining_owned")==[] and tree.get("signals_to_preexisting_processes") is False
            and tree.get("pidfd_evidence_precedes_final_close") is True
            and tree.get("open_owned_pidfd_count")==0 and tree.get("pidfd_errors")==[]
            and tree.get("scan_errors")==[], "normal actual process/FD closure is required")
    nodes=tree.get("observed_owned_processes")
    life=tree.get("pidfd_lifecycle")
    require(type(nodes) is list and len(nodes)>0 and tree.get("historical_node_count")==len(nodes)
            and type(life) is dict, "complete process history is required")
    for key in ("owned_opened","owned_closed","retired_on_poll_exit","retired_after_actual_wait","closed_at_finalization"):
        require(type(life.get(key)) is int and life[key]>=0,"typed FD lifecycle counter required")
    require(life["owned_opened"]==life["owned_closed"]==len(nodes)
            and life["retired_on_poll_exit"]+life["retired_after_actual_wait"]==life["owned_closed"]
            and life["closed_at_finalization"]==0,"owned FD closure differs")
    for node in nodes:
        retirement=node.get("pidfd_retirement",{})
        reason=retirement.get("reason")
        require(reason in ("pidfd-poll-exit","waitpid-reaped","Popen.wait-reaped"),
                "every historical node needs exit/wait retirement evidence")
        if reason=="pidfd-poll-exit":
            events=retirement.get("poll_events")
            require(type(events) is int and events>0 and events&17 and not events&32,
                    "typed process-exit poll evidence required")
        else:
            require(node.get("actually_reaped_by_outer") is True,
                    "wait retirement requires actual outer reap")
    require(any(row.get("called")=="Popen.wait" and row.get("exit_code")==0
                and type(row.get("timeout_seconds")) in (int,float)
                and 0<row["timeout_seconds"]<=1 for row in tree.get("root_waits",[])),
            "bounded actual normal producer wait is required")

def validate_producer(record, *, terminal=True):
    require(record.get("schema")==SCHEMA and record.get("work")==str(WORK)
            and record.get("source")==str(SOURCE) and record.get("target")==str(TARGET),
            "fixed baseline recovery namespace differs")
    if terminal:
        require(record.get("complete") is True and record.get("passed") is True
                and "error" not in record and record.get("cancelled_signal") is None
                and type(record.get("finished_utc")) is str
                and type(record.get("elapsed_seconds")) in (int,float)
                and math.isfinite(record["elapsed_seconds"]) and 0<=record["elapsed_seconds"]<TOTAL_SECONDS,
                "completed bounded baseline source recovery required")
    require(record.get("construction_budget_seconds")==TOTAL_SECONDS
            and record.get("space_floor_bytes")==SPACE_FLOOR
            and record.get("phase_log_limit_bytes")==LOG_LIMIT
            and record.get("target_initially_absent") is True
            and record.get("exclusive_work_created") is True
            and record.get("source_before_copy_qualified") is True
            and record.get("source_inventory")==SOURCE_ID
            and record.get("baseline_inventory")==BASELINE_ID
            and record.get("metadata_inverse_contract_matches_expected_baseline") is True,
            "actual inventory/namespace admission differs")
    for field in ("source_modified_by_recipe","output_cache_opened_or_copied","private_key_opened",
                  "kernel_or_modules_built","media_constructed","guest_executed",
                  "source_whole_tree_rehashed_after_copy"):
        require(record.get(field) is False,"unsupported recovery claim: "+field)
    require(record.get("parent_failure")==descriptor(PARENT/"build-result.json",PARENT_ID)
            and record.get("fd_component")==descriptor(FD_SOURCE,FD_SOURCE_ID)
            and record.get("fd_actual_qualification")==descriptor(FD_PROOF,FD_PROOF_ID),
            "recovery/FD historical lineage differs")
    rows=record.get("commands",[])
    who=record.get("producer_identity")
    require([row.get("name") for row in rows]==PHASES,"five actual recovery commands required")
    for row in rows:
        ceiling=PATCH_SECONDS if row["name"]=="reverse-hwen-patch" else PHASE_SECONDS
        require(row.get("argv")==phase_argv(row["name"],producer=who,
                    copy_admission_sha=record.get("copy_admission",{}).get("sha256"))
                and row.get("child_started") is True and row.get("child_reaped") is True
                and type(row.get("exit_code")) is int and row["exit_code"]==0
                and "error" not in row and not row.get("termination_requested")
                and not row.get("direct_child_unreaped")
                and type(row.get("timeout_seconds")) in (int,float)
                and math.isfinite(row["timeout_seconds"]) and 0<row["timeout_seconds"]<=ceiling
                and row.get("log_limit_bytes")==LOG_LIMIT
                and type(row.get("log",{}).get("bytes")) is int
                and 0<=row["log"]["bytes"]<=LOG_LIMIT,
                "recovery phase did not finish normally with exact arguments")
        digest(row["log"]["sha256"])
    actual_groups=record.get("groups",{})
    require(set(actual_groups)==set(GROUPS),"exact bounded phase groups required")
    for name,expected in GROUPS.items():
        group=actual_groups[name]
        require(group.get("seconds")==expected["seconds"] and group.get("phases")==expected["phases"]
                and all(type(group.get(key)) is int for key in ("started_monotonic_ns","deadline_monotonic_ns","finished_monotonic_ns"))
                and group["started_monotonic_ns"]<group["finished_monotonic_ns"]<=group["deadline_monotonic_ns"]
                and group["deadline_monotonic_ns"]-group["started_monotonic_ns"]==expected["seconds"]*10**9,
                "shared phase-group deadline differs: "+name)
    isolation=record.get("copy_isolation",{})
    require(isolation.get("all_inventory_entries_have_distinct_input_inodes") is True
            and type(isolation.get("ordinary_files_with_distinct_input_inodes")) is int
            and isolation["ordinary_files_with_distinct_input_inodes"]>0
            and isolation.get("inventory_entry_count")==record.get("source_entry_count"),
            "real full-entry copy inode isolation is required")
    require(record.get("reverse_patch",{}).get("patch")==descriptor(PATCH,PATCH_ID)
            and record["reverse_patch"].get("before")==CHANGED
            and record["reverse_patch"].get("after")==RESTORED
            and record.get("removed_dts",{}).get("path")==str(TARGET/DTS_REL)
            and payload(record["removed_dts"])==DTS_ID
            and record["removed_dts"].get("unlink_returned") is True
            and record["removed_dts"].get("absent_after") is True,
            "only the exact inverse patch and added DTS may be removed")
    require(record.get("source_delta_files_before")=={**CHANGED,DTS_REL:DTS_ID}
            and record.get("source_delta_files_after")==record["source_delta_files_before"]
            and record.get("source_root_before")==record.get("source_root_after")
            and record.get("control_inputs_before")==record.get("control_inputs_after"),
            "preserved source/control metadata or three public source files changed")
    require(type(record.get("target_root_final")) is dict
            and record.get("final_inventory_generated_from_actual_target") is True,
            "actual reconstructed filesystem inventory is required")

def validate_recovery(record,outer,producer_receipt_id):
    """Pure metadata qualification; never copy, hash payload trees, or spawn."""
    validate_producer(record)
    require(type(producer_receipt_id) is dict
            and producer_receipt_id.get("path")==str(WORK/"recovery-result.json")
            and type(producer_receipt_id.get("bytes")) is int and producer_receipt_id["bytes"]>0,
            "exact producer receipt descriptor required")
    digest(producer_receipt_id.get("sha256"))
    require(outer.get("schema")==OUTER_SCHEMA and outer.get("complete") is True
            and outer.get("passed") is True and "error" not in outer
            and outer.get("cancelled_signal") is None and outer.get("child_started") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"]==0
            and outer.get("child_reaped") is True
            and outer.get("already_reaped_ECHILD") is True and outer.get("owned_tree_recovered") is True
            and not outer.get("termination_requested") and "owned_cleanup_error" not in outer
            and outer.get("construction_budget_seconds")==TOTAL_SECONDS
            and outer.get("owned_cleanup_grace_seconds")==60
            and outer.get("owned_kill_grace_seconds")==10 and outer.get("owned_final_wait_seconds")==1,
            "completed bounded outer and normal actual child closure are required")
    require(type(outer.get("elapsed_seconds")) in (int,float)
            and math.isfinite(outer["elapsed_seconds"]) and 0<=outer["elapsed_seconds"]<TOTAL_SECONDS
            and type(outer.get("ended_utc")) is str,"outer terminal time boundary differs")
    exact_id={key:producer_receipt_id[key] for key in ("path","bytes","sha256")}
    require(outer.get("completed_recovery_receipt")==exact_id
            and outer.get("reconstruction_contract_validated") is True
            and outer.get("phase_count")==5 and outer.get("source_before_after_equal") is True
            and outer.get("source_before")==outer.get("source_after")
            and outer.get("producer_recipe")==descriptor(SELF,record["recipe"])
            and outer.get("wrapper_recipe")==record["bounded_outer_recipe"],
            "outer/producer/control identity binding differs")
    require(outer.get("target_root")==record["target_root_final"]
            and outer.get("source_inventory")==SOURCE_ID and outer.get("baseline_inventory")==BASELINE_ID
            and outer.get("fd_component")==descriptor(FD_SOURCE,FD_SOURCE_ID)
            and outer.get("fd_actual_qualification")==descriptor(FD_PROOF,FD_PROOF_ID),
            "outer target/inventory/FD binding differs")
    validate_owned_tree(outer.get("process_tree"))
    return {"source":str(SOURCE),"reconstructed_baseline":str(TARGET),
            "inventory":descriptor(WORK/"baseline-source-inventory.json",BASELINE_ID),
            "source_before":descriptor(WORK/"source-before.json",SOURCE_ID),
            "target_root":record["target_root_final"],"source_receipt":exact_id,
            "copy_isolation":record["copy_isolation"],"physical_source_recovery":True,
            "kernel_or_modules_built":False,"private_key_opened":False}

def recover(args):
    started=time.monotonic()
    claim=admit_launch(args)
    controls=qualify_controls(args.recipe_sha256,args.wrapper_sha256)
    source_root=stamp(SOURCE)
    WORK.mkdir(mode=0o700)
    record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":utc(),
      "work":str(WORK),"source":str(SOURCE),"target":str(TARGET),
      "recipe":payload(controls[str(SELF)]),
      "bounded_outer_recipe":descriptor(OUTER,payload(controls[str(OUTER)])),
      "outer_launch":public(CLAIM,args.launch_sha256,limit=65536)[1],
      "outer_identity":claim["wrapper_identity"],
      "producer_identity":process_identity(os.getpid()),
      "deadline_monotonic_ns":claim["deadline_monotonic_ns"],
      "parent_failure":descriptor(PARENT/"build-result.json",PARENT_ID),
      "fd_component":descriptor(FD_SOURCE,FD_SOURCE_ID),
      "fd_actual_qualification":descriptor(FD_PROOF,FD_PROOF_ID),
      "construction_budget_seconds":TOTAL_SECONDS,"space_floor_bytes":SPACE_FLOOR,
      "phase_log_limit_bytes":LOG_LIMIT,"groups":{},"commands":[],
      "source_root_before":source_root,"control_inputs_before":controls,
      "target_initially_absent":not os.path.lexists(TARGET),"exclusive_work_created":True,
      "source_modified_by_recipe":False,"output_cache_opened_or_copied":False,
      "private_key_opened":False,"kernel_or_modules_built":False,"media_constructed":False,
      "guest_executed":False,"source_whole_tree_rehashed_after_copy":False}
    env={"PATH":"/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
         "LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}
    runner=ContinuationRunner(WORK,record,env,claim["deadline_monotonic_ns"])
    published=False
    def begin(name):
        runner.check()
        now=time.monotonic_ns()
        record["groups"][name]={**GROUPS[name],"started_monotonic_ns":now,
          "deadline_monotonic_ns":now+GROUPS[name]["seconds"]*10**9}
    def remaining(name):
        runner.check()
        value=(record["groups"][name]["deadline_monotonic_ns"]-time.monotonic_ns())/10**9
        require(math.isfinite(value) and value>0,"recovery group deadline expired: "+name)
        return value
    def finish(name):
        remaining(name);record["groups"][name]["finished_monotonic_ns"]=time.monotonic_ns()
    def phase(name,group):
        runner.run(name,phase_argv(name,producer=record["producer_identity"],
                   copy_admission_sha=record.get("copy_admission",{}).get("sha256")),
                   timeout=min(PHASE_SECONDS,remaining(group)),limit=LOG_LIMIT)
    def small_rows(root,wants):
        return {rel:payload(public(root/rel,wanted,limit=65536)[1]) for rel,wanted in wants.items()}
    runner.install()
    try:
        runner.checkpoint()
        begin("source")
        phase("verify-source","source")
        raw,source_id=public(WORK/"source-before.json",SOURCE_ID)
        source_inventory=json.loads(raw)
        expected_baseline(source_inventory)
        record.update(source_inventory=SOURCE_ID,source_entry_count=len(source_inventory),
                      source_inventory_identity=source_id,source_before_copy_qualified=True,
                      metadata_inverse_contract_matches_expected_baseline=True,
                      source_delta_files_before=small_rows(SOURCE,{**CHANGED,DTS_REL:DTS_ID}))
        finish("source");runner.checkpoint()
        begin("copy")
        require(not os.path.lexists(TARGET),"new target must still be absent before cp")
        phase("copy-source","copy")
        # This immutable marker avoids racing the runner post-Popen checkpoint.
        copy_admission={"schema":"tb371fc-hwen-baseline-copy-admission-v1",
          "producer_identity":record["producer_identity"],"outer_identity":record["outer_identity"],
          "outer_launch":record["outer_launch"],"deadline_monotonic_ns":record["deadline_monotonic_ns"],
          "source":str(SOURCE),"target":str(TARGET),"source_inventory":SOURCE_ID,
          "source_before_copy_qualified":True,"copy_command":record["commands"][-1]}
        record["copy_admission"]=write_new_json(WORK/"copy-admission.json",copy_admission)
        phase("verify-copy-isolation","copy")
        raw,isolation_id=public(WORK/"copy-isolation.json",limit=1024**2)
        isolation=json.loads(raw)
        expected_files=sum(row.get("type")=="file" for row in source_inventory.values())
        require(isolation.get("schema")=="tb371fc-hwen-baseline-copy-isolation-v1"
                and isolation.get("complete") is True and isolation.get("passed") is True
                and isolation.get("source")==str(SOURCE) and isolation.get("target")==str(TARGET)
                and isolation.get("source_inventory")==SOURCE_ID
                and isolation.get("inventory_entry_count")==len(source_inventory)
                and isolation.get("ordinary_files_with_distinct_input_inodes")==expected_files
                and isolation.get("all_inventory_entries_have_distinct_input_inodes") is True,
                "full-entry distinct-inode copy verification failed")
        record["copy_isolation"]={key:isolation[key] for key in
             ("inventory_entry_count","ordinary_files_with_distinct_input_inodes",
              "all_inventory_entries_have_distinct_input_inodes")}
        record["copy_isolation_receipt"]=isolation_id
        finish("copy");runner.checkpoint()
        begin("patch")
        before=small_rows(TARGET,CHANGED)
        _,dts_before=public(TARGET/DTS_REL,DTS_ID,limit=65536)
        phase("reverse-hwen-patch","patch")
        after=small_rows(TARGET,RESTORED)
        remaining("patch")
        require(stamp(TARGET/DTS_REL)==dts_before["stat"],"new copied DTS changed before unlink")
        (TARGET/DTS_REL).unlink()
        require(not os.path.lexists(TARGET/DTS_REL),"copied HWEN-only DTS was not removed")
        record["reverse_patch"]={"patch":descriptor(PATCH,PATCH_ID),"before":before,"after":after}
        record["removed_dts"]={**dts_before,"unlink_returned":True,"absent_after":True,"finished_utc":utc()}
        finish("patch");runner.checkpoint()
        begin("final")
        phase("verify-baseline","final")
        raw,baseline_id=public(WORK/"baseline-source-inventory.json",BASELINE_ID)
        require(json.loads(raw)==expected_baseline(source_inventory),"real target inventory differs from exact inverse")
        record.update(baseline_inventory=BASELINE_ID,baseline_inventory_identity=baseline_id,
                      final_inventory_generated_from_actual_target=True,
                      source_delta_files_after=small_rows(SOURCE,{**CHANGED,DTS_REL:DTS_ID}),
                      source_root_after=stamp(SOURCE),target_root_final=stamp(TARGET))
        finish("final")
        record["control_inputs_after"]=qualify_controls(args.recipe_sha256,args.wrapper_sha256)
        validate_producer(record,terminal=False)
        runner.check()
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        record["cancelled_signal"]=runner.cancelled
        published=publish_producer(record,runner,started)
        runner.close()
        print(json.dumps({"schema":SCHEMA,"complete":record["complete"],"passed":record["passed"],
                          "published":published,"result":str(WORK/"recovery-result.json"),
                          "error":record.get("error"),"receipt_write_error":record.get("receipt_write_error")}),flush=True)
    return 0 if published and record["passed"] else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe-sha256")
    parser.add_argument("--wrapper-sha256")
    parser.add_argument("--launch-sha256")
    parser.add_argument("--verify-copy-isolation",action="store_true")
    parser.add_argument("--producer-pid",type=int)
    parser.add_argument("--producer-starttime",type=int)
    parser.add_argument("--copy-admission-sha256")
    args=parser.parse_args()
    if args.verify_copy_isolation:
        require(args.recipe_sha256 is None and args.wrapper_sha256 is None and args.launch_sha256 is None
                and type(args.producer_pid) is int and args.producer_pid>0
                and type(args.producer_starttime) is int and args.producer_starttime>0
                and type(args.copy_admission_sha256) is str,
                "isolation mode takes only exact producer identity")
        return verify_copy_worker(args)
    require(args.producer_pid is None and args.producer_starttime is None
            and args.copy_admission_sha256 is None,"unexpected isolation arguments")
    return recover(args)

if __name__=="__main__":
    raise SystemExit(main())
