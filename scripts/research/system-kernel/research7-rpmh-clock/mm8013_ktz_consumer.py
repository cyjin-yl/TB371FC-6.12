#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build/run the narrow MM8013 unknown-sample + shared-HWEN KTZ consumer.

All generated inputs, logs and receipts go to a new directory outside this
repository. Historical Round 17 artifacts are read-only inputs, never new
acceptance evidence. QEMU execution requires its canonical model-only guard.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.util
import json
import lzma
import os
from pathlib import Path
import re
import resource
import shutil
import stat
import struct
import subprocess
import sys
from types import ModuleType

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
EVIDENCE = REPO / "docs/research/2026-12-09/evidence"
PROFILE = "mm8013-ktz-v1"
MODEL = "Lenovo TB371FC MM8013 KTZ8866 QEMU consumer v1"
DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-qemu-6.12.dts"
COMPONENT_PROFILE = "mm8013-ktz-component-v1"
COMPONENT_MODEL = "Lenovo TB371FC MM8013 KTZ8866 QEMU component control v1"
COMPONENT_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-component-qemu-6.12.dts"
PDC_PROFILE = "mm8013-ktz-pdc-legacy-v1"
PDC_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC legacy QEMU consumer v1"
PDC_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-qemu-6.12.dts"
PDC_NODE = "/soc@0/interrupt-controller@b220000"
PDC_OLD_NODE = "/soc@0/interrupt-controller@90000000"
PDC_SHIM_NODE = "/reserved-memory/qemu-pdc-shim@90000000"
PDC_MARKER = "TB371FC_PDC_LEGACY_V1 "
PDC_REFERENCE_VERSION = 0x20000
PDC_TRACE_MAX_BYTES = 64 * 1024 * 1024
LLCC_PROFILE = "mm8013-ktz-pdc-llcc-v1"
LLCC_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC QEMU consumer v1"
LLCC_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-qemu-6.12.dts"
LLCC_NODE = "/soc@0/system-cache-controller@9200000"
LLCC_MARKER = "TB371FC_LLCC_REFERENCE_V1 "
LLCC_SOURCE_SHA = "e7207a9dc7d2c545a4ebfc9e2987ab0a4b4b00fa48a613f00b06fe43c66aa2c3"
PDC_PROFILES = (PDC_PROFILE, LLCC_PROFILE)
PROFILE_MODELS = {PROFILE: MODEL, COMPONENT_PROFILE: COMPONENT_MODEL,
                  PDC_PROFILE: PDC_MODEL, LLCC_PROFILE: LLCC_MODEL}
