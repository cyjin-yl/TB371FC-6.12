#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute the 3-boot Linux 6.12 board-peripherals zero-ENXIO/ENODEV lifecycle closure."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import time

import board_peripherals_closure_validators as val

B = Path("/build-hwen-ssd-91bf")
ISOLATED_WORKSPACE = B / "gemini-linux612-r4-20261203"
R3_WORKSPACE = B / "gemini-linux612-r3-20261203"
R2_WORKSPACE = B / "gemini-linux612-r2-20261202"
OLD_HERE = B / "minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
PR61_SERIAL_PATH = B / "gemini-linux612-20261202/platform-suppliers-ref-02/serial.log"
PR62_SERIAL_PATH = R2_WORKSPACE / "pon-pshold-closure-run-13/serial.log"
PR63_SERIAL_PATH = R3_WORKSPACE / "adc5-thermal-closure-run-02/serial.log"
QEMU_PR116_BUNDLE = R3_WORKSPACE / "qemu-pr116-runtime01"
LIVE_CONTRACT_NAME = "tb371fc_live_board_peripherals_contract.json"
INITRD_BUILDER_NAME = "build_board_peripherals_lifecycle_initrd.py"
PMIC_IO_QOM_PATH = "/machine/spmi/io"
ADC5_QOM_PATH = "/machine/spmi/adc5"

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
    "adc5-reference=on",
    "pmic-io-reference=on",
    "pon-pshold-reference=on",
    "volume-up-handoff-reference=on",
    "geni-spi-reference=on",
    "nt36532-reference=on",
    "usb-reference=on",
    "psci-cpuidle-reference=on",
    "dsi-host-reference=on",
    "geni-i2c-enabled=on",
    "geni-i2c-native-se4=on",
    "mm8013-reference=on",
    "dio4480-reference=on",
    "ps5169-reference=on",
    "ktz8866-reference=on",
    "prng-virtual=on",
    "stm-legacy-devarch-reference=on",
    "sde-rsc-init-reference=off",
])

TB371FC_GLOBAL_OPTIONS = (
    "qcom-pdc.reference-version=0x20000",
    "qcom-sm8250-llcc.enabled-reference=on",
    "qcom-tcsr-mutex.boot-unlocked-reference=on",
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
    "dio4480-reference.firmware-powered=on",
    f"mm8013-reference.raw-samples={val.MM8013_RAW_SAMPLES}",
)

FIRMWARE_CAPTURE_SPECS = (
    ("cmd-db", 0x80860000, 0x20000),
    ("aop-msgram", 0x0C300000, 0x1000),
    ("smem", 0x80900000, 0x200000),
)


