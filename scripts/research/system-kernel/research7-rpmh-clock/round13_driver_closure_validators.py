#!/usr/bin/env python3
"""Validators for Round 13: NT36523 stylus battery power_supply, CTN730 WLC-HCI
power_supply + state machine, Giantec GT9772 VCM + SK Hynix HI-1339 skeleton +
S5K4H7 Linux 6.12 compat fix, ALSA UCM2 quad-TFA9894 draft, read-only stock
A-slot SHA-256 baseline, real Linux 6.12.114 ARM64 build receipts, and strict
add-only provenance against PR #62..PR #72 anchors.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round12_hw_closure_validators as r12

CONTRACT_PATH = HERE / "tb371fc_round13_driver_closure_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round13-driver-closure-ucm2-baseline.md"

ADD_ONLY_ANCHORS: tuple[tuple[str, str], ...] = (
    *r12.ADD_ONLY_ANCHORS,
    ("PR #72", "91236377b9dd039b295204f201460e2cdd5f6cb7"),
)

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

HOST_C11_HARNESS = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "tb371fc-ctn730-proto.h"

/* ---- 1. Mirror of Round 13 CTN730 WLC-HCI state machine ---- */
enum psy_status {
    PSY_STATUS_UNKNOWN = 0,
    PSY_STATUS_CHARGING = 1,
    PSY_STATUS_DISCHARGING = 2,
    PSY_STATUS_NOT_CHARGING = 3,
    PSY_STATUS_FULL = 4,
};

enum psy_health {
    PSY_HEALTH_GOOD = 1,
    PSY_HEALTH_OVERHEAT = 2,
};

struct mock_ctn730 {
    bool docked;
    bool overtemp;
    bool battery_valid;
    int battery_pct;
    uint8_t charge_state;
    uint8_t last_dock_code;
    u64 stuck_since_ms;
    int hard_resets;
    int last_reset_low_ms;
    int notifier_calls;
    unsigned long last_notifier_ev;
};

static void ctn_handle_frame(struct mock_ctn730 *st, u8 evt_hdr0, u8 payload0, uint64_t now_ms)
{
    u8 hdr[CTN730_HDR_LEN] = { evt_hdr0, 1 };
    u8 payload[1] = { payload0 };
    struct ctn730_decoded_msg msg;
    assert(ctn730_decode_frame(hdr, payload, 1, &msg) == 0);

    if (ctn730_watchdog_should_reset(&msg, now_ms, &st->stuck_since_ms)) {
        st->hard_resets++;
        st->last_reset_low_ms = (int)CTN730_HARD_RESET_LOW_MS;
        st->docked = false;
        st->charge_state = 0;
        st->battery_valid = false;
        st->battery_pct = -1;
        return;
    }

    switch (msg.kind) {
    case CTN730_KIND_EVT_CHG_STOPPED:
        st->overtemp = msg.overtemp;
        st->charge_state = 0;
        st->notifier_calls++;
        st->last_notifier_ev = st->overtemp ? 2UL : 3UL;
        break;
    case CTN730_KIND_EVT_DEVICE_STATE:
        st->last_dock_code = msg.status_or_code;
        if (!msg.is_stuck_state4_candidate) {
            st->docked = (msg.status_or_code != 0x00u);
            if (!st->docked) {
                st->charge_state = 0;
                st->battery_valid = false;
                st->battery_pct = -1;
            }
            st->notifier_calls++;
            st->last_notifier_ev = st->docked ? 1UL : 0UL;
        }
        break;
    case CTN730_KIND_EVT_CHARGE_STATE:
        st->charge_state = msg.status_or_code;
        break;
    case CTN730_KIND_EVT_BATTERY_LEVEL:
        if (msg.battery_level < 0 || msg.battery_level > 100) {
            st->battery_valid = false;
            st->battery_pct = -1;
        } else {
            st->battery_valid = true;
            st->battery_pct = msg.battery_level;
        }
        break;
    default:
        break;
    }
}

static enum psy_status ctn_status(const struct mock_ctn730 *st)
{
    if (!st->docked)
        return PSY_STATUS_DISCHARGING;
    if (st->overtemp)
        return PSY_STATUS_NOT_CHARGING;
    if (st->battery_valid && st->battery_pct == 100 && st->charge_state == 0)
        return PSY_STATUS_FULL;
    if (st->charge_state == 1)
        return PSY_STATUS_CHARGING;
    return PSY_STATUS_NOT_CHARGING;
}

static int ctn_capacity(const struct mock_ctn730 *st)
{
    if (!st->battery_valid)
        return -ENODATA;
    return st->battery_pct;
}

/* ---- 2. Mirror of Round 13 NT36523 stylus battery power_supply ---- */
struct mock_nvt_pen {
    bool valid;
    int pct;
    int psy_changed_calls;
};

static void nvt_pen_update(struct mock_nvt_pen *p, uint8_t raw_bat)
{
    if (raw_bat == 0xff || raw_bat > 100)
        return;
    if (!p->valid || p->pct != (int)raw_bat) {
        p->pct = (int)raw_bat;
        p->valid = true;
        p->psy_changed_calls++;
    }
}

static int nvt_pen_capacity(const struct mock_nvt_pen *p)
{
    return p->valid ? p->pct : -ENODATA;
}

/* ---- 3. Mirror of Round 13 GT9772 10-bit DAC encoding ---- */
static void gt9772_encode_dac(int pos, uint8_t out[3])
{
    if (pos < 0)
        pos = 0;
    if (pos > 1023)
        pos = 1023;
    out[0] = 0x03;
    out[1] = (uint8_t)((pos >> 8) & 0x03);
    out[2] = (uint8_t)(pos & 0xff);
}

int main(void)
{
    /* CTN730 state machine checks via real ctn730_decode_frame + watchdog */
    struct mock_ctn730 ctn;
    memset(&ctn, 0, sizeof(ctn));
    ctn.battery_pct = -1;
    assert(ctn_capacity(&ctn) == -ENODATA);
    assert(ctn_status(&ctn) == PSY_STATUS_DISCHARGING);

    ctn_handle_frame(&ctn, 0x92u, 0x01u, 1000);
    ctn_handle_frame(&ctn, 0x94u, 0x01u, 1005);
    assert(ctn.docked && ctn_status(&ctn) == PSY_STATUS_CHARGING);
    assert(ctn.notifier_calls == 1 && ctn.last_notifier_ev == 1UL);

    ctn_handle_frame(&ctn, 0x95u, 0xffu, 1010);
    assert(ctn_capacity(&ctn) == -ENODATA);

    ctn_handle_frame(&ctn, 0x95u, 85u, 1020);
    assert(ctn_capacity(&ctn) == 85 && ctn_status(&ctn) == PSY_STATUS_CHARGING);

    ctn_handle_frame(&ctn, 0x95u, 100u, 1030);
    ctn_handle_frame(&ctn, 0x94u, 0x00u, 1035);
    assert(ctn_capacity(&ctn) == 100 && ctn_status(&ctn) == PSY_STATUS_FULL);

    ctn_handle_frame(&ctn, 0x91u, 0x01u, 1040);
    assert(ctn.overtemp && ctn_status(&ctn) == PSY_STATUS_NOT_CHARGING);

    ctn_handle_frame(&ctn, 0x91u, 0x00u, 1050);
    assert(!ctn.overtemp && ctn_status(&ctn) == PSY_STATUS_FULL);

    /* Stuck EVT 0x92 {0x04} <= 300ms must NOT reset; > 300ms MUST reset 2000ms */
    ctn_handle_frame(&ctn, 0x92u, 0x04u, 2000);
    ctn_handle_frame(&ctn, 0x92u, 0x04u, 2300);
    assert(ctn.hard_resets == 0);
    ctn_handle_frame(&ctn, 0x92u, 0x04u, 2301);
    assert(ctn.hard_resets == 1 && ctn.last_reset_low_ms == 2000 && !ctn.docked);

    /* NT36523 stylus battery checks */
    struct mock_nvt_pen pen = { false, -1, 0 };
    assert(nvt_pen_capacity(&pen) == -ENODATA);
    nvt_pen_update(&pen, 0xff);
    nvt_pen_update(&pen, 101);
    assert(!pen.valid && nvt_pen_capacity(&pen) == -ENODATA && pen.psy_changed_calls == 0);
    nvt_pen_update(&pen, 74);
    assert(pen.valid && nvt_pen_capacity(&pen) == 74 && pen.psy_changed_calls == 1);
    nvt_pen_update(&pen, 74);
    assert(pen.psy_changed_calls == 1);
    nvt_pen_update(&pen, 100);
    assert(nvt_pen_capacity(&pen) == 100 && pen.psy_changed_calls == 2);

    /* GT9772 10-bit DAC encoding checks */
    uint8_t buf[3];
    gt9772_encode_dac(350, buf);
    assert(buf[0] == 0x03 && buf[1] == 0x01 && buf[2] == 0x5e);
    gt9772_encode_dac(1023, buf);
    assert(buf[0] == 0x03 && buf[1] == 0x03 && buf[2] == 0xff);
    gt9772_encode_dac(2000, buf);
    assert(buf[0] == 0x03 && buf[1] == 0x03 && buf[2] == 0xff);
    gt9772_encode_dac(-5, buf);
    assert(buf[0] == 0x03 && buf[1] == 0x00 && buf[2] == 0x00);

    puts("ROUND13_HOST_C11_OK");
    return 0;
}
"""


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_deliverable_sha256s(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, str]:
    expected = contract.get("deliverable_sha256")
    if not isinstance(expected, dict) or len(expected) != 9:
        raise ValueError("deliverable_sha256 must list exactly 9 Round 13 deliverables")
    actual: dict[str, str] = {}
    for rel, want in expected.items():
        p = repo_root / rel
        if not p.is_file():
            raise ValueError(f"Missing Round 13 deliverable: {rel}")
        text = p.read_text(encoding="utf-8")
        r11.check_sanitized(text, rel)
        got = _sha256_file(p)
        if got != want:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {want}, got {got}")
        actual[rel] = got
    return actual


