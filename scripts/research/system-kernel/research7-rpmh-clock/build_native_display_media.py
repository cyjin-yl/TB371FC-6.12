#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build paired native media from independent source files and a sealed root.

No existing initramfs archive is opened. The retained tree was used only to
establish the reviewed whitelist, whose payloads come from Fedora, tracked
sources, explicit generated text and the newly qualified kernel/module build.
The ordinary ext4 output is a fresh copy of the qualified, already labelled
root. Only its active R7 files are replaced; historical other-release content
is outside this new contract. This program does not boot or mount an image.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
PREFIX = "usr/lib/modules/" + RELEASE + "/"
META = "usr/share/tb371fc/" + RELEASE + "/"
FEDORA = Path("/work/fedora-system-integration-v1/rootfs")
ANCESTOR = Path("/work/fedora-r7-system-oomd-journal-cf805-01")
ROOT_IMAGE = ANCESTOR / "fedora45-research7-rpmh-clock.ext4"
POLICY = Path("/work/selinux-oomd-journal-cf805-20261129/build-001/candidate/etc/selinux/targeted/policy/policy.35")
POLICY_SHA = "250a1e13c712ac62ec60638fd208062cb1164a809a5e12b3cb6f85206b698f75"
HISTORICAL_ROOT_SHA = "2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21"
WHITELIST_SHA = '05ba45b3633167f7f02b760587123cb6550a472ab79801effe12cd48b59d0352'
CONSTRUCTOR_SHA = "2445ba21835251870fdcdd0a813dc1f4d22cd36fc6bbd8cbc816e95e557be003"
SUPPLIER_RECIPE_SHA = "33503b8474fb580d7c3148d835351ad5ec72e0b1e6cdbd736b988c554c1333c9"
PROOT = Path("/work/fedora-proot-src/src/proot")
QEMU = Path("/usr/bin/qemu-aarch64")
HOST_LIBS = "/work/fedora-host-tools/unpacked/usr/lib/x86_64-linux-gnu"
NATIVE_DTB = Path("/work/native-pgtable-diagnostic-cf805-01/inputs/gpucc-rpmh-cx-parent-cf805-01/board-model-geni-console-rpmh-cx-v1.dtb")
NATIVE_DTB_ID = {"bytes": 126965, "sha256": "e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1"}
INDEX_NAMES = {"modules.alias", "modules.alias.bin", "modules.builtin", "modules.builtin.alias.bin",
               "modules.builtin.bin", "modules.builtin.modinfo", "modules.dep", "modules.dep.bin",
               "modules.devname", "modules.order", "modules.softdep", "modules.symbols",
               "modules.symbols.bin", "modules.weakdep"}
CANCELLED = None


def require(value, message):
    if not value:
        raise ValueError(message)


def identity(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode), "ordinary source required: " + str(path))
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"bytes": st.st_size, "sha256": digest}


def pin(path, expected):
    actual = identity(path)
    require(actual["sha256"] == (expected if isinstance(expected, str) else expected["sha256"])
            and (isinstance(expected, str) or actual["bytes"] == expected["bytes"]),
            "source identity differs: " + str(path))
    return actual


def relative(name):
    require(isinstance(name, str) and bool(re.fullmatch(r"[A-Za-z0-9_./+@,-]+", name)),
            "unsupported path characters")
    path = PurePosixPath(name)
    require(path.parts and not path.is_absolute() and str(path) == name and
            all(part not in ("", ".", "..") for part in path.parts), "noncanonical relative path")
    return path


def command_path(path):
    value = str(path)
    require(value.startswith("/") and bool(re.fullmatch(r"/[A-Za-z0-9_./+@,-]+", value))
            and ".." not in PurePosixPath(value).parts and str(PurePosixPath(value)) == value, "unsafe command path")
    return value


def under(root, name):
    relative(name)
    result = root / name
    parent = result.parent
    while parent != root:
        if parent.exists() or parent.is_symlink():
            require(parent.is_dir() and not parent.is_symlink(), "symlink parent: " + str(parent))
        parent = parent.parent
    require(not result.is_symlink(), "symlink destination: " + str(result))
    return result


def source(root, name):
    relative(name)
    path = root / name
    require(path.resolve(strict=True).is_relative_to(root.resolve(strict=True)),
            "source escapes its root")
    require(path.resolve(strict=True) == path, "source must use resolved ordinary path")
    return path


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, sort_keys=True, indent=2)
        f.write("\n")


