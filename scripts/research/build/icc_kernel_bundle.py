#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a separate, signed Linux ICC bundle; never boot or replace old inputs."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time

REPO = Path(__file__).resolve().parents[3]
RECIPE = Path(__file__).with_suffix(".json")
BASE = "920e1db2525283d98831803c4be2ee217c396aa6"
SCHEMA = "tb371fc-icc-kernel-bundle-recipe-v1"
SOURCE_FILES = (
    ".github/workflows/icc-kernel-bundle.yml",
    "scripts/research/build/icc_kernel_bundle.json",
    "scripts/research/build/icc_kernel_bundle.py",
    "scripts/research/build/test_icc_kernel_bundle.py",
    "scripts/research/build/README-icc-kernel-bundle.md",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0001-media-i2c-s5k4h7-wiring-context.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0002-misc-ctn730-wlc-wiring-context.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0003-drm-panel-nt36523-display-helper.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0004-arm64-tb371fc-page-table-pool-opt-in.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0005-serial-core-report-after-power-up.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0006-backlight-tb371fc-align-software-default.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0007-interconnect-observe-l3-init-floor.patch",
    "mainline-port/backports/linux-6.12/icc-bundle/"
    "0008-interconnect-snapshot-l3-init-floor.patch",
)
L3_DIAGNOSTIC_PROFILE = "icc-l3-floor-observation-v1"
L3_DIAGNOSTIC_ORIGINAL_OPERATIONS_SHA256 = (
    "a711f242e46815fc07019db3331c14578f95432dfaa942de01fb16ed07d1870f")
L3_DIAGNOSTIC_OPERATION = {
    "sequence": 44, "op": "patch",
    "input": {
        "path": "mainline-port/backports/linux-6.12/icc-bundle/"
                "0007-interconnect-observe-l3-init-floor.patch",
        "kind": "recipe", "bytes": 2992,
        "sha256": "82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c"},
    "header_map": {}, "exclude": [],
    "target_identity": {
        "target": "drivers/interconnect/core.c",
        "before": {"bytes": 27357, "sha256":
                   "f910bf02fbfd335ebb87558c8146c4896abf0d4c056480fd4d182e25ea5336ff"},
        "after": {"bytes": 29584, "sha256":
                  "fd7f0bf46a2a8bf9e3a9f84e85a16b505a2aa54564acb2be1a35cc409684b9aa"},
        "upstream": {"repository": "gregkh/linux", "ref": "v6.12.114",
                     "git_blob_sha": "e3d3350b049467020958b90e6589b778f405cd60"}},
}
L3_MEMORY_PROFILE = "icc-l3-floor-memory-snapshot-v1"
L3_MEMORY_OPERATION = {
    "sequence": 44, "op": "patch",
    "input": {
        "path": "mainline-port/backports/linux-6.12/icc-bundle/"
                "0008-interconnect-snapshot-l3-init-floor.patch",
        "kind": "recipe", "bytes": 7937,
        "sha256": "2a1610734b905e5392bbc272d0490c87fb8f632869b708a41bad8e52eab09707"},
    "header_map": {}, "exclude": [],
    "target_identity": {
        "target": "drivers/interconnect/core.c",
        "before": {"bytes": 27357, "sha256":
                   "f910bf02fbfd335ebb87558c8146c4896abf0d4c056480fd4d182e25ea5336ff"},
        "after": {"bytes": 33256, "sha256":
                  "48bb91d3761fe6aaf1f45bf05c9bd9e58167a608a37cd9c55faaf300b0f77735"},
        "upstream": {"repository": "gregkh/linux", "ref": "v6.12.114",
                     "git_blob_sha": "e3d3350b049467020958b90e6589b778f405cd60"}},
}
L3_MEMORY_CONFIG = {
    "CONFIG_DEBUG_FS": "y",
    "CONFIG_DEBUG_FS_ALLOW_ALL": "y",
    "CONFIG_DEBUG_FS_DISALLOW_MOUNT": "n",
    "CONFIG_DEBUG_FS_ALLOW_NONE": "n",
}
L3_MEMORY_SOURCES = {
    "lib/Kconfig.debug": {
        "bytes": 102474,
        "sha256": "34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942"},
    "fs/debugfs/inode.c": {
        "bytes": 28962,
        "sha256": "f1bd82eac1ef786cfb153db4a41b9cd16a7eaa949a42bd25dfdbf4f7528a255e"},
}
L3_TRACE_EVENTS_PROFILE = "icc-l3-trace-events-v1"
L3_TRACE_EVENTS_FIELD = "l3_icc_trace_events_inputs"
L3_TRACE_EVENTS_PROFILE_SHA256 = (
    "eb4fc280c1d047619e381a244377ab0d2a9c06176ac5e99579744a6a37905f60")
SIG_MAGIC = b"~Module signature appended~\n"
FAILURE_STDERR_LIMIT = 8192
LEGACY_MODULES = (
    "aux-bridge.ko", "ctn730-wlc.ko", "drm.ko", "drm_display_helper.ko",
    "drm_kms_helper.ko", "drm_panel_orientation_quirks.ko", "gt9772.ko",
    "hi1339.ko", "nt36523_ts.ko", "panel-novatek-nt36523.ko", "ps5169.ko",
    "s5k4h7.ko", "snd-soc-tfa98xx.ko", "tb371fc-ktz8866.ko", "v4l2-cci.ko",
)
USB_MODULE_PROFILE = "usb21-v1"
QCE_HASH_MODULE_PROFILE = "usb-qce-hash22-v1"
QCE_HASH_MODULE_ADDITIONS = ("qcrypto.ko",)
BWMON_MODULE_PROFILE = "usb-qce-hash-bwmon23-v1"
BWMON_MODULE_ADDITIONS = ("icc-bwmon.ko",)
MSM_MODULE_PROFILE = "usb-qce-hash-bwmon-msm28-v1"
MSM_MODULE_ADDITIONS = (
    "msm.ko", "mdt_loader.ko", "drm_exec.ko", "gpu-sched.ko", "drm_dp_aux_bus.ko",
)
MSM_CONFIG_INVARIANTS = {
    "CONFIG_DRM": "m", "CONFIG_DRM_MSM": "m",
    "CONFIG_DRM_MSM_MDSS": "y", "CONFIG_DRM_MSM_DPU": "y",
}
VENUS_MODULE_PROFILE = "usb-qce-hash-bwmon-msm-venus-core-v1"
VENUS_ROOT = "kernel/drivers/media/platform/qcom/venus/venus-core.ko"
VENUS_CONFIG_INVARIANTS = {"CONFIG_VIDEO_QCOM_VENUS": "m"}
VENUS_SOURCES = {
    "drivers/media/platform/qcom/venus/Kconfig": {
        "bytes": 518,
        "sha256": "5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b"},
    "drivers/media/platform/qcom/venus/Makefile": {
        "bytes": 511,
        "sha256": "819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66"},
    "drivers/media/platform/qcom/venus/core.c": {
        "bytes": 25461,
        "sha256": "cf0dfba57615501ffd43e51367a6bc203402263b370fbc0ef9411b9701c69699"},
}
VENUS_SCOPE_FALSE = (
    "module_load_executed", "native_probe_qualified", "firmware_loading_qualified",
    "pas9_qualified", "hfi_initialization_qualified", "video_session_qualified",
    "physical_or_guest_qualification",
)
QCE_HASH_AF_ALG_VISIBILITY = (
    "CONFIG_CRYPTO_USER_API_ENABLE_OBSOLETE",
    "CONFIG_CRYPTO_ANUBIS", "CONFIG_CRYPTO_KHAZAD", "CONFIG_CRYPTO_SEED",
    "CONFIG_CRYPTO_TEA", "CONFIG_CRYPTO_ARC4",
)
USB_MODULE_ADDITIONS = (
    "aux-hpd-bridge.ko", "phy-qcom-qmp-combo.ko", "phy-qcom-snps-femto-v2.ko",
    "qcom_pmic_tcpm.ko", "qcom_usb_vbus-regulator.ko", "tcpm.ko",
)


class ContractError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ContractError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def write_json(path, value):
    Path(path).write_bytes(json_bytes(value))


def safe_relative(value):
    require(isinstance(value, str) and value and "\\" not in value,
            "invalid relative path")
    path = PurePosixPath(value)
    require(not path.is_absolute() and value == path.as_posix()
            and all(p not in ("", ".", "..") for p in path.parts),
            "unsafe or non-canonical relative path")
    return value


def regular_bytes(path, maximum=512 * 1024 * 1024):
    path = Path(path)
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= maximum,
                "not a bounded regular file: " + str(path))
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, maximum + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            require(total <= maximum, "file exceeds bound: " + str(path))
        after = os.fstat(fd)
        stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns,
                           s.st_ctime_ns, stat.S_IMODE(s.st_mode))
        require(stamp(before) == stamp(after) and total == before.st_size,
                "file changed while reading: " + str(path))
        return b"".join(chunks)
    finally:
        os.close(fd)


def identity(path):
    path = Path(path)
    before = path.lstat()
    data = regular_bytes(path)
    after = path.lstat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
             before.st_ctime_ns, before.st_mode) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
             after.st_ctime_ns, after.st_mode), "named file changed")
    return {"bytes": len(data), "sha256": digest(data),
            "mode": format(stat.S_IMODE(after.st_mode), "04o")}


def check_bytes(data, expected, label):
    require(len(data) == expected["bytes"]
            and digest(data) == expected["sha256"], label + " identity mismatch")


def git_bytes(*args):
    result = subprocess.run(["git", "-C", str(REPO), *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            check=False)
    require(result.returncode == 0,
            "git read failed: " + result.stderr.decode(errors="replace")[:2000])
    return result.stdout


def source_identity():
    return {"commit": git_bytes("rev-parse", "HEAD").decode().strip(),
            "tree": git_bytes("rev-parse", "HEAD^{tree}").decode().strip(),
            "tracked_status": git_bytes("status", "--porcelain",
                                       "--untracked-files=no").decode(),
            "files": {p: identity(REPO / p) for p in SOURCE_FILES}}


def module_filenames(recipe, module_profile=None):
    require(type(recipe) is dict and
            recipe.get("required_modules") == list(LEGACY_MODULES) and
            "module_profile" not in recipe, "recipe must retain the historical 15 modules")
    if type(module_profile) is str and module_profile == MSM_MODULE_PROFILE:
        bwmon_recipe(recipe)
        return list(LEGACY_MODULES + USB_MODULE_ADDITIONS +
                    QCE_HASH_MODULE_ADDITIONS + BWMON_MODULE_ADDITIONS +
                    MSM_MODULE_ADDITIONS)
    if type(module_profile) is str and module_profile == BWMON_MODULE_PROFILE:
        bwmon_recipe(recipe)
        return list(LEGACY_MODULES + USB_MODULE_ADDITIONS +
                    QCE_HASH_MODULE_ADDITIONS + BWMON_MODULE_ADDITIONS)
    if type(module_profile) is str and module_profile == QCE_HASH_MODULE_PROFILE:
        qce_hash_recipe(recipe)
        return list(LEGACY_MODULES + USB_MODULE_ADDITIONS + QCE_HASH_MODULE_ADDITIONS)
    require(module_profile is None or
            (type(module_profile) is str and module_profile == USB_MODULE_PROFILE),
            "unknown module profile")
    return list(LEGACY_MODULES + (USB_MODULE_ADDITIONS if module_profile else ()))


def qce_hash_recipe(recipe):
    """Select one explicit production-input profile; never mutate old profiles."""
    profile = recipe.get("qce_hash_profile")
    require(type(profile) is dict and
            profile.get("schema") == "tb371fc-qce-hash-production-profile-v1" and
            profile.get("name") == QCE_HASH_MODULE_PROFILE and
            profile.get("additional_modules") == list(QCE_HASH_MODULE_ADDITIONS),
            "wrong QCE hash production profile")
    require(profile.get("requested_changes") == {
                "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": {"from": "y", "to": "n"},
                "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": {"from": "n", "to": "y"},
                "CONFIG_CRYPTO_USER_API_HASH": {"from": "n", "to": "y"}},
            "QCE hash requested configuration changed")
    require(profile.get("hidden_removals") == {
                "CONFIG_CRYPTO_DEV_QCE_SKCIPHER": {"from": "y", "to": None},
                "CONFIG_CRYPTO_DEV_QCE_AEAD": {"from": "y", "to": None}},
            "QCE hidden algorithm configuration changed")
    config = dict(recipe["config"])
    require(not (set(config["required_changes"]) & set(profile["requested_changes"]))
            and not (set(config["dependency_sources"]) &
                     set(profile["dependency_sources"])),
            "QCE profile must not replace the prior configuration/source contracts")
    config["required_changes"] = {**config["required_changes"],
                                  **profile["requested_changes"]}
    config["dependency_sources"] = {**config["dependency_sources"],
                                    **profile["dependency_sources"]}
    return {**recipe, "config": config}



def bwmon_recipe(recipe):
    """Add only BWMON source/config invariants to the existing hash22 recipe."""
    profile = recipe.get("bwmon_profile")
    require(type(profile) is dict and
            profile.get("schema") == "tb371fc-bwmon-module-profile-v1" and
            profile.get("name") == BWMON_MODULE_PROFILE and
            profile.get("additional_modules") == list(BWMON_MODULE_ADDITIONS) and
            profile.get("configuration_invariants") == {"CONFIG_QCOM_ICC_BWMON": "m"} and
            profile.get("module_builtin_path") == "drivers/soc/qcom/icc-bwmon.ko" and
            profile.get("driver_name") == "qcom-bwmon",
            "wrong BWMON module production profile")
    sources = profile.get("dependency_sources")
    require(type(sources) is dict and set(sources) == {
                "drivers/soc/qcom/Kconfig", "drivers/soc/qcom/Makefile",
                "drivers/soc/qcom/icc-bwmon.c"},
            "BWMON fixed primary source inventory differs")
    configured = qce_hash_recipe(recipe)
    config = configured["config"]
    require("CONFIG_QCOM_ICC_BWMON" not in config["required_changes"] and
            "CONFIG_QCOM_ICC_BWMON" not in config["invariants"] and
            not (set(config["dependency_sources"]) & set(sources)),
            "BWMON profile must not replace an existing configuration/source contract")
    return {**configured, "config": {
        **config,
        "invariants": {**config["invariants"], **profile["configuration_invariants"]},
        "dependency_sources": {**config["dependency_sources"], **sources},
    }}


def qualify_bwmon_inputs(baseline, configured, builtin, recipe,
                         module_profile=BWMON_MODULE_PROFILE):
    """Qualify retained modular inputs, never a driver probe or a monitor sample."""
    require(type(module_profile) is str and
            module_profile in (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE),
            "BWMON input receipt requires a fixed BWMON module profile")
    bwmon_recipe(recipe)
    before, after = parse_config(baseline), parse_config(configured)
    require(before.get("CONFIG_QCOM_ICC_BWMON") == after.get("CONFIG_QCOM_ICC_BWMON") == "m",
            "BWMON baseline and effective config must both explicitly retain m")
    path = recipe["bwmon_profile"]["module_builtin_path"]
    require(not any(line in (path, "kernel/" + path) for line in builtin.decode().splitlines()),
            "BWMON must be delivered as a module, not built-in")
    names = module_filenames(recipe, module_profile)
    return {
        "schema": "tb371fc-bwmon-build-inputs-v1",
        "module_profile": module_profile,
        "requested_module_count": len(names), "requested_modules": names,
        "configuration": {
            "CONFIG_QCOM_ICC_BWMON": {
                "baseline": {"present": True, "value": before["CONFIG_QCOM_ICC_BWMON"]},
                "effective": {"present": True, "value": after["CONFIG_QCOM_ICC_BWMON"]},
                "requested_change": False,
            },
        },
        "baseline_config": {"bytes": len(baseline), "sha256": digest(baseline)},
        "effective_config": {"bytes": len(configured), "sha256": digest(configured)},
        "modules_builtin": {"bytes": len(builtin), "sha256": digest(builtin)},
        "module_builtin_path": path, "module_builtin_present": False,
        "source_driver_name": recipe["bwmon_profile"]["driver_name"],
        "native_binding_qualified": False, "native_mmio_observed": False,
        "native_traffic_accounted": False, "native_irq_observed": False,
        "native_icc_request_observed": False, "physical_or_guest_qualification": False,
    }


def qualify_msm_inputs(baseline, configured, builtin, recipe, records):
    """Bind selected build inputs after the common 28-module qualification."""
    names = module_filenames(recipe, MSM_MODULE_PROFILE)
    before, after = parse_config(baseline), parse_config(configured)
    for name, value in MSM_CONFIG_INVARIANTS.items():
        require(before.get(name) == after.get(name) == value,
                "MSM baseline and effective invariant: " + name)
    path = "drivers/gpu/drm/msm/msm.ko"
    require(not any(line in (path, "kernel/" + path)
                    for line in builtin.decode().splitlines()),
            "MSM must be delivered as a module, not built-in")
    require(type(records) is list and all(type(row) is dict for row in records) and
            [row.get("filename") for row in records] == names,
            "MSM input receipt requires the exact ordered 28-module cohort")
    msm = next(row for row in records if row["filename"] == "msm.ko")
    fields = ("filename", "name", "identity", "installed_identity", "installed_path",
              "depends", "vermagic", "signature")
    require(set(msm) == set(fields) and msm["name"] == "msm" and
            msm["installed_path"] == MSM_ROOT,
            "MSM signed module root identity mismatch")
    return {
        "schema": "tb371fc-msm-build-inputs-v1",
        "module_profile": MSM_MODULE_PROFILE,
        "requested_module_count": len(names), "requested_modules": names,
        "additional_modules": list(MSM_MODULE_ADDITIONS),
        "configuration": {
            name: {"baseline": {"present": True, "value": before[name]},
                   "effective": {"present": True, "value": after[name]},
                   "requested_change": False}
            for name in MSM_CONFIG_INVARIANTS
        },
        "baseline_config": {"bytes": len(baseline), "sha256": digest(baseline)},
        "effective_config": {"bytes": len(configured), "sha256": digest(configured)},
        "modules_builtin": {"bytes": len(builtin), "sha256": digest(builtin)},
        "module_builtin_path": path, "module_builtin_present": False,
        "msm_module": {key: msm[key] for key in fields},
        "native_binding_qualified": False, "native_pm_qualified": False,
        "native_display_qualified": False, "native_gpu_qualified": False,
        "native_icc_request_observed": False, "physical_or_guest_qualification": False,
    }


def venus_core_recipe(recipe):
    """Keep the same 43 operations plus 0008; never request another config value."""
    require(recipe.get("diagnostic_profile") == L3_MEMORY_PROFILE,
            "Venus-core delivery requires --l3-icc-memory-snapshot")
    configured = bwmon_recipe(recipe)
    config = configured["config"]
    require(not (set(VENUS_CONFIG_INVARIANTS) &
                 (set(config["required_changes"]) | set(config["invariants"]))) and
            not (set(VENUS_SOURCES) & set(config["dependency_sources"])),
            "Venus profile must not replace an existing configuration/source contract")
    return {**configured, "config": {
        **config,
        "invariants": {**config["invariants"], **VENUS_CONFIG_INVARIANTS},
        "dependency_sources": {**config["dependency_sources"], **VENUS_SOURCES},
    }}


def venus_identity(value, maximum):
    require(type(value) is dict and set(value) == {"bytes", "sha256", "mode"} and
            type(value["bytes"]) is int and 0 <= value["bytes"] <= maximum and
            type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) and
            type(value["mode"]) is str and re.fullmatch(r"0[0-7]{3}", value["mode"]),
            "venus.identity")
    return value


