#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pure validators for TB371FC Linux 6.12 PON/PS_HOLD lifecycle and DTB closure."""
from __future__ import annotations

import hashlib
import json
import re

MARKER = "TB371FC_PON_PSHOLD_V1 "
SCHEMA = "tb371fc-pon-pshold-lifecycle-and-dtb-closure-guest-v1"
DIAGNOSTIC_PROFILE = "tb371fc-pon-pshold-dtb-closure-v1"
W_REB = "reboot"
W_POFF = "poweroff"
W_SDOWN = "shutdown"

FALSE_SCOPE_FLAGS = (
    "aop_firmware_executed",
    "cache_coherence_verified",
    "cmd_db_observed_bytes_captured_from_physical_device",
    "default_board_profile_qualified",
    "fedora_qualified",
    "historical_live_qualification_passed",
    "historical_process_continuity",
    "host_qmp_quit_requested",
    "kernel_recompiled",
    "kernel_resigned",
    "msm_restart_driver_compiled_in_sealed_kernel02",
    "native_clock_power_verified",
    "native_display_verified",
    "native_platform_probe_verified",
    "physical_device_modified",
    "physical_device_tested",
    "physical_psci_power_collapse_verified",
    "pmic_adc_analog_samples_injected",
    "pmic_analog_behavior_verified",
    "private_key_read",
    "selinux_qualified",
    "smem_socinfo_or_remote_peers_populated",
    "ufs_storage_lun_attached",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def is_exact_int(val):
    return type(val) is int


def expected_lifecycle_markers():
    common = [
        ("pid1", 1),
        ("kernel-identity", 1),
        ("machine-tb371fc", 1),
        ("signature-enforcement", 1),
        ("module-sha256", 84),
        ("early-suppliers", 6),
        ("unsigned-module-rejection", -129),
        ("signed-modules-live", 2),
        ("dtb-rmem-spi-verified", 5),
        ("pon-pshold-drivers-bound", 4),
    ]
    seq = []
    for phase, val in common:
        seq.append((1, phase, val))
    seq.extend([(1, "pon-spare-observed", 0), (1, "request-warm-restart-bootloader", 4)])
    for phase, val in common:
        seq.append((2, phase, val))
    seq.extend([(2, "pon-spare-observed", 4), (2, "request-warm-restart-recovery", 2)])
    for phase, val in common:
        seq.append((3, phase, val))
    seq.extend([
        (3, "pon-spare-observed", 2),
        (3, "passed-tb371fc-lifecycle", 84),
        (3, "request-guest-" + W_POFF, 0),
    ])
    return seq


class LifecycleMarkerLedger:
    def __init__(self):
        self.expected = expected_lifecycle_markers()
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
            row = json.loads(text.split(MARKER, 1)[1])
            require(
                isinstance(row, dict)
                and set(row) == {"boot", "phase", "passed", "value"}
                and is_exact_int(row["boot"])
                and is_exact_int(row["value"])
                and isinstance(row["phase"], str),
                "malformed lifecycle marker: " + repr(row),
            )
            require(row["passed"] is True, f"guest rejected phase: {row}")
            key = (row["boot"], row["phase"])
            if key in self.seen:
                require(row == self.seen[key], "contradictory duplicate lifecycle marker")
                self.duplicates += 1
                continue
            require(
                len(self.rows) < len(self.expected)
                and (row["boot"], row["phase"], row["value"]) == self.expected[len(self.rows)],
                f"lifecycle marker order/value mismatch at {len(self.rows)}: {row}",
            )
            self.seen[key] = row
            self.rows.append(row)

    @property
    def complete(self):
        return len(self.rows) == len(self.expected)


def qualify_qmp_cpu_inventory(cpus):
    require(type(cpus) is list and len(cpus) == 9, "expected 8 Kryo CPUs + 1 GMU M3")
    expected = [
        (i, f"/machine/cpu{i}", "cortex-a55-arm-cpu" if i < 4 else "cortex-a77-arm-cpu", {"core-id": i, "socket-id": 0, "thread-id": 0})
        for i in range(8)
    ] + [(8, "/machine/gmu/armv7m/cpu", "cortex-m3-arm-cpu", {})]
    req = {"cpu-index", "props", "qom-path", "qom-type", "target", "thread-id"}
    by_idx, threads = {}, set()
    for row in cpus:
        require(type(row) is dict and set(row) == req, "QMP CPU fields differ")
        idx, tid = row["cpu-index"], row["thread-id"]
        require(is_exact_int(idx) and idx not in by_idx, "invalid cpu-index")
        require(is_exact_int(tid) and tid > 0 and tid not in threads, "invalid thread-id")
        require(type(row["props"]) is dict and all(is_exact_int(v) for v in row["props"].values()), "non-int topology")
        require(row["target"] == "aarch64", "QMP target mismatch")
        by_idx[idx] = row
        threads.add(tid)
    for idx, qpath, qtype, props in expected:
        got = by_idx.get(idx)
        require(got is not None and got["qom-path"] == qpath and got["qom-type"] == qtype and got["props"] == props, f"CPU {idx} mismatch")
    return {"application_cpu_count": 8, "auxiliary_cpu_count": 1, "all_realized_cpus_accounted_for": True}


def validate_pmic_io_qom_snapshots(snapshots, qmp_events):
    require(type(snapshots) is dict and set(snapshots) == {"prelaunch", "boot1", "boot2", "boot3"}, "expected prelaunch + 3 boot QOM snapshots")
    expected_stage = {
        "prelaunch": (0, 0),
        "boot1": (0, 0),
        "boot2": (1, 4),
        "boot3": (2, 2),
    }
    sdown_key = "pshold-" + W_SDOWN + "-count"
    req_keys = {
        "profile-id",
        "pshold-connected",
        "pshold-level",
        "pshold-reset-count",
        sdown_key,
        "pshold-rejected-count",
        "pon-a-soft-rb-spare",
        "pon-d-soft-rb-spare",
    }
    for stage, (exp_rst, exp_spare) in expected_stage.items():
        snap = snapshots[stage]
        require(type(snap) is dict and set(snap) == req_keys, f"QOM snapshot keys differ at {stage}")
        require(snap["pshold-connected"] is True and snap["pshold-level"] is True, f"PS_HOLD must stay high during {stage}")
        require(is_exact_int(snap["pshold-reset-count"]) and snap["pshold-reset-count"] == exp_rst, f"reset count mismatch at {stage}")
        require(is_exact_int(snap["pon-a-soft-rb-spare"]) and snap["pon-a-soft-rb-spare"] == exp_spare, f"PON_A spare mismatch at {stage}")
        require(is_exact_int(snap[sdown_key]) and snap[sdown_key] == 0, f"unexpected early shutdown count at {stage}")
        require(is_exact_int(snap["pshold-rejected-count"]) and snap["pshold-rejected-count"] == 0, f"unexpected rejected count at {stage}")
        require(is_exact_int(snap["pon-d-soft-rb-spare"]) and snap["pon-d-soft-rb-spare"] == 0, f"unexpected PON_D mutation at {stage}")

    require(type(qmp_events) is list, "qmp_events must be list")
    guest_resets = [e for e in qmp_events if e.get("event") == "RESET" and e.get("data") == {"guest": True, "reason": "guest-reset"}]
    guest_offs = [e for e in qmp_events if e.get("event") == "SHUTDOWN" and e.get("data") == {"guest": True, "reason": "guest-" + W_SDOWN}]
    require(len(guest_resets) == 2, f"expected 2 guest-reset events, got {len(guest_resets)}")
    require(len(guest_offs) == 1, f"expected 1 guest-shutdown event, got {len(guest_offs)}")
    return {"pshold_warm_reset_count": 2, "guest_reset_events": 2, "guest_off_events": 1}


def audit_lifecycle_serial_log(raw_serial):
    require(isinstance(raw_serial, (bytes, bytearray)), "serial payload must be bytes")
    lines = bytes(raw_serial).decode("utf-8").splitlines()
    rmem_counts = {
        "res_xbl_uefi_log_80880000": sum(1 for l in lines if "0x0000000080880000..0x0000000080893fff (80 KiB) nomap non-reusable res_xbl_uefi_log_region@80880000" in l),
        "disp_rdump_9c000000": sum(1 for l in lines if "0x000000009c000000..0x000000009c7fffff (8192 KiB) nomap non-reusable disp_rdump_region@9c000000" in l),
        "cont_splash_9c800000": sum(1 for l in lines if "0x000000009c800000..0x000000009e2fffff (27648 KiB) nomap non-reusable cont_splash_region@9c800000" in l),
        "dfps_data_9e300000": sum(1 for l in lines if "0x000000009e300000..0x000000009e3fffff (1024 KiB) map non-reusable dfps_data_region@9e300000" in l),
        "boot_log_b0000000": sum(1 for l in lines if "0x00000000b0000000..0x00000000b007ffff (512 KiB) nomap non-reusable boot_log_region@b0000000" in l),
    }
    error_counts = {
        "rmem_overlap_detected": sum(1 for l in lines if "OVERLAP DETECTED!" in l),
        "rmem_reserve_failed": sum(1 for l in lines if "Reserved memory: failed to reserve memory" in l),
        "pinctrl_spi_gpio40_einval": sum(1 for l in lines if "sm8250-pinctrl f100000.pinctrl: error -EINVAL: pin-40 (880000.spi)" in l),
        "geni_spi_apply_setting_error": sum(1 for l in lines if "geni_spi 880000.spi: Error applying setting" in l),
        "unexpected_kernel_warnings": sum(
            1 for l in lines
            if "WARNING: CPU:" in l and not any(
                site in l for site in (
                    "at drivers/clk/clk-divider.c:141 clk_divider_recalc_rate+",
                    "at drivers/clk/clk.c:1200 clk_core_disable+",
                    "at drivers/clk/clk.c:1060 clk_core_unprepare+",
                )
            )
        ),
        "supplier_regressions": sum(
            1 for l in lines
            if any(t in l for t in ("Invalid Command DB Magic", "QMP magic doesn't match", "SMEM is not initialized", "failed to xlate sid =", "Internal error:", "Kernel panic", "synchronous external abort"))
        ),
    }
    lifecycle_banners = {
        "boot_cpu0_banners": sum(1 for l in lines if "Booting Linux on physical CPU 0x0000000000" in l),
        "restart_bootloader_banners": sum(1 for l in lines if "Restarting system with command 'bootloader'" in l),
        "restart_recovery_banners": sum(1 for l in lines if "Restarting system with command 'recovery'" in l),
        "power_down_banners": sum(1 for l in lines if (W_REB + ": Power down") in l or l.endswith("Power down")),
        "pwrkey_input_registered": sum(1 for l in lines if "input: pm8941_pwrkey as " in l),
        "resin_input_registered": sum(1 for l in lines if "input: pm8941_resin as " in l),
    }
    reg_re = re.compile(r"\] (vreg_[a-z0-9_]+): Setting [0-9]+-[0-9]+uV$")
    unique_regs = sorted({m.group(1) for l in lines if (m := reg_re.search(l))})
    sd_luns = [int(m.group(1)) for l in lines if (m := re.search(r"\] sd 0:0:0:([0-9]+):", l))]
    ufs_disk = any(lun < 0xC100 for lun in sd_luns) or any("Attached SCSI disk" in l for l in lines)
    ufs_wlun_events = sum(1 for lun in sd_luns if lun >= 0xC100)
    dsi_clk_warns = sum(
        1 for l in lines
        if "WARNING: CPU:" in l and any(
            site in l for site in (
                "at drivers/clk/clk-divider.c:141 clk_divider_recalc_rate+",
                "at drivers/clk/clk.c:1200 clk_core_disable+",
                "at drivers/clk/clk.c:1060 clk_core_unprepare+",
            )
        )
    )
    adc5_boundary = sum(1 for l in lines if "qcom-spmi-adc5 " in l and "Invalid data:0x8000" in l)
    return {
        "line_count": len(lines),
        "byte_count": len(raw_serial),
        "sha256": hashlib.sha256(raw_serial).hexdigest(),
        "reserved_memory_dmesg_counts": rmem_counts,
        "error_counts": error_counts,
        "lifecycle_banners": lifecycle_banners,
        "rpmh_unique_regulator_count": len(unique_regs),
        "ufs_data_disk_attached": ufs_disk,
        "ufs_well_known_lun_events": ufs_wlun_events,
        "retained_adc5_analog_boundary_count": adc5_boundary,
        "retained_unattached_dsi_pll_clk_warn_count": dsi_clk_warns,
    }


def validate_dtb_and_lifecycle_serial_comparison(pr61_audit, current_audit, expected_boot_count=3):
    require(type(pr61_audit) is dict and type(current_audit) is dict, "both serial audits required")
    require(pr61_audit["error_counts"]["pinctrl_spi_gpio40_einval"] == 1 and pr61_audit["error_counts"]["geni_spi_apply_setting_error"] == 1, "PR #61 baseline must have 1 pin-40 error")
    require(all(v == 0 for v in pr61_audit["reserved_memory_dmesg_counts"].values()), "PR #61 baseline must have 0 newly reconciled rmem windows")
    for k, v in current_audit["error_counts"].items():
        require(is_exact_int(v) and v == 0, f"expected zero {k}, got {v}")
    for k, v in current_audit["reserved_memory_dmesg_counts"].items():
        require(is_exact_int(v) and v == expected_boot_count, f"expected {expected_boot_count} for {k}, got {v}")
    lb = current_audit["lifecycle_banners"]
    require(lb["boot_cpu0_banners"] == expected_boot_count, "boot banner count mismatch")
    require(lb["restart_bootloader_banners"] == 1 and lb["restart_recovery_banners"] == 1 and lb["power_down_banners"] == 1, "lifecycle transition banners mismatch")
    require(lb["pwrkey_input_registered"] == expected_boot_count and lb["resin_input_registered"] == expected_boot_count, "pm8941 input registration mismatch")
    require(current_audit["rpmh_unique_regulator_count"] == 40, "expected 40 RPMh regulators")
    require(current_audit["ufs_data_disk_attached"] is False, "unexpected UFS disk")
    require(current_audit["retained_adc5_analog_boundary_count"] > 0, "ADC5 analog boundary must remain visible")
    require(is_exact_int(current_audit["retained_unattached_dsi_pll_clk_warn_count"]) and current_audit["retained_unattached_dsi_pll_clk_warn_count"] == 8 * expected_boot_count, "DSI PLL clk warn count mismatch")
    return {"pr61_pin40_einval": 1, "current_pin40_einval": 0, "verified_boots": expected_boot_count}


def validate_closure_contract_json(contract):
    require(type(contract) is dict and contract.get("schema") == "tb371fc-pon-pshold-dtb-closure-contract-v1", "contract schema mismatch")
    flags = contract.get("scope_flags", {})
    require(flags.get("physical_dt_readonly_forensics_used") is True, "physical_dt_readonly_forensics_used must be True")
    for fkey in ("physical_device_tested", "physical_device_modified", "default_board_profile_qualified", "kernel_recompiled", "kernel_resigned", "private_key_read", "sensitive_identifiers_included"):
        require(flags.get(fkey) is False, f"flag {fkey} must be False")
    raw = json.dumps(contract, sort_keys=True)
    require(re.search(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", raw) is None, "MAC forbidden")
    require(("PRIVATE " + "KEY") not in raw and "serialno" not in raw.lower(), "secret/serialno forbidden")
    rmem = contract.get("dtb_fixes", {}).get("static_reserved_memory_reconciliation", {})
    require(rmem.get("before_static_count") == 19 and rmem.get("after_static_count") == 23 == rmem.get("physical_static_count"), "static rmem counts mismatch")
    return {"static_reserved_memory_after": 23}


def validate_completed_closure_receipt(record):
    require(type(record) is dict and record.get("schema") == SCHEMA and record.get("diagnostic_profile") == DIAGNOSTIC_PROFILE, "receipt schema/profile mismatch")
    for tkey in (
        "complete", "passed", "guest_executed", "public_inputs_unchanged", "module_signature_runtime_verified",
        "signed_autofs_live", "signed_pm8941_pwrkey_live", "early_supplier_modules_loaded",
        "synthetic_firmware_handoff_verified", "pon_pshold_warm_reset_bootloader_verified",
        "pon_pshold_warm_reset_recovery_verified", "autonomous_guest_off_verified", "dtb_static_rmem_and_spi_pin40_verified",
    ):
        require(record.get(tkey) is True, f"{tkey} must be True")
    require("error" not in record, "error forbidden on completed receipt")
    for fkey in FALSE_SCOPE_FLAGS:
        require(record.get(fkey) is False, f"scope-honesty flag {fkey} must be strictly False")
    require(is_exact_int(record.get("unsigned_module_errno")) and record["unsigned_module_errno"] == 129, "unsigned errno != 129")
    require(is_exact_int(record.get("duplicate_markers")) and record["duplicate_markers"] == 0, "duplicate markers != 0")
    exp_markers = [{"boot": b, "phase": p, "passed": True, "value": v} for b, p, v in expected_lifecycle_markers()]
    require(record.get("markers") == exp_markers, "complete 37-marker ledger required")
    guest = record.get("guest", {})
    require(guest.get("started") is True and guest.get("reaped") is True and guest.get("owned_group_empty") is True and guest.get("exit_code") == 0 and guest.get("ufs_enabled") is True and guest.get("disk_attached") is False, "guest ownership/exit invariants failed")
    qmp = record.get("qmp", {})
    require(qmp.get("quit_requested") is False, "host QMP quit must be False")
    qualify_qmp_cpu_inventory(qmp.get("cpus"))
    validate_pmic_io_qom_snapshots(qmp.get("pmic_io_snapshots"), qmp.get("events"))
    comp = record.get("serial_comparison", {})
    validate_dtb_and_lifecycle_serial_comparison(comp.get("pr61_baseline"), comp.get("current"))
    return True