def stamp(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode), "ordinary image required")
    return {"device": st.st_dev, "inode": st.st_ino, "bytes": st.st_size,
            "mtime_ns": st.st_mtime_ns, "ctime_ns": st.st_ctime_ns}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Runner:
    def __init__(self, work, record):
        self.work, self.record, self.index = work, record, 0

    def run(self, name, argv, *, input_data=None, env=None, timeout=1800, cwd=None,
            stdout_path=None, read_output=True, output_limit=64 * 1024**2):
        global CANCELLED
        require(CANCELLED is None, "construction cancelled")
        self.index += 1
        stem = "%03d-%s" % (self.index, name)
        row = {"name": name, "argv": [str(x) for x in argv],
               "started_utc": datetime.now(timezone.utc).isoformat()}
        self.record["commands"].append(row)
        print(json.dumps({"phase": name, "started_utc": row["started_utc"]}), flush=True)
        stdout_path = stdout_path or self.work / (stem + ".stdout")
        require(stdout_path.parent == self.work, "command output must be in its new work directory")
        input_stream = None
        if input_data is not None:
            require(len(input_data) <= 4 * 1024**2, "bounded command input required")
            input_path = self.work / (stem + ".stdin")
            with input_path.open("xb") as stream:
                stream.write(input_data)
            input_stream = input_path.open("rb")
            row["stdin"] = identity(input_path)
        with stdout_path.open("xb") as out, (self.work / (stem + ".stderr")).open("xb") as err:
            proc = subprocess.Popen(row["argv"], stdin=input_stream if input_stream else subprocess.DEVNULL,
                                    stdout=out, stderr=err, cwd=cwd, env=env, start_new_session=True)
            row["pid"] = proc.pid
            try:
                if input_stream is not None:
                    input_stream.close()
                deadline = time.monotonic() + timeout
                while proc.poll() is None:
                    require(CANCELLED is None, "construction cancelled")
                    require(time.monotonic() < deadline, "command deadline exceeded")
                    require(shutil.disk_usage(self.work).free >= 5 * 1024**3,
                            "five GiB free-space floor reached")
                    require(out.tell() <= output_limit and err.tell() <= 64 * 1024**2, "command log limit reached")
                    time.sleep(.2)
                row["exit_code"] = proc.wait()
                row["child_reaped"] = True
            except BaseException:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
                row["exit_code"], row["child_reaped"] = proc.returncode, True
                raise
        row["finished_utc"] = datetime.now(timezone.utc).isoformat()
        require(row["exit_code"] == 0, "command failed: " + name)
        return stdout_path.read_bytes() if read_output else stdout_path


def copy_checked(src, dst, expected, mode=None):
    pin(src, expected)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as source_file, dst.open("xb") as output:
        shutil.copyfileobj(source_file, output)
    dst.chmod(mode if mode is not None else stat.S_IMODE(src.stat().st_mode))
    require(identity(dst) == pin(src, expected), "copy readback differs")


def inspect_stat(text):
    inode = re.search(r"Inode: (\d+)\s+Type: regular\s+Mode:\s+([0-7]+)", text)
    owner = re.search(r"User:\s+(\d+)\s+Group:\s+(\d+).*Size:\s+(\d+)", text)
    links = re.search(r"Links:\s+(\d+)", text)
    attrs = re.findall(r"^  ([A-Za-z0-9_.-]+) \((\d+)\)", text, re.M)
    require(inode and owner and links and links[1] == "1", "single ordinary inode required")
    require(len(attrs) == 1 and attrs[0][0] == "security.selinux",
            "exactly one SELinux xattr required")
    length = int(attrs[0][1])
    require(1 < length < 256, "bounded SELinux context required")
    return {"inode": int(inode[1]), "mode": int(inode[2], 8), "uid": int(owner[1]),
            "gid": int(owner[2]), "bytes": int(owner[3]), "context_bytes": length}


def validate_context(value, declared_length):
    require(1 < declared_length < 256 and len(value) == declared_length
            and value.endswith(b"\0") and b"\0" not in value[:-1],
            "complete single NUL-terminated context required")
    require(re.fullmatch(rb"[A-Za-z0-9_:.,-]+\x00", value) is not None,
            "unsupported context representation")


def debug_blocks(raw):
    text = raw.decode("utf-8", "strict")
    chunks = re.split(r"(?m)^debugfs: ", text)
    result = {}
    require(not chunks[0].strip(), "unexpected debugfs prologue")
    for chunk in chunks[1:]:
        command, _, body = chunk.partition("\n")
        require(command not in result, "duplicate debugfs command")
        result[command] = body
    return result