def venus_graph_order(graph, roots):
    """Dependency-first order over every requested root, using the bounded DFS."""
    order, seen = [], set()
    for root in roots:
        for path in msm_graph_order(graph, root=root):
            if path not in seen:
                seen.add(path)
                order.append(path)
    return order


def venus_selection_names(recipe, selection):
    """Validate a resolved installed-tree inventory, never a guessed fixed count."""
    keys = {
        "schema", "module_profile", "base_module_profile", "base_modules", "requested_root",
        "resolved_module_count", "resolved_modules", "selected_paths", "installed_dep_rows",
        "modules_dep", "modinfo_tool", "discovery_modules", "modinfo_graph", "depmod_graph",
        "root_modinfo_reachable", "root_depmod_reachable", "load_order", "load_order_scope",
        "direct_edges_required_equal", "metadata_command_count", "module_read_bytes",
        "discovery_inputs_retained",
    }
    base = module_filenames(recipe, MSM_MODULE_PROFILE)
    require(type(selection) is dict and set(selection) == keys and
            selection["schema"] == "tb371fc-venus-core-module-selection-v1" and
            selection["module_profile"] == VENUS_MODULE_PROFILE and
            selection["base_module_profile"] == MSM_MODULE_PROFILE and
            selection["base_modules"] == base and selection["requested_root"] == VENUS_ROOT and
            selection["direct_edges_required_equal"] is False and
            selection["discovery_inputs_retained"] is True and
            selection["load_order_scope"] == "all selected modules; union of modinfo and modules.dep",
            "venus.selection")
    names, paths = selection["resolved_modules"], selection["selected_paths"]
    require(type(names) is list and type(paths) is list and
            len(base) < len(names) <= MSM_LIMITS["nodes"] and len(paths) == len(names) and
            names[:len(base)] == base and
            all(type(name) is str and re.fullmatch(r"[A-Za-z0-9_+-]+\.ko", name) for name in names) and
            len(set(names)) == len(names) and
            len({normalized_module(name[:-3]) for name in names}) == len(names) and
            all(type(path) is str for path in paths) and len(set(paths)) == len(paths) and
            type(selection["resolved_module_count"]) is int and
            selection["resolved_module_count"] == len(names) and
            type(selection["installed_dep_rows"]) is int and
            len(paths) <= selection["installed_dep_rows"] <= MSM_LIMITS["dep_rows"],
            "venus.selected_inventory")
    for name, path in zip(names, paths):
        require(PurePosixPath(msm_module_path(path)).name == name, "venus.selected_path")
    require(VENUS_ROOT in paths and paths[names.index("msm.ko")] == MSM_ROOT,
            "venus.root_missing")
    by_name = {normalized_module(name[:-3]): path for name, path in zip(names, paths)}
    nodes = selection["discovery_modules"]
    require(type(nodes) is dict and set(nodes) == set(paths), "venus.discovery_nodes")
    venus_identity(selection["modules_dep"], MSM_LIMITS["dep_bytes"])
    venus_identity(selection["modinfo_tool"], 32 * 1024 * 1024)
    graphs = [selection["modinfo_graph"], selection["depmod_graph"]]
    for graph in graphs:
        require(type(graph) is dict and set(graph) == set(paths), "venus.graph_nodes")
        for path, edges in graph.items():
            require(type(edges) is list and all(type(edge) is str for edge in edges) and
                    len(set(edges)) == len(edges) and set(edges) <= set(paths),
                    "venus.graph_edges")
    require(sum(len(edges) for graph in graphs for edges in graph.values()) <= MSM_LIMITS["edges"],
            "venus.edge_limit")
    for path in paths:
        node = nodes[path]
        require(type(node) is dict and set(node) == {"identity", "name", "depends", "metadata_fields"} and
                node["name"] == normalized_module(PurePosixPath(path).name[:-3]),
                "venus.discovery_node")
        venus_identity(node["identity"], MSM_LIMITS["module_bytes"])
        depends = node["depends"]
        require(type(depends) is list and all(type(name) is str and
                re.fullmatch(r"[A-Za-z0-9_+-]{1,128}", name) for name in depends) and
                len(set(map(normalized_module, depends))) == len(depends) and
                all(normalized_module(name) in by_name for name in depends) and
                graphs[0][path] == [by_name[normalized_module(name)] for name in depends],
                "venus.modinfo_graph")
        fields = node["metadata_fields"]
        require(type(fields) is dict and set(fields) == {"name", "depends"}, "venus.metadata_fields")
        for ident in fields.values():
            require(type(ident) is dict and set(ident) == {"bytes", "sha256"} and
                    type(ident["bytes"]) is int and 0 <= ident["bytes"] <= MSM_LIMITS["field_bytes"] and
                    type(ident["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", ident["sha256"]),
                    "venus.metadata_identity")
    info_order = msm_graph_order(graphs[0], root=VENUS_ROOT)
    dep_order = msm_graph_order(graphs[1], root=VENUS_ROOT)
    require(set(info_order) == set(dep_order) and
            selection["root_modinfo_reachable"] == sorted(info_order) and
            selection["root_depmod_reachable"] == sorted(dep_order),
            "venus.root_closure_mismatch")
    base_paths = paths[:len(base)]
    require(paths == base_paths + sorted(set(info_order) - set(base_paths)),
            "venus.inventory_outside_requested_closure")
    union = {path: sorted(set(graphs[0][path]) | set(graphs[1][path])) for path in paths}
    order = venus_graph_order(union, paths)
    require(selection["load_order"] == order and set(order) == set(paths),
            "venus.union_load_order")
    require(type(selection["metadata_command_count"]) is int and
            selection["metadata_command_count"] == 2 * len(paths) and
            type(selection["module_read_bytes"]) is int and
            selection["module_read_bytes"] == sum(node["identity"]["bytes"] for node in nodes.values()) and
            selection["module_read_bytes"] <= MSM_LIMITS["module_read_bytes"] and
            len(json_bytes(selection)) <= MSM_LIMITS["report_bytes"],
            "venus.selection_budget")
    return names


def venus_bind_qualified(recipe, selection, records, closure):
    names = venus_selection_names(recipe, selection)
    require(type(records) is list and all(type(row) is dict for row in records) and
            [row.get("filename") for row in records] == names and
            [row.get("installed_path") for row in records] == selection["selected_paths"] and
            closure.get("modules_dep") == selection["modules_dep"] and
            type(closure.get("selected_count")) is int and closure["selected_count"] == len(names) and
            closure.get("modinfo_and_depmod_closure") is True,
            "venus.qualified_cohort")
    for row in records:
        node = selection["discovery_modules"][row["installed_path"]]
        require(row.get("installed_identity") == node["identity"] and
                row.get("identity") == {**node["identity"], "mode": "0644"} and
                row.get("name") == node["name"] and row.get("depends") == node["depends"],
                "venus.qualified_module_changed")
    return names


def qualify_venus_core_inputs(baseline, configured, builtin, recipe, records, selection,
                             closure, fixed_sources):
    names = venus_bind_qualified(recipe, selection, records, closure)
    before, after = parse_config(baseline), parse_config(configured)
    require(before.get("CONFIG_VIDEO_QCOM_VENUS") == after.get("CONFIG_VIDEO_QCOM_VENUS") == "m",
            "Venus baseline and effective config must both explicitly retain m")
    builtin_path = VENUS_ROOT.removeprefix("kernel/")
    require(not any(line in (builtin_path, VENUS_ROOT) for line in builtin.decode().splitlines()),
            "Venus-core must be delivered as a module, not built-in")
    sources = {}
    for path, expected in VENUS_SOURCES.items():
        actual = fixed_sources.get(path)
        venus_identity(actual, expected["bytes"])
        require({key: actual[key] for key in ("bytes", "sha256")} == expected,
                "venus.source_identity")
        sources[path] = actual
    root = next(row for row in records if row["installed_path"] == VENUS_ROOT)
    require(set(root) == {"filename", "name", "identity", "installed_identity", "installed_path",
                         "depends", "vermagic", "signature"} and root["name"] == "venus_core",
            "venus.signed_root")
    return {
        "schema": "tb371fc-venus-core-build-inputs-v1",
        "module_profile": VENUS_MODULE_PROFILE,
        "requested_root": VENUS_ROOT, "requested_module_count": len(names),
        "requested_modules": names,
        "additional_modules": names[len(module_filenames(recipe, MSM_MODULE_PROFILE)):],
        "configuration": {
            "CONFIG_VIDEO_QCOM_VENUS": {
                "baseline": {"present": True, "value": "m"},
                "effective": {"present": True, "value": "m"}, "requested_change": False}},
        "baseline_config": {"bytes": len(baseline), "sha256": digest(baseline)},
        "effective_config": {"bytes": len(configured), "sha256": digest(configured)},
        "modules_builtin": {"bytes": len(builtin), "sha256": digest(builtin)},
        "module_builtin_path": builtin_path, "module_builtin_present": False,
        "dependency_sources": sources, "venus_core_module": dict(root),
        "selection": selection, "external_firmware_input_added": False,
        **{key: False for key in VENUS_SCOPE_FALSE},
    }


def venus_rebind_receipts(recipe, record, names):
    """Reuse the same qualified inputs; only the explicit outer inventory changes."""
    base = module_filenames(recipe, MSM_MODULE_PROFILE)
    for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
        prior = record[key]
        require(prior["module_profile"] == MSM_MODULE_PROFILE and
                type(prior["requested_module_count"]) is int and
                prior["requested_module_count"] == len(base) and
                prior["requested_modules"] == base, "venus.prior_receipt")
        record[key] = {**prior, "module_profile": VENUS_MODULE_PROFILE,
                       "requested_module_count": len(names), "requested_modules": list(names)}


def venus_sealed_names(recipe, record):
    """Admission for the existing post-seal MSM diagnostic, without resealing."""
    require(record.get("diagnostic_profile") == L3_MEMORY_PROFILE and
            type(record.get("venus_core_inputs")) is dict, "venus.sealed_profile")
    receipt = record["venus_core_inputs"]
    selection = receipt.get("selection")
    names = venus_bind_qualified(recipe, selection, record["modules"], record["dependency_closure"])
    require(receipt.get("schema") == "tb371fc-venus-core-build-inputs-v1" and
            receipt.get("module_profile") == VENUS_MODULE_PROFILE and
            receipt.get("requested_root") == VENUS_ROOT and
            type(receipt.get("requested_module_count")) is int and
            receipt["requested_module_count"] == len(names) and receipt.get("requested_modules") == names and
            receipt.get("additional_modules") == names[len(module_filenames(recipe, MSM_MODULE_PROFILE)):] and
            receipt.get("venus_core_module") == next(row for row in record["modules"]
                                                    if row["installed_path"] == VENUS_ROOT) and
            receipt.get("external_firmware_input_added") is False and
            receipt.get("module_builtin_present") is False and
            all(receipt.get(key) is False for key in VENUS_SCOPE_FALSE),
            "venus.sealed_receipt")
    require(receipt.get("module_builtin_path") == VENUS_ROOT.removeprefix("kernel/") and
            json_bytes(receipt.get("configuration")) == json_bytes({
                "CONFIG_VIDEO_QCOM_VENUS": {
                    "baseline": {"present": True, "value": "m"},
                    "effective": {"present": True, "value": "m"}, "requested_change": False}}) and
            receipt.get("baseline_config") == recipe["baseline"]["ikconfig"],
            "venus.sealed_configuration")
    for field, leaf in (("effective_config", "config"), ("modules_builtin", "modules.builtin")):
        require(receipt.get(field) == {key: record["public_files"][leaf][key]
                                      for key in ("bytes", "sha256")},
                "venus.sealed_public_identity")
    sources = receipt.get("dependency_sources")
    require(type(sources) is dict and set(sources) == set(VENUS_SOURCES),
            "venus.sealed_sources")
    for path, expected in VENUS_SOURCES.items():
        venus_identity(sources[path], expected["bytes"])
        require({key: sources[path][key] for key in ("bytes", "sha256")} == expected and
                sources[path] == record["config_dependency_sources"]["fixed_sources"].get(path),
                "venus.sealed_source_identity")
    retention = receipt.get("final_installed_retention")
    require(type(retention) is dict and
            set(retention) == {"files", "module_bytes_read", "installed_inputs_retained",
                               "modinfo_executable_retained"} and
            type(retention["files"]) is int and retention["files"] == len(names) + 1 and
            type(retention["module_bytes_read"]) is int and
            retention["module_bytes_read"] == selection["module_read_bytes"] and
            retention["installed_inputs_retained"] is True and
            retention["modinfo_executable_retained"] is True, "venus.sealed_retention")
    for key in ("qce_hash_inputs", "bwmon_inputs", "msm_inputs"):
        value = record[key]
        require(value.get("module_profile") == VENUS_MODULE_PROFILE and
                type(value.get("requested_module_count")) is int and
                value["requested_module_count"] == len(names) and value.get("requested_modules") == names,
                "venus.sealed_subreceipt")
    return names


def trace_events_profile(recipe):
    """Authenticate the dormant policy only when its explicit selector is used."""
    profile = recipe.get("l3_icc_trace_events_profile")
    require(type(profile) is dict and
            digest(json_bytes(profile)) == L3_TRACE_EVENTS_PROFILE_SHA256,
            "trace-events fixed profile identity")
    return profile


def trace_events_selected(recipe):
    if "trace_events_profile" not in recipe:
        return False
    require(recipe["trace_events_profile"] == L3_TRACE_EVENTS_PROFILE and
            l3_diagnostic_selected(recipe) and
            recipe.get("diagnostic_profile") == L3_MEMORY_PROFILE,
            "trace-events requires the unchanged 43 plus 0008 memory profile")
    trace_events_profile(recipe)
    return True


def trace_events_recipe(recipe):
    require("trace_events_profile" not in recipe, "trace-events already selected")
    selected = {**recipe, "trace_events_profile": L3_TRACE_EVENTS_PROFILE}
    require(trace_events_selected(selected), "trace-events selection failed")
    return selected


def _trace_events_requests(before, profile):
    requests = dict(profile["requested_changes"])
    if before.get("CONFIG_IWLWIFI") in ("m", "y"):
        requests.update(profile["conditional_requests"])
    return requests


def trace_events_configuration_recipe(recipe, baseline=None):
    require(trace_events_selected(recipe), "trace-events configuration not selected")
    profile = trace_events_profile(recipe)
    config = recipe["config"]
    changes = dict(profile["requested_changes"])
    if baseline is not None:
        before, _, _ = trace_events_expectations(baseline, recipe)
        changes = _trace_events_requests(before, profile)
    require(not (set(changes) & set(config["required_changes"])),
            "trace-events must not replace an existing requested change")
    sources = dict(config["dependency_sources"])
    for name, expected in profile["dependency_sources"].items():
        if name in sources:
            require({key: sources[name][key] for key in ("bytes", "sha256")} ==
                    {key: expected[key] for key in ("bytes", "sha256")},
                    "trace-events overlapping source differs: " + name)
        else:
            sources[name] = expected
    return {**recipe, "config": {
        **config, "required_changes": {**config["required_changes"], **changes},
        "dependency_sources": sources,
    }}


def trace_events_expectations(baseline, recipe):
    """Freeze the finite closure from authenticated BEFORE bytes, never AFTER."""
    require(trace_events_selected(recipe), "trace-events expectations not selected")
    require(type(baseline) is bytes and 0 < len(baseline) <= 1024 * 1024 and
            baseline.endswith(b"\n") and baseline.isascii(),
            "trace-events baseline must be bounded complete ASCII config")
    check_bytes(baseline, recipe["baseline"]["ikconfig"], "trace-events baseline IKCONFIG")
    profile = trace_events_profile(recipe)
    before = parse_config(baseline)
    fixed = {**profile["baseline_configuration"], **profile["baseline_context"]}
    for name, expected in fixed.items():
        require(before.get(name) == expected and (name in before) == (expected is not None),
                "trace-events baseline value/absence: " + name)
    context = {}
    for name in profile["conditional_context"]:
        value = before.get(name)
        allowed = (None, "n", "m", "y") if name in profile["module_context"] else (None, "n", "y")
        require(value in allowed, "trace-events finite baseline context: " + name)
        context[name] = value
    for name in profile["blocked_kunit_sanitizers"]:
        require(not (context["CONFIG_KUNIT"] in ("m", "y") and context[name] == "y"),
                "trace-events refuses active KUnit/sanitizer combination: CONFIG_KUNIT=" +
                str(context["CONFIG_KUNIT"]) + " " + name + "=" + str(context[name]))
    catalog = (set(profile["enabled"]) | set(profile["disabled"]) |
               set(profile["conditional_disabled"]) | set(profile["unchanged_absent"]))
    require(all(name not in before for name in catalog - {"CONFIG_FTRACE"}),
            "trace-events new menu symbols must be absent in the baseline")
    effective = {**fixed, **context}
    effective.update({name: "y" for name in profile["enabled"]})
    effective.update({name: "n" for name in profile["disabled"]})
    # Fixed, reviewed prompt conditions. This is not a Kconfig interpreter.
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
    require(set(visible) == set(profile["conditional_disabled"]),
            "trace-events fixed conditional catalog differs")
    effective.update({name: "n" if active else None for name, active in visible.items()})
    effective.update({name: None for name in profile["unchanged_absent"]})
    # This is the old, independently required source-bundle change, not a new
    # tracing request; the other 41 observed baseline symbols retain their values
    # except for the explicit events closure above.
    require(recipe["config"]["required_changes"].get("CONFIG_INTERCONNECT_QCOM_OSM_L3") ==
            {"from": "m", "to": "y"}, "trace-events requires the original OSM_L3 request")
    effective["CONFIG_INTERCONNECT_QCOM_OSM_L3"] = "y"
    expected_delta = {
        name: {"from": before.get(name), "to": effective[name]}
        for name in sorted(catalog) if before.get(name) != effective[name]}
    require(all(expected_delta.get(name) == change
                for name, change in _trace_events_requests(before, profile).items()),
            "trace-events requested/derived closure mismatch")
    return before, effective, expected_delta


def trace_events_validation_recipe(recipe, baseline):
    _, _, expected = trace_events_expectations(baseline, recipe)
    changes = dict(recipe["config"]["required_changes"])
    for name, change in expected.items():
        require(name not in changes or changes[name] == change,
                "trace-events validation overlap: " + name)
        changes[name] = change
    return {**recipe, "config": {**recipe["config"], "required_changes": changes}}


def trace_events_sources(source, recipe):
    profile = trace_events_profile(recipe)
    result = {}
    for name, expected in profile["dependency_sources"].items():
        path = Path(source) / safe_relative(name)
        data = regular_bytes(path, 1024 * 1024)
        check_bytes(data, expected, "trace-events dependency " + name)
        actual = identity(path)
        require(actual["bytes"] == len(data) and actual["sha256"] == digest(data),
                "trace-events dependency changed while reading: " + name)
        result[name] = actual
    return result


def trace_events_bounded(value):
    require(len(json_bytes({L3_TRACE_EVENTS_FIELD: value})) <= 128 * 1024,
            "trace-events receipt exceeds 128 KiB")
    return value


def trace_events_source_inputs(baseline, source, recipe):
    before, effective, expected_delta = trace_events_expectations(baseline, recipe)
    profile = trace_events_profile(recipe)
    return trace_events_bounded({
        "schema": "tb371fc-icc-trace-events-source-inputs-v1",
        "trace_events_profile": L3_TRACE_EVENTS_PROFILE,
        "diagnostic_profile": L3_MEMORY_PROFILE,
        "required_module_profile": VENUS_MODULE_PROFILE,
        "required_module_count": profile["target_module_count"],
        "profile_identity": {"bytes": len(json_bytes(profile)),
                             "sha256": digest(json_bytes(profile))},
        "baseline_config": {"bytes": len(baseline), "sha256": digest(baseline)},
        "baseline_configuration": {
            name: {"present": name in before, "value": before.get(name)}
            for name in sorted(effective)},
        "expected_configuration": {
            name: {"present": value is not None, "value": value}
            for name, value in sorted(effective.items())},
        "requested_changes": _trace_events_requests(before, profile),
        "expected_trace_delta": expected_delta,
        "dependency_sources": trace_events_sources(source, recipe),
        "base_source_operations": 43, "total_source_operations": 44,
        "function_instrumentation_requested": False,
        "tracefs_registration_verified": False,
        "interconnect_events_available_verified": False,
        "physical_or_guest_qualification": False,
    })


def trace_events_build_inputs(baseline, requested, configured, source, recipe):
    source_inputs = trace_events_source_inputs(baseline, source, recipe)
    require(type(requested) is bytes and type(configured) is bytes and
            0 < len(requested) <= 1024 * 1024 and 0 < len(configured) <= 1024 * 1024 and
            requested.endswith(b"\n") and configured.endswith(b"\n") and
            requested.isascii() and configured.isascii(),
            "trace-events requested/effective config must be bounded complete ASCII")
    before, effective, expected_delta = trace_events_expectations(baseline, recipe)
    actual = parse_config(configured)
    for name, expected in effective.items():
        require(actual.get(name) == expected and (name in actual) == (expected is not None),
                "trace-events effective value/absence: " + name)
    requested_values = parse_config(requested)
    request = source_inputs["requested_changes"]
    require(all(requested_values.get(name) == change["to"] for name, change in request.items()),
            "trace-events requested config values changed")
    delta = config_delta(baseline, configured)
    require({name: delta[name] for name in expected_delta if name in delta} == expected_delta,
            "trace-events exact effective closure")
    return trace_events_bounded({
        **source_inputs, "schema": "tb371fc-icc-trace-events-build-inputs-v1",
        "requested_config": {"bytes": len(requested), "sha256": digest(requested)},
        "effective_config": {"bytes": len(configured), "sha256": digest(configured)},
        "effective_configuration": {
            name: {"present": name in actual, "value": actual.get(name)}
            for name in sorted(effective)},
        "effective_trace_delta": expected_delta,
        "configuration_closure_verified": True,
    })


def trace_events_modules(recipe, names):
    profile = trace_events_profile(recipe)
    expected = module_filenames(recipe, MSM_MODULE_PROFILE) + profile["additional_modules"]
    require(type(names) is list and sorted(names) == sorted(expected) and
            names[:28] == expected[:28] and
            len(names) == profile["target_module_count"] == 32,
            "trace-events requires the actual unchanged N32 Venus-core installed closure")


def trace_events_delta_preview(baseline, configured, validation_recipe):
    """Print only a bounded pre-compile diagnosis; it never supplies allowed keys."""
    _, effective, expected = trace_events_expectations(baseline, validation_recipe)
    delta = config_delta(baseline, configured)
    config = validation_recipe["config"]
    known = set(config["required_changes"]) | set(config["toolchain_metadata_only"]) | set(config["guarded_changes"])
    unknown = sorted(set(delta) - known)
    observed = sorted(set(effective) & set(delta))
    short = lambda value: value[:24] if type(value) is str else value
    preview = {
        "trace_events_profile": L3_TRACE_EVENTS_PROFILE,
        "expected_trace_delta": expected,
        "observed_trace_delta": {
            name: {part: short(value) for part, value in delta[name].items()}
            for name in observed[:64]},
        "observed_count": len(observed),
        "observed_truncated": len(observed) > 64,
        "unexpected_count": len(unknown),
        "unexpected": [
            {"name": name[:96], **{part: short(value) for part, value in delta[name].items()}}
            for name in unknown[:8]],
        "unexpected_truncated": len(unknown) > 8,
        "qualification": False,
    }
    encoded = json_bytes(preview)
    require(len(encoded) <= 16 * 1024, "trace-events delta preview exceeds 16 KiB")
    print("ICC_TRACE_EVENTS_CONFIG_DELTA_V1 " +
          json.dumps(preview, sort_keys=True, separators=(",", ":")), flush=True)
    return preview


def qce_hash_validation_recipe(recipe, baseline):
    """Derive only fixed Kconfig dependency changes from sealed baseline bytes."""
    profile = recipe["qce_hash_profile"]
    before = parse_config(baseline)
    for name, value in profile["unchanged"].items():
        require(before.get(name) == value, "QCE baseline invariant: " + name)
    user_api = before.get("CONFIG_CRYPTO_USER_API")
    require(user_api in (None, "n", "m", "y"),
            "QCE baseline CRYPTO_USER_API is not an explicit finite tristate/absence")
    sw_name = "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"
    sw_value = before.get(sw_name)
    require(type(sw_value) is str and
            re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})", sw_value) and
            -(1 << 31) <= int(sw_value) < (1 << 31),
            "QCE baseline software threshold must be an explicit bounded integer")
    # Hidden, unselected symbols are absent in fixed Kconfig's .config writer.
    changes = {**recipe["config"]["required_changes"],
               **profile["hidden_removals"],
               sw_name: {"from": sw_value, "to": None}}
    if user_api != "y":
        changes["CONFIG_CRYPTO_USER_API"] = {"from": user_api, "to": "y"}
    # Fixed crypto/Kconfig: the now-visible obsolete switch defaults to y
    # only if absent. Explicit n/y is retained; visible algorithm prompts
    # without a saved value default to n, not to an enabled implementation.
    obsolete_name, *algorithm_names = QCE_HASH_AF_ALG_VISIBILITY
    obsolete = before.get(obsolete_name)
    require(obsolete in (None, "n", "y"),
            "QCE baseline obsolete-algorithm switch is not a finite bool/absence")
    if obsolete is None:
        changes[obsolete_name] = {"from": None, "to": "y"}
    if obsolete != "n":
        for name in algorithm_names:
            value = before.get(name)
            require(value in (None, "n", "m", "y"),
                    "QCE baseline obsolete-algorithm value is not a finite tristate/absence")
            if value is None:
                changes[name] = {"from": None, "to": "n"}
    return {**recipe, "config": {**recipe["config"], "required_changes": changes}}


