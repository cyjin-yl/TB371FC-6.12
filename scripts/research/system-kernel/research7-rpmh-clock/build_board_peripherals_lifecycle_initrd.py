#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the board-peripherals 3-boot zero-ENXIO/ENODEV lifecycle diagnostic initrd from sealed kernel02 and 84 signed modules."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

B = Path("/build-hwen-ssd-91bf")
CONTROL = B / "control-source02-1c9330"
ISOLATED_WORKSPACE = B / "gemini-linux612-r4-20261203"
R2_WORKSPACE = B / "gemini-linux612-r2-20261202"
OLD_HERE = B / "minimal-inputs03-1c9330/repo/scripts/research/system-kernel/research7-rpmh-clock"
OLD_MINIMAL = B / "fresh-minimal-initrd-03-1c9330/minimal-result.json"
OLD_MINIMAL_ID = {
    "bytes": 145827,
    "sha256": "de7b6850084c5643be192823ce587751e80dcaffe456f5221134bd4724d3fb61",
}
OLD_BUILDER_SHA = "97951a5fee353e3803bc1349de70062fa2712732e056fd39bc0a2f9e455562f4"
C_NAME = "board_peripherals_lifecycle_init.c"
C_ID = {"bytes": 38301, "sha256": "d02ffbad57390a556b8b7f4abf280cdc237f4d9416481a3de104142581ee01d1"}
KERNEL_SHA = "ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68"
DERIVED_DTB_RESULT = R2_WORKSPACE / "pon-rmem-spi-dt-03/dt-result.json"
DERIVED_DTB_RESULT_SHA = "3690def560be3cf997c3974d55272776f6e8bd64bfa47ccd4fba359087b256c8"
DERIVED_DTB_ID = {
    "bytes": 128113,
    "sha256": "980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc",
}
SCHEMA = "tb371fc-board-peripherals-lifecycle-initrd-v1"
CONSUMPTION_SCHEMA = "tb371fc-sealed-kernel02-post-host-restart-consumption-v1"
STAT_KEYS = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_uid", "st_gid", "st_size", "st_mtime_ns", "st_ctime_ns")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def expected_c_id():
    return dict(C_ID)


def stamp(path):
    s = Path(path).lstat()
    return {k: getattr(s, k) for k in STAT_KEYS}


def read_bootstrap(path, wanted=None, limit=32 * 1024 ** 2):
    path = Path(path)
    require(path.is_absolute() and path.resolve(strict=True) == path, "canonical bootstrap source required: " + str(path))
    before = stamp(path)
    require(
        stat.S_ISREG(before["st_mode"]) and before["st_nlink"] == 1 and before["st_uid"] == 0 and 0 <= before["st_size"] <= limit,
        "bounded root-owned ordinary file required: " + str(path),
    )
    with path.open("rb") as stream:
        raw = stream.read(before["st_size"] + 1)
    require(len(raw) == before["st_size"] and stamp(path) == before, "file changed during read: " + str(path))
    ident = identity(raw)
    if wanted is not None:
        exp_sha = wanted if isinstance(wanted, str) else wanted["sha256"]
        require(ident["sha256"] == exp_sha and (isinstance(wanted, str) or ident["bytes"] == wanted["bytes"]), "byte pin differs: " + str(path))
    return raw, {"path": str(path), "identity": ident, "stat": before}


@contextmanager
def old_namespace():
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(OLD_HERE))
        yield
    finally:
        sys.path[:] = previous


@contextmanager
def control_namespace():
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(CONTROL))
        yield
    finally:
        sys.path[:] = previous


def live_container_epoch():
    text = Path("/proc/1/stat").read_text()
    fields = text[text.rfind(")") + 2 :].split()
    root_st = stamp(Path("/"))
    ro = bool(os.statvfs("/").f_flag & os.ST_RDONLY)
    mem_max = int(Path("/sys/fs/cgroup/memory.max").read_text())
    raw_swap = Path("/sys/fs/cgroup/memory.swap.max").read_text().strip()
    swap_max = "max" if raw_swap == "max" else int(raw_swap)
    require(ro is True and mem_max == 12884901888 and (swap_max == 0 or swap_max == "max"), "C2 readonly rootfs and 12 GiB cgroup required")
    return {
        "init_start_ticks": int(fields[19]),
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "root_stat": root_st,
        "root_readonly": ro,
        "memory_max": mem_max,
        "memory_swap_max": swap_max,
    }


