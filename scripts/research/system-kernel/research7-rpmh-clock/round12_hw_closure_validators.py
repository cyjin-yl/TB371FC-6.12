#!/usr/bin/env python3
"""Validators for Round 12: CTN730 WLC-HCI framing & host C11 test, SMB1396 +
PM8150B charging/thermal safety profile, NT36532 AP500U 14-byte pen packet
decoder + Round 12 patches, camera topology + wakeup sources DTS `cpp`/`dtc`
0-warning compilation, dry-run `pack-tb371fc-boot-v2.py` verification, and
strict add-only provenance (PR #62 through PR #71).
"""

from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import round9_dtb_and_patches_validators as r9
import round11_build_qemu_smoke_validators as r11

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
CONTRACT_PATH = HERE / "tb371fc_round12_hw_closure_contract.json"
README_PATH = REPO_ROOT / "docs/research/2026-12-08/README-round12-hw-closure-drivers-boot-v2.md"
CTN_PROTO_PATH = REPO_ROOT / "mainline-port/drivers/misc/tb371fc-ctn730-proto.h"
PATCH_NVT_PATH = (
    REPO_ROOT
    / "mainline-port/patches/round12/0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch"
)
PATCH_CTN_PATH = (
    REPO_ROOT
    / "mainline-port/patches/round12/0002-misc-add-ctn730-wireless-stylus-charger-skeleton.patch"
)
DTS_R12_PATH = (
    REPO_ROOT / "mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round12-peripherals-6.12.dts"
)
BOOT_PACKER_PATH = REPO_ROOT / "mainline-port/scripts/pack-tb371fc-boot-v2.py"

ADD_ONLY_ANCHORS: tuple[tuple[str, str], ...] = r11.ADD_ONLY_ANCHORS + (
    ("PR #71", "16dc7522e2db87edf10338cfa237b66cfa5be8cc"),
)

HOST_C_TEST_SRC = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "tb371fc-ctn730-proto.h"

/* Faithful model of stock `nvt_ts_work_func` 14-byte pen report at point_data[66..79]. */
struct nvt_pen_decoded {
	uint8_t format_id;
	uint16_t x;
	uint16_t y;
	uint16_t pressure;
	int8_t tilt_x;
	int8_t tilt_y;
	uint16_t distance;
	bool btn_stylus;
	bool btn_stylus2;
	bool btn_touch;
	bool btn_tool_pen;
	uint8_t battery;
	bool release_all;
	bool sync_only;
};

static int decode_nvt_pen_14(const uint8_t pkt[14], struct nvt_pen_decoded *out)
{
	memset(out, 0, sizeof(*out));
	out->format_id = pkt[0];
	if (pkt[0] == 0xffu) {
		out->release_all = true;
		return 0;
	}
	if (pkt[0] == 0xf0u) {
		out->sync_only = true;
		return 0;
	}
	if (pkt[0] != 0x01u)
		return -EINVAL;

	out->x = (uint16_t)(((uint16_t)pkt[1] << 8) | pkt[2]);
	out->y = (uint16_t)(((uint16_t)pkt[3] << 8) | pkt[4]);
	out->pressure = (uint16_t)(((uint16_t)pkt[5] << 8) | pkt[6]);
	/* Matches stock ARM64 `ldrsb` @ 0xa5bc64 and 0xa5bc6c. */
	out->tilt_x = (int8_t)pkt[7];
	out->tilt_y = (int8_t)pkt[8];
	out->distance = (uint16_t)(((uint16_t)pkt[9] << 8) | pkt[10]);
	out->btn_stylus = (pkt[11] & 0x01u) != 0;
	out->btn_stylus2 = ((pkt[11] >> 1) & 0x01u) != 0;
	out->btn_touch = out->pressure != 0;
	out->btn_tool_pen = (out->distance != 0) || (out->pressure != 0);
	out->battery = pkt[12];
	return 0;
}

