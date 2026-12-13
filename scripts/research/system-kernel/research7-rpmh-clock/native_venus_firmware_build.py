#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Explicit Venus firmware build and launch-input bridge; no guest runner.

None delegates directly to the default consumer build. The selected bridge path
retains that complete baseline, then adds a separately authenticated archive.
Its separate layout and sidecar are not runtime build records; actual runtime
selection uses the consumer's distinct, explicit firmware-input interface.
"""
from __future__ import annotations

import contextlib
import copy
import gzip
import json
import os
from pathlib import Path
import stat

import mm8013_ktz_consumer as consumer

HERE = Path(__file__).resolve().parent
SCHEMA = "tb371fc-native-venus-firmware-build-v1"
RECEIPT = "firmware-build.json"
ARCHIVE = "firmware-initramfs.cpio.gz"
MAX_REPORT_BYTES = 128 * 1024
MAX_TREE_ENTRIES = 256
MAX_TREE_BYTES = 4 * consumer.CPUFREQ_BUNDLE_MAX_BYTES
ARTIFACT_NAMES = ("Image", "init", "initramfs.cpio.gz", "consumer.dtb", "round17-baseline.dtb")
FIXED_SOURCES = {
    "mm8013_ktz_consumer.py": {
        "bytes": 638041, "sha256": "c1ca980af2276a4256383c452d690dc9d8398d596e646bf34d30c2cccf7e43f3"},
    "native_venus_firmware_inputs.py": {
        "bytes": 19334, "sha256": "9c72c460672fc862415a8d17a7b8f8aec21cdeef466c8e66dd6868246178409c"},
}
FALSE_SCOPE = (
    "old_run_accepts_extended_archive", "guest_started", "native_runtime_wired",
    "firmware_executed", "metadata_authenticated", "pas9_qualified",
    "hfi_initialization_qualified", "native_probe_qualified", "icc_sync_qualified",
    "live_seq0_associated", "physical_hardware_tested",
)
STAT_FIELDS = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size",
               "st_mtime_ns", "st_ctime_ns")


def _stat(value):
    return {key: getattr(value, key) for key in STAT_FIELDS}


def _identity(raw):
    return {"bytes": len(raw), "sha256": consumer.sha(raw)}


def _read(path, maximum, label):
    before = path.stat(follow_symlinks=False)
    consumer.require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
                     label + " must be a direct single-link regular file")
    raw, _ = consumer.read_observation_snapshot(path, maximum, label)
    after = path.stat(follow_symlinks=False)
    consumer.require(_stat(before) == _stat(after) and len(raw) == after.st_size,
                     label + " named file changed during capture")
    return raw, {"identity": _identity(raw), "stat": _stat(after)}


def _tree(root):
    """Capture every baseline output, including logs/overlays, without extraction."""
    directories, files, pending, total, count = {}, {}, [(root, 0)], 0, 0
    while pending:
        directory, depth = pending.pop()
        before = directory.stat(follow_symlinks=False)
        consumer.require(stat.S_ISDIR(before.st_mode) and depth <= 8,
                         "bridge output directory type or depth differs")
        relative = directory.relative_to(root).as_posix()
        directories[relative] = _stat(before)
        with os.scandir(directory) as entries:
            for entry in entries:
                count += 1
                consumer.require(count <= MAX_TREE_ENTRIES, "bridge output inventory exceeds its bound")
                path = directory / entry.name
                named = path.stat(follow_symlinks=False)
                if stat.S_ISDIR(named.st_mode):
                    pending.append((path, depth + 1))
                else:
                    raw, captured = _read(path, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge output")
                    total += len(raw)
                    consumer.require(total <= MAX_TREE_BYTES, "bridge output bytes exceed their bound")
                    files[path.relative_to(root).as_posix()] = captured
        consumer.require(_stat(directory.stat(follow_symlinks=False)) == _stat(before),
                         "bridge output directory changed during capture")
    return {"directories": directories, "files": files, "total_bytes": total}


def _verify_tree(root, capture):
    consumer.require(consumer.same_json(_tree(root), capture),
                     "bridge baseline output bytes, inode or inventory changed")


def _sources():
    paths = {name: (HERE / name, wanted) for name, wanted in FIXED_SOURCES.items()}
    paths["native_venus_firmware_build.py"] = (Path(__file__).absolute(), None)
    for name in consumer.NATIVE_QBW_SOURCES:
        paths["consumer-input/" + name] = (consumer.HERE / name, None)
    for name, wanted in consumer.L3_ICC_MEMORY_EXTRACT_SOURCES.items():
        paths["consumer-input/" + name] = (consumer.HERE / name, wanted)
    result = {}
    for name, (path, wanted) in paths.items():
        _, captured = _read(path, 1024 * 1024, "bridge source")
        if wanted is not None:
            consumer.require(consumer.same_json(captured["identity"], wanted),
                             "bridge fixed source identity differs")
        result[name] = {"path": str(path), **captured}
    return result


def _source_identities(capture):
    return {name: value["identity"] for name, value in capture.items()}


@contextlib.contextmanager
def _retained_sources():
    captured, primary = None, None
    try:
        captured = _sources()
        path = HERE / "native_venus_firmware_inputs.py"
        raw, current = _read(path, 1024 * 1024, "bridge firmware module")
        consumer.require(consumer.same_json(current["identity"], FIXED_SOURCES[path.name]),
                         "bridge firmware module changed before loading")
        firmware = consumer.load_guard("native_venus_firmware_build_inputs", raw, path)
        yield firmware, captured
    except BaseException as exc:
        primary = exc
        raise
    finally:
        if captured is not None:
            try:
                consumer.require(consumer.same_json(_sources(), captured),
                                 "bridge source final named retention differs")
            except (OSError, ValueError):
                if primary is None:
                    raise
                primary.add_note("bridge source final named retention failed")


def _path(path):
    consumer.require(isinstance(path, Path), "bridge paths require explicit Path objects")
    path = path.absolute()
    consumer.require(".." not in path.parts and len(os.fsencode(path)) <= 4096,
                     "bridge path is outside its lexical bound")
    return path


def _overlap(left, right):
    return left.is_relative_to(right) or right.is_relative_to(left)


def _isolation(output, firmware_directory, other=()):
    output, firmware_directory = _path(output), _path(firmware_directory)
    protected = [consumer.REPO.resolve(), consumer.EVIDENCE.resolve()]
    for supplied in other:
        lexical = _path(supplied)
        protected.extend((lexical, lexical.resolve()))
    consumer.require(not _overlap(output, firmware_directory) and
                     all(not _overlap(output, path) and
                         not _overlap(firmware_directory, path) for path in protected),
                     "bridge output, firmware and existing input paths overlap")
    consumer.require(output.parent.resolve() == output.parent and output.parent.is_dir(),
                     "bridge output parent must already be a direct directory")
    return output, firmware_directory


def _json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=consumer.unique_json_fields,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite bridge JSON")))


def _baseline(directory, manifest_sha, qfprom, *, l3_icc_trace_window=False):
    """Reuse the full N cohort, four headers, C, kernel, skeleton and DT gates."""
    captured = _tree(directory)
    raw_record, _ = _read(directory / "build.json", 1024 * 1024, "bridge baseline record")
    record = _json(raw_record)
    consumer.require(type(record) is dict and record.get("build_completed") is True and
                     record.get("guest_started") is False and record.get("profile") == consumer.CPUFREQ_PROFILE,
                     "bridge requires a completed separate native baseline build")
    consumer.require(type(record.get("artifacts")) is dict and set(record["artifacts"]) == set(ARTIFACT_NAMES) and
                     consumer.same_json(record["artifacts"],
                         {name: captured["files"][name]["identity"] for name in ARTIFACT_NAMES}),
                     "bridge baseline artifact identities differ")
    consumer.require(consumer.same_json(consumer.native_qbw_sources(), record.get("native_qce_bwmon_sources")),
                     "bridge baseline compile-source identities differ")
    _, payload = consumer.check_cpufreq_runtime_payloads(
        directory, record, manifest_sha, usb_reference=True, native_qce_bwmon=True,
        native_mdss=True, l3_icc_memory_snapshot_inputs=True,
        l3_icc_memory_snapshot_extract=True, native_qfprom_word_reference=qfprom,
        native_videocc=True, native_venus=True, l3_icc_trace_window=l3_icc_trace_window)
    manifest = _json(payload["bundle.json"])
    plan = consumer.native_venus_root_plan(manifest, manifest_sha)
    consumer.require(type(plan.get("selected_module_count")) is int and
                     plan["selected_module_count"] == 32,
                     "bridge requires the admitted unchanged N32 module cohort")
    full_dt = consumer.check_dtb(directory / "consumer.dtb", directory / "round17-baseline.dtb",
                                 expected_profile=consumer.CPUFREQ_PROFILE)
    consumer.require(consumer.same_json(full_dt, record.get("dt_contract")),
                     "bridge full-DT comparison differs from the baseline")
    skeleton, _ = _read(consumer.EVIDENCE / "round17-initramfs.cpio.gz",
                        consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge historical skeleton")
    consumer.require(consumer.sha(skeleton) == consumer.INITRD_SHA,
                     "bridge historical skeleton identity differs")
    archive, _ = _read(directory / "initramfs.cpio.gz",
                       consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge baseline archive")
    base = consumer.cpufreq_gunzip(archive, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge baseline archive")
    # The unchanged checker above already reconstructed every old and new tuple.
    _verify_tree(directory, captured)
    return {"directory": directory, "capture": captured, "record": record,
            "manifest": manifest, "plan": plan, "manifest_sha": manifest_sha,
            "payload": payload, "archive": base, "qfprom": qfprom}


@contextlib.contextmanager
def _retained_baseline(baseline, original_bundle=None):
    primary = None
    try:
        yield
    except BaseException as exc:
        primary = exc
        raise
    finally:
        failures = []
        try:
            _verify_tree(baseline["directory"], baseline["capture"])
        except (OSError, ValueError):
            failures.append("bridge baseline final retention failed")
        if original_bundle is not None:
            try:
                consumer.verify_cpufreq_bundle_retained(original_bundle, baseline["payload"])
            except (OSError, ValueError):
                failures.append("bridge original module bundle final retention failed")
        if failures:
            if primary is None:
                raise ValueError("; ".join(failures))
            primary.add_note("; ".join(failures))


def _receipt(baseline, compressed, archive, firmware_receipt, sources):
    # This disk declaration precedes the enclosing final checks. Do not persist
    # the standalone API's successful-return receipt as if those checks ran.
    declaration = {**firmware_receipt,
        "schema": "tb371fc-native-venus-firmware-build-inputs-v1",
        "source_receipt_schema": firmware_receipt["schema"],
        "final_named_inputs_reverified": False, "enclosing_final_checks_completed": False}
    return {
        "schema": SCHEMA, "module_manifest_sha256": baseline["manifest_sha"],
        "selected_module_count": 32, "native_venus_plan_sha256": baseline["plan"]["sha256"],
        "native_qfprom_word_reference": baseline["qfprom"],
        "baseline_directory": "baseline", "baseline_outputs": baseline["capture"],
        "baseline_archive": baseline["capture"]["files"]["initramfs.cpio.gz"]["identity"],
        "extended_archive": _identity(compressed), "extended_newc": _identity(archive),
        "firmware_input_declaration": declaration, "source_identities": _source_identities(sources),
        "baseline_build_completed": True, "separate_extended_archive_built": True,
        "retention_scope": "initial/final named observations; no guest launch or continuous FD retention",
        "bridge_source_authentication": "fixed independently by the caller and source CI",
        "completion_source": "successful public call return after final checks; sidecar alone is not completion",
        **dict.fromkeys(FALSE_SCOPE, False),
    }


def _encode(record):
    raw = (json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
    consumer.require(len(raw) <= MAX_REPORT_BYTES, "bridge report exceeds 128 KiB")
    return raw


def _root_layout(root, expected):
    consumer.require(stat.S_ISDIR(root.stat(follow_symlinks=False).st_mode),
                     "bridge output root is not a direct directory")
    names = set()
    with os.scandir(root) as entries:
        for entry in entries:
            consumer.require(entry.name in expected and entry.name not in names,
                             "bridge output contains an unexpected entry")
            names.add(entry.name)
    consumer.require(names == expected, "bridge output is missing an expected entry")


def _verify_written(root, captured):
    _root_layout(root, {"baseline", *captured})
    for name, before in captured.items():
        consumer.require(before is not None, "bridge output write did not complete")
        _, after = _read(root / name, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge extension output")
        consumer.require(consumer.same_json(after, before), "bridge extension output changed")


def _write_new(root, name, raw, captured):
    captured[name] = None
    with (root / name).open("xb") as stream:
        consumer.require(stream.write(raw) == len(raw), "bridge output short write")
    (root / name).chmod(0o644)
    observed, snapshot = _read(root / name, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge extension output")
    consumer.require(observed == raw, "bridge output bytes changed after writing")
    captured[name] = snapshot


def _check_selected(root, expected_receipt, baseline, firmware, payloads, capture, public_sources, sources):
    """Actual bridge checker after its public fixed-input admission boundary."""
    _root_layout(root, {"baseline", ARCHIVE, RECEIPT})
    receipt_raw, receipt_file = _read(root / RECEIPT, MAX_REPORT_BYTES, "bridge receipt")
    consumer.require(consumer.same_json(receipt_file["identity"], expected_receipt),
                     "bridge receipt differs from the independently supplied build identity")
    record = _json(receipt_raw)
    compressed, _ = _read(root / ARCHIVE, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge extended archive")
    archive = consumer.cpufreq_gunzip(compressed, consumer.CPUFREQ_BUNDLE_MAX_BYTES, "bridge extended archive")
    expected, directories = firmware._check_expected_archive(archive, baseline["archive"], payloads)
    consumer.require(compressed == gzip.compress(expected, mtime=0),
                     "bridge compressed archive is not the deterministic expected bytes")
    admitted = firmware._receipt(baseline["archive"], expected, directories, baseline["manifest"],
        baseline["plan"], baseline["manifest_sha"], capture, public_sources)
    consumer.require(consumer.same_json(record, _receipt(baseline, compressed, archive, admitted, sources)),
                     "bridge sidecar, firmware receipt or baseline binding differs")
    artifacts = {name: {"path": str(baseline["directory"] / name), "identity":
                       baseline["capture"]["files"][name]["identity"]} for name in ARTIFACT_NAMES}
    artifacts["initramfs.cpio.gz"] = {"path": str(root / ARCHIVE), "identity": _identity(compressed)}
    return {"schema": "tb371fc-native-venus-firmware-launch-inputs-v1",
            "receipt_identity": receipt_file["identity"], "artifacts": artifacts,
            "launch_input_validation_completed": False, "additional_launch_fds": 0,
            "final_named_inputs_reverified": False, "final_sources_reverified": False,
            "final_outputs_reverified": False,
            **dict.fromkeys(FALSE_SCOPE, False)}


def _publish_selected(root, baseline, firmware, payloads, capture, public_sources, sources):
    """No admission override: the public caller holds firmware._fixed_inputs."""
    written, primary = {}, None
    try:
        archive, directories = firmware._append_firmware_payloads(baseline["archive"], payloads)
        admitted = firmware._receipt(baseline["archive"], archive, directories, baseline["manifest"],
            baseline["plan"], baseline["manifest_sha"], capture, public_sources)
        compressed = gzip.compress(archive, mtime=0)
        consumer.require(len(compressed) <= consumer.CPUFREQ_BUNDLE_MAX_BYTES,
                         "bridge compressed archive exceeds the existing bound")
        record = _receipt(baseline, compressed, archive, admitted, sources)
        receipt_raw = _encode(record)
        _write_new(root, ARCHIVE, compressed, written)
        _write_new(root, RECEIPT, receipt_raw, written)
        result = _check_selected(root, _identity(receipt_raw), baseline, firmware,
                                 payloads, capture, public_sources, sources)
    except BaseException as exc:
        primary = exc
        raise
    finally:
        try:
            _verify_written(root, written)
        except (OSError, ValueError):
            if primary is None:
                raise
            primary.add_note("bridge extension output final retention failed")
    return result


def build_native_venus_firmware(args, *, firmware_directory=None):
    """Build an unchanged baseline plus an independent extension; never run it.

    None returns exactly the old build's return value and output behavior.
    A Path explicitly selects the fixed eleven input identities. The caller
    must authenticate this bridge source independently before importing it.
    """
    if firmware_directory is None:
        return consumer.build(args)
    consumer.require(getattr(args, "native_venus_firmware_inputs", False) is False and
                     getattr(args, "native_venus_firmware_directory", None) is None,
                     "independent firmware bridge requires an unextended baseline build")
    consumer.require(getattr(args, "cpufreq_reference", False) is True and
                     getattr(args, "native_venus", False) is True,
                     "firmware build requires explicit native Venus CPUFreq selection")
    output, directory = _isolation(args.output, firmware_directory,
        (args.icc_kernel_bundle, args.linux_source))
    with _retained_sources() as (firmware, sources):
        root = consumer.output_dir(output)
        selected = copy.copy(args)
        selected.output = root / "baseline"
        consumer.build(selected)
        baseline = _baseline(selected.output, args.icc_bundle_sha256,
                             getattr(args, "native_qfprom_word_reference", None),
                             l3_icc_trace_window=getattr(args, "l3_icc_trace_window", False))
        _root_layout(root, {"baseline"})
        with _retained_baseline(baseline, args.icc_kernel_bundle):
            # N32, full-DT and complete baseline reconstruction precede this read.
            with firmware._fixed_inputs(directory) as (payloads, capture, public_sources):
                result = _publish_selected(root, baseline, firmware, payloads, capture, public_sources, sources)
    result.update(launch_input_validation_completed=True, final_named_inputs_reverified=True,
                  final_sources_reverified=True, final_outputs_reverified=True)
    return result


def check_native_venus_firmware_launch_inputs(output, expected_receipt, manifest_sha, *,
                                              firmware_directory, native_qfprom_word_reference=None,
                                              l3_icc_trace_window=False):
    """Re-admit selected inputs and all build outputs, without launching a guest."""
    root, directory = _isolation(output, firmware_directory)
    with _retained_sources() as (firmware, sources):
        _root_layout(root, {"baseline", ARCHIVE, RECEIPT})
        baseline = _baseline(root / "baseline", manifest_sha, native_qfprom_word_reference,
                             l3_icc_trace_window=l3_icc_trace_window)
        with _retained_baseline(baseline):
            initial = _tree(root)
            primary = None
            try:
                with firmware._fixed_inputs(directory) as (payloads, capture, public_sources):
                    result = _check_selected(root, expected_receipt, baseline, firmware,
                                             payloads, capture, public_sources, sources)
            except BaseException as exc:
                primary = exc
                raise
            finally:
                try:
                    _verify_tree(root, initial)
                except (OSError, ValueError):
                    if primary is None:
                        raise
                    primary.add_note("bridge launch-input final output retention failed")
    result.update(launch_input_validation_completed=True, final_named_inputs_reverified=True,
                  final_sources_reverified=True, final_outputs_reverified=True)
    return result
