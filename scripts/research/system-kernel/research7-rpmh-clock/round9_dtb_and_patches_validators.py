#!/usr/bin/env python3
"""Round 9 validator: real cpp+dtc DTB build & FDT verification, driver fixup
patch git-apply + host C compilation checks, and Linux 6.12 firmware inventory.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import tempfile
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
CONTRACT_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "tb371fc_round9_dtb_build_driver_patches_fw_contract.json"
)
README_PATH = (
    REPO_ROOT
    / "docs/research/2026-12-08/README-round9-dtb-build-driver-patches-fw.md"
)

ADD_ONLY_ANCHORS = (
    ("PR #62", "6a88659f20eb8243d2a6459ce092137213af6bd7"),
    ("PR #63", "af5b336e2965a943f9017cf90c9d8bb1cfac60e8"),
    ("PR #64", "3176bad56e1ace84a7f9000e106b30dab9c00e5e"),
    ("PR #65", "af7d8b924a607f4a160a554e73c998bc2967c8a1"),
    ("PR #66", "df8f25aa25bf67d0422d9282309547f72414011e"),
    ("PR #67", "d5ac498f3f2f16a2497bcd5190a060bad2704df2"),
    ("PR #68", "5a45d23f69e0423409ab4522fe1a4927d81e8fed"),
)

FORBIDDEN_PATTERNS = (
    re.compile(r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b"),
    re.compile(r"\b(?:ghp_|gho_|github_pat_)[A-Za-z0-9_]{10,}\b"),
    re.compile(r"\bdev_[0-9a-f]{24,}\b"),
    re.compile(r"\badb-[A-Z0-9]{6,}-[A-Z0-9]{4,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:ro\.serialno|persist\.adb\.wifi\.guid|imei|bt_mac|wlan_mac_addr)\s*[:=]"),
    re.compile(r"/home/[a-zA-Z0-9_-]+/\.gemini"),
)

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_no_sensitive_leaks(text: str, label: str) -> None:
    for pat in FORBIDDEN_PATTERNS:
        m = pat.search(text)
        if m:
            raise ValueError(f"Sensitive leak detected in {label}: {m.group(0)!r}")


def find_dtc() -> str:
    env_dtc = os.environ.get("DTC")
    if env_dtc and pathlib.Path(env_dtc).is_file():
        return env_dtc
    which_dtc = shutil.which("dtc")
    if which_dtc:
        return which_dtc
    candidates = sorted(glob.glob("/usr/src/kernels/*/scripts/dtc/dtc"))
    for cand in reversed(candidates):
        if os.access(cand, os.X_OK):
            return cand
    raise RuntimeError("No executable `dtc` found in PATH or /usr/src/kernels/*/scripts/dtc/dtc")


def parse_fdt(data: bytes) -> dict[str, dict[str, bytes]]:
    """Minimal strict Flattened Device Tree (v17) parser returning node->prop->bytes."""
    if len(data) < 40:
        raise ValueError("DTB shorter than 40-byte FDT header")
    (
        magic,
        totalsize,
        off_struct,
        off_strings,
        _off_mem_rsvmap,
        version,
        last_comp_version,
        _boot_cpuid,
        size_strings,
        size_struct,
    ) = struct.unpack_from(">10I", data, 0)
    if magic != FDT_MAGIC:
        raise ValueError(f"Bad FDT magic: 0x{magic:08x}")
    if totalsize > len(data) or version < 17 or last_comp_version > 17:
        raise ValueError(f"Unsupported FDT header: size={totalsize} ver={version}")
    if off_struct + size_struct > totalsize or off_strings + size_strings > totalsize:
        raise ValueError("FDT structure/strings blocks exceed totalsize")

    strings_blk = data[off_strings : off_strings + size_strings]

    def read_cstr(off: int) -> str:
        end = strings_blk.index(b"\x00", off)
        return strings_blk[off:end].decode("utf-8")

    pos = off_struct
    end = off_struct + size_struct
    stack: list[str] = []
    nodes: dict[str, dict[str, bytes]] = {}

    while pos < end:
        (token,) = struct.unpack_from(">I", data, pos)
        pos += 4
        if token == FDT_BEGIN_NODE:
            nul = data.index(b"\x00", pos)
            name = data[pos:nul].decode("utf-8")
            pos = (nul + 4) & ~3
            if not stack:
                path = "/"
            elif stack[-1] == "/":
                path = "/" + name
            else:
                path = stack[-1] + "/" + name
            stack.append(path)
            nodes.setdefault(path, {})
        elif token == FDT_END_NODE:
            if not stack:
                raise ValueError("Unbalanced FDT_END_NODE")
            stack.pop()
        elif token == FDT_PROP:
            prop_len, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            val = data[pos : pos + prop_len]
            pos = (pos + prop_len + 3) & ~3
            nodes[stack[-1]][read_cstr(nameoff)] = val
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            raise ValueError(f"Unknown FDT token: 0x{token:x}")

    if stack:
        raise ValueError(f"Unclosed FDT nodes: {stack}")
    return nodes


def fdt_strings(raw: bytes) -> list[str]:
    if not raw.endswith(b"\x00"):
        raise ValueError(f"Non-NUL-terminated stringlist: {raw!r}")
    return [part.decode("utf-8") for part in raw[:-1].split(b"\x00")]


def fdt_u32_list(raw: bytes) -> list[int]:
    if len(raw) % 4 != 0:
        raise ValueError(f"Non-32-bit aligned cell property: len={len(raw)}")
    return list(struct.unpack(f">{len(raw) // 4}I", raw))


def _write_sm8250_stub_includes(inc: pathlib.Path) -> None:
    """Create faithful Linux 6.12 SM8250 + PM8150x DT header/dtsi stubs for offline dtc."""
    for sub in ("gpio", "interrupt-controller", "regulator", "usb", "input", "clock"):
        (inc / "dt-bindings" / sub).mkdir(parents=True, exist_ok=True)
    (inc / "dt-bindings/gpio/gpio.h").write_text(
        "#define GPIO_ACTIVE_HIGH 0\n#define GPIO_ACTIVE_LOW 1\n", encoding="utf-8"
    )
    (inc / "dt-bindings/interrupt-controller/irq.h").write_text(
        "#define IRQ_TYPE_NONE 0\n"
        "#define IRQ_TYPE_EDGE_RISING 1\n"
        "#define IRQ_TYPE_EDGE_FALLING 2\n"
        "#define IRQ_TYPE_EDGE_BOTH 3\n"
        "#define IRQ_TYPE_LEVEL_HIGH 4\n"
        "#define IRQ_TYPE_LEVEL_LOW 8\n",
        encoding="utf-8",
    )
    (inc / "dt-bindings/regulator/qcom,rpmh-regulator.h").write_text(
        "#define RPMH_REGULATOR_MODE_RET 0\n"
        "#define RPMH_REGULATOR_MODE_LPM 1\n"
        "#define RPMH_REGULATOR_MODE_AUTO 2\n"
        "#define RPMH_REGULATOR_MODE_HPM 3\n",
        encoding="utf-8",
    )
    (inc / "dt-bindings/usb/pd.h").write_text(
        "#define PDO_FIXED_DUAL_ROLE (1 << 29)\n"
        "#define PDO_FIXED_USB_COMM (1 << 26)\n"
        "#define PDO_FIXED_DATA_SWAP (1 << 25)\n"
        "#define PDO_FIXED(mv, ma, flags) ((((mv)/50) << 10) | ((ma)/10) | (flags))\n"
        "#define PDO_VAR(min_mv, max_mv, ma) ((2U << 30) | (((max_mv)/50) << 20) | (((min_mv)/50) << 10) | ((ma)/10))\n",
        encoding="utf-8",
    )
    (inc / "dt-bindings/input/linux-event-codes.h").write_text(
        "#define KEY_VOLUMEDOWN 114\n#define KEY_VOLUMEUP 115\n", encoding="utf-8"
    )
    (inc / "dt-bindings/clock/qcom,dispcc-sm8250.h").write_text(
        "#define DISP_CC_MDSS_MDP_CLK 18\n#define DISP_CC_MDSS_VSYNC_CLK 24\n",
        encoding="utf-8",
    )
    (inc / "sm8250.dtsi").write_text(
        """#include <dt-bindings/interrupt-controller/irq.h>
