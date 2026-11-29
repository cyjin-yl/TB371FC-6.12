#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Paused-gate regression fixtures; these tests do not execute a guest VM."""
import copy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import launch_second_stage as launch
from test_boot_formats import Tree, image


BOOTARGS = "console=ttyMSM0,115200n8 module.sig_enforce=1 root=/dev/sda ro"


def final_dtb(start, size):
    return (Tree().begin("").prop("compatible", b"lenovo,tb371fc\0qcom,sm8250\0")
            .prop("#address-cells", struct.pack(">I", 2))
            .prop("#size-cells", struct.pack(">I", 2))
            .begin("chosen").prop("bootargs", BOOTARGS.encode() + b"\0")
            .prop("linux,initrd-start", struct.pack(">Q", start))
            .prop("linux,initrd-end", struct.pack(">Q", start + size))
            .end().end().finish())


class FakeProcess:
    def __init__(self):
        self.returncode = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fixture-qemu", timeout)
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9


class FakeQMP:
    def __init__(self, process, inputs, out, *, corrupt_kernel=False,
                 duplicate_kernel=False, missing_initrd=False, dump_error=False,
                 panic=False, exit_after_gate=False, stay_alive=False,
                 missing_uart_property=None, stop_error=False, hyp_timer_readback=10, hyp_timer_error=False,
                 pdc_version=0x20000, pdc_pins=138, pdc_error=None,
                 psci_readback=True, psci_error=None):
        self.process, self.out = process, out
        self.messages, self.commands = [], []
        self.closed = False
        self.dump_error, self.panic = dump_error, panic
        self.exit_after_gate, self.status_queries = exit_after_gate, 0
        self.stay_alive, self.running = stay_alive, False
        self.missing_uart_property, self.stop_error = missing_uart_property, stop_error
        self.hyp_timer_readback, self.hyp_timer_error = hyp_timer_readback, hyp_timer_error
        self.pdc_version, self.pdc_pins, self.pdc_error = pdc_version, pdc_pins, pdc_error
        self.psci_readback, self.psci_error = psci_readback, psci_error
        base = inputs["kernel_load_base"]
        kernel_start = base + 2 * launch.MIB
        initrd_start = base + 128 * launch.MIB
        dtb_start = (initrd_start + len(inputs["raw"]["initrd"]) + 2 * launch.MIB - 1) & ~(2 * launch.MIB - 1)
        loaded_kernel = bytearray(inputs["raw"]["kernel"])
        if corrupt_kernel:
            # Preserve the entire header: a header-only verifier would pass.
            loaded_kernel[70] ^= 0xff
        self.payloads = {kernel_start: bytes(loaded_kernel),
                         initrd_start: inputs["raw"]["initrd"],
                         dtb_start: final_dtb(initrd_start, len(inputs["raw"]["initrd"]))}
        self.roms = [
            {"start": base, "size": 48, "name": "bootloader"},
            {"start": kernel_start, "size": len(loaded_kernel), "name": str(inputs["paths"]["kernel"])},
            {"start": initrd_start, "size": len(self.payloads[initrd_start]), "name": str(inputs["paths"]["initrd"])},
            {"start": dtb_start, "size": len(self.payloads[dtb_start]), "name": "dtb"},
        ]
        if duplicate_kernel:
            self.roms.append(dict(self.roms[1]))
        if missing_initrd:
            self.roms.pop(2)

    def command(self, name, arguments=None, timeout=15):
        self.commands.append((name, arguments))
        if name == "query-version":
            return {"qemu": {"major": 10, "minor": 0, "micro": 0}, "package": "fixture"}
        if name == "query-status":
            self.status_queries += 1
            if self.exit_after_gate and self.status_queries == 2:
                self.process.returncode = 17
            return {"running": self.running, "status": "running" if self.running else "paused"}
        if name == "query-cpus-fast":
            return [{"cpu-index": index} for index in range(8)]
        if name == "human-monitor-command":
            if arguments["command-line"] == "info registers":
                return "CPU#%d\nPC=00000000a0200000\n" % arguments["cpu-index"]
            if arguments["command-line"] == "info registers -a":
                return "".join("CPU#%d\nPC=00000000a0200000\n" % index for index in range(8))
            if arguments["command-line"].startswith("xp /1xw "):
                return arguments["command-line"].split()[-1] + ": 0x00000000\n"
            return "\n".join('addr={start:x} size=0x{size:x} mem=ram name="{name}"'.format(**r)
                              for r in self.roms) + "\n"
        if name == "pmemsave":
            if self.dump_error:
                raise ValueError("fixture QMP memory failure")
            Path(arguments["filename"]).write_bytes(self.payloads[arguments["val"]])
            return {}
        if name == "cont":
            text = "Linux version 6.12.114-fixture\n"
            if self.panic:
                text += "Kernel panic - not syncing: fixture failure\nCall trace:\n"
            (self.out / "serial.log").write_text(text)
            self.running = True
            if not self.stay_alive:
                self.process.returncode = 0
            return {}
        if name == "stop":
            if self.stop_error:
                raise ValueError("fixture stop failure")
            self.running = False
            return {}
        if name == "qom-get":
            if arguments == {"path": "/machine", "property": "psci-cpuidle-reference"}:
                if self.psci_error is not None:
                    raise self.psci_error
                return self.psci_readback
            if arguments["path"] == "/machine/pdc":
                if self.pdc_error == arguments["property"]:
                    raise ValueError("fixture PDC property unavailable")
                return {"reference-version": self.pdc_version,
                        "num-pins": self.pdc_pins}[arguments["property"]]
            if arguments == {"path": "/machine", "property": "hyp-timer-ppi"}:
                if self.hyp_timer_error:
                    raise ValueError("fixture HYP timer property unavailable")
                return self.hyp_timer_readback
            if arguments["property"] == self.missing_uart_property:
                raise ValueError("fixture optional property unavailable")
            if arguments["property"] == "link-state":
                return "down"
            return 0
        if name == "query-blockstats":
            return [{"device": "stage2-root", "stats": {"rd_operations": 0}}]
        if name == "quit":
            self.process.returncode = 0
            return {}
        raise AssertionError("unexpected fixture command: " + name)

    def receive(self, timeout):
        return None

    def close(self):
        self.closed = True


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        raw = {"kernel": image(stored=80, effective=4 * launch.MIB),
               "initrd": b"fixture-raw-initrd", "dtb": b"fixture-input-dtb",
               "config": b'CONFIG_CMDLINE_FROM_BOOTLOADER=y\n',
               "certificate": b"fixture-public-cert"}
        paths = {}
        for name in ("qemu", "kernel", "initrd", "dtb", "config", "certificate", "rootfs"):
            paths[name] = self.root / name
            paths[name].write_bytes(raw.get(name, b"fixture"))
        self.inputs = {"paths": paths, "raw": raw, "release": "6.12.114-fixture",
                       "bootargs": BOOTARGS, "kernel_load_base": 0xa0000000,
                       "identities": {name: launch.identity(path.read_bytes()) for name, path in paths.items()}}
        self.out = self.root / "new-output"
        self.process = FakeProcess()
        self.qmp = None
        self.validator_calls = []

    def tearDown(self):
        self.temp.cleanup()

    def run_fixture(self, *, run_seconds=0, unchanged=None, reject_layout=False, hyp_timer_ppi=None,
                    pdc_reference=False, psci_cpuidle_reference=False,
                    use_default_unchanged=False, **options):
        def qmp_factory(path, process, timeout):
            self.qmp = FakeQMP(process, self.inputs, self.out, **options)
            return self.qmp

        def validator(*args):
            self.validator_calls.append(args)
            if reject_layout:
                raise ValueError("fixture known-reservation collision")
            return {"status": "simulated_layout_valid", "physical_boot_verified": False}

        return launch.run_prepared(self.inputs, self.out, run_seconds,
                                   process_factory=lambda *args, **kwargs: self.process,
                                   qmp_factory=qmp_factory,
                                   unchanged=None if use_default_unchanged else unchanged or (lambda inputs: None),
                                   validator=validator, hyp_timer_ppi=hyp_timer_ppi,
                                   pdc_reference=pdc_reference,
                                   psci_cpuidle_reference=psci_cpuidle_reference)

    def assert_never_continued(self, result):
        self.assertFalse(result["cont_issued"])
        self.assertNotIn("cont", [name for name, args in self.qmp.commands])
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertTrue(self.qmp.closed)
        self.assertNotIn("end_diagnostics", result)
        self.assertNotIn("stop", [name for name, args in self.qmp.commands])

    def test_command_consumes_explicit_loader_dtb_and_snapshot_root(self):
        command = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"))
        self.assertEqual(command[command.index("-M") + 1], "tb371fc,kernel-load-base=0xa0000000")
        self.assertEqual(command[command.index("-dtb") + 1], str(self.inputs["paths"]["dtb"]))
        self.assertIn("-S", command)
        self.assertIn("snapshot=on", command[command.index("-drive") + 1])
        self.assertEqual(command[command.index("-nic") + 1], "none")

    def test_paused_success_checks_full_bytes_without_guest_boot_claim(self):
        result = self.run_fixture()
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["layout_gate_passed"])
        self.assert_never_continued(result)
        observed = self.validator_calls[0][-1]
        self.assertEqual(observed["ram"], launch.BOARD_RAM)
        self.assertEqual(observed["kernel_address"], 0xa0200000)
        self.assertEqual(observed["loader_reserved"], [{"start": 0xa0000000, "size": 48}])
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["physical_boot_verified"])
        self.assertEqual(result["owner_native_linux_passes_added"], 0)

    def test_unspecified_hyp_timer_preserves_old_machine_and_qmp_path(self):
        result = self.run_fixture(run_seconds=1, hyp_timer_error=True)
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["cont_issued"])
        self.assertIsNone(result["hyp_timer_ppi"])
        self.assertNotIn("hyp-timer-ppi", " ".join(result["command"]))
        self.assertNotIn("hyp_timer_configuration", result["layout"])
        self.assertNotIn("qom-get", [name for name, args in self.qmp.commands])

    def test_explicit_hyp_timer_routes_are_read_back_before_cont(self):
        for ppi in (10, 12):
            with self.subTest(ppi=ppi):
                self.out = self.root / ("route-" + str(ppi))
                self.process = FakeProcess()
                result = self.run_fixture(run_seconds=1, hyp_timer_ppi=ppi, hyp_timer_readback=ppi)
                self.assertEqual(result["exit_code"], 0, result["controller_errors"])
                self.assertTrue(result["cont_issued"])
                command = result["command"]
                self.assertEqual(command[command.index("-M") + 1],
                                 "tb371fc,kernel-load-base=0xa0000000,hyp-timer-ppi=" + str(ppi))
                self.assertEqual(result["layout"]["hyp_timer_configuration"], {
                    "qom_path": "/machine", "property": "hyp-timer-ppi",
                    "requested_ppi": ppi, "observed_ppi": ppi, "configured_intid": 16 + ppi,
                    "checked_while_paused": True, "scope": "machine property readback only"})
                names = [name for name, args in self.qmp.commands]
                self.assertLess(names.index("qom-get"), names.index("cont"))
                self.assertEqual(names.count("cont"), 1)
                self.assertTrue(result["cleanup"]["child_reaped"])

    def test_wrong_typed_or_missing_hyp_timer_readback_never_continues(self):
        cases = [(12, False), ("10", False), (True, False), (10.0, False), (10, True)]
        for index, (readback, missing) in enumerate(cases):
            with self.subTest(readback=readback, missing=missing):
                self.out = self.root / ("bad-route-" + str(index))
                self.process = FakeProcess()
                result = self.run_fixture(run_seconds=1, hyp_timer_ppi=10,
                                          hyp_timer_readback=readback, hyp_timer_error=missing)
                self.assertEqual(result["exit_code"], 1)
                self.assertFalse(result["layout_gate_passed"])
                self.assert_never_continued(result)

    def test_invalid_hyp_timer_setting_rejected_before_output_or_spawn(self):
        for ppi in (True, 10.0, "10", 0, 26):
            with self.subTest(ppi=ppi), self.assertRaises(ValueError):
                self.run_fixture(run_seconds=1, hyp_timer_ppi=ppi)
            self.assertFalse(self.out.exists())
            self.assertIsNone(self.qmp)

    def test_hyp_timer_option_is_independent_of_firmware_profile(self):
        command = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"),
                                      firmware_profile="linux-reference-v1", hyp_timer_ppi=10)
        self.assertEqual(command[command.index("-M") + 1],
                         'tb371fc,kernel-load-base=0xa0000000,rpmh-profile=reference,rpmh-boot-configured=on,aop-profile=reference-qdss-vote,smem-profile=reference-empty,hyp-timer-ppi=10')
        self.assertEqual(command[command.index("-global") + 1],
                         "qcom-tcsr-mutex.boot-unlocked-reference=on")

    def test_default_pdc_preserves_unknown_identity_without_new_commands(self):
        result = self.run_fixture(run_seconds=1, pdc_error="reference-version")
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["cont_issued"])
        self.assertIs(result["pdc_reference"], False)
        self.assertNotIn("qcom-pdc", " ".join(result["command"]))
        self.assertNotIn("pdc_reference_configuration", result["layout"])
        self.assertNotIn("qom-get", [name for name, args in self.qmp.commands])

    def test_pdc_reference_checks_exact_properties_before_cont(self):
        result = self.run_fixture(run_seconds=1, pdc_reference=True)
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["cont_issued"])
        command = result["command"]
        self.assertEqual(command[command.index("-global") + 1],
                         "qcom-pdc.reference-version=0x20000")
        self.assertEqual(result["layout"]["pdc_reference_configuration"], {
            "qom_path": "/machine/pdc", "property": "reference-version",
            "requested_version": 131072, "observed_version": 131072, "num_pins": 138,
            "checked_while_paused": True,
            "scope": "explicit synthetic legacy PDC firmware reference; property readback only",
            "physical_identity_verified": False, "physical_interrupts_verified": False})
        cont_index = self.qmp.commands.index(("cont", None))
        for prop in ("reference-version", "num-pins"):
            index = self.qmp.commands.index(("qom-get", {"path": "/machine/pdc", "property": prop}))
            self.assertLess(index, cont_index)
        self.assertEqual([name for name, args in self.qmp.commands].count("cont"), 1)
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertFalse(result["physical_boot_verified"])
        self.assertFalse(result["userspace_verified"])
        self.assertEqual(result["owner_native_linux_passes_added"], 0)

    def test_wrong_typed_or_missing_pdc_readback_never_continues(self):
        cases = ([{"pdc_version": value} for value in
                  (0, 0x30200, True, 131072.0, "131072", None)] +
                 [{"pdc_pins": value} for value in (137, True, 138.0, "138")] +
                 [{"pdc_error": name} for name in ("reference-version", "num-pins")])
        for index, options in enumerate(cases):
            with self.subTest(options=options):
                self.out = self.root / ("bad-pdc-" + str(index))
                self.process = FakeProcess()
                result = self.run_fixture(run_seconds=1, pdc_reference=True, **options)
                self.assertEqual(result["exit_code"], 1)
                self.assertFalse(result["layout_gate_passed"])
                self.assert_never_continued(result)

    def test_non_boolean_pdc_option_rejected_before_output_or_spawn(self):
        for value in (1, 0, None, "on", 0x20000):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_fixture(run_seconds=1, pdc_reference=value)
            self.assertFalse(self.out.exists())
            self.assertIsNone(self.qmp)

    def test_pdc_reference_is_independent_of_firmware_and_timer_profiles(self):
        for firmware in launch.PROFILES:
            for ppi in (None, 10, 12):
                with self.subTest(firmware=firmware, ppi=ppi):
                    baseline = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"),
                                                   firmware_profile=firmware, hyp_timer_ppi=ppi)
                    selected = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"),
                                                   firmware_profile=firmware, hyp_timer_ppi=ppi,
                                                   pdc_reference=True)
                    offset = selected.index("qcom-pdc.reference-version=0x20000")
                    self.assertEqual(selected[offset - 1], "-global")
                    self.assertEqual(selected.count("qcom-pdc.reference-version=0x20000"), 1)
                    if firmware == launch.NATIVE_REFERENCE_PROFILE:
                        self.assertEqual(selected, baseline)
                    else:
                        self.assertEqual(selected[:offset - 1] + selected[offset + 1:], baseline)

    def test_native_firmware_pdc_selection_still_rejects_non_boolean_options(self):
        for value in (1, None, "on", 0x20000):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "must be a boolean"):
                launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"),
                                    firmware_profile=launch.NATIVE_REFERENCE_PROFILE,
                                    pdc_reference=value)

    def test_pdc_reference_does_not_override_observed_panic(self):
        result = self.run_fixture(run_seconds=1, pdc_reference=True, panic=True)
        self.assertTrue(result["layout_gate_passed"])
        self.assertTrue(result["cont_issued"])
        self.assertEqual(result["exit_code"], 3)
        self.assertTrue(result["runtime_observation"]["fatal_detected"])
        self.assertFalse(result["boot_completed_verified"])
        self.assertFalse(result["userspace_verified"])

    def test_default_psci_preserves_machine_and_omits_property_query(self):
        command = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"))
        explicit_false = launch.make_command(self.inputs, self.out, Path("/tmp/fixture/qmp.sock"),
                                              psci_cpuidle_reference=False)
        self.assertEqual(command, explicit_false)
        result = self.run_fixture(run_seconds=1, psci_error=ValueError("property unavailable"))
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["cont_issued"])
        self.assertIs(result["psci_cpuidle_reference"], False)
        self.assertNotIn("psci-cpuidle-reference", " ".join(result["command"]))
        self.assertNotIn("psci_cpuidle_reference_configuration", result["layout"])
        self.assertNotIn("qom-get", [name for name, args in self.qmp.commands])

    def test_psci_reference_reads_boolean_property_while_paused_before_cont(self):
        result = self.run_fixture(run_seconds=1, psci_cpuidle_reference=True)
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertTrue(result["cont_issued"])
        self.assertIs(result["psci_cpuidle_reference"], True)
        command = result["command"]
        self.assertEqual(command[command.index("-M") + 1],
                         "tb371fc,kernel-load-base=0xa0000000,psci-cpuidle-reference=on")
        self.assertEqual(result["layout"]["psci_cpuidle_reference_configuration"], {
            "qom_path": "/machine", "property": "psci-cpuidle-reference",
            "requested_enabled": True, "observed_enabled": True,
            "checked_while_paused": True,
            "scope": "explicit virtual PSCI idle reference; property readback only"})
        names = [name for name, args in self.qmp.commands]
        index = self.qmp.commands.index(("qom-get", {
            "path": "/machine", "property": "psci-cpuidle-reference"}))
        self.assertLess(names.index("query-status"), index)
        self.assertLess(index, names.index("cont"))
        self.assertEqual(names.count("cont"), 1)
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertTrue(self.qmp.closed)
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["physical_boot_verified"])

    def test_wrong_or_missing_psci_readback_never_continues(self):
        cases = ([{"psci_readback": value} for value in
                  (False, 1, 0, 1.0, "true", "on", None, {}, [])] +
                 [{"psci_error": error} for error in
                  (ValueError("fixture PSCI property unavailable"),
                   TimeoutError("fixture QMP timeout"), EOFError("fixture QMP closed"))])
        for index, options in enumerate(cases):
            with self.subTest(options=options):
                self.out = self.root / ("bad-psci-" + str(index))
                self.process = FakeProcess()
                result = self.run_fixture(run_seconds=1, psci_cpuidle_reference=True, **options)
                self.assertEqual(result["exit_code"], 1)
                self.assertFalse(result["layout_gate_passed"])
                self.assert_never_continued(result)

    def test_non_boolean_psci_option_rejected_before_output_or_spawn(self):
        for value in (1, 0, None, "on", "off", 1.0, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "must be a boolean"):
                self.run_fixture(run_seconds=1, psci_cpuidle_reference=value)
            self.assertFalse(self.out.exists())
            self.assertIsNone(self.qmp)

    def test_psci_reference_is_explicit_across_firmware_timer_and_pdc_profiles(self):
        for firmware in launch.PROFILES:
            for ppi in (None, 10, 12):
                for pdc in (False, True):
                    with self.subTest(firmware=firmware, ppi=ppi, pdc=pdc):
                        options = {"firmware_profile": firmware, "hyp_timer_ppi": ppi,
                                   "pdc_reference": pdc}
                        baseline = launch.make_command(self.inputs, self.out,
                                                       Path("/tmp/fixture/qmp.sock"), **options)
                        selected = launch.make_command(self.inputs, self.out,
                                                       Path("/tmp/fixture/qmp.sock"),
                                                       psci_cpuidle_reference=True, **options)
                        offset = selected.index("-M") + 1
                        self.assertNotIn("psci-cpuidle-reference", baseline[offset])
                        self.assertEqual(selected[offset], baseline[offset] + ",psci-cpuidle-reference=on")
                        self.assertEqual(selected[offset].count("psci-cpuidle-reference=on"), 1)
                        self.assertEqual(selected[:offset] + selected[offset + 1:],
                                         baseline[:offset] + baseline[offset + 1:])

    def test_psci_reference_keeps_layout_failures_and_observed_panic_fatal(self):
        result = self.run_fixture(run_seconds=1, psci_cpuidle_reference=True, reject_layout=True)
        self.assertEqual(result["exit_code"], 1)
        self.assert_never_continued(result)
        self.out = self.root / "psci-panic"
        self.process = FakeProcess()
        result = self.run_fixture(run_seconds=1, psci_cpuidle_reference=True,
                                  hyp_timer_ppi=10, pdc_reference=True, panic=True)
        self.assertTrue(result["layout_gate_passed"])
        self.assertTrue(result["cont_issued"])
        self.assertEqual(result["exit_code"], 3)
        self.assertTrue(result["runtime_observation"]["fatal_detected"])
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertTrue(self.qmp.closed)
        self.assertFalse(result["boot_completed_verified"])
        self.assertFalse(result["userspace_verified"])

    def test_native_profile_uses_r7_stability_and_source_pins(self):
        import second_stage_r7_inputs as r7
        self.assertEqual(launch.R7_INPUT_PROFILES, r7.INPUT_PROFILES)
        self.inputs["input_profile"] = r7.NATIVE_PROFILE
        with mock.patch.object(r7, "verify_unchanged") as stable, \
             mock.patch("second_stage_inputs.verify_unchanged", side_effect=AssertionError("wrong R5 dispatch")):
            result = self.run_fixture(use_default_unchanged=True)
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertEqual(stable.call_count, 3)
        self.assertEqual(result["input_profile"], r7.NATIVE_PROFILE)
        for name in ("second_stage_r7_inputs.py", "derive_second_stage_dtb.py"):
            self.assertEqual(result["source_identities"][name],
                             launch.identity((Path(launch.__file__).parent / name).read_bytes()))

    def test_cli_selects_matching_r7_profile_and_forwards_explicit_pdc_and_psci(self):
        import second_stage_r7_inputs as r7
        result = {"status": "simulated_layout_verified", "layout_gate_passed": True,
                  "cont_issued": False, "exit_code": 0, "controller_errors": []}
        for profile in r7.INPUT_PROFILES:
            with self.subTest(profile=profile), \
                 mock.patch.object(r7, "verify_inputs", return_value={"input_profile": profile}) as verify, \
                 mock.patch.object(launch, "run_prepared", return_value=result) as run, \
                 redirect_stdout(io.StringIO()):
                code = launch.main(["--manifest", str(self.root / "manifest.json"),
                    "--out", str(self.out), "--input-profile", profile,
                    "--input-contract", str(self.root / "contract.json"),
                    "--input-contract-sha256", "a" * 64, "--pdc-reference",
                    "--psci-cpuidle-reference"])
                self.assertEqual(code, 0)
                verify.assert_called_once_with(self.root / "manifest.json", self.root / "contract.json", "a" * 64)
                self.assertEqual(run.call_args.args[0]["input_profile"], profile)
                self.assertIs(run.call_args.kwargs["pdc_reference"], True)
                self.assertIs(run.call_args.kwargs["psci_cpuidle_reference"], True)
        self.assertFalse(self.out.exists())

    def test_cli_rejects_r7_profile_mismatch_before_output_or_spawn(self):
        import second_stage_r7_inputs as r7
        for selected in r7.INPUT_PROFILES:
            for actual in (None, *(p for p in r7.INPUT_PROFILES if p != selected)):
                with self.subTest(selected=selected, actual=actual), \
                     mock.patch.object(r7, "verify_inputs", return_value={"input_profile": actual}), \
                     mock.patch.object(launch, "run_prepared") as run, \
                     redirect_stderr(io.StringIO()) as stderr:
                    code = launch.main(["--manifest", str(self.root / "manifest.json"),
                        "--out", str(self.out), "--input-profile", selected,
                        "--input-contract", str(self.root / "contract.json"),
                        "--input-contract-sha256", "a" * 64])
                    self.assertEqual(code, 1)
                    self.assertIn("differs from the selected CLI profile", stderr.getvalue())
                    run.assert_not_called()
                self.assertFalse(self.out.exists())

    def test_native_cli_requires_explicit_pinned_contract(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            launch.main(["--manifest", str(self.root / "manifest.json"), "--out", str(self.out),
                         "--input-profile", "r7-native-embedded-v1"])
        self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(self.out.exists())

    def test_r5_cli_preserves_legacy_manifest_without_profile_field(self):
        result = {"status": "simulated_layout_verified", "layout_gate_passed": True,
                  "cont_issued": False, "exit_code": 0, "controller_errors": []}
        with mock.patch("second_stage_inputs.verify_inputs", return_value=self.inputs) as verify, \
             mock.patch.object(launch, "run_prepared", return_value=result) as run, \
             redirect_stdout(io.StringIO()):
            code = launch.main(["--manifest", str(self.root / "manifest.json"), "--out", str(self.out)])
        self.assertEqual(code, 0)
        verify.assert_called_once_with(self.root / "manifest.json")
        self.assertIs(run.call_args.kwargs["pdc_reference"], False)
        self.assertIs(run.call_args.kwargs["psci_cpuidle_reference"], False)
        self.assertNotIn("input_profile", run.call_args.args[0])

    def test_frozen_or_unknown_profiles_keep_120_second_bound(self):
        for profile in (None, *(p for p in launch.INPUT_PROFILES if p != launch.NATIVE_CONSOLE_PROFILE),
                        "unknown-development-profile", "r7-native-console-v2"):
            with self.subTest(profile=profile):
                if profile is None:
                    self.inputs.pop("input_profile", None)
                else:
                    self.inputs["input_profile"] = profile
                with self.assertRaisesRegex(ValueError, "0..120"):
                    self.run_fixture(run_seconds=121)
                self.assertFalse(self.out.exists())
                self.assertIsNone(self.qmp)

    def test_native_development_long_window_keeps_layout_and_verdict_rules(self):
        self.inputs["input_profile"] = "r7-native-development-v1"
        result = self.run_fixture(run_seconds=600)
        self.assertTrue(result["layout_gate_passed"])
        self.assertTrue(result["cont_issued"])
        self.assertEqual(result["run_seconds"], 600)
        self.assertEqual(result["observation_limit_seconds"], 600)
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["boot_completed_verified"])

    def test_native_console_600_second_window_preserves_layout_and_scope(self):
        self.inputs['input_profile'] = launch.NATIVE_CONSOLE_PROFILE
        for value in (601, True, 600.0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_fixture(run_seconds=value)
            self.assertFalse(self.out.exists())
        result = self.run_fixture(run_seconds=600, reject_layout=True)
        self.assert_never_continued(result)
        self.assertEqual(result['observation_limit_seconds'], 600)
        self.assertFalse(result['userspace_verified'])

    def test_native_console_cli_selects_bound_profile_and_window(self):
        self.inputs['input_profile'] = launch.NATIVE_CONSOLE_PROFILE
        result = {'status': 'fixture', 'exit_code': 0, 'layout_gate_passed': True,
                  'cont_issued': True, 'controller_errors': []}
        args = ['--manifest', str(self.root / 'manifest'), '--out', str(self.out),
                '--input-profile', launch.NATIVE_CONSOLE_PROFILE, '--input-contract', str(self.root / 'contract'),
                '--input-contract-sha256', 'f' * 64, '--run-seconds', '600']
        with mock.patch('second_stage_r7_inputs.verify_inputs', return_value=self.inputs), \
             mock.patch.object(launch, 'run_prepared', return_value=result) as run, redirect_stdout(io.StringIO()):
            self.assertEqual(launch.main(args), 0)
        self.assertEqual(run.call_args.args[2], 600)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            launch.main(args[:-1] + ['601'])

    def test_native_development_window_is_bounded_and_never_bypasses_layout(self):
        self.inputs["input_profile"] = "r7-native-development-v1"
        for seconds in (-1, True, 1.0, "600", 601):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                self.run_fixture(run_seconds=seconds)
            self.assertFalse(self.out.exists())
            self.assertIsNone(self.qmp)
        result = self.run_fixture(run_seconds=600, reject_layout=True)
        self.assertFalse(result["layout_gate_passed"])
        self.assert_never_continued(result)

    def test_frozen_cli_rejects_longer_window_before_manifest_validation(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            launch.main(["--manifest", str(self.root / "manifest.json"),
                         "--out", str(self.out), "--run-seconds", "121"])
        self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(self.out.exists())

    def test_failed_layout_never_continues(self):
        result = self.run_fixture(run_seconds=1, reject_layout=True)
        self.assertEqual(result["exit_code"], 1)
        self.assertFalse(result["layout_gate_passed"])
        self.assert_never_continued(result)

    def test_paused_layout_does_not_hide_late_nonzero_qemu_exit(self):
        result = self.run_fixture(exit_after_gate=True)
        self.assertTrue(result["layout_gate_passed"])
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(result["cleanup"]["qemu_returncode"], 17)
        self.assertIn("did not exit normally", " ".join(result["controller_errors"]))
        self.assert_never_continued(result)

    def test_qmp_memory_failure_never_continues(self):
        result = self.run_fixture(run_seconds=1, dump_error=True)
        self.assertEqual(result["exit_code"], 1)
        self.assert_never_continued(result)

    def test_identical_header_with_corrupt_image_tail_never_continues(self):
        result = self.run_fixture(run_seconds=1, corrupt_kernel=True)
        self.assertEqual(result["exit_code"], 1)
        self.assertIn("complete loaded Image", " ".join(result["controller_errors"]))
        self.assertEqual(self.validator_calls, [])
        self.assert_never_continued(result)

    def test_ambiguous_or_missing_rom_never_continues(self):
        for key in ("duplicate_kernel", "missing_initrd"):
            with self.subTest(key=key):
                self.out = self.root / key
                self.process = FakeProcess()
                result = self.run_fixture(run_seconds=1, **{key: True})
                self.assertEqual(result["exit_code"], 1)
                self.assert_never_continued(result)

    def test_input_change_after_paused_checks_never_continues(self):
        calls = []

        def unchanged(_):
            calls.append(1)
            if len(calls) == 2:
                raise ValueError("fixture changed root identity")

        result = self.run_fixture(run_seconds=1, unchanged=unchanged)
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(len(self.validator_calls), 1)
        self.assert_never_continued(result)

    def test_optional_execution_preserves_panic_even_with_zero_qemu_exit(self):
        result = self.run_fixture(run_seconds=1, panic=True)
        self.assertTrue(result["layout_gate_passed"])
        self.assertTrue(result["cont_issued"])
        self.assertEqual([name for name, args in self.qmp.commands].count("cont"), 1)
        self.assertEqual(result["cleanup"]["qemu_returncode"], 0)
        self.assertEqual(result["exit_code"], 3)
        self.assertTrue(result["runtime_observation"]["fatal_detected"])
        self.assertFalse(result["boot_completed_verified"])
        self.assertFalse(result["userspace_verified"])
        self.assertNotIn("end_diagnostics", result)

    def test_end_diagnostics_freeze_once_and_keep_optional_errors_separate(self):
        with mock.patch.object(launch.time, "monotonic", side_effect=(i / 10 for i in range(1000))):
            result = self.run_fixture(run_seconds=1, stay_alive=True,
                                      missing_uart_property="tx-count")
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        self.assertEqual(result["controller_errors"], [])
        diagnostics = result["end_diagnostics"]
        self.assertTrue(diagnostics["paused_confirmed"])
        self.assertTrue(diagnostics["stop_requested"])
        self.assertEqual(diagnostics["status"], "partial")
        self.assertLessEqual(len(diagnostics["calls"]), 63)
        rows = {row["label"]: row for row in diagnostics["calls"]}
        self.assertEqual(rows["uart.tx-count"]["status"], "unavailable")
        self.assertEqual(rows["ufs.link-state"]["return"], "down")
        self.assertEqual(rows["blockstats"]["status"], "collected")
        self.assertEqual(rows["registers-all-cpus"]["arguments"], {"command-line": "info registers -a"})
        self.assertEqual(rows["registers-all-cpus"]["return"].count("CPU#"), 8)
        self.assertEqual(rows["gicd.ctlr"]["arguments"], {"command-line": "xp /1xw 0x17a00000"})
        for index in range(8):
            for register, offset in (("isenabler0", 0x10100), ("ispendr0", 0x10200), ("isactiver0", 0x10300)):
                row = rows["gicr-cpu-" + str(index) + "." + register]
                self.assertEqual(row["arguments"], {"command-line": "xp /1xw " + hex(0x17a60000 + index * 0x20000 + offset)})
        names = [name for name, args in self.qmp.commands]
        self.assertEqual(names.count("cont"), 1)
        self.assertEqual(names.count("stop"), 1)
        self.assertLess(names.index("cont"), names.index("stop"))
        self.assertLess(names.index("stop"), names.index("qom-get"))
        self.assertLess(names.index("query-blockstats"), names.index("quit"))
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["physical_boot_verified"])
        self.assertEqual(result["owner_native_linux_passes_added"], 0)

    def test_development_stop_request_freezes_collects_then_reaps(self):
        self.inputs["input_profile"] = launch.NATIVE_DEVELOPMENT_PROFILE
        original = FakeQMP.command
        payload = {"schema": "tb371fc-native-diagnostic-stop-v1",
                   "run_directory": str(self.out), "reason": "inspect stalled native guest"}
        raw = json.dumps(payload).encode()

        def command(qmp, name, arguments=None, timeout=15):
            result = original(qmp, name, arguments, timeout)
            if name == "cont":
                (qmp.out / launch.DIAGNOSTIC_STOP_BASENAME).write_bytes(raw)
            return result

        with mock.patch.object(FakeQMP, "command", command):
            result = self.run_fixture(run_seconds=600, stay_alive=True)
        self.assertEqual(result["stop_reason"], "diagnostic_stop_request")
        request = result["diagnostic_stop_request"]
        self.assertEqual(request["sha256"], launch.digest(raw))
        self.assertEqual(request["bytes"], len(raw))
        self.assertEqual(request["request"], payload)
        self.assertTrue(result["end_diagnostics"]["paused_confirmed"])
        self.assertTrue(result["cleanup"]["child_reaped"])
        names = [name for name, args in self.qmp.commands]
        self.assertLess(names.index("stop"), names.index("query-blockstats"))
        self.assertLess(names.index("query-blockstats"), names.index("quit"))
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["boot_completed_verified"])

    def test_stop_request_is_bound_to_profile_directory_file_type_and_size(self):
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "must be absolute"):
            launch.read_development_stop_request(Path("relative"), launch.NATIVE_DEVELOPMENT_PROFILE)
        request = self.out / launch.DIAGNOSTIC_STOP_BASENAME
        self.assertIsNone(launch.read_development_stop_request(
            self.out, launch.NATIVE_DEVELOPMENT_PROFILE))
        payload = {"schema": "tb371fc-native-diagnostic-stop-v1",
                   "run_directory": str(self.out), "reason": "capture"}
        request.write_text(json.dumps(payload))
        for profile in (None, *launch.INPUT_PROFILES, "unknown"):
            self.assertIsNone(launch.read_development_stop_request(self.out, profile))
        bound = launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)
        self.assertEqual(bound["path"], str(request))
        for key, value in (("run_directory", str(self.root)), ("schema", "other"),
                           ("reason", ""), ("reason", "x" * 1025)):
            invalid = dict(payload, **{key: value})
            request.write_text(json.dumps(invalid))
            with self.subTest(key=key), self.assertRaises(ValueError):
                launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)
        for raw in (b"", b"x" * 4097):
            request.write_bytes(raw)
            with self.assertRaises(ValueError):
                launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)
        request.unlink()
        request.symlink_to(self.root / "outside")
        with self.assertRaises(OSError):
            launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)
        request.unlink()
        request.mkdir()
        with self.assertRaises(ValueError):
            launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)
        request.rmdir()
        os.mkfifo(request)
        with self.assertRaises(ValueError):
            launch.read_development_stop_request(self.out, launch.NATIVE_DEVELOPMENT_PROFILE)

    def test_sleep_and_interrupt_group_registers_are_read_only_diagnostics(self):
        with mock.patch.object(launch.time, "monotonic", side_effect=(i / 100 for i in range(10000))):
            result = self.run_fixture(run_seconds=1, stay_alive=True)
        diagnostics = result["end_diagnostics"]
        self.assertTrue(diagnostics["paused_confirmed"])
        calls = {row["label"]: row for row in diagnostics["calls"]}
        for cpu in range(8):
            base = 0x17a60000 + cpu * 0x20000
            for register, offset in (("waker", 0x14),
                                     ("igroupr0", 0x10080), ("igrpmodr0", 0x10d00)):
                row = calls[f"gicr-cpu-{cpu}.{register}"]
                self.assertEqual(row["execute"], "human-monitor-command")
                self.assertEqual(row["arguments"], {"command-line": "xp /1xw " + hex(base + offset)})
        self.assertFalse(result["userspace_verified"])
        self.assertFalse(result["boot_completed_verified"])

    def test_failed_freeze_skips_cpu_and_device_snapshot_without_boot_verdict(self):
        with mock.patch.object(launch.time, "monotonic", side_effect=(i / 10 for i in range(1000))):
            result = self.run_fixture(run_seconds=1, stay_alive=True, stop_error=True)
        self.assertEqual(result["exit_code"], 0, result["controller_errors"])
        diagnostics = result["end_diagnostics"]
        self.assertFalse(diagnostics["paused_confirmed"])
        self.assertIn("paused state was not confirmed", diagnostics["reason"])
        self.assertEqual([name for name, args in self.qmp.commands].count("query-cpus-fast"), 1)
        self.assertNotIn("qom-get", [name for name, args in self.qmp.commands])
        self.assertTrue(result["cleanup"]["child_reaped"])
        self.assertFalse(result["boot_completed_verified"])

    def test_diagnostics_total_budget_bounds_send_and_receive_timeouts(self):
        qmp = FakeQMP(self.process, self.inputs, self.out)
        qmp.running = True
        clock = [0.0]
        original = qmp.command
        timeouts = []

        def bounded_command(name, arguments=None, timeout=15):
            timeouts.append(timeout)
            value = original(name, arguments, timeout)
            clock[0] += 2 * timeout
            return value

        with mock.patch.object(qmp, "command", side_effect=bounded_command), \
             mock.patch.object(launch.time, "monotonic", side_effect=lambda: clock[0]):
            result = launch.end_observation_diagnostics(qmp, self.process, {"signal": None})
        self.assertLessEqual(result["elapsed_seconds"], launch.DIAGNOSTIC_SECONDS)
        self.assertTrue(all(0 < value <= .75 for value in timeouts))
        self.assertTrue(any(row.get("error") == "diagnostic time budget exhausted"
                            for row in result["calls"]))
        self.assertNotIn("query-blockstats", [name for name, args in qmp.commands])

    def test_fresh_output_refusal_survives_optimized_python(self):
        self.out.mkdir()
        marker = self.out / "result.json"
        marker.write_text("original evidence")
        code = """import sys
from pathlib import Path
import launch_second_stage as launch
try:
    launch.run_prepared({}, Path(sys.argv[1]))
except FileExistsError:
    raise SystemExit(0)
raise SystemExit(1)
"""
        child = subprocess.run([sys.executable, "-O", "-c", code, str(self.out)],
                               cwd=Path(launch.__file__).parent, capture_output=True, timeout=10)
        self.assertEqual(child.returncode, 0, child.stderr.decode())
        self.assertEqual(marker.read_text(), "original evidence")

    def test_malformed_physical_rom_lines_are_rejected(self):
        for text in ('addr=xyz size=0x8 mem=ram name="x"',
                     'addr=ffffffffffffffff size=0x2 mem=ram name="x"',
                     'addr=80000000 size=0x0 mem=ram name="x"'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                launch.parse_roms(text)


class LogObservationTests(unittest.TestCase):
    def test_warning_trace_does_not_become_a_boot_verdict(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "serial.log").write_text(
                "[    1.0] WARNING: CPU: 0 PID: 1 at pmic_arb_wait_for_done\n"
                "[    1.1] Call trace:\n"
                "[   10.0] systemd[1]: Running in system mode.\n")
            result = launch.log_observations(out)
            self.assertFalse(result["fatal_detected"])
            self.assertEqual(result["logs"]["serial.log"]["matches"]["call_trace"], 1)
            self.assertEqual(len(result["trace_lines"]), 1)
            self.assertFalse(result["userspace_verified"])
            self.assertFalse(result["boot_completed_verified"])

    def test_abort_without_panic_is_still_fatal(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "serial.log").write_text(
                "Internal error: synchronous external abort: 0000000096000010\n"
                "Call trace:\n amba_read_periphid+0x168/0x208\n")
            result = launch.log_observations(out)
            self.assertTrue(result["fatal_detected"])
            self.assertEqual(len(result["fatal_lines"]), 1)
            self.assertEqual(len(result["trace_lines"]), 1)


if __name__ == "__main__":
    unittest.main()