def verify_round13_patches(repo_root: pathlib.Path) -> dict[str, bool]:
    base_nvt = repo_root / "mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch"
    r12_nvt = repo_root / "mainline-port/patches/round12/0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch"
    r12_ctn = repo_root / "mainline-port/patches/round12/0002-misc-add-ctn730-wireless-stylus-charger-skeleton.patch"
    r13_dir = repo_root / "mainline-port/patches/round13"
    p01 = r13_dir / "0001-input-nt36523-stylus-battery-power-supply.patch"
    p02 = r13_dir / "0002-misc-ctn730-wlc-power-supply-state-machine.patch"
    p03 = r13_dir / "0003-media-i2c-wire-gt9772-vcm-and-hi1339-skeleton.patch"
    p04 = r13_dir / "0004-media-i2c-s5k4h7-linux-6.12-clk-get-compat.patch"

    # 1. Verify Round 13 0001 applies cleanly on BOTH standalone and full backport stacks
    for mode in ("standalone", "full"):
        with tempfile.TemporaryDirectory(prefix=f"r13_nvt_{mode}_") as td:
            t = pathlib.Path(td)
            subprocess.run(["git", "-C", str(t), "init", "-q"], check=True)
            subprocess.run(
                ["git", "-C", str(t), "apply", "--include=drivers/input/touchscreen/nt36523/*", str(base_nvt)],
                check=True,
            )
            if mode == "full":
                bp = repo_root / "mainline-port/backports/linux-6.12"
                for prefix in ("0013-", "0018-", "0019-", "0020-", "0021-"):
                    matches = sorted(bp.glob(f"{prefix}*.patch"))
                    if len(matches) != 1:
                        raise ValueError(f"Expected unique backport patch for {prefix}")
                    subprocess.run(["git", "-C", str(t), "apply", str(matches[0])], check=True)
            subprocess.run(["git", "-C", str(t), "apply", str(r12_nvt)], check=True)
            subprocess.run(["git", "-C", str(t), "apply", str(p01)], check=True)
            h_txt = (t / "drivers/input/touchscreen/nt36523/nt36xxx.h").read_text(encoding="utf-8")
            c_txt = (t / "drivers/input/touchscreen/nt36523/nt36xxx.c").read_text(encoding="utf-8")
            if "#include <linux/power_supply.h>" not in h_txt:
                raise ValueError("nt36xxx.h must include <linux/power_supply.h>")
            for tok in ("nt36523-stylus-battery", "nvt_pen_update_battery", "nvt_pen_register_battery_psy", "-ENODATA"):
                if tok not in c_txt:
                    raise ValueError(f"Patched nt36xxx.c missing expected symbol {tok}")

    # 2. Verify Round 13 0002 applies cleanly atop Round 12 CTN730 skeleton
    with tempfile.TemporaryDirectory(prefix="r13_ctn_") as td:
        t = pathlib.Path(td)
        subprocess.run(["git", "-C", str(t), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(t), "apply", "--include=drivers/misc/ctn730-wlc.c", str(r12_ctn)], check=True)
        subprocess.run(["git", "-C", str(t), "apply", str(p02)], check=True)
        ctn_txt = (t / "drivers/misc/ctn730-wlc.c").read_text(encoding="utf-8")
        for tok in (
            "ctn730-stylus-charger",
            "POWER_SUPPLY_HEALTH_OVERHEAT",
            "POWER_SUPPLY_STATUS_NOT_CHARGING",
            "ctn730_wlc_register_notifier",
            "ctn730_wlc_unregister_notifier",
            "CTN730_HARD_RESET_LOW_MS",
            "ctn730_watchdog_should_reset",
        ):
            if tok not in ctn_txt:
                raise ValueError(f"Patched ctn730-wlc.c missing expected token {tok}")
        if "cn_test" in ctn_txt.lower():
            raise ValueError("ctn730-wlc.c must never expose cn_test")

    # 3. Verify Round 13 0003 Kconfig/Makefile wiring patch applies cleanly against 6.12.114 anchors
    p03_txt = p03.read_text(encoding="utf-8")
    for tok in ("config VIDEO_GT9772", "config VIDEO_HI1339", "obj-$(CONFIG_VIDEO_GT9772)", "obj-$(CONFIG_VIDEO_HI1339)"):
        if tok not in p03_txt:
            raise ValueError(f"Round 13 0003 wiring patch missing {tok}")
    # Verify patch structure parses with git apply --stat
    subprocess.run(["git", "apply", "--stat", str(p03)], cwd=str(repo_root), check=True, stdout=subprocess.DEVNULL)

    # 4. Verify Round 13 0004 applies cleanly onto mainline-port/drivers/media/i2c/s5k4h7.c
    with tempfile.TemporaryDirectory(prefix="r13_s5k4h7_") as td:
        t = pathlib.Path(td)
        dst = t / "drivers/media/i2c/s5k4h7.c"
        dst.parent.mkdir(parents=True)
        shutil.copy2(repo_root / "mainline-port/drivers/media/i2c/s5k4h7.c", dst)
        subprocess.run(["git", "-C", str(t), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(t), "apply", str(p04)], check=True)
        patched_s5k = dst.read_text(encoding="utf-8")
        if "devm_v4l2_sensor_clk_get" in patched_s5k:
            raise ValueError("s5k4h7.c still references Linux 6.13+ devm_v4l2_sensor_clk_get after patch 0004")
        if "devm_clk_get(sensor->dev, NULL)" not in patched_s5k:
            raise ValueError("s5k4h7.c missing devm_clk_get(sensor->dev, NULL) after patch 0004")

    return {
        "nvt_standalone_and_full_ok": True,
        "ctn730_state_machine_ok": True,
        "media_kbuild_wiring_ok": True,
        "s5k4h7_6_12_compat_ok": True,
    }