def qualify_qce_hash_builtin(configured, builtin, recipe, module_profile=QCE_HASH_MODULE_PROFILE):
    """Qualify build inputs, not an algorithm registration or a native request."""
    require(type(module_profile) is str and
            module_profile in (QCE_HASH_MODULE_PROFILE, BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE),
            "QCE input receipt requires a hash-capable fixed module profile")
    profile = recipe["qce_hash_profile"]
    values = parse_config(configured)
    expected = {**profile["unchanged"],
                "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": "n",
                "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": "y",
                "CONFIG_CRYPTO_USER_API_HASH": "y",
                "CONFIG_CRYPTO_USER_API": "y"}
    for name, value in expected.items():
        require(values.get(name) == value, "QCE effective invariant: " + name)
    absent = ("CONFIG_CRYPTO_DEV_QCE_SKCIPHER", "CONFIG_CRYPTO_DEV_QCE_AEAD",
              "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN")
    require(all(name not in values for name in absent),
            "QCE hidden cipher/AEAD/software-threshold symbols must be absent")
    lines = builtin.decode().splitlines()
    retained = {}
    for name in profile["builtin_objects"]:
        safe_relative(name)
        matches = [line for line in lines if line in (name, "kernel/" + name)]
        require(len(matches) == 1, "QCE dependency is not exactly once built-in: " + name)
        retained[name] = matches[0]
    require(not any(line in ("drivers/crypto/qce/qcrypto.ko",
                              "kernel/drivers/crypto/qce/qcrypto.ko") for line in lines),
            "QCE must be delivered as the selected signed module, not built-in")
    names = module_filenames(recipe, module_profile)
    return {"schema": "tb371fc-qce-hash-build-inputs-v1",
            "module_profile": module_profile,
            "requested_module_count": len(names), "requested_modules": names,
            "configuration": {name: values.get(name) for name in sorted(set(expected) | set(absent))},
            "builtin_entries": retained,
            "modules_builtin": {"bytes": len(builtin), "sha256": digest(builtin)},
            "source_driver_names": ["sha256-qce", "hmac-sha256-qce"],
            "af_alg_visibility_configuration": {
                name: values.get(name) for name in QCE_HASH_AF_ALG_VISIBILITY},
            "runtime_self_tests_enabled": False, "self_tests_executed": False,
            "native_probe_qualified": False, "native_requests_executed": False,
            "physical_or_guest_qualification": False}


def load_recipe(path=RECIPE):
    value = json.loads(regular_bytes(path, 128 * 1024))
    require(isinstance(value, dict) and value.get("schema") == SCHEMA
            and value.get("source_commit") == BASE, "wrong recipe/base")
    ops = value.get("operations")
    require(isinstance(ops, list) and len(ops) == 43, "wrong operation count")
    require([op.get("sequence") for op in ops] == list(range(1, 44)),
            "non-contiguous operation order")
    require(sum(op.get("op") == "copy" for op in ops) == 10
            and sum(op.get("op") == "patch" for op in ops) == 33,
            "wrong source operation kinds")
    for op in ops:
        item = op["input"]
        safe_relative(item["path"])
        require(item["kind"] in ("git", "recipe"), "unknown input kind")
        require(re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                and type(item["bytes"]) is int and item["bytes"] > 0,
                "invalid input identity")
        if op["op"] == "copy":
            safe_relative(op["target"])
        else:
            require(isinstance(op["header_map"], dict)
                    and isinstance(op["exclude"], list), "bad patch contract")
            for old, new in op["header_map"].items():
                safe_relative(old)
                safe_relative(new)
            for name in op["exclude"]:
                safe_relative(name)
    module_filenames(value)
    return value


def l3_diagnostic_recipe(recipe, *, memory_snapshot=False):
    """Select one fixed transport patch; the unchanged base stays at 43."""
    require(type(memory_snapshot) is bool, "L3 memory selection must be boolean")
    require("diagnostic_profile" not in recipe, "L3 diagnostic already selected")
    operations = recipe.get("operations")
    require(isinstance(operations, list) and len(operations) == 43 and
            digest(json_bytes(operations)) == L3_DIAGNOSTIC_ORIGINAL_OPERATIONS_SHA256,
            "L3 diagnostic requires the unchanged 43 source operations")
    selected = json.loads(json.dumps(recipe))
    operation = L3_MEMORY_OPERATION if memory_snapshot else L3_DIAGNOSTIC_OPERATION
    selected["operations"].append(json.loads(json.dumps(operation)))
    selected["diagnostic_profile"] = (L3_MEMORY_PROFILE if memory_snapshot
                                      else L3_DIAGNOSTIC_PROFILE)
    return selected


def l3_diagnostic_selected(recipe):
    """Recognize either fixed transport contract, never an arbitrary count."""
    if "diagnostic_profile" not in recipe:
        return False
    operations = recipe.get("operations")
    profile = recipe["diagnostic_profile"]
    require(type(profile) is str and profile in (L3_DIAGNOSTIC_PROFILE, L3_MEMORY_PROFILE),
            "unknown L3 diagnostic transport")
    operation = L3_MEMORY_OPERATION if profile == L3_MEMORY_PROFILE else L3_DIAGNOSTIC_OPERATION
    require(isinstance(operations, list) and len(operations) == 44 and
            digest(json_bytes(operations[:43])) == L3_DIAGNOSTIC_ORIGINAL_OPERATIONS_SHA256 and
            operations[43] == operation,
            "wrong L3 diagnostic source contract")
    return True


def l3_memory_snapshot_inputs(config, source, *, phase):
    """Qualify actual config/source inputs, never future cmdline or mount state."""
    require(phase in ("baseline", "effective"), "unknown L3 memory config phase")
    values = parse_config(config)
    for name, expected in L3_MEMORY_CONFIG.items():
        require(name in values and values[name] == expected,
                "L3 memory requires explicit unchanged debugfs capability: " + name)
    sources = {}
    for name, expected in L3_MEMORY_SOURCES.items():
        path = Path(source) / safe_relative(name)
        data = regular_bytes(path)
        check_bytes(data, expected, "L3 memory debugfs source " + name)
        sources[name] = identity(path)
        require(sources[name]["bytes"] == len(data) and
                sources[name]["sha256"] == digest(data),
                "L3 memory debugfs source changed while reading")
    return {
        "schema": "tb371fc-l3-memory-snapshot-inputs-v1",
        "diagnostic_profile": L3_MEMORY_PROFILE,
        "transport": "debugfs-readonly-per-open-committed-prefix",
        "configuration_phase": phase,
        "config": {"bytes": len(config), "sha256": digest(config)},
        "configuration": {name: {"present": True, "value": values[name]}
                          for name in L3_MEMORY_CONFIG},
        "requested_config_change": False,
        "source_identities": sources,
        "relative_debugfs_path": "interconnect/tb371fc_l3_memory_snapshot",
        "file_mode": "0400",
        "limits": {"callback_pairs": 128, "records": 257, "request_scan": 64,
                   "payload_bytes": 72 * 1024, "record_buffer_bytes": 512,
                   "max_record_payload_bytes": 511, "snapshot_header_bytes": 256},
        "snapshot_semantics": "fixed committed prefix per open; no reset or replay timestamp",
        "consumer_checks_pending": [
            "actual command line permits debugfs API and filesystem registration",
            "debugfs mount and selected regular read endpoint are available",
            "snapshot header, bounds, capture failure and retained input identity",
        ],
        "runtime_cmdline_checked": False,
        "debugfs_mount_checked": False,
        "snapshot_capture_observed": False,
        "consumer_extraction_qualified": False,
        "synchronous_console_cause_proven": False,
        "physical_or_guest_qualification": False,
    }


def input_bytes(item, recipe):
    name = safe_relative(item["path"])
    if item["kind"] == "git":
        blob = git_bytes("rev-parse", recipe["source_commit"] + ":" + name)
        require(blob.decode().strip() == item["git_blob_sha"],
                "fixed Git blob mismatch: " + name)
        data = git_bytes("show", recipe["source_commit"] + ":" + name)
    elif item["kind"] == "recipe":
        data = regular_bytes(REPO / name)
    else:
        raise ContractError("unknown input source")
    check_bytes(data, item, name)
    return data


def patch_paths(data):
    paths = []
    for line in data.decode("utf-8").splitlines():
        if not line.startswith("diff --git "):
            continue
        match = re.fullmatch(r"diff --git a/(\S+) b/(\S+)", line)
        require(match is not None and match[1] == match[2],
                "unsupported patch rename or header")
        paths.append(safe_relative(match[1]))
    require(paths and len(paths) == len(set(paths)), "missing/duplicate patch paths")
    return paths


def patch_edit_lines(data):
    """Keep file attribution and every added/deleted hunk line, byte for byte."""
    patch_paths(data)
    result = []
    current = None
    in_hunk = False
    for line in data.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            current = line.split()[2][2:].decode()
            in_hunk = False
        elif line.startswith(b"@@ "):
            in_hunk = True
        elif line == b"-- \n":
            in_hunk = False
        elif in_hunk and line[:1] in (b"+", b"-"):
            result.append((current, line))
    return result


def require_context_backport(data, original):
    require(patch_paths(data) == patch_paths(original),
            "context backport paths or order changed")
    require(patch_edit_lines(data) == patch_edit_lines(original),
            "context backport added/deleted hunk bytes changed")


def remap_patch(data, mapping):
    """Change only three file headers per mapped file; leave hunks byte exact."""
    original_paths = patch_paths(data)
    require(set(mapping) <= set(original_paths), "unused header mapping")
    counts = {name: 0 for name in mapping}
    result = []
    current = None
    in_hunk = False
    for line in data.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            match = re.fullmatch(rb"diff --git a/(\S+) b/(\S+)\n", line)
            require(match is not None and match[1] == match[2],
                    "non-canonical diff header")
            current = match[1].decode()
            in_hunk = False
            if current in mapping:
                new = mapping[current].encode()
                line = b"diff --git a/" + new + b" b/" + new + b"\n"
                counts[current] += 1
        elif line.startswith(b"@@"):
            in_hunk = True
        elif current in mapping and not in_hunk:
            old = current.encode()
            new = mapping[current].encode()
            if line == b"--- a/" + old + b"\n":
                line = b"--- a/" + new + b"\n"
                counts[current] += 1
            elif line == b"+++ b/" + old + b"\n":
                line = b"+++ b/" + new + b"\n"
                counts[current] += 1
        result.append(line)
    require(all(n == 3 for n in counts.values()), "incomplete header mapping")
    mapped = b"".join(result)
    require(patch_paths(mapped) ==
            [mapping.get(name, name) for name in original_paths],
            "mapped patch paths changed unexpectedly")
    return mapped


