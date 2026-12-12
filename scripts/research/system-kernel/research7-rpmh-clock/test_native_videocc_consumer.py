#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Owned explicit VIDEOCC consumer fixtures; no compiler, QEMU or guest runs.

The real bundle/config/Image-IKCONFIG, module-plan, header/newc, source-retention
and protocol parsers inspect authored bytes. DT decoding and subprocess/ELF
qualification are explicit boundaries in the build/run control-flow fixtures.
A driver name or symlink is not proof that native probe completed. No fixture
authenticates firmware, PAS, HFI, a clock rate or physical hardware.
"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_l3_icc_diagnostic_inputs as inputs
import test_native_mdss_consumer as mdss
import test_native_qce_bwmon_consumer as native
import test_mm8013_ktz_consumer as legacy
import test_usb_consumer as usb
import test_cpufreq_consumer as cpu

CONFIG_KEY = "native_videocc_configuration"
BUILD_KEYS = (CONFIG_KEY, "native_videocc_kernel", "native_videocc_dt")
RUNTIME_KEYS = ("native_videocc_sources", "native_videocc_retention")
GLOBALS = (
    "qcom-sm8250-videocc.enabled-reference=on",
    "qcom-sm8250-videocc.mainline-lucid=on",
    "qcom-video-gdsc.enabled-reference=on",
)
SOURCES = {
    "hw/misc/qcom-sm8250-videocc.c": {
        "bytes": 41044,
        "sha256": "ea0067ecdd08add396c9a8c82fff3d0ef26514d41be8175eac020258f01b7fd6"
    },
    "include/hw/misc/qcom-sm8250-videocc.h": {
        "bytes": 2418,
        "sha256": "ab4e3f17321397d76389073a6251be8b57f34a8da9302e0191728b44028022ab"
    },
    "hw/misc/qcom-sm8250-videocc-data.inc": {
        "bytes": 7184,
        "sha256": "7e98e8885f0cca0781063890c7e0011dac370f60c4ebb8e885f31fa1fd84cbc8"
    },
    "hw/misc/qcom-video-gdsc.c": {
        "bytes": 18587,
        "sha256": "409ca13bb78a52265e0248732f9625d7ac48f160afffa0aed0d10892fa51146a"
    },
    "include/hw/misc/qcom-video-gdsc.h": {
        "bytes": 1352,
        "sha256": "257659302af6054dfcc190e5b6badead24a46050b1a66651d325d93b519ba6eb"
    },
    "hw/arm/lenovo-tb371fc.c": {
        "bytes": 274032,
        "sha256": "791f3028fd75894d7f959d5f3f7111aebef5211729b144517f467d2394072495"
    }
}
FALSE_FIELDS = (
    "native_probe_completed", "native_binding_qualified",
    "driver_symlink_proves_probe_completion", "icc_sync_qualified",
    "pll_rate_verified", "venus_module_loaded", "venus_firmware_executed",
    "pas_authentication_observed", "hfi_completion_observed",
    "video_decode_observed", "physical_hardware_tested",
)
VIDEO = "/soc@0/clock-controller@abf0000"
GCC = "/soc@0/clock-controller@100000"
RPMH = "/soc@0/rsc@18200000"
RPMHCC = RPMH + "/clock-controller"
RPMHPD = RPMH + "/power-controller"
OPP = RPMHPD + "/opp-table/opp3"
BUILTIN = "drivers/clk/qcom/videocc-sm8250.ko"


def dt_fixture():
    """Independent fixed v6.12.114 provider/ID declaration, not a real DTB."""
    cell = lambda value: struct.pack(">I", value)
    nodes = {
        "/": {"model": consumer.CPUFREQ_MODEL.encode("ascii") + b"\0"},
        "/chosen": {"tb371fc,qemu-consumer-profile": consumer.CPUFREQ_PROFILE.encode("ascii") + b"\0"},
        "/soc@0": {}, RPMH: {}, RPMHPD + "/opp-table": {},
        GCC: {"compatible": b"qcom,gcc-sm8250\0", "phandle": cell(43),
              "reg": struct.pack(">4I", 0, 0x100000, 0, 0x1f0000), "#clock-cells": cell(1)},
        RPMHCC: {"compatible": b"qcom,sm8250-rpmh-clk\0", "phandle": cell(61), "#clock-cells": cell(1)},
        RPMHPD: {"compatible": b"qcom,sm8250-rpmhpd\0", "phandle": cell(71),
                 "#power-domain-cells": cell(1)},
        OPP: {"phandle": cell(83)},
        VIDEO: {
            "compatible": b"qcom,sm8250-videocc\0", "phandle": cell(97),
            "reg": struct.pack(">4I", 0, 0xabf0000, 0, 0x10000),
            "#clock-cells": cell(1), "#reset-cells": cell(1), "#power-domain-cells": cell(1),
            "clock-names": b"iface\0bi_tcxo\0bi_tcxo_ao\0",
            "clocks": struct.pack(">6I", 43, 196, 61, 0, 61, 1),
            "power-domains": struct.pack(">2I", 71, 6), "required-opps": cell(83),
        },
    }
    return nodes, lambda raw: [value.decode("ascii") for value in raw.split(b"\0") if value]


