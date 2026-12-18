#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ordinary CPUFreq reference contract fixtures. Never a guest or device test."""
import contextlib
import copy
import io
import os
import gzip
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_tsens_consumer as tsens
import test_mm8013_ktz_consumer as existing


# Independently transcribed SO01/DF01 and Linux v6.12.114 source values.
RATES = ((403200, 518400, 614400, 691200), (710400, 825600, 940800, 1056000),
         (844800, 960000, 1075200, 1190400))
LVALS = ((21, 27, 32, 36), (37, 43, 49, 55), (44, 50, 56, 62))
SEQUENCE = ((0, 3), (0, 0), (1, 3), (1, 0), (2, 3), (2, 0))
MARKER = "TB371FC_CPUFREQ_REFERENCE_V1 "
OPP_ROWS = (
    (
        (300000000, 800000, 9600000),
        (403200000, 800000, 9600000),
        (518400000, 800000, 16588800),
        (614400000, 800000, 16588800),
        (691200000, 800000, 19660800),
        (787200000, 1804000, 19660800),
        (883200000, 1804000, 23347200),
        (979200000, 1804000, 26419200),
        (1075200000, 1804000, 29491200),
        (1171200000, 1804000, 32563200),
        (1248000000, 1804000, 36249600),
        (1344000000, 2188000, 36249600),
        (1420800000, 2188000, 39321600),
        (1516800000, 3072000, 42393600),
        (1612800000, 3072000, 42393600),
        (1708800000, 4068000, 42393600),
        (1804800000, 4068000, 42393600),
    ),
    (
        (710400000, 1804000, 19660800),
        (825600000, 2188000, 23347200),
        (940800000, 2188000, 26419200),
        (1056000000, 3072000, 26419200),
        (1171200000, 3072000, 29491200),
        (1286400000, 4068000, 29491200),
        (1382400000, 4068000, 32563200),
        (1478400000, 4068000, 32563200),
        (1574400000, 5412000, 39321600),
        (1670400000, 5412000, 42393600),
        (1766400000, 5412000, 45465600),
        (1862400000, 6220000, 45465600),
        (1958400000, 6220000, 48537600),
        (2054400000, 7216000, 48537600),
        (2150400000, 7216000, 51609600),
        (2246400000, 7216000, 51609600),
        (2342400000, 8368000, 51609600),
        (2419200000, 8368000, 51609600),
    ),
    (
        (844800000, 2188000, 19660800),
        (960000000, 2188000, 26419200),
        (1075200000, 3072000, 26419200),
        (1190400000, 3072000, 29491200),
        (1305600000, 4068000, 32563200),
        (1401600000, 4068000, 32563200),
        (1516800000, 4068000, 36249600),
        (1632000000, 5412000, 39321600),
        (1747200000, 5412000, 42393600),
        (1862400000, 6220000, 45465600),
        (1977600000, 6220000, 48537600),
        (2073600000, 7216000, 48537600),
        (2169600000, 7216000, 51609600),
        (2265600000, 7216000, 51609600),
        (2361600000, 8368000, 51609600),
        (2457600000, 8368000, 51609600),
        (2553600000, 8368000, 51609600),
        (2649600000, 8368000, 51609600),
        (2745600000, 8368000, 51609600),
        (2841600000, 8368000, 51609600),
        (3091200000, 8368000, 51609600),
    ),
)


def words(*values):
    return struct.pack(">" + str(len(values)) + "I", *values)


def strings(raw):
    return raw.rstrip(b"\0").decode("ascii").split("\0") if raw else []


def dt_nodes():
    freq, l3, gem, mc = 90, 91, 92, 93
    nodes = {"/": {}, "/soc@0": {}, "/cpus": {}, "/chosen": {
        "tb371fc,qemu-cpufreq-reference-provenance": b"synthetic\0",
        "tb371fc,qemu-cpufreq-reference-lut-identity": words(0x534f3031),
        "tb371fc,qemu-cpufreq-reference-dcvs-control": words(0),
        "tb371fc,qemu-cpufreq-reference-xo-hz": words(19200000),
        "tb371fc,qemu-cpufreq-reference-l3-lut-identity": words(0x44463031)}}
    nodes["/soc@0/cpufreq@18591000"] = {
        "compatible": b"qcom,sm8250-cpufreq-epss\0qcom,cpufreq-epss\0",
        "reg": words(0, 0x18591000, 0, 0x1000, 0, 0x18592000, 0, 0x1000, 0, 0x18593000, 0, 0x1000),
        "reg-names": b"freq-domain0\0freq-domain1\0freq-domain2\0",
        "interrupts": words(0, 30, 4, 0, 31, 4, 0, 19, 4),
        "interrupt-names": b"dcvsh-irq-0\0dcvsh-irq-1\0dcvsh-irq-2\0",
        "#freq-domain-cells": words(1), "#clock-cells": words(1),
        "clocks": words(10, 0, 11, 0), "clock-names": b"xo\0alternate\0", "phandle": words(freq)}
    nodes["/soc@0/interconnect@18590000"] = {
        "compatible": b"qcom,sm8250-epss-l3\0qcom,epss-l3\0",
        "reg": words(0, 0x18590000, 0, 0x1000), "#interconnect-cells": words(1),
        "clocks": words(10, 0, 11, 0), "clock-names": b"xo\0alternate\0", "phandle": words(l3)}
    for base, compatible, phandle in ((0x9100000, "qcom,sm8250-gem-noc", gem),
                                      (0x163d000, "qcom,sm8250-mc-virt", mc)):
        nodes[f"/soc@0/interconnect@{base:x}"] = {"compatible": compatible.encode() + b"\0",
                                                "#interconnect-cells": words(2), "phandle": words(phandle)}
    for phandle, (node, compatible) in enumerate((
            ("/interconnect-qup-virt", "qcom,sm8250-qup-virt"),
            ("/soc@0/interconnect@1500000", "qcom,sm8250-config-noc"),
            ("/soc@0/interconnect@1620000", "qcom,sm8250-system-noc"),
            ("/soc@0/interconnect@16e0000", "qcom,sm8250-aggre1-noc"),
            ("/soc@0/interconnect@1700000", "qcom,sm8250-aggre2-noc"),
            ("/soc@0/interconnect@1733000", "qcom,sm8250-compute-noc"),
            ("/soc@0/interconnect@1740000", "qcom,sm8250-mmss-noc"),
            ("/soc@0/interconnect@90c0000", "qcom,sm8250-dc-noc"),
            ("/soc@0/interconnect@9990000", "qcom,sm8250-npu-noc")), 110):
        nodes[node] = {"compatible": compatible.encode() + b"\0",
                       "#interconnect-cells": words(2), "phandle": words(phandle)}
    nodes[consumer.CPUFREQ_UFS_NODE] = {
        "compatible": b"qcom,sm8250-ufshc\0qcom,ufshc\0jedec,ufs-2.0\0",
        "status": b"okay\0", "phandle": words(119)}
    for domain, first in enumerate((0, 4, 7)):
        table, oph = f"/opp-table-cpu{first}", 100 + first
        nodes[table] = {"compatible": b"operating-points-v2\0", "opp-shared": b"", "phandle": words(oph)}
        for hz, ddr, cache in OPP_ROWS[domain]:
            nodes[f"{table}/opp-{hz}"] = {"opp-hz": struct.pack(">Q", hz), "opp-peak-kBps": words(ddr, cache)}
        for cpu in ((0, 1, 2, 3), (4, 5, 6), (7,))[domain]:
            node = "/cpus/cpu@" + (format(cpu << 8, "x") if cpu else "0")
            nodes[node] = {"qcom,freq-domain": words(freq, domain), "clocks": words(freq, domain),
                           "operating-points-v2": words(oph),
                           "interconnects": words(gem, 2, 0, mc, 1, 0, l3, 0, l3, 1)}
    return nodes


def serial_fixture():
    rows = []
    def emit(kind, **fields):
        rows.append(MARKER + "record=" + kind + " " + " ".join(f"{k}={v}" for k, v in fields.items()))
    emit("configuration", provenance="synthetic", lut=0x534f3031, l3_lut=0x44463031, xo_hz=19200000, dcvs=0)
    for role, name, driver, phandle in (
        ("cpufreq", "cpufreq@18591000", "qcom-cpufreq-hw", 90),
        ("l3", "interconnect@18590000", "osm-l3", 91)):
        address, kind = name.split("@")[1], name.split("@")[0]
        emit("provider", role=role, path=f"/sys/devices/platform/soc@0/{address}.{kind}",
             node="/sys/firmware/devicetree/base/soc@0/" + name,
             driver="/sys/bus/platform/drivers/" + driver, phandle=phandle)
    emit("icc-sync", qnoc=11, osm_l3=1, providers=12, polls=1, started_ns=999000, completed_ns=999000)
    for domain, first in enumerate((0, 4, 7)):
        emit("policy", domain=domain, policy=first, related_mask=(15, 112, 128)[domain],
             affected_mask=(15, 112, 128)[domain], driver="qcom-cpufreq-hw", governor="performance",
             min_hw=RATES[domain][0], max_hw=RATES[domain][3])
        for index, khz in enumerate(RATES[domain]):
            emit("frequency", domain=domain, index=index, khz=khz)
        emit("icc", domain=domain, cpu=first, freq_phandle=90, opp_phandle=100 + first,
             gem_phandle=92, mc_phandle=93, l3_phandle=91)
    now = 1000000
    for domain in range(3):
        emit("prepared", domain=domain, minimum=RATES[domain][0], maximum=RATES[domain][0],
             actual=RATES[domain][0], started_ns=now, completed_ns=now + 10, polls=1)
        now += 100
    for seq, (domain, index) in enumerate(SEQUENCE):
        emit("begin", seq=seq, domain=domain, index=index, khz=RATES[domain][index], started_ns=now)
        emit("transition", seq=seq, domain=domain, index=index, minimum=RATES[domain][index],
             maximum=RATES[domain][index], actual=RATES[domain][index], completed_ns=now + 10, polls=1)
        for peer in range(3):
            wanted = RATES[peer][index if peer == domain else 0]
            emit("feedback", seq=seq, domain=peer, minimum=wanted, maximum=wanted, actual=wanted)
        now += 100
    emit("complete", policies=3, frequencies=12, transitions=6, feedback=18)
    return "\n".join(rows) + "\n"