def loaded_python_elfs(expected_root_dev):
    paths = set()
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields = line.split(None, 5)
        if len(fields) != 6 or not fields[5].startswith("/"):
            continue
        require(not fields[5].endswith(" (deleted)"), "mapped deleted consumer ELF")
        p = Path(fields[5]).resolve(strict=True)
        with p.open("rb") as s:
            magic = s.read(4)
        if magic == b"\x7fELF":
            require(p.is_relative_to("/usr") and stamp(p)["st_dev"] == expected_root_dev, "consumer ELF outside readonly image")
            paths.add(p)
    exe = Path("/proc/self/exe").resolve(strict=True)
    require(exe in paths and paths, "Python executable ELF mapping required")
    return {str(p): read_bootstrap(p)[1] for p in sorted(paths)}


def qualify_sealed_kernel02(c, v2, minimal):
    """Re-verify every sealed kernel02 artifact, cert, module, ABI and toolchain byte pin under current container epoch."""
    with control_namespace():
        require(Path(c.__file__).resolve() == CONTROL / "build_fresh_kernel.py", "fixed historical producer module required")
        sealed_raw, sealed_id = read_bootstrap(OLD_MINIMAL, OLD_MINIMAL_ID)
        require(json.loads(sealed_raw) == minimal and minimal["complete"] is True and minimal["passed"] is True, "minimal03 receipt mismatch")
        historical = minimal["fresh_kernel_qualification"]
        record, _ = c.read_json(c.WORK / "build-result.json", KERNEL_SHA)
        require(
            record["recipe"] == c.identifier(c.public(c.SELF, limit=1024 ** 2))
            and record["outer_recipe"] == c.identifier(c.public(c.OUTER, c.REVIEWED_OUTER_SHA, 1024 ** 2))
            and record["control_sources"] == c.control_sources(record["recipe"]["sha256"], c.REVIEWED_OUTER_SHA),
            "historical producer/control bytes differ",
        )
        snap = record["input_qualification"]
        binding, binding_id = c.read_json(c.BINDING, c.REVIEWED_INPUT_BINDING_SHA, 1024 ** 2)
        require(
            snap["binding"] == c.identifier(binding_id)
            and binding["ssd_root_identity"] == snap["ssd_root_identity"]
            and {k: c.stamp(c.B)[k] for k in c.ROOT_KEYS} == binding["ssd_root_identity"],
            "SSD root identity changed",
        )
        for role, path in c.PATHS.items():
            require(c.public(path, snap["inputs"][role], 32 * 1024 ** 2) == snap["inputs"][role], "historical public role changed: " + role)
        tool = c.load_public("periph_sealed_tool_checks", c.PATHS["tool_qualifier"], snap["inputs"]["tool_qualifier"])
        source = c.load_public("periph_sealed_source_checks", c.PATHS["source_qualifier"], snap["inputs"]["source_qualifier"])
        records = {
            name: c.read_json(c.PATHS[name], snap["inputs"][name])[0]
            for name in ("provision_receipt", "tool_receipt", "tool_host_receipt", "source_receipt", "source_outer")
        }
        tool_info = tool.validate_tools_qualification(records["tool_receipt"], snap["inputs"]["tool_receipt"])
        source_info = source.validate_source_reconstruction(
            records["source_receipt"], records["source_outer"], c.identifier(snap["inputs"]["source_receipt"])
        )
        require(
            tool_info == binding["tool_qualification"] == snap["tool_qualification"]
            and source_info == binding["source_qualification"] == snap["source_qualification"],
            "historical tool/source qualification differs",
        )
        signatures, _ = c.read_json(c.WORK / "module-signatures.json", record["offline_signature_result"])
        abi, _ = c.read_json(c.WORK / "module-abi.json", record["offline_abi_result"])
        expected = c.validate_artifact_evidence(record, signatures, abi)
        installed = c.WORK / c.PREFIX
        require(sorted(str(p.relative_to(installed)) for p in installed.rglob("*.ko")) == expected, "sealed module cohort differs")
        for rel, wanted in record["modules"].items():
            c.public(c.WORK / rel, wanted)
        for name, wanted in record["artifacts"].items():
            c.public(c.WORK / "artifacts" / name, wanted)
        cert = c.OUT / "certs/signing_key.x509"
        c.public(cert, record["new_signing_certificate"], 1024 ** 2)
        require(cert.read_bytes() in (c.WORK / "artifacts/Image").read_bytes(), "sealed Image/public certificate binding differs")
        c.public(c.OUT / ".config", c.CONFIG_ID, 1024 ** 2)
        v2.module_contract(record, historical, c.WORK)

        epoch = live_container_epoch()
        root_dev = epoch["root_stat"]["st_dev"]
        rehashed_tools = {}
        for tname, trow in sorted(tool_info["tools"].items()):
            tpath = Path(trow["canonical_path"])
            _, cur = read_bootstrap(tpath, {"bytes": trow["bytes"], "sha256": trow["sha256"]})
            require(os.access(tpath, os.X_OK) and cur["stat"]["st_dev"] == root_dev, "canonical tool executable/device mismatch: " + tname)
            rehashed_tools[tname] = cur["identity"]
        elfs = loaded_python_elfs(root_dev)
        return record, {
            "schema": CONSUMPTION_SCHEMA,
            "historical_qualification": historical,
            "historical_live_qualification_passed": False,
            "historical_process_continuity": False,
            "post_host_restart_epoch_observed": True,
            "original_producer_reexecuted": False,
            "sealed_artifacts_unchanged": True,
            "current_tool_bytes_rehashed": True,
            "current_tools": rehashed_tools,
            "current_epoch": epoch,
            "current_python_mapped_elfs": elfs,
            "minimal_receipt": sealed_id,
            "private_key_read": False,
            "guest_executed": False,
        }


