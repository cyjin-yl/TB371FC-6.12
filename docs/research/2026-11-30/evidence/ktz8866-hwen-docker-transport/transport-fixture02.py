#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""CT102 orchestration for three tiny Docker transport cases; never a media export."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
SOURCE = "tb371fc-build-ssd-20261123"
SOURCE_ID = "c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9"
HOT = Path("/tank/hot/tb371fc-build-20261123")
HOST = HOT / "continue-91bf-linux/hwen-export-transport-02"
PRODUCTION = HOT / "continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/export_native_hwen_media.py"
PRODUCTION_SHA = "2acb93a7bcfadbf65378528323d54ff88ba3773e0f2dd0f9f73a984ac7fdfa29"
VOLUME = Path("/tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data")
NAMESPACE = VOLUME / "continue-91bf/hwen-export-transport-02"
OUTPUT = NAMESPACE / "ct-run01"
CASES = ("normal", "timeout", "closed-lease")
PAYLOAD = b"HWEN Docker transport fixture only\n" + bytes(range(64))
PREFIX = 17
INSPECT = '{"Id":{{json .Id}},"Name":{{json .Name}},"Running":{{json .State.Running}},"Pid":{{json .State.Pid}},"StartedAt":{{json .State.StartedAt}},"Mounts":{{json .Mounts}}}'

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def identity(path):
    raw = Path(path).read_bytes()
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

def stamp(path):
    s = Path(path).lstat()
    return {k: getattr(s, k) for k in ("st_dev", "st_ino", "st_mode", "st_uid",
            "st_gid", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")}

def ordinary(path):
    require(path.resolve(strict=True) == path and not path.is_symlink(), "canonical file required")
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "ordinary single-link file required")

def write_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())

# Executed after the unchanged WORKER_BODY has been defined with a non-main name.
# No production source-admit/constants/paths are supplied or invoked.
FIXTURE_WORK = r"""
import time
def work(mode, packet):
    require(mode == "source-copy" and set(packet) == {"case"}, "fixture invocation differs")
    case = packet["case"]
    require(case in FIXTURE_CASES, "unknown fixture case")
    pid = os.getpid()
    fields = Path("/proc/self/stat").read_text().rsplit(") ", 1)[1].split()
    proof = {"pid": pid, "starttime_ticks": int(fields[19]), "pgrp": os.getpgrp(),
             "session": os.getsid(0), "phase": "after-real-GO", "case": case}
    require(proof["pgrp"] == proof["session"] == pid, "worker group is not owned")
    print("HWEN_FIXTURE_WITNESS " + json.dumps(proof, sort_keys=True), file=sys.stderr, flush=True)
    raw = bytes.fromhex(FIXTURE_PAYLOAD)
    require(len(raw) <= 1024, "fixture payload cap")
    sys.stdout.buffer.write(raw if case == "normal" else raw[:FIXTURE_PREFIX])
    sys.stdout.buffer.flush()
    if case == "normal":
        return {"fixture": case, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if case == "timeout":
        # Deliberately does not consult the lease: actual remote_stop must kill it.
        time.sleep(120)
        raise RuntimeError("fixture timeout worker outlived its owner")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        check_lease()
        time.sleep(.02)
    raise RuntimeError("fixture lease was not closed")
worker_main()
"""

PROBE = r"""
import json,sys,time
from pathlib import Path
token = json.loads(sys.argv[1])
if set(token) != {"pid", "starttime_ticks"} or type(token["pid"]) is not int or token["pid"] <= 1:
    raise RuntimeError("invalid observed worker identity")
p = Path("/proc") / str(token["pid"]) / "stat"
deadline = time.monotonic() + 5
last = None
while True:
    try:
        f = p.read_text().rsplit(") ", 1)[1].split()
        last = {"state": f[0], "pgrp": int(f[2]), "session": int(f[3]), "starttime_ticks": int(f[19])}
        gone = last["starttime_ticks"] != token["starttime_ticks"]
    except FileNotFoundError:
        gone = True
    if gone or time.monotonic() >= deadline:
        break
    time.sleep(.05)
print(json.dumps({"observed_token": token, "original_worker_absent": gone, "last": last}))
sys.exit(0 if gone else 1)
"""

