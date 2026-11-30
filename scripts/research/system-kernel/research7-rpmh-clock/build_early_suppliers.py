#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build an independent R7 portable loader with early signed suppliers.

The qualified parent source/artifact, SELinux policy, recursive relabel and
audit controls are preserved. No guest, policy load or module load runs here.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

PARENT_RECIPE = "scripts/research/selinux/socket-probe-loader/build_early_init_v4.py"
PARENT_RECIPE_SHA = "613675598a4a7c3738cae2b7f49721babfd97cadeb4bfa28ce93a4ef43fd4fef"
PARENT_SOURCE_SHA = "50b09c3b369951dbf2dd1460bc6b0ab262e32b799f3f4e4e388fe17b8ea2e3db"
PARENT_ELF_SHA = "f454b8b3eeaa86d13396ca82b9e1d618741849c2e57e2b35ba2aa2c4a07f925c"
POLICY_SHA = "ff65a5f262d917891e9c3b85283052e4cb9f6f3cb17e04ab8abf971d2a693798"
PARENT_PROFILES = {
    "portable-v1": {"recipe_sha256": PARENT_RECIPE_SHA, "source_sha256": PARENT_SOURCE_SHA,
                    "elf_sha256": PARENT_ELF_SHA, "policy_sha256": POLICY_SHA, "policy_bytes": 3835468},
    "oomd-journal-v1": {
        "recipe_sha256": "f64af89d4b563effd0d2d46e8330cdbd4ecf68b9f01776e1e9ce7be54db2fd49",
        "source_sha256": "3c6361da86b7e1e9be52561d1adb03dc714c467135497682eed46058412eb6ee",
        "elf_sha256": "39b88fad04bfe696444dad4a30091402780a5cb68bd14b54e13aa24f4ad01b9b",
        "policy_sha256": "250a1e13c712ac62ec60638fd208062cb1164a809a5e12b3cb6f85206b698f75",
        "policy_bytes": 3835480},
    # The independently retained run03 media uses this reviewed optional-audit
    # ancestor, not portable-v1's ELF/receipt. Its executable source differs
    # from portable-v1 only in MARKER and a comment; keep its identity explicit.
    "native-development-v1": {
        "recipe_sha256": "2a05e3a9bbe563e3a693ccee6b7fd902df1169336bd475f5695648ae55dc1b80",
        "source_sha256": "ea3fffa830d3ee56a538a6673de560f7b632dee2b6f14af813db79de199eeaf0",
        "elf_sha256": "5eba5af99936cef5ed357da473bbd7754c15b59b56cff590099bdd7bfa71a792",
        "policy_sha256": POLICY_SHA, "policy_bytes": 3835468,
        "marker": "TB371FC_EARLY_SELINUX_V4",
        "receipt_sha256": "2d57399772baa84d6c7be0b336a7fb5bd137f0eb64daac4fd92af2d31cbe485d",
        "media_receipt_sha256": "3b72378eecaf66fa1441e3b36766a3dfbf14585e89625646430adb387df439bf",
        "initrd_sha256": "51a76d026b9270dc232177418266b4a7765e06dd29f26920b9e97abf0c9a3a22",
        "kernel_sha256": "932b52845cd593cce0dd5835f43176df074cb10e1224634c63f326368f9eac69"},
}
MARKER = "TB371FC_EARLY_SELINUX_SUPPLIERS_V1"
SUPPLIERS = ("qcom_rpmh_regulator", "qnoc_sm8250", "dispcc_sm8250")
WAITER_SOURCE = "scripts/research/selinux/tmpfs-root-v2/wait_and_exec.c"
WAITER_SOURCE_SHA = "59f83f1654d7d4d12f82ba577d3f2c760bcade4d261d9db6aa959dd1f5473143"
WAITER_RECIPE = "scripts/research/selinux/tmpfs-root/build_stage1.py"
WAITER_RECIPE_SHA = "5c6985c93942a7987acb5fa3e0822567c3c76348c5a34d280f370dcf3f62e294"
WAITER_ELF_SHA = "7e593ef9b2c40834b97ad35b1bc21fcd54b00e34dce72381832f88329e28b3ec"
STAGE0_SHA = "15905f3993604e6f600a17b556354c2bece12bd5a00256c24cf7838482bb7d7d"
FAIL_DIAGNOSTIC = b'''        /* Best-effort failure evidence when the serial console is not ready.
         * Preserve the original errno, stderr report and unconditional exit. */
        int diagnostic_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC |
                                 O_NOFOLLOW | O_NONBLOCK);
        if (diagnostic_fd >= 0) {
                int written = dprintf(diagnostic_fd,
                        "<3>" MARKER " FAILED phase=%s reason=%s errno=%d\\n",
                        phase, reason, saved);
                (void)written;
                (void)close(diagnostic_fd);
        }
'''
HEADER_PINS = {
    "selinux/avc.h": (16786, "b8cbacb883bcfd10b5827d24da47d21f1974f4de160b787210d35471a5ebd524"),
    "selinux/context.h": (1456, "bba43da28c95e6018673550318a679e501c9e659851ed3ef106337e99bf44827"),
    "selinux/get_context_list.h": (2902, "e8d9129bf8fc5bb1cb7df250e684b8116f424a743f76e98a63db880243e73c28"),
    "selinux/get_default_type.h": (638, "b41c8ffe702794f3e481e2b9b199ee407fe12102eb1ecab9256dc08865a7982b"),
    "selinux/label.h": (6421, "cc6c7ef62dee069d0206f045551e31e884eee1f707de7ca5af8741973313c2c1"),
    "selinux/restorecon.h": (8351, "452ba2e89e89397a5388acdf4b83954e9b1b7161a11ed69a14a50304a9512bd8"),
    "selinux/selinux.h": (29296, "7e306b900740bacb51f25228cde66cbed277e196ef561cc1feefbd4ddda86ae5"),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def derive_source(parent, fragment, profile="portable-v1"):
    require(profile in PARENT_PROFILES and sha(parent) == PARENT_PROFILES[profile]["source_sha256"],
            "qualified portable parent source required")
    replacements = [
        (PARENT_PROFILES[profile].get("marker", "TB371FC_EARLY_SELINUX_PORTABLE_V1").encode(),
         MARKER.encode()),
        (b'        int saved = errno;\n', b'        int saved = errno;\n' + FAIL_DIAGNOSTIC),
        (b'int main(int argc, char **argv)\n', fragment + b'\nint main(int argc, char **argv)\n'),
        (b'        phase = "exec-systemd";\n',
         b'        load_early_suppliers(&api, labels);\n        phase = "exec-systemd";\n'),
    ]
    result = parent
    for before, after in replacements:
        require(result.count(before) == 1, "unique loader derivation anchor required")
        result = result.replace(before, after, 1)
    return result


def derive_waiter(original, target_size):
    require(sha(original) == WAITER_SOURCE_SHA and type(target_size) is int
            and 72528 < target_size <= 1024 * 1024, "fixed V2 waiter and bounded new target required")
    old = b"#define HELPER_SIZE 72528"
    new = ("#define HELPER_SIZE " + str(target_size)).encode()
    require(original.count(old) == 1, "unique waiter size guard required")
    derived = original.replace(old, new, 1)
    require(derived.replace(new, old, 1) == original, "waiter changed beyond target size")
    return derived


def native_parent_inputs(base, args, parent, raw, home, selected):
    """Read the actual development ancestor; never manufacture a portable receipt."""
    from derive_early_suppliers_initrd import load_legacy, parse_image, supplier_inventory, PREFIX

    require(sha(raw) == selected["receipt_sha256"] and parent.get("status") == "built"
            and parent.get("compile_returncode") == 0
            and parent.get("source_sha256") == selected["source_sha256"]
            and parent.get("bootstrap", {}).get("sha256") == selected["elf_sha256"]
            and parent["bootstrap"].get("path") == str(home / "early-init")
            and parent.get("kernel_changed") is False
            and parent.get("selinux_enforcement_changed") is False
            and parent.get("module_signature_enforcement_changed") is False,
            "fixed native-development parent receipt required")
    base.ordinary(home / "build.py", expected=selected["recipe_sha256"])
    media_path = getattr(args, "native_media_result", None)
    require(isinstance(media_path, Path), "native-development paired-media receipt required")
    media_raw = base.ordinary(media_path, expected=selected["media_receipt_sha256"],
                              bound=1024 * 1024)
    media = json.loads(media_raw)
    require(media.get("input_profile") == "r7-native-development-v1"
            and media.get("module_count") == 80 and media.get("initrd_module_count") == 20
            and media.get("module_payloads_labels_and_modes_readback_verified") is True
            and media["kernel"]["sha256"] == selected["kernel_sha256"]
            and media["initrd"]["sha256"] == selected["initrd_sha256"],
            "fixed 80-module kernel and 20-module initrd pairing required")
    kernel = base.ordinary(Path(media["kernel"]["path"]), expected=selected["kernel_sha256"],
                           bound=64 * 1024**2)
    image = base.ordinary(Path(media["initrd"]["path"]), expected=selected["initrd_sha256"],
                          bound=64 * 1024**2)
    require(len(kernel) == media["kernel"]["bytes"] and len(image) == media["initrd"]["bytes"],
            "paired-media lengths differ")
    archive = parse_image(load_legacy(args.repo), image)
    for member, digest in (("init", selected["elf_sha256"]), ("init.tmpfs", STAGE0_SHA),
                           ("init.tmpfs-wait", WAITER_ELF_SHA)):
        require(archive.regular(member)["sha256"] == digest, "native entry differs: " + member)
    policy = archive.regular("etc/selinux/targeted/policy/policy.35")
    require(policy["sha256"] == selected["policy_sha256"]
            and policy["size"] == selected["policy_bytes"], "native policy differs")
    inventory = supplier_inventory(archive)
    require(inventory["included_module_count"] == 20
            and inventory["suppliers"][1]["kind"] == "builtin", "native supplier closure differs")
    for name, entry in archive.entries.items():
        if name.startswith(PREFIX) and name.endswith(".ko"):
            recorded = media["modules"].get(name[len(PREFIX):], {})
            require(entry["sha256"] == recorded.get("sha256")
                    and entry["size"] == recorded.get("bytes"), "native module differs: " + name)
    binding = {"parent_kind": "retained-native-development-build",
               "portable_parent_receipt_claimed": False,
               "media_receipt": {"path": str(media_path), "bytes": len(media_raw), "sha256": sha(media_raw)},
               "kernel": media["kernel"], "initrd": media["initrd"],
               "kernel_build": media["kernel_build"], "root_module_count": 80,
               "initrd_inventory": inventory, "root_image_reverified": False,
               "generic_qualification_inherited": False, "native_qualification_inherited": False}
    policy_info = {"path": "initrd:etc/selinux/targeted/policy/policy.35",
                   "size": policy["size"], "sha256": policy["sha256"]}
    contract = {"option_required": False, "absent_option_changes_printk_or_audit_settings": False,
                "basis": "pinned optional-audit source; no runtime acceptance inherited"}
    return policy_info, contract, Path(parent["source_base"]).parent / "headers", binding


def build(args):
    recipe_path = args.repo / PARENT_RECIPE
    require(recipe_path.is_file() and not recipe_path.is_symlink() and
            sha(recipe_path.read_bytes()) == PARENT_RECIPE_SHA, "pinned parent builder required")
    spec = importlib.util.spec_from_file_location("fixed_early_supplier_parent", recipe_path)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    raw = base.ordinary(args.portable_build_result, expected=args.portable_build_result_sha256)
    parent = json.loads(raw)
    home = args.portable_build_result.parent
    selected = PARENT_PROFILES[args.parent_profile]
    native_binding = None
    if args.parent_profile == "native-development-v1":
        policy_info, contract, headers_home, native_binding = native_parent_inputs(
            base, args, parent, raw, home, selected)
        parent_artifact = parent["bootstrap"]
    else:
        require(parent.get("completed") is True and parent.get("recipe_sha256") == selected["recipe_sha256"]
                and parent.get("derived_source_sha256") == selected["source_sha256"]
                and parent.get("candidate_policy", {}).get("sha256") == selected["policy_sha256"]
                and parent["candidate_policy"].get("size") == selected["policy_bytes"]
                and parent.get("runtime_observation_contract", {}).get("option_required") is False
                and parent["runtime_observation_contract"].get("absent_option_changes_printk_or_audit_settings") is False,
                "completed portable policy/bootstrap input required")
        policy_info, contract = parent["candidate_policy"], parent["runtime_observation_contract"]
        headers_home, parent_artifact = home / "headers", parent["artifact"]
    source = base.ordinary(home / "early_init.c", expected=selected["source_sha256"], bound=128 * 1024)
    old_elf = base.ordinary(home / "early-init", expected=selected["elf_sha256"], bound=1024 * 1024)
    require(len(old_elf) == 72528 and parent_artifact["sha256"] == selected["elf_sha256"]
            and parent_artifact["path"] == str(home / "early-init"), "parent artifact differs")
    compiler = Path("/usr/bin/aarch64-linux-gnu-gcc")
    base.ordinary(compiler.resolve(strict=True), expected=base.COMPILER_SHA, bound=16 * 1024**2)
    package_text = base.command(["/usr/bin/dpkg-query", "-W", "-f=${Package}\t${Version}\n", *base.PACKAGES])
    require(dict(line.split("\t", 1) for line in package_text.splitlines()) == base.PACKAGES,
            "qualified cross toolchain changed")
    fragment_path = Path(__file__).with_name("early_suppliers.inc")
    fragment = base.ordinary(fragment_path, bound=32 * 1024)
    derived = derive_source(source, fragment, args.parent_profile)
    headers = {}
    for name, (size, digest) in HEADER_PINS.items():
        data = base.ordinary(headers_home / name, expected=digest, bound=128 * 1024)
        require(len(data) == size, "header size differs: " + name)
        headers[name] = data
    base.fresh_directory(args.work)
    result = {"schema": "tb371fc-early-suppliers-build-v1", "completed": False,
              "started_utc": datetime.now(timezone.utc).isoformat(),
              "scope": "source derivation and compilation only; no guest or module execution",
              "recipe_sha256": sha(Path(__file__).read_bytes()),
              "parent_build_result": {"path": str(args.portable_build_result), "bytes": len(raw), "sha256": sha(raw)},
              "parent_profile": args.parent_profile,
              "parent_recipe_sha256": selected["recipe_sha256"],
              "parent_source_sha256": selected["source_sha256"], "parent_elf_sha256": selected["elf_sha256"],
              "derived_source_sha256": sha(derived), "fragment": {"bytes": len(fragment), "sha256": sha(fragment)},
              "marker": MARKER, "candidate_policy": policy_info,
              "runtime_observation_contract": contract,
              "suppliers": list(SUPPLIERS), "generic_virt_action": "skip",
              "native_action": "normal kmod after Enforcing policy and complete relabel, before systemd",
              "failure_diagnostics": "best-effort /dev/kmsg mirror; original stderr and exit failure preserved",
              "module_inventory": "actual modules.dep/modules.builtin; no fixed module count",
              "hardware_tested": False, "runtime_executed": False}
    if native_binding:
        result["native_media_binding"] = native_binding
    try:
        for name, data in headers.items():
            path = args.work / "headers" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            base.write_new(path, data)
        native = args.work / "early_init.c"
        elf = args.work / "early-init"
        base.write_new(native, derived)
        argv = [str(compiler), "-std=gnu11", "-O2", "-g0", "-D_FORTIFY_SOURCE=3", "-fPIE",
                "-fstack-protector-strong", "-fno-ident", "-Wall", "-Wextra", "-Werror",
                "-I", str(args.work / "headers"), str(native), "-pie",
                "-Wl,--build-id=sha1,-z,relro,-z,now,--no-undefined", "-ldl", "-o", str(elf)]
        import os
        proc = subprocess.run(argv, capture_output=True, timeout=60,
                              env=dict(os.environ, SOURCE_DATE_EPOCH="1795392000", LC_ALL="C"))
        result.update(command=argv, compile_exit_code=proc.returncode)
        base.write_new(args.work / "compiler.stdout", proc.stdout)
        base.write_new(args.work / "compiler.stderr", proc.stderr)
        require(proc.returncode == 0, "early supplier compiler failed")
        binary = base.ordinary(elf, bound=1024 * 1024)
        require(binary[:7] == b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HH", binary, 16) == (3, 183),
                "expected AArch64 PIE")
        dynamic = base.command(["/usr/bin/readelf", "-d", str(elf)])
        program = base.command(["/usr/bin/readelf", "-l", str(elf)])
        needed = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic)
        interpreter = re.findall(r"Requesting program interpreter: ([^\]]+)", program)
        require(needed == ["libc.so.6", "ld-linux-aarch64.so.1"]
                and interpreter == ["/lib/ld-linux-aarch64.so.1"]
                and "(RPATH)" not in dynamic and "(RUNPATH)" not in dynamic, "runtime closure changed")
        elf.chmod(0o755)
        result["artifact"] = {"path": str(elf), "bytes": len(binary), "sha256": sha(binary),
                              "mode": 0o755, "needed": needed, "interpreter": interpreter[0]}
        # The unchanged tmpfs handoff checks /init's exact byte length. Bind a
        # matching V2 waiter with only that one constant changed, preserving its
        # PID1, old-root cleanup, shape, ownership, context and timeout checks.
        waiter_original = base.ordinary(args.repo / WAITER_SOURCE, expected=WAITER_SOURCE_SHA)
        waiter_source = derive_waiter(waiter_original, len(binary))
        waiter_c, waiter_elf = args.work / "wait_and_exec.c", args.work / "init.tmpfs-wait"
        base.write_new(waiter_c, waiter_source)
        waiter_argv = [str(compiler), "-std=gnu11", "-O2", "-g0", "-D_FORTIFY_SOURCE=3", "-fPIE",
                       "-fstack-protector-strong", "-fno-ident", "-Wall", "-Wextra", "-Werror",
                       str(waiter_c), "-pie", "-Wl,--build-id=sha1,-z,relro,-z,now,--no-undefined",
                       "-o", str(waiter_elf)]
        proc = subprocess.run(waiter_argv, capture_output=True, timeout=60,
                              env=dict(os.environ, SOURCE_DATE_EPOCH="1795392000", LC_ALL="C"))
        result["waiter_compile"] = {"command": waiter_argv, "exit_code": proc.returncode}
        base.write_new(args.work / "waiter-compiler.stdout", proc.stdout)
        base.write_new(args.work / "waiter-compiler.stderr", proc.stderr)
        require(proc.returncode == 0, "matching tmpfs waiter compiler failed")
        waiter_elf.chmod(0o755)
        base.ordinary(args.repo / WAITER_RECIPE, expected=WAITER_RECIPE_SHA)
        spec = importlib.util.spec_from_file_location("fixed_waiter_elf_inspector", args.repo / WAITER_RECIPE)
        waiter_base = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(waiter_base)
        inspected = waiter_base.inspect(waiter_elf)
        result["waiter"] = {"path": str(waiter_elf), "bytes": inspected["size"],
                           "sha256": inspected["sha256"], "mode": 0o755,
                           "interpreter": inspected["interpreter"], "needed": inspected["needed"],
                           "original_source_sha256": WAITER_SOURCE_SHA,
                           "original_elf_sha256": WAITER_ELF_SHA, "source_sha256": sha(waiter_source),
                           "target_init": {"bytes": len(binary), "sha256": sha(binary)},
                           "only_source_change": "HELPER_SIZE 72528 -> " + str(len(binary))}
        base.ordinary(args.repo / WAITER_SOURCE, expected=WAITER_SOURCE_SHA)
        base.ordinary(waiter_c, expected=sha(waiter_source))
        base.ordinary(args.portable_build_result, expected=sha(raw))
        base.ordinary(home / "early_init.c", expected=selected["source_sha256"])
        base.ordinary(home / "early-init", expected=selected["elf_sha256"])
        base.ordinary(fragment_path, expected=sha(fragment))
        if native_binding:
            for field in ("media_receipt", "kernel", "initrd"):
                item = native_binding[field]
                base.ordinary(Path(item["path"]), expected=item["sha256"], bound=64 * 1024**2)
        result["inputs_unchanged"] = True
        result["completed"] = True
    except Exception as error:
        result["error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        base.write_new(args.work / "build-result.json", (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--portable-build-result", "--parent-build-result", type=Path, required=True)
    parser.add_argument("--portable-build-result-sha256", required=True)
    parser.add_argument("--parent-profile", choices=sorted(PARENT_PROFILES), default="portable-v1")
    parser.add_argument("--native-media-result", type=Path,
                        help="exact paired-media receipt; required only for native-development-v1")
    parser.add_argument("--work", type=Path, required=True)
    result = build(parser.parse_args())
    print(json.dumps(result, sort_keys=True), flush=True)
    sys.exit(0 if result["completed"] else 1)
