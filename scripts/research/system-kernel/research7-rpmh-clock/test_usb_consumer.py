#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ordinary USB21 file/protocol fixtures. No module, guest or device is executed."""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_consumer as cpu
import test_mm8013_ktz_consumer as existing
import test_tsens_consumer as tsens


EXTRA = ("aux-hpd-bridge.ko", "phy-qcom-qmp-combo.ko", "phy-qcom-snps-femto-v2.ko",
         "qcom_pmic_tcpm.ko", "qcom_usb_vbus-regulator.ko", "tcpm.ko")
ROOTS = ("phy-qcom-qmp-combo.ko", "phy-qcom-snps-femto-v2.ko", "qcom_pmic_tcpm.ko",
         "qcom_usb_vbus-regulator.ko", "ps5169.ko")
MARKER = "TB371FC_USB_REFERENCE_V1 "
PROVIDERS = (
    ("wrapper", "/soc@0/usb@a6f8800", "platform", "dwc3-qcom"),
    ("core", "/soc@0/usb@a6f8800/usb@a600000", "platform", "dwc3"),
    ("hs_phy", "/soc@0/phy@88e3000", "platform", "qcom-snps-hs-femto-v2-phy"),
    ("ss_phy", "/soc@0/phy@88e8000", "platform", "qcom-qmp-combo-phy"),
    ("vbus", "/soc@0/spmi@c440000/pmic@2/usb-vbus-regulator@1100", "platform", "qcom-usb-vbus-regulator"),
    ("typec", "/soc@0/spmi@c440000/pmic@2/typec@1500", "platform", "qcom,pmic-typec"),
    ("retimer", "/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28", "i2c", "ps5169"),
    ("sbu_mux", "/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42", "i2c", "fsa4480"),
)
REQUIRED = {
    "CONFIG_USB": "y", "CONFIG_USB_DWC3": "y", "CONFIG_USB_DWC3_QCOM": "y",
    "CONFIG_USB_DWC3_DUAL_ROLE": "y", "CONFIG_USB_XHCI_HCD": "y",
    "CONFIG_USB_XHCI_PLATFORM": "y", "CONFIG_USB_GADGET": "y",
    "CONFIG_USB_ROLE_SWITCH": "y", "CONFIG_TYPEC": "y", "CONFIG_TYPEC_MUX_FSA4480": "y",
    "CONFIG_DRM_BRIDGE": "y", "CONFIG_PHY_QCOM_QMP": "y", "CONFIG_DRM": "m",
    "CONFIG_DRM_AUX_BRIDGE": "m", "CONFIG_DRM_AUX_HPD_BRIDGE": "m",
    "CONFIG_PHY_QCOM_QMP_COMBO": "m", "CONFIG_PHY_QCOM_USB_SNPS_FEMTO_V2": "m",
    "CONFIG_TYPEC_TCPM": "m", "CONFIG_TYPEC_QCOM_PMIC": "m",
    "CONFIG_REGULATOR_QCOM_USB_VBUS": "m",
}


def identity(raw):
    return {"bytes": len(raw), "sha256": consumer.sha(raw), "mode": "0644"}


def bundle_fixture(root):
    """Authored format-only signatures; never a qualified real kernel bundle."""
    record, _ = cpu.bundle_fixture(root)
    config = (root / "config").read_bytes()
    config += "".join(f"{key}={value}\n" for key, value in REQUIRED.items()).encode()
    certificate = (root / "signing-certificate.der").read_bytes()
    image = bytearray(64); image[56:60] = b"ARMd"
    image = bytes(image) + certificate + b"IKCFG_ST" + gzip.compress(config, mtime=0) + b"IKCFG_ED"
    for name, raw in (("config", config), ("Image", image)):
        (root / name).write_bytes(raw); (root / name).chmod(0o644)
        record["public_files"][name] = identity(raw)
    for filename in EXTRA:
        vermagic = "6.12.114-tb371fc-icc1 SMP preempt mod_unload aarch64"
        header = bytearray(64); header[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", header, 16, 1, 183)
        body = bytes(header) + b"vermagic=" + vermagic.encode() + b"\0" + filename.encode()
        signature = b"AUTHORED-USB-FORMAT-FIXTURE-" + filename.encode()
        raw = body + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0))
        raw += struct.pack(">I", len(signature)) + b"~Module signature appended~\n"
        (root / "modules" / filename).write_bytes(raw); (root / "modules" / filename).chmod(0o644)
        record["public_files"]["modules/" + filename] = identity(raw)
        record["modules"].append({
            "filename": filename, "name": filename[:-3].replace("-", "_"),
            "identity": identity(raw), "installed_identity": identity(raw),
            "installed_path": "kernel/fixtures/" + filename, "depends": [], "vermagic": vermagic,
            "signature": {"sig_id": "PKCS#7", "hash": "sha512", "signer": "synthetic", "key_id": "fixture",
                          "detached_bytes": len(signature), "detached_sha256": consumer.sha(signature),
                          "verified_with_exact_generated_certificate": True}})
    # Authored DAG to exercise dependency loading, not a measured modinfo graph.
    deps = {"drm_kms_helper": ["drm"], "aux_bridge": ["drm_kms_helper", "drm"],
            "phy_qcom_qmp_combo": ["aux_bridge"], "ps5169": ["aux_bridge"],
            "aux_hpd_bridge": ["drm"], "qcom_pmic_tcpm": ["tcpm", "aux_hpd_bridge"]}
    for row in record["modules"]:
        row["depends"] = deps.get(row["name"], [])
    record["module_profile"] = "usb21-v1"
    record["dependency_closure"].update(installed_count=21, selected_count=21)
    raw = (json.dumps(record, sort_keys=True) + "\n").encode()
    (root / "bundle.json").write_bytes(raw)
    return record, consumer.sha(raw)


def serial_fixture(plan, pin, *, failed_load=False, links=True):
    rows = ["Booting Linux on physical CPU 0x0000000000",
            "Linux version 6.12.114-tb371fc-icc1 authored fixture",
            "TB371FC_MM8013_KTZ_V1 step=pid1 actual=1 expected=1"]
    def emit(kind, **fields):
        rows.append(MARKER + "record=" + kind + " " + " ".join(f"{k}={v}" for k, v in fields.items()))
    emit("configuration", module_profile="usb21-v1", manifest_sha256=pin,
         plan_sha256=plan["sha256"], module_count=len(plan["modules"]), provider_count=8)
    for index, row in enumerate(plan["modules"]):
        emit("module", index=index, name=row["name"], filename=row["filename"],
             sha256=row["identity"]["sha256"], open_rc=0,
             load_rc=-8 if failed_load and index == len(plan["modules"]) - 1 else 0, close_rc=0)
    base = "/sys/devices/platform/soc@0"
    paths = {
        "wrapper": base + "/a6f8800.usb", "core": base + "/a6f8800.usb/a600000.usb",
        "hs_phy": base + "/88e3000.phy", "ss_phy": base + "/88e8000.phy",
        "vbus": base + "/c440000.spmi/spmi-0/0-02/1100.regulator",
        "typec": base + "/c440000.spmi/spmi-0/0-02/1500.typec",
        "retimer": base + "/ac0000.geniqup/a84000.i2c/i2c-9/9-0028",
        "sbu_mux": base + "/8c0000.geniqup/894000.i2c/i2c-19/19-0042",
    }
    for index, (role, node, bus, driver) in enumerate(PROVIDERS):
        emit("provider", index=index, role=role, rc=1)
        for key, value in (("path", paths[role]), ("node", "/sys/firmware/devicetree/base" + node),
                           ("driver", "/sys/bus/" + bus + "/drivers/" + driver)):
            emit("identity", role=role, key=key, value=value)
    class_paths = {"role_switch": paths["core"] + "/usb_role/a600000.usb-role-switch",
                   "typec_port": paths["typec"] + "/typec/port7"}
    for role, parent in (("role_switch", "core"), ("typec_port", "typec")):
        emit("class", role=role, rc=1)
        for key, value in (("path", class_paths[role]), ("parent", paths[parent]),
                           ("entry", class_paths[role].rsplit("/", 1)[1])):
            emit("identity", role=role, key=key, value=value)
    emit("link", name="connector", rc=1 if links else -2,
         value=class_paths["typec_port"] if links else "unavailable")
    emit("link", name="usb_role_switch", rc=1 if links else -2,
         value=class_paths["role_switch"] if links else "unavailable")
    for name, value in (("data_role", b"host [device]\n"), ("power_role", b"source [sink]\n"),
                        ("orientation", b"unknown\n")):
        emit("attribute", name=name, rc=len(value), value_hex=value.hex())
    emit("unattached", scan_rc=0, partner_count=0, cable_count=0)
    emit("window", started_ns=100, completed_ns=200, attempts=1)
    emit("result", module_count=len(plan["modules"]), providers=8, classes=2, failures=int(failed_load))
    return ("\n".join(rows) + "\n").encode()


class UsbReferenceContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = self.root / "bundle"; self.bundle.mkdir()
        self.record, self.pin = bundle_fixture(self.bundle)
        self.plan = consumer.usb_module_plan(self.record)

    def test_usb_profile_is_explicit_and_legacy_15_remains_separate(self):
        self.assertEqual(tuple(consumer.USB_EXTRA_MODULES), EXTRA)
        self.assertEqual(tuple(consumer.USB_LOAD_ROOTS), ROOTS)
        self.assertEqual(len(consumer.cpufreq_bundle_record(self.record, usb_reference=True)), 27)
        with self.assertRaises(ValueError):
            consumer.cpufreq_bundle_record(self.record)
        legacy = self.root / "legacy"; legacy.mkdir()
        old, pin = cpu.bundle_fixture(legacy)
        self.assertEqual(len(consumer.cpufreq_bundle_record(old)), 21)
        self.assertNotIn("module_profile", old)
        self.assertEqual(consumer.read_cpufreq_bundle(legacy, pin)[0]["new_signed_module_count"], 15)
        with self.assertRaises(ValueError):
            consumer.cpufreq_bundle_record(old, usb_reference=True)

    def test_exact_21_cohort_and_producer_closure_cannot_expand(self):
        for change in (
            lambda r: r["modules"].pop(),
            lambda r: r["modules"].reverse(),
            lambda r: r.update(module_profile="usb22-v1"),
            lambda r: r["dependency_closure"].update(selected_count=22),
            lambda r: r["public_files"].update({"modules/unknown.ko": identity(b"unknown")}),
            lambda r: r["modules"][0].update(depends=["unknown_module"]),
        ):
            candidate = copy.deepcopy(self.record); change(candidate)
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(candidate, usb_reference=True)

    def test_topological_plan_loads_roots_and_deps_without_camera_or_audio(self):
        loaded = []
        for row in self.plan["modules"]:
            self.assertLessEqual(set(row["depends"]), set(loaded))
            loaded.append(row["name"])
        self.assertTrue({"phy_qcom_qmp_combo", "phy_qcom_snps_femto_v2",
                         "qcom_pmic_tcpm", "qcom_usb_vbus_regulator", "ps5169"} <= set(loaded))
        self.assertIn("tcpm", loaded)
        self.assertIn("drm_kms_helper", loaded)
        self.assertNotIn("snd_soc_tfa98xx", loaded)
        self.assertNotIn("hi1339", loaded)
        self.assertEqual(self.plan, consumer.usb_module_plan(copy.deepcopy(self.record)))

    def test_cycles_missing_and_normalized_duplicate_dependencies_fail(self):
        for target, deps in (("drm", ["aux_bridge"]), ("ps5169", ["ps5169"]),
                             ("ps5169", ["aux_bridge", "aux-bridge"]), ("tcpm", ["not_in_cohort"])):
            candidate = copy.deepcopy(self.record)
            next(row for row in candidate["modules"] if row["name"] == target)["depends"] = deps
            with self.assertRaises(ValueError):
                consumer.usb_module_plan(candidate)

    def test_generated_header_is_bound_to_manifest_plan_and_exact_filename(self):
        header = consumer.usb_module_header(self.plan, self.pin)
        self.assertIn(self.pin.encode(), header)
        self.assertIn(self.plan["sha256"].encode(), header)
        self.assertIn(b'"qcom_usb_vbus_regulator", "qcom_usb_vbus-regulator.ko"', header)
        for candidate in ("", "unknown", None):
            with self.assertRaises(ValueError):
                consumer.usb_module_header(self.plan, candidate)
        broken = copy.deepcopy(self.plan); broken["modules"].reverse()
        with self.assertRaises(ValueError):
            consumer.usb_module_header(broken, self.pin)

    def test_same_build_bundle_bytes_and_signature_checks_cover_all_21(self):
        summary, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, usb_reference=True)
        self.assertEqual(summary["new_signed_module_count"], 21)
        self.assertEqual(len(raw), 28)
        self.assertEqual(summary["usb_module_plan"], self.plan)
        self.assertTrue(summary["producer_signature_verification"])
        self.assertFalse(summary["consumer_cryptographic_reverification"])
        path = self.bundle / "modules" / EXTRA[-1]
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            consumer.read_cpufreq_bundle(self.bundle, self.pin, usb_reference=True)

    def test_config_keeps_modular_drm_and_builtin_fsa_role_and_dual_mode(self):
        raw = (self.bundle / "config").read_bytes()
        self.assertEqual(consumer.check_usb_kernel_config(raw), REQUIRED)
        for old, new in ((b"CONFIG_DRM=m", b"CONFIG_DRM=y"),
                         (b"CONFIG_PHY_QCOM_QMP_COMBO=m", b"# CONFIG_PHY_QCOM_QMP_COMBO is not set"),
                         (b"CONFIG_TYPEC_MUX_FSA4480=y", b"CONFIG_TYPEC_MUX_FSA4480=m"),
                         (b"CONFIG_USB_DWC3_DUAL_ROLE=y", b"CONFIG_USB_DWC3_DUAL_ROLE=m")):
            with self.assertRaises(ValueError):
                consumer.check_usb_kernel_config(raw.replace(old, new))
        with self.assertRaises(ValueError):
            consumer.check_usb_kernel_config(raw + b"CONFIG_TYPEC=y\n")

    def test_build_run_flags_are_cpu_only_and_bind_in_both_directions(self):
        wanted = consumer.usb_reference_configuration(True, consumer.CPUFREQ_PROFILE)
        self.assertIsNone(consumer.usb_reference_configuration(False, consumer.PROFILE))
        self.assertEqual(consumer.bind_usb_reference_configuration(
            True, consumer.CPUFREQ_PROFILE, {"usb_reference_configuration": wanted}), wanted)
        for enabled, profile, build in (
            (True, consumer.PROFILE, {}), (True, consumer.CPUFREQ_PROFILE, {}),
            (False, consumer.CPUFREQ_PROFILE, {"usb_reference_configuration": wanted}),
            (False, consumer.CPUFREQ_PROFILE, {"usb_module_plan": self.plan}),
            (1, consumer.CPUFREQ_PROFILE, {})):
            with self.assertRaises(ValueError):
                consumer.bind_usb_reference_configuration(enabled, profile, build)

    def test_argv_removes_only_qcom_usb_item_and_ufs_coexists(self):
        kwargs = dict(profile=consumer.CPUFREQ_PROFILE, pdc_trace=Path("/trace"),
                      tsens_configuration=tsens.CONFIG)
        for ufs in (None, Path("/owned/lun0.raw")):
            old = consumer.command(Path("/qemu"), Path("/inputs"), ufs_disk=ufs, **kwargs)
            new = consumer.command(Path("/qemu"), Path("/inputs"), ufs_disk=ufs, usb_reference=True, **kwargs)
            at = old.index("-append") + 1
            self.assertEqual(old[:at], new[:at])
            self.assertEqual(old[at + 1:], new[at + 1:])
            self.assertEqual(new[at], old[at].replace("dwc3_qcom_driver_init,", "", 1))
            self.assertEqual(old, consumer.command(Path("/qemu"), Path("/inputs"), ufs_disk=ufs,
                                                   usb_reference=False, **kwargs))
        with self.assertRaises(ValueError):
            consumer.command(Path("/qemu"), Path("/inputs"), usb_reference=True)

    def test_archive_adds_only_six_and_retains_original_skeleton(self):
        original = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        modules = {name: ("new-abi-" + name).encode() for name in consumer.USB_MODULES}
        after = consumer.parse_newc(consumer.replace_usb_cpufreq_payloads(original, b"usb-pid1", modules))
        base = consumer.parse_newc(consumer.replace_cpufreq_payloads(
            original, b"usb-pid1", {name: modules[name] for name in consumer.CPUFREQ_MODULES}))
        extra = {"lib/modules/" + name for name in EXTRA}
        self.assertEqual([row for row in after if row[0] not in extra], base)
        self.assertEqual(len([row for row in after if row[0].endswith(".ko")]), 21)
        for name, fields, data in after:
            if name in extra:
                self.assertEqual(fields[1], 0o100644)
                self.assertEqual(data, modules[Path(name).name])
        modules.pop("tcpm.ko")
        with self.assertRaises(ValueError):
            consumer.replace_usb_cpufreq_payloads(original, b"usb-pid1", modules)

    def test_dynamic_class_parent_joins_do_not_require_hidden_role_or_class_of_node(self):
        raw = serial_fixture(self.plan, self.pin)
        result = consumer.validate_usb_reference_log(raw, self.plan, self.pin)
        self.assertTrue(result["checks_passed"])
        self.assertEqual(result["classes"]["typec_port"]["entry"], "port7")
        self.assertFalse(result["hidden_role_attribute_read"])
        self.assertFalse(result["class_device_of_node_assumed"])
        self.assertFalse(result["host_or_gadget_enumeration_qualified"])
        no_links = consumer.validate_usb_reference_log(
            serial_fixture(self.plan, self.pin, links=False), self.plan, self.pin)
        self.assertTrue(no_links["checks_passed"])
        self.assertEqual(no_links["component_links"]["connector"]["rc"], -2)

    def test_native_unknown_orientation_keeps_independent_peer_census(self):
        raw = serial_fixture(self.plan, self.pin)
        result = consumer.validate_usb_reference_log(raw, self.plan, self.pin)
        orientation = result["typec_attributes"]["orientation"]
        self.assertTrue(result["checks_passed"])
        self.assertEqual(orientation["read_rc"], 8)
        self.assertEqual(orientation["raw_hex"], "756e6b6e6f776e0a")
        self.assertTrue(orientation["passed"])
        for peer in ("partner_count", "cable_count"):
            changed = raw.replace((peer + "=0").encode(), (peer + "=1").encode(), 1)
            changed = changed.replace(b"classes=2 failures=0", b"classes=2 failures=1", 1)
            with self.subTest(peer=peer):
                observed = consumer.validate_usb_reference_log(changed, self.plan, self.pin)
                self.assertTrue(observed["typec_attributes"]["orientation"]["passed"])
                self.assertFalse(observed["checks_passed"])
                self.assertEqual(observed["failure_count"], 1)
                self.assertFalse(observed["unattached"]["no_peer_observed"])

    def test_non_native_or_attached_orientation_cannot_pass(self):
        raw = serial_fixture(self.plan, self.pin)
        original = b"record=attribute name=orientation rc=8 value_hex=756e6b6e6f776e0a"
        self.assertEqual(raw.count(original), 1)
        for value in (b"none\n", b"normal\n", b"reverse\n", b"unknown", b""):
            replacement = ("record=attribute name=orientation rc=%d value_hex=%s" %
                           (len(value), value.hex() or "-")).encode()
            changed = raw.replace(original, replacement, 1)
            with self.subTest(value=value):
                # The unchanged success trailer cannot disguise invalid bytes.
                with self.assertRaises(ValueError):
                    consumer.validate_usb_reference_log(changed, self.plan, self.pin)
                changed = changed.replace(b"classes=2 failures=0", b"classes=2 failures=1", 1)
                observed = consumer.validate_usb_reference_log(changed, self.plan, self.pin)
                self.assertFalse(observed["checks_passed"])
                self.assertEqual(observed["failure_count"], 1)
                self.assertFalse(observed["typec_attributes"]["orientation"]["passed"])
                self.assertTrue(observed["unattached"]["no_peer_observed"])

    def test_wrong_of_driver_parent_or_present_connector_link_is_rejected(self):
        raw = serial_fixture(self.plan, self.pin)
        changes = (
            (b"node value=/sys/firmware/devicetree/base/soc@0/phy@88e3000",
             b"node value=/sys/firmware/devicetree/base/soc@0/phy@88e4000"),
            (b"key=driver value=/sys/bus/platform/drivers/dwc3-qcom",
             b"key=driver value=/sys/bus/platform/drivers/other"),
            (b"role=role_switch key=parent value=/sys/devices/platform/soc@0/a6f8800.usb/a600000.usb",
             b"role=role_switch key=parent value=/sys/devices/platform/soc@0/other"),
            (b"record=link name=connector rc=1 value=", b"record=link name=connector rc=1 value=/wrong"),
        )
        for old, new in changes:
            self.assertIn(old, raw)
            with self.subTest(old=old), self.assertRaises(ValueError):
                consumer.validate_usb_reference_log(raw.replace(old, new, 1), self.plan, self.pin)

    def test_failed_load_and_peer_observation_are_not_success(self):
        failed = consumer.validate_usb_reference_log(
            serial_fixture(self.plan, self.pin, failed_load=True), self.plan, self.pin)
        self.assertFalse(failed["checks_passed"])
        self.assertEqual(failed["failure_count"], 1)
        raw = serial_fixture(self.plan, self.pin).replace(b"partner_count=0", b"partner_count=1")
        raw = raw.replace(b"classes=2 failures=0", b"classes=2 failures=1")
        result = consumer.validate_usb_reference_log(raw, self.plan, self.pin)
        self.assertFalse(result["checks_passed"])
        self.assertFalse(result["unattached"]["no_peer_observed"])

    def test_incomplete_duplicate_split_or_relabelled_records_fail(self):
        raw = serial_fixture(self.plan, self.pin)
        for broken in (raw.rsplit(b"\n", 2)[0] + b"\n", raw + raw,
                       raw.replace(b"record=module index=0", b"record=module\nindex=0", 1),
                       raw.replace(self.pin.encode(), b"f" * 64, 1),
                       raw.replace(b"classes=2 failures=0", b"classes=2 failures=1")):
            with self.assertRaises(ValueError):
                consumer.validate_usb_reference_log(broken, self.plan, self.pin)

    def test_retention_and_source_failure_do_not_promote_any_whole_profile_flag(self):
        raw = serial_fixture(self.plan, self.pin)
        serial = self.root / "serial.log"; serial.write_bytes(raw)
        observations = {"serial": (raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))}
        for sources, changed in ((True, False), (False, False), (True, True)):
            serial.write_bytes(raw + (b"changed\n" if changed else b""))
            report = {"guest_checks_completed": False, "error": "strict L3 fixture rejection"}
            consumer.retain_usb_reference(report, observations, serial, sources, self.plan, self.pin,
                                          self.bundle, {n: (self.bundle / n).read_bytes()
                                                        for n in ("bundle.json", *self.record["public_files"])})
            self.assertEqual(report["usb_reference"]["passed"], sources and not changed)
            self.assertFalse(report["guest_checks_completed"])
            self.assertEqual(report["error"], "strict L3 fixture rejection")

    def test_actual_run_control_flow_retains_usb_after_strict_cpu_failure(self):
        # Mock source/DT/payload/retention gates and the subprocess boundary.
        # This checks failure-path bookkeeping, not real input or guest qualification.
        raw = serial_fixture(self.plan, self.pin)
        old = existing.ConsumerAcceptanceTests(); old.setUp()
        self.addCleanup(old.doCleanups)
        args = old._run_fixture(self.root, raw.decode())
        args.usb_reference = True
        args.icc_bundle_sha256 = self.pin
        args.qemu_contract = self.root / "contract.json"
        args.qemu_contract_sha256 = "2" * 64
        build = json.loads((args.artifacts / "build.json").read_text())
        build.update(profile=consumer.CPUFREQ_PROFILE, tsens_reference_configuration=tsens.CONFIG,
                     usb_reference_configuration=consumer.usb_reference_configuration(True, consumer.CPUFREQ_PROFILE),
                     usb_dt_contract={"fixture": True})
        (args.artifacts / "build.json").write_text(json.dumps(build))
        for name in ("hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c",
                     "hw/misc/qcom-devfreq-fw.c", "hw/intc/qcom-pdc.c",
                     "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
                     "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                     "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events"):
            path = args.qemu_source / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("ordinary source identity fixture\n")
        with contextlib.ExitStack() as stack:
            for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                stack.enter_context(mock.patch.object(consumer, key, consumer.sha(b"ordinary source identity fixture\n")))
            stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={"fixture": True}))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                "tsens_reference": {"configuration": tsens.CONFIG}, "cpufreq_reference": {}}))
            stack.enter_context(mock.patch.object(consumer, "check_usb_reference_dtb", return_value={"fixture": True}))
            stack.enter_context(mock.patch.object(consumer, "check_cpufreq_runtime_payloads",
                return_value=({"usb_module_plan": self.plan}, {})))
            stack.enter_context(mock.patch.object(consumer, "verify_cpufreq_bundle_retained"))
            prior = consumer.subprocess.run.side_effect
            def simulated(argv, stdout, **kwargs):
                (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                return prior(argv, stdout, **kwargs)
            stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=simulated))
            stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                side_effect=ValueError("fixture CPUFreq strict floor rejection")))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "strict floor"):
                consumer.run_guest(args)
        result = json.loads((args.output / "run.json").read_text())
        self.assertFalse(result["guest_checks_completed"])
        self.assertTrue(result["usb_reference"]["passed"])
        self.assertIn("strict floor", result["error"])
        self.assertEqual(result["usb_reference"]["serial"]["sha256"], consumer.sha(raw))


    def test_dt_provider_and_phys_join_keeps_full_board_node_identities(self):
        nodes = {"/": {}}
        for _, node, _, _, compatible in consumer.USB_PROVIDERS:
            parts = node.strip("/").split("/")
            for size in range(1, len(parts) + 1):
                nodes.setdefault("/" + "/".join(parts[:size]), {})
            nodes[node]["compatible"] = compatible.encode() + b"\0"
        wrapper, core, hs, ss, vbus, typec, _, _ = (row[1] for row in consumer.USB_PROVIDERS)
        for node, phandle in ((hs, 10), (ss, 11), (vbus, 12)):
            nodes[node]["phandle"] = struct.pack(">I", phandle)
        nodes[core].update(dr_mode=b"otg\0", **{
            "usb-role-switch": b"", "phy-names": b"usb2-phy\0usb3-phy\0",
            "phys": struct.pack(">III", 10, 11, 0)})
        nodes[typec]["vdd-vbus-supply"] = struct.pack(">I", 12)
        nodes[typec + "/connector"] = {"compatible": b"usb-c-connector\0",
                                        "power-role": b"dual\0", "data-role": b"dual\0"}
        with mock.patch.object(consumer, "read_dtb", return_value=(nodes, cpu.strings)):
            result = consumer.check_usb_reference_dtb(Path("/authored.dtb"))
            self.assertEqual(len(result["providers"]), 8)
            self.assertFalse(result["hardware_properties_modified"])
            nodes[wrapper]["status"] = b"disabled\0"
            with self.assertRaises(ValueError):
                consumer.check_usb_reference_dtb(Path("/authored.dtb"))
            del nodes[wrapper]["status"]
            nodes[core]["phys"] = struct.pack(">III", 10, 11, 1)  # DP selector, not USB3.
            with self.assertRaises(ValueError):
                consumer.check_usb_reference_dtb(Path("/authored.dtb"))

    def test_runtime_payloads_bind_generated_header_and_all_new_module_bytes(self):
        summary, raw = consumer.read_cpufreq_bundle(self.bundle, self.pin, usb_reference=True)
        output = self.root / "inputs"; output.mkdir()
        import shutil
        shutil.copytree(self.bundle, output / "icc-bundle")
        (output / "Image").write_bytes(raw["Image"])
        header = consumer.usb_module_header(self.plan, self.pin)
        (output / "usb-module-plan.h").write_bytes(header)
        original = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        init = b"authored-pid1-byte-identity"
        modules = {name: raw["modules/" + name] for name in consumer.USB_MODULES}
        archive = consumer.replace_usb_cpufreq_payloads(original, init, modules)
        (output / "initramfs.cpio.gz").write_bytes(gzip.compress(archive, mtime=0))
        record = {"icc_kernel_bundle": summary, "usb_module_plan": self.plan,
                  "usb_module_header": {"bytes": len(header), "sha256": consumer.sha(header)},
                  "artifacts": {"init": {"bytes": len(init), "sha256": consumer.sha(init)}}}
        actual, _ = consumer.check_cpufreq_runtime_payloads(output, record, self.pin, usb_reference=True)
        self.assertEqual(actual, summary)
        (output / "usb-module-plan.h").write_bytes(header + b"changed\n")
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(output, record, self.pin, usb_reference=True)
        (output / "usb-module-plan.h").write_bytes(header)
        bad = dict(modules); bad["tcpm.ko"] += b"changed"
        bad_archive = consumer.replace_usb_cpufreq_payloads(original, init, bad)
        (output / "initramfs.cpio.gz").write_bytes(gzip.compress(bad_archive, mtime=0))
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(output, record, self.pin, usb_reference=True)

    @staticmethod
    def _encode_fdt(nodes):
        tree = {"props": {}, "children": {}}
        for path, props in nodes.items():
            node = tree
            for part in path.strip("/").split("/") if path != "/" else ():
                node = node["children"].setdefault(part, {"props": {}, "children": {}})
            node["props"] = props
        names = sorted({name for props in nodes.values() for name in props})
        strings_buf, offsets = bytearray(), {}
        for name in names:
            offsets[name] = len(strings_buf)
            strings_buf.extend(name.encode("ascii") + b"\0")
        structure = bytearray()
        def aligned(raw):
            structure.extend(raw)
            structure.extend(b"\0" * (-len(structure) % 4))
        def emit(name, node):
            structure.extend(struct.pack(">I", 1))
            aligned(name.encode("ascii") + b"\0")
            for key, value in sorted(node["props"].items()):
                structure.extend(struct.pack(">3I", 3, len(value), offsets[key]))
                aligned(value)
            for child, subtree in sorted(node["children"].items()):
                emit(child, subtree)
            structure.extend(struct.pack(">I", 2))
        emit("", tree)
        structure.extend(struct.pack(">I", 9))
        reserve = struct.pack(">2Q", 0, 0)
        struct_off = 40 + len(reserve)
        str_off = struct_off + len(structure)
        total = str_off + len(strings_buf)
        header = struct.pack(">10I", 0xD00DFEED, total, struct_off, str_off, 40, 17, 16, 0, len(strings_buf), len(structure))
        return header + reserve + bytes(structure) + bytes(strings_buf)

    def _full_board_cpufreq_dtb_pair(self, *, usb_enabled):
        import adc5_dt_declarations as declarations
        pack = lambda *vals: struct.pack(">" + "I" * len(vals), *vals)
        nodes = {}
        for d in (tsens.dt_nodes(), cpu.dt_nodes()):
            for k, v in d.items():
                nodes.setdefault(k, {}).update(copy.deepcopy(v))

        def ensure_ancestors(path):
            parts = path.strip("/").split("/") if path != "/" else []
            for idx in range(1, len(parts) + 1):
                nodes.setdefault("/" + "/".join(parts[:idx]), {})

        # Root, chosen, aliases, timer
        nodes.setdefault("/reserved-memory", {})
        nodes[consumer.CPUFREQ_L3_NODE]["status"] = b"okay\0"
        nodes["/"]["model"] = consumer.CPUFREQ_MODEL.encode() + b"\0"
        nodes["/chosen"]["tb371fc,qemu-consumer-profile"] = consumer.CPUFREQ_PROFILE.encode() + b"\0"
        nodes["/aliases"] = {
            "i2c3": b"/soc@0/geniqup@9c0000/i2c@98c000\0",
            "i2c5": b"/soc@0/geniqup@9c0000/i2c@994000\0",
            "i2c11": b"/soc@0/geniqup@ac0000/i2c@a8c000\0",
        }
        nodes["/timer"] = {
            "compatible": b"arm,armv8-timer\0",
            "interrupts": pack(1, 13, 65288, 1, 14, 65288, 1, 11, 65288, 1, 12, 65288),
        }

        # GIC, PDC, TLMM, SPMI, HWEN, KTZ, Panel, MM8013
        ensure_ancestors("/soc@0/intc")
        nodes["/soc@0/intc"] = {"compatible": b"arm,gic-v3\0", "phandle": pack(2), "#interrupt-cells": pack(3)}
        ensure_ancestors(consumer.PDC_NODE)
        nodes[consumer.PDC_NODE] = {
            "compatible": b"qcom,sm8250-pdc\0qcom,pdc\0",
            "reg": pack(0, 0x0b220000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60),
            "qcom,pdc-ranges": pack(0, 480, 94, 94, 609, 31, 125, 63, 1, 126, 716, 12),
            "#interrupt-cells": pack(2),
            "interrupt-parent": pack(2),
            "interrupt-controller": b"",
            "phandle": pack(3),
        }
        ensure_ancestors("/soc@0/pinctrl@f100000/hwen-active")
        ensure_ancestors("/soc@0/pinctrl@f100000/panel-te")
        ensure_ancestors("/soc@0/pinctrl@f100000/panel-bl")
        nodes["/soc@0/pinctrl@f100000"].update({
            "compatible": b"qcom,sm8250-pinctrl\0",
            "gpio-controller": b"",
            "wakeup-parent": pack(3),
            "post-init-providers": pack(3),
            "phandle": pack(20),
        })
        nodes["/soc@0/pinctrl@f100000/hwen-active"] = {"pins": b"gpio54\0", "function": b"gpio\0", "phandle": pack(21)}
        nodes["/soc@0/pinctrl@f100000/panel-te"] = {"pins": b"gpio66\0", "phandle": pack(22)}
        nodes["/soc@0/pinctrl@f100000/panel-bl"] = {"pins": b"gpio33\0gpio77\0gpio78\0", "phandle": pack(23)}
        nodes["/regulator-ktz-hwen"] = {
            "compatible": b"regulator-fixed\0",
            "gpio": pack(20, 54, 0),
            "startup-delay-us": pack(150),
            "regulator-boot-on": b"",
            "regulator-always-on": b"",
            "enable-active-high": b"",
            "pinctrl-0": pack(21),
            "status": b"okay\0",
            "phandle": pack(24),
        }
        for bus_path, node_name, ph, extra in (
            ("/soc@0/geniqup@9c0000/i2c@98c000", "battery@55", None, {"compatible": b"mitsumi,mm8013\0", "reg": pack(0x55)}),
            ("/soc@0/geniqup@9c0000/i2c@994000", "backlight@11", 25,
             {"compatible": b"lenovo,tb371fc-ktz8866\0", "reg": pack(0x11), "hwen-supply": pack(24), "lenovo,primary-backlight": b""}),
            ("/soc@0/geniqup@ac0000/i2c@a8c000", "backlight@11", 26,
             {"compatible": b"lenovo,tb371fc-ktz8866\0", "reg": pack(0x11), "hwen-supply": pack(24)}),
        ):
            ensure_ancestors(bus_path + "/" + node_name)
            if ph is not None:
                extra["phandle"] = pack(ph)
            nodes[bus_path + "/" + node_name] = extra
        nodes["/panel"] = {
            "compatible": b"lenovo,tb371fc-tianma-nt36532\0",
            "pinctrl-0": pack(22, 23),
            "backlight": pack(25),
        }

        # LLCC
        bases = (0x09200000, 0x09280000, 0x09300000, 0x09380000, 0x09600000)
        ensure_ancestors(consumer.LLCC_NODE)
        nodes[consumer.LLCC_NODE] = {
            "compatible": b"qcom,sm8250-llcc\0",
            "reg": b"".join(pack(0, b, 0, 0x50000) for b in bases),
            "reg-names": b"llcc0_base\0llcc1_base\0llcc2_base\0llcc3_base\0llcc_broadcast_base\0",
        }

        # SPMI + ADC5 28 channels
        ensure_ancestors("/soc@0/spmi@c440000")
        nodes["/soc@0/spmi@c440000"].update({
            "compatible": b"qcom,spmi-pmic-arb\0",
            "interrupts-extended": pack(3, 1, 4),
        })
        for idx_ep, (sid, _, _) in enumerate(consumer.ADC5_MULTI_ENDPOINTS):
            ep = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100"
            ensure_ancestors(ep)
            nodes[ep] = {
                "compatible": b"qcom,spmi-adc5\0",
                "reg": pack(0x3100),
                "#address-cells": pack(1),
                "#size-cells": pack(0),
                "#io-channel-cells": pack(1),
                "interrupts": pack(sid, 0x31, 0, 1),
                "phandle": pack(40 + idx_ep),
            }
        for sid, selector, _, label in consumer.ADC5_28_CHANNELS:
            ch_node = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100/channel@{selector:x}"
            ensure_ancestors(ch_node)
            props = {"reg": pack(selector), "label": label.encode() + b"\0"}
            if selector in (0, 1):
                props["qcom,pre-scaling"] = pack(1, 1)
            nodes[ch_node] = props
        for k, v in declarations.added_nodes().items():
            ensure_ancestors(k)
            nodes[k] = copy.deepcopy(v)

        # USB providers (including FSA4480 sbu_mux)
        for _, node, _, _, compatible in consumer.USB_PROVIDERS:
            ensure_ancestors(node)
            nodes[node]["compatible"] = compatible.encode() + b"\0"
        wrapper, core, hs, ss, vbus, typec, _, _ = (row[1] for row in consumer.USB_PROVIDERS)
        nodes[hs]["phandle"] = pack(60)
        nodes[ss]["phandle"] = pack(61)
        nodes[vbus]["phandle"] = pack(62)
        nodes[core].update({
            "dr_mode": b"otg\0",
            "usb-role-switch": b"",
            "phy-names": b"usb2-phy\0usb3-phy\0",
            "phys": pack(60, 61, 0),
        })
        nodes[typec]["vdd-vbus-supply"] = pack(62)
        ensure_ancestors(typec + "/connector")
        nodes[typec + "/connector"] = {
            "compatible": b"usb-c-connector\0",
            "power-role": b"dual\0",
            "data-role": b"dual\0",
        }

        # Six ICC consumers + UFS
        ensure_ancestors(consumer.CPUFREQ_UFS_NODE)
        nodes[consumer.CPUFREQ_UFS_NODE].setdefault("status", b"okay\0")
        for node in consumer.CPUFREQ_ICC_DISABLED_CONSUMERS:
            ensure_ancestors(node)
            if usb_enabled and node == consumer.CPUFREQ_USB_CONSUMER:
                nodes[node].pop("status", None)
            else:
                nodes[node]["status"] = b"disabled\0"

        # Construct matching Round 17 baseline DTB before PDC/ADC28/TSENS/CPUFreq overlay deltas
        before = copy.deepcopy(nodes)
        before["/"]["model"] = consumer.PROFILE_MODELS[consumer.PROFILE].encode() + b"\0"
        before["/chosen"]["tb371fc,qemu-consumer-profile"] = consumer.PROFILE.encode() + b"\0"
        for k in list(consumer.TSENS_CHOSEN.values()) + list(consumer.CPUFREQ_CHOSEN.keys()):
            before["/chosen"].pop(k, None)
        before["/regulator-ktz-hwen"]["status"] = b"disabled\0"
        before["/timer"]["interrupts"] = pack(1, 13, 65288, 1, 14, 65288, 1, 11, 65288, 1, 10, 65288)
        for k in declarations.added_nodes():
            before.pop(k, None)
        ensure_ancestors("/reserved-memory")
        before[consumer.PDC_OLD_NODE] = copy.deepcopy(before.pop(consumer.PDC_NODE))
        before[consumer.PDC_OLD_NODE]["reg"] = pack(0, 0x808c0000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60)
        before[consumer.PDC_OLD_NODE]["phandle"] = pack(1)
        before[consumer.PDC_SHIM_NODE] = {"reg": pack(0, 0x808c0000, 0, 0x30000), "no-map": b""}
        before["/soc@0/spmi@c440000"]["interrupts-extended"] = pack(1, 1, 4)
        before["/soc@0/pinctrl@f100000"]["wakeup-parent"] = pack(1)
        before["/soc@0/pinctrl@f100000"]["post-init-providers"] = pack(1)
        before[consumer.CPUFREQ_L3_NODE]["status"] = b"disabled\0"
        for node in consumer.CPUFREQ_ICC_DISABLED_CONSUMERS:
            if node == consumer.CPUFREQ_USB_CONSUMER:
                before[node].pop("status", None)
            else:
                before[node]["status"] = b"okay\0"

        return self._encode_fdt(before), self._encode_fdt(nodes), before, nodes

    def test_real_generated_dtb_admits_ufs_usb_and_usb_plus_ufs_and_rejects_misconfigurations(self):
        base_ufs_bytes, ufs_dtb_bytes, _, _ = self._full_board_cpufreq_dtb_pair(usb_enabled=False)
        base_usb_bytes, usb_dtb_bytes, before_usb, nodes_usb = self._full_board_cpufreq_dtb_pair(usb_enabled=True)
        self.assertEqual(base_ufs_bytes, base_usb_bytes)

        baseline_path = self.root / "round17-baseline.dtb"
        ufs_dtb_path = self.root / "consumer-ufs-only.dtb"
        usb_dtb_path = self.root / "consumer-usb-enabled.dtb"
        baseline_path.write_bytes(base_ufs_bytes)
        ufs_dtb_path.write_bytes(ufs_dtb_bytes)
        usb_dtb_path.write_bytes(usb_dtb_bytes)

        # 1. UFS-only / CPUFreq-only DTB admission
        ufs_contract = consumer.check_dtb(ufs_dtb_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=False)
        self.assertEqual(ufs_contract["cpufreq_reference"]["ufs_node"], consumer.CPUFREQ_UFS_NODE)

        # 2. USB-only and USB+UFS DTB admission (both check_dtb with usb_reference=True and check_usb_reference_dtb)
        usb_base_contract = consumer.check_dtb(usb_dtb_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=True)
        usb_provider_contract = consumer.check_usb_reference_dtb(usb_dtb_path)
        self.assertEqual(usb_base_contract["cpufreq_reference"]["ufs_node"], consumer.CPUFREQ_UFS_NODE)
        self.assertEqual(len(usb_provider_contract["providers"]), 8)

        # 3. Cross-mode & misconfigured DTB rejections on real binary DTBs
        with self.assertRaisesRegex(ValueError, "remain enabled"):
            consumer.check_dtb(ufs_dtb_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=True)
        with self.assertRaisesRegex(ValueError, "USB provider declaration differs: wrapper"):
            consumer.check_usb_reference_dtb(ufs_dtb_path)
        with self.assertRaisesRegex(ValueError, "enabled-to-disabled"):
            consumer.check_dtb(usb_dtb_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=False)

        crypto_enabled = copy.deepcopy(nodes_usb)
        crypto_enabled["/soc@0/crypto@1dfa000"]["status"] = b"okay\0"
        bad_crypto_path = self.root / "bad-crypto-enabled.dtb"
        bad_crypto_path.write_bytes(self._encode_fdt(crypto_enabled))
        with self.assertRaisesRegex(ValueError, "enabled-to-disabled"):
            consumer.check_dtb(bad_crypto_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=True)

        ufs_disabled = copy.deepcopy(nodes_usb)
        ufs_disabled[consumer.CPUFREQ_UFS_NODE]["status"] = b"disabled\0"
        bad_ufs_path = self.root / "bad-ufs-disabled.dtb"
        bad_ufs_path.write_bytes(self._encode_fdt(ufs_disabled))
        with self.assertRaisesRegex(ValueError, "UFS reference node"):
            consumer.check_dtb(bad_ufs_path, baseline_path, consumer.CPUFREQ_PROFILE, usb_reference=True)

    def test_cpufreq_dts_overlay_cpp_separates_usb_disable_from_usb_reference(self):
        import shutil
        import subprocess
        cpp = shutil.which("cpp")
        self.assertIsNotNone(cpp)
        dts_path = (consumer.REPO / "mainline-port/arch/arm64/boot/dts/qcom" / consumer.CPUFREQ_DTS)
        raw_lines = [line for line in dts_path.read_text().splitlines() if not line.startswith("#include ")]
        stripped_dts = self.root / "overlay-only.dts"
        stripped_dts.write_text("\n".join(raw_lines) + "\n")
        off_pp = subprocess.check_output(
            [cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp", str(stripped_dts)],
            text=True,
        )
        on_pp = subprocess.check_output(
            [cpp, "-nostdinc", "-undef", "-D__DTS__", "-DCONSUMER_USB_REFERENCE=1",
             "-x", "assembler-with-cpp", str(stripped_dts)],
            text=True,
        )
        self.assertIn("&{/soc@0/usb@a6f8800}", off_pp)
        self.assertNotIn("&{/soc@0/usb@a6f8800}", on_pp)
        for other in ("/soc@0/crypto@1dfa000", "/soc@0/pmu@9091000", "/soc@0/pmu@90b6400",
                      "/soc@0/video-codec@aa00000", "/soc@0/display-subsystem@ae00000"):
            self.assertIn(f"&{{{other}}}", off_pp)
            self.assertIn(f"&{{{other}}}", on_pp)



class UsbSyntheticModelInputTests(unittest.TestCase):
    """Ordinary files/FDs; fake guest boundaries do not qualify a device."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def configuration(self):
        return consumer.usb_model_input_configuration(
            True, consumer.CPUFREQ_PROFILE, usb_reference=True, ufs_reference=True)

    def build_record(self):
        return {"build_completed": True, "profile": consumer.CPUFREQ_PROFILE,
                "ufs_reference_configuration": consumer.ufs_reference_configuration(True, consumer.CPUFREQ_PROFILE),
                "usb_reference_configuration": consumer.usb_reference_configuration(True, consumer.CPUFREQ_PROFILE),
                "usb_model_input_configuration": self.configuration(),
                "usb_model_input": {"bytes": 256, "sha256": consumer.USB_MODEL_INPUT_SHA}}

    def test_public_seed_identity_and_explicit_combined_scope(self):
        raw = consumer.usb_model_input_bytes()
        self.assertEqual(len(raw), 256)
        self.assertEqual(consumer.sha(raw),
                         "076161a2387e62d3e9379734d0230d0ab0f77a9b7378d986a93b72e060cf593c")
        self.assertEqual(raw[0xac:0xb0], b"\x87\x69\xef\xbe")
        config = self.configuration()
        self.assertTrue(config["synthetic_input"])
        self.assertFalse(config["physical_hardware_tested"])
        self.assertFalse(config["ps5169_reset_image_measured"])
        self.assertIsNone(consumer.usb_model_input_configuration(
            False, consumer.PROFILE, usb_reference=False, ufs_reference=False))
        for enabled, profile, usb, ufs in (
                (1, consumer.CPUFREQ_PROFILE, True, True),
                (True, consumer.PROFILE, True, True),
                (True, consumer.CPUFREQ_PROFILE, False, True),
                (True, consumer.CPUFREQ_PROFILE, True, False)):
            with self.subTest(enabled=enabled, profile=profile, usb=usb, ufs=ufs), self.assertRaises(ValueError):
                consumer.usb_model_input_configuration(
                    enabled, profile, usb_reference=usb, ufs_reference=ufs)

    def test_build_run_input_binding_rejects_missing_false_and_relabelled_values(self):
        good = self.build_record()
        options = dict(usb_reference=True, ufs_reference=True)
        self.assertEqual(consumer.bind_usb_model_input_configuration(
            True, consumer.CPUFREQ_PROFILE, good, **options), self.configuration())
        self.assertIsNone(consumer.bind_usb_model_input_configuration(
            False, consumer.CPUFREQ_PROFILE, {}, **options))
        bad = []
        for key in ("usb_model_input_configuration", "usb_model_input"):
            changed = copy.deepcopy(good); changed.pop(key); bad.append(changed)
        for key, value in (("physical_hardware_tested", 0), ("synthetic_input", 1),
                           ("ps5169_revision", 0), ("public_fixture_commit", "0" * 40)):
            changed = copy.deepcopy(good)
            changed["usb_model_input_configuration"][key] = value; bad.append(changed)
        changed = copy.deepcopy(good); changed["usb_model_input"]["bytes"] = 255; bad.append(changed)
        changed = copy.deepcopy(good); changed["usb_model_input"]["sha256"] = "0" * 64; bad.append(changed)
        for candidate in bad:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                consumer.bind_usb_model_input_configuration(
                    True, consumer.CPUFREQ_PROFILE, candidate, **options)
        with self.assertRaises(ValueError):
            consumer.bind_usb_model_input_configuration(
                False, consumer.CPUFREQ_PROFILE, good, **options)

    def test_leaf_is_separate_and_snapshot_rejects_same_bytes_on_another_inode(self):
        artifacts, out = self.root / "inputs", self.root / "run"
        artifacts.mkdir(); out.mkdir()
        ident = consumer.build_usb_model_input(artifacts)
        self.assertEqual(set(path.name for path in artifacts.iterdir()), {consumer.USB_MODEL_INPUT_NAME})
        snapshot = consumer.snapshot_usb_model_input(artifacts, out)
        try:
            record = {"guest_checks_completed": False, "error": "unrelated strict L3 rejection",
                      "usb_model_input": ident, "usb_model_input_snapshot": ident}
            self.assertTrue(consumer.retain_usb_model_input(record, snapshot, artifacts))
            path = snapshot["path"]
            path.unlink(); path.write_bytes(consumer.usb_model_input_bytes())
            self.assertEqual(Path(consumer.descriptor_path(snapshot["fd"])).read_bytes(),
                             consumer.usb_model_input_bytes())
            self.assertFalse(consumer.retain_usb_model_input(record, snapshot, artifacts))
            self.assertFalse(record["guest_checks_completed"])
            self.assertEqual(record["error"], "unrelated strict L3 rejection")
            self.assertIn("replaced", record["usb_model_input_retention"]["error"])
        finally:
            os.close(snapshot["fd"])

    def test_input_file_rejects_wrong_bytes_size_and_symlink(self):
        path = self.root / consumer.USB_MODEL_INPUT_NAME
        raw = consumer.usb_model_input_bytes()
        for bad in (raw[:-1], raw + b"\0", bytes(256), raw[:0xac] + b"\0" + raw[0xad:]):
            path.write_bytes(bad)
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                consumer.read_usb_model_input(path)
        path.write_bytes(raw)
        alias = self.root / "alias"; alias.symlink_to(path)
        with self.assertRaises(OSError):
            consumer.read_usb_model_input(alias)

    def test_command_keeps_original_argv_and_exact_six_plus_one_descriptor_binding(self):
        kwargs = dict(profile=consumer.CPUFREQ_PROFILE, pdc_trace=Path("/trace"),
                      tsens_configuration=tsens.CONFIG, ufs_disk=Path("/owned/lun0.raw"),
                      usb_reference=True)
        old = consumer.command(Path("/qemu"), Path("/inputs"), **kwargs)
        path = Path("/owned/usb-ps5169-handoff.bin")
        new = consumer.command(Path("/qemu"), Path("/inputs"), usb_model_input=path, **kwargs)
        self.assertEqual(new[:-6], old)
        self.assertEqual(new[-6:], ["-global", "ps5169-reference.handoff-file=" + str(path),
                                   "-global", "ps5169-reference.firmware-powered=on",
                                   "-global", "dio4480-reference.firmware-powered=on"])
        snapshot = {"path": path, "fd": 9}
        bound = consumer.bind_usb_model_input_descriptor(new, snapshot)
        self.assertEqual(bound[:-6], old)
        self.assertEqual(bound[-5], "ps5169-reference.handoff-file=/proc/self/fd/9")
        original = (3, 4, 5, 6, 7, 8)
        self.assertEqual(consumer.usb_model_input_descriptors(original, 9), (*original, 9))
        for prior, extra in ((original[:-1], 9), ((*original, 10), 9),
                             ((3, 4, 5, 6, 7, 7), 9), (original, 8),
                             (original, True), (original, 2), (list(original), 9)):
            with self.subTest(prior=prior, extra=extra), self.assertRaises(ValueError):
                consumer.usb_model_input_descriptors(prior, extra)
        for argv in (old, new + new[-6:-4],
                     [value.replace(str(path), "/other") for value in new]):
            with self.assertRaises(ValueError):
                consumer.bind_usb_model_input_descriptor(argv, snapshot)

    def test_explicit_guard_selection_binds_actual_bytes_and_default_stays_old(self):
        # Authored ELF/source/guard bytes exercise identity selection only.
        # Neither guard fixture is imported and the git boundary is simulated.
        source, qemu = self.root / "source", self.root / "qemu"
        guard, board = source / "tb371fc/scripts/model_only.py", source / "hw/arm/lenovo-tb371fc.c"
        guard.parent.mkdir(parents=True); board.parent.mkdir(parents=True)
        old_raw, new_raw = b"old guard fixture", b"new guard fixture"
        qemu.write_bytes(b"not executed"); board.write_bytes(b"board fixture")
        contract = {"schema": consumer.QEMU_CONTRACT_SCHEMA, "repository": "cyjin-yl/qemu-tb371fc",
                    "source_commit": "1" * 40, "source_tree": "2" * 40,
                    "qemu_sha256": consumer.sha(qemu.read_bytes()), "qemu_bytes": qemu.stat().st_size,
                    "board_sha256": consumer.sha(board.read_bytes()), "model_only_sha256": consumer.sha(new_raw)}
        def git_revision(argv, **kwargs):
            self.assertEqual(argv[:3], ["git", "-C", str(source)])
            if argv[3:5] == ["cat-file", "blob"]:
                self.assertEqual(argv[5], f"{contract['source_commit']}:hw/arm/lenovo-tb371fc.c")
                return SimpleNamespace(stdout=board.read_bytes())
            self.assertEqual(argv[3], "rev-parse")
            if argv[4].endswith("^{tree}"):
                self.assertEqual(argv[4], f"{contract['source_commit']}^{{tree}}")
                return SimpleNamespace(stdout=contract["source_tree"] + "\n")
            self.assertEqual(argv[4], "HEAD")
            return SimpleNamespace(stdout=contract["source_commit"] + "\n")
        with mock.patch.object(consumer, "MODEL_ONLY_SHA", consumer.sha(old_raw)), \
             mock.patch.object(consumer, "USB_MODEL_INPUT_GUARD_SHA", consumer.sha(new_raw)), \
             mock.patch.object(consumer, "QEMU_SHA", contract["qemu_sha256"]), \
             mock.patch.object(consumer, "QEMU_BOARD_SHA", contract["board_sha256"]), \
             mock.patch.object(consumer, "QEMU_SOURCE_COMMIT", contract["source_commit"]), \
             mock.patch.object(consumer.subprocess, "run", side_effect=git_revision):
            guard.write_bytes(new_raw)
            selected = {"contract": consumer.validate_qemu_contract(contract)}
            actual = consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=selected)
            self.assertEqual(actual["model_only_guard"]["sha256"], consumer.sha(new_raw))
            with self.assertRaisesRegex(ValueError, "canonical model-only"):
                consumer.verify_qemu_identity(qemu, source, guard)
            guard.write_bytes(old_raw)
            self.assertEqual(consumer.verify_qemu_identity(qemu, source, guard)["model_only_guard"]["sha256"],
                             consumer.sha(old_raw))
            with self.assertRaisesRegex(ValueError, "canonical model-only"):
                consumer.verify_qemu_identity(qemu, source, guard, artifact_contract=selected)
            with self.assertRaises(ValueError):
                consumer.validate_qemu_contract(dict(contract, model_only_sha256="f" * 64))

    def test_synthetic_mode_rejects_absent_or_old_guard_contract_before_launch(self):
        old = existing.ConsumerAcceptanceTests()
        contract = old._artifact_contract()
        for selected in (None, contract):
            with self.subTest(contract_present=selected is not None), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); artifacts = root / "inputs"; artifacts.mkdir()
                (artifacts / "build.json").write_text(json.dumps(self.build_record()))
                contract_path = root / "contract.json"
                if selected is not None:
                    contract_path.write_text(json.dumps(selected))
                args = SimpleNamespace(
                    output=root / "run", artifacts=artifacts, qemu=root / "not-executed",
                    qemu_source=root / "source", timeout=600, diagnostics=False,
                    usb_reference=True, ufs_reference=True, usb_synthetic_model_inputs=True,
                    qemu_contract=contract_path if selected is not None else None,
                    qemu_contract_sha256=consumer.sha(contract_path.read_bytes()) if selected is not None else None)
                with mock.patch.object(consumer.subprocess, "run") as process, \
                     self.assertRaisesRegex(ValueError, "explicit contract"):
                    consumer.run_guest(args)
                process.assert_not_called()
                report = json.loads((args.output / "run.json").read_text())
                self.assertNotIn("qemu_launch_attempted", report)
                self.assertFalse(report["guest_checks_completed"])

    def _run_synthetic_input_case(self, replace_snapshot):
        # Real private input files and descriptor binding; source/DT/bundle and
        # the guest subprocess are authored fixtures, never qualification.
        bundle = self.root / "bundle"; bundle.mkdir()
        manifest, pin = bundle_fixture(bundle)
        plan = consumer.usb_module_plan(manifest)
        raw = serial_fixture(plan, pin)
        old = existing.ConsumerAcceptanceTests(); old.setUp()
        self.addCleanup(old.doCleanups)
        args = old._run_fixture(self.root, raw.decode())
        args.usb_reference = args.ufs_reference = args.usb_synthetic_model_inputs = True
        args.icc_bundle_sha256 = pin
        args.qemu_contract = self.root / "contract.json"
        args.qemu_contract_sha256 = "2" * 64
        build = json.loads((args.artifacts / "build.json").read_text())
        build.update(self.build_record(), tsens_reference_configuration=tsens.CONFIG,
                     usb_dt_contract={"fixture": True})
        build["usb_model_input"] = consumer.build_usb_model_input(args.artifacts)
        (args.artifacts / "build.json").write_text(json.dumps(build))
        source_bytes = b"ordinary source identity fixture\n"
        for name in ("hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c",
                     "hw/misc/qcom-devfreq-fw.c", "hw/intc/qcom-pdc.c",
                     "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
                     "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                     "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events"):
            path = args.qemu_source / name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source_bytes)
        events = []
        original_guard = consumer.load_guard.return_value.validate_command
        def guard_fixture(argv):
            value = next(value for value in argv if value.startswith("ps5169-reference.handoff-file="))
            path = Path(value.split("=", 1)[1])
            self.assertFalse(str(path).startswith("/proc/"))
            self.assertEqual(consumer.read_usb_model_input(path), build["usb_model_input"])
            events.append("guard-original-file")
            original_guard(argv)
        original_run = consumer.subprocess.run.side_effect
        def simulated(argv, stdout, **kwargs):
            self.assertEqual(events, ["guard-original-file"])
            events.append("spawn-bound")
            path = next(value.split("=", 1)[1] for value in argv
                        if value.startswith("ps5169-reference.handoff-file="))
            self.assertTrue(path.startswith("/proc/self/fd/"))
            trace_desc = argv[argv.index("-D") + 1]
            self.assertTrue(trace_desc.startswith("/proc/self/fd/"))
            fds = kwargs["pass_fds"]
            self.assertEqual(len(fds), 8)
            self.assertEqual(len(set(fds)), 8)
            self.assertIn(int(trace_desc.rsplit("/", 1)[1]), fds[:-1])
            self.assertEqual(int(path.rsplit("/", 1)[1]), fds[-1])
            self.assertEqual(Path(path).read_bytes(), consumer.usb_model_input_bytes())
            if replace_snapshot:
                named = args.output / "usb-model-input" / consumer.USB_MODEL_INPUT_NAME
                named.unlink(); named.write_bytes(b"replacement")
                self.assertEqual(Path(path).read_bytes(), consumer.usb_model_input_bytes())
            (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
            return original_run(argv, stdout, **kwargs)
        with contextlib.ExitStack() as stack:
            for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                stack.enter_context(mock.patch.object(consumer, key, consumer.sha(source_bytes)))
            stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={
                "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                "tsens_reference": {"configuration": tsens.CONFIG}, "cpufreq_reference": {}}))
            stack.enter_context(mock.patch.object(consumer, "check_usb_reference_dtb", return_value={"fixture": True}))
            stack.enter_context(mock.patch.object(consumer, "check_cpufreq_runtime_payloads",
                return_value=({"usb_module_plan": plan}, {"config": b"authored config fixture"})))
            stack.enter_context(mock.patch.object(consumer, "check_ufs_kernel_config", return_value={"fixture": True}))
            stack.enter_context(mock.patch.object(consumer, "verify_cpufreq_bundle_retained"))
            stack.enter_context(mock.patch.object(consumer, "load_guard",
                return_value=SimpleNamespace(validate_command=guard_fixture)))
            stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=simulated))
            stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                side_effect=ValueError("fixture CPUFreq strict floor rejection")))
            error = "USB model-input retention failed" if replace_snapshot else "strict floor"
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, error):
                consumer.run_guest(args)
        report = json.loads((args.output / "run.json").read_text())
        launch = json.loads((args.output / "launch.json").read_text())
        self.assertEqual(events, ["guard-original-file", "spawn-bound"])
        self.assertFalse(report["guest_checks_completed"])
        self.assertIn(error, report["error"])
        self.assertEqual(set(report["launch_fds"]),
                         {"Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb"})
        trace_fd = int(launch["argv"][launch["argv"].index("-D") + 1].rsplit("/", 1)[1])
        old_base = {report["qemu_fd"], report["ufs_fixture_fd"], trace_fd, *report["launch_fds"].values()}
        self.assertEqual(len(old_base), 7)
        self.assertNotIn(report["usb_model_input_fd"], old_base)
        self.assertEqual(set(args.boundary_observations["pass_fds"]), old_base | {report["usb_model_input_fd"]})
        for key in ("usb_model_input_configuration", "usb_model_input",
                    "usb_model_input_snapshot", "usb_model_input_fd"):
            self.assertEqual(launch[key], report[key])
        self.assertNotIn("usb_model_input_retention", launch)
        self.assertEqual(report["usb_model_input_retention"]["verified"], not replace_snapshot)
        self.assertEqual(report["usb_reference"]["passed"], not replace_snapshot)
        for fd in args.boundary_observations["pass_fds"]:
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_real_owned_seventh_fd_retains_usb_without_promoting_strict_l3(self):
        self._run_synthetic_input_case(False)

    def test_changed_model_input_prevents_usb_completion_and_closes_all_fds(self):
        self._run_synthetic_input_case(True)


if __name__ == "__main__":
    unittest.main()
