#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the actual post-0014/0024 backlight functions with mock I/O.

Exercises probe ordering, required supplier errors, startup waits, publication,
partial writes, peer preservation and remove/devres ordering. This is not a
regulator-core, guest CPU, analog output, or physical board test.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[3]
BP = Path("mainline-port/backports/linux-6.12")
DRIVER = Path("drivers/video/backlight/tb371fc-ktz8866.c")
BASE_SHA = "5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59"
PATCHED_SHA = "eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"

def run(repo, output, original=False):
    if output is None:
        output = Path(tempfile.mkdtemp(prefix="tb371fc-ktz-hwen-"))
    else:
        output = output.absolute()
        output.mkdir(exist_ok=False)
    target = output / DRIVER
    target.parent.mkdir(parents=True)
    target.write_bytes((repo / BP / DRIVER.name).read_bytes())
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i",
                    str(repo / BP / "0014-backlight-tb371fc-unwind-failed-probe.patch")],
                   cwd=output, check=True, timeout=30)
    if hashlib.sha256(target.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("post-0014 source differs")
    if not original:
        # Only the real driver part is needed by this host behavior fixture.
        subprocess.run(["git", "apply", "--include=" + DRIVER.as_posix(),
                        str(repo / BP / "0024-backlight-tb371fc-own-shared-hwen.patch")],
                       cwd=output, check=True, timeout=30)
        if hashlib.sha256(target.read_bytes()).hexdigest() != PATCHED_SHA:
            raise ValueError("patched source differs")
    source = target.read_text()
    start = source.index("#define TB371FC_KTZ8866_BRT_LSB")
    end = source.index("static const struct of_device_id", start)
    fixture = (repo / "scripts/research/display/ktz_hwen_host_test.c").read_text()
    if fixture.count("/* ACTUAL_DRIVER_FUNCTIONS */") != 1:
        raise ValueError("fixture marker differs")
    code = output / "host-test.c"
    code.write_text(("#define ORIGINAL_SOURCE\n" if original else "") +
                    fixture.replace("/* ACTUAL_DRIVER_FUNCTIONS */", source[start:end]))
    command = ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
               "-Wno-unused-function", "-fsanitize=address,undefined",
               "-fno-sanitize-recover=all", str(code), "-o", str(output / "host-test")]
    subprocess.run(command, check=True, timeout=60)
    result = subprocess.run([str(output / "host-test")], text=True, capture_output=True, timeout=10)
    (output / "stdout.log").write_text(result.stdout)
    (output / "stderr.log").write_text(result.stderr)
    print(result.stdout, end=""); print(result.stderr, end="")
    print("retained fixture work:", output)
    if original:
        if result.returncode != 1 or "I2C must follow acquired HWEN and startup wait" not in result.stderr:
            raise ValueError("retained driver did not reproduce missing HWEN ordering")
        print("PASS: retained post-0014 negative control rejected")
    elif result.returncode:
        raise SystemExit(result.returncode)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=REPO)
    p.add_argument("--output", type=Path)
    p.add_argument("--original", action="store_true")
    a = p.parse_args()
    run(a.repo.resolve(), a.output, a.original)
