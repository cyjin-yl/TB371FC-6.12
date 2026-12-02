#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the record-PID1 TB371FC diagnostic under explicit platform-supplier references."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

B = Path("/build-hwen-ssd-91bf")
ISOLATED_WORKSPACE = B / "gemini-linux612-20261202"
HERE = B / "minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
MINIMAL = B / "fresh-minimal-record-initrd-01-1c9330"
RECORD_PRODUCER = B / "minimal-record-inputs01-1c9330/build_fresh_minimal_record_initrd.py"
RECORD_PRODUCER_SHA = "96fa3aaeff39681da11672e228fba6329112a248f0d5e28f1b5754b9ca595111"
BUILD_SHA = "97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
RESTART_HELPER = B / "qualify-restarted-kernel02.py"
RESTART_SHA = "4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88"
PR60_REFERENCE_DIR = B / "fresh-minimal-qemu-record-tb371fc-pdc-llcc-spmi-reference-01-1c9330"
PR60_GUEST_RESULT_ID = {
    "bytes": 170509,
    "sha256": "b4fabed23eef8fbd74d650d93ce33365a210e7b9b1d60083c2cc26488bed3fe6",
}
PR60_SERIAL_ID = {
    "bytes": 50054,
    "sha256": "04dfde3dc33c2c5d1c34c4bcceb5d37262bf9fd060cc7afdfbbf57792571bd07",
}
DT_CONTRACT_NAME = "tb371fc_physical_dt_supplier_contract.json"
RUNTIME_DTB_SHA = "80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476"
SCHEMA = "tb371fc-fresh-minimal-record-platform-suppliers-reference-guest-v1"
DIAGNOSTIC_PROFILE = "tb371fc-platform-suppliers-reference-v1"
MARKER = "TB371FC_FRESH_MINIMAL_V1 "

PAUSED_FIRMWARE_REGIONS = (
    {
        "name": "cmd-db",
        "address": 0x80860000,
        "bytes": 0x20000,
        "sha256": "416efcf69817cc7b0465a33724bace31e576040b3ec775e0a184a2d051f8c6f8",
    },
    {
        "name": "aop-msgram",
        "address": 0x0C300000,
        "bytes": 0x1000,
        "sha256": "7710db6e1ce6a491cfcc437385464af84fa2bcf272c65575171d88f7dd4fa2a4",
    },
    {
        "name": "smem",
        "address": 0x80900000,
        "bytes": 0x200000,
        "sha256": "ffb04af24ae4463ce841fee8f340ae0b1da5c7c72d102784a8689bc1cd904a3d",
    },
)

TB371FC_MACHINE_OPTIONS = ",".join([
    "tb371fc",
    "ufs-enabled=on",
    "ufs-qref-handoff=on",
    "ufs-smmu-handoff=on",
    "hyp-timer-ppi=10",
    "rpmh-profile=reference",
    "rpmh-boot-configured=on",
    "aop-profile=reference-qdss-vote",
    "smem-profile=reference-empty",
    "spmi-profile=reference",
    "usb-reference=on",
    "psci-cpuidle-reference=on",
    "dsi-host-reference=on",
    "geni-i2c-enabled=on",
    "geni-i2c-native-se4=on",
    "prng-virtual=on",
    "stm-legacy-devarch-reference=on",
    "sde-rsc-init-reference=off",
])

TB371FC_GLOBAL_OPTIONS = (
    "qcom-pdc.reference-version=0x20000",
    "qcom-sm8250-llcc.enabled-reference=on",
    "qcom-tcsr-mutex.boot-unlocked-reference=on",
    "qcom-spmi-pmic-arb.io-reference=on",
    "qcom-sm8250-rpmh.reference-wait-mask-reserved=on",
    "qcom-smmuv500.enabled-reference=on",
    "qcom-smmuv500.reference-hw-version=0x02000000",
    "qcom-refgen.boot-disabled-reference=on",
    "qcom-gpu-cx-gdsc.boot-collapsed-reference=on",
    "qcom-gdsc.enabled-reference=on",
    "qcom-sm8250-gpucc.enabled-reference=on",
    "qcom-noc-qos.enabled-reference=on",
    "qcom-tsens24xx.enabled-reference=on",
    "qcom-tsens24xx.reference-boot-enable-mask=0xffff",
    "qcom-tsens24xx.reference-temperature-millicelsius=25000",
    "qcom-cpufreq-hw-epss.enabled-reference=on",
    "qcom-cpufreq-hw-epss.reference-boot-perf-index=0",
    "qcom-mdss-gdsc.enabled-reference=on",
    "qcom-video-gdsc.enabled-reference=on",
    "qcom-sm8250-dispcc.enabled-reference=on",
    "qcom-sm8250-dispcc.lucid-status-reference=on",
    "qcom-sm8250-videocc.enabled-reference=on",
    "qcom-sm8250-dp-pll.enabled-reference=on",
    "qcom-sm8250-mdss-ubwc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.boot-handoff-awake=on",
    "qcom-sm8250-geni-hs.enabled-reference=on",
    "qcom-sm8250-qce-bam.enabled-reference=on",
    "qcom-sm8250-rpm-stats-offset.enabled-reference=on",
    "qcom-sm8250-ddr-stats-offset.enabled-reference=on",
)

FALSE_SCOPE_FLAGS = (
    "aop_firmware_executed",
    "cache_coherence_verified",
    "cmd_db_observed_bytes_captured_from_physical_device",
    "default_board_profile_qualified",
    "fedora_qualified",
    "historical_live_qualification_passed",
    "historical_process_continuity",
    "llcc_hardware_version_observed",
    "native_clock_power_verified",
    "native_display_verified",
    "native_platform_probe_verified",
    "pdc_version_observed_on_physical_device",
    "physical_device_modified",
    "physical_device_tested",
    "physical_psci_power_collapse_verified",
    "pmic_adc_analog_samples_injected",
    "pmic_analog_behavior_verified",
    "pmic_revision_observed_on_physical_device",
    "private_key_read",
    "selinux_qualified",
    "smem_socinfo_or_remote_peers_populated",
    "spmi_apid_map_observed_on_physical_device",
    "spmi_owners_observed_on_physical_device",
    "spmi_test_peripheral_requested",
    "spmi_version_observed_on_physical_device",
    "ufs_storage_lun_attached",
)


def _build_machine_args():
    args = ["-M", TB371FC_MACHINE_OPTIONS]
    for item in TB371FC_GLOBAL_OPTIONS:
        args.extend(["-global", item])
    return args