# Linux v6.12.114 drivers/soc/qcom/llcc-qcom.c sm8250_data (whole-file SHA above).
# Primary source: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/soc/qcom/llcc-qcom.c?h=v6.12.114
# sid, max_cap KiB, priority, fixed_size, bonus_ways, res_ways, cache_mode,
# retain_on_pc, activate_on_init, write_scid_en. All dis_cap/probe_target fields
# are zero. SID17 is mainline VIDFW, between 16 and 22, not the vendor row order.
LLCC_MAINLINE_ROWS = (
    (1, 3072, 1, 1, 0xfff, 0, 0, 1, 1, 0),
    (2, 512, 3, 1, 0xfff, 0, 0, 1, 0, 0),
    (6, 1024, 1, 0, 0xfff, 0, 0, 0, 0, 0),
    (10, 1024, 1, 0, 0xfff, 0, 0, 0, 0, 0),
    (11, 1024, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (12, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 1),
    (13, 1024, 1, 1, 0xfff, 0, 0, 0, 1, 0),
    (15, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (16, 3072, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (17, 512, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (22, 1024, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (23, 3072, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (24, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (28, 256, 3, 1, 0xfff, 0, 0, 1, 0, 0),
    (30, 128, 3, 0, 0, 3, 1, 1, 0, 0),
    (31, 256, 1, 1, 0xfff, 0, 0, 0, 1, 0),
)
FSA4480_NODE = "/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42"
INITRD_SHA = "5c4bafc9819e858aa0df468dc5aef65c425247f0ba78774e9bd4f5c54d7ca270"
IMAGE_XZ_SHA = "4d1281dacf3b56cbe27083d65422bf4a42bd13548733e5d6014f7b7bca3a8ede"
IMAGE_SHA = "f43cf4aed1fbd5e9152b8dd31bb42c3c6be5501df024726eb386aa3b275ddddd"
KTZ_SHA = "213aee1fdec7f877684f0ffed2a7fd7f584c57a6c6580dca7f85f5a1325c6d10"
STOCK_TIMER_PROPERTY_SHA = "bf9ac0fd504ad3785fd1532d5f0d666bf38a85376bd671d488a6338ee21521bf"
MARKER = "TB371FC_MM8013_KTZ_V1 "
BOOT_BANNER = "Booting Linux on physical CPU"
# Exact QEMU and model-only guard from the published joint checkpoint.  The
# guard is not present on the tb371fc baseline branch; see the README checkout.
QEMU_SHA = "86ea3adb7f0fb07cdc4477f790f895637b244ca1e54cf3ebcaf5d079808f62cc"
QEMU_SOURCE_COMMIT = "242faf8b00acb1c0b5e07626ce9a6f1bada28e84"
MODEL_ONLY_SHA = "6f8523d95702bf13307f6a8d01427dda7a7556c2bfaf4eef4c0a9d4e488e81ad"
QEMU_BOARD_SHA = "ef7f9e2ce37219bd72ecd701e6fc7e84d5c1b876b201ad107a569cb0ad0d469c"
QEMU_CONTRACT_SCHEMA = "tb371fc-qemu-artifact-contract-v1"
METADATA_STEPS = {"mm-unknown-register", "ktz-request", "complete"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    raw = path.read_bytes()
    return {"sha256": sha(raw), "bytes": len(raw)}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_verified_bytes(path):
    """Read one file through a no-follow descriptor, never reopening its path."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def load_guard(name, raw, path):
    """Execute exactly the guard bytes whose digest was already verified."""
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def validate_qemu_contract(contract):
    """An explicit new artifact identity does not select a different guard."""
    fields = {"schema", "repository", "source_commit", "source_tree", "qemu_sha256",
              "qemu_bytes", "board_sha256", "model_only_sha256"}
    require(isinstance(contract, dict) and set(contract) == fields,
            "QEMU artifact contract fields differ")
    require(contract["schema"] == QEMU_CONTRACT_SCHEMA and
            contract["repository"] == "cyjin-yl/qemu-tb371fc",
            "QEMU artifact contract schema/repository differs")
    for name in ("source_commit", "source_tree", "qemu_sha256", "board_sha256", "model_only_sha256"):
        size = 40 if name in ("source_commit", "source_tree") else 64
        value = contract[name]
        require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % size, value),
                "QEMU artifact contract digest is malformed: " + name)
    require(type(contract["qemu_bytes"]) is int and contract["qemu_bytes"] > 0,
            "QEMU artifact contract size must be a positive integer")
    require(contract["model_only_sha256"] == MODEL_ONLY_SHA,
            "QEMU artifact contract cannot replace the canonical guard")
    return contract


def read_qemu_contract(path, expected_sha256):
    """Read at most 16 KiB once and bind the caller's selected contract bytes."""
    require(isinstance(expected_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", expected_sha256),
            "QEMU artifact contract SHA256 must be supplied explicitly")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
                "QEMU artifact contract must be a regular file")
        raw = stream.read(16385)
    require(len(raw) <= 16384, "QEMU artifact contract exceeds 16 KiB")
    require(sha(raw) == expected_sha256, "QEMU artifact contract SHA256 differs")

    def unique_keys(pairs):
        value = {}
        for name, entry in pairs:
            require(name not in value, "duplicate QEMU artifact contract field: " + name)
            value[name] = entry
        return value

    contract = validate_qemu_contract(json.loads(raw, object_pairs_hook=unique_keys))
    return {"sha256": expected_sha256, "bytes": len(raw), "contract": contract}


def output_dir(path):
    path = path.absolute()
    require(not path.resolve().is_relative_to(REPO), "outputs must be outside the code repository")
    require(not path.exists() and not path.is_symlink(), "new output directory required")
    path.mkdir(parents=True)
    return path


def parse_newc(raw):
    """Parse the pinned archive without extracting any device nodes/paths."""
    at, entries, seen = 0, [], set()
    while at < len(raw):
        require(at + 110 <= len(raw) and raw[at:at + 6] == b"070701", "invalid newc header")
        fields = [int(raw[at + 6 + i * 8:at + 14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        require(namesize > 0 and at + 110 + namesize <= len(raw), "invalid newc name")
        name_raw = raw[at + 110:at + 110 + namesize]
        require(name_raw[-1:] == b"\0" and b"\0" not in name_raw[:-1], "unterminated newc name")
        name = name_raw[:-1].decode("ascii")
        require(name and not name.startswith("/") and ".." not in Path(name).parts and name not in seen,
                "unexpected or duplicate archive path")
        seen.add(name)
        start = (at + 110 + namesize + 3) & ~3
        require(start + size <= len(raw), "truncated newc payload")
        entries.append((name, fields, raw[start:start + size]))
        at = (start + size + 3) & ~3
        if name == "TRAILER!!!":
            require(not any(raw[at:]), "unexpected concatenated archive")
            return entries
    raise ValueError("newc trailer absent")


def replace_init(raw, init):
    entries, output, count = parse_newc(raw), bytearray(), 0
    for name, fields, data in entries:
        fields = list(fields)
        if name == "init":
            require(fields[1] & 0o170000 == 0o100000, "init must be a regular file")
            data, count = init, count + 1
            fields[6] = len(data)
        output += b"070701" + b"".join(f"{x:08x}".encode() for x in fields)
        output += name.encode() + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    require(count == 1, "exactly one historical init required")
    after = parse_newc(bytes(output))
    require([(n, f, d) for n, f, d in entries if n != "init"] ==
            [(n, f, d) for n, f, d in after if n != "init"], "non-init archive entry changed")
    return bytes(output)


def normalize_overlay(overlay):
    # Same two build-only vanilla-6.12 normalizations as the retained builder.
    # Deliberately do not copy its now-obsolete HWEN-disabling normalization.
    path = overlay / "sm8250-lenovo-tb371fc.dts"
    text = path.read_text()
    old = '&gpu {\n\tstatus = "okay";\n};\n\n&gpu_zap_shader {\n\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";\n};'
    new = '&gpu {\n\tstatus = "okay";\n\tgpu_zap_shader: zap-shader {\n\t\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";\n\t};\n};'
    require(text.count(old) == 1, "base GPU normalization no longer matches")
    text = text.replace(old, new, 1)
    old = "\tassigned-clock-parents = <&mdss_dsi0_phy DSI_BYTE_PLL_CLK>,\n\t\t\t\t <&mdss_dsi0_phy DSI_PIXEL_PLL_CLK>;"
    new = "\tassigned-clock-parents = <&mdss_dsi0_phy 0>,\n\t\t\t\t <&mdss_dsi0_phy 1>;"
    require(text.count(old) == 1, "base DSI normalization no longer matches")
    path.write_text(text.replace(old, new, 1))


def read_dtb(path):
    reader = load("consumer_dt_reader", REPO / "scripts/research/build/qualify_dt_profiles.py")
    return reader.read_fdt(path), reader.strings


def audit_hwen(nodes, strings):
    def cells(raw):
        require(len(raw) % 4 == 0, "unaligned DT cells")
        return list(struct.unpack(">" + str(len(raw) // 4) + "I", raw))
    phandles = {cells(p["phandle"])[0]: n for n, p in nodes.items() if "phandle" in p}
    ktz = sorted(n for n, p in nodes.items() if
                 "lenovo,tb371fc-ktz8866" in strings(p.get("compatible", b"")))
    require(len(ktz) == 2, "two KTZ consumers required")
    refs = [cells(nodes[n]["hwen-supply"]) for n in ktz]
    require(len(refs[0]) == 1 and refs[0] == refs[1], "shared genuine HWEN supplier required")
    gate = phandles[refs[0][0]]
    props = nodes[gate]
    gpio = cells(props["gpio"])
    require(len(gpio) == 3 and gpio[1:] == [54, 0] and
            "gpio-controller" in nodes[phandles[gpio[0]]] and
            strings(nodes[phandles[gpio[0]]]["compatible"]) == ["qcom,sm8250-pinctrl"],
            "HWEN must be active-high TLMM GPIO54")
    require(strings(props["compatible"]) == ["regulator-fixed"] and
            cells(props["startup-delay-us"]) == [150] and
            all(k in props for k in ("regulator-boot-on", "regulator-always-on", "enable-active-high")),
            "shared gate startup/ownership contract differs")
    require(not any(k in props for k in ("vin-supply", "regulator-min-microvolt", "regulator-max-microvolt")),
            "unproven VIN or voltage assignment")
    pin = phandles[cells(props["pinctrl-0"])[0]]
    require(strings(nodes[pin]["pins"]) == ["gpio54"] and
            strings(nodes[pin]["function"]) == ["gpio"] and
            not any(k in nodes[pin] for k in ("output-low", "output-high")),
            "GPIO54 mux must leave output ownership to the regulator")
    panels = [n for n, p in nodes.items() if
              "lenovo,tb371fc-tianma-nt36532" in strings(p.get("compatible", b""))]
    require(len(panels) == 1, "panel identity differs")
    panel = panels[0]
    # R17 has two pinctrl groups: TE GPIO66, then BL GPIO33/77/78.
    # The older native-only qualifier assumes one group and cannot be reused.
    groups = [phandles[x] for x in cells(nodes[panel]["pinctrl-0"])]
    panel_pins = [strings(nodes[n].get("pins", b"")) for n in groups]
    require(panel_pins == [["gpio66"], ["gpio33", "gpio77", "gpio78"]],
            "retained panel pin groups changed or still own GPIO54")
    primary = [n for n in ktz if "lenovo,primary-backlight" in nodes[n]]
    require(len(primary) == 1 and phandles[cells(nodes[panel]["backlight"])[0]] == primary[0],
            "panel/primary-backlight relation differs")
    require(not any("hwen-gpios" in nodes[n] for n in ktz), "competing per-chip HWEN GPIO ownership")
    def active(name):
        parts = name.strip("/").split("/") if name != "/" else []
        parents = ["/"] + ["/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1)]
        return all(nodes[n].get("status", b"okay\0") in (b"okay\0", b"ok\0") for n in parents)
    owners = set()
    for name, p in nodes.items():
        if active(name):
            for key, raw in p.items():
                if re.fullmatch(r"pinctrl-\d+", key):
                    for ph in cells(raw):
                        if "gpio54" in strings(nodes[phandles[ph]].get("pins", b"")):
                            owners.add(name)
    require(owners == {gate}, "GPIO54 pinctrl ownership is not exclusive")
    return {"ktz_nodes": ktz, "shared_gate": gate, "gpio54_pinctrl_owners": sorted(owners),
            "startup_delay_us": 150, "vin_or_voltage_inferred": False,
            "panel_pin_groups": panel_pins}


def effective_status(nodes, name):
    """Resolve DT status along the complete node-to-root ancestor chain."""
    parts = name.strip("/").split("/") if name != "/" else []
    ancestors = ["/"] + ["/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    statuses = []
    for ancestor in ancestors:
        require(ancestor in nodes, "missing ancestor while resolving DT status: " + ancestor)
        statuses.append(nodes[ancestor].get("status", b"okay\0"))
    if b"disabled\0" in statuses:
        return "disabled"
    if all(status in (b"okay\0", b"ok\0") for status in statuses):
        return "enabled"
    return "invalid"


def check_profile_identity(nodes, strings, expected_profile):
    profile = strings(nodes["/chosen"]["tb371fc,qemu-consumer-profile"])
    require(len(profile) == 1 and profile[0] in PROFILE_MODELS, "profile marker differs")
    require(expected_profile is None or profile == [expected_profile],
            f"requested profile {expected_profile} differs from DTB profile {profile[0]}")
    component_only = profile == [COMPONENT_PROFILE]
    require(strings(nodes["/"]["model"]) == [PROFILE_MODELS[profile[0]]],
            "consumer model identity differs")
    fsa_status = effective_status(nodes, FSA4480_NODE)
    if component_only:
        require(fsa_status == "disabled", "component FSA probe must be isolated")
    else:
        # DT's omitted status means okay; every ancestor must also enable it.
        require(fsa_status == "enabled", "main FSA4480 probe must remain enabled")
    return profile[0], component_only


def pdc_comparison_nodes(nodes, before, strings):
    """Normalize only the proved PDC node replacement and its typed references.

    Every other node/property still participates in the existing exact diff.
    This does not grant arbitrary phandle renumbering or IRQ/topology changes.
    """
    require(set(before) - set(nodes) == {PDC_OLD_NODE, PDC_SHIM_NODE} and
            set(nodes) - set(before) == {PDC_NODE}, "PDC node replacement differs")
    pack = lambda *values: struct.pack(">" + "I" * len(values), *values)
    props, old = nodes[PDC_NODE], before[PDC_OLD_NODE]
    require(old.get("reg") == pack(0, 0x808c0000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60) and
            before[PDC_SHIM_NODE].get("reg") == pack(0, 0x808c0000, 0, 0x30000) and
            before[PDC_SHIM_NODE].get("no-map") == b"", "unexpected baseline PDC shim")
    require(strings(props.get("compatible", b"")) == ["qcom,sm8250-pdc", "qcom,pdc"],
            "PDC compatible differs")
    require(props.get("reg") == pack(0, 0x0b220000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60),
            "PDC must use the two actual model windows")
    require(props.get("qcom,pdc-ranges") == pack(0, 480, 94, 94, 609, 31, 125, 63, 1, 126, 716, 12),
            "PDC pin/SPI ranges differ")
    require(props.get("#interrupt-cells") == pack(2) and props.get("interrupt-controller") == b"",
            "PDC IRQ domain shape differs")
    require(effective_status(nodes, PDC_NODE) == "enabled", "PDC must be enabled")
    require(set(props) == set(old), "PDC properties changed beyond reg/phandle")
    def unique_phandles(tree):
        result = {}
        for name, values in tree.items():
            if "phandle" not in values:
                continue
            require(len(values["phandle"]) == 4, "malformed phandle")
            value = struct.unpack(">I", values["phandle"])[0]
            require(value not in (0, 0xffffffff) and value not in result, "duplicate or invalid phandle")
            result[value] = name
        return result
    unique_phandles(before)
    phandles = unique_phandles(nodes)
    old_id, new_id = struct.unpack(">I", old["phandle"])[0], struct.unpack(">I", props["phandle"])[0]
    require(new_id != 0 and phandles[new_id] == PDC_NODE, "PDC phandle differs")
    require(len(props["interrupt-parent"]) == 4 and
            "arm,gic-v3" in strings(nodes[phandles[struct.unpack(">I", props["interrupt-parent"])[0]]]
                                     .get("compatible", b"")), "PDC parent must remain the GIC")
    spmi = [n for n, p in nodes.items() if "qcom,spmi-pmic-arb" in strings(p.get("compatible", b""))]
    tlmm = [n for n, p in nodes.items() if "qcom,sm8250-pinctrl" in strings(p.get("compatible", b""))]
    require(len(spmi) == len(tlmm) == 1, "PDC consumers differ")
    require(nodes[spmi[0]].get("interrupts-extended") == pack(new_id, 1, 4),
            "SPMI must retain PDC pin1 level-high")
    require(nodes[tlmm[0]].get("wakeup-parent") == pack(new_id) and
            nodes[tlmm[0]].get("post-init-providers") == pack(new_id), "TLMM PDC references differ")
    normalized = {n: dict(p) for n, p in nodes.items()}
    if old_id != new_id:
        for name, p in normalized.items():
            for key in ("interrupt-parent", "wakeup-parent", "post-init-providers"):
                if key in p:
                    raw = p[key]
                    require(len(raw) % 4 == 0, "unaligned phandle property")
                    cells = list(struct.unpack(">" + "I" * (len(raw) // 4), raw))
                    p[key] = pack(*(old_id if x == new_id else x for x in cells))
            if "interrupts-extended" in p:
                raw = p["interrupts-extended"]
                require(len(raw) % 4 == 0, "unaligned extended IRQ property")
                cells = list(struct.unpack(">" + "I" * (len(raw) // 4), raw))
                at = 0
                while at < len(cells):
                    provider = phandles.get(cells[at])
                    require(provider is not None, "unknown extended IRQ provider")
                    width = struct.unpack(">I", nodes[provider]["#interrupt-cells"])[0]
                    require(at + width + 1 <= len(cells), "truncated extended IRQ spec")
                    if cells[at] == new_id:
                        cells[at] = old_id
                    at += width + 1
                p["interrupts-extended"] = pack(*cells)
        normalized[PDC_NODE]["phandle"] = old["phandle"]
    normalized[PDC_OLD_NODE] = normalized.pop(PDC_NODE)
    normalized[PDC_OLD_NODE]["reg"] = old["reg"]
    require(normalized[PDC_OLD_NODE] == old, "PDC property/reference changed beyond its main base")
    normalized[PDC_SHIM_NODE] = dict(before[PDC_SHIM_NODE])
    return normalized, {"node": PDC_NODE, "removed_nodes": [PDC_OLD_NODE, PDC_SHIM_NODE],
                        "main_base": 0x0b220000, "main_bytes": 0x30000,
                        "spi_type_base": 0x17c000f0, "spi_type_bytes": 0x60,
                        "spmi_node": spmi[0], "spmi_pdc_pin": 1, "spmi_parent_spi": 481,
                        "spmi_parent_intid": 513, "tlmm_node": tlmm[0],
                        "reference_version": PDC_REFERENCE_VERSION,
                        "physical_version_observed": False, "spi_type_window_consumed": False}


def check_dtb(path, baseline=None, expected_profile=None):
    nodes, strings = read_dtb(path)
    hwen = audit_hwen(nodes, strings)
    gate = hwen["shared_gate"]
    require(nodes[gate].get("status") == b"okay\0", "HWEN supplier is disabled")
    profile, component_only = check_profile_identity(nodes, strings, expected_profile)
    timers = [(n, p) for n, p in nodes.items() if "arm,armv8-timer" in strings(p.get("compatible", b""))]
    require(len(timers) == 1 and len(timers[0][1]["interrupts"]) == 48, "expected four architected timer PPIs")
    timer_irqs = struct.unpack(">12I", timers[0][1]["interrupts"])
    require(timer_irqs == (1, 13, 65288, 1, 14, 65288, 1, 11, 65288, 1, 12, 65288) and
            sha(timers[0][1]["interrupts"]) == STOCK_TIMER_PROPERTY_SHA,
            "QEMU fixture must match the stock DT timer declaration, including HYP PPI12")
    mm = [n for n, p in nodes.items() if strings(p.get("compatible", b"")) == ["mitsumi,mm8013"]]
    require(len(mm) == 1 and nodes[mm[0]]["reg"] == struct.pack(">I", 0x55), "MM8013 endpoint differs")
    for bus, address, node in [(3, "i2c@98c000", mm[0]),
                               (5, "i2c@994000", hwen["ktz_nodes"][0]),
                               (11, "i2c@a8c000", hwen["ktz_nodes"][1])]:
        parent = node.rsplit("/", 1)[0]
        require(parent.endswith("/" + address) and strings(nodes["/aliases"][f"i2c{bus}"]) == [parent],
                f"Linux logical adapter {bus} no longer maps to the intended hardware SE")
        require(nodes[parent].get("status", b"okay\0") == b"okay\0" and
                nodes[node].get("status", b"okay\0") == b"okay\0", "consumer or bus disabled")
    delta, timer_cell_delta, pdc_contract = [], [], None
    require(profile not in PDC_PROFILES or baseline is not None, "PDC profile requires its baseline DTB")
    if baseline:
        before, _ = read_dtb(baseline)
        compared = nodes
        if profile in PDC_PROFILES:
            compared, pdc_contract = pdc_comparison_nodes(nodes, before, strings)
        require(before.keys() == compared.keys(), "unexpected DT node inventory change")
        for name in before:
            for key in before[name].keys() | compared[name].keys():
                if before[name].get(key) != compared[name].get(key):
                    delta.append((name, key))
        allowed = {("/", "model"), ("/chosen", "tb371fc,qemu-consumer-profile"),
                   (gate, "status"), ("/timer", "interrupts")}
        if component_only:
            allowed.add((FSA4480_NODE, "status"))
        require(set(delta) == allowed, "unscoped topology/IRQ/phandle change")
        old_timer_irqs = struct.unpack(">12I", before[timers[0][0]]["interrupts"])
        timer_cell_delta = [(i, old, new) for i, (old, new) in
                            enumerate(zip(old_timer_irqs, timer_irqs)) if old != new]
        require(timer_cell_delta == [(10, 10, 12)], "only HYP PPI10 to PPI12 may change; retain existing flags")
    result = {"hwen": hwen, "semantic_delta": sorted(delta), "pdc_ram_shim_retained": profile not in PDC_PROFILES,
            "physical_gpio_or_irq_timing_verified": False, "fsa4480_probe_isolated": component_only,
            "hyp_timer_ppi": 12, "timer_declaration_source_sha256": STOCK_TIMER_PROPERTY_SHA,
            "timer_node": timers[0][0], "timer_interrupt_cells": list(timer_irqs),
            "timer_property_sha256": sha(timers[0][1]["interrupts"]),
            "timer_cell_delta": timer_cell_delta,
            "hyp_timer_qom_observed": False,
            "typec_qualified": False, "default_board_profile_qualified": False}
    if pdc_contract is not None:
        result["pdc_reference"] = pdc_contract
    if profile == LLCC_PROFILE:
        result["llcc_reference"] = check_llcc_dtb(nodes, strings)
    return result


def check_llcc_dtb(nodes, strings):
    require(LLCC_NODE in nodes and effective_status(nodes, LLCC_NODE) == "enabled",
            "LLCC node must remain enabled")
    props = nodes[LLCC_NODE]
    require(set(props) == {"compatible", "reg", "reg-names"}, "LLCC property inventory changed")
    require(strings(props["compatible"]) == ["qcom,sm8250-llcc"], "LLCC compatible differs")
    bases = (0x09200000, 0x09280000, 0x09300000, 0x09380000, 0x09600000)
    require(props["reg"] == b"".join(struct.pack(">4I", 0, base, 0, 0x50000) for base in bases),
            "LLCC bank/broadcast resources differ")
    require(strings(props["reg-names"]) == ["llcc0_base", "llcc1_base", "llcc2_base", "llcc3_base",
                                           "llcc_broadcast_base"], "LLCC resource names differ")
    require(not any(n.startswith(LLCC_NODE + "/") for n in nodes), "LLCC DT children changed")
    return {"node": LLCC_NODE, "bank_bases": list(bases[:4]), "broadcast_base": bases[4],
            "resource_bytes_each": 0x50000, "dt_irq_present": False,
            "physical_bank_count_measured": False, "hardware_version_known": False}


def build(args):
    out = output_dir(args.output)
    pdc_legacy = getattr(args, "pdc_legacy", False)
    llcc_reference = getattr(args, "llcc_reference", False)
    require(sum(bool(x) for x in (pdc_legacy, llcc_reference, args.component_only)) <= 1,
            "explicit consumer profiles are exclusive")
    profile = LLCC_PROFILE if llcc_reference else PDC_PROFILE if pdc_legacy else COMPONENT_PROFILE if args.component_only else PROFILE
    model = PROFILE_MODELS[profile]
    dts = LLCC_DTS if llcc_reference else PDC_DTS if pdc_legacy else COMPONENT_DTS if args.component_only else DTS
    record = {"profile": profile, "build_completed": False, "guest_started": False,
              "kernel_rebuilt": False, "modules_rebuilt": False, "commands": []}
    def run(name, command, env=None):
        command = [str(x) for x in command]
        with (out / f"{name}.log").open("x") as log:
            result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        record["commands"].append({"name": name, "argv": command, "exit_code": result.returncode})
        require(result.returncode == 0, f"{name} failed; see {out / (name + '.log')}")
    try:
        compressed = (EVIDENCE / "round17-Image.xz").read_bytes()
        require(sha(compressed) == IMAGE_XZ_SHA, "Round 17 Image archive differs")
        image = lzma.decompress(compressed)
        require(sha(image) == IMAGE_SHA, "Round 17 Image differs")
        (out / "Image").write_bytes(image)
        compressed = (EVIDENCE / "round17-initramfs.cpio.gz").read_bytes()
        require(sha(compressed) == INITRD_SHA, "Round 17 initramfs differs")
        original = gzip.decompress(compressed)
        entries = {n: d for n, _, d in parse_newc(original)}
        with (EVIDENCE / "round17-modules.tsv").open() as stream:
            expected_modules = list(csv.DictReader(stream, delimiter="\t"))
        for row in expected_modules:
            raw = entries["lib/modules/" + row["filename"]]
            require(sha(raw) == row["sha256"] and len(raw) == int(row["bytes"]), "signed module byte mismatch")
        ktz = entries["lib/modules/tb371fc-ktz8866.ko"]
        require(sha(ktz) == KTZ_SHA and b"failed to enable shared HWEN gate" in ktz and
                b"devm_regulator_get_enable_optional" in ktz, "sealed KTZ module lacks the genuine supplier path")
        require(len(expected_modules) == 15, "unexpected sealed module cohort")
        run("compile-init", [args.cc, *args.cc_arg, *(["-DCONSUMER_PDC_LEGACY=1"] if profile in PDC_PROFILES else []),
                             *(["-DCONSUMER_LLCC_REFERENCE=1"] if llcc_reference else []),
                             "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror",
                             f'-DCONSUMER_PROFILE="{profile}"', f'-DCONSUMER_MODEL="{model}"',
                             "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-fno-pie",
                             "-nostdlib", "-static", "-no-pie", "-Wl,--build-id=none", "-Wl,-e,_start",
                             HERE / "mm8013_ktz_consumer_init.c", "-o", out / "init"])
        init = (out / "init").read_bytes()
        require(init[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", init, 18)[0] == 183,
                "init is not an AArch64 ELF")
        (out / "initramfs.cpio.gz").write_bytes(gzip.compress(replace_init(original, init), mtime=0))
        env = dict(os.environ, LINUX_SRC=str(args.linux_source.resolve()), DTC=str(args.dtc.resolve()),
                   OUTPUT_DTB=str(out / "round17-baseline.dtb"))
        run("baseline-dtb", ["bash", HERE / "round17-build-dtb.sh"], env)
        overlay = out / "overlay"
        overlay.mkdir()
        for path in (REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"):
            shutil.copyfile(path, overlay / path.name)
        normalize_overlay(overlay)
        source = args.linux_source.resolve()
        run("preprocess-dtb", [args.cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                               "-I" + str(source / "scripts/dtc/include-prefixes"), "-I" + str(source / "include"),
                               "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
                               overlay / dts, "-o", out / "consumer.dts.pp"])
        run("compile-dtb", [args.dtc, "-I", "dts", "-O", "dtb", "-o", out / "consumer.dtb", out / "consumer.dts.pp"])
        record["dt_contract"] = check_dtb(out / "consumer.dtb", out / "round17-baseline.dtb",
                                          expected_profile=profile)
        record["inputs"] = {"round17_kernel": IMAGE_SHA, "round17_initramfs": INITRD_SHA,
                            "ktz_module": KTZ_SHA, "modules_preserved": len(expected_modules),
                            "init_source": identity(HERE / "mm8013_ktz_consumer_init.c"),
                            "dts_source": identity(overlay / dts)}
        record["artifacts"] = {name: identity(out / name) for name in
                               ("Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")}
        record["build_completed"] = True
    finally:
        (out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({"build_completed": True, "output": str(out), "guest_started": False}))


def expected_steps():
    rows = [("pid1", 1), ("uname", 0), ("kernel-release", 1), ("aarch64", 1),
            ("qemu-profile", 1), ("qemu-model", 1), ("mm-node-name", 1), ("mm-compatible", 1),
            ("ktz-module-open", 1), ("ktz-module-load", 0), ("ktz5-bound", 1), ("ktz11-bound", 1),
            ("i2c-open", 1), ("mm-driver-unbound", 0), ("mm-power-supply-absent", 0)]
    batid = [("mm-batid-command", 1), ("mm-batid-read", 2), ("mm-batid-unknown", 0)]
    rows += batid
    for reg in (0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x12, 0x14, 0x16, 0x18, 0x1e,
                0x2a, 0x2c, 0x30, 0x3c, 0x72, 0x74, 0x76, 0x78):
        rows += [("mm-unknown-register", reg), ("mm-unknown-nack", -6)]
    rows += [("mm-invalid-control", -6)] + batid
    rows += [("mm-charge-latch-write", 1), ("mm-charge-latch-read", 2), ("mm-charge-latch-value", 0x1162),
             ("ktz-max", 2047), ("ktz-initial-brightness", 1200)]
    def readback(value):
        one = []
        for v in (value & 7, value >> 3, 0x7f if value else 0):
            one += [("ktz-register-read", 2), ("ktz-register-value", v)]
        return one * 2
    rows += readback(1200)
    for value in (0, 1, 512, 1027, 2047, 128):
        rows += [("ktz-request", value), ("ktz-sysfs-write", len(str(value))), ("ktz-sysfs-read", value)]
        rows += readback(value)
    rows += [("ktz-invalid-brightness", -22), ("ktz-invalid-unchanged", 128)] + readback(128)
    return rows + [("mm-still-unknown", -6)] + batid + [("complete", 0)]


def validate_log(text):
    rows = []
    for line in text.splitlines():
        if MARKER not in line:
            continue
        tail = line.split(MARKER, 1)[1]
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)", tail)
        require(match is not None, "malformed or failing guest marker")
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), f"guest failed at {name}: {actual} != {expected}")
        rows.append((name, int(actual)))
    require(rows == expected_steps(), "missing, reordered, duplicated or incorrect guest observations")
    require(not re.search(r"Kernel panic|Oops:|BUG:|Internal error:", text), "kernel fault present")
    return {"guest_checks_completed": True, "checks": len(rows),
            "observations": sum(name not in METADATA_STEPS for name, _ in rows),
            "metadata_request_checks": sum(name in METADATA_STEPS for name, _ in rows),
            "mm8013_samples_injected": False,
            "mm8013_power_supply_bound": False, "physical_hardware_tested": False,
            "gpio54_settle_time_measured": False, "pdc_ram_shim_retained": True,
            "reset_or_suspend_verified": False, "panel_optical_output_verified": False}


def validate_run_log(text):
    """Only a real boot banner plus the complete marker stream is a run pass."""
    require(BOOT_BANNER in text, "Linux boot banner not observed; marker-only logs are parser fixtures")
    return validate_log(text)


def pdc_expected_steps():
    return [("pdc-driver-link", 1), ("pdc-of-node", 1),
            ("spmi-driver-link", 1), ("spmi-of-node", 1), ("complete", 0)]


def validate_pdc_log(text):
    rows = []
    for line in text.splitlines():
        if PDC_MARKER not in line:
            continue
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)",
                             line.split(PDC_MARKER, 1)[1])
        require(match is not None, "malformed or failing PDC guest marker")
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), "PDC guest observation failed: " + name)
        rows.append((name, int(actual)))
    require(rows == pdc_expected_steps(), "missing, duplicated or reordered PDC observations")
    return {"pdc_link_checks": 4, "pdc_metadata_checks": 1, "pdc_checks": len(rows),
            "pdc_links_observed": True, "pdc_irq_delivery_verified": False,
            "physical_pdc_wake_verified": False}


def read_pdc_trace(path):
    """Bound reads and describe the whole trace, including a failed run's log."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "PDC trace must be a regular file")
        raw = stream.read(PDC_TRACE_MAX_BYTES + 1)
    require(len(raw) <= PDC_TRACE_MAX_BYTES, "PDC trace exceeds the file budget")
    return raw, {"sha256": sha(raw), "bytes": len(raw),
                 "line_count": raw.count(b"\n") + int(bool(raw) and not raw.endswith(b"\n")),
                 "ends_with_newline": raw.endswith(b"\n"), "max_bytes": PDC_TRACE_MAX_BYTES}


def validate_pdc_trace(path, file_limit=None):
    """Verify the current model/6.12 legacy access contract, not silicon wake.

    Trace writes precede the callback's return; this result is accepted only
    together with the same successful guest's links, boot and 184 checks.
    """
    raw, trace_identity = read_pdc_trace(path)
    limit = PDC_TRACE_MAX_BYTES if file_limit is None else min(PDC_TRACE_MAX_BYTES, file_limit)
    require(0 < len(raw) < limit, "PDC trace missing, empty or size-limited")
    require(raw.endswith(b"\n"), "PDC trace has an incomplete final line")
    events, shutdown_lines = [], []
    pattern = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                         r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) "
                         r"name 'qcom-pdc-registers'")
    for number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "PDC trace line exceeds the bounded format")
        require("qcom-pdc:" not in line, "PDC model reported an unsupported access")
        require("name 'qcom-pdc-spi-config'" not in line,
                "SPI-type window access is outside this mainline consumer contract")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6",
                    "PDC trace must end in a guest-shutdown request")
            shutdown_lines.append(number)
        if "name 'qcom-pdc-registers'" not in line:
            continue
        match = pattern.fullmatch(line)
        require(match is not None, "unrecognized PDC trace event format")
        op, cpu, address, value, size = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        require(0 <= cpu < 8 and size == 4 and value <= 0xffffffff,
                "PDC evidence must be aligned DWORD accesses from a guest CPU")
        require(address % 4 == 0, "unaligned PDC trace access")
        events.append((op, cpu, address, value, number))
        require(len(events) <= 4096, "PDC trace event budget exceeded")
    require(len(events) >= 277, "PDC initialization trace is incomplete")
    require(events[0][0] == "read" and events[0][2:4] == (0x0b221000, PDC_REFERENCE_VERSION),
            "PDC reference VERSION read is absent or incorrect")
    # Fresh legacy-model reset clears banks. Mainline disables each mapped pin.
    for pin in range(138):
        read, write = events[1 + pin * 2:3 + pin * 2]
        address = 0x0b220010 + (pin // 32) * 4
        require(read[0] == "read" and write[0] == "write" and read[1] == write[1] and
                read[2:4] == write[2:4] == (address, 0),
                "PDC initial legacy-bank disable sequence differs at pin " + str(pin))
    reads, type_line, enable_line = {}, None, None
    for op, cpu, address, value, line in events[277:]:
        offset = address - 0x0b220000
        if offset == 0x1000:
            require(op == "read" and value == PDC_REFERENCE_VERSION, "unexpected PDC VERSION access")
        elif 0x10 <= offset <= 0x20:
            require(offset != 0x20 or not value & ~0x3ff, "out-of-range PDC enable bits")
        elif 0x110 <= offset <= 0x334:
            require(value in (0, 2, 4, 6, 7), "unsupported PDC trigger encoding")
        else:
            raise ValueError("unexpected PDC register offset in trace")
        if op == "read":
            reads[(cpu, address)] = value
            continue
        previous = reads.pop((cpu, address), None)
        require(previous is not None, "PDC write lacks its guest read/modify/write observation")
        if address == 0x0b220114 and value == ((previous & ~7) | 4):
            type_line = line
        if (address == 0x0b220010 and type_line is not None and
                not previous & 2 and value == (previous | 2)):
            enable_line = line
    require(type_line is not None and enable_line is not None,
            "SPMI PDC pin1 type/enable transition was not observed")
    require(len(shutdown_lines) == 1 and shutdown_lines[0] > events[-1][4],
            "PDC trace lacks a unique guest-shutdown tail after its final PDC access")
    return {"trace": trace_identity, "pdc_mmio_events": len(events),
            "guest_shutdown_trace_line": shutdown_lines[0], "trace_file_limit_bytes": limit,
            "pdc_initial_disable_pins": 138, "pdc_reference_version": PDC_REFERENCE_VERSION,
            "pdc_version_observed_on_physical_device": False,
            "spmi_pin1_type_line": type_line, "spmi_pin1_enable_line": enable_line,
            "pdc_model_initialization_observed": True, "spmi_pdc_configuration_observed": True,
            "pdc_spi_type_window_consumed": False, "pdc_irq_delivery_verified": False}


def llcc_expected_steps():
    return [("llcc-driver-link", 1), ("llcc-of-node", 1),
            ("edac-child-parent", 1), ("edac-child-modalias", 1), ("complete", 0)]


def validate_llcc_log(text):
    rows = []
    for line in text.splitlines():
        if LLCC_MARKER not in line:
            continue
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)",
                             line.split(LLCC_MARKER, 1)[1])
        require(match is not None, "malformed or failing LLCC guest marker")
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), "LLCC guest observation failed: " + name)
        rows.append((name, int(actual)))
    require(rows == llcc_expected_steps(), "missing, duplicated or reordered LLCC observations")
    return {"llcc_metadata_observations": 4, "llcc_completion_markers": 1, "llcc_checks": len(rows),
            "llcc_parent_and_child_metadata_observed": True, "llcc_edac_driver_bound": False}


def llcc_expected_rows():
    rows = []
    for sid, capacity, priority, fixed, bonus, reserved, mode, retain, activate, wrsc in LLCC_MAINLINE_ROWS:
        # _qcom_llcc_cfg_program(): explicit four-bank reference geometry.
        attr1 = mode | fixed << 3 | priority << 4 | ((capacity * 1024 // 4) >> 6) << 16
        attr0 = (reserved & 0xffff) | bonus << 16
        rows.append({"sid": sid, "attr1": attr1, "attr0": attr0,
                     "retain": retain, "activate": activate, "source_write_scid": wrsc})
    return rows


def llcc_trace_leaf(address):
    """Match a physical address to the existing model's contiguous-word leaf.

    Geometry follows the sparse model descriptors; programming values above
    come independently from the fixed mainline table. A multiword leaf's name
    contains its first word, not necessarily the current access's offset.
    """
    if 0x09600000 <= address < 0x09650000:
        domain, offset, broadcast = "broadcast", address - 0x09600000, True
    elif 0x09200000 <= address < 0x093d0000:
        bank, offset = divmod(address - 0x09200000, 0x80000)
        domain, broadcast = "bank" + str(bank), False
    else:
        return None
    sids = [row[0] for row in LLCC_MAINLINE_ROWS]
    words = {sid * 0x1000 + word for sid in sids for word in (0, 4)}
    words.update(0x21000 + sid * 8 + word for sid in sids for word in (0, 4))
    words.update((0x21f00, 0x21f04, 0x21f20, 0x3000c))
    words.update((0x30000,) if broadcast else (0x20480, 0x41000))
    require(offset % 4 == 0 and offset in words, "LLCC access is outside the sparse register leaves")
    first = offset
    while first - 4 in words:
        first -= 4
    return "qcom-sm8250-llcc." + domain + f".{first:05x}"


def validate_llcc_trace(path, file_limit=None):
    raw, trace_identity = read_pdc_trace(path)
    limit = PDC_TRACE_MAX_BYTES if file_limit is None else min(PDC_TRACE_MAX_BYTES, file_limit)
    require(0 < len(raw) < limit and raw.endswith(b"\n"), "LLCC trace missing, truncated or size-limited")
    pattern = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                         r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    events, shutdown = [], []
    for line_number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "LLCC trace line exceeds the bounded format")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6", "LLCC trace has non-guest shutdown")
            shutdown.append(line_number)
        match = pattern.fullmatch(line)
        if match is None:
            require("qcom-sm8250-llcc" not in line, "LLCC model error or unrecognized trace event")
            continue
        op, cpu, address, value, size, name = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        leaf = llcc_trace_leaf(address)
        if leaf is None and "qcom-sm8250-llcc" not in name:
            continue
        require(leaf is not None and name == leaf, "LLCC trace leaf name/address mismatch")
        require(0 <= cpu < 8 and size == 4 and value <= 0xffffffff,
                "LLCC evidence must be guest CPU DWORD accesses")
        events.append((op, cpu, address, value, line_number))
        require(len(events) <= 4096, "LLCC trace event budget exceeded")

    cursor = 0
    def expect(op, address, value):
        nonlocal cursor
        require(cursor < len(events), "LLCC initialization trace is incomplete")
        event = events[cursor]
        require((event[0], event[2], event[3]) == (op, address, value),
                f"LLCC source sequence differs at event {cursor}: expected {op} {address:#x}={value:#x}")
        cursor += 1
        return event

    expect("read", 0x0923000c, 0x40000000)
    expect("read", 0x09630000, 0)
    pcb, activations = 0, []
    rows = llcc_expected_rows()
    for row in rows:
        sid = row["sid"]
        expect("write", 0x09621004 + sid * 8, row["attr1"])
        expect("write", 0x09621000 + sid * 8, row["attr0"])
        # These are regmap_update_bits operations, not unconditional writes.
        expect("read", 0x09621f00, 0)
        expect("read", 0x09621f04, pcb)
        next_pcb = (pcb & ~(1 << sid)) | (row["retain"] << sid)
        if next_pcb != pcb:
            expect("write", 0x09621f04, next_pcb)
        pcb = next_pcb
        if row["activate"]:
            trigger = expect("write", 0x09600000 + sid * 0x1000, 3)
            expect("write", 0x09600000 + sid * 0x1000, 2)
            count = 0
            while True:
                require(cursor < len(events), "LLCC activation status is absent")
                event = events[cursor]
                require(event[0] == "read" and event[2] == 0x09600004 + sid * 0x1000 and
                        event[3] in (1, 2), "LLCC STATUS must be inactive 2 or actual active 1; zero is not success")
                cursor += 1
                count += 1
                if event[3] == 1:
                    activations.append({"sid": sid, "trigger_line": trigger[4], "active_line": event[4],
                                        "status_reads": count, "final_observed_status": 1})
                    break
    # Consume the entire LLCC stream, including after all three initial activations.
    # Later deactivation/configuration/status accesses cannot be silently ignored.
    require(cursor == len(events), "extra LLCC access after the complete initialization sequence")
    require(len(shutdown) == 1 and shutdown[0] > events[-1][4],
            "LLCC trace lacks a unique guest-shutdown tail after its final access")
    return {"trace": trace_identity, "trace_file_limit_bytes": limit, "llcc_mmio_events": len(events),
            "mainline_source_sha256": LLCC_SOURCE_SHA, "configured_sids": [r["sid"] for r in rows],
            "activations": activations, "final_programmed_cad": 0, "final_programmed_pcb": pcb,
            "wrsc_access_observed": False, "reference_bank_count": 4, "reference_hw_info": 0,
            "hardware_version_known": False, "physical_bank_count_measured": False,
            "later_llcc_mmio_events": 0, "shutdown_state_readback_performed": False,
            "guest_shutdown_trace_line": shutdown[0], "last_llcc_access_line": events[-1][4],
            "cache_data_or_coherency_verified": False, "edac_irq_or_perf_verified": False}


def validate_profile_run(text, profile, pdc_trace=None, pdc_trace_limit=None):
    require(profile in PROFILE_MODELS, "unknown runtime profile")
    result = validate_run_log(text)
    if profile in PDC_PROFILES:
        links = validate_pdc_log(text)
        require(pdc_trace is not None, "PDC runtime requires its same-run MMIO trace")
        trace = validate_pdc_trace(pdc_trace, pdc_trace_limit)
        result.update(links, pdc_mmio=trace, pdc_ram_shim_retained=False)
    if profile == LLCC_PROFILE:
        result.update(validate_llcc_log(text), llcc_mmio=validate_llcc_trace(pdc_trace, pdc_trace_limit))
    return result


def pdc_trace_file_limit():
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    return min([PDC_TRACE_MAX_BYTES] + [x for x in (soft, hard) if x != resource.RLIM_INFINITY])


def verify_qemu_identity(qemu, qemu_source, guard_path, *, qemu_raw=None, guard_raw=None,
                         artifact_contract=None):
    """Reject a different executable, source checkout, board file or guard.

    The run path supplies bytes already read from its private executable fd and
    a single guard read, so verification and execution cannot select different
    file versions.  The optional path reads keep this helper useful in isolation.
    """
    qemu_raw = read_verified_bytes(qemu) if qemu_raw is None else qemu_raw
    guard_raw = read_verified_bytes(guard_path) if guard_raw is None else guard_raw
    board_raw = read_verified_bytes(qemu_source / "hw/arm/lenovo-tb371fc.c")
    identities = {"qemu": {"sha256": sha(qemu_raw), "bytes": len(qemu_raw)},
                  "model_only_guard": {"sha256": sha(guard_raw), "bytes": len(guard_raw)},
                  "qemu_board_source": {"sha256": sha(board_raw), "bytes": len(board_raw)}}
    selected = (validate_qemu_contract(artifact_contract["contract"])
                if artifact_contract is not None else None)
    qemu_sha = selected["qemu_sha256"] if selected else QEMU_SHA
    source_commit = selected["source_commit"] if selected else QEMU_SOURCE_COMMIT
    board_sha = selected["board_sha256"] if selected else QEMU_BOARD_SHA
    require(identities["qemu"]["sha256"] == qemu_sha, "QEMU artifact digest differs from pinned checkpoint")
    if selected:
        require(identities["qemu"]["bytes"] == selected["qemu_bytes"],
                "QEMU artifact size differs from selected contract")
    require(identities["model_only_guard"]["sha256"] == MODEL_ONLY_SHA,
            "canonical model-only guard digest differs from pinned checkpoint")
    require(identities["qemu_board_source"]["sha256"] == board_sha,
            "QEMU TB371FC board source differs from pinned checkpoint")
    commit = subprocess.run(["git", "-C", str(qemu_source), "rev-parse", "HEAD"],
                            check=True, capture_output=True, text=True, timeout=10).stdout.strip()
    require(commit == source_commit, "QEMU source commit differs from pinned checkpoint")
    if selected:
        tree = subprocess.run(["git", "-C", str(qemu_source), "rev-parse", "HEAD^{tree}"],
                              check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        require(tree == selected["source_tree"], "QEMU source tree differs from selected contract")
        identities.update(qemu_source_tree=tree, qemu_artifact_contract=artifact_contract)
    return dict(identities, qemu_source_commit=commit)


def descriptor_path(fd):
    return f"/proc/self/fd/{fd}"


def fd_bytes(fd):
    with os.fdopen(os.dup(fd), "rb") as stream:
        stream.seek(0)
        return stream.read()


def snapshot_file(source, target, mode):
    """Copy one source into a private target and retain its no-follow fd."""
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    target.chmod(mode)
    return os.open(target, os.O_RDONLY | os.O_NOFOLLOW)


def snapshot_artifacts(source, out, expected):
    """Copy launch inputs into a run-private directory and retain stable fds.

    QEMU opens descriptor paths, not these mutable directory entries.  The
    descriptors therefore bind execution and later checks to the copied inodes
    even if a path is replaced and restored around the subprocess boundary.
    """
    launch = out / "launch-artifacts"
    launch.mkdir(mode=0o700)
    snapshots = {}
    try:
        for name, wanted in expected.items():
            require(identity(source / name) == wanted, "build artifact changed: " + name)
            target = launch / name
            fd = snapshot_file(source / name, target, 0o400)
            snapshots[name] = {"path": target, "fd": fd, "expected": wanted,
                               "identity": os.fstat(fd)}
    except Exception:
        for item in snapshots.values():
            os.close(item["fd"])
        raise
    return snapshots


def snapshot_qemu(source, out):
    """Privately copy the executable before validating and executing those bytes."""
    executable_dir = out / "executable"
    executable_dir.mkdir(mode=0o700)
    target = executable_dir / "qemu"
    fd = snapshot_file(source, target, 0o500)
    return {"path": target, "fd": fd, "identity": os.fstat(fd)}


def verify_snapshots(snapshots):
    for name, item in snapshots.items():
        path, fd = item["path"], item["fd"]
        st = path.stat(follow_symlinks=False)
        opened = os.fstat(fd)
        require((st.st_dev, st.st_ino) == (opened.st_dev, opened.st_ino),
                "snapshot path was replaced: " + name)
        raw = fd_bytes(fd)
        item["identity"] = {"sha256": sha(raw), "bytes": len(raw)}
        require(item["identity"]["sha256"] == item["expected"]["sha256"],
                "launch artifact bytes changed: " + name)


def command(qemu, artifacts, diagnostic_log=None, artifact_paths=None, *, profile=PROFILE, pdc_trace=None):
    require(profile in PROFILE_MODELS, "unsupported command profile")
    require((pdc_trace is not None) == (profile in PDC_PROFILES), "PDC profile requires its own trace output")
    # Bind the supplied QEMU-only DT to the stock-declared route. This is
    # the model's existing default, not the retained mainline fixture's PPI10.
    machine = ("tb371fc,hyp-timer-ppi=12,geni-i2c-enabled=on,ctn730-reference=on,ktz8866-reference=on,"
               "tfa9894-reference=on,mm8013-reference=on,smb1396-reference=on,kbd-hid-reference=on,"
               "nb7vpq904m-reference=on,ps5169-reference=on,ps5169-stock-seq=on,dio4480-reference=on,"
               "spmi-profile=reference,pmic-io-reference=on,pon-pshold-reference=on,adc5-reference=on,"
               "usb-reference=on,sdcc2-reference=on,psci-cpuidle-reference=on,rpmh-profile=reference")
    append = ("console=ttyMSM0,115200 earlycon=qcom_geni,0xa90000 keep_bootcon rdinit=/init loglevel=7 "
              "initcall_blacklist=qcom_llcc_driver_init,tsens_driver_init,disp_cc_sm8250_driver_init,"
              "gpu_cc_sm8250_driver_init,video_cc_sm8250_driver_init,ufs_qcom_pltform_init,"
              "dwc3_qcom_driver_init,qpnp_tm_driver_init,sdhci_msm_driver_init,"
              "genpd_power_off_unused,alsa_sound_last_init,clk_disable_unused")
    if profile == LLCC_PROFILE:
        append = append.replace("initcall_blacklist=qcom_llcc_driver_init,", "initcall_blacklist=", 1)
    if diagnostic_log:
        append += " initcall_debug ignore_loglevel"
    paths = artifact_paths or {name: artifacts / name for name in ("Image", "consumer.dtb", "initramfs.cpio.gz")}
    argv = [str(qemu), "-machine", machine, "-accel", "tcg,thread=single", "-smp", "8", "-m", "8G",
            "-kernel", str(paths["Image"]), "-dtb", str(paths["consumer.dtb"]),
            "-initrd", str(paths["initramfs.cpio.gz"]), "-append", append,
            "-global", "qcom-gpu-cx-gdsc.boot-collapsed-reference=off",
            "-global", "qcom-sm8250-geni-hs.enabled-reference=on",
            "-global", "mm8013-reference.raw-samples=", "-display", "none", "-serial", "stdio",
            "-monitor", "none", "-no-reboot"]
    if profile in PDC_PROFILES:
        argv += ["-global", "qcom-pdc.reference-version=0x20000", "-d",
                 "unimp,guest_errors,trace:memory_region_ops_read,trace:memory_region_ops_write,"
                 "trace:qemu_system_shutdown_request",
                 "-D", str(pdc_trace)]
        if profile == LLCC_PROFILE:
            argv += ["-global", "qcom-sm8250-llcc.enabled-reference=on"]
    elif diagnostic_log:
        argv += ["-d", "unimp,guest_errors", "-D", str(diagnostic_log)]
    return argv


def bind_command_descriptors(argv, executable, snapshots):
    """Substitute validated private paths with their already-bound descriptors."""
    bound = list(argv)
    require(bound[0] == str(executable["path"]), "guard changed the validated QEMU executable")
    bound[0] = descriptor_path(executable["fd"])
    for flag, name in (("-kernel", "Image"), ("-dtb", "consumer.dtb"),
                       ("-initrd", "initramfs.cpio.gz")):
        at = bound.index(flag)
        require(bound[at + 1] == str(snapshots[name]["path"]),
                "guard changed the validated launch input: " + name)
        bound[at + 1] = descriptor_path(snapshots[name]["fd"])
    return bound


def run_guest(args):
    out, artifacts = output_dir(args.output), args.artifacts.resolve()
    record = {"guest_checks_completed": False, "guest_kernel_boot_observed": False,
              "guest_pid1_observed": False,
              "host_hardware_forwarding": False}
    snapshots = {}
    executable = None
    pdc_trace = None
    try:
        contract_path = getattr(args, "qemu_contract", None)
        contract_sha = getattr(args, "qemu_contract_sha256", None)
        require((contract_path is None) == (contract_sha is None),
                "--qemu-contract and --qemu-contract-sha256 are required together")
        artifact_contract = (read_qemu_contract(contract_path, contract_sha)
                             if contract_path is not None else None)
        build_record = json.loads((artifacts / "build.json").read_text())
        require(build_record.get("build_completed") is True, "successful separate build record required")
        profile = build_record["profile"]
        require(profile in PROFILE_MODELS, "build profile identity differs")
        record["profile"] = profile
        launch_names = ("Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
        for name in launch_names:
            require(identity(artifacts / name) == build_record["artifacts"][name], "build artifact changed: " + name)
        require(sha((artifacts / "Image").read_bytes()) == IMAGE_SHA, "sealed kernel changed")

        # Copy first, then validate and execute only the retained private fd.
        executable = snapshot_qemu(args.qemu.resolve(), out)
        qemu_raw = fd_bytes(executable["fd"])
        qemu_source = args.qemu_source.resolve()
        guard_path = qemu_source / "tb371fc/scripts/model_only.py"
        guard_raw = read_verified_bytes(guard_path)
        record.update(verify_qemu_identity(executable["path"], qemu_source, guard_path,
                                           qemu_raw=qemu_raw, guard_raw=guard_raw,
                                           artifact_contract=artifact_contract))
        executable["expected"] = record["qemu"]
        verify_snapshots({"qemu": executable})
        guard = load_guard("consumer_model_only", guard_raw, guard_path)

        snapshots = snapshot_artifacts(artifacts, out, {name: build_record["artifacts"][name]
                                                        for name in launch_names})
        verify_snapshots(snapshots)
        artifact_paths = {name: item["path"] for name, item in snapshots.items()}
        checked_paths = {name: Path(descriptor_path(item["fd"])) for name, item in snapshots.items()}
        record["dt_contract"] = check_dtb(checked_paths["consumer.dtb"], checked_paths["round17-baseline.dtb"],
                                          expected_profile=profile)
        pdc_trace = out / "pdc-mmio.log" if profile in PDC_PROFILES else None
        validated_argv = command(executable["path"], snapshots["Image"]["path"].parent,
                                 out / "qemu.log" if args.diagnostics else None,
                                 artifact_paths=artifact_paths, profile=profile, pdc_trace=pdc_trace)
        guard.validate_command(validated_argv)
        argv = bind_command_descriptors(validated_argv, executable, snapshots)
        inherited_fds = (executable["fd"], *(item["fd"] for item in snapshots.values()))
        record.update(argv=argv, guard_validated_argv=validated_argv, artifacts=build_record["artifacts"],
                      launch_artifacts={name: item["identity"] for name, item in snapshots.items()},
                      launch_fds={name: item["fd"] for name, item in snapshots.items()},
                      qemu_fd=executable["fd"],
                      launch_binding=("QEMU executable and launch artifacts execute through "
                                      "/proc/self/fd descriptors passed with pass_fds; "
                                      "run-private copies retain the verified inodes"))
        process_options = {}
        if profile in PDC_PROFILES:
            limit = pdc_trace_file_limit()
            require(limit > 0, "existing file-size limit does not permit a PDC trace")
            process_options["preexec_fn"] = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
            record["pdc_trace_file_limit_bytes"] = limit
            record["pdc_model_source"] = identity(qemu_source / "hw/intc/qcom-pdc.c")
            if profile == LLCC_PROFILE:
                record["llcc_model_source"] = identity(qemu_source / "hw/misc/qcom-sm8250-llcc.c")
                record["llcc_window_source"] = identity(qemu_source / "hw/misc/qcom-sm8250-llcc-data.inc")
        (out / "launch.json").write_text(json.dumps(record, indent=2) + "\n")
        with (out / "serial.log").open("x") as log:
            record["qemu_launch_attempted"] = True
            result = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout,
                                    pass_fds=inherited_fds, **process_options)
        record["qemu_exit_code"] = result.returncode
        verify_snapshots({"qemu": executable})
        record["qemu_binary_unchanged"] = executable["identity"] == record["qemu"]
        require(record["qemu_binary_unchanged"], "QEMU executable changed during the run; repeat with an immutable copy")
        verify_snapshots(snapshots)
        require(result.returncode == 0, "QEMU exited unsuccessfully; see serial.log")
        record.update(validate_profile_run((out / "serial.log").read_text(errors="replace"), profile, pdc_trace,
                                           record.get("pdc_trace_file_limit_bytes")))
    except subprocess.TimeoutExpired as exc:
        record["error"] = f"QEMU deadline exceeded after {args.timeout} seconds; no completion accepted"
        raise ValueError(record["error"]) from exc
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        record["error"] = str(exc)
        raise
    finally:
        if pdc_trace is not None:
            try:
                _, record["pdc_trace_artifact"] = read_pdc_trace(pdc_trace)
            except (OSError, ValueError) as exc:
                record["pdc_trace_artifact"] = {"error": str(exc)}
        if (out / "serial.log").exists():
            record["serial"] = identity(out / "serial.log")
            serial = (out / "serial.log").read_text(errors="replace")
            record["guest_kernel_boot_observed"] = BOOT_BANNER in serial
            record["guest_pid1_observed"] = MARKER + "step=pid1 actual=1 expected=1" in serial
        for item in snapshots.values():
            os.close(item["fd"])
        if executable is not None:
            os.close(executable["fd"])
        (out / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("build")
    p.add_argument("--linux-source", type=Path, required=True)
    p.add_argument("--dtc", type=Path, required=True)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc")
    p.add_argument("--cc-arg", action="append", default=[])
    p.add_argument("--cpp", default="cpp")
    profile_group = p.add_mutually_exclusive_group()
    profile_group.add_argument("--component-only", action="store_true", help="explicit FSA4480-disabled comparison, never full-board acceptance")
    profile_group.add_argument("--pdc-legacy", action="store_true", help="explicit legacy PDC model consumer; no physical version or wake qualification")
    profile_group.add_argument("--llcc-reference", action="store_true", help="PDC plus explicit LLCC control reference; no cache/coherency/ECC qualification")
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=build)
    p = sub.add_parser("run")
    p.add_argument("--qemu", type=Path, required=True)
    p.add_argument("--qemu-source", type=Path, required=True)
    p.add_argument("--qemu-contract", type=Path,
                   help="explicit new artifact identity JSON; the historical checkpoint remains the default")
    p.add_argument("--qemu-contract-sha256", help="exact SHA256 of --qemu-contract; required with that option")
    p.add_argument("--artifacts", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--diagnostics", action="store_true", help="record initcall_debug and model MMIO errors")
    p.set_defaults(func=run_guest)
    p = sub.add_parser("validate-log")
    p.add_argument("serial", type=Path)
    p.set_defaults(func=lambda a: print(json.dumps(validate_log(a.serial.read_text()), indent=2)))
    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"consumer rejected: {exc}\n")


if __name__ == "__main__":
    main()