def module_directories(names):
    directories = {PREFIX.rstrip("/")}
    for name in names:
        require(name.startswith(PREFIX), "module name outside active release")
        parent = PurePosixPath(name).parent
        while str(parent).startswith(PREFIX):
            directories.add(str(parent))
            parent = parent.parent
    return sorted(directories)


def parse_module_listing(blocks, expected):
    found_files, found_dirs = set(), set()
    for name in module_directories(expected):
        command = "ls -p /" + name
        require(command in blocks, "module directory listing missing")
        for line in blocks[command].splitlines():
            if not line:
                continue
            fields = line.split("/")
            require(len(fields) >= 7 and fields[0] == "" and fields[1].isdigit(), "malformed directory listing")
            leaf = fields[5]
            if leaf in (".", "..", ""):
                continue
            relative(leaf)
            require("/" not in leaf, "bad directory member")
            mode = int(fields[2], 8)
            child = name + "/" + leaf
            if stat.S_ISDIR(mode):
                found_dirs.add(child)
            else:
                require(stat.S_ISREG(mode), "nonordinary active module member")
                found_files.add(child)
    require(found_files == set(expected), "active module file namespace differs")
    require(found_dirs == set(module_directories(expected)) - {PREFIX.rstrip("/")},
            "active module directory namespace differs")
    return {"files": len(found_files), "directories": len(found_dirs) + 1}


def expected_archive_map(manifest, qualified_modules, generated_indexes):
    expected = {".": {"kind": "directory", "mode": stat.S_IFDIR | 0o755}}
    def add(name, item):
        relative(name)
        require(name not in expected, "duplicate expected archive path")
        expected[name] = item
    for name, mode in manifest["directories"]:
        add(name, {"kind": "directory", "mode": stat.S_IFDIR | mode})
    module_files = {PREFIX + name for name in manifest["initrd_module_paths"]} | {PREFIX + name for name in INDEX_NAMES}
    for name in ["usr/lib/modules", *module_directories(module_files)]:
        add(name, {"kind": "directory", "mode": stat.S_IFDIR | 0o755})
    for name, mode, kind, original, size, digest in manifest["files"]:
        add(name, {"kind": "regular", "mode": stat.S_IFREG | mode, "size": size, "sha256": digest})
    for name in manifest["initrd_module_paths"]:
        item = qualified_modules[name]
        require(item["mode"] == 0o600, "qualified module mode differs")
        add(PREFIX + name, {"kind": "regular", "mode": stat.S_IFREG | 0o600,
                            "size": item["bytes"], "sha256": item["sha256"]})
    require(set(generated_indexes) == INDEX_NAMES, "index namespace differs")
    for name, item in generated_indexes.items():
        add(PREFIX + name, {"kind": "regular", "mode": stat.S_IFREG | 0o600,
                            "size": item["bytes"], "sha256": item["sha256"]})
    for name, target in manifest["symlinks"]:
        add(name, {"kind": "symlink", "mode": stat.S_IFLNK | 0o777, "target": target})
    return expected


def verify_archive_map(parsed, expected):
    require(parsed.records == len(parsed.entries) and set(parsed.entries) == set(expected),
            "exact new archive path set required")
    for name, wanted in expected.items():
        actual = parsed.entries[name]  # No symlink resolution for a regular payload.
        require(actual["kind"] == wanted["kind"] and actual["mode"] == wanted["mode"]
                and actual["uid"] == 0 and actual["gid"] == 0, "archive metadata differs: " + name)
        if wanted["kind"] == "regular":
            require(actual["nlink"] == 1 and actual["size"] == wanted["size"]
                    and actual["stored_size"] == wanted["size"] and actual["sha256"] == wanted["sha256"],
                    "archive payload differs: " + name)
        elif wanted["kind"] == "symlink":
            require(actual["nlink"] == 1 and actual["target"] == wanted["target"],
                    "archive symlink differs: " + name)
        else:
            require(actual["size"] == 0, "nonempty archive directory")
    return {"paths": len(expected), "regular_files": sum(v["kind"] == "regular" for v in expected.values()),
            "all_owner_ids_zero": True, "modes_types_and_links_exact": True}


