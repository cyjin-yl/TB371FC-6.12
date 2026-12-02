#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pure contract, probe-convergence, physical-DT and leak-hygiene tests; no live guest execution."""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tarfile
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]

spec = importlib.util.spec_from_file_location(
    "platform_suppliers_runner_tested",
    HERE / "run_fresh_minimal_record_platform_suppliers_reference.py",
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def marker_line(phase, value, passed=True):
    return (m.MARKER + json.dumps({"phase": phase, "passed": passed, "value": value}) + "\n").encode()


def load_pr60_baseline_serial():
    archive_path = REPO / "docs/research/2026-12-01/evidence/minimal-record-logging/public-evidence.tar.gz"
    raw_archive = archive_path.read_bytes()
    with tarfile.open(fileobj=io.BytesIO(raw_archive), mode="r:gz") as tar:
        return tar.extractfile("reference/serial.log").read()


def synthetic_converged_serial_bytes():
    lines = [
        "[    0.000000] Booting Linux on physical CPU 0x0000000000 [0x412fd050]",
        "[    1.890472] qcom_scm firmware:scm: failed to set download mode: -1",
        "[    2.383551] arm-smmu 3da0000.iommu: SMMUv2 with:",
        "[    2.413606] arm-smmu 15000000.iommu: SMMUv2 with:",
        "[    2.590638] spmi_pmic_arb c440000.spmi: PMIC arbiter version v5 (0x50000000)",
        "[    2.734212] rtc-pm8xxx c440000.spmi:pmic@0:rtc@6000: registered as rtc0",
        "[    2.800372] coresight-tmc 6048000.etr: probe with driver coresight-tmc failed with error -13",
        "[    3.322591] qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: Invalid data:0x8000",
        "[    3.323115] thermal thermal_zone0: Temperature check failed (-22)",
        "[    3.513136] Warning: unable to open an initial console.",
        "[    3.602673] clk: Not disabling unused clocks",
    ]
    for idx in range(40):
        lines.append(f"[    4.3{idx:02d}000] vreg_test_{idx:02d}: Setting 1800000-1800000uV")
    lines.append("[    4.459892] scsi host0: ufshcd")
    lines.append("[    4.485383] sm8250-pinctrl f100000.pinctrl: error -EINVAL: pin-40 (880000.spi)")
    for phase, val in m.MarkerLedger("tb371fc", 6).expected:
        lines.append(
            "[    5.000000] " + m.MARKER + json.dumps({"phase": phase, "passed": True, "value": val})
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def paused_measurements_fixture():
    return [
        {
            "name": spec_row["name"],
            "address": spec_row["address"],
            "address_hex": f"0x{spec_row['address']:08x}",
            "bytes": spec_row["bytes"],
            "sha256": spec_row["sha256"],
            "temp_file_removed": True,
        }
        for spec_row in m.PAUSED_FIRMWARE_REGIONS
    ]


class LedgerTests(unittest.TestCase):
    def test_complete_tb371fc_and_virt_ledgers_with_printk_duplicates(self):
        for machine in ("tb371fc", "virt"):
            with self.subTest(machine=machine):
                ledger = m.MarkerLedger(machine, 6)
                for phase, value in ledger.expected:
                    data = marker_line(phase, value)
                    ledger.feed(data[:11])
                    ledger.feed(data[11:])
                    ledger.feed(b"[    4.2] " + data)
                self.assertTrue(ledger.complete)
                self.assertEqual(ledger.duplicates, 9)

    def test_terminal_marker_alone_cannot_pass(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("passed-tb371fc", 84))

    def test_false_guest_phase_rejected(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("pid1", 1, False))

    def test_wrong_unsigned_errno_rejected(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        for phase, value in ledger.expected[:6]:
            ledger.feed(marker_line(phase, value))
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("unsigned-module-rejection", -126))

    def test_wrong_machine_marker_rejected(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        for phase, value in ledger.expected[:2]:
            ledger.feed(marker_line(phase, value))
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("machine-virt", 1))

    def test_native_requires_exact_six_supplier_count(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        for phase, value in ledger.expected[:5]:
            ledger.feed(marker_line(phase, value))
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("early-suppliers", 5))

    def test_contradictory_duplicate_rejected(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        ledger.feed(marker_line("pid1", 1))
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("pid1", 2))

    def test_boolean_cannot_substitute_for_integer_value(self):
        ledger = m.MarkerLedger("tb371fc", 6)
        with self.assertRaises(ValueError):
            ledger.feed(marker_line("pid1", True))


class CpuInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((HERE / "fresh_minimal_qmp_cpu_inventories.json").read_text())

    def native(self):
        return copy.deepcopy(self.fixture["native01"]["cpus"])

    def virt(self):
        return copy.deepcopy(self.fixture["virt03"]["cpus"])

    def test_real_native01_inventory_has_eight_application_and_one_gmu(self):
        result = m.qualify_qmp_cpu_inventory("tb371fc", self.native())
        self.assertEqual(result["application_cpu_count"], 8)
        self.assertEqual(result["auxiliary_cpu_count"], 1)
        self.assertTrue(result["all_realized_cpus_accounted_for"])
        self.assertEqual(result["auxiliary_cpus"][0]["qom-path"], "/machine/gmu/armv7m/cpu")

    def test_real_virt03_inventory_remains_two_a77_without_auxiliary(self):
        result = m.qualify_qmp_cpu_inventory("virt", self.virt())
        self.assertEqual(result["application_cpu_count"], 2)
        self.assertEqual(result["auxiliary_cpus"], [])

    def test_native_missing_application_cpu_rejected(self):
        rows = self.native()
        rows.pop(3)
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_native_missing_gmu_rejected(self):
        rows = self.native()
        rows.pop()
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_native_unknown_extra_cpu_rejected(self):
        rows = self.native()
        extra = copy.deepcopy(rows[-1])
        extra.update({"cpu-index": 9, "qom-path": "/machine/unknown/cpu", "thread-id": 999})
        rows.append(extra)
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_gmu_wrong_type_path_index_or_target_rejected(self):
        for field, value in (
            ("qom-type", "cortex-a55-arm-cpu"),
            ("qom-path", "/machine/other/armv7m/cpu"),
            ("cpu-index", 9),
            ("target", "arm"),
        ):
            with self.subTest(field=field):
                rows = self.native()
                rows[-1][field] = value
                with self.assertRaises(ValueError):
                    m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_native_big_little_core_type_swap_rejected(self):
        rows = self.native()
        rows[0]["qom-type"], rows[4]["qom-type"] = rows[4]["qom-type"], rows[0]["qom-type"]
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_duplicate_cpu_index_rejected(self):
        rows = self.native()
        rows[-1]["cpu-index"] = 7
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_duplicate_or_invalid_host_thread_rejected(self):
        for value in (86, 0, -1, True):
            with self.subTest(value=value):
                rows = self.native()
                rows[-1]["thread-id"] = value
                with self.assertRaises(ValueError):
                    m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_boolean_index_or_topology_cannot_replace_integer(self):
        rows = self.native()
        rows[0]["cpu-index"] = False
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)
        rows = self.native()
        rows[0]["props"]["core-id"] = False
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_missing_or_added_topology_property_rejected(self):
        for remove in (True, False):
            with self.subTest(remove=remove):
                rows = self.native()
                if remove:
                    rows[0]["props"].pop("socket-id")
                else:
                    rows[-1]["props"]["core-id"] = 8
                with self.assertRaises(ValueError):
                    m.qualify_qmp_cpu_inventory("tb371fc", rows)

    def test_virt_extra_gmu_or_wrong_cpu_type_rejected(self):
        rows = self.virt()
        rows.append(self.native()[-1])
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("virt", rows)
        rows = self.virt()
        rows[0]["qom-type"] = "cortex-a76-arm-cpu"
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("virt", rows)

    def test_unknown_machine_or_response_field_rejected(self):
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("other", self.virt())
        rows = self.native()
        rows[0]["unknown"] = 1
        with self.assertRaises(ValueError):
            m.qualify_qmp_cpu_inventory("tb371fc", rows)


class PausedFirmwareMeasurementTests(unittest.TestCase):
    def test_exact_paused_command_db_aop_and_smem_measurements_pass(self):
        paused = {"status": "prelaunch", "running": False}
        summary = m.validate_paused_firmware_measurements(paused, paused, paused_measurements_fixture())
        self.assertEqual(summary["region_count"], 3)
        self.assertEqual(summary["total_bytes"], 2232320)
        self.assertTrue(summary["paused_before_and_after"])

    def test_resumed_vm_before_or_after_capture_rejected(self):
        paused = {"status": "prelaunch", "running": False}
        running = {"status": "running", "running": True}
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(running, paused, paused_measurements_fixture())
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(paused, running, paused_measurements_fixture())

    def test_missing_or_reordered_firmware_regions_rejected(self):
        paused = {"status": "paused", "running": False}
        rows = paused_measurements_fixture()
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(paused, paused, rows[:2])
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(paused, paused, rows)

    def test_corrupted_sha256_in_any_region_rejected(self):
        paused = {"status": "prelaunch", "running": False}
        for idx in range(3):
            with self.subTest(index=idx):
                rows = paused_measurements_fixture()
                old_sha = rows[idx]["sha256"]
                rows[idx]["sha256"] = old_sha[:-1] + ("0" if old_sha[-1] != "0" else "1")
                with self.assertRaises(ValueError):
                    m.validate_paused_firmware_measurements(paused, paused, rows)

    def test_wrong_address_or_byte_length_rejected(self):
        paused = {"status": "prelaunch", "running": False}
        for field, bad in (("address", 0x80870000), ("address_hex", "0x80870000"), ("bytes", 65536)):
            with self.subTest(field=field):
                rows = paused_measurements_fixture()
                rows[0][field] = bad
                with self.assertRaises(ValueError):
                    m.validate_paused_firmware_measurements(paused, paused, rows)

    def test_retained_temp_binary_or_boolean_length_rejected(self):
        paused = {"status": "prelaunch", "running": False}
        rows = paused_measurements_fixture()
        rows[2]["temp_file_removed"] = False
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(paused, paused, rows)
        rows = paused_measurements_fixture()
        rows[1]["bytes"] = True
        with self.assertRaises(ValueError):
            m.validate_paused_firmware_measurements(paused, paused, rows)


class SerialProbeConvergenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pr60_raw = load_pr60_baseline_serial()
        cls.pr60_audit = m.audit_serial_probe_convergence(cls.pr60_raw)

    def test_real_pr60_serial_quantifies_all_unconfigured_supplier_errors(self):
        self.assertEqual(self.pr60_audit["sha256"], m.PR60_SERIAL_ID["sha256"])
        self.assertEqual(self.pr60_audit["total_targeted_supplier_failures"], 28)
        self.assertEqual(self.pr60_audit["rpmh_regulator_count"], 0)
        self.assertFalse(self.pr60_audit["positive_probes"]["adreno_smmu_probed"])
        self.assertFalse(self.pr60_audit["positive_probes"]["rtc0_registered"])

    def test_converged_serial_passes_comparison_against_real_pr60_baseline(self):
        conv_audit = m.audit_serial_probe_convergence(synthetic_converged_serial_bytes())
        summary = m.validate_converged_serial_audit(self.pr60_audit, conv_audit)
        self.assertTrue(summary["converged_all_targeted_suppliers"])
        self.assertEqual(summary["pr60_targeted_failure_lines"], 28)
        self.assertEqual(summary["converged_targeted_failure_lines"], 0)
        self.assertEqual(summary["converged_rpmh_regulator_count"], 40)

    def test_each_reintroduced_supplier_failure_line_is_rejected(self):
        injected_lines = (
            "[    0.84] cmd-db 80860000.memory: Invalid Command DB Magic",
            "[    0.87] psci-cpuidle-domain psci: probe with driver psci-cpuidle-domain failed with error -12",
            "[    3.00] psci-cpuidle psci-cpuidle: probe with driver psci-cpuidle failed with error -22",
            "[    2.54] qcom_aoss_qmp c300000.power-management: QMP magic doesn't match",
            "[    3.38] qcom-smem smem: SMEM is not initialized by SBL",
            "[    2.85] qcom-spmi-gpio c440000.spmi:pmic@0:gpio@c000: read 0x4 failed",
            "[    2.87] qcom-usb-vbus-regulator c440000.spmi:pmic@2:usb-vbus-regulator@1100: not able to register vbus reg -19",
            "[    2.96] rtc-pm8xxx c440000.spmi:pmic@0:rtc@6000: error -ENXIO: IRQ index 0 not found",
            "[    3.02] qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: error -ENXIO: IRQ index 0 not found",
            "[    3.44] spmi-temp-alarm c440000.spmi:pmic@0:temp-alarm@2400: error -ENXIO: IRQ index 0 not found",
            "[    3.44] spmi spmi-0: failed to xlate sid = 0x0, periph = 0x24, irq = 0 rc = -19",
            "[    4.98] Internal error: synchronous external abort: 0000000096000010 [#1] PREEMPT SMP",
            "[    6.80] WARNING: CPU: 5 PID: 64 at drivers/clk/clk-divider.c:141",
        )
        base = synthetic_converged_serial_bytes()
        for bad_line in injected_lines:
            with self.subTest(bad_line=bad_line):
                audit = m.audit_serial_probe_convergence(base + (bad_line + "\n").encode("utf-8"))
                with self.assertRaises(ValueError):
                    m.validate_converged_serial_audit(self.pr60_audit, audit)

    def test_missing_any_positive_platform_probe_rejected(self):
        for key in (
            "adreno_smmu_probed",
            "apps_smmu_probed",
            "spmi_arbiter_v5_probed",
            "rtc0_registered",
            "clk_ignore_unused_active",
            "ufs_host_controller_probed",
        ):
            with self.subTest(key=key):
                audit = m.audit_serial_probe_convergence(synthetic_converged_serial_bytes())
                audit["positive_probes"][key] = False
                with self.assertRaises(ValueError):
                    m.validate_converged_serial_audit(self.pr60_audit, audit)

    def test_fewer_than_forty_rpmh_regulators_rejected(self):
        audit = m.audit_serial_probe_convergence(synthetic_converged_serial_bytes())
        audit["rpmh_regulator_count"] = 39
        with self.assertRaises(ValueError):
            m.validate_converged_serial_audit(self.pr60_audit, audit)

    def test_attached_ufs_storage_disk_rejected(self):
        raw = synthetic_converged_serial_bytes() + b"[    4.700000] sd 0:0:0:0: [sda] 1048576 4096-byte logical blocks\n"
        audit = m.audit_serial_probe_convergence(raw)
        self.assertTrue(audit["ufs_data_disk_attached"])
        with self.assertRaises(ValueError):
            m.validate_converged_serial_audit(self.pr60_audit, audit)

    def test_hiding_unmodeled_adc5_analog_boundary_rejected(self):
        audit = m.audit_serial_probe_convergence(synthetic_converged_serial_bytes())
        audit["retained_boundaries"]["spmi_adc5_unmodeled_analog_0x8000"] = 0
        with self.assertRaises(ValueError):
            m.validate_converged_serial_audit(self.pr60_audit, audit)

    def test_non_utf8_serial_bytes_rejected(self):
        with self.assertRaises(UnicodeDecodeError):
            m.audit_serial_probe_convergence(b"\xff\xfe\xfd")


class PhysicalDtSupplierContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract_path = HERE / m.DT_CONTRACT_NAME
        cls.contract = json.loads(cls.contract_path.read_text())

    def copy_contract(self):
        return copy.deepcopy(self.contract)

    def test_actual_physical_dt_supplier_contract_passes(self):
        summary = m.validate_physical_dt_supplier_contract(self.copy_contract())
        self.assertEqual(summary["physical_reserved_memory_nodes"], 35)
        self.assertEqual(summary["linux_612_reserved_memory_nodes"], 19)
        self.assertEqual(summary["supplier_interface_count"], 11)

    def test_false_scope_flags_cannot_be_enabled_or_coerced(self):
        for flag in (
            "physical_registers_sampled",
            "physical_firmware_payloads_dumped",
            "physical_partitions_modified",
            "physical_linux_612_boot_tested",
            "default_qemu_board_profile_qualified",
            "sensitive_identifiers_included",
        ):
            for bad in (True, 0, None):
                with self.subTest(flag=flag, bad=bad):
                    c = self.copy_contract()
                    c["scope_flags"][flag] = bad
                    with self.assertRaises(ValueError):
                        m.validate_physical_dt_supplier_contract(c)

    def test_mac_address_private_key_or_serialno_in_dt_contract_rejected(self):
        for secret in ("aa:bb:cc:dd:ee:ff", "BEGIN RSA PRIVATE KEY", "androidboot.serialno=1234"):
            with self.subTest(secret=secret):
                c = self.copy_contract()
                c["evidence_class"] = secret
                with self.assertRaises(ValueError):
                    m.validate_physical_dt_supplier_contract(c)

    def test_overlapping_physical_no_map_regions_rejected(self):
        c = self.copy_contract()
        c["reserved_memory_static_regions"][1]["base"] = "0x80500000"
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)

    def test_tampered_command_db_or_smem_aperture_or_hash_rejected(self):
        c = self.copy_contract()
        c["reserved_memory_static_regions"][2]["size"] = "0x00010000"
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)
        c = self.copy_contract()
        c["supplier_interfaces"][0]["paused_pmemsave"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)

    def test_wrong_msm_id_board_id_or_runtime_dtb_sha_rejected(self):
        c = self.copy_contract()
        c["physical_device_identity"]["qcom_msm_id"] = ["0x00000164", "0x00010000"]
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)
        c = self.copy_contract()
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c, expected_dtb_sha256="f" * 64)

    def test_wrong_reserved_memory_or_spmi_sid_counts_rejected(self):
        c = self.copy_contract()
        c["reserved_memory_dynamic_pools"].pop()
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)
        c = self.copy_contract()
        c["supplier_interfaces"][8]["physical_pmic_sids"].pop()
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)

    def test_missing_supplier_interface_rejected(self):
        c = self.copy_contract()
        c["supplier_interfaces"].pop()
        with self.assertRaises(ValueError):
            m.validate_physical_dt_supplier_contract(c)


class ReceiptAndNamespaceIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cpu_fixture = json.loads((HERE / "fresh_minimal_qmp_cpu_inventories.json").read_text())
        cls.pr60_audit = m.audit_serial_probe_convergence(load_pr60_baseline_serial())

    def receipt_fixture(self):
        conv_audit = m.audit_serial_probe_convergence(synthetic_converged_serial_bytes())
        comparison = m.validate_converged_serial_audit(self.pr60_audit, conv_audit)
        record = {
            "schema": m.SCHEMA,
            "diagnostic_profile": m.DIAGNOSTIC_PROFILE,
            "complete": True,
            "passed": True,
            "guest_executed": True,
            "public_inputs_unchanged": True,
            "record_initrd_public_inputs_rechecked": True,
            "module_signature_runtime_verified": True,
            "signed_autofs_live": True,
            "early_supplier_modules_loaded": True,
            "synthetic_firmware_handoff_verified": True,
            "spmi_usb_reference_requested": True,
            "spmi_io_reference_requested": True,
            "unsigned_module_errno": 129,
            "duplicate_markers": 0,
            "markers": [
                {"phase": phase, "passed": True, "value": value}
                for phase, value in m.MarkerLedger("tb371fc", 6).expected
            ],
            "guest": {
                "started": True,
                "reaped": True,
                "owned_group_empty": True,
                "exit_code": 0,
                "ufs_enabled": True,
                "disk_attached": False,
            },
            "qmp": {
                "initial_status": {"status": "prelaunch", "running": False},
                "status_after_firmware_capture": {"status": "prelaunch", "running": False},
                "cpus": copy.deepcopy(self.cpu_fixture["native01"]["cpus"]),
                "quit_requested": True,
                "quit_response": {},
            },
            "paused_firmware_measurements": paused_measurements_fixture(),
            "probe_convergence": {
                "pr60_baseline": copy.deepcopy(self.pr60_audit),
                "current": conv_audit,
                "comparison": comparison,
            },
            "public_inputs": {f"/fixture/input-{i}": {"identity": {"bytes": i, "sha256": "a" * 64}} for i in range(145)},
        }
        for flag in m.FALSE_SCOPE_FLAGS:
            record[flag] = False
        return record

    def test_virt_cannot_use_platform_suppliers_entry_point(self):
        with self.assertRaisesRegex(ValueError, "platform-suppliers reference entry point"):
            m.run(argparse.Namespace(machine="virt"))

    def test_output_directly_under_root_volume_rejected(self):
        args = argparse.Namespace(machine="tb371fc", work=m.B / "platform-suppliers-ref-01")
        with self.assertRaisesRegex(ValueError, "isolated workspace"):
            m.run(args)

    def test_pr60_spmi_reference_namespace_cannot_be_reused(self):
        args = argparse.Namespace(
            machine="tb371fc",
            work=m.ISOLATED_WORKSPACE / "fresh-minimal-qemu-record-tb371fc-pdc-llcc-spmi-reference-01",
        )
        with self.assertRaisesRegex(ValueError, "platform-suppliers reference output"):
            m.run(args)

    def test_invalid_timeout_or_sha256_pins_rejected(self):
        args = argparse.Namespace(
            machine="tb371fc",
            work=m.ISOLATED_WORKSPACE / "platform-suppliers-ref-unit-fixture",
            timeout=10,
            minimal_result_sha256="a" * 64,
            runtime_result_sha256="b" * 64,
        )
        with self.assertRaisesRegex(ValueError, "bounded guest deadline"):
            m.run(args)
        args.timeout = 120
        args.minimal_result_sha256 = "not-a-sha"
        with self.assertRaisesRegex(ValueError, "explicit receipt pins"):
            m.run(args)

    def test_synthetic_completed_receipt_passes_pure_validator(self):
        self.assertTrue(m.validate_completed_platform_suppliers_receipt(self.receipt_fixture()))

    def test_every_false_scope_flag_rejects_true_none_or_zero(self):
        for flag in m.FALSE_SCOPE_FLAGS:
            for bad in (True, None, 0):
                with self.subTest(flag=flag, bad=bad):
                    rec = self.receipt_fixture()
                    rec[flag] = bad
                    with self.assertRaises(ValueError):
                        m.validate_completed_platform_suppliers_receipt(rec)

    def test_disk_attached_missing_quit_or_error_field_rejected(self):
        rec = self.receipt_fixture()
        rec["guest"]["disk_attached"] = True
        with self.assertRaises(ValueError):
            m.validate_completed_platform_suppliers_receipt(rec)
        rec = self.receipt_fixture()
        rec["qmp"]["quit_requested"] = False
        with self.assertRaises(ValueError):
            m.validate_completed_platform_suppliers_receipt(rec)
        rec = self.receipt_fixture()
        rec["error"] = "RuntimeError('boom')"
        with self.assertRaises(ValueError):
            m.validate_completed_platform_suppliers_receipt(rec)

    def test_repository_new_artifacts_contain_no_elf_private_keys_or_tokens(self):
        token_re = re.compile(br"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9]{20,})")
        key_re = re.compile(br"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
        targets = [
            HERE / "run_fresh_minimal_record_platform_suppliers_reference.py",
            HERE / "test_fresh_minimal_platform_suppliers_contract.py",
            HERE / "tb371fc_physical_dt_supplier_contract.json",
        ]
        readme = HERE / "README-platform-suppliers-reference.md"
        if readme.exists():
            targets.append(readme)
        docs_20261202 = REPO / "docs/research/2026-12-02"
        if docs_20261202.exists():
            targets.extend(p for p in docs_20261202.rglob("*") if p.is_file())
        for path in targets:
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\x7fELF"), f"ELF binary forbidden: {path}")
            if path.name != "test_fresh_minimal_platform_suppliers_contract.py":
                self.assertIsNone(key_re.search(raw), f"Private key forbidden: {path}")
            self.assertIsNone(token_re.search(raw), f"Token forbidden: {path}")


if __name__ == "__main__":
    unittest.main()
