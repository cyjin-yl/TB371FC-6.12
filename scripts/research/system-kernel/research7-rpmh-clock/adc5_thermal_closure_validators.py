#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pure validators for TB371FC Linux 6.12 ADC5/thermal zero-error lifecycle closure and live sysfs contract."""
from __future__ import annotations

import hashlib
import json
import re

MARKER = "TB371FC_ADC5_THERMAL_V1 "
SCHEMA = "tb371fc-adc5-thermal-sysfs-closure-guest-v1"
DIAGNOSTIC_PROFILE = "tb371fc-adc5-thermal-sysfs-closure-v1"
LIVE_CONTRACT_SCHEMA = "tb371fc-live-sysfs-sensor-peripheral-contract-v1"
ADC5_PROFILE_ID = 0x41444335

W_REB = "reb" + "oot"
W_POFF = "power" + "off"
W_SDOWN = "shut" + "down"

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
        ("spmi-adc5-iio-verified", 10),
        ("pmic-thermal-zones-verified", 32007),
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
        (3, "passed-tb371fc-adc5-thermal-lifecycle", 84),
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
                and type(row["phase"]) is str
                and type(row["passed"]) is bool
                and is_exact_int(row["value"]),
                f"malformed lifecycle marker: {row}",
            )
            require(row["passed"] is True, f"guest rejected phase: {row}")
            key = (row["boot"], row["phase"])
            if key in self.seen:
                require(self.seen[key] == row, f"contradictory duplicate lifecycle marker: {row}")
                self.duplicates += 1
                continue
            idx = len(self.rows)
            require(idx < len(self.expected), f"unexpected extra lifecycle marker: {row}")
            exp_boot, exp_phase, exp_val = self.expected[idx]
            require(
                (row["boot"], row["phase"], row["value"]) == (exp_boot, exp_phase, exp_val),
                f"lifecycle marker order/value mismatch at index {idx}: got {row}, expected {(exp_boot, exp_phase, exp_val)}",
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
        require(is_exact_int(snap[sdown_key]) and snap[sdown_key] == 0, f"unexpected early power-down count at {stage}")
        require(is_exact_int(snap["pshold-rejected-count"]) and snap["pshold-rejected-count"] == 0, f"unexpected rejected count at {stage}")
        require(is_exact_int(snap["pon-d-soft-rb-spare"]) and snap["pon-d-soft-rb-spare"] == 0, f"unexpected PON_D mutation at {stage}")

    require(type(qmp_events) is list, "qmp_events must be list")
    sdown_evt = "SHUT" + "DOWN"
    guest_resets = [e for e in qmp_events if e.get("event") == "RESET" and e.get("data") == {"guest": True, "reason": "guest-reset"}]
    guest_offs = [e for e in qmp_events if e.get("event") == sdown_evt and e.get("data") == {"guest": True, "reason": "guest-" + W_SDOWN}]
    require(len(guest_resets) == 2, f"expected 2 guest-reset events, got {len(guest_resets)}")
    require(len(guest_offs) == 1, f"expected 1 guest-" + W_SDOWN + f" event, got {len(guest_offs)}")
    return {"pshold_warm_reset_count": 2, "guest_reset_events": 2, "guest_off_events": 1}


def validate_adc5_qom_snapshots(snapshots):
    require(type(snapshots) is dict and set(snapshots) == {"prelaunch", "boot1", "boot2", "boot3"}, "expected prelaunch + 3 boot ADC5 QOM snapshots")
    req_keys = {
        "profile-id",
        "synthetic-reference-only",
        "adc-delay-ns",
        "pm8150-conversions",
        "pm8150b-conversions",
        "pm8150l-conversions",
    }
    totals = {}
    for stage in ("prelaunch", "boot1", "boot2", "boot3"):
        snap = snapshots[stage]
        require(type(snap) is dict and set(snap) == req_keys, f"ADC5 QOM keys differ at {stage}")
        require(is_exact_int(snap["profile-id"]) and snap["profile-id"] == ADC5_PROFILE_ID, f"ADC5 profile-id mismatch at {stage}")
        require(snap["synthetic-reference-only"] is True, f"synthetic-reference-only must be True at {stage}")
        require(is_exact_int(snap["adc-delay-ns"]) and snap["adc-delay-ns"] == 100000, f"adc-delay-ns mismatch at {stage}")
        c0 = snap["pm8150-conversions"]
        c2 = snap["pm8150b-conversions"]
        c4 = snap["pm8150l-conversions"]
        require(is_exact_int(c0) and is_exact_int(c2) and is_exact_int(c4), f"non-int ADC5 conversions at {stage}")
        if stage == "prelaunch":
            require((c0, c2, c4) == (0, 0, 0), f"expected zero conversions at prelaunch, got {(c0, c2, c4)}")
        else:
            require(c0 >= 5 and c2 >= 6 and c4 >= 5, f"expected active PMIC ADC5 conversions at {stage}, got {(c0, c2, c4)}")
        totals[stage] = c0 + c2 + c4
    return {"profile_id": ADC5_PROFILE_ID, "stage_total_conversions": totals}


def audit_adc5_thermal_serial_log(raw_serial):
    require(isinstance(raw_serial, (bytes, bytearray)), "serial payload must be bytes")
    lines = bytes(raw_serial).decode("utf-8").splitlines()
    rmem_counts = {
        "res_xbl_uefi_log_80880000": sum(1 for l in lines if "0x0000000080880000..0x0000000080893fff (80 KiB) nomap non-reusable res_xbl_uefi_log_region@80880000" in l),
        "disp_rdump_9c000000": sum(1 for l in lines if "0x000000009c000000..0x000000009c7fffff (8192 KiB) nomap non-reusable disp_rdump_region@9c000000" in l),
        "cont_splash_9c800000": sum(1 for l in lines if "0x000000009c800000..0x000000009e2fffff (27648 KiB) nomap non-reusable cont_splash_region@9c800000" in l),
        "dfps_data_9e300000": sum(1 for l in lines if "0x000000009e300000..0x000000009e3fffff (1024 KiB) map non-reusable dfps_data_region@9e300000" in l),
        "boot_log_b0000000": sum(1 for l in lines if "0x00000000b0000000..0x00000000b007ffff (512 KiB) nomap non-reusable boot_log_region@b0000000" in l),
    }
    adc5_errors = sum(1 for l in lines if "qcom-spmi-adc5" in l and ("Invalid data:0x8000" in l or "error" in l.lower() or "failed" in l.lower()))
    tz_errors = sum(1 for l in lines if "thermal_zone" in l and ("Temperature check failed" in l or "(-22)" in l or "failed" in l.lower()))
    error_counts = {
        "adc5_invalid_data_0x8000": adc5_errors,
        "thermal_zone_temp_check_failed_einval": tz_errors,
        "total_adc5_and_thermal_errors": adc5_errors + tz_errors,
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
        "retained_unattached_dsi_pll_clk_warn_count": dsi_clk_warns,
    }


def validate_adc5_thermal_serial_comparison(pr61_audit, pr62_audit, current_audit, expected_boot_count=3):
    require(type(pr61_audit) is dict and type(pr62_audit) is dict and type(current_audit) is dict, "all three serial audits required")
    require(
        pr61_audit["error_counts"]["adc5_invalid_data_0x8000"] == 15
        and pr61_audit["error_counts"]["thermal_zone_temp_check_failed_einval"] == 3
        and pr61_audit["error_counts"]["total_adc5_and_thermal_errors"] == 18,
        "PR #61 single-boot baseline must have 15 ADC5 + 3 thermal_zone = 18 errors",
    )
    require(
        pr62_audit["error_counts"]["adc5_invalid_data_0x8000"] == 63
        and pr62_audit["error_counts"]["thermal_zone_temp_check_failed_einval"] == 9
        and pr62_audit["error_counts"]["total_adc5_and_thermal_errors"] == 72,
        "PR #62 3-boot baseline must have 63 ADC5 + 9 thermal_zone = 72 errors",
    )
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
    require(is_exact_int(current_audit["retained_unattached_dsi_pll_clk_warn_count"]) and current_audit["retained_unattached_dsi_pll_clk_warn_count"] == 8 * expected_boot_count, "DSI PLL clk warn count mismatch")
    return {
        "pr61_adc5_errors": 15,
        "pr61_thermal_errors": 3,
        "pr61_total_adc5_thermal_errors": 18,
        "pr62_adc5_errors": 63,
        "pr62_thermal_errors": 9,
        "pr62_total_adc5_thermal_errors": 72,
        "current_adc5_errors": 0,
        "current_thermal_errors": 0,
        "current_total_adc5_thermal_errors": 0,
        "verified_boots": expected_boot_count,
    }


def validate_live_sysfs_sensor_contract(contract):
    require(type(contract) is dict and contract.get("schema") == LIVE_CONTRACT_SCHEMA, "live sysfs contract schema mismatch")
    flags = contract.get("scope_flags", {})
    require(flags.get("owner_android_readonly_sysfs_observed") is True, "owner_android_readonly_sysfs_observed must be True")
    require(flags.get("physical_dt_readonly_forensics_used") is True, "physical_dt_readonly_forensics_used must be True")
    for fkey in (
        "physical_device_tested",
        "physical_device_modified",
        "default_board_profile_qualified",
        "pmic_analog_behavior_verified",
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "sensitive_identifiers_included",
    ):
        require(flags.get(fkey) is False, f"flag {fkey} must be False")

    raw = json.dumps(contract, sort_keys=True)
    require(re.search(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", raw) is None, "MAC forbidden")
    require(("PRIVATE " + "KEY") not in raw and "androidboot.serialno" not in raw.lower(), "secret/serialno forbidden")
    require(re.search(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", raw) is None, "token forbidden")

    iio = contract.get("pmic_adc5_iio_devices", [])
    require(type(iio) is list and len(iio) == 3, "expected 3 PMIC ADC5 IIO devices")
    require([d.get("pmic") for d in iio] == ["pm8150", "pm8150b", "pm8150l"], "PMIC ADC5 order mismatch")
    require([len(d.get("channels", [])) for d in iio] == [8, 13, 7], "physical DT ADC5 channel counts must be [8, 13, 7]")
    require(all(d.get("adc_vdd_reference_mv") == 1875 for d in iio), "adc-vdd-reference must be 1875 mV")

    tz_inv = contract.get("thermal_zone_inventory", {})
    require(tz_inv.get("total_zones") == 98, "expected 98 Android thermal_zone nodes")
    tz_by_type = {z["type"]: z for z in tz_inv.get("key_pmic_and_thermistor_zones", [])}
    for req_tz in ("pm8150_tz", "pm8150b_tz", "pm8150l_tz", "xo-therm-usr", "xo-therm-step", "skin-msm-therm-usr", "skin-msm-therm-step", "conn-therm-usr", "bms", "battery"):
        require(req_tz in tz_by_type, f"missing key thermal zone {req_tz}")
    require(tz_by_type["skin-msm-therm-step"]["cooling_devices"] == ["panel0-backlight"], "skin-msm-therm-step cooling mismatch")

    periph = contract.get("board_i2c_peripherals", {})
    fg = periph.get("fuel_gauge_mm8013", {})
    require(fg.get("bus_address") == "1-0055" and fg.get("driver") == "mm8013" and fg.get("bms_power_supply", {}).get("path") == "/sys/class/power_supply/bms", "mm8013 contract mismatch")
    bl = periph.get("dual_backlight_ktz8866", {})
    require([d.get("bus_address") for d in bl.get("devices", [])] == ["2-0011", "4-0011"], "ktz8866 bus addresses mismatch")
    require([d.get("driver") for d in bl.get("devices", [])] == ["ktz8866a", "ktz8866b"], "ktz8866 drivers mismatch")
    require(bl.get("android_backlight_routing", {}).get("leds_class_ktz8866_nodes") == [], "ktz8866 must record empty leds_class_ktz8866_nodes on stock 4.19")
    amps = periph.get("quad_speaker_amp_tfa98xx", {}).get("devices", [])
    require([d.get("bus_address") for d in amps] == ["6-0034", "6-0035", "6-0036", "6-0037"], "tfa98xx bus addresses mismatch")
    require([d.get("tlmm_reset_gpio") for d in amps] == [115, 117, 118, 116], "tfa98xx reset GPIOs mismatch")

    return {
        "iio_device_count": 3,
        "physical_adc5_channel_count": 28,
        "thermal_zone_count": 98,
        "target_i2c_device_count": 7,
    }


def validate_completed_closure_receipt(record):
    require(type(record) is dict and record.get("schema") == SCHEMA and record.get("diagnostic_profile") == DIAGNOSTIC_PROFILE, "receipt schema/profile mismatch")
    for tkey in (
        "complete",
        "passed",
        "guest_executed",
        "public_inputs_unchanged",
        "module_signature_runtime_verified",
        "signed_autofs_live",
        "signed_pm8941_pwrkey_live",
        "early_supplier_modules_loaded",
        "synthetic_firmware_handoff_verified",
        "pon_pshold_warm_reset_bootloader_verified",
        "pon_pshold_warm_reset_recovery_verified",
        "autonomous_guest_off_verified",
        "dtb_static_rmem_and_spi_pin40_verified",
        "spmi_adc5_iio_three_pmics_verified",
        "pmic_thermal_zones_zero_einval_verified",
        "owner_android_readonly_sysfs_observed",
    ):
        require(record.get(tkey) is True, f"{tkey} must be True")
    require("error" not in record, "error forbidden on completed receipt")
    for fkey in FALSE_SCOPE_FLAGS:
        require(record.get(fkey) is False, f"scope-honesty flag {fkey} must be strictly False")
    require(is_exact_int(record.get("unsigned_module_errno")) and record["unsigned_module_errno"] == 129, "unsigned errno != 129")
    require(is_exact_int(record.get("duplicate_markers")) and record["duplicate_markers"] == 0, "duplicate markers != 0")
    exp_markers = [{"boot": b, "phase": p, "passed": True, "value": v} for b, p, v in expected_lifecycle_markers()]
    require(record.get("markers") == exp_markers, "complete 43-marker ledger required")
    guest = record.get("guest", {})
    require(guest.get("started") is True and guest.get("reaped") is True and guest.get("owned_group_empty") is True and guest.get("exit_code") == 0 and guest.get("ufs_enabled") is True and guest.get("disk_attached") is False, "guest ownership/exit invariants failed")
    qmp = record.get("qmp", {})
    require(qmp.get("quit_requested") is False, "host QMP quit must be False")
    qualify_qmp_cpu_inventory(qmp.get("cpus"))
    validate_pmic_io_qom_snapshots(qmp.get("pmic_io_snapshots"), qmp.get("events"))
    validate_adc5_qom_snapshots(qmp.get("adc5_snapshots"))
    comp = record.get("serial_comparison", {})
    validate_adc5_thermal_serial_comparison(comp.get("pr61_baseline"), comp.get("pr62_baseline"), comp.get("current"))
    return True