def extract_ikconfig(image):
    start, end = b"IKCFG_ST", b"IKCFG_ED"
    require(image.count(start) == 1 and image.count(end) == 1,
            "Image needs exactly one embedded IKCONFIG")
    begin = image.index(start) + len(start)
    finish = image.index(end)
    require(begin < finish, "invalid IKCONFIG envelope")
    result = gzip.decompress(image[begin:finish])
    require(len(result) <= 1024 * 1024, "IKCONFIG exceeds bound")
    return result


def parse_config(data):
    values = {}
    for line in data.decode().splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if match:
            name, value = match.groups()
        elif disabled:
            name, value = disabled[1], "n"
        else:
            continue
        require(name not in values, "duplicate config symbol: " + name)
        values[name] = value
    return values


def requested_config(data, recipe):
    values = parse_config(data)
    output = data.decode()
    for name, change in recipe["config"]["required_changes"].items():
        require(values.get(name) == change["from"],
                "baseline config changed: " + name)
        if change["from"] is None:
            require(trace_events_selected(recipe) and
                    _trace_events_requests(values, trace_events_profile(recipe)).get(name) == change and
                    name not in values and data.isascii() and data.endswith(b"\n") and
                    len(data) <= 1024 * 1024,
                    "trace-events absent request requires the fixed complete baseline")
            new = ("# " + name + " is not set" if change["to"] == "n"
                   else name + "=" + change["to"])
            output += new + "\n"
            continue
        old = ("# " + name + " is not set" if change["from"] == "n"
               else name + "=" + change["from"])
        new = name + "=" + change["to"]
        require(output.splitlines().count(old) == 1, "ambiguous config edit")
        if change["from"] == "n":
            require(output.count(old + "\n") == 1,
                    "disabled config source must be one complete canonical line")
        output = output.replace(old + "\n", new + "\n", 1)
    return output.encode()


def config_delta(before, after):
    a, b = parse_config(before), parse_config(after)
    return {key: {"from": a.get(key), "to": b.get(key)}
            for key in sorted(set(a) | set(b)) if a.get(key) != b.get(key)}


CONFIG_GUARD_KEYS = (
    "CONFIG_CC_IS_GCC", "CONFIG_GCC_VERSION", "CONFIG_AS_VERSION", "CONFIG_LD_VERSION",
    "CONFIG_ARM64", "CONFIG_SAMPLES", "CONFIG_SAMPLE_CONNECTOR",
    "CONFIG_UAPI_HEADER_TEST", "CONFIG_HEADERS_INSTALL",
    "CONFIG_RUST", "CONFIG_RUSTC_VERSION", "CONFIG_RUSTC_LLVM_VERSION",
    "CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES",
    "CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS",
    "CONFIG_DEBUG_INFO", "CONFIG_DEBUG_INFO_NONE", "CONFIG_DEBUG_INFO_BTF",
    "CONFIG_DEBUG_INFO_BTF_MODULES", "CONFIG_DEBUG_INFO_COMPRESSED_NONE",
    "CONFIG_DEBUG_INFO_COMPRESSED_ZLIB", "CONFIG_DEBUG_INFO_COMPRESSED_ZSTD",
    "CONFIG_PAHOLE_VERSION", "CONFIG_PAHOLE_HAS_SPLIT_BTF",
    "CONFIG_PAHOLE_HAS_LANG_EXCLUDE", "CONFIG_CC_CAN_LINK",
    "CONFIG_CC_CAN_LINK_STATIC", "CONFIG_TOOLS_SUPPORT_RELR", "CONFIG_RELR",
    "CONFIG_MODULE_COMPRESS", "CONFIG_MODULE_COMPRESS_ALL",
    "CONFIG_MODULE_COMPRESS_GZIP", "CONFIG_MODULE_COMPRESS_XZ",
    "CONFIG_MODULE_COMPRESS_ZSTD", "CONFIG_MODULE_COMPRESS_NONE",
    "CONFIG_TB371FC_EARLY_FB_MARKER", "CONFIG_TB371FC_LATE_FB_MARKER",
    "CONFIG_TB371FC_POST_MMU_RESET_CHECKPOINT",
)


def config_guard_values(before, after):
    """Finite option values only; no arbitrary config strings or file paths."""
    parsed = (parse_config(before), parse_config(after))
    result = {"schema": "tb371fc-icc-config-guards-v1",
              "diagnostic_only": True, "options": {}}
    for name in CONFIG_GUARD_KEYS:
        row = {}
        for phase, values in zip(("before", "after"), parsed):
            value = values.get(name)
            row[phase] = (value if value is None or value in ("y", "m", "n")
                          or re.fullmatch(r"[0-9]{1,12}", value)
                          else "<unexpected-option-value>")
        result["options"][name] = row
    return result


def require_disabled_unchanged(before, after, names):
    for name in names:
        require(before.get(name) == after.get(name)
                and before.get(name) in (None, "n"),
                "guard requires unchanged disabled option: " + name)


def qualify_guarded_changes(before, after, delta, recipe):
    allowed = recipe["config"]["guarded_changes"]
    active = set(delta) & set(allowed)
    for name in sorted(active):
        rule = allowed[name]
        require(delta[name] == {"from": rule["from"], "to": rule["to"]},
                "guarded config transition mismatch: " + name)
    if not active:
        return
    require(before.get("CONFIG_ARM64") == after.get("CONFIG_ARM64") == "y",
            "guarded changes require unchanged ARM64")
    guards = {allowed[name]["guard"] for name in active}
    require(guards <= {"disabled_userspace", "disabled_rust", "disabled_btf",
                       "unselected_zstd", "disabled_new_marker"},
            "unknown config guard")
    if "disabled_userspace" in guards:
        # UAPI_HEADER_TEST is a separate CC_CAN_LINK consumer outside samples/.
        require(before.get("CONFIG_SAMPLES") == after.get("CONFIG_SAMPLES") == "n",
                "CC link capability loss requires SAMPLES=n")
        require_disabled_unchanged(before, after,
                                   ("CONFIG_UAPI_HEADER_TEST", "CONFIG_SAMPLE_CONNECTOR"))
        for values in (before, after):
            require(not any(name.startswith("CONFIG_SAMPLE_") and value in ("y", "m")
                            for name, value in values.items()),
                    "CC link capability loss with an enabled sample")
    if "disabled_rust" in guards:
        require_disabled_unchanged(before, after, ("CONFIG_RUST",))
        names = {name for name, rule in allowed.items()
                 if rule["guard"] == "disabled_rust"}
        require(active & names == names, "partial Rust probe transition")
        version = int(after["CONFIG_RUSTC_VERSION"])
        require((after.get("CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES") == "y")
                == (version >= 108800)
                and (after.get("CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS") == "y")
                == (version >= 109800), "Rust probe threshold mismatch")
    if "disabled_btf" in guards:
        require_disabled_unchanged(before, after,
                                   ("CONFIG_DEBUG_INFO_BTF", "CONFIG_DEBUG_INFO_BTF_MODULES"))
        names = {name for name, rule in allowed.items()
                 if rule["guard"] == "disabled_btf"}
        require(active & names == names, "partial pahole probe transition")
        version = int(after["CONFIG_PAHOLE_VERSION"])
        require((after.get("CONFIG_PAHOLE_HAS_SPLIT_BTF") == "y") == (version >= 119)
                and (after.get("CONFIG_PAHOLE_HAS_LANG_EXCLUDE") == "y")
                == (version >= 124), "pahole probe threshold mismatch")
    if "unselected_zstd" in guards:
        require(before.get("CONFIG_DEBUG_INFO") == after.get("CONFIG_DEBUG_INFO") == "y",
                "unselected ZSTD guard needs unchanged DEBUG_INFO=y")
        choices = ("CONFIG_DEBUG_INFO_COMPRESSED_NONE", "CONFIG_DEBUG_INFO_COMPRESSED_ZLIB")
        selected_before = [name for name in choices if before.get(name) == "y"]
        selected_after = [name for name in choices if after.get(name) == "y"]
        require(len(selected_before) == 1 and selected_before == selected_after
                and all(before.get(name) == after.get(name) for name in choices),
                "debug compression selection changed or unknown")
    # The three newly introduced marker declarations have exact absent -> n
    # rules above. This does not normalize other absent options to disabled.


def qualify_config_sources(source, source_inventory, recipe):
    """Scan the actual assembled source; new exact CC consumers remain blocking."""
    expected = recipe["config"]["dependency_sources"]
    recorded = {}
    for name, rule in expected.items():
        safe_relative(name)
        data = regular_bytes(source / name)
        check_bytes(data, rule, "fixed config dependency " + name)
        recorded[name] = identity(source / name)
    token = re.compile(rb"(?<![A-Z0-9_])(?:CONFIG_)?(CC_CAN_LINK(?:_STATIC)?)(?![A-Z0-9_])")
    found = {}
    scanned_files = 0
    for name, metadata in sorted(source_inventory.items()):
        if "sha256" not in metadata:
            continue
        data = regular_bytes(source / name)
        require(len(data) == metadata["bytes"] and digest(data) == metadata["sha256"],
                "source changed before config dependency scan: " + name)
        scanned_files += 1
        if b"CC_CAN_LINK" not in data:
            continue
        rows = []
        for number, line in enumerate(data.splitlines(), 1):
            for match in token.finditer(line):
                rows.append({"line": number, "symbol": match[1].decode("ascii")})
        if rows:
            found[name] = rows
    require(found == recipe["config"]["cc_link_references"],
            "unexpected CC link consumer/reference inventory: " +
            ", ".join(sorted(set(found) ^ set(recipe["config"]["cc_link_references"]))))
    return {"fixed_sources": recorded, "cc_link_references": found,
            "scanned_regular_files": scanned_files,
            "source_inventory_sha256": digest(json_bytes(source_inventory)),
            "scope": "all retained regular files; exact tokens, not similarly named symbols"}


def qualify_config(before, after, recipe):
    delta = config_delta(before, after)
    expected = recipe["config"]["required_changes"]
    metadata = set(recipe["config"]["toolchain_metadata_only"])
    guarded = set(recipe["config"]["guarded_changes"])
    require(set(delta) <= set(expected) | metadata | guarded,
            "unexpected olddefconfig changes: " +
            ", ".join(sorted(set(delta) - set(expected) - metadata - guarded)))
    qualify_guarded_changes(parse_config(before), parse_config(after), delta, recipe)
    for key, value in expected.items():
        require(delta.get(key) == value, "required config delta missing: " + key)
    actual = parse_config(after)
    require(parse_config(before).get("CONFIG_MODULE_COMPRESS") ==
            actual.get("CONFIG_MODULE_COMPRESS") == "n",
            "module compression requires explicit n in baseline and effective config")
    for key, value in recipe["config"]["invariants"].items():
        require(actual.get(key, "n") == value, "config invariant: " + key)
    for key in metadata:
        require(actual.get(key) is not None, "missing tool metadata: " + key)
    return delta


def qualify_ufs_phy_builtin(configured, builtin):
    """Bind the UFS PHY built-in inventory to the effective Image config."""
    values = parse_config(configured)
    symbols = ("CONFIG_PHY_QCOM_QMP", "CONFIG_PHY_QCOM_QMP_UFS")
    require(all(values.get(name) == "y" for name in symbols),
            "QMP parent and UFS PHY must both be explicitly built-in")
    # PHY_QCOM_QMP is a menu; only the UFS child has an object/ko entry.
    entries = [line for line in builtin.decode().splitlines() if line in
               ("drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko",
                "kernel/drivers/phy/qualcomm/phy-qcom-qmp-ufs.ko")]
    require(len(entries) == 1, "QMP UFS PHY is not present exactly once as built-in")
    return {"configuration": {name: values[name] for name in symbols},
            "builtin_entry": entries[0],
            "modules_builtin": {"bytes": len(builtin), "sha256": digest(builtin)},
            "physical_or_guest_qualification": False}


def clean_environment(recipe):
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR")
           if key in os.environ}
    values = recipe["build_identity"]
    env.update({"LC_ALL": "C", "LANG": "C", "TZ": "UTC",
                "KBUILD_BUILD_USER": values["user"],
                "KBUILD_BUILD_HOST": values["host"],
                "KBUILD_BUILD_VERSION": values["version"],
                "KBUILD_BUILD_TIMESTAMP": values["timestamp"],
                "SOURCE_DATE_EPOCH": values["source_date_epoch"]})
    return env


def command_failure_summary(record, stderr, preview_stderr=False):
    """Diagnostic output only; crypto-bearing build/install calls stay metadata-only."""
    summary = {"schema": "tb371fc-icc-command-failure-v1",
               "diagnostic_only": True, "number": record["number"],
               "exit_code": record["exit_code"],
               "stdout": record["stdout"], "stderr": record["stderr"],
               "stderr_preview_policy": "metadata-only"}
    argv = record["argv"]
    make_config = (argv and Path(argv[0]).name == "make"
                   and argv[-1] in ("olddefconfig", "kernelrelease")
                   and not any(x in ("Image", "modules", "modules_install") for x in argv))
    crypto_args = any(marker in arg for arg in argv for marker in
                      ("signing_key", "signature-checks", "sign-file"))
    binutils_config = (argv and Path(argv[0]).parts[-3:] ==
                       ("source", "binutils-2.44", "configure")
                       and "--target=aarch64-linux" in argv)
    binutils_make = (argv and Path(argv[0]).name == "make" and
                     (argv[1:] == ["-j2", "all-binutils", "all-gas", "all-ld"]
                      or argv[1:] == ["install-binutils", "install-gas", "install-ld"]))
    audited = (argv[:2] == ["git", "apply"] or make_config
               or binutils_config or binutils_make) and not crypto_args
    if not preview_stderr or not audited:
        return summary
    check_bytes(stderr, record["stderr"], "failed command stderr")
    # Do not print a private-key/signature envelope even in an audited phase.
    if any(marker in stderr for marker in
           (b"PRIVATE KEY", b"-----BEGIN PKCS7", b"-----BEGIN CMS",
            b"-----BEGIN SIGNATURE")):
        summary["stderr_preview_policy"] = "metadata-only-sensitive-envelope"
        return summary
    prefix = stderr[:FAILURE_STDERR_LIMIT]
    summary.update({"stderr_preview_policy": "bounded-audited-command",
                    "stderr_prefix_limit": FAILURE_STDERR_LIMIT,
                    "stderr_prefix_bytes": len(prefix),
                    "stderr_prefix_sha256": digest(prefix),
                    "stderr_truncated": len(stderr) > len(prefix),
                    "stderr_utf8_prefix": prefix.decode("utf-8", errors="backslashreplace")})
    return summary


class Commands:
    def __init__(self, directory, env):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.env = env
        self.records = []

    def run(self, argv, cwd=None, preview_stderr=False):
        number = len(self.records) + 1
        out = self.directory / ("%03d.stdout" % number)
        err = self.directory / ("%03d.stderr" % number)
        started = time.time()
        with out.open("xb") as stdout, err.open("xb") as stderr:
            child = subprocess.run([str(x) for x in argv], cwd=cwd,
                                   env=self.env, stdout=stdout, stderr=stderr,
                                   check=False)
        record = {"number": number, "argv": [str(x) for x in argv],
                  "cwd": str(cwd) if cwd is not None else None,
                  "start_unix": started, "elapsed_seconds": time.time() - started,
                  "exit_code": child.returncode,
                  "stdout": {"name": out.name, **identity(out)},
                  "stderr": {"name": err.name, **identity(err)}}
        self.records.append(record)
        write_json(self.directory / "commands.json", self.records)
        print("command %d: exit=%d elapsed=%.3fs" %
              (number, child.returncode, record["elapsed_seconds"]), flush=True)
        if child.returncode != 0:
            diagnostic = command_failure_summary(record, b"")
            try:
                if preview_stderr:
                    diagnostic = command_failure_summary(
                        record, regular_bytes(err), preview_stderr=True)
            except Exception as error:
                diagnostic["stderr_preview_error_type"] = type(error).__name__
            print("ICC_COMMAND_FAILURE_V1 " +
                  json.dumps(diagnostic, sort_keys=True, separators=(",", ":")), flush=True)
        require(child.returncode == 0,
                "command %d failed; retain %s" % (number, self.directory))
        return regular_bytes(out)


def inventory(root, selected=None):
    root = Path(root)
    paths = ([root / name for name in sorted(selected)] if selected is not None
             else sorted(root.rglob("*")))
    result = {}
    for path in paths:
        name = path.relative_to(root).as_posix()
        if not path.exists() and not path.is_symlink():
            result[name] = {"absent": True}
        elif path.is_symlink():
            result[name] = {"symlink": os.readlink(path)}
        elif path.is_file():
            result[name] = identity(path)
        elif not path.is_dir():
            raise ContractError("unsupported source type: " + name)
    return result


def extract_sources(archive, target, names, full):
    """Both modes verify the same archive; partial mode extracts file targets only."""
    root_name = "linux-6.12.114"
    with tarfile.open(archive, "r:xz") as tar:
        members = tar.getmembers()
        require(members and all(m.name == root_name
                or m.name.startswith(root_name + "/") for m in members),
                "archive root mismatch")
        require(len({m.name for m in members}) == len(members),
                "duplicate archive names")
        if full:
            tar.extractall(target, filter="data")
        else:
            wanted = {root_name + "/" + n for n in names}
            for member in members:
                if member.name in wanted:
                    require(member.isfile(), "partial target is not regular")
                    tar.extract(member, target, filter="data")
    source = target / root_name
    require(source.is_dir(), "source root missing")
    return source


def upstream_coverage_identity(source, coverage, phase):
    require(phase in ("before", "after"), "unknown upstream coverage phase")
    target = Path(source) / safe_relative(coverage["target"])
    actual = identity(target)
    expected = coverage[phase]
    require(actual["bytes"] == expected["bytes"]
            and actual["sha256"] == expected["sha256"],
            "upstream coverage " + phase + " identity mismatch: " + coverage["target"])
    return actual