#include <dt-bindings/input/linux-event-codes.h>
#include <dt-bindings/clock/qcom,dispcc-sm8250.h>
#define DSI_BYTE_PLL_CLK 0
#define DSI_PIXEL_PLL_CLK 1

/ {
	#address-cells = <2>;
	#size-cells = <2>;

	reserved-memory {
		#address-cells = <2>;
		#size-cells = <2>;
		ranges;
	};

	soc: soc@0 {
		#address-cells = <2>;
		#size-cells = <2>;
		ranges = <0 0 0 0 0 0xffffffff>;

		tlmm: pinctrl@f100000 {
			compatible = "qcom,sm8250-pinctrl";
			reg = <0 0x0f100000 0 0x300000>;
			gpio-controller;
			#gpio-cells = <2>;
			interrupt-controller;
			#interrupt-cells = <2>;

			pcie1_default_state: pcie1-default-state {
				wake-pins {
					pins = "gpio84";
					bias-pull-up;
				};
			};
		};

		apps_rsc: rsc@18200000 {
			compatible = "qcom,rpmh-rsc";
			reg = <0 0x18200000 0 0x10000>;
		};

		gpi_dma0: dma-controller@900000 { reg = <0 0x00900000 0 0x60000>; };
		gpi_dma1: dma-controller@a00000 { reg = <0 0x00a00000 0 0x60000>; };
		gpi_dma2: dma-controller@800000 { reg = <0 0x00800000 0 0x60000>; };

		qupv3_id_0: geniqup@9c0000 {
			reg = <0 0x009c0000 0 0x2000>;
			#address-cells = <2>;
			#size-cells = <2>;
			ranges;
			i2c1: i2c@984000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00984000 0 0x4000>; };
			i2c3: i2c@98c000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x0098c000 0 0x4000>; };
			i2c4: i2c@990000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00990000 0 0x4000>; };
			i2c5: i2c@994000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00994000 0 0x4000>; };
			uart6: serial@998000 { reg = <0 0x00998000 0 0x4000>; };
		};

		qupv3_id_1: geniqup@ac0000 {
			reg = <0 0x00ac0000 0 0x2000>;
			#address-cells = <2>;
			#size-cells = <2>;
			ranges;
			i2c9: i2c@a84000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00a84000 0 0x4000>; };
			i2c11: i2c@a8c000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00a8c000 0 0x4000>; };
			i2c13: i2c@a94000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00a94000 0 0x4000>; };
		};

		qupv3_id_2: geniqup@8c0000 {
			reg = <0 0x008c0000 0 0x2000>;
			#address-cells = <2>;
			#size-cells = <2>;
			ranges;
			spi14: spi@880000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00880000 0 0x4000>; };
			i2c15: i2c@884000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00884000 0 0x4000>; };
			i2c16: i2c@888000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00888000 0 0x4000>; };
			i2c19: i2c@894000 { #address-cells = <1>; #size-cells = <0>; reg = <0 0x00894000 0 0x4000>; };
		};

		dispcc: clock-controller@af00000 { #clock-cells = <1>; reg = <0 0x0af00000 0 0x20000>; };

		mdss: display-subsystem@ae00000 {
			#address-cells = <2>;
			#size-cells = <2>;
			ranges;
			reg = <0 0x0ae00000 0 0x1000>;

			mdss_mdp: display-controller@ae01000 { reg = <0 0x0ae01000 0 0x8f000>; };
			mdss_dp: displayport-controller@ae90000 {
				reg = <0 0x0ae90000 0 0x200>;
				ports {
					#address-cells = <1>;
					#size-cells = <0>;
					port@1 {
						reg = <1>;
						mdss_dp_out: endpoint {};
					};
				};
			};
			mdss_dsi0: dsi@ae94000 {
				#address-cells = <1>;
				#size-cells = <0>;
				reg = <0 0x0ae94000 0 0x400>;
				ports {
					#address-cells = <1>;
					#size-cells = <0>;
					port@1 {
						reg = <1>;
						mdss_dsi0_out: endpoint {};
					};
				};
			};
			mdss_dsi0_phy: phy@ae94400 { #clock-cells = <1>; reg = <0 0x0ae94400 0 0x400>; };
			mdss_dsi1: dsi@ae96000 {
				reg = <0 0x0ae96000 0 0x400>;
				ports {
					#address-cells = <1>;
					#size-cells = <0>;
					port@1 {
						reg = <1>;
						mdss_dsi1_out: endpoint {};
					};
				};
			};
			mdss_dsi1_phy: phy@ae96400 { #clock-cells = <1>; reg = <0 0x0ae96400 0 0x400>; };
		};

		gpu: gpu@3d00000 {
			reg = <0 0x03d00000 0 0x40000>;
			gpu_zap_shader: zap-shader {};
		};
		gmu: gmu@3d6a000 { reg = <0 0x03d6a000 0 0x34000>; };

		pcie1: pcie@1c08000 { reg = <0 0x01c08000 0 0x3000>; };
		ufs_mem_hc: ufs@1d84000 { reg = <0 0x01d84000 0 0x3000>; };
		ufs_mem_phy: phy@1d87000 { reg = <0 0x01d87000 0 0xe10>; };

		usb_1_hsphy: phy@88e3000 { reg = <0 0x088e3000 0 0x400>; };
		usb_1_qmpphy: phy@88e9000 {
			reg = <0 0x088e9000 0 0x2000>;
			ports {
				#address-cells = <1>;
				#size-cells = <0>;
				port@0 {
					reg = <0>;
					usb_1_qmpphy_out: endpoint {};
				};
				port@2 {
					reg = <2>;
					usb_1_qmpphy_dp_in: endpoint {};
				};
			};
		};
		usb_1: usb@a6f8800 {
			#address-cells = <2>;
			#size-cells = <2>;
			ranges;
			reg = <0 0x0a6f8800 0 0x400>;
			usb_1_dwc3: usb@a600000 {
				reg = <0 0x0a600000 0 0xcd00>;
				port {
					usb_1_dwc3_hs_out: endpoint {};
				};
			};
		};

		adsp: remoteproc@17300000 { reg = <0 0x17300000 0 0x100>; };
		cdsp: remoteproc@98900000 { reg = <0 0x98900000 0 0x100>; };
		slpi: remoteproc@5c00000 { reg = <0 0x05c00000 0 0x100>; };

		spmi_bus: spmi@c440000 {
			#address-cells = <2>;
			#size-cells = <0>;
			reg = <0 0x0c440000 0 0x1100>;
		};
	};
};
""",
        encoding="utf-8",
    )
    (inc / "pm8150.dtsi").write_text(
        """&spmi_bus {
	pm8150_pmic: pmic@0 {
		reg = <0x0 0>;
		#address-cells = <1>;
		#size-cells = <0>;
		pon_pwrkey: pwrkey@800 { reg = <0x800>; };
		pon_resin: resin@801 { reg = <0x801>; };
		pm8150_gpios: gpio@c000 {
			reg = <0xc000>;
			gpio-controller;
			#gpio-cells = <2>;
			interrupt-controller;
			#interrupt-cells = <2>;
		};
	};
};
""",
        encoding="utf-8",
    )
    (inc / "pm8150b.dtsi").write_text(
        """&spmi_bus {
	pm8150b_pmic: pmic@2 {
		reg = <0x2 0>;
		#address-cells = <1>;
		#size-cells = <0>;
		pm8150b_vbus: vbus@1100 { reg = <0x1100>; };
		pm8150b_typec: typec@1500 { reg = <0x1500>; };
		pm8150b_gpios: gpio@c000 {
			reg = <0xc000>;
			gpio-controller;
			#gpio-cells = <2>;
			interrupt-controller;
			#interrupt-cells = <2>;
		};
	};
};
""",
        encoding="utf-8",
    )
    (inc / "pm8150l.dtsi").write_text("", encoding="utf-8")
    (inc / "pm8009.dtsi").write_text("", encoding="utf-8")


def compile_dts_to_nodes(dts_path: pathlib.Path, dts_dir: pathlib.Path) -> tuple[dict[str, dict[str, bytes]], int]:
    """Preprocess with `cpp -nostdinc` and compile with `dtc`, enforcing 0 errors & 0 warnings."""
    dtc = find_dtc()
    cpp = shutil.which("cpp") or "cpp"
    with tempfile.TemporaryDirectory(prefix="tb371fc-r9-dtb-") as td:
        tpath = pathlib.Path(td)
        inc = tpath / "inc"
        _write_sm8250_stub_includes(inc)
        pp = tpath / (dts_path.name + ".pp")
        dtb = tpath / (dts_path.name + ".dtb")
        r1 = subprocess.run(
            [
                cpp,
                "-E",
                "-nostdinc",
                "-undef",
                "-D__DTS__",
                "-x",
                "assembler-with-cpp",
                f"-I{inc}",
                f"-I{dts_dir}",
                str(dts_path),
                "-o",
                str(pp),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r1.returncode != 0 or r1.stderr.strip():
            raise ValueError(f"cpp failed for {dts_path.name}: rc={r1.returncode} stderr={r1.stderr}")

        r2 = subprocess.run(
            [dtc, "-I", "dts", "-O", "dtb", "-o", str(dtb), str(pp)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r2.returncode != 0 or r2.stderr.strip():
            raise ValueError(f"dtc failed/warned for {dts_path.name}: rc={r2.returncode} stderr={r2.stderr}")
        raw = dtb.read_bytes()
        return parse_fdt(raw), len(raw)


def _find_regulator_node(nodes: dict[str, dict[str, bytes]], reg_name: str) -> str:
    for path, props in nodes.items():
        raw = props.get("regulator-name")
        if raw and fdt_strings(raw) == [reg_name]:
            return path
    raise ValueError(f"Regulator node {reg_name!r} not found in compiled DTB")


def verify_compiled_round8_dtb(
    repo_root: pathlib.Path, contract: dict[str, Any]
) -> dict[str, Any]:
    """Compile base & Round 8 DTS via real cpp+dtc and audit compiled FDT properties."""
    dts_dir = repo_root / "mainline-port/arch/arm64/boot/dts/qcom"
    base_dts = repo_root / contract["anchors"]["base_dts_path"]
    r8_dts = repo_root / contract["anchors"]["round8_fixup_dts_path"]
    base_nodes, base_size = compile_dts_to_nodes(base_dts, dts_dir)
    r8_nodes, r8_size = compile_dts_to_nodes(r8_dts, dts_dir)

    spec = contract["dtb_compilation_verification"]["compiled_dtb_assertions"]

    def phandle_of(nodes: dict[str, dict[str, bytes]], path: str) -> int:
        vals = fdt_u32_list(nodes[path]["phandle"])
        if len(vals) != 1:
            raise ValueError(f"Invalid phandle on {path}")
        return vals[0]

    # 1. Tianma NT36532 panel & dual KTZ8866 backlight
    panel_path = spec["tianma_panel_node"]
    if fdt_strings(base_nodes[panel_path]["compatible"]) != spec["tianma_panel_base_compatible"]:
        raise ValueError("Base DTB panel compatible mismatch")
    if fdt_strings(r8_nodes[panel_path]["compatible"]) != spec["tianma_panel_fixed_compatible"]:
        raise ValueError("Round 8 DTB Tianma panel compatible mismatch")

    bl_a = spec["backlight_primary_node"]
    bl_b = spec["backlight_secondary_node"]
    if fdt_strings(r8_nodes[bl_a]["compatible"]) != ["lenovo,tb371fc-ktz8866"]:
        raise ValueError("Primary KTZ8866 compatible mismatch")
    if fdt_strings(r8_nodes[bl_b]["compatible"]) != ["lenovo,tb371fc-ktz8866"]:
        raise ValueError("Secondary KTZ8866 compatible mismatch")
    if fdt_u32_list(r8_nodes[panel_path]["backlight"]) != [phandle_of(r8_nodes, bl_a)]:
        raise ValueError("Panel backlight phandle does not point to backlight_a")

    tlmm_ph = phandle_of(r8_nodes, "/soc@0/pinctrl@f100000")
    bl_gpios = spec["backlight_shared_gpios"]
    for prop, pin in (("hwen-gpios", bl_gpios["hwen"]), ("enp-gpios", bl_gpios["enp"]), ("enn-gpios", bl_gpios["enn"])):
        if fdt_u32_list(r8_nodes[bl_a][prop]) != [tlmm_ph, pin, 0]:
            raise ValueError(f"Primary KTZ8866 {prop} mismatch")
    pinctrl_phs = fdt_u32_list(r8_nodes[panel_path]["pinctrl-0"])
    if pinctrl_phs != [
        phandle_of(r8_nodes, "/soc@0/pinctrl@f100000/sde-te-active-state"),
        phandle_of(r8_nodes, "/soc@0/pinctrl@f100000/sde-bl-active-state"),
    ]:
        raise ValueError("Panel pinctrl-0 phandles do not match sde_te_active + sde_bl_active")

    # 2. Quad TFA9894 0x35/0x37 swap fix + PRI_TDM + GPIO 71
    amp35 = spec["tfa9894_35_node"]
    amp37 = spec["tfa9894_37_node"]
    if fdt_strings(base_nodes[amp35]["sound-name-prefix"]) != [spec["tfa9894_35_base_prefix"]]:
        raise ValueError("Base DTB 0x35 prefix mismatch")
    if fdt_strings(r8_nodes[amp35]["sound-name-prefix"]) != [spec["tfa9894_35_fixed_prefix"]]:
        raise ValueError("Round 8 DTB 0x35 prefix swap fix missing")
    if fdt_u32_list(r8_nodes[amp35]["reset-gpios"]) != [tlmm_ph, spec["tfa9894_35_reset_gpio"], 0]:
        raise ValueError("Round 8 DTB 0x35 reset GPIO mismatch")
    if fdt_strings(base_nodes[amp37]["sound-name-prefix"]) != [spec["tfa9894_37_base_prefix"]]:
        raise ValueError("Base DTB 0x37 prefix mismatch")
    if fdt_strings(r8_nodes[amp37]["sound-name-prefix"]) != [spec["tfa9894_37_fixed_prefix"]]:
        raise ValueError("Round 8 DTB 0x37 prefix swap fix missing")
    if fdt_u32_list(r8_nodes[amp37]["reset-gpios"]) != [tlmm_ph, spec["tfa9894_37_reset_gpio"], 0]:
        raise ValueError("Round 8 DTB 0x37 reset GPIO mismatch")

    tdm_pins = []
    for sub in ("sck-pins", "din-pins", "dout-pins", "ws-pins"):
        tdm_pins.extend(fdt_strings(r8_nodes[f"/soc@0/pinctrl@f100000/pri-tdm-active-state/{sub}"]["pins"]))
    if tdm_pins != spec["pri_tdm_pins"]:
        raise ValueError(f"PRI_TDM pins mismatch: {tdm_pins}")
    spkid_node = r8_nodes["/soc@0/pinctrl@f100000/speaker-id-default-state"]
    if fdt_strings(spkid_node["pins"]) != [spec["speaker_id_pin"]] or "input-enable" not in spkid_node:
        raise ValueError("speaker_id_default GPIO 71 pin state mismatch")

    # 3. PS5169 &i2c9@28 replacing orphaned &i2c15/typec-mux@1c + bidirectional phandle endpoints
    nb7_path = spec["deleted_nb7_node"]
    if nb7_path not in base_nodes:
        raise ValueError("Expected orphaned typec-mux@1c in base DTB")
    if nb7_path in r8_nodes:
        raise ValueError("Orphaned typec-mux@1c was NOT deleted in Round 8 DTB")

    ps_path = spec["ps5169_node"]
    ps_bus = r8_nodes["/soc@0/geniqup@ac0000/i2c@a84000"]
    if fdt_strings(ps_bus["status"]) != ["okay"] or fdt_u32_list(ps_bus["clock-frequency"]) != [400000]:
        raise ValueError("PS5169 &i2c9 bus not enabled at 400 kHz")
    ps_node = r8_nodes[ps_path]
    if fdt_strings(ps_node["compatible"]) != spec["ps5169_compatibles"]:
        raise ValueError("PS5169 compatible mismatch")
    if fdt_u32_list(ps_node["reg"]) != [spec["ps5169_reg_addr"]]:
        raise ValueError("PS5169 reg address mismatch")
    for flag in ("orientation-switch", "retimer-switch", "parade,fine-tune-lfps-swing"):
        if flag not in ps_node:
            raise ValueError(f"Missing boolean property {flag!r} on compiled PS5169 DTB node")

    ep_con = f"{ps_path}/ports/port@0/endpoint"
    ep_phy = f"{ps_path}/ports/port@1/endpoint"
    ep_pmic = "/soc@0/spmi@c440000/pmic@2/typec@1500/connector/ports/port@1/endpoint"
    ep_qmp = "/soc@0/phy@88e9000/ports/port@0/endpoint"
    if fdt_u32_list(r8_nodes[ep_con]["remote-endpoint"]) != [phandle_of(r8_nodes, ep_pmic)]:
        raise ValueError("ps5169_con_ss -> pm8150b_typec_mux_in phandle mismatch")
    if fdt_u32_list(r8_nodes[ep_pmic]["remote-endpoint"]) != [phandle_of(r8_nodes, ep_con)]:
        raise ValueError("pm8150b_typec_mux_in -> ps5169_con_ss phandle mismatch")
    if fdt_u32_list(r8_nodes[ep_phy]["remote-endpoint"]) != [phandle_of(r8_nodes, ep_qmp)]:
        raise ValueError("ps5169_phy_ss -> usb_1_qmpphy_out phandle mismatch")
    if fdt_u32_list(r8_nodes[ep_qmp]["remote-endpoint"]) != [phandle_of(r8_nodes, ep_phy)]:
        raise ValueError("usb_1_qmpphy_out -> ps5169_phy_ss phandle mismatch")

    # 4. Camera RPMh regulator voltage floors
    for reg_name, bounds in spec["camera_regulator_floors_uv"].items():
        b_path = _find_regulator_node(base_nodes, reg_name)
        r_path = _find_regulator_node(r8_nodes, reg_name)
        b_min = fdt_u32_list(base_nodes[b_path]["regulator-min-microvolt"])[0]
        r_min = fdt_u32_list(r8_nodes[r_path]["regulator-min-microvolt"])[0]
        r_max = fdt_u32_list(r8_nodes[r_path]["regulator-max-microvolt"])[0]
        if b_min != bounds["base_min_uv"] or r_min != bounds["fixed_min_uv"] or r_max != bounds["max_uv"]:
            raise ValueError(f"Camera regulator {reg_name} floor mismatch: base={b_min} fixed={r_min}..{r_max}")

    # 5. SPI14 NT36532 touch rising-edge IRQ
    touch_node = r8_nodes[spec["spi14_touch_node"]]
    if fdt_u32_list(touch_node["interrupt-parent"]) != [tlmm_ph]:
        raise ValueError("SPI14 touch interrupt-parent != tlmm")
    if fdt_u32_list(touch_node["interrupts"]) != spec["spi14_touch_irq"]:
        raise ValueError("SPI14 touch interrupts != <68 IRQ_TYPE_EDGE_RISING>")
    if fdt_u32_list(touch_node["spi-max-frequency"]) != [spec["spi14_touch_spi_max_hz"]]:
        raise ValueError("SPI14 touch spi-max-frequency mismatch")
    if fdt_strings(touch_node["status"]) != ["disabled"]:
        raise ValueError("SPI14 touch must remain staged disabled")

    # 6. Staged disabled companions (CTN730, SMB1396, RTC6226)
    comp = spec["staged_disabled_companions"]
    ctn = r8_nodes[comp["ctn730"]["node"]]
    if (
        fdt_strings(ctn["compatible"]) != ["nxp,ctn730"]
        or fdt_u32_list(ctn["reg"]) != [comp["ctn730"]["reg"]]
        or fdt_u32_list(ctn["interrupts"]) != comp["ctn730"]["irq"]
        or fdt_u32_list(ctn["enable-gpios"]) != [tlmm_ph, comp["ctn730"]["enable_gpio"], 0]
        or fdt_u32_list(ctn["reset-gpios"]) != [tlmm_ph, comp["ctn730"]["reset_gpio"], 0]
        or "wakeup-source" not in ctn
        or fdt_strings(ctn["status"]) != ["disabled"]
    ):
        raise ValueError("CTN730 compiled DTB properties mismatch")

    pm8150b_gpio_ph = phandle_of(r8_nodes, "/soc@0/spmi@c440000/pmic@2/gpio@c000")
    smb = r8_nodes[comp["smb1396"]["node"]]
    if (
        fdt_strings(smb["compatible"]) != ["qcom,smb1396", "qcom,i2c-pmic"]
        or fdt_u32_list(smb["reg"]) != [comp["smb1396"]["reg"]]
        or fdt_u32_list(smb["interrupt-parent"]) != [pm8150b_gpio_ph]
        or fdt_u32_list(smb["interrupts"]) != comp["smb1396"]["irq"]
        or fdt_u32_list(smb["qcom,div2-cp-min-ilim-ua"]) != [comp["smb1396"]["min_ilim_ua"]]
        or fdt_strings(smb["status"]) != ["disabled"]
    ):
        raise ValueError("SMB1396 compiled DTB properties mismatch")

    bob_ph = phandle_of(r8_nodes, _find_regulator_node(r8_nodes, "vreg_bob"))
    s4a_ph = phandle_of(r8_nodes, _find_regulator_node(r8_nodes, "vreg_s4a_1p8"))
    rtc = r8_nodes[comp["rtc6226"]["node"]]
    if (
        fdt_strings(rtc["compatible"]) != ["richwave,rtc6226"]
        or fdt_u32_list(rtc["reg"]) != [comp["rtc6226"]["reg"]]
        or fdt_u32_list(rtc["interrupts"]) != comp["rtc6226"]["irq"]
        or fdt_u32_list(rtc["vdd-supply"]) != [bob_ph]
        or fdt_u32_list(rtc["vio-supply"]) != [s4a_ph]
        or fdt_strings(rtc["status"]) != ["disabled"]
    ):
        raise ValueError("RTC6226 compiled DTB properties mismatch")

    return {
        "base_dtb_bytes": base_size,
        "round8_dtb_bytes": r8_size,
        "base_node_count": len(base_nodes),
        "round8_node_count": len(r8_nodes),
    }


PS5169_PROBE_HARNESS_C = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BIT(n) (1U << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define U32_MAX UINT32_MAX
#define USB_TYPEC_DP_SID 0xff01
#define GFP_KERNEL 0
#define GPIOD_OUT_HIGH 1
#define EREMOTEIO_FALLBACK 121
typedef uint8_t u8;
typedef uint16_t __le16;
typedef uint32_t u32;
static inline uint16_t le16_to_cpu(__le16 x) { return x; }

enum typec_orientation { TYPEC_ORIENTATION_NONE, TYPEC_ORIENTATION_NORMAL, TYPEC_ORIENTATION_REVERSE };
enum { TYPEC_STATE_SAFE, TYPEC_STATE_USB, TYPEC_DP_STATE_C = 4, TYPEC_DP_STATE_D, TYPEC_DP_STATE_E };

struct regulator { int enabled; };
struct gpio_desc { int value; };
struct typec_switch { int unused; };
struct typec_mux { int unused; };
struct mutex { int locked; };
struct typec_altmode { unsigned int svid; };
struct typec_retimer_state { struct typec_altmode *alt; unsigned long mode; void *data; };
struct typec_mux_state { struct typec_altmode *alt; unsigned long mode; void *data; };
struct typec_switch_dev { void *data; };
struct typec_retimer { void *data; };
struct typec_switch_desc { void *drvdata; void *fwnode; int (*set)(struct typec_switch_dev *, enum typec_orientation); };
struct typec_retimer_desc { void *drvdata; void *fwnode; int (*set)(struct typec_retimer *, struct typec_retimer_state *); };
struct device_node { const char *compat; };
struct device { struct device_node *of_node; bool prop_tune_lfps; bool prop_soft_reset; };
struct i2c_client { struct device dev; void *clientdata; };
struct regmap_config { int max_register, reg_bits, val_bits; bool disable_locking; };
struct regmap {
	unsigned int regs[256];
	unsigned int log_reg[64];
	unsigned int log_val[64];
	int log_len;
	int sleeps;
};

static struct regmap g_map;
static struct typec_switch g_sw_parent;
static struct typec_mux g_mux_parent;
static struct typec_switch_dev g_sw_dev;
static struct typec_retimer g_retimer_dev;

static bool IS_ERR(const void *p) { return (uintptr_t)p >= (uintptr_t)-4095L; }
static long PTR_ERR(const void *p) { return (long)(intptr_t)p; }
static void *devm_kzalloc(struct device *d, size_t sz, int gfp) { (void)d; (void)gfp; return calloc(1, sz); }
static void mutex_init(struct mutex *m) { m->locked = 0; }
static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = 1; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = 0; }
static bool of_device_is_compatible(const struct device_node *np, const char *c) { return np && strcmp(np->compat, c) == 0; }
static bool of_machine_is_compatible(const char *c) { return strcmp(c, "lenovo,tb371fc") == 0; }
static struct regulator *devm_regulator_get(struct device *d, const char *n) { (void)d; (void)n; abort(); }
static struct gpio_desc *devm_gpiod_get(struct device *d, const char *n, int f) { (void)d; (void)n; (void)f; abort(); }
static int regulator_enable(struct regulator *r) { (void)r; abort(); }
static void regulator_disable(struct regulator *r) { (void)r; }
static void gpiod_set_value_cansleep(struct gpio_desc *g, int v) { (void)g; (void)v; }
static struct regmap *devm_regmap_init_i2c(struct i2c_client *c, const struct regmap_config *cfg) { (void)c; (void)cfg; return &g_map; }
static struct typec_switch *typec_switch_get(struct device *d) { (void)d; return &g_sw_parent; }
static void typec_switch_put(struct typec_switch *s) { (void)s; }
static struct typec_mux *typec_mux_get(struct device *d) { (void)d; return &g_mux_parent; }
static void typec_mux_put(struct typec_mux *m) { (void)m; }
static void *dev_fwnode(struct device *d) { return d; }
static struct typec_switch_dev *typec_switch_register(struct device *d, const struct typec_switch_desc *desc) { (void)d; g_sw_dev.data = desc->drvdata; return &g_sw_dev; }
static void typec_switch_unregister(struct typec_switch_dev *s) { (void)s; }
static struct typec_retimer *typec_retimer_register(struct device *d, const struct typec_retimer_desc *desc) { (void)d; g_retimer_dev.data = desc->drvdata; return &g_retimer_dev; }
static void i2c_set_clientdata(struct i2c_client *c, void *data) { c->clientdata = data; }
static int drm_aux_bridge_register(struct device *d) { (void)d; return 0; }
static void *typec_switch_get_drvdata(struct typec_switch_dev *s) { return s->data; }
static void *typec_retimer_get_drvdata(struct typec_retimer *r) { return r->data; }
static int typec_switch_set(struct typec_switch *s, enum typec_orientation o) { (void)s; (void)o; return 0; }
static int typec_mux_set(struct typec_mux *m, struct typec_mux_state *st) { (void)m; (void)st; return 0; }
static bool device_property_present(const struct device *d, const char *n) { (void)d; (void)n; return false; }
static int device_property_count_u32(const struct device *d, const char *n) { (void)d; (void)n; return 0; }
static int device_property_read_u32_array(const struct device *d, const char *n, u32 *v, size_t c) { (void)d; (void)n; (void)v; (void)c; return -EINVAL; }
static bool device_property_read_bool(const struct device *d, const char *n) {
	if (strcmp(n, "parade,fine-tune-lfps-swing") == 0) return d->prop_tune_lfps;
	if (strcmp(n, "parade,soft-reset") == 0) return d->prop_soft_reset;
	return false;
}
static int regmap_write(struct regmap *m, unsigned int reg, unsigned int val) {
	assert(reg < 256 && m->log_len < 64);
	m->regs[reg] = val;
	m->log_reg[m->log_len] = reg;
	m->log_val[m->log_len] = val;
	m->log_len++;
	return 0;
}
static int regmap_update_bits(struct regmap *m, unsigned int reg, unsigned int mask, unsigned int val) {
	return regmap_write(m, reg, (m->regs[reg] & ~mask) | (val & mask));
}
static int regmap_raw_read(struct regmap *m, unsigned int reg, void *buf, size_t len) {
	(void)m;
	assert(len == 2);
	__le16 v = (reg == 0xac) ? 0x6987 : 0x0001;
	memcpy(buf, &v, 2);
	return 0;
}
static void usleep_range(unsigned long lo, unsigned long hi) {
	assert(lo == 10000 && hi == 11000);
	g_map.sleeps++;
}
#define dev_err(dev, ...) ((void)(dev))
#define dev_warn(dev, ...) ((void)(dev))
#define dev_dbg(dev, ...) ((void)(dev))
static int dev_err_probe(struct device *d, int err, const char *fmt, ...) { (void)d; (void)fmt; return err; }

/* PATCHED_PS5169_BODY */

int main(void) {
	struct device_node np = { .compat = "lenovo,tb371fc-ps5169" };
	struct i2c_client client;
	struct redriver *drv;

	/* Case 1: TB371FC firmware_handoff + fine-tune-lfps-swing (no soft-reset) */
	memset(&g_map, 0, sizeof(g_map));
	memset(&client, 0, sizeof(client));
	client.dev.of_node = &np;
	client.dev.prop_tune_lfps = true;
	client.dev.prop_soft_reset = false;
	assert(ps5169_probe(&client) == 0);
	drv = (struct redriver *)client.clientdata;
	assert(drv->firmware_handoff == true);
	assert(drv->tune_lfps == true);
	assert(drv->soft_reset == false);
	assert(g_map.sleeps == 0);
	for (int i = 0; i < g_map.log_len; i++) assert(g_map.log_reg[i] != 0x9d);
	assert(g_map.regs[0x40] == 0x80 && g_map.regs[0x8d] == 0x00 && g_map.regs[0x90] == 0x00);

	/* USB3 Normal + Flip + USB_AND_DP + Detach must drive 0x8d and 0x90 */
	assert(ps5169_set(drv, TYPEC_ORIENTATION_NORMAL, TYPEC_STATE_USB, 0) == 0);
	assert(g_map.regs[0x40] == 0xc0 && g_map.regs[0x8d] == 0x01 && g_map.regs[0x90] == 0x01);
	assert(ps5169_set(drv, TYPEC_ORIENTATION_REVERSE, TYPEC_DP_STATE_D, USB_TYPEC_DP_SID) == 0);
	assert(g_map.regs[0x40] == 0xf0 && g_map.regs[0x8d] == 0x01 && g_map.regs[0x90] == 0x01 &&
	       g_map.regs[0xa0] == 0x00 && g_map.regs[0xa1] == 0x04);
	assert(ps5169_set(drv, TYPEC_ORIENTATION_NONE, TYPEC_STATE_SAFE, 0) == 0);
	assert(g_map.regs[0x40] == 0x80 && g_map.regs[0x8d] == 0x00 && g_map.regs[0x90] == 0x00 &&
	       g_map.regs[0xa0] == 0x02 && g_map.regs[0xa1] == 0x00);
	free(drv);

	/* Case 2: TB371FC firmware_handoff + opt-in parade,soft-reset */
	memset(&g_map, 0, sizeof(g_map));
	memset(&client, 0, sizeof(client));
	client.dev.of_node = &np;
	client.dev.prop_tune_lfps = true;
	client.dev.prop_soft_reset = true;
	assert(ps5169_probe(&client) == 0);
	drv = (struct redriver *)client.clientdata;
	assert(drv->soft_reset == true && g_map.sleeps == 1);
	assert(g_map.log_len >= 2);
	assert(g_map.log_reg[0] == 0x9d && g_map.log_val[0] == 0x80);
	assert(g_map.log_reg[1] == 0x9d && g_map.log_val[1] == 0x00);
	free(drv);
	return 0;
}
'''

PANEL_TIANMA_HARNESS_C = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef long ssize_t;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MIPI_DSI_DCS_LONG_WRITE 0x39
#define MIPI_DSI_MODE_LPM 0x0800ul
#define MIPI_DSI_MSG_USE_LPM 0x0001
#define MIPI_DSI_MODE_VIDEO 0x0001ul
#define MIPI_DSI_MODE_VIDEO_BURST 0x0002ul
#define MIPI_DSI_FMT_RGB888 0
#define MIPI_DCS_EXIT_SLEEP_MODE 0x11
#define MIPI_DCS_SET_DISPLAY_ON 0x29
#define KERN_INFO ""
#define DUMP_PREFIX_OFFSET 0

struct device { int unused; };
struct drm_panel { struct device *dev; };
struct drm_dsc_picture_parameter_set { u8 bytes[128]; };
struct drm_dsc_config {
	u8 dsc_version_major, dsc_version_minor;
	u16 pic_width, pic_height, slice_height, slice_width, slice_count;
	u8 bits_per_component;
	u16 bits_per_pixel;
	bool block_pred_enable;
	u16 slice_chunk_size, initial_dec_delay, scale_increment_interval;
	u16 nfl_bpg_offset, slice_bpg_offset, final_offset;
};
struct drm_display_mode {
	int clock;
	u16 hdisplay, hsync_start, hsync_end, htotal;
	u16 vdisplay, vsync_start, vsync_end, vtotal;
	u32 width_mm, height_mm;
};
struct mipi_dsi_msg { u8 channel, type; u16 flags; const void *tx_buf; size_t tx_len; };
struct mipi_dsi_host;
struct mipi_dsi_host_ops { ssize_t (*transfer)(struct mipi_dsi_host *, const struct mipi_dsi_msg *); };
struct mipi_dsi_host { const struct mipi_dsi_host_ops *ops; int id; };
struct mipi_dsi_device { struct device dev; struct mipi_dsi_host *host; u8 channel; unsigned long mode_flags; };
struct mipi_dsi_device_info { const char *type; u8 channel; void *node; };
struct mipi_dsi_multi_context { struct mipi_dsi_device *dsi; int accum_err; };
struct gpio_desc;
struct backlight_device;
struct regulator;
enum drm_panel_orientation { DRM_MODE_PANEL_ORIENTATION_NORMAL };
enum mipi_dsi_pixel_format { FMT_RGB888 = 0 };

struct panel_desc;
struct panel_info {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi[2];
	const struct panel_desc *desc;
	enum drm_panel_orientation orientation;
	struct drm_dsc_config dsc;
	struct gpio_desc *reset_gpio;
	struct backlight_device *backlight;
	struct regulator *vddio;
	unsigned int vrefresh;
};
struct panel_desc {
	unsigned int width_mm, height_mm, bpc, lanes;
	unsigned long mode_flags;
	enum mipi_dsi_pixel_format format;
	const struct drm_display_mode *modes;
	unsigned int num_modes;
	const struct mipi_dsi_device_info dsi_info;
	int (*init_sequence)(struct panel_info *pinfo);
	const struct drm_dsc_config *dsc;
	bool is_dual_dsi, has_dcs_backlight;
};

#define mipi_dsi_dual(func, ctx, dsi0, dsi1, args...) do { (void)(ctx); (void)(dsi0); (void)(dsi1); } while (0)
#define mipi_dsi_dual_dcs_write_seq_multi(ctx, dsi0, dsi1, cmd, seq...) do { (void)(ctx); (void)(dsi0); (void)(dsi1); (void)(cmd); } while (0)
static void mipi_dsi_msleep(struct mipi_dsi_multi_context *c, int ms) { (void)c; (void)ms; }
static void drm_dsc_pps_payload_pack(struct drm_dsc_picture_parameter_set *p, const struct drm_dsc_config *c) { memset(p, 0, sizeof(*p)); (void)c; }
static void print_hex_dump(const char *l, const char *p, int pt, int r, int g, const void *b, size_t len, bool a) { (void)l;(void)p;(void)pt;(void)r;(void)g;(void)b;(void)len;(void)a; }
#define dev_err(d, ...) ((void)(d))

static int b3_hits[2];
static u8 b3_vals[2];
static int b3_lpm[2];
static u8 last_cmd[2][2];

static ssize_t mock_transfer(struct mipi_dsi_host *host, const struct mipi_dsi_msg *msg) {
	const u8 *buf = (const u8 *)msg->tx_buf;
	assert(msg->type == MIPI_DSI_DCS_LONG_WRITE);
	if (msg->tx_len == 2 && buf[0] == 0xb3) {
		assert(last_cmd[host->id][0] == 0xfb && last_cmd[host->id][1] == 0x01);
		b3_hits[host->id]++;
		b3_vals[host->id] = buf[1];
		b3_lpm[host->id] = (msg->flags & MIPI_DSI_MSG_USE_LPM) ? 1 : 0;
	}
	if (msg->tx_len >= 2) {
		last_cmd[host->id][0] = buf[0];
		last_cmd[host->id][1] = buf[1];
	}
	return (ssize_t)msg->tx_len;
}

/* PATCHED_PANEL_HELPERS */
/* PATCHED_PANEL_MODES */

int main(void) {
	struct mipi_dsi_host_ops ops = { .transfer = mock_transfer };
	struct mipi_dsi_host h0 = { .ops = &ops, .id = 0 }, h1 = { .ops = &ops, .id = 1 };
	struct mipi_dsi_device d0 = { .host = &h0, .mode_flags = MIPI_DSI_MODE_LPM };
	struct mipi_dsi_device d1 = { .host = &h1, .mode_flags = MIPI_DSI_MODE_LPM };
	struct device dev = { 0 };
	struct panel_info p;
	memset(&p, 0, sizeof(p));
	p.panel.dev = &dev;
	p.dsi[0] = &d0;
	p.dsi[1] = &d1;
	p.dsc.slice_chunk_size = 736;
	p.dsc.initial_dec_delay = 526;
	p.dsc.scale_increment_interval = 488;
	p.dsc.nfl_bpg_offset = 1400;
	p.dsc.slice_bpg_offset = 1200;
	p.dsc.final_offset = 4336;

	/* Verify BOE + Tianma 144 Hz timing mode tables */
	assert(ARRAY_SIZE(tb371fc_modes) == 4);
	assert(ARRAY_SIZE(tb371fc_tianma_modes) == 4);
	assert(tb371fc_tianma_modes[1].hdisplay == 2944);
	assert(tb371fc_tianma_modes[1].htotal == 3490);
	assert(tb371fc_tianma_modes[1].vdisplay == 1840);
	assert(tb371fc_tianma_modes[1].vtotal == 2050);
	assert(tb371fc_tianma_modes[1].clock == 1030248);

	/* Verify Tianma DCS 0xb3 selector across 144 / 120 / 60 / 30 Hz */
	const unsigned int rates[] = { 144, 120, 60, 30 };
	const u8 want_b3[] = { 0x00, 0x40, 0x40, 0x40 };
	for (size_t i = 0; i < ARRAY_SIZE(rates); i++) {
		memset(b3_hits, 0, sizeof(b3_hits));
		memset(b3_vals, 0xff, sizeof(b3_vals));
		memset(b3_lpm, 0, sizeof(b3_lpm));
		p.vrefresh = rates[i];
		assert(tb371fc_tianma_init_sequence(&p) == 0);
		assert(b3_hits[0] == 1 && b3_hits[1] == 1);
		assert(b3_vals[0] == want_b3[i] && b3_vals[1] == want_b3[i]);
		assert(b3_lpm[0] == 1 && b3_lpm[1] == 1);
	}

	/* Verify BOE panel does NOT receive Tianma 0xb3 write */
	memset(b3_hits, 0, sizeof(b3_hits));
	p.vrefresh = 144;
	assert(tb371fc_boe_init_sequence(&p) == 0);
	assert(b3_hits[0] == 0 && b3_hits[1] == 0);
	return 0;
}
'''


def verify_driver_patches_apply_and_compile(
    repo_root: pathlib.Path, contract: dict[str, Any]
) -> dict[str, Any]:
    """Verify git apply --check, conflict-free stacking, and host C compilation."""
    cc = os.environ.get("CC", shutil.which("cc") or "gcc")
    anchors = contract["anchors"]
    ps_patch = repo_root / anchors["round9_ps5169_patch_path"]
    pn_patch = repo_root / anchors["round9_panel_patch_path"]
    off_patch = repo_root / anchors["tianma_off_patch_path"]

    for patch in (ps_patch, pn_patch):
        r = subprocess.run(
            ["git", "apply", "--check", str(patch)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise ValueError(f"git apply --check failed for {patch.name}: {r.stderr}")

    with tempfile.TemporaryDirectory(prefix="tb371fc-r9-patches-") as td:
        troot = pathlib.Path(td)
        # Apply Patch 1 on temp copy of ps5169.c
        ps_rel = pathlib.Path(anchors["ps5169_driver_path"])
        (troot / ps_rel.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / ps_rel, troot / ps_rel)
        r = subprocess.run(
            ["git", "apply", str(ps_patch)],
            cwd=troot,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise ValueError(f"Temp apply of PS5169 patch failed: {r.stderr}")
        patched_ps = (troot / ps_rel).read_text(encoding="utf-8")

        # 1a. Existing scripts/research/usb/ps5169_host_test.c must still pass
        actual_ps = patched_ps.split("/* Useful constants */", 1)[1].split("static int ps5169_probe", 1)[0]
        actual_ps, count = re.subn(
            r"static const struct regmap_config ps5169_regmap = \{.*?\n\};\n",
            "",
            actual_ps,
            flags=re.S,
        )
        if count != 1:
            raise ValueError("Unexpected ps5169_regmap block count")
        host_fixture = (repo_root / "scripts/research/usb/ps5169_host_test.c").read_text(encoding="utf-8")
        c1, bin1 = troot / "ps5169_existing.c", troot / "ps5169_existing"
        c1.write_text(host_fixture.replace("/* ACTUAL_DRIVER_FUNCTIONS */", actual_ps), encoding="utf-8")
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", str(c1), "-o", str(bin1)], check=True, timeout=60)
        subprocess.run([str(bin1)], check=True, timeout=10)

        # 1b. Round 9 probe + firmware_handoff + tune_lfps + soft_reset C test
        probe_body = patched_ps.split("/* Useful constants */", 1)[1].split("static void ps5169_remove", 1)[0]
        c2, bin2 = troot / "ps5169_r9.c", troot / "ps5169_r9"
        c2.write_text(PS5169_PROBE_HARNESS_C.replace("/* PATCHED_PS5169_BODY */", probe_body), encoding="utf-8")
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", str(c2), "-o", str(bin2)], check=True, timeout=60)
        subprocess.run([str(bin2)], check=True, timeout=10)

        # Apply Patch 2 on temp copy of panel-novatek-nt36523.c AND verify stacking with 0022
        pn_rel = pathlib.Path(anchors["panel_driver_path"])
        (troot / pn_rel.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo_root / pn_rel, troot / pn_rel)
        r = subprocess.run(
            ["git", "apply", str(pn_patch)],
            cwd=troot,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise ValueError(f"Temp apply of NT36523 patch failed: {r.stderr}")
        patched_pn = (troot / pn_rel).read_text(encoding="utf-8")

        # Verify conflict-free stacking with 0022-drm-panel-tb371fc-tianma-off-sequence.patch
        off_rel = pathlib.Path("drivers/gpu/drm/panel/panel-novatek-nt36523.c")
        (troot / off_rel.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(troot / pn_rel, troot / off_rel)
        r = subprocess.run(
            ["git", "apply", "--check", str(off_patch)],
            cwd=troot,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise ValueError(f"Patch 2 conflicts with 0022-tianma-off-sequence: {r.stderr}")

        # Compile & execute real patched Tianma 144 Hz / 0xb3 C logic
        helpers_part = (
            patched_pn.split("static void tb371fc_dsi_dcs_long_write_multi", 1)[1]
            .split("static inline struct panel_info *to_panel_info", 1)[0]
        )
        helpers_part = "static void tb371fc_dsi_dcs_long_write_multi" + helpers_part
        init_part = (
            patched_pn.split("#define TB371FC_TIANMA_REFRESH_144HZ", 1)[1]
            .split("static int j606f_boe_init_sequence", 1)[0]
        )
        init_part = "#define TB371FC_TIANMA_REFRESH_144HZ" + init_part
        modes_part = (
            patched_pn.split("#define TB371FC_MODE(_refresh, _vfp)", 1)[1]
            .split("static const struct drm_dsc_config tb371fc_dsc", 1)[0]
        )
        modes_part = "#define TB371FC_MODE(_refresh, _vfp)" + modes_part

        c3, bin3 = troot / "panel_r9.c", troot / "panel_r9"
        c3.write_text(
            PANEL_TIANMA_HARNESS_C.replace("/* PATCHED_PANEL_HELPERS */", helpers_part + "\n" + init_part).replace(
                "/* PATCHED_PANEL_MODES */", modes_part
            ),
            encoding="utf-8",
        )
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", str(c3), "-o", str(bin3)], check=True, timeout=60)
        subprocess.run([str(bin3)], check=True, timeout=10)

    return {
        "ps5169_git_apply_ok": True,
        "ps5169_existing_host_test_ok": True,
        "ps5169_r9_probe_soft_reset_lfps_ok": True,
        "panel_git_apply_ok": True,
        "panel_stacks_cleanly_with_0022_ok": True,
        "panel_r9_144hz_b3_host_test_ok": True,
    }


def validate_round9_contract(
    contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT
) -> dict[str, Any]:
    """Validate Round 9 schema, scope flags, anchors, DTB build, patches, firmware & hygiene."""
    if contract.get("schema") != "tb371fc-round9-dtb-build-driver-patches-fw-contract-v1":
        raise ValueError(f"Unexpected schema: {contract.get('schema')!r}")

    check_no_sensitive_leaks(json.dumps(contract, sort_keys=True), "round9 contract JSON")

    flags = contract["scope_flags"]
    for must_true in (
        "dtb_compiled_and_verified_via_dtc",
        "driver_patches_git_apply_checked",
        "driver_patches_host_c_compiled_and_tested",
        "firmware_inventory_readonly_verified",
    ):
        if flags.get(must_true) is not True:
            raise ValueError(f"Expected scope_flags[{must_true!r}] == True")
    for must_false in (
        "physical_device_tested",
        "physical_device_modified",
        "native_144hz_scanout_verified",
        "ps5169_live_usb3_dp_verified",
        "ath11k_wifi_live_verified",
        "hci_qca_bt_live_verified",
        "vendor_binaries_committed",
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        if flags.get(must_false) is not False:
            raise ValueError(f"Expected scope_flags[{must_false!r}] == False (no overclaim)")

    anchors = contract["anchors"]
    anchor_pairs = (
        ("base_dts_path", "base_dts_sha256"),
        ("round8_fixup_dts_path", "round8_fixup_dts_sha256"),
        ("ps5169_driver_path", "ps5169_driver_sha256"),
        ("panel_driver_path", "panel_driver_sha256"),
        ("tianma_off_patch_path", "tianma_off_patch_sha256"),
        ("round9_ps5169_patch_path", "round9_ps5169_patch_sha256"),
        ("round9_panel_patch_path", "round9_panel_patch_sha256"),
    )
    for path_key, sha_key in anchor_pairs:
        p = repo_root / anchors[path_key]
        if not p.is_file():
            raise ValueError(f"Missing anchor file: {p}")
        actual = sha256_file(p)
        if actual != anchors[sha_key]:
            raise ValueError(f"Anchor SHA256 mismatch for {anchors[path_key]}: {actual} != {anchors[sha_key]}")
        check_no_sensitive_leaks(p.read_text(encoding="utf-8"), anchors[path_key])

    fw = contract["stock_firmware_and_subsystem_inventory"]
    if fw.get("board_network_variant") != "wifi_only_no_cellular_modem":
        raise ValueError("Board network variant must record Wi-Fi-only (no cellular modem)")
    subsys_names = {row["name"] for row in fw["live_msm_subsystems"]}
    expected_subsys = {
        "ipa_fws", "ipa_uc", "adsp", "cdsp", "venus", "spss",
        "cvpss", "slpi", "a650_zap", "wlan", "npu",
    }
    if subsys_names != expected_subsys or len(fw["live_msm_subsystems"]) != 11:
        raise ValueError(f"Live msm_subsys inventory mismatch: {sorted(subsys_names)}")
    if "modem" in subsys_names or "mpss" in subsys_names:
        raise ValueError("TB371FC is Wi-Fi only; cellular modem must not appear in live subsystems")

    qca = fw["qca6390_wifi_bt_hardware"]
    if (
        "17cb:1101" not in qca["pcie_wifi_endpoint"]
        or qca["wlan_en_tlmm_gpio"] != 20
        or qca["bt_en_tlmm_gpio"] != 21
        or qca["sw_ctrl_tlmm_gpio"] != 124
        or qca["stock_bt_soc"] != "hastings"
    ):
        raise ValueError("QCA6390 Wi-Fi/BT hardware metadata mismatch")

    deps = fw["linux_6_12_boot_firmware_dependencies"]
    all_mainline_paths = {p for row in deps for p in row["mainline_6_12_paths"]}
    for req_path in (
        "qcom/sm8250/lenovo/tb371fc/adsp.mbn",
        "qcom/sm8250/lenovo/tb371fc/cdsp.mbn",
        "qcom/sm8250/lenovo/tb371fc/slpi.mbn",
        "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn",
        "qcom/a650_sqe.fw",
        "qcom/a650_gmu.bin",
        "qcom/venus-5.4/venus.mbn",
        "ath11k/QCA6390/hw2.0/amss.bin",
        "ath11k/QCA6390/hw2.0/m3.bin",
        "ath11k/QCA6390/hw2.0/board-2.bin",
        "qca/htbtfw20.tlv",
        "qca/htnv20.bin",
        "lenovo/tb371fc/novatek_ts_tm_fw_6.bin",
        "tfa98xx_QS.cnt",
    ):
        if req_path not in all_mainline_paths:
            raise ValueError(f"Missing required mainline 6.12 firmware path: {req_path}")

    dtb_report = verify_compiled_round8_dtb(repo_root, contract)
    patch_report = verify_driver_patches_apply_and_compile(repo_root, contract)
    return {"dtb": dtb_report, "patches": patch_report}


def verify_git_add_only_provenance(repo_root: pathlib.Path = REPO_ROOT) -> None:
    """Ensure every diff from PR #62..#68 anchors to HEAD is strictly add-only ('A')."""
    for label, commit in ADD_ONLY_ANCHORS:
        chk = subprocess.run(
            ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
            cwd=repo_root,
            capture_output=True,
        )
        if chk.returncode != 0:
            raise RuntimeError(f"Anchor commit {label} ({commit}) missing from git history")
        diff_out = subprocess.check_output(
            ["git", "diff", "--name-status", commit, "HEAD"],
            cwd=repo_root,
            text=True,
        ).splitlines()
        for line in diff_out:
            status, _, path = line.partition("\t")
            if status != "A":
                raise ValueError(
                    f"Strict add-only provenance violated vs {label} ({commit}): {status} {path}"
                )