class NativeVideoccTests(unittest.TestCase):
    def setUp(self):
        # Reuse owned MSM28 + UFS inputs, with neither ICC diagnostic transport
        # selected. Refresh real config/Image and all producer receipt links.
        fixture = inputs.L3IccDiagnosticInputTests("runTest")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        for name in ("root", "bundle", "record", "pin", "usb", "native", "whole", "plan", "probe"):
            setattr(self, name, getattr(fixture, name))
        lines = (self.bundle / "config").read_bytes().splitlines()
        lines = [line for line in lines if not line.startswith(b"CONFIG_SM_VIDEOCC_8250=") and
                 line != b"# CONFIG_SM_VIDEOCC_8250 is not set"]
        inputs.msm.replace_config(self.bundle, self.record,
                                  b"\n".join(lines) + b"\nCONFIG_SM_VIDEOCC_8250=y\n")
        rows = (self.bundle / "modules.builtin").read_bytes().splitlines()
        rows = [row for row in rows if row not in (BUILTIN.encode("ascii"),
                                                   ("kernel/" + BUILTIN).encode("ascii"))]
        inputs.msm.replace_builtin(self.bundle, self.record,
                                   b"\n".join(rows) + b"\n" + BUILTIN.encode("ascii") + b"\n")
        self.pin = inputs.hash22.save_record(self.bundle, self.record)

    def configuration(self, enabled=True):
        return consumer.native_videocc_configuration(
            enabled, consumer.CPUFREQ_PROFILE, native_mdss=True)

    def read(self):
        return consumer.read_cpufreq_bundle(self.bundle, self.pin, msm_inputs=True)

    def plans(self):
        usb_plan = consumer.usb_module_plan(self.record, native_qce_bwmon=True, native_mdss=True)
        native_plan = consumer.native_qbw_plan(self.record, usb_plan, native_mdss=True)
        whole = consumer.msm_module_plan(self.record)
        plan = consumer.native_mdss_plan(self.record, usb_plan, native_plan)
        return usb_plan, native_plan, whole, plan

    def dt_contract(self):
        with mock.patch.object(consumer, "read_dtb", return_value=dt_fixture()):
            return consumer.check_native_videocc_dtb(Path("/authored-not-decoded.dtb"))

    def owned_build(self, out, enabled=True):
        # Dispatch through self.read/self.plans so actual owned newc and all
        # three headers remain the ordinary MSM28 contract.
        build, raw = inputs.L3IccDiagnosticInputTests.owned_build(self, out)
        if enabled:
            build[CONFIG_KEY] = self.configuration()
            build["native_videocc_kernel"] = consumer.check_native_videocc_kernel(raw)
            build["native_videocc_dt"] = self.dt_contract()
        (out / "build.json").write_text(json.dumps(build, sort_keys=True) + "\n")
        return build, raw

    def build_args(self, **changes):
        values = dict(l3_icc_diagnostic_inputs=False, native_videocc=True)
        values.update(changes)
        return inputs.L3IccDiagnosticInputTests.build_args(self, **values)

    def source_fixture(self, root):
        # Only fixture contexts substitute these expected identities. These
        # bytes are never described as the six fixed QEMU production sources.
        expected = {}
        for name in SOURCES:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("authored VIDEOCC source " + name + "\n").encode("ascii"))
            expected[name] = consumer.identity(path)
        return expected

    def test_selection_is_strict_bool_and_requires_cpufreq_native_mdss(self):
        self.assertIsNone(self.configuration(False))
        for value in (None, 0, 1, "true", "false", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.configuration(value)
        for profile, native_mdss in (
                (consumer.PROFILE, True), (consumer.CPUFREQ_PROFILE, False),
                (consumer.CPUFREQ_PROFILE, 1), (consumer.CPUFREQ_PROFILE, "true")):
            with self.subTest(profile=profile, native_mdss=native_mdss), self.assertRaises(ValueError):
                consumer.native_videocc_configuration(True, profile, native_mdss=native_mdss)
        selected = self.configuration()
        self.assertEqual(selected["schema"], "tb371fc-native-videocc-v1")
        self.assertEqual(selected["software_globals"], list(GLOBALS))
        self.assertEqual(selected["source_commit"], "39d9bd999c5f126e6cd4b30dad0ec7a556c32c69")
        self.assertEqual(selected["source_tree"], "c3938c3b73080e52f644af818f2959f4a8b1da5a")
        self.assertEqual(selected["source_identities"], SOURCES)
        self.assertEqual(selected["controller_node"], VIDEO)
        self.assertEqual(selected["required_configuration"], {"CONFIG_SM_VIDEOCC_8250": "y"})
        self.assertEqual(selected["builtin_path"], BUILTIN)
        self.assertIs(selected["full_dt_required"], True)
        self.assertEqual(selected["outer_qemu_timeout_seconds"], 600)
        for key in FALSE_FIELDS:
            self.assertIs(selected[key], False)

    def test_binding_rejects_orphan_fields_runtime_claims_and_changed_selection(self):
        self.assertIsNone(consumer.bind_native_videocc(
            False, consumer.CPUFREQ_PROFILE, {}, native_mdss=True))
        for key in (*BUILD_KEYS, *RUNTIME_KEYS):
            for value in (None, {}, self.configuration()):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    consumer.bind_native_videocc(
                        False, consumer.CPUFREQ_PROFILE, {key: value}, native_mdss=True)
        build = {"profile": consumer.CPUFREQ_PROFILE, CONFIG_KEY: self.configuration(),
                 "native_videocc_kernel": {}, "native_videocc_dt": {}}
        self.assertEqual(consumer.bind_native_videocc(
            True, consumer.CPUFREQ_PROFILE, build, native_mdss=True), self.configuration())
        for key in BUILD_KEYS:
            for value in (None, [], False):
                bad = copy.deepcopy(build); bad[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    consumer.bind_native_videocc(True, consumer.CPUFREQ_PROFILE, bad, native_mdss=True)
            bad = copy.deepcopy(build); del bad[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                consumer.bind_native_videocc(True, consumer.CPUFREQ_PROFILE, bad, native_mdss=True)
        for key, value in (("native_probe_completed", True), ("icc_sync_qualified", 0),
                           ("full_dt_required", 1), ("outer_qemu_timeout_seconds", 601),
                           ("controller_node", "/soc@0/clock-controller@wrong"),
                           ("software_globals", list(GLOBALS[:-1]))):
            bad = copy.deepcopy(build); bad[CONFIG_KEY][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                consumer.bind_native_videocc(True, consumer.CPUFREQ_PROFILE, bad, native_mdss=True)
        for source in SOURCES:
            bad = copy.deepcopy(build); bad[CONFIG_KEY]["source_identities"][source]["sha256"] = "0" * 64
            with self.subTest(source=source), self.assertRaises(ValueError):
                consumer.bind_native_videocc(True, consumer.CPUFREQ_PROFILE, bad, native_mdss=True)
        for key in RUNTIME_KEYS:
            bad = {**copy.deepcopy(build), key: {}}
            with self.subTest(runtime_only=key), self.assertRaises(ValueError):
                consumer.bind_native_videocc(True, consumer.CPUFREQ_PROFILE, bad, native_mdss=True)

    def test_actual_config_and_exact_builtin_require_one_built_in_driver(self):
        summary, raw = self.read()
        result = consumer.check_native_videocc_kernel(raw)
        self.assertEqual(summary["new_signed_module_count"], 28)
        self.assertEqual(result["config"], {"bytes": len(raw["config"]), "sha256": consumer.sha(raw["config"])})
        self.assertEqual(result["modules_builtin"], {
            "bytes": len(raw["modules.builtin"]), "sha256": consumer.sha(raw["modules.builtin"])})
        self.assertIs(result["native_probe_completed"], False)
        self.assertIs(result["native_binding_qualified"], False)
        line = b"CONFIG_SM_VIDEOCC_8250=y\n"
        for replacement in (b"", b"# CONFIG_SM_VIDEOCC_8250 is not set\n",
                            b"CONFIG_SM_VIDEOCC_8250=m\n", line * 2):
            bad = dict(raw); bad["config"] = raw["config"].replace(line, replacement)
            with self.subTest(config=replacement), self.assertRaises(ValueError):
                consumer.check_native_videocc_kernel(bad)
        line = BUILTIN.encode("ascii") + b"\n"
        for replacement in (b"", line * 2, line + b"kernel/" + line,
                            b"drivers/clk/qcom/videocc-sm8250.ko.extra\n"):
            bad = dict(raw); bad["modules.builtin"] = raw["modules.builtin"].replace(line, replacement)
            with self.subTest(builtin=replacement), self.assertRaises(ValueError):
                consumer.check_native_videocc_kernel(bad)
        alias = dict(raw); alias["modules.builtin"] = raw["modules.builtin"].replace(line, b"kernel/" + line)
        self.assertEqual(consumer.check_native_videocc_kernel(alias)["builtin_path"], BUILTIN)

    def test_actual_dt_predicate_rejects_wrong_resources_parents_ids_and_ambiguity(self):
        nodes, strings = dt_fixture()
        observed = self.dt_contract()
        self.assertEqual(observed["clock_parents"], [GCC, RPMHCC, RPMHCC])
        self.assertEqual(observed["clock_ids"], [196, 0, 1])
        self.assertEqual(observed["power_domain"], {"node": RPMHPD, "id": 6})
        self.assertEqual(observed["required_opp"], OPP)
        for key in ("native_probe_completed", "native_binding_qualified", "full_dt_qualified", "icc_sync_qualified"):
            self.assertIs(observed[key], False)
        changes = (
            ("/", "model", b"wrong\0"),
            ("/chosen", "tb371fc,qemu-consumer-profile", consumer.PROFILE.encode("ascii") + b"\0"),
            (VIDEO, "compatible", b"qcom,sm8150-videocc\0"),
            (VIDEO, "reg", struct.pack(">4I", 0, 0xabf0004, 0, 0x10000)),
            (GCC, "reg", struct.pack(">4I", 0, 0x100000, 0, 0x10000)),
            (RPMHCC, "#clock-cells", struct.pack(">I", 0)),
            (VIDEO, "#reset-cells", struct.pack(">I", 2)),
            (VIDEO, "#power-domain-cells", b""),
            (VIDEO, "clock-names", b"iface\0bi_tcxo_ao\0bi_tcxo\0"),
            (VIDEO, "clocks", struct.pack(">6I", 43, 195, 61, 0, 61, 1)),
            (VIDEO, "clocks", struct.pack(">6I", 43, 196, 61, 1, 61, 0)),
            (VIDEO, "power-domains", struct.pack(">2I", 71, 5)),
            (VIDEO, "required-opps", struct.pack(">I", 71)),
            (RPMH, "status", b"disabled\0"), (VIDEO, "status", b"disabled\0"),
            (OPP, "status", b"disabled\0"), (GCC, "phandle", b"\0" * 4),
            (RPMHCC, "phandle", b"\xff" * 4), (OPP, "phandle", b""),
        )
        for node, key, value in changes:
            bad = copy.deepcopy(nodes); bad[node][key] = value
            with self.subTest(node=node, key=key, value=value), \
                 mock.patch.object(consumer, "read_dtb", return_value=(bad, strings)), self.assertRaises(ValueError):
                consumer.check_native_videocc_dtb(Path("/authored.dtb"))
        for missing in (GCC, RPMHCC, RPMHPD, OPP):
            bad = copy.deepcopy(nodes); del bad[missing]
            with self.subTest(missing=missing), \
                 mock.patch.object(consumer, "read_dtb", return_value=(bad, strings)), self.assertRaises(ValueError):
                consumer.check_native_videocc_dtb(Path("/authored.dtb"))
        bad = copy.deepcopy(nodes); bad["/duplicate"] = {"phandle": nodes[OPP]["phandle"]}
        with mock.patch.object(consumer, "read_dtb", return_value=(bad, strings)), self.assertRaises(ValueError):
            consumer.check_native_videocc_dtb(Path("/authored.dtb"))

    def test_command_changes_exactly_three_globals_and_one_blacklist_item(self):
        options = {**mdss.command_options(), "native_mdss": True}
        old = consumer.command(Path("/qemu"), Path("/inputs"), **options)
        explicit_off = consumer.command(Path("/qemu"), Path("/inputs"), **options, native_videocc=False)
        self.assertEqual(old, explicit_off)
        selected = consumer.command(Path("/qemu"), Path("/inputs"), **options, native_videocc=True)
        append_at = old.index("-append") + 1
        self.assertEqual(old[append_at].count("video_cc_sm8250_driver_init,"), 1)
        self.assertEqual(selected[append_at],
                         old[append_at].replace("video_cc_sm8250_driver_init,", "", 1))
        self.assertIn("gpu_cc_sm8250_driver_init,", selected[append_at])
        restored = selected[:]
        restored[restored.index("-append") + 1] = old[append_at]
        for value in GLOBALS:
            self.assertEqual(restored.count(value), 1)
            index = restored.index(value)
            self.assertEqual(restored[index - 1], "-global")
            del restored[index - 1:index + 1]
        self.assertEqual(restored, old)
        self.assertEqual(selected[selected.index("-machine") + 1], old[old.index("-machine") + 1])
        options["native_mdss"] = False
        with self.assertRaises(ValueError):
            consumer.command(Path("/qemu"), Path("/inputs"), **options, native_videocc=True)

    def test_cli_exposes_only_explicit_build_run_boolean(self):
        cases = (
            ("build", "build", ["--linux-source", "/linux", "--dtc", "/dtc", "--output", "/out"]),
            ("run", "run_guest", ["--qemu", "/qemu", "--qemu-source", "/source",
                                 "--artifacts", "/inputs", "--output", "/out"]),
        )
        for action, function, required in cases:
            for enabled in (False, True):
                argv = ["consumer", action, *required, *(["--native-videocc"] if enabled else [])]
                with self.subTest(action=action, enabled=enabled), \
                     mock.patch.object(consumer.sys, "argv", argv), \
                     mock.patch.object(consumer, function) as called:
                    consumer.main()
                called.assert_called_once()
                self.assertIs(called.call_args.args[0].native_videocc, enabled)

    def test_actual_source_capture_rejects_content_missing_and_symlink(self):
        for index, mutation in enumerate(("content", "missing", "symlink")):
            root = self.root / ("capture-" + str(index))
            expected = self.source_fixture(root)
            path = root / next(iter(SOURCES))
            with mock.patch.object(consumer, "NATIVE_VIDEOCC_SOURCES", expected):
                capture = consumer.native_videocc_capture(root)
                consumer.verify_native_videocc_capture(root, capture)
                raw = path.read_bytes()
                if mutation == "content":
                    path.write_bytes(b"A" + raw[1:])
                elif mutation == "missing":
                    path.unlink()
                else:
                    target = root / "owned-target"; target.write_bytes(raw)
                    path.unlink(); path.symlink_to(target)
                with self.subTest(mutation=mutation), self.assertRaises((OSError, ValueError)):
                    consumer.native_videocc_capture(root)
                record = {"error": "original strict rejection", "guest_checks_completed": False}
                self.assertFalse(consumer.retain_native_videocc(record, root, capture))
                self.assertEqual(record["error"], "original strict rejection")
                self.assertFalse(record["guest_checks_completed"])
                self.assertEqual(record[RUNTIME_KEYS[1]]["source_count"], 6)
                self.assertLessEqual(len(record[RUNTIME_KEYS[1]]["error"]), 240)

    def test_source_retention_rejects_same_bytes_new_inode_and_incomplete_capture(self):
        root = self.root / "source-retention"
        expected = self.source_fixture(root)
        with mock.patch.object(consumer, "NATIVE_VIDEOCC_SOURCES", expected):
            capture = consumer.native_videocc_capture(root)
            result = {}
            self.assertTrue(consumer.retain_native_videocc(result, root, capture))
            self.assertEqual(result[RUNTIME_KEYS[1]], {"verified": True, "source_count": 6})
            path = root / list(SOURCES)[-1]
            replacement = path.with_name(path.name + ".owned-replacement")
            replacement.write_bytes(path.read_bytes())
            self.assertNotEqual(path.stat().st_ino, replacement.stat().st_ino)
            os.replace(replacement, path)
            self.assertEqual(consumer.identity(path), expected[list(SOURCES)[-1]])
            self.assertFalse(consumer.retain_native_videocc(result, root, capture))
            for incomplete in (None, {}, {key: value for key, value in capture.items()
                                          if key != next(iter(capture))}):
                with self.subTest(incomplete=incomplete is None):
                    self.assertFalse(consumer.retain_native_videocc(result, root, incomplete))

    def test_payload_recheck_requires_identical_selection_and_keeps_init_headers_and_archive(self):
        out = self.root / "owned-inputs"
        build, raw = self.owned_build(out)
        retained = {name: consumer.identity(out / name) for name in (
            "Image", "init", "initramfs.cpio.gz", "native-mdss-plan.h",
            "native-qce-bwmon-plan.h", "usb-module-plan.h")}
        options = dict(usb_reference=True, native_qce_bwmon=True, native_mdss=True)
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(out, build, self.pin, **options)
        with mock.patch.object(consumer, "read_dtb", return_value=dt_fixture()):
            observed, kept = consumer.check_cpufreq_runtime_payloads(
                out, build, self.pin, **options, native_videocc=True)
            self.assertEqual(kept, raw)
            self.assertEqual(observed, build["icc_kernel_bundle"])
            self.assertNotIn("diagnostic_profile", json.loads(raw["bundle.json"]))
            for field, replacement in (
                    ("native_videocc_kernel", {}),
                    ("native_videocc_dt", {**build["native_videocc_dt"], "native_probe_completed": 0})):
                changed = copy.deepcopy(build); changed[field] = replacement
                with self.subTest(field=field), self.assertRaises(ValueError):
                    consumer.check_cpufreq_runtime_payloads(
                        out, changed, self.pin, **options, native_videocc=True)
        old = {key: value for key, value in build.items() if key not in BUILD_KEYS}
        with self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(out, old, self.pin, **options, native_videocc=True)
        with mock.patch.object(consumer, "check_native_videocc_dtb",
                               side_effect=AssertionError("default path read VIDEOCC DT")) as dt_check, \
             mock.patch.object(consumer, "native_videocc_capture",
                               side_effect=AssertionError("default path read VIDEOCC sources")) as source_check:
            self.assertEqual(consumer.check_cpufreq_runtime_payloads(out, old, self.pin, **options)[1], raw)
        dt_check.assert_not_called(); source_check.assert_not_called()
        self.assertEqual(retained, {name: consumer.identity(out / name) for name in retained})
        header = out / "native-mdss-plan.h"
        header.write_bytes(header.read_bytes() + b"changed owned header\n")
        with mock.patch.object(consumer, "read_dtb", return_value=dt_fixture()), self.assertRaises(ValueError):
            consumer.check_cpufreq_runtime_payloads(out, build, self.pin, **options, native_videocc=True)

    def test_build_binds_config_dt_and_final_payload_without_new_compile_flags_or_inputs(self):
        records = []
        for enabled in (False, True):
            args = self.build_args(output=self.root / ("compiled-on" if enabled else "compiled-off"),
                                   native_videocc=enabled)
            self.assertFalse(hasattr(args, "qemu_source"))
            def compile_fixture(argv, *, stdout, env=None, **kwargs):
                # Explicit compiler/DT-tool boundary, never a guest execution.
                if "-o" in argv:
                    target = Path(argv[argv.index("-o") + 1])
                    target.write_bytes(native.dummy_elf() if target.name in ("init", consumer.NATIVE_QBW_PROBE)
                                       else b"authored DT output")
                elif env and "OUTPUT_DTB" in env:
                    Path(env["OUTPUT_DTB"]).write_bytes(b"authored baseline DT")
                return SimpleNamespace(returncode=0)
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=compile_fixture))
                stack.enter_context(mock.patch.object(consumer, "cpufreq_dt_sources", return_value={"authored": True}))
                stack.enter_context(mock.patch.object(consumer, "normalize_overlay"))
                stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                    "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
                for name in ("check_usb_reference_dtb", "check_native_qbw_dtb", "check_native_mdss_dtb"):
                    stack.enter_context(mock.patch.object(consumer, name, return_value={"authored": True}))
                stack.enter_context(mock.patch.object(consumer, "read_dtb", return_value=dt_fixture()))
                gate = stack.enter_context(mock.patch.object(
                    consumer, "check_native_qbw_payloads", wraps=consumer.check_native_qbw_payloads))
                dt_check = stack.enter_context(mock.patch.object(
                    consumer, "check_native_videocc_dtb", wraps=consumer.check_native_videocc_dtb))
                source_capture = stack.enter_context(mock.patch.object(
                    consumer, "native_videocc_capture", side_effect=AssertionError("build read QEMU sources")))
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    consumer.build(args)
            source_capture.assert_not_called()
            build = json.loads((args.output / "build.json").read_text())
            public = json.loads(output.getvalue())
            self.assertTrue(build["build_completed"]); self.assertFalse(build["guest_started"])
            self.assertEqual(build["inputs"]["new_signed_modules"], 28)
            for key in RUNTIME_KEYS:
                self.assertNotIn(key, build)
            if enabled:
                self.assertEqual(build[CONFIG_KEY], self.configuration())
                self.assertEqual(build["native_videocc_dt"], self.dt_contract())
                self.assertEqual(build["native_videocc_kernel"],
                                 consumer.check_native_videocc_kernel(self.read()[1]))
                self.assertEqual(public[CONFIG_KEY], self.configuration())
                self.assertIs(gate.call_args.kwargs["native_videocc"], True)
                self.assertGreaterEqual(dt_check.call_count, 2)
            else:
                dt_check.assert_not_called()
                for key in BUILD_KEYS:
                    self.assertNotIn(key, build); self.assertNotIn(key, public)
                self.assertNotIn("native_videocc", gate.call_args.kwargs)
            commands = [[item.replace(str(args.output), "/SAME-OUTPUT") for item in row["argv"]]
                        for row in build["commands"]]
            self.assertFalse(any("VIDEOCC" in item or "videocc" in item
                                 for command in commands for item in command))
            records.append((commands, {name: (args.output / name).read_bytes() for name in (
                "init", "initramfs.cpio.gz", "usb-module-plan.h",
                "native-qce-bwmon-plan.h", "native-mdss-plan.h")}))
        self.assertEqual(records[0], records[1])
        for changes in ({"cpufreq_reference": False}, {"native_mdss": False}, {"native_videocc": 1}):
            with self.subTest(changes=changes), mock.patch.object(consumer, "build_cpufreq") as started:
                with self.assertRaises(ValueError):
                    consumer.build(self.build_args(**changes))
                started.assert_not_called()

    def test_run_rejects_absent_changed_or_orphan_selection_before_qemu_snapshot(self):
        out = self.root / "rejected-inputs"
        build, _ = self.owned_build(out)
        unselected = {key: value for key, value in build.items() if key not in BUILD_KEYS}
        cases = (
            (False, copy.deepcopy(build)),
            (True, copy.deepcopy(unselected)),
            (False, {**copy.deepcopy(unselected), RUNTIME_KEYS[0]: {}}),
            (True, {**copy.deepcopy(build), "native_videocc_kernel": None}),
            (True, copy.deepcopy(build)),  # Valid selection still needs an external QEMU contract.
        )
        for index, (enabled, data) in enumerate(cases):
            (out / "build.json").write_text(json.dumps(data) + "\n")
            args = SimpleNamespace(output=self.root / ("rejected-run-" + str(index)),
                artifacts=out, ufs_reference=True, usb_reference=True, usb_synthetic_model_inputs=True,
                native_qce_bwmon=True, native_mdss=True, native_qce_smmu_sid=native.SID,
                native_videocc=enabled, timeout=600)
            with self.subTest(enabled=enabled), mock.patch.object(consumer, "snapshot_qemu") as captured:
                with self.assertRaisesRegex(ValueError, "VIDEOCC"):
                    consumer.run_guest(args)
                captured.assert_not_called()
            result = json.loads((args.output / "run.json").read_text())
            self.assertFalse(result["guest_checks_completed"])
            self.assertNotIn("qemu_launch_attempted", result)

    def test_run_retains_sources_after_strict_failure_and_rejects_late_source_change(self):
        for index, stage in enumerate(("default-off", "strict-error", "strict-error-with-source-change", "late-only-source-change")):
            enabled = stage != "default-off"
            change_source = stage == "strict-error-with-source-change"
            late_change = stage == "late-only-source-change"
            usb_plan, native_plan, whole, plan = self.plans()
            serial = (mdss.serial_fixture(usb_plan, native_plan, whole, plan, self.pin, self.probe) +
                      cpu.ufs_serial_fixture())
            old = legacy.ConsumerAcceptanceTests(); old.setUp()
            self.addCleanup(old.doCleanups)
            harness = self.root / ("run-harness-" + str(index)); harness.mkdir()
            source_loader = consumer.load_guard
            args = old._run_fixture(harness, serial.decode("ascii"))
            qemu_guard_loader = consumer.load_guard
            try:
                args.timeout = 600
                for key in ("ufs_reference", "usb_reference", "usb_synthetic_model_inputs",
                            "native_qce_bwmon", "native_mdss"):
                    setattr(args, key, True)
                args.native_qce_smmu_sid = native.SID
                args.native_videocc = enabled
                args.icc_bundle_sha256 = self.pin
                args.qemu_contract = harness / "contract.json"; args.qemu_contract_sha256 = "2" * 64
                source_raw = b"authored source identity fixture\n"
                for name in ("hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c",
                             "hw/misc/qcom-devfreq-fw.c", "hw/intc/qcom-pdc.c",
                             "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
                             "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                             "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events",
                             "hw/misc/qcom-sm8250-qce-bam-sha256.c", "hw/misc/qcom-sm8250-bwmon.c",
                             "hw/misc/qcom-sm8250-dispcc.c", "hw/misc/qcom-mdss-gdsc.c",
                             "hw/misc/qcom-sm8250-mdss-ubwc.c", "hw/misc/qcom-sm8250-mdss-rsc.c",
                             "hw/display/qcom-sm8250-dp-host.c", "hw/display/qcom-sm8250-dp-host-core.c",
                             "include/hw/display/qcom-sm8250-dp-host.h",
                             "include/hw/display/qcom-sm8250-dp-host-core.h"):
                    path = args.qemu_source / name; path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(source_raw)
                expected = self.source_fixture(args.qemu_source) if enabled else SOURCES
                parser_inputs = []
                def load_fixture(name, raw, path):
                    if name == "consumer_model_only":
                        return qemu_guard_loader(name, raw, path)
                    self.assertEqual(name, "consumer_native_qce_probe")
                    parser_inputs.append({"bytes": len(raw), "sha256": consumer.sha(raw)})
                    return source_loader(name, raw, path)
                with contextlib.ExitStack() as stack:
                    stack.enter_context(mock.patch.object(consumer, "NATIVE_VIDEOCC_SOURCES", expected))
                    build, _ = self.owned_build(args.artifacts, enabled=enabled)
                    source_capture = stack.enter_context(mock.patch.object(
                        consumer, "native_videocc_capture", wraps=consumer.native_videocc_capture))
                    stack.enter_context(mock.patch.object(consumer, "read_dtb", return_value=dt_fixture()))
                    stack.enter_context(mock.patch.object(consumer, "load_guard", side_effect=load_fixture))
                    for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                        stack.enter_context(mock.patch.object(consumer, key, consumer.sha(source_raw)))
                    stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={
                        "contract": {"model_only_sha256": consumer.USB_MODEL_INPUT_GUARD_SHA}}))
                    stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                        "tsens_reference": {"configuration": usb.tsens.CONFIG}, "cpufreq_reference": {}}))
                    for function, key in (("check_usb_reference_dtb", "usb_dt_contract"),
                                          ("check_native_qbw_dtb", "native_qce_bwmon_dt"),
                                          ("check_native_mdss_dtb", "native_mdss_dt")):
                        stack.enter_context(mock.patch.object(consumer, function, return_value=build[key]))
                    prior = consumer.subprocess.run.side_effect
                    def guest_fixture(argv, stdout, **kwargs):
                        (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                        result = prior(argv, stdout, **kwargs)
                        file_node = json.loads(argv[argv.index("-blockdev") + 1])
                        self.assertEqual(file_node["node-name"], "ufs-reference-file")
                        fd = int(Path(file_node["filename"]).name)
                        self.assertEqual(os.pwrite(fd, consumer.ufs_payload(), consumer.UFS_IO_OFFSET),
                                         consumer.UFS_IO_BYTES)
                        if change_source:
                            path = args.qemu_source / list(expected)[-1]
                            path.write_bytes(path.read_bytes() + b"changed after launch\n")
                        return result
                    executed = stack.enter_context(mock.patch.object(
                        consumer.subprocess, "run", side_effect=guest_fixture))
                    # These are control-flow verdicts, not real CPU/L3
                    # qualification. Every independent child still uses its
                    # actual parser/retention over the authored records.
                    original_error = "selected CPU transition lacks the derived L3 request; authored control-flow rejection"
                    error = "native VIDEOCC source retention failed" if late_change else original_error
                    if late_change:
                        stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                                                              return_value={"guest_checks_completed": True}))
                    else:
                        stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                                                              side_effect=ValueError(original_error)))
                    retain_actual = consumer.retain_native_videocc
                    retention_calls = []
                    def retain_then_change(*positional):
                        verified = retain_actual(*positional)
                        retention_calls.append(verified)
                        if late_change and len(retention_calls) == 1:
                            self.assertTrue(verified)
                            path = args.qemu_source / list(expected)[-1]
                            path.write_bytes(path.read_bytes() + b"changed only after first retention\n")
                        return verified
                    stack.enter_context(mock.patch.object(consumer, "retain_native_videocc",
                                                          side_effect=retain_then_change))
                    with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(
                            ValueError, "source retention failed" if late_change else "derived L3 request"):
                        consumer.run_guest(args)
                executed.assert_called_once()
                launch = json.loads((args.output / "launch.json").read_text())
                result = json.loads((args.output / "run.json").read_text())
                if enabled:
                    source_capture.assert_called_once()
                    for key in BUILD_KEYS:
                        self.assertEqual(launch[key], build[key])
                        self.assertEqual(result[key], build[key])
                    self.assertEqual(launch[RUNTIME_KEYS[0]], expected)
                    self.assertEqual(result[RUNTIME_KEYS[0]], expected)
                    self.assertIs(result[RUNTIME_KEYS[1]]["verified"], not change_source and not late_change)
                    self.assertEqual(retention_calls, [True, False] if late_change else [not change_source])
                    self.assertEqual(result[RUNTIME_KEYS[1]]["source_count"], 6)
                    for key in FALSE_FIELDS:
                        self.assertIs(result[CONFIG_KEY][key], False)
                else:
                    source_capture.assert_not_called()
                    self.assertEqual(retention_calls, [])
                    for key in (*BUILD_KEYS, *RUNTIME_KEYS):
                        self.assertNotIn(key, launch)
                        self.assertNotIn(key, result)
                self.assertEqual(result["error"], error)
                self.assertFalse(result["guest_checks_completed"])
                self.assertEqual(parser_inputs, [build["native_qce_bwmon_sources"]["qce_native_hash_probe.py"]] * 2)
                self.assertTrue(result["qce_native_hash"]["retained_inputs_verified"])
                self.assertTrue(result["mdss_native"]["retained_inputs_verified"])
                for key in ("ufs_reference", "usb_reference", "qce_native_hash", "bwmon_native", "mdss_native"):
                    self.assertTrue(result[key]["passed"])
                argv = result["guard_validated_argv"]
                for value in GLOBALS:
                    self.assertEqual(argv.count(value), int(enabled))
                append = argv[argv.index("-append") + 1]
                self.assertEqual(append.count("video_cc_sm8250_driver_init,"), int(not enabled))
                self.assertIn("gpu_cc_sm8250_driver_init,", append)
                fds = args.boundary_observations["pass_fds"]
                self.assertEqual(len(fds), 7); self.assertEqual(len(set(fds)), 7)
                for fd in fds:
                    with self.assertRaises(OSError):
                        os.fstat(fd)
            finally:
                old.doCleanups()



if __name__ == "__main__":
    unittest.main(verbosity=2)