def prepare(recipe, archive, root, full, commands):
    root = Path(root)
    root.mkdir()
    record = {"schema": "tb371fc-icc-prepared-source-v1",
              "qualified_source": False,
              "mode": "full" if full else "patch-targets-only",
              "producer": source_identity(), "archive": identity(archive),
              "operations": [], "source_commit": recipe["source_commit"]}
    if l3_diagnostic_selected(recipe):
        record["diagnostic_profile"] = recipe["diagnostic_profile"]
    trace_selected = trace_events_selected(recipe)
    if trace_selected:
        record["trace_events_profile"] = L3_TRACE_EVENTS_PROFILE
    path = root / "prepared-source.json"
    try:
        require(record["archive"]["bytes"] == recipe["kernel"]["bytes"]
                and record["archive"]["sha256"] == recipe["kernel"]["sha256"],
                "kernel archive identity")
        for item in recipe["provenance_contracts"]:
            input_bytes(item, recipe)
        inputs, names = [], {"Makefile"}
        if recipe.get("diagnostic_profile") == L3_MEMORY_PROFILE:
            names.update(L3_MEMORY_SOURCES)
        if trace_selected:
            names.update(trace_events_profile(recipe)["dependency_sources"])
        for op in recipe["operations"]:
            data = input_bytes(op["input"], recipe)
            if op["op"] == "patch":
                if "context_backport_of" in op:
                    original = input_bytes(op["context_backport_of"], recipe)
                    require_context_backport(data, original)
                mapped = remap_patch(data, op["header_map"])
                targets = patch_paths(mapped)
                if "upstream_coverage" in op:
                    coverage = op["upstream_coverage"]
                    input_bytes(coverage["original"], recipe)
                    require(targets == [safe_relative(coverage["target"])]
                            and not op["exclude"] and not op["header_map"],
                            "upstream coverage must bind the complete single target")
                if "target_identity" in op:
                    target_identity = op["target_identity"]
                    require(targets == [safe_relative(target_identity["target"])]
                            and not op["exclude"] and not op["header_map"],
                            "target identity must bind the complete single target")
                require(set(op["exclude"]) <= set(targets),
                        "unused patch exclusion")
                names.update(set(targets) - set(op["exclude"]))
            else:
                mapped = data
                names.add(op["target"])
            inputs.append((op, data, mapped))
        source = extract_sources(archive, root, names, full)
        patches = root / "patches"
        patches.mkdir()
        for op, data, mapped in inputs:
            item = {"sequence": op["sequence"], "op": op["op"],
                    "input": op["input"], "raw_sha256": digest(data),
                    "effective_sha256": digest(mapped),
                    "completed": False}
            if "context_backport_of" in op:
                item["context_backport_of"] = op["context_backport_of"]
            record["operations"].append(item)
            if op["op"] == "copy":
                target = source / safe_relative(op["target"])
                require(not target.is_symlink(), "copy target is a symlink")
                item["prior_target"] = (identity(target) if target.exists()
                                        else {"absent": True})
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o644)
                item["target"] = op["target"]
            else:
                patch = patches / ("%02d.patch" % op["sequence"])
                patch.write_bytes(mapped)
                common = ["git", "apply", "--recount", "--whitespace=nowarn"]
                common += ["--exclude=" + name for name in op["exclude"]]
                if "upstream_coverage" in op:
                    coverage = op["upstream_coverage"]
                    item["upstream_coverage"] = {"contract": coverage}
                    item["upstream_coverage"]["before"] = upstream_coverage_identity(
                        source, coverage, "before")
                if "target_identity" in op:
                    target_identity = op["target_identity"]
                    item["target_identity"] = {"contract": target_identity}
                    item["target_identity"]["before"] = upstream_coverage_identity(
                        source, target_identity, "before")
                commands.run([*common, "--check", str(patch)], cwd=source,
                             preview_stderr=True)
                commands.run([*common, str(patch)], cwd=source, preview_stderr=True)
                if "upstream_coverage" in op:
                    item["upstream_coverage"]["after"] = upstream_coverage_identity(
                        source, coverage, "after")
                if "target_identity" in op:
                    item["target_identity"]["after"] = upstream_coverage_identity(
                        source, target_identity, "after")
                item["header_map"] = op["header_map"]
                item["exclude"] = op["exclude"]
            item["completed"] = True
        image = lzma.decompress(input_bytes(recipe["baseline"]["image_xz"], recipe))
        check_bytes(image, recipe["baseline"]["image"], "baseline Image")
        config = extract_ikconfig(image)
        check_bytes(config, recipe["baseline"]["ikconfig"], "baseline IKCONFIG")
        (root / "baseline.config").write_bytes(config)
        record["baseline_config"] = identity(root / "baseline.config")
        if recipe.get("diagnostic_profile") == L3_MEMORY_PROFILE:
            record["l3_memory_snapshot"] = l3_memory_snapshot_inputs(
                config, source, phase="baseline")
        if trace_selected:
            record[L3_TRACE_EVENTS_FIELD] = trace_events_source_inputs(config, source, recipe)
        record["target_inventory"] = inventory(source, names)
        record["target_inventory_sha256"] = digest(json_bytes(record["target_inventory"]))
        if full:
            full_inventory = inventory(source)
            write_json(root / "full-source-inventory.json", full_inventory)
            record["full_inventory"] = identity(root / "full-source-inventory.json")
            record["full_file_entries"] = len(full_inventory)
        require(source_identity() == record["producer"],
                "producer changed during source assembly")
        require(identity(archive) == record["archive"], "archive changed")
        record["qualified_source"] = True
        return source, record
    except Exception as exc:
        record["error"] = type(exc).__name__ + ": " + str(exc)
        raise
    finally:
        write_json(path, record)


def module_signature(data):
    require(data.endswith(SIG_MAGIC), "unsigned module")
    end = len(data) - len(SIG_MAGIC)
    require(end >= 12, "short signature trailer")
    trailer = data[end - 12:end]
    algo, hash_id, id_type, signer_len, key_id_len = trailer[:5]
    size = struct.unpack(">I", trailer[8:12])[0]
    require((algo, hash_id, id_type, signer_len, key_id_len) == (0, 0, 2, 0, 0)
            and trailer[5:8] == b"\0\0\0" and 0 < size < end - 12,
            "unsupported PKCS#7 module trailer")
    return data[:end - 12 - size], data[end - 12 - size:end - 12]


def require_arm64_module(data):
    require(len(data) >= 64 and data[:6] == b"\x7fELF\x02\x01"
            and struct.unpack_from("<HH", data, 16) == (1, 183),
            "module is not ELF64 little-endian AArch64 ET_REL")


def normalized_module(name):
    return name.replace("-", "_")


def check_dependency_closure(module_records, dep_text):
    names = {normalized_module(row["name"]) for row in module_records}
    require(len(names) == len(module_records), "duplicate module identity")
    selected = {row["installed_path"] for row in module_records}
    for row in module_records:
        require(set(map(normalized_module, row["depends"])) <= names,
                "modinfo dependency outside selected set: " + row["filename"])
    parsed = {}
    for line in dep_text.splitlines():
        path, sep, deps = line.partition(":")
        require(bool(sep) and path not in parsed, "malformed modules.dep")
        parsed[path] = deps.split()
    for path in selected:
        require(path in parsed and set(parsed[path]) <= selected,
                "depmod dependency outside selected set: " + path)


def historical_modules(data, expected_names):
    # The fixed table is normal TSV. Do not parse names from an inferred inventory.
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    require(len(rows) == 15 and {r["filename"] for r in rows} == set(expected_names),
            "historical module filename set")
    require(all(r["sig_marker"] == "true" and re.fullmatch(r"[0-9a-f]{64}",
            r["sha256"]) for r in rows), "historical module metadata")
    return {r["filename"]: r for r in rows}


def toolchain(recipe, archive, root, commands):
    metadata = identity(archive)
    require(metadata["sha256"] == recipe["toolchain"]["sha256"],
            "toolchain archive identity")
    target = root / "toolchain"
    target.mkdir()
    with tarfile.open(archive, "r:xz") as tar:
        tar.extractall(target, filter="data")
    candidates = list(target.rglob(recipe["toolchain"]["target"] + "-gcc"))
    require(len(candidates) == 1, "toolchain compiler is not unique")
    compiler = candidates[0]
    prefix = str(compiler)[:-3]
    machine = commands.run([compiler, "-dumpmachine"]).decode().strip()
    version = commands.run([compiler, "-dumpfullversion"]).decode().strip()
    require(machine == recipe["toolchain"]["target"]
            and version == recipe["toolchain"]["gcc_version"],
            "compiler identity/version mismatch")
    tools = {}
    for suffix in ("gcc", "as", "ld", "ar", "nm", "objcopy", "objdump", "strip"):
        path = Path(prefix + suffix)
        resolved = path.resolve(strict=True)
        require(resolved.is_relative_to(target), "tool escapes extracted archive")
        tools[suffix] = {"path": str(path), "resolved": str(resolved),
                         **identity(resolved),
                         "version": commands.run([path, "--version"]).decode()}
    for name in ("gcc", "make", "git", "openssl", "modinfo", "depmod", "python3"):
        path = shutil.which(name, path=commands.env.get("PATH"))
        require(path is not None, "missing host tool: " + name)
        resolved = Path(path).resolve(strict=True)
        option = ["-V"] if name in ("modinfo", "depmod") else ["--version"]
        if name == "openssl":
            option = ["version", "-a"]
        tools["host_" + name] = {"path": path, **identity(resolved),
            "version": commands.run([path, *option]).decode()}
    packages = commands.run(["dpkg-query", "-W",
        "-f=$" "{Package}\t$" "{Version}\n", "build-essential", "bison", "flex", "bc",
        "libssl-dev", "libelf-dev", "pkg-config", "kmod", "python3", "xz-utils",
        "openssl", "dwarves", "zlib1g-dev", "libzstd-dev", "texinfo"])
    require(identity(archive) == metadata, "toolchain archive changed")
    return prefix, {"archive": metadata, "tools": tools,
                    "packages": packages.decode(),
                    "hosted_image": {key: os.environ.get(key) for key in
                                     ("ImageOS", "ImageVersion", "RUNNER_OS",
                                      "RUNNER_ARCH")}}


def qualify_selected_tool_config(configured):
    actual = parse_config(configured)
    expected = {"CONFIG_CC_IS_GCC": "y", "CONFIG_GCC_VERSION": "140200",
                "CONFIG_AS_VERSION": "24400", "CONFIG_LD_VERSION": "24400"}
    require(all(actual.get(name) == value for name, value in expected.items()),
            "effective config disagrees with selected GCC 14.2.0/binutils 2.44")
    return {name: actual[name] for name in expected}


def kbuild_tool_path(path):
    value = str(path)
    require(re.fullmatch(r"/[A-Za-z0-9_./+-]+", value) is not None,
            "tool path cannot be represented safely in Kbuild CC")
    return value


def selected_tool_identity(path, root):
    path = Path(path)
    resolved = path.resolve(strict=True)
    require(resolved.is_relative_to(root.resolve(strict=True)),
            "selected tool escapes its private root")
    return {"path": str(path), "resolved": str(resolved), **identity(resolved)}


def require_same_tool(actual, expected, label):
    require(all(actual[key] == expected[key] for key in ("bytes", "sha256", "mode")),
            label + " selected different tool bytes")


def build_binutils(recipe, archive, output, commands, compiler_prefix, original):
    rule = recipe["binutils"]
    metadata = identity(archive)
    require(metadata["sha256"] == rule["sha256"], "binutils archive identity")
    root = output / "binutils"
    root.mkdir()
    unpack = root / "source"
    unpack.mkdir()
    with tarfile.open(archive, "r:xz") as tar:
        members = tar.getmembers()
        require(members and all(PurePosixPath(m.name).parts
                                and PurePosixPath(m.name).parts[0] == rule["root"]
                                for m in members), "binutils archive root")
        tar.extractall(unpack, members=members, filter="data")
    source = unpack / rule["root"]
    obj = root / "build"
    obj.mkdir()
    install = root / "install"
    install.mkdir()
    compiler = Path(compiler_prefix + "gcc")
    original_root = output / "toolchain"
    gcc_before = selected_tool_identity(compiler, original_root)
    require_same_tool(gcc_before, original["tools"]["gcc"], "original GCC")
    cc1_path = commands.run([compiler, "-print-prog-name=cc1"]).decode().strip()
    cc1_before = selected_tool_identity(Path(cc1_path), original_root)
    configure = [source / "configure", "--target=" + rule["target"],
                 "--prefix=" + str(install), "--disable-nls",
                 "--with-system-zlib", "--with-zstd"]
    commands.run(configure, cwd=obj, preview_stderr=True)
    commands.run(["make", "-j2", "all-binutils", "all-gas", "all-ld"],
                 cwd=obj, preview_stderr=True)
    commands.run(["make", "install-binutils", "install-gas", "install-ld"],
                 cwd=obj, preview_stderr=True)
    selected = {}
    for suffix in ("as", "ld", "ar", "nm", "objcopy", "objdump", "readelf", "strip"):
        path = install / "bin" / (rule["target"] + "-" + suffix)
        row = selected_tool_identity(path, install)
        version = commands.run([path, "--version"]).decode()
        require(re.search(r"(?<![0-9.])" + re.escape(rule["version"]) +
                          r"(?![0-9.])", version.splitlines()[0]) is not None,
                "selected binutils version mismatch: " + suffix)
        row["version"] = version
        selected[suffix] = row
    tooldir = install / rule["target"] / "bin"
    cc = [kbuild_tool_path(compiler), "-B" + kbuild_tool_path(tooldir) + "/"]
    for entry in ("include", "include-fixed"):
        path = tooldir / entry
        require(not path.exists() and not path.is_symlink(),
                "GCC -B prefix contains an " + entry + " entry")
    selected_cc1_path = commands.run([*cc, "-print-prog-name=cc1"]).decode().strip()
    selected_cc1 = selected_tool_identity(Path(selected_cc1_path), original_root)
    require(selected_cc1["resolved"] == cc1_before["resolved"],
            "GCC -B selected a different cc1 path")
    require_same_tool(selected_cc1, cc1_before, "GCC -B cc1")
    resolved_by_gcc = {}
    for suffix in ("as", "ld"):
        path = commands.run([*cc, "-print-prog-name=" + suffix]).decode().strip()
        row = selected_tool_identity(Path(path), install)
        require_same_tool(row, selected[suffix], "GCC " + suffix)
        resolved_by_gcc[suffix] = row
    require(selected_tool_identity(compiler, original_root) == gcc_before,
            "GCC changed while installing binutils")
    require(selected_tool_identity(Path(cc1_path), original_root) == cc1_before,
            "cc1 changed while installing binutils")
    require(identity(archive) == metadata, "binutils archive changed")
    variables = ["CC=" + " ".join(cc)]
    variables += [name + "=" + kbuild_tool_path(Path(selected[suffix]["path"]))
                  for name, suffix in (("LD", "ld"), ("AR", "ar"), ("NM", "nm"),
                                       ("OBJCOPY", "objcopy"), ("OBJDUMP", "objdump"),
                                       ("READELF", "readelf"), ("STRIP", "strip"))]
    record = {"archive": metadata, "source_url": rule["url"],
              "source_release": rule["release_commit"], "configure": [str(x) for x in configure],
              "selected_tools": selected, "gcc_resolved_subprograms": resolved_by_gcc,
              "gcc_unchanged": gcc_before, "cc1_unchanged": cc1_before,
              "gcc_resolved_cc1": selected_cc1,
              "gcc_prefix": str(tooldir),
              "gcc_prefix_include": {"path": str(tooldir / "include"), "absent": True},
              "gcc_prefix_include_fixed": {"path": str(tooldir / "include-fixed"),
                                           "absent": True},
              "cc_argv": cc, "kbuild_variables": variables}
    write_json(output / "diagnostics/binutils-toolchain.json", record)
    return variables, record


def verify_toolchain_retained(tool_info, binutils_info, output, archive, binutils_archive,
                              commands):
    require(identity(archive) == tool_info["archive"], "GCC archive changed")
    require(identity(binutils_archive) == binutils_info["archive"], "binutils archive changed")
    for name in ("gcc_unchanged", "cc1_unchanged", "gcc_resolved_cc1"):
        expected = binutils_info[name]
        actual = selected_tool_identity(Path(expected["path"]), output / "toolchain")
        require(actual == expected, "original compiler component changed: " + name)
    for name, expected in binutils_info["selected_tools"].items():
        actual = selected_tool_identity(Path(expected["path"]), output / "binutils/install")
        require_same_tool(actual, expected, "retained " + name)
        require(actual["resolved"] == expected["resolved"], "selected tool path changed: " + name)
    for name, expected in binutils_info["gcc_resolved_subprograms"].items():
        actual = selected_tool_identity(Path(expected["path"]), output / "binutils/install")
        require(actual == expected, "GCC-selected subprogram changed: " + name)
    for key, entry in (("gcc_prefix_include", "include"),
                       ("gcc_prefix_include_fixed", "include-fixed")):
        path = Path(binutils_info[key]["path"])
        require(not path.exists() and not path.is_symlink(),
                "GCC -B prefix contains an " + entry + " entry at final retention")
    # A cc1 planted into the -B prefix during the build would hijack compiler
    # selection without changing any recorded tool path, so reject a prefix cc1
    # entry and re-resolve cc1 through the actual Kbuild CC arguments.
    prefix_cc1 = Path(binutils_info["gcc_prefix"]) / "cc1"
    require(not prefix_cc1.exists() and not prefix_cc1.is_symlink(),
            "GCC -B prefix contains a cc1 entry at final retention")
    cc1_path = commands.run([*binutils_info["cc_argv"],
                             "-print-prog-name=cc1"]).decode().strip()
    cc1_retained = selected_tool_identity(Path(cc1_path), output / "toolchain")
    require(cc1_retained == binutils_info["gcc_resolved_cc1"],
            "GCC -B cc1 resolution changed at final retention")


