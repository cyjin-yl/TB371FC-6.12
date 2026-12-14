#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent fixed-input Venus firmware admission and newc construction.

The consumer calls this utility only through its explicit firmware-input opt-in;
the standalone archive API still uses None for off. Caller/runtime qualification
is separate from this module's fixed byte-admission and construction receipts.
Only the public recorded eleven-file identity set is accepted by the public API;
the private transport primitives also support explicitly synthetic host tests.
No firmware parser, device access, authentication, execution or download exists.
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import posixpath
import stat

import mm8013_ktz_consumer as consumer

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TARGET_DIRECTORY = "lib/firmware/qcom/sm8250/lenovo/tb371fc"
MAX_INPUT_BYTES = 937888
MAX_REPORT_BYTES = 128 * 1024
# These sizes/digests are historical public declarations, not current possession.
# The fourth field is a new archive destination basename; no bytes are converted.
_FILES = (
    ("venus.mdt", 8220, "67f1f37279b7be7c336b9b813cbd936ff00d2ffab210cd8e1aab1531bb748155", "venus.mbn"),
    ("venus.b02", 300, "da84bbff77270766a2f6d61bc6b42902fb59a942b950117a5b5c106ccbacbb49", "venus.b02"),
    ("venus.b03", 20, "5c810efcddb8df1e523c99097d5609a278f722e56b7ce575e5ba1f04726e22f4", "venus.b03"),
    ("venus.b04", 20, "03350ef9fd20590d448d92ea0c53456f2b8a797e0e910426b8c0d75df46ab218", "venus.b04"),
    ("venus.b05", 20, "7a1b9d5dff73c70276f9b18b6440f9a8d674b446ece36dc3f44dead3da04e5a8", "venus.b05"),
    ("venus.b06", 20, "c047e67c4b16a8630345deae029a22c3b245c35df5485e7e172b23a2380a6bd9", "venus.b06"),
    ("venus.b07", 24, "1881c2584c0e18865c5f1575905251e46795a98a1cbacb78a5ad4b8448cdfbbc", "venus.b07"),
    ("venus.b08", 16, "17b5bbea81099abafc9cf970586f97ee4d198e01dd80a7d63ef129f6407cc808", "venus.b08"),
    ("venus.b09", 887728, "d049c579fe219e1bbed41f34be7ef1b4635bac952d4af29e380c2cbb9d2e4f77", "venus.b09"),
    ("venus.b10", 41488, "10a6fec4d1c7c7d61ae71358e5986151d3348d174fe9ab9c36627df0762abe8e", "venus.b10"),
    ("venus.b19", 32, "43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424", "venus.b19"),
)
_SOURCE_IDENTITIES = (
    ("docs/research/2026-11-23/evidence/stock-firmware-bundle.json",
     97084, "94661a62898cd1cc7ef75bf90d713371b0bc5bb7372215c13dc7d5d34ce27c2b"),
    ("docs/research/2026-11-23/evidence/stock-firmware-staging.json",
     222527, "844149c7127d24be684da5e8789755badb210fbef142e1bb5ba001894f1bdb14"),
    ("mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts",
     9437, "0fb3e767e6a2abd078d4cbc671c0a32a41f6e145d139c297ecbc0ad9962ee7dc"),
    ("scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py",
     587204, "69d6d8e417e6b4167d5af03cb50b7752fbfff05454603b17b33a52f5d68aabc2"),
)
_FALSE = (
    "native_runtime_wired", "guest_started", "firmware_executed",
    "firmware_format_revalidated", "metadata_authenticated", "pas9_qualified",
    "hfi_initialization_qualified", "native_probe_qualified", "icc_sync_qualified",
    "live_seq0_associated", "physical_hardware_tested",
)
_STAT_FIELDS = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size",
                "st_mtime_ns", "st_ctime_ns")
_NAMES = tuple(row[0] for row in _FILES)