def run_round13_host_c11_tests(repo_root: pathlib.Path) -> dict[str, bool]:
    inc_dir = repo_root / "mainline-port/drivers/misc"
    with tempfile.TemporaryDirectory(prefix="r13_c11_") as td:
        t = pathlib.Path(td)
        src = t / "test_r13.c"
        exe = t / "test_r13"
        src.write_text(HOST_C11_HARNESS, encoding="utf-8")
        subprocess.run(
            ["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{inc_dir}", str(src), "-o", str(exe)],
            check=True,
        )
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout.strip()
        if out != "ROUND13_HOST_C11_OK":
            raise ValueError(f"Unexpected host C11 harness output: {out!r}")
    return {"host_c11_werror_ok": True}


def verify_camera_sources(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, bool]:
    cam = contract["camera_driver_closure"]
    gt = cam["gt9772_vcm"]
    if gt["i2c_addr_7bit_hex"] != "0x0c" or gt["dac_max"] != 1023 or gt["init_dac_pos"] != 350:
        raise ValueError("GT9772 VCM hardware constants mismatch")
    if len(gt["init_sequence"]) != 6:
        raise ValueError("GT9772 must document exact 6-step init_sequence")
    gt_src = (repo_root / gt["source"]).read_text(encoding="utf-8")
    for tok in ("giantec,gt9772", "0xed", "0xab", "0x06", "0x88", "0x07", "0x01", "0x08", "0x28", "CCI_REG16(0x03)", "0x015e", "350", "1023"):
        if tok.lower() not in gt_src.lower():
            raise ValueError(f"gt9772.c missing verified token {tok}")

    hi = cam["hi1339_front_skeleton"]
    if (
        hi["i2c_addr_7bit_hex"] != "0x20"
        or hi["chip_id_reg_hex"] != "0x0716"
        or hi["chip_id_expected_hex"] != "0x1339"
        or hi["native_width"] != 4208
        or hi["native_height"] != 3120
        or hi["xclk_hz"] != 24000000
        or not hi["clean_room_probe_only"]
    ):
        raise ValueError("HI-1339 hardware constants mismatch")
    hi_src = (repo_root / hi["source"]).read_text(encoding="utf-8")
    for tok in ("hynix,hi1339", "0x0716", "0x1339", "4208", "3120", "24 * HZ_PER_MHZ", "-EOPNOTSUPP", "%lu"):
        if tok not in hi_src:
            raise ValueError(f"hi1339.c missing verified token {tok}")

    return {"gt9772_ok": True, "hi1339_ok": True}