def qualify_modules(recipe, installed, public, scratch, commands, certificate,
                    module_profile=None, resolved_selection=None):
    if module_profile == VENUS_MODULE_PROFILE:
        names = venus_selection_names(recipe, resolved_selection)
    else:
        require(resolved_selection is None, "resolved inventory requires the Venus profile")
        names = module_filenames(recipe, module_profile)
    old = historical_modules(input_bytes(recipe["baseline"]["module_tsv"], recipe),
                             recipe["required_modules"])
    module_root = installed / "lib/modules" / recipe["config"]["new_release"]
    require(module_root.is_dir(), "installed release missing")
    selected = {}
    for path in module_root.rglob("*.ko"):
        if path.name in names:
            require(path.name not in selected, "duplicate installed module filename")
            require(not path.is_symlink(), "installed module symlink")
            selected[path.name] = path
    require(set(selected) == set(names), f"{len(names)} modules missing")
    records = []
    (public / "modules").mkdir()
    scratch.mkdir()
    for name in names:
        path = selected[name]
        data = regular_bytes(path)
        if name in old:
            require(digest(data) != old[name]["sha256"], "old module reused: " + name)
        payload, signature = module_signature(data)
        require_arm64_module(payload)
        unsigned_path, der_path = scratch / (name + ".payload"), scratch / (name + ".der")
        unsigned_path.write_bytes(payload)
        der_path.write_bytes(signature)
        commands.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER",
                      "-in", der_path, "-content", unsigned_path,
                      "-certfile", certificate, "-nointern", "-noverify",
                      "-out", "/dev/null"])
        info = {}
        for field in ("name", "vermagic", "depends", "sig_id", "sig_hashalgo",
                      "signer", "sig_key"):
            info[field] = commands.run(["modinfo", "-F", field, path]).decode().strip()
        require(info["name"] == normalized_module(name[:-3]), "module name mismatch")
        require(info["vermagic"] == recipe["config"]["new_release"] +
                " SMP preempt mod_unload aarch64", "module vermagic mismatch")
        require(info["sig_id"] == "PKCS#7" and info["sig_hashalgo"] == "sha512"
                and info["signer"] and info["sig_key"], "module signature metadata")
        copied = public / "modules" / name
        copied.write_bytes(data)
        copied.chmod(0o644)
        require(regular_bytes(path) == data and regular_bytes(copied) == data,
                "module changed while qualifying")
        records.append({"filename": name, "name": info["name"],
                        "installed_path": path.relative_to(module_root).as_posix(),
                        "identity": identity(copied), "installed_identity": identity(path),
                        "depends": info["depends"].split(",") if info["depends"] else [],
                        "vermagic": info["vermagic"], "signature": {
                            "sig_id": info["sig_id"], "hash": info["sig_hashalgo"],
                            "signer": info["signer"], "key_id": info["sig_key"],
                            "detached_bytes": len(signature),
                            "detached_sha256": digest(signature),
                            "verified_with_exact_generated_certificate": True}})
    dependencies = regular_bytes(module_root / "modules.dep").decode()
    check_dependency_closure(records, dependencies)
    return records, {"installed_count": len(list(module_root.rglob("*.ko"))),
                     "modules_dep": identity(module_root / "modules.dep"),
                     "selected_count": len(records),
                     "modinfo_and_depmod_closure": True}


def source_check(recipe, archive, output):
    output.mkdir()
    commands = Commands(output / "diagnostics", clean_environment(recipe))
    source, record = prepare(recipe, archive, output / "prepared", False, commands)
    require(inventory(source, record["target_inventory"]) == record["target_inventory"],
            "partial source changed after assembly")
    if trace_events_selected(recipe):
        qualified_preflight(output / "prepared/prepared-source.json", record["producer"],
                            l3_memory_snapshot=True, trace_events=recipe)
    print(json.dumps({"qualified_source": True, "mode": record["mode"],
                      "receipt": str(output / "prepared/prepared-source.json"),
                      "target_inventory_sha256": record["target_inventory_sha256"],
                      **({"diagnostic_profile": record["diagnostic_profile"]}
                         if "diagnostic_profile" in record else {}),
                      **({"trace_events_profile": record["trace_events_profile"],
                          L3_TRACE_EVENTS_FIELD: record[L3_TRACE_EVENTS_FIELD]}
                         if "trace_events_profile" in record else {})}))


def qualified_preflight(path, producer, *, l3_diagnostic=False, l3_memory_snapshot=False,
                        trace_events=None):
    require(type(l3_diagnostic) is bool and type(l3_memory_snapshot) is bool and
            not (l3_diagnostic and l3_memory_snapshot),
            "L3 transport selection must be boolean and mutually exclusive")
    data = regular_bytes(path, 16 * 1024 * 1024)
    value = json.loads(data)
    require(isinstance(value, dict)
            and value.get("schema") == "tb371fc-icc-prepared-source-v1"
            and value.get("qualified_source") is True
            and value.get("mode") == "patch-targets-only"
            and value.get("source_commit") == BASE
            and value.get("producer") == producer,
            "source-only preflight does not match this producer")
    if l3_diagnostic or l3_memory_snapshot:
        profile = L3_MEMORY_PROFILE if l3_memory_snapshot else L3_DIAGNOSTIC_PROFILE
        require(value.get("diagnostic_profile") == profile and
                len(value["operations"]) == 44 and
                [row.get("sequence") for row in value["operations"]] == list(range(1, 45)) and
                all(row.get("completed") is True for row in value["operations"]),
                "incomplete or unselected L3 diagnostic source-only operations")
        operation = L3_MEMORY_OPERATION if l3_memory_snapshot else L3_DIAGNOSTIC_OPERATION
        target = operation["target_identity"]
        after = upstream_coverage_identity(path.parent / "linux-6.12.114", target, "after")
        expected = {
            "sequence": 44, "op": "patch", "input": operation["input"],
            "raw_sha256": operation["input"]["sha256"],
            "effective_sha256": operation["input"]["sha256"], "completed": True,
            "target_identity": {"contract": target,
                                "before": {**target["before"], "mode": after["mode"]},
                                "after": after},
            "header_map": {}, "exclude": []}
        require(value["operations"][43] == expected and
                value["target_inventory"].get(target["target"]) == after,
                "L3 diagnostic operation receipt or retained target differs")
    else:
        require("diagnostic_profile" not in value,
                "L3 diagnostic source cannot enter a default build")
        require(len(value["operations"]) == 43
                and all(row.get("completed") is True for row in value["operations"]),
                "incomplete source-only operations")
    if l3_memory_snapshot:
        config_path = path.parent / "baseline.config"
        config = regular_bytes(config_path)
        require(identity(config_path) == value.get("baseline_config"),
                "L3 memory preflight baseline config changed")
        require(json_bytes(value.get("l3_memory_snapshot")) == json_bytes(l3_memory_snapshot_inputs(
                    config, path.parent / "linux-6.12.114", phase="baseline")),
                "L3 memory preflight input facts differ")
    else:
        require("l3_memory_snapshot" not in value,
                "unselected L3 memory input facts")
    if trace_events is not None:
        require(l3_memory_snapshot and trace_events_selected(trace_events) and
                value.get("trace_events_profile") == L3_TRACE_EVENTS_PROFILE,
                "trace-events source-check/build selection mismatch")
        require(json_bytes(value.get(L3_TRACE_EVENTS_FIELD)) ==
                json_bytes(trace_events_source_inputs(
                    config, path.parent / "linux-6.12.114", trace_events)),
                "trace-events preflight input facts differ")
    else:
        require("trace_events_profile" not in value and L3_TRACE_EVENTS_FIELD not in value,
                "trace-events source cannot enter an unselected build")
    require(digest(json_bytes(value["target_inventory"])) ==
            value["target_inventory_sha256"], "preflight inventory identity")
    source = path.parent / "linux-6.12.114"
    require(inventory(source, value["target_inventory"]) == value["target_inventory"],
            "retained source-only tree changed")
    return value, identity(path)


def build(recipe, archive, tool_archive, binutils_archive, preflight_path, output, jobs,
          module_profile=None):
    venus_selected = module_profile == VENUS_MODULE_PROFILE
    base_profile = MSM_MODULE_PROFILE if venus_selected else module_profile
    names = module_filenames(recipe, base_profile)
    l3_diagnostic = l3_diagnostic_selected(recipe)
    l3_memory_snapshot = recipe.get("diagnostic_profile") == L3_MEMORY_PROFILE
    trace_selected = trace_events_selected(recipe)
    require(not trace_selected or (venus_selected and l3_memory_snapshot),
            "trace-events requires --venus-core-modules and --l3-icc-memory-snapshot")
    configuration_recipe = (venus_core_recipe(recipe) if venus_selected else
                            bwmon_recipe(recipe) if module_profile in
                            (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE) else
                            qce_hash_recipe(recipe) if module_profile == QCE_HASH_MODULE_PROFILE else recipe)
    if trace_selected:
        configuration_recipe = trace_events_configuration_recipe(configuration_recipe)
    require(type(jobs) is int and 1 <= jobs <= 8, "jobs must be 1..8")
    producer = source_identity()
    require(not producer["tracked_status"], "build producer has tracked edits")
    prior, prior_identity = (
        qualified_preflight(preflight_path, producer, l3_memory_snapshot=True, trace_events=recipe)
        if trace_selected else qualified_preflight(preflight_path, producer, l3_memory_snapshot=True)
        if l3_memory_snapshot else qualified_preflight(preflight_path, producer, l3_diagnostic=True)
        if l3_diagnostic else qualified_preflight(preflight_path, producer))
    output.mkdir()
    commands = Commands(output / "diagnostics", clean_environment(recipe))
    record = {"schema": "tb371fc-icc-kernel-bundle-v1",
              "qualified_bundle": False, "producer": producer,
              "source_only_preflight": prior_identity,
              "source_only_inventory_sha256": prior["target_inventory_sha256"],
              "source_commit": recipe["source_commit"],
              "physical_or_guest_qualification": False}
    if module_profile is not None:
        record["module_profile"] = module_profile
    if l3_diagnostic:
        record["diagnostic_profile"] = recipe["diagnostic_profile"]
    if trace_selected:
        record["trace_events_profile"] = L3_TRACE_EVENTS_PROFILE
    out = output / "out"
    private_key = out / "certs/signing_key.pem"
    pending = output / "public.pending"
    failure = None
    try:
        source, prepared = prepare(recipe, archive, output / "prepared", True, commands)
        require(prepared["target_inventory"] == prior["target_inventory"],
                "full assembly differs from source-only targets")
        require(prepared["operations"] == prior["operations"],
                "full assembly operation receipts differ")
        if trace_selected:
            require(json_bytes(prepared[L3_TRACE_EVENTS_FIELD]) ==
                    json_bytes(prior[L3_TRACE_EVENTS_FIELD]),
                    "trace-events full/source-only input facts differ")
        full_before = json.loads(regular_bytes(
            output / "prepared/full-source-inventory.json", 32 * 1024 * 1024))
        record["config_dependency_sources"] = qualify_config_sources(
            source, full_before, configuration_recipe)
        write_json(output / "diagnostics/config-source-contract.json",
                   record["config_dependency_sources"])
        out.mkdir()
        installed = output / "installed"
        installed.mkdir()
        pending.mkdir()
        require(not private_key.exists(), "signing key must be fresh")
        prefix, tool_info = toolchain(recipe, tool_archive, output, commands)
        tool_info["binutils_inventory_role"] = (
            "original extracted archive; actual Kbuild tools are in binutils_toolchain")
        record["toolchain"] = tool_info
        tool_variables, binutils_info = build_binutils(
            recipe, binutils_archive, output, commands, prefix, tool_info)
        record["binutils_toolchain"] = binutils_info
        baseline = regular_bytes(output / "prepared/baseline.config")
        if base_profile in (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE):
            require(parse_config(baseline).get("CONFIG_QCOM_ICC_BWMON") == "m",
                    "BWMON baseline config must explicitly retain m; no configuration rewrite")
        if base_profile == MSM_MODULE_PROFILE:
            baseline_values = parse_config(baseline)
            for name, value in MSM_CONFIG_INVARIANTS.items():
                require(baseline_values.get(name) == value,
                        "MSM baseline invariant; no configuration rewrite: " + name)
        if venus_selected:
            require(parse_config(baseline).get("CONFIG_VIDEO_QCOM_VENUS") == "m",
                    "Venus baseline config must explicitly retain m; no configuration rewrite")
        validation_recipe = (qce_hash_validation_recipe(configuration_recipe, baseline)
                             if base_profile in (QCE_HASH_MODULE_PROFILE, BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE) else recipe)
        if trace_selected:
            configuration_recipe = trace_events_configuration_recipe(venus_core_recipe(recipe), baseline)
            validation_recipe = trace_events_validation_recipe(
                qce_hash_validation_recipe(configuration_recipe, baseline), baseline)
        requested = requested_config(baseline, configuration_recipe)
        if trace_selected:
            requested_path = output / "diagnostics/trace-events-requested.config"
            requested_path.write_bytes(requested)
            requested_identity = identity(requested_path)
        (out / ".config").write_bytes(requested)
        make = ["make", "--no-print-directory", "-C", str(source), "O=" + str(out),
                "ARCH=arm64", "CROSS_COMPILE=" + prefix,
                "HOSTCC=" + tool_info["tools"]["host_gcc"]["path"],
                "KBUILD_MODPOST_WARN=", "KBUILD_MODPOST_NOFINAL=", *tool_variables]
        commands.run([*make, "olddefconfig"], preview_stderr=True)
        configured = regular_bytes(out / ".config")
        write_json(output / "diagnostics/config-delta.json", config_delta(baseline, configured))
        (output / "diagnostics/effective.config").write_bytes(configured)
        guard_values = config_guard_values(baseline, configured)
        record["config_guard_values"] = guard_values
        write_json(output / "diagnostics/config-guard-values.json", guard_values)
        print("ICC_CONFIG_GUARD_VALUES_V1 " +
              json.dumps(guard_values, sort_keys=True, separators=(",", ":")), flush=True)
        if trace_selected:
            preview = trace_events_delta_preview(baseline, configured, validation_recipe)
            write_json(output / "diagnostics/trace-events-config-delta.json", preview)
        record["config_delta"] = qualify_config(baseline, configured, validation_recipe)
        if trace_selected:
            record[L3_TRACE_EVENTS_FIELD] = trace_events_build_inputs(
                baseline, requested, configured, source, configuration_recipe)
            write_json(output / "diagnostics/trace-events-build-inputs.json",
                       {L3_TRACE_EVENTS_FIELD: record[L3_TRACE_EVENTS_FIELD]})
        record["selected_tool_config"] = qualify_selected_tool_config(configured)
        if l3_memory_snapshot:
            record["l3_memory_snapshot"] = l3_memory_snapshot_inputs(
                configured, source, phase="effective")
            write_json(output / "diagnostics/l3-memory-inputs.json",
                       record["l3_memory_snapshot"])
        relr_env = dict(commands.env)
        relr_env.update({"CC": " ".join(binutils_info["cc_argv"]),
                         "LD": binutils_info["selected_tools"]["ld"]["path"],
                         "NM": binutils_info["selected_tools"]["nm"]["path"],
                         "OBJCOPY": binutils_info["selected_tools"]["objcopy"]["path"]})
        relr_commands = Commands(output / "diagnostics/relr-probe", relr_env)
        relr_commands.run([source / "scripts/tools-support-relr.sh"])
        record["relr_probe"] = {"qualified": True,
                                "script": identity(source / "scripts/tools-support-relr.sh"),
                                "environment": {key: relr_env[key]
                                                for key in ("CC", "LD", "NM", "OBJCOPY")},
                                "command": relr_commands.records[-1]}
        release = commands.run([*make, "-s", "kernelrelease"],
                               preview_stderr=True).decode().strip()
        require(release == recipe["config"]["new_release"], "new kernel release")
        record["kernel_release"] = release
        commands.run([*make, "-j" + str(jobs), "Image", "modules"])
        require(regular_bytes(out / ".config") == configured, "config changed at build")
        image_path = out / "arch/arm64/boot/Image"
        image = regular_bytes(image_path)
        require(len(image) > 64 and image[56:60] == b"ARMd", "Image AArch64 header")
        require(digest(image) != recipe["baseline"]["image"]["sha256"],
                "old Image reused")
        require(extract_ikconfig(image) == configured, "new Image/config binding")
        builtin = regular_bytes(out / "modules.builtin")
        osm = [line for line in builtin.decode().splitlines() if line in
               ("drivers/interconnect/qcom/icc-osm-l3.ko",
                "kernel/drivers/interconnect/qcom/icc-osm-l3.ko")]
        require(len(osm) == 1, "OSM_L3 is not present exactly once as built-in")
        record["ufs_phy_builtin"] = qualify_ufs_phy_builtin(configured, builtin)
        if base_profile in (QCE_HASH_MODULE_PROFILE, BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE):
            record["qce_hash_inputs"] = qualify_qce_hash_builtin(
                configured, builtin, recipe, module_profile=base_profile)
            old = parse_config(baseline)
            record["qce_hash_inputs"]["derived_baseline"] = {
                name: {"present": name in old, "value": old.get(name)} for name in
                ("CONFIG_CRYPTO_USER_API", "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN",
                 *QCE_HASH_AF_ALG_VISIBILITY)}
        if base_profile in (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE):
            record["bwmon_inputs"] = qualify_bwmon_inputs(
                baseline, configured, builtin, recipe, module_profile=base_profile)
            record["bwmon_inputs"]["source_dependencies"] = {
                path: record["config_dependency_sources"]["fixed_sources"][path]
                for path in recipe["bwmon_profile"]["dependency_sources"]}
        commands.run([*make, "modules_install", "INSTALL_MOD_PATH=" + str(installed),
                      "INSTALL_MOD_STRIP=1", "DEPMOD=" +
                      tool_info["tools"]["host_depmod"]["path"]])
        cert_path = out / "certs/signing_key.x509"
        cert = regular_bytes(cert_path, 64 * 1024)
        require(len(cert) > 256 and image.count(cert) == 1, "generated certificate/Image")
        require(regular_bytes(out / "certs/x509_certificate_list") == b"",
                "unexpected additional built-in certificates")
        require(private_key.is_file() and not private_key.is_symlink(),
                "new Kbuild signing key not found")
        cert_pem = output / "generated-certificate.pem"
        commands.run(["openssl", "x509", "-inform", "DER", "-in", cert_path,
                      "-out", cert_pem])
        cert_description = commands.run(["openssl", "x509", "-inform", "DER",
                                        "-in", cert_path, "-noout", "-text"]).decode()
        require("Public Key Algorithm: rsaEncryption" in cert_description,
                "generated certificate is not RSA")
        if venus_selected:
            selection, selection_retained = discover_venus_core(
                recipe, output, tool_info, commands.env)
            names = venus_selection_names(recipe, selection)
            if trace_selected:
                trace_events_modules(recipe, names)
            records, closure = qualify_modules(
                recipe, installed, pending, output / "signature-checks", commands, cert_pem,
                module_profile=module_profile, resolved_selection=selection)
        else:
            records, closure = qualify_modules(recipe, installed, pending,
                                               output / "signature-checks", commands, cert_pem,
                                               module_profile=module_profile)
        record["modules"] = records
        record["dependency_closure"] = closure
        if base_profile in (QCE_HASH_MODULE_PROFILE, BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE):
            qcrypto = [row for row in records if row["filename"] == "qcrypto.ko"]
            require(len(qcrypto) == 1 and qcrypto[0]["name"] == "qcrypto",
                    "QCE signed module is not present exactly once")
            record["qce_hash_inputs"]["qcrypto_module"] = {
                key: qcrypto[0][key] for key in
                ("filename", "name", "identity", "depends", "vermagic", "signature")}
        if base_profile in (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE):
            bwmon = [row for row in records if row["filename"] == "icc-bwmon.ko"]
            require(len(bwmon) == 1 and bwmon[0]["name"] == "icc_bwmon",
                    "BWMON signed module is not present exactly once")
            record["bwmon_inputs"]["bwmon_module"] = {
                key: bwmon[0][key] for key in
                ("filename", "name", "identity", "installed_identity", "installed_path",
                 "depends", "vermagic", "signature")}
        if base_profile == MSM_MODULE_PROFILE:
            msm_records = records[:len(module_filenames(recipe, MSM_MODULE_PROFILE))] if venus_selected else records
            record["msm_inputs"] = qualify_msm_inputs(
                baseline, configured, builtin, recipe, msm_records)
        if venus_selected:
            record["venus_core_inputs"] = qualify_venus_core_inputs(
                baseline, configured, builtin, recipe, records, selection, closure,
                record["config_dependency_sources"]["fixed_sources"])
            venus_rebind_receipts(recipe, record, names)
        record["generated_certificate"] = identity(cert_path)
        record["key_policy"] = {"new_default_kbuild_key": True,
                                "public_certificate_in_Image_once": True,
                                "private_key_uploaded": False}
        for name, data in {"Image": image, "config": configured,
                           "signing-certificate.der": cert,
                           "Module.symvers": regular_bytes(out / "Module.symvers"),
                           "modules.builtin": builtin,
                           "modules.order": regular_bytes(out / "modules.order")}.items():
            (pending / name).write_bytes(data)
            (pending / name).chmod(0o644)
        record["public_files"] = inventory(pending)
        # A directory upload is safe only after proving this exact leaf whitelist.
        require(set(record["public_files"]) ==
                {"Image", "config", "signing-certificate.der", "Module.symvers",
                 "modules.builtin", "modules.order"} |
                {"modules/" + name for name in names},
                "public output whitelist mismatch")
        write_json(output / "diagnostics/source-only-preflight.json", prior)
        require(source_identity() == producer, "producer changed during build")
        require(identity(preflight_path) == prior_identity, "source-only receipt changed")
        if l3_memory_snapshot:
            if trace_selected:
                qualified_preflight(preflight_path, producer, l3_memory_snapshot=True,
                                    trace_events=recipe)
            else:
                qualified_preflight(preflight_path, producer, l3_memory_snapshot=True)
            require(json_bytes(l3_memory_snapshot_inputs(configured, source, phase="effective")) ==
                    json_bytes(record["l3_memory_snapshot"]), "L3 memory build inputs changed")
        elif l3_diagnostic:
            qualified_preflight(preflight_path, producer, l3_diagnostic=True)
        else:
            qualified_preflight(preflight_path, producer)
        require(inventory(source) == full_before, "kernel source changed during build")
        require(identity(archive) == prepared["archive"], "kernel archive changed")
        verify_toolchain_retained(tool_info, binutils_info, output,
                                  tool_archive, binutils_archive, commands)
        require(regular_bytes(image_path) == image
                and regular_bytes(out / ".config") == configured
                and regular_bytes(cert_path) == cert, "final build inputs changed")
        for row in records:
            require(identity(installed / "lib/modules" / release / row["installed_path"])
                    == row["installed_identity"], "installed module changed at receipt")
        if venus_selected:
            record["venus_core_inputs"]["final_installed_retention"] = verify_venus_retained(
                output, selection_retained)
            venus_sealed_names(recipe, record)
        if trace_selected:
            require(regular_bytes(out / ".config", 1024 * 1024) == configured and
                    regular_bytes(output / "prepared/baseline.config", 1024 * 1024) == baseline and
                    identity(output / "prepared/baseline.config") == prepared["baseline_config"] and
                    regular_bytes(requested_path, 1024 * 1024) == requested and
                    identity(requested_path) == requested_identity,
                    "trace-events retained effective/baseline/requested config changed")
            require(json_bytes(trace_events_build_inputs(
                        baseline, requested, configured, source, configuration_recipe)) ==
                    json_bytes(record[L3_TRACE_EVENTS_FIELD]),
                    "trace-events final source/config input facts changed")
            trace_events_modules(recipe, venus_sealed_names(recipe, record))
        require(inventory(pending) == record["public_files"], "public output changed")
    except BaseException as exc:
        failure = exc
        record["error"] = type(exc).__name__ + ": " + str(exc)
    finally:
        try:
            if private_key.exists() or private_key.is_symlink():
                private_key.unlink()
            record["private_key_removed"] = not private_key.exists()
            require(record["private_key_removed"], "private key cleanup failed")
        except Exception as exc:
            record["private_key_removed"] = False
            record["cleanup_error"] = type(exc).__name__ + ": " + str(exc)
            if failure is None:
                failure = exc
        record["qualified_bundle"] = failure is None
        write_json(output / "diagnostics/build-receipt.json", record)
    if failure is not None:
        raise failure
    try:
        write_json(pending / "bundle.json", record)
        pending.rename(output / "public")
    except Exception as exc:
        record["qualified_bundle"] = False
        record["error"] = "public artifact sealing failed: " + str(exc)
        write_json(output / "diagnostics/build-receipt.json", record)
        raise
    print(json.dumps({"qualified_bundle": True,
                      "bundle": str(output / "public/bundle.json"),
                      "Image": record["public_files"]["Image"],
                      "signed_modules": len(record["modules"]),
                      **({"module_profile": module_profile} if module_profile is not None else {}),
                      "ufs_phy_builtin": record["ufs_phy_builtin"],
                      **({"qce_hash_inputs": record["qce_hash_inputs"]}
                         if base_profile in (QCE_HASH_MODULE_PROFILE, BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE) else {}),
                      **({"bwmon_inputs": record["bwmon_inputs"]}
                         if base_profile in (BWMON_MODULE_PROFILE, MSM_MODULE_PROFILE) else {}),
                      **({"msm_inputs": record["msm_inputs"]}
                         if base_profile == MSM_MODULE_PROFILE else {}),
                      **({"venus_core_inputs": record["venus_core_inputs"]} if venus_selected else {}),
                      **({"diagnostic_profile": record["diagnostic_profile"]} if l3_diagnostic else {}),
                      **({"l3_memory_snapshot": record["l3_memory_snapshot"]}
                         if l3_memory_snapshot else {}),
                      **({"trace_events_profile": L3_TRACE_EVENTS_PROFILE,
                          L3_TRACE_EVENTS_FIELD: record[L3_TRACE_EVENTS_FIELD]}
                         if trace_selected else {}),
                      "guest_executed": False}))