def native_venus_firmware_contract():
    """Return fixed declarations and policy; this function reads no inputs."""
    return {
        "schema": "tb371fc-native-venus-firmware-contract-v2",
        "metadata_source_commit": "52ace76cf705c8ecf2e24ef39c5a77c2ec8c56a1",
        "metadata_source_paths": [name for name, _, _ in _SOURCE_IDENTITIES[:3]],
        "consumer_source_identity": {"path": _SOURCE_IDENTITIES[3][0],
                                     "bytes": _SOURCE_IDENTITIES[3][1],
                                     "sha256": _SOURCE_IDENTITIES[3][2]},
        "loaded_runtime_sources_authenticated_by": "the external fixed checkout and source inventory",
        "source_captured_venus_files": 13, "selected_loader_files": 11,
        "total_bytes": MAX_INPUT_BYTES, "target_directory": TARGET_DIRECTORY,
        "files": [{"source_basename": name, "bytes": size, "sha256": digest,
                   "archive_path": TARGET_DIRECTORY + "/" + target}
                  for name, size, digest, target in _FILES],
        "public_source_records": {name: {"bytes": size, "sha256": digest}
                                  for name, size, digest in _SOURCE_IDENTITIES},
        "newc_file_mode_policy": "100644", "newc_directory_mode_policy": "040755",
        "stock_unix_modes_observed": False, "input_bytes_observed": False,
        **dict.fromkeys(_FALSE, False),
    }


def _stat_value(value):
    return {name: getattr(value, name) for name in _STAT_FIELDS}


def _input_path(path):
    consumer.require(isinstance(path, Path), "firmware input requires an explicit Path")
    path = path.absolute()  # Lexical only: never resolve a supplied symlink.
    encoded = os.fsencode(path)
    consumer.require(len(encoded) <= 4096 and b"\0" not in encoded and
                     ".." not in path.parts and 1 < len(path.parts) <= 65,
                     "firmware input directory path is outside its bound")
    return path


