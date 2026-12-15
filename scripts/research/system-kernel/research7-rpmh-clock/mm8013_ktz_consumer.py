#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build/run the narrow MM8013 unknown-sample + shared-HWEN KTZ consumer.

All generated inputs, logs and receipts go to a new directory outside this
repository. Historical Round 17 artifacts are read-only inputs, never new
acceptance evidence. QEMU execution requires its canonical model-only guard.
"""
from __future__ import annotations

import argparse
import csv
import contextlib
import gzip
import hashlib
import importlib.util
import json
import lzma
import os
import posixpath
from pathlib import Path
import re
import resource
import shutil
import stat
import struct
import subprocess
import sys
import zlib
from types import ModuleType

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
EVIDENCE = REPO / "docs/research/2026-12-09/evidence"
PROFILE = "mm8013-ktz-v1"
MODEL = "Lenovo TB371FC MM8013 KTZ8866 QEMU consumer v1"
DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-qemu-6.12.dts"
COMPONENT_PROFILE = "mm8013-ktz-component-v1"
COMPONENT_MODEL = "Lenovo TB371FC MM8013 KTZ8866 QEMU component control v1"
COMPONENT_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-component-qemu-6.12.dts"
PDC_PROFILE = "mm8013-ktz-pdc-legacy-v1"
PDC_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC legacy QEMU consumer v1"
PDC_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-qemu-6.12.dts"
PDC_NODE = "/soc@0/interrupt-controller@b220000"
PDC_OLD_NODE = "/soc@0/interrupt-controller@90000000"
PDC_SHIM_NODE = "/reserved-memory/qemu-pdc-shim@90000000"
PDC_MARKER = "TB371FC_PDC_LEGACY_V1 "
PDC_REFERENCE_VERSION = 0x20000
PDC_TRACE_MAX_BYTES = 64 * 1024 * 1024
LLCC_PROFILE = "mm8013-ktz-pdc-llcc-v1"
LLCC_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC QEMU consumer v1"
LLCC_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-qemu-6.12.dts"
LLCC_NODE = "/soc@0/system-cache-controller@9200000"
LLCC_MARKER = "TB371FC_LLCC_REFERENCE_V1 "
LLCC_SOURCE_SHA = "e7207a9dc7d2c545a4ebfc9e2987ab0a4b4b00fa48a613f00b06fe43c66aa2c3"
ADC5_PROFILE = "mm8013-ktz-pdc-llcc-adc5-events-v1"
ADC5_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC ADC5 events QEMU consumer v1"
ADC5_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-qemu-6.12.dts"
ADC5_NODE = "/soc@0/spmi@c440000/pmic@0/adc@3100"
ADC5_MARKER = "TB371FC_ADC5_EVENTS_V1 "
ADC5_HWIRQ = 0x03100012
ADC5_SOURCE_SHA = "213b1985ddf16b89bf2eb968f9e7f7ccdcfe32f834f6d3c50356cb0ddec82281"
ADC5_GIC_TRACE = ("gicv3_icc_ctlr_write", "gicv3_icc_iar1_read",
                  "gicv3_icc_eoir_write", "gicv3_icc_dir_write")
ADC5_MULTI_PROFILE = "mm8013-ktz-pdc-llcc-adc5-multi-events-v1"
ADC5_MULTI_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC ADC5 multi events QEMU consumer v1"
ADC5_MULTI_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-multi-qemu-6.12.dts"
ADC5_MULTI_MARKER = "TB371FC_ADC5_MULTI_EVENTS_V1 "
# Fixed QEMU reference mapping, not a physical APID measurement. The child
# hwirq packs SID/peripheral/bit/APID; the shared parent INTID513 is distinct.
ADC5_MULTI_ENDPOINTS = ((0, 18, 0x03100012), (2, 16, 0x23100010), (4, 19, 0x43100013))
ADC5_MULTI_SEQUENCE = ((0, 0), (0, 1), (2, 0), (2, 1), (4, 0), (4, 1))
ADC5_28_PROFILE = "mm8013-ktz-pdc-llcc-adc5-28-multi-events-v1"
ADC5_28_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC ADC5 28 channels multi events QEMU consumer v1"
ADC5_28_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-multi-qemu-6.12.dts"
ADC5_28_MARKER = "TB371FC_ADC5_28_INVENTORY_V1 "
ADC5_28_REVISION_COUNTS = {0: 3, 2: 4, 4: 3}
# Fixed Linux v6.12.114 adc5_chans_pmic type and the explicit DT label.
# These are metadata names, not a request to read the other processed inputs.
ADC5_28_CHANNELS = (
    (0, 0x00, "voltage", "ref_gnd"), (0, 0x01, "voltage", "vref_1p25"),
    (0, 0x06, "temp", "die_temp"), (0, 0x4c, "temp", "xo_therm"),
    (0, 0x4d, "temp", "skin_therm"), (0, 0x4e, "temp", "pa_therm1"),
    (0, 0x83, "voltage", "vph_pwr"), (0, 0x85, "voltage", "vcoin"),
    (2, 0x00, "voltage", "ref_gnd"), (2, 0x01, "voltage", "vref_1p25"),
    (2, 0x06, "temp", "die_temp"), (2, 0x07, "voltage", "usb_in_i_uv"),
    (2, 0x08, "voltage", "usb_in_v_div_16"), (2, 0x09, "temp", "chg_temp"),
    (2, 0x0e, "temp", "smb1390_therm"), (2, 0x1e, "voltage", "chg_mid"),
    (2, 0x4b, "temp", "bat_id"), (2, 0x4e, "temp", "smb1355_therm"),
    (2, 0x4f, "temp", "conn_therm"), (2, 0x83, "voltage", "vph_pwr"),
    (2, 0x99, "voltage", "chg_sbux"), (4, 0x00, "voltage", "ref_gnd"),
    (4, 0x01, "voltage", "vref_1p25"), (4, 0x06, "temp", "die_temp"),
    (4, 0x4d, "temp", "camera_flash_therm"), (4, 0x4e, "temp", "skin_msm_therm"),
    (4, 0x4f, "temp", "pa_therm2"), (4, 0x83, "voltage", "vph_pwr"),
)
TSENS_PROFILE = "mm8013-ktz-pdc-llcc-adc5-28-tsens-reference-v1"
TSENS_MODEL = "Lenovo TB371FC MM8013 KTZ8866 PDC LLCC ADC5 28 channels TSENS synthetic reference QEMU consumer v1"
TSENS_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-tsens-qemu-6.12.dts"
TSENS_MARKER = "TB371FC_TSENS_REFERENCE_V1 "
# QEMU #151, 90e2f954530433caed9be0fe62a10ad850104d45. A new ELF with
# this VERSION implementation is required; the historical 032c ELF lacks it.
TSENS_MODEL_SOURCE_SHA = "024206f26d5e49c17742e67086081d66b3054a71b3fea46d6655d9a9520b58f6"
TSENS_DRIVER_SOURCE_SHA = "c69db793d439d22959a3247c5956155ebfe9137a30d6feb4c490cffb0d77a161"
TSENS_CONFIG_KEYS = {"provenance", "version_word", "temperature_millicelsius", "boot_enable_mask"}
TSENS_CHOSEN = {
    "provenance": "tb371fc,qemu-tsens-reference-provenance",
    "version_word": "tb371fc,qemu-tsens-reference-version",
    "temperature_millicelsius": "tb371fc,qemu-tsens-reference-temperature-millicelsius",
    "boot_enable_mask": "tb371fc,qemu-tsens-reference-boot-enable-mask",
}
TSENS_CONTROLLERS = ((0x0c263000, 0x0c222000, 16, 506, 508),
                     (0x0c265000, 0x0c223000, 9, 507, 509))
# Fixed 6.12.114 DT provider/channel mapping, not measured sensor placement.
TSENS_ZONES = (
    (0, 0, "aoss0-thermal"), (0, 1, "cpu0-thermal"), (0, 2, "cpu1-thermal"),
    (0, 3, "cpu2-thermal"), (0, 4, "cpu3-thermal"), (0, 5, "cluster0-thermal"),
    (0, 6, "cluster1-thermal"), (0, 7, "cpu4-top-thermal"), (0, 8, "cpu5-top-thermal"),
    (0, 9, "cpu6-top-thermal"), (0, 10, "cpu7-top-thermal"),
    (0, 11, "cpu4-bottom-thermal"), (0, 12, "cpu5-bottom-thermal"),
    (0, 13, "cpu6-bottom-thermal"), (0, 14, "cpu7-bottom-thermal"),
    (0, 15, "gpu-top-thermal"), (1, 0, "aoss1-thermal"), (1, 1, "wlan-thermal"),
    (1, 2, "video-thermal"), (1, 3, "mem-thermal"), (1, 4, "q6-hvx-thermal"),
    (1, 5, "camera-thermal"), (1, 6, "compute-thermal"), (1, 7, "npu-thermal"),
    (1, 8, "gpu-bottom-thermal"),
)

CPUFREQ_PROFILE = "mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-reference-v1"
CPUFREQ_MODEL = "Lenovo TB371FC ADC28 TSENS CPUFreq SO01 and L3 DF01 synthetic reference QEMU consumer v1"
CPUFREQ_DTS = "sm8250-lenovo-tb371fc-mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-qemu-6.12.dts"
CPUFREQ_MARKER = "TB371FC_CPUFREQ_REFERENCE_V1 "
CPUFREQ_RELEASE = "6.12.114-tb371fc-icc1"
CPUFREQ_MODEL_SOURCE_SHA = "c428fd2085e128915290610d8ce48423066f9e40bf6f364909e029c07d7471ea"
CPUFREQ_L3_MODEL_SOURCE_SHA = "ce529e9ce637958039c7072512628b1ccd757a5b7aaf80ac59a04edb398d21fe"
CPUFREQ_DRIVER_SOURCE_SHA = "10cd5ed4531401700772c7056f8aa095d70621db5c8d70c1953daf3513f7b122"
CPUFREQ_L3_DRIVER_SOURCE_SHA = "9c03f32618d72661098a013cac0714afefe7b2ffb73232f13ec3313e9d9781d0"
CPUFREQ_NODE = "/soc@0/cpufreq@18591000"
CPUFREQ_L3_NODE = "/soc@0/interconnect@18590000"
CPUFREQ_GEM_NODE = "/soc@0/interconnect@9100000"
CPUFREQ_MC_NODE = "/soc@0/interconnect@163d000"
CPUFREQ_CPUS = (0, 4, 7)
CPUFREQ_MASKS = (0x0f, 0x70, 0x80)
CPUFREQ_LVALS = ((21, 27, 32, 36), (37, 43, 49, 55), (44, 50, 56, 62))
CPUFREQ_KHZ = tuple(tuple(lval * 19200 for lval in domain) for domain in CPUFREQ_LVALS)
CPUFREQ_PEAKS = (
    ((800000, 9600000), (800000, 16588800), (800000, 16588800), (800000, 19660800)),
    ((1804000, 19660800), (2188000, 23347200), (2188000, 26419200), (3072000, 26419200)),
    ((2188000, 19660800), (2188000, 26419200), (3072000, 26419200), (3072000, 29491200)),
)
CPUFREQ_SEQUENCE = ((0, 3), (0, 0), (1, 3), (1, 0), (2, 3), (2, 0))
CPUFREQ_CHOSEN = {
    "tb371fc,qemu-cpufreq-reference-provenance": b"synthetic\0",
    "tb371fc,qemu-cpufreq-reference-lut-identity": struct.pack(">I", 0x534f3031),
    "tb371fc,qemu-cpufreq-reference-dcvs-control": struct.pack(">I", 0),
    "tb371fc,qemu-cpufreq-reference-xo-hz": struct.pack(">I", 19200000),
    "tb371fc,qemu-cpufreq-reference-l3-lut-identity": struct.pack(">I", 0x44463031),
}
CPUFREQ_MODULES = (
    "aux-bridge.ko", "ctn730-wlc.ko", "drm.ko", "drm_display_helper.ko",
    "drm_kms_helper.ko", "drm_panel_orientation_quirks.ko", "gt9772.ko", "hi1339.ko",
    "nt36523_ts.ko", "panel-novatek-nt36523.ko", "ps5169.ko", "s5k4h7.ko",
    "snd-soc-tfa98xx.ko", "tb371fc-ktz8866.ko", "v4l2-cci.ko",
)
USB_MODULE_PROFILE = "usb21-v1"
USB_EXTRA_MODULES = (
    "aux-hpd-bridge.ko", "phy-qcom-qmp-combo.ko", "phy-qcom-snps-femto-v2.ko",
    "qcom_pmic_tcpm.ko", "qcom_usb_vbus-regulator.ko", "tcpm.ko",
)
USB_MODULES = CPUFREQ_MODULES + USB_EXTRA_MODULES

# Explicit input audit only. This cohort is not admitted by USB build/run.
QCE_HASH_MODULE_PROFILE = "usb-qce-hash22-v1"
QCE_HASH_MODULES = USB_MODULES + ("qcrypto.ko",)
BWMON_MODULE_PROFILE = "usb-qce-hash-bwmon23-v1"
BWMON_MODULES = QCE_HASH_MODULES + ("icc-bwmon.ko",)
MSM_MODULE_PROFILE = "usb-qce-hash-bwmon-msm28-v1"
MSM_EXTRA_MODULES = ("msm.ko", "mdt_loader.ko", "drm_exec.ko",
                     "gpu-sched.ko", "drm_dp_aux_bus.ko")
MSM_MODULES = BWMON_MODULES + MSM_EXTRA_MODULES
MSM_CONFIG = {"CONFIG_DRM": "m", "CONFIG_DRM_MSM": "m",
              "CONFIG_DRM_MSM_MDSS": "y", "CONFIG_DRM_MSM_DPU": "y"}

# One explicit observational kernel input, distinct from every default cohort.
# These identities bind producer declarations; public bundles do not contain
# the producer's source tree or complete source-only operation receipts.
L3_ICC_DIAGNOSTIC_PROFILE = "icc-l3-floor-observation-v1"
L3_ICC_DIAGNOSTIC_SOURCES = {
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 111785, "sha256":
        "8828e04240bd7707371445579f48b3dfffb2cb11af315e4cc1ad66ba8f1b4411", "mode": "0644"},
    "scripts/research/build/icc_kernel_bundle.json": {
        "bytes": 40118, "sha256":
        "cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499", "mode": "0644"},
    "mainline-port/backports/linux-6.12/icc-bundle/0007-interconnect-observe-l3-init-floor.patch": {
        "bytes": 2992, "sha256":
        "82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c", "mode": "0644"},
}
# An alternative operation-44 input contract. These are declarations in the
# public manifest, not source bytes or private operation receipts read here.
L3_ICC_MEMORY_SNAPSHOT_PROFILE = "icc-l3-floor-memory-snapshot-v1"
L3_ICC_MEMORY_SNAPSHOT_SOURCES = {
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 118640, "sha256":
        "65daa9da6b14b3d360a5e99a7b1df3d3eeb280dcf92d20f7c7c8d176ceb48179", "mode": "0644"},
    "scripts/research/build/icc_kernel_bundle.json": {
        "bytes": 40118, "sha256":
        "cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499", "mode": "0644"},
    "mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch": {
        "bytes": 7754, "sha256":
        "a5e309a7481996eb0e7d63527b6eee812c55c07d952bec573be050520df1e973", "mode": "0644"},
}
# Explicit input-only Venus extension of MSM28. No runtime/header path admits it.
VENUS_CORE_MODULE_PROFILE = "usb-qce-hash-bwmon-msm-venus-core-v1"
VENUS_CORE_ROOT = "kernel/drivers/media/platform/qcom/venus/venus-core.ko"
VENUS_CORE_PRODUCER_SOURCES = {
    **L3_ICC_MEMORY_SNAPSHOT_SOURCES,
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 146426, "sha256":
        "ea896d251f78f63d15c5d0b9bec797e2d27ebb03cd1fe419bfb5bc58263d091f", "mode": "0644"},
    "mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch": {
        "bytes": 7937, "sha256":
        "2a1610734b905e5392bbc272d0490c87fb8f632869b708a41bad8e52eab09707", "mode": "0644"},
}
# This second complete source group admits only the independent tracing receipt.
# No new artifact/config identity is predicted from these fixed source declarations.
L3_ICC_TRACE_EVENTS_PROFILE = "icc-l3-trace-events-v1"
L3_ICC_TRACE_EVENTS_FIELD = "l3_icc_trace_events_inputs"
L3_ICC_TRACE_EVENTS_PRODUCER_SOURCES = {
    **VENUS_CORE_PRODUCER_SOURCES,
    "scripts/research/build/icc_kernel_bundle.py": {
        "bytes": 166391, "sha256":
        "0efa8ea573d8576a30d5149a5a6f858ef25df5081d7ac28f6dde23ac627ff2f7", "mode": "0644"},
    "scripts/research/build/icc_kernel_bundle.json": {
        "bytes": 56517, "sha256":
        "c269ebf12d4ff4a28258212770270e1124a0f109bad655bcbef76b730716181a", "mode": "0644"},
}
L3_ICC_TRACE_EVENTS_PROFILE_IDENTITY = {
    "bytes": 15605, "sha256":
    "eb4fc280c1d047619e381a244377ab0d2a9c06176ac5e99579744a6a37905f60"}
L3_ICC_TRACE_EVENTS_REPORT_MAX_BYTES = 128 * 1024
# Exact fixed producer policy, copied as data rather than importing/executing its
# source. BEFORE context is a manifest declaration; current config is read below.
L3_ICC_TRACE_EVENTS_POLICY = json.loads(r"""{
  "additional_modules": [
    "videobuf2-common.ko",
    "videobuf2-v4l2.ko",
    "v4l2-mem2mem.ko",
    "venus-core.ko"
  ],
  "baseline_configuration": {
    "CONFIG_ARCH_SUPPORTS_UPROBES": "y",
    "CONFIG_ARM_QCOM_CPUFREQ_HW": "y",
    "CONFIG_BINARY_PRINTF": "y",
    "CONFIG_BPF_EVENTS": null,
    "CONFIG_BPF_SYSCALL": "y",
    "CONFIG_CONTEXT_SWITCH_TRACER": null,
    "CONFIG_DYNAMIC_FTRACE": null,
    "CONFIG_ENABLE_DEFAULT_TRACERS": null,
    "CONFIG_EVENT_TRACING": null,
    "CONFIG_FTRACE": "n",
    "CONFIG_FTRACE_MCOUNT_RECORD": null,
    "CONFIG_FTRACE_SYSCALLS": null,
    "CONFIG_FUNCTION_GRAPH_TRACER": null,
    "CONFIG_FUNCTION_TRACER": null,
    "CONFIG_GENERIC_TRACER": null,
    "CONFIG_GLOB": "y",
    "CONFIG_HAVE_REGS_AND_STACK_ACCESS_API": "y",
    "CONFIG_INTERCONNECT": "y",
    "CONFIG_INTERCONNECT_QCOM": "y",
    "CONFIG_INTERCONNECT_QCOM_OSM_L3": "m",
    "CONFIG_IRQ_WORK": "y",
    "CONFIG_KPROBES": "n",
    "CONFIG_KPROBE_EVENTS": null,
    "CONFIG_MMU": "y",
    "CONFIG_NEED_TASKS_RCU": "y",
    "CONFIG_NOP_TRACER": null,
    "CONFIG_PERF_EVENTS": "y",
    "CONFIG_PREEMPTION": "y",
    "CONFIG_PREEMPT_AUTO": null,
    "CONFIG_RING_BUFFER": null,
    "CONFIG_STACKTRACE": "y",
    "CONFIG_STACKTRACE_SUPPORT": "y",
    "CONFIG_STACK_TRACER": null,
    "CONFIG_TASKS_RCU": "y",
    "CONFIG_TASKS_RCU_GENERIC": "y",
    "CONFIG_TRACEPOINTS": null,
    "CONFIG_TRACE_CLOCK": "y",
    "CONFIG_TRACE_IRQFLAGS_SUPPORT": "y",
    "CONFIG_TRACING": null,
    "CONFIG_TRACING_SUPPORT": "y",
    "CONFIG_UPROBES": null,
    "CONFIG_UPROBE_EVENTS": null
  },
  "baseline_context": {
    "CONFIG_ARCH_HAVE_NMI_SAFE_CMPXCHG": "y",
    "CONFIG_ARCH_HAVE_TRACE_MMIO_ACCESS": "y",
    "CONFIG_ARM64": "y",
    "CONFIG_HAVE_FUNCTION_TRACER": "y",
    "CONFIG_HAVE_MMIOTRACE_SUPPORT": null,
    "CONFIG_HAVE_SYSCALL_TRACEPOINTS": "y",
    "CONFIG_MODULES": "y"
  },
  "blocked_kunit_sanitizers": [
    "CONFIG_KASAN",
    "CONFIG_KCSAN",
    "CONFIG_KFENCE",
    "CONFIG_KMSAN"
  ],
  "closure_scope": "Finite directly reviewed Kconfig conditions only; all other olddefconfig deltas remain rejected before Image/modules.",
  "conditional_context": [
    "CONFIG_SYSFS",
    "CONFIG_BLOCK",
    "CONFIG_FORTIFY_SOURCE",
    "CONFIG_GCOV_KERNEL",
    "CONFIG_NET",
    "CONFIG_INET",
    "CONFIG_SAMPLES",
    "CONFIG_DEBUG_KERNEL",
    "CONFIG_WLAN_VENDOR_ATH",
    "CONFIG_ATH_DEBUG",
    "CONFIG_MAC80211",
    "CONFIG_BATMAN_ADV",
    "CONFIG_ATH5K",
    "CONFIG_ATH6KL",
    "CONFIG_ATH10K",
    "CONFIG_ATH11K",
    "CONFIG_ATH12K",
    "CONFIG_WIL6210",
    "CONFIG_BRCMSMAC",
    "CONFIG_BRCMFMAC",
    "CONFIG_RPMSG",
    "CONFIG_STM",
    "CONFIG_IWLWIFI",
    "CONFIG_KUNIT",
    "CONFIG_KASAN",
    "CONFIG_KCSAN",
    "CONFIG_KFENCE",
    "CONFIG_KMSAN"
  ],
  "conditional_disabled": {
    "CONFIG_ATH10K_TRACING": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH10K=m/y",
    "CONFIG_ATH11K_TRACING": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH11K=m/y",
    "CONFIG_ATH12K_TRACING": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH12K=m/y",
    "CONFIG_ATH5K_TRACER": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH5K=m/y",
    "CONFIG_ATH6KL_TRACING": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH6KL=m/y",
    "CONFIG_ATH_TRACEPOINTS": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_ATH_DEBUG=y",
    "CONFIG_BATMAN_ADV_TRACING": "CONFIG_BATMAN_ADV=m/y",
    "CONFIG_BLK_DEV_IO_TRACE": "CONFIG_BLOCK=y && CONFIG_SYSFS=y",
    "CONFIG_BRCM_TRACING": "CONFIG_BRCMSMAC=m/y || CONFIG_BRCMFMAC=m/y",
    "CONFIG_DEBUG_PAGE_REF": "CONFIG_DEBUG_KERNEL=y",
    "CONFIG_GCOV_PROFILE_FTRACE": "CONFIG_GCOV_KERNEL=y",
    "CONFIG_IWLWIFI_DEVICE_TRACING": "CONFIG_IWLWIFI=m/y; explicit request overrides default y",
    "CONFIG_MAC80211_MESSAGE_TRACING": "CONFIG_MAC80211=m/y",
    "CONFIG_NET_DROP_MONITOR": "CONFIG_NET=y && CONFIG_INET=y",
    "CONFIG_PROFILE_ALL_BRANCHES": "CONFIG_FORTIFY_SOURCE!=y",
    "CONFIG_QCOM_PMIC_PDCHARGER_ULOG": "CONFIG_RPMSG=m/y",
    "CONFIG_SAMPLE_TRACE_ARRAY": "CONFIG_SAMPLES=y",
    "CONFIG_SAMPLE_TRACE_CUSTOM_EVENTS": "CONFIG_SAMPLES=y",
    "CONFIG_SAMPLE_TRACE_EVENTS": "CONFIG_SAMPLES=y",
    "CONFIG_SAMPLE_TRACE_PRINTK": "CONFIG_SAMPLES=y",
    "CONFIG_STM_SOURCE_FTRACE": "CONFIG_STM=m/y",
    "CONFIG_WIL6210_TRACING": "CONFIG_WLAN_VENDOR_ATH=y && CONFIG_WIL6210=m/y"
  },
  "conditional_requests": {
    "CONFIG_IWLWIFI_DEVICE_TRACING": {
      "from": null,
      "to": "n"
    }
  },
  "dependency_sources": {
    "arch/Kconfig": {
      "bytes": 51808,
      "sha256": "21ba7a8c14e49173ce77a77578c133d3b160cb5040470d37546abe579ec5e5d6",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/arch/Kconfig"
    },
    "arch/arm64/Kconfig": {
      "bytes": 89201,
      "sha256": "05ad845c5d6b5de58e3e848c7d6cd891f4bf59b8f5d3658c9b4ad7a153d122b7",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/arch/arm64/Kconfig"
    },
    "drivers/hwtracing/stm/Kconfig": {
      "bytes": 2635,
      "sha256": "4c4a0634347fe8a1d84fcbff01ac6f3cc7be7435e72c2def012e2a36e1471e81",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/hwtracing/stm/Kconfig"
    },
    "drivers/interconnect/Makefile": {
      "bytes": 379,
      "sha256": "05539446b59af53f1f903ec2853084943df37bb23813c917ed8b1969a58b7da2",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/Makefile"
    },
    "drivers/interconnect/trace.h": {
      "bytes": 1886,
      "sha256": "ffb6d657eed5c2c8c5653e71cbc7c3109b37dc6cd33506eee64378678564a95f",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/trace.h"
    },
    "drivers/net/wireless/ath/Kconfig": {
      "bytes": 2178,
      "sha256": "bfb817a1a7a6b9e54989361d49a29e0410ac09deac582d8e8d451a5cbf457f1f",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/Kconfig"
    },
    "drivers/net/wireless/ath/ath10k/Kconfig": {
      "bytes": 2389,
      "sha256": "46edd67255b695fda99a47dae844dd21e1547a022193a43f6725cfed24807ae1",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/ath10k/Kconfig"
    },
    "drivers/net/wireless/ath/ath11k/Kconfig": {
      "bytes": 1472,
      "sha256": "5b2809c1eb2d7e7ee8ea29d367d5d642bfcbfbc7f8469a2af4b8458ef357344b",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/ath11k/Kconfig"
    },
    "drivers/net/wireless/ath/ath12k/Kconfig": {
      "bytes": 1283,
      "sha256": "9d6733e51ce5985d00804ef0bbdd9f1220a9b859d5f4478a91190fb52cc7d73d",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/ath12k/Kconfig"
    },
    "drivers/net/wireless/ath/ath5k/Kconfig": {
      "bytes": 1972,
      "sha256": "5f8c9d5bc50e3e805dfb7103eadabfb5729d2fa3e94c5070f3c9aa8af02529f2",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/ath5k/Kconfig"
    },
    "drivers/net/wireless/ath/ath6kl/Kconfig": {
      "bytes": 2082,
      "sha256": "2e6dabaae3139eb65be0064f0f057e8944f4091e4bcffb61909b224c1b0c2205",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/ath6kl/Kconfig"
    },
    "drivers/net/wireless/ath/wil6210/Kconfig": {
      "bytes": 1747,
      "sha256": "64c9c5635887156577f16b172b023a8271c3ae26bcb65d619099e6fb41cbd400",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/ath/wil6210/Kconfig"
    },
    "drivers/net/wireless/broadcom/brcm80211/Kconfig": {
      "bytes": 1441,
      "sha256": "0bf7381b92a15ff0109fe8ce2a2638d8d4e198210a5d933ec1f74ef33d667d53",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/broadcom/brcm80211/Kconfig"
    },
    "drivers/net/wireless/intel/iwlwifi/Kconfig": {
      "bytes": 5542,
      "sha256": "619d82a91fa05e4a02e843b8894edca27d253ccab275b618179f0cbdbd9154eb",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/net/wireless/intel/iwlwifi/Kconfig"
    },
    "drivers/soc/qcom/Kconfig": {
      "bytes": 9776,
      "sha256": "e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Kconfig"
    },
    "fs/Makefile": {
      "bytes": 4518,
      "sha256": "2db1160e9bf2e34f2a75d9494626ca54371a31e3b07141362d42459f036c1864",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/Makefile"
    },
    "init/Kconfig": {
      "bytes": 67487,
      "sha256": "d61b85d828eb2822d923f4fe7e91057cb8c91d48518d453df996258a51ff88ba",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/init/Kconfig"
    },
    "kernel/rcu/Kconfig": {
      "bytes": 12324,
      "sha256": "66e609bddf0aaabdf57445ffa2708c4dc794f8bece645753c3731abfa8f589d6",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/rcu/Kconfig"
    },
    "kernel/trace/Kconfig": {
      "bytes": 39362,
      "sha256": "03a26f45a064fb441347a69c0107cd112d789aa322f088abbe4319afbbe9a24c",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/Kconfig"
    },
    "kernel/trace/Makefile": {
      "bytes": 4012,
      "sha256": "7153d5e4c6ad5e367f6166a4cf853037c857a568792f31a90fca24526933bf35",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/Makefile"
    },
    "kernel/trace/rv/Kconfig": {
      "bytes": 2233,
      "sha256": "e80a8226a6c4fe2fa5e71f997a27fcf06ab8b08feaaf8d7c43fa28bec63da62e",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/kernel/trace/rv/Kconfig"
    },
    "lib/Kconfig": {
      "bytes": 17646,
      "sha256": "a8b1854837f9f7ff712fd921b311735732a1e71c6bf65e56e7942b1779034556",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig"
    },
    "lib/Kconfig.debug": {
      "bytes": 102474,
      "sha256": "34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.debug"
    },
    "lib/Kconfig.kasan": {
      "bytes": 7686,
      "sha256": "ffaa59a51604c51ac063d00e4861a12fd588872b3bfe367c0d155813dad1af2e",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.kasan"
    },
    "lib/Kconfig.kcsan": {
      "bytes": 10238,
      "sha256": "7ce61e5ce4f44b70cf29c3d56c82466e16c1aff91fc7e37c2f4eacad7500f9ca",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.kcsan"
    },
    "lib/Kconfig.kfence": {
      "bytes": 3633,
      "sha256": "5c89b7ef6f6490bcf4c6a7c004152b681896b3d927f5c40590b23dd9ad3b11e1",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.kfence"
    },
    "lib/Kconfig.kmsan": {
      "bytes": 2366,
      "sha256": "20934ae7d0cb0c2c51fbc178b6f852d85d596490d3a6e990bc58f4174ad563e3",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.kmsan"
    },
    "mm/Kconfig.debug": {
      "bytes": 11520,
      "sha256": "1ee6866a42c5de669ea42c68b760acb8a38d183d670418d595454d017db566db",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/mm/Kconfig.debug"
    },
    "net/Kconfig": {
      "bytes": 16141,
      "sha256": "226d2d8b85ab4cde5024a1ef1d0775a65e5461d5d5d9ed34430f4087c43d55a8",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/net/Kconfig"
    },
    "net/batman-adv/Kconfig": {
      "bytes": 3382,
      "sha256": "9875d0a8d2ad6d03474f9cab3b23f1c29951067d962674d6217f9d061a438fcf",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/net/batman-adv/Kconfig"
    },
    "net/mac80211/Kconfig": {
      "bytes": 9175,
      "sha256": "56e441c8275a26253754b64e45fd3a8b68effef3fd55311d025ce5abcf69bc23",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/net/mac80211/Kconfig"
    },
    "samples/Kconfig": {
      "bytes": 9417,
      "sha256": "5f6e44ebd3450bc68840b71e3031bdde8d17320d82aa886033c9042809bc5e7f",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/samples/Kconfig"
    },
    "scripts/kconfig/confdata.c": {
      "bytes": 22316,
      "sha256": "4f3fbcb2a4e3e21bbd9bf89dd549eb82f1fee4199366fa7e27eb66fdfa1d01f7",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/scripts/kconfig/confdata.c"
    },
    "scripts/kconfig/symbol.c": {
      "bytes": 28879,
      "sha256": "69628ef36cd38dddf6f80c9be78c2d50d09b18f2d54f975c19355b1be46fcfa0",
      "url": "https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/scripts/kconfig/symbol.c"
    }
  },
  "disabled": [
    "CONFIG_BOOTTIME_TRACING",
    "CONFIG_FUNCTION_TRACER",
    "CONFIG_STACK_TRACER",
    "CONFIG_IRQSOFF_TRACER",
    "CONFIG_PREEMPT_TRACER",
    "CONFIG_SCHED_TRACER",
    "CONFIG_HWLAT_TRACER",
    "CONFIG_OSNOISE_TRACER",
    "CONFIG_TIMERLAT_TRACER",
    "CONFIG_FTRACE_SYSCALLS",
    "CONFIG_TRACER_SNAPSHOT",
    "CONFIG_PROFILE_ANNOTATED_BRANCHES",
    "CONFIG_UPROBE_EVENTS",
    "CONFIG_SYNTH_EVENTS",
    "CONFIG_USER_EVENTS",
    "CONFIG_HIST_TRIGGERS",
    "CONFIG_TRACE_EVENT_INJECT",
    "CONFIG_TRACEPOINT_BENCHMARK",
    "CONFIG_RING_BUFFER_BENCHMARK",
    "CONFIG_TRACE_EVAL_MAP_FILE",
    "CONFIG_RING_BUFFER_STARTUP_TEST",
    "CONFIG_RING_BUFFER_VALIDATE_TIME_DELTAS",
    "CONFIG_PREEMPTIRQ_DELAY_TEST",
    "CONFIG_RV",
    "CONFIG_TRACE_MMIO_ACCESS"
  ],
  "enabled": [
    "CONFIG_FTRACE",
    "CONFIG_ENABLE_DEFAULT_TRACERS",
    "CONFIG_TRACING",
    "CONFIG_RING_BUFFER",
    "CONFIG_TRACEPOINTS",
    "CONFIG_NOP_TRACER",
    "CONFIG_EVENT_TRACING",
    "CONFIG_CONTEXT_SWITCH_TRACER",
    "CONFIG_BRANCH_PROFILE_NONE"
  ],
  "function_instrumentation_requested": false,
  "guest_execution_requested": false,
  "module_context": [
    "CONFIG_MAC80211",
    "CONFIG_BATMAN_ADV",
    "CONFIG_ATH5K",
    "CONFIG_ATH6KL",
    "CONFIG_ATH10K",
    "CONFIG_ATH11K",
    "CONFIG_ATH12K",
    "CONFIG_WIL6210",
    "CONFIG_BRCMSMAC",
    "CONFIG_BRCMFMAC",
    "CONFIG_RPMSG",
    "CONFIG_STM",
    "CONFIG_IWLWIFI",
    "CONFIG_KUNIT"
  ],
  "name": "icc-l3-trace-events-v1",
  "requested_changes": {
    "CONFIG_ENABLE_DEFAULT_TRACERS": {
      "from": null,
      "to": "y"
    },
    "CONFIG_FTRACE": {
      "from": "n",
      "to": "y"
    },
    "CONFIG_UPROBE_EVENTS": {
      "from": null,
      "to": "n"
    }
  },
  "required_diagnostic_profile": "icc-l3-floor-memory-snapshot-v1",
  "required_module_profile": "usb-qce-hash-bwmon-msm-venus-core-v1",
  "schema": "tb371fc-icc-trace-events-profile-v1",
  "target_module_count": 32,
  "unchanged_absent": [
    "CONFIG_KASAN_KUNIT_TEST",
    "CONFIG_KCSAN_KUNIT_TEST",
    "CONFIG_KFENCE_KUNIT_TEST",
    "CONFIG_KMSAN_KUNIT_TEST"
  ]
}""")

VENUS_CORE_DEPENDENCY_SOURCES = {
    "drivers/media/platform/qcom/venus/Kconfig": (
        518, "5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b"),
    "drivers/media/platform/qcom/venus/Makefile": (
        511, "819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66"),
    "drivers/media/platform/qcom/venus/core.c": (
        25461, "cf0dfba57615501ffd43e51367a6bc203402263b370fbc0ef9411b9701c69699"),
}
VENUS_CORE_SCOPE_FALSE = (
    "module_load_executed", "native_probe_qualified", "firmware_loading_qualified",
    "pas9_qualified", "hfi_initialization_qualified", "video_session_qualified",
    "physical_or_guest_qualification",
)
VENUS_CORE_INPUT_REPORT_MAX_BYTES = 128 * 1024

L3_ICC_MEMORY_CONFIG = {
    "CONFIG_DEBUG_FS": "y", "CONFIG_DEBUG_FS_ALLOW_ALL": "y",
    "CONFIG_DEBUG_FS_DISALLOW_MOUNT": "n", "CONFIG_DEBUG_FS_ALLOW_NONE": "n",
}
L3_ICC_MEMORY_DEBUGFS_SOURCES = {
    "lib/Kconfig.debug": (
        102474, "34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942"),
    "fs/debugfs/inode.c": (
        28962, "f1bd82eac1ef786cfb153db4a41b9cd16a7eaa949a42bd25dfdbf4f7528a255e"),
}

L3_ICC_MEMORY_EXTRACT_MACRO = "CONSUMER_L3_ICC_MEMORY_EXTRACT"
L3_ICC_MEMORY_EXTRACT_TRANSPORT = "l3_icc_memory_transport.py"
L3_ICC_MEMORY_EXTRACT_SNAPSHOT = "l3-icc-memory-snapshot.bin"
L3_ICC_MEMORY_EXTRACT_SOURCES = {
    "mm8013_ktz_consumer_init.c": {
        "bytes": 191091, "sha256": "500ec9aa0d8e9170822eded74b21de82f8f689826e51e90b4eecf05df73ec90e"},
    "l3_icc_memory_transport.py": {
        "bytes": 10873, "sha256": "9c24cec59aae8e0c9e02550ef59ae50f937f3602e390c924e3e217b01f83a702"},
}
L3_ICC_MEMORY_EXTRACT_FIELDS = (
    "l3_icc_memory_snapshot_extract_configuration", "l3_icc_memory_snapshot_extract_init",
    "l3_icc_memory_snapshot_extract_capture", "l3_icc_memory_snapshot_extract_result",
)

L3_ICC_TRACE_WINDOW_MACRO = "CONSUMER_L3_ICC_TRACE_WINDOW"
L3_ICC_TRACE_WINDOW_DECODER = "l3_icc_trace_window.py"
L3_ICC_TRACE_WINDOW_WIRE = "l3-icc-trace-window.wire"
L3_ICC_TRACE_WINDOW_TRACE = "l3-icc-trace-window.txt"
L3_ICC_TRACE_WINDOW_SOURCES = {
    "mm8013_ktz_consumer_init.c": dict(L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"]),
    "l3_icc_trace_window.py": {
        "bytes": 30865, "sha256": "4f4e4cc2981ec25ec074ae733a3af68e1dc866371050d47ab4fc3b938cd5c1cf"},
}
L3_ICC_TRACE_WINDOW_FIELDS = (
    "l3_icc_trace_window_configuration", "l3_icc_trace_window_init",
    "l3_icc_trace_window_capture", "l3_icc_trace_window_result",
)

# These fixed source/baseline identities remain producer assertions. Their
# original files are not public bundle leaves and are not reread here.
BWMON_BASELINE_CONFIG = {
    "bytes": 297075,
    "sha256": "fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30",
}
BWMON_DEPENDENCY_SOURCES = {
    "drivers/soc/qcom/Kconfig": (
        9776, "e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936"),
    "drivers/soc/qcom/Makefile": (
        1714, "9968a6dc2f44fc62eb14432f7a4ef262c70fa784522c09bb8e8430c6fd7a5244"),
    "drivers/soc/qcom/icc-bwmon.c": (
        29794, "407095c3eec735375e273c4f42cadab23cf5026a609a3efb86e66bd20e610488"),
}
QCE_HASH_CONFIG = {
    "CONFIG_ARCH_QCOM": "y",
    "CONFIG_HAS_IOMEM": "y",
    "CONFIG_NET": "y",
    "CONFIG_CRYPTO": "y",
    "CONFIG_CRYPTO_DEV_QCE": "m",
    "CONFIG_CRYPTO_DEV_QCE_SHA": "y",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_SKCIPHER": "n",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_AEAD": "n",
    "CONFIG_CRYPTO_ALGAPI": "y",
    "CONFIG_CRYPTO_ALGAPI2": "y",
    "CONFIG_CRYPTO_HASH": "y",
    "CONFIG_CRYPTO_HASH2": "y",
    "CONFIG_CRYPTO_SHA1": "y",
    "CONFIG_CRYPTO_SHA256": "y",
    "CONFIG_CRYPTO_LIB_SHA1": "y",
    "CONFIG_CRYPTO_LIB_SHA256": "y",
    "CONFIG_CRYPTO_HMAC": "y",
    "CONFIG_CRYPTO_MANAGER2": "y",
    "CONFIG_CRYPTO_MANAGER_DISABLE_TESTS": "y",
    "CONFIG_QCOM_BAM_DMA": "y",
    "CONFIG_DMA_ENGINE": "y",
    "CONFIG_DMA_VIRTUAL_CHANNELS": "y",
    "CONFIG_ARM_SMMU": "y",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": "n",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": "y",
    "CONFIG_CRYPTO_USER_API_HASH": "y",
    "CONFIG_CRYPTO_USER_API": "y"
}
QCE_HASH_ABSENT = ("CONFIG_CRYPTO_DEV_QCE_SKCIPHER", "CONFIG_CRYPTO_DEV_QCE_AEAD",
                   "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN")
QCE_HASH_VISIBILITY = (
    "CONFIG_CRYPTO_USER_API_ENABLE_OBSOLETE",
    "CONFIG_CRYPTO_ANUBIS",
    "CONFIG_CRYPTO_KHAZAD",
    "CONFIG_CRYPTO_SEED",
    "CONFIG_CRYPTO_TEA",
    "CONFIG_CRYPTO_ARC4",
)
QCE_HASH_BUILTINS = (
    "crypto/crypto.ko",
    "crypto/crypto_algapi.ko",
    "crypto/crypto_hash.ko",
    "crypto/cryptomgr.ko",
    "crypto/sha1_generic.ko",
    "crypto/sha256_generic.ko",
    "crypto/hmac.ko",
    "crypto/af_alg.ko",
    "crypto/algif_hash.ko",
    "drivers/dma/qcom/bam_dma.ko",
)
# Producer source identity claims, pinned to Linux v6.12.114. This reader does
# not reread the producer's assembled source or its non-public old config.
QCE_HASH_DEPENDENCY_SOURCES = {
    "drivers/crypto/Kconfig": [
        26406,
        "8f4f0677c2fae7bd42ae33e3369970f459e3b248bd6881a83b89a47c72dd2a77"
    ],
    "drivers/crypto/qce/Makefile": [
        274,
        "eb9b7bbe2c0721cf04c1baa378ea1e45863a1745fa4a20dec1c0e118c6b913fe"
    ],
    "drivers/crypto/qce/core.c": [
        7033,
        "52c8e2822fc43945894009ff68ae65455cf8f9933d9bfe673bc8c929c056b7b2"
    ],
    "drivers/crypto/qce/sha.c": [
        13995,
        "79eb37d0a9ceccbf3a2a8a91158409a82975a6b6ce72dad1e6bc5460c9ebd7ae"
    ],
    "crypto/Kconfig": [
        39838,
        "ddca23794465dc41fabecfc64b08b79bf69207f4d76d31f86c65282a1d738242"
    ],
    "crypto/Makefile": [
        8399,
        "d624d082cab3daa8410a7d3744b8dc073e10b20156b9d29ba0fbed322b5a054f"
    ],
    "crypto/af_alg.c": [
        28378,
        "fd2e8ea29c00070d159a02e16bfc81053c374123b709b8041d0facb2f57032b0"
    ],
    "crypto/algif_hash.c": [
        9847,
        "23b1d14a7ab6d012769c2fe547c9e8289db49298fcad3ffa957fdd6e03c3360d"
    ],
    "crypto/testmgr.c": [
        156360,
        "5350005dd349fa922cfd3b6637895a5b2d8377763035a4bfdfef66ec59dad15f"
    ],
    "drivers/dma/qcom/Kconfig": [
        2159,
        "33ea68584e4d55162372828d1dd9421eca851b4c882bfb07ab11ef9f0303ab40"
    ],
    "drivers/dma/qcom/Makefile": [
        329,
        "51979a3fb844ef742ffd12c1c8948726dd33666941680b07b3a3be1c14520f60"
    ],
    "scripts/kconfig/symbol.c": [
        28879,
        "69628ef36cd38dddf6f80c9be78c2d50d09b18f2d54f975c19355b1be46fcfa0"
    ],
    "scripts/kconfig/confdata.c": [
        22316,
        "4f3fbcb2a4e3e21bbd9bf89dd549eb82f1fee4199366fa7e27eb66fdfa1d01f7"
    ]
}
USB_LOAD_ROOTS = ("phy-qcom-qmp-combo.ko", "phy-qcom-snps-femto-v2.ko",
                  "qcom_pmic_tcpm.ko", "qcom_usb_vbus-regulator.ko", "ps5169.ko")
USB_MARKER = "TB371FC_USB_REFERENCE_V1 "
USB_NODE_PREFIX = "/sys/firmware/devicetree/base"
USB_PROVIDERS = (
    ("wrapper", "/soc@0/usb@a6f8800", "platform", "dwc3-qcom", "qcom,sm8250-dwc3"),
    ("core", "/soc@0/usb@a6f8800/usb@a600000", "platform", "dwc3", "snps,dwc3"),
    ("hs_phy", "/soc@0/phy@88e3000", "platform", "qcom-snps-hs-femto-v2-phy", "qcom,sm8250-usb-hs-phy"),
    ("ss_phy", "/soc@0/phy@88e8000", "platform", "qcom-qmp-combo-phy", "qcom,sm8250-qmp-usb3-dp-phy"),
    ("vbus", "/soc@0/spmi@c440000/pmic@2/usb-vbus-regulator@1100", "platform",
     "qcom-usb-vbus-regulator", "qcom,pm8150b-vbus-reg"),
    ("typec", "/soc@0/spmi@c440000/pmic@2/typec@1500", "platform",
     "qcom,pmic-typec", "qcom,pm8150b-typec"),
    ("retimer", "/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28", "i2c",
     "ps5169", "parade,ps5169"),
    ("sbu_mux", "/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42", "i2c",
     "fsa4480", "fcs,fsa4480"),
)
USB_REQUIRED_CONFIG = {
    **{key: "y" for key in (
        "CONFIG_USB", "CONFIG_USB_DWC3", "CONFIG_USB_DWC3_QCOM", "CONFIG_USB_DWC3_DUAL_ROLE",
        "CONFIG_USB_XHCI_HCD", "CONFIG_USB_XHCI_PLATFORM", "CONFIG_USB_GADGET",
        "CONFIG_USB_ROLE_SWITCH", "CONFIG_TYPEC", "CONFIG_TYPEC_MUX_FSA4480",
        "CONFIG_DRM_BRIDGE", "CONFIG_PHY_QCOM_QMP")},
    **{key: "m" for key in (
        "CONFIG_DRM", "CONFIG_DRM_AUX_BRIDGE", "CONFIG_DRM_AUX_HPD_BRIDGE",
        "CONFIG_PHY_QCOM_QMP_COMBO", "CONFIG_PHY_QCOM_USB_SNPS_FEMTO_V2",
        "CONFIG_TYPEC_TCPM", "CONFIG_TYPEC_QCOM_PMIC", "CONFIG_REGULATOR_QCOM_USB_VBUS")},
}
CPUFREQ_BUNDLE_SOURCE = "920e1db2525283d98831803c4be2ee217c396aa6"
CPUFREQ_OLD_MODULES_SHA = "1f0fc946ea73b01561607a1efdf9adf324f1c28594585797e1ec3c2c092f6c96"
CPUFREQ_BUNDLE_MAX_BYTES = 128 * 1024 * 1024
CPUFREQ_DT_SOURCES = {
    "arch/arm64/boot/dts/qcom/sm8250.dtsi": "e3d1dedd45c0c84b84ae11e5b46038f148199d2ec218808c676688a95158d3af",
    "include/dt-bindings/interconnect/qcom,osm-l3.h": "c629c23fd20b52937adfde32d902d3cdd580e4edc63e7319c282e14ee0a01eb8",
    "include/dt-bindings/interconnect/qcom,sm8250.h": "cb00fd45ec40cdc25a05f25ee1bc18582c3d72869df2fb2e20459a0af3e6e846",
}

TSENS_PROFILES = (TSENS_PROFILE, CPUFREQ_PROFILE)
ADC5_28_PROFILES = (ADC5_28_PROFILE, *TSENS_PROFILES)
ADC5_MULTI_PROFILES = (ADC5_MULTI_PROFILE, *ADC5_28_PROFILES)
PDC_PROFILES = (PDC_PROFILE, LLCC_PROFILE, ADC5_PROFILE, *ADC5_MULTI_PROFILES)
LLCC_PROFILES = (LLCC_PROFILE, ADC5_PROFILE, *ADC5_MULTI_PROFILES)
PROFILE_MODELS = {PROFILE: MODEL, COMPONENT_PROFILE: COMPONENT_MODEL,
                  PDC_PROFILE: PDC_MODEL, LLCC_PROFILE: LLCC_MODEL,
                  ADC5_PROFILE: ADC5_MODEL, ADC5_MULTI_PROFILE: ADC5_MULTI_MODEL,
                  ADC5_28_PROFILE: ADC5_28_MODEL, TSENS_PROFILE: TSENS_MODEL,
                  CPUFREQ_PROFILE: CPUFREQ_MODEL}
# Linux v6.12.114 drivers/soc/qcom/llcc-qcom.c sm8250_data (whole-file SHA above).
# Primary source: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/soc/qcom/llcc-qcom.c?h=v6.12.114
# sid, max_cap KiB, priority, fixed_size, bonus_ways, res_ways, cache_mode,
# retain_on_pc, activate_on_init, write_scid_en. All dis_cap/probe_target fields
# are zero. SID17 is mainline VIDFW, between 16 and 22, not the vendor row order.
LLCC_MAINLINE_ROWS = (
    (1, 3072, 1, 1, 0xfff, 0, 0, 1, 1, 0),
    (2, 512, 3, 1, 0xfff, 0, 0, 1, 0, 0),
    (6, 1024, 1, 0, 0xfff, 0, 0, 0, 0, 0),
    (10, 1024, 1, 0, 0xfff, 0, 0, 0, 0, 0),
    (11, 1024, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (12, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 1),
    (13, 1024, 1, 1, 0xfff, 0, 0, 0, 1, 0),
    (15, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (16, 3072, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (17, 512, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (22, 1024, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (23, 3072, 1, 1, 0xfff, 0, 0, 1, 0, 0),
    (24, 1024, 1, 0, 0xfff, 0, 0, 1, 0, 0),
    (28, 256, 3, 1, 0xfff, 0, 0, 1, 0, 0),
    (30, 128, 3, 0, 0, 3, 1, 1, 0, 0),
    (31, 256, 1, 1, 0xfff, 0, 0, 0, 1, 0),
)
FSA4480_NODE = "/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42"
INITRD_SHA = "5c4bafc9819e858aa0df468dc5aef65c425247f0ba78774e9bd4f5c54d7ca270"
IMAGE_XZ_SHA = "4d1281dacf3b56cbe27083d65422bf4a42bd13548733e5d6014f7b7bca3a8ede"
IMAGE_SHA = "f43cf4aed1fbd5e9152b8dd31bb42c3c6be5501df024726eb386aa3b275ddddd"
KTZ_SHA = "213aee1fdec7f877684f0ffed2a7fd7f584c57a6c6580dca7f85f5a1325c6d10"
STOCK_TIMER_PROPERTY_SHA = "bf9ac0fd504ad3785fd1532d5f0d666bf38a85376bd671d488a6338ee21521bf"
MARKER = "TB371FC_MM8013_KTZ_V1 "
BOOT_BANNER = "Booting Linux on physical CPU"
# Exact QEMU and model-only guard from the published joint checkpoint.  The
# guard is not present on the tb371fc baseline branch; see the README checkout.
QEMU_SHA = "86ea3adb7f0fb07cdc4477f790f895637b244ca1e54cf3ebcaf5d079808f62cc"
QEMU_SOURCE_COMMIT = "242faf8b00acb1c0b5e07626ce9a6f1bada28e84"
MODEL_ONLY_SHA = "6f8523d95702bf13307f6a8d01427dda7a7556c2bfaf4eef4c0a9d4e488e81ad"
USB_MODEL_INPUT_NAME = "usb-ps5169-handoff.bin"
USB_MODEL_INPUT_SHA = "076161a2387e62d3e9379734d0230d0ab0f77a9b7378d986a93b72e060cf593c"
USB_MODEL_INPUT_GUARD_SHA = "3ebd6f1205add14ea031eb678fbe696249ed52f8606e3cf2801d6e67b435621d"
QEMU_BOARD_SHA = "ef7f9e2ce37219bd72ecd701e6fc7e84d5c1b876b201ad107a569cb0ad0d469c"
QEMU_CONTRACT_SCHEMA = "tb371fc-qemu-artifact-contract-v1"
METADATA_STEPS = {"mm-unknown-register", "ktz-request", "complete"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same_json(actual, expected):
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def unique_json_fields(pairs):
    fields = {}
    for name, value in pairs:
        require(name not in fields, "duplicate JSON field: " + name)
        fields[name] = value
    return fields


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    raw = path.read_bytes()
    return {"sha256": sha(raw), "bytes": len(raw)}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_verified_bytes(path):
    """Read one file through a no-follow descriptor, never reopening its path."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def load_guard(name, raw, path):
    """Execute exactly the guard bytes whose digest was already verified."""
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def validate_qemu_contract(contract):
    """An explicit contract selects only one of two reviewed, fixed guards."""
    fields = {"schema", "repository", "source_commit", "source_tree", "qemu_sha256",
              "qemu_bytes", "board_sha256", "model_only_sha256"}
    require(isinstance(contract, dict) and set(contract) == fields,
            "QEMU artifact contract fields differ")
    require(contract["schema"] == QEMU_CONTRACT_SCHEMA and
            contract["repository"] == "cyjin-yl/qemu-tb371fc",
            "QEMU artifact contract schema/repository differs")
    for name in ("source_commit", "source_tree", "qemu_sha256", "board_sha256", "model_only_sha256"):
        size = 40 if name in ("source_commit", "source_tree") else 64
        value = contract[name]
        require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % size, value),
                "QEMU artifact contract digest is malformed: " + name)
    require(type(contract["qemu_bytes"]) is int and contract["qemu_bytes"] > 0,
            "QEMU artifact contract size must be a positive integer")
    require(contract["model_only_sha256"] in (MODEL_ONLY_SHA, USB_MODEL_INPUT_GUARD_SHA),
            "QEMU artifact contract cannot select an unreviewed guard")
    return contract


def read_qemu_contract(path, expected_sha256):
    """Read at most 16 KiB once and bind the caller's selected contract bytes."""
    require(isinstance(expected_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", expected_sha256),
            "QEMU artifact contract SHA256 must be supplied explicitly")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
                "QEMU artifact contract must be a regular file")
        raw = stream.read(16385)
    require(len(raw) <= 16384, "QEMU artifact contract exceeds 16 KiB")
    require(sha(raw) == expected_sha256, "QEMU artifact contract SHA256 differs")

    def unique_keys(pairs):
        value = {}
        for name, entry in pairs:
            require(name not in value, "duplicate QEMU artifact contract field: " + name)
            value[name] = entry
        return value

    contract = validate_qemu_contract(json.loads(raw, object_pairs_hook=unique_keys))
    return {"sha256": expected_sha256, "bytes": len(raw), "contract": contract}


def output_dir(path):
    path = path.absolute()
    require(not path.resolve().is_relative_to(REPO), "outputs must be outside the code repository")
    require(not path.exists() and not path.is_symlink(), "new output directory required")
    path.mkdir(parents=True)
    return path


def parse_newc(raw):
    """Parse the pinned archive without extracting any device nodes/paths."""
    at, entries, seen = 0, [], set()
    while at < len(raw):
        require(at + 110 <= len(raw) and raw[at:at + 6] == b"070701", "invalid newc header")
        fields = [int(raw[at + 6 + i * 8:at + 14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        require(namesize > 0 and at + 110 + namesize <= len(raw), "invalid newc name")
        name_raw = raw[at + 110:at + 110 + namesize]
        require(name_raw[-1:] == b"\0" and b"\0" not in name_raw[:-1], "unterminated newc name")
        name = name_raw[:-1].decode("ascii")
        require(name and not name.startswith("/") and ".." not in Path(name).parts and name not in seen,
                "unexpected or duplicate archive path")
        seen.add(name)
        start = (at + 110 + namesize + 3) & ~3
        require(start + size <= len(raw), "truncated newc payload")
        entries.append((name, fields, raw[start:start + size]))
        at = (start + size + 3) & ~3
        if name == "TRAILER!!!":
            require(not any(raw[at:]), "unexpected concatenated archive")
            return entries
    raise ValueError("newc trailer absent")


def replace_init(raw, init):
    entries, output, count = parse_newc(raw), bytearray(), 0
    for name, fields, data in entries:
        fields = list(fields)
        if name == "init":
            require(fields[1] & 0o170000 == 0o100000, "init must be a regular file")
            data, count = init, count + 1
            fields[6] = len(data)
        output += b"070701" + b"".join(f"{x:08x}".encode() for x in fields)
        output += name.encode() + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    require(count == 1, "exactly one historical init required")
    after = parse_newc(bytes(output))
    require([(n, f, d) for n, f, d in entries if n != "init"] ==
            [(n, f, d) for n, f, d in after if n != "init"], "non-init archive entry changed")
    return bytes(output)


def normalize_overlay(overlay):
    # Same two build-only vanilla-6.12 normalizations as the retained builder.
    # Deliberately do not copy its now-obsolete HWEN-disabling normalization.
    path = overlay / "sm8250-lenovo-tb371fc.dts"
    text = path.read_text()
    old = '&gpu {\n\tstatus = "okay";\n};\n\n&gpu_zap_shader {\n\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";\n};'
    new = '&gpu {\n\tstatus = "okay";\n\tgpu_zap_shader: zap-shader {\n\t\tfirmware-name = "qcom/sm8250/lenovo/tb371fc/a650_zap.mbn";\n\t};\n};'
    require(text.count(old) == 1, "base GPU normalization no longer matches")
    text = text.replace(old, new, 1)
    old = "\tassigned-clock-parents = <&mdss_dsi0_phy DSI_BYTE_PLL_CLK>,\n\t\t\t\t <&mdss_dsi0_phy DSI_PIXEL_PLL_CLK>;"
    new = "\tassigned-clock-parents = <&mdss_dsi0_phy 0>,\n\t\t\t\t <&mdss_dsi0_phy 1>;"
    require(text.count(old) == 1, "base DSI normalization no longer matches")
    path.write_text(text.replace(old, new, 1))


def read_dtb(path):
    reader = load("consumer_dt_reader", REPO / "scripts/research/build/qualify_dt_profiles.py")
    return reader.read_fdt(path), reader.strings


def audit_hwen(nodes, strings):
    def cells(raw):
        require(len(raw) % 4 == 0, "unaligned DT cells")
        return list(struct.unpack(">" + str(len(raw) // 4) + "I", raw))
    phandles = {cells(p["phandle"])[0]: n for n, p in nodes.items() if "phandle" in p}
    ktz = sorted(n for n, p in nodes.items() if
                 "lenovo,tb371fc-ktz8866" in strings(p.get("compatible", b"")))
    require(len(ktz) == 2, "two KTZ consumers required")
    refs = [cells(nodes[n]["hwen-supply"]) for n in ktz]
    require(len(refs[0]) == 1 and refs[0] == refs[1], "shared genuine HWEN supplier required")
    gate = phandles[refs[0][0]]
    props = nodes[gate]
    gpio = cells(props["gpio"])
    require(len(gpio) == 3 and gpio[1:] == [54, 0] and
            "gpio-controller" in nodes[phandles[gpio[0]]] and
            strings(nodes[phandles[gpio[0]]]["compatible"]) == ["qcom,sm8250-pinctrl"],
            "HWEN must be active-high TLMM GPIO54")
    require(strings(props["compatible"]) == ["regulator-fixed"] and
            cells(props["startup-delay-us"]) == [150] and
            all(k in props for k in ("regulator-boot-on", "regulator-always-on", "enable-active-high")),
            "shared gate startup/ownership contract differs")
    require(not any(k in props for k in ("vin-supply", "regulator-min-microvolt", "regulator-max-microvolt")),
            "unproven VIN or voltage assignment")
    pin = phandles[cells(props["pinctrl-0"])[0]]
    require(strings(nodes[pin]["pins"]) == ["gpio54"] and
            strings(nodes[pin]["function"]) == ["gpio"] and
            not any(k in nodes[pin] for k in ("output-low", "output-high")),
            "GPIO54 mux must leave output ownership to the regulator")
    panels = [n for n, p in nodes.items() if
              "lenovo,tb371fc-tianma-nt36532" in strings(p.get("compatible", b""))]
    require(len(panels) == 1, "panel identity differs")
    panel = panels[0]
    # R17 has two pinctrl groups: TE GPIO66, then BL GPIO33/77/78.
    # The older native-only qualifier assumes one group and cannot be reused.
    groups = [phandles[x] for x in cells(nodes[panel]["pinctrl-0"])]
    panel_pins = [strings(nodes[n].get("pins", b"")) for n in groups]
    require(panel_pins == [["gpio66"], ["gpio33", "gpio77", "gpio78"]],
            "retained panel pin groups changed or still own GPIO54")
    primary = [n for n in ktz if "lenovo,primary-backlight" in nodes[n]]
    require(len(primary) == 1 and phandles[cells(nodes[panel]["backlight"])[0]] == primary[0],
            "panel/primary-backlight relation differs")
    require(not any("hwen-gpios" in nodes[n] for n in ktz), "competing per-chip HWEN GPIO ownership")
    def active(name):
        parts = name.strip("/").split("/") if name != "/" else []
        parents = ["/"] + ["/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1)]
        return all(nodes[n].get("status", b"okay\0") in (b"okay\0", b"ok\0") for n in parents)
    owners = set()
    for name, p in nodes.items():
        if active(name):
            for key, raw in p.items():
                if re.fullmatch(r"pinctrl-\d+", key):
                    for ph in cells(raw):
                        if "gpio54" in strings(nodes[phandles[ph]].get("pins", b"")):
                            owners.add(name)
    require(owners == {gate}, "GPIO54 pinctrl ownership is not exclusive")
    return {"ktz_nodes": ktz, "shared_gate": gate, "gpio54_pinctrl_owners": sorted(owners),
            "startup_delay_us": 150, "vin_or_voltage_inferred": False,
            "panel_pin_groups": panel_pins}


def effective_status(nodes, name):
    """Resolve DT status along the complete node-to-root ancestor chain."""
    parts = name.strip("/").split("/") if name != "/" else []
    ancestors = ["/"] + ["/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    statuses = []
    for ancestor in ancestors:
        require(ancestor in nodes, "missing ancestor while resolving DT status: " + ancestor)
        statuses.append(nodes[ancestor].get("status", b"okay\0"))
    if b"disabled\0" in statuses:
        return "disabled"
    if all(status in (b"okay\0", b"ok\0") for status in statuses):
        return "enabled"
    return "invalid"


def check_profile_identity(nodes, strings, expected_profile):
    profile = strings(nodes["/chosen"]["tb371fc,qemu-consumer-profile"])
    require(len(profile) == 1 and profile[0] in PROFILE_MODELS, "profile marker differs")
    require(expected_profile is None or profile == [expected_profile],
            f"requested profile {expected_profile} differs from DTB profile {profile[0]}")
    component_only = profile == [COMPONENT_PROFILE]
    require(strings(nodes["/"]["model"]) == [PROFILE_MODELS[profile[0]]],
            "consumer model identity differs")
    fsa_status = effective_status(nodes, FSA4480_NODE)
    if component_only:
        require(fsa_status == "disabled", "component FSA probe must be isolated")
    else:
        # DT's omitted status means okay; every ancestor must also enable it.
        require(fsa_status == "enabled", "main FSA4480 probe must remain enabled")
    return profile[0], component_only


def pdc_comparison_nodes(nodes, before, strings):
    """Normalize only the proved PDC node replacement and its typed references.

    Every other node/property still participates in the existing exact diff.
    This does not grant arbitrary phandle renumbering or IRQ/topology changes.
    """
    require(set(before) - set(nodes) == {PDC_OLD_NODE, PDC_SHIM_NODE} and
            set(nodes) - set(before) == {PDC_NODE}, "PDC node replacement differs")
    pack = lambda *values: struct.pack(">" + "I" * len(values), *values)
    props, old = nodes[PDC_NODE], before[PDC_OLD_NODE]
    require(old.get("reg") == pack(0, 0x808c0000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60) and
            before[PDC_SHIM_NODE].get("reg") == pack(0, 0x808c0000, 0, 0x30000) and
            before[PDC_SHIM_NODE].get("no-map") == b"", "unexpected baseline PDC shim")
    require(strings(props.get("compatible", b"")) == ["qcom,sm8250-pdc", "qcom,pdc"],
            "PDC compatible differs")
    require(props.get("reg") == pack(0, 0x0b220000, 0, 0x30000, 0, 0x17c000f0, 0, 0x60),
            "PDC must use the two actual model windows")
    require(props.get("qcom,pdc-ranges") == pack(0, 480, 94, 94, 609, 31, 125, 63, 1, 126, 716, 12),
            "PDC pin/SPI ranges differ")
    require(props.get("#interrupt-cells") == pack(2) and props.get("interrupt-controller") == b"",
            "PDC IRQ domain shape differs")
    require(effective_status(nodes, PDC_NODE) == "enabled", "PDC must be enabled")
    require(set(props) == set(old), "PDC properties changed beyond reg/phandle")
    def unique_phandles(tree):
        result = {}
        for name, values in tree.items():
            if "phandle" not in values:
                continue
            require(len(values["phandle"]) == 4, "malformed phandle")
            value = struct.unpack(">I", values["phandle"])[0]
            require(value not in (0, 0xffffffff) and value not in result, "duplicate or invalid phandle")
            result[value] = name
        return result
    unique_phandles(before)
    phandles = unique_phandles(nodes)
    old_id, new_id = struct.unpack(">I", old["phandle"])[0], struct.unpack(">I", props["phandle"])[0]
    require(new_id != 0 and phandles[new_id] == PDC_NODE, "PDC phandle differs")
    require(len(props["interrupt-parent"]) == 4 and
            "arm,gic-v3" in strings(nodes[phandles[struct.unpack(">I", props["interrupt-parent"])[0]]]
                                     .get("compatible", b"")), "PDC parent must remain the GIC")
    spmi = [n for n, p in nodes.items() if "qcom,spmi-pmic-arb" in strings(p.get("compatible", b""))]
    tlmm = [n for n, p in nodes.items() if "qcom,sm8250-pinctrl" in strings(p.get("compatible", b""))]
    require(len(spmi) == len(tlmm) == 1, "PDC consumers differ")
    require(nodes[spmi[0]].get("interrupts-extended") == pack(new_id, 1, 4),
            "SPMI must retain PDC pin1 level-high")
    require(nodes[tlmm[0]].get("wakeup-parent") == pack(new_id) and
            nodes[tlmm[0]].get("post-init-providers") == pack(new_id), "TLMM PDC references differ")
    normalized = {n: dict(p) for n, p in nodes.items()}
    if old_id != new_id:
        for name, p in normalized.items():
            for key in ("interrupt-parent", "wakeup-parent", "post-init-providers"):
                if key in p:
                    raw = p[key]
                    require(len(raw) % 4 == 0, "unaligned phandle property")
                    cells = list(struct.unpack(">" + "I" * (len(raw) // 4), raw))
                    p[key] = pack(*(old_id if x == new_id else x for x in cells))
            if "interrupts-extended" in p:
                raw = p["interrupts-extended"]
                require(len(raw) % 4 == 0, "unaligned extended IRQ property")
                cells = list(struct.unpack(">" + "I" * (len(raw) // 4), raw))
                at = 0
                while at < len(cells):
                    provider = phandles.get(cells[at])
                    require(provider is not None, "unknown extended IRQ provider")
                    width = struct.unpack(">I", nodes[provider]["#interrupt-cells"])[0]
                    require(at + width + 1 <= len(cells), "truncated extended IRQ spec")
                    if cells[at] == new_id:
                        cells[at] = old_id
                    at += width + 1
                p["interrupts-extended"] = pack(*cells)
        normalized[PDC_NODE]["phandle"] = old["phandle"]
    normalized[PDC_OLD_NODE] = normalized.pop(PDC_NODE)
    normalized[PDC_OLD_NODE]["reg"] = old["reg"]
    require(normalized[PDC_OLD_NODE] == old, "PDC property/reference changed beyond its main base")
    normalized[PDC_SHIM_NODE] = dict(before[PDC_SHIM_NODE])
    return normalized, {"node": PDC_NODE, "removed_nodes": [PDC_OLD_NODE, PDC_SHIM_NODE],
                        "main_base": 0x0b220000, "main_bytes": 0x30000,
                        "spi_type_base": 0x17c000f0, "spi_type_bytes": 0x60,
                        "spmi_node": spmi[0], "spmi_pdc_pin": 1, "spmi_parent_spi": 481,
                        "spmi_parent_intid": 513, "tlmm_node": tlmm[0],
                        "reference_version": PDC_REFERENCE_VERSION,
                        "physical_version_observed": False, "spi_type_window_consumed": False}


def check_dtb(path, baseline=None, expected_profile=None):
    nodes, strings = read_dtb(path)
    hwen = audit_hwen(nodes, strings)
    gate = hwen["shared_gate"]
    require(nodes[gate].get("status") == b"okay\0", "HWEN supplier is disabled")
    profile, component_only = check_profile_identity(nodes, strings, expected_profile)
    timers = [(n, p) for n, p in nodes.items() if "arm,armv8-timer" in strings(p.get("compatible", b""))]
    require(len(timers) == 1 and len(timers[0][1]["interrupts"]) == 48, "expected four architected timer PPIs")
    timer_irqs = struct.unpack(">12I", timers[0][1]["interrupts"])
    require(timer_irqs == (1, 13, 65288, 1, 14, 65288, 1, 11, 65288, 1, 12, 65288) and
            sha(timers[0][1]["interrupts"]) == STOCK_TIMER_PROPERTY_SHA,
            "QEMU fixture must match the stock DT timer declaration, including HYP PPI12")
    mm = [n for n, p in nodes.items() if strings(p.get("compatible", b"")) == ["mitsumi,mm8013"]]
    require(len(mm) == 1 and nodes[mm[0]]["reg"] == struct.pack(">I", 0x55), "MM8013 endpoint differs")
    for bus, address, node in [(3, "i2c@98c000", mm[0]),
                               (5, "i2c@994000", hwen["ktz_nodes"][0]),
                               (11, "i2c@a8c000", hwen["ktz_nodes"][1])]:
        parent = node.rsplit("/", 1)[0]
        require(parent.endswith("/" + address) and strings(nodes["/aliases"][f"i2c{bus}"]) == [parent],
                f"Linux logical adapter {bus} no longer maps to the intended hardware SE")
        require(nodes[parent].get("status", b"okay\0") == b"okay\0" and
                nodes[node].get("status", b"okay\0") == b"okay\0", "consumer or bus disabled")
    delta, timer_cell_delta, pdc_contract, declaration_contract = [], [], None, None
    tsens_contract = check_tsens_dtb(nodes, strings) if profile in TSENS_PROFILES else None
    cpufreq_contract = check_cpufreq_dtb(nodes, strings) if profile == CPUFREQ_PROFILE else None
    require(profile not in PDC_PROFILES or baseline is not None, "PDC profile requires its baseline DTB")
    if baseline:
        before, _ = read_dtb(baseline)
        compared = nodes
        if profile in TSENS_PROFILES:
            compared = {name: dict(props) for name, props in compared.items()}
            for key in TSENS_CHOSEN.values():
                del compared["/chosen"][key]
        if profile == CPUFREQ_PROFILE:
            for key in CPUFREQ_CHOSEN:
                del compared["/chosen"][key]
        if profile in ADC5_28_PROFILES:
            compared, declaration_contract = adc5_28_comparison_nodes(compared)
        if profile in PDC_PROFILES:
            compared, pdc_contract = pdc_comparison_nodes(compared, before, strings)
        require(before.keys() == compared.keys(), "unexpected DT node inventory change")
        for name in before:
            for key in before[name].keys() | compared[name].keys():
                if before[name].get(key) != compared[name].get(key):
                    delta.append((name, key))
        allowed = {("/", "model"), ("/chosen", "tb371fc,qemu-consumer-profile"),
                   (gate, "status"), ("/timer", "interrupts")}
        if profile == CPUFREQ_PROFILE:
            require(before.get(CPUFREQ_L3_NODE, {}).get("status") == b"disabled\0" and
                    nodes.get(CPUFREQ_L3_NODE, {}).get("status") == b"okay\0",
                    "CPUFreq requires the one inherited L3 disabled-to-okay declaration change")
            allowed.add((CPUFREQ_L3_NODE, "status"))
        if component_only:
            allowed.add((FSA4480_NODE, "status"))
        require(set(delta) == allowed, "unscoped topology/IRQ/phandle change")
        old_timer_irqs = struct.unpack(">12I", before[timers[0][0]]["interrupts"])
        timer_cell_delta = [(i, old, new) for i, (old, new) in
                            enumerate(zip(old_timer_irqs, timer_irqs)) if old != new]
        require(timer_cell_delta == [(10, 10, 12)], "only HYP PPI10 to PPI12 may change; retain existing flags")
    result = {"hwen": hwen, "semantic_delta": sorted(delta), "pdc_ram_shim_retained": profile not in PDC_PROFILES,
            "physical_gpio_or_irq_timing_verified": False, "fsa4480_probe_isolated": component_only,
            "hyp_timer_ppi": 12, "timer_declaration_source_sha256": STOCK_TIMER_PROPERTY_SHA,
            "timer_node": timers[0][0], "timer_interrupt_cells": list(timer_irqs),
            "timer_property_sha256": sha(timers[0][1]["interrupts"]),
            "timer_cell_delta": timer_cell_delta,
            "hyp_timer_qom_observed": False,
            "typec_qualified": False, "default_board_profile_qualified": False}
    if pdc_contract is not None:
        result["pdc_reference"] = pdc_contract
    if profile in LLCC_PROFILES:
        result["llcc_reference"] = check_llcc_dtb(nodes, strings)
    if profile == ADC5_PROFILE:
        result["adc5_events_reference"] = check_adc5_dtb(nodes, strings)
    if profile in ADC5_MULTI_PROFILES:
        result["adc5_multi_events_reference"] = check_adc5_multi_dtb(nodes, strings)
    if declaration_contract is not None:
        result["adc5_28_declarations_reference"] = declaration_contract
    if tsens_contract is not None:
        result["tsens_reference"] = tsens_contract
    if cpufreq_contract is not None:
        result["cpufreq_reference"] = cpufreq_contract
    return result


def check_llcc_dtb(nodes, strings):
    require(LLCC_NODE in nodes and effective_status(nodes, LLCC_NODE) == "enabled",
            "LLCC node must remain enabled")
    props = nodes[LLCC_NODE]
    require(set(props) == {"compatible", "reg", "reg-names"}, "LLCC property inventory changed")
    require(strings(props["compatible"]) == ["qcom,sm8250-llcc"], "LLCC compatible differs")
    bases = (0x09200000, 0x09280000, 0x09300000, 0x09380000, 0x09600000)
    require(props["reg"] == b"".join(struct.pack(">4I", 0, base, 0, 0x50000) for base in bases),
            "LLCC bank/broadcast resources differ")
    require(strings(props["reg-names"]) == ["llcc0_base", "llcc1_base", "llcc2_base", "llcc3_base",
                                           "llcc_broadcast_base"], "LLCC resource names differ")
    require(not any(n.startswith(LLCC_NODE + "/") for n in nodes), "LLCC DT children changed")
    return {"node": LLCC_NODE, "bank_bases": list(bases[:4]), "broadcast_base": bases[4],
            "resource_bytes_each": 0x50000, "dt_irq_present": False,
            "physical_bank_count_measured": False, "hardware_version_known": False}


def check_adc5_dtb(nodes, strings):
    require(ADC5_NODE in nodes and effective_status(nodes, ADC5_NODE) == "enabled",
            "ADC5 target must remain enabled")
    props = nodes[ADC5_NODE]
    required = {"compatible", "reg", "#address-cells", "#size-cells", "#io-channel-cells",
                "interrupts", "phandle"}
    require(set(props) == required, "ADC5 target property inventory differs")
    require(strings(props["compatible"]) == ["qcom,spmi-adc5"] and
            props["reg"] == struct.pack(">I", 0x3100) and
            props["interrupts"] == struct.pack(">4I", 0, 0x31, 0, 1),
            "ADC5 SID0/peripheral0x31/rising-edge IRQ contract differs")
    require(props["#address-cells"] == props["#io-channel-cells"] == struct.pack(">I", 1) and
            props["#size-cells"] == struct.pack(">I", 0), "ADC5 address/channel cells differ")
    for channel, label in ((0, "ref_gnd"), (1, "vref_1p25")):
        node = ADC5_NODE + "/channel@" + str(channel)
        require(nodes.get(node) == {"reg": struct.pack(">I", channel),
                                   "qcom,pre-scaling": struct.pack(">2I", 1, 1),
                                   "label": label.encode() + b"\0"},
                "ADC5 reference channel properties differ")
    return {"node": ADC5_NODE, "sid": 0, "peripheral": 0x31, "irq_bit": 0,
            "irq_trigger": "rising", "channels": [0, 1], "prescaling": [1, 1],
            "apids_are_model_reference_mapping": True, "physical_adc_samples_verified": False}


def check_adc5_multi_dtb(nodes, strings):
    endpoints = []
    for sid, apid, hwirq in ADC5_MULTI_ENDPOINTS:
        node = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100"
        require(node in nodes and effective_status(nodes, node) == "enabled",
                "multi ADC5 endpoint must remain enabled")
        props = nodes[node]
        require(set(props) == {"compatible", "reg", "#address-cells", "#size-cells",
                               "#io-channel-cells", "interrupts", "phandle"},
                "multi ADC5 endpoint property inventory differs")
        require(strings(props["compatible"]) == ["qcom,spmi-adc5"] and
                props["reg"] == struct.pack(">I", 0x3100) and
                props["interrupts"] == struct.pack(">4I", sid, 0x31, 0, 1),
                "multi ADC5 SID/peripheral/rising-edge IRQ contract differs")
        require(props["#address-cells"] == props["#io-channel-cells"] == struct.pack(">I", 1) and
                props["#size-cells"] == struct.pack(">I", 0), "multi ADC5 channel cells differ")
        for channel, label in ((0, "ref_gnd"), (1, "vref_1p25")):
            require(nodes.get(node + "/channel@" + str(channel)) == {
                "reg": struct.pack(">I", channel), "qcom,pre-scaling": struct.pack(">2I", 1, 1),
                "label": label.encode() + b"\0"}, "multi ADC5 reference channel properties differ")
        endpoints.append({"node": node, "sid": sid, "peripheral": 0x31, "irq_bit": 0,
                          "irq_trigger": "rising", "reference_apid": apid, "hwirq": hwirq,
                          "channels": [0, 1], "prescaling": [1, 1]})
    return {"endpoints": endpoints, "conversion_order": [list(x) for x in ADC5_MULTI_SEQUENCE],
            "apids_are_model_reference_mapping": True, "physical_adc_samples_verified": False}


def adc5_28_comparison_nodes(nodes):
    """Remove only the eleven exact additions from a comparison copy.

    The original six profiles never enter this normalization. Every original
    node/property still participates in their unchanged whole-tree comparison.
    The frozen declaration-only program and its fixed-baseline CLI stay intact.
    """
    declarations = load("consumer_adc5_declarations", HERE / "adc5_dt_declarations.py")
    additions = declarations.added_nodes()
    for path, props in additions.items():
        require(nodes.get(path) == props, "28-channel added declaration properties differ: " + path)
    inventory = []
    for sid, selector, kind, label in ADC5_28_CHANNELS:
        path = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100/channel@{selector:x}"
        props = nodes.get(path, {})
        require(props.get("reg") == struct.pack(">I", selector) and
                props.get("label") == label.encode() + b"\0", "28-channel selector/label differs")
        inventory.append({"sid": sid, "selector": selector, "node": path, "type": kind, "label": label,
                          "input_attribute": f"in_{kind}_{label}_input",
                          "label_attribute": f"in_{kind}_{label}_label"})
    for sid, count in ((0, 8), (2, 13), (4, 7)):
        parent = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100"
        require(sum(path.rsplit("/", 1)[0] == parent for path in nodes) == count,
                "28-channel immediate child inventory differs")
    compared = {path: props for path, props in nodes.items() if path not in additions}
    return compared, {"channels": inventory, "counts_by_sid": {0: 8, 2: 13, 4: 7},
                      "added_nodes": sorted(additions), "exact_added_properties_checked": True,
                      "expected_revision_reads_by_sid": ADC5_28_REVISION_COUNTS,
                      "reference_revision_bytes": [3, 5], "new_analog_inputs_requested": 0,
                      "runtime_inventory_requires_same_run_observation": True,
                      "physical_adc_samples_or_calibration_verified": False}


def validate_tsens_configuration(config):
    require(type(config) is dict and set(config) == TSENS_CONFIG_KEYS,
            "TSENS synthetic configuration fields differ")
    require(config["provenance"] == "synthetic", "TSENS inputs must be declared synthetic")
    require(all(type(config[key]) is int for key in TSENS_CONFIG_KEYS - {"provenance"}),
            "TSENS synthetic inputs require integers, not booleans or strings")
    version, temperature, mask = (config[key] for key in
                                  ("version_word", "temperature_millicelsius", "boot_enable_mask"))
    require(0 <= version <= 0xffffffff and version >> 28 == 2,
            "TSENS consumer requires an explicit complete v2 reference VERSION word")
    require(100 <= temperature <= 83900 and temperature % 100 == 0,
            "TSENS first-slice temperature must be nonzero 100..83900 mC in steps of 100")
    require(mask == 0xffff, "TSENS class-global boot mask must explicitly cover the 25 DT channels")
    return dict(config)


def tsens_build_configuration(args, enabled):
    values = [getattr(args, name, None) for name in
              ("tsens_reference_version", "tsens_reference_temperature_millicelsius",
               "tsens_reference_boot_enable_mask")]
    if not enabled:
        require(all(value is None for value in values), "TSENS-only inputs require --tsens-reference")
        return None
    require(all(value is not None for value in values), "all three TSENS reference inputs are required")
    return validate_tsens_configuration(dict(zip(
        ("provenance", "version_word", "temperature_millicelsius", "boot_enable_mask"),
        ("synthetic", *values))))


def tsens_compile_definitions(config):
    if config is None:
        return []
    config = validate_tsens_configuration(config)
    return [f"-DCONSUMER_TSENS_REFERENCE_VERSION={config['version_word']}",
            f"-DCONSUMER_TSENS_REFERENCE_TEMPERATURE={config['temperature_millicelsius']}",
            f"-DCONSUMER_TSENS_REFERENCE_BOOT_MASK={config['boot_enable_mask']}"]


def check_tsens_dtb(nodes, strings):
    chosen = nodes.get("/chosen", {})
    raw = {key: chosen.get(prop) for key, prop in TSENS_CHOSEN.items()}
    require(raw["provenance"] == b"synthetic\0", "TSENS DT must identify synthetic inputs")
    require(all(type(raw[key]) is bytes and len(raw[key]) == 4 for key in
                TSENS_CONFIG_KEYS - {"provenance"}), "TSENS DT reference cells are not complete DWORDs")
    config = validate_tsens_configuration({"provenance": "synthetic", **{
        key: struct.unpack(">I", raw[key])[0] for key in TSENS_CONFIG_KEYS - {"provenance"}}})
    controllers = []
    for controller, (tm, srot, count, uplow, critical) in enumerate(TSENS_CONTROLLERS):
        node = f"/soc@0/thermal-sensor@{tm:x}"
        props = nodes.get(node, {})
        require(effective_status(nodes, node) == "enabled" and set(props) == {
            "compatible", "reg", "#qcom,sensors", "interrupts", "interrupt-names",
            "#thermal-sensor-cells", "phandle"}, "TSENS provider property inventory differs")
        require(strings(props["compatible"]) == ["qcom,sm8250-tsens", "qcom,tsens-v2"] and
                props["reg"] == struct.pack(">8I", 0, tm, 0, 0x1ff, 0, srot, 0, 0x1ff) and
                props["#qcom,sensors"] == struct.pack(">I", count) and
                props["#thermal-sensor-cells"] == struct.pack(">I", 1) and
                props["interrupts"] == struct.pack(">6I", 0, uplow, 4, 0, critical, 4) and
                strings(props["interrupt-names"]) == ["uplow", "critical"] and
                type(props["phandle"]) is bytes and len(props["phandle"]) == 4,
                "TSENS provider cells or resources differ")
        phandle = struct.unpack(">I", props["phandle"])[0]
        require(phandle > 0 and phandle not in [row["phandle"] for row in controllers],
                "TSENS provider phandle is missing or duplicated")
        controllers.append({"controller": controller, "node": node, "phandle": phandle,
                            "tm_base": tm, "srot_base": srot, "channels": count})
    zones = []
    for controller, channel, name in TSENS_ZONES:
        node = "/thermal-zones/" + name
        props = nodes.get(node, {})
        phandle = controllers[controller]["phandle"]
        require(effective_status(nodes, node) == "enabled" and
                props.get("thermal-sensors") == struct.pack(">2I", phandle, channel) and
                props.get("polling-delay-passive") == struct.pack(">I", 250) and
                "polling-delay" not in props, "TSENS zone mapping or polling declaration differs")
        zones.append({"controller": controller, "channel": channel, "type": name,
                      "node": node, "phandle": phandle})
    provider_handles = {row["phandle"] for row in controllers}
    mapped = {name for name, props in nodes.items() if
              type(props.get("thermal-sensors")) is bytes and len(props["thermal-sensors"]) >= 4 and
              struct.unpack(">I", props["thermal-sensors"][:4])[0] in provider_handles}
    require(mapped == {row["node"] for row in zones}, "TSENS DT zone inventory is not exactly 25")
    return {"configuration": config, "controllers": controllers, "zones": zones, "zone_count": 25,
            "mapping_basis": "unique type + DT provider/channel + observed provider binding",
            "zone_provider_symlink_assumed": False, "physical_version_known": False,
            "physical_temperature_or_calibration_verified": False}


def cpufreq_gunzip(data, limit, label):
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    raw = decoder.decompress(data, limit + 1)
    require(len(raw) <= limit and decoder.eof and not decoder.unconsumed_tail and
            not decoder.unused_data, label + " is oversized, truncated or concatenated")
    return raw


def cpufreq_integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, label + " is not a bounded integer")
    return value


def check_l3_icc_diagnostic_inputs(record, enabled, *, msm_inputs=False):
    """Bind one producer source declaration; do not reread its private receipts."""
    require(type(enabled) is bool, "L3 ICC diagnostic input selection must be a bool")
    require(type(record) is dict, "L3 ICC diagnostic input requires a bundle record")
    if not enabled:
        require("diagnostic_profile" not in record,
                "diagnostic kernel inputs require explicit L3 ICC diagnostic selection")
        return None
    require(msm_inputs is True and record.get("module_profile") == MSM_MODULE_PROFILE and
            record.get("diagnostic_profile") == L3_ICC_DIAGNOSTIC_PROFILE,
            "L3 ICC diagnostic inputs require the exact MSM28 diagnostic profile")
    producer = record.get("producer")
    require(type(producer) is dict and type(producer.get("files")) is dict,
            "L3 ICC diagnostic producer source declarations are missing")
    sources = {}
    for path, wanted in L3_ICC_DIAGNOSTIC_SOURCES.items():
        actual = producer["files"].get(path)
        require(type(actual) is dict and set(actual) == {"bytes", "sha256", "mode"} and
                type(actual["bytes"]) is int and actual == wanted,
                "L3 ICC diagnostic producer source declaration differs: " + path)
        sources[path] = dict(actual)
    preflight = record.get("source_only_preflight")
    require(type(preflight) is dict and set(preflight) == {"bytes", "sha256", "mode"} and
            type(preflight["bytes"]) is int and 0 < preflight["bytes"] <= 16 * 1024 * 1024 and
            type(preflight["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", preflight["sha256"]) is not None and
            type(preflight["mode"]) is str and re.fullmatch(r"[0-7]{4}", preflight["mode"]) is not None,
            "L3 ICC diagnostic producer preflight identity is incomplete")
    inventory = record.get("source_only_inventory_sha256")
    require(type(inventory) is str and re.fullmatch(r"[0-9a-f]{64}", inventory) is not None,
            "L3 ICC diagnostic source inventory identity is incomplete")
    return {
        "schema": "tb371fc-l3-icc-diagnostic-inputs-v1",
        "diagnostic_profile": L3_ICC_DIAGNOSTIC_PROFILE,
        "module_profile": MSM_MODULE_PROFILE,
        "producer_source_declarations": sources,
        "producer_source_only_preflight": dict(preflight),
        "producer_source_only_inventory_sha256": inventory,
        "producer_contract_base_operations": 43, "producer_contract_total_operations": 44,
        "producer_contract_appended_sequence": 44,
        "consumer_producer_source_bytes_read": False, "consumer_preflight_receipt_read": False,
        "consumer_operation_receipts_reverified": False, "consumer_kernel_source_reverified": False,
        "native_l3_diagnostic_observed": False, "physical_or_guest_qualification": False,
    }


def l3_icc_input_options(diagnostic, memory_snapshot):
    """Explicit exclusive input selectors; never QEMU arguments or PID1 macros."""
    require(type(diagnostic) is bool and type(memory_snapshot) is bool and
            not (diagnostic and memory_snapshot),
            "L3 ICC input selections must be exclusive booleans")
    return ({"l3_icc_diagnostic_inputs": True} if diagnostic else
            {"l3_icc_memory_snapshot_inputs": True} if memory_snapshot else {})


def l3_icc_memory_extract_configuration(enabled, profile, *, memory_inputs, native_mdss):
    """Select consumer transport explicitly; no source or endpoint is read here."""
    require(type(enabled) is bool, "L3 memory extraction selection must be a bool")
    if not enabled:
        return None
    require(memory_inputs is True and native_mdss is True and
            profile == CPUFREQ_PROFILE and profile in ADC5_MULTI_PROFILES,
            "L3 memory extraction requires memory inputs, CPUFreq, native MDSS and ADC multi")
    return {
        "schema": "tb371fc-l3-icc-memory-extract-configuration-v1",
        "profile": CPUFREQ_PROFILE, "diagnostic_profile": L3_ICC_MEMORY_SNAPSHOT_PROFILE,
        "compile_definition": L3_ICC_MEMORY_EXTRACT_MACRO + "=1",
        "transport_schema": "tb371fc-l3-memory-hex-transport-v1",
        "transport_marker": "TB371FC_L3_ICC_MEMORY_HEX_V1",
        "source_identities": {name: dict(value) for name, value in L3_ICC_MEMORY_EXTRACT_SOURCES.items()},
        "snapshot_name": L3_ICC_MEMORY_EXTRACT_SNAPSHOT, "snapshot_bytes_limit": 73823,
        "post_complete_transport_only": True, "live_seq0_associated": False,
        "complete_capture_proven": False, "icc_causality_proven": False,
        "physical_or_guest_qualification": False,
    }


def reject_l3_icc_memory_compile_override(arguments):
    """The one new macro belongs to the explicit selector, not --cc-arg."""
    require(not any(type(value) is str and L3_ICC_MEMORY_EXTRACT_MACRO in value
                    for value in arguments),
            "L3 memory extraction macro cannot be defined or revoked through --cc-arg")


def l3_icc_memory_extract_capture(artifacts=None, build_record=None):
    expected = {HERE / name: value for name, value in L3_ICC_MEMORY_EXTRACT_SOURCES.items()}
    if artifacts is not None:
        expected[artifacts / "init"] = build_record["l3_icc_memory_snapshot_extract_init"]
        expected[artifacts / "build.json"] = identity(artifacts / "build.json")
        require(json.loads(read_verified_bytes(artifacts / "build.json")) == build_record,
                "L3 memory extraction retained build record differs")
    return {str(path): native_qbw_snapshot(path, value) for path, value in expected.items()}


def verify_l3_icc_memory_extract_capture(capture, *, artifacts=None):
    paths = {str(HERE / name) for name in L3_ICC_MEMORY_EXTRACT_SOURCES}
    if artifacts is not None:
        paths.update(str(artifacts / name) for name in ("init", "build.json"))
    require(type(capture) is dict and set(capture) == paths,
            "L3 memory extraction source/input capture is incomplete")
    for name, wanted in L3_ICC_MEMORY_EXTRACT_SOURCES.items():
        require(capture[str(HERE / name)]["identity"] == wanted,
                "L3 memory extraction source capture differs from fixed reviewed bytes")
    for path, before in capture.items():
        require(native_qbw_snapshot(Path(path), before["identity"]) == before,
                "L3 memory extraction current named input inode/content changed")


def bind_l3_icc_memory_extract(enabled, profile, build_record, artifacts, *, memory_inputs, native_mdss):
    config = l3_icc_memory_extract_configuration(
        enabled, profile, memory_inputs=memory_inputs, native_mdss=native_mdss)
    require(type(build_record) is dict, "L3 memory extraction build record is not an object")
    if config is None:
        require(not any(key in build_record for key in L3_ICC_MEMORY_EXTRACT_FIELDS),
                "L3 memory extraction build fields require explicit selection")
        return None
    require(json.dumps(build_record.get("l3_icc_memory_snapshot_extract_configuration"), sort_keys=True) ==
            json.dumps(config, sort_keys=True), "L3 memory extraction build/run configuration differs")
    require(not any(key in build_record for key in L3_ICC_MEMORY_EXTRACT_FIELDS[2:]),
            "L3 memory extraction build cannot claim runtime capture or results")
    inputs = build_record.get("inputs")
    require(type(inputs) is dict and json.dumps(inputs.get("init_source"), sort_keys=True) ==
            json.dumps(L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"], sort_keys=True),
            "L3 memory extraction build init source differs from fixed reviewed bytes")
    commands = build_record.get("commands")
    require(type(commands) is list, "L3 memory extraction compile command is absent")
    compile_rows = [row for row in commands if type(row) is dict and row.get("name") == "compile-init"]
    require(len(compile_rows) == 1 and type(compile_rows[0].get("exit_code")) is int and
            compile_rows[0]["exit_code"] == 0 and type(compile_rows[0].get("argv")) is list and
            all(type(word) is str for word in compile_rows[0]["argv"]),
            "L3 memory extraction requires one successful declared init compile")
    argv = compile_rows[0]["argv"]
    require([word for word in argv if L3_ICC_MEMORY_EXTRACT_MACRO in word] ==
            ["-D" + L3_ICC_MEMORY_EXTRACT_MACRO + "=1"] and
            argv.count(str(HERE / "mm8013_ktz_consumer_init.c")) == 1 and
            argv.count("-o") == 1 and argv[argv.index("-o") + 1:] == [str(artifacts / "init")],
            "L3 memory extraction compile source, macro or output differs")
    init, _ = read_observation_snapshot(artifacts / "init", 1024 * 1024, "L3 memory extraction init")
    init_identity = native_qbw_elf(init)
    artifact_record = build_record.get("artifacts")
    require(type(artifact_record) is dict, "L3 memory extraction artifact identities are absent")
    require(json.dumps(build_record.get("l3_icc_memory_snapshot_extract_init"), sort_keys=True) ==
            json.dumps(init_identity, sort_keys=True) and
            json.dumps(artifact_record.get("init"), sort_keys=True) ==
            json.dumps(init_identity, sort_keys=True), "L3 memory extraction init ELF identity differs")
    l3_icc_memory_extract_capture()  # Fixed reviewed sources, not trust-on-first-use identities.
    return config


def retain_l3_icc_memory_extract(record, observation, out, artifacts, bundle_raw, capture):
    """Decode only the original runtime serial snapshot; never reread a substitute."""
    result = {
        "schema": "tb371fc-l3-icc-memory-extract-result-v1",
        "diagnostic_available": False, "retained_inputs_verified": False,
        "retained_serial_verified": False, "retained_snapshot_verified": False,
        "qualified": False, "runtime_qualified": False, "physical_qualified": False,
        "live_seq0_associated": False, "complete_capture_proven": False,
        "icc_causality_proven": False, "synchronous_console_cause_proven": False,
    }
    record["l3_icc_memory_snapshot_extract_result"] = result
    if observation is None:
        result["error"] = {"code": "original-runtime-serial-snapshot-unavailable"}
        return False
    decoder = None
    try:
        require(type(observation) is tuple and len(observation) == 2 and
                type(observation[0]) is bytes and type(observation[1]) is dict and
                bundle_raw is not None, "L3 memory extraction lacks original inputs")
        serial, serial_identity = observation
        require(type(serial_identity.get("bytes")) is int and serial_identity["bytes"] == len(serial) and
                serial_identity.get("sha256") == sha(serial), "L3 memory extraction serial identity differs")
        verify_l3_icc_memory_extract_capture(capture, artifacts=artifacts)
        path = HERE / L3_ICC_MEMORY_EXTRACT_TRANSPORT
        raw, _ = read_observation_snapshot(path, 1024 * 1024, "L3 memory transport source")
        require({"bytes": len(raw), "sha256": sha(raw)} ==
                L3_ICC_MEMORY_EXTRACT_SOURCES[L3_ICC_MEMORY_EXTRACT_TRANSPORT],
                "L3 memory transport source differs from fixed reviewed bytes")
        decoder = load_guard("consumer_l3_icc_memory_transport", raw, path)
        report, snapshot = decoder.decode_transport(serial)
        require(type(report) is dict and report.get("schema") == "tb371fc-l3-memory-hex-transport-v1" and
                report.get("transport_complete") is True and report.get("snapshot_format_valid") is True and
                all(report.get(key) is False for key in (
                    "qualified", "snapshot_timestamp_available", "live_seq0_associated",
                    "source_or_binary_identity_authenticated", "icc_causality_proven",
                    "complete_capture_proven", "runtime_qualified", "physical_qualified",
                    "raw_snapshot_or_serial_in_report")) and
                type(snapshot) is bytes and 0 < len(snapshot) <= 73823 and
                report.get("snapshot_identity") == {"bytes": len(snapshot), "sha256": sha(snapshot)} and
                report.get("serial_identity", {}).get("bytes") == len(serial) and
                report.get("serial_identity", {}).get("sha256") == sha(serial),
                "L3 memory transport result contract differs")
        result.update(serial_identity=serial_identity, transport=report,
                      snapshot={"name": L3_ICC_MEMORY_EXTRACT_SNAPSHOT, **report["snapshot_identity"]})
        destination = out / L3_ICC_MEMORY_EXTRACT_SNAPSHOT
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            require(stream.write(snapshot) == len(snapshot), "L3 memory snapshot write was incomplete")
        snapshot_capture = native_qbw_snapshot(destination, report["snapshot_identity"])
        verify_retained_observation(out / "serial.log", serial, PDC_TRACE_MAX_BYTES, "L3 memory original serial")
        verify_cpufreq_bundle_retained(artifacts / "icc-bundle", bundle_raw)
        verify_l3_icc_memory_extract_capture(capture, artifacts=artifacts)
        require(native_qbw_snapshot(destination, report["snapshot_identity"]) == snapshot_capture,
                "L3 memory recovered snapshot inode/content changed")
        require(len(json.dumps(result, sort_keys=True).encode("utf-8")) <= 16 * 1024,
                "L3 memory finite result budget exceeded")
        result.update(diagnostic_available=True, retained_inputs_verified=True,
                      retained_serial_verified=True, retained_snapshot_verified=True)
        return True
    except (OSError, ValueError) as exc:
        if decoder is not None and isinstance(exc, decoder.TransportError):
            result["error"] = dict(exc.details)
        else:
            result["error"] = {"code": "input-or-retention-rejected", "detail": str(exc)[:240]}
        return False



def l3_icc_trace_window_configuration(enabled, profile, *, native_venus):
    """Select only a diagnostic; the retained kernel may not provide tracefs."""
    require(type(enabled) is bool, "L3 ICC trace-window selection must be a bool")
    if not enabled:
        return None
    require(native_venus is True and profile == CPUFREQ_PROFILE,
            "L3 ICC trace-window observation requires the complete native Venus CPUFreq cohort")
    return {
        "schema": "tb371fc-l3-icc-trace-window-configuration-v1",
        "compile_definition": L3_ICC_TRACE_WINDOW_MACRO + "=1",
        "source_identities": {name: dict(value) for name, value in L3_ICC_TRACE_WINDOW_SOURCES.items()},
        "module_count": 32, "prepare_windows": 3, "transition_windows": 6, "markers": 18,
        "trace_clock": "global", "timestamp_unit": "rounded-microseconds",
        "trace_bytes_limit": 16 * 1024, "trace_lines_limit": 512,
        "wire_bytes_limit": 128 * 1024, "wire_records_limit": 224,
        "raw_capture_bytes_limit": 44 * 1024, "report_bytes_limit": 128 * 1024,
        "wire_name": L3_ICC_TRACE_WINDOW_WIRE, "trace_name": L3_ICC_TRACE_WINDOW_TRACE,
        "original_normal_serial_only": True, "additional_launch_fds": 0,
        "kernel_event_availability_proven": False, "qualified": False,
        "icc_causality_proven": False, "strict_l3_qualified": False,
        "qemu_mmio_time_associated": False, "physical_or_guest_qualification": False,
    }


def reject_l3_icc_trace_window_compile_override(arguments):
    require(not any(type(value) is str and L3_ICC_TRACE_WINDOW_MACRO in value for value in arguments),
            "L3 ICC trace-window macro cannot be defined or revoked through --cc-arg")


def _l3_icc_trace_window_read(path, maximum, *, wanted=None, normal_serial=False):
    """Bind a bounded read to its initial FD; extra serial lifetime errors defer."""
    path = Path(path)
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    def stamp(value):
        return {key: getattr(value, key) for key in fields}
    require(type(normal_serial) is bool and type(maximum) is int,
            "L3 ICC trace-window private capture arguments differ")
    before = path.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= maximum,
            "L3 ICC trace-window input/output must be a bounded regular file")
    if not normal_serial:
        require(before.st_nlink == 1, "L3 ICC trace-window requires a single-link regular file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode) and 0 <= opened.st_size <= maximum,
                "serial log must be a bounded regular file" if normal_serial else
                "L3 ICC trace-window opened file is not bounded and regular")
        if not normal_serial:
            require(stamp(opened) == stamp(before),
                    "L3 ICC trace-window opened file differs from its name")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    # Preserve exactly the old normal snapshot's read-stability predicates.
    old_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    require(all(getattr(opened, key) == getattr(after, key) for key in old_fields) and
            len(raw) == after.st_size and len(raw) <= maximum,
            "serial log changed while its snapshot was read" if normal_serial else
            "L3 ICC trace-window input/output changed during its bounded read")
    actual = {"bytes": len(raw), "sha256": sha(raw)}
    require(wanted is None or same_json(actual, wanted),
            "L3 ICC trace-window named input/output identity differs")
    # This receipt always names the FD that produced raw, never a later reopen.
    captured = {"identity": actual, "stat": stamp(opened)}
    try:
        named = path.stat(follow_symlinks=False)
        require(stamp(before) == stamp(opened) == stamp(after) == stamp(named) and
                opened.st_nlink == 1 and named.st_nlink == 1,
                "L3 ICC trace-window named/FD content or single-link lifetime changed")
    except (OSError, ValueError) as exc:
        if not normal_serial:
            raise
        captured["capture_error"] = str(exc)[:240]
    return raw, captured


def l3_icc_trace_window_capture(artifacts=None, build_record=None):
    expected = {HERE / name: (value, 1024 * 1024) for name, value in L3_ICC_TRACE_WINDOW_SOURCES.items()}
    if artifacts is not None:
        require(type(build_record) is dict, "L3 ICC trace-window requires the original build record")
        expected[artifacts / "init"] = (build_record["l3_icc_trace_window_init"], 1024 * 1024)
        expected[artifacts / "build.json"] = (None, 1024 * 1024)
        expected[artifacts / "initramfs.cpio.gz"] = (
            build_record["artifacts"]["initramfs.cpio.gz"], CPUFREQ_BUNDLE_MAX_BYTES)
    result = {}
    for path, (wanted, maximum) in expected.items():
        raw, captured = _l3_icc_trace_window_read(path, maximum, wanted=wanted)
        if artifacts is not None and path == artifacts / "build.json":
            require(same_json(json.loads(raw, object_pairs_hook=unique_json_fields), build_record),
                    "L3 ICC trace-window retained build record differs")
        result[str(path)] = captured
    return result


def verify_l3_icc_trace_window_capture(capture, *, artifacts=None, build_record=None):
    require(type(capture) is dict, "L3 ICC trace-window source/input capture is incomplete")
    current = l3_icc_trace_window_capture(artifacts, build_record)
    require(set(capture) == set(current) and same_json(current, capture),
            "L3 ICC trace-window retained source/input inode, links or content changed")


def l3_icc_trace_window_serial_capture(path, original):
    require(type(original) is bytes and len(original) <= PDC_TRACE_MAX_BYTES,
            "L3 ICC trace-window original serial is not bounded immutable bytes")
    raw, captured = _l3_icc_trace_window_read(
        path, PDC_TRACE_MAX_BYTES, wanted={"bytes": len(original), "sha256": sha(original)})
    require(raw == original, "L3 ICC trace-window named serial differs from the original tuple")
    return captured


def verify_l3_icc_trace_window_serial_capture(path, original, capture):
    require(type(capture) is dict and set(capture) == {"identity", "stat"} and
            same_json(l3_icc_trace_window_serial_capture(path, original), capture),
            "L3 ICC trace-window original normal serial inode, links or content changed")


def bind_l3_icc_trace_window(enabled, profile, build_record, artifacts, *, native_venus):
    config = l3_icc_trace_window_configuration(enabled, profile, native_venus=native_venus)
    require(type(build_record) is dict, "L3 ICC trace-window build record is not an object")
    if config is None:
        require(not any(key in build_record for key in L3_ICC_TRACE_WINDOW_FIELDS),
                "L3 ICC trace-window metadata requires explicit selection")
        return None
    require(same_json(build_record.get("l3_icc_trace_window_configuration"), config),
            "L3 ICC trace-window build/run configuration differs")
    require(not any(key in build_record for key in L3_ICC_TRACE_WINDOW_FIELDS[2:]),
            "L3 ICC trace-window build cannot claim runtime capture or results")
    require(type(build_record.get("native_venus_plan")) is dict and
            type(build_record["native_venus_plan"].get("selected_module_count")) is int and
            build_record["native_venus_plan"]["selected_module_count"] == 32,
            "L3 ICC trace-window requires the admitted unchanged N32 cohort")
    inputs = build_record.get("inputs")
    require(type(inputs) is dict and same_json(inputs.get("init_source"),
            L3_ICC_TRACE_WINDOW_SOURCES["mm8013_ktz_consumer_init.c"]),
            "L3 ICC trace-window init source differs from fixed reviewed bytes")
    commands = build_record.get("commands")
    require(type(commands) is list, "L3 ICC trace-window compile command is absent")
    compiled = [row for row in commands if type(row) is dict and row.get("name") == "compile-init"]
    require(len(compiled) == 1 and type(compiled[0].get("exit_code")) is int and
            compiled[0]["exit_code"] == 0 and type(compiled[0].get("argv")) is list and
            all(type(word) is str for word in compiled[0]["argv"]),
            "L3 ICC trace-window requires one successful declared init compile")
    argv = compiled[0]["argv"]
    require([word for word in argv if L3_ICC_TRACE_WINDOW_MACRO in word] ==
            ["-D" + L3_ICC_TRACE_WINDOW_MACRO + "=1"] and
            argv.count(str(HERE / "mm8013_ktz_consumer_init.c")) == 1 and
            argv.count("-o") == 1 and argv[argv.index("-o") + 1:] == [str(artifacts / "init")],
            "L3 ICC trace-window compile source, macro or output differs")
    init, _ = read_observation_snapshot(artifacts / "init", 1024 * 1024, "L3 ICC trace-window init")
    init_identity = native_qbw_elf(init)
    require(same_json(build_record.get("l3_icc_trace_window_init"), init_identity) and
            type(build_record.get("artifacts")) is dict and
            same_json(build_record["artifacts"].get("init"), init_identity),
            "L3 ICC trace-window compiled init identity differs")
    l3_icc_trace_window_capture()
    return config


def _l3_icc_trace_window_report_bound(result):
    raw = (json.dumps({"l3_icc_trace_window_result": result}, sort_keys=True, indent=2,
                      ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
    require(len(raw) <= 128 * 1024, "L3 ICC trace-window pretty report exceeds 128 KiB")
    return raw


def retain_l3_icc_trace_window(record, observation, out, artifacts, build_record,
                               bundle_raw, capture, serial_capture):
    """Use the original normal serial tuple after every pre-existing retainer."""
    result = {
        "schema": "tb371fc-l3-icc-trace-window-retention-v1",
        "diagnostic_available": False, "verification_completed": False,
        "retained_inputs_verified": False, "retained_serial_verified": False,
        "retained_outputs_verified": False, "original_normal_serial_only": True,
        "runtime_fd_inode_independently_reverified": False,
        "qualified": False, "icc_causality_proven": False, "strict_l3_qualified": False,
        "qemu_mmio_time_associated": False, "physical_or_guest_qualification": False,
    }
    record["l3_icc_trace_window_result"] = result
    if observation is None:
        result["error"] = {"code": "original-normal-runtime-serial-unavailable"}
        return False
    try:
        if type(serial_capture) is dict:
            _l3_icc_trace_window_report_bound({**result, "serial_capture": serial_capture})
            result["serial_capture"] = serial_capture
        require(type(observation) is tuple and len(observation) == 2 and
                type(observation[0]) is bytes and type(observation[1]) is dict and
                type(build_record) is dict and isinstance(bundle_raw, dict),
                "L3 ICC trace-window lacks original bounded runtime inputs")
        serial, serial_identity = observation
        require(type(serial_identity.get("bytes")) is int and serial_identity["bytes"] == len(serial) and
                serial_identity.get("sha256") == sha(serial) and len(serial) <= PDC_TRACE_MAX_BYTES,
                "L3 ICC trace-window original serial identity differs")
        verify_l3_icc_trace_window_capture(capture, artifacts=artifacts, build_record=build_record)
        verify_l3_icc_trace_window_serial_capture(out / "serial.log", serial, serial_capture)
        path = HERE / L3_ICC_TRACE_WINDOW_DECODER
        raw, current = _l3_icc_trace_window_read(path, 1024 * 1024,
            wanted=L3_ICC_TRACE_WINDOW_SOURCES[path.name])
        require(same_json(current, capture[str(path)]),
                "L3 ICC trace-window decoder lifetime differs from its initial capture")
        decoder = load_guard("consumer_l3_icc_trace_window", raw, path)
        decoded = decoder.decode_l3_icc_trace_window(serial)
        require(type(decoded) is dict and set(decoded) == {"wire", "trace", "report"},
                "L3 ICC trace-window decoder return shape differs")
        wire, trace, report = decoded["wire"], decoded["trace"], decoded["report"]
        require(type(wire) is bytes and 0 < len(wire) <= 128 * 1024 and
                type(trace) is bytes and len(trace) <= 16 * 1024 and type(report) is dict and
                report.get("schema") == "tb371fc-l3-icc-trace-window-result-v1" and
                report.get("transport_complete") is True and report.get("diagnostic_available") is True and
                type(report.get("observation_complete")) is bool and
                report.get("wire_identity") == {"bytes": len(wire), "sha256": sha(wire)} and
                report.get("manifest_sha256") == build_record["icc_kernel_bundle"]["manifest"]["sha256"] and
                all(report.get(key) is False for key in (
                    "qualified", "runtime_qualified", "physical_qualified", "icc_causality_proven",
                    "icc_global_synced_observed", "provider_sync_callback_proven", "qemu_mmio_time_associated",
                    "strict_l3_qualified", "firmware_loading_qualified", "native_probe_qualified",
                    "path_pointer_identity_observed", "atomic_snapshot")),
                "L3 ICC trace-window decoded transport or qualification contract differs")
        outputs = {L3_ICC_TRACE_WINDOW_WIRE: wire, L3_ICC_TRACE_WINDOW_TRACE: trace}
        completed = {**result, "serial_identity": serial_identity, "serial_capture": serial_capture,
                     "observation": report,
                     "outputs": {name: {"bytes": len(value), "sha256": sha(value)}
                                 for name, value in outputs.items()}}
        _l3_icc_trace_window_report_bound(completed)
        output_capture = {}
        for name, value in outputs.items():
            destination = out / name
            fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                require(stream.write(value) == len(value), "L3 ICC trace-window output write was incomplete")
            _, output_capture[name] = _l3_icc_trace_window_read(destination, 128 * 1024,
                wanted=completed["outputs"][name])
        verify_cpufreq_bundle_retained(artifacts / "icc-bundle", bundle_raw)
        verify_l3_icc_trace_window_capture(capture, artifacts=artifacts, build_record=build_record)
        verify_l3_icc_trace_window_serial_capture(out / "serial.log", serial, serial_capture)
        for name, before in output_capture.items():
            _, current = _l3_icc_trace_window_read(out / name, 128 * 1024,
                wanted=completed["outputs"][name])
            require(same_json(current, before),
                    "L3 ICC trace-window output inode, links or content changed after write")
        completed.update(diagnostic_available=True, retained_inputs_verified=True,
                         retained_serial_verified=True, retained_outputs_verified=True,
                         output_capture=output_capture, verification_completed=report["observation_complete"])
        _l3_icc_trace_window_report_bound(completed)
        result.update(completed)
        return result["verification_completed"]
    except (OSError, ValueError, UnicodeError, KeyError, TypeError) as exc:
        result["error"] = {"code": "trace-window-input-or-retention-rejected", "detail": str(exc)[:240]}
        return False


def venus_core_producer_sources(record):
    """Choose one entire declared source group, never a per-file hybrid."""
    producer = record.get("producer")
    files = producer.get("files") if type(producer) is dict else None
    require(type(files) is dict, "Venus producer source declarations are missing")
    actual = {name: files.get(name) for name in VENUS_CORE_PRODUCER_SOURCES}
    for expected in (VENUS_CORE_PRODUCER_SOURCES, L3_ICC_TRACE_EVENTS_PRODUCER_SOURCES):
        if same_json(actual, expected):
            if expected is VENUS_CORE_PRODUCER_SOURCES:
                require("trace_events_profile" not in record and
                        L3_ICC_TRACE_EVENTS_FIELD not in record,
                        "old Venus source cohort forbids orphan trace declarations")
            else:
                require(record.get("trace_events_profile") == L3_ICC_TRACE_EVENTS_PROFILE and
                        type(record.get(L3_ICC_TRACE_EVENTS_FIELD)) is dict,
                        "trace source cohort requires its separate trace receipt")
            return expected
    require(False, "Venus producer sources are neither complete fixed cohort")


def _l3_icc_trace_events_expectations(claim):
    """Check the fixed finite BEFORE declarations; this is not Kconfig execution."""
    policy = L3_ICC_TRACE_EVENTS_POLICY
    fixed = {**policy["baseline_configuration"], **policy["baseline_context"]}
    catalog = (set(policy["enabled"]) | set(policy["disabled"]) |
               set(policy["conditional_disabled"]) | set(policy["unchanged_absent"]))
    keys = set(fixed) | set(policy["conditional_context"]) | catalog
    declared = claim.get("baseline_configuration")
    require(type(declared) is dict and set(declared) == keys,
            "trace baseline declaration key set differs")
    before = {}
    for name, row in declared.items():
        require(type(row) is dict and set(row) == {"present", "value"} and
                type(row["present"]) is bool and
                (row["value"] is None or type(row["value"]) is str) and
                row["present"] is (row["value"] is not None),
                "trace baseline value/presence type differs")
        before[name] = row["value"]
    require(all(before[name] == value for name, value in fixed.items()),
            "trace fixed baseline value/absence differs")
    context = {name: before[name] for name in policy["conditional_context"]}
    for name, value in context.items():
        allowed = (None, "n", "m", "y") if name in policy["module_context"] else (None, "n", "y")
        require(value in allowed, "trace finite baseline context differs")
    require(not any(context["CONFIG_KUNIT"] in ("m", "y") and context[name] == "y"
                    for name in policy["blocked_kunit_sanitizers"]),
            "trace active KUnit/sanitizer combination is outside the fixed closure")
    require(all(before[name] is None for name in catalog - {"CONFIG_FTRACE"}),
            "trace newly visible symbol was not absent in BEFORE")
    module_on = lambda name: context[name] in ("m", "y")
    ath = context["CONFIG_WLAN_VENDOR_ATH"] == "y"
    visible = {
        "CONFIG_BLK_DEV_IO_TRACE": context["CONFIG_SYSFS"] == context["CONFIG_BLOCK"] == "y",
        "CONFIG_PROFILE_ALL_BRANCHES": context["CONFIG_FORTIFY_SOURCE"] != "y",
        "CONFIG_GCOV_PROFILE_FTRACE": context["CONFIG_GCOV_KERNEL"] == "y",
        "CONFIG_DEBUG_PAGE_REF": context["CONFIG_DEBUG_KERNEL"] == "y",
        "CONFIG_NET_DROP_MONITOR": context["CONFIG_NET"] == context["CONFIG_INET"] == "y",
        "CONFIG_SAMPLE_TRACE_EVENTS": context["CONFIG_SAMPLES"] == "y",
        "CONFIG_SAMPLE_TRACE_CUSTOM_EVENTS": context["CONFIG_SAMPLES"] == "y",
        "CONFIG_SAMPLE_TRACE_PRINTK": context["CONFIG_SAMPLES"] == "y",
        "CONFIG_SAMPLE_TRACE_ARRAY": context["CONFIG_SAMPLES"] == "y",
        "CONFIG_MAC80211_MESSAGE_TRACING": module_on("CONFIG_MAC80211"),
        "CONFIG_BATMAN_ADV_TRACING": module_on("CONFIG_BATMAN_ADV"),
        "CONFIG_ATH_TRACEPOINTS": ath and context["CONFIG_ATH_DEBUG"] == "y",
        "CONFIG_ATH5K_TRACER": ath and module_on("CONFIG_ATH5K"),
        "CONFIG_ATH6KL_TRACING": ath and module_on("CONFIG_ATH6KL"),
        "CONFIG_ATH10K_TRACING": ath and module_on("CONFIG_ATH10K"),
        "CONFIG_ATH11K_TRACING": ath and module_on("CONFIG_ATH11K"),
        "CONFIG_ATH12K_TRACING": ath and module_on("CONFIG_ATH12K"),
        "CONFIG_WIL6210_TRACING": ath and module_on("CONFIG_WIL6210"),
        "CONFIG_BRCM_TRACING": module_on("CONFIG_BRCMSMAC") or module_on("CONFIG_BRCMFMAC"),
        "CONFIG_QCOM_PMIC_PDCHARGER_ULOG": module_on("CONFIG_RPMSG"),
        "CONFIG_STM_SOURCE_FTRACE": module_on("CONFIG_STM"),
        "CONFIG_IWLWIFI_DEVICE_TRACING": module_on("CONFIG_IWLWIFI"),
    }
    require(set(visible) == set(policy["conditional_disabled"]),
            "trace conditional policy key set differs")
    effective = {**fixed, **context}
    effective.update(dict.fromkeys(policy["enabled"], "y"))
    effective.update(dict.fromkeys(policy["disabled"], "n"))
    effective.update({name: "n" if active else None for name, active in visible.items()})
    effective.update(dict.fromkeys(policy["unchanged_absent"], None))
    # Existing operation-44 OSM_L3 request, not a tracing request.
    effective["CONFIG_INTERCONNECT_QCOM_OSM_L3"] = "y"
    requested = dict(policy["requested_changes"])
    if module_on("CONFIG_IWLWIFI"):
        requested.update(policy["conditional_requests"])
    delta = {name: {"from": before[name], "to": effective[name]}
             for name in sorted(catalog) if before[name] != effective[name]}
    require(all(same_json(delta.get(name), row) for name, row in requested.items()),
            "trace fixed request/closure differs")
    return before, effective, requested, delta


def check_l3_icc_trace_events_inputs(record, raw=None, *, venus_core_inputs=False):
    """Two-stage data check; no source, baseline, tracefs or guest is opened here."""
    require(type(venus_core_inputs) is bool, "Venus input selection must be a bool")
    if not venus_core_inputs:
        require("trace_events_profile" not in record and L3_ICC_TRACE_EVENTS_FIELD not in record,
                "trace declarations require the existing explicit Venus memory inputs")
        return None
    sources = venus_core_producer_sources(record)
    if sources is VENUS_CORE_PRODUCER_SOURCES:
        return None
    policy = L3_ICC_TRACE_EVENTS_POLICY
    require(record.get("module_profile") == VENUS_CORE_MODULE_PROFILE and
            record.get("diagnostic_profile") == L3_ICC_MEMORY_SNAPSHOT_PROFILE,
            "trace source cohort requires the existing Venus memory profile")
    rows = record.get("modules")
    require(type(rows) is list and len(rows) == 32 and
            all(type(row) is dict and type(row.get("filename")) is str for row in rows),
            "trace source cohort requires the fixed N32 module set")
    names = [row["filename"] for row in rows]
    require(names[:28] == list(MSM_MODULES) and
            sorted(names[28:]) == sorted(policy["additional_modules"]),
            "trace N32 additions or original MSM28 prefix differ")
    claim = record[L3_ICC_TRACE_EVENTS_FIELD]
    before, effective, requested, delta = _l3_icc_trace_events_expectations(claim)
    declared_config = record.get("public_files")
    declared_config = declared_config.get("config") if type(declared_config) is dict else None
    require(type(declared_config) is dict and set(declared_config) == {"bytes", "sha256", "mode"} and
            type(declared_config["bytes"]) is int and 0 < declared_config["bytes"] < 1024 * 1024 and
            type(declared_config["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", declared_config["sha256"]) is not None and
            declared_config["mode"] == "0644", "trace public config identity differs")
    configured = {key: declared_config[key] for key in ("bytes", "sha256")}
    requested_identity = claim.get("requested_config")
    require(type(requested_identity) is dict and set(requested_identity) == {"bytes", "sha256"} and
            type(requested_identity["bytes"]) is int and 0 < requested_identity["bytes"] <= 1024 * 1024 and
            type(requested_identity["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", requested_identity["sha256"]) is not None,
            "trace requested config identity is a bounded declaration")
    dependencies = {name: {"bytes": row["bytes"], "sha256": row["sha256"], "mode": "0644"}
                    for name, row in policy["dependency_sources"].items()}
    provenance = record.get("config_dependency_sources")
    provenance = provenance.get("fixed_sources") if type(provenance) is dict else None
    require(type(provenance) is dict and
            all(same_json(provenance.get(name), row) for name, row in dependencies.items()),
            "trace dependency declarations disagree with the fixed source inventory")
    configuration = {name: {"present": value is not None, "value": value}
                     for name, value in sorted(effective.items())}
    wanted = {
        "schema": "tb371fc-icc-trace-events-build-inputs-v1",
        "trace_events_profile": L3_ICC_TRACE_EVENTS_PROFILE,
        "diagnostic_profile": L3_ICC_MEMORY_SNAPSHOT_PROFILE,
        "required_module_profile": VENUS_CORE_MODULE_PROFILE, "required_module_count": 32,
        "profile_identity": dict(L3_ICC_TRACE_EVENTS_PROFILE_IDENTITY),
        "baseline_config": dict(BWMON_BASELINE_CONFIG),
        "baseline_configuration": {name: {"present": value is not None, "value": value}
                                   for name, value in sorted(before.items())},
        "expected_configuration": configuration, "requested_changes": requested,
        "expected_trace_delta": delta, "dependency_sources": dependencies,
        "base_source_operations": 43, "total_source_operations": 44,
        "function_instrumentation_requested": False, "tracefs_registration_verified": False,
        "interconnect_events_available_verified": False, "physical_or_guest_qualification": False,
        "requested_config": requested_identity, "effective_config": configured,
        "effective_configuration": configuration, "effective_trace_delta": delta,
        "configuration_closure_verified": True,
    }
    require(same_json(claim, wanted), "trace exact build-input receipt differs")
    observed_delta = record.get("config_delta")
    required_delta = {name: {"from": before[name], "to": value}
                      for name, value in effective.items() if before[name] != value}
    require(type(observed_delta) is dict and
            same_json({name: observed_delta[name] for name in effective if name in observed_delta},
                      required_delta), "trace declared config delta differs from BEFORE closure")
    encoded = (json.dumps({L3_ICC_TRACE_EVENTS_FIELD: wanted}, indent=2, sort_keys=True) + "\n").encode("ascii")
    require(len(encoded) <= L3_ICC_TRACE_EVENTS_REPORT_MAX_BYTES,
            "trace build-input receipt exceeds 128 KiB")
    if raw is not None:
        require(type(raw) is dict and type(raw.get("config")) is bytes and
                {"bytes": len(raw["config"]), "sha256": sha(raw["config"])} == configured,
                "trace actual config bytes differ")
        values, _ = hash_bundle_config_values(raw["config"])
        require(all(values.get(name) == value and (name in values) == (value is not None)
                    for name, value in effective.items()),
                "trace actual config value/absence differs")
    return {
        "producer_inputs": wanted,
        "consumer_effective_config_reverified": raw is not None,
        # Only read_cpufreq_bundle may mark its existing same-Image equality gate.
        "consumer_image_ikconfig_reverified": False,
        "consumer_baseline_config_reverified": False,
        "consumer_requested_config_reverified": False,
        "consumer_dependency_source_bytes_reverified": False,
    }


def check_l3_icc_memory_snapshot_inputs(record, raw=None, *, msm_inputs=False, venus_core_inputs=False):
    """Check the effective public inputs; do not open a kernel snapshot endpoint."""
    require(type(venus_core_inputs) is bool, "Venus input selection must be a bool")
    if venus_core_inputs:
        require(msm_inputs is False and type(record) is dict and
                record.get("module_profile") == VENUS_CORE_MODULE_PROFILE and
                record.get("diagnostic_profile") == L3_ICC_MEMORY_SNAPSHOT_PROFILE,
                "Venus memory inputs require their exclusive explicit profile")
    else:
        require(type(record) is dict and msm_inputs is True and
                record.get("module_profile") == MSM_MODULE_PROFILE and
                record.get("diagnostic_profile") == L3_ICC_MEMORY_SNAPSHOT_PROFILE,
                "L3 ICC memory inputs require the exact MSM28 memory snapshot profile")
    profile = VENUS_CORE_MODULE_PROFILE if venus_core_inputs else MSM_MODULE_PROFILE
    producer = record.get("producer")
    require(type(producer) is dict and type(producer.get("files")) is dict,
            "L3 ICC memory producer source declarations are missing")
    sources = {}
    expected_sources = venus_core_producer_sources(record) if venus_core_inputs else L3_ICC_MEMORY_SNAPSHOT_SOURCES
    for path, wanted in expected_sources.items():
        actual = producer["files"].get(path)
        require(type(actual) is dict and set(actual) == {"bytes", "sha256", "mode"} and
                type(actual["bytes"]) is int and actual == wanted,
                "L3 ICC memory producer source declaration differs: " + path)
        sources[path] = dict(actual)
    preflight = record.get("source_only_preflight")
    require(type(preflight) is dict and set(preflight) == {"bytes", "sha256", "mode"} and
            type(preflight["bytes"]) is int and 0 < preflight["bytes"] <= 16 * 1024 * 1024 and
            type(preflight["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", preflight["sha256"]) is not None and
            type(preflight["mode"]) is str and re.fullmatch(r"[0-7]{4}", preflight["mode"]) is not None,
            "L3 ICC memory producer preflight identity is incomplete")
    inventory = record.get("source_only_inventory_sha256")
    require(type(inventory) is str and re.fullmatch(r"[0-9a-f]{64}", inventory) is not None,
            "L3 ICC memory source inventory identity is incomplete")
    files = record.get("public_files")
    config = files.get("config") if type(files) is dict else None
    require(type(config) is dict and set(config) == {"bytes", "sha256", "mode"} and
            type(config["bytes"]) is int and 0 < config["bytes"] < 1024 * 1024 and
            type(config["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", config["sha256"]) is not None and
            config["mode"] == "0644", "L3 ICC memory public config identity differs")
    claim = record.get("l3_memory_snapshot")
    require(type(claim) is dict and type(claim.get("source_identities")) is dict and
            set(claim["source_identities"]) == set(L3_ICC_MEMORY_DEBUGFS_SOURCES),
            "L3 ICC memory debugfs source declaration inventory differs")
    debugfs_sources = {}
    for path, (size, digest) in L3_ICC_MEMORY_DEBUGFS_SOURCES.items():
        actual = claim["source_identities"][path]
        require(type(actual) is dict and set(actual) == {"bytes", "sha256", "mode"} and
                type(actual["bytes"]) is int and actual["bytes"] == size and
                actual["sha256"] == digest and type(actual["mode"]) is str and
                re.fullmatch(r"[0-7]{4}", actual["mode"]) is not None,
                "L3 ICC memory debugfs source declaration differs: " + path)
        debugfs_sources[path] = dict(actual)
    dependencies = record.get("config_dependency_sources")
    require(type(dependencies) is dict and type(dependencies.get("fixed_sources")) is dict and
            json.dumps(dependencies["fixed_sources"].get("lib/Kconfig.debug"), sort_keys=True) ==
            json.dumps(debugfs_sources["lib/Kconfig.debug"], sort_keys=True),
            "L3 ICC memory duplicate Kconfig source declarations differ")
    delta = record.get("config_delta")
    require(type(delta) is dict and not (set(L3_ICC_MEMORY_CONFIG) & set(delta)),
            "L3 ICC memory debugfs capability must not be a requested config change")
    wanted = {
        "schema": "tb371fc-l3-memory-snapshot-inputs-v1",
        "diagnostic_profile": L3_ICC_MEMORY_SNAPSHOT_PROFILE,
        "transport": "debugfs-readonly-per-open-committed-prefix",
        "configuration_phase": "effective",
        "config": {key: config[key] for key in ("bytes", "sha256")},
        "configuration": {key: {"present": True, "value": value}
                          for key, value in L3_ICC_MEMORY_CONFIG.items()},
        "requested_config_change": False,
        "source_identities": debugfs_sources,
        "relative_debugfs_path": "interconnect/tb371fc_l3_memory_snapshot",
        "file_mode": "0400",
        "limits": {"callback_pairs": 128, "records": 257, "request_scan": 64,
                   "payload_bytes": 73728, "record_buffer_bytes": 512,
                   "max_record_payload_bytes": 511, "snapshot_header_bytes": 256},
        "snapshot_semantics": "fixed committed prefix per open; no reset or replay timestamp",
        "consumer_checks_pending": [
            "actual command line permits debugfs API and filesystem registration",
            "debugfs mount and selected regular read endpoint are available",
            "snapshot header, bounds, capture failure and retained input identity",
        ],
        "runtime_cmdline_checked": False, "debugfs_mount_checked": False,
        "snapshot_capture_observed": False, "consumer_extraction_qualified": False,
        "synchronous_console_cause_proven": False, "physical_or_guest_qualification": False,
    }
    require(same_json(claim, wanted),
            "L3 ICC memory effective-input declaration differs")
    if raw is not None:
        require(type(raw) is dict and type(raw.get("config")) is bytes and
                {"bytes": len(raw["config"]), "sha256": sha(raw["config"])} == wanted["config"],
                "L3 ICC memory effective config bytes differ")
        values, disabled = hash_bundle_config_values(raw["config"])
        require(all(key in values and values[key] == value and
                    (value != "n" or key in disabled) for key, value in L3_ICC_MEMORY_CONFIG.items()),
                "L3 ICC memory requires four explicit public debugfs capability values")
    return {
        "schema": "tb371fc-l3-icc-memory-snapshot-inputs-v1",
        "diagnostic_profile": L3_ICC_MEMORY_SNAPSHOT_PROFILE, "module_profile": profile,
        "producer_memory_snapshot": wanted, "producer_source_declarations": sources,
        "producer_source_only_preflight": dict(preflight),
        "producer_source_only_inventory_sha256": inventory,
        "producer_contract_base_operations": 43, "producer_contract_total_operations": 44,
        "producer_contract_appended_sequence": 44,
        "consumer_effective_config_reverified": raw is not None,
        "consumer_image_ikconfig_reverified": False,
        "consumer_producer_source_bytes_read": False, "consumer_debugfs_source_bytes_read": False,
        "consumer_private_baseline_read": False, "consumer_preflight_receipt_read": False,
        "consumer_operation_receipts_reverified": False, "consumer_kernel_source_reverified": False,
        "runtime_cmdline_checked": False, "debugfs_mount_checked": False,
        "snapshot_capture_observed": False, "consumer_extraction_qualified": False,
        "native_l3_diagnostic_observed": False, "live_seq0_window_associated": False,
        "synchronous_console_cause_proven": False, "physical_or_guest_qualification": False,
    }


def venus_core_bundle_selection(record):
    """Check bounded declared installed graphs, not the producer's private tree/tools."""
    require(type(record) is dict and record.get("module_profile") == VENUS_CORE_MODULE_PROFILE and
            record.get("diagnostic_profile") == L3_ICC_MEMORY_SNAPSHOT_PROFILE,
            "Venus input audit requires its exact memory-snapshot module profile")
    receipt = record.get("venus_core_inputs")
    require(type(receipt) is dict, "Venus producer build-input receipt is missing")
    selected = receipt.get("selection")
    keys = {
        "schema", "module_profile", "base_module_profile", "base_modules", "requested_root",
        "resolved_module_count", "resolved_modules", "selected_paths", "installed_dep_rows",
        "modules_dep", "modinfo_tool", "discovery_modules", "modinfo_graph", "depmod_graph",
        "root_modinfo_reachable", "root_depmod_reachable", "load_order", "load_order_scope",
        "direct_edges_required_equal", "metadata_command_count", "module_read_bytes",
        "discovery_inputs_retained",
    }
    require(type(selected) is dict and set(selected) == keys and
            selected["schema"] == "tb371fc-venus-core-module-selection-v1" and
            selected["module_profile"] == VENUS_CORE_MODULE_PROFILE and
            selected["base_module_profile"] == MSM_MODULE_PROFILE and
            same_json(selected["base_modules"], list(MSM_MODULES)) and
            selected["requested_root"] == VENUS_CORE_ROOT and
            selected["direct_edges_required_equal"] is False and
            selected["discovery_inputs_retained"] is True and
            selected["load_order_scope"] == "all selected modules; union of modinfo and modules.dep",
            "Venus installed selection schema or scope differs")
    require(len((json.dumps(selected, indent=2, sort_keys=True) + "\n").encode("ascii")) <= 256 * 1024,
            "Venus installed selection exceeds its producer report budget")
    names, paths = selected["resolved_modules"], selected["selected_paths"]
    require(type(names) is list and 28 < len(names) <= 64 and
            all(type(name) is str and re.fullmatch(r"[A-Za-z0-9_+-]+\.ko", name) for name in names) and
            names[:28] == list(MSM_MODULES) and len(set(names)) == len(names) and
            len({name[:-3].replace("-", "_") for name in names}) == len(names),
            "Venus resolved module names or original ordered MSM28 prefix differ")
    count = len(names)
    cpufreq_integer(selected["resolved_module_count"], count, count, "Venus resolved module count")
    cpufreq_integer(selected["installed_dep_rows"], count, 32768, "Venus installed dep row count")
    require(type(paths) is list and len(paths) == count and
            all(type(path) is str and 0 < len(path) <= 512 and
                re.fullmatch(r"kernel/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_+-]+\.ko", path) and
                all(part not in ("", ".", "..") for part in path.split("/")) for path in paths) and
            len(set(paths)) == count and
            all(Path(path).name == name for path, name in zip(paths, names)) and
            VENUS_CORE_ROOT in paths and
            paths[names.index("msm.ko")] == "kernel/drivers/gpu/drm/msm/msm.ko",
            "Venus installed paths, canonical names or fixed roots differ")

    def declared_identity(value, maximum, *, empty=False):
        require(type(value) is dict and set(value) == {"bytes", "sha256", "mode"} and
                type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) and
                type(value["mode"]) is str and re.fullmatch(r"0[0-7]{3}", value["mode"]),
                "Venus declared identity fields differ")
        cpufreq_integer(value["bytes"], 0 if empty else 1, maximum, "Venus declared byte count")

    declared_identity(selected["modules_dep"], 16 * 1024 * 1024)
    declared_identity(selected["modinfo_tool"], 32 * 1024 * 1024)
    nodes = selected["discovery_modules"]
    require(type(nodes) is dict and set(nodes) == set(paths), "Venus discovery node inventory differs")
    graphs = (selected["modinfo_graph"], selected["depmod_graph"])
    for graph in graphs:
        require(type(graph) is dict and set(graph) == set(paths), "Venus declared graph node inventory differs")
        for edges in graph.values():
            require(type(edges) is list and all(type(edge) is str and edge in nodes for edge in edges) and
                    len(edges) == len(set(edges)), "Venus graph has duplicate or unknown dependencies")
    require(sum(len(edges) for graph in graphs for edges in graph.values()) <= 512,
            "Venus combined declared graph edge budget exceeded")
    by_name = {name[:-3].replace("-", "_"): path for name, path in zip(names, paths)}
    modules = record.get("modules")
    require(type(modules) is list and len(modules) == count and all(type(row) is dict for row in modules) and
            [row.get("filename") for row in modules] == names and
            [row.get("installed_path") for row in modules] == paths, "Venus signed module order differs")
    files = record.get("public_files")
    require(type(files) is dict, "Venus public file identities are missing")
    consumed = 0
    row_keys = {"filename", "name", "identity", "installed_identity", "installed_path",
                "depends", "vermagic", "signature"}
    signature_keys = {"sig_id", "hash", "signer", "key_id", "detached_bytes",
                      "detached_sha256", "verified_with_exact_generated_certificate"}
    for filename, path, row in zip(names, paths, modules):
        node = nodes[path]
        require(type(node) is dict and set(node) == {"identity", "name", "depends", "metadata_fields"} and
                node["name"] == filename[:-3].replace("-", "_"), "Venus discovery node fields differ")
        declared_identity(node["identity"], 64 * 1024 * 1024)
        consumed += node["identity"]["bytes"]
        deps = node["depends"]
        require(type(deps) is list and
                all(type(dep) is str and re.fullmatch(r"[A-Za-z0-9_+-]{1,128}", dep) and
                    dep.replace("-", "_") in by_name for dep in deps) and
                len({dep.replace("-", "_") for dep in deps}) == len(deps) and
                graphs[0][path] == [by_name[dep.replace("-", "_")] for dep in deps],
                "Venus modinfo graph does not match normalized depends")
        metadata = node["metadata_fields"]
        require(type(metadata) is dict and set(metadata) == {"name", "depends"},
                "Venus discovery metadata field inventory differs")
        for value in metadata.values():
            require(type(value) is dict and set(value) == {"bytes", "sha256"} and
                    type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]),
                    "Venus discovery metadata identity differs")
            cpufreq_integer(value["bytes"], 0, 4096, "Venus discovery metadata byte count")
        require(set(row) == row_keys and type(row["signature"]) is dict and
                set(row["signature"]) == signature_keys and
                same_json(row["installed_identity"], node["identity"]) and
                same_json(row["identity"], {**node["identity"], "mode": "0644"}) and
                same_json(files.get("modules/" + filename), row["identity"]) and
                row["name"] == node["name"] and same_json(row["depends"], deps),
                "Venus discovery, signed row and public identity crosslink differs")
    cpufreq_integer(selected["module_read_bytes"], consumed, consumed, "Venus discovered module bytes")
    require(consumed <= 256 * 1024 * 1024, "Venus discovered module byte budget exceeded")
    cpufreq_integer(selected["metadata_command_count"], 2 * count, 2 * count,
                    "Venus name/depends discovery command count")

    def graph_order(graph, roots):
        # Each root has an independent depth check, matching the producer's
        # declared all-root union order without treating its tool outputs as read.
        order, emitted = [], set()
        for root in roots:
            visiting, finished = set(), set()
            def visit(path, depth):
                require(depth <= 32 and path not in visiting,
                        "Venus declared dependency depth or cycle differs")
                if path in finished:
                    return
                visiting.add(path)
                for dependency in graph[path]:
                    visit(dependency, depth + 1)
                visiting.remove(path)
                finished.add(path)
                if path not in emitted:
                    emitted.add(path)
                    order.append(path)
            visit(root, 1)
        return order

    info_reachable = graph_order(graphs[0], [VENUS_CORE_ROOT])
    dep_reachable = graph_order(graphs[1], [VENUS_CORE_ROOT])
    require(set(info_reachable) == set(dep_reachable) and
            same_json(selected["root_modinfo_reachable"], sorted(info_reachable)) and
            same_json(selected["root_depmod_reachable"], sorted(dep_reachable)),
            "Venus two root reachable sets differ")
    require(paths == paths[:28] + sorted(set(info_reachable) - set(paths[:28])),
            "Venus inventory contains modules outside the requested root extension")
    union = {path: sorted(set(graphs[0][path]) | set(graphs[1][path])) for path in paths}
    require(same_json(selected["load_order"], graph_order(union, paths)),
            "Venus declared union dependency order differs")
    closure = record.get("dependency_closure")
    require(type(closure) is dict and set(closure) ==
            {"installed_count", "modules_dep", "selected_count", "modinfo_and_depmod_closure"} and
            closure["modinfo_and_depmod_closure"] is True and
            same_json(closure["modules_dep"], selected["modules_dep"]),
            "Venus installed graph and common closure identity differ")
    cpufreq_integer(closure["selected_count"], count, count, "Venus common closure module count")
    require(type(closure["installed_count"]) is int and closure["installed_count"] >= count,
            "Venus common installed module count differs")
    for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
        claim = record.get(key)
        require(type(claim) is dict and claim.get("module_profile") == VENUS_CORE_MODULE_PROFILE and
                type(claim.get("requested_module_count")) is int and
                claim["requested_module_count"] == count and same_json(claim.get("requested_modules"), names),
                "Venus rebased subreceipt outer inventory differs: " + key)

    dependency_record = record.get("config_dependency_sources")
    require(type(dependency_record) is dict and type(dependency_record.get("fixed_sources")) is dict and
            type(receipt.get("dependency_sources")) is dict and
            set(receipt["dependency_sources"]) == set(VENUS_CORE_DEPENDENCY_SOURCES),
            "Venus fixed dependency source declarations differ")
    sources = {}
    for path, (size, digest) in VENUS_CORE_DEPENDENCY_SOURCES.items():
        value = receipt["dependency_sources"][path]
        declared_identity(value, size)
        require(value["bytes"] == size and value["sha256"] == digest and
                same_json(value, dependency_record["fixed_sources"].get(path)),
                "Venus source declaration identities are not crosslinked")
        sources[path] = dict(value)
    for leaf in ("config", "modules.builtin"):
        declared_identity(files.get(leaf), CPUFREQ_BUNDLE_MAX_BYTES)
        require(files[leaf]["mode"] == "0644", "Venus public configuration mode differs")
    delta = record.get("config_delta")
    require(type(delta) is dict and "CONFIG_VIDEO_QCOM_VENUS" not in delta,
            "Venus must retain its existing modular configuration")
    retention = {"files": count + 1, "module_bytes_read": consumed,
                 "installed_inputs_retained": True, "modinfo_executable_retained": True}
    wanted = {
        "schema": "tb371fc-venus-core-build-inputs-v1", "module_profile": VENUS_CORE_MODULE_PROFILE,
        "requested_root": VENUS_CORE_ROOT, "requested_module_count": count, "requested_modules": names,
        "additional_modules": names[28:],
        "configuration": {"CONFIG_VIDEO_QCOM_VENUS": {
            "baseline": {"present": True, "value": "m"},
            "effective": {"present": True, "value": "m"}, "requested_change": False}},
        "baseline_config": dict(BWMON_BASELINE_CONFIG),
        "effective_config": {key: files["config"][key] for key in ("bytes", "sha256")},
        "modules_builtin": {key: files["modules.builtin"][key] for key in ("bytes", "sha256")},
        "module_builtin_path": VENUS_CORE_ROOT.removeprefix("kernel/"), "module_builtin_present": False,
        "dependency_sources": sources, "venus_core_module": modules[paths.index(VENUS_CORE_ROOT)],
        "selection": selected, "external_firmware_input_added": False,
        "final_installed_retention": retention, **{key: False for key in VENUS_CORE_SCOPE_FALSE},
    }
    require(same_json(receipt, wanted), "Venus build-input fields, scope or final retention differ")
    return selected


def check_venus_core_bundle_inputs(record, raw, manifest_sha256):
    """Check public Venus bytes and expose a declaration plan, without a loader."""
    selection = venus_core_bundle_selection(record)
    values, _ = hash_bundle_config_values(raw["config"])
    require(values.get("CONFIG_VIDEO_QCOM_VENUS") == "m",
            "Venus public config must explicitly retain CONFIG_VIDEO_QCOM_VENUS=m")
    builtin = VENUS_CORE_ROOT.removeprefix("kernel/")
    require(not any(line in (builtin, VENUS_CORE_ROOT)
                    for line in raw["modules.builtin"].decode("ascii").splitlines()),
            "Venus-core must remain a selected module, not built-in")
    by_path = {row["installed_path"]: row for row in record["modules"]}
    union = {path: sorted(set(selection["modinfo_graph"][path]) | set(selection["depmod_graph"][path]))
             for path in selection["selected_paths"]}
    rows = []
    for path in selection["load_order"]:
        row = by_path[path]
        rows.append({"filename": row["filename"], "name": row["name"], "identity": row["identity"],
                     "depends": [by_path[dependency]["filename"] for dependency in union[path]]})
    plan = {
        "schema": "tb371fc-venus-core-declared-module-plan-v1",
        "module_profile": VENUS_CORE_MODULE_PROFILE, "manifest_sha256": manifest_sha256,
        "requested_root": VENUS_CORE_ROOT, "base_modules": list(MSM_MODULES),
        "selected_module_count": len(rows), "modules": rows,
        "load_order": [row["filename"] for row in rows],
        "dependency_source": "authenticated producer selection; union of two declared graphs",
        "scope": "all selected modules, not a generated guest loading header",
        "consumer_modinfo_or_depmod_executed": False, "modules_loaded": False,
        "native_probe_qualified": False, "physical_or_guest_qualification": False,
    }
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    selection_json = (json.dumps(selection, indent=2, sort_keys=True) + "\n").encode("ascii")
    receipt = record["venus_core_inputs"]
    summary = {
        "schema": "tb371fc-venus-core-bundle-inputs-v1", "module_profile": VENUS_CORE_MODULE_PROFILE,
        "requested_root": VENUS_CORE_ROOT, "requested_module_count": len(rows),
        "additional_modules": receipt["additional_modules"],
        "producer_selection_canonical_json": {"bytes": len(selection_json), "sha256": sha(selection_json)},
        "producer_selection_canonical_json_scope": "reconstructed sorted indented JSON, not a separately read file",
        "producer_graph_edge_counts": {key: sum(map(len, selection[key].values()))
                                      for key in ("modinfo_graph", "depmod_graph")},
        "producer_root_reachable_count": len(selection["root_modinfo_reachable"]),
        "producer_final_installed_retention": receipt["final_installed_retention"],
        "producer_source_declarations": receipt["dependency_sources"],
        "producer_baseline_config": receipt["baseline_config"],
        "consumer_config_builtin_reverified": True, "consumer_declared_graph_consistency_checked": True,
        "consumer_private_baseline_read": False, "consumer_kernel_source_reverified": False,
        "consumer_installed_tree_retention_reperformed": False,
        "consumer_cryptographic_reverification": False, "consumer_modinfo_or_depmod_executed": False,
        "external_firmware_input_added": False, **{key: False for key in VENUS_CORE_SCOPE_FALSE},
    }
    return summary, plan



# Native Venus observation primitives only. No build/run selector admits this
# plan yet; the input-only command and all old native plans retain their guards.
NATIVE_VENUS_MARKER = "TB371FC_NATIVE_VENUS_V1 "
NATIVE_VENUS_REPORT_MAX = 128 * 1024
NATIVE_VENUS_MODULE_MAX = 64
NATIVE_VENUS_OF = "/sys/firmware/devicetree/base/soc@0/video-codec@aa00000"
NATIVE_VENUS_DRIVER = "/sys/bus/platform/drivers/qcom-venus"
NATIVE_VENUS_MODULE = "/sys/module/venus_core"


def native_venus_root_plan(record, manifest_sha256):
    """Derive a bounded future native segment from the real, unmodified manifest."""
    require(type(manifest_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", manifest_sha256),
            "native Venus plan requires a manifest identity")
    cpufreq_bundle_record(record, venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)
    selection = venus_core_bundle_selection(record)
    rows = {r["installed_path"]: r for r in record["modules"]}
    graph = {p: sorted(set(selection["modinfo_graph"][p]) | set(selection["depmod_graph"][p]))
             for p in selection["selected_paths"]}
    order = selection["load_order"]
    by_filename = {r["filename"]: p for p, r in rows.items()}
    def reachable(roots):
        found, todo = set(), list(roots)
        while todo:
            path = todo.pop()
            if path not in found:
                found.add(path)
                todo.extend(graph[path])
        return found
    previous, segments, seen = [], {}, []
    for segment, roots, allowed in (
            ("usb", USB_LOAD_ROOTS, USB_MODULES),
            ("qbw", NATIVE_QBW_ROOTS, BWMON_MODULES),
            ("mdss", ("msm.ko",), MSM_MODULES)):
        selected = reachable(by_filename[name] for name in roots)
        require(all(rows[p]["filename"] in allowed for p in selected),
                "native Venus base segment crosses its original module scope")
        selected_order = [p for p in order if p in selected and p not in seen]
        require(selected_order, "native Venus base segment is empty")
        segment_rows = []
        for local, path in enumerate(selected_order):
            row = rows[path]
            require(set(graph[path]) <= set(seen), "native Venus base segment is not topological")
            item = {"name": row["name"], "filename": row["filename"], "identity": row["identity"],
                    "installed_path": path, "depends": graph[path], "segment": segment,
                    "segment_index": local, "slot": len(seen),
                    "dependency_mask": sum(1 << seen.index(p) for p in graph[path])}
            previous.append(item)
            segment_rows.append(item)
            seen.append(path)
        segments[segment] = segment_rows
    require(5 <= len(segments["usb"]) <= 21 and len(segments["qbw"]) >= 2 and
            len(segments["usb"]) + len(segments["qbw"]) <= 23 and len(previous) <= 28 and
            all(r["filename"] != "tb371fc-ktz8866.ko" for r in previous),
            "native Venus base segments exceed their bounds or preload the old KTZ check")
    root_set = set(selection["root_modinfo_reachable"])
    require(root_set == set(selection["root_depmod_reachable"]) == reachable([VENUS_CORE_ROOT]),
            "native Venus root closures differ")
    root_rows = []
    for path in order:
        if path not in root_set:
            continue
        row = rows[path]
        prior = next((i for i, r in enumerate(previous) if r["installed_path"] == path), -1)
        require(set(graph[path]) <= set(seen), "native Venus root append is not topological")
        slot = prior if prior >= 0 else len(seen)
        root_rows.append({"name": row["name"], "filename": row["filename"], "identity": row["identity"],
                          "installed_path": path, "depends": graph[path], "slot": slot,
                          "previous_index": prior,
                          "dependency_mask": sum(1 << seen.index(p) for p in graph[path])})
        if prior < 0:
            seen.append(path)
    require(1 <= len(root_rows) <= NATIVE_VENUS_MODULE_MAX and len(seen) <= NATIVE_VENUS_MODULE_MAX and
            root_rows[-1]["installed_path"] == VENUS_CORE_ROOT and
            root_rows[-1]["previous_index"] == -1 and
            all(r["filename"] != "tb371fc-ktz8866.ko" for r in root_rows),
            "native Venus root order, budget or preloading differs")
    for row in previous + root_rows:
        require(len(row["name"]) <= 96 and len(row["filename"]) <= 96,
                "native Venus C record token exceeds its bound")
    plan = {
        "schema": "tb371fc-native-venus-root-plan-v1", "module_profile": VENUS_CORE_MODULE_PROFILE,
        "manifest_sha256": manifest_sha256, "selected_module_count": len(rows),
        "selection_sha256": sha(json.dumps(selection, sort_keys=True, separators=(",", ":")).encode("ascii")),
        "dependency_scope": "same manifest; union of modinfo and modules.dep declarations",
        "requested_root": VENUS_CORE_ROOT, "base_segments": segments, "previous_modules": previous,
        "root_modules": root_rows, "root_module_count": len(root_rows),
        "new_module_count": sum(r["previous_index"] < 0 for r in root_rows),
        "required_mask": sum(1 << r["slot"] for r in root_rows),
        "runtime_wired": False, "modules_loaded": False, "probe_result_available": False,
        "native_probe_qualified": False, "firmware_loading_qualified": False,
        "pas9_qualified": False, "hfi_initialization_qualified": False,
        "physical_or_guest_qualification": False,
    }
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return plan


def native_venus_root_header(record, plan, manifest_sha256):
    """Rebuild every row before emitting C; never relabel the N-module manifest."""
    expected = native_venus_root_plan(record, manifest_sha256)
    require(same_json(plan, expected), "native Venus root plan changed")
    def definition(row):
        return "{" + ", ".join(json.dumps(x) for x in
            (row["name"], row["filename"], row["identity"]["sha256"])) + ", " + str(row["dependency_mask"]) + "UL}"
    previous = ["    " + definition(r) + "," for r in plan["previous_modules"]]
    roots = ["    {" + definition(r) + ", " + str(r["slot"]) + "U, " +
             str(r["previous_index"]) + "L}," for r in plan["root_modules"]]
    lines = [
        "/* Unwired native Venus observation plan; no probe or firmware success. */",
        "#define CONSUMER_VENUS_MODULE_PROFILE " + json.dumps(VENUS_CORE_MODULE_PROFILE),
        "#define CONSUMER_VENUS_MANIFEST_SHA " + json.dumps(manifest_sha256),
        "#define CONSUMER_VENUS_PLAN_SHA " + json.dumps(plan["sha256"]),
        "#define CONSUMER_VENUS_PREVIOUS_COUNT " + str(len(previous)),
        "#define CONSUMER_VENUS_ROOT_COUNT " + str(len(roots)),
        "#define CONSUMER_VENUS_REQUIRED_MASK " + str(plan["required_mask"]) + "UL",
    ]
    for segment in ("usb", "qbw", "mdss"):
        lines.append("#define CONSUMER_VENUS_" + segment.upper() + "_COUNT " +
                     str(len(plan["base_segments"][segment])))
    lines += ["#define CONSUMER_VENUS_PREVIOUS_ROWS \\\n" + " \\\n".join(previous),
              "#define CONSUMER_VENUS_ROOT_ROWS \\\n" + " \\\n".join(roots), ""]
    return "\n".join(lines).encode("ascii")


def native_venus_compile_headers(record, plan, manifest_sha, probe_identity):
    """Generate four headers from one admitted N-module graph, without I/O or compilation."""
    expected = native_venus_root_plan(record, manifest_sha)
    require(same_json(plan, expected), "native Venus compile plan changed")
    require(type(probe_identity) is dict and set(probe_identity) == {"bytes", "sha256"} and
            type(probe_identity["bytes"]) is int and 64 <= probe_identity["bytes"] <= 1024 * 1024 and
            type(probe_identity["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", probe_identity["sha256"]) is not None,
            "native Venus compile probe identity differs")
    # These are projections of the already checked union order. Propagate its
    # direct dependencies forward; do not run a different graph traversal.
    previous = expected["previous_modules"]
    slots, reachable_masks = {}, {}
    for row in previous:
        path, slot = row["installed_path"], row["slot"]
        require(slot == len(slots) and set(row["depends"]) <= slots.keys() and
                row["dependency_mask"] == sum(1 << slots[p] for p in row["depends"]),
                "native Venus compile predecessor slots or direct mask differ")
        mask = 1 << slot
        for dependency in row["depends"]:
            mask |= reachable_masks[dependency]
        slots[path], reachable_masks[path] = slot, mask
    by_filename = {row["filename"]: row["installed_path"] for row in previous}
    binding = {
        "module_profile": expected["module_profile"],
        "selected_module_count": expected["selected_module_count"],
        "manifest_sha256": manifest_sha, "selection_sha256": expected["selection_sha256"],
        "native_venus_plan_sha256": expected["sha256"],
    }
    def copied_rows(rows):
        return [{"name": row["name"], "filename": row["filename"],
                 "identity": dict(row["identity"]), "installed_path": row["installed_path"],
                 "depends": list(row["depends"]), "slot": row["slot"],
                 "dependency_mask": row["dependency_mask"]} for row in rows]
    def seal(view):
        view["sha256"] = sha(json.dumps(view, sort_keys=True, separators=(",", ":")).encode("ascii"))
        return view
    msm_path = by_filename["msm.ko"]
    msm_mask = reachable_masks[msm_path]
    msm_rows = copied_rows(row for row in previous if msm_mask & (1 << row["slot"]))
    require(msm_rows and msm_rows[-1]["installed_path"] == msm_path,
            "native Venus compile MSM root order differs")
    msm_root_plan = seal({
        "schema": "tb371fc-native-venus-msm-root-view-v1", **binding,
        "requested_root": msm_path, "modules": msm_rows,
        "load_order": [row["installed_path"] for row in msm_rows], "required_mask": msm_mask,
    })
    base_plans = {}
    for segment, roots in (("usb", USB_LOAD_ROOTS), ("qbw", NATIVE_QBW_ROOTS),
                           ("mdss", ("msm.ko",))):
        view = {
            "schema": "tb371fc-native-venus-base-segment-v1", **binding, "segment": segment,
            "roots": list(roots), "modules": copied_rows(expected["base_segments"][segment]),
            "required_masks": {name: reachable_masks[by_filename[name]] for name in roots},
            "preceding_plan_sha256": {name: item["sha256"] for name, item in base_plans.items()},
        }
        if segment == "mdss":
            view["msm_root_plan_sha256"] = msm_root_plan["sha256"]
        base_plans[segment] = seal(view)

    def render(macros, rows_macro, rows, *, direct_mask):
        definitions = []
        for row in rows:
            values = [json.dumps(value) for value in
                      (row["name"], row["filename"], row["identity"]["sha256"])]
            if direct_mask:
                values.append(str(row["dependency_mask"]) + "UL")
            definitions.append("    {" + ", ".join(values) + "},")
        lines = ["/* Native Venus compile-only projection of the unchanged N-module manifest. */"]
        lines.extend("#define " + name + " " + value for name, value in macros)
        lines.extend(["#define " + rows_macro + " \\\n" + " \\\n".join(definitions), ""])
        return "\n".join(lines).encode("ascii")

    usb, qbw, mdss = (base_plans[name] for name in ("usb", "qbw", "mdss"))
    headers = {
        "usb-module-plan.h": render([
            ("CONSUMER_USB_MODULE_PROFILE", json.dumps(binding["module_profile"])),
            ("CONSUMER_USB_MANIFEST_SHA", json.dumps(manifest_sha)),
            ("CONSUMER_USB_PLAN_SHA", json.dumps(usb["sha256"])),
            ("CONSUMER_USB_MODULE_COUNT", str(len(usb["modules"])))],
            "CONSUMER_USB_MODULE_ROWS", usb["modules"], direct_mask=False),
        "native-qce-bwmon-plan.h": render([
            ("CONSUMER_NATIVE_MANIFEST_SHA", json.dumps(manifest_sha)),
            ("CONSUMER_NATIVE_PLAN_SHA", json.dumps(qbw["sha256"])),
            ("CONSUMER_NATIVE_PROBE_SHA", json.dumps(probe_identity["sha256"])),
            ("CONSUMER_NATIVE_MODULE_COUNT", str(len(qbw["modules"]))),
            ("CONSUMER_NATIVE_QCE_MASK", str(qbw["required_masks"]["qcrypto.ko"]) + "UL"),
            ("CONSUMER_NATIVE_BWMON_MASK", str(qbw["required_masks"]["icc-bwmon.ko"]) + "UL")],
            "CONSUMER_NATIVE_MODULE_ROWS", qbw["modules"], direct_mask=True),
        "native-mdss-plan.h": render([
            ("CONSUMER_MDSS_MANIFEST_SHA", json.dumps(manifest_sha)),
            ("CONSUMER_MDSS_PLAN_SHA", json.dumps(mdss["sha256"])),
            ("CONSUMER_MDSS_ROOT_PLAN_SHA", json.dumps(msm_root_plan["sha256"])),
            ("CONSUMER_MDSS_MODULE_COUNT", str(len(mdss["modules"]))),
            ("CONSUMER_MDSS_REQUIRED_MASK", str(msm_mask) + "UL")],
            "CONSUMER_MDSS_MODULE_ROWS", mdss["modules"], direct_mask=True),
        "native-venus-plan.h": native_venus_root_header(record, expected, manifest_sha),
    }
    return {
        "schema": "tb371fc-native-venus-compile-headers-v1", **binding,
        "probe_identity": dict(probe_identity), "base_plans": base_plans,
        "msm_root_plan": msm_root_plan, "headers": headers,
        "header_identities": {name: {"bytes": len(raw), "sha256": sha(raw)}
                              for name, raw in headers.items()},
        "consumer_payload_bytes_read": False, "probe_bytes_read": False,
        "compiler_executed": False, "modules_loaded": False, "runtime_wired": False,
        "native_probe_qualified": False, "firmware_loading_qualified": False,
        "pas9_qualified": False, "hfi_initialization_qualified": False,
        "physical_or_guest_qualification": False,
    }


NATIVE_VENUS_RUNTIME_MACRO = "CONSUMER_NATIVE_VENUS"
NATIVE_VENUS_RUNTIME_FIELDS = (
    "native_venus_configuration", "native_venus_plan", "native_venus_compile_headers",
    "native_venus_header", "native_venus_init", "native_venus_sources",
    "native_venus_input_capture", "native_venus_observation",
)


def native_venus_configuration(enabled, profile, *, native_mdss, native_qce_bwmon,
                               usb_reference, ufs_reference, usb_model_inputs, sid,
                               native_videocc, memory_inputs, memory_extract, firmware_inputs=False):
    """Select bounded module observations, without claiming a probe result."""
    require(type(enabled) is bool and type(firmware_inputs) is bool,
            "native Venus selection must be an explicit boolean")
    require(not firmware_inputs or enabled, "native Venus firmware requires native Venus selection")
    if not enabled:
        return None
    values = (native_mdss, native_qce_bwmon, usb_reference, ufs_reference,
              usb_model_inputs, native_videocc, memory_inputs, memory_extract)
    require(all(type(value) is bool for value in values),
            "native Venus selectors must be explicit booleans")
    require(profile == CPUFREQ_PROFILE and all(values),
            "native Venus requires CPUFreq, the complete MDSS chain, VIDEOCC and memory extraction")
    native_qbw_configuration(True, profile, usb=True, ufs=True, model_inputs=True,
                             sid=sid, native_mdss=True)
    return {
        "schema": "tb371fc-native-venus-runtime-v1", "module_profile": VENUS_CORE_MODULE_PROFILE,
        "compile_definition": NATIVE_VENUS_RUNTIME_MACRO + "=1", "qce_smmu_sid": sid,
        "module_count_source": "the complete retained Venus manifest selection",
        "observation_source": "the original normal post-exit serial snapshot only",
        "outer_qemu_timeout_seconds": 600, "additional_launch_fds": 0,
        "external_firmware_input_added": firmware_inputs, "probe_result_available": False,
        "native_probe_qualified": False, "firmware_loading_qualified": False,
        "pas9_qualified": False, "hfi_initialization_qualified": False,
        "physical_or_guest_qualification": False,
    }


def reject_native_venus_compile_override(arguments):
    require(not any(type(value) is str and NATIVE_VENUS_RUNTIME_MACRO in value for value in arguments),
            "native Venus macro cannot be defined or revoked through --cc-arg")


def native_venus_runtime_binding(record, plan, manifest_sha, probe_identity):
    """Keep the pure generator result; compilation is recorded separately."""
    result = native_venus_compile_headers(record, plan, manifest_sha, probe_identity)
    return {key: value for key, value in result.items() if key != "headers"}


def native_venus_base_configurations(binding, sid):
    """Same software device choices, explicit Venus schemas and actual N."""
    require(type(binding) is dict and binding.get("schema") == "tb371fc-native-venus-compile-headers-v1" and
            binding.get("module_profile") == VENUS_CORE_MODULE_PROFILE and
            type(binding.get("selected_module_count")) is int and
            29 <= binding["selected_module_count"] <= 64,
            "native Venus base configuration requires its complete module selection")
    require(type(binding.get("native_venus_plan_sha256")) is str and
            re.fullmatch(r"[0-9a-f]{64}", binding["native_venus_plan_sha256"]) is not None and
            type(binding.get("base_plans")) is dict and set(binding["base_plans"]) == {"usb", "qbw", "mdss"} and
            all(type(view) is dict and type(view.get("sha256")) is str and
                re.fullmatch(r"[0-9a-f]{64}", view["sha256"]) is not None
                for view in binding["base_plans"].values()),
            "native Venus base configuration view identities differ")
    configurations = {
        "usb": usb_reference_configuration(True, CPUFREQ_PROFILE, native_qce_bwmon=True, native_mdss=True),
        "qbw": native_qbw_configuration(True, CPUFREQ_PROFILE, usb=True, ufs=True, model_inputs=True,
                                       sid=sid, native_mdss=True),
        "mdss": native_mdss_configuration(True, CPUFREQ_PROFILE, native_qce_bwmon=True),
    }
    schemas = {"usb": "tb371fc-native-venus-usb-reference-v1",
               "qbw": "tb371fc-native-venus-qce-bwmon-v1", "mdss": "tb371fc-native-venus-mdss-v1"}
    for segment, config in configurations.items():
        config.update(schema=schemas[segment], module_profile=VENUS_CORE_MODULE_PROFILE,
                      native_venus_plan_sha256=binding["native_venus_plan_sha256"],
                      base_view_sha256=binding["base_plans"][segment]["sha256"])
        config["module_cohort_count" if segment == "usb" else "module_count"] = binding["selected_module_count"]
    return configurations


def bind_native_venus(enabled, profile, build_record, **selectors):
    expected = native_venus_configuration(enabled, profile, **selectors)
    require(type(build_record) is dict, "native Venus build record is not an object")
    if not selectors.get("firmware_inputs", False):
        native_venus_firmware_options(False, None, native_venus=enabled, record=build_record)
    if expected is None:
        require(not any(key in build_record for key in NATIVE_VENUS_RUNTIME_FIELDS),
                "native Venus build fields require explicit runtime selection")
        return None
    require(same_json(build_record.get("native_venus_configuration"), expected) and
            all(key in build_record for key in NATIVE_VENUS_RUNTIME_FIELDS[:6]) and
            not any(key in build_record for key in NATIVE_VENUS_RUNTIME_FIELDS[6:]),
            "native Venus build/run selection or stage fields differ")
    return expected


NATIVE_VENUS_FIRMWARE_MODULE = "native_venus_firmware_inputs.py"
NATIVE_VENUS_FIRMWARE_BASELINE = "native-venus-baseline.cpio.gz"
NATIVE_VENUS_FIRMWARE_BUILD_FIELDS = (
    "native_venus_firmware_inputs", "native_venus_firmware_baseline",
    "native_venus_firmware_sources",
)
NATIVE_VENUS_FIRMWARE_RUNTIME_FIELDS = (
    "native_venus_firmware_input_capture", "native_venus_firmware_retention",
)


def native_venus_firmware_options(enabled, directory, *, native_venus, record=None):
    """No implicit selection, directory discovery or public identity override."""
    require(type(enabled) is bool and type(native_venus) is bool,
            "native Venus firmware selectors must be explicit booleans")
    if not enabled:
        require(directory is None, "native Venus firmware directory requires its explicit selector")
        if record is not None:
            require(type(record) is dict and not any(key in record for key in
                    (*NATIVE_VENUS_FIRMWARE_BUILD_FIELDS, *NATIVE_VENUS_FIRMWARE_RUNTIME_FIELDS)),
                    "native Venus firmware metadata requires its explicit selector")
        return {}
    require(native_venus is True and isinstance(directory, Path),
            "native Venus firmware requires native Venus and an explicit input directory")
    encoded = os.fsencode(directory)
    require(0 < len(encoded) <= 4096 and b"\0" not in encoded and ".." not in directory.parts,
            "native Venus firmware directory is outside its path bound")
    return {"native_venus_firmware_inputs": True, "native_venus_firmware_directory": directory}


def _native_venus_firmware_isolation(artifacts, directory, protected=()):
    """Check lexical and actual directories before any output or firmware bytes."""
    output, directory = Path(artifacts).absolute(), directory.absolute()
    require(output == output.resolve() and directory == directory.resolve(strict=True),
            "native Venus firmware paths must not contain symlink aliases")
    def overlap(left, right):
        return left == right or left in right.parents or right in left.parents
    require(not overlap(output, directory), "native Venus firmware directory overlaps build or run outputs")
    for path in (REPO, *protected):
        path = Path(path).absolute()
        require(not overlap(output, path) and not overlap(output, path.resolve()) and
                not overlap(directory, path) and not overlap(directory, path.resolve()),
                "native Venus firmware inputs or outputs overlap protected sources")
    return directory


def _native_venus_firmware_source_capture():
    # The outer fixed Linux checkout/source map authenticates these bytes.
    # This function only captures their identity and current named-file lifetime.
    parent = Path(__file__).resolve().parent
    result = {}
    for name in ("mm8013_ktz_consumer.py", NATIVE_VENUS_FIRMWARE_MODULE):
        path = parent / name
        raw, _ = read_observation_snapshot(path, 1024 * 1024, "firmware runtime source")
        result[str(path)] = native_qbw_snapshot(path, {"bytes": len(raw), "sha256": sha(raw)})
    return result


def _verify_native_venus_firmware_sources(capture):
    require(same_json(_native_venus_firmware_source_capture(), capture),
            "native Venus firmware runtime source inode/content changed")


@contextlib.contextmanager
def _native_venus_firmware_module():
    capture = _native_venus_firmware_source_capture()
    path = Path(__file__).resolve().with_name(NATIVE_VENUS_FIRMWARE_MODULE)
    raw, _ = read_observation_snapshot(path, 1024 * 1024, "firmware runtime helper")
    require(same_json({"bytes": len(raw), "sha256": sha(raw)}, capture[str(path)]["identity"]),
            "native Venus firmware helper changed before loading")
    primary = None
    try:
        module = load_guard("native_venus_runtime_firmware_inputs", raw, path)
        require(Path(module.consumer.__file__).resolve() == Path(__file__).resolve(),
                "native Venus firmware helper imported a different consumer path")
        yield module, capture
    except BaseException as exc:
        primary = exc
        raise
    finally:
        try:
            _verify_native_venus_firmware_sources(capture)
        except (OSError, ValueError) as exc:
            if primary is None:
                raise
            primary.add_note("native Venus firmware loaded-source final retention failed")


@contextlib.contextmanager
def _native_venus_firmware_admission(directory):
    """Production always admits the fixed eleven identities; no policy parameter."""
    with _native_venus_firmware_module() as (module, loaded_sources):
        with module._fixed_inputs(directory) as (payloads, inputs, public_sources):
            yield {"module": module, "payloads": payloads, "inputs": inputs,
                   "public_sources": public_sources, "loaded_sources": loaded_sources}


def _native_venus_firmware_report_bound(value, label):
    # Match the pretty JSON written by build/run, including the field wrapper.
    encoded = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode("ascii")
    require(len(encoded) <= 128 * 1024, label + " exceeds its 128 KiB pretty-report budget")


def _native_venus_firmware_expected(base, admitted):
    """Private continuation after admission; no public expected-newc argument."""
    module = admitted["module"]
    expected, directories = module._append_firmware_payloads(base["archive"], admitted["payloads"])
    receipt = module._receipt(base["archive"], expected, directories, base["manifest"],
                              base["plan"], base["manifest_sha"], admitted["inputs"],
                              admitted["public_sources"])
    _native_venus_firmware_report_bound({"native_venus_firmware_inputs": receipt},
                                       "native Venus firmware input receipt")
    sources = {Path(path).name: value["identity"]
               for path, value in admitted["loaded_sources"].items()}
    return expected, receipt, sources


def _native_venus_firmware_baseline(base):
    compressed = gzip.compress(base["archive"], mtime=0)
    return compressed, {
        "name": NATIVE_VENUS_FIRMWARE_BASELINE,
        "gzip": {"bytes": len(compressed), "sha256": sha(compressed)},
        "newc": {"bytes": len(base["archive"]), "sha256": sha(base["archive"])},
    }


def _native_venus_firmware_file_capture(path, wanted):
    before = path.stat(follow_symlinks=False)
    raw, _ = read_observation_snapshot(path, CPUFREQ_BUNDLE_MAX_BYTES, "firmware runtime archive")
    after = path.stat(follow_symlinks=False)
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    require(stat.S_ISREG(before.st_mode) and
            all(getattr(before, key) == getattr(after, key) for key in fields) and
            same_json({"bytes": len(raw), "sha256": sha(raw)}, wanted),
            "native Venus firmware archive inode/content differs")
    return {"identity": wanted, "stat": {key: getattr(after, key) for key in fields}}


def native_venus_firmware_input_capture(artifacts, build_record):
    require(type(build_record) is dict and
            all(key in build_record for key in NATIVE_VENUS_FIRMWARE_BUILD_FIELDS) and
            type(build_record.get("native_venus_configuration")) is dict and
            build_record["native_venus_configuration"].get("external_firmware_input_added") is True,
            "native Venus firmware capture requires its selected build")
    sources = _native_venus_firmware_source_capture()
    require(same_json({Path(path).name: value["identity"] for path, value in sources.items()},
                      build_record["native_venus_firmware_sources"]),
            "native Venus firmware loaded-source declaration differs")
    baseline = build_record["native_venus_firmware_baseline"]
    require(type(baseline) is dict and set(baseline) == {"name", "gzip", "newc"} and
            baseline["name"] == NATIVE_VENUS_FIRMWARE_BASELINE,
            "native Venus firmware baseline declaration differs")
    return {"sources": sources, "artifacts": {
        str(artifacts / name): _native_venus_firmware_file_capture(artifacts / name, wanted)
        for name, wanted in ((NATIVE_VENUS_FIRMWARE_BASELINE, baseline["gzip"]),
                             ("initramfs.cpio.gz", build_record["artifacts"]["initramfs.cpio.gz"]))}}


def verify_native_venus_firmware_input_capture(capture, artifacts, build_record):
    require(type(capture) is dict and set(capture) == {"sources", "artifacts"} and
            same_json(native_venus_firmware_input_capture(artifacts, build_record), capture),
            "native Venus firmware current named source/archive capture changed")


def _build_native_venus_firmware(artifacts, build_record, base, directory):
    compressed, baseline = _native_venus_firmware_baseline(base)
    with (artifacts / NATIVE_VENUS_FIRMWARE_BASELINE).open("xb") as stream:
        require(stream.write(compressed) == len(compressed), "native Venus firmware baseline short write")
    (artifacts / NATIVE_VENUS_FIRMWARE_BASELINE).chmod(0o644)
    baseline_capture = _native_venus_firmware_file_capture(
        artifacts / NATIVE_VENUS_FIRMWARE_BASELINE, baseline["gzip"])
    with _native_venus_firmware_admission(directory) as admitted:
        expected, receipt, sources = _native_venus_firmware_expected(base, admitted)
        selected = gzip.compress(expected, mtime=0)
        require(len(selected) <= CPUFREQ_BUNDLE_MAX_BYTES,
                "native Venus firmware selected archive exceeds the existing bound")
        with (artifacts / "initramfs.cpio.gz").open("xb") as stream:
            require(stream.write(selected) == len(selected), "native Venus firmware selected archive short write")
        (artifacts / "initramfs.cpio.gz").chmod(0o644)
        selected_id = {"bytes": len(selected), "sha256": sha(selected)}
        selected_capture = _native_venus_firmware_file_capture(artifacts / "initramfs.cpio.gz", selected_id)
    require(same_json(_native_venus_firmware_file_capture(
                artifacts / NATIVE_VENUS_FIRMWARE_BASELINE, baseline["gzip"]), baseline_capture) and
            same_json(_native_venus_firmware_file_capture(
                artifacts / "initramfs.cpio.gz", selected_id), selected_capture),
            "native Venus firmware written archive changed during admission finalization")
    _verify_native_venus_firmware_sources(admitted["loaded_sources"])
    # The receipt's final-input fact is released only after both contexts finish.
    build_record.update(native_venus_firmware_inputs=receipt,
                        native_venus_firmware_baseline=baseline,
                        native_venus_firmware_sources=sources)
    build_record["artifacts"]["initramfs.cpio.gz"] = selected_id
    capture = {"sources": admitted["loaded_sources"], "artifacts": {
        str(artifacts / NATIVE_VENUS_FIRMWARE_BASELINE): baseline_capture,
        str(artifacts / "initramfs.cpio.gz"): selected_capture}}
    verify_native_venus_firmware_input_capture(capture, artifacts, build_record)
    return capture


def _check_native_venus_firmware(artifacts, build_record, base, compressed, directory):
    require(all(key in build_record for key in NATIVE_VENUS_FIRMWARE_BUILD_FIELDS) and
            not any(key in build_record for key in NATIVE_VENUS_FIRMWARE_RUNTIME_FIELDS),
            "native Venus firmware build stage fields differ")
    baseline_raw, baseline = _native_venus_firmware_baseline(base)
    require(same_json(build_record["native_venus_firmware_baseline"], baseline),
            "native Venus firmware baseline reconstruction differs")
    retained, _ = read_observation_snapshot(artifacts / NATIVE_VENUS_FIRMWARE_BASELINE,
                                          CPUFREQ_BUNDLE_MAX_BYTES, "native Venus firmware baseline")
    require(retained == baseline_raw, "native Venus firmware retained baseline changed")
    with _native_venus_firmware_admission(directory) as admitted:
        expected, receipt, sources = _native_venus_firmware_expected(base, admitted)
        require(same_json(receipt, build_record["native_venus_firmware_inputs"]) and
                same_json(sources, build_record["native_venus_firmware_sources"]),
                "native Venus firmware input receipt or loaded sources differ")
        require(compressed == gzip.compress(expected, mtime=0) and
                same_json({"bytes": len(compressed), "sha256": sha(compressed)},
                          build_record["artifacts"]["initramfs.cpio.gz"]),
                "native Venus firmware selected gzip identity differs")
    return expected


def verify_native_venus_firmware_runtime_inputs(
        artifacts, build_record, expected_sha, *, native_venus_firmware_inputs=False,
        native_venus_firmware_directory=None, native_qfprom_word_reference=None, native_videocc=False,
        l3_icc_trace_window=False):
    require(type(build_record) is dict, "native Venus firmware build record must be an object")
    l3_icc_trace_window_configuration(l3_icc_trace_window, CPUFREQ_PROFILE,
        native_venus=build_record.get("native_venus_configuration") is not None)
    options = native_venus_firmware_options(
        native_venus_firmware_inputs, native_venus_firmware_directory,
        native_venus=build_record.get("native_venus_configuration") is not None, record=build_record)
    if not options:
        return None
    capture = native_venus_firmware_input_capture(artifacts, build_record)
    check_native_venus_payloads(artifacts, build_record, expected_sha,
                               native_qfprom_word_reference=native_qfprom_word_reference,
                               native_videocc=native_videocc, l3_icc_trace_window=l3_icc_trace_window, **options)
    receipt = build_record["native_venus_firmware_inputs"]
    receipt_raw = json.dumps(receipt, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    _native_venus_firmware_report_bound({"native_venus_firmware_inputs": receipt},
                                       "native Venus firmware input receipt")
    verify_native_venus_firmware_input_capture(capture, artifacts, build_record)
    result = {"schema": "tb371fc-native-venus-firmware-runtime-inputs-v1",
            "baseline": build_record["native_venus_firmware_baseline"],
            "selected_gzip": build_record["artifacts"]["initramfs.cpio.gz"],
            "selected_newc": receipt["archive_identity"],
            "receipt_identity": {"bytes": len(receipt_raw), "sha256": sha(receipt_raw)},
            "source_identities": build_record["native_venus_firmware_sources"],
            "input_capture": capture, "verification_completed": True,
            "source_authentication_verified": False,
            "source_authentication_scope": "the external fixed Linux commit and source inventory",
            "runtime_fd_inode_independently_reverified": False,
            "runtime_pass_fds_independently_observed": False,
            "firmware_loading_qualified": False, "pas9_qualified": False,
            "hfi_initialization_qualified": False, "native_probe_qualified": False,
            "physical_or_guest_qualification": False}
    _native_venus_firmware_report_bound({"native_venus_firmware_runtime_inputs": result},
                                       "native Venus firmware runtime input report")
    return result


def retain_native_venus_firmware(record, artifacts, build_record, expected_sha, capture, *,
                                  firmware_directory, native_qfprom_word_reference=None, native_videocc=False,
                                   l3_icc_trace_window=False):
    result = {"schema": "tb371fc-native-venus-firmware-retention-v1",
              "verification_completed": False, "qualified": False,
              "firmware_loading_qualified": False, "pas9_qualified": False,
              "hfi_initialization_qualified": False, "native_probe_qualified": False,
              "physical_or_guest_qualification": False}
    record["native_venus_firmware_retention"] = result
    try:
        verify_native_venus_firmware_input_capture(capture, artifacts, build_record)
        inputs = verify_native_venus_firmware_runtime_inputs(
            artifacts, build_record, expected_sha, native_venus_firmware_inputs=True,
            native_venus_firmware_directory=firmware_directory,
            native_qfprom_word_reference=native_qfprom_word_reference, native_videocc=native_videocc,
            l3_icc_trace_window=l3_icc_trace_window)
        verify_native_venus_firmware_input_capture(capture, artifacts, build_record)
        completed = {**result, "inputs": inputs, "verification_completed": True}
        _native_venus_firmware_report_bound({"native_venus_firmware_retention": completed},
                                           "native Venus firmware retention report")
        result.update(completed)
    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as exc:
        result["error"] = str(exc)[:240]
    return result["verification_completed"]


def native_venus_input_capture(artifacts, build_record):
    expected = {
        HERE / "mm8013_ktz_consumer_init.c":
            L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"],
        artifacts / "native-venus-plan.h": build_record["native_venus_header"],
        artifacts / "init": build_record["native_venus_init"],
        artifacts / "build.json": identity(artifacts / "build.json"),
    }
    require(same_json(json.loads(read_verified_bytes(artifacts / "build.json"),
                                object_pairs_hook=unique_json_fields), build_record),
            "native Venus retained build record differs")
    return {str(path): native_qbw_snapshot(path, ident) for path, ident in expected.items()}


def verify_native_venus_input_capture(capture, artifacts):
    required = {str(HERE / "mm8013_ktz_consumer_init.c"),
                *(str(artifacts / name) for name in ("native-venus-plan.h", "init", "build.json"))}
    stat_fields = {"st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"}
    require(type(capture) is dict and set(capture) == required,
            "native Venus source/input capture is incomplete")
    for captured in capture.values():
        require(type(captured) is dict and set(captured) == {"identity", "stat"} and
                type(captured["identity"]) is dict and set(captured["identity"]) == {"bytes", "sha256"} and
                type(captured["identity"]["bytes"]) is int and 0 < captured["identity"]["bytes"] <= 1024 * 1024 and
                type(captured["identity"]["sha256"]) is str and
                re.fullmatch(r"[0-9a-f]{64}", captured["identity"]["sha256"]) is not None and
                type(captured["stat"]) is dict and set(captured["stat"]) == stat_fields and
                all(type(value) is int for value in captured["stat"].values()),
                "native Venus source/input capture shape differs")
    require(same_json(capture[str(HERE / "mm8013_ktz_consumer_init.c")]["identity"],
                      L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"]),
            "native Venus captured C identity differs")
    for path, captured in capture.items():
        require(same_json(native_qbw_snapshot(Path(path), captured["identity"]), captured),
                "native Venus named input inode/content changed")


def validate_native_venus_usb_log(raw, record, root_plan, manifest_sha, probe):
    compiled = native_venus_compile_headers(record, root_plan, manifest_sha, probe)
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES, "bounded USB serial snapshot required")
    return _validate_usb_reference_protocol(raw, compiled["base_plans"]["usb"], manifest_sha,
                                            VENUS_CORE_MODULE_PROFILE)


def validate_native_venus_qbw_log(raw, record, root_plan, manifest_sha, probe, *,
                                  probe_parser_identity=None):
    compiled = native_venus_compile_headers(record, root_plan, manifest_sha, probe)
    usb = validate_native_venus_usb_log(raw, record, root_plan, manifest_sha, probe)
    plan = compiled["base_plans"]["qbw"]
    return _validate_native_qbw_protocol(
        raw, plan, usb, manifest_sha, probe, plan["required_masks"]["qcrypto.ko"],
        plan["required_masks"]["icc-bwmon.ko"], probe_parser_identity=probe_parser_identity)


def validate_native_venus_mdss_log(raw, record, root_plan, manifest_sha, probe, *,
                                   probe_parser_identity=None):
    compiled = native_venus_compile_headers(record, root_plan, manifest_sha, probe)
    usb = validate_native_venus_usb_log(raw, record, root_plan, manifest_sha, probe)
    native = validate_native_venus_qbw_log(
        raw, record, root_plan, manifest_sha, probe, probe_parser_identity=probe_parser_identity)
    plan, whole = compiled["base_plans"]["mdss"], compiled["msm_root_plan"]
    previous = [row["name"] for segment in ("usb", "qbw")
                for row in compiled["base_plans"][segment]["modules"]]
    return _validate_native_mdss_protocol(raw, plan, whole, previous, usb, native, manifest_sha,
                                          whole["required_mask"])


def validate_native_venus_log(raw, record, plan, manifest_sha256):
    """Parse a finite observation prefix. A returned report is never probe success."""
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES, "native Venus serial exceeds 64 MiB")
    native_venus_root_header(record, plan, manifest_sha256)
    marker = NATIVE_VENUS_MARKER.encode("ascii")
    previous_markers = {"usb": USB_MARKER.encode("ascii"),
                        "qbw": NATIVE_QBW_MARKER.encode("ascii"),
                        "mdss": NATIVE_MDSS_MARKER.encode("ascii")}
    rows, old, protocol_bytes = [], {}, 0
    def fields(payload):
        require(re.fullmatch(rb"[a-z][a-z0-9_]*=[!-<>-~]+(?: [a-z][a-z0-9_]*=[!-<>-~]+)*", payload) is not None,
                "native Venus record tokens differ")
        result = {}
        for token in payload.decode("ascii").split(" "):
            key, value = token.split("=", 1)
            require(key not in result, "native Venus duplicate field")
            result[key] = value
        return result
    def number(value, low=-(1 << 63), high=(1 << 64) - 1):
        require(type(value) is str and re.fullmatch(r"0|-?[1-9][0-9]*", value) and len(value) <= 20,
                "native Venus noncanonical integer")
        value = int(value)
        require(low <= value <= high, "native Venus integer outside its bound")
        return value
    physical_lf_count = raw.count(b"\n")
    for ordinal, line in enumerate(raw.split(b"\n"), 1):
        require(ordinal <= 1000001, "native Venus physical line budget exceeded")
        terminated = ordinal <= physical_lf_count if marker in line else True
        body = line[:-1] if line.endswith(b"\r") else line
        if marker in body:
            require(terminated and len(line) <= 4096 and body.count(marker) == 1,
                    "native Venus truncated or duplicated marker")
            payload = body.split(marker, 1)[1]
            require(len(payload) + len(marker) + 1 <= 960, "native Venus record exceeds 960 bytes")
            row = fields(payload)
            protocol_bytes += len(payload) + len(marker) + 1
            require(len(rows) < 192 and protocol_bytes <= NATIVE_VENUS_REPORT_MAX,
                    "native Venus protocol budget exceeded")
            rows.append((ordinal, row))
        for segment, prefix in previous_markers.items():
            at = body.find(prefix + b"record=module ")
            if at < 0:
                continue
            require(len(line) <= 4096, "native Venus predecessor record exceeds its bound")
            f = fields(body[at + len(prefix):])
            require(set(f) == {"record", "index", "name", "filename", "sha256", "open_rc", "load_rc", "close_rc"},
                    "native Venus predecessor fields differ")
            index = number(f["index"], 0, 27)
            require((segment, index) not in old, "native Venus duplicate predecessor")
            old[segment, index] = (ordinal, f)
    require(rows, "native Venus observations are absent")
    at, ready, pending = 0, 0, None
    result = {
        "schema": "tb371fc-native-venus-observation-v1", "protocol_complete": False,
        "manifest_sha256": manifest_sha256, "plan_sha256": plan["sha256"],
        "serial": {"bytes": len(raw), "sha256": sha(raw)}, "records": len(rows),
        "protocol_bytes": protocol_bytes, "previous_modules": [], "root_modules": [], "identity_observations": {},
        "probe_result_available": False, "probe_errno": None, "driver_probe_succeeded_inferred": False,
        "native_probe_qualified": False, "firmware_loading_qualified": False, "pas9_qualified": False,
        "hfi_initialization_qualified": False, "video_session_qualified": False,
        "physical_or_guest_qualification": False, "runtime_wired": False,
        "sysfs_observations_atomic": False, "managed_flags_observed": False, "seq0_associated": False,
    }
    class Incomplete(Exception):
        pass
    def take(kind, keys, expected=None):
        nonlocal at
        if at == len(rows):
            raise Incomplete()
        ordinal, f = rows[at]
        require(set(f) == {"record", *keys} and f["record"] == kind,
                "native Venus record order or fields differ")
        require(all(f.get(k) == str(v) for k, v in (expected or {}).items()),
                "native Venus record binding differs")
        at += 1
        return ordinal, f
    def triple(f):
        values = [number(f[k], -4095, 0) for k in ("open_rc", "load_rc", "close_rc")]
        require(values[0] == 0 or values[1:] == [-125, -125],
                "native Venus syscall return sequence differs")
        return values
    def observe(phase):
        _, f = take("observation", ("phase", "open_rc", "read_rc", "close_rc", "entries", "errors",
                    "matches", "eof", "init_rc", "init_state"), {"phase": phase})
        values = {k: number(v) for k, v in f.items() if k not in ("record", "phase")}
        require(-4095 <= values["open_rc"] <= 0 and -4095 <= values["read_rc"] <= 0 and
                -4095 <= values["close_rc"] <= 0 and 0 <= values["errors"] <= values["entries"] <= 4096 and
                0 <= values["matches"] <= values["entries"] and values["eof"] in (0, 1) and
                (values["eof"] == 1) == (values["read_rc"] == 0) and
                (values["open_rc"] == 0 or
                 (values["entries"] == 0 and values["read_rc"] == values["close_rc"] == -125)),
                "native Venus directory observation is inconsistent")
        require(-4095 <= values["init_rc"] <= 31 and -1 <= values["init_state"] <= 2 and
                (values["init_state"] < 0 or values["init_rc"] == (5, 7, 6)[values["init_state"]]),
                "native Venus module initstate observation differs")
        paths = {}
        unique = (values["matches"] == 1 and values["eof"] == 1 and
                  values["close_rc"] == 0 and values["errors"] == 0)
        for kind in ("device", "of", "driver", "owner"):
            _, f = take("identity", ("phase", "kind", "rc", "path"), {"phase": phase, "kind": kind})
            rc = number(f["rc"], -4095, 1)
            require(rc != 0 and ((rc == 1 and len(f["path"]) < 512 and
                    re.fullmatch(r"/sys/[A-Za-z0-9_+.,@:/-]+", f["path"]) and
                    all(p not in (".", "..") for p in f["path"].split("/"))) or
                    (rc < 0 and f["path"] == "unavailable")), "native Venus identity token differs")
            if kind in ("of", "driver") and not unique:
                require(rc == -125, "native Venus ambiguous device was observed")
            if kind == "device":
                require((rc == 1) == (values["matches"] > 0), "native Venus first match differs")
            paths[kind] = {"rc": rc, "path": f["path"]}
        result["identity_observations"][phase] = {
            **values, "paths": paths, "unique_complete_of_scan": unique,
            "expected_of_observed": paths["of"] == {"rc": 1, "path": NATIVE_VENUS_OF},
            "expected_driver_observed": paths["driver"] == {"rc": 1, "path": NATIVE_VENUS_DRIVER},
            "driver_module_link_observed": paths["owner"] == {"rc": 1, "path": NATIVE_VENUS_MODULE},
        }
    try:
        begin, _ = take("begin", ("manifest_sha256", "plan_sha256", "previous_count", "root_count"),
                        {"manifest_sha256": manifest_sha256, "plan_sha256": plan["sha256"],
                         "previous_count": len(plan["previous_modules"]), "root_count": len(plan["root_modules"])})
        for index, r in enumerate(plan["previous_modules"]):
            _, f = take("previous", ("index", "same_definition", "open_rc", "load_rc", "close_rc"), {"index": index})
            match = number(f["same_definition"], 0, 1)
            values = triple(f)
            key = r["segment"], r["segment_index"]
            require(key in old and old[key][0] < begin, "native Venus predecessor is not earlier in the same serial")
            source = old[key][1]
            require(all(source[k] == r[k] for k in ("name", "filename")) and
                    source["sha256"] == r["identity"]["sha256"] and
                    all(number(source[k], -4095, 0) == values[i]
                        for i, k in enumerate(("open_rc", "load_rc", "close_rc"))),
                    "native Venus predecessor identity or actual return differs")
            if match and values == [0, 0, 0] and ready & r["dependency_mask"] == r["dependency_mask"]:
                ready |= 1 << r["slot"]
            result["previous_modules"].append({"index": index, "same_definition": bool(match),
                                               "open_rc": values[0], "load_rc": values[1], "close_rc": values[2]})
        observe("before")
        for index, r in enumerate(plan["root_modules"]):
            reuse = r["previous_index"] >= 0
            eligible = ready & r["dependency_mask"] == r["dependency_mask"]
            action = "reuse" if reuse else "load" if eligible else "skip"
            _, f = take("module_begin", ("index", "action", "slot", "previous_index"),
                        {"index": index, "action": action, "slot": r["slot"], "previous_index": r["previous_index"]})
            pending = {"index": index, "filename": r["filename"], "action": action,
                       "returned": False, "open_rc": None, "load_rc": None, "close_rc": None}
            result["root_modules"].append(pending)
            _, f = take("module_end", ("index", "open_rc", "load_rc", "close_rc"), {"index": index})
            values = triple(f)
            if reuse:
                prior = result["previous_modules"][r["previous_index"]]
                require(values == [prior[k] for k in ("open_rc", "load_rc", "close_rc")],
                        "native Venus reuse does not match the actual predecessor")
            elif action == "skip":
                require(values == [-125, -125, -125], "native Venus skipped syscall was reported as called")
            elif values == [0, 0, 0]:
                ready |= 1 << r["slot"]
            pending.update(returned=True, open_rc=values[0], load_rc=values[1], close_rc=values[2])
            pending = None
        observe("after")
        _, end = take("end", ("ready_mask", "required_mask", "probe_result_available", "probe_errno_available",
                      "native_probe_qualified", "firmware_loading_qualified", "pas9_qualified",
                      "hfi_initialization_qualified", "physical_or_guest_qualification"),
                      {"ready_mask": ready, "required_mask": plan["required_mask"],
                       "probe_result_available": 0, "probe_errno_available": 0, "native_probe_qualified": 0,
                       "firmware_loading_qualified": 0, "pas9_qualified": 0, "hfi_initialization_qualified": 0,
                       "physical_or_guest_qualification": 0})
        result["protocol_complete"] = True
    except Incomplete:
        result["incomplete_after_record"] = at
    require(at == len(rows), "native Venus has records after its terminal state")
    result["ready_mask"] = ready
    result["required_module_receipts_zero"] = (result["protocol_complete"] and
        ready & plan["required_mask"] == plan["required_mask"])
    result["pending_module"] = pending
    result["all_module_records_returned"] = (len(result["root_modules"]) == len(plan["root_modules"]) and
                                             all(r["returned"] for r in result["root_modules"]))
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    require(len(encoded) <= NATIVE_VENUS_REPORT_MAX, "native Venus report exceeds 128 KiB")
    return result


def native_venus_observation_capture(path, snapshot):
    """Capture a named serial artifact, not an attestation of a closed runtime FD."""
    require(type(snapshot) is bytes and len(snapshot) <= PDC_TRACE_MAX_BYTES, "native Venus snapshot differs")
    path = Path(path)
    before = path.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode), "native Venus retained serial is not a regular file")
    verify_retained_observation(path, snapshot, PDC_TRACE_MAX_BYTES, "native Venus serial")
    after = path.stat(follow_symlinks=False)
    keys = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    require(all(getattr(before, k) == getattr(after, k) for k in keys),
            "native Venus serial changed while its named identity was captured")
    return {"identity": {"bytes": len(snapshot), "sha256": sha(snapshot)},
            "stat": {k: getattr(after, k) for k in keys}}


def verify_native_venus_observation_capture(path, snapshot, capture):
    require(same_json(native_venus_observation_capture(path, snapshot), capture),
            "native Venus retained serial inode/content changed")


def inspect_venus_core_bundle(args):
    """One explicit pinned input audit; no build, guest, module load or probe."""
    require(getattr(args, "l3_icc_memory_snapshot_inputs", False) is True,
            "Venus input audit requires explicit memory-snapshot input selection")
    summary, raw = read_cpufreq_bundle(
        args.icc_kernel_bundle, args.icc_bundle_sha256, venus_core_inputs=True,
        l3_icc_memory_snapshot_inputs=True)
    verify_cpufreq_bundle_retained(args.icc_kernel_bundle, raw)
    report = {
        "schema": "tb371fc-venus-core-bundle-input-check-v1",
        "input_bytes_verified": True, "retained_input_bytes_verified": True,
        "bundle": summary, "guest_started": False, "modules_loaded": False,
        "consumer_modinfo_or_depmod_executed": False, "consumer_cryptographic_reverification": False,
        **{key: False for key in VENUS_CORE_SCOPE_FALSE},
    }
    encoded = (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    require(len(encoded) <= VENUS_CORE_INPUT_REPORT_MAX_BYTES, "Venus input report exceeds 128 KiB")
    print(encoded.decode("ascii"), end="")


def cpufreq_bundle_record(record, *, usb_reference=False, qce_hash_inputs=False,
                          bwmon_inputs=False, msm_inputs=False, l3_icc_diagnostic_inputs=False,
                          l3_icc_memory_snapshot_inputs=False, venus_core_inputs=False):
    """Validate the producer contract before reading any caller-named payload.

    The external manifest SHA is the caller's authenticated artifact pin. A
    JSON 'qualified' flag alone is never an artifact source or a signature proof.
    """
    require(type(record) is dict and record.get("schema") == "tb371fc-icc-kernel-bundle-v1" and
            record.get("qualified_bundle") is True and
            record.get("physical_or_guest_qualification") is False and
            record.get("kernel_release") == CPUFREQ_RELEASE and
            record.get("source_commit") == CPUFREQ_BUNDLE_SOURCE,
            "a qualified same-build icc1 bundle is required; no old-kernel fallback")
    require(type(qce_hash_inputs) is bool, "hash22 input selection must be a bool")
    require(type(bwmon_inputs) is bool, "BWMON23 input selection must be a bool")
    require(type(msm_inputs) is bool, "MSM28 input selection must be a bool")
    require(type(venus_core_inputs) is bool, "Venus input selection must be a bool")
    if venus_core_inputs:
        require(usb_reference is False and qce_hash_inputs is False and bwmon_inputs is False and
                msm_inputs is False and l3_icc_memory_snapshot_inputs is True and
                l3_icc_diagnostic_inputs is False,
                "Venus input audit requires exclusive explicit memory-snapshot selection")
    else:
        require("venus_core_inputs" not in record,
                "Venus declarations require the separate input-only selector")
    l3_icc_input_options(l3_icc_diagnostic_inputs, l3_icc_memory_snapshot_inputs)
    if l3_icc_memory_snapshot_inputs:
        check_l3_icc_memory_snapshot_inputs(
            record, msm_inputs=msm_inputs, **({"venus_core_inputs": True} if venus_core_inputs else {}))
    else:
        require("l3_memory_snapshot" not in record,
                "memory snapshot declarations require explicit memory input selection")
        check_l3_icc_diagnostic_inputs(record, l3_icc_diagnostic_inputs, msm_inputs=msm_inputs)
    check_l3_icc_trace_events_inputs(record, venus_core_inputs=venus_core_inputs)
    if venus_core_inputs:
        cohort = tuple(venus_core_bundle_selection(record)["resolved_modules"])
    elif msm_inputs:
        require(usb_reference is False and qce_hash_inputs is False and bwmon_inputs is False and
                record.get("module_profile") == MSM_MODULE_PROFILE,
                "MSM28 input audit requires its exclusive explicit profile")
        cohort = MSM_MODULES
    elif bwmon_inputs:
        require(usb_reference is False and qce_hash_inputs is False and
                record.get("module_profile") == BWMON_MODULE_PROFILE,
                "BWMON23 input audit requires its exclusive explicit profile")
        cohort = BWMON_MODULES
    elif qce_hash_inputs:
        require(usb_reference is False and
                record.get("module_profile") == QCE_HASH_MODULE_PROFILE,
                "hash22 input audit requires its exclusive explicit profile")
        cohort = QCE_HASH_MODULES
    else:
        require(type(usb_reference) is bool and
                (record.get("module_profile") == USB_MODULE_PROFILE if usb_reference else
                 "module_profile" not in record), "bundle module profile requires matching USB opt-in")
        cohort = USB_MODULES if usb_reference else CPUFREQ_MODULES
    producer = record.get("producer")
    require(type(producer) is dict and producer.get("tracked_status") == "" and
            all(type(producer.get(k)) is str and re.fullmatch(r"[0-9a-f]{40}", producer[k])
                for k in ("commit", "tree")) and type(producer.get("files")) is dict,
            "bundle producer identity is incomplete")
    key_policy = record.get("key_policy")
    require(type(key_policy) is dict and all(type(value) is bool for value in key_policy.values()) and
            key_policy == {"new_default_kbuild_key": True, "public_certificate_in_Image_once": True,
                           "private_key_uploaded": False} and record.get("private_key_removed") is True,
        "fresh signing-key policy or private-key cleanup differs")
    files = record.get("public_files")
    wanted = {"Image", "config", "Module.symvers", "modules.builtin", "modules.order",
              "signing-certificate.der"} | {"modules/" + name for name in cohort}
    require(type(files) is dict and set(files) == wanted, "bundle public payload inventory differs")
    for row in files.values():
        require(type(row) is dict and set(row) == {"bytes", "sha256", "mode"} and
                type(row["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) and
                row["mode"] == "0644", "bundle payload identity/mode differs")
        cpufreq_integer(row["bytes"], 1, CPUFREQ_BUNDLE_MAX_BYTES, "bundle payload size")
    require(sum(row["bytes"] for row in files.values()) < 2 * CPUFREQ_BUNDLE_MAX_BYTES,
            "bundle aggregate payload budget exceeded")
    # The producer chmods only the public copies to 0644. Its original
    # installed modules and generated certificate retain their own modes.
    def original_identity_matches_public(original, copied):
        return (type(original) is dict and set(original) == {"bytes", "sha256", "mode"} and
                type(original["bytes"]) is int and original["bytes"] == copied["bytes"] and
                type(original["sha256"]) is str and original["sha256"] == copied["sha256"] and
                type(original["mode"]) is str and re.fullmatch(r"[0-7]{4}", original["mode"]) is not None)
    modules = record.get("modules")
    require(type(modules) is list and len(modules) == len(cohort) and
            all(type(row) is dict for row in modules) and
            [row.get("filename") for row in modules] == list(cohort),
            "same-build signed module cohort differs")
    names = {name[:-3].replace("-", "_") for name in cohort}
    installed_paths = set()
    for row in modules:
        name = row["filename"]
        require(row.get("name") == name[:-3].replace("-", "_") and
                row.get("identity") == files["modules/" + name] and
                original_identity_matches_public(row.get("installed_identity"), row["identity"]) and
                row.get("vermagic") == CPUFREQ_RELEASE + " SMP preempt mod_unload aarch64",
                "module identity, installed bytes or ABI differs")
        path = row.get("installed_path")
        require(type(path) is str and 0 < len(path) <= (512 if venus_core_inputs else 511) and
                not path.startswith("/") and
                ".." not in Path(path).parts and path.endswith("/" + name) and
                path not in installed_paths, "module installed path differs")
        installed_paths.add(path)
        deps = row.get("depends")
        require(type(deps) is list and all(type(dep) is str for dep in deps) and
                len(deps) == len(set(deps)) and
                {dep.replace("-", "_") for dep in deps} <= names,
                "module dependency escapes the new cohort")
        signature = row.get("signature")
        require(type(signature) is dict and signature.get("sig_id") == "PKCS#7" and
                signature.get("hash") == "sha512" and
                signature.get("verified_with_exact_generated_certificate") is True and
                all(type(signature.get(k)) is str and 0 < len(signature[k]) <= 512
                    for k in ("signer", "key_id")) and
                type(signature.get("detached_sha256")) is str and
                re.fullmatch(r"[0-9a-f]{64}", signature["detached_sha256"]),
                "module signature qualification is incomplete")
        cpufreq_integer(signature.get("detached_bytes"), 1, 1024 * 1024, "module signature size")
    closure = record.get("dependency_closure")
    require(type(closure) is dict and closure.get("modinfo_and_depmod_closure") is True and
            type(closure.get("selected_count")) is int and closure["selected_count"] == len(cohort) and
            type(closure.get("installed_count")) is int and closure["installed_count"] >= len(cohort) and
            type(closure.get("modules_dep")) is dict, "producer dependency closure is missing")
    # The fixed producer stores the original modules.dep identity here, not
    # its graph. Raw modules.dep is not one of the public payloads.
    dep_identity = closure["modules_dep"]
    require(set(dep_identity) == {"bytes", "sha256", "mode"} and
            type(dep_identity["bytes"]) is int and
            0 < dep_identity["bytes"] <= CPUFREQ_BUNDLE_MAX_BYTES and
            type(dep_identity["sha256"]) is str and
            re.fullmatch(r"[0-9a-f]{64}", dep_identity["sha256"]) is not None and
            type(dep_identity["mode"]) is str and
            re.fullmatch(r"[0-7]{4}", dep_identity["mode"]) is not None,
            "producer modules.dep identity is incomplete")
    require(original_identity_matches_public(record.get("generated_certificate"), files["signing-certificate.der"]) and
            type(record.get("config_delta")) is dict and
            record["config_delta"].get("CONFIG_INTERCONNECT_QCOM_OSM_L3") == {"from": "m", "to": "y"} and
            record["config_delta"].get("CONFIG_LOCALVERSION") ==
                {"from": '"-tb371fc-round17"', "to": '"-tb371fc-icc1"'} and
            type(record.get("source_only_preflight")) is dict and
            type(record.get("source_only_inventory_sha256")) is str and
            re.fullmatch(r"[0-9a-f]{64}", record["source_only_inventory_sha256"]),
            "bundle source/config/certificate qualification is incomplete")
    return files


def cpufreq_config(raw):
    require(type(raw) is bytes and 0 < len(raw) < 1024 * 1024, "bounded kernel config required")
    values = {}
    for line in raw.decode("ascii").splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if match or disabled:
            key, value = match.groups() if match else (disabled.group(1), "n")
            require(key not in values, "duplicate kernel configuration symbol")
            values[key] = value
    required = {
        "CONFIG_MODULES": "y", "CONFIG_MODULE_SIG": "y", "CONFIG_MODULE_SIG_ALL": "y",
        "CONFIG_MODULE_SIG_FORCE": "y", "CONFIG_MODULE_SIG_SHA512": "y",
        "CONFIG_MODULE_SIG_HASH": '"sha512"', "CONFIG_MODULE_SIG_KEY_TYPE_RSA": "y",
        "CONFIG_MODULE_SIG_KEY": '"certs/signing_key.pem"', "CONFIG_MODULE_COMPRESS": "n",
        "CONFIG_MODVERSIONS": "n", "CONFIG_MODULE_FORCE_LOAD": "n",
        "CONFIG_LOCALVERSION": '"-tb371fc-icc1"', "CONFIG_LOCALVERSION_AUTO": "n",
        "CONFIG_SYSTEM_TRUSTED_KEYS": '""', "CONFIG_INTERCONNECT_QCOM_OSM_L3": "y",
        "CONFIG_ARM_QCOM_CPUFREQ_HW": "y", "CONFIG_CPU_FREQ": "y",
        "CONFIG_CPU_FREQ_GOV_PERFORMANCE": "y", "CONFIG_IKCONFIG": "y",
    }
    require(values.get("CONFIG_MODULE_COMPRESS") == "n" and
            all(values.get(key, "n") == value for key, value in required.items()),
            "icc1 kernel must retain forced signing and built-in CPUFreq/OSM_L3/performance")
    return required


def read_cpufreq_bundle(directory, expected_sha, *, usb_reference=False, qce_hash_inputs=False,
                        bwmon_inputs=False, msm_inputs=False, l3_icc_diagnostic_inputs=False,
                        l3_icc_memory_snapshot_inputs=False, venus_core_inputs=False):
    require(type(venus_core_inputs) is bool, "Venus input selection must be a bool")
    venus_options = {"venus_core_inputs": True} if venus_core_inputs else {}
    require(type(expected_sha) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha),
            "CPUFreq requires an explicit externally pinned --icc-bundle-sha256")
    require(directory is not None, "CPUFreq requires --icc-kernel-bundle; no qualified bundle is bundled here")
    directory = Path(directory)
    require(not directory.is_symlink() and directory.is_dir(),
            "icc1 bundle root must be a direct directory")
    manifest, _ = read_observation_snapshot(directory / "bundle.json", 1024 * 1024, "icc1 manifest")
    require(sha(manifest) == expected_sha, "icc1 manifest differs from the external artifact pin")
    record = json.loads(manifest, object_pairs_hook=unique_json_fields)
    files = cpufreq_bundle_record(record, usb_reference=usb_reference, qce_hash_inputs=qce_hash_inputs,
                                  bwmon_inputs=bwmon_inputs, msm_inputs=msm_inputs,
                                  l3_icc_diagnostic_inputs=l3_icc_diagnostic_inputs,
                                  l3_icc_memory_snapshot_inputs=l3_icc_memory_snapshot_inputs,
                                  **venus_options)
    present = set()
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "icc1 bundle contains a symbolic link")
        if path.is_dir():
            require(path.relative_to(directory).as_posix() == "modules", "unexpected bundle directory")
        else:
            present.add(path.relative_to(directory).as_posix())
    require(present == set(files) | {"bundle.json"}, "icc1 bundle leaf whitelist differs")
    raw = {"bundle.json": manifest}
    for name, wanted in files.items():
        data, _ = read_observation_snapshot(directory / name, CPUFREQ_BUNDLE_MAX_BYTES, "icc1 payload")
        mode = format(stat.S_IMODE((directory / name).stat(follow_symlinks=False).st_mode), "04o")
        require({"bytes": len(data), "sha256": sha(data), "mode": mode} == wanted,
                "icc1 payload differs: " + name)
        raw[name] = data
    required_config = cpufreq_config(raw["config"])
    image = raw["Image"]
    require(len(image) > 64 and image[56:60] == b"ARMd" and sha(image) != IMAGE_SHA,
            "new AArch64 icc1 Image required")
    require(image.count(b"IKCFG_ST") == 1 and image.count(b"IKCFG_ED") == 1,
            "new Image embedded config markers differ")
    start, end = image.index(b"IKCFG_ST") + 8, image.index(b"IKCFG_ED")
    require(start < end and end - start < 1024 * 1024 and
            cpufreq_gunzip(image[start:end], 1024 * 1024, "Image IKCONFIG") == raw["config"], "new Image/config binding differs")
    certificate = raw["signing-certificate.der"]
    require(256 < len(certificate) <= 65536 and image.count(certificate) == 1,
            "generated public signing certificate must occur once in the new Image")
    require(sum(line in ("drivers/interconnect/qcom/icc-osm-l3.ko",
                        "kernel/drivers/interconnect/qcom/icc-osm-l3.ko")
                for line in raw["modules.builtin"].decode("ascii").splitlines()) == 1,
            "OSM_L3 must occur exactly once as built-in")
    old_tsv = read_verified_bytes(EVIDENCE / "round17-modules.tsv")
    require(sha(old_tsv) == CPUFREQ_OLD_MODULES_SHA, "historical cohort inventory changed")
    old = list(csv.DictReader(old_tsv.decode("ascii").splitlines(), delimiter="\t"))
    require(len(old) == 15 and {row["filename"] for row in old} == set(CPUFREQ_MODULES),
            "historical module inventory differs")
    old = {row["filename"]: row["sha256"] for row in old}
    magic = b"~Module signature appended~\n"
    for row in record["modules"]:
        name = row["filename"]
        data = raw["modules/" + name]
        require((name not in old or sha(data) != old[name]) and data.endswith(magic),
                "old or unsigned module cannot join icc1")
        end = len(data) - len(magic)
        require(end >= 12, "module signature trailer is truncated")
        trailer = data[end - 12:end]
        size = struct.unpack(">I", trailer[8:])[0]
        require(trailer[:8] == bytes((0, 0, 2, 0, 0, 0, 0, 0)) and 0 < size < end - 12,
                "module PKCS#7 trailer differs")
        payload, signature = data[:end - 12 - size], data[end - 12 - size:end - 12]
        require(len(payload) >= 64 and payload[:6] == b"\x7fELF\x02\x01" and
                struct.unpack_from("<HH", payload, 16) == (1, 183),
                "new module must be an AArch64 ELF relocatable")
        require(row["signature"]["detached_bytes"] == len(signature) and
                row["signature"]["detached_sha256"] == sha(signature) and
                (b"vermagic=" + row["vermagic"].encode("ascii") + b"\0") in payload,
                "module signature or vermagic bytes differ from the qualified producer")
    ktz = raw["modules/tb371fc-ktz8866.ko"]
    require(b"failed to enable shared HWEN gate" in ktz and
            b"devm_regulator_get_enable_optional" in ktz, "new KTZ module lost the genuine supplier path")
    summary = {"manifest": {"bytes": len(manifest), "sha256": expected_sha},
               "producer_commit": record["producer"]["commit"], "producer_tree": record["producer"]["tree"],
               "source_commit": record["source_commit"], "kernel_release": CPUFREQ_RELEASE,
               "public_files": files, "required_config": required_config,
               "new_signed_module_count": len(record["modules"]), "old_modules_reused": 0,
               "producer_signature_verification": True, "consumer_cryptographic_reverification": False,
               "producer_dependency_closure_verification": True,
               "consumer_dependency_graph_reverification": False,
               "physical_or_guest_qualification": False}
    if qce_hash_inputs or bwmon_inputs or msm_inputs or venus_core_inputs:
        summary["module_profile"] = (VENUS_CORE_MODULE_PROFILE if venus_core_inputs else
                                     MSM_MODULE_PROFILE if msm_inputs else
                                     BWMON_MODULE_PROFILE if bwmon_inputs else QCE_HASH_MODULE_PROFILE)
        summary["qce_hash_inputs"], summary["producer_qce_config_dependency_sources"] = (
            check_qce_hash_bundle_inputs(record, raw, bwmon_inputs=bwmon_inputs, msm_inputs=msm_inputs,
                                        **venus_options))
        summary["usb_required_config"] = check_usb_kernel_config(raw["config"])
        summary["consumer_qce_config_builtin_reverification"] = True
        summary["consumer_qce_config_source_reverification"] = False
        summary["consumer_qce_baseline_reverification"] = False
    if bwmon_inputs or msm_inputs or venus_core_inputs:
        summary["bwmon_inputs"], summary["producer_bwmon_config_dependency_sources"] = (
            check_bwmon_bundle_inputs(record, raw, msm_inputs=msm_inputs, **venus_options))
        summary["consumer_bwmon_config_builtin_reverification"] = True
        summary["consumer_bwmon_config_source_reverification"] = False
        summary["consumer_bwmon_baseline_reverification"] = False
    if msm_inputs or venus_core_inputs:
        summary["msm_inputs"] = check_msm_bundle_inputs(record, raw, **venus_options)
        if msm_inputs:
            summary["msm_module_plan"] = msm_module_plan(
                record, **l3_icc_input_options(l3_icc_diagnostic_inputs, l3_icc_memory_snapshot_inputs))
        summary["consumer_msm_config_builtin_reverification"] = True
        summary["consumer_msm_baseline_reverification"] = False
        summary["consumer_msm_declared_dependency_graph_checked"] = True
    if venus_core_inputs:
        summary["venus_core_inputs"], summary["venus_core_declared_module_plan"] = (
            check_venus_core_bundle_inputs(record, raw, expected_sha))
    if l3_icc_diagnostic_inputs:
        summary["l3_icc_diagnostic_inputs"] = check_l3_icc_diagnostic_inputs(
            record, True, msm_inputs=msm_inputs)
    if l3_icc_memory_snapshot_inputs:
        summary["l3_icc_memory_snapshot_inputs"] = check_l3_icc_memory_snapshot_inputs(
            record, raw, msm_inputs=msm_inputs, **venus_options)
        # The existing Image/config equality gate above was actually evaluated.
        summary["l3_icc_memory_snapshot_inputs"]["consumer_image_ikconfig_reverified"] = True
    trace_inputs = check_l3_icc_trace_events_inputs(record, raw, **venus_options)
    if trace_inputs is not None:
        trace_inputs["consumer_image_ikconfig_reverified"] = True
        summary[L3_ICC_TRACE_EVENTS_FIELD] = trace_inputs
    if usb_reference:
        summary["module_profile"] = USB_MODULE_PROFILE
        summary["usb_module_plan"] = usb_module_plan(record)
        summary["usb_required_config"] = check_usb_kernel_config(raw["config"])
    return summary, raw



def hash_bundle_config_values(config):
    """Parse public hash-cohort config bytes, without running Kconfig."""
    require(type(config) is bytes and 0 < len(config) < 1024 * 1024 and config.endswith(b"\n"),
            "hash22 requires a complete bounded config")
    values, disabled = {}, set()
    for line in config.decode("ascii").splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        unset = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if match or unset:
            key, value = match.groups() if match else (unset.group(1), "n")
            require(key not in values, "duplicate hash22 kernel configuration symbol")
            values[key] = value
            if unset:
                disabled.add(key)
    return values, disabled


def check_qce_hash_bundle_inputs(record, raw, *, bwmon_inputs=False, msm_inputs=False, venus_core_inputs=False):
    """Cross-check retained config/builtin/module bytes, not native execution.

    The external manifest pin authenticates the producer's source, baseline,
    CMS and depmod assertions. Only public payload bytes are reread here.
    """
    require(type(bwmon_inputs) is bool, "BWMON23 input selection must be a bool")
    require(type(msm_inputs) is bool and not (bwmon_inputs and msm_inputs),
            "MSM28 and BWMON23 input selections must be exclusive booleans")
    require(type(venus_core_inputs) is bool and not (venus_core_inputs and (msm_inputs or bwmon_inputs)),
            "Venus and older QCE input selections must be exclusive booleans")
    profile = (VENUS_CORE_MODULE_PROFILE if venus_core_inputs else MSM_MODULE_PROFILE if msm_inputs else
               BWMON_MODULE_PROFILE if bwmon_inputs else QCE_HASH_MODULE_PROFILE)
    cohort = (venus_core_bundle_selection(record)["resolved_modules"] if venus_core_inputs else
              MSM_MODULES if msm_inputs else BWMON_MODULES if bwmon_inputs else QCE_HASH_MODULES)
    claim = record.get("qce_hash_inputs")
    require(type(claim) is dict, "hash22 producer build-input record is required")
    baseline = claim.get("derived_baseline")
    baseline_keys = {"CONFIG_CRYPTO_USER_API", "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN",
                     *QCE_HASH_VISIBILITY}
    require(type(baseline) is dict and set(baseline) == baseline_keys,
            "hash22 producer baseline field inventory differs")
    for key, row in baseline.items():
        require(type(row) is dict and set(row) == {"present", "value"} and
                type(row["present"]) is bool and
                row["present"] == (row["value"] is not None),
                "hash22 producer baseline presence/value differs")
        if key == "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN":
            require(type(row["value"]) is str and
                    re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})", row["value"]) is not None and
                    -(1 << 31) <= int(row["value"]) < (1 << 31),
                    "hash22 producer baseline software threshold is not a bounded integer")
        else:
            allowed = (None, "n", "y") if key == QCE_HASH_VISIBILITY[0] else (None, "n", "m", "y")
            require(row["value"] in allowed and
                    (row["value"] is None or type(row["value"]) is str),
                    "hash22 producer baseline symbol is not a finite config value")

    values, disabled = hash_bundle_config_values(raw["config"])
    require(all(values.get(key) == value and (value != "n" or key in disabled)
                for key, value in QCE_HASH_CONFIG.items()),
            "hash22 effective configuration differs")
    require(all(key not in values for key in QCE_HASH_ABSENT),
            "hash22 hidden cipher/AEAD/software-threshold symbols must be absent")

    obsolete_key, *algorithm_keys = QCE_HASH_VISIBILITY
    obsolete_before = baseline[obsolete_key]["value"]
    visibility = {obsolete_key: "y" if obsolete_before is None else obsolete_before}
    for key in algorithm_keys:
        old = baseline[key]["value"]
        visibility[key] = "n" if visibility[obsolete_key] == "y" and old is None else old
    require(all((key not in values if value is None else
                 values.get(key) == value and (value != "n" or key in disabled))
                for key, value in visibility.items()),
            "hash22 effective AF_ALG visibility differs from the producer baseline")

    required_delta = {
        "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": {"from": "y", "to": "n"},
        "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": {"from": "n", "to": "y"},
        "CONFIG_CRYPTO_USER_API_HASH": {"from": "n", "to": "y"},
        "CONFIG_CRYPTO_DEV_QCE_SKCIPHER": {"from": "y", "to": None},
        "CONFIG_CRYPTO_DEV_QCE_AEAD": {"from": "y", "to": None},
        "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN": {
            "from": baseline["CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"]["value"], "to": None},
    }
    dynamic = {"CONFIG_CRYPTO_USER_API": "y", **visibility}
    delta = record["config_delta"]
    for key, after in dynamic.items():
        old = baseline[key]["value"]
        if old != after:
            required_delta[key] = {"from": old, "to": after}
        else:
            require(key not in delta, "unchanged hash22 baseline symbol has a claimed delta")
    require(all(json.dumps(delta.get(key), sort_keys=True) ==
                json.dumps(value, sort_keys=True) for key, value in required_delta.items()),
            "hash22 producer config delta differs from its baseline/effective values")

    builtin = raw["modules.builtin"]
    lines = builtin.decode("ascii").splitlines()
    retained = {}
    for name in QCE_HASH_BUILTINS:
        matches = [line for line in lines if line in (name, "kernel/" + name)]
        require(len(matches) == 1, "hash22 dependency is not exactly once built-in: " + name)
        retained[name] = matches[0]
    require(not any(line in ("drivers/crypto/qce/qcrypto.ko",
                              "kernel/drivers/crypto/qce/qcrypto.ko") for line in lines),
            "hash22 qcrypto must be the selected signed module, not built-in")
    selected = [row for row in record["modules"] if row["filename"] == "qcrypto.ko"]
    require(len(selected) == 1 and selected[0]["name"] == "qcrypto",
            "hash22 selected qcrypto row differs")
    qcrypto = {key: selected[0][key] for key in
               ("filename", "name", "identity", "depends", "vermagic", "signature")}
    wanted = {
        "schema": "tb371fc-qce-hash-build-inputs-v1",
        "module_profile": profile,
        "requested_module_count": len(cohort), "requested_modules": list(cohort),
        "configuration": {key: values.get(key) for key in
                          sorted(set(QCE_HASH_CONFIG) | set(QCE_HASH_ABSENT))},
        "builtin_entries": retained,
        "modules_builtin": {"bytes": len(builtin), "sha256": sha(builtin)},
        "source_driver_names": ["sha256-qce", "hmac-sha256-qce"],
        "af_alg_visibility_configuration": visibility,
        "runtime_self_tests_enabled": False, "self_tests_executed": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "physical_or_guest_qualification": False,
        "derived_baseline": baseline, "qcrypto_module": qcrypto,
    }
    require(json.dumps(claim, sort_keys=True) == json.dumps(wanted, sort_keys=True),
            "hash22 producer build-input claim differs from retained payloads")

    dependency_record = record.get("config_dependency_sources")
    require(type(dependency_record) is dict and
            type(dependency_record.get("fixed_sources")) is dict,
            "hash22 producer config dependency identities are required")
    sources = {}
    for path, (size, digest) in QCE_HASH_DEPENDENCY_SOURCES.items():
        row = dependency_record["fixed_sources"].get(path)
        require(type(row) is dict and set(row) == {"bytes", "sha256", "mode"} and
                type(row["bytes"]) is int and row["bytes"] == size and
                row["sha256"] == digest and type(row["mode"]) is str and
                re.fullmatch(r"[0-7]{4}", row["mode"]) is not None,
                "hash22 producer config source identity differs: " + path)
        sources[path] = row
    return wanted, sources


def check_bwmon_bundle_inputs(record, raw, *, msm_inputs=False, venus_core_inputs=False):
    """Bind modular BWMON declarations to public bytes, not native observations."""
    require(type(msm_inputs) is bool, "MSM28 input selection must be a bool")
    require(type(venus_core_inputs) is bool and not (venus_core_inputs and msm_inputs),
            "Venus and MSM28 BWMON input selections must be exclusive booleans")
    profile = VENUS_CORE_MODULE_PROFILE if venus_core_inputs else MSM_MODULE_PROFILE if msm_inputs else BWMON_MODULE_PROFILE
    cohort = (venus_core_bundle_selection(record)["resolved_modules"] if venus_core_inputs else
              MSM_MODULES if msm_inputs else BWMON_MODULES)
    require(record.get("module_profile") == profile,
            "BWMON23 requires its explicit outer profile")
    claim = record.get("bwmon_inputs")
    require(type(claim) is dict, "BWMON23 producer build-input record is required")
    values, _ = hash_bundle_config_values(raw["config"])
    require(values.get("CONFIG_QCOM_ICC_BWMON") == "m" and
            "CONFIG_QCOM_ICC_BWMON" not in record["config_delta"],
            "BWMON23 must retain explicit m without a claimed configuration change")
    builtin = raw["modules.builtin"]
    path = "drivers/soc/qcom/icc-bwmon.ko"
    require(not any(line in (path, "kernel/" + path)
                    for line in builtin.decode("ascii").splitlines()),
            "BWMON23 must deliver icc-bwmon as a module, not built-in")
    selected = [row for row in record["modules"] if row["filename"] == "icc-bwmon.ko"]
    require(len(selected) == 1 and selected[0]["name"] == "icc_bwmon",
            "BWMON23 selected icc-bwmon row differs")
    bwmon = {key: selected[0][key] for key in (
        "filename", "name", "identity", "installed_identity", "installed_path",
        "depends", "vermagic", "signature")}
    dependency_record = record.get("config_dependency_sources")
    require(type(dependency_record) is dict and
            type(dependency_record.get("fixed_sources")) is dict,
            "BWMON23 producer config dependency identities are required")
    sources = {}
    for name, (size, digest) in BWMON_DEPENDENCY_SOURCES.items():
        row = dependency_record["fixed_sources"].get(name)
        require(type(row) is dict and set(row) == {"bytes", "sha256", "mode"} and
                type(row["bytes"]) is int and row["bytes"] == size and
                row["sha256"] == digest and type(row["mode"]) is str and
                re.fullmatch(r"[0-7]{4}", row["mode"]) is not None,
                "BWMON23 producer config source identity differs: " + name)
        sources[name] = row
    wanted = {
        "schema": "tb371fc-bwmon-build-inputs-v1",
        "module_profile": profile,
        "requested_module_count": len(cohort), "requested_modules": list(cohort),
        "configuration": {"CONFIG_QCOM_ICC_BWMON": {
            "baseline": {"present": True, "value": "m"},
            "effective": {"present": True, "value": "m"}, "requested_change": False}},
        "baseline_config": dict(BWMON_BASELINE_CONFIG),
        "effective_config": {"bytes": len(raw["config"]), "sha256": sha(raw["config"])},
        "modules_builtin": {"bytes": len(builtin), "sha256": sha(builtin)},
        "module_builtin_path": path, "module_builtin_present": False,
        "source_driver_name": "qcom-bwmon", "source_dependencies": sources,
        "bwmon_module": bwmon,
        "native_binding_qualified": False, "native_mmio_observed": False,
        "native_traffic_accounted": False, "native_irq_observed": False,
        "native_icc_request_observed": False, "physical_or_guest_qualification": False,
    }
    require(json.dumps(claim, sort_keys=True) == json.dumps(wanted, sort_keys=True),
            "BWMON23 producer build-input claim differs from retained payloads")
    return wanted, sources


def check_msm_bundle_inputs(record, raw, *, venus_core_inputs=False):
    """Cross-link MSM producer declarations to retained public bytes only."""
    require(type(venus_core_inputs) is bool, "Venus input selection must be a bool")
    profile = VENUS_CORE_MODULE_PROFILE if venus_core_inputs else MSM_MODULE_PROFILE
    cohort = venus_core_bundle_selection(record)["resolved_modules"] if venus_core_inputs else MSM_MODULES
    require(record.get("module_profile") == profile,
            "MSM28 requires its explicit outer profile")
    claim = record.get("msm_inputs")
    require(type(claim) is dict, "MSM28 producer build-input record is required")
    values, _ = hash_bundle_config_values(raw["config"])
    require(all(values.get(key) == value and key not in record["config_delta"]
                for key, value in MSM_CONFIG.items()),
            "MSM28 must retain its four explicit config values without a claimed change")
    builtin = raw["modules.builtin"]
    path = "drivers/gpu/drm/msm/msm.ko"
    require(not any(line in (path, "kernel/" + path)
                    for line in builtin.decode("ascii").splitlines()),
            "MSM28 must deliver msm as a module, not built-in")
    selected = [row for row in record["modules"] if row["filename"] == "msm.ko"]
    require(len(selected) == 1 and selected[0]["name"] == "msm" and
            selected[0]["installed_path"] == "kernel/" + path,
            "MSM28 selected msm module identity or installed path differs")
    msm = {key: selected[0][key] for key in (
        "filename", "name", "identity", "installed_identity", "installed_path",
        "depends", "vermagic", "signature")}
    wanted = {
        "schema": "tb371fc-msm-build-inputs-v1",
        "module_profile": profile,
        "requested_module_count": len(cohort), "requested_modules": list(cohort),
        "additional_modules": list(MSM_EXTRA_MODULES),
        "configuration": {key: {
            "baseline": {"present": True, "value": value},
            "effective": {"present": True, "value": value},
            "requested_change": False} for key, value in MSM_CONFIG.items()},
        "baseline_config": dict(BWMON_BASELINE_CONFIG),
        "effective_config": {"bytes": len(raw["config"]), "sha256": sha(raw["config"])},
        "modules_builtin": {"bytes": len(builtin), "sha256": sha(builtin)},
        "module_builtin_path": path, "module_builtin_present": False,
        "msm_module": msm,
        "native_binding_qualified": False, "native_pm_qualified": False,
        "native_display_qualified": False, "native_gpu_qualified": False,
        "native_icc_request_observed": False, "physical_or_guest_qualification": False,
    }
    require(json.dumps(claim, sort_keys=True) == json.dumps(wanted, sort_keys=True),
            "MSM28 producer build-input claim differs from retained payloads")
    return wanted


def msm_module_plan(record, *, l3_icc_diagnostic_inputs=False, l3_icc_memory_snapshot_inputs=False):
    """Plan the manifest's declared MSM dependency closure; do not run a loader."""
    cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=l3_icc_diagnostic_inputs,
                          l3_icc_memory_snapshot_inputs=l3_icc_memory_snapshot_inputs)
    rows = {row["name"]: row for row in record["modules"]}
    graph = {}
    for name, row in rows.items():
        deps = tuple(dep.replace("-", "_") for dep in row["depends"])
        require(len(deps) == len(set(deps)) and all(dep in rows for dep in deps),
                "MSM28 module dependencies are duplicated or outside the exact cohort")
        graph[name] = tuple(sorted(deps))
    state = {}
    def visit(name, order):
        require(state.get(name) != 1, "MSM28 module dependency cycle")
        if state.get(name) == 2:
            return
        state[name] = 1
        for dep in graph[name]:
            visit(dep, order)
        state[name] = 2
        order.append(name)
    all_order = []
    for name in rows:
        visit(name, all_order)
    state.clear()
    selected = []
    visit("msm", selected)
    require(1 <= len(selected) <= 28 and len(selected) == len(set(selected)) and
            selected[-1] == "msm", "MSM28 root load plan is not bounded")
    seen = set()
    modules = []
    for name in selected:
        require(set(graph[name]) <= seen, "MSM28 load plan is not topological")
        modules.append({"name": name, "filename": rows[name]["filename"],
                        "identity": rows[name]["identity"], "depends": list(graph[name])})
        seen.add(name)
    plan = {
        "schema": "tb371fc-msm-module-load-plan-v1",
        "module_profile": MSM_MODULE_PROFILE, "roots": ["msm.ko"],
        "modules": modules,
        "load_order": selected, "selected_module_count": len(selected),
        "dependency_source": "authenticated manifest modules[].depends",
        "all_packaged_module_dependencies_checked": True,
        "modules_loaded": False, "native_binding_qualified": False,
        "consumer_modinfo_or_depmod_executed": False,
    }
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return plan


def inspect_msm_bundle(args):
    """Check one pinned MSM28 bundle and plan loads; do not execute that plan."""
    summary, raw = read_cpufreq_bundle(args.icc_kernel_bundle, args.icc_bundle_sha256,
                                       msm_inputs=True,
                                       l3_icc_diagnostic_inputs=getattr(args, "l3_icc_diagnostic_inputs", False),
                                       l3_icc_memory_snapshot_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False))
    verify_cpufreq_bundle_retained(args.icc_kernel_bundle, raw)
    print(json.dumps({
        "schema": "tb371fc-msm-bundle-input-check-v1",
        "input_bytes_verified": True, "retained_input_bytes_verified": True,
        "bundle": summary, "guest_started": False, "modules_loaded": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "native_binding_qualified": False, "native_pm_qualified": False,
        "native_display_qualified": False, "native_gpu_qualified": False,
        "native_icc_request_observed": False, "self_tests_executed": False,
        "physical_or_guest_qualification": False,
    }, indent=2, sort_keys=True))


def inspect_bwmon_bundle(args):
    """Read one externally pinned BWMON23 bundle; never load, build or launch."""
    summary, raw = read_cpufreq_bundle(args.icc_kernel_bundle, args.icc_bundle_sha256,
                                       bwmon_inputs=True)
    verify_cpufreq_bundle_retained(args.icc_kernel_bundle, raw)
    print(json.dumps({
        "schema": "tb371fc-bwmon-bundle-input-check-v1",
        "input_bytes_verified": True, "retained_input_bytes_verified": True,
        "bundle": summary, "guest_started": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "native_binding_qualified": False, "native_mmio_observed": False,
        "native_traffic_accounted": False, "native_irq_observed": False,
        "native_icc_request_observed": False, "self_tests_executed": False,
        "physical_or_guest_qualification": False,
    }, indent=2, sort_keys=True))


def inspect_qce_hash_bundle(args):
    """Read one externally pinned hash22 bundle; never build or launch a guest."""
    summary, raw = read_cpufreq_bundle(args.icc_kernel_bundle, args.icc_bundle_sha256,
                                       qce_hash_inputs=True)
    verify_cpufreq_bundle_retained(args.icc_kernel_bundle, raw)
    print(json.dumps({
        "schema": "tb371fc-qce-hash-bundle-input-check-v1",
        "input_bytes_verified": True, "retained_input_bytes_verified": True,
        "bundle": summary, "guest_started": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "self_tests_executed": False, "physical_or_guest_qualification": False,
    }, indent=2, sort_keys=True))


def verify_cpufreq_bundle_retained(directory, raw):
    directory = Path(directory)
    require(not directory.is_symlink() and directory.is_dir(),
            "retained icc1 bundle root must be a direct directory")
    present = set()
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "retained icc1 bundle contains a symbolic link")
        if path.is_dir():
            require(path.relative_to(directory).as_posix() == "modules", "retained bundle directory differs")
        else:
            present.add(path.relative_to(directory).as_posix())
    require(present == set(raw), "retained icc1 bundle leaf inventory changed")
    for name, data in raw.items():
        verify_retained_observation(directory / name, data,
                                    CPUFREQ_BUNDLE_MAX_BYTES, "retained icc1 bundle")
        if name != "bundle.json":
            require(stat.S_IMODE((directory / name).stat(follow_symlinks=False).st_mode) == 0o644,
                    "retained icc1 payload mode changed")


def replace_cpufreq_payloads(original, init, modules):
    """Retain the R17 archive skeleton, replacing every old ABI module and PID1."""
    require(set(modules) == set(CPUFREQ_MODULES), "new module cohort is incomplete")
    replacements = {"init": init, **{"lib/modules/" + name: data for name, data in modules.items()}}
    entries, output, seen = parse_newc(original), bytearray(), set()
    require({name for name, _, _ in entries if name.endswith(".ko")} ==
            {"lib/modules/" + name for name in CPUFREQ_MODULES}, "archive module inventory differs")
    for name, fields, data in entries:
        fields = list(fields)
        if name in replacements:
            require(fields[1] & 0o170000 == 0o100000, "replacement must be a regular file")
            data = replacements[name]
            fields[6] = len(data)
            seen.add(name)
        output += b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
        output += name.encode("ascii") + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    require(seen == set(replacements), "an icc1 archive replacement is missing")
    after = parse_newc(bytes(output))
    require([(n, f, d) for n, f, d in entries if n not in replacements] ==
            [(n, f, d) for n, f, d in after if n not in replacements],
            "non-init/non-module archive skeleton changed")
    return bytes(output)


def cpufreq_dt_sources(source):
    result = {}
    for name, expected in CPUFREQ_DT_SOURCES.items():
        raw, _ = read_observation_snapshot(Path(source) / name, 1024 * 1024, "CPUFreq DT source")
        require(sha(raw) == expected, "CPUFreq requires fixed Linux v6.12.114 DT/ICC sources")
        result[name] = {"bytes": len(raw), "sha256": expected}
    return result


def check_cpufreq_dtb(nodes, strings):
    """Only validate the inherited mainline graph; do not invent ICC suppliers."""
    def cells(props, key, count=None):
        raw = props.get(key)
        require(type(raw) is bytes and len(raw) % 4 == 0 and
                (count is None or len(raw) == count * 4), "CPUFreq DT cell shape differs: " + key)
        return list(struct.unpack(">" + str(len(raw) // 4) + "I", raw))

    phandles = {}
    for name, props in nodes.items():
        if "phandle" in props:
            value = cells(props, "phandle", 1)[0]
            require(0 < value < 0xffffffff and value not in phandles, "CPUFreq DT phandle is ambiguous")
            phandles[value] = name
    require(all(nodes.get("/chosen", {}).get(key) == value for key, value in CPUFREQ_CHOSEN.items()),
            "CPUFreq DT must explicitly declare synthetic SO01/DF01, nominal XO and shared DCVS0")
    for node in (CPUFREQ_NODE, CPUFREQ_L3_NODE, CPUFREQ_GEM_NODE, CPUFREQ_MC_NODE):
        require(node in nodes and effective_status(nodes, node) == "enabled",
                "CPUFreq ICC supplier is disabled or missing")
    freq, l3 = nodes[CPUFREQ_NODE], nodes[CPUFREQ_L3_NODE]
    require(strings(freq.get("compatible", b"")) == ["qcom,sm8250-cpufreq-epss", "qcom,cpufreq-epss"] and
            cells(freq, "reg", 12) == [0, 0x18591000, 0, 0x1000, 0, 0x18592000, 0, 0x1000,
                                      0, 0x18593000, 0, 0x1000] and
            strings(freq.get("reg-names", b"")) == ["freq-domain0", "freq-domain1", "freq-domain2"] and
            cells(freq, "interrupts", 9) == [0, 30, 4, 0, 31, 4, 0, 19, 4] and
            strings(freq.get("interrupt-names", b"")) == ["dcvsh-irq-0", "dcvsh-irq-1", "dcvsh-irq-2"] and
            cells(freq, "#freq-domain-cells", 1) == [1] and cells(freq, "#clock-cells", 1) == [1],
            "CPUFreq resources/shared domain/LMH declarations differ")
    require(strings(l3.get("compatible", b"")) == ["qcom,sm8250-epss-l3", "qcom,epss-l3"] and
            cells(l3, "reg", 4) == [0, 0x18590000, 0, 0x1000] and
            cells(l3, "#interconnect-cells", 1) == [1],
            "SM8250-specific L3 +0x320 binding is required")
    require(strings(freq.get("clock-names", b"")) == ["xo", "alternate"] and
            strings(l3.get("clock-names", b"")) == ["xo", "alternate"] and
            cells(freq, "clocks", 4) == cells(l3, "clocks", 4),
            "CPUFreq and L3 clock declarations differ")
    fph, lph = cells(freq, "phandle", 1)[0], cells(l3, "phandle", 1)[0]
    gem, mc = nodes[CPUFREQ_GEM_NODE], nodes[CPUFREQ_MC_NODE]
    require(strings(gem.get("compatible", b"")) == ["qcom,sm8250-gem-noc"] and
            strings(mc.get("compatible", b"")) == ["qcom,sm8250-mc-virt"] and
            cells(gem, "#interconnect-cells", 1) == [2] and cells(mc, "#interconnect-cells", 1) == [2],
            "CPU DDR ICC providers differ")
    gph, mph = cells(gem, "phandle", 1)[0], cells(mc, "phandle", 1)[0]
    icc = [gph, 2, 0, mph, 1, 0, lph, 0, lph, 1]
    domains = []
    for domain, first in enumerate(CPUFREQ_CPUS):
        table = "/opp-table-cpu" + str(first)
        props = nodes.get(table, {})
        require(strings(props.get("compatible", b"")) == ["operating-points-v2"] and
                props.get("opp-shared") == b"", "CPU OPP table/shared property differs")
        oph = cells(props, "phandle", 1)[0]
        children = {name: prop for name, prop in nodes.items() if name.rsplit("/", 1)[0] == table}
        require(len(children) == (17, 18, 21)[domain], "mainline OPP inventory differs")
        rows = []
        for index, khz in enumerate(CPUFREQ_KHZ[domain]):
            node = table + "/opp-" + str(khz * 1000)
            row = nodes.get(node, {})
            require(effective_status(nodes, node) == "enabled" and
                    row.get("opp-hz") == struct.pack(">Q", khz * 1000) and
                    cells(row, "opp-peak-kBps", 2) == list(CPUFREQ_PEAKS[domain][index]) and
                    "turbo-mode" not in row, "SO01 row is not a non-boost mainline OPP")
            rows.append({"index": index, "khz": khz, "lval": CPUFREQ_LVALS[domain][index],
                         "peak_kBps": list(CPUFREQ_PEAKS[domain][index]), "opp_node": node})
        for cpu in range(8):
            if not CPUFREQ_MASKS[domain] & (1 << cpu):
                continue
            node = "/cpus/cpu@" + (format(cpu << 8, "x") if cpu else "0")
            props = nodes.get(node, {})
            require(effective_status(nodes, node) == "enabled" and
                    cells(props, "qcom,freq-domain", 2) == [fph, domain] and
                    cells(props, "clocks", 2) == [fph, domain] and
                    cells(props, "operating-points-v2", 1) == [oph] and
                    cells(props, "interconnects", 10) == icc,
                    "CPU domain/OPP/dual DDR+L3 ICC edge differs")
        domains.append({"domain": domain, "policy": first, "mask": CPUFREQ_MASKS[domain],
                        "opp_table": table, "opp_phandle": oph,
                        "mainline_opp_count": len(children), "rows": rows})
    return {"provenance": "synthetic", "lut_identity": 0x534f3031, "l3_lut_identity": 0x44463031,
            "xo_hz": 19200000, "dcvs_control": 0, "domains": domains,
            "frequency_node": CPUFREQ_NODE, "frequency_phandle": fph,
            "l3_node": CPUFREQ_L3_NODE, "l3_phandle": lph, "gem_phandle": gph, "mc_phandle": mph,
            "cpu0_interconnect_cells": icc, "l3_performance_offset": 0x320,
            "physical_lut_or_voltage_verified": False}



# The UFS extension is orthogonal to CPUFreq qualification and default-off.
# Only its own freshly-created synthetic disk is writable.
UFS_MARKER = "TB371FC_UFS_REFERENCE_V1 "
UFS_DISK_BYTES = 64 * 1024 * 1024
UFS_IO_OFFSET = 4 * 1024 * 1024
UFS_IO_BYTES = 32768
UFS_CHECKS = (
    ("hci_bound", 1), ("phy_bound", 1), ("block_parent", 1), ("scsi_lun0", 1),
    ("iommu_default_dma_strict", 1), ("block_open", 1), ("sector_bytes", 4096),
    ("capacity_bytes", UFS_DISK_BYTES), ("direct_write_bytes", UFS_IO_BYTES),
    ("fsync_rc", 0), ("direct_read_equal", 1), ("close_rc", 0),
    ("reopen_equal", 1), ("final_close_rc", 0),
)
UFS_CONFIG_KEYS = (
    "CONFIG_SCSI", "CONFIG_BLK_DEV_SD", "CONFIG_SCSI_UFSHCD",
    "CONFIG_SCSI_UFSHCD_PLATFORM", "CONFIG_SCSI_UFS_QCOM",
    "CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS", "CONFIG_ARM_SMMU",
    "CONFIG_IOMMU_DEFAULT_DMA_STRICT",
)


def usb_reference_configuration(enabled, profile, *, native_qce_bwmon=False, native_mdss=False):
    require(type(native_qce_bwmon) is bool and type(native_mdss) is bool and
            (not native_mdss or native_qce_bwmon), "native USB cohort selectors differ")
    require(type(enabled) is bool, "USB opt-in must be an explicit boolean")
    if not enabled:
        return None
    require(profile == CPUFREQ_PROFILE, "USB reference requires the qualified icc1 CPUFreq profile")
    return {"schema": "tb371fc-usb-reference-v1",
            "module_profile": MSM_MODULE_PROFILE if native_mdss else
                              BWMON_MODULE_PROFILE if native_qce_bwmon else USB_MODULE_PROFILE,
            "module_cohort_count": 28 if native_mdss else 23 if native_qce_bwmon else 21, "provenance": "synthetic",
            "scope": "module-load/provider-and-class-metadata/no-peer-observation",
            "external_peer_injected": False}


def bind_usb_reference_configuration(enabled, profile, build_record, *, native_qce_bwmon=False, native_mdss=False):
    expected = usb_reference_configuration(enabled, profile, native_qce_bwmon=native_qce_bwmon,
                                               native_mdss=native_mdss)
    if expected is None:
        require("usb_reference_configuration" not in build_record and
                "usb_module_plan" not in build_record and "usb_module_header" not in build_record,
                "USB-enabled inputs require an explicit --usb-reference at run time")
    else:
        actual = build_record.get("usb_reference_configuration")
        require(type(actual) is dict and set(actual) == set(expected) and
                all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in expected.items()), "USB build/run configuration differs")
    return expected


def usb_model_input_configuration(enabled, profile, *, usb_reference, ufs_reference):
    """Explicit public synthetic register/power input, not a physical capture."""
    require(all(type(value) is bool for value in (enabled, usb_reference, ufs_reference)),
            "USB model-input flags must be explicit booleans")
    if not enabled:
        return None
    require(profile == CPUFREQ_PROFILE and usb_reference and ufs_reference,
            "synthetic USB model inputs require the combined CPUFreq/USB/UFS profile")
    return {"schema": "tb371fc-usb-synthetic-model-inputs-v1",
            "filename": USB_MODEL_INPUT_NAME, "synthetic_input": True,
            "physical_hardware_tested": False, "ps5169_reset_image_measured": False,
            "ps5169_revision": 0xbeef, "ps5169_stock_seq": True,
            "ps5169_firmware_powered": True, "dio4480_firmware_powered": True,
            "public_fixture_repository": "cyjin-yl/qemu-tb371fc",
            "public_fixture_commit": "9f7b874c41400fd62f772a722462908f7b0d4755",
            "public_fixture_path": "tb371fc/tests/test_ps5169_reference.py",
            "public_fixture_sha256": "e48ce44426b8a63981a170f2d6c9ce32dd59f03cc30be123505a34583c8ff315"}


def bind_usb_model_input_configuration(enabled, profile, build_record, *,
                                       usb_reference, ufs_reference):
    expected = usb_model_input_configuration(
        enabled, profile, usb_reference=usb_reference, ufs_reference=ufs_reference)
    if expected is None:
        require("usb_model_input_configuration" not in build_record and
                "usb_model_input" not in build_record,
                "synthetic USB inputs require an explicit matching run flag")
    else:
        actual = build_record.get("usb_model_input_configuration")
        require(type(actual) is dict and set(actual) == set(expected) and
                all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in expected.items()), "USB model-input configuration differs")
        wanted = {"bytes": 256, "sha256": USB_MODEL_INPUT_SHA}
        actual = build_record.get("usb_model_input")
        require(type(actual) is dict and set(actual) == set(wanted) and
                all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in wanted.items()), "USB model-input identity differs")
    return expected


def usb_model_input_bytes():
    raw = bytearray((index * 37 + 11) & 255 for index in range(256))
    raw[0xac:0xb0] = bytes((0x87, 0x69, 0xef, 0xbe))
    require(sha(raw) == USB_MODEL_INPUT_SHA, "public synthetic PS5169 fixture changed")
    return bytes(raw)


def read_usb_model_input(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode), "USB model input must be a regular file")
        raw = stream.read(257)
        after = os.fstat(stream.fileno())
        named = path.stat(follow_symlinks=False)
        require(all(getattr(before, key) == getattr(after, key) for key in
                    ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")) and
                (named.st_dev, named.st_ino) == (before.st_dev, before.st_ino),
                "USB model input changed while reading")
    require(len(raw) == 256 and sha(raw) == USB_MODEL_INPUT_SHA,
            "USB model input is not the fixed public synthetic fixture")
    return {"bytes": len(raw), "sha256": sha(raw)}


def build_usb_model_input(out):
    path = out / USB_MODEL_INPUT_NAME
    with path.open("xb") as stream:
        stream.write(usb_model_input_bytes())
    path.chmod(0o400)
    return read_usb_model_input(path)


def snapshot_usb_model_input(artifacts, out):
    expected = read_usb_model_input(artifacts / USB_MODEL_INPUT_NAME)
    directory = out / "usb-model-input"
    directory.mkdir(mode=0o700)
    path = directory / USB_MODEL_INPUT_NAME
    fd = snapshot_file(artifacts / USB_MODEL_INPUT_NAME, path, 0o400)
    snapshot = {"path": path, "fd": fd, "expected": expected}
    try:
        verify_snapshots({USB_MODEL_INPUT_NAME: snapshot})
        require(snapshot["identity"] == expected, "USB model-input snapshot differs")
        return snapshot
    except BaseException:
        os.close(fd)
        raise


def bind_usb_model_input_descriptor(argv, snapshot):
    bound = list(argv)
    key = "ps5169-reference.handoff-file="
    positions = [at + 1 for at in range(len(bound) - 1)
                 if bound[at] == "-global" and bound[at + 1].startswith(key)]
    require(len(positions) == 1 and
            bound[positions[0]] == key + str(snapshot["path"]),
            "guard changed the explicit USB model-input file")
    fd = snapshot["fd"]
    require(type(fd) is int and fd >= 3, "USB model-input descriptor must be an owned integer")
    bound[positions[0]] = key + descriptor_path(fd)
    return bound


def usb_model_input_descriptors(base_fds, input_fd):
    """Keep the original six bindings and add exactly one distinct owned fd."""
    require(type(base_fds) is tuple and len(base_fds) == 6 and
            all(type(fd) is int and fd >= 3 for fd in base_fds) and
            len(set(base_fds)) == 6, "USB model input requires the original six distinct descriptors")
    require(type(input_fd) is int and input_fd >= 3 and input_fd not in base_fds,
            "USB model input requires one additional distinct descriptor")
    return (*base_fds, input_fd)


def retain_usb_model_input(record, snapshot, artifacts):
    """File retention only; never sets a guest or device completion flag."""
    result = {"verified": False}
    record["usb_model_input_retention"] = result
    try:
        source = read_usb_model_input(artifacts / USB_MODEL_INPUT_NAME)
        verify_snapshots({USB_MODEL_INPUT_NAME: snapshot})
        require(snapshot["identity"] == source == record.get("usb_model_input") ==
                record.get("usb_model_input_snapshot"), "retained USB model-input identities differ")
        result.update(input=source, snapshot=snapshot["identity"], same_inode=True, verified=True)
    except (OSError, ValueError) as exc:
        result["error"] = str(exc)[:240]
    return result["verified"]


def check_usb_kernel_config(raw):
    require(type(raw) is bytes and 0 < len(raw) < 1024 * 1024, "bounded USB kernel config required")
    values = {}
    for line in raw.decode("ascii").splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Z0-9_]+)=(.+)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Z0-9_]+) is not set", line)
        if match or disabled:
            key, value = match.groups() if match else (disabled.group(1), "n")
            require(key not in values, "duplicate USB kernel configuration symbol")
            values[key] = value
    require(all(values.get(key) == value for key, value in USB_REQUIRED_CONFIG.items()),
            "USB21 built-in/modular delivery configuration differs")
    return dict(USB_REQUIRED_CONFIG)


def usb_module_plan(record, *, native_qce_bwmon=False, native_mdss=False,
                    l3_icc_diagnostic_inputs=False, l3_icc_memory_snapshot_inputs=False):
    """Sort the authenticated modinfo graph; this does not re-run depmod."""
    require(type(native_qce_bwmon) is bool and type(native_mdss) is bool and
            (not native_mdss or native_qce_bwmon), "native USB plan selectors differ")
    cpufreq_bundle_record(record, l3_icc_diagnostic_inputs=l3_icc_diagnostic_inputs,
                          l3_icc_memory_snapshot_inputs=l3_icc_memory_snapshot_inputs,
                          **({"msm_inputs": True} if native_mdss else
                             {"bwmon_inputs": True} if native_qce_bwmon else {"usb_reference": True}))
    rows = {row["name"]: row for row in record["modules"]}
    graph = {}
    for name, row in rows.items():
        deps = tuple(dep.replace("-", "_") for dep in row["depends"])
        require(len(deps) == len(set(deps)) and all(dep in rows for dep in deps),
                "USB module dependencies are duplicated or outside the exact cohort")
        graph[name] = tuple(sorted(deps))
    state, all_order = {}, []
    def visit(name, order):
        require(state.get(name) != 1, "USB module dependency cycle")
        if state.get(name) == 2:
            return
        state[name] = 1
        for dep in graph[name]:
            visit(dep, order)
        state[name] = 2
        order.append(name)
    # Reject cycles even in packaged modules outside the five load roots.
    for name in rows:
        visit(name, all_order)
    state, selected = {}, []
    for filename in USB_LOAD_ROOTS:
        visit(filename[:-3].replace("-", "_"), selected)
    require(5 <= len(selected) <= 21 and len(selected) == len(set(selected)),
            "USB module load closure is not bounded")
    require(all(rows[name]["filename"] in USB_MODULES for name in selected),
            "USB roots cross into the separate native QCE/BWMON segment")
    plan = {"schema": "tb371fc-usb-module-load-plan-v1",
            "module_profile": MSM_MODULE_PROFILE if native_mdss else
                              BWMON_MODULE_PROFILE if native_qce_bwmon else USB_MODULE_PROFILE,
            "roots": list(USB_LOAD_ROOTS),
            "modules": [{"name": name, "filename": rows[name]["filename"],
                         "identity": rows[name]["identity"], "depends": list(graph[name])}
                        for name in selected]}
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return plan


def usb_module_header(plan, manifest_sha, *, native_qce_bwmon=False, native_mdss=False):
    """Only fixed filenames/names and authenticated SHA strings enter C tokens."""
    require(type(native_qce_bwmon) is bool and type(native_mdss) is bool and
            (not native_mdss or native_qce_bwmon), "native USB header selectors differ")
    require(type(manifest_sha) is str and re.fullmatch(r"[0-9a-f]{64}", manifest_sha),
            "USB module header requires the external manifest pin")
    require(type(plan) is dict and set(plan) == {"schema", "module_profile", "roots", "modules", "sha256"},
            "USB module header plan shape differs")
    unsigned = {key: value for key, value in plan.items() if key != "sha256"}
    require(plan["sha256"] == sha(json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("ascii")) and
            plan["schema"] == "tb371fc-usb-module-load-plan-v1" and
            plan["module_profile"] == (MSM_MODULE_PROFILE if native_mdss else
                                       BWMON_MODULE_PROFILE if native_qce_bwmon else USB_MODULE_PROFILE) and
            plan["roots"] == list(USB_LOAD_ROOTS) and
            type(plan["modules"]) is list and 5 <= len(plan["modules"]) <= 21,
            "USB module header plan identity differs")
    lines, seen = [], set()
    for row in plan["modules"]:
        require(type(row) is dict and set(row) == {"name", "filename", "identity", "depends"} and
                row["filename"] in USB_MODULES and
                row["name"] == row["filename"][:-3].replace("-", "_") and row["name"] not in seen and
                type(row["depends"]) is list and len(row["depends"]) <= 21 and
                all(type(dep) is str for dep in row["depends"]) and
                len(row["depends"]) == len(set(row["depends"])) and set(row["depends"]) <= seen,
                "USB module header is not a topological exact-name plan")
        ident = row["identity"]
        require(type(ident) is dict and set(ident) == {"bytes", "sha256", "mode"} and
                type(ident["bytes"]) is int and 0 < ident["bytes"] < CPUFREQ_BUNDLE_MAX_BYTES and
                ident["mode"] == "0644" and type(ident["sha256"]) is str and
                re.fullmatch(r"[0-9a-f]{64}", ident["sha256"]), "USB module header identity differs")
        lines.append("    {" + ", ".join(json.dumps(value) for value in
                     (row["name"], row["filename"], ident["sha256"])) + "},")
        seen.add(row["name"])
    require({name[:-3].replace("-", "_") for name in USB_LOAD_ROOTS} <= seen,
            "USB module header omits a required root")
    prefix = ("#define CONSUMER_USB_MODULE_PROFILE " + json.dumps(MSM_MODULE_PROFILE if native_mdss else BWMON_MODULE_PROFILE) + "\n"
              if native_qce_bwmon else "")
    comment = ("/* Generated USB segment of the externally pinned same-build MSM28 manifest. */\n"
               if native_mdss else
               "/* Generated USB segment of the externally pinned same-build BWMON23 manifest. */\n"
               if native_qce_bwmon else
               "/* Generated from the externally pinned same-build USB21 manifest. */\n")
    return (prefix + comment + "#define CONSUMER_USB_MANIFEST_SHA " + json.dumps(manifest_sha) + "\n"
            "#define CONSUMER_USB_PLAN_SHA " + json.dumps(plan["sha256"]) + "\n"
            "#define CONSUMER_USB_MODULE_COUNT " + str(len(lines)) + "\n"
            "#define CONSUMER_USB_MODULE_ROWS \\\n" + " \\\n".join(lines) + "\n").encode("ascii")


def replace_usb_cpufreq_payloads(original, init, modules):
    require(set(modules) == set(USB_MODULES), "USB21 archive cohort differs")
    base = replace_cpufreq_payloads(original, init, {name: modules[name] for name in CPUFREQ_MODULES})
    entries = parse_newc(base)
    require(entries[-1][0] == "TRAILER!!!", "USB archive needs its original terminal trailer")
    inode = max(fields[0] for _, fields, _ in entries) + 1
    require(inode + len(USB_EXTRA_MODULES) <= 0xffffffff, "USB archive inode space exhausted")
    added = []
    for index, name in enumerate(USB_EXTRA_MODULES):
        path, data = "lib/modules/" + name, modules[name]
        fields = [inode + index, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path) + 1, 0]
        added.append((path, fields, data))
    output = bytearray()
    for name, fields, data in [*entries[:-1], *added, entries[-1]]:
        output += b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
        output += name.encode("ascii") + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    after = parse_newc(bytes(output))
    new_names = {row[0] for row in added}
    require([(n, f, d) for n, f, d in after if n not in new_names] == entries,
            "USB append changed the retained 15-module archive skeleton")
    require({n: d for n, _, d in after if n.endswith(".ko")} ==
            {"lib/modules/" + name: data for name, data in modules.items()},
            "USB21 archive payloads differ")
    return bytes(output)


def check_usb_reference_dtb(path):
    nodes, strings = read_dtb(path)
    for role, node, _, _, compatible in USB_PROVIDERS:
        require(node in nodes and effective_status(nodes, node) == "enabled" and
                compatible in strings(nodes[node].get("compatible", b"")),
                "USB provider declaration differs: " + role)
    wrapper, core, hs, ss, vbus, typec, retimer, mux = (row[1] for row in USB_PROVIDERS)
    connector = typec + "/connector"
    require(connector in nodes and strings(nodes[connector].get("compatible", b"")) == ["usb-c-connector"] and
            nodes[connector].get("power-role") == b"dual\0" and
            nodes[connector].get("data-role") == b"dual\0" and
            nodes[core].get("dr_mode") == b"otg\0" and nodes[core].get("usb-role-switch") == b"",
            "USB connector must retain native dual-role operation")
    def handle(node):
        raw = nodes[node].get("phandle", b"")
        require(len(raw) == 4 and raw not in (b"\0" * 4, b"\xff" * 4),
                "USB DT provider phandle differs")
        return raw
    require(nodes[core].get("phys") == handle(hs) + handle(ss) + struct.pack(">I", 0) and
            nodes[core].get("phy-names") == b"usb2-phy\0usb3-phy\0" and
            nodes[typec].get("vdd-vbus-supply") == handle(vbus),
            "USB PHY/VBUS provider references differ")
    # The unchanged full-tree baseline check remains responsible for every
    # clock/reset/ICC/supply/graph property. These joins bind observed identities.
    return {"providers": [{"role": role, "node": USB_NODE_PREFIX + node,
                           "driver": "/sys/bus/" + bus + "/drivers/" + driver}
                          for role, node, bus, driver, _ in USB_PROVIDERS],
            "connector_node": USB_NODE_PREFIX + connector,
            "hardware_properties_modified": False,
            "class_device_of_node_assumed": False}


def validate_usb_reference_log(raw, plan, manifest_sha, *, native_qce_bwmon=False, native_mdss=False):
    """Qualify only the finite native module/link/class observations."""
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES, "bounded USB serial snapshot required")
    usb_module_header(plan, manifest_sha, native_qce_bwmon=native_qce_bwmon, native_mdss=native_mdss)
    return _validate_usb_reference_protocol(
        raw, plan, manifest_sha, MSM_MODULE_PROFILE if native_mdss else
        BWMON_MODULE_PROFILE if native_qce_bwmon else USB_MODULE_PROFILE)


def _validate_usb_reference_protocol(raw, plan, manifest_sha, module_profile):
    """The original finite protocol after a caller has rebuilt its exact header."""
    selected = []
    for number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        if USB_MARKER not in line:
            continue
        require(line.count(USB_MARKER) == 1 and len(selected) < 70, "duplicate or excessive USB records")
        payload = line.split(USB_MARKER, 1)[1]
        require(0 < len(payload) <= 960 and re.fullmatch(r"[!-~]+(?: [!-~]+)*", payload),
                "malformed USB record")
        pairs = [token.split("=") for token in payload.split(" ")]
        require(all(len(pair) == 2 and pair[0] and pair[1] for pair in pairs) and
                len({pair[0] for pair in pairs}) == len(pairs), "ambiguous USB fields")
        selected.append((number, dict(pairs)))
    require(len(selected) == 49 + len(plan["modules"]), "incomplete or duplicated USB observations")
    at, failures = 0, 0
    def take(kind, keys):
        nonlocal at
        number, row = selected[at]
        at += 1
        require(row.get("record") == kind and set(row) == {"record", *keys},
                "USB record order or field set differs")
        return number, row
    def integer(text, low=-4095, high=0):
        require(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,19})", text) is not None,
                "USB integer format differs")
        value = int(text)
        require(low <= value <= high, "USB integer is outside its bounded range")
        return value
    def identity(role, key):
        _, row = take("identity", ("role", "key", "value"))
        require(row["role"] == role and row["key"] == key, "USB identity ordering differs")
        return row["value"]
    def path(value):
        return (re.fullmatch(r"/sys/devices/platform/(?:[A-Za-z0-9_@,.:+-]+/)*[A-Za-z0-9_@,.:+-]+", value)
                is not None and not {".", ".."}.intersection(value.split("/")))
    _, config = take("configuration", ("module_profile", "manifest_sha256", "plan_sha256",
                                        "module_count", "provider_count"))
    require(config == {"record": "configuration",
                       "module_profile": module_profile,
                       "manifest_sha256": manifest_sha, "plan_sha256": plan["sha256"],
                       "module_count": str(len(plan["modules"])), "provider_count": "8"},
            "USB native load-plan/manifest binding differs")
    modules = []
    for index, expected in enumerate(plan["modules"]):
        number, row = take("module", ("index", "name", "filename", "sha256", "open_rc", "load_rc", "close_rc"))
        require(row["index"] == str(index) and row["name"] == expected["name"] and
                row["filename"] == expected["filename"] and row["sha256"] == expected["identity"]["sha256"],
                "USB native module order or identity differs")
        codes = {key: integer(row[key]) for key in ("open_rc", "load_rc", "close_rc")}
        passed = all(value == 0 for value in codes.values())
        failures += not passed
        modules.append({"line": number, "name": row["name"], "filename": row["filename"],
                        "sha256": row["sha256"], **codes, "passed": passed})
    providers = {}
    for index, (role, node, bus, driver, _) in enumerate(USB_PROVIDERS):
        number, row = take("provider", ("index", "role", "rc"))
        require(row["index"] == str(index) and row["role"] == role, "USB provider ordering differs")
        rc = integer(row["rc"], high=1)
        observed = {key: identity(role, key) for key in ("path", "node", "driver")}
        if rc == 1:
            require(path(observed["path"]) and observed["node"] == USB_NODE_PREFIX + node and
                    observed["driver"] == "/sys/bus/" + bus + "/drivers/" + driver,
                    "USB provider driver/OF join differs")
        failures += rc != 1
        providers[role] = {"line": number, "rc": rc, **observed}
    if all(row["rc"] == 1 for row in providers.values()):
        require(len({row["path"] for row in providers.values()}) == 8 and
                providers["core"]["path"].startswith(providers["wrapper"]["path"] + "/"),
                "USB provider paths are duplicated or the core has a different wrapper")
    classes = {}
    for role, parent_role in (("role_switch", "core"), ("typec_port", "typec")):
        number, row = take("class", ("role", "rc"))
        require(row["role"] == role, "USB class order differs")
        rc = integer(row["rc"], high=1)
        observed = {key: identity(role, key) for key in ("path", "parent", "entry")}
        if rc == 1:
            require(providers[parent_role]["rc"] == 1 and path(observed["path"]) and
                    observed["parent"] == providers[parent_role]["path"] and
                    observed["path"].startswith(observed["parent"] + "/") and
                    observed["path"].rsplit("/", 1)[1] == observed["entry"],
                    "USB class belongs to a different provider")
            require((re.fullmatch(r"port[0-9]+", observed["entry"]) is not None if role == "typec_port" else
                     observed["entry"].endswith("-role-switch")), "USB class entry name differs")
        failures += rc != 1
        classes[role] = {"line": number, "rc": rc, **observed}
    links = {}
    for name, expected_role in (("connector", "typec_port"), ("usb_role_switch", "role_switch")):
        number, row = take("link", ("name", "rc", "value"))
        require(row["name"] == name, "USB component link order differs")
        rc = integer(row["rc"], high=1)
        if rc == 1:
            require(classes[expected_role]["rc"] == 1 and row["value"] == classes[expected_role]["path"],
                    "USB component link points to a different class device")
        if rc == -2:
            require(row["value"] == "unavailable", "absent USB link contains an invented target")
        links[name] = {"line": number, "rc": rc, "target": row["value"]}
    link_codes = [row["rc"] for row in links.values()]
    failures += link_codes not in ([1, 1], [-2, -2])
    attributes = {}
    expected_attributes = (
        ("data_role", (b"[host] device\n", b"host [device]\n")),
        ("power_role", (b"[source] sink\n", b"source [sink]\n")),
        ("orientation", (b"unknown\n",)),
    )
    for name, allowed in expected_attributes:
        number, row = take("attribute", ("name", "rc", "value_hex"))
        require(row["name"] == name, "USB Type-C attribute order differs")
        rc = integer(row["rc"], high=63)
        if rc > 0:
            require(re.fullmatch(r"(?:[0-9a-f]{2}){1,63}", row["value_hex"]) is not None,
                    "USB Type-C attribute bytes are malformed")
            value = bytes.fromhex(row["value_hex"])
            require(len(value) == rc, "USB Type-C attribute byte count differs")
        else:
            require(row["value_hex"] == "-", "failed USB attribute contains invented bytes")
            value = b""
        passed = rc > 0 and value in allowed
        failures += not passed
        attributes[name] = {"line": number, "read_rc": rc, "raw_hex": row["value_hex"], "passed": passed}
    number, row = take("unattached", ("scan_rc", "partner_count", "cable_count"))
    scan_rc = integer(row["scan_rc"])
    partners, cables = (integer(row[key], 0, 128) for key in ("partner_count", "cable_count"))
    no_peer = scan_rc == 0 and partners == cables == 0
    failures += not no_peer
    unattached = {"line": number, "scan_rc": scan_rc, "partner_count": partners, "cable_count": cables,
                  "no_peer_observed": no_peer}
    _, row = take("window", ("started_ns", "completed_ns", "attempts"))
    started, completed = (integer(row[key], 0, 2**64 - 1) for key in ("started_ns", "completed_ns"))
    attempts = integer(row["attempts"], 1, 3000)
    failures += not (started > 0 and completed >= started)
    result_line, row = take("result", ("module_count", "providers", "classes", "failures"))
    require(row == {"record": "result", "module_count": str(len(modules)), "providers": "8",
                    "classes": "2", "failures": str(failures)} and at == len(selected),
            "USB result differs from its actual finite observations")
    return {"checks_passed": failures == 0, "failure_count": failures, "record_count": len(selected),
            "complete_line": result_line, "modules": modules, "providers": providers, "classes": classes,
            "component_links": links, "typec_attributes": attributes, "unattached": unattached,
            "observation_window": {"started_ns": started, "completed_ns": completed, "attempts": attempts,
                                   "atomic_or_persistent_state": False},
            "hidden_role_attribute_read": False, "class_device_of_node_assumed": False,
            "phy_ready_mmio_qualified": False, "host_or_gadget_enumeration_qualified": False,
            "pd_exchange_or_physical_port_qualified": False}


def retain_usb_reference(record, observations, serial_path, sources_verified, plan, manifest_sha,
                         bundle_directory, bundle_raw, *, native_qce_bwmon=False, native_mdss=False,
                         native_venus_plan=None, native_venus_probe=None):
    """Retain the independent child without changing any whole-profile flag."""
    child = {"passed": False, "launch_inputs_verified": bool(sources_verified),
             "retained_serial_verified": False, "retained_bundle_verified": False,
             "scope": "native module loads, provider/class links and a finite no-peer observation"}
    snapshot = observations.get("serial")
    try:
        require(snapshot is not None and plan is not None and bundle_raw is not None,
                "USB result lacks qualified inputs or a serial snapshot")
        child["serial"] = snapshot[1]
        if native_venus_plan is not None:
            manifest = json.loads(bundle_raw["bundle.json"], object_pairs_hook=unique_json_fields)
            child.update(validate_native_venus_usb_log(
                snapshot[0], manifest, native_venus_plan, manifest_sha, native_venus_probe))
        else:
            child.update(validate_usb_reference_log(snapshot[0], plan, manifest_sha,
                                                     native_qce_bwmon=native_qce_bwmon, native_mdss=native_mdss))
        text = snapshot[0].decode("utf-8", errors="strict")
        child["boot_and_pid1_observed"] = (
            BOOT_BANNER in text and "Linux version " + CPUFREQ_RELEASE + " " in text and
            MARKER + "step=pid1 actual=1 expected=1" in text)
        verify_retained_observation(serial_path, snapshot[0], PDC_TRACE_MAX_BYTES, "USB serial")
        child["retained_serial_verified"] = True
        verify_cpufreq_bundle_retained(bundle_directory, bundle_raw)
        child["retained_bundle_verified"] = True
        child["passed"] = bool(sources_verified and child["checks_passed"] and child["boot_and_pid1_observed"])
    except (OSError, UnicodeError, ValueError) as exc:
        child["error"] = str(exc)[:240]
    record["usb_reference"] = child


def ufs_reference_configuration(enabled, profile):
    require(type(enabled) is bool, "UFS opt-in must be an explicit boolean")
    if not enabled:
        return None
    require(profile == CPUFREQ_PROFILE, "UFS reference requires the qualified icc1 CPUFreq profile")
    return {"schema": "tb371fc-ufs-reference-v1", "provenance": "synthetic",
            "lun": 0, "disk_bytes": UFS_DISK_BYTES, "sector_bytes": 4096,
            "io_offset": UFS_IO_OFFSET, "io_bytes": UFS_IO_BYTES}


def bind_ufs_reference_configuration(enabled, profile, build_record):
    expected = ufs_reference_configuration(enabled, profile)
    if expected is None:
        require("ufs_reference_configuration" not in build_record,
                "UFS-enabled inputs require an explicit --ufs-reference at run time")
    else:
        actual = build_record.get("ufs_reference_configuration")
        require(type(actual) is dict and set(actual) == set(expected) and
                all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in expected.items()), "UFS build/run configuration differs")
    return expected


def check_ufs_kernel_config(raw):
    require(type(raw) is bytes and 0 < len(raw) < 1024 * 1024, "bounded UFS kernel config required")
    values = {}
    for line in raw.decode("ascii").splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Z0-9_]+)=(.+)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Z0-9_]+) is not set", line)
        if match or disabled:
            key, value = match.groups() if match else (disabled.group(1), "n")
            require(key not in values, "duplicate UFS kernel configuration symbol")
            values[key] = value
    require(all(values.get(key) == "y" for key in UFS_CONFIG_KEYS),
            "UFS requires built-in SCSI/UFS/QMP_UFS/SMMU and the retained strict DMA default")
    return {key: values[key] for key in UFS_CONFIG_KEYS}


def ufs_payload():
    return bytes((i * 37 + 0x61) & 255 for i in range(UFS_IO_BYTES))


def read_ufs_fixture(fixture):
    """Read the same owned inode; a disk is mutable, the executable inputs are not."""
    path, fd = fixture["path"], fixture["fd"]
    before, named = os.fstat(fd), path.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode) and stat.S_ISREG(named.st_mode) and
            (before.st_dev, before.st_ino) == (named.st_dev, named.st_ino) and
            before.st_size == UFS_DISK_BYTES, "UFS fixture identity/size changed")
    digest = hashlib.sha256()
    outside_zero = True
    for at in range(0, UFS_DISK_BYTES, 1024 * 1024):
        size = min(1024 * 1024, UFS_DISK_BYTES - at)
        chunk = os.pread(fd, size, at)
        require(len(chunk) == size, "short UFS fixture read")
        digest.update(chunk)
        first = max(0, min(size, UFS_IO_OFFSET - at))
        last = max(0, min(size, UFS_IO_OFFSET + UFS_IO_BYTES - at))
        if first == last:
            outside_zero = outside_zero and not any(chunk)
        else:
            outside_zero = outside_zero and not any(chunk[:first]) and not any(chunk[last:])
    payload = os.pread(fd, UFS_IO_BYTES, UFS_IO_OFFSET)
    after = os.fstat(fd)
    require(all(getattr(before, key) == getattr(after, key) for key in
                ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")),
            "UFS fixture changed during observation")
    return {"bytes": before.st_size, "sha256": digest.hexdigest(),
            "payload_bytes": len(payload), "payload_sha256": sha(payload),
            "payload_matches_expected": payload == ufs_payload(),
            "outside_payload_zero": outside_zero,
            "entire_disk_zero": outside_zero and not any(payload)}


def create_ufs_fixture(out):
    path = out / "ufs-reference-lun0.raw"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    fixture = {"path": path, "fd": fd}
    try:
        os.ftruncate(fd, UFS_DISK_BYTES)
        fixture["initial"] = read_ufs_fixture(fixture)
        require(fixture["initial"]["entire_disk_zero"], "new UFS fixture is not empty")
        return fixture
    except BaseException:
        os.close(fd)
        raise


def bind_ufs_fixture_descriptor(argv, fixture):
    """Retain the validated regular-file backend through QEMU's pass_fds."""
    bound = list(argv)
    replaced = 0
    for at in range(len(bound) - 1):
        if bound[at] != "-blockdev" or not bound[at + 1].startswith("{"):
            continue
        node = json.loads(bound[at + 1])
        if node.get("node-name") == "ufs-reference-file":
            require(node == {"driver": "file", "node-name": "ufs-reference-file",
                             "filename": str(fixture["path"])},
                    "guard changed the UFS fixture backend")
            node["filename"] = descriptor_path(fixture["fd"])
            bound[at + 1] = json.dumps(node)
            replaced += 1
    require(replaced == 1, "exactly one owned UFS file backend is required")
    return bound


def validate_ufs_reference_log(raw):
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES, "bounded UFS serial snapshot required")
    selected = []
    for line in raw.decode("utf-8", errors="strict").splitlines():
        if UFS_MARKER in line:
            require(line.count(UFS_MARKER) == 1, "repeated UFS marker")
            value = line.split(UFS_MARKER, 1)[1]
            require(len(value) <= 768, "oversized UFS record")
            selected.append(value)
    require(len(selected) == 4 + len(UFS_CHECKS) + 1, "incomplete or duplicated UFS records")
    identities = {}
    for name, line in zip(("hci", "block", "scsi", "iommu_group"), selected[:4]):
        match = re.fullmatch(r"record=identity name=" + name + r" path=([!-<>-~]{1,512})", line)
        require(match is not None, "invalid or reordered UFS identity")
        identities[name] = match.group(1)
    rows = []
    for (name, expected), line in zip(UFS_CHECKS, selected[4:-1]):
        match = re.fullmatch(r"record=check name=" + name +
                            r" actual=(-?[0-9]{1,12}) expected=([0-9]{1,12})", line)
        require(match is not None and int(match.group(2)) == expected,
                "invalid, reordered or wrong UFS check")
        actual = int(match.group(1))
        rows.append({"name": name, "actual": actual, "expected": expected, "passed": actual == expected})
    failures = sum(not row["passed"] for row in rows)
    require(selected[-1] == f"record=result checks={len(UFS_CHECKS)} failures={failures}",
            "UFS final result does not match its actual checks")
    if not failures:
        hci, block, scsi, group = (identities[name] for name in ("hci", "block", "scsi", "iommu_group"))
        require(re.fullmatch(r"/sys/devices/(?:[A-Za-z0-9_@,.:+-]+/)*1d84000\.ufshc", hci) is not None and
                re.fullmatch(re.escape(hci) + r"/host([0-9]+)/target\1:0:0/\1:0:0:0", scsi) is not None and
                re.fullmatch(re.escape(scsi) + r"/block/sd[a-z]+", block) is not None and
                re.fullmatch(r"/sys/kernel/iommu_groups/[0-9]+", group) is not None,
                "UFS block/SCSI/IOMMU identities do not belong to the declared HCI/LUN0")
    return {"checks_passed": failures == 0, "check_count": len(rows), "failure_count": failures,
            "identities": identities, "checks": rows}


def observe_ufs_reference(raw, fixture):
    """A child result cannot set any of the existing whole-profile flags."""
    record = {"passed": False, "retained_serial_verified": False,
              "synthetic_lun": 0, "initial_disk": fixture["initial"]}
    try:
        record["serial"] = observation_identity(raw, PDC_TRACE_MAX_BYTES)
        record.update(validate_ufs_reference_log(raw))
    except (UnicodeError, ValueError) as exc:
        record["error"] = str(exc)[:240]
    try:
        record["final_disk"] = read_ufs_fixture(fixture)
        record["host_payload_verified"] = (record["final_disk"]["payload_matches_expected"] and
                                           record["final_disk"]["outside_payload_zero"])
    except (OSError, ValueError) as exc:
        record["disk_error"] = str(exc)[:240]
        record["host_payload_verified"] = False
    return record


def retain_ufs_reference(record, observations, fixture, serial_path, sources_verified):
    """Keep finite UFS evidence even when another domain rejects the full run."""
    if fixture is None:
        return
    snapshot = observations.get("serial")
    if snapshot is None:
        record["ufs_reference"] = {"passed": False, "error": "no serial snapshot",
                                   "initial_disk": fixture["initial"]}
        return
    child = observe_ufs_reference(snapshot[0], fixture)
    child["launch_inputs_verified"] = sources_verified
    try:
        verify_retained_observation(serial_path, snapshot[0], PDC_TRACE_MAX_BYTES, "UFS serial")
        child["retained_serial_verified"] = True
    except (OSError, ValueError) as exc:
        child["retention_error"] = str(exc)[:240]
    child["passed"] = bool(sources_verified and child["retained_serial_verified"] and
                           child.get("checks_passed") and child.get("host_payload_verified"))
    record["ufs_reference"] = child



# Explicit native control/data consumer; existing input-only profiles stay closed.
NATIVE_QBW_MARKER = "TB371FC_NATIVE_QCE_BWMON_V1 "
NATIVE_QBW_PROBE = "qce-native-hash-probe"
NATIVE_QBW_ROOTS = ("icc-bwmon.ko", "qcrypto.ko")
NATIVE_QBW_SOURCES = ("mm8013_ktz_consumer.py", "mm8013_ktz_consumer_init.c",
                      "qce_native_hash_probe.c", "qce_native_hash_probe.py")
NATIVE_QBW_SIDS = ((0x592, 0), (0x598, 0), (0x599, 0), (0x59f, 0),
                   (0x586, 0x11), (0x596, 0x11))
NATIVE_QBW_PROVIDERS = (
    ("bam", "/soc@0/dma-controller@1dc4000", "bam-dma-engine", None,
     ("qcom,bam-v1.7.4", "qcom,bam-v1.7.0"), (0x1dc4000, 0x24000)),
    ("qce", "/soc@0/crypto@1dfa000", "qcrypto", "qcrypto",
     ("qcom,sm8250-qce", "qcom,sm8150-qce", "qcom,qce"), (0x1dfa000, 0x6000)),
    ("llcc_bwmon", "/soc@0/pmu@9091000", "qcom-bwmon", "icc_bwmon",
     ("qcom,sm8250-llcc-bwmon", "qcom,sc7280-llcc-bwmon"), (0x9091000, 0x1000)),
    ("cpu_bwmon", "/soc@0/pmu@90b6400", "qcom-bwmon", "icc_bwmon",
     ("qcom,sm8250-cpu-bwmon", "qcom,sdm845-bwmon"), (0x90b6400, 0x600)),
)


def native_qbw_configuration(enabled, profile, *, usb, ufs, model_inputs, sid=None, native_mdss=False):
    require(all(type(x) is bool for x in (enabled, usb, ufs, model_inputs, native_mdss)),
            "native QCE/BWMON selectors must be explicit booleans")
    if not enabled:
        require(sid is None, "native QCE SID requires the explicit native selector")
        require(not native_mdss, "native MDSS requires the explicit native selector")
        return None
    require(profile == CPUFREQ_PROFILE and usb and ufs and model_inputs,
            "native QCE/BWMON requires CPUFreq, USB, UFS and explicit synthetic USB inputs")
    require(type(sid) is int and 0 <= sid < 0x8000 and
            any((sid & ~mask) == (value & ~mask) for value, mask in NATIVE_QBW_SIDS),
            "native QCE requires an explicit SID matching the retained DT stream rules")
    return {"schema": "tb371fc-native-qce-bwmon-v1", "module_profile": MSM_MODULE_PROFILE if native_mdss else BWMON_MODULE_PROFILE,
            "module_count": 28 if native_mdss else 23, "probe": NATIVE_QBW_PROBE, "qce_smmu_sid": sid,
            "sid_provenance": "explicit software model input, not a measured physical route",
            "outer_qemu_timeout_seconds": 600, "software_fallback": False,
            "traffic_injection": False, "force_sync": False, "physical_hardware_tested": False}


def bind_native_qbw(enabled, profile, build_record, *, usb, ufs, model_inputs, sid=None, native_mdss=False):
    expected = native_qbw_configuration(enabled, profile, usb=usb, ufs=ufs,
                                        model_inputs=model_inputs, sid=sid, native_mdss=native_mdss)
    fields = ("native_qce_bwmon_configuration", "native_qce_bwmon_plan", "native_qce_bwmon_header",
              "native_qce_bwmon_probe", "native_qce_bwmon_sources", "native_qce_bwmon_dt")
    if expected is None:
        require(not any(key in build_record for key in fields),
                "native QCE/BWMON inputs require an explicit matching runtime selector")
    else:
        require(json.dumps(build_record.get(fields[0]), sort_keys=True) ==
                json.dumps(expected, sort_keys=True), "native QCE/BWMON build/run configuration differs")
        require(all(key in build_record for key in fields), "native QCE/BWMON build fields are incomplete")
    return expected


def native_qbw_plan(record, usb_plan, *, native_mdss=False, l3_icc_diagnostic_inputs=False,
                    l3_icc_memory_snapshot_inputs=False):
    """Actual same-build dependencies, segmented after the existing five USB roots."""
    require(type(native_mdss) is bool, "native MDSS plan selector must be boolean")
    cpufreq_bundle_record(record, l3_icc_diagnostic_inputs=l3_icc_diagnostic_inputs,
                          l3_icc_memory_snapshot_inputs=l3_icc_memory_snapshot_inputs,
                          **({"msm_inputs": True} if native_mdss else {"bwmon_inputs": True}))
    require(usb_plan == usb_module_plan(record, native_qce_bwmon=True, native_mdss=native_mdss,
                                       **l3_icc_input_options(l3_icc_diagnostic_inputs,
                                                              l3_icc_memory_snapshot_inputs)),
            "native QCE/BWMON requires the actual same-cohort USB plan")
    rows = {row["name"]: row for row in record["modules"]}
    graph = {name: tuple(sorted(dep.replace("-", "_") for dep in row["depends"]))
             for name, row in rows.items()}
    require(all(len(deps) == len(set(deps)) and set(deps) <= rows.keys()
                for deps in graph.values()), "native module dependency inventory differs")
    state, ordered = {}, []
    def visit(name, output):
        require(state.get(name) != 1, "native module dependency cycle")
        if state.get(name) == 2:
            return
        state[name] = 1
        for dep in graph[name]:
            visit(dep, output)
        state[name] = 2
        output.append(name)
    for name in rows:
        visit(name, ordered)
    previous = [row["name"] for row in usb_plan["modules"]]
    state, ordered = {name: 2 for name in previous}, []
    for filename in NATIVE_QBW_ROOTS:
        visit(filename[:-3].replace("-", "_"), ordered)
    require(2 <= len(ordered) and len(previous) + len(ordered) <= 23 and
            "tb371fc_ktz8866" not in previous + ordered,
            "native closure exceeds its cohort or preloads the original KTZ check")
    sequence = previous[:]
    selected = []
    for name in ordered:
        require(set(graph[name]) <= set(sequence), "native dependency order differs")
        mask = sum(1 << sequence.index(dep) for dep in graph[name])
        selected.append({"name": name, "filename": rows[name]["filename"],
                         "identity": rows[name]["identity"], "depends": list(graph[name]),
                         "dependency_mask": mask})
        sequence.append(name)
    def root_mask(name, seen):
        if name in seen:
            return 0
        seen.add(name)
        return (1 << sequence.index(name)) | sum_masks(graph[name], seen)
    def sum_masks(names, seen):
        value = 0
        for name in names:
            value |= root_mask(name, seen)
        return value
    plan = {"schema": "tb371fc-native-qce-bwmon-plan-v1", "module_profile": MSM_MODULE_PROFILE if native_mdss else BWMON_MODULE_PROFILE,
            "usb_plan_sha256": usb_plan["sha256"], "usb_module_count": len(previous),
            "roots": list(NATIVE_QBW_ROOTS), "modules": selected,
            "qce_required_mask": root_mask("qcrypto", set()),
            "bwmon_required_mask": root_mask("icc_bwmon", set())}
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return plan


def native_qbw_header(plan, usb_plan, manifest_sha, probe, *, native_mdss=False):
    usb_module_header(usb_plan, manifest_sha, native_qce_bwmon=True, native_mdss=native_mdss)
    require(type(plan) is dict and set(plan) == {
        "schema", "module_profile", "usb_plan_sha256", "usb_module_count", "roots", "modules",
        "qce_required_mask", "bwmon_required_mask", "sha256"}, "native load-plan fields differ")
    unsigned = {k: v for k, v in plan.items() if k != "sha256"}
    require(plan["sha256"] == sha(json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("ascii")) and
            plan["schema"] == "tb371fc-native-qce-bwmon-plan-v1" and
            plan["module_profile"] == (MSM_MODULE_PROFILE if native_mdss else BWMON_MODULE_PROFILE) and plan["roots"] == list(NATIVE_QBW_ROOTS) and
            type(plan["usb_module_count"]) is int and plan["usb_module_count"] == len(usb_plan["modules"]) and
            plan["usb_plan_sha256"] == usb_plan["sha256"] and type(plan["modules"]) is list and
            2 <= len(plan["modules"]) <= 23 - plan["usb_module_count"], "native load-plan identity differs")
    require(type(probe) is dict and set(probe) == {"bytes", "sha256"} and
            type(probe["bytes"]) is int and 64 <= probe["bytes"] <= 1024 * 1024 and
            type(probe["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", probe["sha256"]),
            "native probe ELF identity differs")
    seen = [r["name"] for r in usb_plan["modules"]]
    graph = {r["name"]: r["depends"] for r in usb_plan["modules"]}
    lines = []
    for row in plan["modules"]:
        require(type(row) is dict and set(row) == {"name", "filename", "identity", "depends", "dependency_mask"} and
                row["filename"] in BWMON_MODULES and row["name"] == row["filename"][:-3].replace("-", "_") and
                row["name"] not in seen and type(row["depends"]) is list and
                all(type(dep) is str for dep in row["depends"]) and
                len(row["depends"]) == len(set(row["depends"])) and set(row["depends"]) <= set(seen) and
                type(row["dependency_mask"]) is int and row["dependency_mask"] ==
                sum(1 << seen.index(dep) for dep in row["depends"]), "native module row/topology differs")
        ident = row["identity"]
        require(type(ident) is dict and set(ident) == {"bytes", "sha256", "mode"} and
                type(ident["bytes"]) is int and 0 < ident["bytes"] < CPUFREQ_BUNDLE_MAX_BYTES and
                ident["mode"] == "0644" and type(ident["sha256"]) is str and
                re.fullmatch(r"[0-9a-f]{64}", ident["sha256"]), "native module identity differs")
        lines.append("    {" + ", ".join(json.dumps(x) for x in
                      (row["name"], row["filename"], ident["sha256"])) + ", " +
                      str(row["dependency_mask"]) + "UL},")
        seen.append(row["name"])
        graph[row["name"]] = row["depends"]
    require("qcrypto" in seen and "icc_bwmon" in seen and "tb371fc_ktz8866" not in seen,
            "native root inventory differs")
    def required(name, visiting):
        require(name not in visiting, "native header dependency cycle")
        mask = 1 << seen.index(name)
        for dep in graph[name]:
            mask |= required(dep, visiting | {name})
        return mask
    for key, name in (("qce_required_mask", "qcrypto"), ("bwmon_required_mask", "icc_bwmon")):
        require(type(plan[key]) is int and plan[key] == required(name, set()),
                "native root dependency mask differs")
    comment = ("/* Actual same-build MSM28 QCE/BWMON segment; not a runtime observation. */\n"
               if native_mdss else "/* Actual same-build BWMON23 DAG; this header is not a runtime observation. */\n")
    return (comment +
            "#define CONSUMER_NATIVE_MANIFEST_SHA " + json.dumps(manifest_sha) + "\n"
            "#define CONSUMER_NATIVE_PLAN_SHA " + json.dumps(plan["sha256"]) + "\n"
            "#define CONSUMER_NATIVE_PROBE_SHA " + json.dumps(probe["sha256"]) + "\n"
            "#define CONSUMER_NATIVE_MODULE_COUNT " + str(len(lines)) + "\n"
            "#define CONSUMER_NATIVE_QCE_MASK " + str(plan["qce_required_mask"]) + "UL\n"
            "#define CONSUMER_NATIVE_BWMON_MASK " + str(plan["bwmon_required_mask"]) + "UL\n"
            "#define CONSUMER_NATIVE_MODULE_ROWS \\\n" + " \\\n".join(lines) + "\n").encode("ascii")


def native_qbw_elf(raw):
    require(type(raw) is bytes and 64 <= len(raw) <= 1024 * 1024 and
            raw[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", raw, 16) == (2, 183) and
            struct.unpack_from("<Q", raw, 24)[0] != 0, "native standalone must be a bounded AArch64 executable")
    return {"bytes": len(raw), "sha256": sha(raw)}


def replace_native_qbw_payloads(original, init, modules, probe, *, native_mdss=False):
    require(type(native_mdss) is bool, "native MDSS archive selector must be boolean")
    cohort = MSM_MODULES if native_mdss else BWMON_MODULES
    require(set(modules) == set(cohort), "native archive requires its exact selected module cohort")
    native_qbw_elf(probe)
    entries = parse_newc(replace_usb_cpufreq_payloads(
        original, init, {name: modules[name] for name in USB_MODULES}))
    additions = [("lib/modules/" + name, modules[name], 0o100644)
                 for name in cohort if name not in USB_MODULES]
    additions.append((NATIVE_QBW_PROBE, probe, 0o100755))
    return append_native_payload_entries(entries, additions)


def append_native_payload_entries(entries, additions):
    """Append already selected leaves without changing the retained skeleton."""
    require(not set(n for n, _, _ in entries).intersection(n for n, _, _ in additions),
            "native archive duplicates an existing leaf")
    inode = max(f[0] for _, f, _ in entries) + 1
    require(inode + len(additions) <= 0xffffffff, "native archive inode space exhausted")
    extra = [(n, [inode+i, mode, 0, 0, 1, 0, len(d), 0, 0, 0, 0, len(n)+1, 0], d)
             for i, (n, d, mode) in enumerate(additions)]
    output = bytearray()
    for name, fields, data in [*entries[:-1], *extra, entries[-1]]:
        output += b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
        output += name.encode("ascii") + b"\0"
        output += b"\0" * (-len(output) % 4)
        output += data
        output += b"\0" * (-len(output) % 4)
    after = parse_newc(bytes(output))
    names = {n for n, _, _ in extra}
    require([(n, f, d) for n, f, d in after if n not in names] == entries,
            "native archive append changed the old USB skeleton")
    return bytes(output)


def replace_native_venus_payloads(original, init, modules, probe, record, plan, manifest_sha):
    """Package every admitted N-module leaf, not just the future load slots."""
    native_venus_root_header(record, plan, manifest_sha)
    native_qbw_elf(init)
    native_qbw_elf(probe)
    selected = record["venus_core_inputs"]["selection"]["resolved_modules"]
    require(type(modules) is dict and set(modules) == set(selected),
            "native Venus archive requires the complete admitted module selection")
    for name, data in modules.items():
        expected = record["public_files"]["modules/" + name]
        require(type(data) is bytes and len(data) == expected["bytes"] and sha(data) == expected["sha256"],
                "native Venus archive module identity differs")
    entries = parse_newc(replace_usb_cpufreq_payloads(
        original, init, {name: modules[name] for name in USB_MODULES}))
    additions = [("lib/modules/" + name, modules[name], 0o100644)
                 for name in selected if name not in USB_MODULES]
    additions.append((NATIVE_QBW_PROBE, probe, 0o100755))
    # The retained fifteen-module skeleton and init keep their original modes.
    # Only appended modules and the probe use the modes declared above.
    expected_modes = {name: fields[1] for name, fields, _ in entries}
    expected_modes.update({name: mode for name, _, mode in additions})
    output = append_native_payload_entries(entries, additions)
    after = parse_newc(output)
    require({n: (f[1], d) for n, f, d in after if n.endswith(".ko")} ==
            {"lib/modules/" + name: (expected_modes["lib/modules/" + name], data)
             for name, data in modules.items()},
            "native Venus archive omitted or changed a selected module")
    require([(f[1], d) for n, f, d in after if n == "init"] == [(expected_modes["init"], init)] and
            [(f[1], d) for n, f, d in after if n == NATIVE_QBW_PROBE] == [(0o100755, probe)],
            "native Venus archive init/probe differs")
    return output


def _native_venus_payload_base(artifacts, build_record, expected_sha, *,
                                native_qfprom_word_reference=None, native_videocc=False, firmware_inputs=False):
    """Rebuild the full N input and every compiled view; no legacy profile alias."""
    require(type(build_record) is dict and native_videocc is True,
            "native Venus requires retained build inputs and VIDEOCC")
    keys = (*NATIVE_VENUS_RUNTIME_FIELDS[:6], "icc_kernel_bundle", "usb_reference_configuration",
            "usb_module_plan", "usb_module_header", "native_qce_bwmon_configuration",
            "native_qce_bwmon_plan", "native_qce_bwmon_header", "native_qce_bwmon_probe",
            "native_qce_bwmon_sources", "native_qce_bwmon_dt", "native_mdss_configuration",
            "native_mdss_plan", "native_mdss_header", "native_mdss_kernel", "native_mdss_dt",
            "native_videocc_kernel", "native_videocc_dt", "usb_dt_contract",
            "inputs", "artifacts", "commands")
    require(all(key in build_record for key in keys) and
            type(build_record["native_venus_configuration"]) is dict and
            type(build_record["inputs"]) is dict and type(build_record["artifacts"]) is dict,
            "native Venus compiled input fields are incomplete")
    sid = build_record["native_venus_configuration"].get("qce_smmu_sid")
    bind_native_venus(True, CPUFREQ_PROFILE, build_record, native_mdss=True, native_qce_bwmon=True,
                      usb_reference=True, ufs_reference=True, usb_model_inputs=True, sid=sid,
                      native_videocc=True, memory_inputs=True, memory_extract=True, firmware_inputs=firmware_inputs)
    bind_native_videocc(True, CPUFREQ_PROFILE, build_record, native_mdss=True)
    bind_native_qfprom_word(native_qfprom_word_reference, CPUFREQ_PROFILE, build_record, native_mdss=True)
    bind_l3_icc_memory_extract(True, CPUFREQ_PROFILE, build_record, artifacts,
                               memory_inputs=True, native_mdss=True)
    bundle, raw = read_cpufreq_bundle(artifacts / "icc-bundle", expected_sha,
                                      venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)
    require(same_json(build_record["icc_kernel_bundle"], bundle),
            "native Venus retained full bundle summary differs")
    manifest = json.loads(raw["bundle.json"], object_pairs_hook=unique_json_fields)
    plan = native_venus_root_plan(manifest, expected_sha)
    probe = read_verified_bytes(artifacts / NATIVE_QBW_PROBE)
    probe_id = native_qbw_elf(probe)
    compiled = native_venus_compile_headers(manifest, plan, expected_sha, probe_id)
    binding = {key: value for key, value in compiled.items() if key != "headers"}
    require(same_json(build_record["native_venus_plan"], plan) and
            same_json(build_record["native_venus_compile_headers"], binding) and
            same_json(build_record["native_qce_bwmon_probe"], probe_id),
            "native Venus root, four-view binding or actual probe differs")
    configurations = native_venus_base_configurations(binding, sid)
    for segment, config_key, plan_key, header_key, filename in (
            ("usb", "usb_reference_configuration", "usb_module_plan", "usb_module_header", "usb-module-plan.h"),
            ("qbw", "native_qce_bwmon_configuration", "native_qce_bwmon_plan",
             "native_qce_bwmon_header", "native-qce-bwmon-plan.h"),
            ("mdss", "native_mdss_configuration", "native_mdss_plan", "native_mdss_header", "native-mdss-plan.h")):
        require(same_json(build_record[config_key], configurations[segment]) and
                same_json(build_record[plan_key], compiled["base_plans"][segment]) and
                same_json(build_record[header_key], compiled["header_identities"][filename]),
                "native Venus base configuration, view or header identity differs")
    require(same_json(build_record["native_venus_header"], compiled["header_identities"]["native-venus-plan.h"]),
            "native Venus fourth header identity differs")
    for filename, expected in compiled["headers"].items():
        require(read_verified_bytes(artifacts / filename) == expected,
                "native Venus compiled header bytes changed")
    check_native_qbw_kernel(raw)
    check_ufs_kernel_config(raw["config"])
    check_usb_kernel_config(raw["config"])
    require(same_json(build_record["native_mdss_kernel"], check_native_mdss_kernel(raw)) and
            same_json(build_record["native_videocc_kernel"], check_native_videocc_kernel(raw)),
            "native Venus retained kernel requirements differ")
    require(same_json(build_record["native_qce_bwmon_dt"], check_native_qbw_dtb(artifacts / "consumer.dtb", sid)) and
            same_json(build_record["native_mdss_dt"], check_native_mdss_dtb(artifacts / "consumer.dtb")) and
            same_json(build_record["native_videocc_dt"], check_native_videocc_dtb(artifacts / "consumer.dtb")) and
            same_json(build_record["usb_dt_contract"], check_usb_reference_dtb(artifacts / "consumer.dtb")),
            "native Venus retained full-DT joins differ")
    source = {"mm8013_ktz_consumer_init.c": L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"]}
    require(same_json(build_record["native_venus_sources"], source) and
            same_json(build_record["inputs"].get("init_source"), source["mm8013_ktz_consumer_init.c"]) and
            type(build_record["inputs"].get("new_signed_modules")) is int and
            build_record["inputs"]["new_signed_modules"] == plan["selected_module_count"] and
            type(build_record["inputs"].get("old_modules_reused")) is int and
            build_record["inputs"]["old_modules_reused"] == 0,
            "native Venus C source or complete archive count differs")
    native_qbw_snapshot(HERE / "mm8013_ktz_consumer_init.c", source["mm8013_ktz_consumer_init.c"])
    init = read_verified_bytes(artifacts / "init")
    init_id = native_qbw_elf(init)
    require(same_json(build_record["native_venus_init"], init_id) and
            same_json(build_record["artifacts"].get("init"), init_id),
            "native Venus actual PID1 identity differs")
    rows = build_record["commands"]
    require(type(rows) is list, "native Venus compile commands are absent")
    rows = [row for row in rows if type(row) is dict and row.get("name") == "compile-init"]
    require(len(rows) == 1 and type(rows[0].get("exit_code")) is int and rows[0]["exit_code"] == 0 and
            type(rows[0].get("argv")) is list and all(type(word) is str for word in rows[0]["argv"]),
            "native Venus requires one successful declared init compile")
    argv = rows[0]["argv"]
    require([word for word in argv if NATIVE_VENUS_RUNTIME_MACRO in word] ==
            ["-D" + NATIVE_VENUS_RUNTIME_MACRO + "=1"] and
            argv.count(str(HERE / "mm8013_ktz_consumer_init.c")) == 1 and
            argv.count("-o") == 1 and argv[argv.index("-o") + 1:] == [str(artifacts / "init")],
            "native Venus compile source, macro or output differs")
    includes = [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "-include"]
    require(argv.count("-include") == 4 and len(includes) == 4 and set(includes) ==
            {str(artifacts / name) for name in compiled["headers"]},
            "native Venus compilation requires the four actual same-N headers")
    require(read_verified_bytes(artifacts / "Image") == raw["Image"], "native Venus Image differs")
    if firmware_inputs:
        require(type(plan.get("selected_module_count")) is int and plan["selected_module_count"] == 32,
                "native Venus firmware requires the unchanged admitted N32 module cohort")
        require(same_json(check_dtb(artifacts / "consumer.dtb", artifacts / "round17-baseline.dtb",
                                   expected_profile=CPUFREQ_PROFILE), build_record.get("dt_contract")),
                "native Venus firmware complete DT comparison differs")
    selected = manifest["venus_core_inputs"]["selection"]["resolved_modules"]
    skeleton = read_verified_bytes(EVIDENCE / "round17-initramfs.cpio.gz")
    require(sha(skeleton) == INITRD_SHA, "native Venus historical archive skeleton differs")
    original = cpufreq_gunzip(skeleton, CPUFREQ_BUNDLE_MAX_BYTES, "native Venus historical skeleton")
    expected = replace_native_venus_payloads(
        original, init, {name: raw["modules/" + name] for name in selected},
        probe, manifest, plan, expected_sha)
    return {"bundle": bundle, "raw": raw, "manifest": manifest, "plan": plan,
            "manifest_sha": expected_sha, "original": original, "init": init,
            "probe": probe, "archive": expected}


def check_native_venus_payloads(artifacts, build_record, expected_sha, *,
                                native_qfprom_word_reference=None, native_videocc=False,
                                native_venus_firmware_inputs=False, native_venus_firmware_directory=None,
                                l3_icc_trace_window=False):
    options = native_venus_firmware_options(
        native_venus_firmware_inputs, native_venus_firmware_directory, native_venus=True, record=build_record)
    bind_l3_icc_trace_window(l3_icc_trace_window, CPUFREQ_PROFILE, build_record, artifacts, native_venus=True)
    firmware_capture = native_venus_firmware_input_capture(artifacts, build_record) if options else None
    base = _native_venus_payload_base(
        artifacts, build_record, expected_sha, native_qfprom_word_reference=native_qfprom_word_reference,
        native_videocc=native_videocc, firmware_inputs=bool(options))
    compressed = read_verified_bytes(artifacts / "initramfs.cpio.gz")
    archive = cpufreq_gunzip(compressed, CPUFREQ_BUNDLE_MAX_BYTES, "native Venus initramfs")
    expected = base["archive"]
    if options:
        directory = _native_venus_firmware_isolation(artifacts, native_venus_firmware_directory)
        expected = _check_native_venus_firmware(artifacts, build_record, base, compressed, directory)
    entries = parse_newc(archive)
    selected = base["manifest"]["venus_core_inputs"]["selection"]["resolved_modules"]
    raw, init, probe = base["raw"], base["init"], base["probe"]
    expected_modes = {name: fields[1] for name, fields, _ in parse_newc(expected)}
    require({name: (fields[1], data) for name, fields, data in entries if name.endswith(".ko")} ==
            {"lib/modules/" + name: (expected_modes["lib/modules/" + name], raw["modules/" + name])
             for name in selected},
            "native Venus archive does not retain every selected module")
    require([(fields[1], data) for name, fields, data in entries if name == "init"] ==
            [(expected_modes["init"], init)] and
            [(fields[1], data) for name, fields, data in entries if name == NATIVE_QBW_PROBE] ==
            [(0o100755, probe)], "native Venus archive init/probe binding differs")
    require(archive == expected, "native Venus archive contains changed or additional skeleton entries")
    if firmware_capture is not None:
        verify_native_venus_firmware_input_capture(firmware_capture, artifacts, build_record)
    return base["bundle"], raw


def check_native_qbw_dtb(path, sid):
    native_qbw_configuration(True, CPUFREQ_PROFILE, usb=True, ufs=True, model_inputs=True, sid=sid)
    nodes, strings = read_dtb(path)
    for role, node, driver, module, compatible, registers in NATIVE_QBW_PROVIDERS:
        require(node in nodes and effective_status(nodes, node) == "enabled" and
                strings(nodes[node].get("compatible", b"")) == list(compatible) and
                nodes[node].get("reg") == struct.pack(">4I", 0, registers[0], 0, registers[1]),
                "native provider DT binding differs: " + role)
    bam, qce = (r[1] for r in NATIVE_QBW_PROVIDERS[:2])
    smmu = "/soc@0/iommu@15000000"
    require(smmu in nodes and nodes[smmu].get("#iommu-cells") == struct.pack(">I", 2),
            "native QCE requires the retained SMMUv2 provider")
    ph = nodes[smmu].get("phandle", b"")
    require(len(ph) == 4 and ph not in (b"\0"*4, b"\xff"*4), "native SMMU phandle differs")
    expected = b"".join(ph + struct.pack(">II", value, mask) for value, mask in NATIVE_QBW_SIDS)
    require(nodes[qce].get("iommus") == expected and nodes[bam].get("iommus") == expected,
            "native QCE/BAM stream declarations differ")
    bam_ph = nodes[bam].get("phandle", b"")
    require(len(bam_ph) == 4 and bam_ph not in (b"\0"*4, b"\xff"*4) and
            nodes[qce].get("dmas") == bam_ph + struct.pack(">I", 4) + bam_ph + struct.pack(">I", 5) and
            nodes[qce].get("dma-names") == b"rx\0tx\0" and
            nodes[bam].get("qcom,controlled-remotely") == b"", "native BAM DMA routing differs")
    return {"providers": [{"role": r[0], "node": USB_NODE_PREFIX + r[1],
                            "driver": "/sys/bus/platform/drivers/" + r[2], "module": r[3]}
                           for r in NATIVE_QBW_PROVIDERS],
            "sid": sid, "physical_route_measured": False, "hardware_properties_modified": False}


def native_qbw_sources():
    return {name: identity(HERE / name) for name in NATIVE_QBW_SOURCES}


def native_qbw_snapshot(path, wanted):
    raw, actual = read_observation_snapshot(path, 1024 * 1024, "native source/input")
    require({"bytes": len(raw), "sha256": sha(raw)} == wanted, "native source/input identity differs")
    # Capture current named-file identity, not a claim about a closed runtime fd.
    before = path.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode), "native input is not a regular file")
    again, _ = read_observation_snapshot(path, 1024 * 1024, "native source/input")
    after = path.stat(follow_symlinks=False)
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    require(raw == again and all(getattr(before, k) == getattr(after, k) for k in fields),
            "native named input changed during capture")
    return {"identity": wanted, "stat": {k: getattr(after, k) for k in fields}}


def native_qbw_capture(artifacts, build_record):
    expected = {HERE / name: ident for name, ident in build_record["native_qce_bwmon_sources"].items()}
    require(set(build_record["native_qce_bwmon_sources"]) == set(NATIVE_QBW_SOURCES),
            "native source inventory differs")
    expected.update({artifacts / NATIVE_QBW_PROBE: build_record["native_qce_bwmon_probe"],
                     artifacts / "native-qce-bwmon-plan.h": build_record["native_qce_bwmon_header"],
                     artifacts / "usb-module-plan.h": build_record["usb_module_header"],
                     artifacts / "build.json": identity(artifacts / "build.json")})
    retained = json.loads(read_verified_bytes(artifacts / "build.json"), object_pairs_hook=unique_json_fields)
    require(same_json(retained, build_record), "native retained build record differs")
    return {str(path): native_qbw_snapshot(path, ident) for path, ident in expected.items()}


def verify_native_qbw_capture(capture):
    require(type(capture) is dict and len(capture) == 8, "native source/input capture is incomplete")
    for path, captured in capture.items():
        require(native_qbw_snapshot(Path(path), captured["identity"]) == captured,
                "native current named input inode/content changed")



def check_native_qbw_kernel(raw):
    values, _ = hash_bundle_config_values(raw["config"])
    require(values.get("CONFIG_QCOM_BAM_DMA") == "y", "native QCE requires the actual built-in BAM driver")
    require(sum(line in ("drivers/dma/qcom/bam_dma.ko", "kernel/drivers/dma/qcom/bam_dma.ko")
                for line in raw["modules.builtin"].decode("ascii").splitlines()) == 1,
            "native BAM built-in inventory differs")


def check_native_qbw_payloads(artifacts, build_record, expected_sha, *, native_mdss=False,
                              l3_icc_diagnostic_inputs=False, l3_icc_memory_snapshot_inputs=False,
                              l3_icc_memory_snapshot_extract=False, native_qfprom_word_reference=None,
                              native_videocc=False):
    require(type(native_mdss) is bool, "native MDSS payload selector must be boolean")
    videocc = bind_native_videocc(native_videocc, CPUFREQ_PROFILE, build_record, native_mdss=native_mdss)
    bind_native_qfprom_word(native_qfprom_word_reference, CPUFREQ_PROFILE, build_record,
                            native_mdss=native_mdss)
    diagnostic_options = l3_icc_input_options(l3_icc_diagnostic_inputs, l3_icc_memory_snapshot_inputs)
    require(not diagnostic_options or native_mdss is True,
            "L3 ICC diagnostic runtime inputs require native MDSS")
    bind_l3_icc_memory_extract(l3_icc_memory_snapshot_extract, CPUFREQ_PROFILE, build_record, artifacts,
                               memory_inputs=l3_icc_memory_snapshot_inputs, native_mdss=native_mdss)
    bundle, raw = read_cpufreq_bundle(artifacts / "icc-bundle", expected_sha, **diagnostic_options,
                                     **({"msm_inputs": True} if native_mdss else {"bwmon_inputs": True}))
    check_native_qbw_kernel(raw)
    if videocc is not None:
        require(same_json(build_record["native_videocc_kernel"], check_native_videocc_kernel(raw)) and
                same_json(build_record["native_videocc_dt"], check_native_videocc_dtb(artifacts / "consumer.dtb")),
                "native VIDEOCC retained kernel or DT contract differs")
    record = json.loads(raw["bundle.json"])
    usb_plan = usb_module_plan(record, native_qce_bwmon=True, native_mdss=native_mdss, **diagnostic_options)
    plan = native_qbw_plan(record, usb_plan, native_mdss=native_mdss, **diagnostic_options)
    bundle.update(usb_module_plan=usb_plan, native_qce_bwmon_plan=plan)
    if native_mdss:
        bundle["native_mdss_plan"] = native_mdss_plan(record, usb_plan, plan, **diagnostic_options)
        require(same_json(build_record.get("native_mdss_plan"), bundle["native_mdss_plan"]) and
                same_json(build_record.get("native_mdss_kernel"), check_native_mdss_kernel(raw)),
                "native MDSS compiled plan/kernel differs")
    probe = read_verified_bytes(artifacts / NATIVE_QBW_PROBE)
    require(same_json(build_record.get("native_qce_bwmon_probe"), native_qbw_elf(probe)) and
            same_json(build_record.get("native_qce_bwmon_plan"), plan) and
            same_json(build_record.get("icc_kernel_bundle"), bundle) and
            same_json(build_record.get("usb_module_plan"), usb_plan), "native build/bundle/plan/probe differs")
    for name, expected, key in (
        ("usb-module-plan.h", usb_module_header(usb_plan, expected_sha, native_qce_bwmon=True, native_mdss=native_mdss), "usb_module_header"),
        ("native-qce-bwmon-plan.h", native_qbw_header(plan, usb_plan, expected_sha, native_qbw_elf(probe), native_mdss=native_mdss),
         "native_qce_bwmon_header")):
        require(read_verified_bytes(artifacts / name) == expected and
                same_json(build_record.get(key), {"bytes": len(expected), "sha256": sha(expected)}),
                "native compiled header changed")
    if native_mdss:
        expected = native_mdss_header(bundle["native_mdss_plan"], bundle["msm_module_plan"], usb_plan, plan,
                                      expected_sha, native_qbw_elf(probe))
        require(read_verified_bytes(artifacts / "native-mdss-plan.h") == expected and
                same_json(build_record.get("native_mdss_header"), {"bytes": len(expected), "sha256": sha(expected)}),
                "native MDSS compiled header changed")
    require(read_verified_bytes(artifacts / "Image") == raw["Image"], "native Image differs")
    entries = parse_newc(cpufreq_gunzip(read_verified_bytes(artifacts / "initramfs.cpio.gz"),
                                       CPUFREQ_BUNDLE_MAX_BYTES, "native initramfs"))
    require({n: d for n, _, d in entries if n.endswith(".ko")} ==
            {"lib/modules/" + name: raw["modules/" + name] for name in (MSM_MODULES if native_mdss else BWMON_MODULES)},
            "native archive module cohort differs")
    program = [(f, d) for n, f, d in entries if n == NATIVE_QBW_PROBE]
    require(len(program) == 1 and program[0][0][1] == 0o100755 and program[0][1] == probe,
            "native standalone executable archive binding differs")
    init = [d for n, _, d in entries if n == "init"]
    require(len(init) == 1 and {"bytes": len(init[0]), "sha256": sha(init[0])} ==
            build_record["artifacts"]["init"], "native PID1 differs")
    return bundle, raw


def validate_native_qbw_log(raw, plan, usb_plan, manifest_sha, probe, *, probe_parser_identity=None, native_mdss=False):
    """Observe binding plus exact-driver userspace vectors; never infer DMA or traffic."""
    native_qbw_header(plan, usb_plan, manifest_sha, probe, native_mdss=native_mdss)
    usb = validate_usb_reference_log(raw, usb_plan, manifest_sha, native_qce_bwmon=True,
                                      native_mdss=native_mdss)
    return _validate_native_qbw_protocol(
        raw, plan, usb, manifest_sha, probe, plan["qce_required_mask"], plan["bwmon_required_mask"],
        probe_parser_identity=probe_parser_identity)


def _validate_native_qbw_protocol(raw, plan, usb, manifest_sha, probe, qce_required_mask,
                                  bwmon_required_mask, *, probe_parser_identity=None):
    """Keep the original driver/vector protocol independent of the cohort schema."""
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES and raw.endswith(b"\n"),
            "bounded complete native serial required")
    selected = []
    for number, line in enumerate(raw.decode("utf-8", errors="strict").split("\n"), 1):
        if NATIVE_QBW_MARKER not in line:
            continue
        require(len(selected) < 128 and line.count(NATIVE_QBW_MARKER) == 1,
                "duplicate or excessive native records")
        if line.endswith("\r"):
            line = line[:-1]
        prefix, payload = line.split(NATIVE_QBW_MARKER)
        require(prefix == "" or re.fullmatch(r"\[\s*[0-9]+\.[0-9]{6}\]\s*", prefix) is not None,
                "native marker prefix differs")
        require(0 < len(payload) <= 960 and re.fullmatch(r"[!-~]+(?: [!-~]+)*", payload),
                "malformed native record")
        pairs = [token.split("=") for token in payload.split(" ")]
        require(all(len(p) == 2 and p[0] and p[1] for p in pairs) and
                len({p[0] for p in pairs}) == len(pairs), "ambiguous native fields")
        selected.append((number, dict(pairs)))
    # exec_failure is asynchronous relative to the parent's spawn record only.
    exec_failures = [row for row in selected if row[1].get("record") == "exec_failure"]
    selected = [row for row in selected if row[1].get("record") != "exec_failure"]
    require(len(exec_failures) <= 1 and len(selected) == 25 + len(plan["modules"]),
            "incomplete or duplicated native observations")
    at = 0
    def take(kind, keys):
        nonlocal at
        number, row = selected[at]
        at += 1
        require(row.get("record") == kind and set(row) == {"record", *keys},
                "native record ordering or field set differs")
        return number, row
    def integer(text, low=-4095, high=0):
        require(type(text) is str and re.fullmatch(r"-?(?:0|[1-9][0-9]{0,19})", text),
                "native integer format differs")
        value = int(text)
        require(low <= value <= high, "native integer outside range")
        return value
    _, config = take("configuration", ("manifest_sha256", "plan_sha256", "probe_sha256", "module_count"))
    require(config == {"record": "configuration", "manifest_sha256": manifest_sha,
                       "plan_sha256": plan["sha256"], "probe_sha256": probe["sha256"],
                       "module_count": str(len(plan["modules"]))}, "native configuration identity differs")
    ready = sum(1 << i for i, row in enumerate(usb["modules"]) if row["passed"])
    modules = []
    for index, expected in enumerate(plan["modules"]):
        number, row = take("module", ("index", "name", "filename", "sha256", "open_rc", "load_rc", "close_rc"))
        require(row["index"] == str(index) and row["name"] == expected["name"] and
                row["filename"] == expected["filename"] and row["sha256"] == expected["identity"]["sha256"],
                "native module load inventory differs")
        codes = {k: integer(row[k]) for k in ("open_rc", "load_rc", "close_rc")}
        dependencies = (ready & expected["dependency_mask"]) == expected["dependency_mask"]
        if not dependencies:
            require(set(codes.values()) == {-125}, "native load occurred without its actual dependencies")
        if codes["open_rc"] < 0:
            require(codes["load_rc"] == codes["close_rc"] == -125, "native closed/loaded an unopened module")
        passed = all(value == 0 for value in codes.values())
        if passed:
            ready |= 1 << (len(usb["modules"]) + index)
        modules.append({"line": number, "name": row["name"], **codes, "passed": passed})
    providers = {}
    for index, (role, node, driver, module, _, _) in enumerate(NATIVE_QBW_PROVIDERS):
        number, row = take("provider", ("index", "role", "rc", "owner_rc"))
        require(row["index"] == str(index) and row["role"] == role, "native provider order differs")
        rc, owner = integer(row["rc"], high=1), integer(row["owner_rc"], high=1)
        values = {}
        for key in ("path", "node", "driver", "module"):
            _, identity_row = take("identity", ("role", "key", "value"))
            require(identity_row["role"] == role and identity_row["key"] == key,
                    "native provider identity order differs")
            values[key] = identity_row["value"]
        passed = rc == 1 and owner == (1 if module else -2)
        if passed:
            require(re.fullmatch(r"/sys/devices/platform/(?:[A-Za-z0-9_@,.:+-]+/)*[A-Za-z0-9_@,.:+-]+",
                                 values["path"]) is not None and
                    not {".", ".."}.intersection(values["path"].split("/")) and
                    values["node"] == USB_NODE_PREFIX + node and
                    values["driver"] == "/sys/bus/platform/drivers/" + driver and
                    values["module"] == ("/sys/module/" + module if module else "builtin"),
                    "native driver/OF/module join differs")
        providers[role] = {"line": number, "rc": rc, "owner_rc": owner, **values, "passed": passed}
    require(len({v["path"] for v in providers.values() if v["passed"]}) ==
            sum(v["passed"] for v in providers.values()), "native providers share a device identity")
    window_line, row = take("window", ("started_ns", "completed_ns", "attempts"))
    started, completed = (integer(row[k], 0, 2**64-1) for k in ("started_ns", "completed_ns"))
    attempts = integer(row["attempts"], 1, 3000)
    window_ok = started > 0 and completed >= started
    spawn_line, spawn = take("spawn", ("pid",))
    pid = integer(spawn["pid"], -4095, 2**31-1)
    require(pid < 0 or pid > 1, "native standalone cannot be PID1 or a child-side clone result")
    process_line, row = take("process", ("pid", "wait_rc", "status", "exited", "exit_code", "signal", "attempts"))
    values = {k: integer(row[k], -4095 if k == "wait_rc" else 0,
                         2**31-1 if k in ("pid", "wait_rc") else 65535) for k in row if k != "record"}
    require(values["pid"] == max(pid, 0) and 0 <= values["attempts"] <= 128,
            "native outer wait identity/attempts differ")
    status = values["status"]
    if values["wait_rc"] > 0:
        require(values["wait_rc"] == pid and values["exited"] == int((status & 127) == 0) and
                values["exit_code"] == ((status >> 8) & 255) and values["signal"] == (status & 127),
                "native outer wait status is inconsistent")
    else:
        require(status == values["exited"] == values["exit_code"] == values["signal"] == 0,
                "native unsuccessful wait contains invented exit status")
    ready_qce = (ready & qce_required_mask) == qce_required_mask
    ready_bw = (ready & bwmon_required_mask) == bwmon_required_mask
    eligible = ready_qce and providers["bam"]["passed"] and providers["qce"]["passed"]
    if not eligible:
        require(pid == -125 and values["wait_rc"] == -125 and values["attempts"] == 0,
                "native standalone started without its own providers/dependencies")
    parent_ok = eligible and pid > 1 and values["wait_rc"] == pid and status == 0 and values["exited"] == 1
    if exec_failures:
        line, failure = exec_failures[0]
        require(set(failure) == {"record", "pid", "rc"} and integer(failure["pid"], 2, 2**31-1) == pid and
                integer(failure["rc"]) < 0 and window_line < line < process_line and
                values["exit_code"] == 127 and not parent_ok, "native exec failure identity differs")
    _, result = take("result", ("module_count", "providers"))
    require(result == {"record": "result", "module_count": str(len(modules)), "providers": "4"} and
            at == len(selected), "native final record differs")
    parser_path = HERE / "qce_native_hash_probe.py"
    parser_raw = read_verified_bytes(parser_path)
    if probe_parser_identity is not None:
        require({"bytes": len(parser_raw), "sha256": sha(parser_raw)} == probe_parser_identity,
                "native probe parser changed before its bytes were loaded")
    parser = load_guard("consumer_native_qce_probe", parser_raw, parser_path)
    probe_result = parser.inspect_probe(raw)
    if probe_result.get("verification_completed") is True:
        starts = [x["fields"] for x in probe_result["records"] if x["fields"].get("record") == "start"]
        require(len(starts) == 1 and starts[0]["parent_pid"] == str(pid),
                "AF_ALG worker belongs to a different probe parent")
    qce_ok = parent_ok and window_ok and probe_result.get("verification_completed") is True
    bw_ok = ready_bw and window_ok and providers["llcc_bwmon"]["passed"] and providers["cpu_bwmon"]["passed"]
    return {"record_count": len(selected) + len(exec_failures), "modules": modules, "providers": providers,
            "window": {"started_ns": started, "completed_ns": completed, "attempts": attempts},
            "parent": {"spawn_line": spawn_line, "process_line": process_line, **values,
                       "actual_wait4_success": parent_ok},
            "probe": probe_result, "qce_checks_passed": qce_ok, "bwmon_checks_passed": bw_ok,
            "dma_trace_observed": False, "irq_delivery_observed": False,
            "bwmon_traffic_accounted": False, "bwmon_governor_loop_qualified": False}


def retain_native_qbw(record, observations, serial_path, sources_verified, plan, usb_plan, manifest_sha,
                      probe, bundle_directory, bundle_raw, capture, *, native_mdss=False, native_venus_plan=None):
    children = {
        "qce_native_hash": {"passed": False, "scope": "binding and three exact-driver userspace digest vectors"},
        "bwmon_native": {"passed": False, "scope": "two native driver/OF/module bindings; no traffic qualification"}}
    for child in children.values():
        child.update(launch_inputs_verified=bool(sources_verified), retained_inputs_verified=False,
                     retained_serial_verified=False, retained_bundle_verified=False,
                     physical_hardware_tested=False, full_dt_qualified=False,
                     dma_trace_observed=False, irq_delivery_observed=False,
                     traffic_accounted=False, governor_loop_qualified=False,
                     consumer_cryptographic_reverification=False)
    try:
        snapshot = observations.get("serial")
        require(snapshot is not None and bundle_raw is not None and capture is not None,
                "native child lacks original inputs/serial snapshot")
        parser_capture = capture.get(str(HERE / "qce_native_hash_probe.py"))
        require(type(parser_capture) is dict and "identity" in parser_capture,
                "native child lacks its captured probe parser")
        if native_venus_plan is not None:
            manifest = json.loads(bundle_raw["bundle.json"], object_pairs_hook=unique_json_fields)
            actual = validate_native_venus_qbw_log(snapshot[0], manifest, native_venus_plan, manifest_sha, probe,
                                                   probe_parser_identity=parser_capture["identity"])
        else:
            actual = validate_native_qbw_log(snapshot[0], plan, usb_plan, manifest_sha, probe,
                                             probe_parser_identity=parser_capture["identity"], native_mdss=native_mdss)
        for child in children.values():
            child.update(serial=snapshot[1], observation=actual)
        text = snapshot[0].decode("utf-8", errors="strict")
        boot = (BOOT_BANNER in text and "Linux version " + CPUFREQ_RELEASE + " " in text and
                MARKER + "step=pid1 actual=1 expected=1" in text)
        verify_retained_observation(serial_path, snapshot[0], PDC_TRACE_MAX_BYTES, "native serial")
        verify_cpufreq_bundle_retained(bundle_directory, bundle_raw)
        verify_native_qbw_capture(capture)
        for key, predicate in (("qce_native_hash", "qce_checks_passed"), ("bwmon_native", "bwmon_checks_passed")):
            children[key].update(boot_and_pid1_observed=boot, retained_serial_verified=True,
                                 retained_bundle_verified=True, retained_inputs_verified=True,
                                 passed=bool(sources_verified and boot and actual[predicate]))
    except (OSError, UnicodeError, ValueError) as exc:
        for child in children.values():
            child["error"] = str(exc)[:240]
    record.update(children)


NATIVE_MDSS_MARKER = "TB371FC_NATIVE_MDSS_V1 "
NATIVE_MDSS_GLOBALS = (
    "qcom-sm8250-dispcc.enabled-reference=on",
    "qcom-sm8250-dispcc.lucid-status-reference=on",
    "qcom-mdss-gdsc.enabled-reference=on",
    "qcom-sm8250-mdss-ubwc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.enabled-reference=on",
    "qcom-sm8250-mdss-rsc.boot-handoff-awake=on",
    "qcom-sm8250-dp-host.enabled-reference=on",
)
NATIVE_MDSS_PROVIDERS = (
    ("rpmhpd", "/soc@0/rsc@18200000/power-controller", "qcom-rpmhpd", None,
     "qcom,sm8250-rpmhpd", None),
    ("dispcc", "/soc@0/clock-controller@af00000", "disp_cc-sm8250", None,
     "qcom,sm8250-dispcc", (0xaf00000, 0x10000)),
    ("mdss", "/soc@0/display-subsystem@ae00000", "msm-mdss", "msm",
     "qcom,sm8250-mdss", (0xae00000, 0x1000)),
)
NATIVE_MDSS_KERNEL = {
    "CONFIG_SM_DISPCC_8250": "y", "CONFIG_QCOM_RPMHPD": "y",
    "CONFIG_DRM_MSM": "m", "CONFIG_DRM_MSM_MDSS": "y",
    "CONFIG_PM": "y", "CONFIG_PM_GENERIC_DOMAINS": "y",
}
NATIVE_MDSS_BUILTIN = (
    "drivers/clk/qcom/dispcc-sm8250.ko",
    "drivers/pmdomain/qcom/rpmhpd.ko",
)


def native_mdss_configuration(enabled, profile, *, native_qce_bwmon):
    require(type(enabled) is bool and type(native_qce_bwmon) is bool,
            "native MDSS selectors must be explicit booleans")
    if not enabled:
        return None
    require(profile == CPUFREQ_PROFILE and native_qce_bwmon,
            "native MDSS requires the explicit combined native QCE/BWMON profile")
    return {"schema": "tb371fc-native-mdss-v1", "module_profile": MSM_MODULE_PROFILE,
            "module_count": 28, "software_globals": list(NATIVE_MDSS_GLOBALS),
            "authored_boot_handoff_awake": True, "physical_handoff_measured": False,
            "scope": "MSM module loads, parent bindings and standard runtime-PM observations",
            "outer_qemu_timeout_seconds": 600, "force_sync": False,
            "mmcx_hardware_state_observed": False, "ubwc_configuration_observed": False,
            "icc_convergence_observed": False, "native_display_qualified": False,
            "native_gpu_qualified": False, "physical_hardware_tested": False}


def bind_native_mdss(enabled, profile, build_record, *, native_qce_bwmon):
    expected = native_mdss_configuration(enabled, profile, native_qce_bwmon=native_qce_bwmon)
    keys = ("native_mdss_configuration", "native_mdss_plan", "native_mdss_header",
            "native_mdss_kernel", "native_mdss_dt")
    if expected is None:
        require(not any(key in build_record for key in keys),
                "MDSS-enabled inputs require the matching explicit runtime selector")
    else:
        require(all(key in build_record for key in keys) and
                json.dumps(build_record.get(keys[0]), sort_keys=True) == json.dumps(expected, sort_keys=True),
                "native MDSS build/run configuration differs")
    return expected


NATIVE_QFPROM_WORD_SOURCES = {
    "hw/misc/qcom-sm8250-qfprom-gpu.c": {
        "bytes": 14206, "sha256": "b8f73818274494fb5cd095494cbcc62ec69019fdfb5480f8d5565b7415985bfc"},
    "include/hw/misc/qcom-sm8250-qfprom-gpu.h": {
        "bytes": 667, "sha256": "e504ecec5d8bfec64baa2985e68a7e65947f6547795a6e22376b053906767620"},
    "tb371fc/docs/qfprom-gpu-physical-observation-20261129.json": {
        "bytes": 2049, "sha256": "fd6a36c4777cfd04da04ac01c279134854b20a2ddc9d5921690a3dad2054648a"},
    "tb371fc/docs/qfprom-gpu-mainline-word-reference-policy.json": {
        "bytes": 2989, "sha256": "7aede0d7ee51979955c975313d8ab6c677b9a81cd727b4e0a006ecd06cd97367"},
}


def native_qfprom_word_configuration(value, profile, *, native_mdss):
    require(type(native_mdss) is bool, "native QFPROM word MDSS selector must be boolean")
    if value is None:
        return None
    require(profile == CPUFREQ_PROFILE and native_mdss and
            type(value) is str and value == "0x40000000",
            "native QFPROM word reference requires native MDSS and exact literal 0x40000000")
    return {
        "schema": "tb371fc-native-qfprom-word-reference-v1",
        "selection_kind": "explicit-synthetic-reference-word",
        "word_literal": value,
        "model_parameters": {"qfprom-gpu-enabled": "on", "qfprom-gpu-speed-bin-word": value},
        "known_field_mask": "0xe0000000", "known_field_value": "0x40000000",
        "unknown_physical_mask": "0x1fffffff", "synthetic_zero_mask": "0x1fffffff",
        "decoded_named_cell_value": 2, "automatic_word_generation_or_padding": False,
        "source_commit": "4409e9e210450043bd01065cbf1c2e7ce7e553c3",
        "source_identities": {name: dict(ident) for name, ident in NATIVE_QFPROM_WORD_SOURCES.items()},
        "source_identity_scope": "fixed declarations; runtime must read and retain these four sources",
        "historical_policy_status": "draft_for_review_not_a_native_run_selection",
        "historical_policy_native_value_selected": False,
        "legacy_byte_or_slope_selected": False,
        "physical_word_observed": False, "calibration_observed": False,
        "native_gpu_qualified": False, "physical_hardware_tested": False,
        "word_mode_migration_or_snapshots_supported": False,
        "actual_pre_word_compatibility_qualified": False,
    }


def bind_native_qfprom_word(value, profile, build_record, *, native_mdss):
    expected = native_qfprom_word_configuration(value, profile, native_mdss=native_mdss)
    key = "native_qfprom_word_reference"
    runtime_keys = ("native_qfprom_word_reference_sources", "native_qfprom_word_reference_retention")
    if expected is None:
        require(not any(name in build_record for name in (key, *runtime_keys)),
                "QFPROM word-enabled inputs require the matching explicit runtime literal")
    else:
        require(key in build_record and not any(name in build_record for name in runtime_keys) and
                json.dumps(build_record[key], sort_keys=True) == json.dumps(expected, sort_keys=True),
                "native QFPROM word build/run selection differs")
    return expected


def native_qfprom_word_capture(qemu_source):
    return {name: native_qbw_snapshot(qemu_source / name, expected)
            for name, expected in NATIVE_QFPROM_WORD_SOURCES.items()}


def verify_native_qfprom_word_capture(qemu_source, capture):
    require(type(capture) is dict and set(capture) == set(NATIVE_QFPROM_WORD_SOURCES),
            "native QFPROM word source capture is incomplete")
    for name, expected in NATIVE_QFPROM_WORD_SOURCES.items():
        item = capture[name]
        require(type(item) is dict and item.get("identity") == expected and
                native_qbw_snapshot(qemu_source / name, expected) == item,
                "native QFPROM word source inode or content changed")


def retain_native_qfprom_word(record, qemu_source, capture):
    result = {"verified": False, "source_count": len(capture) if type(capture) is dict else 0}
    try:
        verify_native_qfprom_word_capture(qemu_source, capture)
        result["verified"] = True
    except (OSError, ValueError) as exc:
        result["error"] = str(exc)[:240]
    record["native_qfprom_word_reference_retention"] = result
    return result["verified"]



NATIVE_VIDEOCC_GLOBALS = (
    "qcom-sm8250-videocc.enabled-reference=on",
    "qcom-sm8250-videocc.mainline-lucid=on",
    "qcom-video-gdsc.enabled-reference=on",
)
# These are fixed source declarations, not a replacement for the selected
# executable's externally pinned artifact contract. No Venus binary is used.
NATIVE_VIDEOCC_SOURCES = {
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
NATIVE_VIDEOCC_KERNEL = {"CONFIG_SM_VIDEOCC_8250": "y"}
NATIVE_VIDEOCC_BUILTIN = "drivers/clk/qcom/videocc-sm8250.ko"
NATIVE_VIDEOCC_NODE = "/soc@0/clock-controller@abf0000"


def native_videocc_configuration(enabled, profile, *, native_mdss):
    require(type(enabled) is bool and type(native_mdss) is bool,
            "native VIDEOCC selectors must be explicit booleans")
    if not enabled:
        return None
    require(profile == CPUFREQ_PROFILE and native_mdss,
            "native VIDEOCC requires CPUFreq and the explicit native MDSS full-DT path")
    return {
        "schema": "tb371fc-native-videocc-v1",
        "software_globals": list(NATIVE_VIDEOCC_GLOBALS),
        "removed_blacklist_entry": "video_cc_sm8250_driver_init",
        "source_commit": "39d9bd999c5f126e6cd4b30dad0ec7a556c32c69",
        "source_tree": "c3938c3b73080e52f644af818f2959f4a8b1da5a",
        "source_identities": {name: dict(ident) for name, ident in NATIVE_VIDEOCC_SOURCES.items()},
        "source_identity_scope": (
            "fixed reference source declarations; runtime must read and retain these six sources; "
            "the executable and selected checkout still require their explicit artifact contract"),
        "controller_node": NATIVE_VIDEOCC_NODE,
        "required_configuration": dict(NATIVE_VIDEOCC_KERNEL),
        "builtin_path": NATIVE_VIDEOCC_BUILTIN,
        "full_dt_required": True, "outer_qemu_timeout_seconds": 600,
        "native_probe_completed": False, "native_binding_qualified": False,
        "driver_symlink_proves_probe_completion": False,
        "icc_sync_qualified": False, "pll_rate_verified": False,
        "venus_module_loaded": False, "venus_firmware_executed": False,
        "pas_authentication_observed": False, "hfi_completion_observed": False,
        "video_decode_observed": False, "physical_hardware_tested": False,
    }


def bind_native_videocc(enabled, profile, build_record, *, native_mdss):
    expected = native_videocc_configuration(enabled, profile, native_mdss=native_mdss)
    keys = ("native_videocc_configuration", "native_videocc_kernel", "native_videocc_dt")
    runtime_keys = ("native_videocc_sources", "native_videocc_retention")
    if expected is None:
        require(not any(key in build_record for key in (*keys, *runtime_keys)),
                "VIDEOCC-enabled inputs require the matching explicit runtime selector")
    else:
        require(build_record.get("profile") == CPUFREQ_PROFILE and
                all(type(build_record.get(key)) is dict for key in keys) and
                not any(key in build_record for key in runtime_keys) and
                same_json(build_record[keys[0]], expected),
                "native VIDEOCC build/run selection differs")
    return expected


def check_native_videocc_kernel(raw):
    values, _ = hash_bundle_config_values(raw["config"])
    require(all(values.get(key) == value for key, value in NATIVE_VIDEOCC_KERNEL.items()),
            "native VIDEOCC requires the actual built-in SM8250 VIDEOCC driver")
    rows = raw["modules.builtin"].decode("ascii").splitlines()
    require(sum(row in (NATIVE_VIDEOCC_BUILTIN, "kernel/" + NATIVE_VIDEOCC_BUILTIN)
                for row in rows) == 1, "native VIDEOCC built-in inventory differs")
    return {"required": dict(NATIVE_VIDEOCC_KERNEL), "builtin_path": NATIVE_VIDEOCC_BUILTIN,
            "config": {"bytes": len(raw["config"]), "sha256": sha(raw["config"])},
            "modules_builtin": {"bytes": len(raw["modules.builtin"]), "sha256": sha(raw["modules.builtin"])},
            "native_probe_completed": False, "native_binding_qualified": False}


def check_native_videocc_dtb(path):
    nodes, strings = read_dtb(path)
    require(strings(nodes.get("/chosen", {}).get("tb371fc,qemu-consumer-profile", b"")) == [CPUFREQ_PROFILE] and
            strings(nodes.get("/", {}).get("model", b"")) == [CPUFREQ_MODEL],
            "native VIDEOCC requires the explicit CPUFreq full-DT identity")
    gcc = "/soc@0/clock-controller@100000"
    rpmhcc = "/soc@0/rsc@18200000/clock-controller"
    rpmhpd = "/soc@0/rsc@18200000/power-controller"
    opp = rpmhpd + "/opp-table/opp3"
    expected = ((NATIVE_VIDEOCC_NODE, "qcom,sm8250-videocc"),
                (gcc, "qcom,gcc-sm8250"), (rpmhcc, "qcom,sm8250-rpmh-clk"),
                (rpmhpd, "qcom,sm8250-rpmhpd"))
    for node, compatible in expected:
        require(node in nodes and effective_status(nodes, node) == "enabled" and
                strings(nodes[node].get("compatible", b"")) == [compatible],
                "native VIDEOCC provider declaration differs: " + node)
    require(nodes[NATIVE_VIDEOCC_NODE].get("reg") == struct.pack(">4I", 0, 0xabf0000, 0, 0x10000) and
            nodes[gcc].get("reg") == struct.pack(">4I", 0, 0x100000, 0, 0x1f0000),
            "native VIDEOCC or GCC register declaration differs")
    for node, property_name in (
            (NATIVE_VIDEOCC_NODE, "#clock-cells"), (NATIVE_VIDEOCC_NODE, "#reset-cells"),
            (NATIVE_VIDEOCC_NODE, "#power-domain-cells"), (gcc, "#clock-cells"),
            (rpmhcc, "#clock-cells"), (rpmhpd, "#power-domain-cells")):
        require(nodes[node].get(property_name) == struct.pack(">I", 1),
                "native VIDEOCC provider cell count differs")
    def phandle(node):
        require(node in nodes and effective_status(nodes, node) == "enabled",
                "native VIDEOCC parent or OPP is unavailable")
        value = nodes[node].get("phandle", b"")
        require(len(value) == 4 and value not in (b"\0"*4, b"\xff"*4) and
                sum(props.get("phandle") == value for props in nodes.values()) == 1,
                "native VIDEOCC parent phandle is invalid or ambiguous")
        return value
    # Fixed v6.12.114 binding IDs: GCC_VIDEO_AHB_CLK=196,
    # RPMH_CXO_CLK=0, RPMH_CXO_CLK_A=1, RPMHPD_MMCX=6.
    clock_cells = phandle(gcc) + struct.pack(">I", 196)
    clock_cells += phandle(rpmhcc) + struct.pack(">I", 0)
    clock_cells += phandle(rpmhcc) + struct.pack(">I", 1)
    power_cells = phandle(rpmhpd) + struct.pack(">I", 6)
    require(nodes[NATIVE_VIDEOCC_NODE].get("clock-names") == b"iface\0bi_tcxo\0bi_tcxo_ao\0" and
            nodes[NATIVE_VIDEOCC_NODE].get("clocks") == clock_cells and
            nodes[NATIVE_VIDEOCC_NODE].get("power-domains") == power_cells and
            nodes[NATIVE_VIDEOCC_NODE].get("required-opps") == phandle(opp),
            "native VIDEOCC clock/MMCX/OPP parent joins differ")
    return {"node": NATIVE_VIDEOCC_NODE, "compatible": "qcom,sm8250-videocc",
            "reg": [0, 0xabf0000, 0, 0x10000],
            "clock_names": ["iface", "bi_tcxo", "bi_tcxo_ao"],
            "clock_parents": [gcc, rpmhcc, rpmhcc], "clock_ids": [196, 0, 1],
            "power_domain": {"node": rpmhpd, "id": 6}, "required_opp": opp,
            "clock_cells": list(struct.unpack(">6I", clock_cells)),
            "power_domain_cells": list(struct.unpack(">2I", power_cells)),
            "required_opp_phandle": struct.unpack(">I", phandle(opp))[0],
            "native_probe_completed": False, "native_binding_qualified": False,
            "full_dt_qualified": False, "icc_sync_qualified": False}


def native_videocc_capture(qemu_source):
    return {name: native_qbw_snapshot(qemu_source / name, expected)
            for name, expected in NATIVE_VIDEOCC_SOURCES.items()}


def verify_native_videocc_capture(qemu_source, capture):
    require(type(capture) is dict and set(capture) == set(NATIVE_VIDEOCC_SOURCES),
            "native VIDEOCC source capture is incomplete")
    for name, expected in NATIVE_VIDEOCC_SOURCES.items():
        item = capture[name]
        require(type(item) is dict and same_json(item.get("identity"), expected) and
                same_json(native_qbw_snapshot(qemu_source / name, expected), item),
                "native VIDEOCC source inode or content changed")


def retain_native_videocc(record, qemu_source, capture):
    result = {"verified": False, "source_count": len(capture) if type(capture) is dict else 0}
    try:
        verify_native_videocc_capture(qemu_source, capture)
        result["verified"] = True
    except (OSError, ValueError) as exc:
        result["error"] = str(exc)[:240]
    record["native_videocc_retention"] = result
    return result["verified"]


def native_mdss_plan(record, usb_plan, native_plan, *, l3_icc_diagnostic_inputs=False,
                     l3_icc_memory_snapshot_inputs=False):
    """Append the actual MSM closure after already attempted USB/QCE/BWMON loads."""
    cpufreq_bundle_record(record, msm_inputs=True, l3_icc_diagnostic_inputs=l3_icc_diagnostic_inputs,
                          l3_icc_memory_snapshot_inputs=l3_icc_memory_snapshot_inputs)
    diagnostic_options = l3_icc_input_options(l3_icc_diagnostic_inputs, l3_icc_memory_snapshot_inputs)
    require(usb_plan == usb_module_plan(record, native_qce_bwmon=True, native_mdss=True, **diagnostic_options) and
            native_plan == native_qbw_plan(record, usb_plan, native_mdss=True, **diagnostic_options),
            "MDSS requires both actual same-cohort preceding load plans")
    whole = msm_module_plan(record, **diagnostic_options)
    previous = [row["name"] for row in usb_plan["modules"] + native_plan["modules"]]
    require(len(previous) == len(set(previous)) and "msm" not in previous,
            "MSM root cannot be preloaded by a preceding segment")
    seen = previous[:]
    selected = []
    for row in whole["modules"]:
        if row["name"] in seen:
            continue
        require(set(row["depends"]) <= set(seen),
                "MDSS module dependency order differs from the actual plan")
        selected.append({**row, "dependency_mask": sum(1 << seen.index(dep) for dep in row["depends"])})
        seen.append(row["name"])
    require(1 <= len(selected) and len(seen) <= 28 and "tb371fc_ktz8866" not in seen,
            "MDSS closure exceeds its cohort or preloads the original KTZ check")
    plan = {"schema": "tb371fc-native-mdss-plan-v1", "module_profile": MSM_MODULE_PROFILE,
            "msm_plan_sha256": whole["sha256"], "usb_plan_sha256": usb_plan["sha256"],
            "native_plan_sha256": native_plan["sha256"], "previous_modules": previous,
            "roots": ["msm.ko"], "modules": selected,
            "required_mask": sum(1 << seen.index(row["name"]) for row in whole["modules"])}
    plan["sha256"] = sha(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return plan


def native_mdss_header(plan, whole, usb_plan, native_plan, manifest_sha, probe):
    native_qbw_header(native_plan, usb_plan, manifest_sha, probe, native_mdss=True)
    require(type(whole) is dict and set(whole) == {
        "schema", "module_profile", "roots", "modules", "load_order", "selected_module_count",
        "dependency_source", "all_packaged_module_dependencies_checked", "modules_loaded",
        "native_binding_qualified", "consumer_modinfo_or_depmod_executed", "sha256"},
        "MDSS authenticated root-plan shape differs")
    require(whole["schema"] == "tb371fc-msm-module-load-plan-v1" and
            whole["module_profile"] == MSM_MODULE_PROFILE and whole["roots"] == ["msm.ko"] and
            whole["dependency_source"] == "authenticated manifest modules[].depends" and
            whole["all_packaged_module_dependencies_checked"] is True and
            whole["modules_loaded"] is False and whole["native_binding_qualified"] is False and
            whole["consumer_modinfo_or_depmod_executed"] is False and
            whole["sha256"] == sha(json.dumps({k: v for k, v in whole.items() if k != "sha256"},
                                              sort_keys=True, separators=(",", ":")).encode("ascii")),
            "MDSS root-plan identity or claims differ")
    require(type(whole["modules"]) is list and 1 <= len(whole["modules"]) <= 28 and
            type(whole["selected_module_count"]) is int and
            whole["selected_module_count"] == len(whole["modules"]),
            "MDSS root-plan count differs")
    known, root_names = {}, []
    for row in whole["modules"]:
        require(type(row) is dict and set(row) == {"name", "filename", "identity", "depends"} and
                row["filename"] in MSM_MODULES and row["filename"] != "tb371fc-ktz8866.ko" and
                row["name"] == row["filename"][:-3].replace("-", "_") and row["name"] not in known and
                type(row["depends"]) is list and all(type(dep) is str for dep in row["depends"]) and
                len(row["depends"]) == len(set(row["depends"])) and set(row["depends"]) <= known.keys(),
                "MDSS root-plan rows are not a bounded exact-name DAG")
        ident = row["identity"]
        require(type(ident) is dict and set(ident) == {"bytes", "sha256", "mode"} and
                type(ident["bytes"]) is int and 0 < ident["bytes"] < CPUFREQ_BUNDLE_MAX_BYTES and
                ident["mode"] == "0644" and type(ident["sha256"]) is str and
                re.fullmatch(r"[0-9a-f]{64}", ident["sha256"]), "MDSS module identity differs")
        known[row["name"]] = row
        root_names.append(row["name"])
    require(root_names[-1] == "msm" and whole["load_order"] == root_names,
            "MDSS root-plan order differs")
    reachable = set()
    def visit(name):
        if name in reachable:
            return
        reachable.add(name)
        for dep in known[name]["depends"]:
            visit(dep)
    visit("msm")
    require(reachable == set(root_names), "MDSS root plan has an unrelated module")
    previous_rows = usb_plan["modules"] + native_plan["modules"]
    previous = [row["name"] for row in previous_rows]
    require(len(previous) == len(set(previous)) and "msm" not in previous,
            "MDSS preceding load segments overlap")
    for row in previous_rows:
        if row["name"] in known:
            require({k: row[k] for k in ("name", "filename", "identity", "depends")} == known[row["name"]],
                    "MDSS shared-module identity or dependencies differ")
    require(type(plan) is dict and set(plan) == {
        "schema", "module_profile", "msm_plan_sha256", "usb_plan_sha256", "native_plan_sha256",
        "previous_modules", "roots", "modules", "required_mask", "sha256"},
        "MDSS segmented-plan shape differs")
    seen, expected_rows = previous[:], []
    for row in whole["modules"]:
        if row["name"] not in seen:
            require(set(row["depends"]) <= set(seen), "MDSS append is not topological")
            expected_rows.append({**row, "dependency_mask":
                                  sum(1 << seen.index(dep) for dep in row["depends"])})
            seen.append(row["name"])
    wanted = {"schema": "tb371fc-native-mdss-plan-v1", "module_profile": MSM_MODULE_PROFILE,
              "msm_plan_sha256": whole["sha256"], "usb_plan_sha256": usb_plan["sha256"],
              "native_plan_sha256": native_plan["sha256"], "previous_modules": previous,
              "roots": ["msm.ko"], "modules": expected_rows,
              "required_mask": sum(1 << seen.index(name) for name in root_names)}
    wanted["sha256"] = sha(json.dumps(wanted, sort_keys=True, separators=(",", ":")).encode("ascii"))
    require(1 <= len(expected_rows) and len(seen) <= 28 and
            json.dumps(plan, sort_keys=True) == json.dumps(wanted, sort_keys=True),
            "MDSS segmented-plan identity differs")
    lines = ["    {" + ", ".join(json.dumps(x) for x in
             (r["name"], r["filename"], r["identity"]["sha256"])) + ", " +
             str(r["dependency_mask"]) + "UL}," for r in expected_rows]
    return ("/* Same-build MSM28 append; no physical handoff or runtime success is encoded. */\n"
            "#define CONSUMER_MDSS_MANIFEST_SHA " + json.dumps(manifest_sha) + "\n"
            "#define CONSUMER_MDSS_PLAN_SHA " + json.dumps(plan["sha256"]) + "\n"
            "#define CONSUMER_MDSS_ROOT_PLAN_SHA " + json.dumps(whole["sha256"]) + "\n"
            "#define CONSUMER_MDSS_MODULE_COUNT " + str(len(lines)) + "\n"
            "#define CONSUMER_MDSS_REQUIRED_MASK " + str(plan["required_mask"]) + "UL\n"
            "#define CONSUMER_MDSS_MODULE_ROWS \\\n" + " \\\n".join(lines) + "\n").encode("ascii")


def check_native_mdss_kernel(raw):
    values, _ = hash_bundle_config_values(raw["config"])
    require(all(values.get(key) == value for key, value in NATIVE_MDSS_KERNEL.items()),
            "native MDSS requires retained modular MSM and built-in DISPCC/RPMh power providers")
    rows = raw["modules.builtin"].decode("ascii").splitlines()
    for path in NATIVE_MDSS_BUILTIN:
        require(sum(row in (path, "kernel/" + path) for row in rows) == 1,
                "native MDSS built-in provider inventory differs: " + path)
    return {"required": dict(NATIVE_MDSS_KERNEL), "builtin_paths": list(NATIVE_MDSS_BUILTIN),
            "config": {"bytes": len(raw["config"]), "sha256": sha(raw["config"])},
            "modules_builtin": {"bytes": len(raw["modules.builtin"]), "sha256": sha(raw["modules.builtin"])},
            "native_binding_qualified": False, "mmcx_hardware_state_observed": False}


def check_native_mdss_dtb(path):
    nodes, strings = read_dtb(path)
    for role, node, _, _, compatible, registers in NATIVE_MDSS_PROVIDERS:
        require(node in nodes and effective_status(nodes, node) == "enabled" and
                strings(nodes[node].get("compatible", b"")) == [compatible],
                "MDSS provider declaration differs: " + role)
        if registers is not None:
            require(nodes[node].get("reg") == struct.pack(">4I", 0, registers[0], 0, registers[1]),
                    "MDSS provider register declaration differs: " + role)
    rpmhpd, dispcc, mdss = (row[1] for row in NATIVE_MDSS_PROVIDERS)
    def phandle(node):
        raw = nodes[node].get("phandle", b"")
        require(len(raw) == 4 and raw not in (b"\0"*4, b"\xff"*4), "MDSS provider phandle differs")
        return raw
    # Fixed v6.12.114 dt-bindings: RPMHPD_MMCX = 6, MDSS_GDSC = 0.
    require(nodes[rpmhpd].get("#power-domain-cells") == struct.pack(">I", 1) and
            nodes[dispcc].get("#power-domain-cells") == struct.pack(">I", 1) and
            nodes[dispcc].get("power-domains") == phandle(rpmhpd) + struct.pack(">I", 6) and
            nodes[mdss].get("power-domains") == phandle(dispcc) + struct.pack(">I", 0),
            "MDSS must retain the real RPMh MMCX to DISPCC GDSC parent chain")
    opp = rpmhpd + "/opp-table/opp3"
    require(opp in nodes and nodes[dispcc].get("required-opps") == phandle(opp) and
            nodes[mdss].get("clock-names") == b"iface\0bus\0nrt_bus\0core\0" and
            nodes[mdss].get("interconnect-names") == b"mdp0-mem\0mdp1-mem\0" and
            nodes[mdss].get("interrupts") == struct.pack(">3I", 0, 83, 4) and
            nodes[mdss].get("reg-names") == b"mdss\0",
            "MDSS resource names, IRQ or MMCX required OPP differ")
    # Fixed v6.12.114 external DP host: this is a DT declaration, not a
    # successful reset, PHY/HPD/AUX transaction or display observation.
    dp = mdss + "/displayport-controller@ae90000"
    dp_compatibles = ("qcom,sm8250-dp", "qcom,sm8350-dp")
    dp_nodes = [name for name, props in nodes.items()
                if any(value in strings(props.get("compatible", b"")) for value in dp_compatibles)]
    require(dp_nodes == [dp] and effective_status(nodes, dp) == "enabled" and
            nodes[dp].get("compatible") == b"qcom,sm8250-dp\0qcom,sm8350-dp\0",
            "DP host declaration must be unique, enabled and match the fixed external DP")
    dp_regs = ((0xae90000, 0x200), (0xae90200, 0x200), (0xae90400, 0x600),
               (0xae91000, 0x400), (0xae91400, 0x400))
    require(nodes[mdss].get("#address-cells") == struct.pack(">I", 2) and
            nodes[mdss].get("#size-cells") == struct.pack(">I", 2) and
            nodes[mdss].get("ranges") == b"" and
            nodes[dp].get("reg") == b"".join(struct.pack(">4I", 0, base, 0, size)
                                             for base, size in dp_regs),
            "DP host must retain all five ranges in the identity-mapped MDSS bus")
    for provider in (rpmhpd, dispcc, mdss):
        handle = phandle(provider)
        owners = [name for name, props in nodes.items()
                  if handle in (props.get("phandle"), props.get("linux,phandle"))]
        require(owners == [provider] and
                nodes[provider].get("linux,phandle", handle) == handle,
                "DP host provider phandle is missing, aliased or ambiguous")
    clock_ids = (0, 12, 18, 21, 26)
    clock_names = ("core_iface", "core_aux", "ctrl_link", "ctrl_link_iface", "stream_pixel")
    require(nodes[mdss].get("#interrupt-cells") == struct.pack(">I", 1) and
            nodes[mdss].get("interrupt-controller") == b"" and
            nodes[dp].get("interrupt-parent") == phandle(mdss) and
            nodes[dp].get("interrupts") == struct.pack(">I", 12),
            "DP host must retain the actual MDSS interrupt parent and hardware IRQ 12")
    require(nodes[dispcc].get("#clock-cells") == struct.pack(">I", 1) and
            nodes[dp].get("clocks") == b"".join(phandle(dispcc) + struct.pack(">I", value)
                                                for value in clock_ids) and
            nodes[dp].get("clock-names") == b"\0".join(value.encode("ascii")
                                                       for value in clock_names) + b"\0" and
            nodes[dp].get("power-domains") == phandle(rpmhpd) + struct.pack(">I", 6),
            "DP host core/link clocks or real RPMh MMCX parent differ")
    # of_get_child_by_name selects the eDP branch even for a disabled panel.
    # Reject that direct aux-bus/panel shape, including unit-address names.
    for name in nodes:
        if name.startswith(dp + "/"):
            parts = name[len(dp) + 1:].split("/")
            require(not (len(parts) == 2 and parts[0].split("@", 1)[0] == "aux-bus" and
                         parts[1].split("@", 1)[0] == "panel"),
                    "DP host reference requires the external DP branch, not an eDP panel")
    dp_host = {"node": dp, "compatible": list(dp_compatibles),
               "registers": [{"base": base, "bytes": size} for base, size in dp_regs],
               "interrupt_parent": mdss, "interrupt": 12, "clock_provider": dispcc,
               "clock_ids": list(clock_ids), "clock_names": list(clock_names),
               "power_domain": {"provider": rpmhpd, "id": 6},
               "connector_branch": "external-displayport", "model_profile": "DPH1",
               "source_declaration_only": True, "runtime_observed": False,
               "aux_transport_qualified": False, "native_display_qualified": False}
    # The original full-tree comparison binds every clock/reset/ICC/IOMMU property.
    return {"providers": [{"role": r[0], "node": USB_NODE_PREFIX + r[1],
                           "driver": "/sys/bus/platform/drivers/" + r[2], "module": r[3]}
                          for r in NATIVE_MDSS_PROVIDERS],
            "power_domain_chain": [
                {"consumer": dispcc, "provider": rpmhpd, "id": 6},
                {"consumer": mdss, "provider": dispcc, "id": 0}],
            "mmcx_required_opp": opp, "dp_host": dp_host, "hardware_properties_modified": False,
            "mmcx_hardware_state_observed": False, "physical_handoff_measured": False}


def native_mdss_capture(artifacts, build_record):
    path = artifacts / "native-mdss-plan.h"
    return {str(path): native_qbw_snapshot(path, build_record["native_mdss_header"])}


def verify_native_mdss_capture(capture):
    require(type(capture) is dict and len(capture) == 1, "MDSS compiled-header capture is incomplete")
    for path, item in capture.items():
        require(Path(path).name == "native-mdss-plan.h" and
                native_qbw_snapshot(Path(path), item["identity"]) == item,
                "MDSS compiled-header inode or content changed")


def validate_native_mdss_log(raw, plan, whole, usb_plan, native_plan, manifest_sha, probe,
                             *, probe_parser_identity=None):
    """Only qualify the observations actually emitted by the MDSS parent segment."""
    native_mdss_header(plan, whole, usb_plan, native_plan, manifest_sha, probe)
    usb = validate_usb_reference_log(raw, usb_plan, manifest_sha,
                                     native_qce_bwmon=True, native_mdss=True)
    native = validate_native_qbw_log(raw, native_plan, usb_plan, manifest_sha, probe,
                                     probe_parser_identity=probe_parser_identity, native_mdss=True)
    return _validate_native_mdss_protocol(
        raw, plan, whole, plan["previous_modules"], usb, native, manifest_sha, plan["required_mask"])


def _validate_native_mdss_protocol(raw, plan, whole, previous_names, usb, native, manifest_sha, required_mask):
    """The original MDSS observations, supplied with independently rebuilt views."""
    require(type(raw) is bytes and len(raw) <= PDC_TRACE_MAX_BYTES and raw.endswith(b"\n"),
            "MDSS requires a bounded complete serial snapshot")
    selected = []
    for number, line in enumerate(raw.decode("utf-8", errors="strict").split("\n"), 1):
        if NATIVE_MDSS_MARKER not in line:
            continue
        require(len(selected) < 64 and line.count(NATIVE_MDSS_MARKER) == 1,
                "duplicate or excessive MDSS records")
        if line.endswith("\r"):
            line = line[:-1]
        prefix, payload = line.split(NATIVE_MDSS_MARKER)
        require(prefix == "" or re.fullmatch(r"\[\s*[0-9]+\.[0-9]{6}\]\s*", prefix) is not None,
                "MDSS marker prefix differs")
        require(0 < len(payload) <= 960 and re.fullmatch(r"[!-~]+(?: [!-~]+)*", payload),
                "malformed MDSS record")
        pairs = [token.split("=") for token in payload.split(" ")]
        require(all(len(pair) == 2 and pair[0] and pair[1] for pair in pairs) and
                len({pair[0] for pair in pairs}) == len(pairs), "ambiguous MDSS fields")
        selected.append((number, dict(pairs)))
    require(len(selected) == 23 + len(plan["modules"]), "incomplete or duplicated MDSS observations")
    at = 0
    def take(kind, keys):
        nonlocal at
        number, row = selected[at]
        at += 1
        require(row.get("record") == kind and set(row) == {"record", *keys},
                "MDSS record ordering or field set differs")
        return number, row
    def integer(text, low=-4095, high=0):
        require(type(text) is str and re.fullmatch(r"-?(?:0|[1-9][0-9]{0,19})", text),
                "MDSS integer format differs")
        value = int(text)
        require(str(value) == text and low <= value <= high, "MDSS integer outside canonical range")
        return value
    configuration_line, configuration = take("configuration", (
        "manifest_sha256", "plan_sha256", "root_plan_sha256", "module_count", "authored_boot_handoff"))
    require(configuration == {
        "record": "configuration", "manifest_sha256": manifest_sha, "plan_sha256": plan["sha256"],
        "root_plan_sha256": whole["sha256"], "module_count": str(len(plan["modules"])),
        "authored_boot_handoff": "1"}, "MDSS configuration identity differs")
    require(configuration_line > native["parent"]["process_line"],
            "MDSS observations precede their actual native module/probe segment")
    previous = usb["modules"] + native["modules"]
    require([row["name"] for row in previous] == previous_names,
            "MDSS preceding observed module order differs")
    ready = sum(1 << i for i, row in enumerate(previous) if row["passed"])
    modules = []
    for index, expected in enumerate(plan["modules"]):
        number, row = take("module", ("index", "name", "filename", "sha256", "open_rc", "load_rc", "close_rc"))
        require(row["index"] == str(index) and row["name"] == expected["name"] and
                row["filename"] == expected["filename"] and row["sha256"] == expected["identity"]["sha256"],
                "MDSS module load inventory differs")
        codes = {key: integer(row[key]) for key in ("open_rc", "load_rc", "close_rc")}
        dependencies = (ready & expected["dependency_mask"]) == expected["dependency_mask"]
        if not dependencies:
            require(set(codes.values()) == {-125}, "MDSS load occurred without its real dependencies")
        if codes["open_rc"] < 0:
            require(codes["load_rc"] == codes["close_rc"] == -125, "MDSS used an unopened module")
        passed = all(value == 0 for value in codes.values())
        if passed:
            ready |= 1 << (len(previous) + index)
        modules.append({"line": number, "name": row["name"], **codes, "passed": passed})
    providers = {}
    for index, (role, node, driver, module, _, _) in enumerate(NATIVE_MDSS_PROVIDERS):
        number, row = take("provider", ("index", "role", "rc", "owner_rc"))
        require(row["index"] == str(index) and row["role"] == role, "MDSS provider order differs")
        rc, owner = integer(row["rc"], high=1), integer(row["owner_rc"], high=1)
        values = {}
        for key in ("path", "node", "driver", "module"):
            _, observed = take("identity", ("role", "key", "value"))
            require(observed["role"] == role and observed["key"] == key, "MDSS identity order differs")
            values[key] = observed["value"]
        passed = rc == 1 and owner == (1 if module else -2)
        if passed:
            require(re.fullmatch(r"/sys/devices/platform/(?:[A-Za-z0-9_@,.:+-]+/)*[A-Za-z0-9_@,.:+-]+",
                                 values["path"]) is not None and
                    not {".", ".."}.intersection(values["path"].split("/")) and
                    values["node"] == USB_NODE_PREFIX + node and
                    values["driver"] == "/sys/bus/platform/drivers/" + driver and
                    values["module"] == ("/sys/module/" + module if module else "builtin"),
                    "MDSS driver/OF/module join differs")
        providers[role] = {"line": number, "rc": rc, "owner_rc": owner, **values, "passed": passed}
    require(len({row["path"] for row in providers.values() if row["passed"]}) ==
            sum(row["passed"] for row in providers.values()), "MDSS provider paths overlap")
    _, window = take("window", ("started_ns", "completed_ns", "attempts"))
    started, completed = (integer(window[key], 0, 2**64-1) for key in ("started_ns", "completed_ns"))
    attempts = integer(window["attempts"], 1, 3000)
    require(started >= native["window"]["completed_ns"], "MDSS observation window precedes its native segment")
    window_ok = started > 0 and completed >= started
    controls = {"auto", "on"}
    statuses = {"active", "suspended", "suspending", "resuming", "error", "unsupported"}
    def read_power(phase):
        number, row = take("power_read", ("phase", "control_rc", "status_rc", "control", "status"))
        require(row["phase"] == phase, "MDSS power-read phase differs")
        result = {"line": number, "phase": phase}
        for key, choices in (("control", controls), ("status", statuses)):
            rc = integer(row[key + "_rc"], high=63)
            value = row[key]
            require(value in choices | {"unavailable", "invalid"}, "MDSS power value outside finite vocabulary")
            if rc < 0:
                require(value == "unavailable", "failed MDSS read has an invented value")
            elif value in choices:
                require(rc == len(value) + 1, "MDSS sysfs read length differs")
            else:
                require(value == "invalid", "MDSS successful read has no observation")
            result[key + "_rc"], result[key] = rc, value
        return result
    def write_power(phase, target):
        number, row = take("power_write", ("phase", "attempted", "target", "open_rc", "write_rc", "close_rc"))
        require(row["phase"] == phase and row["target"] == target, "MDSS power-write target or phase differs")
        result = {"line": number, "phase": phase, "target": target,
                  "attempted": integer(row["attempted"], 0, 1)}
        result.update({key: integer(row[key], high=8 if key == "write_rc" else 0)
                       for key in ("open_rc", "write_rc", "close_rc")})
        if not result["attempted"]:
            require({result[key] for key in ("open_rc", "write_rc", "close_rc")} == {-125},
                    "unattempted MDSS power write has invented syscall results")
        elif result["open_rc"] < 0:
            require(result["write_rc"] == result["close_rc"] == -125, "MDSS wrote or closed an unopened control")
        return result
    before = read_power("before")
    request = write_power("request", "on")
    requested = read_power("requested")
    restore_target = before["control"] if before["control"] in controls else "unavailable"
    restore = write_power("restore", restore_target)
    restored = read_power("restored")
    ready_msm = (ready & required_mask) == required_mask
    eligible = ready_msm and all(row["passed"] for row in providers.values())
    readable = before["control"] in controls
    if not eligible:
        require(all(row[key] == -125 for row in (before, requested, restored)
                    for key in ("control_rc", "status_rc")),
                "MDSS power access occurred without its providers or module closure")
    if not eligible or not readable:
        require(request["attempted"] == restore["attempted"] == 0 and
                all(row[key] == -125 for row in (requested, restored)
                    for key in ("control_rc", "status_rc")),
                "MDSS power changed without an observed original control value")
    else:
        require(request["attempted"] == restore["attempted"] == 1,
                "MDSS request must always attempt to restore the observed original control")
    def wrote(row, expected_bytes):
        return row["attempted"] == 1 and row["open_rc"] == row["close_rc"] == 0 and row["write_rc"] == expected_bytes
    requested_on = (eligible and readable and wrote(request, 3) and
                    requested["control"] == "on" and requested["status"] == "active")
    restore_ok = (eligible and readable and wrote(restore, len(before["control"]) + 1) and
                  restored["control"] == before["control"] and
                  restored["status"] in {"active", "suspended", "suspending", "resuming"})
    _, result = take("result", ("module_count", "providers"))
    require(result == {"record": "result", "module_count": str(len(modules)), "providers": "3"} and
            at == len(selected), "MDSS final observation record differs")
    return {"record_count": len(selected), "modules": modules, "providers": providers,
            "window": {"started_ns": started, "completed_ns": completed, "attempts": attempts},
            "power": {"before": before, "request": request, "requested": requested,
                      "restore": restore, "restored": restored,
                      "requested_on_and_active_observed": bool(requested_on),
                      "original_control_restored": bool(restore_ok),
                      "already_active_before_request": before["status"] == "active",
                      "runtime_resume_callback_observed": False,
                      "suspension_after_restore_inferred": False},
            "checks_passed": bool(window_ok and requested_on and restore_ok),
            "rpmh_provider_binding_observed": providers["rpmhpd"]["passed"],
            "mmcx_hardware_state_observed": False, "ubwc_configuration_observed": False,
            "icc_convergence_observed": False, "irq_delivery_observed": False,
            "child_driver_success_inferred": False, "native_display_qualified": False,
            "native_gpu_qualified": False, "physical_handoff_measured": False,
            "physical_hardware_tested": False}


def retain_native_mdss(record, observations, serial_path, sources_verified, plan, whole, usb_plan,
                        native_plan, manifest_sha, probe, bundle_directory, bundle_raw, native_capture, capture,
                        *, native_venus_plan=None):
    child = {"passed": False, "scope": "actual module loads, parent bindings and runtime-PM sysfs observations",
             "launch_inputs_verified": bool(sources_verified), "retained_serial_verified": False,
             "retained_bundle_verified": False, "retained_inputs_verified": False,
             "mmcx_hardware_state_observed": False, "ubwc_configuration_observed": False,
             "icc_convergence_observed": False, "irq_delivery_observed": False,
             "native_display_qualified": False, "native_gpu_qualified": False,
             "physical_handoff_measured": False, "physical_hardware_tested": False,
             "full_dt_qualified": False, "consumer_cryptographic_reverification": False}
    try:
        snapshot = observations.get("serial")
        require(snapshot is not None and bundle_raw is not None and native_capture is not None and capture is not None,
                "MDSS child lacks original source/input/serial snapshots")
        parser = native_capture.get(str(HERE / "qce_native_hash_probe.py"))
        require(type(parser) is dict and "identity" in parser, "MDSS shared module observations lack their parser capture")
        if native_venus_plan is not None:
            manifest = json.loads(bundle_raw["bundle.json"], object_pairs_hook=unique_json_fields)
            actual = validate_native_venus_mdss_log(snapshot[0], manifest, native_venus_plan, manifest_sha, probe,
                                                    probe_parser_identity=parser["identity"])
        else:
            actual = validate_native_mdss_log(snapshot[0], plan, whole, usb_plan, native_plan, manifest_sha, probe,
                                               probe_parser_identity=parser["identity"])
        child.update(serial=snapshot[1], observation=actual)
        text = snapshot[0].decode("utf-8", errors="strict")
        boot = (BOOT_BANNER in text and "Linux version " + CPUFREQ_RELEASE + " " in text and
                MARKER + "step=pid1 actual=1 expected=1" in text)
        verify_retained_observation(serial_path, snapshot[0], PDC_TRACE_MAX_BYTES, "MDSS serial")
        verify_cpufreq_bundle_retained(bundle_directory, bundle_raw)
        verify_native_qbw_capture(native_capture)
        verify_native_mdss_capture(capture)
        child.update(boot_and_pid1_observed=boot, retained_serial_verified=True, retained_bundle_verified=True,
                     retained_inputs_verified=True, passed=bool(sources_verified and boot and actual["checks_passed"]))
    except (OSError, UnicodeError, ValueError) as exc:
        child["error"] = str(exc)[:240]
    record["mdss_native"] = child


def retain_native_venus(record, observation, out, artifacts, build_record, bundle_raw,
                        capture, native_capture, mdss_capture, serial_capture, *,
                        native_qfprom_word_reference=None, native_videocc=False,
                         native_venus_firmware_inputs=False, native_venus_firmware_directory=None,
                         l3_icc_trace_window=False):
    """Retain finite facts from the original normal serial tuple, including failures."""
    child = {"schema": "tb371fc-native-venus-runtime-observation-v1",
             "diagnostic_available": False, "verification_completed": False,
             "retained_inputs_verified": False, "retained_serial_verified": False,
             "passed": False, "qualified": False, "runtime_qualified": False,
             "probe_result_available": False, "probe_errno": None,
             "native_probe_qualified": False, "firmware_loading_qualified": False,
             "pas9_qualified": False, "hfi_initialization_qualified": False,
             "physical_or_guest_qualification": False, "live_seq0_associated": False}
    record["native_venus_observation"] = child
    try:
        require(observation is not None, "native Venus original normal serial snapshot is unavailable")
        require(type(observation) is tuple and len(observation) == 2 and
                type(observation[0]) is bytes and type(observation[1]) is dict and
                isinstance(bundle_raw, dict),
                "native Venus observation lacks original bounded inputs")
        serial, serial_identity = observation
        require(type(serial_identity.get("bytes")) is int and serial_identity["bytes"] == len(serial) and
                serial_identity.get("sha256") == sha(serial),
                "native Venus original serial identity differs")
        manifest = json.loads(bundle_raw["bundle.json"], object_pairs_hook=unique_json_fields)
        child["serial_identity"] = serial_identity
        child["observation"] = validate_native_venus_log(
            serial, manifest, build_record["native_venus_plan"], build_record["icc_kernel_bundle"]["manifest"]["sha256"])
        child["diagnostic_available"] = True
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        child["error"] = str(exc)[:240]
    try:
        require(type(build_record) is dict and isinstance(bundle_raw, dict),
                "native Venus retention lacks the original build or bundle")
        verify_native_venus_input_capture(capture, artifacts)
        verify_native_qbw_capture(native_capture)
        verify_native_mdss_capture(mdss_capture)
        expected_sha = build_record["icc_kernel_bundle"]["manifest"]["sha256"]
        bundle, current = check_native_venus_payloads(
            artifacts, build_record, expected_sha,
            native_qfprom_word_reference=native_qfprom_word_reference, native_videocc=native_videocc,
            native_venus_firmware_inputs=native_venus_firmware_inputs,
            native_venus_firmware_directory=native_venus_firmware_directory,
            l3_icc_trace_window=l3_icc_trace_window)
        require(set(current) == set(bundle_raw) and
                all(current[name] == bundle_raw[name] for name in bundle_raw) and
                same_json(bundle, build_record["icc_kernel_bundle"]),
                "native Venus full retained payload changed")
        verify_cpufreq_bundle_retained(artifacts / "icc-bundle", bundle_raw)
        child["retained_inputs_verified"] = True
        if observation is not None:
            verify_native_venus_observation_capture(out / "serial.log", observation[0], serial_capture)
            child["retained_serial_verified"] = True
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        child["retention_error"] = str(exc)[:240]
    child["verification_completed"] = bool(
        child["diagnostic_available"] and child["retained_inputs_verified"] and
        child["retained_serial_verified"] and child["observation"]["protocol_complete"])
    encoded = json.dumps(child, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(encoded) > 128 * 1024:
        omitted = json.dumps(child.pop("observation", None), sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
        child.update(diagnostic_available=False, verification_completed=False,
                     observation_report_omitted_due_budget=True,
                     omitted_observation_identity={"bytes": len(omitted), "sha256": sha(omitted)},
                     error="native Venus runtime observation exceeds its 128 KiB report budget")
    return bool(child["verification_completed"] and child["observation"]["required_module_receipts_zero"])


def build_cpufreq(args):
    """The ninth input set requires a separately qualified, externally pinned bundle."""
    firmware_options = native_venus_firmware_options(
        getattr(args, "native_venus_firmware_inputs", False),
        getattr(args, "native_venus_firmware_directory", None),
        native_venus=getattr(args, "native_venus", False))
    firmware_capture = None
    require(getattr(args, "venus_core_inputs", False) is False,
            "Venus input-only mode has no consumer build or loading header")
    require(not any(getattr(args, key, False) for key in (
        "component_only", "pdc_legacy", "llcc_reference", "adc5_events",
        "adc5_multi_events", "adc5_28_multi_events", "tsens_reference")),
        "explicit consumer profiles are exclusive")
    ufs_config = ufs_reference_configuration(getattr(args, "ufs_reference", False), CPUFREQ_PROFILE)
    mdss = getattr(args, "native_mdss", False)
    venus_config = native_venus_configuration(
        getattr(args, "native_venus", False), CPUFREQ_PROFILE,
        native_mdss=mdss, native_qce_bwmon=getattr(args, "native_qce_bwmon", False),
        usb_reference=getattr(args, "usb_reference", False), ufs_reference=getattr(args, "ufs_reference", False),
        usb_model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
        sid=getattr(args, "native_qce_smmu_sid", None), native_videocc=getattr(args, "native_videocc", False),
        memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False),
        memory_extract=getattr(args, "l3_icc_memory_snapshot_extract", False),
        firmware_inputs=getattr(args, "native_venus_firmware_inputs", False))
    venus = venus_config is not None
    trace_window_config = l3_icc_trace_window_configuration(
        getattr(args, "l3_icc_trace_window", False), CPUFREQ_PROFILE, native_venus=venus)
    reject_l3_icc_trace_window_compile_override(getattr(args, "cc_arg", ()))
    trace_window_options = {"l3_icc_trace_window": True} if trace_window_config is not None else {}
    trace_window_capture = l3_icc_trace_window_capture() if trace_window_config is not None else None
    reject_native_venus_compile_override(getattr(args, "cc_arg", ()))
    diagnostic_options = l3_icc_input_options(
        getattr(args, "l3_icc_diagnostic_inputs", False), getattr(args, "l3_icc_memory_snapshot_inputs", False))
    require(not diagnostic_options or mdss is True,
            "L3 ICC diagnostic input build requires native MDSS")
    extract_config = l3_icc_memory_extract_configuration(
        getattr(args, "l3_icc_memory_snapshot_extract", False), CPUFREQ_PROFILE,
        memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False), native_mdss=mdss)
    reject_l3_icc_memory_compile_override(getattr(args, "cc_arg", ()))
    extract_options = {"l3_icc_memory_snapshot_extract": True} if extract_config is not None else {}
    extract_capture = l3_icc_memory_extract_capture() if extract_config is not None else None
    native_config = native_qbw_configuration(
        getattr(args, "native_qce_bwmon", False), CPUFREQ_PROFILE,
        usb=getattr(args, "usb_reference", False), ufs=getattr(args, "ufs_reference", False),
        model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
        sid=getattr(args, "native_qce_smmu_sid", None), native_mdss=mdss)
    native = native_config is not None
    mdss_config = native_mdss_configuration(mdss, CPUFREQ_PROFILE, native_qce_bwmon=native)
    videocc_config = native_videocc_configuration(getattr(args, "native_videocc", False), CPUFREQ_PROFILE,
                                                 native_mdss=mdss_config is not None)
    videocc_options = {"native_videocc": True} if videocc_config is not None else {}
    qfprom_value = getattr(args, "native_qfprom_word_reference", None)
    qfprom_config = native_qfprom_word_configuration(qfprom_value, CPUFREQ_PROFILE,
                                                   native_mdss=mdss_config is not None)
    qfprom_options = {"native_qfprom_word_reference": qfprom_value} if qfprom_config is not None else {}
    usb_config = usb_reference_configuration(getattr(args, "usb_reference", False), CPUFREQ_PROFILE,
                                              native_qce_bwmon=native, native_mdss=mdss)
    usb_input_config = usb_model_input_configuration(
        getattr(args, "usb_synthetic_model_inputs", False), CPUFREQ_PROFILE,
        usb_reference=usb_config is not None, ufs_reference=ufs_config is not None)
    usb_options = ({"venus_core_inputs": True} if venus else {"msm_inputs": True} if mdss else {"bwmon_inputs": True} if native else
                   {"usb_reference": True} if usb_config is not None else {})
    config = tsens_build_configuration(args, True)
    bundle, payload = read_cpufreq_bundle(getattr(args, "icc_kernel_bundle", None),
                                         getattr(args, "icc_bundle_sha256", None), **usb_options, **diagnostic_options)
    if native:
        manifest = json.loads(payload["bundle.json"])
        if venus:
            venus_plan = native_venus_root_plan(manifest, args.icc_bundle_sha256)
        else:
            bundle["usb_module_plan"] = usb_module_plan(
                manifest, native_qce_bwmon=True, native_mdss=mdss, **diagnostic_options)
            bundle["native_qce_bwmon_plan"] = native_qbw_plan(
                manifest, bundle["usb_module_plan"], native_mdss=mdss, **diagnostic_options)
            if mdss:
                bundle["native_mdss_plan"] = native_mdss_plan(
                    manifest, bundle["usb_module_plan"], bundle["native_qce_bwmon_plan"], **diagnostic_options)
        if mdss:
            check_native_mdss_kernel(payload)
        check_native_qbw_kernel(payload)
    if ufs_config is not None:
        check_ufs_kernel_config(payload["config"])
    dt_sources = cpufreq_dt_sources(args.linux_source.resolve())
    if trace_window_config is not None:
        require(type(venus_plan.get("selected_module_count")) is int and venus_plan["selected_module_count"] == 32,
                "L3 ICC trace-window requires the admitted unchanged N32 module cohort")
    if firmware_options:
        require(type(venus_plan.get("selected_module_count")) is int and venus_plan["selected_module_count"] == 32,
                "native Venus firmware requires the unchanged admitted N32 module cohort")
        _native_venus_firmware_isolation(args.output, args.native_venus_firmware_directory,
                                        (args.icc_kernel_bundle, args.linux_source))
    out = output_dir(args.output)
    record = {"profile": CPUFREQ_PROFILE, "build_completed": False, "guest_started": False,
              "kernel_rebuilt": False, "modules_rebuilt": False, "commands": [],
              "tsens_reference_configuration": config, "icc_kernel_bundle": bundle,
              "cpufreq_dt_sources": dt_sources}
    if extract_config is not None:
        record["l3_icc_memory_snapshot_extract_configuration"] = extract_config
    if trace_window_config is not None:
        record["l3_icc_trace_window_configuration"] = trace_window_config
    if native:
        if not venus:
            record["native_qce_bwmon_configuration"] = native_config
            record["native_qce_bwmon_plan"] = bundle["native_qce_bwmon_plan"]
        record["native_qce_bwmon_sources"] = native_qbw_sources()
    if mdss:
        if not venus:
            record["native_mdss_configuration"] = mdss_config
            record["native_mdss_plan"] = bundle["native_mdss_plan"]
        record["native_mdss_kernel"] = check_native_mdss_kernel(payload)
    if venus:
        record.update(native_venus_configuration=venus_config, native_venus_plan=venus_plan,
                      native_venus_sources={"mm8013_ktz_consumer_init.c":
                          record["native_qce_bwmon_sources"]["mm8013_ktz_consumer_init.c"]})
        require(same_json(record["native_venus_sources"]["mm8013_ktz_consumer_init.c"],
                          L3_ICC_MEMORY_EXTRACT_SOURCES["mm8013_ktz_consumer_init.c"]),
                "native Venus requires the fixed reviewed PID1 C")
    if qfprom_config is not None:
        record["native_qfprom_word_reference"] = qfprom_config
    if videocc_config is not None:
        record["native_videocc_configuration"] = videocc_config
        record["native_videocc_kernel"] = check_native_videocc_kernel(payload)
    if ufs_config is not None:
        record["ufs_reference_configuration"] = ufs_config
        record["ufs_kernel_config"] = check_ufs_kernel_config(payload["config"])
    if usb_config is not None and not venus:
        record["usb_reference_configuration"] = usb_config
        record["usb_module_plan"] = bundle["usb_module_plan"]
    if usb_input_config is not None:
        record["usb_model_input_configuration"] = usb_input_config
    def run(name, argv, env=None):
        argv = [str(value) for value in argv]
        with (out / (name + ".log")).open("x") as log:
            result = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        record["commands"].append({"name": name, "argv": argv, "exit_code": result.returncode})
        require(result.returncode == 0, name + " failed; see its build log")
    try:
        retained = out / "icc-bundle"
        (retained / "modules").mkdir(parents=True)
        for name, data in payload.items():
            (retained / name).write_bytes(data)
            (retained / name).chmod(0o644)
        (out / "Image").write_bytes(payload["Image"])
        if usb_input_config is not None:
            record["usb_model_input"] = build_usb_model_input(out)
        compressed = read_verified_bytes(EVIDENCE / "round17-initramfs.cpio.gz")
        require(sha(compressed) == INITRD_SHA, "historical archive skeleton differs")
        original = gzip.decompress(compressed)
        native_compile = []
        venus_compile = []
        probe = None
        if native:
            run("compile-native-probe", [args.cc, *args.cc_arg,
                "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fno-builtin",
                "-fno-stack-protector", "-fno-pie", "-nostdlib", "-static", "-no-pie",
                "-Wl,--build-id=none", "-Wl,-e,_start", HERE / "qce_native_hash_probe.c",
                "-o", out / NATIVE_QBW_PROBE])
            probe = read_verified_bytes(out / NATIVE_QBW_PROBE)
            record["native_qce_bwmon_probe"] = native_qbw_elf(probe)
            if venus:
                compiled = native_venus_compile_headers(
                    manifest, venus_plan, args.icc_bundle_sha256, record["native_qce_bwmon_probe"])
                binding = {key: value for key, value in compiled.items() if key != "headers"}
                configurations = native_venus_base_configurations(binding, native_config["qce_smmu_sid"])
                record["native_venus_compile_headers"] = binding
                for segment, config_key, plan_key, header_key, filename in (
                        ("usb", "usb_reference_configuration", "usb_module_plan", "usb_module_header", "usb-module-plan.h"),
                        ("qbw", "native_qce_bwmon_configuration", "native_qce_bwmon_plan",
                         "native_qce_bwmon_header", "native-qce-bwmon-plan.h"),
                        ("mdss", "native_mdss_configuration", "native_mdss_plan",
                         "native_mdss_header", "native-mdss-plan.h")):
                    record[config_key] = configurations[segment]
                    record[plan_key] = compiled["base_plans"][segment]
                    record[header_key] = compiled["header_identities"][filename]
                for filename, data in compiled["headers"].items():
                    (out / filename).write_bytes(data)
                record["native_venus_header"] = compiled["header_identities"]["native-venus-plan.h"]
                venus_compile = ["-D" + NATIVE_VENUS_RUNTIME_MACRO + "=1",
                                 "-include", str(out / "native-venus-plan.h")]
            header = out / "native-qce-bwmon-plan.h"
            if not venus:
                header.write_bytes(native_qbw_header(bundle["native_qce_bwmon_plan"], bundle["usb_module_plan"],
                                                    args.icc_bundle_sha256, record["native_qce_bwmon_probe"],
                                                    native_mdss=mdss))
                record["native_qce_bwmon_header"] = identity(header)
            native_compile = ["-DCONSUMER_NATIVE_QCE_BWMON=1", "-include", str(header)]
        usb_compile = []
        if usb_config is not None:
            header = out / "usb-module-plan.h"
            if not venus:
                header.write_bytes(usb_module_header(bundle["usb_module_plan"], args.icc_bundle_sha256,
                                                     native_qce_bwmon=native, native_mdss=mdss))
                record["usb_module_header"] = identity(header)
            usb_compile = ["-DCONSUMER_USB_REFERENCE=1", "-include", str(header)]
        mdss_compile = []
        if mdss:
            header = out / "native-mdss-plan.h"
            if not venus:
                header.write_bytes(native_mdss_header(
                    bundle["native_mdss_plan"], bundle["msm_module_plan"], bundle["usb_module_plan"],
                    bundle["native_qce_bwmon_plan"], args.icc_bundle_sha256, record["native_qce_bwmon_probe"]))
                record["native_mdss_header"] = identity(header)
            mdss_compile = ["-DCONSUMER_NATIVE_MDSS=1", "-include", str(header)]
        run("compile-init", [args.cc, *args.cc_arg,
            "-DCONSUMER_PDC_LEGACY=1", "-DCONSUMER_LLCC_REFERENCE=1",
            "-DCONSUMER_ADC5_MULTI_EVENTS=1", "-DCONSUMER_ADC5_28_INVENTORY=1",
            "-DCONSUMER_TSENS_REFERENCE=1", "-DCONSUMER_CPUFREQ_REFERENCE=1",
            *(["-DCONSUMER_UFS_REFERENCE=1"] if ufs_config is not None else []),
            *usb_compile, *native_compile, *mdss_compile, *venus_compile,
            *(["-D" + L3_ICC_MEMORY_EXTRACT_MACRO + "=1"] if extract_config is not None else []),
            *(["-D" + L3_ICC_TRACE_WINDOW_MACRO + "=1"] if trace_window_config is not None else []),
            *tsens_compile_definitions(config),
            f'-DCONSUMER_PROFILE="{CPUFREQ_PROFILE}"', f'-DCONSUMER_MODEL="{CPUFREQ_MODEL}"',
            "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fno-builtin",
            "-fno-stack-protector", "-fno-pie", "-nostdlib", "-static", "-no-pie",
            "-Wl,--build-id=none", "-Wl,-e,_start", HERE / "mm8013_ktz_consumer_init.c", "-o", out / "init"])
        init = read_verified_bytes(out / "init")
        require(init[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", init, 18)[0] == 183,
                "CPUFreq PID1 is not an AArch64 ELF")
        if extract_config is not None:
            record["l3_icc_memory_snapshot_extract_init"] = native_qbw_elf(init)
        if trace_window_config is not None:
            record["l3_icc_trace_window_init"] = native_qbw_elf(init)
        if venus:
            record["native_venus_init"] = native_qbw_elf(init)
        cohort = (manifest["venus_core_inputs"]["selection"]["resolved_modules"] if venus else
                  MSM_MODULES if mdss else BWMON_MODULES if native else USB_MODULES if usb_config is not None else CPUFREQ_MODULES)
        modules = {name: payload["modules/" + name] for name in cohort}
        archive = (replace_native_venus_payloads(
                       original, init, modules, probe, manifest, venus_plan, args.icc_bundle_sha256) if venus else
                   replace_native_qbw_payloads(original, init, modules, probe, native_mdss=mdss) if native else
                   replace_usb_cpufreq_payloads(original, init, modules) if usb_config is not None else
                   replace_cpufreq_payloads(original, init, modules))
        if not firmware_options:
            (out / "initramfs.cpio.gz").write_bytes(gzip.compress(archive, mtime=0))
        env = dict(os.environ, LINUX_SRC=str(args.linux_source.resolve()), DTC=str(args.dtc.resolve()),
                   OUTPUT_DTB=str(out / "round17-baseline.dtb"))
        run("baseline-dtb", ["bash", HERE / "round17-build-dtb.sh"], env)
        overlay = out / "overlay"
        overlay.mkdir()
        for path in (REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"):
            shutil.copyfile(path, overlay / path.name)
        normalize_overlay(overlay)
        source = args.linux_source.resolve()
        run("preprocess-dtb", [args.cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
            *tsens_compile_definitions(config),
            "-I" + str(source / "scripts/dtc/include-prefixes"), "-I" + str(source / "include"),
            "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
            overlay / CPUFREQ_DTS, "-o", out / "consumer.dts.pp"])
        run("compile-dtb", [args.dtc, "-I", "dts", "-O", "dtb", "-o",
                            out / "consumer.dtb", out / "consumer.dts.pp"])
        record["dt_contract"] = check_dtb(out / "consumer.dtb", out / "round17-baseline.dtb",
                                          expected_profile=CPUFREQ_PROFILE)
        require(record["dt_contract"]["tsens_reference"]["configuration"] == config,
                "CPUFreq input changed its explicit TSENS configuration")
        if usb_config is not None:
            record["usb_dt_contract"] = check_usb_reference_dtb(out / "consumer.dtb")
        if native:
            record["native_qce_bwmon_dt"] = check_native_qbw_dtb(out / "consumer.dtb", native_config["qce_smmu_sid"])
        if mdss:
            record["native_mdss_dt"] = check_native_mdss_dtb(out / "consumer.dtb")
        if videocc_config is not None:
            record["native_videocc_dt"] = check_native_videocc_dtb(out / "consumer.dtb")
        record["inputs"] = {"round17_archive_skeleton": INITRD_SHA, "old_modules_reused": 0,
                            "new_signed_modules": len(cohort), "new_kernel": bundle["public_files"]["Image"],
                            "init_source": identity(HERE / "mm8013_ktz_consumer_init.c"),
                            "dts_source": identity(overlay / CPUFREQ_DTS)}
        record["artifacts"] = {name: identity(out / name) for name in
            ("Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
            if not firmware_options or name != "initramfs.cpio.gz"}
        if firmware_options:
            base = _native_venus_payload_base(out, record, args.icc_bundle_sha256,
                **qfprom_options, **videocc_options, firmware_inputs=True)
            require(base["archive"] == archive, "native Venus firmware baseline changed during construction")
            firmware_capture = _build_native_venus_firmware(
                out, record, base, args.native_venus_firmware_directory)
        require(cpufreq_dt_sources(args.linux_source.resolve()) == dt_sources,
                "CPUFreq DT/ICC source bytes changed during input build")
        verify_cpufreq_bundle_retained(args.icc_kernel_bundle, payload)
        verify_cpufreq_bundle_retained(retained, payload)
        if usb_input_config is not None:
            require(read_usb_model_input(out / USB_MODEL_INPUT_NAME) == record["usb_model_input"],
                    "USB model input changed during build")
        if native:
            require(native_qbw_sources() == record["native_qce_bwmon_sources"],
                    "native sources changed during compilation")
            if venus:
                check_native_venus_payloads(out, record, args.icc_bundle_sha256,
                                            **qfprom_options, **videocc_options, **firmware_options, **trace_window_options)
            else:
                check_native_qbw_payloads(out, record, args.icc_bundle_sha256, native_mdss=mdss,
                                          **diagnostic_options, **extract_options, **qfprom_options, **videocc_options)
        if extract_config is not None:
            verify_l3_icc_memory_extract_capture(extract_capture)
        if trace_window_config is not None:
            verify_l3_icc_trace_window_capture(trace_window_capture)
        if firmware_capture is not None:
            verify_native_venus_firmware_input_capture(firmware_capture, out, record)
        record["build_completed"] = True
    except BaseException as exc:
        if firmware_capture is not None:
            try:
                check_native_venus_payloads(out, record, args.icc_bundle_sha256,
                    **qfprom_options, **videocc_options, **firmware_options, **trace_window_options)
                verify_native_venus_firmware_input_capture(firmware_capture, out, record)
            except (OSError, ValueError, KeyError, TypeError):
                exc.add_note("native Venus firmware build final input/output retention failed")
        if trace_window_config is not None:
            try:
                verify_l3_icc_trace_window_capture(trace_window_capture)
            except (OSError, ValueError, KeyError, TypeError):
                exc.add_note("L3 ICC trace-window build final source retention failed")
        raise
    finally:
        (out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({"build_completed": True, "profile": CPUFREQ_PROFILE,
                      "output": str(out), "guest_started": False,
                      **({"native_qfprom_word_reference": qfprom_config} if qfprom_config is not None else {}),
                      **({"native_videocc_configuration": videocc_config} if videocc_config is not None else {}),
                      **({"native_venus_configuration": venus_config} if venus else {})}))


def check_cpufreq_runtime_payloads(artifacts, build_record, expected_sha, *, usb_reference=False,
                                   native_qce_bwmon=False, native_mdss=False, l3_icc_diagnostic_inputs=False,
                                   l3_icc_memory_snapshot_inputs=False, l3_icc_memory_snapshot_extract=False,
                                   native_qfprom_word_reference=None, native_videocc=False, native_venus=False,
                                    native_venus_firmware_inputs=False, native_venus_firmware_directory=None,
                                    l3_icc_trace_window=False):
    firmware_options = native_venus_firmware_options(
        native_venus_firmware_inputs, native_venus_firmware_directory,
        native_venus=native_venus, record=build_record)
    require(type(native_venus) is bool, "native Venus runtime selector is not boolean")
    l3_icc_trace_window_configuration(l3_icc_trace_window, CPUFREQ_PROFILE, native_venus=native_venus)
    if not native_venus:
        bind_l3_icc_trace_window(l3_icc_trace_window, CPUFREQ_PROFILE, build_record, artifacts, native_venus=False)
    if not native_venus:
        require(not any(key in build_record for key in NATIVE_VENUS_RUNTIME_FIELDS),
                "native Venus metadata requires its explicit runtime selector")
    videocc_config = bind_native_videocc(native_videocc, CPUFREQ_PROFILE, build_record, native_mdss=native_mdss)
    qfprom_config = bind_native_qfprom_word(native_qfprom_word_reference, CPUFREQ_PROFILE, build_record,
                                          native_mdss=native_mdss)
    diagnostic_options = l3_icc_input_options(l3_icc_diagnostic_inputs, l3_icc_memory_snapshot_inputs)
    require(not diagnostic_options or native_mdss is True,
            "L3 ICC diagnostic runtime inputs require native MDSS")
    bind_l3_icc_memory_extract(l3_icc_memory_snapshot_extract, CPUFREQ_PROFILE, build_record, artifacts,
        memory_inputs=l3_icc_memory_snapshot_inputs, native_mdss=native_mdss)
    require(type(native_qce_bwmon) is bool and type(native_mdss) is bool and
            (not native_mdss or native_qce_bwmon), "native runtime selectors differ")
    if native_venus:
        require(usb_reference is True and native_qce_bwmon is True and native_mdss is True and
                l3_icc_memory_snapshot_inputs is True and l3_icc_memory_snapshot_extract is True and
                native_videocc is True and l3_icc_diagnostic_inputs is False,
                "native Venus payload verification requires its complete runtime selectors")
        return check_native_venus_payloads(
            artifacts, build_record, expected_sha,
            native_qfprom_word_reference=native_qfprom_word_reference, native_videocc=native_videocc,
            l3_icc_trace_window=l3_icc_trace_window, **firmware_options)
    if native_qce_bwmon:
        require(usb_reference is True, "native runtime requires USB")
        return check_native_qbw_payloads(
            artifacts, build_record, expected_sha, native_mdss=native_mdss,
            **diagnostic_options,
            **({"l3_icc_memory_snapshot_extract": True} if l3_icc_memory_snapshot_extract else {}),
            **({"native_qfprom_word_reference": native_qfprom_word_reference}
               if qfprom_config is not None else {}),
            **({"native_videocc": True} if videocc_config is not None else {}))
    options = {"usb_reference": True} if usb_reference else {}
    bundle, raw = read_cpufreq_bundle(artifacts / "icc-bundle", expected_sha, **options)
    cohort = USB_MODULES if usb_reference else CPUFREQ_MODULES
    if usb_reference:
        header = usb_module_header(bundle["usb_module_plan"], expected_sha)
        require(same_json(build_record.get("usb_module_plan"), bundle["usb_module_plan"]) and
                same_json(build_record.get("usb_module_header"), {"bytes": len(header), "sha256": sha(header)}) and
                read_verified_bytes(artifacts / "usb-module-plan.h") == header,
                "USB compiled load-plan input changed")
    require(same_json(build_record.get("icc_kernel_bundle"), bundle), "icc1 build/retained bundle differs")
    require(read_verified_bytes(artifacts / "Image") == raw["Image"], "icc1 Image differs from the bundle")
    archive = cpufreq_gunzip(read_verified_bytes(artifacts / "initramfs.cpio.gz"),
                            CPUFREQ_BUNDLE_MAX_BYTES, "icc1 initramfs")
    entries = parse_newc(archive)
    modules = {n: d for n, _, d in entries if n.endswith(".ko")}
    require(modules == {"lib/modules/" + name: raw["modules/" + name] for name in cohort},
            "runtime archive did not replace every old ABI module")
    init = [d for n, _, d in entries if n == "init"]
    require(len(init) == 1 and {"bytes": len(init[0]), "sha256": sha(init[0])} ==
            build_record["artifacts"]["init"], "runtime PID1 differs from the separate build")
    return bundle, raw

def build(args):
    native_venus_firmware_options(
        getattr(args, "native_venus_firmware_inputs", False),
        getattr(args, "native_venus_firmware_directory", None),
        native_venus=getattr(args, "native_venus", False))
    require(getattr(args, "venus_core_inputs", False) is False,
            "Venus input-only mode has no consumer build or loading header")
    native_venus_configuration(
        getattr(args, "native_venus", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        native_mdss=getattr(args, "native_mdss", False), native_qce_bwmon=getattr(args, "native_qce_bwmon", False),
        usb_reference=getattr(args, "usb_reference", False), ufs_reference=getattr(args, "ufs_reference", False),
        usb_model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
        sid=getattr(args, "native_qce_smmu_sid", None), native_videocc=getattr(args, "native_videocc", False),
        memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False),
        memory_extract=getattr(args, "l3_icc_memory_snapshot_extract", False),
        firmware_inputs=getattr(args, "native_venus_firmware_inputs", False))
    reject_native_venus_compile_override(getattr(args, "cc_arg", ()))
    l3_icc_trace_window_configuration(
        getattr(args, "l3_icc_trace_window", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        native_venus=getattr(args, "native_venus", False))
    reject_l3_icc_trace_window_compile_override(getattr(args, "cc_arg", ()))
    native_videocc_configuration(getattr(args, "native_videocc", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        native_mdss=getattr(args, "native_mdss", False))
    l3_icc_memory_extract_configuration(
        getattr(args, "l3_icc_memory_snapshot_extract", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False),
        native_mdss=getattr(args, "native_mdss", False))
    reject_l3_icc_memory_compile_override(getattr(args, "cc_arg", ()))
    native_qfprom_word_configuration(getattr(args, "native_qfprom_word_reference", None),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        native_mdss=getattr(args, "native_mdss", False))
    diagnostic_options = l3_icc_input_options(
        getattr(args, "l3_icc_diagnostic_inputs", False), getattr(args, "l3_icc_memory_snapshot_inputs", False))
    require(not diagnostic_options or
            (getattr(args, "cpufreq_reference", False) is True and getattr(args, "native_mdss", False) is True),
            "L3 ICC diagnostic input build requires CPUFreq and native MDSS")
    native_qbw_configuration(getattr(args, "native_qce_bwmon", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        usb=getattr(args, "usb_reference", False), ufs=getattr(args, "ufs_reference", False),
        model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
        sid=getattr(args, "native_qce_smmu_sid", None), native_mdss=getattr(args, "native_mdss", False))
    native_mdss_configuration(getattr(args, "native_mdss", False),
        CPUFREQ_PROFILE if getattr(args, "cpufreq_reference", False) else PROFILE,
        native_qce_bwmon=getattr(args, "native_qce_bwmon", False))
    require(not getattr(args, "usb_synthetic_model_inputs", False) or
            (getattr(args, "cpufreq_reference", False) and getattr(args, "usb_reference", False) and
             getattr(args, "ufs_reference", False)),
            "--usb-synthetic-model-inputs requires the combined CPUFreq/USB/UFS build")
    require(not getattr(args, "usb_reference", False) or getattr(args, "cpufreq_reference", False),
            "--usb-reference is exclusive to --cpufreq-reference")
    require(not getattr(args, "ufs_reference", False) or getattr(args, "cpufreq_reference", False),
            "--ufs-reference is exclusive to --cpufreq-reference")
    if getattr(args, "cpufreq_reference", False):
        return build_cpufreq(args)
    require(getattr(args, "icc_kernel_bundle", None) is None and getattr(args, "icc_bundle_sha256", None) is None,
            "icc1 inputs are exclusive to --cpufreq-reference")
    tsens_reference = getattr(args, "tsens_reference", False)
    tsens_config = tsens_build_configuration(args, tsens_reference)
    out = output_dir(args.output)
    pdc_legacy = getattr(args, "pdc_legacy", False)
    llcc_reference = getattr(args, "llcc_reference", False)
    adc5_events = getattr(args, "adc5_events", False)
    adc5_multi_events = getattr(args, "adc5_multi_events", False)
    adc5_28_events = getattr(args, "adc5_28_multi_events", False)
    require(sum(bool(x) for x in (pdc_legacy, llcc_reference, adc5_events, adc5_multi_events,
                                  adc5_28_events, tsens_reference, args.component_only)) <= 1,
            "explicit consumer profiles are exclusive")
    profile = TSENS_PROFILE if tsens_reference else ADC5_28_PROFILE if adc5_28_events else ADC5_MULTI_PROFILE if adc5_multi_events else ADC5_PROFILE if adc5_events else LLCC_PROFILE if llcc_reference else PDC_PROFILE if pdc_legacy else COMPONENT_PROFILE if args.component_only else PROFILE
    model = PROFILE_MODELS[profile]
    dts = TSENS_DTS if tsens_reference else ADC5_28_DTS if adc5_28_events else ADC5_MULTI_DTS if adc5_multi_events else ADC5_DTS if adc5_events else LLCC_DTS if llcc_reference else PDC_DTS if pdc_legacy else COMPONENT_DTS if args.component_only else DTS
    record = {"profile": profile, "build_completed": False, "guest_started": False,
              "kernel_rebuilt": False, "modules_rebuilt": False, "commands": []}
    if tsens_reference:
        record["tsens_reference_configuration"] = tsens_config
    def run(name, command, env=None):
        command = [str(x) for x in command]
        with (out / f"{name}.log").open("x") as log:
            result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        record["commands"].append({"name": name, "argv": command, "exit_code": result.returncode})
        require(result.returncode == 0, f"{name} failed; see {out / (name + '.log')}")
    try:
        compressed = (EVIDENCE / "round17-Image.xz").read_bytes()
        require(sha(compressed) == IMAGE_XZ_SHA, "Round 17 Image archive differs")
        image = lzma.decompress(compressed)
        require(sha(image) == IMAGE_SHA, "Round 17 Image differs")
        (out / "Image").write_bytes(image)
        compressed = (EVIDENCE / "round17-initramfs.cpio.gz").read_bytes()
        require(sha(compressed) == INITRD_SHA, "Round 17 initramfs differs")
        original = gzip.decompress(compressed)
        entries = {n: d for n, _, d in parse_newc(original)}
        with (EVIDENCE / "round17-modules.tsv").open() as stream:
            expected_modules = list(csv.DictReader(stream, delimiter="\t"))
        for row in expected_modules:
            raw = entries["lib/modules/" + row["filename"]]
            require(sha(raw) == row["sha256"] and len(raw) == int(row["bytes"]), "signed module byte mismatch")
        ktz = entries["lib/modules/tb371fc-ktz8866.ko"]
        require(sha(ktz) == KTZ_SHA and b"failed to enable shared HWEN gate" in ktz and
                b"devm_regulator_get_enable_optional" in ktz, "sealed KTZ module lacks the genuine supplier path")
        require(len(expected_modules) == 15, "unexpected sealed module cohort")
        run("compile-init", [args.cc, *args.cc_arg, *(["-DCONSUMER_PDC_LEGACY=1"] if profile in PDC_PROFILES else []),
                             *(["-DCONSUMER_LLCC_REFERENCE=1"] if profile in LLCC_PROFILES else []),
                             *(["-DCONSUMER_ADC5_EVENTS=1"] if adc5_events else []),
                             *(["-DCONSUMER_ADC5_MULTI_EVENTS=1"] if profile in ADC5_MULTI_PROFILES else []),
                             *(["-DCONSUMER_ADC5_28_INVENTORY=1"] if profile in ADC5_28_PROFILES else []),
                             *(["-DCONSUMER_TSENS_REFERENCE=1"] if tsens_reference else []),
                             *tsens_compile_definitions(tsens_config),
                             "-Os", "-std=c11", "-Wall", "-Wextra", "-Werror",
                             f'-DCONSUMER_PROFILE="{profile}"', f'-DCONSUMER_MODEL="{model}"',
                             "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-fno-pie",
                             "-nostdlib", "-static", "-no-pie", "-Wl,--build-id=none", "-Wl,-e,_start",
                             HERE / "mm8013_ktz_consumer_init.c", "-o", out / "init"])
        init = (out / "init").read_bytes()
        require(init[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", init, 18)[0] == 183,
                "init is not an AArch64 ELF")
        (out / "initramfs.cpio.gz").write_bytes(gzip.compress(replace_init(original, init), mtime=0))
        env = dict(os.environ, LINUX_SRC=str(args.linux_source.resolve()), DTC=str(args.dtc.resolve()),
                   OUTPUT_DTB=str(out / "round17-baseline.dtb"))
        run("baseline-dtb", ["bash", HERE / "round17-build-dtb.sh"], env)
        overlay = out / "overlay"
        overlay.mkdir()
        for path in (REPO / "mainline-port/arch/arm64/boot/dts/qcom").glob("sm8250-lenovo-tb371fc*.dts"):
            shutil.copyfile(path, overlay / path.name)
        normalize_overlay(overlay)
        source = args.linux_source.resolve()
        run("preprocess-dtb", [args.cpp, "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                               *tsens_compile_definitions(tsens_config),
                               "-I" + str(source / "scripts/dtc/include-prefixes"), "-I" + str(source / "include"),
                               "-I" + str(source / "arch/arm64/boot/dts/qcom"), "-I" + str(overlay),
                               overlay / dts, "-o", out / "consumer.dts.pp"])
        run("compile-dtb", [args.dtc, "-I", "dts", "-O", "dtb", "-o", out / "consumer.dtb", out / "consumer.dts.pp"])
        record["dt_contract"] = check_dtb(out / "consumer.dtb", out / "round17-baseline.dtb",
                                          expected_profile=profile)
        if tsens_reference:
            require(record["dt_contract"]["tsens_reference"]["configuration"] == tsens_config,
                    "built TSENS configuration differs from explicit caller inputs")
        record["inputs"] = {"round17_kernel": IMAGE_SHA, "round17_initramfs": INITRD_SHA,
                            "ktz_module": KTZ_SHA, "modules_preserved": len(expected_modules),
                            "init_source": identity(HERE / "mm8013_ktz_consumer_init.c"),
                            "dts_source": identity(overlay / dts)}
        record["artifacts"] = {name: identity(out / name) for name in
                               ("Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")}
        record["build_completed"] = True
    finally:
        (out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({"build_completed": True, "output": str(out), "guest_started": False}))


def expected_steps():
    rows = [("pid1", 1), ("uname", 0), ("kernel-release", 1), ("aarch64", 1),
            ("qemu-profile", 1), ("qemu-model", 1), ("mm-node-name", 1), ("mm-compatible", 1),
            ("ktz-module-open", 1), ("ktz-module-load", 0), ("ktz5-bound", 1), ("ktz11-bound", 1),
            ("i2c-open", 1), ("mm-driver-unbound", 0), ("mm-power-supply-absent", 0)]
    batid = [("mm-batid-command", 1), ("mm-batid-read", 2), ("mm-batid-unknown", 0)]
    rows += batid
    for reg in (0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x12, 0x14, 0x16, 0x18, 0x1e,
                0x2a, 0x2c, 0x30, 0x3c, 0x72, 0x74, 0x76, 0x78):
        rows += [("mm-unknown-register", reg), ("mm-unknown-nack", -6)]
    rows += [("mm-invalid-control", -6)] + batid
    rows += [("mm-charge-latch-write", 1), ("mm-charge-latch-read", 2), ("mm-charge-latch-value", 0x1162),
             ("ktz-max", 2047), ("ktz-initial-brightness", 1200)]
    def readback(value):
        one = []
        for v in (value & 7, value >> 3, 0x7f if value else 0):
            one += [("ktz-register-read", 2), ("ktz-register-value", v)]
        return one * 2
    rows += readback(1200)
    for value in (0, 1, 512, 1027, 2047, 128):
        rows += [("ktz-request", value), ("ktz-sysfs-write", len(str(value))), ("ktz-sysfs-read", value)]
        rows += readback(value)
    rows += [("ktz-invalid-brightness", -22), ("ktz-invalid-unchanged", 128)] + readback(128)
    return rows + [("mm-still-unknown", -6)] + batid + [("complete", 0)]


def guest_marker_error(text, record_index, line, tail):
    """Locate the first malformed marker without disclosing its text.

    Line/tail identities cover the parser's UTF-8 segments without terminators.
    The physical line is LF-based even when splitlines also sees other separators.
    Compact bytes:digest pairs fit the existing 240-character failure summary
    for the retained serial's 64 MiB limit.
    """
    physical_line, selected = 1, 0
    for source_line in text.splitlines(keepends=True):
        if MARKER in source_line:
            if selected == record_index:
                break
            selected += 1
        physical_line += source_line.count("\n")
    raw_line, raw_tail = line.encode("utf-8"), tail.encode("utf-8")
    return ("malformed or failing guest marker; "
            f"physical_line={physical_line} record_index={record_index} "
            f"line={len(raw_line)}:{sha(raw_line)} tail={len(raw_tail)}:{sha(raw_tail)}")


def validate_log(text):
    rows = []
    for line in text.splitlines():
        if MARKER not in line:
            continue
        tail = line.split(MARKER, 1)[1]
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)", tail)
        if match is None:
            raise ValueError(guest_marker_error(text, len(rows), line, tail))
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), f"guest failed at {name}: {actual} != {expected}")
        rows.append((name, int(actual)))
    require(rows == expected_steps(), "missing, reordered, duplicated or incorrect guest observations")
    require(not re.search(r"Kernel panic|Oops:|BUG:|Internal error:", text), "kernel fault present")
    return {"guest_checks_completed": True, "checks": len(rows),
            "observations": sum(name not in METADATA_STEPS for name, _ in rows),
            "metadata_request_checks": sum(name in METADATA_STEPS for name, _ in rows),
            "mm8013_samples_injected": False,
            "mm8013_power_supply_bound": False, "physical_hardware_tested": False,
            "gpio54_settle_time_measured": False, "pdc_ram_shim_retained": True,
            "reset_or_suspend_verified": False, "panel_optical_output_verified": False}


def validate_run_log(text):
    """Only a real boot banner plus the complete marker stream is a run pass."""
    require(BOOT_BANNER in text, "Linux boot banner not observed; marker-only logs are parser fixtures")
    return validate_log(text)


def pdc_expected_steps():
    return [("pdc-driver-link", 1), ("pdc-of-node", 1),
            ("spmi-driver-link", 1), ("spmi-of-node", 1), ("complete", 0)]


def validate_pdc_log(text):
    rows = []
    for line in text.splitlines():
        if PDC_MARKER not in line:
            continue
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)",
                             line.split(PDC_MARKER, 1)[1])
        require(match is not None, "malformed or failing PDC guest marker")
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), "PDC guest observation failed: " + name)
        rows.append((name, int(actual)))
    require(rows == pdc_expected_steps(), "missing, duplicated or reordered PDC observations")
    return {"pdc_link_checks": 4, "pdc_metadata_checks": 1, "pdc_checks": len(rows),
            "pdc_links_observed": True, "pdc_irq_delivery_verified": False,
            "physical_pdc_wake_verified": False}


def read_pdc_trace(path):
    """Read one immutable bounded snapshot; domain validators share these bytes."""
    return read_observation_snapshot(path, PDC_TRACE_MAX_BYTES, "PDC trace")


def observation_identity(raw, maximum):
    require(type(raw) is bytes, "observation snapshot must be immutable bytes")
    return {"sha256": sha(raw), "bytes": len(raw),
            "line_count": raw.count(b"\n") + int(bool(raw) and not raw.endswith(b"\n")),
            "ends_with_newline": raw.endswith(b"\n"), "max_bytes": maximum}


def read_observation_snapshot(path, maximum, label):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode), label + " must be a regular file")
        require(0 <= before.st_size <= maximum, label + " exceeds the file budget")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    require(all(getattr(before, name) == getattr(after, name) for name in fields) and len(raw) == after.st_size,
            label + " changed while its snapshot was read")
    require(len(raw) <= maximum, label + " exceeds the file budget")
    return raw, observation_identity(raw, maximum)


def verify_retained_observation(path, snapshot, maximum, label):
    """A second read can only reject change, never replace qualified bytes."""
    current, _ = read_observation_snapshot(path, maximum, label)
    require(current == snapshot, label + " retained artifact changed after snapshot validation")


def qualified_trace_snapshot(path, file_limit=None, snapshot=None):
    raw = read_pdc_trace(path)[0] if snapshot is None else snapshot
    require(type(raw) is bytes, "trace snapshot must be immutable bytes")
    limit = PDC_TRACE_MAX_BYTES if file_limit is None else min(PDC_TRACE_MAX_BYTES, file_limit)
    require(0 < len(raw) < limit and raw.endswith(b"\n"), "trace missing, truncated or size-limited")
    lines = raw.decode("utf-8", errors="strict").splitlines()
    shutdown = [line for line in lines if "qemu_system_shutdown_request" in line]
    require(shutdown == ["qemu_system_shutdown_request reason=6"] and
            lines[-1] == "qemu_system_shutdown_request reason=6",
            "trace requires one terminal guest-shutdown record; no post-shutdown guest events are accepted")
    return raw, observation_identity(raw, PDC_TRACE_MAX_BYTES), limit


def validate_pdc_trace(path, file_limit=None, *, snapshot=None):
    """Verify the current model/6.12 legacy access contract, not silicon wake.

    Trace writes precede the callback's return; this result is accepted only
    together with the same successful guest's links, boot and 184 checks.
    """
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    events, shutdown_lines = [], []
    pattern = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                         r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) "
                         r"name 'qcom-pdc-registers'")
    for number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "PDC trace line exceeds the bounded format")
        require("qcom-pdc:" not in line, "PDC model reported an unsupported access")
        require("name 'qcom-pdc-spi-config'" not in line,
                "SPI-type window access is outside this mainline consumer contract")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6",
                    "PDC trace must end in a guest-shutdown request")
            shutdown_lines.append(number)
        if "name 'qcom-pdc-registers'" not in line:
            continue
        match = pattern.fullmatch(line)
        require(match is not None, "unrecognized PDC trace event format")
        op, cpu, address, value, size = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        require(0 <= cpu < 8 and size == 4 and value <= 0xffffffff,
                "PDC evidence must be aligned DWORD accesses from a guest CPU")
        require(address % 4 == 0, "unaligned PDC trace access")
        events.append((op, cpu, address, value, number))
        require(len(events) <= 4096, "PDC trace event budget exceeded")
    require(len(events) >= 277, "PDC initialization trace is incomplete")
    require(events[0][0] == "read" and events[0][2:4] == (0x0b221000, PDC_REFERENCE_VERSION),
            "PDC reference VERSION read is absent or incorrect")
    # Fresh legacy-model reset clears banks. Mainline disables each mapped pin.
    for pin in range(138):
        read, write = events[1 + pin * 2:3 + pin * 2]
        address = 0x0b220010 + (pin // 32) * 4
        require(read[0] == "read" and write[0] == "write" and read[1] == write[1] and
                read[2:4] == write[2:4] == (address, 0),
                "PDC initial legacy-bank disable sequence differs at pin " + str(pin))
    reads, type_line, enable_line = {}, None, None
    for op, cpu, address, value, line in events[277:]:
        offset = address - 0x0b220000
        if offset == 0x1000:
            require(op == "read" and value == PDC_REFERENCE_VERSION, "unexpected PDC VERSION access")
        elif 0x10 <= offset <= 0x20:
            require(offset != 0x20 or not value & ~0x3ff, "out-of-range PDC enable bits")
        elif 0x110 <= offset <= 0x334:
            require(value in (0, 2, 4, 6, 7), "unsupported PDC trigger encoding")
        else:
            raise ValueError("unexpected PDC register offset in trace")
        if op == "read":
            reads[(cpu, address)] = value
            continue
        previous = reads.pop((cpu, address), None)
        require(previous is not None, "PDC write lacks its guest read/modify/write observation")
        if address == 0x0b220114 and value == ((previous & ~7) | 4):
            type_line = line
        if (address == 0x0b220010 and type_line is not None and
                not previous & 2 and value == (previous | 2)):
            enable_line = line
    require(type_line is not None and enable_line is not None,
            "SPMI PDC pin1 type/enable transition was not observed")
    require(len(shutdown_lines) == 1 and shutdown_lines[0] > events[-1][4],
            "PDC trace lacks a unique guest-shutdown tail after its final PDC access")
    return {"trace": trace_identity, "pdc_mmio_events": len(events),
            "guest_shutdown_trace_line": shutdown_lines[0], "trace_file_limit_bytes": limit,
            "pdc_initial_disable_pins": 138, "pdc_reference_version": PDC_REFERENCE_VERSION,
            "pdc_version_observed_on_physical_device": False,
            "spmi_pin1_type_line": type_line, "spmi_pin1_enable_line": enable_line,
            "pdc_model_initialization_observed": True, "spmi_pdc_configuration_observed": True,
            "pdc_spi_type_window_consumed": False, "pdc_irq_delivery_verified": False}


def llcc_expected_steps():
    return [("llcc-driver-link", 1), ("llcc-of-node", 1),
            ("edac-child-parent", 1), ("edac-child-modalias", 1), ("complete", 0)]


def validate_llcc_log(text):
    rows = []
    for line in text.splitlines():
        if LLCC_MARKER not in line:
            continue
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)",
                             line.split(LLCC_MARKER, 1)[1])
        require(match is not None, "malformed or failing LLCC guest marker")
        name, actual, expected = match.groups()
        require(int(actual) == int(expected), "LLCC guest observation failed: " + name)
        rows.append((name, int(actual)))
    require(rows == llcc_expected_steps(), "missing, duplicated or reordered LLCC observations")
    return {"llcc_metadata_observations": 4, "llcc_completion_markers": 1, "llcc_checks": len(rows),
            "llcc_parent_and_child_metadata_observed": True, "llcc_edac_driver_bound": False}


def llcc_expected_rows():
    rows = []
    for sid, capacity, priority, fixed, bonus, reserved, mode, retain, activate, wrsc in LLCC_MAINLINE_ROWS:
        # _qcom_llcc_cfg_program(): explicit four-bank reference geometry.
        attr1 = mode | fixed << 3 | priority << 4 | ((capacity * 1024 // 4) >> 6) << 16
        attr0 = (reserved & 0xffff) | bonus << 16
        rows.append({"sid": sid, "attr1": attr1, "attr0": attr0,
                     "retain": retain, "activate": activate, "source_write_scid": wrsc})
    return rows


def llcc_trace_leaf(address):
    """Match a physical address to the existing model's contiguous-word leaf.

    Geometry follows the sparse model descriptors; programming values above
    come independently from the fixed mainline table. A multiword leaf's name
    contains its first word, not necessarily the current access's offset.
    """
    if 0x09600000 <= address < 0x09650000:
        domain, offset, broadcast = "broadcast", address - 0x09600000, True
    elif 0x09200000 <= address < 0x093d0000:
        bank, offset = divmod(address - 0x09200000, 0x80000)
        domain, broadcast = "bank" + str(bank), False
    else:
        return None
    sids = [row[0] for row in LLCC_MAINLINE_ROWS]
    words = {sid * 0x1000 + word for sid in sids for word in (0, 4)}
    words.update(0x21000 + sid * 8 + word for sid in sids for word in (0, 4))
    words.update((0x21f00, 0x21f04, 0x21f20, 0x3000c))
    words.update((0x30000,) if broadcast else (0x20480, 0x41000))
    require(offset % 4 == 0 and offset in words, "LLCC access is outside the sparse register leaves")
    first = offset
    while first - 4 in words:
        first -= 4
    return "qcom-sm8250-llcc." + domain + f".{first:05x}"


def validate_llcc_trace(path, file_limit=None, *, snapshot=None):
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    pattern = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                         r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    events, shutdown = [], []
    for line_number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "LLCC trace line exceeds the bounded format")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6", "LLCC trace has non-guest shutdown")
            shutdown.append(line_number)
        match = pattern.fullmatch(line)
        if match is None:
            require("qcom-sm8250-llcc" not in line, "LLCC model error or unrecognized trace event")
            continue
        op, cpu, address, value, size, name = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        leaf = llcc_trace_leaf(address)
        if leaf is None and "qcom-sm8250-llcc" not in name:
            continue
        require(leaf is not None and name == leaf, "LLCC trace leaf name/address mismatch")
        require(0 <= cpu < 8 and size == 4 and value <= 0xffffffff,
                "LLCC evidence must be guest CPU DWORD accesses")
        events.append((op, cpu, address, value, line_number))
        require(len(events) <= 4096, "LLCC trace event budget exceeded")

    cursor = 0
    def expect(op, address, value):
        nonlocal cursor
        require(cursor < len(events), "LLCC initialization trace is incomplete")
        event = events[cursor]
        require((event[0], event[2], event[3]) == (op, address, value),
                f"LLCC source sequence differs at event {cursor}: expected {op} {address:#x}={value:#x}")
        cursor += 1
        return event

    expect("read", 0x0923000c, 0x40000000)
    expect("read", 0x09630000, 0)
    pcb, activations = 0, []
    rows = llcc_expected_rows()
    for row in rows:
        sid = row["sid"]
        expect("write", 0x09621004 + sid * 8, row["attr1"])
        expect("write", 0x09621000 + sid * 8, row["attr0"])
        # These are regmap_update_bits operations, not unconditional writes.
        expect("read", 0x09621f00, 0)
        expect("read", 0x09621f04, pcb)
        next_pcb = (pcb & ~(1 << sid)) | (row["retain"] << sid)
        if next_pcb != pcb:
            expect("write", 0x09621f04, next_pcb)
        pcb = next_pcb
        if row["activate"]:
            trigger = expect("write", 0x09600000 + sid * 0x1000, 3)
            expect("write", 0x09600000 + sid * 0x1000, 2)
            count = 0
            while True:
                require(cursor < len(events), "LLCC activation status is absent")
                event = events[cursor]
                require(event[0] == "read" and event[2] == 0x09600004 + sid * 0x1000 and
                        event[3] in (1, 2), "LLCC STATUS must be inactive 2 or actual active 1; zero is not success")
                cursor += 1
                count += 1
                if event[3] == 1:
                    activations.append({"sid": sid, "trigger_line": trigger[4], "active_line": event[4],
                                        "status_reads": count, "final_observed_status": 1})
                    break
    # Consume the entire LLCC stream, including after all three initial activations.
    # Later deactivation/configuration/status accesses cannot be silently ignored.
    require(cursor == len(events), "extra LLCC access after the complete initialization sequence")
    require(len(shutdown) == 1 and shutdown[0] > events[-1][4],
            "LLCC trace lacks a unique guest-shutdown tail after its final access")
    return {"trace": trace_identity, "trace_file_limit_bytes": limit, "llcc_mmio_events": len(events),
            "mainline_source_sha256": LLCC_SOURCE_SHA, "configured_sids": [r["sid"] for r in rows],
            "activations": activations, "final_programmed_cad": 0, "final_programmed_pcb": pcb,
            "wrsc_access_observed": False, "reference_bank_count": 4, "reference_hw_info": 0,
            "hardware_version_known": False, "physical_bank_count_measured": False,
            "later_llcc_mmio_events": 0, "shutdown_state_readback_performed": False,
            "guest_shutdown_trace_line": shutdown[0], "last_llcc_access_line": events[-1][4],
            "cache_data_or_coherency_verified": False, "edac_irq_or_perf_verified": False}


def adc5_expected_steps():
    return [("iio-identity", 1), ("reference-attributes", 1), ("irq-identity", 1),
            ("baseline-quiet", 1), ("ref0-value", 0), ("ref0-irq-delta", 1),
            ("ref1-value", 1250021), ("ref1-irq-delta", 1), ("final-quiet", 1), ("complete", 0)]


def validate_adc5_log(text):
    """Validate bounded observations, not a marker-only claim of an IRQ path."""
    lines = [line.split(ADC5_MARKER, 1)[1] for line in text.splitlines() if ADC5_MARKER in line]
    require(len(lines) <= 512, "ADC5 serial observation budget exceeded")
    metadata, checks, snapshots, begins, values, positions = {}, [], [], [], [], {}
    cursor = 0
    while cursor < len(lines):
        line = lines[cursor]
        require(len(line) <= 1024, "ADC5 serial line exceeds its bounded format")
        position = cursor
        cursor += 1
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)", line)
        if match:
            name, actual, expected = match.groups()
            require(int(actual) == int(expected), "ADC5 guest observation failed: " + name)
            checks.append((name, int(actual)))
            positions["check:" + name] = position
            continue
        match = re.fullmatch(r"record=metadata key=([a-z0-9-]+) value=([\x21-\x7e]+)", line)
        if match:
            key, value = match.groups()
            require(key not in metadata, "duplicate ADC5 metadata")
            metadata[key] = value
            positions["metadata:" + key] = position
            continue
        match = re.fullmatch(r"record=conversion-begin seq=([01]) channel=([01]) mono_ns=(\d+)", line)
        if match:
            seq, channel, when = map(int, match.groups())
            begins.append({"sequence": seq, "channel": channel, "mono_ns": when, "position": position})
            continue
        match = re.fullmatch(r"record=value seq=([01]) channel=([01]) mono_ns=(\d+) bytes=(\d+) text_hex=([0-9a-f]+)", line)
        if match:
            seq, channel, when, count, hexadecimal = match.groups()
            count = int(count)
            require(0 < count <= 64 and len(hexadecimal) == count * 2, "ADC5 result byte receipt differs")
            values.append({"sequence": int(seq), "channel": int(channel), "mono_ns": int(when),
                           "bytes": count, "text_hex": hexadecimal, "position": position})
            continue
        match = re.fullmatch(r"record=irq phase=(baseline|baseline-quiet|ref0-after|ref1-after|final-quiet) "
                             r"sample=(\d+) start_ns=(\d+) end_ns=(\d+) virq=(\d+) hwirq=(\d+) "
                             r"sid=(\d+) periph=(\d+) irq=(\d+) apid=(\d+) cpus=(\d+) total=(\d+)", line)
        require(match is not None, "malformed or failing ADC5 guest record")
        phase = match.group(1)
        sample, start, end, virq, hwirq, sid, peripheral, irq, apid, cpus, total = map(int, match.groups()[1:])
        require(1 <= cpus <= 8 and 0 < virq <= 0x7fffffff and 0 <= start <= end <= 0x7fffffffffffffff,
                "ADC5 IRQ snapshot bounds differ")
        require(hwirq == ADC5_HWIRQ and (sid, peripheral, irq, apid) == (0, 0x31, 0, 18) and
                0 <= total <= 0x7fffffffffffffff, "ADC5 dynamic hwirq does not match the reference endpoint")
        counts = {}
        for _ in range(cpus):
            require(cursor < len(lines), "ADC5 IRQ CPU vector is incomplete")
            match = re.fullmatch(r"record=irq-cpu phase=([a-z0-9-]+) sample=(\d+) cpu=(\d+) count=(\d+)", lines[cursor])
            require(match is not None, "ADC5 IRQ CPU vector has a non-CPU record")
            got_phase, got_sample, cpu, count = match.groups()
            cpu, count = int(cpu), int(count)
            require(got_phase == phase and int(got_sample) == sample and 0 <= cpu < 8 and
                    cpu not in counts and 0 <= count <= 0xffffffff, "ADC5 IRQ CPU row differs or overflows")
            counts[cpu] = count
            cursor += 1
        require(list(counts) == sorted(counts) and sum(counts.values()) == total, "ADC5 IRQ CPU sum/order differs")
        snapshots.append({"phase": phase, "sample": sample, "start_ns": start, "end_ns": end,
                          "virq": virq, "hwirq": hwirq, "sid": sid, "peripheral": peripheral,
                          "irq_bit": irq, "reference_apid": apid, "cpu_counts": counts,
                          "total": total, "position": position})
    require(checks == adc5_expected_steps(), "ADC5 checks missing, duplicated or reordered")
    keys = {"iio-device", "iio-name", "iio-link", "iio-of-node", "parent-driver", "parent-of-node",
            "ref0-attribute", "ref1-attribute", "ref0-label", "ref1-label"}
    require(set(metadata) == keys, "ADC5 identity metadata incomplete or extended unexpectedly")
    require(re.fullmatch(r"iio:device\d+", metadata["iio-device"]) is not None and
            len(metadata["iio-device"]) <= 32 and len(metadata["iio-name"]) <= 128,
            "ADC5 IIO device/name metadata is invalid")
    def guest_link(directory, target):
        return posixpath.normpath(posixpath.join(directory, target))
    device_path = guest_link("/sys/bus/iio/devices", metadata["iio-link"])
    require(device_path.startswith("/sys/devices/") and posixpath.basename(device_path) == metadata["iio-device"],
            "ADC5 actual IIO link does not select its recorded device")
    parent = posixpath.dirname(device_path)
    node_path = "/sys/firmware/devicetree/base" + ADC5_NODE
    require(guest_link(device_path, metadata["iio-of-node"]) == node_path and
            guest_link(parent, metadata["parent-of-node"]) == node_path and
            guest_link(parent, metadata["parent-driver"]) == "/sys/bus/platform/drivers/qcom-spmi-adc5",
            "ADC5 IIO node/parent/driver links do not identify the intended endpoint")
    require(metadata["ref0-attribute"] == "in_voltage_ref_gnd_input" and
            metadata["ref1-attribute"] == "in_voltage_vref_1p25_input" and
            metadata["ref0-label"] == "ref_gnd" and metadata["ref1-label"] == "vref_1p25",
            "ADC5 discovered attributes/labels differ")
    expected_snapshots = ([("baseline", 0)] + [("baseline-quiet", n) for n in range(1, 11)] +
                          [("ref0-after", 0), ("ref1-after", 0)] + [("final-quiet", n) for n in range(1, 11)])
    require([(item["phase"], item["sample"]) for item in snapshots] == expected_snapshots,
            "ADC5 IRQ snapshot sequence missing, duplicated or reordered")
    first = snapshots[0]
    cpus = list(first["cpu_counts"])
    for previous, current in zip(snapshots, snapshots[1:]):
        require(current["virq"] == first["virq"] and list(current["cpu_counts"]) == cpus and
                current["start_ns"] >= previous["end_ns"] and
                all(current["cpu_counts"][cpu] >= previous["cpu_counts"][cpu] for cpu in cpus),
                "ADC5 IRQ identity/CPU set changed, time reversed or a CPU counter rolled back")
    require(all(item["cpu_counts"] == first["cpu_counts"] for item in snapshots[1:11]),
            "ADC5 IRQ changed during baseline quiet observations")
    require(all(item["cpu_counts"] == snapshots[12]["cpu_counts"] for item in snapshots[13:]),
            "ADC5 IRQ changed during final quiet observations")
    require(snapshots[10]["end_ns"] - first["end_ns"] >= 100000000 and
            snapshots[-1]["end_ns"] - snapshots[12]["end_ns"] >= 100000000,
            "ADC5 quiet observations do not span the bounded 100ms intervals")
    require(all(snapshots[index]["start_ns"] - snapshots[index - 1]["end_ns"] >= 10000000
                for index in (*range(1, 11), *range(13, 23))),
            "ADC5 quiet snapshots must each follow at least 10ms")
    require([(x["sequence"], x["channel"]) for x in begins] == [(0, 0), (1, 1)] and
            [(x["sequence"], x["channel"]) for x in values] == [(0, 0), (1, 1)],
            "ADC5 two conversion boundaries missing, repeated or reordered")
    conversions = []
    for sequence, expected_raw in enumerate((b"0\n", b"1250021\n")):
        begin, value = begins[sequence], values[sequence]
        before, after = snapshots[10 + sequence], snapshots[11 + sequence]
        require(0 <= begin["mono_ns"] <= value["mono_ns"] <= 0x7fffffffffffffff and
                before["end_ns"] <= begin["mono_ns"] and value["mono_ns"] <= after["start_ns"] and
                before["position"] < begin["position"] < value["position"] < after["position"],
                "ADC5 conversion and IRQ snapshot boundaries overlap or reorder")
        require(bytes.fromhex(value["text_hex"]) == expected_raw and value["bytes"] == len(expected_raw),
                "ADC5 processed reference bytes differ")
        delta = {str(cpu): after["cpu_counts"][cpu] - before["cpu_counts"][cpu] for cpu in cpus}
        require(after["total"] - before["total"] == 1 and sum(delta.values()) == 1,
                "each ADC5 conversion must independently increase its IRQ count by exactly one")
        require(value["position"] < positions[f"check:ref{sequence}-value"] < after["position"] <
                positions[f"check:ref{sequence}-irq-delta"], "ADC5 per-conversion checks are misplaced")
        conversions.append({"sequence": sequence, "channel": sequence, "value": int(expected_raw),
                            "processed_bytes_hex": value["text_hex"], "begin_ns": begin["mono_ns"],
                            "read_return_ns": value["mono_ns"], "irq_delta": 1, "irq_delta_by_cpu": delta})
    require(max(positions["metadata:" + key] for key in keys) < first["position"] and
            positions["check:reference-attributes"] < first["position"] < positions["check:irq-identity"] <
            snapshots[1]["position"] and
            snapshots[10]["position"] < positions["check:baseline-quiet"] < begins[0]["position"] and
            positions["check:ref0-irq-delta"] < begins[1]["position"] and
            positions["check:ref1-irq-delta"] < snapshots[13]["position"] and
            snapshots[-1]["position"] < positions["check:final-quiet"] < positions["check:complete"],
            "ADC5 metadata/quiet/completion ordering differs")
    for item in snapshots:
        item.pop("position")
    return {"metadata": metadata, "iio_device_path": device_path, "parent_device_path": parent,
            "of_node": ADC5_NODE, "driver": "qcom-spmi-adc5", "irq_chip": "pmic_arb", "irq_action": "pm-adc5",
            "linux_virq": first["virq"], "hwirq": ADC5_HWIRQ, "reference_apid": 18, "cpu_ids": cpus,
            "checks": len(checks), "irq_snapshots": snapshots, "conversions": conversions,
            "quiet_snapshot_count_each": 10, "quiet_minimum_interval_ns": 100000000,
            "spmi_irq_delivery_requires_same_run_trace": True,
            "physical_samples_obtained": False, "permanent_quiescence_proven": False}


def validate_adc5_trace(path, serial, file_limit=None, *, snapshot=None):
    """Consume the actual SPMI/CPU-interface trace for two IIO requests.

    The APID/data/delay are explicit model reference assumptions. Generic MMIO
    and GIC EOI/DIR writes trace before validation; this is only one part of the
    successful same-run guest, child-counter, ACK/data and no-fault conjunction.
    """
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    mmio = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                      r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    gic = re.compile(r"(gicv3_icc_ctlr_write|gicv3_icc_iar1_read|gicv3_icc_eoir_write|gicv3_icc_dir_write) "
                     r"GICv3 (ICC_CTLR|ICC_IAR1|ICC_EOIR[01]|ICC_DIR) (read|write) "
                     r"cpu 0x([0-9a-f]+) value 0x([0-9a-f]+)")
    windows = ((0x0c440000, 0x1100, "core"), (0x0c600000, 0x2000000, "chnls"),
               (0x0e600000, 0x100000, "obsrvr"), (0x0e700000, 0xa0000, "intr"),
               (0x0c40a000, 0x26000, "cnfg"))
    pending = {"chnls": None, "obsrvr": None}
    wdata, staged = [0, 0], {}
    transactions, irq_events, cycles, shutdown = [], [], [], []
    modes, active = {}, {}
    map_lines, owner_lines, access_lines = [], [], []
    target_events, unrelated_spmi_events, last_relevant = 0, 0, 0
    for line_number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "ADC5 trace line exceeds the bounded format")
        require(not any(x in line for x in ("qcom-spmi-adc5:", "qcom-spmi-pmic-arb:",
                                           "isn't active", "icc_dir_write:", "icc_eoir_write:")),
                "ADC5/SPMI/GIC reported a model error")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6", "ADC5 trace has non-guest shutdown")
            shutdown.append(line_number)
        if any(name in line for name in ADC5_GIC_TRACE):
            match = gic.fullmatch(line)
            require(match is not None, "unrecognized GIC event format")
            name, register, direction, affinity, value = match.groups()
            affinity, value = int(affinity, 16), int(value, 16)
            # Fixed board arch_id is i << 8, not the generic MMIO cpu index.
            require(affinity & 0xff == 0 and 0 <= affinity >> 8 < 8,
                    "GIC affinity is outside this board's CPU map")
            cpu = affinity >> 8
            expected = {"gicv3_icc_ctlr_write": ("ICC_CTLR", "write"),
                        "gicv3_icc_iar1_read": ("ICC_IAR1", "read"),
                        "gicv3_icc_dir_write": ("ICC_DIR", "write")}
            if name in expected:
                require((register, direction) == expected[name], "GIC event name/payload mismatch")
            else:
                require(register in ("ICC_EOIR0", "ICC_EOIR1") and direction == "write",
                        "GIC EOI payload mismatch")
            last_relevant = line_number
            if name == "gicv3_icc_ctlr_write":
                mode = (value >> 1) & 1
                require(cpu not in active or active[cpu]["mode"] == mode,
                        "GIC EOI mode changed during a target interrupt")
                modes[cpu] = mode
                continue
            if value != 513:
                continue
            if name == "gicv3_icc_iar1_read":
                require(cpu in modes and cpu not in active, "GIC513 lacks mode or repeats before completion")
                cycle = {"id": len(cycles), "cpu": cpu, "affinity": affinity, "mode": modes[cpu],
                         "iar_line": line_number, "eoir_line": None, "dir_line": None, "end_line": None}
                cycles.append(cycle)
                active[cpu] = cycle
                require(len(cycles) <= 4096, "GIC513 event budget exceeded")
            else:
                require(cpu in active, "GIC513 completion has no matching IAR on this CPU")
                cycle = active[cpu]
                if name == "gicv3_icc_eoir_write":
                    require(register == "ICC_EOIR1" and cycle["eoir_line"] is None,
                            "GIC513 has duplicate or wrong-group EOI")
                    cycle["eoir_line"] = line_number
                    if cycle["mode"] == 0:
                        cycle["end_line"] = line_number
                        del active[cpu]
                else:
                    require(cycle["mode"] == 1 and cycle["eoir_line"] is not None and cycle["dir_line"] is None,
                            "GIC513 DIR does not complete a split EOI")
                    cycle["dir_line"] = cycle["end_line"] = line_number
                    del active[cpu]
            continue
        match = mmio.fullmatch(line)
        if match is None:
            require("qcom-spmi-pmic-arb/" not in line, "unrecognized SPMI trace format")
            continue
        op, cpu, address, value, size, name = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        window = next(((base, label) for base, length, label in windows if base <= address < base + length), None)
        if window is None and not name.startswith("qcom-spmi-pmic-arb/"):
            continue
        require(window is not None and name == "qcom-spmi-pmic-arb/" + window[1],
                "SPMI trace name/address mismatch")
        require(0 <= cpu < 8 and size == 4 and address % 4 == 0 and value <= 0xffffffff,
                "SPMI evidence must be aligned guest CPU DWORD accesses")
        base, label = window
        offset = address - base
        last_relevant = line_number
        cycle_id = active[cpu]["id"] if cpu in active else None
        if address == 0x0c440948:
            require(op == "read" and value == 0x01003100, "ADC5 reference APID18 map word differs")
            map_lines.append(line_number)
        elif address == 0x0c40a748:
            require(op == "read" and value == 0, "ADC5 reference APID18 owner differs")
            owner_lines.append(line_number)
        elif label == "intr" and offset == 0:
            require(op == "read", "SPMI aggregate is read-only")
            if value & (1 << 18):
                require(cycle_id is not None, "ADC5 aggregate pending has no GIC513 context")
                irq_events.append({"kind": "aggregate", "cpu": cpu, "value": value,
                                   "line": line_number, "cycle": cycle_id})
        target = False
        if label == "chnls":
            apid, reg = divmod(offset, 0x10000)
            target = apid == 18
        elif label == "obsrvr":
            ee, local = divmod(offset, 0x10000)
            apid, reg = divmod(local, 0x80)
            target = apid == 18
            require(not target or ee == 0, "target ADC5 observer uses another execution environment")
        if not target:
            unrelated_spmi_events += 1
            continue
        target_events += 1
        require(target_events <= 100000, "ADC5 target MMIO budget exceeded")
        if label == "chnls" and reg in (0x100, 0x104, 0x108):
            if reg == 0x100:
                require(value == 1, "ADC5 access enable differs")
                if op == "write":
                    access_lines.append(line_number)
                else:
                    irq_events.append({"kind": "access", "cpu": cpu, "value": value,
                                       "line": line_number, "cycle": cycle_id})
            elif reg == 0x104:
                require(op == "read" and value in (0, 1), "ADC5 APID IRQ status differs")
                irq_events.append({"kind": "pending", "cpu": cpu, "value": value,
                                   "line": line_number, "cycle": cycle_id})
            else:
                require(op == "write" and value == 1, "ADC5 arbiter ACK differs")
                irq_events.append({"kind": "clear", "cpu": cpu, "value": value,
                                   "line": line_number, "cycle": cycle_id})
            continue
        state = pending[label]
        if op == "write" and label == "chnls" and reg in (0x10, 0x14):
            require(state is None, "ADC5 WDATA changed during an unfinished transaction")
            index = (reg - 0x10) // 4
            wdata[index] = value
            staged[index] = (cpu, line_number)
        elif op == "write" and reg == 0:
            require(state is None and not value & ~0xf8000ff7, "overlapping or invalid ADC5 command")
            opcode, register, length = value >> 27, (value >> 4) & 0xff, (value & 7) + 1
            require(opcode == (1 if label == "obsrvr" else 0) and register + length <= 256,
                    "ADC5 command direction or length differs")
            state = {"write": label == "chnls", "offset": register, "length": length,
                     "command": value, "cpu": cpu, "command_line": line_number,
                     "status_line": None, "end_line": None, "busy_reads": 0,
                     "data": [], "data_lines": [], "cycle": cycle_id}
            if label == "chnls":
                words = (length + 3) // 4
                require(all(i in staged and staged[i][0] == cpu for i in range(words)),
                        "ADC5 write lacks same-CPU WDATA for its full payload")
                state["data"] = list(struct.pack("<2I", *wdata)[:length])
                staged.clear()
            pending[label] = state
        elif op == "read" and reg == 8:
            require(state is not None and state["cpu"] == cpu and state["status_line"] is None,
                    "ADC5 STATUS read lacks its unfinished same-CPU command")
            require(value in (0, 1), "ADC5 SPMI command failed, was denied or was dropped")
            if value == 0:
                state["busy_reads"] += 1
                require(state["busy_reads"] <= 4096, "ADC5 command busy-poll budget exceeded")
            else:
                state["status_line"] = line_number
                if state["write"]:
                    state["end_line"] = line_number
                    transactions.append(state)
                    pending[label] = None
        elif op == "read" and label == "obsrvr" and reg in (0x18, 0x1c):
            require(state is not None and state["cpu"] == cpu and state["status_line"] is not None,
                    "ADC5 RDATA read precedes successful command completion")
            index = len(state["data_lines"])
            require(reg == 0x18 + 4 * index and index < (state["length"] + 3) // 4,
                    "ADC5 RDATA words duplicated, missing or reordered")
            state["data"].extend(struct.pack("<I", value))
            state["data_lines"].append(line_number)
            if len(state["data_lines"]) == (state["length"] + 3) // 4:
                require(not any(state["data"][state["length"]:]), "ADC5 observer published extra bytes")
                state["data"] = state["data"][:state["length"]]
                state["end_line"] = line_number
                transactions.append(state)
                pending[label] = None
        else:
            raise ValueError("ADC5 target channel access is outside the mainline transaction contract")
    require(not active and all(value is None for value in pending.values()) and not staged,
            "ADC5/GIC trace ends with an unfinished transaction or interrupt")
    require(map_lines and owner_lines and access_lines, "ADC5 reference map/owner/access observations are incomplete")
    require(len(shutdown) == 1 and shutdown[0] > last_relevant,
            "ADC5 trace lacks unique shutdown after its final relevant event")
    require(len(transactions) <= 8192, "ADC5 transaction budget exceeded")
    transactions.sort(key=lambda item: item["command_line"])
    require(all(a["end_line"] < b["command_line"] for a, b in zip(transactions, transactions[1:])),
            "ADC5 transactions overlap despite the mainline arbiter lock")

    allowed_reads = {(0, 2), (0x11, 3), (0x15, 1), (0x42, 6), (0x50, 1), (0x51, 1), (8, 1), (0x10, 1)}
    allowed_writes = {(0x11, 3), (0x16, 1), (0x14, 1), (0x14, 2), (0x42, 6)}
    current, config_read, conversions = None, None, []
    for transaction in transactions:
        write, offset, length = transaction["write"], transaction["offset"], transaction["length"]
        data = transaction["data"]
        require((offset, length) in (allowed_writes if write else allowed_reads),
                "ADC5 peripheral transaction is outside the fixed mainline access contract")
        if offset == 0x42 and not write:
            require(current is None and config_read is None, "overlapping ADC5 configure reads")
            config_read = transaction
        elif offset == 0x42:
            require(current is None and config_read is not None, "ADC5 request lacks its configure read")
            channel = data[2]
            require(channel in (0, 1, 6, 0x4c, 0x4d, 0x4e) and data[4:] == [0x80, 0x80],
                    "ADC5 request uses an unexpected channel/enable/request")
            if channel in (0, 1):
                before = config_read["data"]
                # Fixed DT has no optional decimation/average/settle/ratiometric
                # properties: absolute calibration, decimation2, avg0, settle0.
                expected = [(before[0] & ~0x7c) | 0x28, before[1] & ~7, channel,
                            before[3] & ~15, before[4] | 0x80, before[5] | 0x80]
                require(data == expected, "ADC5 reference configuration differs from fixed driver defaults")
            current = {"channel": channel, "request": transaction, "configure_read": config_read,
                       "data0": None, "data1": None, "status1_reads": []}
            config_read = None
        elif not write and offset == 8:
            require(current is not None, "ADC5 STATUS1 poll is outside a conversion")
            require(current["channel"] not in (0, 1), "ADC5 target used STATUS1 polling or 100ms fallback")
            current["status1_reads"].append(transaction)
        elif not write and offset in (0x50, 0x51):
            require(current is not None, "ADC5 result has no current request")
            if offset == 0x50:
                require(current["data0"] is None, "ADC5 DATA0 repeated")
                current["data0"] = transaction
            else:
                require(current["data0"] is not None and current["data1"] is None, "ADC5 DATA1 lacks DATA0")
                current["data1"] = transaction
                conversions.append(current)
                current = None
        elif write and offset in (0x11, 0x16) or write and offset == 0x14 and length == 2:
            require(current is None and not conversions, "ADC5 IRQ setup changed after conversion admission")
            expected = [1, 1, 0] if offset == 0x11 else [1] if offset == 0x16 else [1, 1]
            require(data == expected, "ADC5 IRQ setup differs from the rising-edge source contract")
        elif write and offset == 0x14:
            require(data == [1], "ADC5 peripheral latch ACK differs")
            require(current is not None or not conversions, "ADC5 peripheral ACK has no active conversion")
    require(current is None and config_read is None, "ADC5 conversion/configuration incomplete at shutdown")
    selected = [item for item in conversions if item["channel"] in (0, 1)]
    require([item["channel"] for item in selected] == [0, 1], "ADC5 target conversions missing, repeated or reordered")
    for item in irq_events:
        if item["kind"] not in ("aggregate", "clear") and not (item["kind"] == "pending" and item["value"] == 1):
            continue
        owners = [conversion for conversion in conversions if
                  conversion["request"]["command_line"] < item["line"] < conversion["data0"]["command_line"]]
        require(len(owners) == 1, "ADC5 pending/ACK event has no unique admitted conversion")
    accepted, used_cycles = [], set()
    for sequence, conversion in enumerate(selected):
        request, data0, data1 = conversion["request"], conversion["data0"], conversion["data1"]
        begin, end = request["command_line"], data1["end_line"]
        code = data0["data"][0] | data1["data"][0] << 8
        require(code == (0 if sequence == 0 else 0x4b43), "ADC5 reference DATA code differs")
        clears = [item for item in irq_events if item["kind"] == "clear" and begin < item["line"] < data0["command_line"]]
        acks = [item for item in transactions if item["write"] and item["offset"] == 0x14 and
                item["length"] == 1 and begin < item["command_line"] < data0["command_line"]]
        require(len(clears) == len(acks) == 1 and clears[0]["line"] < acks[0]["command_line"] and
                acks[0]["end_line"] < data0["command_line"], "ADC5 target lacks exactly one completed two-layer ACK")
        clear, ack = clears[0], acks[0]
        cycle_id = clear["cycle"]
        require(cycle_id is not None and ack["cycle"] == cycle_id and cycle_id not in used_cycles,
                "ADC5 ACK does not belong to a unique GIC513 lifecycle")
        cycle = cycles[cycle_id]
        require(begin < cycle["iar_line"] < clear["line"] and cycle["end_line"] > ack["end_line"],
                "ADC5 parent interrupt does not surround the source-defined ACK")
        if cycle["mode"] == 1:
            require(cycle["eoir_line"] < clear["line"] < cycle["dir_line"], "split EOI/ACK/DIR order differs")
        else:
            require(cycle["eoir_line"] > ack["end_line"], "combined EOI precedes the peripheral ACK")
        pending_events = [item for item in irq_events if item["kind"] == "pending" and item["value"] == 1 and
                          item["cycle"] == cycle_id and cycle["iar_line"] < item["line"] < clear["line"]]
        aggregates = [item for item in irq_events if item["kind"] == "aggregate" and item["cycle"] == cycle_id and
                      cycle["iar_line"] < item["line"] < clear["line"]]
        access_reads = [item for item in irq_events if item["kind"] == "access" and item["cycle"] == cycle_id and
                        cycle["iar_line"] < item["line"] < clear["line"]]
        require(len(pending_events) == len(access_reads) == 1 and aggregates and
                aggregates[-1]["line"] < access_reads[0]["line"] < pending_events[0]["line"],
                "ADC5 target lacks its APID aggregate and pending IRQ observations")
        irq_delta = serial["conversions"][sequence]["irq_delta_by_cpu"]
        require(irq_delta == {str(cpu): int(cpu == cycle["cpu"]) for cpu in serial["cpu_ids"]},
                "ADC5 child counter CPU delta differs from the GIC513 delivery CPU")
        used_cycles.add(cycle_id)
        accepted.append({"sequence": sequence, "channel": sequence, "reference_code": code,
                         "processed_integer": serial["conversions"][sequence]["value"],
                         "request_line": begin, "configure_status_line": request["status_line"],
                         "data0_line": data0["end_line"], "data1_line": end,
                         "aggregate_lines": [item["line"] for item in aggregates],
                         "access_enable_read_line": access_reads[0]["line"],
                         "pending_line": pending_events[0]["line"], "arbiter_clear_line": clear["line"],
                         "peripheral_ack_line": ack["end_line"], "gic": cycle,
                         "status1_poll_transactions": 0})
    require(accepted[0]["gic"]["end_line"] < accepted[1]["gic"]["iar_line"],
            "ADC5 second delivery did not follow first lifecycle completion")
    return {"trace": trace_identity, "trace_file_limit_bytes": limit,
            "adc5_driver_source_sha256": ADC5_SOURCE_SHA, "target_mmio_events": target_events,
            "target_transactions": len(transactions), "other_spmi_mmio_events": unrelated_spmi_events,
            "other_target_channel_conversions": len(conversions) - 2,
            "gic513_lifecycles": len(cycles), "reference_apid": 18, "reference_ppid": 0x031,
            "reference_map_lines": map_lines, "reference_owner_lines": owner_lines,
            "access_enable_lines": access_lines, "conversions": accepted,
            "guest_shutdown_trace_line": shutdown[0], "spmi_pdc_gic_reference_delivery_observed": True,
            "polling_fallback_accepted": False, "physical_adc_accuracy_or_latency_verified": False,
            "permanent_irq_quiescence_proven": False}


def adc5_multi_expected_steps():
    steps = [(f"sid{sid}-{name}", 1) for sid, _, _ in ADC5_MULTI_ENDPOINTS
             for name in ("iio-identity", "reference-attributes")]
    steps += [(f"sid{sid}-irq-identity", 1) for sid, _, _ in ADC5_MULTI_ENDPOINTS]
    steps.append(("baseline-quiet", 1))
    for sid, channel in ADC5_MULTI_SEQUENCE:
        name = f"sid{sid}-ref{channel}"
        steps += [(name + "-value", 0 if channel == 0 else 1250021),
                  (name + "-irq-delta", 1), (name + "-peer-quiet", 1)]
    return steps + [("final-quiet", 1), ("complete", 0)]


def adc5_multi_record_error(text, record_index, payload, *, stage="top-level"):
    """Describe one rejected tail without publishing any of its text.

    LF-based physical line numbers refer to the same immutable serial text;
    other splitlines separators must not advance the physical line number.
    """
    require(stage in ("top-level", "child-irq", "child-cpu"), "unknown ADC5 diagnostic stage")
    physical_line, selected = 1, 0
    for source_line in text.splitlines(keepends=True):
        if "TB371FC_ADC5_MULTI_EVENTS_V1" in source_line:
            if selected == record_index:
                break
            selected += 1
        physical_line += source_line.count("\n")
    kind = "other"
    if payload == "FAIL":
        kind = "fail"
    elif payload.startswith("step="):
        kind = "step"
    else:
        for candidate in ("metadata", "conversion-begin", "value", "snapshot",
                          "irq", "irq-cpu", "error"):
            if payload == "record=" + candidate or payload.startswith("record=" + candidate + " "):
                kind = candidate
                break
    raw = payload.encode("utf-8")
    # Existing snapshot/line budgets bound this fixed-field message below 240
    # characters. The digest covers the complete tail, excluding its terminator.
    return (f"malformed or failing multi ADC5 record; stage={stage} "
            f"physical_line={physical_line} record_index={record_index} "
            f"bytes={len(raw)} sha256={sha(raw)} kind={kind}")


def adc5_serial_records(raw_lines, marker):
    """Keep source positions for raw TTY or timestamped printk ADC5 records."""
    records = []
    name = marker.rstrip(" ")
    for position, line in enumerate(raw_lines):
        if name not in line:
            continue
        prefix, separator, payload = line.partition(marker)
        require(separator and line.count(name) == 1, "malformed ADC5 serial marker")
        require(re.fullmatch(r"(?:\[ *[0-9]+\.[0-9]+\] +)?", prefix) is not None,
                "ADC5 serial marker has an unexpected console prefix")
        records.append((position, payload))
    return records


def validate_adc5_multi_log(text):
    """Keep each of 27 complete proc observations as one three-child vector.

    The shared time interval records one EOF read, not an atomic hardware
    snapshot. Six individual target deltas and unchanged peers are required.
    """
    require(ADC5_MARKER not in text, "multi ADC5 must not run the old two-conversion consumer")
    lines = [line for _, line in adc5_serial_records(text.splitlines(), ADC5_MULTI_MARKER)]
    require(len(lines) <= 1024 and all(len(line) <= 1024 for line in lines),
            "multi ADC5 serial observation/line budget exceeded")
    metadata = {sid: {} for sid, _, _ in ADC5_MULTI_ENDPOINTS}
    checks, snapshots, begins, values, positions = [], [], [], [], {}
    cursor = 0
    while cursor < len(lines):
        line, position = lines[cursor], cursor
        cursor += 1
        match = re.fullmatch(r"step=([a-z0-9-]+) actual=(-?\d+) expected=(-?\d+)", line)
        if match:
            name, actual, expected = match.groups()
            require(int(actual) == int(expected), "multi ADC5 check failed: " + name)
            checks.append((name, int(actual)))
            positions["check:" + name] = position
            continue
        match = re.fullmatch(r"record=metadata sid=(\d+) key=([a-z0-9-]+) value=([\x21-\x7e]+)", line)
        if match:
            sid, key, value = match.groups()
            sid = int(sid)
            require(sid in metadata and key not in metadata[sid] and len(value) <= 512 and "=" not in value,
                    "multi ADC5 metadata duplicated, unscoped or over budget")
            metadata[sid][key] = value
            positions[f"metadata:{sid}:{key}"] = position
            continue
        match = re.fullmatch(r"record=conversion-begin seq=(\d+) sid=(\d+) channel=([01]) mono_ns=(\d+)", line)
        if match:
            seq, sid, channel, when = map(int, match.groups())
            begins.append({"sequence": seq, "sid": sid, "channel": channel, "mono_ns": when,
                           "position": position})
            continue
        match = re.fullmatch(r"record=value seq=(\d+) sid=(\d+) channel=([01]) mono_ns=(\d+) "
                             r"bytes=(\d+) text_hex=([0-9a-f]+)", line)
        if match:
            seq, sid, channel, when, count, hexadecimal = match.groups()
            count = int(count)
            require(0 < count <= 64 and len(hexadecimal) == 2 * count,
                    "multi ADC5 processed byte receipt differs")
            values.append({"sequence": int(seq), "sid": int(sid), "channel": int(channel),
                           "mono_ns": int(when), "bytes": count, "text_hex": hexadecimal, "position": position})
            continue
        match = re.fullmatch(r"record=snapshot id=(\d+) phase=(baseline|baseline-quiet|conversion-after|final-quiet) "
                             r"sample=(\d+) start_ns=(\d+) end_ns=(\d+) cpus=(\d+) endpoints=3", line)
        if match is None:
            raise ValueError(adc5_multi_record_error(text, position, line))
        snapshot_id, phase, sample, start, end, cpus = match.groups()
        snapshot_id, sample, start, end, cpus = map(int, (snapshot_id, sample, start, end, cpus))
        require(1 <= cpus <= 8 and 0 <= start <= end <= 0x7fffffffffffffff,
                "multi ADC5 snapshot CPU/time bounds differ")
        endpoints = []
        for sid, apid, hwirq in ADC5_MULTI_ENDPOINTS:
            require(cursor < len(lines), "multi ADC5 snapshot lacks a child row")
            match = re.fullmatch(r"record=irq snapshot=(\d+) sid=(\d+) virq=(\d+) hwirq=(\d+) "
                                 r"periph=(\d+) irq=(\d+) apid=(\d+) total=(\d+)", lines[cursor])
            if match is None:
                raise ValueError(adc5_multi_record_error(text, cursor, lines[cursor], stage="child-irq"))
            got_id, got_sid, virq, got_hwirq, peripheral, irq, got_apid, total = map(int, match.groups())
            require((got_id, got_sid, got_hwirq, peripheral, irq, got_apid) ==
                    (snapshot_id, sid, hwirq, 0x31, 0, apid) and
                    0 < virq <= 0x7fffffff and 0 <= total <= 0x7fffffffffffffff,
                    "multi ADC5 child identity or snapshot association differs")
            cursor += 1
            counts = {}
            for _ in range(cpus):
                require(cursor < len(lines), "multi ADC5 CPU vector is incomplete")
                match = re.fullmatch(r"record=irq-cpu snapshot=(\d+) sid=(\d+) cpu=(\d+) count=(\d+)",
                                     lines[cursor])
                if match is None:
                    raise ValueError(adc5_multi_record_error(text, cursor, lines[cursor], stage="child-cpu"))
                got_id, got_sid, cpu, count = map(int, match.groups())
                require((got_id, got_sid) == (snapshot_id, sid) and 0 <= cpu < 8 and
                        cpu not in counts and 0 <= count <= 0xffffffff,
                        "multi ADC5 CPU row aliases a child, repeats or overflows")
                counts[cpu] = count
                cursor += 1
            require(list(counts) == sorted(counts) and sum(counts.values()) == total,
                    "multi ADC5 child CPU order/sum differs")
            endpoints.append({"sid": sid, "reference_apid": apid, "hwirq": hwirq, "virq": virq,
                              "peripheral": 0x31, "irq_bit": 0, "cpu_counts": counts, "total": total})
        require(len({x["virq"] for x in endpoints}) == 3 and
                all(list(x["cpu_counts"]) == list(endpoints[0]["cpu_counts"]) for x in endpoints),
                "multi ADC5 child aliases another virq or uses a different CPU header")
        snapshots.append({"id": snapshot_id, "phase": phase, "sample": sample,
                          "start_ns": start, "end_ns": end, "endpoints": endpoints,
                          "position": position, "end_position": cursor - 1})
    require(checks == adc5_multi_expected_steps(), "multi ADC5 checks missing, repeated or reordered")
    expected_snapshots = ([("baseline", 0)] + [("baseline-quiet", n) for n in range(1, 11)] +
                          [("conversion-after", n) for n in range(6)] +
                          [("final-quiet", n) for n in range(1, 11)])
    require([(x["id"], x["phase"], x["sample"]) for x in snapshots] ==
            [(n, phase, sample) for n, (phase, sample) in enumerate(expected_snapshots)],
            "multi ADC5 27-snapshot sequence is incomplete, duplicated or reordered")
    keys = {"iio-device", "iio-name", "iio-link", "iio-of-node", "parent-driver", "parent-of-node",
            "ref0-attribute", "ref1-attribute", "ref0-label", "ref1-label"}
    endpoint_results = []
    def guest_link(directory, target):
        return posixpath.normpath(posixpath.join(directory, target))
    for index, (sid, apid, hwirq) in enumerate(ADC5_MULTI_ENDPOINTS):
        info = metadata[sid]
        require(set(info) == keys, "multi ADC5 endpoint metadata incomplete or unexpectedly extended")
        require(re.fullmatch(r"iio:device\d+", info["iio-device"]) is not None and
                len(info["iio-device"]) <= 32 and len(info["iio-name"]) <= 128,
                "multi ADC5 IIO device/name invalid")
        device_path = guest_link("/sys/bus/iio/devices", info["iio-link"])
        parent = posixpath.dirname(device_path)
        node = f"/soc@0/spmi@c440000/pmic@{sid}/adc@3100"
        node_path = "/sys/firmware/devicetree/base" + node
        require(device_path.startswith("/sys/devices/") and posixpath.basename(device_path) == info["iio-device"] and
                guest_link(device_path, info["iio-of-node"]) == node_path and
                guest_link(parent, info["parent-of-node"]) == node_path and
                guest_link(parent, info["parent-driver"]) == "/sys/bus/platform/drivers/qcom-spmi-adc5",
                "multi ADC5 IIO/of_node/parent/driver links do not identify the same SID")
        require(info["ref0-attribute"] == "in_voltage_ref_gnd_input" and
                info["ref1-attribute"] == "in_voltage_vref_1p25_input" and
                info["ref0-label"] == "ref_gnd" and info["ref1-label"] == "vref_1p25",
                "multi ADC5 discovered reference attributes/labels differ")
        require(max(positions[f"metadata:{sid}:{key}"] for key in keys) < snapshots[0]["position"] and
                positions[f"check:sid{sid}-reference-attributes"] < snapshots[0]["position"] and
                snapshots[0]["end_position"] < positions[f"check:sid{sid}-irq-identity"] < snapshots[1]["position"],
                "multi ADC5 metadata or IRQ identity check is outside its boundary")
        endpoint_results.append({"sid": sid, "reference_apid": apid, "hwirq": hwirq,
                                 "linux_virq": snapshots[0]["endpoints"][index]["virq"],
                                 "metadata": info, "iio_device_path": device_path, "parent_device_path": parent,
                                 "of_node": node, "driver": "qcom-spmi-adc5", "irq_chip": "pmic_arb",
                                 "irq_action": "pm-adc5"})
    require(len({x["metadata"]["iio-device"] for x in endpoint_results}) ==
            len({x["iio_device_path"] for x in endpoint_results}) ==
            len({x["parent_device_path"] for x in endpoint_results}) == 3,
            "multi ADC5 endpoints alias the same IIO device or parent")
    cpu_ids = list(snapshots[0]["endpoints"][0]["cpu_counts"])
    def vector(item):
        return {x["sid"]: x["cpu_counts"] for x in item["endpoints"]}
    for previous, current in zip(snapshots, snapshots[1:]):
        require(current["start_ns"] >= previous["end_ns"], "multi ADC5 snapshot time regressed")
        for index, endpoint in enumerate(current["endpoints"]):
            before, first = previous["endpoints"][index], snapshots[0]["endpoints"][index]
            require(endpoint["virq"] == first["virq"] and list(endpoint["cpu_counts"]) == cpu_ids and
                    all(endpoint["cpu_counts"][cpu] >= before["cpu_counts"][cpu] for cpu in cpu_ids),
                    "multi ADC5 child identity/CPU header changed or a counter rolled back")
    require(all(vector(x) == vector(snapshots[0]) for x in snapshots[1:11]) and
            all(vector(x) == vector(snapshots[16]) for x in snapshots[17:]),
            "multi ADC5 child changed during baseline/final bounded quiet")
    require(snapshots[10]["end_ns"] - snapshots[0]["end_ns"] >= 100000000 and
            snapshots[26]["end_ns"] - snapshots[16]["end_ns"] >= 100000000 and
            all(snapshots[n]["start_ns"] - snapshots[n - 1]["end_ns"] >= 10000000
                for n in (*range(1, 11), *range(17, 27))),
            "multi ADC5 quiet gaps/spans are shorter than the bounded observation contract")
    expected_order = [(n, sid, channel) for n, (sid, channel) in enumerate(ADC5_MULTI_SEQUENCE)]
    require([(x["sequence"], x["sid"], x["channel"]) for x in begins] == expected_order and
            [(x["sequence"], x["sid"], x["channel"]) for x in values] == expected_order,
            "multi ADC5 six conversion boundaries missing, repeated or reordered")
    conversions = []
    for sequence, (sid, channel) in enumerate(ADC5_MULTI_SEQUENCE):
        begin, value = begins[sequence], values[sequence]
        before, after = snapshots[10 + sequence], snapshots[11 + sequence]
        expected_raw = b"0\n" if channel == 0 else b"1250021\n"
        name = f"sid{sid}-ref{channel}"
        require(0 <= begin["mono_ns"] <= value["mono_ns"] <= 0x7fffffffffffffff and
                before["end_ns"] <= begin["mono_ns"] and value["mono_ns"] <= after["start_ns"] and
                before["end_position"] < begin["position"] < value["position"] <
                positions[f"check:{name}-value"] < after["position"] and
                after["end_position"] < positions[f"check:{name}-irq-delta"] <
                positions[f"check:{name}-peer-quiet"],
                "multi ADC5 conversion/check/shared-snapshot boundaries overlap or reorder")
        require(bytes.fromhex(value["text_hex"]) == expected_raw and value["bytes"] == len(expected_raw),
                "multi ADC5 reference processed bytes differ")
        deltas = {str(ep["sid"]): {str(cpu): ep["cpu_counts"][cpu] -
                  before["endpoints"][index]["cpu_counts"][cpu] for cpu in cpu_ids}
                  for index, ep in enumerate(after["endpoints"])}
        target = deltas.pop(str(sid))
        require(sum(target.values()) == 1 and all(count == 0 for peer in deltas.values() for count in peer.values()),
                "multi ADC5 target must increase once while both peer CPU vectors stay unchanged")
        if sequence < 5:
            require(positions[f"check:{name}-peer-quiet"] < begins[sequence + 1]["position"],
                    "multi ADC5 next request precedes peer isolation check")
        apid = next(x[1] for x in ADC5_MULTI_ENDPOINTS if x[0] == sid)
        conversions.append({"sequence": sequence, "sid": sid, "channel": channel, "reference_apid": apid,
                            "value": int(expected_raw), "processed_bytes_hex": value["text_hex"],
                            "begin_ns": begin["mono_ns"], "read_return_ns": value["mono_ns"],
                            "irq_delta": 1, "irq_delta_by_cpu": target, "peer_irq_delta_by_sid": deltas})
    require(snapshots[10]["end_position"] < positions["check:baseline-quiet"] < begins[0]["position"] and
            positions["check:sid4-ref1-peer-quiet"] < snapshots[17]["position"] and
            snapshots[26]["end_position"] < positions["check:final-quiet"] < positions["check:complete"],
            "multi ADC5 quiet/completion checks misplaced")
    for index, endpoint in enumerate(endpoint_results):
        delta = snapshots[-1]["endpoints"][index]["total"] - snapshots[0]["endpoints"][index]["total"]
        require(delta == 2, "multi ADC5 endpoint did not finish with exactly two child increments")
        endpoint["total_irq_delta"] = delta
    for item in snapshots:
        item.pop("position")
        item.pop("end_position")
    return {"checks": len(checks), "metadata_records": sum(len(x) for x in metadata.values()),
            "serial_records": len(lines), "serial_record_limit": 1024,
            "endpoints": endpoint_results, "cpu_ids": cpu_ids, "irq_snapshots": snapshots,
            "conversions": conversions, "quiet_snapshot_count_each": 10,
            "quiet_minimum_interval_ns": 100000000, "proc_snapshot_is_hardware_atomic": False,
            "spmi_irq_delivery_requires_same_run_trace": True,
            "physical_samples_obtained": False, "permanent_quiescence_proven": False}



def validate_adc5_28_inventory(text, multi):
    """Qualify metadata separately from the same run's six processed getters."""
    raw_lines = text.splitlines()
    lines = adc5_serial_records(raw_lines, ADC5_28_MARKER)
    require(len(lines) == 32 and all(len(raw_lines[position]) <= 1024 for position, _ in lines),
            "28-channel metadata record/line inventory differs")
    multi_lines = adc5_serial_records(raw_lines, ADC5_MULTI_MARKER)
    baseline = [position for position, line in multi_lines
                if line.startswith("record=snapshot id=0 phase=baseline ")]
    require(len(baseline) == 1 and lines[-1][0] < baseline[0],
            "28-channel inventory must complete before the six-reference IRQ baseline")
    identities = {item["sid"]: item for item in multi["endpoints"]}
    channels, endpoints, cursor = [], [], 0
    for sid, count in ((0, 8), (2, 13), (4, 7)):
        endpoint = identities[sid]
        device = endpoint["metadata"]["iio-device"]
        identity_positions = [position for position, line in multi_lines
                              if line.startswith(f"record=metadata sid={sid} key=parent-of-node ")]
        require(len(identity_positions) == 1 and identity_positions[0] < lines[cursor][0],
                "28-channel inventory precedes its dynamic IIO identity")
        for expected_sid, selector, kind, label in ADC5_28_CHANNELS:
            if expected_sid != sid:
                continue
            position, line = lines[cursor]
            match = re.fullmatch(r"record=channel sid=(\d+) selector=(\d+) iio=(iio:device\d+) "
                                 r"type=(voltage|temp) input=([a-z0-9_]+) "
                                 r"label_attribute=([a-z0-9_]+) label=([a-z0-9_]+)", line)
            require(match is not None, "28-channel metadata is missing, reordered or malformed")
            got_sid, got_selector, got_iio, got_type, got_input, got_label_attr, got_label = match.groups()
            expected_input, expected_label = f"in_{kind}_{label}_input", f"in_{kind}_{label}_label"
            require((int(got_sid), int(got_selector), got_iio, got_type, got_input, got_label_attr, got_label) ==
                    (sid, selector, device, kind, expected_input, expected_label, label),
                    "28-channel SID/selector/IIO/type/attribute/label differs")
            channels.append({"sid": sid, "selector": selector, "iio_device": device, "type": kind,
                             "input_attribute": got_input, "label_attribute": got_label_attr,
                             "label": got_label, "serial_line": position + 1})
            cursor += 1
        position, line = lines[cursor]
        require(line == f"record=endpoint sid={sid} iio={device} inputs={count} labels={count}",
                "28-channel endpoint counts or IIO association differ")
        endpoints.append({"sid": sid, "iio_device": device, "of_node": endpoint["of_node"],
                          "parent_device_path": endpoint["parent_device_path"],
                          "linux_virq": endpoint["linux_virq"], "input_files": count, "label_files": count,
                          "serial_line": position + 1})
        cursor += 1
    require(cursor == 31 and lines[cursor][1] ==
            "record=complete endpoints=3 channels=28 label_reads=28 added_input_reads=0",
            "28-channel inventory completion differs")
    return {"channels": channels, "endpoints": endpoints, "metadata_records": 32,
            "channel_records": 28, "endpoint_records": 3, "completion_markers": 1,
            "input_files_observed": 28, "inventory_label_values_read": 28,
            "added_input_getters_requested": 0, "selected_reference_getters": 6,
            "input_read_limit_is_source_and_same_run_trace_contract": True,
            "physical_adc_values_or_calibration_verified": False,
            "device_registration_permanence_proven": False}


def validate_adc5_multi_trace(path, serial, file_limit=None, *, snapshot=None, inventory28=False):
    """Consume all three reference APIDs without using shared-parent counts.

    Non-selected conversions/parent cycles remain classified observations.
    The six selected ref requests require mode1, no STATUS1 fallback, separate
    child CPU deltas and complete same-APID ACK/data ownership.
    """
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    mmio = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                      r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    gic = re.compile(r"(gicv3_icc_ctlr_write|gicv3_icc_iar1_read|gicv3_icc_eoir_write|gicv3_icc_dir_write) "
                     r"GICv3 (ICC_CTLR|ICC_IAR1|ICC_EOIR[01]|ICC_DIR) (read|write) "
                     r"cpu 0x([0-9a-f]+) value 0x([0-9a-f]+)")
    windows = ((0x0c440000, 0x1100, "core"), (0x0c600000, 0x2000000, "chnls"),
               (0x0e600000, 0x100000, "obsrvr"), (0x0e700000, 0xa0000, "intr"),
               (0x0c40a000, 0x26000, "cnfg"))
    channels = {0: {0, 1, 6, 0x4c, 0x4d, 0x4e},
                2: {0, 1, 6, 9, 0x4f}, 4: {0, 1, 6, 0x4d, 0x4e, 0x4f}}
    states = {apid: {"sid": sid, "hwirq": hwirq, "ppid": sid << 8 | 0x31,
                     "pending": {"chnls": None, "obsrvr": None}, "wdata": [0, 0], "staged": {},
                     "transactions": [], "map_lines": [], "owner_lines": [], "access_lines": [],
                     "mmio_events": 0} for sid, apid, hwirq in ADC5_MULTI_ENDPOINTS}
    map_addresses = {0x0c440900 + apid * 4: apid for apid in states}
    owner_addresses = {0x0c40a700 + apid * 4: apid for apid in states}
    target_mask = sum(1 << apid for apid in states)
    transactions, irq_events, cycles, shutdown = [], [], [], []
    modes, active = {}, {}
    target_events = unrelated_spmi_events = 0
    for line_number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "multi ADC5 trace line exceeds its budget")
        require(not any(x in line for x in ("qcom-spmi-adc5:", "qcom-spmi-pmic-arb:",
                                           "isn't active", "icc_dir_write:", "icc_eoir_write:")),
                "multi ADC5/SPMI/GIC reported a model error")
        if "qemu_system_shutdown_request" in line:
            require(line == "qemu_system_shutdown_request reason=6", "multi ADC5 non-guest shutdown")
            shutdown.append(line_number)
        if any(name in line for name in ADC5_GIC_TRACE):
            match = gic.fullmatch(line)
            require(match is not None, "unrecognized multi ADC5 GIC event format")
            name, register, direction, affinity, value = match.groups()
            affinity, value = int(affinity, 16), int(value, 16)
            require(affinity & 0xff == 0 and 0 <= affinity >> 8 < 8,
                    "multi ADC5 GIC affinity differs from the fixed board CPU map")
            cpu = affinity >> 8
            expected = {"gicv3_icc_ctlr_write": ("ICC_CTLR", "write"),
                        "gicv3_icc_iar1_read": ("ICC_IAR1", "read"),
                        "gicv3_icc_dir_write": ("ICC_DIR", "write")}
            if name in expected:
                require((register, direction) == expected[name], "multi ADC5 GIC name/payload mismatch")
            else:
                require(register in ("ICC_EOIR0", "ICC_EOIR1") and direction == "write",
                        "multi ADC5 GIC EOI payload mismatch")
            if name == "gicv3_icc_ctlr_write":
                mode = (value >> 1) & 1
                require(cpu not in active or active[cpu]["mode"] == mode,
                        "multi ADC5 GIC mode changed during parent service")
                modes[cpu] = mode
                continue
            if value != 513:
                continue
            if name == "gicv3_icc_iar1_read":
                require(cpu in modes and not active, "shared GIC513 repeats before its previous DIR/EOI")
                cycle = {"id": len(cycles), "cpu": cpu, "affinity": affinity, "mode": modes[cpu],
                         "iar_line": line_number, "eoir_line": None, "dir_line": None, "end_line": None}
                cycles.append(cycle)
                active[cpu] = cycle
                require(len(cycles) <= 4096, "multi ADC5 GIC513 event budget exceeded")
            else:
                require(cpu in active, "multi ADC5 GIC completion lacks same-CPU IAR513")
                cycle = active[cpu]
                if name == "gicv3_icc_eoir_write":
                    require(register == "ICC_EOIR1" and cycle["eoir_line"] is None,
                            "multi ADC5 duplicate/wrong-group parent EOI")
                    cycle["eoir_line"] = line_number
                    if cycle["mode"] == 0:
                        cycle["end_line"] = line_number
                        del active[cpu]
                else:
                    require(cycle["mode"] == 1 and cycle["eoir_line"] is not None and cycle["dir_line"] is None,
                            "multi ADC5 DIR does not complete an admitted split EOI")
                    cycle["dir_line"] = cycle["end_line"] = line_number
                    del active[cpu]
            continue
        match = mmio.fullmatch(line)
        if match is None:
            require("qcom-spmi-pmic-arb/" not in line, "unrecognized multi ADC5 SPMI trace format")
            continue
        op, cpu, address, value, size, name = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        window = next(((base, label) for base, length, label in windows if base <= address < base + length), None)
        if window is None and not name.startswith("qcom-spmi-pmic-arb/"):
            continue
        require(window is not None and name == "qcom-spmi-pmic-arb/" + window[1],
                "multi ADC5 SPMI region name/address mismatch")
        require(0 <= cpu < 8 and size == 4 and address % 4 == 0 and value <= 0xffffffff,
                "multi ADC5 SPMI access is not an aligned CPU DWORD")
        base, label = window
        offset = address - base
        cycle_id = active[cpu]["id"] if cpu in active else None
        if address in map_addresses:
            apid = map_addresses[address]
            require(op == "read" and value == (0x01000000 | states[apid]["ppid"] << 8),
                    "multi ADC5 reference APID/PPID map word differs")
            states[apid]["map_lines"].append(line_number)
            continue
        if address in owner_addresses:
            apid = owner_addresses[address]
            require(op == "read" and value == 0, "multi ADC5 reference owner differs")
            states[apid]["owner_lines"].append(line_number)
            continue
        if label == "intr" and offset == 0:
            require(op == "read", "multi ADC5 SPMI aggregate is read-only")
            for apid in states:
                if value & (1 << apid):
                    require(cycle_id is not None, "multi ADC5 pending aggregate lacks GIC513 context")
                    irq_events.append({"kind": "aggregate", "apid": apid, "cpu": cpu, "value": value,
                                       "line": line_number, "cycle": cycle_id})
        apid, reg = None, None
        if label == "chnls":
            apid, reg = divmod(offset, 0x10000)
        elif label == "obsrvr":
            ee, local = divmod(offset, 0x10000)
            apid, reg = divmod(local, 0x80)
            require(apid not in states or ee == 0, "multi ADC5 target observer uses another EE")
        if apid not in states:
            unrelated_spmi_events += 1
            continue
        endpoint = states[apid]
        target_events += 1
        endpoint["mmio_events"] += 1
        require(target_events <= 100000, "multi ADC5 target MMIO budget exceeded")
        if label == "chnls" and reg in (0x100, 0x104, 0x108):
            if reg == 0x100:
                require(value == 1, "multi ADC5 access enable differs")
                if op == "write":
                    endpoint["access_lines"].append(line_number)
                else:
                    irq_events.append({"kind": "access", "apid": apid, "cpu": cpu, "value": value,
                                       "line": line_number, "cycle": cycle_id})
            elif reg == 0x104:
                require(op == "read" and value in (0, 1), "multi ADC5 APID IRQ status differs")
                irq_events.append({"kind": "pending", "apid": apid, "cpu": cpu, "value": value,
                                   "line": line_number, "cycle": cycle_id})
            else:
                require(op == "write" and value == 1, "multi ADC5 arbiter ACK differs")
                irq_events.append({"kind": "clear", "apid": apid, "cpu": cpu, "value": value,
                                   "line": line_number, "cycle": cycle_id})
            continue
        pending, staged, wdata = endpoint["pending"], endpoint["staged"], endpoint["wdata"]
        state = pending[label]
        if op == "write" and label == "chnls" and reg in (0x10, 0x14):
            require(state is None, "multi ADC5 WDATA changes an unfinished same-APID transaction")
            index = (reg - 0x10) // 4
            wdata[index] = value
            staged[index] = (cpu, line_number)
        elif op == "write" and reg == 0:
            require(state is None and not value & ~0xf8000ff7, "multi ADC5 overlapping/invalid command")
            opcode, register, length = value >> 27, (value >> 4) & 0xff, (value & 7) + 1
            require(opcode == (1 if label == "obsrvr" else 0) and register + length <= 256,
                    "multi ADC5 command direction/length differs")
            state = {"apid": apid, "sid": endpoint["sid"], "write": label == "chnls",
                     "offset": register, "length": length, "command": value, "cpu": cpu,
                     "command_line": line_number, "status_line": None, "end_line": None,
                     "busy_reads": 0, "data": [], "data_lines": [], "cycle": cycle_id}
            if label == "chnls":
                words = (length + 3) // 4
                require(all(i in staged and staged[i][0] == cpu for i in range(words)),
                        "multi ADC5 write lacks full same-APID/same-CPU WDATA")
                state["data"] = list(struct.pack("<2I", *wdata)[:length])
                staged.clear()
            pending[label] = state
        elif op == "read" and reg == 8:
            require(state is not None and state["cpu"] == cpu and state["status_line"] is None,
                    "multi ADC5 STATUS lacks its same-APID/same-CPU unfinished command")
            require(value in (0, 1), "multi ADC5 SPMI command failed/denied/dropped")
            if value == 0:
                state["busy_reads"] += 1
                require(state["busy_reads"] <= 4096, "multi ADC5 command busy-poll budget exceeded")
            else:
                state["status_line"] = line_number
                if state["write"]:
                    state["end_line"] = line_number
                    transactions.append(state)
                    endpoint["transactions"].append(state)
                    pending[label] = None
        elif op == "read" and label == "obsrvr" and reg in (0x18, 0x1c):
            require(state is not None and state["cpu"] == cpu and state["status_line"] is not None,
                    "multi ADC5 RDATA lacks successful same-APID command status")
            index = len(state["data_lines"])
            require(reg == 0x18 + 4 * index and index < (state["length"] + 3) // 4,
                    "multi ADC5 RDATA words missing/duplicated/reordered")
            state["data"].extend(struct.pack("<I", value))
            state["data_lines"].append(line_number)
            if len(state["data_lines"]) == (state["length"] + 3) // 4:
                require(not any(state["data"][state["length"]:]), "multi ADC5 RDATA extra bytes")
                state["data"] = state["data"][:state["length"]]
                state["end_line"] = line_number
                transactions.append(state)
                endpoint["transactions"].append(state)
                pending[label] = None
        else:
            raise ValueError("multi ADC5 target access is outside the fixed mainline transaction contract")
    require(not active and all(not endpoint["staged"] and
            all(x is None for x in endpoint["pending"].values()) for endpoint in states.values()),
            "multi ADC5 trace ends with unfinished GIC/transaction/WDATA state")
    require(len(shutdown) == 1, "multi ADC5 unique terminal shutdown is missing")
    require(all(x["map_lines"] and x["owner_lines"] and x["access_lines"] for x in states.values()),
            "multi ADC5 reference map/owner/access evidence is incomplete")
    require(len(transactions) <= 8192, "multi ADC5 transaction budget exceeded")
    transactions.sort(key=lambda item: item["command_line"])
    require(all(a["end_line"] < b["command_line"] for a, b in zip(transactions, transactions[1:])),
            "multi ADC5 transactions overlap despite the shared arbiter lock")
    allowed_reads = {(0, 2), (0x11, 3), (0x15, 1), (0x42, 6), (0x50, 1), (0x51, 1), (8, 1), (0x10, 1)}
    allowed_writes = {(0x11, 3), (0x16, 1), (0x14, 1), (0x14, 2), (0x42, 6)}
    conversions, probe_endpoints = [], []
    for apid, endpoint in states.items():
        if inventory28:
            revision = [item for item in endpoint["transactions"]
                        if not item["write"] and (item["offset"], item["length"]) == (0, 2)]
            require(len(revision) == ADC5_28_REVISION_COUNTS[endpoint["sid"]],
                    "28-channel revision read count differs, including repeated/deferred traffic")
            setup = [item for item in endpoint["transactions"]
                     if (item["offset"], item["length"]) in ((0x11, 3), (0x15, 1), (0x16, 1),
                                                               (0x14, 1), (0x14, 2), (0x42, 6))]
            require(setup, "28-channel endpoint lacks IRQ setup/conversion boundary")
            first_setup = min(item["command_line"] for item in setup)
            require(all(item["data"] == [3, 5] and item["cycle"] is None and
                        item["end_line"] < first_setup for item in revision),
                    "28-channel revision data/order differs from fixed reference probe")
            probe_endpoints.append({
                "sid": endpoint["sid"], "reference_apid": apid, "reference_ppid": endpoint["ppid"],
                "revision_reads": len(revision), "first_irq_setup_or_conversion_line": first_setup,
                "transactions": [{"command_line": item["command_line"], "cpu": item["cpu"],
                                  "offset": 0, "length": 2, "reference_data": item["data"],
                                  "transport_done_line": item["status_line"],
                                  "transport_busy_reads": item["busy_reads"],
                                  "rdata_lines": item["data_lines"], "end_line": item["end_line"]}
                                 for item in revision],
            })
        current, config_read, endpoint_conversions = None, None, []
        for transaction in endpoint["transactions"]:
            write, offset, length, data = (transaction[name] for name in ("write", "offset", "length", "data"))
            require((offset, length) in (allowed_writes if write else allowed_reads),
                    "multi ADC5 peripheral access is outside the source contract")
            if offset == 0x42 and not write:
                require(current is None and config_read is None, "multi ADC5 overlapping same-APID configure reads")
                config_read = transaction
            elif offset == 0x42:
                require(current is None and config_read is not None, "multi ADC5 request lacks same-APID configure read")
                channel = data[2]
                require(channel in channels[endpoint["sid"]] and data[4:] == [0x80, 0x80],
                        "multi ADC5 request selects a channel outside the fixed 17-channel DT or invalid enable")
                if channel in (0, 1):
                    before = config_read["data"]
                    expected = [(before[0] & ~0x7c) | 0x28, before[1] & ~7, channel,
                                before[3] & ~15, before[4] | 0x80, before[5] | 0x80]
                    require(data == expected, "multi ADC5 ref configuration differs from fixed driver defaults")
                current = {"apid": apid, "sid": endpoint["sid"], "channel": channel, "request": transaction,
                           "configure_read": config_read, "data0": None, "data1": None, "status1_reads": []}
                config_read = None
            elif not write and offset == 8:
                require(current is not None, "multi ADC5 STATUS1 poll has no admitted conversion")
                require(current["channel"] not in (0, 1), "multi ADC5 selected ref used STATUS1/100ms fallback")
                current["status1_reads"].append(transaction)
            elif not write and offset in (0x50, 0x51):
                require(current is not None, "multi ADC5 DATA has no same-APID request")
                if offset == 0x50:
                    require(current["data0"] is None, "multi ADC5 DATA0 repeated")
                    current["data0"] = transaction
                else:
                    require(current["data0"] is not None and current["data1"] is None,
                            "multi ADC5 DATA1 lacks same-APID DATA0")
                    current["data1"] = transaction
                    endpoint_conversions.append(current)
                    conversions.append(current)
                    current = None
            elif write and (offset in (0x11, 0x16) or offset == 0x14 and length == 2):
                require(current is None and not endpoint_conversions,
                        "multi ADC5 interrupt setup changed after endpoint conversion admission")
                expected = [1, 1, 0] if offset == 0x11 else [1] if offset == 0x16 else [1, 1]
                require(data == expected, "multi ADC5 IRQ setup differs from rising-edge source contract")
                transaction["setup"] = True
            elif write and offset == 0x14:
                require(data == [1] and (current is not None or not endpoint_conversions),
                        "multi ADC5 peripheral ACK differs or lacks admitted conversion")
                transaction["setup"] = current is None
        require(current is None and config_read is None, "multi ADC5 endpoint conversion/config remains unfinished")
    conversions.sort(key=lambda item: item["request"]["command_line"])
    selected = [item for item in conversions if item["channel"] in (0, 1)]
    require([(x["sid"], x["channel"]) for x in selected] == list(ADC5_MULTI_SEQUENCE),
            "multi ADC5 selected ref requests missing, extra, reordered or on the wrong endpoint")
    def event_owners(apid, line):
        return [conversion for conversion in conversions if conversion["apid"] == apid and
                conversion["request"]["command_line"] < line < conversion["data0"]["command_line"]]
    relevant_cycles = set()
    for item in irq_events:
        positive = item["kind"] in ("aggregate", "clear") or item["kind"] == "pending" and item["value"] == 1
        if positive:
            require(len(event_owners(item["apid"], item["line"])) == 1 and item["cycle"] is not None,
                    "multi ADC5 pending/ACK lacks a unique same-APID admitted conversion")
            relevant_cycles.add(item["cycle"])
    for transaction in transactions:
        if transaction["write"] and transaction["offset"] == 0x14 and transaction["length"] == 1:
            if transaction.get("setup"):
                require(transaction["cycle"] is None, "multi ADC5 setup ACK unexpectedly claims a parent cycle")
            else:
                require(len(event_owners(transaction["apid"], transaction["command_line"])) == 1 and
                        transaction["cycle"] is not None, "multi ADC5 peripheral ACK lost its source/cycle")
                relevant_cycles.add(transaction["cycle"])
    claimed_cycles = {}
    def irq_chain(conversion, selected_request):
        apid = conversion["apid"]
        request, data0, data1 = (conversion[name] for name in ("request", "data0", "data1"))
        begin, end = request["command_line"], data1["end_line"]
        clears = [item for item in irq_events if item["apid"] == apid and item["kind"] == "clear" and
                  begin < item["line"] < data0["command_line"]]
        acks = [item for item in transactions if item["apid"] == apid and item["write"] and
                item["offset"] == 0x14 and item["length"] == 1 and
                begin < item["command_line"] < data0["command_line"]]
        require(len(clears) == len(acks) == 1 and clears[0]["line"] < acks[0]["command_line"] and
                acks[0]["end_line"] < data0["command_line"],
                "multi ADC5 conversion lacks exactly one completed same-APID two-layer ACK")
        clear, ack = clears[0], acks[0]
        cycle_id = clear["cycle"]
        require(cycle_id is not None and ack["cycle"] == cycle_id and cycle_id not in claimed_cycles,
                "multi ADC5 ACK cycle is mismatched or claimed by another conversion")
        cycle = cycles[cycle_id]
        require(cycle["mode"] == 1 and begin < cycle["iar_line"] < cycle["eoir_line"] < clear["line"] and
                ack["end_line"] < cycle["dir_line"] == cycle["end_line"],
                "multi ADC5 requires a complete mode1 IAR/EOIR/same-APID ACK/DIR cycle")
        pending_events = [item for item in irq_events if item["apid"] == apid and item["kind"] == "pending" and
                          item["value"] == 1 and item["cycle"] == cycle_id]
        aggregates = [item for item in irq_events if item["apid"] == apid and item["kind"] == "aggregate" and
                      item["cycle"] == cycle_id]
        access = [item for item in irq_events if item["apid"] == apid and item["kind"] == "access" and
                  item["cycle"] == cycle_id]
        require(len(pending_events) == len(access) == 1 and aggregates and
                cycle["iar_line"] < aggregates[0]["line"] and
                aggregates[-1]["line"] < access[0]["line"] < pending_events[0]["line"] < clear["line"],
                "multi ADC5 same-APID aggregate/access/pending chain is incomplete")
        if selected_request:
            require(all((item["value"] & target_mask) == 1 << apid for item in aggregates) and
                    not any(item["cycle"] == cycle_id and item["apid"] != apid and
                            (item["kind"] in ("aggregate", "clear") or
                             item["kind"] == "pending" and item["value"] == 1) for item in irq_events),
                    "multi ADC5 selected cycle carries a peer endpoint's pending/ACK activity")
        claimed_cycles[cycle_id] = {"sid": conversion["sid"], "reference_apid": apid,
                                    "channel": conversion["channel"], "selected": selected_request}
        return {"sid": conversion["sid"], "reference_apid": apid, "reference_ppid": states[apid]["ppid"],
                "channel": conversion["channel"], "request_line": begin,
                "configure_read_line": conversion["configure_read"]["command_line"],
                "configure_status_line": request["status_line"], "data0_line": data0["end_line"],
                "data1_line": end, "reference_code": data0["data"][0] | data1["data"][0] << 8,
                "aggregate_lines": [item["line"] for item in aggregates],
                "access_enable_read_line": access[0]["line"], "pending_line": pending_events[0]["line"],
                "arbiter_clear_line": clear["line"], "peripheral_ack_line": ack["end_line"], "gic": cycle,
                "status1_poll_transactions": len(conversion["status1_reads"])}
    accepted = []
    for sequence, conversion in enumerate(selected):
        item = irq_chain(conversion, True)
        channel = conversion["channel"]
        require(item["reference_code"] == (0 if channel == 0 else 0x4b43),
                "multi ADC5 reference DATA code differs")
        observed = serial["conversions"][sequence]
        require((observed["sequence"], observed["sid"], observed["channel"], observed["reference_apid"]) ==
                (sequence, conversion["sid"], channel, conversion["apid"]) and
                observed["irq_delta_by_cpu"] ==
                {str(cpu): int(cpu == item["gic"]["cpu"]) for cpu in serial["cpu_ids"]},
                "multi ADC5 child CPU increment differs from its claimed endpoint/GIC delivery")
        item.update(sequence=sequence, processed_integer=observed["value"])
        accepted.append(item)
    require(all(a["gic"]["end_line"] < b["gic"]["iar_line"] for a, b in zip(accepted, accepted[1:])),
            "multi ADC5 selected parent cycles overlap or reorder")
    non_selected = []
    for conversion in conversions:
        if conversion["channel"] in (0, 1):
            continue
        apid, begin = conversion["apid"], conversion["request"]["command_line"]
        end = conversion["data0"]["command_line"]
        has_irq_activity = any(item["apid"] == apid and begin < item["line"] < end and
                               (item["kind"] in ("aggregate", "clear") or
                                item["kind"] == "pending" and item["value"] == 1) for item in irq_events)
        has_irq_activity |= any(item["apid"] == apid and item["write"] and item["offset"] == 0x14 and
                                item["length"] == 1 and begin < item["command_line"] < end for item in transactions)
        if has_irq_activity:
            item = irq_chain(conversion, False)
        else:
            require(conversion["status1_reads"], "non-selected ADC5 completion lacks IRQ activity or polling")
            item = {"sid": conversion["sid"], "reference_apid": apid, "channel": conversion["channel"],
                    "request_line": begin, "data0_line": conversion["data0"]["end_line"],
                    "data1_line": conversion["data1"]["end_line"], "gic": None,
                    "status1_poll_transactions": len(conversion["status1_reads"])}
        item["qualified_as_selected_reference"] = False
        non_selected.append(item)
    require(relevant_cycles == set(claimed_cycles),
            "multi ADC5 target-APID IRQ activity was left unclassified")
    classifications = [{**cycle, "classification": ("selected-reference" if claimed_cycles[cycle["id"]]["selected"]
                         else "non-selected-adc5") if cycle["id"] in claimed_cycles else "other-parent-cycle",
                         "adc5_owner": claimed_cycles.get(cycle["id"])} for cycle in cycles]
    endpoints = [{"sid": sid, "reference_apid": apid, "reference_ppid": states[apid]["ppid"], "hwirq": hwirq,
                  "reference_map_lines": states[apid]["map_lines"], "reference_owner_lines": states[apid]["owner_lines"],
                  "access_enable_lines": states[apid]["access_lines"], "target_mmio_events": states[apid]["mmio_events"],
                  "target_transactions": len(states[apid]["transactions"])} for sid, apid, hwirq in ADC5_MULTI_ENDPOINTS]
    non_selected_cycles = sum(not item["selected"] for item in claimed_cycles.values())
    result = {"trace": trace_identity, "trace_file_limit_bytes": limit, "adc5_driver_source_sha256": ADC5_SOURCE_SHA,
            "endpoints": endpoints, "target_mmio_events": target_events, "target_transactions": len(transactions),
            "other_spmi_mmio_events": unrelated_spmi_events, "conversions": accepted,
            "selected_gic513_lifecycles": len(accepted), "selected_eoimode": 1,
            "gic513_lifecycles_total": len(cycles), "other_gic513_lifecycles": len(cycles) - len(accepted),
            "non_selected_adc5_gic513_lifecycles": non_selected_cycles,
            "unrelated_gic513_lifecycles": len(cycles) - len(claimed_cycles),
            "gic513_cycle_classification": classifications, "non_selected_adc5_conversions": non_selected,
            "selected_status1_poll_transactions": 0,
            "non_selected_status1_poll_transactions": sum(x["status1_poll_transactions"] for x in non_selected),
            "polling_contract_scope": "six selected reference conversions",
            "guest_shutdown_trace_line": shutdown[0], "spmi_pdc_gic_reference_delivery_observed": True,
            "polling_fallback_accepted": False, "physical_adc_accuracy_or_latency_verified": False,
            "permanent_irq_quiescence_proven": False}
    if inventory28:
        result["declaration_probe"] = {
            "trace": trace_identity, "trace_file_limit_bytes": limit,
            "adc5_driver_source_sha256": ADC5_SOURCE_SHA, "endpoints": probe_endpoints,
            "revision_reads_total": sum(item["revision_reads"] for item in probe_endpoints),
            "expected_revision_reads_by_sid": ADC5_28_REVISION_COUNTS,
            "additional_sid2_reads_relative_to_17_channel_contract": 3,
            "reference_revision_bytes": [3, 5],
            "count_contract": "one complete channel-parse pass per endpoint; extra revision traffic rejected",
            "transport_status_is_adc_status1": False,
            "guest_shutdown_trace_line": shutdown[0],
            "physical_revision_or_calibration_verified": False,
        }
    return result



def validate_tsens_log(text, configuration, dt_contract):
    """Join unique thermal types to the live DT and two observed providers.

    Thermal class devices in 6.12 have no provider of_node symlink. This is a
    source/DT association, not a claim of exclusive probe or getter ownership.
    """
    config = validate_tsens_configuration(configuration)
    require(type(dt_contract) is dict and dt_contract.get("configuration") == config and
            type(dt_contract.get("controllers")) is list and len(dt_contract["controllers"]) == 2 and
            type(dt_contract.get("zones")) is list and len(dt_contract["zones"]) == 25,
            "TSENS serial requires the same checked DT configuration and inventory")
    records = []
    for line in text.splitlines():
        if TSENS_MARKER not in line:
            continue
        require(line.count(TSENS_MARKER) == 1 and len(line) <= 2048,
                "TSENS serial record is duplicated or oversized")
        payload = line.split(TSENS_MARKER, 1)[1]
        fields = {}
        for token in payload.split(" "):
            key, sep, value = token.partition("=")
            require(sep == "=" and re.fullmatch(r"[a-z][a-z0-9_]*", key) and key not in fields and
                    value and len(value) <= 512 and all(32 < ord(c) < 127 and c != "=" for c in value),
                    "malformed TSENS serial field")
            fields[key] = value
        require(fields.get("record") != "error", "TSENS guest reported a failed observation")
        records.append(fields)
        require(len(records) <= 128, "TSENS serial record budget exceeded")
    cursor = 0

    def take(kind, keys):
        nonlocal cursor
        require(cursor < len(records), "TSENS serial observation is incomplete")
        row = records[cursor]
        cursor += 1
        require(row.get("record") == kind and set(row) == {"record", *keys},
                "TSENS record order or field inventory differs")
        return row

    def unsigned(value):
        require(type(value) is str and re.fullmatch(r"0|[1-9][0-9]*", value) and len(value) <= 20,
                "TSENS numeric field is not canonical unsigned decimal")
        value = int(value)
        require(value <= 0xffffffffffffffff, "TSENS numeric field overflow")
        return value

    def check(step, expected):
        row = take("check", {"step", "actual", "expected"})
        require(row["step"] == step and unsigned(row["actual"]) == expected and
                unsigned(row["expected"]) == expected, "TSENS check failed or changed order")

    row = take("config", TSENS_CONFIG_KEYS)
    observed = {key: row[key] if key == "provenance" else unsigned(row[key]) for key in TSENS_CONFIG_KEYS}
    require(validate_tsens_configuration(observed) == config, "TSENS guest configuration differs")
    check("synthetic-config", 1)
    controllers = []
    for controller in range(2):
        row = take("controller", {"controller", "device_path", "driver", "driver_link",
                                  "of_node", "of_node_link", "phandle"})
        expected = dt_contract["controllers"][controller]
        require(unsigned(row["controller"]) == controller and expected["controller"] == controller and
                row["device_path"].startswith("/sys/devices/platform/") and
                posixpath.normpath(row["device_path"]) == row["device_path"] and
                row["driver"] == "/sys/bus/platform/drivers/qcom-tsens" and
                row["of_node"] == "/sys/firmware/devicetree/base" + expected["node"] and
                posixpath.normpath(posixpath.join(row["device_path"], row["driver_link"])) == row["driver"] and
                posixpath.normpath(posixpath.join(row["device_path"], row["of_node_link"])) == row["of_node"] and
                unsigned(row["phandle"]) == expected["phandle"],
                "TSENS provider binding or live DT identity differs")
        require(row["device_path"] not in [p["device_path"] for p in controllers],
                "TSENS providers share a device")
        controllers.append({**row, "controller": controller, "phandle": expected["phandle"]})
    check("provider-count", 2)
    zones = []
    for seq, (controller, channel, name) in enumerate(TSENS_ZONES):
        row = take("zone", {"controller", "channel", "type", "entry", "device_path", "class_link",
                            "dt_zone_path", "provider_phandle", "mode"})
        expected = dt_contract["zones"][seq]
        require((expected["controller"], expected["channel"], expected["type"]) ==
                (controller, channel, name), "TSENS checked DT ordering differs")
        require(unsigned(row["controller"]) == controller and unsigned(row["channel"]) == channel and
                row["type"] == name and re.fullmatch(r"thermal_zone(?:0|[1-9][0-9]*)", row["entry"]) and
                row["device_path"] == "/sys/devices/virtual/thermal/" + row["entry"] and
                posixpath.normpath(posixpath.join("/sys/class/thermal", row["class_link"])) == row["device_path"] and
                row["dt_zone_path"] == "/sys/firmware/devicetree/base" + expected["node"] and
                unsigned(row["provider_phandle"]) == controllers[controller]["phandle"] and
                row["mode"] == "enabled", "TSENS thermal type or DT provider/channel association differs")
        require(row["entry"] not in [z["entry"] for z in zones], "TSENS thermal class entry is duplicated")
        zones.append({**row, "controller": controller, "channel": channel,
                      "provider_phandle": controllers[controller]["phandle"]})
    check("zone-count", 25)
    samples = []
    for seq, zone in enumerate(zones):
        row = take("sample", {"seq", "controller", "channel", "entry", "type",
                              "temperature_millicelsius", "start_ns", "end_ns"})
        start, end = unsigned(row["start_ns"]), unsigned(row["end_ns"])
        require(unsigned(row["seq"]) == seq and unsigned(row["controller"]) == zone["controller"] and
                unsigned(row["channel"]) == zone["channel"] and row["entry"] == zone["entry"] and
                row["type"] == zone["type"] and unsigned(row["temperature_millicelsius"]) ==
                config["temperature_millicelsius"] and end >= start and
                (not samples or start >= samples[-1]["end_ns"]), "TSENS getter value, identity or time differs")
        samples.append({**row, "seq": seq, "controller": zone["controller"], "channel": zone["channel"],
                        "temperature_millicelsius": config["temperature_millicelsius"],
                        "start_ns": start, "end_ns": end})
    check("sample-count", 25)
    check("complete", 0)
    require(cursor == len(records), "extra TSENS serial observations are not qualified")
    return {"configuration": config, "controllers": controllers, "zones": zones, "samples": samples,
            "zone_count": 25, "explicit_sysfs_read_operations": 25, "checks": 5, "records": len(records),
            "mapping_basis": "unique type + live DT provider/channel + observed provider binding",
            "zone_provider_symlink_assumed": False, "physical_version": None,
            "all_status_valid_requires_same_run_trace": True, "one_to_one_getter_trace_attribution": False,
            "sample_freshness_qualified": False, "physical_temperature_accuracy_qualified": False,
            "irq_delivery_qualified": False, "watchdog_events_qualified": False}


def validate_tsens_trace(path, serial, file_limit=None, *, snapshot=None):
    """Require the universal VALID invariant, including automatic core reads.

    The finite init state below comes from the fixed v2 driver and the explicit
    model reference reset contract. No physical reset or IRQ is inferred.
    Generic writes trace before callback completion; this joins the whole guest.
    """
    config = validate_tsens_configuration(serial["configuration"])
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    mmio = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                      r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    iar = re.compile(r"gicv3_icc_iar1_read GICv3 ICC_IAR1 read cpu 0x([0-9a-f]+) value 0x([0-9a-f]+)")
    minor = (config["version_word"] >> 16) & 0xfff
    expected_status = (1 << 21) | (config["temperature_millicelsius"] // 100)
    states = []
    for _, _, count, _, _ in TSENS_CONTROLLERS:
        states.append({"version_lines": [], "control_lines": [], "events": 0,
                       "registers": {4: 0, 8: 0, 0xc: 0, 0x10: 0xffffffff,
                                     0x14: 0, 0x18: 0, 0x1c: 0xc000ffff},
                       "thresholds": [0x7ff800] * count, "threshold_steps": [0] * count,
                       "mask_cleared": set(),
                       "status_lines": [[] for _ in range(count)]})
    event_count, last_line = 0, 0
    for line_number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "TSENS trace line exceeds its bounded format")
        require("qcom-tsens24xx:" not in line, "TSENS model reported an unsupported access")
        if line.startswith("gicv3_icc_iar1_read"):
            gic = iar.fullmatch(line)
            require(gic is not None, "malformed GIC IAR observation")
            require(int(gic.group(2), 16) & 0xffffff not in {538, 539, 540, 541},
                    "TSENS interrupt delivery is outside this below-trip reference slice")
        match = mmio.fullmatch(line)
        if match is None:
            require("memory_region_ops_read" not in line and "memory_region_ops_write" not in line,
                    "malformed MMIO record prevents complete TSENS STATUS coverage")
            require("qcom-tsens24xx" not in line, "unrecognized TSENS trace record")
            continue
        op, cpu, address, value, size, name = match.groups()
        address, value = int(address, 16), int(value, 16)
        selected = None
        for controller, (tm, srot, count, _, _) in enumerate(TSENS_CONTROLLERS):
            if srot <= address < srot + 0x1ff:
                selected = (controller, "srot", address - srot)
            if tm <= address < tm + 0x1ff:
                selected = (controller, "tm", address - tm)
        if selected is None:
            require(not name.startswith("qcom-tsens24xx"), "TSENS trace leaf has an unknown address")
            continue
        controller, region, offset = selected
        expected_name = ("qcom-tsens24xx-version" if region == "srot" and offset == 0 else
                         "qcom-tsens24xx-srot-control" if region == "srot" and offset == 4 else
                         "qcom-tsens24xx-tm-registers" if region == "tm" and 4 <= offset < 0xe0 else None)
        require(expected_name is not None and name == expected_name and 0 <= int(cpu) < 8 and
                int(size) == 4 and address % 4 == 0 and value <= 0xffffffff,
                "TSENS region, address, alignment or access width differs")
        event_count += 1
        require(event_count <= 16384, "TSENS trace event budget exceeded")
        last_line = line_number
        state = states[controller]
        state["events"] += 1
        count = TSENS_CONTROLLERS[controller][2]
        if region == "srot" and offset == 0:
            require(op == "read" and value == config["version_word"] and not state["version_lines"] and
                    not state["control_lines"], "TSENS VERSION is unknown, changed, written or repeated")
            state["version_lines"].append(line_number)
            continue
        require(len(state["version_lines"]) == 1, "TSENS access preceded explicit VERSION")
        if region == "srot":
            require(op == "read" and value == (1 | (config["boot_enable_mask"] << 3)),
                    "TSENS enable identity changed or control was written")
            state["control_lines"].append(line_number)
            continue
        require(state["control_lines"], "TSENS TM access preceded enabled control check")
        registers = state["registers"]
        if 0xa0 <= offset < 0xe0:
            channel = (offset - 0xa0) // 4
            require(channel < count and op == "read" and value == expected_status,
                    "TSENS STATUS lacks VALID, differs from the synthetic sample, or is outside the DT inventory")
            state["status_lines"][channel].append(line_number)
            continue
        if 0x60 <= offset < 0xa0:
            require((offset - 0x60) // 4 < count and op == "read" and value == 0x7ff,
                    "TSENS critical threshold changed outside this init slice")
            continue
        if 0x20 <= offset < 0x60:
            channel = (offset - 0x20) // 4
            require(channel < count, "TSENS threshold is outside the DT inventory")
            before = state["thresholds"][channel]
            if op == "read":
                require(value == before, "TSENS threshold readback differs")
            else:
                step = state["threshold_steps"][channel]
                high = 850 if (controller, channel) in {(0, 15), (1, 8)} else 900
                expected = (before & ~0xfff) | ((-400) & 0xfff) if step == 0 else (high << 12) | ((-400) & 0xfff)
                require(step < 2 and value == expected and registers[4] == 7,
                        "TSENS threshold write differs from the fixed below-trip initialization")
                state["thresholds"][channel] = value
                state["threshold_steps"][channel] += 1
            continue
        require(offset in registers, "TSENS register is outside this finite initialization contract")
        if op == "read":
            require(value == registers[offset], "TSENS register readback differs from prior writes")
            continue
        before = registers[offset]
        if offset == 4:
            require(before == 0 and value == 7, "TSENS IRQ enable was repeated or deactivated")
        elif offset == 0x1c:
            require(minor > 2 and before == 0xc000ffff and value == 0x4000ffff and registers[4] == 0,
                    "TSENS watchdog mask configuration differs from explicit VERSION branch")
        elif offset == 0x10:
            changed = before ^ value
            require(changed != 0 and changed & (changed - 1) == 0 and value == (before & ~changed),
                    "TSENS uplow mask changed outside one-bit unmask setup")
            bit = changed.bit_length() - 1
            # tsens_set_trips() calls tsens_set_interrupt_v2(enable=true):
            # only unmask. CLEAR 1->0 belongs to enable=false, outside this
            # below-trip initialization path (fixed tsens.c:475-480,780-785).
            require(bit % 16 < count and state["threshold_steps"][bit % 16] == 2 and
                    bit not in state["mask_cleared"],
                    "TSENS unmask is extra, repeated or before its thresholds")
            state["mask_cleared"].add(bit)
        else:
            raise ValueError("TSENS register write is outside this initialization slice")
        registers[offset] = value
    controllers, status = [], []
    for controller, state in enumerate(states):
        tm, _, count, _, _ = TSENS_CONTROLLERS[controller]
        wanted_bits = set(range(count)) | set(range(16, 16 + count))
        expected_mask = 0xffffffff ^ (((1 << count) - 1) | (((1 << count) - 1) << 16))
        require(len(state["version_lines"]) == 1 and state["control_lines"] and
                state["registers"][4] == 7 and state["registers"][0xc] == 0 and
                state["registers"][0x10] == expected_mask and
                state["registers"][0x1c] == (0x4000ffff if minor > 2 else 0xc000ffff) and
                state["mask_cleared"] == wanted_bits and
                all(step == 2 for step in state["threshold_steps"]), "TSENS initialization trace is incomplete")
        controllers.append({"controller": controller, "version_word": config["version_word"],
                            "version_read_lines": state["version_lines"], "control_read_lines": state["control_lines"],
                            "mmio_events": state["events"], "uplow_mask": expected_mask,
                            "critical_mask": state["registers"][0x1c],
                            "watchdog_mask_branch": minor > 2, "irq_enable": 7})
        for channel, lines in enumerate(state["status_lines"]):
            require(lines, "TSENS trace lacks a DT channel's valid STATUS")
            status.append({"controller": controller, "channel": channel, "address": tm + 0xa0 + 4 * channel,
                           "reads": len(lines), "valid_reads": len(lines), "invalid_reads": 0,
                           "first_line": lines[0], "last_line": lines[-1], "raw_status": expected_status,
                           "temperature_millicelsius": config["temperature_millicelsius"]})
    require(len(status) == 25 and last_line < len(raw.decode("utf-8").splitlines()),
            "TSENS trace lacks full coverage or terminal shutdown after its final access")
    return {"trace": trace_identity, "trace_file_limit_bytes": limit, "configuration": config,
            "controllers": controllers, "status_by_sensor": status, "mmio_events": event_count,
            "status_reads": sum(row["reads"] for row in status), "invalid_status_reads": 0,
            "channel_coverage": 25, "all_observed_status_valid": True, "initialization_observed": True,
            "last_tsens_access_line": last_line, "guest_shutdown_trace_line": len(raw.decode("utf-8").splitlines()),
            "physical_version": None, "one_to_one_getter_trace_attribution": False,
            "sample_freshness_qualified": False, "physical_temperature_accuracy_qualified": False,
            "irq_delivery_qualified": False, "watchdog_events_qualified": False}


def validate_cpufreq_log(text, dt_contract):
    require(type(dt_contract) is dict and dt_contract.get("provenance") == "synthetic" and
            dt_contract.get("lut_identity") == 0x534f3031 and dt_contract.get("l3_lut_identity") == 0x44463031 and
            dt_contract.get("xo_hz") == 19200000 and type(dt_contract.get("dcvs_control")) is int and
            dt_contract["dcvs_control"] == 0 and type(dt_contract.get("domains")) is list and
            len(dt_contract["domains"]) == 3 and all(type(row) is dict for row in dt_contract["domains"]),
            "CPUFreq serial requires the checked same-run DT contract")
    records = []
    for physical_line, line in enumerate(text.splitlines(), 1):
        if "TB371FC_CPUFREQ" not in line:
            continue
        require(line.count(CPUFREQ_MARKER) == 1 and len(line.encode("utf-8")) <= 1024,
                "CPUFreq protocol marker is malformed, split or oversized")
        prefix, payload = line.split(CPUFREQ_MARKER, 1)
        require(re.fullmatch(r"(?:\[\s*\d+\.\d+\]\s+)?", prefix) is not None,
                "CPUFreq protocol has an unexpected console prefix")
        fields = {}
        for token in payload.split(" "):
            key, sep, value = token.partition("=")
            require(sep == "=" and re.fullmatch(r"[a-z][a-z0-9_]*", key) and key not in fields and
                    0 < len(value) <= 512 and all(32 < ord(c) < 127 and c != "=" for c in value),
                    "CPUFreq protocol field is malformed")
            fields[key] = value
        require(fields.get("record") != "error", "CPUFreq guest reported a failed observation")
        records.append((physical_line, fields))
        require(len(records) <= 64, "CPUFreq protocol record budget exceeded")
    cursor = 0
    def take(kind, keys):
        nonlocal cursor
        require(cursor < len(records), "CPUFreq protocol is incomplete")
        number, row = records[cursor]
        cursor += 1
        require(row.get("record") == kind and set(row) == {"record", *keys},
                "CPUFreq record order or field set differs")
        return number, row
    def num(value, low=0, high=(1 << 64) - 1):
        require(type(value) is str and re.fullmatch(r"0|[1-9][0-9]*", value),
                "CPUFreq protocol requires an unsigned decimal")
        return cpufreq_integer(int(value), low, high, "CPUFreq protocol value")
    number, row = take("configuration", {"provenance", "lut", "l3_lut", "xo_hz", "dcvs"})
    require(row == {"record": "configuration", "provenance": "synthetic", "lut": str(0x534f3031),
                    "l3_lut": str(0x44463031), "xo_hz": "19200000", "dcvs": "0"},
            "CPUFreq synthetic configuration differs")
    providers = []
    for role, node, driver, phandle_key in (
        ("cpufreq", CPUFREQ_NODE, "qcom-cpufreq-hw", "frequency_phandle"),
        ("l3", CPUFREQ_L3_NODE, "osm-l3", "l3_phandle")):
        number, row = take("provider", {"role", "path", "node", "driver", "phandle"})
        require(row["role"] == role and row["node"] == "/sys/firmware/devicetree/base" + node and
                row["driver"] == "/sys/bus/platform/drivers/" + driver and
                row["path"].startswith("/sys/devices/platform/") and
                posixpath.normpath(row["path"]) == row["path"] and
                num(row["phandle"], 1, 0xfffffffe) == dt_contract.get(phandle_key),
                "CPUFreq/L3 observed provider binding differs")
        providers.append({"role": role, "path": row["path"], "node": row["node"],
                          "driver": row["driver"], "phandle": int(row["phandle"]), "serial_line": number})
    require(providers[0]["path"] != providers[1]["path"], "CPUFreq and L3 provider path alias")
    policies = []
    for domain in range(3):
        number, row = take("policy", {"domain", "policy", "related_mask", "affected_mask",
                                     "driver", "governor", "min_hw", "max_hw"})
        require(num(row["domain"]) == domain and num(row["policy"]) == CPUFREQ_CPUS[domain] and
                num(row["related_mask"]) == CPUFREQ_MASKS[domain] and
                num(row["affected_mask"]) == CPUFREQ_MASKS[domain] and
                row["driver"] == "qcom-cpufreq-hw" and row["governor"] == "performance" and
                num(row["min_hw"]) == CPUFREQ_KHZ[domain][0] and num(row["max_hw"]) == CPUFREQ_KHZ[domain][3],
                "CPUFreq policy topology, driver, governor or bounds differ")
        policies.append({"domain": domain, "policy": int(row["policy"]), "mask": int(row["related_mask"]),
                         "frequency_khz": list(CPUFREQ_KHZ[domain]), "serial_line": number})
        for index, khz in enumerate(CPUFREQ_KHZ[domain]):
            _, freq = take("frequency", {"domain", "index", "khz"})
            require(num(freq["domain"]) == domain and num(freq["index"]) == index and num(freq["khz"]) == khz,
                    "CPUFreq available frequencies are not the four SO01/non-boost OPPs")
        _, edge = take("icc", {"domain", "cpu", "freq_phandle", "opp_phandle",
                              "gem_phandle", "mc_phandle", "l3_phandle"})
        require(num(edge["domain"]) == domain and num(edge["cpu"]) == CPUFREQ_CPUS[domain] and
                num(edge["freq_phandle"]) == dt_contract.get("frequency_phandle") and
                num(edge["opp_phandle"]) == dt_contract["domains"][domain].get("opp_phandle") and
                num(edge["gem_phandle"]) == dt_contract.get("gem_phandle") and
                num(edge["mc_phandle"]) == dt_contract.get("mc_phandle") and
                num(edge["l3_phandle"]) == dt_contract.get("l3_phandle"),
                "live CPU dual ICC/domain/OPP edges differ from the checked DT")
    prepared, previous_end = [], 0
    for domain in range(3):
        number, row = take("prepared", {"domain", "minimum", "maximum", "actual",
                                       "started_ns", "completed_ns", "polls"})
        low = CPUFREQ_KHZ[domain][0]
        start, end = num(row["started_ns"]), num(row["completed_ns"])
        require(num(row["domain"]) == domain and
                all(num(row[k]) == low for k in ("minimum", "maximum", "actual")) and
                previous_end <= start <= end <= start + 3000000000 and 1 <= num(row["polls"]) <= 201,
                "CPUFreq low-state preparation is incomplete or timed out")
        previous_end = end
        prepared.append({"domain": domain, "actual_khz": low, "serial_line": number,
                         "started_ns": start, "completed_ns": end, "polls": int(row["polls"])})
    transitions = []
    for seq, (domain, index) in enumerate(CPUFREQ_SEQUENCE):
        begin_line, begin = take("begin", {"seq", "domain", "index", "khz", "started_ns"})
        started = num(begin["started_ns"])
        wanted = CPUFREQ_KHZ[domain][index]
        require(num(begin["seq"]) == seq and num(begin["domain"]) == domain and num(begin["index"]) == index and
                num(begin["khz"]) == wanted and started >= previous_end, "CPUFreq request sequence differs")
        end_line, done = take("transition", {"seq", "domain", "index", "minimum", "maximum",
                                            "actual", "completed_ns", "polls"})
        ended = num(done["completed_ns"])
        require(num(done["seq"]) == seq and num(done["domain"]) == domain and num(done["index"]) == index and
                all(num(done[k]) == wanted for k in ("minimum", "maximum", "actual")) and
                started <= ended <= started + 3000000000 and 1 <= num(done["polls"]) <= 201,
                "CPUFreq bounds or driver-getter feedback did not reach the requested state")
        feedback = []
        for peer in range(3):
            line, row = take("feedback", {"seq", "domain", "minimum", "maximum", "actual"})
            expected = CPUFREQ_KHZ[peer][index if peer == domain else 0]
            require(num(row["seq"]) == seq and num(row["domain"]) == peer and
                    all(num(row[k]) == expected for k in ("minimum", "maximum", "actual")),
                    "CPUFreq peer domain changed or actual feedback differs")
            feedback.append({"domain": peer, "actual_khz": expected, "serial_line": line})
        transitions.append({"seq": seq, "domain": domain, "index": index, "khz": wanted,
                            "started_ns": started, "completed_ns": ended, "polls": int(done["polls"]),
                            "begin_line": begin_line, "completion_line": end_line, "feedback": feedback})
        previous_end = ended
    complete_line, complete = take("complete", {"policies", "frequencies", "transitions", "feedback"})
    require(complete == {"record": "complete", "policies": "3", "frequencies": "12",
                         "transitions": "6", "feedback": "18"} and cursor == len(records) == 55,
            "CPUFreq complete marker/count/order differs")
    return {"provenance": "synthetic", "records": len(records), "policies": policies, "providers": providers,
            "prepared": prepared, "transitions": transitions, "transition_count": 6, "feedback_count": 18,
            "complete_line": complete_line, "physical_dvfs_verified": False,
            "icc_delivery_requires_same_trace": True, "reset_suspend_or_lmh_irq_verified": False}


def validate_cpufreq_trace(path, serial, file_limit=None, *, snapshot=None):
    """Consume every CPUFreq/DF01 access and join a unique final six-request sequence.

    Generic write traces precede callback completion. Request, L3 vote, later
    DOMAIN_STATE reads and the successful serial consumer qualify one reference
    run together; these records do not measure effective L3/DDR clocks.
    """
    require(type(serial) is dict and type(serial.get("transition_count")) is int and
            serial["transition_count"] == 6 and type(serial.get("transitions")) is list and
            len(serial["transitions"]) == 6 and all(
                type(row) is dict and all(type(row.get(key)) is int for key in ("seq", "domain", "index", "khz")) and
                (row["seq"], row["domain"], row["index"], row["khz"]) ==
                (seq, domain, index, CPUFREQ_KHZ[domain][index])
                for seq, ((domain, index), row) in enumerate(zip(CPUFREQ_SEQUENCE, serial["transitions"]))),
            "CPUFreq MMIO requires the complete serial transition contract")
    raw, trace_identity, limit = qualified_trace_snapshot(path, file_limit, snapshot)
    mmio = re.compile(r"memory_region_ops_(read|write) cpu (-?\d+) mr 0x[0-9a-f]+ "
                      r"addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size (\d+) name '([^']*)'")
    iar = re.compile(r"gicv3_icc_iar1_read GICv3 ICC_IAR1 read cpu 0x([0-9a-f]+) value 0x([0-9a-f]+)")
    states = [{"index": 0, "enable": [], "dcvs": [], "lut": [], "feedback": [], "events": 0}
              for _ in range(3)]
    requests, l3_writes, l3_lut, l3_enable = [], [], [], []
    l3_index, target_events, counter_reads = 0, 0, 0
    for number, line in enumerate(raw.decode("utf-8", errors="strict").splitlines(), 1):
        require(len(line) <= 4096, "CPUFreq trace line exceeds its bounded format")
        require("qcom-cpufreq-hw-epss:" not in line and "qcom-devfreq-fw:" not in line,
                "CPUFreq/L3 model rejected an access")
        if line.startswith("gicv3_icc_iar1_read"):
            match = iar.fullmatch(line)
            require(match is not None and int(match.group(2), 16) & 0xffffff not in {62, 63, 51},
                    "LMH interrupt delivery is outside this unthrottled reference slice")
        match = mmio.fullmatch(line)
        if match is None:
            require("memory_region_ops_read" not in line and "memory_region_ops_write" not in line and
                    "qcom-cpufreq-hw-epss" not in line and "qcom-devfreq-fw" not in line,
                    "malformed MMIO prevents complete CPUFreq/L3 coverage")
            continue
        op, cpu, address, value, size, name = match.groups()
        cpu, address, value, size = int(cpu), int(address, 16), int(value, 16), int(size)
        is_l3 = 0x18590000 <= address < 0x18591000
        domain = (address - 0x18591000) // 0x1000 if 0x18591000 <= address < 0x18594000 else None
        if not is_l3 and domain is None:
            require(not name.startswith(("qcom-cpufreq-hw-epss", "qcom-devfreq-fw")),
                    "CPUFreq/L3 trace leaf has an unknown address")
            continue
        require(0 <= cpu < 8 and size == 4 and address % 4 == 0 and value <= 0xffffffff,
                "CPUFreq/L3 access width, alignment, CPU or value differs")
        target_events += 1
        require(target_events <= 65536, "CPUFreq/L3 trace event budget exceeded")
        offset = address - (0x18590000 if is_l3 else 0x18591000 + domain * 0x1000)
        if is_l3:
            expected_name = ("qcom-devfreq-fw-enable" if offset == 0 else
                             "qcom-devfreq-fw-frequency-table" if 0x100 <= offset < 0x1a0 else
                             "qcom-devfreq-fw-performance" if offset == 0x320 else None)
            require(name == expected_name and expected_name is not None,
                    "L3 access is not its sparse SM8250 +0x320 interface")
            if offset == 0:
                require(op == "read" and value == 1 and not l3_enable, "L3 ENABLE is not one enabled probe read")
                l3_enable.append(number)
            elif 0x100 <= offset < 0x1a0:
                row = (offset - 0x100) // 4
                require(op == "read" and l3_enable and row == len(l3_lut) < 5 and
                        value == ((1 << 30) | (16, 32, 64, 96)[min(row, 3)]),
                        "DF01 source LUT probe/duplicate terminator differs")
                l3_lut.append(number)
            elif op == "write":
                require(len(l3_lut) == 5 and 0 <= value < 4, "L3 request preceded its valid source table")
                l3_index = value
                l3_writes.append({"line": number, "index": value, "cpu": cpu})
            else:
                require(value == l3_index, "L3 request readback differs")
            continue
        state = states[domain]
        state["events"] += 1
        names = {0: "enable", 0x20: "domain-state", 0xb0: "dcvs-control",
                 0x308: "interrupt-clear", 0x30c: "interrupt-status", 0x320: "performance-state"}
        leaf = ("frequency-lut" if 0x100 <= offset < 0x1a0 else
                "voltage-lut" if 0x200 <= offset < 0x2a0 else
                "core-counters" if 0x3c8 <= offset < 0x3c8 + 4 * (4, 3, 1)[domain] else names.get(offset))
        require(leaf is not None and name == "qcom-cpufreq-hw-epss-" + leaf,
                "CPUFreq sparse leaf or domain address differs; shared DCVS forbids per-core PERF writes")
        if offset == 0:
            require(op == "read" and value == 1 and not state["enable"], "CPUFreq ENABLE probe differs")
            state["enable"].append(number)
        elif offset == 0xb0:
            require(op == "read" and value == 0 and state["enable"] and not state["dcvs"],
                    "CPUFreq DCVS control must be explicitly known shared zero")
            state["dcvs"].append(number)
        elif leaf in ("frequency-lut", "voltage-lut"):
            index = len(state["lut"])
            row, voltage = index // 2, index % 2
            require(op == "read" and state["dcvs"] and row < 5 and
                    offset == (0x200 if voltage else 0x100) + 4 * row and
                    value == ((750, 800, 900, 1000)[min(row, 3)] if voltage else
                              (1 << 30) | (4 << 16) | CPUFREQ_LVALS[domain][min(row, 3)]),
                    "SO01 non-boost frequency/voltage LUT order or terminator differs")
            state["lut"].append(number)
        elif offset == 0x320:
            require(len(state["lut"]) == 10 and 0 <= value < 4, "CPU request preceded its source-qualified table")
            if op == "write":
                before = [item["index"] for item in states]
                state["index"] = value
                requests.append({"line": number, "domain": domain, "index": value, "cpu": cpu,
                                 "before": before, "after": [item["index"] for item in states]})
            else:
                require(value == state["index"], "CPU PERF request readback differs")
        elif offset == 0x20:
            require(op == "read" and state["enable"] and value == CPUFREQ_LVALS[domain][state["index"]],
                    "DOMAIN_STATE does not independently report the unthrottled requested SO01 rate")
            state["feedback"].append({"line": number, "lval": value, "cpu": cpu})
        elif leaf == "core-counters":
            require(op == "read" and state["enable"], "CPU counter access differs")
            counter_reads += 1
        elif offset == 0x308:
            require((op == "read" and value == 0) or (op == "write" and value in (0, 4)),
                    "LMH clear access differs")
        elif offset == 0x30c:
            require(op == "read" and value == 0, "unexpected LMH status in the unthrottled profile")
        else:
            raise ValueError("unclassified CPUFreq access")
    require(len(l3_enable) == 1 and len(l3_lut) == 5 and all(
        len(state["enable"]) == len(state["dcvs"]) == 1 and len(state["lut"]) == 10
        for state in states), "CPUFreq/L3 probe observations are incomplete")
    require(len(requests) >= 6, "CPUFreq selected requests are missing")
    candidates = [i for i in range(len(requests) - 5)
                  if [(r["domain"], r["index"]) for r in requests[i:i + 6]] == list(CPUFREQ_SEQUENCE) and
                  requests[i]["before"] == [0, 0, 0]]
    require(candidates == [len(requests) - 6],
            "CPUFreq six selected requests must be one unique final sequence after all domains are low")
    selected = requests[-6:]
    start_line = selected[0]["line"]
    require(all(any(row["line"] < start_line and row["lval"] == CPUFREQ_LVALS[d][0]
                    for row in state["feedback"]) for d, state in enumerate(states)),
            "each prepared low state needs real DOMAIN_STATE evidence")
    selected_results = []
    for seq, request in enumerate(selected):
        end = selected[seq + 1]["line"] if seq + 1 < 6 else trace_identity["line_count"]
        votes = [row for row in l3_writes if request["line"] < row["line"] < end]
        peak = max(CPUFREQ_PEAKS[d][index][1] for d, index in enumerate(request["after"]))
        requested_hz = peak * 1000 // 32
        expected_l3 = next((i for i, hz in enumerate((307200000, 614400000, 1228800000, 1843200000))
                            if hz >= requested_hz), 3)
        if not (votes and all(row["index"] == expected_l3 for row in votes)):
            # Reuse the already qualified snapshot and parsed request window.
            # These writes precede callback return; their values do not prove
            # a sync-floor cause or an effective hardware clock.
            counts = [0, 0, 0, 0]
            for row in votes:
                counts[row["index"]] += 1
            sample = votes if len(votes) <= 16 else votes[:8] + votes[-8:]
            diagnostic = {
                "schema": "tb371fc-cpufreq-l3-failed-window-v1",
                "reason": "no_l3_write" if not votes else "unexpected_l3_index",
                "seq": seq, "cpu_request": request, "end_exclusive": end,
                "aggregate_peak_kBps": peak, "derived_request_hz": requested_hz,
                "expected_l3_index": expected_l3,
                "l3_write_count": len(votes), "l3_index_counts": counts,
                "l3_mismatching_write_count": len(votes) - counts[expected_l3],
                "l3_sample_limit": 16, "l3_writes_sample": sample,
                "l3_samples_complete": len(votes) <= 16,
                "l3_omitted_write_count": len(votes) - len(sample),
                "l3_first_unexpected": next(
                    (row for row in votes if row["index"] != expected_l3), None),
                "trace": trace_identity, "trace_file_limit_bytes": limit,
                "target_events": target_events,
                "line_numbering": "one-based validator splitlines ordinal",
                "diagnostic_message_max_bytes": 4096,
                "generic_writes_precede_callback_return": True,
                "sync_floor_cause_proven": False, "effective_l3_clock_verified": False,
                "qualified": False,
            }
            failure = ("selected CPU transition lacks the derived L3 request; "
                       "unresolved ICC sync floor is not a pass")
            message = failure + "; diagnostic=" + json.dumps(
                diagnostic, sort_keys=True, separators=(",", ":"))
            require(len(message.encode("ascii")) <= 4096,
                    failure + "; diagnostic exceeds 4096-byte limit")
            raise ValueError(message)
        feedback = []
        for domain, index in enumerate(request["after"]):
            observed = [row for row in states[domain]["feedback"]
                        if votes[-1]["line"] < row["line"] < end and row["lval"] == CPUFREQ_LVALS[domain][index]]
            require(observed, "selected CPU transition lacks later DOMAIN_STATE feedback for every domain")
            feedback.append({"domain": domain, "lval": CPUFREQ_LVALS[domain][index],
                             "first_line": observed[0]["line"], "last_line": observed[-1]["line"],
                             "reads": len(observed)})
        selected_results.append({"seq": seq, "domain": request["domain"], "index": request["index"],
                                 "request_line": request["line"], "end_exclusive": end,
                                 "peak_kBps": peak, "l3_requested_hz": requested_hz,
                                 "l3_index": expected_l3, "l3_vote_lines": [row["line"] for row in votes],
                                 "domain_state_feedback": feedback})
    return {"provenance": "synthetic", "trace": trace_identity,
            "trace_file_limit_bytes": limit, "target_events": target_events,
            "cpu_probe_lut_reads": 30, "l3_probe_lut_reads": 5,
            "selected_transition_count": 6, "selected": selected_results,
            "unselected_request_count": len(requests) - 6,
            "unselected_l3_write_count": sum(row["line"] < start_line for row in l3_writes),
            "unselected_l3_indices": sorted({row["index"] for row in l3_writes if row["line"] < start_line}),
            "domain_state_reads": [len(state["feedback"]) for state in states], "counter_reads": counter_reads,
            "shutdown_line": trace_identity["line_count"],
            "scope": "same-run unique final request/vote/feedback sequence; generic writes precede callback return",
            "ddr_traffic_verified": False, "effective_l3_clock_verified": False,
            "physical_dvfs_verified": False, "lmh_irq_delivery_verified": False}


def validate_profile_run(text, profile, pdc_trace=None, pdc_trace_limit=None, *, trace_snapshot=None,
                         tsens_configuration=None, tsens_dt_contract=None, cpufreq_dt_contract=None):
    require(profile in PROFILE_MODELS, "unknown runtime profile")
    result = validate_run_log(text)
    require(("TB371FC_ADC5_28_INVENTORY_V1" in text) == (profile in ADC5_28_PROFILES),
            "28-channel inventory marker/profile association differs")
    require((TSENS_MARKER in text) == (profile in TSENS_PROFILES), "TSENS marker/profile association differs")
    require((CPUFREQ_MARKER in text) == (profile == CPUFREQ_PROFILE),
            "CPUFreq marker/profile association differs")
    if profile in PDC_PROFILES:
        links = validate_pdc_log(text)
        require(pdc_trace is not None, "PDC runtime requires its same-run MMIO trace")
        if trace_snapshot is None:
            trace_snapshot = read_pdc_trace(pdc_trace)[0]
        trace = validate_pdc_trace(pdc_trace, pdc_trace_limit, snapshot=trace_snapshot)
        result.update(links, pdc_mmio=trace, pdc_ram_shim_retained=False)
    if profile in LLCC_PROFILES:
        result.update(validate_llcc_log(text), llcc_mmio=validate_llcc_trace(pdc_trace, pdc_trace_limit,
                                                                         snapshot=trace_snapshot))
    if profile == ADC5_PROFILE:
        adc5 = validate_adc5_log(text)
        result.update(adc5_events=adc5, adc5_event_trace=validate_adc5_trace(pdc_trace, adc5, pdc_trace_limit,
                                                                         snapshot=trace_snapshot))
    if profile in ADC5_MULTI_PROFILES:
        adc5 = validate_adc5_multi_log(text)
        trace = validate_adc5_multi_trace(pdc_trace, adc5, pdc_trace_limit,
                                         snapshot=trace_snapshot, inventory28=profile in ADC5_28_PROFILES)
        if profile in ADC5_28_PROFILES:
            result.update(adc5_28_inventory=validate_adc5_28_inventory(text, adc5),
                          adc5_28_probe_trace=trace.pop("declaration_probe"))
        result.update(adc5_multi_events=adc5, adc5_multi_event_trace=trace)
    if profile in TSENS_PROFILES:
        tsens = validate_tsens_log(text, tsens_configuration, tsens_dt_contract)
        result.update(tsens_reference=tsens, tsens_reference_trace=validate_tsens_trace(
            pdc_trace, tsens, pdc_trace_limit, snapshot=trace_snapshot))
    if profile == CPUFREQ_PROFILE:
        require("Linux version " + CPUFREQ_RELEASE + " " in text,
                "CPUFreq run must observe the separately qualified icc1 kernel release")
        cpu = validate_cpufreq_log(text, cpufreq_dt_contract)
        retained_complete = [number for number, line in enumerate(text.splitlines(), 1)
                             if MARKER + "step=complete actual=0 expected=0" in line]
        require(len(retained_complete) == 1 and cpu["complete_line"] > retained_complete[0],
                "CPUFreq completion must follow the retained 184-check completion")
        result.update(cpufreq_reference=cpu, cpufreq_reference_trace=validate_cpufreq_trace(
            pdc_trace, cpu, pdc_trace_limit, snapshot=trace_snapshot))
    return result


def pdc_trace_file_limit():
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    return min([PDC_TRACE_MAX_BYTES] + [x for x in (soft, hard) if x != resource.RLIM_INFINITY])


def verify_qemu_identity(qemu, qemu_source, guard_path, *, qemu_raw=None, guard_raw=None,
                         artifact_contract=None):
    """Reject a different executable, source checkout, board file or guard.

    The run path supplies bytes already read from its private executable fd and
    a single guard read, so verification and execution cannot select different
    file versions. An explicit contract may select either reviewed fixed guard;
    without one, the original guard remains mandatory. The optional path reads
    keep this helper useful in isolation.
    """
    qemu_raw = read_verified_bytes(qemu) if qemu_raw is None else qemu_raw
    guard_raw = read_verified_bytes(guard_path) if guard_raw is None else guard_raw
    board_raw = read_verified_bytes(qemu_source / "hw/arm/lenovo-tb371fc.c")
    identities = {"qemu": {"sha256": sha(qemu_raw), "bytes": len(qemu_raw)},
                  "model_only_guard": {"sha256": sha(guard_raw), "bytes": len(guard_raw)},
                  "qemu_board_source": {"sha256": sha(board_raw), "bytes": len(board_raw)}}
    selected = (validate_qemu_contract(artifact_contract["contract"])
                if artifact_contract is not None else None)
    qemu_sha = selected["qemu_sha256"] if selected else QEMU_SHA
    source_commit = selected["source_commit"] if selected else QEMU_SOURCE_COMMIT
    board_sha = selected["board_sha256"] if selected else QEMU_BOARD_SHA
    require(identities["qemu"]["sha256"] == qemu_sha, "QEMU artifact digest differs from pinned checkpoint")
    if selected:
        require(identities["qemu"]["bytes"] == selected["qemu_bytes"],
                "QEMU artifact size differs from selected contract")
    guard_sha = selected["model_only_sha256"] if selected else MODEL_ONLY_SHA
    require(identities["model_only_guard"]["sha256"] == guard_sha,
            "canonical model-only guard digest differs from selected checkpoint")
    require(identities["qemu_board_source"]["sha256"] == board_sha,
            "QEMU TB371FC board source differs from pinned checkpoint")
    commit = subprocess.run(["git", "-C", str(qemu_source), "rev-parse", "HEAD"],
                            check=True, capture_output=True, text=True, timeout=10).stdout.strip()
    require(commit == source_commit, "QEMU source commit differs from pinned checkpoint")
    if selected:
        tree = subprocess.run(["git", "-C", str(qemu_source), "rev-parse", "HEAD^{tree}"],
                              check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        require(tree == selected["source_tree"], "QEMU source tree differs from selected contract")
        identities.update(qemu_source_tree=tree, qemu_artifact_contract=artifact_contract)
    return dict(identities, qemu_source_commit=commit)


def descriptor_path(fd):
    return f"/proc/self/fd/{fd}"


def fd_bytes(fd):
    with os.fdopen(os.dup(fd), "rb") as stream:
        stream.seek(0)
        return stream.read()


def snapshot_file(source, target, mode):
    """Copy one source into a private target and retain its no-follow fd."""
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    target.chmod(mode)
    return os.open(target, os.O_RDONLY | os.O_NOFOLLOW)


def snapshot_artifacts(source, out, expected):
    """Copy launch inputs into a run-private directory and retain stable fds.

    QEMU opens descriptor paths, not these mutable directory entries.  The
    descriptors therefore bind execution and later checks to the copied inodes
    even if a path is replaced and restored around the subprocess boundary.
    """
    launch = out / "launch-artifacts"
    launch.mkdir(mode=0o700)
    snapshots = {}
    try:
        for name, wanted in expected.items():
            require(identity(source / name) == wanted, "build artifact changed: " + name)
            target = launch / name
            fd = snapshot_file(source / name, target, 0o400)
            snapshots[name] = {"path": target, "fd": fd, "expected": wanted,
                               "identity": os.fstat(fd)}
    except Exception:
        for item in snapshots.values():
            os.close(item["fd"])
        raise
    return snapshots


def snapshot_qemu(source, out):
    """Privately copy the executable before validating and executing those bytes."""
    executable_dir = out / "executable"
    executable_dir.mkdir(mode=0o700)
    target = executable_dir / "qemu"
    fd = snapshot_file(source, target, 0o500)
    return {"path": target, "fd": fd, "identity": os.fstat(fd)}


def verify_snapshots(snapshots):
    for name, item in snapshots.items():
        path, fd = item["path"], item["fd"]
        st = path.stat(follow_symlinks=False)
        opened = os.fstat(fd)
        require((st.st_dev, st.st_ino) == (opened.st_dev, opened.st_ino),
                "snapshot path was replaced: " + name)
        raw = fd_bytes(fd)
        item["identity"] = {"sha256": sha(raw), "bytes": len(raw)}
        require(item["identity"]["sha256"] == item["expected"]["sha256"],
                "launch artifact bytes changed: " + name)


def command(qemu, artifacts, diagnostic_log=None, artifact_paths=None, *, profile=PROFILE, pdc_trace=None,
            tsens_configuration=None, ufs_disk=None, usb_reference=False, usb_model_input=None,
            native_qce_bwmon=False, native_qce_smmu_sid=None, native_mdss=False,
            native_qfprom_word_reference=None, native_videocc=False):
    require(profile in PROFILE_MODELS, "unsupported command profile")
    ufs_reference_configuration(ufs_disk is not None, profile)
    native = native_qbw_configuration(native_qce_bwmon, profile, usb=usb_reference,
                                       ufs=ufs_disk is not None, model_inputs=usb_model_input is not None,
                                       sid=native_qce_smmu_sid, native_mdss=native_mdss)
    mdss = native_mdss_configuration(native_mdss, profile, native_qce_bwmon=native is not None)
    qfprom = native_qfprom_word_configuration(native_qfprom_word_reference, profile,
                                             native_mdss=mdss is not None)
    videocc = native_videocc_configuration(native_videocc, profile, native_mdss=mdss is not None)
    usb_reference_configuration(usb_reference, profile, native_qce_bwmon=native is not None,
                                native_mdss=native_mdss)
    usb_model_input_configuration(usb_model_input is not None, profile,
                                  usb_reference=usb_reference, ufs_reference=ufs_disk is not None)
    require((pdc_trace is not None) == (profile in PDC_PROFILES), "PDC profile requires its own trace output")
    if profile in TSENS_PROFILES:
        tsens_configuration = validate_tsens_configuration(tsens_configuration)
    else:
        require(tsens_configuration is None, "TSENS launch inputs cannot be applied to an old profile")
    # Bind the supplied QEMU-only DT to the stock-declared route. This is
    # the model's existing default, not the retained mainline fixture's PPI10.
    machine = ("tb371fc,hyp-timer-ppi=12,geni-i2c-enabled=on,ctn730-reference=on,ktz8866-reference=on,"
               "tfa9894-reference=on,mm8013-reference=on,smb1396-reference=on,kbd-hid-reference=on,"
               "nb7vpq904m-reference=on,ps5169-reference=on,ps5169-stock-seq=on,dio4480-reference=on,"
               "spmi-profile=reference,pmic-io-reference=on,pon-pshold-reference=on,adc5-reference=on,"
               "usb-reference=on,sdcc2-reference=on,psci-cpuidle-reference=on,rpmh-profile=reference")
    if native is not None:
        machine += (",qce-native-hash-reference=on,qce-sha256-reference-sid=" +
                    str(native["qce_smmu_sid"]) + ",bwmon-control-plane=on")
    if qfprom is not None:
        machine += ",qfprom-gpu-enabled=on,qfprom-gpu-speed-bin-word=" + qfprom["word_literal"]
    append = ("console=ttyMSM0,115200 earlycon=qcom_geni,0xa90000 keep_bootcon rdinit=/init loglevel=7 "
              "initcall_blacklist=qcom_llcc_driver_init,tsens_driver_init,disp_cc_sm8250_driver_init,"
              "gpu_cc_sm8250_driver_init,video_cc_sm8250_driver_init,ufs_qcom_pltform_init,"
              "dwc3_qcom_driver_init,qpnp_tm_driver_init,sdhci_msm_driver_init,"
              "genpd_power_off_unused,alsa_sound_last_init,clk_disable_unused")
    if profile in LLCC_PROFILES:
        append = append.replace("initcall_blacklist=qcom_llcc_driver_init,", "initcall_blacklist=", 1)
    if profile in TSENS_PROFILES:
        append = append.replace("initcall_blacklist=tsens_driver_init,", "initcall_blacklist=", 1)
    if profile in ADC5_MULTI_PROFILES:
        # Submit whole printk records and hand earlycon over to the real console.
        append = append.replace(" keep_bootcon ", " ", 1) + " printk.devkmsg=on"
    if ufs_disk is not None:
        append = append.replace("ufs_qcom_pltform_init,", "", 1)
    if usb_reference:
        require(append.count("dwc3_qcom_driver_init,") == 1, "USB blacklist item differs")
        append = append.replace("dwc3_qcom_driver_init,", "", 1)
    if mdss is not None:
        require(append.count("disp_cc_sm8250_driver_init,") == 1, "DISPCC blacklist item differs")
        append = append.replace("disp_cc_sm8250_driver_init,", "", 1)
    if videocc is not None:
        require(append.count("video_cc_sm8250_driver_init,") == 1, "VIDEOCC blacklist item differs")
        append = append.replace("video_cc_sm8250_driver_init,", "", 1)
    if diagnostic_log:
        append += " initcall_debug ignore_loglevel"
    paths = artifact_paths or {name: artifacts / name for name in ("Image", "consumer.dtb", "initramfs.cpio.gz")}
    argv = [str(qemu), "-machine", machine, "-accel", "tcg,thread=single", "-smp", "8", "-m", "8G",
            "-kernel", str(paths["Image"]), "-dtb", str(paths["consumer.dtb"]),
            "-initrd", str(paths["initramfs.cpio.gz"]), "-append", append,
            "-global", "qcom-gpu-cx-gdsc.boot-collapsed-reference=off",
            "-global", "qcom-sm8250-geni-hs.enabled-reference=on",
            "-global", "mm8013-reference.raw-samples=", "-display", "none", "-serial", "stdio",
            "-monitor", "none", "-no-reboot"]
    if mdss is not None:
        for value in NATIVE_MDSS_GLOBALS:
            argv += ["-global", value]
    if videocc is not None:
        for value in NATIVE_VIDEOCC_GLOBALS:
            argv += ["-global", value]
    if profile in PDC_PROFILES:
        trace_flags = ("unimp,guest_errors,trace:memory_region_ops_read,trace:memory_region_ops_write,"
                       "trace:qemu_system_shutdown_request")
        if profile in (ADC5_PROFILE, *ADC5_MULTI_PROFILES):
            trace_flags += "," + ",".join("trace:" + name for name in ADC5_GIC_TRACE)
        argv += ["-global", "qcom-pdc.reference-version=0x20000", "-d",
                 trace_flags,
                 "-D", str(pdc_trace)]
        if profile in LLCC_PROFILES:
            argv += ["-global", "qcom-sm8250-llcc.enabled-reference=on"]
    elif diagnostic_log:
        argv += ["-d", "unimp,guest_errors", "-D", str(diagnostic_log)]
    if profile in TSENS_PROFILES:
        argv += ["-global", "qcom-tsens24xx.enabled-reference=on",
                 "-global", f"qcom-tsens24xx.reference-version={tsens_configuration['version_word']}",
                 "-global", "qcom-tsens24xx.reference-temperature-millicelsius=" +
                 str(tsens_configuration["temperature_millicelsius"]),
                 "-global", "qcom-tsens24xx.reference-boot-enable-mask=" +
                 str(tsens_configuration["boot_enable_mask"])]
    if profile == CPUFREQ_PROFILE:
        argv += ["-global", "qcom-cpufreq-hw-epss.enabled-reference=on",
                 "-global", "qcom-cpufreq-hw-epss.reference-lut-identity=0x534f3031",
                 "-global", "qcom-cpufreq-hw-epss.reference-dcvs-control=0",
                 "-global", "qcom-cpufreq-hw-epss.reference-boot-perf-index=0",
                 "-global", "qcom-devfreq-fw.enabled-reference=on",
                 "-global", "qcom-devfreq-fw.reference-boot-perf-index=0"]
    if ufs_disk is not None:
        argv += ["-blockdev", json.dumps({"driver": "file", "node-name": "ufs-reference-file",
                                         "filename": str(ufs_disk)}),
                 "-blockdev", "driver=raw,node-name=ufs-reference-disk,file=ufs-reference-file",
                 "-device", "ufs-lu,bus=ufs0,drive=ufs-reference-disk,lun=0"]
    if usb_model_input is not None:
        argv += ["-global", "ps5169-reference.handoff-file=" + str(usb_model_input),
                 "-global", "ps5169-reference.firmware-powered=on",
                 "-global", "dio4480-reference.firmware-powered=on"]
    return argv


def bind_command_descriptors(argv, executable, snapshots):
    """Substitute validated private paths with their already-bound descriptors."""
    bound = list(argv)
    require(bound[0] == str(executable["path"]), "guard changed the validated QEMU executable")
    bound[0] = descriptor_path(executable["fd"])
    for flag, name in (("-kernel", "Image"), ("-dtb", "consumer.dtb"),
                       ("-initrd", "initramfs.cpio.gz")):
        at = bound.index(flag)
        require(bound[at + 1] == str(snapshots[name]["path"]),
                "guard changed the validated launch input: " + name)
        bound[at + 1] = descriptor_path(snapshots[name]["fd"])
    return bound


def run_guest(args):
    firmware_options = native_venus_firmware_options(
        getattr(args, "native_venus_firmware_inputs", False),
        getattr(args, "native_venus_firmware_directory", None),
        native_venus=getattr(args, "native_venus", False))
    if firmware_options:
        _native_venus_firmware_isolation(args.output, args.native_venus_firmware_directory,
                                        (args.artifacts, args.qemu_source))
    require(getattr(args, "venus_core_inputs", False) is False,
            "Venus input-only mode has no guest runtime or native qualification")
    out, artifacts = output_dir(args.output), args.artifacts.resolve()
    record = {"guest_checks_completed": False, "guest_kernel_boot_observed": False,
              "guest_pid1_observed": False,
              "host_hardware_forwarding": False}
    snapshots = {}
    executable = None
    pdc_trace = None
    observations = {}
    cpufreq_bundle_raw = None
    ufs_fixture = None
    ufs_sources_verified = False
    usb_config = usb_plan = None
    usb_input = None
    usb_sources_verified = False
    native_config = native_plan = native_capture = native_probe = None
    native_sources_verified = False
    mdss_config = mdss_plan = mdss_whole = mdss_capture = None
    mdss_sources_verified = False
    qfprom_config = qfprom_capture = qfprom_source = None
    qfprom_retention_failed = False
    videocc_config = videocc_capture = videocc_source = None
    videocc_retention_failed = False
    extract_config = extract_capture = extract_observation = None
    extract_retention_failed = False
    trace_window_config = trace_window_capture = trace_window_observation = trace_window_serial_capture = None
    trace_window_retention_failed = False
    trace_window_options = {}
    venus_config = venus_plan = venus_capture = venus_observation = venus_serial_capture = None
    venus_retention_failed = False
    firmware_capture = None
    firmware_retention_failed = False
    build_record = None
    qfprom_options = {}
    videocc_options = {}
    try:
        contract_path = getattr(args, "qemu_contract", None)
        contract_sha = getattr(args, "qemu_contract_sha256", None)
        require((contract_path is None) == (contract_sha is None),
                "--qemu-contract and --qemu-contract-sha256 are required together")
        artifact_contract = (read_qemu_contract(contract_path, contract_sha)
                             if contract_path is not None else None)
        build_record = json.loads((artifacts / "build.json").read_text(), object_pairs_hook=unique_json_fields)
        require(build_record.get("build_completed") is True, "successful separate build record required")
        profile = build_record["profile"]
        require(profile in PROFILE_MODELS, "build profile identity differs")
        record["profile"] = profile
        venus_config = bind_native_venus(
            getattr(args, "native_venus", False), profile, build_record,
            native_mdss=getattr(args, "native_mdss", False), native_qce_bwmon=getattr(args, "native_qce_bwmon", False),
            usb_reference=getattr(args, "usb_reference", False), ufs_reference=getattr(args, "ufs_reference", False),
            usb_model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
            sid=getattr(args, "native_qce_smmu_sid", None), native_videocc=getattr(args, "native_videocc", False),
            memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False),
            memory_extract=getattr(args, "l3_icc_memory_snapshot_extract", False),
            firmware_inputs=getattr(args, "native_venus_firmware_inputs", False))
        venus_options = {"native_venus": True} if venus_config is not None else {}
        if venus_config is not None:
            venus_configurations = native_venus_base_configurations(
                build_record["native_venus_compile_headers"], venus_config["qce_smmu_sid"])
            for segment, key in (("usb", "usb_reference_configuration"), ("qbw", "native_qce_bwmon_configuration"),
                                 ("mdss", "native_mdss_configuration")):
                require(same_json(build_record.get(key), venus_configurations[segment]),
                        "native Venus build/run base configuration differs")
        ufs_config = bind_ufs_reference_configuration(
            getattr(args, "ufs_reference", False), profile, build_record)
        if ufs_config is not None:
            record["ufs_reference_configuration"] = ufs_config
        native_config = (venus_configurations["qbw"] if venus_config is not None else bind_native_qbw(
            getattr(args, "native_qce_bwmon", False), profile, build_record,
            usb=getattr(args, "usb_reference", False), ufs=getattr(args, "ufs_reference", False),
            model_inputs=getattr(args, "usb_synthetic_model_inputs", False),
            sid=getattr(args, "native_qce_smmu_sid", None),
            native_mdss=getattr(args, "native_mdss", False)))
        if native_config is not None:
            require(type(args.timeout) is int and args.timeout == 600,
                    "native QCE/BWMON retains the required outer 600-second deadline")
            record["native_qce_bwmon_configuration"] = native_config
        mdss_config = (venus_configurations["mdss"] if venus_config is not None else bind_native_mdss(
            getattr(args, "native_mdss", False), profile, build_record,
            native_qce_bwmon=native_config is not None))
        if mdss_config is not None:
            record["native_mdss_configuration"] = mdss_config
        qfprom_value = getattr(args, "native_qfprom_word_reference", None)
        qfprom_config = bind_native_qfprom_word(qfprom_value, profile, build_record,
                                               native_mdss=mdss_config is not None)
        qfprom_options = {"native_qfprom_word_reference": qfprom_value} if qfprom_config is not None else {}
        if qfprom_config is not None:
            record["native_qfprom_word_reference"] = qfprom_config
        videocc_config = bind_native_videocc(getattr(args, "native_videocc", False), profile, build_record,
                                              native_mdss=mdss_config is not None)
        videocc_options = {"native_videocc": True} if videocc_config is not None else {}
        if videocc_config is not None:
            require(artifact_contract is not None, "native VIDEOCC requires an explicit QEMU artifact contract")
            record["native_videocc_configuration"] = videocc_config
        diagnostic_options = l3_icc_input_options(
            getattr(args, "l3_icc_diagnostic_inputs", False), getattr(args, "l3_icc_memory_snapshot_inputs", False))
        require(not diagnostic_options or (profile == CPUFREQ_PROFILE and mdss_config is not None),
                "L3 ICC diagnostic input run requires CPUFreq and native MDSS")
        extract_config = bind_l3_icc_memory_extract(
            getattr(args, "l3_icc_memory_snapshot_extract", False), profile, build_record, artifacts,
            memory_inputs=getattr(args, "l3_icc_memory_snapshot_inputs", False),
            native_mdss=mdss_config is not None)
        extract_options = {"l3_icc_memory_snapshot_extract": True} if extract_config is not None else {}
        trace_window_config = bind_l3_icc_trace_window(
            getattr(args, "l3_icc_trace_window", False), profile, build_record, artifacts,
            native_venus=venus_config is not None)
        trace_window_options = {"l3_icc_trace_window": True} if trace_window_config is not None else {}
        if trace_window_config is not None:
            record["l3_icc_trace_window_configuration"] = trace_window_config
            record["l3_icc_trace_window_init"] = build_record["l3_icc_trace_window_init"]
        if extract_config is not None:
            record["l3_icc_memory_snapshot_extract_configuration"] = extract_config
            record["l3_icc_memory_snapshot_extract_init"] = build_record["l3_icc_memory_snapshot_extract_init"]
        usb_config = (venus_configurations["usb"] if venus_config is not None else bind_usb_reference_configuration(
            getattr(args, "usb_reference", False), profile, build_record,
            native_qce_bwmon=native_config is not None, native_mdss=mdss_config is not None))
        usb_options = {"usb_reference": True} if usb_config is not None else {}
        if native_config is not None:
            usb_options["native_qce_bwmon"] = True
        if mdss_config is not None:
            usb_options["native_mdss"] = True
        if usb_config is not None:
            record["usb_reference_configuration"] = usb_config
        usb_input_config = bind_usb_model_input_configuration(
            getattr(args, "usb_synthetic_model_inputs", False), profile, build_record,
            usb_reference=usb_config is not None, ufs_reference=ufs_config is not None)
        if usb_input_config is not None:
            require(artifact_contract is not None and
                    artifact_contract["contract"]["model_only_sha256"] == USB_MODEL_INPUT_GUARD_SHA,
                    "synthetic USB inputs require an explicit contract with the reviewed power-input guard")
            record["usb_model_input_configuration"] = usb_input_config
            record["usb_model_input"] = build_record["usb_model_input"]
        tsens_config = None
        if profile in TSENS_PROFILES:
            require(artifact_contract is not None, "TSENS requires an explicit new QEMU artifact contract")
            tsens_config = validate_tsens_configuration(build_record.get("tsens_reference_configuration"))
            record["tsens_reference_configuration"] = tsens_config
        else:
            require("tsens_reference_configuration" not in build_record,
                    "old profile cannot acquire TSENS reference launch inputs")
        launch_names = ("Image", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
        for name in launch_names:
            require(identity(artifacts / name) == build_record["artifacts"][name], "build artifact changed: " + name)
        if profile == CPUFREQ_PROFILE:
            if firmware_options:
                firmware_capture = native_venus_firmware_input_capture(artifacts, build_record)
            bundle, cpufreq_bundle_raw = check_cpufreq_runtime_payloads(
                artifacts, build_record, getattr(args, "icc_bundle_sha256", None), **usb_options,
                **diagnostic_options, **extract_options, **qfprom_options, **videocc_options, **venus_options,
                **firmware_options, **trace_window_options)
            record["icc_kernel_bundle"] = bundle
            if venus_config is not None:
                venus_plan = build_record["native_venus_plan"]
                venus_capture = native_venus_input_capture(artifacts, build_record)
                for key in NATIVE_VENUS_RUNTIME_FIELDS[:6]:
                    record[key] = build_record[key]
                record["native_venus_input_capture"] = venus_capture
                if firmware_options:
                    verify_native_venus_firmware_input_capture(firmware_capture, artifacts, build_record)
                    for key in NATIVE_VENUS_FIRMWARE_BUILD_FIELDS:
                        record[key] = build_record[key]
                    record["native_venus_firmware_input_capture"] = firmware_capture
            if trace_window_config is not None:
                trace_window_capture = l3_icc_trace_window_capture(artifacts, build_record)
                record["l3_icc_trace_window_capture"] = trace_window_capture
            if extract_config is not None:
                extract_capture = l3_icc_memory_extract_capture(artifacts, build_record)
                record["l3_icc_memory_snapshot_extract_capture"] = extract_capture
            if native_config is not None:
                native_plan = (build_record["native_qce_bwmon_plan"] if venus_config is not None else
                               bundle["native_qce_bwmon_plan"])
                native_probe = build_record["native_qce_bwmon_probe"]
                native_capture = native_qbw_capture(artifacts, build_record)
                for key in ("native_qce_bwmon_plan", "native_qce_bwmon_probe",
                            "native_qce_bwmon_header", "native_qce_bwmon_sources"):
                    record[key] = build_record[key]
                record["native_qce_bwmon_input_capture"] = native_capture
            if mdss_config is not None:
                if venus_config is not None:
                    mdss_plan = build_record["native_mdss_plan"]
                    mdss_whole = build_record["native_venus_compile_headers"]["msm_root_plan"]
                else:
                    mdss_plan, mdss_whole = bundle["native_mdss_plan"], bundle["msm_module_plan"]
                mdss_capture = native_mdss_capture(artifacts, build_record)
                for key in ("native_mdss_plan", "native_mdss_header", "native_mdss_kernel"):
                    record[key] = build_record[key]
                record["native_mdss_input_capture"] = mdss_capture
            if videocc_config is not None:
                record["native_videocc_kernel"] = check_native_videocc_kernel(cpufreq_bundle_raw)
            if usb_config is not None:
                usb_plan = build_record["usb_module_plan"] if venus_config is not None else bundle["usb_module_plan"]
                record["usb_module_plan"] = usb_plan
            if ufs_config is not None:
                record["ufs_kernel_config"] = check_ufs_kernel_config(cpufreq_bundle_raw["config"])
        else:
            require(getattr(args, "icc_bundle_sha256", None) is None and
                    "icc_kernel_bundle" not in build_record, "icc1 inputs cannot change an old profile")
            require(sha((artifacts / "Image").read_bytes()) == IMAGE_SHA, "sealed kernel changed")

        # Copy first, then validate and execute only the retained private fd.
        executable = snapshot_qemu(args.qemu.resolve(), out)
        qemu_raw = fd_bytes(executable["fd"])
        qemu_source = args.qemu_source.resolve()
        guard_path = qemu_source / "tb371fc/scripts/model_only.py"
        guard_raw = read_verified_bytes(guard_path)
        record.update(verify_qemu_identity(executable["path"], qemu_source, guard_path,
                                           qemu_raw=qemu_raw, guard_raw=guard_raw,
                                           artifact_contract=artifact_contract))
        executable["expected"] = record["qemu"]
        verify_snapshots({"qemu": executable})
        guard = load_guard("consumer_model_only", guard_raw, guard_path)

        snapshots = snapshot_artifacts(artifacts, out, {name: build_record["artifacts"][name]
                                                        for name in launch_names})
        verify_snapshots(snapshots)
        if usb_input_config is not None:
            usb_input = snapshot_usb_model_input(artifacts, out)
            record["usb_model_input_snapshot"] = usb_input["identity"]
        artifact_paths = {name: item["path"] for name, item in snapshots.items()}
        checked_paths = {name: Path(descriptor_path(item["fd"])) for name, item in snapshots.items()}
        record["dt_contract"] = check_dtb(checked_paths["consumer.dtb"], checked_paths["round17-baseline.dtb"],
                                          expected_profile=profile)
        if usb_config is not None:
            record["usb_dt_contract"] = check_usb_reference_dtb(checked_paths["consumer.dtb"])
            require(record["usb_dt_contract"] == build_record.get("usb_dt_contract"),
                    "USB build/run DT observation contract differs")
        if native_config is not None:
            record["native_qce_bwmon_dt"] = check_native_qbw_dtb(
                checked_paths["consumer.dtb"], native_config["qce_smmu_sid"])
            require(record["native_qce_bwmon_dt"] == build_record["native_qce_bwmon_dt"],
                    "native build/launch DT joins differ")
            record["native_qce_bwmon_model_sources"] = {name: identity(qemu_source / name) for name in (
                "hw/misc/qcom-sm8250-qce-bam-sha256.c", "hw/misc/qcom-sm8250-bwmon.c")}
            record["native_qce_bwmon_probe_transport"] = (
                "standalone ELF is a retained executable leaf in the original initramfs descriptor; no extra fd")
        if mdss_config is not None:
            record["native_mdss_dt"] = check_native_mdss_dtb(checked_paths["consumer.dtb"])
            require(record["native_mdss_dt"] == build_record["native_mdss_dt"],
                    "native MDSS build/launch DT joins differ")
            record["native_mdss_model_sources"] = {name: identity(qemu_source / name) for name in (
                "hw/misc/qcom-sm8250-dispcc.c", "hw/misc/qcom-mdss-gdsc.c",
                "hw/misc/qcom-sm8250-mdss-ubwc.c", "hw/misc/qcom-sm8250-mdss-rsc.c",
                "hw/display/qcom-sm8250-dp-host.c", "hw/display/qcom-sm8250-dp-host-core.c",
                "include/hw/display/qcom-sm8250-dp-host.h",
                "include/hw/display/qcom-sm8250-dp-host-core.h")}
        if videocc_config is not None:
            record["native_videocc_dt"] = check_native_videocc_dtb(checked_paths["consumer.dtb"])
            require(same_json(record["native_videocc_dt"], build_record["native_videocc_dt"]),
                    "native VIDEOCC build/launch DT joins differ")
            videocc_source = qemu_source
            videocc_capture = native_videocc_capture(videocc_source)
            record["native_videocc_sources"] = {
                name: item["identity"] for name, item in videocc_capture.items()}
        if qfprom_config is not None:
            qfprom_source = qemu_source
            qfprom_capture = native_qfprom_word_capture(qfprom_source)
            record["native_qfprom_word_reference_sources"] = {
                name: item["identity"] for name, item in qfprom_capture.items()}
        if profile in TSENS_PROFILES:
            require(record["dt_contract"]["tsens_reference"]["configuration"] == tsens_config,
                    "retained DT configuration differs from the TSENS build contract")
            tsens_source = identity(qemu_source / "hw/misc/qcom-tsens24xx.c")
            require(tsens_source["sha256"] == TSENS_MODEL_SOURCE_SHA,
                    "TSENS source differs from the qualified VERSION reference implementation")
            record["tsens_model_source"] = tsens_source
            record["tsens_mainline_driver_source_sha256"] = TSENS_DRIVER_SOURCE_SHA
        if profile == CPUFREQ_PROFILE:
            model_sources = {name: identity(qemu_source / name) for name in (
                "hw/misc/qcom-cpufreq-hw.c", "hw/misc/qcom-devfreq-fw.c")}
            require(model_sources["hw/misc/qcom-cpufreq-hw.c"]["sha256"] == CPUFREQ_MODEL_SOURCE_SHA and
                    model_sources["hw/misc/qcom-devfreq-fw.c"]["sha256"] == CPUFREQ_L3_MODEL_SOURCE_SHA,
                    "CPUFreq requires the fixed SO01/shared-DCVS0 and DF01 model sources")
            record["cpufreq_model_sources"] = model_sources
            record["cpufreq_mainline_sources"] = {"cpufreq": CPUFREQ_DRIVER_SOURCE_SHA,
                                                  "osm_l3": CPUFREQ_L3_DRIVER_SOURCE_SHA}
        if ufs_config is not None:
            ufs_fixture = create_ufs_fixture(out)
            record["ufs_fixture_initial"] = ufs_fixture["initial"]
        pdc_trace = out / "pdc-mmio.log" if profile in PDC_PROFILES else None
        validated_argv = command(executable["path"], snapshots["Image"]["path"].parent,
                                 out / "qemu.log" if args.diagnostics else None,
                                 artifact_paths=artifact_paths, profile=profile, pdc_trace=pdc_trace,
                                 tsens_configuration=tsens_config,
                                 ufs_disk=ufs_fixture["path"] if ufs_fixture is not None else None,
                                 **usb_options,
                                 **({"native_qce_smmu_sid": native_config["qce_smmu_sid"]}
                                    if native_config is not None else {}),
                                 **qfprom_options, **videocc_options,
                                 **({"usb_model_input": usb_input["path"]} if usb_input is not None else {}))
        guard.validate_command(validated_argv)
        argv = bind_command_descriptors(validated_argv, executable, snapshots)
        inherited_fds = (executable["fd"], *(item["fd"] for item in snapshots.values()))
        if ufs_fixture is not None:
            argv = bind_ufs_fixture_descriptor(argv, ufs_fixture)
            inherited_fds += (ufs_fixture["fd"],)
            record["ufs_fixture_fd"] = ufs_fixture["fd"]
        if usb_input is not None:
            argv = bind_usb_model_input_descriptor(argv, usb_input)
            inherited_fds = usb_model_input_descriptors(inherited_fds, usb_input["fd"])
            record["usb_model_input_fd"] = usb_input["fd"]
        record.update(argv=argv, guard_validated_argv=validated_argv, artifacts=build_record["artifacts"],
                      launch_artifacts={name: item["identity"] for name, item in snapshots.items()},
                      launch_fds={name: item["fd"] for name, item in snapshots.items()},
                      qemu_fd=executable["fd"],
                      launch_binding=("QEMU executable and launch artifacts execute through "
                                      "/proc/self/fd descriptors passed with pass_fds; "
                                      "run-private copies retain the verified inodes"))
        process_options = {}
        if profile in PDC_PROFILES:
            limit = pdc_trace_file_limit()
            require(limit > 0, "existing file-size limit does not permit a PDC trace")
            process_options["preexec_fn"] = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
            record["pdc_trace_file_limit_bytes"] = limit
            record["pdc_model_source"] = identity(qemu_source / "hw/intc/qcom-pdc.c")
            if profile in LLCC_PROFILES:
                record["llcc_model_source"] = identity(qemu_source / "hw/misc/qcom-sm8250-llcc.c")
                record["llcc_window_source"] = identity(qemu_source / "hw/misc/qcom-sm8250-llcc-data.inc")
            if profile in (ADC5_PROFILE, *ADC5_MULTI_PROFILES):
                record["adc5_event_sources"] = {name: identity(qemu_source / name) for name in (
                    "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                    "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events")}
        if qfprom_config is not None:
            verify_native_qfprom_word_capture(qfprom_source, qfprom_capture)
        if videocc_config is not None:
            verify_native_videocc_capture(videocc_source, videocc_capture)
        if extract_config is not None:
            verify_l3_icc_memory_extract_capture(extract_capture, artifacts=artifacts)
        if venus_config is not None:
            verify_native_venus_input_capture(venus_capture, artifacts)
        if firmware_options:
            check_native_venus_payloads(artifacts, build_record, args.icc_bundle_sha256,
                **qfprom_options, **videocc_options, **firmware_options, **trace_window_options)
            verify_native_venus_firmware_input_capture(firmware_capture, artifacts, build_record)
        (out / "launch.json").write_text(json.dumps(record, indent=2) + "\n")
        with (out / "serial.log").open("x") as log:
            record["qemu_launch_attempted"] = True
            result = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout,
                                    pass_fds=inherited_fds, **process_options)
        record["qemu_exit_code"] = result.returncode
        verify_snapshots({"qemu": executable})
        record["qemu_binary_unchanged"] = executable["identity"] == record["qemu"]
        require(record["qemu_binary_unchanged"], "QEMU executable changed during the run; repeat with an immutable copy")
        verify_snapshots(snapshots)
        if usb_input is not None:
            require(retain_usb_model_input(record, usb_input, artifacts),
                    "USB model-input retention failed; no independent child completion accepted")
        require(result.returncode == 0, "QEMU exited unsuccessfully; see serial.log")
        ufs_sources_verified = ufs_fixture is not None
        usb_sources_verified = usb_config is not None
        if native_config is not None:
            verify_native_qbw_capture(native_capture)
            native_sources_verified = True
        if mdss_config is not None:
            verify_native_mdss_capture(mdss_capture)
            mdss_sources_verified = True
        if venus_config is not None:
            verify_native_venus_input_capture(venus_capture, artifacts)
            check_native_venus_payloads(artifacts, build_record, args.icc_bundle_sha256,
                                        **qfprom_options, **videocc_options, **firmware_options, **trace_window_options)
            if firmware_options:
                verify_native_venus_firmware_input_capture(firmware_capture, artifacts, build_record)
        if trace_window_config is not None:
            original_serial, trace_window_serial_capture = _l3_icc_trace_window_read(
                out / "serial.log", PDC_TRACE_MAX_BYTES, normal_serial=True)
            observations["serial"] = (original_serial, observation_identity(original_serial, PDC_TRACE_MAX_BYTES))
        else:
            observations["serial"] = read_observation_snapshot(out / "serial.log", PDC_TRACE_MAX_BYTES, "serial log")
        if venus_config is not None:
            venus_observation = observations["serial"]
            venus_serial_capture = native_venus_observation_capture(out / "serial.log", venus_observation[0])
        if extract_config is not None:
            extract_observation = observations["serial"]
        if trace_window_config is not None:
            trace_window_observation = observations["serial"]
        if pdc_trace is not None:
            observations["trace"] = read_pdc_trace(pdc_trace)
        serial_raw = observations["serial"][0]
        trace_raw = observations["trace"][0] if "trace" in observations else None
        require((USB_MARKER.encode("ascii") in serial_raw) == (usb_config is not None),
                "USB native records/opt-in association differs")
        require((NATIVE_QBW_MARKER.encode("ascii") in serial_raw) == (native_config is not None),
                "native QCE/BWMON records/opt-in association differs")
        require((NATIVE_MDSS_MARKER.encode("ascii") in serial_raw) == (mdss_config is not None),
                "native MDSS records/opt-in association differs")
        require((NATIVE_VENUS_MARKER.encode("ascii") in serial_raw) == (venus_config is not None),
                "native Venus records/opt-in association differs")
        # Keep every domain's result local until all evidence-retention checks
        # pass. The same immutable bytes supply parsing and qualified hashes.
        qualified = validate_profile_run(serial_raw.decode("utf-8", errors="strict"), profile, pdc_trace,
                                         record.get("pdc_trace_file_limit_bytes"), trace_snapshot=trace_raw,
                                         tsens_configuration=tsens_config,
                                         tsens_dt_contract=record["dt_contract"].get("tsens_reference"),
                                          cpufreq_dt_contract=record["dt_contract"].get("cpufreq_reference"))
        verify_retained_observation(out / "serial.log", serial_raw, PDC_TRACE_MAX_BYTES, "serial log")
        if pdc_trace is not None:
            verify_retained_observation(pdc_trace, trace_raw, PDC_TRACE_MAX_BYTES, "PDC trace")
        if cpufreq_bundle_raw is not None:
            verify_cpufreq_bundle_retained(artifacts / "icc-bundle", cpufreq_bundle_raw)
        if ufs_fixture is not None:
            retain_ufs_reference(record, observations, ufs_fixture, out / "serial.log", ufs_sources_verified)
            require(record["ufs_reference"]["passed"], "UFS reference did not pass its independent checks")
        if usb_config is not None:
            retain_usb_reference(record, observations, out / "serial.log", usb_sources_verified,
                                 usb_plan, args.icc_bundle_sha256, artifacts / "icc-bundle", cpufreq_bundle_raw,
                                 native_qce_bwmon=native_config is not None,
                                 native_mdss=mdss_config is not None,
                                 **({"native_venus_plan": venus_plan, "native_venus_probe": native_probe}
                                    if venus_config is not None else {}))
            require(record["usb_reference"]["passed"], "USB reference did not pass its independent checks")
        if native_config is not None:
            retain_native_qbw(record, observations, out / "serial.log", native_sources_verified,
                              native_plan, usb_plan, args.icc_bundle_sha256, native_probe,
                              artifacts / "icc-bundle", cpufreq_bundle_raw, native_capture,
                              native_mdss=mdss_config is not None,
                              **({"native_venus_plan": venus_plan} if venus_config is not None else {}))
            require(record["qce_native_hash"]["passed"] and record["bwmon_native"]["passed"],
                    "native QCE/BWMON independent checks did not pass")
        if mdss_config is not None:
            retain_native_mdss(record, observations, out / "serial.log", mdss_sources_verified,
                               mdss_plan, mdss_whole, usb_plan, native_plan, args.icc_bundle_sha256,
                               native_probe, artifacts / "icc-bundle", cpufreq_bundle_raw,
                               native_capture, mdss_capture,
                               **({"native_venus_plan": venus_plan} if venus_config is not None else {}))
            require(record["mdss_native"]["passed"], "native MDSS observations did not pass")
        if qfprom_config is not None:
            require(retain_native_qfprom_word(record, qfprom_source, qfprom_capture),
                    "native QFPROM word source retention failed")
        if videocc_config is not None:
            require(retain_native_videocc(record, videocc_source, videocc_capture),
                    "native VIDEOCC source retention failed")
        if venus_config is not None:
            require(retain_native_venus(record, venus_observation, out, artifacts, build_record,
                                        cpufreq_bundle_raw, venus_capture, native_capture, mdss_capture,
                                        venus_serial_capture, **qfprom_options, **videocc_options, **firmware_options,
                                        **trace_window_options),
                    "selected native Venus module observations or retention did not complete with zero receipts")
        record.update(qualified)
        record["serial"] = observations["serial"][1]
        if pdc_trace is not None:
            record["pdc_trace_artifact"] = observations["trace"][1]
        record["observation_artifacts_verified_unchanged"] = True
        record["observation_snapshot_contract"] = (
            "one bounded regular/no-follow snapshot per serial/trace after QEMU exit; all domains and "
            "qualified identities share those immutable bytes; a final named-artifact read only rejects change")
    except subprocess.TimeoutExpired as exc:
        record["error"] = f"QEMU deadline exceeded after {args.timeout} seconds; no completion accepted"
        raise ValueError(record["error"]) from exc
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        record["error"] = str(exc)
        raise
    finally:
        record["observation_snapshot_identities"] = {name: item[1] for name, item in observations.items()}
        if not record["guest_checks_completed"]:
            # Failure-time files are diagnostic artifacts, never replacements
            # for the bytes used by the attempted domain validation above.
            diagnostics = {}
            for name, path in (("serial", out / "serial.log"), ("trace", pdc_trace)):
                if path is None:
                    continue
                try:
                    raw, ident = read_observation_snapshot(path, PDC_TRACE_MAX_BYTES, name)
                    diagnostics[name] = {"qualified": False, **ident}
                    if name == "serial" and name not in observations:
                        observations[name] = (raw, ident)
                except (OSError, ValueError) as exc:
                    diagnostics[name] = {"qualified": False, "error": str(exc)}
            record["failure_observation_artifacts"] = diagnostics
            if "serial" in diagnostics:
                record["serial"] = diagnostics["serial"]
            if "trace" in diagnostics:
                record["pdc_trace_artifact"] = diagnostics["trace"]
        if "serial" in observations:
            observed_serial = observations["serial"][0].decode("utf-8", errors="replace")
            record["guest_kernel_boot_observed"] = BOOT_BANNER in observed_serial
            record["guest_pid1_observed"] = MARKER + "step=pid1 actual=1 expected=1" in observed_serial
        if usb_input is not None and "usb_model_input_retention" not in record:
            retain_usb_model_input(record, usb_input, artifacts)
        if ufs_fixture is not None:
            if "ufs_reference" not in record:
                retain_ufs_reference(record, observations, ufs_fixture, out / "serial.log", ufs_sources_verified)
            os.close(ufs_fixture["fd"])
        if usb_config is not None and "usb_reference" not in record:
            retain_usb_reference(record, observations, out / "serial.log", usb_sources_verified,
                                 usb_plan, getattr(args, "icc_bundle_sha256", None),
                                 artifacts / "icc-bundle", cpufreq_bundle_raw,
                                 native_qce_bwmon=native_config is not None,
                                 native_mdss=mdss_config is not None,
                                 **({"native_venus_plan": venus_plan, "native_venus_probe": native_probe}
                                    if venus_config is not None else {}))
        if native_config is not None and "qce_native_hash" not in record:
            retain_native_qbw(record, observations, out / "serial.log", native_sources_verified,
                              native_plan, usb_plan, getattr(args, "icc_bundle_sha256", None), native_probe,
                              artifacts / "icc-bundle", cpufreq_bundle_raw, native_capture,
                              native_mdss=mdss_config is not None,
                              **({"native_venus_plan": venus_plan} if venus_config is not None else {}))
        if mdss_config is not None and "mdss_native" not in record:
            retain_native_mdss(record, observations, out / "serial.log", mdss_sources_verified,
                               mdss_plan, mdss_whole, usb_plan, native_plan,
                               getattr(args, "icc_bundle_sha256", None), native_probe,
                               artifacts / "icc-bundle", cpufreq_bundle_raw, native_capture, mdss_capture,
                               **({"native_venus_plan": venus_plan} if venus_config is not None else {}))
        if qfprom_config is not None:
            if not retain_native_qfprom_word(record, qfprom_source, qfprom_capture):
                qfprom_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "native QFPROM word source retention failed")
        if videocc_config is not None:
            if not retain_native_videocc(record, videocc_source, videocc_capture):
                videocc_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "native VIDEOCC source retention failed")
        if extract_config is not None:
            if not retain_l3_icc_memory_extract(record, extract_observation, out, artifacts,
                                                 cpufreq_bundle_raw, extract_capture):
                extract_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "selected L3 memory extraction diagnostic is unavailable")
        if venus_config is not None:
            if not retain_native_venus(record, venus_observation, out, artifacts, build_record,
                                       cpufreq_bundle_raw, venus_capture, native_capture, mdss_capture,
                                       venus_serial_capture, **qfprom_options, **videocc_options, **firmware_options,
                                       **trace_window_options):
                venus_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "selected native Venus module observations or retention are unavailable")
        if firmware_options:
            if not retain_native_venus_firmware(
                    record, artifacts, build_record, getattr(args, "icc_bundle_sha256", None), firmware_capture,
                    firmware_directory=args.native_venus_firmware_directory,
                    **qfprom_options, **videocc_options, **trace_window_options):
                firmware_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "selected native Venus firmware input retention failed")
        if trace_window_config is not None:
            if not retain_l3_icc_trace_window(record, trace_window_observation, out, artifacts, build_record,
                                              cpufreq_bundle_raw, trace_window_capture, trace_window_serial_capture):
                trace_window_retention_failed = record["guest_checks_completed"]
                record["guest_checks_completed"] = False
                record.setdefault("error", "selected L3 ICC trace-window observation is unavailable or incomplete")
        if usb_input is not None:
            os.close(usb_input["fd"])
        for item in snapshots.values():
            os.close(item["fd"])
        if executable is not None:
            os.close(executable["fd"])
        (out / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    if (qfprom_retention_failed or extract_retention_failed or videocc_retention_failed or
            venus_retention_failed or firmware_retention_failed or trace_window_retention_failed):
        raise ValueError(record["error"])
    print(json.dumps(record, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("build")
    p.add_argument("--linux-source", type=Path, required=True)
    p.add_argument("--dtc", type=Path, required=True)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc")
    p.add_argument("--cc-arg", action="append", default=[])
    p.add_argument("--cpp", default="cpp")
    profile_group = p.add_mutually_exclusive_group()
    profile_group.add_argument("--component-only", action="store_true", help="explicit FSA4480-disabled comparison, never full-board acceptance")
    profile_group.add_argument("--pdc-legacy", action="store_true", help="explicit legacy PDC model consumer; no physical version or wake qualification")
    profile_group.add_argument("--llcc-reference", action="store_true", help="PDC plus explicit LLCC control reference; no cache/coherency/ECC qualification")
    profile_group.add_argument("--adc5-events", action="store_true", help="PDC/LLCC plus two reference ADC5 conversions with IRQ/ACK evidence; no physical ADC qualification")
    profile_group.add_argument("--adc5-multi-events", action="store_true", help="PDC/LLCC plus six reference ADC5 conversions across SID0/2/4 with child IRQ isolation; no physical ADC qualification")
    profile_group.add_argument("--adc5-28-multi-events", action="store_true", help="28 IIO metadata channels and reference revision reads, retaining only the six existing ADC5 reference getters")
    profile_group.add_argument("--tsens-reference", action="store_true", help="ADC28 plus 25 DT-mapped thermal reads with complete-trace VALID evidence; synthetic inputs required")
    profile_group.add_argument("--cpufreq-reference", action="store_true",
                               help="ninth synthetic SO01/DF01 consumer; requires an externally pinned new icc1 bundle")
    p.add_argument("--ufs-reference", action="store_true",
                   help="opt-in UFS probe and fresh synthetic LUN0; requires --cpufreq-reference and built-in QMP UFS")
    p.add_argument("--usb-reference", action="store_true",
                   help="opt-in native USB module/provider metadata; requires CPUFreq and a USB21 bundle, no peer injection")
    p.add_argument("--native-qce-bwmon", action="store_true",
                   help="explicit 23-module native binding and exact-driver AF_ALG probe; requires CPUFreq+USB+UFS+seed")
    p.add_argument("--native-mdss", action="store_true",
                   help="explicit MSM28 parent bindings and standard PM request; requires native QCE/BWMON and authored handoff")
    p.add_argument("--native-videocc", action="store_true",
                   help="explicit built-in VIDEOCC controller inputs and model capability; no native probe completion claim")
    p.add_argument("--native-venus", action="store_true",
                   help="explicit full-N Venus module observations; requires MDSS, VIDEOCC and memory extraction, never probe qualification")
    p.add_argument("--native-venus-firmware-inputs", action="store_true",
                   help="explicit fixed eleven-file firmware archive input; requires native Venus N32, no probe/PAS/HFI qualification")
    p.add_argument("--native-venus-firmware-directory", type=Path,
                   help="separate fixed-identity input directory; required only with --native-venus-firmware-inputs")
    l3_inputs = p.add_mutually_exclusive_group()
    l3_inputs.add_argument("--l3-icc-diagnostic-inputs", action="store_true",
                   help="explicit fixed L3 observation-kernel input; requires native MDSS, with strict L3 unchanged")
    l3_inputs.add_argument("--l3-icc-memory-snapshot-inputs", action="store_true",
                   help="explicit memory-snapshot kernel inputs; no snapshot extraction, with strict L3 unchanged")
    p.add_argument("--l3-icc-memory-snapshot-extract", action="store_true",
                   help="explicit post-complete snapshot transport; requires memory inputs and native MDSS")
    p.add_argument("--l3-icc-trace-window", action="store_true",
                   help="explicit bounded tracefs observation of 3 prepare and 6 CPUFreq windows; native Venus N32 only")
    p.add_argument("--native-qfprom-word-reference",
                   help="explicit native-MDSS synthetic word 0x40000000; no physical fuse, calibration or GPU qualification")
    p.add_argument("--native-qce-smmu-sid", type=lambda value: int(value, 0),
                   help="required explicit software-model SID matching the retained DT; no physical-route default")
    p.add_argument("--usb-synthetic-model-inputs", action="store_true",
                   help="explicit public PS5169 seed and PS/DIO reference power; requires CPUFreq+USB+UFS")
    p.add_argument("--icc-kernel-bundle", type=Path, help="qualified public icc1 bundle directory; never a private key")
    p.add_argument("--icc-bundle-sha256", help="externally verified bundle.json SHA256; no default artifact pin")
    p.add_argument("--tsens-reference-version", type=lambda value: int(value, 0),
                   help="explicit synthetic 32-bit v2 VERSION, never a physical default")
    p.add_argument("--tsens-reference-temperature-millicelsius", type=lambda value: int(value, 0),
                   help="explicit immutable synthetic temperature, 100..83900 mC in 100 mC steps")
    p.add_argument("--tsens-reference-boot-enable-mask", type=lambda value: int(value, 0),
                   help="explicit synthetic class-global 16-bit mask; this 25-zone profile requires 0xffff")
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=build)
    p = sub.add_parser("run")
    p.add_argument("--qemu", type=Path, required=True)
    p.add_argument("--qemu-source", type=Path, required=True)
    p.add_argument("--qemu-contract", type=Path,
                   help="explicit new artifact identity JSON; the historical checkpoint remains the default")
    p.add_argument("--qemu-contract-sha256", help="exact SHA256 of --qemu-contract; required with that option")
    p.add_argument("--icc-bundle-sha256", help="required again for the ninth profile; bind its retained icc1 manifest")
    p.add_argument("--ufs-reference", action="store_true",
                   help="must match UFS-enabled inputs; creates one new synthetic 64 MiB LUN0")
    p.add_argument("--usb-reference", action="store_true",
                   help="must match USB21-enabled inputs; native no-peer observations, no role override")
    p.add_argument("--native-qce-bwmon", action="store_true",
                   help="explicit 23-module native binding and exact-driver AF_ALG probe; requires CPUFreq+USB+UFS+seed")
    p.add_argument("--native-mdss", action="store_true",
                   help="explicit MSM28 parent bindings and standard PM request; requires native QCE/BWMON and authored handoff")
    p.add_argument("--native-videocc", action="store_true",
                   help="explicit built-in VIDEOCC controller inputs and model capability; no native probe completion claim")
    p.add_argument("--native-venus", action="store_true",
                   help="explicit full-N Venus module observations; requires MDSS, VIDEOCC and memory extraction, never probe qualification")
    p.add_argument("--native-venus-firmware-inputs", action="store_true",
                   help="explicit fixed eleven-file firmware archive input; requires native Venus N32, no probe/PAS/HFI qualification")
    p.add_argument("--native-venus-firmware-directory", type=Path,
                   help="separate fixed-identity input directory; required only with --native-venus-firmware-inputs")
    l3_inputs = p.add_mutually_exclusive_group()
    l3_inputs.add_argument("--l3-icc-diagnostic-inputs", action="store_true",
                   help="explicit fixed L3 observation-kernel input; requires native MDSS, with strict L3 unchanged")
    l3_inputs.add_argument("--l3-icc-memory-snapshot-inputs", action="store_true",
                   help="explicit memory-snapshot kernel inputs; no snapshot extraction, with strict L3 unchanged")
    p.add_argument("--l3-icc-memory-snapshot-extract", action="store_true",
                   help="explicit post-complete snapshot transport; requires memory inputs and native MDSS")
    p.add_argument("--l3-icc-trace-window", action="store_true",
                   help="explicit bounded tracefs observation of 3 prepare and 6 CPUFreq windows; native Venus N32 only")
    p.add_argument("--native-qfprom-word-reference",
                   help="explicit native-MDSS synthetic word 0x40000000; no physical fuse, calibration or GPU qualification")
    p.add_argument("--native-qce-smmu-sid", type=lambda value: int(value, 0),
                   help="required explicit software-model SID matching the retained DT; no physical-route default")
    p.add_argument("--usb-synthetic-model-inputs", action="store_true",
                   help="must match the explicit synthetic input build and bind one additional owned descriptor")
    p.add_argument("--artifacts", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--diagnostics", action="store_true", help="record initcall_debug and model MMIO errors")
    p.set_defaults(func=run_guest)
    p = sub.add_parser("check-qce-hash-bundle",
                       help="explicit hash22 public-input audit only; no module load, build or guest")
    p.add_argument("--icc-kernel-bundle", type=Path, required=True)
    p.add_argument("--icc-bundle-sha256", required=True,
                   help="external same-run bundle.json SHA256; no default artifact pin")
    p.set_defaults(func=inspect_qce_hash_bundle)
    p = sub.add_parser("check-msm-bundle",
                        help="explicit MSM28 public-input audit and declared dependency plan; no module load or guest")
    l3_inputs = p.add_mutually_exclusive_group()
    l3_inputs.add_argument("--l3-icc-diagnostic-inputs", action="store_true",
                   help="require the fixed diagnostic producer declaration; no independent source/receipt replay")
    l3_inputs.add_argument("--l3-icc-memory-snapshot-inputs", action="store_true",
                   help="verify memory-snapshot public config and declarations; no mount, capture or source replay")
    p.add_argument("--icc-kernel-bundle", type=Path, required=True)
    p.add_argument("--icc-bundle-sha256", required=True,
                   help="external same-run bundle.json SHA256; no default artifact pin")
    p.set_defaults(func=inspect_msm_bundle)
    p = sub.add_parser("check-venus-core-bundle",
                       help="explicit dynamic Venus input audit and declared graph plan; no build or guest")
    p.add_argument("--l3-icc-memory-snapshot-inputs", action="store_true", required=True,
                   help="require the reviewed memory-snapshot producer declarations and public config")
    p.add_argument("--icc-kernel-bundle", type=Path, required=True)
    p.add_argument("--icc-bundle-sha256", required=True,
                   help="external same-run bundle.json SHA256; no default artifact pin")
    p.set_defaults(func=inspect_venus_core_bundle)
    p = sub.add_parser("check-bwmon-bundle",
                       help="explicit BWMON23 public-input audit only; no module load, build or guest")
    p.add_argument("--icc-kernel-bundle", type=Path, required=True)
    p.add_argument("--icc-bundle-sha256", required=True,
                   help="external same-run bundle.json SHA256; no default artifact pin")
    p.set_defaults(func=inspect_bwmon_bundle)
    p = sub.add_parser("validate-log")
    p.add_argument("serial", type=Path)
    p.set_defaults(func=lambda a: print(json.dumps(validate_log(a.serial.read_text()), indent=2)))
    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"consumer rejected: {exc}\n")


if __name__ == "__main__":
    main()