def group_members(group):
    out = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            raw = (p / "stat").read_text()
            if int(raw[raw.rfind(")") + 2 :].split()[2]) == group:
                out.append(int(p.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return sorted(out)


class QMPClient:
    def __init__(self, path, check_fn, record, deadline):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(0.05)
        self.check = check_fn
        self.record = record
        self.deadline = deadline
        self.buffer = b""
        self.sequence = 0
        self.closed_eof = False
        record.setdefault("events", [])
        record.setdefault("requests", [])
        record.setdefault("messages", [])
        try:
            while True:
                self.guard()
                try:
                    self.sock.connect(str(path))
                    break
                except (FileNotFoundError, ConnectionRefusedError, socket.timeout):
                    time.sleep(0.05)
            greeting = self.read_blocking()
            val.require("QMP" in greeting, "QMP greeting required")
            record["greeting"] = greeting
            self.call("qmp_capabilities")
        except BaseException:
            self.sock.close()
            raise

    def guard(self):
        self.check()
        val.require(time.monotonic() < self.deadline, "QMP deadline exceeded")

    def _record_msg(self, row):
        self.record["messages"].append(row)
        val.require(len(self.record["messages"]) <= 4096, "QMP message bound exceeded")
        if "event" in row:
            self.record["events"].append(row)

    def drain_events_nonblocking(self):
        if self.closed_eof:
            return
        while True:
            try:
                chunk = self.sock.recv(65536)
            except (socket.timeout, BlockingIOError):
                break
            except ConnectionResetError:
                self.closed_eof = True
                break
            if not chunk:
                self.closed_eof = True
                break
            self.buffer += chunk
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            row = json.loads(line)
            self._record_msg(row)

    def read_blocking(self):
        while b"\n" not in self.buffer:
            self.guard()
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                self.closed_eof = True
                raise EOFError("QMP EOF")
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        return json.loads(line)

    def call(self, name, arguments=None):
        self.guard()
        self.sequence += 1
        tag = f"board-periph-{self.sequence}"
        req = {"execute": name, "id": tag}
        if arguments is not None:
            req["arguments"] = arguments
        self.sock.sendall((json.dumps(req) + "\r\n").encode())
        self.record["requests"].append(req)
        while True:
            row = self.read_blocking()
            self._record_msg(row)
            if "event" in row:
                continue
            val.require(row.get("id") == tag and "error" not in row and "return" in row, f"QMP {name} failed: {row}")
            return row["return"]

    def qom_get(self, path, prop):
        return self.call("qom-get", {"path": path, "property": prop})

    def sample_pmic_io(self):
        sdown_prop = "pshold-" + val.W_SDOWN + "-count"
        props = (
            "profile-id",
            "pshold-connected",
            "pshold-level",
            "pshold-reset-count",
            sdown_prop,
            "pshold-rejected-count",
            "pon-a-soft-rb-spare",
            "pon-d-soft-rb-spare",
        )
        return {p: self.qom_get(PMIC_IO_QOM_PATH, p) for p in props}

    def sample_adc5(self):
        props = (
            "profile-id",
            "synthetic-reference-only",
            "adc-delay-ns",
            "pm8150-conversions",
            "pm8150b-conversions",
            "pm8150l-conversions",
        )
        return {p: self.qom_get(ADC5_QOM_PATH, p) for p in props}

    def sample_board_peripherals(self, inject_touch=False):
        mm = {
            "address": self.qom_get("/machine/mm8013", "address"),
            "realized": self.qom_get("/machine/mm8013", "realized"),
            "raw-samples": self.qom_get("/machine/mm8013", "raw-samples"),
            "se3_profile": self.qom_get("/machine/geni-i2c-se3", "profile"),
            "se3_bus_held": self.qom_get("/machine/geni-i2c-se3", "bus-held"),
            "se3_firmware_executed": self.qom_get("/machine/geni-i2c-se3", "firmware-executed"),
            "se3_tx_payload_bytes": self.qom_get("/machine/geni-i2c-se3", "tx-payload-bytes"),
            "se3_rx_payload_bytes": self.qom_get("/machine/geni-i2c-se3", "rx-payload-bytes"),
            "se3_dma_write_bytes": self.qom_get("/machine/geni-i2c-se3", "dma-write-bytes"),
            "se3_dma_read_bytes": self.qom_get("/machine/geni-i2c-se3", "dma-read-bytes"),
        }
        dio_props = (
            "address",
            "device-id",
            "firmware-powered",
            "enable-register",
            "select-register",
            "switch-status0",
            "switch-status1",
            "register-writes",
            "tx-bytes",
            "rx-bytes",
            "software-resets",
            "mic-slow-setting-valid",
            "analog-output-modeled",
            "analog-timing-modeled",
            "automatic-detection-modeled",
        )
        dio = {p: self.qom_get("/machine/dio4480", p) for p in dio_props}
        dio["se19_profile"] = self.qom_get("/machine/geni-i2c-se19", "profile")
        dio["se19_bus_held"] = self.qom_get("/machine/geni-i2c-se19", "bus-held")

        ps_props = (
            "address",
            "powered",
            "handoff-loaded",
            "i2c-ready",
            "analog-output-modeled",
            "register-writes",
            "tx-bytes",
            "rx-bytes",
        )
        ps = {p: self.qom_get("/machine/ps5169", p) for p in ps_props}
        ps["se9_profile"] = self.qom_get("/machine/geni-i2c-se9", "profile")
        ps["se9_bus_held"] = self.qom_get("/machine/geni-i2c-se9", "bus-held")

        ktz_props = (
            "address",
            "vin-present",
            "hwen-high",
            "i2c-ready",
            "latched-brightness-code",
            "brightness-lsb",
            "brightness-msb",
            "enable-register",
            "backlight-enable-bit",
            "sink-enable-mask",
            "register-writes",
            "tx-bytes",
            "rx-bytes",
            "software-resets",
            "analog-output-modeled",
        )
        ktz_se5 = {p: self.qom_get("/machine/ktz8866-se5", p) for p in ktz_props}
        ktz_se11 = {p: self.qom_get("/machine/ktz8866-se11", p) for p in ktz_props}

        nvt = {
            "width": self.qom_get("/machine/nt36532", "width"),
            "height": self.qom_get("/machine/nt36532", "height"),
            "firmware-executed": self.qom_get("/machine/nt36532", "firmware-executed"),
            "reset-held": self.qom_get("/machine/nt36532", "reset-held"),
            "spi14_cs_active": self.qom_get("/machine/geni-spi-se14", "cs-active"),
            "spi14_command_active": self.qom_get("/machine/geni-spi-se14", "command-active"),
        }
        if not inject_touch:
            nvt["report-pending"] = self.qom_get("/machine/nt36532", "report-pending")
        else:
            nvt["report_pending_before_host_touch"] = self.qom_get("/machine/nt36532", "report-pending")
            self.call("input-send-event", {
                "events": [
                    {"type": "abs", "data": {"axis": "x", "value": 16384}},
                    {"type": "abs", "data": {"axis": "y", "value": 16384}},
                    {"type": "btn", "data": {"down": True, "button": "left"}},
                ],
            })
            nvt["report_pending_after_host_touch"] = self.qom_get("/machine/nt36532", "report-pending")

        return {
            "mm8013": mm,
            "dio4480": dio,
            "ps5169": ps,
            "ktz8866_se5": ktz_se5,
            "ktz8866_se11": ktz_se11,
            "nt36532": nvt,
        }

    def close(self):
        self.sock.close()


def run(args):
    val.require(
        args.work.is_absolute()
        and args.work.parent == ISOLATED_WORKSPACE
        and args.work.name.startswith("board-peripherals-closure-run-")
        and not os.path.lexists(args.work),
        "fresh isolated run directory required under gemini-linux612-r4-20261203",
    )
    val.require(args.initrd_result.is_absolute() and args.initrd_result.parent.parent == ISOLATED_WORKSPACE, "isolated initrd-result.json required")
    val.require(60 <= args.timeout <= 900, "bounded timeout required")

    contract_path = Path(__file__).with_name(LIVE_CONTRACT_NAME)
    initrd_builder_path = Path(__file__).with_name(INITRD_BUILDER_NAME)
    ib_spec = importlib.util.spec_from_file_location("periph_ib_mod", initrd_builder_path)
    ib = importlib.util.module_from_spec(ib_spec)
    ib_spec.loader.exec_module(ib)

    sys.path.insert(0, str(OLD_HERE))
    spec = importlib.util.spec_from_file_location("periph_guest_inputs", OLD_HERE / "build_fresh_minimal_initrd.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    v2 = m.load(OLD_HERE / "build_native_display_fresh_hwen_media_v2.py", m.V2_SHA, "periph_guest_runner")

    os.umask(0o077)
    args.work.mkdir(mode=0o700)
    ephemeral_dir = args.work / "ephemeral-pmemsave"
    ephemeral_dir.mkdir(mode=0o700)

    record = {
        "schema": val.SCHEMA,
        "diagnostic_profile": val.DIAGNOSTIC_PROFILE,
        "complete": False,
        "passed": False,
        "started_utc": v2.utc(),
        "machine": "tb371fc",
        "commands": [],
        "qmp": {
            "quit_requested": False,
            "pmic_io_snapshots": {},
            "adc5_snapshots": {},
            "board_peripherals_snapshots": {},
        },
        "synthetic_firmware_handoff_verified": False,
        "pon_pshold_warm_reset_bootloader_verified": False,
        "pon_pshold_warm_reset_recovery_verified": False,
        "autonomous_guest_off_verified": False,
        "dtb_static_rmem_and_spi_pin40_verified": False,
        "spmi_adc5_iio_three_pmics_verified": False,
        "pmic_thermal_zones_zero_einval_verified": False,
        "typec_mux_fsa4480_zero_enodev_verified": False,
        "fuel_gauge_mm8013_zero_enxio_and_smbus_words_verified": False,
        "dual_ktz8866_backlight_sysfs_and_qom_verified": False,
        "spi_nt36532_trim_sram_and_input_verified": False,
        "owner_android_readonly_sysfs_observed": True,
    }
    for flag in val.FALSE_SCOPE_FLAGS:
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
    ledger = val.LifecycleMarkerLedger()
    stdout = args.work / "serial.log"
    stderr = args.work / "001-guest-qemu.stderr"

    def track(path, wanted=None):
        raw, entry = m.read_payload(path, wanted)
        val.require(str(path) not in tracked or tracked[str(path)] == entry, "tracked input mutated: " + str(path))
        tracked[str(path)] = entry
        return raw

    try:
        record["recipe"] = m.pid(track(Path(__file__)))
        contract_raw = track(contract_path)
        contract_summary = val.validate_live_board_peripherals_contract(json.loads(contract_raw))
        record["live_peripherals_contract"] = {"path": str(contract_path), **m.pid(contract_raw), "summary": contract_summary}

        pr61_audit = val.audit_board_peripherals_serial_log(track(PR61_SERIAL_PATH))
        pr62_audit = val.audit_board_peripherals_serial_log(track(PR62_SERIAL_PATH))
        pr63_audit = val.audit_board_peripherals_serial_log(track(PR63_SERIAL_PATH))

        dt_rec = json.loads(track(ib.DERIVED_DTB_RESULT, ib.DERIVED_DTB_RESULT_SHA))
        dtb_path = Path(dt_rec["dtb"]["path"])
        track(dtb_path, ib.DERIVED_DTB_ID)
        record["derived_dtb"] = {"path": str(dtb_path), **ib.DERIVED_DTB_ID}

        initrd_rec = json.loads(track(args.initrd_result))
        ib.validate_completed_initrd_receipt(initrd_rec, initrd_rec["recipe"]["sha256"])
        initrd_path = Path(initrd_rec["archive"]["path"])
        track(initrd_path, initrd_rec["archive"]["compressed"])
        record["lifecycle_initrd"] = {"path": str(initrd_path), **initrd_rec["archive"]["compressed"]}

        anchor = json.loads(track(ib.OLD_MINIMAL, ib.OLD_MINIMAL_ID))
        candidate = v2.load_fresh_candidate(
            argparse.Namespace(kernel_work=m.KERNEL, fresh_producer_sha256=m.PRODUCER_SHA),
            lambda p, w=None: m.pid(track(p, w)),
        )
        k_info, k_contract = ib.qualify_sealed_kernel02(candidate, v2, anchor)
        record["sealed_kernel_qualification"] = k_contract

        image_path = m.KERNEL / "artifacts/Image"
        track(image_path, k_info["artifacts"]["Image"])

        qmanifest_raw = track(QEMU_PR116_BUNDLE / "runtime-manifest001.json")
        qmanifest = json.loads(qmanifest_raw)
        val.require(qmanifest.get("schema") == "tb371fc-qemu-pr116-portable-elf-runtime-v1", "PR #116 runtime manifest mismatch")
        val.require(qmanifest.get("upstream_qemu_merge_commit") == "387660e932c3582246f0e16039c60c73a745caea", "PR #116 merge commit mismatch")
        for row in qmanifest["members"]:
            mpath = QEMU_PR116_BUNDLE / row["member"]
            track(mpath, {"bytes": row["bytes"], "sha256": row["sha256"]})
        record["qemu_runtime"] = {
            "bundle": str(QEMU_PR116_BUNDLE),
            "manifest": m.pid(qmanifest_raw),
            "binary_sha256": qmanifest["binary_sha256"],
            "upstream_merge_commit": qmanifest["upstream_qemu_merge_commit"],
            "upstream_tree": qmanifest["upstream_qemu_tree"],
            "upstream_pr": 116,
        }

        sock = args.work / "qmp.sock"
        prefix = [
            str(QEMU_PR116_BUNDLE / "runtime-libs001/ld-linux-x86-64.so.2"),
            "--inhibit-cache",
            "--library-path",
            str(QEMU_PR116_BUNDLE / "runtime-libs001"),
            str(QEMU_PR116_BUNDLE / "qemu-system-aarch64"),
        ]
        machine_args = ["-M", TB371FC_MACHINE_OPTIONS]
        for gopt in TB371FC_GLOBAL_OPTIONS:
            machine_args.extend(["-global", gopt])
        cmdline = [
            "earlycon=qcom_geni,0xa90000",
            "console=ttyMSM0,115200n8",
            "clk_ignore_unused",
            "clocksource.arm_arch_timer.evtstrm=0",
            "cpuidle.off=1",
            "rdinit=/init",
            "module.sig_enforce=1",
            "rd.tb371fc.board-peripherals=tb371fc",
            val.W_REB + "=w",
            "printk.devkmsg=on",
            "loglevel=7",
            "panic=-1",
            "nokaslr",
        ]
        argv = (
            prefix
            + machine_args
            + [
                "-accel", "tcg,thread=multi",
                "-m", "8192",
                "-smp", "8",
                "-display", "none",
                "-monitor", "none",
                "-serial", "stdio",
                "-nic", "none",
                "-kernel", str(image_path),
                "-initrd", str(initrd_path),
                "-dtb", str(dtb_path),
                "-append", " ".join(cmdline),
                "-S",
                "-qmp", f"unix:{sock},server=on,wait=off",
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

        class Coordinator:
            def __init__(self):
                self.qmp = None
                self.offset = 0
                self.deadline = None
                self.sampled_boots = set()

            def bounded_check(self):
                runner.base_check()
                val.require(self.deadline is None or time.monotonic() < self.deadline, "guest deadline exceeded")

            def drain_serial(self):
                if not stdout.exists():
                    return
                with stdout.open("rb") as log:
                    log.seek(self.offset)
                    chunk = log.read(65536)
                    self.offset += len(chunk)
                if chunk:
                    ledger.feed(chunk)
                    record["markers"] = ledger.rows
                    record["duplicate_markers"] = ledger.duplicates

            def tick(self):
                if not record["commands"] or record["commands"][-1]["name"] != "guest-qemu":
                    return
                cmd = record["commands"][-1]
                if cmd.get("child_started") is not True:
                    return
                pid = cmd["pid"]
                proc = Path("/proc") / str(pid)
                self.bounded_check()

                if self.qmp is None:
                    val.require(proc.exists(), "QEMU exited before QMP attach")
                    record["guest"].update(started=True, pid=pid, started_utc=cmd["started_utc"])
                    self.deadline = time.monotonic() + args.timeout
                    self.qmp = QMPClient(sock, self.bounded_check, record["qmp"], min(self.deadline, time.monotonic() + 25))
                    before = self.qmp.call("query-status")
                    cpus = self.qmp.call("query-cpus-fast")
                    record["qmp"]["initial_status"] = before
                    record["qmp"]["cpus"] = cpus
                    record["qmp"]["cpu_inventory_contract"] = val.qualify_qmp_cpu_inventory(cpus)

                    measurements = []
                    for rname, raddr, rbytes in FIRMWARE_CAPTURE_SPECS:
                        cap_path = ephemeral_dir / f"pmemsave-{rname}.bin"
                        self.qmp.call("pmemsave", {"val": raddr, "size": rbytes, "filename": str(cap_path)})
                        cap_bytes = cap_path.read_bytes()
                        val.require(len(cap_bytes) == rbytes, "pmemsave length mismatch: " + rname)
                        measurements.append({
                            "name": rname,
                            "address": raddr,
                            "address_hex": f"0x{raddr:08x}",
                            "bytes": len(cap_bytes),
                            "sha256": hashlib.sha256(cap_bytes).hexdigest(),
                        })
                    after_cap = self.qmp.call("query-status")
                    val.require(before.get("running") is False and after_cap.get("running") is False, "VM must remain paused during pmemsave")
                    record["qmp"]["status_after_firmware_capture"] = after_cap
                    record["paused_firmware_measurements"] = measurements
                    record["synthetic_firmware_handoff_verified"] = True
                    record["qmp"]["pmic_io_snapshots"]["prelaunch"] = self.qmp.sample_pmic_io()
                    record["qmp"]["adc5_snapshots"]["prelaunch"] = self.qmp.sample_adc5()
                    record["qmp"]["board_peripherals_snapshots"]["prelaunch"] = self.qmp.sample_board_peripherals(inject_touch=False)
                    self.qmp.deadline = self.deadline
                    self.qmp.call("cont")
                    return

                self.qmp.drain_events_nonblocking()
                old_len = len(ledger.rows)
                self.drain_serial()
                if len(ledger.rows) != old_len:
                    for row in ledger.rows[old_len:]:
                        bnum = row["boot"]
                        if row["phase"] == "pon-spare-observed" and bnum in (1, 2, 3) and bnum not in self.sampled_boots and not self.qmp.closed_eof and proc.exists():
                            try:
                                record["qmp"]["pmic_io_snapshots"][f"boot{bnum}"] = self.qmp.sample_pmic_io()
                                record["qmp"]["adc5_snapshots"][f"boot{bnum}"] = self.qmp.sample_adc5()
                                record["qmp"]["board_peripherals_snapshots"][f"boot{bnum}"] = self.qmp.sample_board_peripherals(inject_touch=True)
                                self.sampled_boots.add(bnum)
                            except EOFError:
                                pass
                    runner.checkpoint()

        coordinator = Coordinator()
        runner.coordinator = coordinator
        try:
            runner.run("guest-qemu", argv, timeout=args.timeout + 20, stdout_path=stdout, read_output=False, output_limit=64 * 1024 ** 2)
        finally:
            runner.coordinator = None
            if coordinator.qmp is not None:
                coordinator.qmp.drain_events_nonblocking()
                coordinator.qmp.close()
            coordinator.drain_serial()
            cmd = record["commands"][-1]
            record["guest"].update(
                reaped=cmd.get("child_reaped", False),
                exit_code=cmd.get("exit_code"),
                finished_utc=cmd.get("finished_utc"),
                owned_group_empty=not group_members(cmd["pid"]) if cmd.get("pid") else True,
            )

        val.require(record["guest"]["reaped"] is True and record["guest"]["exit_code"] == 0 and record["guest"]["owned_group_empty"] is True, "QEMU exit/reap failed")
        val.require(ledger.complete, f"incomplete lifecycle ledger ({len(ledger.rows)}/55)")
        record["qmp"]["pmic_io_summary"] = val.validate_pmic_io_qom_snapshots(record["qmp"]["pmic_io_snapshots"], record["qmp"]["events"])
        record["qmp"]["adc5_summary"] = val.validate_adc5_qom_snapshots(record["qmp"]["adc5_snapshots"])
        record["qmp"]["board_peripherals_summary"] = val.validate_board_peripherals_qom_snapshots(record["qmp"]["board_peripherals_snapshots"])

        current_audit = val.audit_board_peripherals_serial_log(stdout.read_bytes())
        serial_cmp = val.validate_board_peripherals_serial_comparison(pr61_audit, pr62_audit, pr63_audit, current_audit)
        record["serial_comparison"] = {
            "pr61_baseline": pr61_audit,
            "pr62_baseline": pr62_audit,
            "pr63_baseline": pr63_audit,
            "current": current_audit,
            "summary": serial_cmp,
        }

        val.require(ib.qualify_sealed_kernel02(candidate, v2, anchor) == (k_info, k_contract), "sealed kernel02 mutated during run")
        for name, old in tracked.items():
            runner.check()
            _, now = m.read_payload(Path(name), old["identity"])
            val.require(now == old, "tracked input mutated: " + name)

        record.update(
            complete=True,
            passed=True,
            guest_executed=True,
            public_inputs_unchanged=True,
            module_signature_runtime_verified=True,
            unsigned_module_errno=129,
            signed_autofs_live=True,
            signed_pm8941_pwrkey_live=True,
            signed_tb371fc_ktz8866_live=True,
            signed_nt36523_ts_live=True,
            early_supplier_modules_loaded=True,
            pon_pshold_warm_reset_bootloader_verified=True,
            pon_pshold_warm_reset_recovery_verified=True,
            autonomous_guest_off_verified=True,
            dtb_static_rmem_and_spi_pin40_verified=True,
            spmi_adc5_iio_three_pmics_verified=True,
            pmic_thermal_zones_zero_einval_verified=True,
            typec_mux_fsa4480_zero_enodev_verified=True,
            fuel_gauge_mm8013_zero_enxio_and_smbus_words_verified=True,
            dual_ktz8866_backlight_sysfs_and_qom_verified=True,
            spi_nt36532_trim_sram_and_input_verified=True,
            public_inputs=tracked,
        )
        val.validate_completed_closure_receipt(record)
    except BaseException as exc:
        record["error"] = repr(exc)
        raise
    finally:
        record["markers"] = ledger.rows
        record["duplicate_markers"] = ledger.duplicates
        for label, fpath in (("serial", stdout), ("stderr", stderr)):
            if fpath.exists():
                record[label] = {"path": str(fpath), **v2.identity(fpath)}
        record["finished_utc"] = v2.utc()
        runner.close()
        runner.checkpoint()
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument(
        "--initrd-result",
        type=Path,
        default=ISOLATED_WORKSPACE / "board-peripherals-initrd-03/initrd-result.json",
    )
    parser.add_argument("--timeout", type=int, default=420)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
