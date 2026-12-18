#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned native-MDSS protocol/input fixtures; no module, guest, PM or AF_ALG runs.

The signed-looking cohort and sysfs records below are authored test data.
The production readers, DAG/header checks, parsers and retention functions run
on those owned bytes. They do not establish CMS or Linux runtime qualification.
"""
import copy
import gzip
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_msm_bundle as msm
import test_cpufreq_qce_hash_bundle as hash22
import test_usb_consumer as usb
import test_native_qce_bwmon_consumer as native

PROFILE = "usb-qce-hash-bwmon-msm28-v1"
MARKER = "TB371FC_NATIVE_MDSS_V1 "
# Independent fixture declarations from fixed Linux 6.12.114, not generated
# by enumerating the production provider table.
PROVIDERS = (
    ("rpmhpd", "/soc@0/rsc@18200000/power-controller", "qcom-rpmhpd", None,
     "18200000.rsc/18200000.rsc:power-controller"),
    ("dispcc", "/soc@0/clock-controller@af00000", "disp_cc-sm8250", None,
     "af00000.clock-controller"),
    ("mdss", "/soc@0/display-subsystem@ae00000", "msm-mdss", "msm",
     "ae00000.display-subsystem"),
)
REQUIRED = {
    "CONFIG_SM_DISPCC_8250": "y", "CONFIG_QCOM_RPMHPD": "y",
    "CONFIG_DRM_MSM": "m", "CONFIG_DRM_MSM_MDSS": "y",
    "CONFIG_PM": "y", "CONFIG_PM_GENERIC_DOMAINS": "y",
}
BUILTIN = ("drivers/clk/qcom/dispcc-sm8250.ko", "drivers/pmdomain/qcom/rpmhpd.ko")
GLOBALS = (
    "qcom-sm8250-dispcc.enabled-reference=on",
    "qcom-sm8250-dispcc.lucid-status-reference=on",
    "qcom-mdss-gdsc.enabled-reference=on",
    "qcom-sm8250-mdss-ubwc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.boot-handoff-awake=on",
    "qcom-sm8250-dp-host.enabled-reference=on",
)


def input_fixture(root, probe_raw=None):
    """Format-only MSM28 input; also supplies explicit compile-only plan headers."""
    record, _ = msm.fixture(root)
    keys = tuple(key.encode("ascii") + b"=" for key in REQUIRED)
    disabled = {("# " + key + " is not set").encode("ascii") for key in REQUIRED}
    lines = (root / "config").read_bytes().splitlines()
    raw = b"\n".join(line for line in lines
                      if not line.startswith(keys) and line not in disabled) + b"\n"
    raw += "".join(key + "=" + value + "\n" for key, value in REQUIRED.items()).encode("ascii")
    msm.replace_config(root, record, raw)
    inventory = (root / "modules.builtin").read_bytes().splitlines()
    inventory = [line for line in inventory
                 if line.decode("ascii").removeprefix("kernel/") not in BUILTIN]
    msm.replace_builtin(root, record, b"\n".join(inventory) + b"\n" +
                        "".join(name + "\n" for name in BUILTIN).encode("ascii"))
    pin = hash22.save_record(root, record)
    usb_plan = consumer.usb_module_plan(record, native_qce_bwmon=True, native_mdss=True)
    native_plan = consumer.native_qbw_plan(record, usb_plan, native_mdss=True)
    whole = consumer.msm_module_plan(record)
    plan = consumer.native_mdss_plan(record, usb_plan, native_plan)
    probe = consumer.native_qbw_elf(native.dummy_elf() if probe_raw is None else probe_raw)
    return record, pin, usb_plan, native_plan, whole, plan, probe


def compile_headers(record, pin, usb_plan, native_plan, whole, plan, probe):
    """Returned bytes exercise real header generation, never a runtime receipt."""
    return {
        "usb-module-plan.h": consumer.usb_module_header(
            usb_plan, pin, native_qce_bwmon=True, native_mdss=True),
        "native-qce-bwmon-plan.h": consumer.native_qbw_header(
            native_plan, usb_plan, pin, probe, native_mdss=True),
        "native-mdss-plan.h": consumer.native_mdss_header(
            plan, whole, usb_plan, native_plan, pin, probe),
    }


def serial_fixture(usb_plan, native_plan, whole, plan, pin, probe):
    # Reuse the existing authored USB and independent AF_ALG record formats.
    # Only the explicitly new cohort identity differs; no new success parser.
    rows = native.serial_fixture(usb_plan, native_plan, pin, probe).replace(
        b"module_profile=usb-qce-hash-bwmon23-v1",
        b"module_profile=usb-qce-hash-bwmon-msm28-v1").decode("ascii").splitlines()
    def emit(kind, **values):
        rows.append(MARKER + "record=" + kind + " " +
                    " ".join(key + "=" + str(value) for key, value in values.items()))
    emit("configuration", manifest_sha256=pin, plan_sha256=plan["sha256"],
         root_plan_sha256=whole["sha256"], module_count=len(plan["modules"]), authored_boot_handoff=1)
    for index, row in enumerate(plan["modules"]):
        emit("module", index=index, name=row["name"], filename=row["filename"],
             sha256=row["identity"]["sha256"], open_rc=0, load_rc=0, close_rc=0)
    for index, (role, node, driver, module, path) in enumerate(PROVIDERS):
        emit("provider", index=index, role=role, rc=1, owner_rc=1 if module else -2)
        for key, value in (
            ("path", "/sys/devices/platform/soc@0/" + path),
            ("node", "/sys/firmware/devicetree/base" + node),
            ("driver", "/sys/bus/platform/drivers/" + driver),
            ("module", "/sys/module/" + module if module else "builtin")):
            emit("identity", role=role, key=key, value=value)
    emit("window", started_ns=300, completed_ns=400, attempts=1)
    emit("power_read", phase="before", control_rc=5, status_rc=10, control="auto", status="suspended")
    emit("power_write", phase="request", attempted=1, target="on", open_rc=0, write_rc=3, close_rc=0)
    emit("power_read", phase="requested", control_rc=3, status_rc=7, control="on", status="active")
    emit("power_write", phase="restore", attempted=1, target="auto", open_rc=0, write_rc=5, close_rc=0)
    # An auto restore is permitted to remain active; do not invent suspension.
    emit("power_read", phase="restored", control_rc=5, status_rc=7, control="auto", status="active")
    emit("result", module_count=len(plan["modules"]), providers=3)
    return ("\n".join(rows) + "\n").encode("ascii")


def edit_record(raw, kind, matches=None, **changes):
    """Change one MDSS fixture row; do not reinterpret unrelated domains."""
    rows = raw.decode("ascii").split("\n")
    hits = 0
    for index, line in enumerate(rows):
        if not line.startswith(MARKER):
            continue
        values = dict(token.split("=", 1) for token in line[len(MARKER):].split(" "))
        if values["record"] != kind or any(values.get(key) != str(value)
                                           for key, value in (matches or {}).items()):
            continue
        values.update({key: str(value) for key, value in changes.items()})
        rows[index] = MARKER + " ".join(key + "=" + value for key, value in values.items())
        hits += 1
    if hits != 1:
        raise AssertionError("fixture edit must identify exactly one MDSS row")
    return "\n".join(rows).encode("ascii")


def no_pm(raw, *, unreadable_original=False):
    phases = ("requested", "restored") if unreadable_original else ("before", "requested", "restored")
    for phase in phases:
        raw = edit_record(raw, "power_read", {"phase": phase},
                          control_rc=-125, status_rc=-125, control="unavailable", status="unavailable")
    if unreadable_original:
        raw = edit_record(raw, "power_read", {"phase": "before"},
                          control_rc=-2, control="unavailable")
    for phase, target in (("request", "on"), ("restore", "unavailable")):
        raw = edit_record(raw, "power_write", {"phase": phase}, attempted=0, target=target,
                          open_rc=-125, write_rc=-125, close_rc=-125)
    return raw


def dt_fixture():
    nodes = {"/": {}, "/soc@0": {}, "/soc@0/rsc@18200000": {}}
    rpmh = "/soc@0/rsc@18200000/power-controller"
    dispcc = "/soc@0/clock-controller@af00000"
    mdss = "/soc@0/display-subsystem@ae00000"
    nodes[rpmh] = {"compatible": b"qcom,sm8250-rpmhpd\0",
                   "phandle": struct.pack(">I", 71), "#power-domain-cells": struct.pack(">I", 1)}
    nodes[rpmh + "/opp-table"] = {}
    nodes[rpmh + "/opp-table/opp3"] = {"phandle": struct.pack(">I", 83)}
    nodes[dispcc] = {"compatible": b"qcom,sm8250-dispcc\0", "reg": struct.pack(">4I", 0, 0xaf00000, 0, 0x10000),
                     "#clock-cells": struct.pack(">I", 1),
                     "phandle": struct.pack(">I", 95), "#power-domain-cells": struct.pack(">I", 1),
                     "power-domains": struct.pack(">II", 71, 6), "required-opps": struct.pack(">I", 83)}
    nodes[mdss] = {"compatible": b"qcom,sm8250-mdss\0", "reg": struct.pack(">4I", 0, 0xae00000, 0, 0x1000),
                   "phandle": struct.pack(">I", 101), "#interrupt-cells": struct.pack(">I", 1),
                   "interrupt-controller": b"", "#address-cells": struct.pack(">I", 2),
                   "#size-cells": struct.pack(">I", 2), "ranges": b"",
                   "power-domains": struct.pack(">II", 95, 0), "reg-names": b"mdss\0",
                   "clock-names": b"iface\0bus\0nrt_bus\0core\0",
                   "interconnect-names": b"mdp0-mem\0mdp1-mem\0", "interrupts": struct.pack(">III", 0, 83, 4)}
    # Independent fixed sm8250.dtsi resource declaration. The DPH1 model
    # maps only the first two windows; this fixture does not execute it.
    nodes[mdss + "/displayport-controller@ae90000"] = {
        "compatible": b"qcom,sm8250-dp\0qcom,sm8350-dp\0",
        "reg": struct.pack(">20I", 0, 0xae90000, 0, 0x200,
                           0, 0xae90200, 0, 0x200, 0, 0xae90400, 0, 0x600,
                           0, 0xae91000, 0, 0x400, 0, 0xae91400, 0, 0x400),
        "interrupt-parent": struct.pack(">I", 101), "interrupts": struct.pack(">I", 12),
        "clocks": struct.pack(">10I", 95, 0, 95, 12, 95, 18, 95, 21, 95, 26),
        "clock-names": b"core_iface\0core_aux\0ctrl_link\0ctrl_link_iface\0stream_pixel\0",
        "power-domains": struct.pack(">II", 71, 6)}
    return nodes, lambda raw: [value.decode("ascii") for value in raw.split(b"\0") if value]


def command_options():
    return dict(profile=consumer.CPUFREQ_PROFILE, pdc_trace=Path("/private/trace"),
                tsens_configuration={"provenance": "synthetic", "version_word": 0x20030000,
                                     "temperature_millicelsius": 25000, "boot_enable_mask": 0xffff},
                ufs_disk=Path("/private/ufs"), usb_reference=True, usb_model_input=Path("/private/seed"),
                native_qce_bwmon=True, native_qce_smmu_sid=native.SID)


class NativeMdssTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "icc-bundle"; self.bundle.mkdir()
        (self.record, self.pin, self.usb, self.native, self.whole,
         self.plan, self.probe) = input_fixture(self.bundle)
        self.raw = serial_fixture(self.usb, self.native, self.whole, self.plan, self.pin, self.probe)

    def parse(self, raw=None, *, plan=None, whole=None):
        return consumer.validate_native_mdss_log(
            self.raw if raw is None else raw, self.plan if plan is None else plan,
            self.whole if whole is None else whole, self.usb, self.native, self.pin, self.probe)

    def headers(self):
        return compile_headers(self.record, self.pin, self.usb, self.native, self.whole, self.plan, self.probe)

    def test_mode_is_explicit_and_old_cohorts_remain_closed(self):
        self.assertIsNone(consumer.native_mdss_configuration(
            False, consumer.PROFILE, native_qce_bwmon=False))
        for options in ({}, {"usb_reference": True}, {"qce_hash_inputs": True}, {"bwmon_inputs": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.read_cpufreq_bundle(self.bundle, self.pin, **options)
        old = self.root / "native23"; old.mkdir()
        record, pin, usb_plan, plan, probe = native.input_fixture(old)
        self.assertEqual(consumer.native_qbw_plan(record, usb_plan), plan)
        self.assertTrue(consumer.native_qbw_header(plan, usb_plan, pin, probe).startswith(
            b"/* Actual same-build BWMON23 DAG; this header is not a runtime observation. */"))
        self.assertEqual(native.config()["module_count"], 23)
        self.assertEqual(consumer.usb_reference_configuration(
            True, consumer.CPUFREQ_PROFILE)["module_cohort_count"], 21)
        with self.assertRaises(ValueError):
            consumer.native_qbw_plan(self.record, self.usb)
        for enabled, prerequisite, profile in ((1, True, consumer.CPUFREQ_PROFILE),
                (True, 1, consumer.CPUFREQ_PROFILE), (True, False, consumer.CPUFREQ_PROFILE),
                (True, True, consumer.PROFILE)):
            with self.subTest(enabled=enabled, prerequisite=prerequisite), self.assertRaises(ValueError):
                consumer.native_mdss_configuration(enabled, profile, native_qce_bwmon=prerequisite)

    def test_build_run_contract_cannot_downgrade_or_change_handoff(self):
        config = consumer.native_mdss_configuration(True, consumer.CPUFREQ_PROFILE, native_qce_bwmon=True)
        self.assertEqual(config["software_globals"], list(GLOBALS))
        self.assertTrue(config["authored_boot_handoff_awake"])
        self.assertFalse(config["physical_handoff_measured"])
        build = {"native_mdss_configuration": config, "native_mdss_plan": self.plan,
                 "native_mdss_header": {}, "native_mdss_kernel": {}, "native_mdss_dt": {}}
        self.assertEqual(consumer.bind_native_mdss(
            True, consumer.CPUFREQ_PROFILE, build, native_qce_bwmon=True), config)
        for enabled, candidate in (
            (False, build), (True, {k: v for k, v in build.items() if k != "native_mdss_dt"}),
            (True, dict(build, native_mdss_configuration=dict(config, authored_boot_handoff_awake=1))),
            (True, dict(build, native_mdss_configuration=dict(config, physical_handoff_measured=True)))):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                consumer.bind_native_mdss(enabled, consumer.CPUFREQ_PROFILE, candidate, native_qce_bwmon=True)
        with self.assertRaises(ValueError):
            consumer.native_qbw_configuration(False, consumer.PROFILE, usb=False, ufs=False,
                                              model_inputs=False, native_mdss=True)

    def test_msm_plan_appends_actual_dependencies_without_reloading_shared_drm(self):
        previous = [row["name"] for row in self.usb["modules"] + self.native["modules"]]
        names = previous[:]
        self.assertEqual(self.plan["previous_modules"], previous)
        self.assertIn("drm", previous)
        for row in self.plan["modules"]:
            self.assertNotIn(row["name"], previous)
            self.assertLessEqual(set(row["depends"]), set(names))
            self.assertEqual(row["dependency_mask"], sum(1 << names.index(dep) for dep in row["depends"]))
            names.append(row["name"])
        self.assertEqual(names[-1], "msm")
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn("tb371fc_ktz8866", names)
        self.assertEqual(self.plan["required_mask"],
                         sum(1 << names.index(row["name"]) for row in self.whole["modules"]))
        self.assertLessEqual(len(names), 28)
        headers = self.headers()
        self.assertIn(self.whole["sha256"].encode("ascii"), headers["native-mdss-plan.h"])
        for value in (0, True):
            changed = copy.deepcopy(self.plan); changed["required_mask"] = value
            changed["sha256"] = consumer.sha(json.dumps(
                {k: v for k, v in changed.items() if k != "sha256"},
                sort_keys=True, separators=(",", ":")).encode("ascii"))
            with self.subTest(mask=value), self.assertRaises(ValueError):
                self.parse(plan=changed)
        for deps in (["msm"], ["missing"], ["drm", "drm"], ["tb371fc_ktz8866"]):
            changed = copy.deepcopy(self.record)
            next(row for row in changed["modules"] if row["name"] == "msm")["depends"] = deps
            msm.sync_selected_rows(changed)
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                usb_plan = consumer.usb_module_plan(changed, native_qce_bwmon=True, native_mdss=True)
                native_plan = consumer.native_qbw_plan(changed, usb_plan, native_mdss=True)
                consumer.native_mdss_plan(changed, usb_plan, native_plan)

    def test_builtin_and_modular_identities_are_read_from_retained_files(self):
        _, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, msm_inputs=True)
        observed = consumer.check_native_mdss_kernel(raw)
        self.assertEqual(observed["required"], REQUIRED)
        self.assertEqual(observed["builtin_paths"], list(BUILTIN))
        self.assertFalse(observed["mmcx_hardware_state_observed"])
        for changed in (
            dict(raw, config=raw["config"].replace(b"CONFIG_SM_DISPCC_8250=y", b"CONFIG_SM_DISPCC_8250=m")),
            dict(raw, config=raw["config"].replace(b"CONFIG_QCOM_RPMHPD=y", b"# CONFIG_QCOM_RPMHPD is not set")),
            dict(raw, config=raw["config"].replace(b"CONFIG_DRM_MSM=m", b"CONFIG_DRM_MSM=y")),
            dict(raw, **{"modules.builtin": raw["modules.builtin"].replace(BUILTIN[0].encode(), b"not-dispcc.ko")}),
            dict(raw, **{"modules.builtin": raw["modules.builtin"] + BUILTIN[1].encode() + b"\n"})):
            with self.subTest(kind=list(changed)), self.assertRaises(ValueError):
                consumer.check_native_mdss_kernel(changed)

    def test_dt_requires_real_mmcx_parent_opp_and_mdss_resources(self):
        nodes, strings = dt_fixture()
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, strings)):
            result = consumer.check_native_mdss_dtb(Path("authored-dtb"))
        self.assertEqual(result["power_domain_chain"], [
            {"consumer": "/soc@0/clock-controller@af00000",
             "provider": "/soc@0/rsc@18200000/power-controller", "id": 6},
            {"consumer": "/soc@0/display-subsystem@ae00000",
             "provider": "/soc@0/clock-controller@af00000", "id": 0}])
        self.assertFalse(result["hardware_properties_modified"])
        self.assertFalse(result["mmcx_hardware_state_observed"])
        for node, key, value in (
            ("/soc@0/clock-controller@af00000", "power-domains", b""),
            ("/soc@0/clock-controller@af00000", "power-domains", struct.pack(">II", 71, 5)),
            ("/soc@0/clock-controller@af00000", "required-opps", struct.pack(">I", 84)),
            ("/soc@0/rsc@18200000", "status", b"disabled\0"),
            ("/soc@0/display-subsystem@ae00000", "power-domains", struct.pack(">II", 71, 6)),
            ("/soc@0/display-subsystem@ae00000", "clock-names", b"iface\0core\0"),
            ("/soc@0/display-subsystem@ae00000", "interrupts", struct.pack(">III", 0, 84, 4))):
            changed = copy.deepcopy(nodes); changed[node][key] = value
            with self.subTest(node=node, key=key), mock.patch.object(
                    consumer, "read_dtb", return_value=(changed, strings)), self.assertRaises(ValueError):
                consumer.check_native_mdss_dtb(Path("authored-dtb"))

    def owned_build(self):
        """Real owned files and production payload/capture functions, inert ELFs."""
        bundle, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, msm_inputs=True)
        bundle.update(usb_module_plan=self.usb, native_qce_bwmon_plan=self.native, native_mdss_plan=self.plan)
        original = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        modules = {name: raw["modules/" + name] for name in consumer.MSM_MODULES}
        init = native.dummy_elf()
        archive = consumer.replace_native_qbw_payloads(
            original, init, modules, native.dummy_elf(), native_mdss=True)
        for name, value in {
            "Image": raw["Image"], "init": init, "initramfs.cpio.gz": gzip.compress(archive, mtime=0),
            consumer.NATIVE_QBW_PROBE: native.dummy_elf(), **self.headers(),
        }.items():
            (self.root / name).write_bytes(value)
        config = consumer.native_mdss_configuration(True, consumer.CPUFREQ_PROFILE, native_qce_bwmon=True)
        build = {
            "icc_kernel_bundle": bundle, "usb_module_plan": self.usb,
            "usb_module_header": consumer.identity(self.root / "usb-module-plan.h"),
            "native_qce_bwmon_plan": self.native, "native_qce_bwmon_probe": self.probe,
            "native_qce_bwmon_header": consumer.identity(self.root / "native-qce-bwmon-plan.h"),
            "native_qce_bwmon_sources": consumer.native_qbw_sources(),
            "native_mdss_configuration": config, "native_mdss_plan": self.plan,
            "native_mdss_header": consumer.identity(self.root / "native-mdss-plan.h"),
            "native_mdss_kernel": consumer.check_native_mdss_kernel(raw),
            "artifacts": {"init": consumer.identity(self.root / "init")},
        }
        (self.root / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")
        return build, raw

    def test_archive_and_compiled_header_bind_all28_same_build_modules(self):
        build, raw = self.owned_build()
        bundle, observed = consumer.check_native_qbw_payloads(
            self.root, build, self.pin, native_mdss=True)
        self.assertEqual(raw, observed)
        self.assertEqual(bundle["native_mdss_plan"], self.plan)
        entries = consumer.parse_newc(gzip.decompress((self.root / "initramfs.cpio.gz").read_bytes()))
        self.assertEqual({name for name, _, _ in entries if name.endswith(".ko")},
                         {"lib/modules/" + name for name in consumer.MSM_MODULES})
        self.assertEqual(len([name for name, _, _ in entries if name.endswith(".ko")]), 28)
        self.assertEqual([fields[1] for name, fields, _ in entries if name == consumer.NATIVE_QBW_PROBE],
                         [0o100755])
        with self.assertRaises(ValueError):
            consumer.check_native_qbw_payloads(self.root, build, self.pin)
        header = self.root / "native-mdss-plan.h"; old = header.read_bytes()
        header.write_bytes(old + b"/* changed */\n")
        with self.assertRaises(ValueError):
            consumer.check_native_qbw_payloads(self.root, build, self.pin, native_mdss=True)
        header.write_bytes(old)
        module = self.bundle / "modules/msm.ko"; module.write_bytes(module.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            consumer.check_native_qbw_payloads(self.root, build, self.pin, native_mdss=True)

    def test_command_adds_exact_seven_globals_and_only_dispcc_blacklist_removal(self):
        old = consumer.command(Path("/qemu"), Path("/inputs"), **command_options())
        new = consumer.command(Path("/qemu"), Path("/inputs"), **command_options(), native_mdss=True)
        restored = new[:]
        for value in GLOBALS:
            at = restored.index(value)
            self.assertEqual(restored[at-1], "-global")
            del restored[at-1:at+1]
        at = old.index("-append") + 1
        self.assertEqual(restored[at], old[at].replace("disp_cc_sm8250_driver_init,", "", 1))
        restored[at] = old[at]
        self.assertEqual(restored, old)
        self.assertEqual(new[new.index("-machine")+1], old[old.index("-machine")+1])
        self.assertIn("video_cc_sm8250_driver_init", new[new.index("-append")+1])
        self.assertIn("gpu_cc_sm8250_driver_init", new[new.index("-append")+1])
        self.assertNotIn("modeset=0", " ".join(new))
        self.assertNotIn("force_sync", " ".join(new))
        self.assertEqual(sum(value == "-kernel" for value in new), 1)
        self.assertEqual(sum(value == "-dtb" for value in new), 1)
        with self.assertRaises(ValueError):
            consumer.command(Path("/qemu"), Path("/inputs"), **command_options(), native_mdss=1)

    def test_positive_records_only_qualify_actual_parent_pm_observations(self):
        result = self.parse()
        self.assertTrue(result["checks_passed"])
        self.assertEqual(result["record_count"], 23 + len(self.plan["modules"]))
        self.assertTrue(result["power"]["requested_on_and_active_observed"])
        self.assertTrue(result["power"]["original_control_restored"])
        self.assertEqual(result["power"]["restored"]["status"], "active")
        self.assertFalse(result["power"]["suspension_after_restore_inferred"])
        for key in ("mmcx_hardware_state_observed", "ubwc_configuration_observed",
                    "icc_convergence_observed", "irq_delivery_observed", "child_driver_success_inferred",
                    "native_display_qualified", "native_gpu_qualified", "physical_handoff_measured",
                    "physical_hardware_tested"):
            self.assertIs(result[key], False)
        raw = edit_record(self.raw, "power_read", {"phase": "before"},
                          control_rc=3, status_rc=7, control="on", status="active")
        raw = edit_record(raw, "power_write", {"phase": "restore"}, target="on", write_rc=3)
        raw = edit_record(raw, "power_read", {"phase": "restored"}, control="on", control_rc=3)
        result = self.parse(raw)
        self.assertTrue(result["checks_passed"])
        self.assertTrue(result["power"]["already_active_before_request"])
        self.assertFalse(result["power"]["runtime_resume_callback_observed"])

    def test_crlf_timestamps_preserve_raw_bytes_and_reject_ambiguous_records(self):
        timed = self.raw.replace(MARKER.encode(), b"[   12.345678] " + MARKER.encode())
        self.assertEqual(self.parse(timed)["modules"], self.parse()["modules"])
        crlf = timed.replace(b"\n", b"\r\n")
        self.assertEqual(self.parse(crlf), self.parse(timed))
        needle = MARKER.encode() + b"record=window started_ns=300 completed_ns=400 attempts=1"
        for changed in (
            self.raw[:-1], self.raw + needle + b"\n",
            self.raw.replace(needle, needle + b" " + MARKER.encode()),
            self.raw.replace(needle, needle + b"\r\r"),
            self.raw.replace(needle, needle.replace(b"started_ns", b"started_\rns")),
            self.raw.replace(needle, needle + b" extra=" + b"x"*960),
            self.raw.replace(needle, b"garbage " + needle),
            self.raw.replace(needle, needle + b" attempts=1"),
            self.raw.replace(needle, needle.replace(b"attempts=1", b"attempts=0")),
            edit_record(self.raw, "power_write", {"phase": "request"}, open_rc="-0"),
        ):
            with self.subTest(size=len(changed)), self.assertRaises(ValueError):
                self.parse(changed)

    def test_mdss_records_follow_the_actual_native_process_and_window(self):
        rows = self.raw.splitlines(keepends=True)
        mdss_rows = [row for row in rows if row.startswith(MARKER.encode())]
        before = [row for row in rows if not row.startswith(MARKER.encode())]
        with self.assertRaisesRegex(ValueError, "precede"):
            self.parse(b"".join(mdss_rows + before))
        # Moving the complete USB segment after MDSS must fail closed even though native < MDSS holds.
        usb_marker = consumer.USB_MARKER.encode()
        usb_rows = [row for row in rows if row.startswith(usb_marker)]
        non_usb_rows = [row for row in rows if not row.startswith(usb_marker)]
        self.assertTrue(usb_rows)
        with self.assertRaisesRegex(ValueError, "precede"):
            self.parse(b"".join(non_usb_rows + usb_rows))
        # Moving only native record=result after MDSS record=configuration must also fail closed.
        native_result_prefix = consumer.NATIVE_QBW_MARKER.encode() + b"record=result "
        native_result_idx = next(i for i, row in enumerate(rows) if row.startswith(native_result_prefix))
        mdss_cfg_prefix = MARKER.encode() + b"record=configuration "
        mdss_cfg_idx = next(i for i, row in enumerate(rows) if row.startswith(mdss_cfg_prefix))
        reordered = list(rows)
        native_res_line = reordered.pop(native_result_idx)
        new_mdss_cfg_idx = next(i for i, row in enumerate(reordered) if row.startswith(mdss_cfg_prefix))
        reordered.insert(new_mdss_cfg_idx + 1, native_res_line)
        with self.assertRaisesRegex(ValueError, "precede"):
            self.parse(b"".join(reordered))
        raw = edit_record(self.raw, "window", started_ns=199)
        with self.assertRaisesRegex(ValueError, "precedes"):
            self.parse(raw)
        raw = edit_record(self.raw, "window", started_ns=200)
        self.assertTrue(self.parse(raw)["checks_passed"])

    def test_load_failure_cannot_borrow_binding_or_touch_power(self):
        index = next(i for i, row in enumerate(self.plan["modules"]) if row["name"] == "msm")
        raw = edit_record(self.raw, "module", {"index": index}, load_rc=-8)
        with self.assertRaises(ValueError):
            self.parse(raw)  # Success-shaped PM records contradict the failed actual module load.
        raw = no_pm(raw)
        result = self.parse(raw + b"[   13.000000] msm-dpu: retained child probe error\n")
        self.assertFalse(result["checks_passed"])
        self.assertFalse(result["modules"][index]["passed"])
        self.assertEqual(result["modules"][index]["load_rc"], -8)
        self.assertEqual(result["power"]["request"]["attempted"], 0)
        changed = edit_record(raw, "power_write", {"phase": "request"},
                              attempted=1, open_rc=0, write_rc=3, close_rc=0)
        with self.assertRaises(ValueError):
            self.parse(changed)

    def test_provider_joins_require_actual_builtin_or_msm_owner(self):
        for role, key, value in (
            ("mdss", "node", "/sys/firmware/devicetree/base/soc@0/other"),
            ("mdss", "driver", "/sys/bus/platform/drivers/msm-dpu"),
            ("mdss", "module", "/sys/module/drm"),
            ("dispcc", "module", "/sys/module/dispcc_sm8250"),
            ("rpmhpd", "path", "/sys/devices/platform/soc@0/../invented")):
            with self.subTest(role=role, key=key), self.assertRaises(ValueError):
                self.parse(edit_record(self.raw, "identity", {"role": role, "key": key}, value=value))
        raw = edit_record(self.raw, "provider", {"role": "mdss"}, rc=0, owner_rc=-125)
        result = self.parse(no_pm(raw))
        self.assertFalse(result["checks_passed"])
        self.assertFalse(result["providers"]["mdss"]["passed"])
        for role in ("rpmhpd", "dispcc"):
            raw = edit_record(self.raw, "provider", {"role": role}, owner_rc=1)
            with self.subTest(role=role), self.assertRaises(ValueError):
                self.parse(raw)

    def test_request_errors_keep_real_restore_attempt_and_never_qualify(self):
        for codes in ({"open_rc": -13, "write_rc": -125, "close_rc": -125},
                      {"write_rc": -5}, {"write_rc": 2}, {"close_rc": -5}):
            raw = edit_record(self.raw, "power_write", {"phase": "request"}, **codes)
            result = self.parse(raw)
            self.assertFalse(result["checks_passed"])
            self.assertTrue(result["power"]["original_control_restored"])
            self.assertEqual(result["power"]["restore"]["attempted"], 1)
        raw = edit_record(self.raw, "power_write", {"phase": "restore"},
                          attempted=0, open_rc=-125, write_rc=-125, close_rc=-125)
        with self.assertRaisesRegex(ValueError, "must always attempt"):
            self.parse(raw)
        raw = edit_record(self.raw, "power_write", {"phase": "restore"}, write_rc=-5)
        result = self.parse(raw)
        self.assertTrue(result["power"]["requested_on_and_active_observed"])
        self.assertFalse(result["power"]["original_control_restored"])
        self.assertFalse(result["checks_passed"])

    def test_unreadable_original_or_runtime_error_does_not_invent_pm_success(self):
        result = self.parse(no_pm(self.raw, unreadable_original=True))
        self.assertFalse(result["checks_passed"])
        self.assertEqual(result["power"]["before"]["control_rc"], -2)
        self.assertEqual(result["power"]["request"]["attempted"], 0)
        raw = edit_record(self.raw, "power_read", {"phase": "requested"},
                          status="error", status_rc=6)
        result = self.parse(raw)
        self.assertFalse(result["checks_passed"])
        self.assertTrue(result["power"]["original_control_restored"])
        raw = edit_record(self.raw, "power_read", {"phase": "requested"},
                          status="active", status_rc=10)
        with self.assertRaises(ValueError):
            self.parse(raw)
        raw = edit_record(self.raw, "window", completed_ns=299)
        self.assertFalse(self.parse(raw)["checks_passed"])

    def retention_fixture(self, raw=None):
        build, bundle_raw = self.owned_build()
        serial = self.root / "serial.log"
        serial.write_bytes(self.raw if raw is None else raw)
        observations = {"serial": consumer.read_observation_snapshot(
            serial, consumer.PDC_TRACE_MAX_BYTES, "owned MDSS serial")}
        capture = consumer.native_qbw_capture(self.root, build)
        mdss_capture = consumer.native_mdss_capture(self.root, build)
        return build, bundle_raw, serial, observations, capture, mdss_capture

    def retain(self, fixture, *, verified=True):
        _, bundle_raw, serial, observations, capture, mdss_capture = fixture
        record = {"guest_checks_completed": False, "error": "strict CPU/L3 failure",
                  "usb_reference": {"passed": False}, "ufs_reference": {"passed": False},
                  "qce_native_hash": {"passed": False}, "bwmon_native": {"passed": False}}
        consumer.retain_native_mdss(
            record, observations, serial, verified, self.plan, self.whole, self.usb,
            self.native, self.pin, self.probe, self.bundle, bundle_raw, capture, mdss_capture)
        return record

    def test_retained_child_does_not_depend_on_other_domain_passes_or_replace_total_failure(self):
        raw = self.raw.replace(
            b"record=process pid=41 wait_rc=41 status=0 exited=1 exit_code=0 signal=0 attempts=1",
            b"record=process pid=41 wait_rc=41 status=256 exited=1 exit_code=1 signal=0 attempts=1")
        self.assertFalse(consumer.validate_native_qbw_log(
            raw, self.native, self.usb, self.pin, self.probe, native_mdss=True)["qce_checks_passed"])
        fixture = self.retention_fixture(raw)
        result = self.retain(fixture)
        self.assertTrue(result["mdss_native"]["passed"])
        self.assertTrue(result["mdss_native"]["retained_inputs_verified"])
        self.assertTrue(result["mdss_native"]["retained_serial_verified"])
        self.assertFalse(result["guest_checks_completed"])
        self.assertEqual(result["error"], "strict CPU/L3 failure")
        for key in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native"):
            self.assertEqual(result[key], {"passed": False})
        self.assertFalse(self.retain(fixture, verified=False)["mdss_native"]["passed"])

    def test_final_retention_rejects_header_inode_serial_bundle_or_source_change(self):
        fixture = self.retention_fixture()
        self.assertTrue(self.retain(fixture)["mdss_native"]["passed"])
        header = self.root / "native-mdss-plan.h"
        replacement = self.root / "replacement"; replacement.write_bytes(header.read_bytes())
        os.replace(replacement, header)
        result = self.retain(fixture)
        self.assertFalse(result["mdss_native"]["passed"])
        self.assertFalse(result["mdss_native"]["retained_inputs_verified"])
        # Recapture only in a fresh owned fixture, never to repair a production run.
        fixture = self.retention_fixture()
        (self.root / "serial.log").write_bytes(self.raw + b"late\n")
        self.assertFalse(self.retain(fixture)["mdss_native"]["passed"])
        fixture = self.retention_fixture()
        module = self.bundle / "modules/msm.ko"; original = module.read_bytes()
        module.write_bytes(b"changed")
        self.assertFalse(self.retain(fixture)["mdss_native"]["passed"])
        module.write_bytes(original)
        fixture = self.retention_fixture()
        # A changed source claim is rejected by the real named-file capture gate.
        capture = copy.deepcopy(fixture[-2])
        key = str(consumer.HERE / "qce_native_hash_probe.py")
        capture[key]["identity"]["sha256"] = "0"*64
        changed = (*fixture[:4], capture, fixture[-1])
        self.assertFalse(self.retain(changed)["mdss_native"]["passed"])

    def test_dp_global_is_explicit_unique_and_bound_between_build_and_run(self):
        value = "qcom-sm8250-dp-host.enabled-reference=on"
        config = consumer.native_mdss_configuration(True, consumer.CPUFREQ_PROFILE, native_qce_bwmon=True)
        self.assertEqual(config["software_globals"], list(GLOBALS))
        self.assertEqual(len(GLOBALS), 7)
        self.assertEqual(config["software_globals"].count(value), 1)
        build = {"native_mdss_configuration": config, "native_mdss_plan": self.plan,
                 "native_mdss_header": {}, "native_mdss_kernel": {}, "native_mdss_dt": {}}
        self.assertEqual(consumer.bind_native_mdss(
            True, consumer.CPUFREQ_PROFILE, build, native_qce_bwmon=True), config)
        bad_globals = (
            list(GLOBALS[:-1]), list(GLOBALS) + [value],
            list(GLOBALS[:-1]) + ["qcom-sm8250-dp-host.enabled-reference=off"],
            list(GLOBALS[:-1]) + ["qcom-sm8250-dp-pll.enabled-reference=on"],
            list(reversed(GLOBALS)), list(GLOBALS[:-1]) + [True],
        )
        for values in bad_globals:
            changed = copy.deepcopy(build)
            changed["native_mdss_configuration"]["software_globals"] = values
            with self.subTest(values=values), self.assertRaises(ValueError):
                consumer.bind_native_mdss(
                    True, consumer.CPUFREQ_PROFILE, changed, native_qce_bwmon=True)
        old = consumer.command(Path("/qemu"), Path("/inputs"), **command_options())
        new = consumer.command(Path("/qemu"), Path("/inputs"), **command_options(), native_mdss=True)
        self.assertNotIn(value, old)
        self.assertEqual(new.count(value), 1)
        self.assertNotIn("qcom-sm8250-dp-pll.enabled-reference=on", new)
        self.assertEqual(old[old.index("-machine") + 1], new[new.index("-machine") + 1])

    def test_dp_dt_requires_all_five_windows_actual_irq_and_five_clocks(self):
        nodes, strings = dt_fixture()
        mdss = "/soc@0/display-subsystem@ae00000"
        dp = mdss + "/displayport-controller@ae90000"
        dispcc = "/soc@0/clock-controller@af00000"
        original = copy.deepcopy(nodes)
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, strings)):
            result = consumer.check_native_mdss_dtb(Path("authored-dtb"))["dp_host"]
        self.assertEqual(nodes, original)
        self.assertEqual(result, {
            "node": dp, "compatible": ["qcom,sm8250-dp", "qcom,sm8350-dp"],
            "registers": [{"base": 0xae90000, "bytes": 0x200}, {"base": 0xae90200, "bytes": 0x200},
                          {"base": 0xae90400, "bytes": 0x600}, {"base": 0xae91000, "bytes": 0x400},
                          {"base": 0xae91400, "bytes": 0x400}],
            "interrupt_parent": mdss, "interrupt": 12, "clock_provider": dispcc,
            "clock_ids": [0, 12, 18, 21, 26],
            "clock_names": ["core_iface", "core_aux", "ctrl_link", "ctrl_link_iface", "stream_pixel"],
            "power_domain": {"provider": "/soc@0/rsc@18200000/power-controller", "id": 6},
            "connector_branch": "external-displayport", "model_profile": "DPH1",
            "source_declaration_only": True, "runtime_observed": False,
            "aux_transport_qualified": False, "native_display_qualified": False})
        registers = nodes[dp]["reg"]
        clocks = nodes[dp]["clocks"]
        for node, key, value in (
            (dp, "compatible", b"qcom,sm8250-dp\0"),
            (dp, "compatible", b"qcom,sm8250-dp\0qcom,sm8350-dp\0qcom,sm8250-dp\0"),
            (dp, "status", b"disabled\0"),
            (dp, "reg", registers[:-16]), (dp, "reg", registers + registers[:16]),
            (dp, "reg", registers[:16] + registers[:16] + registers[32:]),
            (dp, "reg", struct.pack(">4I", 0, 0xae90004, 0, 0x200) + registers[16:]),
            (dp, "reg", struct.pack(">4I", 0, 0xae90000, 0, 0x100) + registers[16:]),
            (dp, "interrupt-parent", struct.pack(">I", 95)),
            (dp, "interrupts", struct.pack(">I", 13)),
            (dp, "interrupts", struct.pack(">II", 12, 12)),
            (dp, "clocks", clocks[:-8]), (dp, "clocks", clocks + clocks[:8]),
            (dp, "clocks", clocks[:8] + clocks[:8] + clocks[16:]),
            (dp, "clocks", struct.pack(">II", 101, 0) + clocks[8:]),
            (dp, "clock-names", b"core_aux\0core_iface\0ctrl_link\0ctrl_link_iface\0stream_pixel\0"),
            (dp, "clock-names", nodes[dp]["clock-names"] + b"stream_pixel\0"),
            (dispcc, "#clock-cells", struct.pack(">I", 0)),
            (mdss, "#interrupt-cells", struct.pack(">I", 3)),
            (mdss, "interrupt-controller", b"not-a-boolean"),
            (mdss, "#address-cells", struct.pack(">I", 1)),
            (mdss, "#size-cells", struct.pack(">I", 1)),
            (mdss, "ranges", struct.pack(">6I", 0, 0, 0, 0x1000, 0, 0x2000)),
        ):
            changed = copy.deepcopy(nodes); changed[node][key] = value
            with self.subTest(node=node, key=key, value=value), mock.patch.object(
                    consumer, "read_dtb", return_value=(changed, strings)), self.assertRaises(ValueError):
                consumer.check_native_mdss_dtb(Path("authored-dtb"))
        for key in ("compatible", "reg", "interrupt-parent", "interrupts",
                    "clocks", "clock-names", "power-domains"):
            changed = copy.deepcopy(nodes); del changed[dp][key]
            with self.subTest(missing=key), mock.patch.object(
                    consumer, "read_dtb", return_value=(changed, strings)), self.assertRaises(ValueError):
                consumer.check_native_mdss_dtb(Path("authored-dtb"))
        # Higher-precedence OF interrupts-extended on DP must be rejected even when
        # legacy interrupt-parent=<&mdss> and interrupts=<12> remain intact:
        # 1) same parent, different IRQ (13) or same IRQ (12);
        # 2) different interrupt parent;
        # 3) shared interrupts-extended present identically in both baseline and consumer DTBs.
        mdss_ph = nodes[mdss]["phandle"]
        for label, ext_parent, ext_value in (
            ("same-parent-different-irq", None, mdss_ph + struct.pack(">I", 13)),
            ("same-parent-same-irq", None, mdss_ph + struct.pack(">I", 12)),
            ("different-parent", ("/soc@0/interrupt-controller@17a00000", {
                "phandle": struct.pack(">I", 501), "interrupt-controller": b"",
                "#interrupt-cells": struct.pack(">I", 3)}),
             struct.pack(">4I", 501, 0, 83, 4)),
        ):
            changed = copy.deepcopy(nodes)
            if ext_parent is not None:
                changed[ext_parent[0]] = ext_parent[1]
            changed[dp]["interrupts-extended"] = ext_value
            with self.subTest(ext=label), mock.patch.object(
                    consumer, "read_dtb", return_value=(changed, strings)), self.assertRaisesRegex(
                    ValueError, "interrupts-extended"):
                consumer.check_native_mdss_dtb(Path("authored-dtb"))
        usb_helper = usb.UsbReferenceContractTests()
        _, _, shared_before, shared_after = usb_helper._full_board_cpufreq_dtb_pair(usb_enabled=True)
        for name in ("/soc@0/crypto@1dfa000", "/soc@0/pmu@9091000", "/soc@0/pmu@90b6400"):
            shared_after[name]["status"] = b"okay\0"
        for tree in (shared_before, shared_after):
            for name, props in nodes.items():
                if name == "/":
                    continue
                tree[name] = copy.deepcopy(props)
            tree[dp]["interrupts-extended"] = mdss_ph + struct.pack(">I", 13)
        shared_base_dtb = self.root / "shared-ext-baseline.dtb"
        shared_cons_dtb = self.root / "shared-ext-consumer.dtb"
        shared_base_dtb.write_bytes(usb_helper._encode_fdt(shared_before))
        shared_cons_dtb.write_bytes(usb_helper._encode_fdt(shared_after))
        # Shared interrupts-extended passes check_dtb's baseline delta gate, so check_native_mdss_dtb must block it.
        consumer.check_dtb(shared_cons_dtb, shared_base_dtb,
                           expected_profile=consumer.CPUFREQ_PROFILE,
                           usb_reference=True, native_qce_bwmon=True, native_mdss=True)
        with self.assertRaisesRegex(ValueError, "interrupts-extended"):
            consumer.check_native_mdss_dtb(shared_cons_dtb)
        # Original legal fixture without interrupts-extended still passes cleanly.
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, strings)):
            self.assertEqual(consumer.check_native_mdss_dtb(Path("authored-dtb"))["dp_host"]["interrupt"], 12)

    def test_dp_dt_rejects_ambiguous_parent_domains_and_edp_branch(self):
        nodes, strings = dt_fixture()
        mdss = "/soc@0/display-subsystem@ae00000"
        dp = mdss + "/displayport-controller@ae90000"
        rpmh = "/soc@0/rsc@18200000/power-controller"
        dispcc = "/soc@0/clock-controller@af00000"
        cases = []
        for value in (struct.pack(">II", 71, 5), struct.pack(">II", 95, 6),
                      struct.pack(">4I", 71, 6, 71, 6)):
            changed = copy.deepcopy(nodes); changed[dp]["power-domains"] = value
            cases.append(changed)
        changed = copy.deepcopy(nodes); del changed[dp]; cases.append(changed)
        changed = copy.deepcopy(nodes)
        changed[mdss + "/displayport-controller@ae92000"] = copy.deepcopy(nodes[dp])
        cases.append(changed)
        for provider in (rpmh, dispcc, mdss):
            changed = copy.deepcopy(nodes); del changed[provider]["phandle"]; cases.append(changed)
            changed = copy.deepcopy(nodes)
            changed["/soc@0/duplicate-provider"] = {"phandle": nodes[provider]["phandle"]}
            cases.append(changed)
            changed = copy.deepcopy(nodes)
            changed["/soc@0/duplicate-alias"] = {"linux,phandle": nodes[provider]["phandle"]}
            cases.append(changed)
            changed = copy.deepcopy(nodes)
            changed[provider]["linux,phandle"] = struct.pack(">I", 999)
            cases.append(changed)
        for aux, panel in (("aux-bus", "panel"), ("aux-bus", "panel@0"), ("aux-bus@0", "panel@0")):
            changed = copy.deepcopy(nodes)
            changed[dp + "/" + aux] = {}
            changed[dp + "/" + aux + "/" + panel] = {"status": b"disabled\0"}
            cases.append(changed)
        changed = copy.deepcopy(nodes); changed["/soc@0"]["status"] = b"disabled\0"; cases.append(changed)
        for index, changed in enumerate(cases):
            with self.subTest(case=index), mock.patch.object(
                    consumer, "read_dtb", return_value=(changed, strings)), self.assertRaises(ValueError):
                consumer.check_native_mdss_dtb(Path("authored-dtb"))
        # A provider's equal legacy phandle alias is still one owner, not a duplicate.
        for provider in (rpmh, dispcc, mdss):
            nodes[provider]["linux,phandle"] = nodes[provider]["phandle"]
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, strings)):
            result = consumer.check_native_mdss_dtb(Path("authored-dtb"))
        self.assertFalse(result["dp_host"]["runtime_observed"])
        self.assertFalse(result["hardware_properties_modified"])


if __name__ == "__main__":
    unittest.main()