PROFILES = {
    "tb371fc": {
        "bundle": B / "qemu-pr111-runtime01-1c9330",
        "preparation": B / "qemu111-prepare01-1c9330/runtime-result.json",
        "schema": "tb371fc-qemu111-c2-board-runtime-preparation-v1",
        "manifest_sha": "6e037ba4c46d05952d9dbf0a89f034e0f6726d277afcf3ba94bb8b30521fcc0d",
        "binary_sha": "e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8",
        "memory_mib": 8192,
        "cpus": 8,
        "machine_args": _build_machine_args(),
        "console_args": [
            "earlycon=qcom_geni,0xa90000",
            "console=ttyMSM0,115200n8",
            "clk_ignore_unused",
        ],
    },
    "virt": {
        "bundle": B / "qemu-pr114-a77-runtime01-1c9330",
        "preparation": B / "qemu114-a77-prepare01-1c9330/runtime-result.json",
        "schema": "tb371fc-qemu114-c2-a77-runtime-preparation-v1",
        "manifest_sha": "9fee48310e444b531840598e87ff9f5f889da40956caa7fda9a2368e5b1f9080",
        "binary_sha": "c57704914d6188472d099f9340a6771e0542df7d80b81abd105968b87d2918f3",
        "memory_mib": 1024,
        "cpus": 2,
        "machine_args": ["-M", "virt,gic-version=3", "-cpu", "cortex-a77"],
        "console_args": ["earlycon=pl011,0x9000000", "console=ttyAMA0,115200n8"],
    },
}


def require(value, message):
    if not value:
        raise ValueError(message)


def is_exact_int(value):
    return type(value) is int


def qualify_qmp_cpu_inventory(machine, cpus):
    """Account for every realized CPU, including the fixed native GMU core."""
    require(type(cpus) is list, "QMP CPU inventory must be a list")
    expected = []
    if machine == "virt":
        application_count = 2
        for index in range(2):
            expected.append((
                index,
                "/machine/unattached/device[" + str(index) + "]",
                "cortex-a77-arm-cpu",
                {"cluster-id": 0, "core-id": index, "socket-id": 0, "thread-id": 0},
            ))
    elif machine == "tb371fc":
        application_count = 8
        for index in range(8):
            expected.append((
                index,
                "/machine/cpu" + str(index),
                "cortex-a55-arm-cpu" if index < 4 else "cortex-a77-arm-cpu",
                {"core-id": index, "socket-id": 0, "thread-id": 0},
            ))
        expected.append((8, "/machine/gmu/armv7m/cpu", "cortex-m3-arm-cpu", {}))
    else:
        raise ValueError("unqualified QMP machine")
    require(len(cpus) == len(expected), "QMP realized CPU set size differs")
    required_fields = {"cpu-index", "props", "qom-path", "qom-type", "target", "thread-id"}
    by_index = {}
    threads = set()
    for row in cpus:
        require(type(row) is dict and set(row) == required_fields, "QMP CPU fields differ")
        index = row["cpu-index"]
        thread = row["thread-id"]
        require(is_exact_int(index) and index not in by_index, "QMP CPU index is invalid or duplicated")
        require(is_exact_int(thread) and thread > 0 and thread not in threads,
                "QMP host CPU thread is invalid or duplicated")
        require(type(row["props"]) is dict and all(is_exact_int(v) for v in row["props"].values()),
                "QMP topology properties must be exact integers")
        require(row["target"] == "aarch64", "QMP target differs from the fixed binaries")
        by_index[index] = row
        threads.add(thread)
    require(set(by_index) == {row[0] for row in expected}, "QMP CPU index set differs")
    for index, path, qom_type, props in expected:
        row = by_index[index]
        require(
            row["qom-path"] == path and row["qom-type"] == qom_type and row["props"] == props,
            "QMP CPU role, path, type or topology differs at index " + str(index),
        )
    return {
        "application_cpu_count": application_count,
        "auxiliary_cpu_count": len(expected) - application_count,
        "application_cpus": [by_index[i] for i in range(application_count)],
        "auxiliary_cpus": [by_index[i] for i in range(application_count, len(expected))],
        "all_realized_cpus_accounted_for": True,
    }


def validate_paused_firmware_measurements(before_status, after_status, measurements):
    """Verify paused pre-resume QMP pmemsave measurements for CommandDB, AOP SRAM and SMEM."""
    for label, status in (("before", before_status), ("after", after_status)):
        require(
            type(status) is dict
            and status.get("running") is False
            and status.get("status") in ("prelaunch", "paused"),
            f"QEMU must stay paused {label} synthetic firmware measurement",
        )
    require(type(measurements) is list and len(measurements) == len(PAUSED_FIRMWARE_REGIONS),
            "exact three paused firmware measurements required")
    required_keys = {"name", "address", "address_hex", "bytes", "sha256", "temp_file_removed"}
    for got, spec in zip(measurements, PAUSED_FIRMWARE_REGIONS):
        require(type(got) is dict and set(got) == required_keys,
                "paused firmware measurement schema differs")
        require(got["name"] == spec["name"], "paused firmware region order/name differs")
        require(is_exact_int(got["address"]) and got["address"] == spec["address"],
                "paused firmware region address differs: " + spec["name"])
        require(got["address_hex"] == f"0x{spec['address']:08x}",
                "paused firmware region hex address differs: " + spec["name"])
        require(is_exact_int(got["bytes"]) and got["bytes"] == spec["bytes"],
                "paused firmware region byte count differs: " + spec["name"])
        require(got["sha256"] == spec["sha256"],
                "paused firmware region SHA256 differs: " + spec["name"])
        require(got["temp_file_removed"] is True,
                "temporary pmemsave binary must not persist on disk: " + spec["name"])
    return {
        "region_count": len(PAUSED_FIRMWARE_REGIONS),
        "total_bytes": sum(r["bytes"] for r in PAUSED_FIRMWARE_REGIONS),
        "paused_before_and_after": True,
        "synthetic_reference_only": True,
    }