def inspect_container():
    p = subprocess.run(["docker", "inspect", "--format", INSPECT, SOURCE],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    require(p.returncode == 0, "docker inspect failed: " + p.stderr[:2048].decode(errors="replace"))
    row = json.loads(p.stdout)
    require(row["Id"] == SOURCE_ID and row["Name"] == "/" + SOURCE
            and row["Running"] is True and type(row["Pid"]) is int and row["Pid"] > 1,
            "reviewed container identity changed")
    return row

def inspect_volume():
    fmt = '{"Name":{{json .Name}},"Driver":{{json .Driver}},"Mountpoint":{{json .Mountpoint}},"Scope":{{json .Scope}}}'
    p = subprocess.run(["docker", "volume", "inspect", "--format", fmt, "qemu-tb371fc-build"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    require(p.returncode == 0, "docker volume inspect failed: " + p.stderr[:2048].decode(errors="replace"))
    row = json.loads(p.stdout)
    require(row == {"Name": "qemu-tb371fc-build", "Driver": "local",
                    "Mountpoint": str(VOLUME), "Scope": "local"}, "fixture volume mapping differs")
    return row

def observed_reaps(children):
    result = []
    for proc, label in children:
        require(proc.returncode is not None, "actual client not waited: " + label)
        try:
            os.waitpid(proc.pid, os.WNOHANG)
        except ChildProcessError:
            reaped = True
        else:
            reaped = False
        result.append({"pid": proc.pid, "kind": label, "exit_code": proc.returncode,
                       "already_reaped_ECHILD": reaped})
        require(reaped, "actual client reap not observed: " + label)
    return result

def execute(args):
    require(args.execute_fixture and os.geteuid() == 0, "explicit CT root fixture execution required")
    own = HOST / "transport_fixture.py"
    require(Path(__file__).resolve(strict=True) == own, "run only the reviewed host-mapped fixture")
    ordinary(own)
    ordinary(PRODUCTION)
    require(identity(own)["sha256"] == args.harness_sha256, "fixture source pin changed")
    require(identity(PRODUCTION)["sha256"] == PRODUCTION_SHA, "production source pin changed")
    before = {"fixture": {"identity": identity(own), "stat": stamp(own)},
              "production": {"identity": identity(PRODUCTION), "stat": stamp(PRODUCTION)}}
    require(HOST.resolve(strict=True) == HOST, "fixture source directory aliases")
    os.umask(0o077)
    record = {"schema": "tb371fc-hwen-docker-transport-fixture-v1", "complete": False, "passed": False,
              "production_commit": "961f148efa6d6ba6f2a162cb3655a4286e34b315",
              "source_before": before, "cases": [], "commands_use_real_docker": True,
              "source_admit_called": False, "actual_public_export_executed": False,
              "real_build_media_or_key_read": False, "production_source_modified": False}
    spec = importlib.util.spec_from_file_location("reviewed_hwen_export", PRODUCTION)
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    # This observer delegates every invocation to the real Popen. It supplies no
    # synthetic process/exit/output. The lease case needs its actual stdin handle.
    real_popen = subprocess.Popen
    children = []
    current = {"case": "inspect-before"}
    def observe_popen(argv, *a, **kw):
        proc = real_popen(argv, *a, **kw)
        label = current["case"] + ("/remote-stop" if export.KILL_WORKER in argv else "/client")
        children.append((proc, label))
        return proc
    subprocess.Popen = observe_popen
    started = time.monotonic()
    total_deadline = started + 180
    active = {"runner": None}
    handlers = {}
    def cancel(number, unused):
        record.setdefault("cancelled_signal", number)
        if active["runner"] is not None:
            active["runner"].cancelled = number
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        handlers[number] = signal.signal(number, cancel)
    output_created = False
    try:
        initial = inspect_container()
        volume = inspect_volume()
        require("cancelled_signal" not in record, "fixture interrupted")
        require(VOLUME.resolve(strict=True) == VOLUME and NAMESPACE.parent.resolve(strict=True) == NAMESPACE.parent
                and NAMESPACE.parent.is_dir() and not os.path.lexists(NAMESPACE), "fresh canonical fixture volume root required")
        require(export.shutil.disk_usage(NAMESPACE.parent).free >= 1024**3, "one GiB fixture volume floor required")
        NAMESPACE.mkdir(mode=0o700)
        OUTPUT.mkdir(mode=0o700)
        output_created = True
        record["container_before"] = initial
        record["volume_before"] = volume
        program = "__name__='hwen_transport_fixture'\n" + export.WORKER_BODY
        program += "\nFIXTURE_CASES=" + repr(CASES)
        program += "\nFIXTURE_PAYLOAD=" + repr(PAYLOAD.hex())
        program += "\nFIXTURE_PREFIX=" + repr(PREFIX) + "\n" + FIXTURE_WORK
        record["worker_program_sha256"] = hashlib.sha256(program.encode()).hexdigest()
        for case in CASES:
            require("cancelled_signal" not in record and time.monotonic() < total_deadline, "fixture interrupted or expired")
            current["case"] = case
            directory = OUTPUT / case
            directory.mkdir(mode=0o700)
            part = {"case": case, "complete": False, "commands": []}
            record["cases"].append(part)
            runner = export.Runner(part, directory)
            runner.deadline = total_deadline
            active["runner"] = runner
            argv = ["docker", "exec", "-i", SOURCE_ID, "python3", "-B", "-c",
                    program, "source-copy", json.dumps({"case": case}, separators=(",", ":"))]
            monitor_errors = []
            monitor_stop = threading.Event()
            monitor = None
            if case == "closed-lease":
                def close_owned_lease():
                    try:
                        deadline = min(total_deadline, time.monotonic() + 25)
                        while not monitor_stop.is_set() and time.monotonic() < deadline:
                            row = part["commands"][0] if part["commands"] else {}
                            output = directory / "Image"
                            if row.get("remote_work_authorized") and output.exists() and output.stat().st_size == PREFIX:
                                matches = [p for p, label in children if p.pid == row["pid"]]
                                require(len(matches) == 1 and matches[0].poll() is None, "live owned Docker client required")
                                matches[0].stdin.close()
                                part["lease_closed_after_prefix_ns"] = time.monotonic_ns()
                                return
                            time.sleep(.01)
                        raise RuntimeError("lease monitor did not reach the owned partial transfer")
                    except BaseException as e:
                        monitor_errors.append(repr(e))
                monitor = threading.Thread(target=close_owned_lease, name="owned-fixture-lease")
                monitor.start()
            expected_error = None
            result = None
            try:
                result = runner.run("fixture-" + case, argv, container=SOURCE_ID,
                                    copy_name="Image", limit=len(PAYLOAD), timeout=15 if case == "timeout" else 30)
            except ValueError as e:
                expected_error = str(e)
                part["original_runner_error"] = repr(e)
                if not part["commands"]:
                    part["pre_spawn_refusal"] = True
                    part["transport_child_started"] = False
                    part["transport_worker_authorized"] = False
                    raise RuntimeError("production Runner refused before any transport child: " + repr(e)) from e
            finally:
                monitor_stop.set()
                if monitor is not None:
                    monitor.join(3)
                    require(not monitor.is_alive(), "lease monitor did not stop")
            require(not monitor_errors, "lease monitor failed: " + repr(monitor_errors))
            require(len(part["commands"]) == 1, "fixture transport command record missing")
            row = part["commands"][0]
            require(row["child_started"] and row["child_reaped"] and row.get("remote_work_authorized") is True,
                    "production client lifecycle/GO incomplete")
            witnesses = [line[len("HWEN_FIXTURE_WITNESS "):] for line in row["stderr"].splitlines()
                         if line.startswith("HWEN_FIXTURE_WITNESS ")]
            require(len(witnesses) == 1, "exactly one actual worker witness required")
            proof = json.loads(witnesses[0])
            token = row["remote_start"]
            require(set(proof) == {"pid", "starttime_ticks", "pgrp", "session", "phase", "case"}
                    and {k: proof[k] for k in token} == token
                    and proof["pgrp"] == proof["session"] == token["pid"]
                    and proof["phase"] == "after-real-GO" and proof["case"] == case,
                    "actual worker token/group proof differs")
            part["worker_identity_after_GO"] = proof
            data = (directory / "Image").read_bytes()
            if case == "normal":
                require(expected_error is None and row["exit_code"] == 0
                        and row["remote_completion_observed"] is True and data == PAYLOAD,
                        "normal real transport did not complete exactly")
                require(result == {"fixture": case, "bytes": len(PAYLOAD), "sha256": hashlib.sha256(PAYLOAD).hexdigest()},
                        "normal worker result differs")
                require("remote_cleanup" not in row, "normal completion unexpectedly needed remote_stop")
            else:
                require(expected_error is not None and row["exit_code"] != 0
                        and row.get("termination_requested") is True
                        and row["remote_completion_observed"] is False and data == PAYLOAD[:PREFIX],
                        "failed transfer did not retain its exact partial payload")
                require(row.get("remote_cleanup", {}).get("exit_code") == 0
                        and row["remote_cleanup"]["child_reaped"] is True
                        and "remote_cleanup_error" not in row, "actual remote_stop failed")
                if case == "timeout":
                    require("deadline exceeded" in expected_error, "timeout did not use production deadline")
                else:
                    require("lease_closed_after_prefix_ns" in part
                            and "export owner closed the input lease" in row["stderr"], "actual Docker lease EOF not observed")
            current["case"] = case + "/absence-probe"
            probe = subprocess.run(["docker", "exec", SOURCE_ID, "python3", "-B", "-c",
                                    PROBE, json.dumps(token, separators=(",", ":"))],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
            require(probe.returncode == 0, "owned worker remains: " + probe.stdout.decode(errors="replace"))
            part["worker_after_client_wait"] = json.loads(probe.stdout)
            part["payload"] = identity(directory / "Image")
            part["expected_error"] = expected_error
            part["transport_case_passed"] = True
            # Runner's complete flag remains false: these are not export phases.
            runner.checkpoint()
        active["runner"] = None
        require("cancelled_signal" not in record and time.monotonic() < total_deadline, "fixture interrupted or expired")
        current["case"] = "inspect-after"
        final = inspect_container()
        final_volume = inspect_volume()
        require("cancelled_signal" not in record, "fixture interrupted")
        require(final == initial and final_volume == volume, "container or volume identity/mounts changed during fixture")
        record["container_after"] = final
        record["volume_after"] = final_volume
        record["source_after"] = {"fixture": {"identity": identity(own), "stat": stamp(own)},
                                  "production": {"identity": identity(PRODUCTION), "stat": stamp(PRODUCTION)}}
        require(record["source_after"] == before, "fixture/production source changed")
        record["actual_local_children"] = observed_reaps(children)
        record.update(complete=True, passed=True)
    except BaseException as e:
        record["error"] = repr(e)
        raise
    finally:
        subprocess.Popen = real_popen
        for number, old in handlers.items():
            signal.signal(number, old)
        record["elapsed_seconds"] = time.monotonic() - started
        record["actual_local_children_terminal"] = [{"pid": p.pid, "kind": label, "exit_code": p.returncode}
                                                     for p, label in children]
        if output_created:
            write_new(OUTPUT / "result.json", (json.dumps(record, sort_keys=True, indent=2) + "\n").encode())
        print(json.dumps({"schema": record["schema"], "complete": record["complete"],
                          "passed": record["passed"], "result": str(OUTPUT / "result.json") if output_created else None,
                          "error": record.get("error"), "preflight_record": None if output_created else record}), flush=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-fixture", action="store_true")
    parser.add_argument("--harness-sha256", required=True)
    execute(parser.parse_args())

if __name__ == "__main__":
    main()
