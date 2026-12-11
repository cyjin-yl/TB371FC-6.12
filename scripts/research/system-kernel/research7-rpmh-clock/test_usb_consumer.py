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


if __name__ == "__main__":
    unittest.main()