def prepare_initramfs(args, manifest, bootstrap, runner, work):
    tree = work / "initramfs-tree"
    tree.mkdir(mode=0o755)
    tree.chmod(0o755)
    for name, mode in manifest["directories"]:
        destination = under(tree, name)
        destination.mkdir(parents=True, exist_ok=True)
        destination.chmod(mode)
    records = {}
    for name, mode, kind, original, size, digest in manifest["files"]:
        dst = under(tree, name)
        expected = {"bytes": size, "sha256": digest}
        if kind == "cache":
            continue
        if kind == "literal":
            data = original.encode()
            require(len(data) == size and hashlib.sha256(data).hexdigest() == digest, "literal differs")
            with dst.open("xb") as f:
                f.write(data)
            dst.chmod(mode)
        else:
            roots = {"fedora": FEDORA, "repo": args.repo, "bootstrap": args.bootstrap_work}
            src = POLICY if kind == "policy" else source(roots[kind], original)
            copy_checked(src, dst, expected, mode)
        records[name] = {"source_kind": kind, **identity(dst)}
    # Create symlinks only after all ordinary files; no source or destination
    # file I/O can traverse a symlink supplied by the layout.
    for name, target in manifest["symlinks"]:
        relative(name)
        require(isinstance(target, str) and "\n" not in target and "\0" not in target,
                "invalid symbolic link")
        dst = under(tree, name)
        require(not os.path.lexists(dst), "symbolic link path already occupied")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(target)
    runner.run("target-ldconfig", [QEMU, FEDORA / "usr/sbin/ldconfig", "-X", "-r", tree], timeout=180)
    cache_row = next(row for row in manifest["files"] if row[0] == "etc/ld.so.cache")
    pin(tree / cache_row[0], {"bytes": cache_row[4], "sha256": cache_row[5]})
    records[cache_row[0]] = {"source_kind": "fresh-target-ldconfig", **identity(tree / cache_row[0])}
    save(work / "initramfs-sources.json", records)
    return tree


def depmod(root, runner, name):
    env = dict(os.environ, LD_LIBRARY_PATH=HOST_LIBS, SYSTEMD_OFFLINE="1",
               PYTHONDONTWRITEBYTECODE="1", TMPDIR="/var/tmp")
    runner.run(name, [PROOT, "-0", "-r", FEDORA, "-q", QEMU,
                     "-b", str(root) + ":/tb371fc-new-media", "-b", "/dev/null",
                     "-b", "/dev/zero", "-b", "/dev/random", "-b", "/dev/urandom",
                     "-w", "/", "/usr/sbin/depmod", "-a", "-b", "/tb371fc-new-media", RELEASE],
               env=env, timeout=300)


def pack(tree, work, runner, archive):
    early = work / "empty-early-root"
    early.mkdir(mode=0o755)
    early.chmod(0o755)
    archives = []
    for name, directory in (("early", early), ("main", tree)):
        paths = ["."] + ["./" + p.relative_to(directory).as_posix() for p in sorted(directory.rglob("*"))]
        destination = work / (name + ".cpio")
        runner.run("pack-" + name, ["cpio", "--null", "-o", "-H", "newc", "--owner", "0:0", "--quiet"],
                   input_data=("\0".join(paths) + "\0").encode(), cwd=directory, timeout=180,
                   stdout_path=destination, read_output=False, output_limit=256 * 1024**2)
        archives.append(destination)
    compressed = work / "new-main.cpio.gz"
    runner.run("gzip-new-main", ["gzip", "-n", "-c", archives[1]], timeout=180,
               stdout_path=compressed, read_output=False)
    image = work / "initramfs-native-display.img"
    with image.open("xb") as f:
        for path in (archives[0], compressed):
            with path.open("rb") as source_file:
                shutil.copyfileobj(source_file, f)
    # This parser is given only the newly generated bytes above.
    parsed = archive.parse_image(archive.load_legacy(HERE.parents[3]), image.read_bytes())
    return image, parsed