def mmio(op, address, value, leaf, cpu=0, size=4):
    return (f"memory_region_ops_{op} cpu {cpu} mr 0x1234 addr 0x{address:x} "
            f"value 0x{value:x} size {size} name '{leaf}'")


def trace_fixture():
    rows = [mmio("read", 0x18590000, 1, "qcom-devfreq-fw-enable")]
    for row, lval in enumerate((16, 32, 64, 96, 96)):
        rows.append(mmio("read", 0x18590100 + row * 4, (1 << 30) | lval, "qcom-devfreq-fw-frequency-table"))
    # Legal, explicitly unselected initialization floor. It must not satisfy
    # one of the later selected ICC requests.
    rows.append(mmio("write", 0x18590320, 3, "qcom-devfreq-fw-performance"))
    for domain in range(3):
        base = 0x18591000 + domain * 0x1000
        rows.append(mmio("read", base, 1, "qcom-cpufreq-hw-epss-enable"))
        rows.append(mmio("read", base + 0xb0, 0, "qcom-cpufreq-hw-epss-dcvs-control"))
        for row in range(5):
            rows.append(mmio("read", base + 0x100 + row * 4,
                             (1 << 30) | (4 << 16) | LVALS[domain][min(row, 3)],
                             "qcom-cpufreq-hw-epss-frequency-lut"))
            rows.append(mmio("read", base + 0x200 + row * 4, (750, 800, 900, 1000)[min(row, 3)],
                             "qcom-cpufreq-hw-epss-voltage-lut"))
        rows.append(mmio("read", base + 0x20, LVALS[domain][0], "qcom-cpufreq-hw-epss-domain-state"))
    state = [0, 0, 0]
    for seq, (domain, index) in enumerate(SEQUENCE):
        state[domain] = index
        rows.append(mmio("write", 0x18591320 + domain * 0x1000, index,
                         "qcom-cpufreq-hw-epss-performance-state", seq % 8))
        rows.append(mmio("write", 0x18590320, (1, 1, 2, 1, 2, 1)[seq], "qcom-devfreq-fw-performance", seq % 8))
        for peer in range(3):
            rows.append(mmio("read", 0x18591020 + peer * 0x1000, LVALS[peer][state[peer]],
                             "qcom-cpufreq-hw-epss-domain-state", (seq + peer) % 8))
    rows.append("qemu_system_shutdown_request reason=6")
    return ("\n".join(rows) + "\n").encode()


def bundle_fixture(root):
    # Synthetic file-format fixture only: signatures are deliberately not
    # cryptographic proofs. The consumer separately reports reliance on the
    # externally pinned producer's signature verification.
    config = b"\n".join((
        b"CONFIG_MODULES=y", b"CONFIG_MODULE_SIG=y", b"CONFIG_MODULE_SIG_ALL=y",
        b"CONFIG_MODULE_SIG_FORCE=y", b"CONFIG_MODULE_SIG_SHA512=y",
        b'CONFIG_MODULE_SIG_HASH="sha512"', b"CONFIG_MODULE_SIG_KEY_TYPE_RSA=y",
        b'CONFIG_MODULE_SIG_KEY="certs/signing_key.pem"', b"# CONFIG_MODULE_COMPRESS is not set",
        b"# CONFIG_MODVERSIONS is not set", b"# CONFIG_MODULE_FORCE_LOAD is not set",
        b'CONFIG_LOCALVERSION="-tb371fc-icc1"', b"# CONFIG_LOCALVERSION_AUTO is not set",
        b'CONFIG_SYSTEM_TRUSTED_KEYS=""', b"CONFIG_INTERCONNECT_QCOM_OSM_L3=y",
        b"CONFIG_ARM_QCOM_CPUFREQ_HW=y", b"CONFIG_CPU_FREQ=y",
        b"CONFIG_CPU_FREQ_GOV_PERFORMANCE=y", b"CONFIG_IKCONFIG=y")) + b"\n"
    cert = b"SYNTHETIC-FORMAT-ONLY-CERTIFICATE-" * 12
    image = bytearray(64); image[56:60] = b"ARMd"
    image = bytes(image) + cert + b"IKCFG_ST" + gzip.compress(config, mtime=0) + b"IKCFG_ED"
    payloads = {"Image": image, "config": config, "signing-certificate.der": cert,
                "Module.symvers": b"fixture\n", "modules.order": b"fixture\n",
                "modules.builtin": b"kernel/drivers/interconnect/qcom/icc-osm-l3.ko\n"}
    names = ("aux-bridge.ko", "ctn730-wlc.ko", "drm.ko", "drm_display_helper.ko",
             "drm_kms_helper.ko", "drm_panel_orientation_quirks.ko", "gt9772.ko", "hi1339.ko",
             "nt36523_ts.ko", "panel-novatek-nt36523.ko", "ps5169.ko", "s5k4h7.ko",
             "snd-soc-tfa98xx.ko", "tb371fc-ktz8866.ko", "v4l2-cci.ko")
    modules = []
    def identity(raw):
        return {"bytes": len(raw), "sha256": consumer.sha(raw), "mode": "0644"}
    for name in names:
        vermagic = "6.12.114-tb371fc-icc1 SMP preempt mod_unload aarch64"
        header = bytearray(64); header[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", header, 16, 1, 183)
        body = bytes(header) + b"vermagic=" + vermagic.encode() + b"\0" + name.encode() + b"\0"
        if name == "tb371fc-ktz8866.ko":
            body += b"failed to enable shared HWEN gate\0devm_regulator_get_enable_optional\0"
        signature = b"synthetic-detached-format-fixture-" + name.encode()
        raw = body + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0)) + struct.pack(">I", len(signature))
        raw += b"~Module signature appended~\n"
        payloads["modules/" + name] = raw
        modules.append({"filename": name, "name": name[:-3].replace("-", "_"),
                        "installed_path": "kernel/fixtures/" + name,
                        "identity": identity(raw), "installed_identity": identity(raw),
                        "depends": [], "vermagic": vermagic, "signature": {
                            "sig_id": "PKCS#7", "hash": "sha512", "signer": "synthetic", "key_id": "fixture",
                            "detached_bytes": len(signature), "detached_sha256": consumer.sha(signature),
                            "verified_with_exact_generated_certificate": True}})
    # The producer records an identity of modules.dep, not a per-module map.
    # This synthetic text is not added to the 21 public payloads.
    dep_text = "".join(row["installed_path"] + ":\n" for row in modules).encode("ascii")
    record = {"schema": "tb371fc-icc-kernel-bundle-v1", "qualified_bundle": True,
              "physical_or_guest_qualification": False, "kernel_release": "6.12.114-tb371fc-icc1",
              "source_commit": "920e1db2525283d98831803c4be2ee217c396aa6",
              "producer": {"commit": "1" * 40, "tree": "2" * 40, "tracked_status": "", "files": {}},
              "key_policy": {"new_default_kbuild_key": True, "public_certificate_in_Image_once": True,
                             "private_key_uploaded": False}, "private_key_removed": True,
              "modules": modules, "public_files": {n: identity(d) for n, d in payloads.items()},
              "generated_certificate": identity(cert), "config_delta": {
                  "CONFIG_INTERCONNECT_QCOM_OSM_L3": {"from": "m", "to": "y"},
                  "CONFIG_LOCALVERSION": {"from": '"-tb371fc-round17"', "to": '"-tb371fc-icc1"' }},
              "source_only_preflight": {"bytes": 1, "sha256": "3" * 64, "mode": "0644"},
              "source_only_inventory_sha256": "4" * 64,
              "dependency_closure": {"installed_count": 15, "selected_count": 15,
                                     "modinfo_and_depmod_closure": True,
                                     "modules_dep": identity(dep_text)}}
    (root / "modules").mkdir()
    for name, data in payloads.items():
        (root / name).write_bytes(data); (root / name).chmod(0o644)
    manifest = (json.dumps(record, sort_keys=True) + "\n").encode()
    (root / "bundle.json").write_bytes(manifest)
    return record, consumer.sha(manifest)