def _open_directory(path):
    """Walk every supplied component with O_NOFOLLOW, not only the final one."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = None
    try:
        fd = os.open("/", flags)
        for component in path.parts[1:]:
            next_fd = os.open(component, flags, dir_fd=fd)
            previous, fd = fd, None
            try:
                os.close(previous)
            except OSError:
                os.close(next_fd)
                raise
            fd = next_fd
        result, fd = fd, None
        return result
    finally:
        if fd is not None:
            os.close(fd)


def _directory_names(fd, wanted):
    names = set()
    with os.scandir(fd) as entries:
        for entry in entries:
            consumer.require(entry.name in wanted and entry.name not in names,
                             "firmware directory contains an unexpected entry")
            names.add(entry.name)
            consumer.require(len(names) <= 11, "firmware directory entry budget exceeded")
    consumer.require(names == wanted, "firmware directory is missing a selected file")


def _read_leaf(directory_fd, name, size, digest):
    """One no-follow regular-file read; names and identities come from policy."""
    named = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    consumer.require(stat.S_ISREG(named.st_mode) and named.st_nlink == 1,
                     "firmware input must be a regular file with exactly one link")
    consumer.require(named.st_size == size, "firmware input size differs")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                 dir_fd=directory_fd)
    try:
        with os.fdopen(fd, "rb") as stream:
            fd = None
            opened = os.fstat(stream.fileno())
            consumer.require(_stat_value(named) == _stat_value(opened),
                             "firmware input changed before its descriptor opened")
            raw = stream.read(size + 1)
            after = os.fstat(stream.fileno())
            consumer.require(_stat_value(opened) == _stat_value(after),
                             "firmware input changed during its descriptor read")
    finally:
        if fd is not None:
            os.close(fd)
    current = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    consumer.require(_stat_value(current) == _stat_value(named) and
                     len(raw) == size and consumer.sha(raw) == digest,
                     "firmware input identity or named inode differs")
    return raw, {"identity": {"bytes": size, "sha256": digest}, "stat": _stat_value(current)}


def _read_directory(path, policy):
    """Bounded I/O primitive. Only the public caller selects the fixed policy.

    Synthetic tests call this private primitive with their own visibly authored
    identities. There is no public identity override, file-table option or CLI.
    """
    consumer.require(type(policy) is tuple and len(policy) == 11 and
                     tuple(row[0] for row in policy) == _NAMES and
                     all(type(size) is int and 0 < size <= MAX_INPUT_BYTES and
                         type(digest) is str and len(digest) == 64 and
                         all(c in "0123456789abcdef" for c in digest)
                         for _, size, digest, _ in policy) and
                     sum(row[1] for row in policy) <= MAX_INPUT_BYTES,
                     "firmware transport policy is malformed")
    path = _input_path(path)
    fd = None
    try:
        fd = _open_directory(path)
        before = os.fstat(fd)
        consumer.require(stat.S_ISDIR(before.st_mode), "firmware input root is not a directory")
        _directory_names(fd, set(_NAMES))
        payloads, files, inodes = {}, {}, set()
        for name, size, digest, _ in policy:
            raw, captured = _read_leaf(fd, name, size, digest)
            inode = (captured["stat"]["st_dev"], captured["stat"]["st_ino"])
            consumer.require(inode not in inodes, "firmware inputs share an inode")
            inodes.add(inode)
            payloads[name], files[name] = raw, captured
        _directory_names(fd, set(_NAMES))
        after = os.fstat(fd)
        consumer.require(_stat_value(before) == _stat_value(after),
                         "firmware input directory changed during capture")
        return payloads, {
            "directory_path_identity": {"bytes": len(os.fsencode(path)),
                                        "sha256": consumer.sha(os.fsencode(path))},
            "directory_stat": _stat_value(after), "files": files,
        }
    except OSError as exc:
        raise ValueError("firmware input filesystem operation failed; errno=" +
                         str(exc.errno)) from None
    finally:
        if fd is not None:
            os.close(fd)


def _verify_directory(path, policy, payloads, capture):
    """Reobserve named bytes/inodes and exact inventory; never replace originals."""
    current, observed = _read_directory(path, policy)
    consumer.require(current == payloads and consumer.same_json(observed, capture),
                     "firmware input final named retention differs")


def _capture_sources():
    return {name: consumer.native_qbw_snapshot(
                REPO / name, {"bytes": size, "sha256": digest})
            for name, size, digest in _SOURCE_IDENTITIES}


def _verify_sources(capture):
    consumer.require(consumer.same_json(_capture_sources(), capture),
                     "firmware public source final retention differs")


@contextlib.contextmanager
def _retained_inputs(directory, policy):
    """Private lifetime primitive; synthetic tests do not select public identities."""
    sources, payloads, capture, primary = None, None, None, None
    try:
        sources = _capture_sources()
        payloads, capture = _read_directory(directory, policy)
        yield payloads, capture, sources
    except BaseException as exc:
        primary = exc
        raise
    finally:
        failures = []
        if capture is not None:
            try:
                _verify_directory(directory, policy, payloads, capture)
            except (OSError, ValueError):
                failures.append("firmware input final retention failed")
        if sources is not None:
            try:
                _verify_sources(sources)
            except (OSError, ValueError):
                failures.append("firmware public source final retention failed")
        if failures:
            message = "; ".join(failures)
            if primary is None:
                raise ValueError(message)
            primary.add_note(message)


def _fixed_inputs(directory):
    """No caller-supplied identity table reaches the public archive interface."""
    return _retained_inputs(directory, _FILES)


def _append_firmware_payloads(base, payloads):
    """Pure byte transport, not admission: synthetic tests exercise this layer."""
    consumer.require(type(base) is bytes and len(base) <= consumer.CPUFREQ_BUNDLE_MAX_BYTES,
                     "firmware base archive exceeds the existing consumer bound")
    consumer.require(type(payloads) is dict and set(payloads) == set(_NAMES) and
                     all(type(raw) is bytes and 0 < len(raw) <= MAX_INPUT_BYTES
                         for raw in payloads.values()) and
                     sum(map(len, payloads.values())) <= MAX_INPUT_BYTES,
                     "firmware transport payload set or byte budget differs")
    entries = consumer.parse_newc(base)
    parts = TARGET_DIRECTORY.split("/")
    ancestors = ["/".join(parts[:count]) for count in range(1, len(parts) + 1)]
    destinations = {TARGET_DIRECTORY + "/" + row[3] for row in _FILES}
    reserved = set(ancestors) | destinations
    by_name = {}
    for name, fields, data in entries:
        normalized = posixpath.normpath(name)
        consumer.require(not (normalized in reserved and name != normalized),
                         "firmware archive contains an aliased destination or ancestor")
        consumer.require(not any(normalized == target or normalized.startswith(target + "/")
                                 for target in destinations),
                         "firmware archive destination or descendant is already occupied")
        if name in ancestors:
            consumer.require(stat.S_ISDIR(fields[1]) and fields[6] == 0 and not data,
                             "firmware archive ancestor is not an empty directory entry")
        by_name[name] = (fields, data)
    added_directories = [name for name in ancestors if name not in by_name]
    additions = [(name, b"", 0o040755) for name in added_directories]
    additions.extend((TARGET_DIRECTORY + "/" + target, payloads[name], 0o100644)
                     for name, _, _, target in _FILES)
    output = consumer.append_native_payload_entries(entries, additions)
    consumer.require(len(output) <= consumer.CPUFREQ_BUNDLE_MAX_BYTES,
                     "firmware archive exceeds the existing consumer bound")
    # Existing consumer append checks every old tuple, including unknown firmware.
    # The complete byte comparison below is the checker; this is not a subset gate.
    return output, added_directories


def _check_expected_archive(actual, base, payloads):
    expected, directories = _append_firmware_payloads(base, payloads)
    consumer.require(type(actual) is bytes and actual == expected,
                     "firmware archive differs from complete expected reconstruction")
    return expected, directories


def _receipt(base, archive, directories, record, plan, manifest_sha, capture, sources):
    result = {
        "schema": "tb371fc-native-venus-firmware-archive-v1",
        "module_profile": record["module_profile"], "selected_module_count": 32,
        "module_manifest_sha256": manifest_sha, "native_venus_plan_sha256": plan["sha256"],
        "contract": native_venus_firmware_contract(),
        "base_archive_identity": {"bytes": len(base), "sha256": consumer.sha(base)},
        "archive_identity": {"bytes": len(archive), "sha256": consumer.sha(archive)},
        "added_directories": directories, "added_firmware_files": 11,
        "input_capture": capture, "public_source_capture": sources,
        "firmware_inputs_added": True, "firmware_input_bytes_verified": True,
        "whole_archive_reconstructed": True, "final_named_inputs_reverified": True,
        "public_module_bundle_modified": False,
        "retention_scope": "initial and final named observations; not continuous descriptor retention",
        **dict.fromkeys(_FALSE, False),
    }
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    consumer.require(len(encoded) <= MAX_REPORT_BYTES, "firmware archive report exceeds 128 KiB")
    return result


def _archive_operation(original, init, modules, probe, record, plan, manifest_sha, *,
                       firmware_directory, actual=None, expected_receipt=None, checking=False):
    # The unchanged original packer still validates the actual plan, all N module
    # identities, both ELF shapes and preserved skeleton modes.
    base = consumer.replace_native_venus_payloads(
        original, init, modules, probe, record, plan, manifest_sha)
    if firmware_directory is None:
        consumer.require(expected_receipt is None, "unselected firmware receipt is not allowed")
        if checking:
            consumer.require(type(actual) is bytes and actual == base,
                             "default archive differs from the original consumer bytes")
        return base, None
    consumer.require(isinstance(firmware_directory, Path),
                     "firmware input requires an explicit Path")
    consumer.require(record["module_profile"] == consumer.VENUS_CORE_MODULE_PROFILE and
                     type(plan.get("selected_module_count")) is int and
                     plan["selected_module_count"] == 32,
                     "firmware archive requires the unchanged admitted N32 module cohort")
    with _fixed_inputs(firmware_directory) as (payloads, capture, sources):
        if checking:
            archive, directories = _check_expected_archive(actual, base, payloads)
        else:
            archive, directories = _append_firmware_payloads(base, payloads)
        receipt = _receipt(base, archive, directories, record, plan, manifest_sha, capture, sources)
        if checking:
            consumer.require(consumer.same_json(expected_receipt, receipt),
                             "firmware archive receipt or retained input identity differs")
    # Receipt and output are released only after the final named checks above.
    return archive, receipt


def build_native_venus_firmware_archive(original, init, modules, probe, record, plan,
                                       manifest_sha, *, firmware_directory=None):
    """Return (newc bytes, receipt or None); no files are written or executed.

    original is the same uncompressed skeleton supplied to the existing packer.
    This API does not acquire/qualify that historical archive, the whole public
    bundle or a DTB: the existing caller must retain their independent gates.
    """
    return _archive_operation(original, init, modules, probe, record, plan, manifest_sha,
                              firmware_directory=firmware_directory)


def check_native_venus_firmware_archive(actual, original, init, modules, probe, record,
                                       plan, manifest_sha, *, firmware_directory=None,
                                       receipt=None):
    """Rebuild from the same skeleton and re-admit fixed inputs; compare all bytes."""
    _, observed = _archive_operation(
        original, init, modules, probe, record, plan, manifest_sha,
        firmware_directory=firmware_directory, actual=actual,
        expected_receipt=receipt, checking=True)
    return observed