def replace_image(work, overlay, replacements, expected_payloads, runner, record):
    image = work / "fedora45-native-display.ext4"
    original_stamp = stamp(ROOT_IMAGE)
    require(original_stamp["bytes"] == 4 * 1024**3 and not os.path.lexists(image),
            "fresh ordinary 4-GiB root output required")
    pre, post = work / "source-inodes", work / "new-inodes"
    pre.mkdir(); post.mkdir()
    require(set(replacements) == set(expected_payloads), "replacement expectations differ")
    paths = sorted(replacements)
    for name in paths:
        relative(name)
        pin(replacements[name], expected_payloads[name])
    inspect_commands = ["stat /" + name for name in paths]
    module_paths = [name for name in paths if name.startswith(PREFIX)]
    inspect_commands += ["ls -p /" + name for name in module_directories(module_paths)]
    raw = runner.run("source-inodes", ["debugfs", "-f", "-", ROOT_IMAGE],
                     input_data=("\n".join(inspect_commands) + "\n").encode(), timeout=180)
    blocks = debug_blocks(raw)
    namespace = parse_module_listing(blocks, module_paths)
    original = {name: inspect_stat(blocks["stat /" + name]) for name in paths}
    commands = []
    for index, name in enumerate(paths):
        value = pre / ("%04d.selinux" % index)
        commands.append("ea_get -f " + command_path(value) + " /" + name + " security.selinux")
    runner.run("source-context-bytes", ["debugfs", "-f", "-", ROOT_IMAGE],
               input_data=("\n".join(commands) + "\n").encode(), timeout=180)
    for index, name in enumerate(paths):
        value = (pre / ("%04d.selinux" % index)).read_bytes()
        validate_context(value, original[name]["context_bytes"])
    runner.run("copy-root-image", ["cp", "--no-clobber", "--reflink=auto", "--sparse=always",
                                  "--preserve=mode,timestamps", ROOT_IMAGE, image], timeout=1800)
    require(stamp(ROOT_IMAGE) == original_stamp and
            (image.stat().st_dev, image.stat().st_ino) != (ROOT_IMAGE.stat().st_dev, ROOT_IMAGE.stat().st_ino),
            "source changed or output aliases source")
    record["copied_base_verification"] = pin(image, HISTORICAL_ROOT_SHA)
    record["copied_base_verified_before_any_image_write"] = True
    commands = []
    for index, name in enumerate(paths):
        src = replacements[name]
        command_path(src); relative(name)
        meta = original[name]
        commands += ["rm /" + name, "write " + str(src) + " /" + name,
                     "set_inode_field /" + name + " mode " + "0" + format(stat.S_IFREG | meta["mode"], "o"),
                     "set_inode_field /" + name + " uid " + str(meta["uid"]),
                     "set_inode_field /" + name + " gid " + str(meta["gid"]),
                     "ea_set -f " + str(pre / ("%04d.selinux" % index)) + " /" + name + " security.selinux"]
    runner.run("write-owned-root-image", ["debugfs", "-w", "-f", "-", image],
               input_data=("\n".join(commands) + "\n").encode(), timeout=600)
    commands = []
    for index, name in enumerate(paths):
        commands += ["stat /" + name,
                     "dump /" + name + " " + str(post / ("%04d.payload" % index)),
                     "ea_get -f " + str(post / ("%04d.selinux" % index)) + " /" + name + " security.selinux"]
    commands += ["ls -p /" + name for name in module_directories(module_paths)]
    raw = runner.run("readback-owned-root-image", ["debugfs", "-f", "-", image],
                     input_data=("\n".join(commands) + "\n").encode(), timeout=600)
    blocks = debug_blocks(raw)
    require(parse_module_listing(blocks, module_paths) == namespace, "active namespace changed")
    checked = {}
    for index, name in enumerate(paths):
        wanted, current = original[name], inspect_stat(blocks["stat /" + name])
        require(all(wanted[k] == current[k] for k in ("mode", "uid", "gid", "context_bytes")),
                "inode metadata not preserved: " + name)
        require((pre / ("%04d.selinux" % index)).read_bytes() ==
                (post / ("%04d.selinux" % index)).read_bytes(), "raw SELinux context changed: " + name)
        expected = expected_payloads[name]
        pin(replacements[name], expected)
        require(pin(post / ("%04d.payload" % index), expected) == expected and
                current["bytes"] == expected["bytes"], "image payload readback differs")
        checked[name] = {**expected, "mode": current["mode"], "uid": current["uid"], "gid": current["gid"],
                         "security_selinux": identity(post / ("%04d.selinux" % index))}
    runner.run("root-fsck", ["/usr/sbin/e2fsck", "-fn", image], timeout=600)
    label = runner.run("root-label", ["/usr/sbin/blkid", "-p", "-s", "LABEL", "-o", "value", image]).decode().strip()
    require(label == "tb371fc-r7-f45", "new root image label differs")
    require(stamp(ROOT_IMAGE) == original_stamp, "source root image changed")
    save(work / "root-replacements.json", checked)
    record["base_root"] = {"path": str(ROOT_IMAGE), "stat_before_and_after": original_stamp,
                           "historical_sha256": HISTORICAL_ROOT_SHA,
                           "historical_hash_window_utc": ["2026-11-29T15:19:40.271301Z", "2026-11-29T15:19:51.819214Z"],
                           "source_full_hash_recomputed": False}
    record["active_module_namespace"] = namespace
    record["root_replacements"] = identity(work / "root-replacements.json")
    return image