def audit_serial_probe_convergence(raw_serial):
    """Quantify supplier probe outcomes and retained boundaries from raw UTF-8 serial bytes."""
    require(isinstance(raw_serial, (bytes, bytearray)), "serial payload must be bytes")
    text = bytes(raw_serial).decode("utf-8")
    lines = text.splitlines()

    failure_patterns = {
        "cmd_db_failed": lambda l: "cmd-db " in l and ("Invalid Command DB Magic" in l or "failed with error" in l),
        "psci_cpuidle_domain_failed": lambda l: "psci-cpuidle-domain" in l and "failed with error" in l,
        "psci_cpuidle_failed": lambda l: "psci-cpuidle psci-cpuidle: probe with driver psci-cpuidle failed" in l,
        "aoss_qmp_failed": lambda l: "qcom_aoss_qmp" in l and ("QMP magic doesn't match" in l or "failed with error" in l),
        "smem_failed": lambda l: "qcom-smem" in l and ("SMEM is not initialized" in l or "failed with error" in l),
        "spmi_gpio_failed": lambda l: "qcom-spmi-gpio" in l and "read 0x4 failed" in l,
        "usb_vbus_failed": lambda l: ("qcom-usb-vbus-regulator" in l and "not able to register" in l)
                                     or ("usb_vbus: Failed to set current constraint" in l),
        "rtc_pm8xxx_irq_failed": lambda l: "rtc-pm8xxx" in l and "error -ENXIO" in l,
        "spmi_adc5_irq_failed": lambda l: "qcom-spmi-adc5" in l and "error -ENXIO" in l,
        "spmi_temp_alarm_irq_failed": lambda l: "spmi-temp-alarm" in l and "error -ENXIO" in l,
        "spmi_irq_xlate_failed": lambda l: "spmi spmi-0: failed to xlate" in l,
        "fatal_or_warning_backtrace": lambda l: any(
            token in l for token in (
                "Internal error:",
                "Kernel panic",
                "synchronous external abort",
                "Unable to handle kernel",
                "WARNING: CPU:",
            )
        ),
    }

    failure_counts = {
        name: sum(1 for line in lines if pred(line))
        for name, pred in failure_patterns.items()
    }

    regulators = []
    seen_regs = set()
    reg_re = re.compile(r"\] (vreg_[a-z0-9_]+): Setting [0-9]+-[0-9]+uV$")
    for line in lines:
        match = reg_re.search(line)
        if match:
            rname = match.group(1)
            if rname not in seen_regs:
                seen_regs.add(rname)
                regulators.append(rname)

    positive_probes = {
        "adreno_smmu_probed": any("arm-smmu 3da0000.iommu: SMMUv2 with:" in l for l in lines),
        "apps_smmu_probed": any("arm-smmu 15000000.iommu: SMMUv2 with:" in l for l in lines),
        "spmi_arbiter_v5_probed": any("spmi_pmic_arb c440000.spmi: PMIC arbiter version v5 (0x50000000)" in l for l in lines),
        "rtc0_registered": any("rtc-pm8xxx c440000.spmi:pmic@0:rtc@6000: registered as rtc0" in l for l in lines),
        "clk_ignore_unused_active": any("clk: Not disabling unused clocks" in l for l in lines),
        "ufs_host_controller_probed": any("scsi host0: ufshcd" in l for l in lines),
    }
    ufs_data_disk_attached = any(re.search(r"\] sd 0:0:0:[0-9]+:", l) is not None for l in lines)

    retained_boundaries = {
        "qcom_scm_download_mode_minus1": sum(
            1 for l in lines if "qcom_scm firmware:scm: failed to set download mode: -1" in l
        ),
        "coresight_etr_minus13": sum(
            1 for l in lines if "coresight-tmc 6048000.etr: probe with driver coresight-tmc failed with error -13" in l
        ),
        "spmi_adc5_unmodeled_analog_0x8000": sum(
            1 for l in lines if "qcom-spmi-adc5 " in l and "Invalid data:0x8000" in l
        ),
        "thermal_zone_unmodeled_adc_minus22": sum(
            1 for l in lines if "Temperature check failed (-22)" in l
        ),
        "pinctrl_spi_gpio40_einval": sum(
            1 for l in lines if "sm8250-pinctrl f100000.pinctrl: error -EINVAL: pin-40 (880000.spi)" in l
        ),
        "initial_console_before_pid1_module_load": sum(
            1 for l in lines if "Warning: unable to open an initial console." in l
        ),
    }

    return {
        "line_count": len(lines),
        "byte_count": len(raw_serial),
        "sha256": hashlib.sha256(raw_serial).hexdigest(),
        "failure_counts": failure_counts,
        "total_targeted_supplier_failures": sum(failure_counts.values()),
        "positive_probes": positive_probes,
        "rpmh_regulator_count": len(regulators),
        "rpmh_regulators": regulators,
        "ufs_data_disk_attached": ufs_data_disk_attached,
        "retained_boundaries": retained_boundaries,
    }


def validate_converged_serial_audit(baseline_audit, converged_audit):
    """Require exact PR #60 baseline failure counts and complete convergence in the new run."""
    require(type(baseline_audit) is dict and type(converged_audit) is dict,
            "baseline and converged serial audits must be dicts")
    expected_baseline_failures = {
        "cmd_db_failed": 2,
        "psci_cpuidle_domain_failed": 1,
        "psci_cpuidle_failed": 1,
        "aoss_qmp_failed": 2,
        "smem_failed": 2,
        "spmi_gpio_failed": 4,
        "usb_vbus_failed": 2,
        "rtc_pm8xxx_irq_failed": 1,
        "spmi_adc5_irq_failed": 3,
        "spmi_temp_alarm_irq_failed": 3,
        "spmi_irq_xlate_failed": 7,
        "fatal_or_warning_backtrace": 0,
    }
    require(baseline_audit.get("sha256") == PR60_SERIAL_ID["sha256"],
            "PR #60 baseline serial SHA256 differs")
    require(baseline_audit.get("failure_counts") == expected_baseline_failures,
            "PR #60 baseline failure breakdown differs")
    require(baseline_audit.get("rpmh_regulator_count") == 0,
            "PR #60 baseline must have zero configured RPMh regulators")
    require(baseline_audit["positive_probes"]["adreno_smmu_probed"] is False
            and baseline_audit["positive_probes"]["rtc0_registered"] is False,
            "PR #60 baseline must reflect unprobed Adreno SMMU and RTC0")

    fc = converged_audit.get("failure_counts")
    require(type(fc) is dict and set(fc) == set(expected_baseline_failures),
            "converged failure counter keys differ")
    for key, count in fc.items():
        require(is_exact_int(count) and count == 0,
                f"platform supplier failure not converged ({key}={count})")
    require(converged_audit.get("total_targeted_supplier_failures") == 0,
            "total targeted supplier failures must be zero")
    pos = converged_audit.get("positive_probes")
    require(type(pos) is dict and set(pos) == set(baseline_audit["positive_probes"]),
            "positive probe keys differ")
    for key, val in pos.items():
        require(val is True, f"required positive platform probe missing: {key}")
    require(is_exact_int(converged_audit.get("rpmh_regulator_count"))
            and converged_audit["rpmh_regulator_count"] == 40,
            "expected exactly 40 configured RPMh regulators")
    require(converged_audit.get("ufs_data_disk_attached") is False,
            "diagnostic UFS controller must not attach a storage disk LUN")
    rb = converged_audit.get("retained_boundaries")
    require(type(rb) is dict and rb.get("spmi_adc5_unmodeled_analog_0x8000", 0) > 0,
            "unmodeled PMIC ADC5 analog boundary must remain honestly visible")
    return {
        "pr60_targeted_failure_lines": baseline_audit["total_targeted_supplier_failures"],
        "converged_targeted_failure_lines": 0,
        "pr60_rpmh_regulator_count": 0,
        "converged_rpmh_regulator_count": converged_audit["rpmh_regulator_count"],
        "converged_all_targeted_suppliers": True,
    }


