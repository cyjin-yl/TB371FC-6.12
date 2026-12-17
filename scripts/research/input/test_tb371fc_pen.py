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
FINGER_RESET = ROOT / "mainline-port/patches/followup/0003-input-nt36523-clear-finger-slots-on-firmware-reload.patch"
# Published source cohorts, not guesses from the presence of a log string.
# Mic52/Mic54 are not aliases: an assembled tree must match both driver files.
SOURCE_HASHES = {
    "legacy": "fe12be11cc4f77b964aede31e62994f3df279c67e7efb531b8e4e9f33f8b0b80",
    "legacy-pilot": "089c7cc2bdfae540cbab73fff5bee15085d46ea422b5af39e85479304d9eebdc",
    "pressure": "e481ac8c99a2743945ac022fba1e78198cdc14af339939347088f7774a297472",
    "pressure-pilot": "9af4f3571dfcc3ee9b44c57d1674cb73146b32a64a529f5672de90c44016026c",
    "legacy-pilot-finger-reset": "f2f5291d879bce02ca4ee6df6218b9dc5241a479fd8f5fdaf881b9c9d555f0f8",
}
SOURCE_HEADER_SHA256 = "c6ee62aed31f1a5cf3969f5cea8c1ee5bbe8b4232a6e83fd19a0a646a303797f"
PREIMAGE = {
    "nt36xxx.c": "b6fedb380cb94244de1a72b15ef239f7c87adb2be53901ebe24699d25590d727",
    "nt36xxx.h": "3f57f40557df4988308d2dc15658214dba2a52928aec3d6a494266ce374da0c6",
}


def extract(source, pattern):
    match = re.search(pattern, source, re.M | re.S)
    if match is None:
        raise ValueError(f"pinned driver construct missing: {pattern}")
    return match.group(0)


def read_sources(tree, cohort):
    sources = []
    for name, expected in (("nt36xxx.c", SOURCE_HASHES[cohort]),
                           ("nt36xxx.h", SOURCE_HEADER_SHA256)):
        raw = (tree / DRIVER / name).read_bytes()
        actual = sha256(raw).hexdigest()
        if actual != expected:
            raise ValueError(f"{cohort}: {name} SHA-256 {actual} != pinned {expected}")
        sources.append(raw.decode("utf-8"))
    return tuple(sources)


def run(work, pilot=False, legacy=False, source_tree=None, finger_reset=False):
    if finger_reset and not (legacy and pilot):
        raise ValueError("the finger-reset follow-up is pinned to --legacy --pilot")
    base_cohort = "legacy" if legacy else "pressure"
    cohort = base_cohort + ("-pilot" if pilot else "")
    final_cohort = cohort + ("-finger-reset" if finger_reset else "")
    if source_tree is None:
        def apply(patch):
            ws = "error" if patch in (CANDIDATE, PRESSURE_CANDIDATE, PILOT, FINGER_RESET) else "nowarn"
            subprocess.run(["git", "apply", f"--whitespace={ws}",
                            f"--include={DRIVER}/*", str(patch)], cwd=work, check=True)

        for patch in INPUTS:
            apply(patch)
        for name, expected in PREIMAGE.items():
            if sha256((work / DRIVER / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"not the ICC input: {name}")
        apply(CANDIDATE)
        if not legacy:
            apply(PRESSURE_CANDIDATE)
        if pilot:
            read_sources(work, base_cohort)
            apply(PILOT)
        if finger_reset:
            read_sources(work, cohort)
            apply(FINGER_RESET)
    c, h = read_sources(work if source_tree is None else source_tree, final_cohort)
    print(f"source: {final_cohort}, c={SOURCE_HASHES[final_cohort]}, h={SOURCE_HEADER_SHA256}",
          flush=True)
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
    if finger_reset:
        for name in ("nvt_release_finger_events", "nvt_wdt_fw_recovery"):
            body = extract(c, rf"^static [^\n;]+ {name}\([^\n;]*\)\s*\{{.*?^\}}")
            if name == "nvt_wdt_fw_recovery":
                body = body.replace("nvt_wdt_fw_recovery(", "nvt_wdt_fw_recovery_source(", 1)
            parts.append(body)
    for name in ("release_pen_event", "nvt_tb371fc_pen_command", "disable_pen_input_device",
                 "nvt_tb371fc_pen_control", "nvt_recover_after_fault",
                 "nvt_fw_recovery", "nvt_esd_check_func", "nvt_ts_work_func"):
        parts.append(extract(c, rf"^static [^\n;]+ {name}\([^\n;]*\)\s*\{{.*?^\}}"))
    (work / "pen-driver.inc").write_text("\n".join(parts) + "\n")
    defines = [f"-DTB371FC_EXPECT_ACK_LOGS={int(not legacy)}",
               f"-DTB371FC_EXPECT_PRESSURE_GUARD={int(not legacy)}"]
    if pilot:
        defines.append("-DTB371FC_TEST_PEN_TRIAL")
    if finger_reset:
        defines.append("-DTB371FC_TEST_FINGER_RESET")
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Werror", *defines, "-I", str(work),
                    str(Path(__file__).with_name("tb371fc_pen_host.c").resolve()),
                    "-o", "pen-host"], cwd=work, check=True)
    subprocess.run(["./pen-host"], cwd=work, check=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true",
                        help="also apply the source-only isolated pen trial candidate")
    parser.add_argument("--legacy", action="store_true",
                        help="use the 0033 baseline without the pressure/ACK logging patch")
    parser.add_argument("--source-tree", type=Path,
                        help="read an assembled source tree; match both pinned hashes first")
    parser.add_argument("--finger-reset", action="store_true",
                        help="exercise the exact --legacy --pilot finger-release follow-up")
    opts = parser.parse_args()
    if opts.finger_reset and not (opts.legacy and opts.pilot):
        parser.error("--finger-reset requires --legacy --pilot")
    with tempfile.TemporaryDirectory(prefix="tb371fc-pen-") as directory:
        run(Path(directory), pilot=opts.pilot, legacy=opts.legacy,
            source_tree=opts.source_tree, finger_reset=opts.finger_reset)