MSM_ROOT = "kernel/drivers/gpu/drm/msm/msm.ko"
MSM_REPORT = "diagnostics/msm-installed-diagnostic.json"
MSM_FIELDS = ("name", "vermagic", "depends", "sig_id", "sig_hashalgo", "signer", "sig_key")
MSM_LIMITS = {
    "nodes": 64, "depth": 32, "edges": 512, "path_bytes": 512,
    "dep_bytes": 16 * 1024 * 1024, "dep_rows": 32768, "dep_line_bytes": 16384,
    "module_bytes": 64 * 1024 * 1024, "module_read_bytes": 256 * 1024 * 1024,
    "field_bytes": 4096, "node_metadata_bytes": 16384,
    "stderr_bytes": 4096, "commands": 513, "command_seconds": 10,
    "seconds": 240, "report_bytes": 256 * 1024,
}


def msm_deadline(deadline):
    require(time.monotonic() < deadline, "msm.time_limit")


def msm_parent(root, relative):
    """Open every directory component without following symlinks."""
    root = Path(root)
    require(root.is_absolute() and str(root) == os.path.normpath(str(root)),
            "msm.root_path")
    safe_relative(relative)
    require(len(relative.encode()) <= MSM_LIMITS["path_bytes"], "msm.path_limit")
    parts = root.parts[1:] + PurePosixPath(relative).parts
    require(len(parts) <= 64, "msm.path_depth")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
    fd = os.open("/", flags)
    tokens = []
    try:
        for part in parts[:-1]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
            status = os.fstat(fd)
            tokens.append((status.st_dev, status.st_ino, status.st_mode))
        return fd, parts[-1], tuple(tokens)
    except BaseException:
        os.close(fd)
        raise


def msm_read(root, relative, maximum, deadline, charge=None):
    """Return bytes, public identity and a private retention token from one fd."""
    msm_deadline(deadline)
    parent, leaf, directories = msm_parent(root, relative)
    fd = None
    stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns,
                       s.st_ctime_ns, s.st_mode)
    try:
        fd = os.open(leaf, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW, dir_fd=parent)
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= maximum,
                "msm.file_bound")
        chunks, total = [], 0
        while total < before.st_size:
            msm_deadline(deadline)
            chunk = os.read(fd, min(1024 * 1024, before.st_size - total))
            if not chunk:
                break
            if charge is not None:
                charge(len(chunk))
            chunks.append(chunk)
            total += len(chunk)
        after = os.fstat(fd)
        named = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        require(stamp(before) == stamp(after) == stamp(named) and total == before.st_size,
                "msm.file_changed")
        data = b"".join(chunks)
        return data, {"bytes": total, "sha256": digest(data),
                      "mode": format(stat.S_IMODE(before.st_mode), "04o")}, (
                          directories, stamp(before))
    finally:
        if fd is not None:
            os.close(fd)
        os.close(parent)


def msm_private_key_absent(root):
    parent, leaf, _ = msm_parent(root, "out/certs/signing_key.pem")
    try:
        try:
            os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise ContractError("msm.private_key_present")
    finally:
        os.close(parent)


def msm_module_path(value):
    safe_relative(value)
    require(len(value.encode()) <= MSM_LIMITS["path_bytes"]
            and re.fullmatch(r"kernel/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_+-]+\.ko", value),
            "msm.module_path")
    return value


def msm_dep_index(data):
    require(len(data) <= MSM_LIMITS["dep_bytes"] and data.endswith(b"\n"), "msm.dep_bound")
    index, names = {}, {}
    for number, raw in enumerate(io.BytesIO(data), 1):
        require(number <= MSM_LIMITS["dep_rows"] and len(raw) <= MSM_LIMITS["dep_line_bytes"],
                "msm.dep_bound")
        line = raw.decode("utf-8").rstrip("\n")
        require("\r" not in line and line.count(":") == 1, "msm.dep_format")
        path, tail = line.split(":")
        msm_module_path(path)
        require(path not in index, "msm.dep_duplicate")
        dependencies = tail.split()
        require(len(dependencies) == len(set(dependencies)), "msm.dep_duplicate")
        for item in dependencies:
            msm_module_path(item)
        index[path] = dependencies
        name = normalized_module(PurePosixPath(path).name[:-3])
        names.setdefault(name, []).append(path)
    require(MSM_ROOT in index, "msm.root_missing")
    return index, names


def msm_graph_order(graph, *, root=MSM_ROOT):
    visiting, finished, order = set(), set(), []
    def visit(path, depth):
        require(depth <= MSM_LIMITS["depth"], "msm.depth_limit")
        require(path not in visiting, "msm.dependency_cycle")
        if path in finished:
            return
        require(path in graph, "msm.dependency_missing")
        visiting.add(path)
        for dependency in graph[path]:
            visit(dependency, depth + 1)
        visiting.remove(path)
        finished.add(path)
        order.append(path)
    visit(root, 1)
    return order


def msm_command(argv, env, deadline, state, kind, stdout_limit):
    """Only fixed modinfo/OpenSSL calls; drain both pipes within byte/time bounds."""
    msm_deadline(deadline)
    require(state["count"] < MSM_LIMITS["commands"], "msm.command_limit")
    state["count"] += 1
    stop = min(deadline, time.monotonic() + MSM_LIMITS["command_seconds"])
    state["last"] = {"kind": kind, "exit_code": None, "started": False}
    child = subprocess.Popen([str(x) for x in argv], env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    limits = {"stdout": stdout_limit, "stderr": MSM_LIMITS["stderr_bytes"]}
    selector = selectors.DefaultSelector()
    outputs_complete = False
    try:
        for name in buffers:
            pipe = getattr(child, name)
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, selectors.EVENT_READ, name)
        while selector.get_map():
            require(time.monotonic() < stop, "msm.command_timeout")
            for key, _ in selector.select(min(0.1, max(0.0, stop - time.monotonic()))):
                name = key.data
                try:
                    chunk = os.read(key.fileobj.fileno(), 4096)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                require(len(buffers[name]) + len(chunk) <= limits[name], "msm.command_output")
                buffers[name].extend(chunk)
        outputs_complete = True
        child.wait(timeout=max(0.001, stop - time.monotonic()))
        require(time.monotonic() < stop, "msm.command_timeout")
        require(child.returncode == 0, "msm.command_failed")
        return bytes(buffers["stdout"])
    except subprocess.TimeoutExpired:
        raise ContractError("msm.command_timeout") from None
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        selector.close()
        child.stdout.close()
        child.stderr.close()
        state["last"] = {"kind": kind, "exit_code": child.returncode,
                         "started": True, "outputs_complete": outputs_complete,
                         **{name: {"bytes": len(data), "sha256": digest(data)}
                            for name, data in buffers.items()}}


def msm_publish_report(root, report):
    data = json_bytes(report)
    if len(data) > MSM_LIMITS["report_bytes"]:
        report = {"schema": "tb371fc-msm-installed-diagnostic-v1",
                  "diagnostic_complete": False, "error": {"code": "msm.report_limit"},
                  "root": MSM_ROOT, "limits": dict(MSM_LIMITS),
                  "discarded_report": {"bytes": len(data), "sha256": digest(data)},
                  "public_cohort_modified": False, "native_probe_executed": False,
                  "physical_hardware_tested": False}
        data = json_bytes(report)
    require(len(data) <= MSM_LIMITS["report_bytes"], "msm.report_limit")
    parent, leaf, _ = msm_parent(root, MSM_REPORT)
    fd = None
    try:
        fd = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC
                     | os.O_NOFOLLOW, 0o644, dir_fd=parent)
        view = memoryview(data)
        while view:
            count = os.write(fd, view)
            require(count > 0, "msm.report_write")
            view = view[count:]
        os.fsync(fd)
    finally:
        if fd is not None:
            os.close(fd)
        os.close(parent)
    print("ICC_MSM_INSTALLED_DIAGNOSTIC_V1 " + json.dumps({
        "diagnostic_complete": report["diagnostic_complete"],
        "root": MSM_ROOT, "nodes": len(report.get("modules", [])),
        "report": {"bytes": len(data), "sha256": digest(data)},
        "error": report.get("error"), "native_probe_executed": False,
    }, sort_keys=True, separators=(",", ":")), flush=True)
    return 0 if report["diagnostic_complete"] else 1


def verify_venus_retained(output, retained):
    """Re-read the same installed files and modinfo executable before sealing."""
    deadline = time.monotonic() + MSM_LIMITS["seconds"]
    consumed = 0
    for relative, (expected, token, maximum, is_module) in retained["snapshots"].items():
        def charge(count):
            nonlocal consumed
            consumed += count
            require(consumed <= MSM_LIMITS["module_read_bytes"], "venus.module_read_limit")
        _, actual, actual_token = msm_read(
            output, relative, maximum, deadline, charge if is_module else None)
        require((actual, actual_token) == (expected, token), "venus.installed_inputs_changed")
    original, resolved, expected, token = retained["tool"]
    require(original.resolve(strict=True) == resolved, "venus.modinfo_tool_changed")
    _, actual, actual_token = msm_read(
        Path("/"), str(resolved).lstrip("/"), 32 * 1024 * 1024, deadline)
    require((actual, actual_token) == (expected, token) and os.access(resolved, os.X_OK),
            "venus.modinfo_tool_changed")
    msm_deadline(deadline)
    return {"files": len(retained["snapshots"]), "module_bytes_read": consumed,
            "installed_inputs_retained": True, "modinfo_executable_retained": True}