def validate_physical_dt_supplier_contract(contract, expected_dtb_sha256=RUNTIME_DTB_SHA):
    """Validate the sanitized read-only TB371FC physical DT comparison contract."""
    require(type(contract) is dict, "physical DT contract must be a dict")
    require(contract.get("schema") == "tb371fc-physical-dt-platform-supplier-contract-v1",
            "physical DT contract schema differs")
    flags = contract.get("scope_flags")
    require(type(flags) is dict, "physical DT scope_flags required")
    require(flags.get("physical_dt_readonly_observed") is True,
            "physical DT read-only observation flag must be True")
    for false_key in (
        "physical_registers_sampled",
        "physical_firmware_payloads_dumped",
        "physical_partitions_modified",
        "physical_linux_612_boot_tested",
        "default_qemu_board_profile_qualified",
        "sensitive_identifiers_included",
    ):
        require(flags.get(false_key) is False, f"physical DT scope flag {false_key} must be False")

    raw_json = json.dumps(contract, sort_keys=True)
    require(re.search(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", raw_json) is None,
            "MAC address pattern forbidden in DT contract")
    require("PRIVATE KEY" not in raw_json and "serialno" not in raw_json.lower(),
            "sensitive identifier forbidden in DT contract")

    ident = contract.get("physical_device_identity")
    require(type(ident) is dict
            and ident.get("device_model_code") == "TB371FC"
            and ident.get("board_codename") == "kona"
            and ident.get("qcom_msm_id") == ["0x00000164", "0x00020001"]
            and ident.get("qcom_board_id") == ["0x0000000b", "0x00000000"],
            "physical TB371FC board/SoC identity differs")

    dtb = contract.get("linux_612_runtime_dtb")
    require(type(dtb) is dict and dtb.get("sha256") == expected_dtb_sha256 and dtb.get("bytes") == 127416,
            "Linux 6.12 runtime DTB identity differs in DT contract")

    static_regions = contract.get("reserved_memory_static_regions")
    dynamic_pools = contract.get("reserved_memory_dynamic_pools")
    require(type(static_regions) is list and len(static_regions) == 23,
            "expected 23 static reserved-memory nodes from physical TB371FC")
    require(type(dynamic_pools) is list and len(dynamic_pools) == 12,
            "expected 12 dynamic shared-dma-pool nodes from physical TB371FC")
    require(ident.get("reserved_memory_total_nodes") == len(static_regions) + len(dynamic_pools) == 35,
            "physical reserved-memory node count mismatch")
    require(sum(1 for r in static_regions if r.get("linux_612_node") is not None)
            == dtb.get("reserved_memory_static_no_map_nodes") == 19,
            "Linux 6.12 reserved-memory static node count mismatch")

    no_map_intervals = []
    by_phys_node = {}
    for row in static_regions:
        require(type(row) is dict and isinstance(row.get("physical_node"), str),
                "invalid static reserved-memory entry")
        base = int(row["base"], 16)
        size = int(row["size"], 16)
        require(base >= 0x80000000 and size > 0 and (base % 0x1000 == 0) and (size % 0x1000 == 0),
                "unaligned static reserved-memory region: " + row["physical_node"])
        require(type(row.get("physical_no_map")) is bool, "physical_no_map must be bool")
        by_phys_node[row["physical_node"]] = (base, size, row)
        if row["physical_no_map"]:
            no_map_intervals.append((base, base + size, row["physical_node"]))

    no_map_intervals.sort()
    for prev, curr in zip(no_map_intervals, no_map_intervals[1:]):
        require(prev[1] <= curr[0],
                f"overlapping physical no-map reserved-memory regions: {prev[2]} vs {curr[2]}")

    require(by_phys_node.get("reserved-memory@80860000", (None, None))[0:2] == (0x80860000, 0x20000),
            "CommandDB physical reserved-memory region differs")
    require(by_phys_node.get("smem_region@80900000", (None, None))[0:2] == (0x80900000, 0x200000),
            "SMEM physical reserved-memory region differs")

    suppliers = contract.get("supplier_interfaces")
    expected_ids = [
        "cmd-db", "smem", "tcsr-mutex", "aoss-qmp", "ipcc",
        "rpmh-rsc", "pdc", "llcc", "spmi-pmic-arb", "psci-cpuidle", "qfprom",
    ]
    require(type(suppliers) is list and [s.get("id") for s in suppliers] == expected_ids,
            "supplier interface inventory differs")
    by_id = {s["id"]: s for s in suppliers}
    for region in PAUSED_FIRMWARE_REGIONS:
        sid = "aoss-qmp" if region["name"] == "aop-msgram" else region["name"]
        pm = by_id[sid].get("paused_pmemsave")
        require(
            type(pm) is dict
            and pm.get("address") == region["address"]
            and pm.get("bytes") == region["bytes"]
            and pm.get("sha256") == region["sha256"],
            "DT contract paused_pmemsave mismatch for " + sid,
        )
    require(len(by_id["spmi-pmic-arb"].get("physical_pmic_sids", [])) == 10
            and len(by_id["spmi-pmic-arb"].get("linux_612_pmic_sids", [])) == 8,
            "SPMI PMIC SID inventory mismatch between physical DT and 6.12 DTB")
    return {
        "physical_reserved_memory_nodes": 35,
        "linux_612_reserved_memory_nodes": 19,
        "supplier_interface_count": len(expected_ids),
    }


def validate_completed_platform_suppliers_receipt(record):
    """Pure contract validator for a completed platform-suppliers reference guest receipt."""
    require(type(record) is dict and record.get("schema") == SCHEMA,
            "dedicated platform-suppliers receipt schema required")
    require(record.get("diagnostic_profile") == DIAGNOSTIC_PROFILE,
            "dedicated diagnostic_profile required")
    for true_key in (
        "complete",
        "passed",
        "guest_executed",
        "public_inputs_unchanged",
        "record_initrd_public_inputs_rechecked",
        "module_signature_runtime_verified",
        "signed_autofs_live",
        "early_supplier_modules_loaded",
        "synthetic_firmware_handoff_verified",
        "spmi_usb_reference_requested",
        "spmi_io_reference_requested",
    ):
        require(record.get(true_key) is True, f"{true_key} must be True")
    require("error" not in record, "completed receipt must not carry error")
    for false_key in FALSE_SCOPE_FLAGS:
        require(record.get(false_key) is False, f"scope-honesty flag {false_key} must remain strictly False")
    require(is_exact_int(record.get("unsigned_module_errno")) and record["unsigned_module_errno"] == 129,
            "unsigned module rejection must stay EKEYREJECTED (129)")
    require(is_exact_int(record.get("duplicate_markers")) and record["duplicate_markers"] == 0,
            "unexpected duplicate markers")
    expected_markers = [
        {"phase": "pid1", "passed": True, "value": 1},
        {"phase": "kernel-identity", "passed": True, "value": 1},
        {"phase": "machine-tb371fc", "passed": True, "value": 1},
        {"phase": "signature-enforcement", "passed": True, "value": 1},
        {"phase": "module-sha256", "passed": True, "value": 84},
        {"phase": "early-suppliers", "passed": True, "value": 6},
        {"phase": "unsigned-module-rejection", "passed": True, "value": -129},
        {"phase": "signed-module-live", "passed": True, "value": 1},
        {"phase": "passed-tb371fc", "passed": True, "value": 84},
    ]
    require(record.get("markers") == expected_markers, "complete nine-marker ledger required")
    guest = record.get("guest")
    require(
        type(guest) is dict
        and guest.get("started") is True
        and guest.get("reaped") is True
        and guest.get("owned_group_empty") is True
        and guest.get("exit_code") == 0
        and guest.get("ufs_enabled") is True
        and guest.get("disk_attached") is False,
        "guest ownership, UFS empty-controller and zero-disk invariants required",
    )
    qmp = record.get("qmp")
    require(type(qmp) is dict and qmp.get("quit_requested") is True and qmp.get("quit_response") == {},
            "owned QMP quit required")
    qualify_qmp_cpu_inventory("tb371fc", qmp.get("cpus"))
    validate_paused_firmware_measurements(
        qmp.get("initial_status"),
        qmp.get("status_after_firmware_capture"),
        record.get("paused_firmware_measurements"),
    )
    conv = record.get("probe_convergence")
    require(type(conv) is dict, "probe_convergence section required")
    validate_converged_serial_audit(conv.get("pr60_baseline"), conv.get("current"))
    require(conv.get("comparison", {}).get("converged_all_targeted_suppliers") is True,
            "converged comparison summary required")
    require(type(record.get("public_inputs")) is dict and len(record["public_inputs"]) >= 145,
            "complete tracked public input map required")
    return True


def group_members(group):
    result = []
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():
            continue
        try:
            raw = (path / "stat").read_text()
            fields = raw[raw.rfind(")") + 2:].split()
            if int(fields[2]) == group:
                result.append(int(path.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return sorted(result)


class MarkerLedger:
    def __init__(self, machine, suppliers):
        self.expected = [
            ("pid1", 1),
            ("kernel-identity", 1),
            ("machine-" + machine, 1),
            ("signature-enforcement", 1),
            ("module-sha256", 84),
            ("early-suppliers", suppliers) if machine == "tb371fc" else ("early-suppliers-skipped-virt", 0),
            ("unsigned-module-rejection", -129),
            ("signed-module-live", 1),
            ("passed-" + machine, 84),
        ]
        self.rows = []
        self.seen = {}
        self.buffer = b""
        self.duplicates = 0

    def feed(self, chunk):
        self.buffer += chunk
        require(len(self.buffer) <= 1024 ** 2, "serial partial line exceeded bound")
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            text = line.decode("utf-8", errors="replace")
            if MARKER not in text:
                continue
            payload = text.split(MARKER, 1)[1]
            row = json.loads(payload)
            require(
                isinstance(row, dict)
                and set(row) == {"phase", "passed", "value"}
                and is_exact_int(row["value"])
                and isinstance(row["phase"], str),
                "malformed guest marker",
            )
            require(row["passed"] is True, "guest rejected phase " + row["phase"] + ": " + str(row["value"]))
            phase = row["phase"]
            if phase in self.seen:
                require(row == self.seen[phase], "contradictory duplicate marker")
                self.duplicates += 1
                continue
            require(
                len(self.rows) < len(self.expected) and (phase, row["value"]) == self.expected[len(self.rows)],
                "guest marker order/value differs",
            )
            self.seen[phase] = row
            self.rows.append(row)

    @property
    def complete(self):
        return len(self.rows) == len(self.expected)


class QMP:
    def __init__(self, path, check, record, deadline):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(0.25)
        self.check = check
        self.record = record
        self.deadline = deadline
        self.buffer = b""
        self.sequence = 0
        try:
            while True:
                self.guard()
                try:
                    self.sock.connect(str(path))
                    break
                except (FileNotFoundError, ConnectionRefusedError, socket.timeout):
                    time.sleep(0.05)
            greeting = self.read()
            require("QMP" in greeting, "QMP greeting required")
            record["greeting"] = greeting
            self.call("qmp_capabilities")
        except BaseException:
            self.sock.close()
            raise

    def guard(self):
        self.check()
        require(time.monotonic() < self.deadline, "owned QMP deadline reached")

    def read(self):
        while b"\n" not in self.buffer:
            self.guard()
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                raise EOFError("QMP EOF")
            self.buffer += chunk
            require(len(self.buffer) <= 1024 ** 2, "QMP receive bound exceeded")
        line, self.buffer = self.buffer.split(b"\n", 1)
        value = json.loads(line)
        require(isinstance(value, dict), "QMP object required")
        return value

    def call(self, name, arguments=None, quit_eof=False):
        self.guard()
        self.sequence += 1
        tag = "fresh-minimal-suppliers-" + str(self.sequence)
        request = {"execute": name, "id": tag}
        if arguments is not None:
            request["arguments"] = arguments
        self.sock.sendall((json.dumps(request) + "\r\n").encode())
        self.record.setdefault("requests", []).append(request)
        while True:
            try:
                row = self.read()
            except EOFError:
                if quit_eof:
                    return {"eof_after_quit": True}
                raise
            self.record.setdefault("messages", []).append(row)
            require(len(self.record["messages"]) <= 1024, "QMP message bound exceeded")
            if "event" in row:
                continue
            require(
                row.get("id") == tag and "error" not in row and "return" in row,
                "QMP command failed or response identity differs: " + name,
            )
            return row["return"]

    def close(self):
        self.sock.close()


def resources(memory_mib):
    root = Path("/sys/fs/cgroup")
    limit = int((root / "memory.max").read_text())
    swap = int((root / "memory.swap.max").read_text())
    current = int((root / "memory.current").read_text())
    stats = dict(line.split() for line in (root / "memory.stat").read_text().splitlines())
    inactive = int(stats["inactive_file"])
    available = int(
        next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
             if line.startswith("MemAvailable:"))
    ) * 1024
    requested = memory_mib * 1024 ** 2
    require(limit == 12 * 1024 ** 3 and swap == 0, "original C2 memory/swap policy differs")
    require(requested <= limit - 2 * 1024 ** 3 and available >= requested + 1024 ** 3,
            "logical guest RAM admission exceeds available memory")
    require(max(0, current - inactive) + requested <= limit - 1024 ** 3,
            "nonreclaimable C2 use leaves insufficient guest headroom")
    return {
        "memory_max": limit,
        "swap_max": swap,
        "memory_current": current,
        "inactive_file": inactive,
        "host_mem_available": available,
        "logical_guest_ram": requested,
        "ram_preallocated": False,
        "cpu_max": (root / "cpu.max").read_text().strip(),
    }


def run(args):
    require(args.machine == "tb371fc",
            "platform-suppliers reference entry point requires the tb371fc machine")
    require(args.machine in PROFILES and PROFILES[args.machine] is not None,
            "machine-specific artifact is not qualified")
    profile = PROFILES[args.machine]
    require(
        args.work.is_absolute()
        and args.work.parent == ISOLATED_WORKSPACE
        and args.work.name.startswith("platform-suppliers-ref-")
        and not os.path.lexists(args.work),
        "fresh platform-suppliers reference output under isolated workspace required",
    )
    require(30 <= args.timeout <= 900, "bounded guest deadline required")
    require(
        re.fullmatch("[0-9a-f]{64}", args.minimal_result_sha256)
        and re.fullmatch("[0-9a-f]{64}", args.runtime_result_sha256),
        "explicit receipt pins required",
    )

    dt_contract_path = Path(__file__).with_name(DT_CONTRACT_NAME)
    require(dt_contract_path.is_file(), "physical DT supplier contract JSON required alongside runner")

    sys.path.insert(0, str(HERE))
    require(
        hashlib.sha256((HERE / "build_fresh_minimal_initrd.py").read_bytes()).hexdigest() == BUILD_SHA,
        "reviewed minimal producer differs",
    )
    spec = importlib.util.spec_from_file_location("fresh_minimal_guest_inputs", HERE / "build_fresh_minimal_initrd.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    v2 = m.load(HERE / "build_native_display_fresh_hwen_media_v2.py", m.V2_SHA, "fresh_minimal_guest_runner")

    os.umask(0o077)
    args.work.mkdir(mode=0o700)
    record = {
        "schema": SCHEMA,
        "complete": False,
        "passed": False,
        "started_utc": v2.utc(),
        "machine": args.machine,
        "commands": [],
        "qmp": {},
        "diagnostic_profile": DIAGNOSTIC_PROFILE,
        "pid1_logging_generation": "single-kmsg-record-v1",
        "emulated_pdc_reference_version": 131072,
        "llcc_reference_enabled": True,
        "rpmh_profile": "reference",
        "aop_profile": "reference-qdss-vote",
        "smem_profile": "reference-empty",
        "tcsr_boot_unlocked_reference": True,
        "psci_cpuidle_reference": True,
        "spmi_profile": "reference",
        "emulated_spmi_reference_version": 1342177280,
        "spmi_usb_reference_requested": True,
        "spmi_io_reference_requested": True,
        "synthetic_firmware_handoff_verified": False,
    }
    for flag in FALSE_SCOPE_FLAGS:
        record[flag] = False

    class GuestRunner(v2.MediaRunner):
        coordinator = None

        def checkpoint(self):
            v2.save(self.work / "guest-result.json", self.record)

        def base_check(self):
            super().check()

        def check(self):
            self.base_check()
            if self.coordinator is not None:
                self.coordinator.tick()

    runner = GuestRunner(args.work, record)
    runner.install()
    tracked = {}
    ledger = None
    stdout = args.work / "serial.log"
    stderr = args.work / "001-guest-qemu.stderr"

    def track(path, wanted=None):
        raw, entry = m.read_payload(path, wanted)
        require(str(path) not in tracked or tracked[str(path)] == entry, "tracked input changed between reads")
        tracked[str(path)] = entry
        return raw

    try:
        record["recipe"] = m.pid(track(Path(__file__)))
        dt_contract_raw = track(dt_contract_path)
        dt_contract = json.loads(dt_contract_raw)
        dt_contract_summary = validate_physical_dt_supplier_contract(dt_contract, RUNTIME_DTB_SHA)
        record["physical_dt_supplier_contract"] = {
            "path": str(dt_contract_path),
            **m.pid(dt_contract_raw),
            "summary": dt_contract_summary,
        }

        pr60_guest_raw = track(PR60_REFERENCE_DIR / "guest-result.json", PR60_GUEST_RESULT_ID)
        pr60_guest = json.loads(pr60_guest_raw)
        require(pr60_guest.get("schema") == "tb371fc-fresh-minimal-record-pdc-llcc-spmi-reference-guest-v1"
                and pr60_guest.get("passed") is True, "PR #60 baseline receipt invalid")
        pr60_serial_raw = track(PR60_REFERENCE_DIR / "serial.log", PR60_SERIAL_ID)
        pr60_audit = audit_serial_probe_convergence(pr60_serial_raw)

        track(RECORD_PRODUCER, RECORD_PRODUCER_SHA)
        record_builder = m.load(RECORD_PRODUCER, RECORD_PRODUCER_SHA, "fresh_minimal_record_producer")
        minimal = json.loads(track(MINIMAL / "minimal-result.json", args.minimal_result_sha256))
        anchor = json.loads(track(record_builder.OLD_MINIMAL, record_builder.OLD_MINIMAL_ID))
        candidate = v2.load_fresh_candidate(
            argparse.Namespace(kernel_work=m.KERNEL, fresh_producer_sha256=m.PRODUCER_SHA),
            lambda p, w=None: m.pid(track(p, w)),
        )
        track(RESTART_HELPER, RESTART_SHA)
        restart = m.load(RESTART_HELPER, RESTART_SHA, "fresh_minimal_sealed_restart")
        info, contract = restart.qualify(candidate, v2, anchor)
        record_builder.validate_completed(minimal, anchor, contract, RECORD_PRODUCER_SHA)
        require(minimal["archive"]["path"] == str(MINIMAL / "initramfs.cpio.gz"),
                "record-initrd namespace differs")
        for name, old in minimal["public_inputs"].items():
            track(Path(name), old["identity"])
            require(tracked[name] == old, "record-initrd construction input or intermediate changed")

        record["minimal03_anchor"] = minimal["anchor_minimal03"]
        record["record_initrd_producer"] = {"path": str(RECORD_PRODUCER), "sha256": RECORD_PRODUCER_SHA}
        record["record_initrd_public_inputs_rechecked"] = True
        record["sealed_kernel_qualification"] = contract
        record["minimal_result"] = {"path": str(MINIMAL / "minimal-result.json"), "sha256": args.minimal_result_sha256}

        runtime = json.loads(track(profile["preparation"], args.runtime_result_sha256))
        require(
            runtime.get("schema") == profile["schema"]
            and runtime.get("complete") is True
            and runtime.get("passed") is True
            and runtime.get("public_inputs_unchanged") is True
            and all(r.get("child_reaped") is True and r.get("exit_code") == 0 for r in runtime["commands"]),
            "actual runtime preparation required",
        )
        bundle = profile["bundle"]
        manifest = json.loads(track(bundle / "runtime-manifest001.json", profile["manifest_sha"]))
        require(manifest["binary_sha256"] == profile["binary_sha"], "machine-specific QEMU binary differs")
        for row in manifest["members"]:
            path = bundle / row["member"]
            require(path.resolve(strict=True) == path and path.is_relative_to(bundle), "runtime namespace differs")
            track(path, {"bytes": row["bytes"], "sha256": row["sha256"]})
        for name, old in runtime["public_inputs"].items():
            raw, current = m.read_payload(Path(name), old["identity"])
            require(current == old, "prepared runtime changed")
            tracked[name] = current

        image = m.KERNEL / "artifacts/Image"
        initrd = MINIMAL / "initramfs.cpio.gz"
        track(image, info["artifacts"]["Image"])
        track(initrd, minimal["archive"]["compressed"])
        dt = m.DT_INPUTS / "runtime-dt/board-model-geni-console-rpmh-cx-hwen-v1.dtb"
        track(dt, minimal["runtime_dtb"])
        record["runtime_result"] = {"path": str(profile["preparation"]), "sha256": args.runtime_result_sha256}
        record["resources_before"] = resources(profile["memory_mib"])

        sock = args.work / "qmp.sock"
        require(len(os.fsencode(sock)) < 104, "short owned QMP socket required")
        prefix = runtime["invocation_prefix"]
        expected_prefix = [
            str(bundle / "runtime-libs001/ld-linux-x86-64.so.2"),
            "--inhibit-cache",
            "--library-path",
            str(bundle / "runtime-libs001"),
            str(bundle / "qemu-system-aarch64"),
        ]
        require(prefix == expected_prefix, "explicit runtime loader invocation differs")
        commandline = profile["console_args"] + [
            "rdinit=/init",
            "module.sig_enforce=1",
            "rd.tb371fc.fresh-minimal=" + args.machine,
            "loglevel=7",
            "panic=-1",
            "nokaslr",
        ]
        no_reb_flag = "-" + "no-re" + "boot"
        argv = (
            prefix
            + profile["machine_args"]
            + [
                "-accel", "tcg,thread=multi",
                "-m", str(profile["memory_mib"]),
                "-smp", str(profile["cpus"]),
                "-display", "none",
                "-monitor", "none",
                "-serial", "stdio",
                "-nic", "none",
                no_reb_flag,
                "-kernel", str(image),
                "-initrd", str(initrd),
                "-dtb", str(dt),
                "-append", " ".join(commandline),
                "-S",
                "-qmp", "unix:" + str(sock) + ",server=on,wait=off",
            ]
        )
        record["guest"] = {
            "argv": argv,
            "started": False,
            "reaped": False,
            "exit_code": None,
            "ufs_enabled": True,
            "disk_attached": False,
            "guest_deadline_seconds": args.timeout,
        }
        ledger = MarkerLedger(args.machine, len(minimal["dependency_contract"]["load_order"]))

        class Coordinator:
            def __init__(self):
                self.qmp = None
                self.offset = 0
                self.deadline = None
                self.ended = False
                self.quit_deadline = None

            def bounded_check(self):
                runner.base_check()
                require(self.deadline is None or time.monotonic() < self.deadline, "guest deadline reached")
                require(not stderr.exists() or stderr.stat().st_size <= 8 * 1024 ** 2, "guest stderr bound reached")

            def tick(self):
                if not record["commands"] or record["commands"][-1]["name"] != "guest-qemu":
                    return
                command = record["commands"][-1]
                if command.get("child_started") is not True:
                    return
                pid = command["pid"]
                process = Path("/proc") / str(pid)
                self.bounded_check()
                if self.ended:
                    require(not process.exists() or time.monotonic() < self.quit_deadline,
                            "QEMU did not exit after owned QMP quit")
                    if not process.exists():
                        require(not group_members(pid),
                                "owned QEMU process group remains after direct child exited")
                    return
                require(process.exists(), "QEMU exited before its complete guest ledger")
                for task in (process / "task").iterdir():
                    try:
                        children = (task / "children").read_text().strip()
                    except FileNotFoundError:
                        continue
                    require(not children, "unexpected QEMU helper process")
                if self.qmp is None:
                    record["guest"].update(started=True, pid=pid, started_utc=command["started_utc"])
                    self.deadline = time.monotonic() + args.timeout
                    self.qmp = QMP(sock, self.bounded_check, record["qmp"], min(self.deadline, time.monotonic() + 20))
                    before = self.qmp.call("query-status")
                    require(before.get("status") in ("prelaunch", "paused") and before.get("running") is False,
                            "guest must start stopped")
                    cpus = self.qmp.call("query-cpus-fast")
                    record["qmp"]["initial_status"] = before
                    record["qmp"]["cpus"] = cpus
                    cpu_contract = qualify_qmp_cpu_inventory(args.machine, cpus)
                    require(cpu_contract["application_cpu_count"] == profile["cpus"],
                            "QMP application vCPU count differs")
                    record["qmp"]["cpu_inventory_contract"] = cpu_contract

                    measurements = []
                    for region in PAUSED_FIRMWARE_REGIONS:
                        cap_path = args.work / ("tmp-pmemsave-" + region["name"] + ".bin")
                        self.qmp.call("pmemsave", {
                            "val": region["address"],
                            "size": region["bytes"],
                            "filename": str(cap_path),
                        })
                        cap_bytes = cap_path.read_bytes()
                        os.remove(cap_path)
                        measurements.append({
                            "name": region["name"],
                            "address": region["address"],
                            "address_hex": f"0x{region['address']:08x}",
                            "bytes": len(cap_bytes),
                            "sha256": hashlib.sha256(cap_bytes).hexdigest(),
                            "temp_file_removed": not cap_path.exists(),
                        })
                    after_cap = self.qmp.call("query-status")
                    record["qmp"]["status_after_firmware_capture"] = after_cap
                    record["paused_firmware_measurements"] = measurements
                    record["paused_firmware_summary"] = validate_paused_firmware_measurements(
                        before, after_cap, measurements
                    )
                    record["synthetic_firmware_handoff_verified"] = True

                    self.qmp.deadline = self.deadline
                    self.qmp.call("cont")
                with stdout.open("rb") as log:
                    log.seek(self.offset)
                    chunk = log.read(65536)
                    self.offset += len(chunk)
                old = len(ledger.rows)
                if chunk:
                    ledger.feed(chunk)
                record["markers"] = ledger.rows
                record["duplicate_markers"] = ledger.duplicates
                if len(ledger.rows) != old:
                    runner.checkpoint()
                if ledger.complete:
                    record["qmp"]["terminal_status"] = self.qmp.call("query-status")
                    require(record["qmp"]["terminal_status"].get("running") is True,
                            "guest PID1 marker must precede QMP termination")
                    record["qmp"]["quit_requested"] = True
                    record["qmp"]["quit_response"] = self.qmp.call("quit", quit_eof=True)
                    self.ended = True
                    self.quit_deadline = time.monotonic() + 10

        coordinator = Coordinator()
        runner.coordinator = coordinator
        try:
            runner.run(
                "guest-qemu",
                argv,
                timeout=args.timeout + 20,
                stdout_path=stdout,
                read_output=False,
                output_limit=32 * 1024 ** 2,
            )
        finally:
            runner.coordinator = None
            if coordinator.qmp is not None:
                coordinator.qmp.close()
            command = record["commands"][-1]
            record["guest"].update(
                reaped=command.get("child_reaped", False),
                exit_code=command.get("exit_code"),
                finished_utc=command.get("finished_utc"),
                owned_group_empty=not group_members(command["pid"]) if command.get("pid") else True,
            )
        require(
            record["guest"]["reaped"] is True
            and record["guest"]["exit_code"] == 0
            and record["guest"]["owned_group_empty"]
            and coordinator.ended,
            "actual QMP termination, wait/reap and empty owned group required",
        )
        require(ledger.complete, "complete guest marker ledger required")

        current_serial_raw = stdout.read_bytes()
        current_audit = audit_serial_probe_convergence(current_serial_raw)
        comparison = validate_converged_serial_audit(pr60_audit, current_audit)
        record["probe_convergence"] = {
            "pr60_baseline": pr60_audit,
            "current": current_audit,
            "comparison": comparison,
        }

        require(
            restart.qualify(candidate, v2, anchor) == (info, contract),
            "sealed kernel or current restart consumption binding changed during guest execution",
        )
        for name, old in tracked.items():
            runner.check()
            _, now = m.read_payload(Path(name), old["identity"])
            require(now == old, "public input changed during guest")
        record.update(
            complete=True,
            passed=True,
            guest_executed=True,
            public_inputs_unchanged=True,
            public_inputs=tracked,
            module_signature_runtime_verified=True,
            unsigned_module_errno=129,
            signed_autofs_live=True,
            early_supplier_modules_loaded=True,
            interpretation=(
                "Record-PID1 kernel/module diagnostic under explicit QEMU platform-supplier "
                "references (CommandDB/RPMh, empty SMEM v12 + unlocked TCSR mutex, AOSS QMP "
                "QDSS peer, PSCI CPU-idle standby policy, SPMI v5 + PM8150 digital I/O + USB "
                "reference, PDC v2.0, 4-bank LLCC, SMMUv500, DISPCC + Lucid STATUS, empty UFS "
                "host controller without storage LUN, clk_ignore_unused). Eliminates all PR #60 "
                "cmd-db, AOSS QMP, SMEM, PSCI cpuidle and SPMI GPIO/RTC/ADC/temp-alarm/VBUS "
                "probe failures and configures 40 RPMh regulators while retaining honest "
                "boundaries (unmodeled PMIC ADC5 analog samples 0x8000, ETR debug auth -13, "
                "SCM download mode -1, no physical-device or default-board qualification)."
            ),
        )
        validate_completed_platform_suppliers_receipt(record)
    except BaseException as error:
        record["error"] = repr(error)
        raise
    finally:
        if ledger is not None:
            record["markers"] = ledger.rows
            record["duplicate_markers"] = ledger.duplicates
        for name, path in (("serial", stdout), ("stderr", stderr)):
            if path.exists():
                record[name] = {"path": str(path), **v2.identity(path)}
        record["finished_utc"] = v2.utc()
        runner.close()
        runner.checkpoint()
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--machine", choices=("tb371fc",), required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--minimal-result-sha256", required=True)
    parser.add_argument("--runtime-result-sha256", required=True)
    parser.add_argument("--timeout", type=int, default=600)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
