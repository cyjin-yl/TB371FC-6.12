#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive only shared-HWEN semantics from the exact retained runtime DT."""
from __future__ import annotations
import argparse
import copy
import importlib.util
import os
from pathlib import Path
import re
import struct
import time
from hwen_recipe_support import Runner, canonical_dir, identity, pin, read_json, require, save, stamp, utc

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SCHEMA = "tb371fc-native-hwen-dtb-v1"
OUTPUT_PARENTS = frozenset((Path("/work"), Path("/build-hwen-91bf")))
BASE_DTB = Path("/work/native-pgtable-diagnostic-cf805-01/inputs/gpucc-rpmh-cx-parent-cf805-01/board-model-geni-console-rpmh-cx-v1.dtb")
BASE_ID = {"bytes": 126965, "sha256": "e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1"}
DTC = Path("/work/r7-rpmh-clock-display-91bf-01/out/scripts/dtc/dtc")
DTC_ID = {"bytes": 176504, "sha256": "63b033837339521b3f680c1ab4805f35201f8c712a9ed61615c5816de13aa209"}
READER_REL = "scripts/research/build/qualify_dt_profiles.py"
READER_SHA = "ca71975e0b54efb4335aaa9af667941751ac20215cdbb6d60cec477ebbc48a26"
TLMM = "/soc@0/pinctrl@f100000"
PANEL = "/soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0"
PANEL_PINS = TLMM + "/display-active-state"
KTZ = ("/soc@0/geniqup@9c0000/i2c@994000/backlight@11",
       "/soc@0/geniqup@ac0000/i2c@a8c000/backlight@11")
GATE = "/regulator-backlight-hwen"
PINS = TLMM + "/backlight-hwen-default-state"
OUTPUT_NAME = "board-model-geni-console-rpmh-cx-hwen-v1.dtb"
PHASES = ("decompile-runtime-dtb", "compile-hwen-runtime-dtb")

def output_parent(work):
    require(work.is_absolute() and work.parent in OUTPUT_PARENTS
            and work.name.startswith("native-display-hwen-dt-"),
            "runtime DT output must be directly under /work or /build-hwen-91bf")
    return work.parent

