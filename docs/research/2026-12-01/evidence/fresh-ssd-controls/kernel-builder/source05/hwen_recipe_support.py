#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded child ownership and exact public-file helpers for HWEN recipes."""
from __future__ import annotations
import argparse
import datetime
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import time

LEGACY_SHA = "de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"
STAMP_KEYS = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid",
              "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def stamp(path):
    info = Path(path).lstat()
    return {key: getattr(info, key) for key in STAMP_KEYS}

def identity(path):
    path = Path(path)
    before = stamp(path)
    require(stat.S_ISREG(before["st_mode"]), "ordinary file required: " + str(path))
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    require(stamp(path) == before, "file changed while hashing: " + str(path))
    return {"bytes": before["st_size"], "sha256": digest}

def pin(path, wanted):
    actual = identity(path)
    require(actual == wanted if isinstance(wanted, dict) else actual["sha256"] == wanted,
            "identity differs: " + str(path))
    return actual

def canonical_dir(path):
    path = Path(path)
    require(path.is_absolute() and path.is_dir() and not path.is_symlink()
            and path.resolve(strict=True) == path, "canonical directory required: " + str(path))
    return path

def save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".writing")
    with temporary.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)

def read_json(path):
    # Keep the original Python JSON integers, including nanosecond timestamps.
    return json.loads(Path(path).read_bytes())

def legacy(path):
    pin(path, LEGACY_SHA)
    spec = importlib.util.spec_from_file_location("hwen_legacy_source_helpers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pin(path, LEGACY_SHA)
    return module

class Runner:
    def __init__(self, work, record, env=None, echo=True):
        self.work, self.record = Path(work), record
        self.env = dict(os.environ) if env is None else env
        self.echo = echo
        self.cancelled = None
        self.handlers = {}
        record.setdefault("commands", [])

    def install(self):
        def latch(signum, unused):
            if self.cancelled is None:
                self.cancelled = signum
        self.handlers = {s: signal.signal(s, latch)
                         for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def close(self):
        for sig, handler in self.handlers.items():
            signal.signal(sig, handler)
        self.handlers.clear()

    def check(self):
        if self.cancelled is not None:
            raise InterruptedError("construction interrupted by signal " + str(self.cancelled))

    def checkpoint(self):
        save(self.work / "build-result.json", self.record)

    def run(self, name, argv, timeout=7200, limit=64 * 1024**2):
        self.check()
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "unsafe phase name")
        require(isinstance(argv, (list, tuple)) and argv and all("\0" not in str(x) for x in argv),
                "explicit argv required")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0
                and type(limit) is int and limit > 0, "positive finite phase limits required")
        row = {"name": name, "argv": list(map(str, argv)), "started_utc": utc(),
               "timeout_seconds": timeout, "log_limit_bytes": limit,
               "child_started": False, "child_reaped": False, "exit_code": None}
        require(not any(old["name"] == name for old in self.record["commands"]), "duplicate phase")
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
                    deadline = time.monotonic() + timeout
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stdout, selectors.EVENT_READ)
                        while poller.get_map():
                            self.check()
                            if time.monotonic() >= deadline:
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
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(0.25, max(0.001, deadline-time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                    proc.wait()
                    self.check()
                except BaseException:
                    row["termination_requested"] = True
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        row["kill_required"] = True
                    # The direct child may exit while another owned group member
                    # retains a pipe. Stop that group before releasing admission.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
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

def isolated_copy(source, target, inventory):
    source, target = canonical_dir(source), canonical_dir(target)
    require(source != target and not target.is_relative_to(source), "copy aliases source")
    count = 0
    for rel, row in inventory.items():
        require(rel and not Path(rel).is_absolute() and ".." not in Path(rel).parts,
                "unsafe inventory path")
        old, new = (source / rel).lstat(), (target / rel).lstat()
        require((old.st_dev, old.st_ino) != (new.st_dev, new.st_ino),
                "copy shares input inode: " + rel)
        if row["type"] == "file":
            require(stat.S_ISREG(new.st_mode), "copied file type differs")
            count += 1
    return {"ordinary_files_with_distinct_input_inodes": count,
            "all_inventory_entries_have_distinct_input_inodes": True}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["inventory"])
    parser.add_argument("--legacy", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(not os.path.lexists(args.output), "fresh inventory output required")
    helper = legacy(args.legacy)
    result = helper.source_inventory(canonical_dir(args.source))
    helper.write_new(args.output, result)
    print(json.dumps({"entries": len(result), "inventory": identity(args.output)}))
if __name__ == "__main__":
    main()