static void test_ctn730_tx_builders(void)
{
	uint8_t b2[2], b3[3], b4[4];

	assert(ctn730_build_soft_reset(b3) == 3);
	assert(b3[0] == 0x00 && b3[1] == 0x01 && b3[2] == 0x00);

	assert(ctn730_build_chg_enable(b4, CTN730_CHG_ENABLE_DEFAULT_PERIOD_MS) == 4);
	assert(b4[0] == 0x10 && b4[1] == 0x02 && b4[2] == 0xf4 && b4[3] == 0x01);
	assert(ctn730_build_chg_enable(b4, 0) == -EINVAL);

	assert(ctn730_build_chg_disable(b2) == 2);
	assert(b2[0] == 0x11 && b2[1] == 0x00);

	assert(ctn730_build_charging_info_cfg(b4, true) == 4);
	assert(b4[0] == 0x07 && b4[1] == 0x02 && b4[2] == 0x00 && b4[3] == 0x01);
	assert(ctn730_build_charging_info_cfg(b4, false) == 4);
	assert(b4[0] == 0x07 && b4[1] == 0x02 && b4[2] == 0x00 && b4[3] == 0x00);

	assert(ctn730_build_app_chn_enable(b2) == 2);
	assert(b2[0] == 0x20 && b2[1] == 0x00);
}

