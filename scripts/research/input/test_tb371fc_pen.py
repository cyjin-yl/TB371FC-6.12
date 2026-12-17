#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual ICC NT36523 IRQ, fault and host-command paths offline."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DRIVER = Path("drivers/input/touchscreen/nt36523")
BACKPORTS = ROOT / "mainline-port/backports/linux-6.12"
PATCHES = ROOT / "mainline-port/patches"
# Input subset of bf6038b's 6.12.114 recipe. No firmware, kernel tree or network.
INPUTS = (
    PATCHES / "0002-input-touchscreen-add-nt36523-spi-pen.patch",
    BACKPORTS / "0013-input-nt36523-preserve-gpio-irq-errors.patch",
    BACKPORTS / "0018-input-nt36523-use-declared-physical-dimensions.patch",
    BACKPORTS / "0019-input-nt36523-fail-closed-and-release-resources.patch",
    BACKPORTS / "0020-input-nt36523-validate-firmware-ranges.patch",
    BACKPORTS / "0021-input-nt36523-handle-wdt-history-failures.patch",
    PATCHES / "round12/0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch",
    PATCHES / "round13/0001-input-nt36523-stylus-battery-power-supply.patch",
)
CANDIDATE = BACKPORTS / "0033-input-nt36523-tb371fc-pen-protocol.patch"
PRESSURE_CANDIDATE = PATCHES / "followup/0001-input-nt36523-pen-pressure-contract.patch"
PILOT = PATCHES / "followup/0002-input-nt36523-isolate-cold-boot-pen-trial.patch"
PILOT_PREIMAGE = "e481ac8c99a2743945ac022fba1e78198cdc14af339939347088f7774a297472"
PREIMAGE = {
    "nt36xxx.c": "b6fedb380cb94244de1a72b15ef239f7c87adb2be53901ebe24699d25590d727",
    "nt36xxx.h": "3f57f40557df4988308d2dc15658214dba2a52928aec3d6a494266ce374da0c6",
}


def extract(source, pattern):
    match = re.search(pattern, source, re.M | re.S)
    if match is None:
        raise ValueError(f"pinned driver construct missing: {pattern}")
    return match.group(0)


def run(work, pilot=False):
    def apply(patch):
        ws = "error" if patch in (CANDIDATE, PRESSURE_CANDIDATE, PILOT) else "nowarn"
        subprocess.run(["git", "apply", f"--whitespace={ws}",
                        f"--include={DRIVER}/*", str(patch)], cwd=work, check=True)

    for patch in INPUTS:
        apply(patch)
    for name, expected in PREIMAGE.items():
        if sha256((work / DRIVER / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"not the ICC input: {name}")
    apply(CANDIDATE)
    apply(PRESSURE_CANDIDATE)
    c_path = work / DRIVER / "nt36xxx.c"
    if pilot:
        if sha256(c_path.read_bytes()).hexdigest() != PILOT_PREIMAGE:
            raise ValueError("not the pressure candidate's exact pen trial input")
        apply(PILOT)
    c = c_path.read_text()
    if pilot:
        # Check this real probe's control flow, not a mock probe. The fixture
        # below executes the real command, fault, report and lifecycle helpers.
        probe = extract(c, r"^static int32_t nvt_ts_probe\([^\n;]*\)\s*\{.*?^\}")
        if not (
            re.search(
                r"nvt_check_fw_reset_state\(RESET_STATE_REK\);.*?"
                r"nvt_irq_enable\(true\);\s*/\*[^\n]*\*/\s*"
                r"nvt_tb371fc_run_pen_trial\(\);\s*pm_relax\(&client->dev\);\s*return 0;",
                probe, re.S,
            )
            and c.count("nvt_tb371fc_run_pen_trial();") == 1
        ):
            raise ValueError("trial must follow the real initial probe's IRQ enable without error return")
    h = (work / DRIVER / "nt36xxx.h").read_text()
    parts = [extract(c, r"^static int tb371fc_pen_version = [^;]*;")]
    for name in ("POINT_DATA_LEN", "LEGACY_POINT_DATA_LEN", "PEN_DATA_LEN",
                 "DUMMY_BYTES", "NVT_TOUCH_ESD_PROTECT", "NVT_TOUCH_WDT_RECOVERY",
                 "TOUCH_MAX_FINGER_NUM", "TOUCH_FORCE_NUM", "MT_PROTOCOL_B",
                 "TOUCH_KEY_NUM", "NVT_TOUCH_ESD_CHECK_PERIOD", "PEN_PRESSURE_MAX"):
        parts.append(extract(c + h, rf"^#define {name}\s+[^\n]+"))
    if pilot:
        for pattern in (
            r"^static int tb371fc_pen_trial_version = [^;]*;",
            r"^static atomic_t tb371fc_pen_trial_consumed = [^;]*;",
            r"^#define SPI_WRITE_MASK\([^\n]+",
        ):
            parts.append(extract(c + h, pattern))
        for name in ("spi_read_write", "nvt_tb371fc_pen_trial_requested",
                     "nvt_tb371fc_pen_trial_command", "nvt_tb371fc_run_pen_trial"):
            parts.append(extract(c, rf"^static [^\n;]+ {name}\([^\n;]*\)\s*\{{.*?^\}}"))
    for name in ("release_pen_event", "nvt_tb371fc_pen_command", "disable_pen_input_device",
                 "nvt_tb371fc_pen_control", "nvt_recover_after_fault",
                 "nvt_fw_recovery", "nvt_esd_check_func", "nvt_ts_work_func"):
        parts.append(extract(c, rf"^static [^\n;]+ {name}\([^\n;]*\)\s*\{{.*?^\}}"))
    (work / "pen-driver.inc").write_text("\n".join(parts) + "\n")
    defines = ["-DTB371FC_TEST_PEN_TRIAL"] if pilot else []
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Werror", *defines, "-I", str(work),
                    str(Path(__file__).with_name("tb371fc_pen_host.c").resolve()),
                    "-o", "pen-host"], cwd=work, check=True)
    subprocess.run(["./pen-host"], cwd=work, check=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true",
                        help="also apply the source-only isolated pen trial candidate")
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb371fc-pen-") as directory:
        run(Path(directory), pilot=opts.pilot)