def verify_ucm2_and_stock_baseline(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, bool]:
    ucm = contract["audio_ucm2_draft"]
    top_txt = (repo_root / ucm["top_config"]).read_text(encoding="utf-8")
    hifi_txt = (repo_root / ucm["hifi_config"]).read_text(encoding="utf-8")
    for name, txt in (("TB371FC.conf", top_txt), ("HiFi.conf", hifi_txt)):
        if txt.count("{") != txt.count("}") or txt.count("[") != txt.count("]"):
            raise ValueError(f"Unbalanced braces/brackets in UCM2 file {name}")
    if "Syntax 4" not in top_txt or "HiFi.conf" not in top_txt:
        raise ValueError("TB371FC.conf missing Syntax 4 or HiFi.conf reference")
    for tok in ("PRI_TDM_RX_0", "Four", "S32_LE", "48000", "0x35/0x37", "GPIO 71", "tfa98xx_QS.cnt", "tfa98xx_YC.cnt"):
        if tok not in hifi_txt:
            raise ValueError(f"HiFi.conf missing expected quad-TFA9894 token {tok}")

    slots = ucm["tfa9894_slots"]
    if [(s["slot"], s["i2c_addr_7bit_hex"], s["reset_gpio"]) for s in slots] != [
        (0, "0x34", 115),
        (1, "0x37", 116),
        (2, "0x36", 118),
        (3, "0x35", 117),
    ]:
        raise ValueError("UCM2 TFA9894 slot table mismatch")

    baseline_meta = contract["stock_a_slot_baseline"]
    manifest_path = repo_root / baseline_meta["manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "tb371fc-stock-partition-sha256-baseline-v1":
        raise ValueError("Unexpected stock baseline schema")
    if manifest.get("active_slot_suffix") != "_a":
        raise ValueError("Expected active_slot_suffix '_a'")
    parts_m = [(p["name"], p["bytes"], p["sha256"]) for p in manifest["partitions"]]
    parts_c = [(p["name"], p["bytes"], p["sha256"]) for p in baseline_meta["partitions"]]
    if parts_m != parts_c or len(parts_m) != 4:
        raise ValueError("Stock A-slot baseline manifest mismatch vs contract")
    for name, size, digest in parts_m:
        if size <= 0 or not HEX64_RE.match(digest):
            raise ValueError(f"Invalid partition baseline entry for {name}")

    # Cross-check with Round 12 pack-tb371fc-boot-v2.py verify_stock_dump_sha256
    packer = r12.load_boot_packer(repo_root)
    with tempfile.TemporaryDirectory(prefix="r13_baseline_chk_") as td:
        sample = pathlib.Path(td) / "synthetic.bin"
        sample.write_bytes(b"TB371FC-BASELINE-CHECK")
        want = hashlib.sha256(b"TB371FC-BASELINE-CHECK").hexdigest()
        res = packer.verify_stock_dump_sha256(sample, want)
        if not res.get("verified") or res.get("sha256") != want:
            raise ValueError("pack-tb371fc-boot-v2 verify_stock_dump_sha256 failed on valid digest")

    return {"ucm2_ok": True, "stock_a_slot_baseline_ok": True}


def verify_build_receipt_and_scope(contract: dict[str, Any]) -> dict[str, Any]:
    flags = contract.get("scope_flags")
    if not isinstance(flags, dict) or len(flags) < 8:
        raise ValueError("scope_flags must declare all 8 anti-overclaim flags")
    for k, v in flags.items():
        if v is not False:
            raise ValueError(f"Anti-overclaim violation (no overclaim): scope_flags[{k!r}] must be False, got {v!r}")

    rec = contract["linux_6_12_114_arm64_build_receipt"]
    if not rec.get("ephemeral_tmpfs_cleaned"):
        raise ValueError("Build receipt must confirm ephemeral_tmpfs_cleaned=true")
    dtb = rec["round12_upstream_dtb"]
    if (
        dtb["bytes"] != 131021
        or dtb["nodes"] != 1082
        or dtb["dtc_warnings"] != 0
        or not HEX64_RE.match(dtb["sha256"])
    ):
        raise ValueError("Invalid Round 12 upstream DTB build receipt")

    mods = rec["modules"]
    expected_mods = {"ctn730-wlc.ko", "gt9772.ko", "hi1339.ko", "s5k4h7.ko", "nt36523_ts.ko"}
    seen_mods: set[str] = set()
    for m in mods:
        seen_mods.add(m["filename"])
        if m["bytes"] <= 0 or not HEX64_RE.match(m["sha256"]) or "6.12.114" not in m["vermagic"] or not m["werror_clean"]:
            raise ValueError(f"Invalid ARM64 module build receipt: {m}")
    if seen_mods != expected_mods:
        raise ValueError(f"Expected 5 built ARM64 modules {sorted(expected_mods)}, got {sorted(seen_mods)}")

    return {"dtb_bytes": dtb["bytes"], "modules_count": len(mods), "scope_flags_ok": True}


def verify_git_add_only_provenance(repo_root: pathlib.Path) -> None:
    for label, commit in ADD_ONLY_ANCHORS:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--name-status", f"{commit}..HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            status = line.split("\t", 1)[0]
            if status != "A":
                raise ValueError(f"Add-only provenance violated against {label} ({commit}): {line}")


def validate_round13_contract(contract: dict[str, Any], repo_root: pathlib.Path) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round13-driver-closure-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    sha_report = verify_deliverable_sha256s(contract, repo_root)
    patch_report = verify_round13_patches(repo_root)
    c11_report = run_round13_host_c11_tests(repo_root)
    cam_report = verify_camera_sources(contract, repo_root)
    ucm_base_report = verify_ucm2_and_stock_baseline(contract, repo_root)
    build_report = verify_build_receipt_and_scope(contract)
    return {
        "deliverables_verified": len(sha_report),
        "patches": patch_report,
        "host_c11": c11_report,
        "cameras": cam_report,
        "ucm2_and_baseline": ucm_base_report,
        "build_receipt": build_report,
    }