def build(args):
    global CANCELLED
    for directory in (args.repo, args.kernel_work, args.bootstrap_work, args.work.parent):
        require(directory.is_absolute() and directory.resolve(strict=True) == directory
                and directory.is_dir(), "canonical input directory required")
    require(args.repo == HERE.parents[3], "repo must contain this executed helper")
    require(args.work.parent == Path("/work") and args.work.name.startswith("native-display-media-")
            and not os.path.lexists(args.work), "fresh /work/native-display-media-* required")
    command_path(args.work)
    require(shutil.disk_usage(args.work.parent).free >= 8 * 1024**3, "eight GiB construction space required")
    pin(HERE / "native-display-initramfs-sources.json", WHITELIST_SHA)
    pin(HERE / "build_rpmh_rootfs.py", CONSTRUCTOR_SHA)
    pin(HERE / "build_early_suppliers.py", SUPPLIER_RECIPE_SHA)
    constructor = load(HERE / "build_rpmh_rootfs.py", "native_media_qualified_kernel")
    pin(HERE / "derive_early_suppliers_initrd.py", "f3396fc9806cbf637025e03055ed75d613fdf24b91437fa300610ac99f6162a5")
    archive = load(HERE / "derive_early_suppliers_initrd.py", "native_media_new_archive_only")
    build_info, contract = constructor.qualify_kernel(args.repo, args.kernel_work, args.build_result_sha256,
                                                     native_display=True)
    require(build_info["module_count"] == 84, "native display 84-module profile required")
    manifest = json.loads((HERE / "native-display-initramfs-sources.json").read_text())
    pin(FEDORA.parent / "fedora-system-integration.json", manifest["fedora_source_receipt"])
    for name, wanted in manifest["historical_layout_receipts"].items():
        pin(ANCESTOR / name, wanted)  # JSON metadata only, never its referenced archives.
    pin(args.bootstrap_work / "build-result.json", args.bootstrap_result_sha256)
    bootstrap = json.loads((args.bootstrap_work / "build-result.json").read_text())
    require(bootstrap.get("completed") is True and bootstrap.get("inputs_unchanged") is True
            and bootstrap.get("parent_profile") == "oomd-journal-v1"
            and bootstrap.get("recipe_sha256") == SUPPLIER_RECIPE_SHA
            and bootstrap.get("candidate_policy", {}).get("sha256") == POLICY_SHA,
            "qualified independently compiled early supplier bootstrap required")
    for member, field, filename in [("init", "artifact", "early-init"), ("init.tmpfs-wait", "waiter", "init.tmpfs-wait")]:
        row = next(row for row in manifest["files"] if row[0] == member)
        wanted = {"bytes": row[4], "sha256": row[5]}
        actual = pin(args.bootstrap_work / filename, wanted)
        require({key: bootstrap[field][key] for key in ("bytes", "sha256")} == actual
                and bootstrap[field]["path"] == str(args.bootstrap_work / filename),
                "bootstrap receipt artifact binding differs")
    pin(args.bootstrap_work / "early_init.c", bootstrap["derived_source_sha256"])
    pin(args.bootstrap_work / "wait_and_exec.c", bootstrap["waiter"]["source_sha256"])
    pin(POLICY, POLICY_SHA)
    pin(NATIVE_DTB, NATIVE_DTB_ID)
    pin(PROOT, "313e45ea76e65687f543c18d873216310969ec204390e2d817bec263d7b3168f")
    pin(QEMU, "73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943")
    args.work.mkdir(mode=0o700)
    record = {"schema": "tb371fc-native-display-media-v1", "complete": False,
              "started_utc": datetime.now(timezone.utc).isoformat(), "commands": [],
              "recipe": identity(Path(__file__)), "source_whitelist": identity(HERE / "native-display-initramfs-sources.json"),
              "kernel_build": {"path": str(args.kernel_work / "build-result.json"), **identity(args.kernel_work / "build-result.json")},
              "bootstrap_build": {"path": str(args.bootstrap_work / "build-result.json"), **identity(args.bootstrap_work / "build-result.json")},
              "required_kernel_arguments": ["rdinit=/init.tmpfs", "rd.tb371fc.tmpfs-root=1",
                                            "rd.tb371fc.early-selinux=1", "module.sig_enforce=1", "enforcing=1"],
              "module_signature_runtime_verified": False, "guest_executed": False,
              "old_initramfs_archives_read": False, "old_native_acceptance_inherited": False}
    runner = Runner(args.work, record)
    started = time.monotonic()
    def cancelled(number, unused):
        global CANCELLED
        CANCELLED = number
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, cancelled)
    try:
        tree = prepare_initramfs(args, manifest, bootstrap, runner, args.work)
        overlay = args.work / "root-replacements"
        overlay.mkdir()
        # Match the qualified Fedora usrmerge layout used by target depmod -b.
        (overlay / "lib").symlink_to("usr/lib")
        module_files, qualified_modules = {}, {}
        build_prefix = "modules/lib/modules/" + RELEASE + "/"
        for item in contract["kernel_files"]:
            require(item["path"].startswith(build_prefix), "unexpected installed module path")
            name = item["path"][len(build_prefix):]
            destination = under(overlay, PREFIX + name)
            copy_checked(args.kernel_work / item["path"], destination, item, item["mode"])
            module_files[name] = destination
            qualified_modules[name] = item
            if not name.endswith(".ko") or name in manifest["initrd_module_paths"]:
                copy_checked(destination, under(tree, PREFIX + name), item, item["mode"])
        require(sum(name.endswith(".ko") for name in module_files) == 84, "full new module set absent")
        require(set(manifest["initrd_module_paths"]) <= module_files.keys(), "included module absent")
        depmod(overlay, runner, "root-depmod")
        depmod(tree, runner, "initramfs-depmod")
        for module_root, wanted_modules in [(overlay, {name for name in module_files if name.endswith(".ko")}),
                                            (tree, set(manifest["initrd_module_paths"]))]:
            actual = set()
            for path in (module_root / PREFIX).rglob("*"):
                require(not path.is_symlink(), "unexpected module symlink")
                if path.is_file():
                    actual.add(path.relative_to(module_root / PREFIX).as_posix())
            require(actual == wanted_modules | INDEX_NAMES, "fresh module/index namespace differs")
        # depmod is not permitted to change signed modules or Kbuild metadata.
        for name, wanted in qualified_modules.items():
            pin(overlay / PREFIX / name, wanted)
            if not name.endswith(".ko") or name in manifest["initrd_module_paths"]:
                pin(tree / PREFIX / name, wanted)
        for name in ["usr/lib/modules", *module_directories({PREFIX + n for n in manifest["initrd_module_paths"]} | {PREFIX + n for n in INDEX_NAMES})]:
            (tree / name).chmod(0o755)
        for name in INDEX_NAMES:
            (tree / PREFIX / name).chmod(0o600)
        generated_indexes = {name: identity(tree / PREFIX / name) for name in INDEX_NAMES}
        expected_archive = expected_archive_map(manifest, qualified_modules, generated_indexes)
        initrd, parsed = pack(tree, args.work, runner, archive)
        record["archive_contract"] = verify_archive_map(parsed, expected_archive)
        inventory = archive.supplier_inventory(parsed)
        require(inventory["included_module_count"] == 24, "explicit 24-module initramfs closure required")
        included = {n[len(PREFIX):]: e for n,e in parsed.entries.items() if n.startswith(PREFIX) and n.endswith(".ko")}
        require(set(included) == set(manifest["initrd_module_paths"]), "new archive module namespace differs")
        for name, entry in included.items():
            require(entry["sha256"] == qualified_modules[name]["sha256"], "new archive module differs")
        expected_files = {row[0] for row in manifest["files"]} | {PREFIX + name for name in manifest["initrd_module_paths"]} | {PREFIX + name for name in INDEX_NAMES}
        require({name for name, entry in parsed.entries.items() if entry["kind"] == "regular"} == expected_files,
                "unknown regular payload in new initramfs")
        for name, _, _, _, size, digest in manifest["files"]:
            entry = parsed.regular(name)
            require(entry["size"] == size and entry["sha256"] == digest, "new archive source differs: " + name)
        root_module_names = sorted(p.relative_to(overlay).as_posix() for p in (overlay / PREFIX).rglob("*") if p.is_file())
        replacements = {name: overlay / name for name in root_module_names}
        artifacts = {"Image": "boot/Image-" + RELEASE, "kernel.config": "boot/config-" + RELEASE,
                     "System.map": "boot/System.map-" + RELEASE}
        artifacts.update({name: META + name for name in ["signing-cert.der", "kernel.btf", "Module.symvers", "kernel.release"]})
        for name, destination in artifacts.items():
            copy_checked(args.kernel_work / "artifacts" / name, under(overlay, destination), build_info["artifacts"][name])
            replacements[destination] = overlay / destination
        for name, source_name in [("research7-build.json", "build-result.json"), ("module-signatures.json", "module-signatures.json"),
                                  ("module-abi.json", "module-abi.json"), ("source-manifest.json", "source-inventory.json")]:
            src, dst = args.kernel_work / source_name, under(overlay, META + name)
            copy_checked(src, dst, identity(src)); replacements[META + name] = dst
        sums = "".join(identity(module_files[name])["sha256"] + "  " + name + "\n" for name in sorted(module_files) if name.endswith(".ko"))
        sums_path = under(overlay, META + "modules.SHA256SUMS")
        with sums_path.open("x") as f:
            f.write(sums)
        replacements[META + "modules.SHA256SUMS"] = sums_path
        initrd_path = "boot/initramfs-" + RELEASE + ".img"
        replacements[initrd_path] = initrd
        runtime_path = "usr/share/tb371fc/runtime.json"
        runtime = json.loads((ANCESTOR / "runtime.json").read_text())
        runtime["input_profile"] = "r7-native-display-v1"
        runtime["previous_runtime_acceptance_inherited"] = False
        for name, src in replacements.items():
            if name in runtime["runtime_files"]:
                previous_digest = runtime["runtime_files"][name]
                require(isinstance(previous_digest, str) and re.fullmatch("[0-9a-f]{64}", previous_digest),
                        "runtime manifest must retain its path-to-digest schema")
                runtime["runtime_files"][name] = identity(src)["sha256"]
        runtime_destination = under(overlay, runtime_path)
        save(runtime_destination, runtime); replacements[runtime_path] = runtime_destination
        profile_path = "usr/share/tb371fc/system-profile.json"
        original_profile = json.loads((ANCESTOR / "system-profile.json").read_text())
        profile = dict(original_profile, input_profile="r7-native-display-v1", module_count=84,
                       kernel_image_sha256=build_info["artifacts"]["Image"]["sha256"],
                       kernel_btf_sha256=build_info["artifacts"]["kernel.btf"]["sha256"],
                       kernel_btf_size=build_info["artifacts"]["kernel.btf"]["bytes"],
                       public_signing_certificate_sha256=build_info["artifacts"]["signing-cert.der"]["sha256"],
                       early_bootstrap_sha256=bootstrap["artifact"]["sha256"],
                       early_bootstrap_expected_policy_size=3835480,
                       scope="Fresh native display construction; previous generic/native acceptance is not inherited",
                       historical_other_release_files_outside_contract=True)
        profile.pop("autofs_module_signature", None)
        profile.pop("staging_receipt_sha256", None)
        profile["runtime_manifest_sha256"] = identity(runtime_destination)["sha256"]
        profile_destination = under(overlay, profile_path)
        save(profile_destination, profile); replacements[profile_path] = profile_destination
        expected_payloads = {name: identity(src) for name, src in replacements.items()}
        for name, wanted in qualified_modules.items():
            require(expected_payloads[PREFIX + name] == {key: wanted[key] for key in ("bytes", "sha256")},
                    "root replacement no longer matches its qualified build")
        image = replace_image(args.work, overlay, replacements, expected_payloads, runner, record)
        require(constructor.qualify_kernel(args.repo, args.kernel_work, args.build_result_sha256,
                                          native_display=True)[0] == build_info, "kernel inputs changed")
        pin(NATIVE_DTB, NATIVE_DTB_ID)
        pin(args.bootstrap_work / "build-result.json", args.bootstrap_result_sha256)
        record.update(complete=True, image={"path": str(args.kernel_work / "artifacts/Image"), **build_info["artifacts"]["Image"], "stat": stamp(args.kernel_work / "artifacts/Image")},
                      initrd={"path": str(initrd), **identity(initrd), "stat": stamp(initrd)},
                      rootfs={"path": str(image), **identity(image), "stat": stamp(image), "label": "tb371fc-r7-f45"},
                      dtb={"path": str(NATIVE_DTB), **NATIVE_DTB_ID, "stat": stamp(NATIVE_DTB)},
                      public_signing_certificate=build_info["artifacts"]["signing-cert.der"],
                      root_module_count=84, initrd_inventory=inventory, policy_sha256=POLICY_SHA,
                      actual_native_dtb_unchanged=True)
    except BaseException as error:
        record["error"] = repr(error)
        raise
    finally:
        record.update(finished_utc=datetime.now(timezone.utc).isoformat(), elapsed_seconds=time.monotonic()-started)
        save(args.work / "media-result.json", record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--kernel-work", type=Path, required=True)
    parser.add_argument("--build-result-sha256", required=True)
    parser.add_argument("--bootstrap-work", type=Path, required=True)
    parser.add_argument("--bootstrap-result-sha256", required=True)
    parser.add_argument("--work", type=Path, required=True)
    build(parser.parse_args())