def load_context():
    path = OLD_HERE / "build_fresh_minimal_initrd.py"
    raw, before = read_bootstrap(path, OLD_BUILDER_SHA)
    spec = importlib.util.spec_from_file_location("periph_lifecycle_initrd_algorithms", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    require(read_bootstrap(path, OLD_BUILDER_SHA) == (raw, before), "old algorithms changed during import")
    with old_namespace():
        m.read_payload(OLD_HERE / "hwen_recipe_support.py", m.SUPPORT_SHA)
        v2 = m.load(OLD_HERE / "build_native_display_fresh_hwen_media_v2.py", m.V2_SHA, "periph_initrd_media")
    return m, v2


def validate_completed_initrd_receipt(record, producer_sha):
    require(type(record) is dict and record.get("schema") == SCHEMA, "dedicated lifecycle initrd schema required")
    require(re.fullmatch("[0-9a-f]{64}", producer_sha or ""), "valid 64-hex producer sha required")
    for true_key in (
        "complete",
        "passed",
        "sealed_kernel_requalified",
        "public_inputs_unchanged",
        "current_binding_unchanged",
    ):
        require(record.get(true_key) is True, f"{true_key} must be True")
    for false_key in (
        "kernel_recompiled",
        "kernel_resigned",
        "private_key_read",
        "guest_executed",
        "physical_device_tested",
        "physical_device_modified",
        "default_board_profile_qualified",
        "pmic_analog_behavior_verified",
        "battery_electrochemical_accuracy_verified",
        "panel_optical_output_verified",
    ):
        require(record.get(false_key) is False, f"{false_key} must be False")
    require(record.get("module_count") == 84, "84 sealed modules required")
    require(record.get("recipe", {}).get("sha256") == producer_sha, "producer sha mismatch")
    require(record.get("pid1_source", {}).get("identity") == expected_c_id(), "PID1 C source identity mismatch")
    require(record.get("derived_runtime_dtb", {}).get("sha256") == DERIVED_DTB_ID["sha256"], "derived DTB sha mismatch")
    cmds = record.get("commands", [])
    require(
        [r.get("name") for r in cmds] == ["compile-static-board-peripherals-pid1", "self-test-aarch64-sha256"]
        and all(r.get("child_started") is True and r.get("child_reaped") is True and r.get("exit_code") == 0 for r in cmds),
        "compile and self-test commands must succeed and reap",
    )
    require(
        record.get("init", {}).get("machine") == "AArch64"
        and record["init"].get("static_without_interpreter") is True,
        "static AArch64 PID1 required",
    )
    return True


def build(args):
    require(
        args.work.is_absolute()
        and args.work.parent == ISOLATED_WORKSPACE
        and args.work.name.startswith("board-peripherals-initrd-")
        and not os.path.lexists(args.work),
        "fresh isolated initrd directory required under gemini-linux612-r4-20261203",
    )
    require(args.build_result_sha256 == KERNEL_SHA, "exact sealed kernel02 receipt required")
    require(args.dt_result_sha256 == DERIVED_DTB_RESULT_SHA, "exact derived DTB receipt required")
    c_id = expected_c_id()
    m, v2 = load_context()
    os.umask(0o077)
    args.work.mkdir(mode=0o700)
    record = {
        "schema": SCHEMA,
        "complete": False,
        "passed": False,
        "started_utc": v2.utc(),
        "commands": [],
        "guest_executed": False,
        "physical_device_tested": False,
        "physical_device_modified": False,
        "default_board_profile_qualified": False,
        "pmic_analog_behavior_verified": False,
        "battery_electrochemical_accuracy_verified": False,
        "panel_optical_output_verified": False,
        "private_key_read": False,
        "kernel_recompiled": False,
        "kernel_resigned": False,
    }
    started = time.monotonic()

    class ConstructionRunner(v2.MediaRunner):
        def checkpoint(self):
            v2.save(self.work / "initrd-result.json", self.record)

        def check(self):
            super().check()
            require(time.monotonic() - started < 1200, "initrd construction deadline reached")

    runner = ConstructionRunner(args.work, record)
    runner.install()
    runner.env["PATH"] = "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    runner.env["TMPDIR"] = str(B / "tmp")
    tracked = {}

    def track(path, wanted=None):
        raw, entry = m.read_payload(path, wanted)
        require(entry["stat"]["st_uid"] == 0, "root-owned input required: " + str(path))
        require(str(path) not in tracked or tracked[str(path)] == entry, "tracked input mutated: " + str(path))
        tracked[str(path)] = entry
        return raw

    try:
        record["recipe"] = identity(track(Path(__file__)))
        c_src_path = Path(__file__).with_name(C_NAME)
        record["pid1_source"] = {"path": str(c_src_path), "identity": identity(track(c_src_path, c_id))}
        for path_str, wanted in m.TOOL_IDS.items():
            track(Path(path_str), wanted)
        anchor = json.loads(track(OLD_MINIMAL, OLD_MINIMAL_ID))
        record["anchor_minimal03"] = {"path": str(OLD_MINIMAL), "identity": OLD_MINIMAL_ID}

        dt_rec = json.loads(track(DERIVED_DTB_RESULT, DERIVED_DTB_RESULT_SHA))
        require(dt_rec.get("complete") is True and dt_rec.get("passed") is True, "completed derived DTB receipt required")
        derived_dtb_path = Path(dt_rec["dtb"]["path"])
        track(derived_dtb_path, DERIVED_DTB_ID)
        record["derived_runtime_dtb"] = {"path": str(derived_dtb_path), **DERIVED_DTB_ID}

        candidate = v2.load_fresh_candidate(
            argparse.Namespace(kernel_work=m.KERNEL, fresh_producer_sha256=m.PRODUCER_SHA),
            lambda p, w=None: identity(track(p, w)),
        )
        info, contract = qualify_sealed_kernel02(candidate, v2, anchor)
        record["sealed_kernel_qualification_before"] = contract
        qualified = v2.module_contract(info, contract["historical_qualification"], m.KERNEL)

        raw_modules = {}
        for name in info["expected_module_paths"]:
            runner.check()
            m.module_path(name)
            raw_modules[name] = track(m.KERNEL / v2.BUILD_PREFIX / name, qualified[name])
        require(len(raw_modules) == 84, "exact 84 sealed signed modules required")

        dep_path = m.KERNEL / v2.BUILD_PREFIX / "modules.dep"
        dep_raw = track(dep_path)
        dep_text = dep_raw.decode("ascii")
        deps = m.dependency_contract(raw_modules, dep_text)
        require(deps == anchor["dependency_contract"] and len(deps["load_order"]) == 6, "supplier load order changed")
        for leaf_mod in (
            "kernel/drivers/video/backlight/tb371fc-ktz8866.ko",
            "kernel/drivers/input/touchscreen/nt36523/nt36523_ts.ko",
        ):
            require(f"{leaf_mod}:" in dep_text and f"{leaf_mod}: " not in dep_text, f"expected empty depends for {leaf_mod}")
        record["dependency_contract"] = deps

        negative = m.unsigned_module(raw_modules[m.AUTOFS])
        header = m.header(raw_modules, negative, deps["load_order"])
        original_header = track(OLD_MINIMAL.parent / "fresh_minimal_payloads.h", anchor["compiled_payload_header"])
        require(header == original_header, "payload header differs from sealed minimal03")
        header_path = args.work / "fresh_minimal_payloads.h"
        with header_path.open("xb") as f:
            f.write(header)
        record["compiled_payload_header"] = identity(track(header_path, anchor["compiled_payload_header"]))

        output = args.work / "init"
        argv = [
            "/usr/lib/llvm-19/bin/clang",
            "--target=aarch64-linux-gnu",
            "-std=c11",
            "-O2",
            "-ffreestanding",
            "-fno-builtin",
            "-fno-stack-protector",
            "-fno-pic",
            "-fno-pie",
            "-nostdlib",
            "-static",
            "-fuse-ld=lld",
            "-Wl,-e,_start,--build-id=none,-z,noexecstack",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(args.work),
            str(c_src_path),
            "-o",
            str(output),
        ]
        runner.run("compile-static-board-peripherals-pid1", argv, timeout=120)
        init_bytes = track(output)
        record["init"] = {**identity(init_bytes), **m.static_aarch64_elf(init_bytes)}

        st_out = runner.run("self-test-aarch64-sha256", ["/usr/bin/qemu-aarch64", str(output), "--self-test"], timeout=120)
        require(
            st_out == b'TB371FC_BOARD_PERIPHERALS_V1 {"boot":0,"phase":"sha256-self-test","passed":true,"value":4}\n',
            "AArch64 SHA256 self-test output differs: " + repr(st_out),
        )

        files = {m.PREFIX + name: raw for name, raw in raw_modules.items()}
        files.update({"init": init_bytes, "negative/autofs4-unsigned.ko": negative})
        binding = {
            "schema": SCHEMA,
            "kernel_build_sha256": KERNEL_SHA,
            "anchor_minimal03": OLD_MINIMAL_ID,
            "diagnostic_pid1_source": c_id,
            "derived_runtime_dtb": DERIVED_DTB_ID,
            "module_count": 84,
            "physical_device_tested": False,
        }
        files["etc/tb371fc-board-peripherals-lifecycle.json"] = (json.dumps(binding, sort_keys=True, indent=2) + "\n").encode()
        raw_cpio = m.cpio_archive(files)
        archive_check = m.verify_cpio(raw_cpio, files)
        compressed = args.work / "initramfs.cpio.gz"
        with compressed.open("xb") as f:
            with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=6) as z:
                z.write(raw_cpio)
        encoded = track(compressed)
        require(gzip.decompress(encoded) == raw_cpio, "gzip readback differs")
        record["archive"] = {
            "uncompressed": identity(raw_cpio),
            "compressed": identity(encoded),
            "path": str(compressed),
            "verification": archive_check,
        }

        after_info, after_contract = qualify_sealed_kernel02(candidate, v2, anchor)
        require((after_info, after_contract) == (info, contract), "sealed kernel or epoch changed during construction")
        record["sealed_kernel_qualification_after"] = after_contract
        for p_str, wanted in tracked.items():
            runner.check()
            _, now = m.read_payload(Path(p_str), wanted["identity"])
            require(now == wanted, "tracked input changed during build")

        record.update(
            complete=True,
            passed=True,
            module_count=84,
            sealed_kernel_requalified=True,
            public_inputs_unchanged=True,
            current_binding_unchanged=True,
            kernel_image={"path": str(m.KERNEL / "artifacts/Image"), **info["artifacts"]["Image"]},
            public_inputs=tracked,
        )
        validate_completed_initrd_receipt(record, record["recipe"]["sha256"])
        runner.check()
    except BaseException as exc:
        record.update(complete=False, passed=False, error=repr(exc))
        raise
    finally:
        record["finished_utc"] = v2.utc()
        record["elapsed_seconds"] = time.monotonic() - started
        runner.close()
        runner.checkpoint()
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-result-sha256", default=KERNEL_SHA)
    parser.add_argument("--dt-result-sha256", default=DERIVED_DTB_RESULT_SHA)
    parser.add_argument("--work", type=Path, required=True)
    build(parser.parse_args())


if __name__ == "__main__":
    main()
