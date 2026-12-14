#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned same-N Venus runtime fixtures; no compiler, QEMU or guest executes.

Real admission/config/Image IKCONFIG, DAG/four headers, ELF shape, complete newc,
named-source retention, the three shared protocol cores and the fixed memory
decoder operate on authored inputs. CMS/modinfo/depmod claims, compiler outputs,
DT decoding, QEMU/source qualification and the global strict verdict are explicit
fixture boundaries. Successful module receipts never prove a Venus probe.
"""
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_venus_core_bundle as fixture
import test_native_venus_consumer as observer
import test_l3_icc_memory_snapshot_extract as extraction
import test_native_videocc_consumer as videocc
import test_native_mdss_consumer as mdss
import test_native_qce_bwmon_consumer as native
import test_mm8013_ktz_consumer as legacy
import test_usb_consumer as usb
import test_cpufreq_consumer as cpu

CONFIG = "native_venus_configuration"
PLAN = "native_venus_plan"
BINDING = "native_venus_compile_headers"
RESULT = "native_venus_observation"
MACRO = "CONSUMER_NATIVE_VENUS"
STRICT_ERROR = "selected CPU transition lacks the derived L3 request; authored global control-flow rejection"
OPTIONS = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True,
               l3_icc_memory_snapshot_inputs=True, l3_icc_memory_snapshot_extract=True,
               native_videocc=True, native_venus=True)
FALSE_FIELDS = ("passed", "qualified", "runtime_qualified", "probe_result_available",
                "native_probe_qualified", "firmware_loading_qualified", "pas9_qualified",
                "hfi_initialization_qualified", "physical_or_guest_qualification", "live_seq0_associated")
DT_FIELDS = {
    "check_usb_reference_dtb": ("usb_dt_contract", {"authored_dt_boundary": "USB"}),
    "check_native_qbw_dtb": ("native_qce_bwmon_dt", {"authored_dt_boundary": "QCE/BWMON"}),
    "check_native_mdss_dtb": ("native_mdss_dt", {"authored_dt_boundary": "MDSS"}),
    "check_native_videocc_dtb": ("native_videocc_dt", {"authored_dt_boundary": "VIDEOCC"}),
}


def make_bundle(root, helper_count=3):
    """N=29+helper_count is authored data, never a prediction of actual N."""
    root.mkdir()
    record, _ = fixture.fixture(root, helper_count=helper_count)
    wanted = {**mdss.REQUIRED, **dict.fromkeys(consumer.UFS_CONFIG_KEYS, "y"),
              "CONFIG_SM_VIDEOCC_8250": "y"}
    config = (root / "config").read_bytes()
    prefixes = tuple((key + "=").encode("ascii") for key in wanted)
    disabled = {("# " + key + " is not set").encode("ascii") for key in wanted}
    config = b"\n".join(line for line in config.splitlines()
                         if not line.startswith(prefixes) and line not in disabled) + b"\n"
    config += "".join(key + "=" + value + "\n" for key, value in wanted.items()).encode("ascii")
    fixture.msm.replace_config(root, record, config)
    record["l3_memory_snapshot"] = fixture.memory.memory_claim(config)
    record["venus_core_inputs"]["effective_config"] = {"bytes": len(config), "sha256": consumer.sha(config)}
    required_builtin = (*mdss.BUILTIN, videocc.BUILTIN)
    builtin = (root / "modules.builtin").read_bytes()
    builtin = b"\n".join(line for line in builtin.splitlines()
                          if line.decode("ascii").removeprefix("kernel/") not in required_builtin) + b"\n"
    builtin += "".join(path + "\n" for path in required_builtin).encode("ascii")
    fixture.msm.replace_builtin(root, record, builtin)
    record["venus_core_inputs"]["modules_builtin"] = {"bytes": len(builtin), "sha256": consumer.sha(builtin)}
    return record, fixture.hash22.save_record(root, record)


class NativeVenusRuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.manifest, self.pin = make_bundle(self.bundle)
        original = consumer.HERE
        self.sources = self.root / "sources"
        self.sources.mkdir()
        for name in (*consumer.NATIVE_QBW_SOURCES, consumer.L3_ICC_MEMORY_EXTRACT_TRANSPORT):
            (self.sources / name).write_bytes((original / name).read_bytes())
        for name, expected in consumer.L3_ICC_MEMORY_EXTRACT_SOURCES.items():
            self.assertEqual(consumer.identity(self.sources / name), expected)
        patch = mock.patch.object(consumer, "HERE", self.sources)
        patch.start()
        self.addCleanup(patch.stop)

    def selection(self, enabled=True, **changes):
        values = dict(native_mdss=True, native_qce_bwmon=True, usb_reference=True,
                      ufs_reference=True, usb_model_inputs=True, sid=native.SID,
                      native_videocc=True, memory_inputs=True, memory_extract=True)
        values.update(changes)
        return consumer.native_venus_configuration(enabled, consumer.CPUFREQ_PROFILE, **values)

    @contextlib.contextmanager
    def dt_boundary(self):
        # These four old DT parsers have separate real-source tests. Here the
        # external DT decoding boundary is authored; no payload/parser is mocked.
        with contextlib.ExitStack() as stack:
            for name, (_, result) in DT_FIELDS.items():
                stack.enter_context(mock.patch.object(consumer, name, return_value=copy.deepcopy(result)))
            yield

    def owned_build(self, out, *, bundle=None, pin=None):
        bundle, pin = bundle or self.bundle, pin or self.pin
        out.mkdir(exist_ok=True)
        retained = out / "icc-bundle"
        shutil.copytree(bundle, retained)
        summary, raw = consumer.read_cpufreq_bundle(retained, pin, **fixture.OPTIONS)
        manifest = json.loads(raw["bundle.json"])
        plan = consumer.native_venus_root_plan(manifest, pin)
        inert = native.dummy_elf()
        probe = consumer.native_qbw_elf(inert)
        compiled = consumer.native_venus_compile_headers(manifest, plan, pin, probe)
        binding = {key: value for key, value in compiled.items() if key != "headers"}
        configs = consumer.native_venus_base_configurations(binding, native.SID)
        skeleton = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        selected = manifest["venus_core_inputs"]["selection"]["resolved_modules"]
        archive = consumer.replace_native_venus_payloads(
            skeleton, inert, {name: raw["modules/" + name] for name in selected}, inert, manifest, plan, pin)
        for name, data in {
                "Image": raw["Image"], "init": inert, consumer.NATIVE_QBW_PROBE: inert,
                "initramfs.cpio.gz": gzip.compress(archive, mtime=0),
                "consumer.dtb": b"authored complete-DT boundary", "round17-baseline.dtb": b"authored baseline",
                **compiled["headers"]}.items():
            (out / name).write_bytes(data)
        build = {
            "profile": consumer.CPUFREQ_PROFILE, "build_completed": True, "guest_started": False,
            "icc_kernel_bundle": summary, CONFIG: self.selection(), PLAN: plan, BINDING: binding,
            "native_venus_header": compiled["header_identities"]["native-venus-plan.h"],
            "native_venus_init": probe,
            "native_venus_sources": {"mm8013_ktz_consumer_init.c": consumer.identity(
                consumer.HERE / "mm8013_ktz_consumer_init.c")},
            "native_qce_bwmon_sources": consumer.native_qbw_sources(), "native_qce_bwmon_probe": probe,
            "native_mdss_kernel": consumer.check_native_mdss_kernel(raw),
            "native_videocc_configuration": consumer.native_videocc_configuration(
                True, consumer.CPUFREQ_PROFILE, native_mdss=True),
            "native_videocc_kernel": consumer.check_native_videocc_kernel(raw),
            "tsens_reference_configuration": usb.tsens.CONFIG,
            "ufs_reference_configuration": consumer.ufs_reference_configuration(True, consumer.CPUFREQ_PROFILE),
            "ufs_kernel_config": consumer.check_ufs_kernel_config(raw["config"]),
            "usb_model_input_configuration": consumer.usb_model_input_configuration(
                True, consumer.CPUFREQ_PROFILE, usb_reference=True, ufs_reference=True),
            "usb_model_input": consumer.build_usb_model_input(out),
            extraction.CONFIG_KEY: consumer.l3_icc_memory_extract_configuration(
                True, consumer.CPUFREQ_PROFILE, memory_inputs=True, native_mdss=True),
            extraction.INIT_KEY: probe,
            "inputs": {"init_source": consumer.identity(consumer.HERE / "mm8013_ktz_consumer_init.c"),
                       "new_signed_modules": len(selected), "old_modules_reused": 0},
            "artifacts": {name: consumer.identity(out / name) for name in (
                "Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")},
        }
        for segment, config_key, plan_key, header_key, filename in (
                ("usb", "usb_reference_configuration", "usb_module_plan", "usb_module_header", "usb-module-plan.h"),
                ("qbw", "native_qce_bwmon_configuration", "native_qce_bwmon_plan",
                 "native_qce_bwmon_header", "native-qce-bwmon-plan.h"),
                ("mdss", "native_mdss_configuration", "native_mdss_plan", "native_mdss_header", "native-mdss-plan.h")):
            build[config_key] = configs[segment]
            build[plan_key] = compiled["base_plans"][segment]
            build[header_key] = compiled["header_identities"][filename]
        build.update({key: copy.deepcopy(value) for key, value in DT_FIELDS.values()})
        # An explicitly authored successful command declaration for inert fixture
        # ELF bytes; not evidence that a compiler produced this program.
        argv = ["authored-compiler", "-D" + MACRO + "=1",
                "-D" + consumer.L3_ICC_MEMORY_EXTRACT_MACRO + "=1"]
        for filename in compiled["headers"]:
            argv.extend(("-include", str(out / filename)))
        argv.extend((str(consumer.HERE / "mm8013_ktz_consumer_init.c"), "-o", str(out / "init")))
        build["commands"] = [{"name": "compile-init", "exit_code": 0, "argv": argv}]
        self.save_build(out, build)
        return build, raw

    def save_build(self, out, build):
        (out / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")

    def payload(self, out, build, **changes):
        options = dict(OPTIONS)
        options.update(changes)
        with self.dt_boundary():
            return consumer.check_cpufreq_runtime_payloads(
                out, build, build["icc_kernel_bundle"]["manifest"]["sha256"], **options)

    def serial(self, build, *, module_error=None, pending=None):
        pin = build["icc_kernel_bundle"]["manifest"]["sha256"]
        raw = mdss.serial_fixture(
            build["usb_module_plan"], build["native_qce_bwmon_plan"], build[BINDING]["msm_root_plan"],
            build["native_mdss_plan"], pin, build["native_qce_bwmon_probe"])
        raw = raw.replace(b"module_profile=usb-qce-hash-bwmon-msm28-v1",
                          ("module_profile=" + consumer.VENUS_CORE_MODULE_PROFILE).encode("ascii"))
        venus = observer.transcript(build[PLAN], pin, module_error=module_error, pending=pending)
        prior = observer.old_receipts(build[PLAN])
        self.assertTrue(venus.startswith(prior))
        snapshot = extraction.snapshot_fixture(
            payload=b"TB371FC_L3_ICC_DIAGNOSTIC_V1 authored-runtime-fixture=1\n")
        return raw + cpu.ufs_serial_fixture() + venus[len(prior):] + extraction.envelope_fixture(snapshot)

    def captures(self, out, build):
        return (consumer.native_venus_input_capture(out, build),
                consumer.native_qbw_capture(out, build), consumer.native_mdss_capture(out, build))

    def retained(self, label, *, module_error=None, pending=None):
        artifacts = self.root / (label + "-inputs")
        build, raw = self.owned_build(artifacts)
        out = self.root / (label + "-output")
        out.mkdir()
        serial = self.serial(build, module_error=module_error, pending=pending)
        (out / "serial.log").write_bytes(serial)
        observation = consumer.read_observation_snapshot(out / "serial.log", consumer.PDC_TRACE_MAX_BYTES, "authored serial")
        capture = self.captures(artifacts, build)
        serial_capture = consumer.native_venus_observation_capture(out / "serial.log", serial)
        return artifacts, out, build, raw, observation, capture, serial_capture

    def retain(self, owned, *, observation="original"):
        artifacts, out, build, raw, original, capture, serial_capture = owned
        record = {"guest_checks_completed": False, "error": STRICT_ERROR}
        with self.dt_boundary():
            passed = consumer.retain_native_venus(
                record, original if observation == "original" else observation, out, artifacts,
                build, raw, *capture, serial_capture, native_videocc=True)
        self.assertEqual(record["error"], STRICT_ERROR)
        self.assertFalse(record["guest_checks_completed"])
        for key in FALSE_FIELDS:
            self.assertIs(record[RESULT][key], False)
        self.assertIsNone(record[RESULT]["probe_errno"])
        return passed, record[RESULT]

    def build_args(self, **changes):
        values = dict(output=self.root / "compiled", linux_source=self.root / "linux",
                      dtc=self.root / "dtc", cc="authored-compiler", cc_arg=[], cpp="authored-cpp",
                      cpufreq_reference=True, ufs_reference=True, usb_reference=True,
                      usb_synthetic_model_inputs=True, native_qce_bwmon=True, native_mdss=True,
                      native_qce_smmu_sid=native.SID, native_videocc=True, native_venus=True,
                      l3_icc_memory_snapshot_inputs=True, l3_icc_memory_snapshot_extract=True,
                      icc_kernel_bundle=self.bundle, icc_bundle_sha256=self.pin,
                      tsens_reference_version=usb.tsens.CONFIG["version_word"],
                      tsens_reference_temperature_millicelsius=usb.tsens.CONFIG["temperature_millicelsius"],
                      tsens_reference_boot_enable_mask=usb.tsens.CONFIG["boot_enable_mask"])
        values.update(changes)
        return SimpleNamespace(**values)

    def test_selector_cli_macro_and_old_input_only_refusal_are_explicit(self):
        with mock.patch.object(consumer, "read_observation_snapshot", side_effect=AssertionError("off cannot read")):
            self.assertIsNone(self.selection(False))
            self.assertIsNone(consumer.bind_native_venus(
                False, consumer.PROFILE, {}, native_mdss=False, native_qce_bwmon=False,
                usb_reference=False, ufs_reference=False, usb_model_inputs=False, sid=None,
                native_videocc=False, memory_inputs=False, memory_extract=False))
            for field in consumer.NATIVE_VENUS_RUNTIME_FIELDS:
                with self.subTest(orphan=field), self.assertRaises(ValueError):
                    consumer.bind_native_venus(
                        False, consumer.PROFILE, {field: None}, native_mdss=False, native_qce_bwmon=False,
                        usb_reference=False, ufs_reference=False, usb_model_inputs=False, sid=None,
                        native_videocc=False, memory_inputs=False, memory_extract=False)
        for value in (None, 0, 1, "true", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.selection(value)
        for key in ("native_mdss", "native_qce_bwmon", "usb_reference", "ufs_reference", "usb_model_inputs",
                    "native_videocc", "memory_inputs", "memory_extract"):
            for value in (False, 1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.selection(**{key: value})
        for arguments in (["-D" + MACRO + "=1"], ["-U", MACRO], ["-Wp,-D" + MACRO + "=0"]):
            with self.subTest(arguments=arguments), mock.patch.object(consumer, "build_cpufreq") as target:
                with self.assertRaises(ValueError):
                    consumer.build(self.build_args(cc_arg=arguments))
                target.assert_not_called()
        for function, args in (
                (consumer.build, self.build_args(venus_core_inputs=True)),
                (consumer.build_cpufreq, self.build_args(venus_core_inputs=True)),
                (consumer.run_guest, SimpleNamespace(venus_core_inputs=True))):
            with self.subTest(function=function.__name__), self.assertRaisesRegex(ValueError, "input-only"):
                function(args)
        for action, argv in (
                ("build", ["consumer", "build", "--linux-source", "source", "--dtc", "dtc", "--output", "out"]),
                ("run_guest", ["consumer", "run", "--qemu", "qemu", "--qemu-source", "source",
                               "--artifacts", "inputs", "--output", "out"])):
            for selected in (False, True):
                with self.subTest(action=action, selected=selected), mock.patch("sys.argv",
                        argv + (["--native-venus"] if selected else [])), mock.patch.object(consumer, action) as target:
                    consumer.main()
                self.assertIs(target.call_args.args[0].native_venus, selected)
        with mock.patch("sys.argv", ["consumer", "check-venus-core-bundle", "--help"]), \
             contextlib.redirect_stdout(io.StringIO()) as stream, self.assertRaises(SystemExit):
            consumer.main()
        self.assertNotIn("--native-venus", stream.getvalue())

    def test_default_path_keeps_real_old_msm28_payload_without_new_calls_or_fields(self):
        old = extraction.MemorySnapshotExtractTests("runTest")
        old.setUp()
        try:
            artifacts = old.root / "ordinary"
            build, raw = old.owned_build(artifacts)
            with mock.patch.object(consumer, "check_native_venus_payloads",
                                   side_effect=AssertionError("off cannot select Venus payloads")), \
                 mock.patch.object(consumer, "native_venus_input_capture",
                                   side_effect=AssertionError("off cannot capture Venus inputs")):
                implicit = old.payload(artifacts, build)
                explicit = old.payload(artifacts, build, native_venus=False)
            self.assertEqual(implicit, explicit)
            self.assertEqual(implicit[1], raw)
            self.assertEqual(build["inputs"]["init_source"], consumer.identity(
                consumer.HERE / "mm8013_ktz_consumer_init.c"))
            self.assertEqual(build["icc_kernel_bundle"]["new_signed_module_count"], 28)
            self.assertFalse(any(key in build for key in consumer.NATIVE_VENUS_RUNTIME_FIELDS))
        finally:
            old.doCleanups()

    def test_real_dynamic_n_entire_archive_and_distinct_views_are_bound(self):
        skeleton = gzip.decompress((consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes())
        original_entries = consumer.parse_newc(skeleton)
        original_modes = {name: fields[1] for name, fields, _ in original_entries}
        for helpers in (1, 3, 35):
            with self.subTest(helpers=helpers):
                bundle = self.root / ("count-" + str(helpers))
                _, pin = make_bundle(bundle, helpers)
                artifacts = self.root / ("count-inputs-" + str(helpers))
                build, raw = self.owned_build(artifacts, bundle=bundle, pin=pin)
                summary, actual = self.payload(artifacts, build)
                self.assertEqual(actual, raw)
                self.assertEqual(summary, build["icc_kernel_bundle"])
                self.assertEqual(summary["new_signed_module_count"], 29 + helpers)
                self.assertEqual(summary["module_profile"], consumer.VENUS_CORE_MODULE_PROFILE)
                self.assertNotIn("usb_module_plan", summary)
                self.assertNotIn("msm_module_plan", summary)
                self.assertEqual(len({build[BINDING]["base_plans"][name]["sha256"]
                                      for name in ("usb", "qbw", "mdss")}), 3)
                archive = consumer.parse_newc(gzip.decompress((artifacts / "initramfs.cpio.gz").read_bytes()))
                self.assertEqual(sum(name.endswith(".ko") for name, _, _ in archive), 29 + helpers)
                observed_modes = {name: fields[1] for name, fields, _ in archive}
                selected = json.loads(raw["bundle.json"])["venus_core_inputs"]["selection"]["resolved_modules"]
                for name in selected:
                    path = "lib/modules/" + name
                    self.assertEqual(observed_modes[path], original_modes.get(path, 0o100644))
                self.assertEqual(observed_modes["init"], original_modes["init"])
                self.assertEqual(observed_modes[consumer.NATIVE_QBW_PROBE], 0o100755)
                for path, ident in build[BINDING]["header_identities"].items():
                    self.assertEqual(consumer.identity(artifacts / path), ident)
                self.assertEqual(build[PLAN]["selected_module_count"], 29 + helpers)
                self.assertFalse(build[PLAN]["runtime_wired"])
                if helpers == 1:
                    # Authored permissions exercise preservation independently
                    # of the historical archive's particular numeric modes.
                    authored = copy.deepcopy(original_entries)
                    modes = {"lib/modules/" + consumer.CPUFREQ_MODULES[0]: 0o100600,
                             "lib/modules/" + consumer.CPUFREQ_MODULES[1]: 0o100755,
                             "init": 0o100700}
                    for name, fields, _ in authored:
                        if name in modes:
                            fields[1] = modes[name]
                    manifest = json.loads(raw["bundle.json"])
                    selected = manifest["venus_core_inputs"]["selection"]["resolved_modules"]
                    packed = consumer.replace_native_venus_payloads(
                        consumer.append_native_payload_entries(authored, []),
                        (artifacts / "init").read_bytes(),
                        {name: raw["modules/" + name] for name in selected},
                        (artifacts / consumer.NATIVE_QBW_PROBE).read_bytes(),
                        manifest, build[PLAN], pin)
                    packed_modes = {name: fields[1] for name, fields, _ in consumer.parse_newc(packed)}
                    self.assertEqual({name: packed_modes[name] for name in modes}, modes)
                    self.assertEqual(packed_modes[consumer.NATIVE_QBW_PROBE], 0o100755)

    def test_payload_rejects_stale_profiles_types_source_init_probe_and_views(self):
        artifacts = self.root / "mutated-inputs"
        build, _ = self.owned_build(artifacts)
        self.payload(artifacts, build)
        mutations = (
            lambda data: data[CONFIG].__setitem__("additional_launch_fds", False),
            lambda data: data[BINDING].__setitem__("selected_module_count", 28),
            lambda data: data["usb_reference_configuration"].__setitem__("module_profile", consumer.MSM_MODULE_PROFILE),
            lambda data: data["native_mdss_plan"].__setitem__("sha256", data["usb_module_plan"]["sha256"]),
            lambda data: data["native_venus_sources"]["mm8013_ktz_consumer_init.c"].__setitem__("bytes", True),
            lambda data: data["inputs"].__setitem__("new_signed_modules", 28),
            lambda data: data["inputs"].__setitem__("old_modules_reused", False),
            lambda data: data.__setitem__("native_venus_init", {"bytes": 64, "sha256": "0"*64}),
            lambda data: data["commands"][0]["argv"].insert(1, "-U" + MACRO),
            lambda data: data["commands"][0].__setitem__("exit_code", False),
            lambda data: data.__setitem__("native_venus_input_capture", {}),
        )
        for index, change in enumerate(mutations):
            changed = copy.deepcopy(build)
            change(changed)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.payload(artifacts, changed)
        for options in ({"native_venus": False}, {"native_venus": 1}, {"native_videocc": False},
                        {"l3_icc_memory_snapshot_extract": False}, {"l3_icc_memory_snapshot_inputs": False},
                        {"l3_icc_diagnostic_inputs": True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.payload(artifacts, build, **options)
        for filename in ("native-venus-plan.h", "native-mdss-plan.h", "native-qce-bwmon-plan.h",
                         "usb-module-plan.h", "init", consumer.NATIVE_QBW_PROBE):
            path = artifacts / filename
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            try:
                with self.subTest(filename=filename), self.assertRaises(ValueError):
                    self.payload(artifacts, build)
            finally:
                path.write_bytes(original)

    def test_full_skeleton_reconstruction_rejects_nonmodule_firmware_and_other_extra_leaves(self):
        artifacts = self.root / "archive-inputs"
        build, _ = self.owned_build(artifacts)
        path = artifacts / "initramfs.cpio.gz"
        original = path.read_bytes()
        entries = consumer.parse_newc(gzip.decompress(original))
        for name, contents, mode in (("lib/firmware/venus-authored.bin", b"not permitted", 0o100644),
                                     ("extra-script", b"#!/bin/sh\n", 0o100755)):
            altered = consumer.append_native_payload_entries(entries, [(name, contents, mode)])
            path.write_bytes(gzip.compress(altered, mtime=0))
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "additional skeleton"):
                self.payload(artifacts, build)
        path.write_bytes(original)
        self.payload(artifacts, build)
        for target in ("lib/modules/" + consumer.CPUFREQ_MODULES[0],
                       "lib/modules/venus-core.ko", "init", consumer.NATIVE_QBW_PROBE):
            changed = copy.deepcopy(entries)
            for name, fields, _ in changed:
                if name == target:
                    fields[1] ^= 0o100
            altered = consumer.append_native_payload_entries(changed, [])
            self.assertNotEqual(altered, gzip.decompress(original))
            path.write_bytes(gzip.compress(altered, mtime=0))
            try:
                with self.subTest(mode_only=target), self.assertRaisesRegex(ValueError, "native Venus archive"):
                    self.payload(artifacts, build)
            finally:
                path.write_bytes(original)
        self.payload(artifacts, build)

    def test_build_control_flow_uses_actual_n_four_headers_and_one_native_macro(self):
        def compiler_boundary(argv, *, stdout, env=None, **kwargs):
            if "-o" in argv:
                target = Path(argv[argv.index("-o") + 1])
                target.write_bytes(native.dummy_elf() if target.name in ("init", consumer.NATIVE_QBW_PROBE)
                                   else b"authored DT output")
            elif env and "OUTPUT_DTB" in env:
                Path(env["OUTPUT_DTB"]).write_bytes(b"authored baseline DT")
            return SimpleNamespace(returncode=0)
        args = self.build_args()
        with contextlib.ExitStack() as stack:
            executed = stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=compiler_boundary))
            stack.enter_context(mock.patch.object(consumer, "cpufreq_dt_sources", return_value={"authored_source_boundary": True}))
            stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
            stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
            stack.enter_context(self.dt_boundary())
            payloads = stack.enter_context(mock.patch.object(
                consumer, "check_native_venus_payloads", wraps=consumer.check_native_venus_payloads))
            with contextlib.redirect_stdout(io.StringIO()):
                consumer.build(args)
        built = json.loads((args.output / "build.json").read_text())
        self.assertTrue(built["build_completed"])
        self.assertFalse(built["guest_started"])
        self.assertEqual(built["inputs"]["new_signed_modules"], 32)
        self.assertEqual(built["icc_kernel_bundle"]["new_signed_module_count"], 32)
        self.assertNotIn("usb_module_plan", built["icc_kernel_bundle"])
        self.assertEqual([row["name"] for row in built["commands"]],
                         ["compile-native-probe", "compile-init", "baseline-dtb", "preprocess-dtb", "compile-dtb"])
        command = next(row["argv"] for row in built["commands"] if row["name"] == "compile-init")
        self.assertEqual([word for word in command if MACRO in word], ["-D" + MACRO + "=1"])
        self.assertEqual(command.count("-include"), 4)
        self.assertEqual(built["native_venus_init"], consumer.native_qbw_elf((args.output / "init").read_bytes()))
        self.assertEqual(built["inputs"]["init_source"], consumer.identity(consumer.HERE / "mm8013_ktz_consumer_init.c"))
        self.assertEqual(executed.call_count, 5)
        payloads.assert_called_once()
        self.payload(args.output, built)

    def test_same_n_three_thin_protocol_validators_keep_independent_checks(self):
        artifacts = self.root / "protocol-inputs"
        build, raw = self.owned_build(artifacts)
        serial = self.serial(build)
        manifest = json.loads(raw["bundle.json"])
        arguments = (manifest, build[PLAN], self.pin, build["native_qce_bwmon_probe"])
        actual_usb = consumer.validate_native_venus_usb_log(serial, *arguments)
        actual_qbw = consumer.validate_native_venus_qbw_log(serial, *arguments)
        actual_mdss = consumer.validate_native_venus_mdss_log(serial, *arguments)
        self.assertTrue(actual_usb["checks_passed"])
        self.assertTrue(actual_qbw["qce_checks_passed"])
        self.assertTrue(actual_qbw["bwmon_checks_passed"])
        self.assertTrue(actual_mdss["checks_passed"])
        for function, marker in (
                (consumer.validate_native_venus_usb_log, consumer.USB_MARKER),
                (consumer.validate_native_venus_qbw_log, consumer.NATIVE_QBW_MARKER),
                (consumer.validate_native_venus_mdss_log, consumer.NATIVE_MDSS_MARKER)):
            changed = serial.replace((marker + "record=result").encode("ascii"),
                                     (marker + "record=unexpected").encode("ascii"), 1)
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                function(changed, *arguments)
        with self.assertRaises(ValueError):
            consumer.validate_usb_reference_log(serial, build["usb_module_plan"], self.pin, native_mdss=True)

    def test_observation_prefix_negative_receipts_and_no_original_snapshot_keep_facts(self):
        good = self.retained("complete")
        passed, child = self.retain(good)
        self.assertTrue(passed)
        self.assertTrue(child["verification_completed"])
        self.assertTrue(child["observation"]["required_module_receipts_zero"])
        self.assertFalse(child["observation"]["probe_result_available"])
        root_index = next(index for index, row in enumerate(good[2][PLAN]["root_modules"])
                          if row["previous_index"] == -1)
        failed = self.retained("module-failed", module_error={root_index: -19})
        passed, child = self.retain(failed)
        self.assertFalse(passed)
        self.assertTrue(child["verification_completed"])
        self.assertFalse(child["observation"]["required_module_receipts_zero"])
        pending = self.retained("pending", pending=root_index)
        passed, child = self.retain(pending)
        self.assertFalse(passed)
        self.assertTrue(child["diagnostic_available"])
        self.assertFalse(child["verification_completed"])
        self.assertIsNotNone(child["observation"]["pending_module"])
        with mock.patch.object(consumer, "validate_native_venus_log",
                               side_effect=AssertionError("unavailable tuple must not parse failure serial")):
            passed, child = self.retain(good, observation=None)
        self.assertFalse(passed)
        self.assertFalse(child["diagnostic_available"])
        self.assertTrue(child["retained_inputs_verified"])
        self.assertFalse(child["retained_serial_verified"])

    def test_real_late_bytes_inodes_and_malformed_capture_do_not_replace_strict_error(self):
        for index, target in enumerate(("native-venus-plan.h", "init", "build.json", "serial.log",
                                        "source", "bundle", "malformed")):
            owned = self.retained("late-" + str(index))
            artifacts, out, _, _, _, captures, _ = owned
            if target == "malformed":
                key = str(consumer.HERE / "mm8013_ktz_consumer_init.c")
                captures[0][key] = {"stat": {}}
                passed, child = self.retain(owned)
            else:
                path = (consumer.HERE / "mm8013_ktz_consumer_init.c" if target == "source" else
                        artifacts / "icc-bundle/modules/venus-core.ko" if target == "bundle" else
                        out / target if target == "serial.log" else artifacts / target)
                original = path.read_bytes()
                if target in ("source", "init"):
                    replacement = path.with_name(path.name + ".replacement")
                    replacement.write_bytes(original)
                    os.replace(replacement, path)
                else:
                    path.write_bytes(original + b"late")
                try:
                    passed, child = self.retain(owned)
                finally:
                    path.write_bytes(original)
            self.assertFalse(passed)
            self.assertFalse(child["verification_completed"])
            if target == "serial.log":
                self.assertFalse(child["retained_serial_verified"])
            else:
                self.assertFalse(child["retained_inputs_verified"])

    @contextlib.contextmanager
    def run_fixture(self, label, *, strict=True, timeout=False, nonzero=False,
                    module_error=None, pending=None, late_header=False, late_source=False,
                    early_source=False):
        old = legacy.ConsumerAcceptanceTests("runTest")
        old.setUp()
        harness = self.root / label
        harness.mkdir()
        loader = consumer.load_guard
        original_c = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_bytes()
        # The helper fixture authors only a QEMU boundary. Serial is supplied
        # after the real same-N build fixture has selected its exact plan.
        args = old._run_fixture(harness, "")
        qemu_loader = consumer.load_guard
        try:
            args.timeout = 600
            for key in ("ufs_reference", "usb_reference", "usb_synthetic_model_inputs",
                        "native_qce_bwmon", "native_mdss", "native_videocc", "native_venus",
                        "l3_icc_memory_snapshot_inputs", "l3_icc_memory_snapshot_extract"):
                setattr(args, key, True)
            args.native_qce_smmu_sid = native.SID
            args.icc_bundle_sha256 = self.pin
            args.qemu_contract = harness / "contract.json"
            args.qemu_contract_sha256 = "2" * 64
            model_raw = b"authored QEMU source qualification boundary\n"
            for name in extraction.MODEL_SOURCE_PATHS:
                path = args.qemu_source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(model_raw)
            source_ids = videocc.NativeVideoccTests.source_fixture(self, args.qemu_source)
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(consumer, "NATIVE_VIDEOCC_SOURCES", source_ids))
                build, raw = self.owned_build(args.artifacts)
                serial = self.serial(build, module_error=module_error, pending=pending)
                loaded = []
                def load_fixture(name, data, path):
                    if name == "consumer_model_only":
                        return qemu_loader(name, data, path)
                    mapping = {"consumer_native_qce_probe": "qce_native_hash_probe.py",
                               "consumer_l3_icc_memory_transport": consumer.L3_ICC_MEMORY_EXTRACT_TRANSPORT}
                    self.assertIn(name, mapping)
                    self.assertEqual(path, consumer.HERE / mapping[name])
                    loaded.append((name, {"bytes": len(data), "sha256": consumer.sha(data)}))
                    return loader(name, data, path)
                stack.enter_context(mock.patch.object(consumer, "load_guard", side_effect=load_fixture))
                for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                    stack.enter_context(mock.patch.object(consumer, key, consumer.sha(model_raw)))
                stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={
                    "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}))
                stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                    "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
                stack.enter_context(self.dt_boundary())
                prior = consumer.subprocess.run.side_effect
                def guest_boundary(argv, stdout, **kwargs):
                    (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                    result = prior(argv, stdout, **kwargs)
                    stdout.write(serial.decode("ascii"))
                    node = json.loads(argv[argv.index("-blockdev") + 1])
                    self.assertEqual(node["node-name"], "ufs-reference-file")
                    fd = int(Path(node["filename"]).name)
                    self.assertEqual(os.pwrite(fd, consumer.ufs_payload(), consumer.UFS_IO_OFFSET),
                                     consumer.UFS_IO_BYTES)
                    if timeout:
                        raise consumer.subprocess.TimeoutExpired(argv, 600)
                    if early_source:
                        path = consumer.HERE / "mm8013_ktz_consumer_init.c"
                        path.write_bytes(path.read_bytes() + b"changed before original normal serial snapshot\n")
                    return SimpleNamespace(returncode=1) if nonzero else result
                executed = stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=guest_boundary))
                def global_verdict(*args, **kwargs):
                    if late_source:
                        path = consumer.HERE / "mm8013_ktz_consumer_init.c"
                        path.write_bytes(path.read_bytes() + b"late after original normal serial snapshot\n")
                    if strict:
                        raise ValueError(STRICT_ERROR)
                    return {"guest_checks_completed": True}
                verdict = stack.enter_context(mock.patch.object(consumer, "validate_profile_run", side_effect=global_verdict))
                commands = stack.enter_context(mock.patch.object(consumer, "command", wraps=consumer.command))
                payloads = stack.enter_context(mock.patch.object(
                    consumer, "check_cpufreq_runtime_payloads", wraps=consumer.check_cpufreq_runtime_payloads))
                parser = stack.enter_context(mock.patch.object(
                    consumer, "validate_native_venus_log", wraps=consumer.validate_native_venus_log))
                retained = consumer.retain_native_venus
                calls = []
                def retain_then_change(*args, **kwargs):
                    result = retained(*args, **kwargs)
                    calls.append(result)
                    if late_header and len(calls) == 1:
                        self.assertTrue(result)
                        path = args[3] / "native-venus-plan.h"
                        path.write_bytes(path.read_bytes() + b"late after first successful retention\n")
                    return result
                stack.enter_context(mock.patch.object(consumer, "retain_native_venus", side_effect=retain_then_change))
                yield SimpleNamespace(args=args, build=build, raw=raw, serial=serial, loaded=loaded,
                                      executed=executed, verdict=verdict, commands=commands,
                                      payloads=payloads, parser=parser, calls=calls)
        finally:
            (consumer.HERE / "mm8013_ktz_consumer_init.c").write_bytes(original_c)
            old.doCleanups()

    def assert_seven_closed(self, args):
        descriptors = args.boundary_observations["pass_fds"]
        self.assertEqual(len(descriptors), 7)
        self.assertEqual(len(set(descriptors)), 7)
        for fd in descriptors:
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_real_run_children_decoder_normal_tuple_and_original_strict_error(self):
        with self.run_fixture("strict-run") as case:
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "derived L3 request"):
                consumer.run_guest(case.args)
            case.executed.assert_called_once()
            case.verdict.assert_called_once()
            self.assertIs(case.payloads.call_args.kwargs["native_venus"], True)
            self.assertNotIn("native_venus", case.commands.call_args.kwargs)
            self.assertEqual(case.parser.call_count, 1)
        launch = json.loads((case.args.output / "launch.json").read_text())
        result = json.loads((case.args.output / "run.json").read_text())
        self.assertEqual(result["error"], STRICT_ERROR)
        self.assertFalse(result["guest_checks_completed"])
        for key in consumer.NATIVE_VENUS_RUNTIME_FIELDS[:6]:
            self.assertEqual(launch[key], case.build[key])
            self.assertEqual(result[key], case.build[key])
        self.assertNotIn(RESULT, launch)
        self.assertEqual(launch["native_venus_input_capture"], result["native_venus_input_capture"])
        self.assertEqual(len(launch["native_venus_input_capture"]), 4)
        self.assertEqual(result["icc_kernel_bundle"], case.build["icc_kernel_bundle"])
        for child in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native", "mdss_native"):
            self.assertTrue(result[child]["passed"], (child, result[child]))
        self.assertTrue(result[extraction.RESULT_KEY]["diagnostic_available"])
        self.assertTrue(result[RESULT]["verification_completed"])
        self.assertTrue(result[RESULT]["observation"]["required_module_receipts_zero"])
        self.assertEqual(result[RESULT]["serial_identity"], result["observation_snapshot_identities"]["serial"])
        self.assertEqual((case.args.output / "serial.log").read_bytes(), case.serial)
        self.assertEqual([name for name, _ in case.loaded],
                         ["consumer_native_qce_probe", "consumer_native_qce_probe", "consumer_l3_icc_memory_transport"])
        for key in FALSE_FIELDS:
            self.assertIs(result[RESULT][key], False)
        self.assert_seven_closed(case.args)

    def test_early_failure_never_borrows_failure_serial_for_venus(self):
        for mode in ("timeout", "nonzero", "early-source"):
            with self.subTest(mode=mode):
                with self.run_fixture(
                        mode, timeout=mode == "timeout", nonzero=mode == "nonzero",
                        early_source=mode == "early-source") as case:
                    with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                        consumer.run_guest(case.args)
                    case.parser.assert_not_called()
                    case.verdict.assert_not_called()
                result = json.loads((case.args.output / "run.json").read_text())
                self.assertFalse(result["guest_checks_completed"])
                self.assertFalse(result[RESULT]["diagnostic_available"])
                self.assertFalse(result[RESULT]["verification_completed"])
                self.assertNotIn("observation", result[RESULT])
                self.assertIn("serial", result["failure_observation_artifacts"])
                self.assertFalse(result[extraction.RESULT_KEY]["diagnostic_available"])
                if mode == "timeout":
                    self.assertNotIn("qemu_exit_code", result)
                    self.assertIn("600 seconds", result["error"])
                elif mode == "nonzero":
                    self.assertEqual(result["qemu_exit_code"], 1)
                    self.assertIn("exited unsuccessfully", result["error"])
                else:
                    self.assertEqual(result["qemu_exit_code"], 0)
                    self.assertIn("native source/input identity differs", result["error"])
                    self.assertFalse(result[RESULT]["retained_inputs_verified"])
                self.assert_seven_closed(case.args)

    def test_selected_total_gate_requires_zero_module_receipts_after_saving_diagnostics(self):
        plan = consumer.native_venus_root_plan(self.manifest, self.pin)
        root_index = next(index for index, row in enumerate(plan["root_modules"]) if row["previous_index"] == -1)
        for mode in ("negative", "pending"):
            with self.subTest(mode=mode):
                with self.run_fixture(
                        "gate-" + mode, strict=False,
                        module_error={root_index: -19} if mode == "negative" else None,
                        pending=root_index if mode == "pending" else None) as case:
                    with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "selected native Venus"):
                        consumer.run_guest(case.args)
                    self.assertEqual(case.calls, [False, False])
                result = json.loads((case.args.output / "run.json").read_text())
                self.assertFalse(result["guest_checks_completed"])
                self.assertTrue(result[RESULT]["diagnostic_available"])
                self.assertIs(result[RESULT]["verification_completed"], mode == "negative")
                self.assertFalse(result[RESULT]["observation"]["required_module_receipts_zero"])
                self.assertTrue(result[extraction.RESULT_KEY]["diagnostic_available"])
                for child in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native", "mdss_native"):
                    self.assertTrue(result[child]["passed"])
                self.assertIn("selected native Venus", result["error"])
                self.assert_seven_closed(case.args)

    def test_final_source_or_fourth_header_change_preserves_error_and_rejects_late_success(self):
        for mode in ("strict-source", "late-header"):
            with self.subTest(mode=mode):
                with self.run_fixture(
                        mode, strict=mode == "strict-source", late_source=mode == "strict-source",
                        late_header=mode == "late-header") as case:
                    with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                        consumer.run_guest(case.args)
                    self.assertEqual(case.calls, [False] if mode == "strict-source" else [True, False])
                result = json.loads((case.args.output / "run.json").read_text())
                self.assertFalse(result["guest_checks_completed"])
                self.assertFalse(result[RESULT]["verification_completed"])
                self.assertFalse(result[RESULT]["retained_inputs_verified"])
                self.assertTrue(result[RESULT]["diagnostic_available"])
                self.assertEqual(result["error"], STRICT_ERROR if mode == "strict-source" else
                                 "selected native Venus module observations or retention are unavailable")
                self.assertIn("retention_error", result[RESULT])
                self.assert_seven_closed(case.args)


if __name__ == "__main__":
    unittest.main(verbosity=2)
