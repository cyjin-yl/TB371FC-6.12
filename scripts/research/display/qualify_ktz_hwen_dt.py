#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the new diagnostic DT using read-only retained inputs and audit HWEN.

This does not replace the runtime board-model DT, build modules, or start a VM.
"""
from __future__ import annotations
import argparse
import datetime
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
from prepare_ktz_hwen import BASE_INPUTS, DTS_NAME, DTS_SHA, OUTPUTS, REPO, identity

def audit(nodes, strings):
    def cells(raw):
        return list(struct.unpack(">" + str(len(raw) // 4) + "I", raw))
    phandles = {cells(p["phandle"])[0]: name for name, p in nodes.items() if "phandle" in p}
    ktz = [n for n, p in nodes.items() if
           "lenovo,tb371fc-ktz8866" in strings(p.get("compatible", b""))]
    if len(ktz) != 2:
        raise ValueError("expected two KTZ consumers")
    refs = [cells(nodes[n]["hwen-supply"]) for n in ktz]
    if len(refs[0]) != 1 or refs[0] != refs[1]:
        raise ValueError("HWEN provider is not shared")
    gate = phandles[refs[0][0]]
    props = nodes[gate]
    gpio = cells(props["gpio"])
    if (len(gpio) != 3 or gpio[1:] != [54, 0] or
            "gpio-controller" not in nodes[phandles[gpio[0]]]):
        raise ValueError("wrong HWEN GPIO")
    if (strings(props["compatible"]) != ["regulator-fixed"] or
            cells(props["startup-delay-us"]) != [150] or
            any(k not in props for k in ("regulator-boot-on", "regulator-always-on",
                                        "enable-active-high"))):
        raise ValueError("startup/continuous-high handoff policy differs")
    if any(k in props for k in ("vin-supply", "regulator-min-microvolt",
                               "regulator-max-microvolt")):
        raise ValueError("unproven VIN or voltage assignment")
    gp = phandles[cells(props["pinctrl-0"])[0]]
    if (strings(nodes[gp]["pins"]) != ["gpio54"] or
            "output-low" in nodes[gp] or "output-high" in nodes[gp]):
        raise ValueError("provider pinctrl must leave output level to regulator")
    panels = [n for n, p in nodes.items() if
              "lenovo,tb371fc-tianma-nt36532" in strings(p.get("compatible", b""))]
    if len(panels) != 1:
        raise ValueError("panel identity differs")
    panel = panels[0]
    panel_state = phandles[cells(nodes[panel]["pinctrl-0"])[0]]
    if strings(nodes[panel_state]["pins"]) != ["gpio33", "gpio77", "gpio78"]:
        raise ValueError("panel retains HWEN or lost another pin")
    primary = [n for n in ktz if "lenovo,primary-backlight" in nodes[n]]
    if len(primary) != 1 or phandles[cells(nodes[panel]["backlight"])[0]] != primary[0]:
        raise ValueError("panel backlight relationship differs")
    vddio = phandles[cells(nodes[panel]["vddio-supply"])[0]]
    if strings(nodes[vddio]["regulator-name"]) != ["vreg_l14a_1p8"]:
        raise ValueError("panel vddio changed")
    def active(name):
        parts = name.strip("/").split("/")
        ancestors = ["/"] + ["/" + "/".join(parts[:i])
                            for i in range(1, len(parts) + 1)] if name != "/" else ["/"]
        return all(nodes[a].get("status", b"okay\0") in (b"okay\0", b"ok\0")
                   for a in ancestors)
    owners = set()
    for name, p in nodes.items():
        if not active(name):
            continue
        for key, raw in p.items():
            if re.fullmatch(r"pinctrl-[0-9]+", key):
                for ph in cells(raw):
                    group = phandles[ph]
                    if "gpio54" in strings(nodes[group].get("pins", b"")):
                        owners.add(name)
    if owners != {gate}:
        raise ValueError("GPIO54 active pinctrl ownership is not exclusive")
    return {"ktz_nodes": ktz, "shared_gate": gate,
            "gpio54_pinctrl_owners": sorted(owners), "panel": panel,
            "panel_gpio_pins": strings(nodes[panel_state]["pins"]),
            "panel_vddio": vddio, "startup_delay_us": 150,
            "boot_on": True, "always_on": True, "vin_or_voltage_inferred": False,
            "last_consumer_detach_means_gpio_low": False}

def qualify(repo, source, build, delta, output, cpp):
    for p in (repo, source, build, delta, output.parent):
        if p.resolve(strict=True) != p:
            raise ValueError("canonical paths required")
    if output.exists() or output.is_relative_to(source) or output.is_relative_to(build):
        raise ValueError("new separate output required")
    before = {rel: identity(source / rel)[0] for rel in BASE_INPUTS}
    if before != BASE_INPUTS:
        raise ValueError("retained source differs")
    for rel, expected in OUTPUTS.items():
        if identity(delta / rel)[0] != expected:
            raise ValueError("prepared replacement differs: " + rel)
    dts = delta / "arch/arm64/boot/dts/qcom" / DTS_NAME
    if identity(dts)[0]["sha256"] != DTS_SHA:
        raise ValueError("prepared DT differs")
    output.mkdir()
    record = {"schema": "tb371fc-ktz-hwen-dt-qualification-v1",
              "passed": False, "commands": [], "source_inputs": before,
              "dt_source": identity(dts)[0], "guest_started": False,
              "physical_hardware_tested": False, "full_kernel_or_modules_built": False,
              "runtime_board_model_dtb_replaced": False, "media_constructed": False}
    def run(name, argv):
        log = output / (name + ".log")
        with log.open("x") as stream:
            p = subprocess.run([str(x) for x in argv], stdout=stream,
                               stderr=subprocess.STDOUT, timeout=60, check=False)
        record["commands"].append({"name": name, "argv": [str(x) for x in argv],
                                   "exit_code": p.returncode,
                                   "log": {"path": str(log), **identity(log)[0]}})
        if p.returncode:
            raise RuntimeError(name + " failed; see " + str(log))
    try:
        pp = output / "hwen.preprocessed.dts"
        run("preprocess", [cpp, "-E", "-nostdinc", "-undef", "-D__DTS__",
                          "-x", "assembler-with-cpp",
                          "-I" + str(source / "scripts/dtc/include-prefixes"),
                          "-I" + str(source / "arch/arm64/boot/dts/qcom"),
                          "-I" + str(source / "include"), "-o", pp, dts])
        dtb = output / DTS_NAME.replace(".dts", ".dtb")
        run("dtc", [build / "scripts/dtc/dtc", "-I", "dts", "-O", "dtb", "-b", "0",
                    "-i", source / "scripts/dtc/include-prefixes",
                    "-i", source / "arch/arm64/boot/dts/qcom", "-o", dtb, pp])
        spec = importlib.util.spec_from_file_location(
            "retained_dt_reader", repo / "scripts/research/build/qualify_dt_profiles.py")
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        record["contract"] = audit(reader.read_fdt(dtb), reader.strings)
        record["dtb"] = identity(dtb)[0]
        record["passed"] = True
    finally:
        record["source_inputs_unchanged"] = before == {
            rel: identity(source / rel)[0] for rel in BASE_INPUTS}
        record["passed"] &= record["source_inputs_unchanged"]
        record["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (output / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    return record

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=REPO)
    p.add_argument("--kernel-source", type=Path, required=True)
    p.add_argument("--kernel-build", type=Path, required=True)
    p.add_argument("--source-delta", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cpp", default="clang")
    a = p.parse_args()
    print(json.dumps(qualify(a.repo.absolute(), a.kernel_source.absolute(),
                            a.kernel_build.absolute(), a.source_delta.absolute(),
                            a.output.absolute(), a.cpp), indent=2))