def discover_venus_core(recipe, output, tool_info, environment):
    """Discover one exact root before the shared signing gate; no firmware input."""
    output = Path(output)
    require(output.is_absolute(), "venus.output_path")
    base = module_filenames(recipe, MSM_MODULE_PROFILE)
    release = recipe["config"]["new_release"]
    installed = "installed/lib/modules/" + release + "/"
    deadline = time.monotonic() + MSM_LIMITS["seconds"]
    snapshots, nodes = {}, {}
    graphs = {"modinfo": {}, "depmod": {}}
    commands = {"count": 0}
    consumed = 0

    def read(relative, maximum, module=False):
        nonlocal consumed
        def charge(count):
            nonlocal consumed
            consumed += count
            require(consumed <= MSM_LIMITS["module_read_bytes"], "venus.module_read_limit")
        data, ident, token = msm_read(
            output, relative, maximum, deadline, charge if module else None)
        require(relative not in snapshots, "venus.duplicate_read")
        snapshots[relative] = (ident, token, maximum, module)
        return data, ident

    dep_data, dep_identity = read(installed + "modules.dep", MSM_LIMITS["dep_bytes"])
    index, name_index = msm_dep_index(dep_data)
    require(VENUS_ROOT in index, "venus.root_missing")
    base_paths = []
    for filename in base:
        candidates = name_index.get(normalized_module(filename[:-3]), [])
        require(len(candidates) == 1 and PurePosixPath(candidates[0]).name == filename,
                "venus.base_module_ambiguous_or_missing")
        base_paths.append(candidates[0])
    require(base_paths[base.index("msm.ko")] == MSM_ROOT, "venus.msm_root_changed")
    prior = tool_info["tools"]["host_modinfo"]
    original = Path(prior["path"])
    require(original.is_absolute(), "venus.modinfo_tool_path")
    resolved = original.resolve(strict=True)
    _, tool_identity, tool_token = msm_read(
        Path("/"), str(resolved).lstrip("/"), 32 * 1024 * 1024, deadline)
    require(tool_identity == {key: prior[key] for key in ("bytes", "sha256", "mode")} and
            os.access(resolved, os.X_OK), "venus.modinfo_tool_identity")
    retained = {"snapshots": snapshots, "tool": (original, resolved, tool_identity, tool_token)}
    private_directory = None
    with tempfile.TemporaryDirectory(prefix="icc-venus-discovery-", dir=output) as private:
        private = Path(private)
        private_directory = private

        def node(path):
            if path in nodes:
                return
            msm_deadline(deadline)
            require(len(nodes) < MSM_LIMITS["nodes"], "venus.node_limit")
            require(path in index, "venus.dependency_missing")
            filename = PurePosixPath(msm_module_path(path)).name
            require(name_index.get(normalized_module(filename[:-3])) == [path],
                    "venus.module_name_ambiguous")
            try:
                data, ident = read(installed + path, MSM_LIMITS["module_bytes"], module=True)
            except FileNotFoundError:
                raise ContractError("venus.root_missing" if path == VENUS_ROOT
                                    else "venus.dependency_missing") from None
            # Only data inspection occurs here. The common gate below verifies CMS and ABI.
            with tempfile.TemporaryDirectory(prefix="node-", dir=private) as directory:
                copied = Path(directory) / filename
                copied.write_bytes(data)
                copied.chmod(0o600)
                info, fields = {}, {}
                for field in ("name", "depends"):
                    raw = msm_command([original, "-F", field, copied], environment,
                                      deadline, commands, "modinfo-" + field,
                                      MSM_LIMITS["field_bytes"])
                    fields[field] = {"bytes": len(raw), "sha256": digest(raw)}
                    value = raw.decode("utf-8").strip()
                    require(all(32 <= ord(char) < 127 for char in value), "venus.metadata_format")
                    info[field] = value
                require(regular_bytes(copied, MSM_LIMITS["module_bytes"]) == data,
                        "venus.discovery_copy_changed")
            require(info["name"] == normalized_module(filename[:-3]), "venus.module_name")
            depends = info["depends"].split(",") if info["depends"] else []
            require(all(re.fullmatch(r"[A-Za-z0-9_+-]{1,128}", name) for name in depends) and
                    len(set(map(normalized_module, depends))) == len(depends),
                    "venus.dependency_duplicate_or_invalid")
            actual_paths = []
            for name in depends:
                candidates = name_index.get(normalized_module(name), [])
                require(len(candidates) == 1, "venus.dependency_name_ambiguous_or_missing")
                actual_paths.append(candidates[0])
            require(sum(len(edges) for graph in graphs.values() for edges in graph.values()) +
                    len(actual_paths) + len(index[path]) <= MSM_LIMITS["edges"],
                    "venus.edge_limit")
            nodes[path] = {"identity": ident, "name": info["name"],
                           "depends": depends, "metadata_fields": fields}
            graphs["modinfo"][path] = actual_paths
            graphs["depmod"][path] = index[path]

        # Only this root expands the selected inventory. Base28 is not a general auto-closure mode.
        queue = [VENUS_ROOT]
        while queue:
            path = queue.pop(0)
            if path in nodes:
                continue
            node(path)
            queue.extend(graphs["modinfo"][path])
            queue.extend(graphs["depmod"][path])
        info_root = msm_graph_order(graphs["modinfo"], root=VENUS_ROOT)
        dep_root = msm_graph_order(graphs["depmod"], root=VENUS_ROOT)
        require(set(info_root) == set(dep_root), "venus.root_closure_mismatch")
        selected_paths = base_paths + sorted(set(info_root) - set(base_paths))
        require(len(selected_paths) <= MSM_LIMITS["nodes"], "venus.node_limit")
        for path in base_paths:
            node(path)
        for graph in graphs.values():
            require(set(graph) == set(selected_paths) and
                    all(set(edges) <= set(selected_paths) for edges in graph.values()),
                    "venus.base_dependency_outside_selected")
        union = {path: sorted(set(graphs["modinfo"][path]) | set(graphs["depmod"][path]))
                 for path in selected_paths}
        order = venus_graph_order(union, selected_paths)
        msm_deadline(deadline)
    require(private_directory is not None and not os.path.lexists(private_directory),
            "venus.temporary_cleanup")
    verify_venus_retained(output, retained)
    selection = {
        "schema": "tb371fc-venus-core-module-selection-v1",
        "module_profile": VENUS_MODULE_PROFILE, "base_module_profile": MSM_MODULE_PROFILE,
        "base_modules": base, "requested_root": VENUS_ROOT,
        "resolved_module_count": len(selected_paths),
        "resolved_modules": [PurePosixPath(path).name for path in selected_paths],
        "selected_paths": selected_paths, "installed_dep_rows": len(index),
        "modules_dep": dep_identity, "modinfo_tool": tool_identity,
        "discovery_modules": nodes, "modinfo_graph": graphs["modinfo"], "depmod_graph": graphs["depmod"],
        "root_modinfo_reachable": sorted(info_root), "root_depmod_reachable": sorted(dep_root),
        "load_order": order, "load_order_scope": "all selected modules; union of modinfo and modules.dep",
        "direct_edges_required_equal": False, "metadata_command_count": commands["count"],
        "module_read_bytes": consumed, "discovery_inputs_retained": True,
    }
    venus_selection_names(recipe, selection)
    return selection, retained


def inspect_msm_installed(output):
    """Inspect one existing installation, without changing its sealed bundle."""
    output = Path(output)
    deadline = time.monotonic() + MSM_LIMITS["seconds"]
    report = {"schema": "tb371fc-msm-installed-diagnostic-v1",
              "diagnostic_complete": False, "root": MSM_ROOT, "limits": dict(MSM_LIMITS),
              "modules": [], "modinfo_graph": {}, "depmod_graph": {},
              "public_cohort_modified": False, "native_probe_executed": False,
              "physical_hardware_tested": False}
    snapshots, tool_snapshots = {}, {}
    commands = {"count": 0}
    module_read_bytes = 0
    stage, current = "admission", None
    private_directory = None

    def read(relative, maximum, module=False):
        nonlocal module_read_bytes
        def charge(count):
            nonlocal module_read_bytes
            module_read_bytes += count
            require(module_read_bytes <= MSM_LIMITS["module_read_bytes"], "msm.module_read_limit")
        remaining = MSM_LIMITS["module_read_bytes"] - module_read_bytes
        require(not module or remaining > 0, "msm.module_read_limit")
        data, ident, token = msm_read(output, relative,
                                     min(maximum, remaining) if module else maximum,
                                     deadline, charge if module else None)
        if relative in snapshots:
            require(snapshots[relative] == (ident, token, maximum, module), "msm.retention")
        else:
            snapshots[relative] = (ident, token, maximum, module)
        return data, ident

    try:
        producer = source_identity()
        require(not producer["tracked_status"], "msm.source_changed")
        recipe = load_recipe()
        encoded, bundle_identity = read("public/bundle.json", 1024 * 1024)
        receipt, receipt_identity = read("diagnostics/build-receipt.json", 1024 * 1024)
        require(encoded == receipt, "msm.receipt_mismatch")
        record = json.loads(encoded)
        require(record["schema"] == "tb371fc-icc-kernel-bundle-v1"
                and record["qualified_bundle"] is True and record["private_key_removed"] is True
                and record["producer"] == producer
                and record["key_policy"] == {"new_default_kbuild_key": True,
                    "public_certificate_in_Image_once": True, "private_key_uploaded": False},
                "msm.build_binding")
        release = record["kernel_release"]
        require(release == recipe["config"]["new_release"], "msm.release")
        names = (venus_sealed_names(recipe, record)
                 if record.get("module_profile") == VENUS_MODULE_PROFILE else
                 module_filenames(recipe, record.get("module_profile")))
        require([row["filename"] for row in record["modules"]] == names, "msm.cohort")
        public = record["public_files"]
        require(set(public) == {"Image", "config", "signing-certificate.der", "Module.symvers",
                                "modules.builtin", "modules.order"} |
                {"modules/" + name for name in names}, "msm.public_whitelist")
        report["binding"] = {"producer_commit": producer["commit"],
                             "producer_tree": producer["tree"], "bundle": bundle_identity,
                             "build_receipt": receipt_identity, "kernel_release": release,
                             "module_profile": record.get("module_profile"),
                             "public_module_count": len(names)}
        bound_public = {}
        for name, maximum in (("signing-certificate.der", 65536), ("config", 1024 * 1024),
                              ("Image", 512 * 1024 * 1024)):
            data, ident = read("public/" + name, maximum)
            require(ident == public[name], "msm.public_identity")
            report["binding"][name] = ident
            if name != "Image":
                bound_public[name] = data
            else:
                require(data.count(bound_public["signing-certificate.der"]) == 1,
                        "msm.certificate_image")
        certificate, original_cert = read("out/certs/signing_key.x509", 65536)
        require(original_cert == record["generated_certificate"]
                and certificate == bound_public["signing-certificate.der"], "msm.certificate")
        msm_private_key_absent(output)
        config = parse_config(bound_public["config"])
        report["configuration"] = {key: {"present": key in config, "value": config.get(key)}
            for key in ("CONFIG_DRM", "CONFIG_DRM_MSM", "CONFIG_DRM_MSM_MDSS", "CONFIG_DRM_MSM_DPU")}
        installed = "installed/lib/modules/" + release + "/"
        dep_data, dep_identity = read(installed + "modules.dep", MSM_LIMITS["dep_bytes"])
        require(dep_identity == record["dependency_closure"]["modules_dep"], "msm.dep_identity")
        report["modules_dep"] = dep_identity
        index, name_index = msm_dep_index(dep_data)
        report["installed_dep_rows"] = len(index)
        stage = "tool_binding"
        tools = {}
        report["tools"] = {}
        for name in ("modinfo", "openssl"):
            prior = record["toolchain"]["tools"]["host_" + name]
            original = Path(prior["path"])
            resolved = original.resolve(strict=True)
            data, ident, token = msm_read(Path("/"), str(resolved).lstrip("/"),
                                         32 * 1024 * 1024, deadline)
            require(ident == {key: prior[key] for key in ("bytes", "sha256", "mode")},
                    "msm.tool_identity")
            require(os.access(resolved, os.X_OK), "msm.tool_not_executable")
            tools[name] = original
            tool_snapshots[name] = (original, resolved, ident, token)
            report["tools"][name] = ident
        environment = clean_environment(recipe)
        stage = "module_closure"
        with tempfile.TemporaryDirectory(prefix="icc-msm-private-", dir=output) as private:
            private = Path(private)
            private_directory = private
            cert_der, cert_pem = private / "certificate.der", private / "certificate.pem"
            cert_der.write_bytes(certificate)
            msm_command([tools["openssl"], "x509", "-inform", "DER", "-in", cert_der,
                         "-out", cert_pem], environment, deadline, commands, "certificate-pem", 0)
            queue, visited = [MSM_ROOT], set()
            public_rows = {row["installed_path"]: row for row in record["modules"]}
            while queue:
                msm_deadline(deadline)
                current = queue.pop(0)
                if current in visited:
                    continue
                require(len(visited) < MSM_LIMITS["nodes"], "msm.node_limit")
                require(current in index, "msm.dependency_missing")
                visited.add(current)
                try:
                    data, ident = read(installed + current, MSM_LIMITS["module_bytes"], module=True)
                except FileNotFoundError:
                    raise ContractError("msm.root_missing" if current == MSM_ROOT
                                        else "msm.dependency_missing") from None
                payload, signature = module_signature(data)
                require_arm64_module(payload)
                filename = PurePosixPath(current).name
                with tempfile.TemporaryDirectory(prefix="node-", dir=private) as node:
                    node = Path(node)
                    module, unsigned, signed = node / filename, node / "payload", node / "signature.der"
                    module.write_bytes(data)
                    unsigned.write_bytes(payload)
                    signed.write_bytes(signature)
                    info, info_identities, info_bytes = {}, {}, 0
                    for field in MSM_FIELDS:
                        value = msm_command([tools["modinfo"], "-F", field, module], environment,
                                            deadline, commands, "modinfo-" + field,
                                            MSM_LIMITS["field_bytes"])
                        info_bytes += len(value)
                        require(info_bytes <= MSM_LIMITS["node_metadata_bytes"], "msm.metadata_limit")
                        info_identities[field] = {"bytes": len(value), "sha256": digest(value)}
                        info[field] = value.decode("utf-8").strip()
                        require(all(ord(char) >= 32 for char in info[field]), "msm.metadata_format")
                    require(info["name"] == normalized_module(filename[:-3]), "msm.module_name")
                    require(info["vermagic"] == release + " SMP preempt mod_unload aarch64",
                            "msm.vermagic")
                    require(info["sig_id"] == "PKCS#7" and info["sig_hashalgo"] == "sha512"
                            and info["signer"] and info["sig_key"], "msm.signature_metadata")
                    depends = info["depends"].split(",") if info["depends"] else []
                    require(len(depends) == len(set(depends)), "msm.dependency_duplicate")
                    actual_paths = []
                    for name in depends:
                        require(re.fullmatch(r"[A-Za-z0-9_+-]{1,128}", name), "msm.dependency_name")
                        candidates = name_index.get(normalized_module(name), [])
                        require(len(candidates) == 1, "msm.dependency_name_ambiguous_or_missing")
                        actual_paths.append(candidates[0])
                    require(len(actual_paths) == len(set(actual_paths)), "msm.dependency_duplicate")
                    msm_command([tools["openssl"], "cms", "-verify", "-binary", "-inform", "DER",
                                 "-in", signed, "-content", unsigned, "-certfile", cert_pem,
                                 "-nointern", "-noverify", "-out", "/dev/null"],
                                environment, deadline, commands, "cms-verify", 0)
                if current in public_rows:
                    require(ident == public_rows[current]["installed_identity"],
                            "msm.selected_module_changed")
                require(sum(map(len, report["modinfo_graph"].values())) +
                        sum(map(len, report["depmod_graph"].values())) +
                        len(actual_paths) + len(index[current]) <= MSM_LIMITS["edges"],
                        "msm.edge_limit")
                report["modinfo_graph"][current] = actual_paths
                report["depmod_graph"][current] = index[current]
                report["modules"].append({
                    "filename": filename, "name": info["name"], "installed_path": current,
                    "identity": ident, "depends": depends, "vermagic": info["vermagic"],
                    "metadata_fields": info_identities,
                    "signature": {"sig_id": info["sig_id"], "hash": info["sig_hashalgo"],
                        "signer": info["signer"], "key_id": info["sig_key"],
                        "detached_bytes": len(signature), "detached_sha256": digest(signature),
                        "verified_with_exact_generated_certificate": True},
                    "already_in_public_cohort": current in public_rows})
                queue.extend(index[current])
                queue.extend(actual_paths)
            info_order = msm_graph_order(report["modinfo_graph"])
            dep_order = msm_graph_order(report["depmod_graph"])
            require(set(info_order) == set(dep_order), "msm.closure_set_mismatch")
            check_dependency_closure(report["modules"], dep_data.decode("utf-8"))
            report["modinfo_reachable"] = sorted(info_order)
            report["depmod_reachable"] = sorted(dep_order)
            report["load_order"] = info_order
            report["closure_sets_equal"] = True
            report["direct_edges_required_equal"] = False
            stage, current = "retention", None
            for relative, (_, _, maximum, is_module) in list(snapshots.items()):
                read(relative, maximum, module=is_module)
            for name, (original, resolved, ident, token) in tool_snapshots.items():
                require(original.resolve(strict=True) == resolved, "msm.tool_changed")
                _, actual, actual_token = msm_read(
                    Path("/"), str(resolved).lstrip("/"), 32 * 1024 * 1024, deadline)
                require((actual, actual_token) == (ident, token), "msm.tool_changed")
            require(source_identity() == producer, "msm.source_changed")
            msm_private_key_absent(output)
            msm_deadline(deadline)
        msm_deadline(deadline)
        report["diagnostic_complete"] = True
    except (ContractError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        message = str(error)
        code = message if re.fullmatch(r"msm\.[a-z_]+", message) else "msm.validation_failed"
        report["error"] = {"stage": stage, "code": code, "type": type(error).__name__,
                           "module": current}
    report["temporary_materials_removed"] = (
        private_directory is None or not os.path.lexists(private_directory))
    if not report["temporary_materials_removed"]:
        report["diagnostic_complete"] = False
        report.setdefault("error", {"stage": "cleanup", "code": "msm.temporary_cleanup"})
    report["module_read_bytes"] = module_read_bytes
    report["command_count"] = commands["count"]
    if "error" in report and "last" in commands:
        report["last_command"] = commands["last"]
    return msm_publish_report(output, report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("source-check", "build"):
        command = sub.add_parser(name)
        command.add_argument("--kernel-archive", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
        diagnostics = command.add_mutually_exclusive_group()
        diagnostics.add_argument("--l3-icc-diagnostic", action="store_true",
                                 help="Select the original finite printk L3 observation (43 to 44)")
        diagnostics.add_argument("--l3-icc-memory-snapshot", action="store_true",
                                 help="Select bounded L3 memory capture and readonly debugfs snapshot (43 to 44)")
        command.add_argument("--l3-icc-trace-events", action="store_true",
                             help="Build the fixed events-only N32 cohort; requires memory snapshot and Venus")
        if name == "build":
            command.add_argument("--toolchain-archive", type=Path, required=True)
            command.add_argument("--binutils-archive", type=Path, required=True)
            command.add_argument("--source-check-receipt", type=Path, required=True)
            command.add_argument("--jobs", type=int, default=2)
            profiles = command.add_mutually_exclusive_group()
            profiles.add_argument("--usb-modules", action="store_true",
                                 help="Select the fixed USB21 module profile; default is the historical 15")
            profiles.add_argument("--qce-hash-modules", action="store_true",
                                  help="Select USB21 plus signed qcrypto, hash-only QCE and built-in AF_ALG")
            profiles.add_argument("--qce-hash-bwmon-modules", action="store_true",
                                  help="Select hash22 plus signed icc-bwmon; retain its existing modular config")
            profiles.add_argument("--qce-hash-bwmon-msm-modules", action="store_true",
                                  help="Select BWMON23 plus five signed MSM dependency modules; retain config")
            profiles.add_argument("--venus-core-modules", action="store_true",
                                  help="Select MSM28 plus the installed Venus-core closure; requires memory snapshot")
    inspect = sub.add_parser("inspect-msm-installed", help="Inspect only the existing signed msm closure")
    inspect.add_argument("--build-output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.mode == "inspect-msm-installed":
        return inspect_msm_installed(args.build_output)
    recipe = load_recipe()
    if args.l3_icc_diagnostic:
        recipe = l3_diagnostic_recipe(recipe)
    elif args.l3_icc_memory_snapshot:
        recipe = l3_diagnostic_recipe(recipe, memory_snapshot=True)
    if args.l3_icc_trace_events:
        require(args.l3_icc_memory_snapshot and
                (args.mode == "source-check" or args.venus_core_modules),
                "--l3-icc-trace-events requires memory snapshot and the Venus-core build")
        recipe = trace_events_recipe(recipe)
    archive = args.kernel_archive.resolve(strict=True)
    output = args.output.resolve()
    require(not output.exists(), "output must be new; preserve prior failures")
    if args.mode == "source-check":
        source_check(recipe, archive, output)
    else:
        build(recipe, archive, args.toolchain_archive.resolve(strict=True),
              args.binutils_archive.resolve(strict=True),
              args.source_check_receipt.resolve(strict=True), output, args.jobs,
              module_profile=(VENUS_MODULE_PROFILE if args.venus_core_modules else
                              MSM_MODULE_PROFILE if args.qce_hash_bwmon_msm_modules else
                              BWMON_MODULE_PROFILE if args.qce_hash_bwmon_modules else
                              QCE_HASH_MODULE_PROFILE if args.qce_hash_modules else
                              USB_MODULE_PROFILE if args.usb_modules else None))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ContractError, OSError, ValueError, lzma.LZMAError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        raise SystemExit(1)