static void test_ctn730_rx_decoder_and_watchdog(void)
{
	struct ctn730_decoded_msg msg;
	uint64_t first = 0;

	/* EVT 0x80: normal init */
	const uint8_t h_rst[2] = { 0x80, 0x01 };
	const uint8_t p_zero[1] = { 0x00 };
	assert(ctn730_decode_frame(h_rst, p_zero, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_EVT_RESET && msg.status_or_code == 0);

	/* EVT 0x91: overtemp charge stop */
	const uint8_t h_ot[2] = { 0x91, 0x01 };
	const uint8_t p_one[1] = { 0x01 };
	assert(ctn730_decode_frame(h_ot, p_one, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_EVT_CHG_STOPPED && msg.overtemp);

	/* EVT 0x95: battery level 100 and 0xff -> -1 (stock csinv behavior) */
	const uint8_t h_bat[2] = { 0x95, 0x01 };
	const uint8_t p_100[1] = { 100 };
	const uint8_t p_ff[1] = { 0xff };
	assert(ctn730_decode_frame(h_bat, p_100, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_EVT_BATTERY_LEVEL && msg.battery_level == 100);
	assert(ctn730_decode_frame(h_bat, p_ff, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_EVT_BATTERY_LEVEL && msg.battery_level == -1);

	/* EVT 0x92 {0x04}: stuck > 300 ms hard-reset watchdog */
	const uint8_t h_st[2] = { 0x92, 0x01 };
	const uint8_t p_4[1] = { 0x04 };
	assert(ctn730_decode_frame(h_st, p_4, 1, &msg) == 0);
	assert(msg.is_stuck_state4_candidate);
	assert(!ctn730_watchdog_should_reset(&msg, 1000, &first));
	assert(!ctn730_watchdog_should_reset(&msg, 1300, &first)); /* <= 300 ms */
	assert(ctn730_watchdog_should_reset(&msg, 1301, &first));  /* > 300 ms */
	assert(first == 0);

	/* Non-0x04 event clears watchdog timer */
	assert(!ctn730_watchdog_should_reset(&msg, 2000, &first));
	assert(ctn730_decode_frame(h_st, p_one, 1, &msg) == 0);
	assert(!msg.is_stuck_state4_candidate);
	assert(!ctn730_watchdog_should_reset(&msg, 2500, &first));
	assert(first == 0);

	/* RSP 0x50 (CHG_ENABLE) OK and error */
	const uint8_t h_rsp50[2] = { 0x50, 0x01 };
	const uint8_t p_err[1] = { 0x05 };
	assert(ctn730_decode_frame(h_rsp50, p_zero, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_RSP_STATUS && msg.status_or_code == 0);
	assert(ctn730_decode_frame(h_rsp50, p_err, 1, &msg) == 0);
	assert(msg.kind == CTN730_KIND_RSP_STATUS && msg.status_or_code == 5);

	/* EVT 0xA4 (APP_CTRL_CHN_RECEIVE_DATA): 1=last, 0=more */
	const uint8_t h_rx[2] = { 0xa4, 0x01 };
	assert(ctn730_decode_frame(h_rx, p_one, 1, &msg) == 0 && !msg.app_chn_more_data);
	assert(ctn730_decode_frame(h_rx, p_zero, 1, &msg) == 0 && msg.app_chn_more_data);

	/* Truncated / CMD-direction frame rejection */
	assert(ctn730_decode_frame(h_rsp50, NULL, 0, &msg) == -EMSGSIZE);
	const uint8_t h_bad_empty[2] = { 0x50, 0x00 };
	assert(ctn730_decode_frame(h_bad_empty, p_zero, 0, &msg) == -EPROTO);
	const uint8_t h_cmd[2] = { 0x10, 0x00 };
	assert(ctn730_decode_frame(h_cmd, NULL, 0, &msg) == -EPROTO);
}

static void test_nvt_pen_14byte_decoder(void)
{
	struct nvt_pen_decoded d;
	/* Active pen at 10x super-res (18400=0x47e0, 29440=0x7300), pressure=4095 (0x0fff),
	 * tilt_x=-45 (0xd3), tilt_y=+60 (0x3c), distance=1, both barrel buttons pressed, bat=95.
	 */
	const uint8_t active[14] = {
		0x01, 0x47, 0xe0, 0x73, 0x00, 0x0f, 0xff,
		0xd3, 0x3c, 0x00, 0x01, 0x03, 95, 0x00
	};
	assert(decode_nvt_pen_14(active, &d) == 0);
	assert(d.x == 18400 && d.y == 29440);
	assert(d.pressure == 4095 && d.btn_touch && d.btn_tool_pen);
	assert(d.tilt_x == -45 && d.tilt_y == 60);
	assert(d.distance == 1 && d.btn_stylus && d.btn_stylus2 && d.battery == 95);

	/* Hover only: pressure=0, distance=1, tilt_x=-60 (0xc4), tilt_y=-1 (0xff). */
	const uint8_t hover[14] = {
		0x01, 0x03, 0xe8, 0x07, 0xd0, 0x00, 0x00,
		0xc4, 0xff, 0x00, 0x01, 0x01, 100, 0x00
	};
	assert(decode_nvt_pen_14(hover, &d) == 0);
	assert(d.x == 1000 && d.y == 2000 && d.pressure == 0);
	assert(!d.btn_touch && d.btn_tool_pen && d.btn_stylus && !d.btn_stylus2);
	assert(d.tilt_x == -60 && d.tilt_y == -1);

	/* Format 0xF0: Pen ID sync only */
	uint8_t pen_id[14] = { 0xf0 };
	assert(decode_nvt_pen_14(pen_id, &d) == 0 && d.sync_only && !d.release_all);

	/* Format 0xFF: Pen lifted */
	uint8_t lift[14] = { 0xff };
	assert(decode_nvt_pen_14(lift, &d) == 0 && d.release_all && !d.sync_only);

	/* Unknown format rejected */
	uint8_t bad[14] = { 0x02 };
	assert(decode_nvt_pen_14(bad, &d) == -EINVAL);
}

int main(void)
{
	test_ctn730_tx_builders();
	test_ctn730_rx_decoder_and_watchdog();
	test_nvt_pen_14byte_decoder();
	printf("HOST_C_ROUND12_OK\n");
	return 0;
}
"""


def load_boot_packer(repo_root: pathlib.Path = REPO_ROOT):
    path = repo_root / "mainline-port/scripts/pack-tb371fc-boot-v2.py"
    spec = importlib.util.spec_from_file_location("pack_tb371fc_boot_v2", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_host_c_tests(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("clang")
    if not cc:
        raise RuntimeError("No host C compiler (gcc/clang) found in PATH")
    inc_dir = repo_root / "mainline-port/drivers/misc"
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        src = root / "test_r12.c"
        exe = root / "test_r12"
        src.write_text(HOST_C_TEST_SRC, encoding="utf-8")
        subprocess.run(
            [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{inc_dir}", str(src), "-o", str(exe)],
            check=True,
            capture_output=True,
            text=True,
        )
        run = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
        if run.stdout.strip() != "HOST_C_ROUND12_OK":
            raise ValueError(f"Unexpected host C test output: {run.stdout!r}")
    return {"host_c_ok": True, "compiler": pathlib.Path(cc).name}


def verify_round12_patches(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    # 1. Verify 0001-input-nt36523 patch applies cleanly onto nt36xxx.c extracted from 0002.
    wip_nvt = repo_root / "mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch"
    p_nvt = (
        repo_root
        / "mainline-port/patches/round12/0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch"
    )
    r11.check_sanitized(p_nvt.read_text(encoding="utf-8"), str(p_nvt))
    nt_c = r11.extract_file_from_new_file_patch(wip_nvt, "drivers/input/touchscreen/nt36523/nt36xxx.c")
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        dst = root / "drivers/input/touchscreen/nt36523/nt36xxx.c"
        dst.parent.mkdir(parents=True)
        dst.write_text(nt_c, encoding="utf-8")
        subprocess.run(["git", "apply", "--check", str(p_nvt)], cwd=root, check=True, capture_output=True, text=True)
        subprocess.run(["git", "apply", str(p_nvt)], cwd=root, check=True, capture_output=True, text=True)
        patched = dst.read_text(encoding="utf-8")
        if "pen_tilt_x = (int8_t)point_data[73];" not in patched:
            raise ValueError("Patched nt36xxx.c missing explicit (int8_t) tilt_x cast")
        if "pen_tilt_y = (int8_t)point_data[74];" not in patched:
            raise ValueError("Patched nt36xxx.c missing explicit (int8_t) tilt_y cast")
        if "else if (pen_format_id == 0xF0) {\n\t\t\t\t/* Pen ID frame" not in patched:
            raise ValueError("Patched nt36xxx.c missing 0xF0 pen ID input_sync hunk")

    # 2. Verify 0002-misc-ctn730 patch applies cleanly to Linux 6.12 drivers/misc/{Kconfig,Makefile} fixture.
    p_ctn = (
        repo_root
        / "mainline-port/patches/round12/0002-misc-add-ctn730-wireless-stylus-charger-skeleton.patch"
    )
    ctn_text = p_ctn.read_text(encoding="utf-8")
    r11.check_sanitized(ctn_text, str(p_ctn))
    ctn_code = r11.extract_file_from_new_file_patch(p_ctn, "drivers/misc/ctn730-wlc.c")
    for forbidden_cmd in ("cn_test", "HOST_CTRL_DL_WRITE_FLASH", "ctn730_get_mac"):
        if forbidden_cmd in ctn_code:
            raise ValueError(f"CTN730 companion skeleton must stay read-safe (found {forbidden_cmd})")

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        misc = root / "drivers/misc"
        misc.mkdir(parents=True)
        kcfg = [f"# line {i}\n" for i in range(1, 620)]
        kcfg[607:614] = [
            "config NSM\n",
            "\t  To compile this driver as a module, choose M here.\n",
            "\t  The module will be called nsm.\n",
            "\n",
            'source "drivers/misc/c2port/Kconfig"\n',
            'source "drivers/misc/eeprom/Kconfig"\n',
            'source "drivers/misc/cb710/Kconfig"\n',
        ]
        (misc / "Kconfig").write_text("".join(kcfg), encoding="utf-8")
        mk = [f"# mk {i}\n" for i in range(1, 75)]
        mk[70:74] = [
            "obj-$(CONFIG_TPS6594_PFSM)\t+= tps6594-pfsm.o\n",
            "obj-$(CONFIG_NSM)\t\t+= nsm.o\n",
            "obj-$(CONFIG_MARVELL_CN10K_DPI)\t+= mrvl_cn10k_dpi.o\n",
            "obj-$(CONFIG_TPS6594_ESM)\t+= tps6594-esm.o\n",
        ]
        (misc / "Makefile").write_text("".join(mk[:74]), encoding="utf-8")
        subprocess.run(["git", "apply", "--check", str(p_ctn)], cwd=root, check=True, capture_output=True, text=True)
        subprocess.run(["git", "apply", str(p_ctn)], cwd=root, check=True, capture_output=True, text=True)
        if not (misc / "ctn730-wlc.c").is_file():
            raise ValueError("ctn730-wlc.c not created by patch")

    return {"nvt_patch_ok": True, "ctn_patch_ok": True}


def verify_round12_dts_compile(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    dtc = r9.find_dtc()
    cpp = shutil.which("cpp")
    if not cpp:
        raise RuntimeError("`cpp` preprocessor not found in PATH")
    dts_dir = repo_root / "mainline-port/arch/arm64/boot/dts/qcom"
    r12_dts = dts_dir / "sm8250-lenovo-tb371fc-round12-peripherals-6.12.dts"
    r11.check_sanitized(r12_dts.read_text(encoding="utf-8"), str(r12_dts))

    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        inc = root / "include"
        r9._write_sm8250_stub_includes(inc)
        (inc / "dt-bindings/clock/qcom,camcc-sm8250.h").write_text(
            "#define CAM_CC_MCLK0_CLK 73\n#define CAM_CC_MCLK1_CLK 75\n",
            encoding="utf-8",
        )
        # Append camera CCI / CAMSS / CAMCC and PM8150L flash stub nodes to stub sm8250.dtsi.
        extra_dtsi = """
/ {
	soc@0 {
		camcc: clock-controller@ad00000 {
			compatible = "qcom,sm8250-camcc";
			reg = <0 0x0ad00000 0 0x10000>;
			#clock-cells = <1>;
		};

		cci0: cci@ac4f000 {
			#address-cells = <1>;
			#size-cells = <0>;
			reg = <0 0x0ac4f000 0 0x1000>;
			cci0_i2c0: i2c-bus@0 {
				reg = <0>;
				#address-cells = <1>;
				#size-cells = <0>;
			};
		};

		cci1: cci@ac50000 {
			#address-cells = <1>;
			#size-cells = <0>;
			reg = <0 0x0ac50000 0 0x1000>;
			cci1_i2c0: i2c-bus@0 {
				reg = <0>;
				#address-cells = <1>;
				#size-cells = <0>;
			};
		};

		camss: isp@acb3000 {
			reg = <0 0x0acb3000 0 0x1000>;
		};

		pm8150l_flash: led-controller@d300 {
			reg = <0 0x0000d300 0 0x100>;
		};
	};
};
"""
        sm_stub = inc / "sm8250.dtsi"
        sm_stub.write_text(sm_stub.read_text(encoding="utf-8") + extra_dtsi, encoding="utf-8")

        pre = root / "r12.pre.dts"
        dtb = root / "r12.dtb"
        subprocess.run(
            [
                cpp,
                "-nostdinc",
                "-I",
                str(inc),
                "-I",
                str(dts_dir),
                "-undef",
                "-x",
                "assembler-with-cpp",
                str(r12_dts),
                "-o",
                str(pre),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        proc = subprocess.run(
            [dtc, "-I", "dts", "-O", "dtb", "-W", "no-unit_address_vs_reg", "-o", str(dtb), str(pre)],
            check=True,
            capture_output=True,
            text=True,
        )
        if proc.stderr.strip():
            raise ValueError(f"dtc produced warnings on Round 12 DTS:\n{proc.stderr}")
        blob = dtb.read_bytes()
        nodes = r9.parse_fdt(blob)

    def u32(node_path: str, prop: str) -> list[int]:
        raw = nodes[node_path][prop]
        return [int.from_bytes(raw[i : i + 4], "big") for i in range(0, len(raw), 4)]

    # Verify key Round 12 camera, battery, SMB1396, hall, keyboard wakeup, and fingerprint nodes.
    rear_s5k = "/soc@0/cci@ac4f000/i2c-bus@0/camera@10"
    rear_gc = "/soc@0/cci@ac4f000/i2c-bus@0/camera@31"
    front_hi = "/soc@0/cci@ac50000/i2c-bus@0/camera@20"
    front_ee = "/soc@0/cci@ac50000/i2c-bus@0/eeprom@51"
    hall = "/soc@0/geniqup@ac0000/i2c@a84000/hall@18"
    kbd = "/soc@0/geniqup@ac0000/i2c@a94000/keyboard-cover@60"
    smb = "/soc@0/geniqup@8c0000/i2c@888000/pmic@34"
    batt = "/battery"
    fp = "/fingerprint"

    for p in (rear_s5k, rear_gc, front_hi, front_ee, hall, kbd, smb, batt, fp):
        if p not in nodes:
            raise ValueError(f"Missing expected node in compiled Round 12 DTB: {p}")

    if nodes[rear_s5k]["compatible"].rstrip(b"\x00") != b"samsung,s5k4h7" or u32(rear_s5k, "reg") != [0x10]:
        raise ValueError("Rear S5K4H7 camera node mismatch")
    if nodes[rear_gc]["compatible"].rstrip(b"\x00") != b"galaxycore,gc08a3" or u32(rear_gc, "reg") != [0x31]:
        raise ValueError("Rear GC08A3 camera node mismatch")
    if nodes[front_hi]["compatible"].rstrip(b"\x00") != b"hynix,hi1339" or u32(front_hi, "reg") != [0x20]:
        raise ValueError("Front HI-1339 camera node mismatch")
    if u32(front_ee, "reg") != [0x51] or "read-only" not in nodes[front_ee]:
        raise ValueError("Front camera EEPROM @0x51 mismatch")
    if u32(rear_s5k, "assigned-clock-rates") != [24000000] or u32(front_hi, "assigned-clock-rates") != [24000000]:
        raise ValueError("Camera MCLK must be 24 MHz")
    if u32(batt, "charge-full-design-microamp-hours") != [10200000]:
        raise ValueError("Battery design capacity mismatch")
    if u32(smb, "qcom,div2-cp-min-ilim-ua") != [750000] or u32(smb, "lenovo,cp-min-icl-ua") != [1500000]:
        raise ValueError("SMB1396 min ILIM/ICL mismatch")
    if u32(smb, "lenovo,smb5-fv-max-uv") != [4490000] or u32(smb, "lenovo,smb5-fcc-max-ua") != [6000000]:
        raise ValueError("SMB5 FV/FCC ceiling mismatch")
    if "wakeup-source" not in nodes[kbd]:
        raise ValueError("Keyboard dock @0x60 missing wakeup-source")
    if nodes[hall]["status"].rstrip(b"\x00") != b"disabled":
        raise ValueError("Unbound Hall sensor @0x18 must stay disabled")
    for p in (rear_s5k, rear_gc, front_hi, front_ee, smb, batt, fp):
        if nodes[p]["status"].rstrip(b"\x00") != b"disabled":
            raise ValueError(f"Unverified node {p} must stay status=disabled")

    return {"round12_dtb_ok": True, "round12_dtb_bytes": len(blob), "node_count": len(nodes)}


def verify_boot_packer(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    packer = load_boot_packer(repo_root)
    src_text = (repo_root / "mainline-port/scripts/pack-tb371fc-boot-v2.py").read_text(encoding="utf-8")
    r11.check_sanitized(src_text, "pack-tb371fc-boot-v2.py")

    k = b"KERNEL_DATA_" * 511
    r = b"RAMDISK_DATA" * 333
    d = b"\xd0\x0d\xfe\xed" + b"\x42" * 516
    img = packer.pack_boot_v2_bytes(k, r, d)
    receipt = packer.parse_and_verify_boot_v2(img)
    if not receipt["aosp_id_sha1_matches"] or receipt["header_version"] != 2 or receipt["header_size"] != 1660:
        raise ValueError("Boot v2 packer receipt verification failed")
    if receipt["image_sha256"] != "1a5952f1bda7b14a4be6bf17d53d54d86bd431f250f94d7862a3e0e2f04b45bc":
        raise ValueError(f"Unexpected deterministic boot v2 parity SHA-256: {receipt['image_sha256']}")

    # Ensure /dev/ output is strictly refused.
    for dev_path in ("/dev/null", "/dev/block/by-name/boot_a"):
        try:
            packer.ensure_safe_output_path(pathlib.Path(dev_path))
        except ValueError:
            pass
        else:
            raise ValueError(f"Packer failed to refuse device path: {dev_path}")

    # Ensure partition overflow (> max_partition_bytes) is refused.
    try:
        packer.pack_boot_v2_bytes(k, r, d, max_partition_bytes=8192)
    except ValueError:
        pass
    else:
        raise ValueError("Packer failed to reject oversized boot image")

    # Verify CLI verify-stock-sha256 round-trip on temp file.
    with tempfile.TemporaryDirectory() as td:
        dump = pathlib.Path(td) / "stock_boot_sample.bin"
        dump.write_bytes(b"STOCK_SAMPLE")
        expected = hashlib.sha256(b"STOCK_SAMPLE").hexdigest()
        res = packer.verify_stock_dump_sha256(dump, expected)
        if not res["verified"]:
            raise ValueError("verify_stock_dump_sha256 returned false")

    return {"packer_ok": True, "parity_sha256": receipt["image_sha256"], "parity_bytes": len(img)}


def validate_round12_contract(
    contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT
) -> dict[str, Any]:
    if contract.get("schema") != "tb371fc-round12-hw-closure-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")
    if contract.get("round") != 12:
        raise ValueError(f"Unexpected round: {contract.get('round')!r}")

    scope = contract["scope_flags"]
    for must_be_false in (
        "physical_hardware_mutated",
        "boot_slot_flashed",
        "ctn730_cn_test_invoked",
        "ctn730_mac_read",
        "hall_sensor_bound_in_stock",
        "proprietary_blobs_committed",
        "kernel_binaries_committed",
    ):
        if scope.get(must_be_false) is not False:
            raise ValueError(f"Scope flag {must_be_false} must remain false (no overclaim)")
    for must_be_true in (
        "ctn730_protocol_disassembly_verified",
        "nt36532_pen_packet_disassembly_verified",
        "smb1396_smb5_safety_bounds_dt_verified",
        "camera_topology_dt_and_camx_verified",
        "boot_v2_mkbootimg_byte_parity_verified",
    ):
        if scope.get(must_be_true) is not True:
            raise ValueError(f"Scope flag {must_be_true} must be true")

    # Verify all new Round 12 deliverable file digests.
    for item in contract["deliverables"]:
        p = repo_root / item["path"]
        actual = r11.sha256_file(p)
        if actual != item["sha256"]:
            raise ValueError(f"Deliverable SHA-256 mismatch for {item['path']}: got {actual}")

    # Sanity-check core charging safety bounds (never allow unsafe guessed values).
    chg = contract["charging_and_thermal_profile"]
    smb5 = chg["pm8150b_smb5"]
    if smb5["fv_max_uv"] != 4490000 or smb5["jeita_fv_uv"] != 4450000:
        raise ValueError("SMB5 float voltage safety bound mismatch")
    if smb5["fcc_max_ua"] != 6000000 or smb5["jeita_fcc_ua"] != 3000000:
        raise ValueError("SMB5 fast-charge current safety bound mismatch")
    if smb5["charger_temp_max_deci_c"] != 800 or smb5["wd_bark_time_secs"] != 16:
        raise ValueError("SMB5 thermal/watchdog safety bound mismatch")
    if len(smb5["thermal_mitigation_ua"]) != 16 or len(smb5["pd_thermal_mitigation_ua"]) != 16:
        raise ValueError("SMB5 thermal mitigation arrays must have 16 steps")
    if smb5["thermal_mitigation_ua"] != sorted(smb5["thermal_mitigation_ua"], reverse=True):
        raise ValueError("SMB5 thermal_mitigation_ua must be monotonically non-increasing")
    if smb5["pd_thermal_mitigation_ua"] != sorted(smb5["pd_thermal_mitigation_ua"], reverse=True):
        raise ValueError("SMB5 pd_thermal_mitigation_ua must be monotonically non-increasing")
    cp = chg["smb1396_div2_cp"]
    if cp["div2_cp_min_ilim_ua"] != 750000 or cp["min_icl_ua"] != 1500000:
        raise ValueError("SMB1396 div2 CP min ILIM/ICL mismatch")

    # Sanity-check CTN730 opcodes & timings.
    ctn = contract["ctn730_wireless_stylus_charger"]
    if ctn["i2c_addr_hex"] != "0x28" or ctn["gpios"] != {"enable": 160, "rst": 84, "irq": 111}:
        raise ValueError("CTN730 address/GPIO mismatch")
    if len(ctn["rsp_opcodes"]) != 10 or len(ctn["evt_opcodes"]) != 8:
        raise ValueError("CTN730 RSP/EVT opcode counts mismatch stock switch tables")

    # Sanity-check NT36532 14-byte pen report layout.
    pen = contract["nt36532_ap500u_stylus"]
    if pen["pen_data_len"] != 14 or pen["super_resolution"] != 10:
        raise ValueError("NT36532 PEN_DATA_LEN / super-resolution mismatch")
    if pen["axes"]["abs_x_max"] != 18400 or pen["axes"]["abs_y_max"] != 29440:
        raise ValueError("NT36532 pen ABS_X/ABS_Y max mismatch")
    if pen["axes"]["tilt_min"] != -60 or pen["axes"]["tilt_max"] != 60:
        raise ValueError("NT36532 pen tilt bounds mismatch")

    # Sanity-check camera I2C addresses & chip IDs.
    cams = contract["camera_topology"]["sensors"]
    got_cams = {(c["model"], c["i2c_addr_7bit_hex"], c["chip_id_hex"]) for c in cams}
    want_cams = {
        ("s5k4h7", "0x10", "0x487b"),
        ("gc08a3", "0x31", "0x08a3"),
        ("hi1339", "0x20", "0x1339"),
    }
    if got_cams != want_cams:
        raise ValueError(f"Camera sensor table mismatch: {got_cams}")

    host_c = verify_host_c_tests(repo_root)
    patches = verify_round12_patches(repo_root)
    dts = verify_round12_dts_compile(repo_root)
    packer = verify_boot_packer(repo_root)

    return {
        "schema": contract["schema"],
        "host_c": host_c,
        "patches": patches,
        "dts": dts,
        "packer": packer,
    }


def verify_git_add_only_provenance(repo_root: pathlib.Path = REPO_ROOT) -> None:
    """Verify strict add-only provenance against PR #62 through PR #71 anchors."""
    for label, commit in ADD_ONLY_ANCHORS:
        proc = subprocess.run(
            ["git", "diff", "--name-status", "--diff-filter=MDTRCU", f"{commit}..HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        violations = [line for line in proc.stdout.splitlines() if line.strip()]
        if violations:
            raise ValueError(
                f"Strict add-only violation against {label} ({commit}):\n" + "\n".join(violations)
            )
