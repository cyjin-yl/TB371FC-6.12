#!/usr/bin/env python3
"""Add one guarded read-only verification service to a new copy of the proven root."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import time
import traceback

WORK = Path("/work/r7-native-userspace-proof-1248-01")
BASE = Path("/work/r7-uart-icc-media-1248-20261129-02/fedora45-r7-uart-icc-same-build.ext4")
IMAGE = WORK / "fedora45-r7-native-userspace-proof.ext4"
BASE_SHA = "9cf1b26647e8821e30cac42fbf5c31d645416dc3debe4adeebf6024d1212f311"
REPORT = {"schema":"tb371fc-native-userspace-proof-root-v1", "commands": []}

def need(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def identity(path):
    return {"path":str(path), "bytes":path.stat().st_size, "sha256":sha(path)}

def stamp(path):
    value = path.stat()
    return {key:getattr(value,key) for key in ("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns")}

def run(name, argv, image=None):
    p = subprocess.run(argv, capture_output=True)
    (WORK/(name+".stdout")).write_bytes(p.stdout)
    (WORK/(name+".stderr")).write_bytes(p.stderr)
    REPORT["commands"].append({"name":name,"argv":[str(x) for x in argv],"returncode":p.returncode})
    need(p.returncode == 0, name + ": " + p.stderr.decode(errors="replace")[-2000:])
    return p.stdout

def debug(name, request, image=IMAGE):
    return run(name, ["/usr/sbin/debugfs","-R",request,str(image)])

def main():
    started = time.time()
    need(not IMAGE.exists(), "new root already exists")
    before = stamp(BASE)
    REPORT["source_rootfs"] = {"path":str(BASE),"bytes":BASE.stat().st_size,"sha256":BASE_SHA}
    REPORT["source_fingerprint"] = before
    h = hashlib.sha256()
    with BASE.open("rb") as src, IMAGE.open("xb") as dst:
        while True:
            block = src.read(16*1024*1024)
            if not block:
                break
            h.update(block)
            dst.write(block)
        dst.flush()
        os.fsync(dst.fileno())
    need(h.hexdigest() == BASE_SHA, "base root bytes changed")
    script_label = WORK/"script.selinux"
    unit_label = WORK/"unit.selinux"
    debug("read-script-label", "ea_get -f "+str(script_label)+" /usr/libexec/tb371fc-vm-verify.py security.selinux", BASE)
    debug("read-unit-label", "ea_get -f "+str(unit_label)+" /usr/lib/systemd/system/basic.target security.selinux", BASE)
    need(script_label.read_bytes() == b"system_u:object_r:bin_t:s0\0", "script label differs")
    need(unit_label.read_bytes() == b"system_u:object_r:systemd_unit_file_t:s0\0", "unit label differs")
    changes = [
        ("/usr/libexec/tb371fc-native-userspace.py", WORK/"tb371fc-native-userspace.py", script_label),
        ("/usr/lib/systemd/system/tb371fc-native-userspace.service", WORK/"tb371fc-native-userspace.service", unit_label)]
    link = "/etc/systemd/system/multi-user.target.wants/tb371fc-native-userspace.service"
    for index, (target, _, _) in enumerate(changes):
        p = subprocess.run(["/usr/sbin/debugfs","-R","stat "+target,str(BASE)],capture_output=True)
        need(not p.stdout and b"File not found by ext2_lookup" in p.stderr, "target already exists: "+target)
    p = subprocess.run(["/usr/sbin/debugfs","-R","stat "+link,str(BASE)],capture_output=True)
    need(not p.stdout and b"File not found by ext2_lookup" in p.stderr, "link already exists")
    commands = []
    for target, source, label in changes:
        commands += ["write "+str(source)+" "+target, "sif "+target+" mode 0100644",
                     "sif "+target+" uid 0", "sif "+target+" gid 0",
                     "ea_set -f "+str(label)+" "+target+" security.selinux"]
    commands += ["symlink "+link+" /usr/lib/systemd/system/tb371fc-native-userspace.service",
                 "ea_set -f "+str(unit_label)+" "+link+" security.selinux"]
    (WORK/"add-service.debugfs").write_text("\n".join(commands)+"\n")
    run("add-service", ["/usr/sbin/debugfs","-w","-f",str(WORK/"add-service.debugfs"),str(IMAGE)])
    REPORT["added_files"] = []
    for index, (target, source, label) in enumerate(changes):
        payload = debug("readback-file-"+str(index), "cat "+target)
        need(payload == source.read_bytes(), "payload readback differs")
        value = debug("readback-stat-"+str(index), "stat "+target).decode()
        need(re.search(r"Type: regular\s+Mode:\s+0644",value) is not None, "mode readback differs")
        need(re.search(r"User:\s+0\s+Group:\s+0",value) is not None, "owner readback differs")
        copied = WORK/("readback-label-"+str(index))
        debug("readback-label-"+str(index), "ea_get -f "+str(copied)+" "+target+" security.selinux")
        need(copied.read_bytes() == label.read_bytes(), "label readback differs")
        REPORT["added_files"].append({"target":target,"input":identity(source),
                                     "mode":"0644","selinux":label.read_bytes().rstrip(b"\0").decode()})
    value = debug("readback-link", "stat "+link).decode()
    need('Type: symlink' in value and 'Fast link dest: "/usr/lib/systemd/system/tb371fc-native-userspace.service"' in value, "link readback differs")
    copied = WORK/"readback-link-label"
    debug("readback-link-label", "ea_get -f "+str(copied)+" "+link+" security.selinux")
    need(copied.read_bytes() == unit_label.read_bytes(), "link label differs")
    REPORT["added_link"] = {"path":link,"target":"/usr/lib/systemd/system/tb371fc-native-userspace.service"}
    original_runtime = debug("base-runtime-manifest", "cat /usr/share/tb371fc/runtime.json",BASE)
    new_runtime = debug("new-runtime-manifest", "cat /usr/share/tb371fc/runtime.json")
    need(original_runtime == new_runtime, "existing module/runtime manifest changed")
    REPORT["runtime_manifest_sha256"] = hashlib.sha256(new_runtime).hexdigest()
    REPORT["module_count"] = json.loads(new_runtime)["module_count"]
    need(REPORT["module_count"] == 80, "unexpected module count")
    run("e2fsck",["/usr/sbin/e2fsck","-f","-n",str(IMAGE)])
    need(stamp(BASE) == before, "original root changed")
    REPORT.update(status="derived-and-readback-verified", rootfs=identity(IMAGE),
                  original_rootfs_unchanged=True, existing_module_and_runtime_metadata_unchanged=True,
                  kernel_initrd_and_modules_rebuilt=False, commandline_opt_in="tb371fc.native-verify=1",
                  guest_executed=False, elapsed_seconds=time.time()-started)

if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        REPORT.update(status="failed",error=str(exc),traceback=traceback.format_exc())
        raise
    finally:
        (WORK/"result.json").write_text(json.dumps(REPORT,indent=2)+"\n")
