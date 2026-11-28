#!/usr/bin/env python3
"""Compile the real PS5169 transition/initialization functions with fake I2C.

The host fixture exercises register values, failure propagation and callback
retries. It does not emulate a USB PHY or qualify a physical board.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "mainline-port/drivers/usb/typec/mux/ps5169.c"
HERE = Path(__file__).resolve().parent


def main():
    source = SOURCE.read_text()
    actual = source.split("/* Useful constants */", 1)[1].split("static int ps5169_probe", 1)[0]
    actual, count = re.subn(r"static const struct regmap_config ps5169_regmap = \{.*?\n\};\n",
                            "", actual, flags=re.S)
    assert count == 1
    fixture = (HERE / "ps5169_host_test.c").read_text()
    assert fixture.count("/* ACTUAL_DRIVER_FUNCTIONS */") == 1
    with tempfile.TemporaryDirectory(prefix="ps5169-test-") as directory:
        src, binary = Path(directory) / "test.c", Path(directory) / "test"
        src.write_text(fixture.replace("/* ACTUAL_DRIVER_FUNCTIONS */", actual))
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra",
                        "-Werror", str(src), "-o", str(binary)], check=True, timeout=60)
        subprocess.run([str(binary)], check=True, timeout=10)


if __name__ == "__main__":
    main()