class CpufreqConsumerContractTests(unittest.TestCase):
    def setUp(self):
        self.dt = consumer.check_cpufreq_dtb(dt_nodes(), strings)
        self.serial = consumer.validate_cpufreq_log(serial_fixture(), self.dt)

    def test_typed_dt_keeps_three_domains_and_dual_icc_edges(self):
        self.assertEqual([row["mask"] for row in self.dt["domains"]], [15, 112, 128])
        self.assertEqual([row["mainline_opp_count"] for row in self.dt["domains"]], [17, 18, 21])
        self.assertEqual(self.dt["cpu0_interconnect_cells"], [92, 2, 0, 93, 1, 0, 91, 0, 91, 1])
        self.assertEqual(self.dt["l3_performance_offset"], 0x320)
        self.assertEqual(self.dt["icc_provider_count"], 12)
        self.assertEqual(self.dt["icc_qnoc_provider_count"], 11)
        self.assertEqual(self.dt["icc_osm_l3_provider_count"], 1)
        self.assertEqual(self.dt["ufs_node"], consumer.CPUFREQ_UFS_NODE)
        self.assertFalse(self.dt["physical_lut_or_voltage_verified"])

    def test_dt_missing_lmh_irq_generic_l3_and_opp_mismatch_are_rejected(self):
        cases = (
            ("/soc@0/cpufreq@18591000", "interrupts", words(0, 30, 4, 0, 31, 4)),
            ("/soc@0/interconnect@18590000", "compatible", b"qcom,epss-l3\0"),
            ("/soc@0/interconnect@9100000", "status", b"disabled\0"),
            ("/cpus/cpu@0", "interconnects", words(91, 0, 91, 1)),
            ("/cpus/cpu@400", "qcom,freq-domain", words(90, 0)),
            ("/opp-table-cpu4/opp-1056000000", "opp-peak-kBps", words(3072000, 1)),
            ("/chosen", "tb371fc,qemu-cpufreq-reference-dcvs-control", words(1)),
            ("/chosen", "tb371fc,qemu-cpufreq-reference-lut-identity", words(0x584f3031)),
        )
        for node, key, value in cases:
            nodes = dt_nodes(); nodes[node][key] = value
            with self.subTest(node=node, key=key), self.assertRaises(ValueError):
                consumer.check_cpufreq_dtb(nodes, strings)

    def test_dt_duplicate_phandle_and_boost_row_are_rejected(self):
        for mutation in ("phandle", "boost"):
            nodes = dt_nodes()
            if mutation == "phandle":
                nodes["/soc@0/interconnect@18590000"]["phandle"] = words(90)
            else:
                nodes["/opp-table-cpu0/opp-691200000"]["turbo-mode"] = b""
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                consumer.check_cpufreq_dtb(nodes, strings)

    def test_dt_icc_provider_inventory_and_ufs_are_exact(self):
        for mutation in ("missing", "extra", "cells", "disabled-provider", "disabled-ufs"):
            nodes = dt_nodes()
            if mutation == "missing":
                del nodes["/interconnect-qup-virt"]
            elif mutation == "extra":
                nodes["/soc@0/interconnect@12340000"] = {"#interconnect-cells": words(2)}
            elif mutation == "cells":
                nodes["/interconnect-qup-virt"]["#interconnect-cells"] = words(1)
            elif mutation == "disabled-provider":
                nodes["/soc@0/interconnect@1500000"]["status"] = b"disabled\0"
            else:
                nodes[consumer.CPUFREQ_UFS_NODE]["status"] = b"disabled\0"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                consumer.check_cpufreq_dtb(nodes, strings)

    def test_cpufreq_declaration_delta_is_exactly_l3_plus_six_consumers(self):
        before = dt_nodes()
        before[consumer.CPUFREQ_L3_NODE]["status"] = b"disabled\0"
        for node in consumer.CPUFREQ_ICC_DISABLED_CONSUMERS:
            before[node] = {"status": b"okay\0"}
        after = copy.deepcopy(before)
        after[consumer.CPUFREQ_L3_NODE]["status"] = b"okay\0"
        for node in consumer.CPUFREQ_ICC_DISABLED_CONSUMERS:
            after[node]["status"] = b"disabled\0"
        self.assertEqual(consumer.cpufreq_declaration_delta(before, after),
                         {(consumer.CPUFREQ_L3_NODE, "status")} |
                         {(node, "status") for node in consumer.CPUFREQ_ICC_DISABLED_CONSUMERS})
        for mutation in ("missing-consumer", "enabled-consumer", "disabled-ufs"):
            bad = copy.deepcopy(after)
            if mutation == "missing-consumer":
                bad[consumer.CPUFREQ_ICC_DISABLED_CONSUMERS[0]]["status"] = b"okay\0"
            elif mutation == "enabled-consumer":
                del bad[consumer.CPUFREQ_ICC_DISABLED_CONSUMERS[0]]
            else:
                bad[consumer.CPUFREQ_UFS_NODE]["status"] = b"disabled\0"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                consumer.cpufreq_declaration_delta(before, bad)

    def test_actual_c_icc_sync_helper_requires_exact_ready_inventory(self):
        source = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_text()
        body = re.search(r"static long cpufreq_icc_provider_synced\([^)]*\)\n\{.*?^\}",
                         source, re.M | re.S)
        self.assertIsNotNone(body)
        portable = """
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
typedef unsigned long usize;
#define ADC5_PATH_CAP 512
struct adc5_directory { long fd; unsigned at; };
static unsigned count, ready, index;
static u32 cells_value;
static int equal(const char *a, const char *b) { return strcmp(a, b) == 0; }
static long S1(long n, long a) { (void)n; (void)a; return 0; }
static long adc5_dir_open(struct adc5_directory *dir, const char *path)
{ (void)path; dir->fd = 1; dir->at = 0; index = 0; return 1; }
static long adc5_dir_next(struct adc5_directory *dir, char *name, usize cap)
{ (void)dir; if (index >= count) return 0; snprintf(name, cap, "dev%u", index++); return 1; }
static long adc5_target(const char *dir, const char *leaf, char *raw, char *out)
{ (void)dir; (void)leaf; (void)raw; strcpy(out, "/fixture"); return 1; }
static long cpufreq_words(const char *dir, const char *leaf, u32 *words, unsigned n)
{ (void)dir; (void)leaf; if (n != 1) return -7; words[0] = cells_value; return 0; }
static long cpufreq_read(const char *dir, const char *leaf, char *buf, usize cap)
{
    (void)dir; (void)leaf;
    if (cap < 3) return -7;
    buf[0] = index <= ready ? '1' : '0'; buf[1] = '\\n'; buf[2] = 0;
    return 2;
}
""" + body.group(0) + """
int main(void)
{
    unsigned synced = 999;
    count = 11; ready = 11; cells_value = 2;
    if (cpufreq_icc_provider_synced("qnoc", 11, 2, &synced) != 1 || synced != 11) return 1;
    ready = 10;
    if (cpufreq_icc_provider_synced("qnoc", 11, 2, &synced) != 0 || synced != 10) return 2;
    count = 10; ready = 10;
    if (cpufreq_icc_provider_synced("qnoc", 11, 2, &synced) != 0) return 3;
    count = 12; ready = 12;
    if (cpufreq_icc_provider_synced("qnoc", 11, 2, &synced) != -22) return 4;
    count = 11; ready = 11; cells_value = 1;
    if (cpufreq_icc_provider_synced("qnoc", 11, 2, &synced) != -22) return 5;
    count = 1; ready = 1; cells_value = 1;
    if (cpufreq_icc_provider_synced("osm-l3", 1, 1, &synced) != 1 || synced != 1) return 6;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            source_path, binary = Path(directory) / "icc-sync.c", Path(directory) / "icc-sync"
            source_path.write_text(portable)
            compiled = subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                       str(source_path), "-o", str(binary)], capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr.decode(errors="replace"))
            result = subprocess.run([str(binary)], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, "ICC sync helper accepted pending or malformed inventory")

    def test_actual_c_wait_icc_sync_enforces_completed_deadline_before_reporting_or_writing(self):
        source = (consumer.HERE / "mm8013_ktz_consumer_init.c").read_text()
        wait_fn = re.search(r"static void cpufreq_wait_icc_sync\(void\)\n\{.*?^\}",
                            source, re.M | re.S)
        self.assertIsNotNone(wait_fn)
        portable = """
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
struct timespec { long tv_sec; long tv_nsec; };
#define CPUFREQ_ICC_QNOC_PROVIDERS 11
#define CPUFREQ_ICC_OSM_L3_PROVIDERS 1
#define CPUFREQ_ICC_SYNC_MAX_NS 120000000000UL
#define CPUFREQ_ICC_SYNC_POLL_NS 10000000UL
static jmp_buf aborted_jmp;
static char aborted_reason[64];
static long aborted_rc;
static int emitted_sync, subsequent_writes;
static unsigned poll_calls;
static unsigned long fake_times[8];
static unsigned time_idx;
static unsigned ready_on_poll;
static unsigned long cpufreq_now(void) { return fake_times[time_idx++]; }
__attribute__((noreturn)) static void cpufreq_abort(const char *step, long rc)
{
    snprintf(aborted_reason, sizeof(aborted_reason), "%s", step);
    aborted_rc = rc;
    longjmp(aborted_jmp, 1);
}
static long cpufreq_icc_provider_synced(const char *driver, unsigned expected, u32 cells, unsigned *synced)
{
    (void)cells;
    if (strcmp(driver, "/sys/bus/platform/drivers/qnoc-sm8250") == 0) poll_calls++;
    if (poll_calls >= ready_on_poll) { *synced = expected; return 1; }
    *synced = 0; return 0;
}
static long S2(long n, const void *a, void *b) { (void)n; (void)a; (void)b; return 0; }
static void cpufreq_begin(const char *record) { if (strcmp(record, "icc-sync") == 0) emitted_sync++; }
static void adc5_integer(const char *k, unsigned long v) { (void)k; (void)v; }
static void adc5_end(void) {}
""" + wait_fn.group(0) + """
static void run_sequence(void)
{
    cpufreq_wait_icc_sync();
    subsequent_writes++;
}
int main(void)
{
    /* Case 1: providers become ready on poll 2 right at exact 120s deadline -> accepted */
    emitted_sync = 0; subsequent_writes = 0; poll_calls = 0; time_idx = 0; ready_on_poll = 2;
    aborted_reason[0] = 0; aborted_rc = 0;
    fake_times[0] = 1000UL; /* started */
    fake_times[1] = 1000UL + CPUFREQ_ICC_SYNC_MAX_NS - CPUFREQ_ICC_SYNC_POLL_NS; /* poll 1 now */
    fake_times[2] = 1000UL + CPUFREQ_ICC_SYNC_MAX_NS; /* poll 2 completed == exact deadline */
    if (setjmp(aborted_jmp) != 0) return 1;
    run_sequence();
    if (emitted_sync != 1 || subsequent_writes != 1) return 2;

    /* Case 2: providers become ready on poll 2 after sleeping 1ns past 120s deadline -> rejected, no writes */
    emitted_sync = 0; subsequent_writes = 0; poll_calls = 0; time_idx = 0; ready_on_poll = 2;
    aborted_reason[0] = 0; aborted_rc = 0;
    fake_times[0] = 1000UL; /* started */
    fake_times[1] = 1000UL + CPUFREQ_ICC_SYNC_MAX_NS - CPUFREQ_ICC_SYNC_POLL_NS; /* poll 1 now */
    fake_times[2] = 1000UL + CPUFREQ_ICC_SYNC_MAX_NS + 1UL; /* poll 2 completed > deadline */
    if (setjmp(aborted_jmp) == 0) {
        run_sequence();
        return 3;
    }
    if (strcmp(aborted_reason, "icc-sync-deadline") != 0 || aborted_rc != -110) return 4;
    if (emitted_sync != 0 || subsequent_writes != 0) return 5;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            source_path, binary = Path(directory) / "wait-sync.c", Path(directory) / "wait-sync"
            source_path.write_text(portable)
            compiled = subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                       str(source_path), "-o", str(binary)], capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stderr.decode(errors="replace"))
            result = subprocess.run([str(binary)], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, f"wait_icc_sync deadline check failed: rc={result.returncode}")

    def test_serial_requires_icc_sync_completed_not_after_first_prepared_start(self):
        base = serial_fixture()
        equal_boundary = base.replace(
            "started_ns=999000 completed_ns=999000",
            "started_ns=999000 completed_ns=1000000",
            1,
        )
        parsed = consumer.validate_cpufreq_log(equal_boundary, self.dt)
        self.assertEqual(parsed["icc_sync"]["completed_ns"], 1000000)
        self.assertEqual(parsed["prepared"][0]["started_ns"], 1000000)
        inverted = base.replace(
            "started_ns=999000 completed_ns=999000",
            "started_ns=999000 completed_ns=2000000",
            1,
        )
        with self.assertRaisesRegex(ValueError, "low-state preparation"):
            consumer.validate_cpufreq_log(inverted, self.dt)

    def test_serial_observes_56_records_and_six_bounded_transitions(self):
        self.assertEqual((self.serial["records"], self.serial["transition_count"],
                          self.serial["feedback_count"]), (56, 6, 18))
        self.assertEqual([(row["domain"], row["index"]) for row in self.serial["transitions"]], list(SEQUENCE))
        self.assertEqual(self.serial["icc_sync"]["qnoc"], 11)
        self.assertEqual(self.serial["icc_sync"]["osm_l3"], 1)
        self.assertEqual(self.serial["icc_sync"]["providers"], 12)
        self.assertFalse(self.serial["physical_dvfs_verified"])
        prefixed = "\n".join("[   12.123456] " + line for line in serial_fixture().splitlines()) + "\n"
        observed = consumer.validate_cpufreq_log(prefixed, self.dt)
        self.assertEqual(observed, self.serial)

    def test_serial_mask_frequency_feedback_and_governor_mismatch_fail(self):
        changes = (
            ("related_mask=112", "related_mask=15"),
            ("index=1 khz=518400", "index=1 khz=518401"),
            ("governor=performance", "governor=powersave"),
            ("actual=1190400", "actual=844800"),
            ("opp_phandle=104", "opp_phandle=100"),
            ("freq_phandle=90", "freq_phandle=91"),
            ("polls=1", "polls=202"),
        )
        for old, new in changes:
            with self.subTest(old=old), self.assertRaises(ValueError):
                consumer.validate_cpufreq_log(serial_fixture().replace(old, new, 1), self.dt)

    def test_serial_duplicates_split_markers_and_incomplete_tail_fail(self):
        rows = serial_fixture().splitlines()
        candidates = ("\n".join(rows[:-1]) + "\n", "\n".join(rows + [rows[-1]]) + "\n",
                      serial_fixture().replace("record=prepared domain=0", "record=prepared\n domain=0", 1),
                      serial_fixture().replace(MARKER, "prefix " + MARKER, 1),
                      serial_fixture().replace("completed_ns=1000010", "completed_ns=4000000011", 1))
        for text in candidates:
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                consumer.validate_cpufreq_log(text, self.dt)

    def test_icc_sync_requires_exact_inventory_deadline_and_poll_spacing(self):
        good = serial_fixture()
        sync_line = next(line for line in good.splitlines() if "record=icc-sync " in line)
        candidates = (
            good.replace("qnoc=11", "qnoc=10", 1),
            good.replace("providers=12", "providers=11", 1),
            good.replace("polls=1", "polls=0", 1),
            good.replace("polls=1", "polls=2", 1),
            good.replace("completed_ns=999000", "completed_ns=120000999001", 1),
            good.replace(sync_line + "\n", "", 1),
            good.replace(sync_line + "\n", sync_line + "\n" + sync_line + "\n", 1),
        )
        for text in candidates:
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                consumer.validate_cpufreq_log(text, self.dt)

    def test_trace_requires_request_vote_and_all_three_actual_getters(self):
        result = consumer.validate_cpufreq_trace(Path("unused"), self.serial, snapshot=trace_fixture())
        self.assertEqual(result["selected_transition_count"], 6)
        self.assertEqual([row["l3_index"] for row in result["selected"]], [1, 1, 2, 1, 2, 1])
        self.assertEqual([len(row["domain_state_feedback"]) for row in result["selected"]], [3] * 6)
        self.assertEqual(result["unselected_l3_indices"], [3])
        self.assertFalse(result["effective_l3_clock_verified"])
        self.assertFalse(result["ddr_traffic_verified"])
        self.assertFalse(result["lmh_irq_delivery_verified"])

    def test_perf_echo_cannot_substitute_for_domain_state(self):
        rows = trace_fixture().decode().splitlines()
        raw = ("\n".join(line for line in rows if "domain-state" not in line) + "\n").encode()
        with self.assertRaises(ValueError):
            consumer.validate_cpufreq_trace(Path("unused"), self.serial, snapshot=raw)

    def test_missing_selected_icc_vote_cannot_use_boot_floor(self):
        rows = trace_fixture().decode().splitlines()
        raw = ("\n".join(line for line in rows if not (
            "qcom-devfreq-fw-performance" in line and "value 0x3 " not in line)) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "L3 request"):
            consumer.validate_cpufreq_trace(Path("unused"), self.serial, snapshot=raw)

    def test_unresolved_sync_floor_does_not_pass_selected_requests(self):
        raw = trace_fixture().decode()
        rows = []
        for line in raw.splitlines():
            if "qcom-devfreq-fw-performance" in line:
                line = line.replace("value 0x1 ", "value 0x3 ").replace("value 0x2 ", "value 0x3 ")
            rows.append(line)
        with self.assertRaisesRegex(ValueError, "sync floor"):
            consumer.validate_cpufreq_trace(Path("unused"), self.serial,
                                            snapshot=("\n".join(rows) + "\n").encode())

    def failed_l3_window(self, raw, file_limit=None):
        prefix = ("selected CPU transition lacks the derived L3 request; "
                  "unresolved ICC sync floor is not a pass; diagnostic=")
        with self.assertRaises(ValueError) as failure:
            consumer.validate_cpufreq_trace(Path("PRIVATE_UNUSED_TRACE"), self.serial,
                                            file_limit=file_limit, snapshot=raw)
        message = str(failure.exception)
        self.assertTrue(message.startswith(prefix))
        self.assertLessEqual(len(message.encode("ascii")), 4096)
        detail = json.loads(message[len(prefix):])
        self.assertEqual(detail["schema"], "tb371fc-cpufreq-l3-failed-window-v1")
        self.assertFalse(detail["qualified"])
        self.assertFalse(detail["sync_floor_cause_proven"])
        self.assertFalse(detail["effective_l3_clock_verified"])
        self.assertTrue(detail["generic_writes_precede_callback_return"])
        self.assertEqual(detail["trace"],
                         consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))
        self.assertEqual(detail["diagnostic_message_max_bytes"], 4096)
        self.assertEqual(detail["line_numbering"], "one-based validator splitlines ordinal")
        self.assertNotIn("PRIVATE_UNUSED_TRACE", message)
        return detail, message

    def test_l3_window_diagnostic_distinguishes_zero_writes(self):
        rows = trace_fixture().decode().splitlines()
        first = next(i for i, row in enumerate(rows)
                     if "memory_region_ops_write" in row and
                     "qcom-cpufreq-hw-epss-performance-state" in row)
        vote = next(i for i in range(first + 1, len(rows))
                    if "qcom-devfreq-fw-performance" in rows[i])
        del rows[vote]
        request_lines = [i for i, row in enumerate(rows, 1)
                         if "memory_region_ops_write" in row and
                         "qcom-cpufreq-hw-epss-performance-state" in row]
        raw = ("\n".join(rows) + "\n").encode()
        detail, _ = self.failed_l3_window(raw)
        self.assertEqual(detail["reason"], "no_l3_write")
        self.assertEqual(detail["seq"], 0)
        self.assertEqual(detail["cpu_request"],
                         {"line": first + 1, "domain": 0, "index": 3, "cpu": 0,
                          "before": [0, 0, 0], "after": [3, 0, 0]})
        self.assertEqual(detail["end_exclusive"], request_lines[1])
        self.assertEqual((detail["aggregate_peak_kBps"], detail["derived_request_hz"],
                          detail["expected_l3_index"]), (19660800, 614400000, 1))
        self.assertEqual(detail["l3_write_count"], 0)
        self.assertEqual(detail["l3_index_counts"], [0, 0, 0, 0])
        self.assertEqual(detail["l3_mismatching_write_count"], 0)
        self.assertEqual(detail["l3_writes_sample"], [])
        self.assertIsNone(detail["l3_first_unexpected"])
        self.assertTrue(detail["l3_samples_complete"])
        self.assertEqual(detail["l3_omitted_write_count"], 0)
        self.assertEqual(detail["trace_file_limit_bytes"], consumer.PDC_TRACE_MAX_BYTES)

    def test_l3_window_diagnostic_reports_first_wrong_index_only(self):
        rows = trace_fixture().decode().splitlines()
        for i, row in enumerate(rows):
            if "qcom-devfreq-fw-performance" in row:
                rows[i] = row.replace("value 0x1 ", "value 0x3 ").replace("value 0x2 ", "value 0x3 ")
        first = next(i for i, row in enumerate(rows)
                     if "memory_region_ops_write" in row and
                     "qcom-cpufreq-hw-epss-performance-state" in row)
        raw = ("\n".join(rows) + "\n").encode()
        detail, _ = self.failed_l3_window(raw)
        expected = {"line": first + 2, "index": 3, "cpu": 0}
        self.assertEqual((detail["reason"], detail["seq"]), ("unexpected_l3_index", 0))
        self.assertEqual(detail["l3_write_count"], 1)
        self.assertEqual(detail["l3_index_counts"], [0, 0, 0, 1])
        self.assertEqual(detail["l3_mismatching_write_count"], 1)
        self.assertEqual(detail["l3_writes_sample"], [expected])
        self.assertEqual(detail["l3_first_unexpected"], expected)
        self.assertTrue(detail["l3_samples_complete"])
        self.assertEqual(detail["l3_sample_limit"], 16)
        self.assertEqual(detail["l3_omitted_write_count"], 0)

    def test_l3_window_diagnostic_bounds_samples_but_counts_every_vote(self):
        rows = trace_fixture().decode().splitlines()
        first = next(i for i, row in enumerate(rows)
                     if "memory_region_ops_write" in row and
                     "qcom-cpufreq-hw-epss-performance-state" in row)
        values = [1] * 512 + [0, 2, 3] + [1] * 512
        rows[first + 1:first + 2] = [
            mmio("write", 0x18590320, value, "qcom-devfreq-fw-performance", 7)
            for value in values]
        rows.insert(0, "PRIVATE_UNRELATED_NOTE ignored by the existing trace grammar")
        raw = ("\n".join(rows) + "\n").encode()
        detail, message = self.failed_l3_window(raw, len(raw) + 1)
        first_vote_line = first + 3
        vote_lines = list(range(first_vote_line, first_vote_line + len(values)))
        self.assertEqual(detail["l3_write_count"], 1027)
        self.assertEqual(detail["l3_index_counts"], [1, 1024, 1, 1])
        self.assertEqual(detail["l3_mismatching_write_count"], 3)
        self.assertEqual(detail["l3_writes_sample"],
                         [{"line": line, "index": 1, "cpu": 7}
                          for line in vote_lines[:8] + vote_lines[-8:]])
        self.assertEqual(detail["l3_first_unexpected"],
                         {"line": first_vote_line + 512, "index": 0, "cpu": 7})
        self.assertNotIn(detail["l3_first_unexpected"], detail["l3_writes_sample"])
        self.assertFalse(detail["l3_samples_complete"])
        self.assertEqual(detail["l3_omitted_write_count"], 1011)
        self.assertEqual(detail["target_events"],
                         sum(row.startswith("memory_region_ops_") for row in rows))
        self.assertEqual(detail["trace_file_limit_bytes"], len(raw) + 1)
        self.assertNotIn("PRIVATE_UNRELATED_NOTE", message)
        self.assertNotIn("mr 0x1234", message)

    def test_l3_window_diagnostic_leaves_success_and_later_failure_order_intact(self):
        raw = trace_fixture()
        result = consumer.validate_cpufreq_trace(Path("unused"), self.serial, snapshot=raw)
        self.assertEqual(result["trace"], consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))
        self.assertEqual([row["l3_index"] for row in result["selected"]], [1, 1, 2, 1, 2, 1])
        self.assertEqual(result["selected_transition_count"], 6)
        self.assertNotIn("diagnostic", result)
        self.assertNotIn("reason", result)
        rows = raw.decode().splitlines()
        first = next(i for i, row in enumerate(rows)
                     if "memory_region_ops_write" in row and
                     "qcom-cpufreq-hw-epss-performance-state" in row)
        votes = [i for i in range(first + 1, len(rows))
                 if "qcom-devfreq-fw-performance" in rows[i]]
        rows[votes[4]] = rows[votes[4]].replace("value 0x2 ", "value 0x0 ")
        detail, _ = self.failed_l3_window(("\n".join(rows) + "\n").encode())
        self.assertEqual((detail["reason"], detail["seq"], detail["expected_l3_index"]),
                         ("unexpected_l3_index", 4, 2))
        self.assertEqual(detail["cpu_request"]["after"], [0, 0, 3])
        self.assertEqual(detail["l3_first_unexpected"],
                         {"line": votes[4] + 1, "index": 0, "cpu": 4})

    def test_wrong_domain_state_dcvs_width_and_sparse_address_fail(self):
        changes = (
            ("addr 0x18591020 value 0x15 ", "addr 0x18591020 value 0x0 "),
            ("addr 0x185910b0 value 0x0 ", "addr 0x185910b0 value 0x1 "),
            ("addr 0x18591320 ", "addr 0x18591324 "),
            ("addr 0x18590320 ", "addr 0x18590090 "),
            ("size 4 name 'qcom-cpufreq-hw-epss-enable'", "size 2 name 'qcom-cpufreq-hw-epss-enable'"),
            ("value 0x40040015 ", "value 0x40010015 "),
        )
        for old, new in changes:
            with self.subTest(old=old), self.assertRaises(ValueError):
                consumer.validate_cpufreq_trace(Path("unused"), self.serial,
                                                snapshot=trace_fixture().replace(old.encode(), new.encode(), 1))

    def test_selected_peer_getter_missing_is_not_isolated_success(self):
        rows = trace_fixture().decode().splitlines()
        first_request = next(i for i, row in enumerate(rows) if "memory_region_ops_write" in row and
                             "qcom-cpufreq-hw-epss-performance-state" in row)
        target = next(i for i in range(first_request + 1, len(rows))
                      if "addr 0x18593020 " in rows[i])
        del rows[target]
        with self.assertRaisesRegex(ValueError, "every domain"):
            consumer.validate_cpufreq_trace(Path("unused"), self.serial,
                                            snapshot=("\n".join(rows) + "\n").encode())

    def test_extra_request_irq_and_post_shutdown_event_fail(self):
        raw = trace_fixture()
        extra = mmio("write", 0x18591320, 0, "qcom-cpufreq-hw-epss-performance-state").encode() + b"\n"
        candidates = (
            raw.replace(b"qemu_system_shutdown_request", extra + b"qemu_system_shutdown_request"),
            raw.replace(b"qemu_system_shutdown_request", b"gicv3_icc_iar1_read GICv3 ICC_IAR1 read cpu 0x0 value 0x3e\nqemu_system_shutdown_request"),
            raw + mmio("read", 0x1000, 0, "unrelated").encode() + b"\n",
        )
        for candidate in candidates:
            with self.subTest(size=len(candidate)), self.assertRaises(ValueError):
                consumer.validate_cpufreq_trace(Path("unused"), self.serial, snapshot=candidate)

    def test_new_profile_shares_one_trace_snapshot_with_all_retained_domains(self):
        old = existing.ConsumerAcceptanceTests(); old.setUp()
        serial = (old._adc5_28_serial() + "\n" + tsens.serial_fixture() + "\n" +
                  serial_fixture() + "Linux version 6.12.114-tb371fc-icc1 fixture\n")
        raw = ("\n".join(old._combined_llcc_trace().splitlines()[:-1]) + "\n" +
               "\n".join(old._adc5_multi_trace(revision_counts={0: 3, 2: 4, 4: 3}).splitlines()[:-1]) + "\n" +
               "\n".join(tsens.trace_fixture().splitlines()[:-1]) + "\n").encode() + trace_fixture()
        dt = consumer.check_tsens_dtb(tsens.dt_nodes(), tsens.strings)
        with mock.patch.object(consumer, "read_pdc_trace", return_value=(
                raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))) as reader:
            result = consumer.validate_profile_run(serial, consumer.CPUFREQ_PROFILE, Path("unused"),
                tsens_configuration=tsens.CONFIG, tsens_dt_contract=dt, cpufreq_dt_contract=self.dt)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["checks"], 184)
        self.assertEqual(result["cpufreq_reference"]["transition_count"], 6)
        for key in ("pdc_mmio", "llcc_mmio", "adc5_multi_event_trace", "adc5_28_probe_trace",
                    "tsens_reference_trace", "cpufreq_reference_trace"):
            self.assertEqual(result[key]["trace"]["sha256"], consumer.sha(raw))

    def test_old_kernel_banner_or_cpu_marker_on_old_profile_cannot_qualify(self):
        with self.assertRaises(ValueError):
            consumer.validate_profile_run(consumer.BOOT_BANNER + "\n" + serial_fixture(),
                                          consumer.TSENS_PROFILE)
        with self.assertRaises(ValueError):
            consumer.validate_profile_run(serial_fixture(), consumer.CPUFREQ_PROFILE)

    def test_new_launch_only_adds_explicit_so01_df01_reference_globals(self):
        old = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.TSENS_PROFILE,
                               pdc_trace=Path("trace"), tsens_configuration=tsens.CONFIG)
        new = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.CPUFREQ_PROFILE,
                               pdc_trace=Path("trace"), tsens_configuration=tsens.CONFIG)
        self.assertEqual(new, old + [
            "-global", "qcom-cpufreq-hw-epss.enabled-reference=on",
            "-global", "qcom-cpufreq-hw-epss.reference-lut-identity=0x534f3031",
            "-global", "qcom-cpufreq-hw-epss.reference-dcvs-control=0",
            "-global", "qcom-cpufreq-hw-epss.reference-boot-perf-index=0",
            "-global", "qcom-devfreq-fw.enabled-reference=on",
            "-global", "qcom-devfreq-fw.reference-boot-perf-index=0"])
        with self.assertRaises(ValueError):
            consumer.command(Path("qemu"), Path("inputs"), profile=consumer.CPUFREQ_PROFILE, pdc_trace=Path("trace"))

    def test_external_bundle_pin_is_required_before_any_file_or_process(self):
        with mock.patch.object(consumer, "read_observation_snapshot",
                               side_effect=AssertionError("no input read permitted")), \
             mock.patch.object(consumer.subprocess, "run", side_effect=AssertionError("no process permitted")):
            for directory, pin in ((None, None), (Path("unavailable"), None), (None, "a" * 64),
                                   (Path("unavailable"), "unknown")):
                with self.subTest(pin=pin), self.assertRaises(ValueError):
                    consumer.read_cpufreq_bundle(directory, pin)

    def test_complete_bundle_format_records_producer_signature_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); _, pin = bundle_fixture(root)
            summary, raw = consumer.read_cpufreq_bundle(root, pin)
            self.assertEqual(summary["new_signed_module_count"], 15)
            self.assertEqual(summary["old_modules_reused"], 0)
            self.assertTrue(summary["producer_signature_verification"])
            self.assertFalse(summary["consumer_cryptographic_reverification"])
            self.assertFalse(summary["physical_or_guest_qualification"])
            consumer.verify_cpufreq_bundle_retained(root, raw)

    def test_original_modes_are_distinct_from_public_copy_byte_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            record, _ = bundle_fixture(Path(tmp))
        record["generated_certificate"]["mode"] = "0600"
        for row in record["modules"]:
            row["installed_identity"]["mode"] = "0755"
        self.assertEqual(consumer.cpufreq_bundle_record(record), record["public_files"])
        for role in ("certificate", "installed_module"):
            for key, value in (("bytes", True), ("bytes", 1), ("sha256", "0" * 64),
                               ("mode", "invalid"), ("mode", 644)):
                candidate = copy.deepcopy(record)
                original = (candidate["generated_certificate"] if role == "certificate" else
                            candidate["modules"][0]["installed_identity"])
                original[key] = value
                with self.subTest(role=role, key=key, value=value), self.assertRaises(ValueError):
                    consumer.cpufreq_bundle_record(candidate)
        for name in ("signing-certificate.der", "modules/aux-bridge.ko"):
            candidate = copy.deepcopy(record)
            candidate["public_files"][name]["mode"] = "0755"
            with self.subTest(public_file=name), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(candidate)
        candidate = copy.deepcopy(record)
        candidate["modules"][0]["identity"]["mode"] = "0755"
        with self.assertRaises(ValueError):
            consumer.cpufreq_bundle_record(candidate)

    def test_modules_dep_identity_preserves_producer_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); record, pin = bundle_fixture(root)
            dep_text = "".join("kernel/fixtures/" + row["filename"] + ":\n"
                               for row in record["modules"]).encode("ascii")
            self.assertEqual(record["dependency_closure"]["modules_dep"],
                             {"bytes": len(dep_text), "sha256": consumer.sha(dep_text), "mode": "0644"})
            summary, raw = consumer.read_cpufreq_bundle(root, pin)
            self.assertTrue(summary["producer_dependency_closure_verification"])
            self.assertFalse(summary["consumer_dependency_graph_reverification"])
            self.assertNotIn("modules.dep", raw)
            self.assertEqual(len(raw), 22)
        # The original depmod file mode is not the public-copy mode contract.
        record["dependency_closure"]["modules_dep"]["mode"] = "0600"
        self.assertEqual(consumer.cpufreq_bundle_record(record), record["public_files"])

    def test_modules_dep_identity_requires_exact_typed_nonempty_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            record, _ = bundle_fixture(Path(tmp))
        valid = record["dependency_closure"]["modules_dep"]
        invalid = [None, [], {}, {"module.ko": []},
                   {key: value for key, value in valid.items() if key != "mode"},
                   {**valid, "extra": 0}]
        for key, values in (
                ("bytes", (False, True, 0, -1, "1", 1.5, 128 * 1024 * 1024 + 1)),
                ("sha256", ("", "a" * 63, "A" * 64, "z" * 64, None, 1)),
                ("mode", ("", "644", "0o644", "8888", "06444", 644, None))):
            invalid.extend({**valid, key: value} for value in values)
        for index, identity in enumerate(invalid):
            candidate = copy.deepcopy(record)
            candidate["dependency_closure"]["modules_dep"] = identity
            with self.subTest(index=index), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(candidate)

    def test_bundle_roots_are_direct_before_read_or_retention_walk(self):
        for symlink, directory in ((True, True), (True, False), (False, False)):
            with self.subTest(symlink=symlink, directory=directory), \
                 mock.patch.object(consumer.Path, "is_symlink", return_value=symlink), \
                 mock.patch.object(consumer.Path, "is_dir", return_value=directory), \
                 mock.patch.object(consumer.Path, "rglob",
                                   side_effect=AssertionError("root must be checked before traversal")), \
                 mock.patch.object(consumer, "read_observation_snapshot",
                                   side_effect=AssertionError("root must be checked before payload read")), \
                 mock.patch.object(consumer, "verify_retained_observation",
                                   side_effect=AssertionError("root must be checked before retained payload read")):
                with self.assertRaisesRegex(ValueError, "root must be a direct directory"):
                    consumer.read_cpufreq_bundle(Path("ordinary-root-fixture"), "a" * 64)
                with self.assertRaisesRegex(ValueError, "root must be a direct directory"):
                    consumer.verify_cpufreq_bundle_retained(Path("ordinary-root-fixture"), {})

    def test_bundle_flags_release_closure_and_signing_policy_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            record, _ = bundle_fixture(Path(tmp))
        cases = []
        for key, value in (("qualified_bundle", False), ("qualified_bundle", 1),
                           ("physical_or_guest_qualification", True), ("kernel_release", "6.12.114-tb371fc-round17"),
                           ("private_key_removed", False)):
            candidate = copy.deepcopy(record); candidate[key] = value; cases.append(candidate)
        candidate = copy.deepcopy(record); candidate["key_policy"]["private_key_uploaded"] = True; cases.append(candidate)
        candidate = copy.deepcopy(record); candidate["dependency_closure"]["selected_count"] = 14; cases.append(candidate)
        candidate = copy.deepcopy(record); candidate["modules"][0]["depends"] = ["not_in_bundle"]; cases.append(candidate)
        candidate = copy.deepcopy(record); candidate["modules"][0]["signature"]["verified_with_exact_generated_certificate"] = False; cases.append(candidate)
        candidate = copy.deepcopy(record); candidate["modules"][0]["vermagic"] = "6.12.114-tb371fc-round17"; cases.append(candidate)
        for index, candidate in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(candidate)

    def test_bundle_payload_changes_missing_files_and_unknown_leaf_fail(self):
        for mutation in ("changed", "missing", "extra"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); _, pin = bundle_fixture(root)
                if mutation == "changed":
                    (root / "modules/drm.ko").write_bytes(b"wrong cohort")
                elif mutation == "missing":
                    (root / "modules/drm.ko").unlink()
                else:
                    (root / "unexpected.pem").write_bytes(b"not accepted")
                with self.subTest(mutation=mutation), self.assertRaises((ValueError, OSError)):
                    consumer.read_cpufreq_bundle(root, pin)

    def test_kernel_config_cannot_disable_forced_signing_or_builtin_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); bundle_fixture(root); config = (root / "config").read_bytes()
        for key in ("CONFIG_MODULE_SIG_FORCE", "CONFIG_MODULE_SIG_ALL",
                    "CONFIG_INTERCONNECT_QCOM_OSM_L3", "CONFIG_ARM_QCOM_CPUFREQ_HW",
                    "CONFIG_CPU_FREQ_GOV_PERFORMANCE"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                consumer.cpufreq_config(config.replace((key + "=y").encode(), (key + "=m").encode()))

    def test_explicit_uncompressed_kernel_module_policy_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); bundle_fixture(root); config = (root / "config").read_bytes()
        for replacement in (b"CONFIG_MODULE_COMPRESS=y", b"CONFIG_MODULE_COMPRESS_NONE=y"):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                consumer.cpufreq_config(config.replace(b"# CONFIG_MODULE_COMPRESS is not set", replacement))

    def test_retained_bundle_missing_or_changed_is_not_requalified(self):
        for remove in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); _, pin = bundle_fixture(root)
                _, raw = consumer.read_cpufreq_bundle(root, pin)
                if remove:
                    (root / "bundle.json").unlink()
                else:
                    (root / "bundle.json").write_bytes(b"{}")
                with self.subTest(remove=remove), self.assertRaises((ValueError, OSError)):
                    consumer.verify_cpufreq_bundle_retained(root, raw)

    def test_old_image_identity_cannot_be_used_as_icc1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); _, pin = bundle_fixture(root)
            with mock.patch.object(consumer, "IMAGE_SHA", consumer.sha((root / "Image").read_bytes())), \
                 self.assertRaisesRegex(ValueError, "new AArch64"):
                consumer.read_cpufreq_bundle(root, pin)

    def test_archive_replaces_every_old_module_and_preserves_other_entries(self):
        compressed = (consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes()
        self.assertEqual(consumer.sha(compressed), consumer.INITRD_SHA)
        original = gzip.decompress(compressed)
        modules = {name: ("new-abi-fixture-" + name).encode() for name in consumer.CPUFREQ_MODULES}
        output = consumer.replace_cpufreq_payloads(original, b"new-pid1-fixture", modules)
        before, after = consumer.parse_newc(original), consumer.parse_newc(output)
        changed = {"init"} | {"lib/modules/" + name for name in modules}
        self.assertEqual([(n, f, d) for n, f, d in before if n not in changed],
                         [(n, f, d) for n, f, d in after if n not in changed])
        actual = {n: d for n, _, d in after}
        self.assertEqual(actual["init"], b"new-pid1-fixture")
        for name, raw in modules.items():
            self.assertEqual(actual["lib/modules/" + name], raw)
        del modules["drm.ko"]
        with self.assertRaises(ValueError):
            consumer.replace_cpufreq_payloads(original, b"init", modules)

    def test_sealed_initramfs_contract_verifies_icc1_bundle_and_validate_log_blocks_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_rec, pin = bundle_fixture(root)
            _, bundle_raw = consumer.read_cpufreq_bundle(root, pin)
        compressed = (consumer.EVIDENCE / "round17-initramfs.cpio.gz").read_bytes()
        original = gzip.decompress(compressed)
        init_bytes = b"sealed-icc1-pid1"
        modules = {name: bundle_raw["modules/" + name] for name in consumer.CPUFREQ_MODULES}
        rebuilt = gzip.compress(consumer.replace_cpufreq_payloads(original, init_bytes, modules), mtime=0)
        build_record = {
            "profile": consumer.CPUFREQ_PROFILE,
            "icc_kernel_bundle": bundle_rec,
            "inputs": {
                "round17_archive_skeleton": consumer.INITRD_SHA,
                "old_modules_reused": 0,
                "new_signed_modules": 15,
            },
            "artifacts": {"init": {"bytes": len(init_bytes), "sha256": consumer.sha(init_bytes)}},
        }
        consumer.verify_built_initramfs_contract(rebuilt, build_record, bundle_raw=bundle_raw)
        bad_raw = dict(bundle_raw)
        bad_raw["modules/drm.ko"] = b"tampered-drm"
        with self.assertRaisesRegex(ValueError, "sealed runtime archive modules differ"):
            consumer.verify_built_initramfs_contract(rebuilt, build_record, bundle_raw=bad_raw)
        with self.assertRaisesRegex(ValueError, "markers require profile-aware run validation"):
            consumer.validate_log(serial_fixture())


def ufs_serial_fixture(failed=None):
    # Ordinary synthetic sysfs/protocol fixture, independent of production constants.
    hci = "/sys/devices/platform/soc@0/1d84000.ufshc"
    scsi = hci + "/host0/target0:0:0/0:0:0:0"
    rows = [
        f"record=identity name=hci path={hci}",
        f"record=identity name=block path={scsi}/block/sda",
        f"record=identity name=scsi path={scsi}",
        "record=identity name=iommu_group path=/sys/kernel/iommu_groups/7",
    ]
    checks = (("hci_bound", 1), ("phy_bound", 1), ("block_parent", 1), ("scsi_lun0", 1),
              ("iommu_default_dma_strict", 1), ("block_open", 1), ("sector_bytes", 4096),
              ("capacity_bytes", 67108864), ("direct_write_bytes", 32768),
              ("fsync_rc", 0), ("direct_read_equal", 1), ("close_rc", 0),
              ("reopen_equal", 1), ("final_close_rc", 0))
    for name, expected in checks:
        actual = -5 if name == failed else expected
        rows.append(f"record=check name={name} actual={actual} expected={expected}")
    rows.append(f"record=result checks=14 failures={int(failed is not None)}")
    return "".join("[   1.250000] TB371FC_UFS_REFERENCE_V1 " + row + "\n" for row in rows).encode()


class UfsReferenceContractTests(unittest.TestCase):
    def config(self):
        return b"\n".join((
            b"CONFIG_SCSI=y", b"CONFIG_BLK_DEV_SD=y", b"CONFIG_SCSI_UFSHCD=y",
            b"CONFIG_SCSI_UFSHCD_PLATFORM=y", b"CONFIG_SCSI_UFS_QCOM=y",
            b"CONFIG_PHY_QCOM_QMP=y", b"CONFIG_PHY_QCOM_QMP_UFS=y",
            b"CONFIG_ARM_SMMU=y", b"CONFIG_IOMMU_DEFAULT_DMA_STRICT=y")) + b"\n"

    def test_build_run_opt_in_must_match_and_is_cpu_profile_only(self):
        self.assertIsNone(consumer.bind_ufs_reference_configuration(False, consumer.PROFILE, {}))
        config = consumer.ufs_reference_configuration(True, consumer.CPUFREQ_PROFILE)
        self.assertEqual(config["disk_bytes"], 67108864)
        self.assertEqual(config["lun"], 0)
        self.assertEqual(consumer.bind_ufs_reference_configuration(
            True, consumer.CPUFREQ_PROFILE, {"ufs_reference_configuration": config}), config)
        for enabled, profile, build in (
            (True, consumer.PROFILE, {}),
            (True, consumer.CPUFREQ_PROFILE, {}),
            (False, consumer.CPUFREQ_PROFILE, {"ufs_reference_configuration": config}),
            (1, consumer.CPUFREQ_PROFILE, {"ufs_reference_configuration": config}),
            (True, consumer.CPUFREQ_PROFILE, {"ufs_reference_configuration": dict(config, lun=False)}),
        ):
            with self.subTest(enabled=enabled, profile=profile), self.assertRaises(ValueError):
                consumer.bind_ufs_reference_configuration(enabled, profile, build)

    def test_actual_config_requires_built_in_phy_and_strict_dma(self):
        self.assertEqual(consumer.check_ufs_kernel_config(self.config())["CONFIG_PHY_QCOM_QMP_UFS"], "y")
        for symbol in ("CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS",
                       "CONFIG_SCSI_UFS_QCOM", "CONFIG_BLK_DEV_SD",
                       "CONFIG_ARM_SMMU", "CONFIG_IOMMU_DEFAULT_DMA_STRICT"):
            with self.subTest(symbol=symbol), self.assertRaises(ValueError):
                consumer.check_ufs_kernel_config(self.config().replace(
                    (symbol + "=y").encode(), (symbol + "=m").encode()))
        with self.assertRaises(ValueError):
            consumer.check_ufs_kernel_config(self.config() + b"CONFIG_PHY_QCOM_QMP_UFS=y\n")

    def test_ufs_command_changes_one_blacklist_item_and_adds_only_lun0(self):
        options = {"profile": consumer.CPUFREQ_PROFILE, "pdc_trace": Path("trace"),
                   "tsens_configuration": tsens.CONFIG}
        old = consumer.command(Path("qemu"), Path("inputs"), **options)
        self.assertEqual(old, consumer.command(Path("qemu"), Path("inputs"), ufs_disk=None, **options))
        new = consumer.command(Path("qemu"), Path("inputs"), ufs_disk=Path("private/lun0.raw"), **options)
        expected = list(old)
        at = expected.index("-append") + 1
        expected[at] = expected[at].replace("ufs_qcom_pltform_init,", "", 1)
        self.assertEqual(new[:-6], expected)
        self.assertIn("dwc3_qcom_driver_init", new[new.index("-append") + 1])
        self.assertEqual(json.loads(new[-5]), {"driver": "file", "node-name": "ufs-reference-file",
                                             "filename": "private/lun0.raw"})
        self.assertEqual(new[-3], "driver=raw,node-name=ufs-reference-disk,file=ufs-reference-file")
        self.assertEqual(new[-1], "ufs-lu,bus=ufs0,drive=ufs-reference-disk,lun=0")
        with self.assertRaises(ValueError):
            consumer.command(Path("qemu"), Path("inputs"), ufs_disk=Path("disk"))

    def test_fixture_is_new_empty_disk_and_descriptor_stays_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = consumer.create_ufs_fixture(root)
            try:
                self.assertTrue(fixture["initial"]["entire_disk_zero"])
                self.assertEqual(fixture["initial"]["bytes"], 67108864)
                with self.assertRaises(FileExistsError):
                    consumer.create_ufs_fixture(root)
                argv = consumer.command(Path("qemu"), Path("inputs"), profile=consumer.CPUFREQ_PROFILE,
                    pdc_trace=Path("trace"), tsens_configuration=tsens.CONFIG, ufs_disk=fixture["path"])
                bound = consumer.bind_ufs_fixture_descriptor(argv, fixture)
                self.assertEqual(json.loads(bound[-5])["filename"], f"/proc/self/fd/{fixture['fd']}")
                self.assertEqual(os.pread(fixture["fd"], 4096, 0), bytes(4096))
            finally:
                os.close(fixture["fd"])

    def test_serial_requires_complete_ordered_real_checks_and_ownership(self):
        good = ufs_serial_fixture()
        parsed = consumer.validate_ufs_reference_log(good)
        self.assertTrue(parsed["checks_passed"])
        self.assertEqual(parsed["check_count"], 14)
        failed = consumer.validate_ufs_reference_log(ufs_serial_fixture("fsync_rc"))
        self.assertFalse(failed["checks_passed"])
        self.assertEqual(failed["failure_count"], 1)
        for raw in (good.rsplit(b"\n", 2)[0] + b"\n",
                    good + good.splitlines(keepends=True)[0],
                    good.replace(b"/host0/target0:0:0/0:0:0:0/block/sda",
                                 b"/host1/target1:0:0/1:0:0:0/block/sda", 1),
                    good.replace(b"name=phy_bound actual=1 expected=1",
                                 b"name=hci_bound actual=1 expected=1", 1)):
            with self.subTest(raw=consumer.sha(raw)), self.assertRaises(ValueError):
                consumer.validate_ufs_reference_log(raw)

    def test_host_reads_written_payload_and_unchanged_rest_of_owned_disk(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = consumer.create_ufs_fixture(Path(directory))
            try:
                before = consumer.observe_ufs_reference(ufs_serial_fixture(), fixture)
                self.assertFalse(before["host_payload_verified"])
                expected = bytes((i * 37 + 0x61) & 255 for i in range(32768))
                self.assertEqual(os.pwrite(fixture["fd"], expected, 4194304), 32768)
                os.fsync(fixture["fd"])
                observed = consumer.observe_ufs_reference(ufs_serial_fixture(), fixture)
                self.assertTrue(observed["host_payload_verified"])
                self.assertFalse(observed["passed"])  # Retention/launch admission has not run.
                os.pwrite(fixture["fd"], b"x", 0)
                self.assertFalse(consumer.observe_ufs_reference(
                    ufs_serial_fixture(), fixture)["host_payload_verified"])
            finally:
                os.close(fixture["fd"])

    def test_ufs_retention_does_not_promote_full_profile_or_overwrite_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); fixture = consumer.create_ufs_fixture(root)
            try:
                os.pwrite(fixture["fd"], consumer.ufs_payload(), 4194304)
                raw = ufs_serial_fixture(); path = root / "serial.log"; path.write_bytes(raw)
                observations = {"serial": (raw, consumer.observation_identity(raw, consumer.PDC_TRACE_MAX_BYTES))}
                record = {"guest_checks_completed": False, "error": "CPUFreq strict floor rejected"}
                consumer.retain_ufs_reference(record, observations, fixture, path, True)
                self.assertTrue(record["ufs_reference"]["passed"])
                self.assertFalse(record["guest_checks_completed"])
                self.assertEqual(record["error"], "CPUFreq strict floor rejected")
                path.write_bytes(b"changed retained serial\n")
                consumer.retain_ufs_reference(record, observations, fixture, path, True)
                self.assertFalse(record["ufs_reference"]["passed"])
                self.assertEqual(record["error"], "CPUFreq strict floor rejected")
            finally:
                os.close(fixture["fd"])

    def test_run_preserves_cpu_failure_and_ufs_failure_separately(self):
        # Run the actual launcher control flow with a fake process boundary.
        # It writes an owned test file; no guest, target program or QEMU runs.
        for cpu_failure in (True, False):
            with self.subTest(cpu_failure=cpu_failure), tempfile.TemporaryDirectory() as directory, \
                    contextlib.ExitStack() as stack:
                root = Path(directory)
                old = existing.ConsumerAcceptanceTests(); old.setUp()
                stack.callback(old.doCleanups)
                args = old._run_fixture(root, ufs_serial_fixture().decode())
                args.ufs_reference = True
                args.icc_bundle_sha256 = "1" * 64
                args.qemu_contract = root / "contract.json"
                args.qemu_contract_sha256 = "2" * 64
                build = json.loads((args.artifacts / "build.json").read_text())
                build.update(profile=consumer.CPUFREQ_PROFILE,
                             tsens_reference_configuration=tsens.CONFIG,
                             ufs_reference_configuration=consumer.ufs_reference_configuration(
                                 True, consumer.CPUFREQ_PROFILE))
                (args.artifacts / "build.json").write_text(json.dumps(build))
                for name in ("hw/misc/qcom-tsens24xx.c", "hw/misc/qcom-cpufreq-hw.c",
                             "hw/misc/qcom-devfreq-fw.c", "hw/intc/qcom-pdc.c",
                             "hw/misc/qcom-sm8250-llcc.c", "hw/misc/qcom-sm8250-llcc-data.inc",
                             "hw/misc/qcom-spmi-adc5.c", "hw/misc/qcom-spmi-pmic-arb.c",
                             "hw/intc/arm_gicv3_cpuif.c", "hw/intc/trace-events"):
                    path = args.qemu_source / name; path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("ordinary source identity fixture\n")
                for key in ("TSENS_MODEL_SOURCE_SHA", "CPUFREQ_MODEL_SOURCE_SHA", "CPUFREQ_L3_MODEL_SOURCE_SHA"):
                    stack.enter_context(mock.patch.object(consumer, key,
                        consumer.sha(b"ordinary source identity fixture\n")))
                stack.enter_context(mock.patch.object(consumer, "read_qemu_contract", return_value={"fixture": True}))
                stack.enter_context(mock.patch.object(consumer, "check_dtb", return_value={
                    "tsens_reference": {"configuration": tsens.CONFIG}, "cpufreq_reference": {}}))
                stack.enter_context(mock.patch.object(consumer, "check_cpufreq_runtime_payloads",
                    return_value=({}, {"config": self.config()})))
                stack.enter_context(mock.patch.object(consumer, "verify_cpufreq_bundle_retained"))
                prior = consumer.subprocess.run.side_effect
                def simulated(argv, stdout, **kwargs):
                    node = json.loads(argv[-5])
                    fd = int(node["filename"].rsplit("/", 1)[1])
                    self.assertIn(fd, kwargs["pass_fds"])
                    if cpu_failure:
                        os.pwrite(fd, consumer.ufs_payload(), 4194304)
                    (args.output / "pdc-mmio.log").write_bytes(b"qemu_system_shutdown_request reason=6\n")
                    return prior(argv, stdout, **kwargs)
                stack.enter_context(mock.patch.object(consumer.subprocess, "run", side_effect=simulated))
                if cpu_failure:
                    stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                        side_effect=ValueError("fixture CPUFreq strict floor rejection")))
                    message = "fixture CPUFreq strict floor rejection"
                else:
                    stack.enter_context(mock.patch.object(consumer, "validate_profile_run",
                        return_value={"guest_checks_completed": True}))
                    message = "UFS reference did not pass"
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, message):
                    consumer.run_guest(args)
                report = json.loads((args.output / "run.json").read_text())
                self.assertFalse(report["guest_checks_completed"])
                self.assertEqual(report["ufs_reference"]["passed"], cpu_failure)
                self.assertIn(message, report["error"])
                self.assertEqual(report["ufs_reference"]["serial"]["sha256"], consumer.sha(ufs_serial_fixture()))

    def test_ufs_records_cannot_satisfy_cpu_selected_transition_or_l3_vote(self):
        dt = consumer.check_cpufreq_dtb(dt_nodes(), strings)
        serial = consumer.validate_cpufreq_log(serial_fixture() + ufs_serial_fixture().decode(), dt)
        self.assertEqual(serial["transition_count"], 6)
        rows = []
        for row in trace_fixture().decode().splitlines():
            if "qcom-devfreq-fw-performance" in row:
                row = row.replace("value 0x1 ", "value 0x3 ").replace("value 0x2 ", "value 0x3 ")
            rows.append(row)
        with self.assertRaisesRegex(ValueError, "sync floor"):
            consumer.validate_cpufreq_trace(Path("unused"), serial,
                                            snapshot=("\n".join(rows) + "\n").encode())



if __name__ == "__main__":
    unittest.main()