def cells(raw):
    require(len(raw) % 4 == 0, "unaligned DT cells")
    return list(struct.unpack(">" + str(len(raw)//4) + "I", raw))

def packed(*values):
    return struct.pack(">" + str(len(values)) + "I", *values)

def strings(raw):
    require(not raw or raw.endswith(b"\0"), "unterminated DT string")
    return raw[:-1].decode("ascii").split("\0") if raw else []

def strlist(*values):
    return b"".join(v.encode("ascii") + b"\0" for v in values)

def phandles(nodes):
    result = {}
    for name, props in nodes.items():
        if "phandle" not in props:
            require("linux,phandle" not in props, "unpaired legacy phandle")
            continue
        value = cells(props["phandle"])
        require(len(value) == 1 and 0 < value[0] < 0xffffffff and value[0] not in result,
                "invalid or duplicate DT phandle")
        if "linux,phandle" in props:
            require(props["linux,phandle"] == props["phandle"], "legacy phandle differs")
        result[value[0]] = name
    return result

def layout(raw):
    require(len(raw) >= 40, "short FDT header")
    magic,total,off_struct,off_strings,off_mem,version,compat,boot,slen,ssize = struct.unpack_from(">10I",raw)
    require(magic == 0xd00dfeed and total == len(raw) and version == 17 and compat == 16,
            "unexpected exact runtime FDT format")
    require(off_mem >= 40 and off_mem % 8 == 0 and off_struct % 4 == 0 and off_struct >= 40
            and off_strings >= 40 and off_struct + ssize <= total and off_strings + slen <= total,
            "FDT block out of range")
    require(off_struct + ssize <= off_strings or off_strings + slen <= off_struct,
            "overlapping FDT blocks")
    offset, entries = off_mem, []
    limit = min(off_struct, off_strings)
    while True:
        require(offset + 16 <= limit, "unterminated/overlapping reservation map")
        address, size = struct.unpack_from(">QQ", raw, offset); offset += 16
        if address == size == 0:
            break
        require(size > 0 and address + size <= 1 << 64, "invalid reserved memory interval")
        entries.append([address, size])
    return {"version": version, "last_compatible_version": compat, "boot_cpuid_phys": boot,
            "memory_reservations": entries}

def base_contract(nodes):
    require(all(name in nodes for name in ("/", TLMM, PANEL, PANEL_PINS, *KTZ)),
            "runtime HWEN ancestry nodes absent")
    require(GATE not in nodes and PINS not in nodes, "HWEN nodes already present")
    ph = phandles(nodes)
    require(strings(nodes[TLMM]["compatible"]) == ["qcom,sm8250-pinctrl"]
            and cells(nodes[TLMM]["#gpio-cells"]) == [2] and "gpio-controller" in nodes[TLMM],
            "TLMM GPIO identity differs")
    require(strings(nodes[PANEL_PINS]["pins"]) == ["gpio33", "gpio54", "gpio77", "gpio78"]
            and cells(nodes[PANEL]["pinctrl-0"]) == cells(nodes[PANEL_PINS]["phandle"]),
            "old panel pin ownership differs")
    require("lenovo,tb371fc-tianma-nt36532" in strings(nodes[PANEL]["compatible"])
            and "lenovo,primary-backlight" in nodes[KTZ[0]]
            and "lenovo,primary-backlight" not in nodes[KTZ[1]]
            and cells(nodes[PANEL]["backlight"]) == cells(nodes[KTZ[0]]["phandle"]),
            "panel/primary backlight relationship differs")
    for node in KTZ:
        require(strings(nodes[node]["compatible"]) == ["lenovo,tb371fc-ktz8866"]
                and cells(nodes[node]["reg"]) == [0x11] and "hwen-supply" not in nodes[node],
                "old KTZ node differs")
    vddio = cells(nodes[PANEL]["vddio-supply"])
    require(len(vddio) == 1 and vddio[0] in ph
            and strings(nodes[ph[vddio[0]]]["regulator-name"]) == ["vreg_l14a_1p8"],
            "panel's separate vddio differs")
    return {"tlmm_phandle": cells(nodes[TLMM]["phandle"])[0],
            "panel_vddio": ph[vddio[0]], "old_phandles": ph}

def expected_nodes(before, gate_phandle, pins_phandle):
    info = base_contract(before)
    require(gate_phandle != pins_phandle and all(0 < x < 0xffffffff and x not in info["old_phandles"]
            for x in (gate_phandle, pins_phandle)), "new phandle collides with ancestor")
    result = copy.deepcopy(before)
    result[PANEL_PINS]["pins"] = strlist("gpio33", "gpio77", "gpio78")
    for node in KTZ:
        result[node]["hwen-supply"] = packed(gate_phandle)
    result[GATE] = {
        "compatible": strlist("regulator-fixed"), "regulator-name": strlist("tb371fc-backlight-hwen"),
        "pinctrl-names": strlist("default"), "pinctrl-0": packed(pins_phandle),
        "gpio": packed(info["tlmm_phandle"],54,0), "enable-active-high": b"",
        "regulator-boot-on": b"", "regulator-always-on": b"",
        "startup-delay-us": packed(150), "phandle": packed(gate_phandle),
    }
    result[PINS] = {
        "pins": strlist("gpio54"), "function": strlist("gpio"),
        "drive-strength": packed(2), "bias-pull-down": b"", "phandle": packed(pins_phandle),
    }
    return result

def active(nodes, name):
    parts = name.strip("/").split("/") if name != "/" else []
    ancestors = ["/"] + ["/" + "/".join(parts[:i]) for i in range(1,len(parts)+1)]
    return all(nodes[p].get("status", b"okay\0") in (b"okay\0",b"ok\0") for p in ancestors)

def gpio54_owners(nodes):
    ph = phandles(nodes)
    tlmm_ph = cells(nodes[TLMM]["phandle"])[0]
    direct, mux = set(), set()
    for name, props in nodes.items():
        if not active(nodes, name):
            continue
        if "gpio-hog" in props:
            parent = name.rsplit("/",1)[0] or "/"
            if parent == TLMM:
                values = cells(props.get("gpios",b""))
                require(len(values) % 2 == 0, "invalid TLMM gpio-hog")
                if any(values[i] == 54 for i in range(0,len(values),2)):
                    direct.add(name)
        for key, raw in props.items():
            if re.fullmatch(r"pinctrl-[0-9]+",key):
                for value in cells(raw):
                    require(value in ph, "unresolved pinctrl reference")
                    group = ph[value]
                    if any("gpio54" in strings(p.get("pins",b"")) for path,p in nodes.items()
                           if path == group or path.startswith(group + "/")):
                        mux.add(name)
            if "gpio-hog" in props or not (key in ("gpio","gpios") or key.endswith(("-gpio","-gpios"))):
                continue
            values,index = cells(raw),0
            while index < len(values):
                value = values[index]; index += 1
                if value == 0:
                    continue
                require(value in ph and "#gpio-cells" in nodes[ph[value]], "unresolved GPIO specifier")
                width = cells(nodes[ph[value]]["#gpio-cells"])
                require(len(width) == 1 and 0 < width[0] <= 16 and index+width[0] <= len(values),
                        "invalid GPIO specifier size")
                if value == tlmm_ph and values[index] == 54:
                    direct.add(name)
                index += width[0]
    require(direct == {GATE} and mux == {GATE}, "GPIO54 has another active owner")
    return {"direct_gpio_or_hog": sorted(direct), "active_pinctrl": sorted(mux)}

def compare(before, after, old_layout, new_layout):
    require(old_layout == new_layout, "FDT reservations/boot CPU/version changed")
    require(GATE in after and PINS in after and "phandle" in after[GATE] and "phandle" in after[PINS],
            "new HWEN node/phandle absent")
    gate,pins = cells(after[GATE]["phandle"]),cells(after[PINS]["phandle"])
    require(len(gate) == len(pins) == 1, "new phandle width differs")
    wanted = expected_nodes(before,gate[0],pins[0])
    require(set(after) == set(wanted), "DT node set changed beyond two HWEN nodes")
    for name,props in wanted.items():
        require(after[name] == props, "unapproved DT property difference: " + name)
    owners = gpio54_owners(after)
    return {"old_nodes_preserved": len(before), "new_nodes": [GATE,PINS],
            "changed_old_properties": {PANEL_PINS:["pins"],KTZ[0]:["hwen-supply"],KTZ[1]:["hwen-supply"]},
            "all_other_existing_properties_byte_identical": True,
            "old_phandles_byte_identical": True,"new_phandles": {"gate":gate[0],"pinctrl":pins[0]},
            "layout_preserved": old_layout,"gpio54_owners":owners,
            "boot_on":True,"always_on":True,"startup_delay_us":150,
            "panel_pins":["gpio33","gpio77","gpio78"],"panel_vddio":base_contract(before)["panel_vddio"],
            "vin_or_voltage_inferred":False,"last_consumer_detach_means_gpio_low":False}

def override_source(nodes):
    base_contract(nodes)
    # Path references preserve the existing anonymous DT's complete topology.
    return """
/ {
    hwen_gate_91bf: regulator-backlight-hwen {
        compatible = "regulator-fixed";
        regulator-name = "tb371fc-backlight-hwen";
        pinctrl-names = "default";
        pinctrl-0 = <&hwen_pins_91bf>;
        gpio = <&{/soc@0/pinctrl@f100000} 54 0>;
        enable-active-high;
        regulator-boot-on;
        regulator-always-on;
        startup-delay-us = <150>;
    };
};
&{/soc@0/pinctrl@f100000} {
    hwen_pins_91bf: backlight-hwen-default-state {
        pins = "gpio54";
        function = "gpio";
        drive-strength = <2>;
        bias-pull-down;
    };
};
&{/soc@0/pinctrl@f100000/display-active-state} {
    pins = "gpio33", "gpio77", "gpio78";
};
&{/soc@0/geniqup@9c0000/i2c@994000/backlight@11} {
    hwen-supply = <&hwen_gate_91bf>;
};
&{/soc@0/geniqup@ac0000/i2c@a8c000/backlight@11} {
    hwen-supply = <&hwen_gate_91bf>;
};
"""

def load_reader(repo):
    path = repo / READER_REL
    pin(path,READER_SHA)
    spec = importlib.util.spec_from_file_location("hwen_runtime_fdt_reader",path)
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    pin(path,READER_SHA)
    return module

class DTRunner(Runner):
    def checkpoint(self):
        save(self.work / "dt-result.json", self.record)

def derive(args):
    repo,base,dtc,work = args.repo,args.base_dtb,args.dtc,args.work
    canonical_dir(repo);canonical_dir(output_parent(work))
    require(repo == REPO and base == BASE_DTB and dtc == DTC, "exact runtime DT and dtc inputs required")
    require(all(p.resolve(strict=True) == p for p in (base,dtc)), "canonical DT/tool paths required")
    require(not os.path.lexists(work), "fresh separate runtime DT output required")
    os.umask(0o077)
    work.mkdir(mode=0o700)
    record={"schema":SCHEMA,"complete":False,"passed":False,"started_utc":utc(),
            "commands":[],"guest_executed":False,"physical_hardware_tested":False,
            "kernel_or_media_built":False,"old_runtime_dtb_modified":False}
    started=time.monotonic();runner=DTRunner(work,record);runner.install()
    try:
        source_inputs={
          str(base):{"identity":pin(base,BASE_ID),"stat":stamp(base)},
          str(dtc):{"identity":pin(dtc,DTC_ID),"stat":stamp(dtc)},
          str(repo/READER_REL):{"identity":pin(repo/READER_REL,READER_SHA),"stat":stamp(repo/READER_REL)},
          str(Path(__file__)):{"identity":identity(Path(__file__)),"stat":stamp(Path(__file__))},
          str(HERE/"hwen_recipe_support.py"):{"identity":identity(HERE/"hwen_recipe_support.py"),
                                            "stat":stamp(HERE/"hwen_recipe_support.py")},
        }
        record["inputs"]=source_inputs;record["base_dtb"]={"path":str(base),**BASE_ID}
        record["recipe"]=identity(Path(__file__));record["support_recipe"]=identity(HERE/"hwen_recipe_support.py")
        reader=load_reader(repo)
        before=reader.read_fdt(base);old_layout=layout(base.read_bytes());base_contract(before)
        decompiled=work/"base.decompiled.dts"
        runner.run("decompile-runtime-dtb",[dtc,"-I","dtb","-O","dts","-o",decompiled,base],
                   timeout=120,limit=1024**2)
        addition=override_source(before)
        generated=work/"runtime-hwen.dts"
        with generated.open("xb") as stream:
            stream.write(decompiled.read_bytes());stream.write(addition.encode())
        result=work/OUTPUT_NAME
        runner.run("compile-hwen-runtime-dtb",
                   [dtc,"-I","dts","-O","dtb","-V",str(old_layout["version"]),
                    "-b",str(old_layout["boot_cpuid_phys"]),"-o",result,generated],
                   timeout=120,limit=1024**2)
        after=reader.read_fdt(result);new_layout=layout(result.read_bytes())
        record["contract"]=compare(before,after,old_layout,new_layout)
        record["generated_dts"]=identity(generated)
        record["dtb"]={"path":str(result),**identity(result),"stat":stamp(result)}
        for name,wanted in source_inputs.items():
            require(stamp(Path(name))==wanted["stat"] and identity(Path(name))==wanted["identity"],
                    "DT input changed: "+name)
        record["inputs_unchanged"]=True
        require([r["name"] for r in record["commands"]]==list(PHASES)
                and all(r["child_started"] is True and r["child_reaped"] is True
                        and type(r["exit_code"]) is int and r["exit_code"]==0 and "error" not in r
                        for r in record["commands"]), "DT child not successfully reaped")
        runner.check();record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
        raise
    finally:
        record["finished_utc"]=utc();record["elapsed_seconds"]=time.monotonic()-started
        record["cancelled_signal"]=runner.cancelled;runner.close()
        save(work/"dt-result.json",record)
    return record

def qualify_runtime_dtb(repo,work,receipt_sha):
    canonical_dir(repo);canonical_dir(work)
    pin(work/"dt-result.json",receipt_sha)
    record=read_json(work/"dt-result.json")
    require(record.get("schema")==SCHEMA and record.get("passed") is True and record.get("complete") is True
            and record.get("inputs_unchanged") is True and record.get("base_dtb")=={"path":str(BASE_DTB),**BASE_ID},
            "completed dedicated runtime HWEN DT receipt required")
    require(all(record.get(k) is False for k in ("guest_executed","physical_hardware_tested",
                "kernel_or_media_built","old_runtime_dtb_modified")), "unsupported DT claim")
    pin(Path(__file__),record["recipe"]);pin(HERE/"hwen_recipe_support.py",record["support_recipe"])
    pin(BASE_DTB,BASE_ID)
    result=work/OUTPUT_NAME
    require(record["dtb"]["path"]==str(result), "foreign DT output path")
    pin(result,{k:record["dtb"][k] for k in ("bytes","sha256")})
    reader=load_reader(repo)
    actual=compare(reader.read_fdt(BASE_DTB),reader.read_fdt(result),
                   layout(BASE_DTB.read_bytes()),layout(result.read_bytes()))
    require(actual==record["contract"], "runtime DT receipt contract differs from bytes")
    require([r.get("name") for r in record["commands"]]==list(PHASES)
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                    and type(r.get("exit_code")) is int and r["exit_code"]==0 and "error" not in r
                    for r in record["commands"]), "DT phases not complete")
    return record,result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=REPO)
    parser.add_argument("--base-dtb",type=Path,default=BASE_DTB)
    parser.add_argument("--dtc",type=Path,default=DTC)
    parser.add_argument("--work",type=Path,required=True)
    derive(parser.parse_args())
if __name__=="__main__":
    main()
