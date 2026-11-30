#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Construct an R7 Fedora root/initrd from the fixed R5 Fedora base recipe.

Run only inside the established build container under the owner's original
heavy-job admission, after the exact R7 build receipt has passed. All output
is new ordinary files; this program does not boot, mount, flash or load modules.
The frozen R5/v9 inputs and archive/runtime acceptance gates remain unchanged.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone

RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
R5_RELEASE = "6.12.114-tb371fc-research5-services"
R6_RELEASE = "6.12.114-tb371fc-research6-tianma-off"
LABEL = "tb371fc-r7-f45"
PROFILE = "research7-rpmh-clock-fedora45-derived-v9"
BUILD_RECIPE_SHA = "0d43407751d4da3efd18e237094f4d0e7e11e085dc8f40901ea5bdaf7cb89b47"
PRE_DISPLAY_BUILD_RECIPE_SHA = "cca202ff01c1902274b9dd4a6bbaa502e9a16ca07abac45a8b760c372869ae22"
CURRENT_BUILD_RECIPE_SHA = "de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"
CONFIG_SHA = "cd721e940ae899b57296af7370615a1b135947cde2eb943818d001dab9556f7f"
NATIVE_CONSOLE_PROFILE = "r7-native-console-v1"
NATIVE_CONSOLE_CONFIG_SHA = "58e6fe28260aba83236eb5865963fad6f51dfa321414291adae75335f102cbb5"
NATIVE_CONSOLE_MODULE_PATHS_SHA = "99b56b0cc754b4c282de25d55c39e88d45a6526bae50b59a000d664e7e53a44f"
NATIVE_CONSOLE_FRAGMENT = {"bytes": 221, "sha256": "70b41d73891912fcfec232ae067e27ec03e196449b63a3295a9124b4ef86024d"}
NATIVE_CONSOLE_BUILTINS = tuple("kernel/drivers/interconnect/qcom/" + name + ".ko"
                              for name in ("icc-bcm-voter", "icc-rpmh",
                                           "interconnect_qcom", "qnoc-sm8250"))
NATIVE_DISPLAY_PROFILES = {False: "r7-native-display-v1", True: "r7-native-display-console-v1"}
NATIVE_DISPLAY_CONFIG_SHA = {
    False: "db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381",
    True: "cb51c1ccbe9a40259e457ffa555ca8c224025a9a57df0817aac4ee4cb114dae4",
}
NATIVE_DISPLAY_FRAGMENT = {'bytes': 391, 'sha256': '70f4f0c6f580a470e2ac44cd27d6b6a35fc10ac9b030f4bf5d9bd5c32f5203ef'}
NATIVE_DISPLAY_BUILTINS = (
    "kernel/drivers/regulator/qcom_usb_vbus-regulator.ko",
    "kernel/drivers/gpu/drm/bridge/aux-hpd-bridge.ko",
    "kernel/drivers/usb/typec/tcpm/tcpm.ko",
    "kernel/drivers/usb/typec/tcpm/qcom/qcom_pmic_tcpm.ko",
    "kernel/drivers/usb/typec/mux/fsa4480.ko",
    "kernel/drivers/usb/typec/mux/nb7vpq904m.ko",
    "kernel/drivers/usb/typec/altmodes/typec_displayport.ko",
)

NATIVE_PROBE_FILES = {
    "native_userspace_probe.py": {
        "target": "usr/libexec/tb371fc-native-userspace.py", "bytes": 7925,
        "sha256": "392e0d49ef9aec5d937f194c671f92b7085744827292d3c72cd59c17ef260e49"},
    "native_userspace_probe.service": {
        "target": "usr/lib/systemd/system/tb371fc-native-userspace.service", "bytes": 430,
        "sha256": "474b96da2c24a43ac4958224ffc2130e7cc03078083bef5ac38da1b1cad4aaed"},
}
NATIVE_PROBE_LINK = "etc/systemd/system/multi-user.target.wants/tb371fc-native-userspace.service"
NATIVE_PROBE_UNIT = "/usr/lib/systemd/system/tb371fc-native-userspace.service"
NATIVE_PROBE_SOURCE_DIR = "scripts/research/system-kernel/research7-rpmh-clock"
NATIVE_DTB_SHA = "af80b06f38b73ea42cb669a2897721ba7ecc5a99a8aa3d6d9c1e9ba132597730"
R6_BUILD_SHA = "f37fbe20624e7f49bdf09eeda28b536fe4da24f9379143efeac598da5a110cc7"
METADATA = {"modules.builtin", "modules.builtin.modinfo", "modules.order"}
ARTIFACTS = {"Image", "board.dtb", "kernel.config", "kernel.release", "System.map",
             "Module.symvers", "signing-cert.der", "kernel.btf"} | METADATA
FROZEN = {
    "scripts/research/rootfs/stage_r5_fedora.py": "4a4f8ea16a154b6ef2cfcb49766412c99df5d3ca3945cfc691841f3a8060fbfb",
    "scripts/research/rootfs/materialize_r5_fedora_recipe.py": "6f8a6755830d58219b06933edee000b3a8af7375805a289294647d045a479121",
    "scripts/research/rootfs/r5_system_common.py": "fd7839683e6fcee820c8eb20bc0414ce1157cf5978561ba63b9e02e64b257e1a",
    "scripts/research/boot_rootfs.py": "6bcfb231179f2c2495e45d93cd4b6503c7f6408c5901ce1898533d2e8ad8a806",
}
SUPPLIERS = {
    "kernel/drivers/regulator/qcom-rpmh-regulator.ko",
    "kernel/drivers/interconnect/qcom/qnoc-sm8250.ko",
    "kernel/drivers/interconnect/qcom/icc-rpmh.ko",
    "kernel/drivers/interconnect/qcom/icc-bcm-voter.ko",
    "kernel/drivers/interconnect/qcom/interconnect_qcom.ko",
}
POLICY = "ff65a5f262d917891e9c3b85283052e4cb9f6f3cb17e04ab8abf971d2a693798"
OLD_POLICY = "928dd639a610e600318f48db67e5724e85b93ae21a473199ac91e960775a5430"
BOOTSTRAP = "0bc3f0fbb814ece1133b16e36c6b3c402fbf5456d366fb99f4fe2783c87c1d14"
CANCEL_SIGNAL = None


def require(value, message):
    if not value:
        raise ValueError(message)


def construction_settings(native_console=False, native_display=False):
    require(type(native_console) is bool, "native-console must be a boolean")
    require(type(native_display) is bool, "native-display must be a boolean")
    return {"profile": NATIVE_DISPLAY_PROFILES[native_console] if native_display else
                       NATIVE_CONSOLE_PROFILE if native_console else "r7-rpmh-v1",
            "module_count": 80 if native_console else 84,
            "config_sha256": NATIVE_DISPLAY_CONFIG_SHA[native_console] if native_display else
                             NATIVE_CONSOLE_CONFIG_SHA if native_console else CONFIG_SHA,
            "suppliers": SUPPLIERS - set(NATIVE_CONSOLE_BUILTINS) if native_console else set(SUPPLIERS)}


def validate_build_profile(build, native_console=False, native_display=False):
    settings = construction_settings(native_console, native_display)
    if build.get("construction_profile") is None:
        require(not native_console and not native_display and
                build.get("recipe", {}).get("sha256") == BUILD_RECIPE_SHA,
                "exact completed R7 build required; historical builder only qualifies the 84-module profile")
    else:
        require(build.get("recipe", {}).get("sha256") in (PRE_DISPLAY_BUILD_RECIPE_SHA, CURRENT_BUILD_RECIPE_SHA)
                and build.get("construction_profile") == settings["profile"]
                and build.get("native_console_providers_builtin") is native_console
                and build.get("native_debug_uart_dtb_enabled") is False
                and build.get("newly_builtin_modules") == (list(NATIVE_CONSOLE_BUILTINS) if native_console else []),
                "explicit fresh R7 build profile differs")
        if build["recipe"]["sha256"] == CURRENT_BUILD_RECIPE_SHA:
            require(build.get("native_display_suppliers_builtin") is native_display
                    and build.get("newly_enabled_builtin_modules") ==
                    (list(NATIVE_DISPLAY_BUILTINS) if native_display else []),
                    "native display builtin identity differs")
        else:
            require(not native_display, "historical builder cannot supply the display profile")
    if native_display:
        require(build.get("inputs", {}).get("native_display_fragment") == NATIVE_DISPLAY_FRAGMENT,
                "native display fragment differs from the reviewed source")
    if native_console:
        require(build.get("inputs", {}).get("native_console_fragment") == NATIVE_CONSOLE_FRAGMENT,
                "native console fragment differs from the reviewed source")
    return settings


def install_native_probe(repo, root, staging):
    """Install before image creation/labeling; never alter a VM-qualified image."""
    installed = {}
    for name, record in NATIVE_PROBE_FILES.items():
        source = repo / NATIVE_PROBE_SOURCE_DIR / name
        expected = {key: record[key] for key in ("bytes", "sha256")}
        pinned(source, expected)
        target = staging.under(root, record["target"], mkdir=True)
        require(not os.path.lexists(target), "native probe target already exists")
        # copy_exact binds the source mode as well as its bytes. A git archive
        # can materialize 0664 sources; installation still requires 0644.
        source_identity = staging.identity(source)
        require({key: source_identity[key] for key in ("bytes", "sha256")} == expected,
                "native probe source changed before copy")
        staging.copy_exact(source, target, source_identity)
        target.chmod(0o644)
        installed[record["target"]] = {**identity(target), "mode": stat.S_IMODE(target.lstat().st_mode)}
        require(installed[record["target"]] == {**expected, "mode": 0o644}, "native probe readback differs")
    link = staging.under(root, NATIVE_PROBE_LINK, mkdir=True)
    require(not os.path.lexists(link), "native probe wants link already exists")
    link.symlink_to(NATIVE_PROBE_UNIT)
    require(link.is_symlink() and os.readlink(link) == NATIVE_PROBE_UNIT, "native probe wants readback differs")
    return {"schema": "tb371fc-native-console-probe-install-v1",
            "commandline_opt_in": "tb371fc.native-verify=1", "files": installed,
            "wants_link": {"path": NATIVE_PROBE_LINK, "target": NATIVE_PROBE_UNIT},
            "installed_before_generic_vm": True, "automatic_generic_execution": False}


def utc():
    return datetime.now(timezone.utc).isoformat()


def identity(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode), "ordinary file required: " + str(path))
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.lstat()
    require(all(getattr(info, k) == getattr(after, k) for k in
                ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")),
            "file changed while hashing: " + str(path))
    return {"bytes": info.st_size, "sha256": sha}


def pinned(path, expected):
    got = identity(path)
    require(got == expected if isinstance(expected, dict) else got["sha256"] == expected,
            "file identity differs: " + str(path))
    return got


def save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def once(text, old, new):
    require(text.count(old) == 1, "frozen derivation anchor differs: " + repr(old))
    return text.replace(old, new, 1)


def machine_id_permissions(work, expected=None):
    """Restore only the new empty machine-id to its retained backup's 0644."""
    require(work.is_absolute() and work.name.startswith("fedora-r7-system-")
            and work.resolve(strict=True) == work, "canonical R7 work directory required")
    root, etc = work / "rootfs", work / "rootfs/etc"
    names = ("machine-id", "machine-id.before-research7-integration")
    fields = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink",
              "st_size", "st_mtime_ns", "st_ctime_ns")
    directories = {}
    with contextlib.ExitStack() as stack:
        parent = None
        for path in (work, root, etc):
            require(path.resolve(strict=True) == path, "machine-id parent escaped new root")
            fd = os.open(path if parent is None else path.name,
                         os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=parent)
            stack.callback(os.close, fd)
            info, named = os.fstat(fd), path.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0 and
                    (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino),
                    "ordinary root-owned machine-id parent required")
            directories[str(path)] = {key: getattr(info, key) for key in
                                      ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid")}
            parent = fd
        opened = {}
        for name in names:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                         os.O_NOATIME | os.O_CLOEXEC, dir_fd=parent)
            stack.callback(os.close, fd)
            opened[name] = fd

        def observe(name):
            fd = opened[name]
            before = os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and before.st_uid == before.st_gid == 0 and
                    before.st_nlink == 1 and before.st_size == 0,
                    "empty single-link root-owned machine-id file required: " + name)
            attrs = {}
            for key in os.listxattr(fd):
                raw = os.getxattr(fd, key)
                attrs[key] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            after = os.fstat(fd)
            named = os.stat(name, dir_fd=parent, follow_symlinks=False)
            require(all(getattr(before, key) == getattr(after, key) == getattr(named, key)
                        for key in fields), "machine-id identity changed while observing: " + name)
            return {"metadata": {key: getattr(after, key) for key in fields},
                    "identity": {"bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()}, "xattrs": attrs}

        before, backup = (observe(name) for name in names)
        require(stat.S_IMODE(backup["metadata"]["st_mode"]) == 0o644,
                "retained empty machine-id backup must be mode 0644")
        require((before["metadata"]["st_dev"], before["metadata"]["st_ino"]) !=
                (backup["metadata"]["st_dev"], backup["metadata"]["st_ino"]),
                "new machine-id must be distinct from retained backup")
        require("system.posix_acl_access" not in before["xattrs"],
                "fresh machine-id must not have a named access ACL")
        if expected is None:
            require(stat.S_IMODE(before["metadata"]["st_mode"]) == 0o600,
                    "fresh configured machine-id must retain the observed empty 0600 prestate")
            os.fchmod(opened[names[0]], 0o644)
            os.fsync(opened[names[0]])
            after = observe(names[0])
            require(stat.S_IMODE(after["metadata"]["st_mode"]) == 0o644 and
                    after["identity"] == before["identity"] and after["xattrs"] == before["xattrs"] and
                    all(after["metadata"][key] == before["metadata"][key]
                        for key in fields if key not in ("st_mode", "st_ctime_ns")),
                    "machine-id repair changed more than the file mode")
            require(observe(names[1]) == backup, "retained machine-id backup changed")
            proof = {"schema": "tb371fc-r7-machine-id-permissions-v1", "path": str(etc / names[0]),
                     "backup_path": str(etc / names[1]), "directories": directories,
                     "before": before, "after": after, "retained_backup": backup,
                     "restored_mode": "0644", "mode_source": "retained pre-research7 configuration",
                     "content_written": False, "backup_changed": False, "global_umask_changed": False}
        else:
            require(stat.S_IMODE(before["metadata"]["st_mode"]) == 0o644 and
                    expected["schema"] == "tb371fc-r7-machine-id-permissions-v1" and
                    expected["restored_mode"] == "0644" and
                    expected["path"] == str(etc / names[0]) and expected["backup_path"] == str(etc / names[1]) and
                    expected["directories"] == directories and expected["after"] == before and
                    expected["retained_backup"] == backup,
                    "machine-id permissions or retained backup changed during construction")
            proof = {"passed": True, "path": str(etc / names[0]), "after": before,
                     "retained_backup": backup, "read_only_reverification": True}
        for path in (work, root, etc):
            require(path.resolve(strict=True) == path and
                    all(getattr(path.lstat(), key) == value for key, value in directories[str(path)].items()),
                    "machine-id parent identity changed")
        return proof


def public_config_permissions(work, expected=None):
    """Repair only five exact public configure outputs; preserve every backup."""
    require(os.getuid() == os.geteuid() == 0, "real root identity required for public configuration repair")
    require(work.is_absolute() and work.name.startswith("fedora-r7-system-") and
            work.resolve(strict=True) == work, "canonical R7 work directory required")
    specs = {
        "etc/fstab": {
            "current": {"bytes": 100, "sha256": "a55ad27e8d07817b56a07aeea0cc08b50016e95919b2fcb96d6e98fc5dc916a4"},
            "backup": {"bytes": 96, "sha256": "f00dfaeea89a9a0714156c7a22dbbaa0f3e0094d77a51361f4447dcb1478d5a5"}},
        "etc/hostname": {
            "current": {"bytes": 21, "sha256": "faaf03bc6b7f123e1f819b6b81899c131b9e3c20b0c6fba6535623700707fc3a"},
            "backup": {"bytes": 20, "sha256": "7c70d1463a4c3ffc07e819b2806c22b78340b9f56b945ebde39ead9ba4241833"}},
        "etc/systemd/system/tb371fc-r4f-validation.service": {
            "current": {"bytes": 404, "sha256": "b4afa5de72ce2d06fdde24b4946ccd5e19db0f4d98e446382941c1acd675f4bc"},
            "backup": None},
        "etc/systemd/system/tb371fc-r4f-validation.target": {
            "current": {"bytes": 192, "sha256": "fd07459acd60a29855d0321ec062919a242f47db136168789787b35acb431f1f"},
            "backup": None},
        "etc/dracut.conf.d/90-tb371fc-research.conf": {
            "current": {"bytes": 228, "sha256": "1d062625e78db81c5726bcdd0a51eb7c0243e855e57012d8ffd270bc0add1563"},
            "backup": {"bytes": 228, "sha256": "1d062625e78db81c5726bcdd0a51eb7c0243e855e57012d8ffd270bc0add1563"}},
    }
    suffix = ".before-research7-integration"
    fields = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink",
              "st_size", "st_mtime_ns", "st_ctime_ns")
    directory_fields = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid")
    root = work / "rootfs"
    directories, directory_fds, opened = {}, {}, {}
    with contextlib.ExitStack() as stack:
        for path in (work, root, root / "etc", root / "etc/systemd",
                     root / "etc/systemd/system", root / "etc/dracut.conf.d"):
            require(path.resolve(strict=True) == path, "public configuration parent escaped new root")
            parent = directory_fds.get(path.parent)
            fd = os.open(path if parent is None else path.name,
                         os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=parent)
            stack.callback(os.close, fd)
            info, named = os.fstat(fd), path.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0 and
                    (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino),
                    "ordinary root-owned public configuration parent required")
            directory_fds[path] = fd
            directories[str(path)] = {key: getattr(info, key) for key in directory_fields}

        def observe(relative, wanted):
            path = root / relative
            parent = directory_fds[path.parent]
            if wanted is None:
                try:
                    os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return {"exists": False}
                raise ValueError("unexpected retained public configuration backup: " + relative)
            if relative not in opened:
                fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                             os.O_NOATIME | os.O_CLOEXEC, dir_fd=parent)
                stack.callback(os.close, fd)
                opened[relative] = fd
            fd = opened[relative]
            before = os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and before.st_uid == before.st_gid == 0 and
                    before.st_nlink == 1 and before.st_size == wanted["bytes"],
                    "exact single-link root-owned public configuration required: " + relative)
            os.lseek(fd, 0, os.SEEK_SET)
            content = os.read(fd, wanted["bytes"] + 1)
            actual = {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            require(actual == wanted, "public configuration content differs: " + relative)
            attrs = {}
            for key in os.listxattr(fd):
                raw = os.getxattr(fd, key)
                attrs[key] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            require(not any(key.startswith("system.posix_acl_") for key in attrs),
                    "public configuration must not carry an ACL: " + relative)
            after, named = os.fstat(fd), os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            require(all(getattr(before, key) == getattr(after, key) == getattr(named, key) for key in fields),
                    "public configuration identity changed while observing: " + relative)
            return {"exists": True, "metadata": {key: getattr(after, key) for key in fields},
                    "identity": actual, "xattrs": attrs}

        def check_directories():
            for path, fd in directory_fds.items():
                require(path.resolve(strict=True) == path and
                        all(getattr(os.fstat(fd), key) == getattr(path.lstat(), key) == value
                            for key, value in directories[str(path)].items()),
                        "public configuration parent identity changed")

        before, backups = {}, {}
        for relative, spec in specs.items():
            before[relative] = observe(relative, spec["current"])
            require(stat.S_IMODE(before[relative]["metadata"]["st_mode"]) ==
                    (0o600 if expected is None else 0o644),
                    "public configuration mode differs from exact prestate: " + relative)
            backups[relative] = observe(relative + suffix, spec["backup"])
            if backups[relative]["exists"]:
                require(stat.S_IMODE(backups[relative]["metadata"]["st_mode"]) == 0o644,
                        "retained public configuration backup must be mode 0644: " + relative)
        identities = [(row["metadata"]["st_dev"], row["metadata"]["st_ino"])
                      for row in list(before.values()) + list(backups.values()) if row["exists"]]
        require(len(set(identities)) == len(identities), "public configuration or backup aliases another input")
        check_directories()
        if expected is not None:
            require(expected["schema"] == "tb371fc-r7-public-config-permissions-v1" and
                    expected["root"] == str(root) and expected["specifications"] == specs and
                    expected["directories"] == directories and expected["after"] == before and
                    expected["retained_backups"] == backups and expected["restored_mode"] == "0644",
                    "public configuration or retained backup changed during construction")
            proof = {"passed": True, "root": str(root), "after": before,
                     "retained_backups": backups, "read_only_reverification": True}
        else:
            # All five current files and all five backup states are checked before the first write.
            for relative, spec in specs.items():
                require(observe(relative, spec["current"]) == before[relative] and
                        observe(relative + suffix, spec["backup"]) == backups[relative],
                        "public configuration changed before permission repair")
            after = {}
            for relative, spec in specs.items():
                os.fchmod(opened[relative], 0o644)
                os.fsync(opened[relative])
                after[relative] = observe(relative, spec["current"])
                old, new = before[relative], after[relative]
                require(stat.S_IMODE(new["metadata"]["st_mode"]) == 0o644 and
                        old["identity"] == new["identity"] and old["xattrs"] == new["xattrs"] and
                        all(old["metadata"][key] == new["metadata"][key]
                            for key in fields if key not in ("st_mode", "st_ctime_ns")),
                        "public configuration repair changed more than the file mode")
            for relative, spec in specs.items():
                require(observe(relative + suffix, spec["backup"]) == backups[relative] and
                        observe(relative, spec["current"]) == after[relative],
                        "public configuration or retained backup changed during permission repair")
            proof = {"schema": "tb371fc-r7-public-config-permissions-v1", "root": str(root),
                     "specifications": specs, "directories": directories, "before": before, "after": after,
                     "retained_backups": backups, "restored_mode": "0644",
                     "mode_scope": "five exact public configure outputs; three retained 0644 backups and two new systemd units",
                     "all_inputs_checked_before_first_write": True, "content_written": False,
                     "backups_changed": False, "global_umask_changed": False}
        check_directories()
        return proof


def validate_evidence(build, signatures, abi, *, native_console=False, native_display=False):
    settings = validate_build_profile(build, native_console, native_display)
    count = settings["module_count"]
    require(build.get("passed") is True and build.get("kernel_release") == RELEASE
            and build.get("retained_inputs_reverified") is True
            and build.get("offline_modules_qualified") is True
            and build.get("old_objects_copied") is False
            and build.get("old_private_key_copied") is False
            and build.get("native_hardware_passes_added") == 0,
            "exact completed R7 build required")
    require(build["module_count"] == signatures.get("module_count") == abi.get("module_count") == count,
            str(count) + " modules required in all build/signature/ABI receipts")
    require(signatures.get("passed") is True and signatures.get("input_snapshot_stable") is True
            and abi.get("passed") is True and abi.get("input_snapshot_stable") is True
            and abi.get("kernel_release") == RELEASE,
            "completed stable signature and ABI receipts required")
    cert = build["artifacts"]["signing-cert.der"]
    require(signatures["public_certificate"]["der_sha256"] == cert["sha256"],
            "signature receipt uses a different public certificate")
    sigs = {"modules/" + row["path"]: {k: row[k] for k in ("bytes", "sha256")}
            for row in signatures["modules"]}
    require(len(sigs) == len(signatures["modules"]) == count and sigs == build["modules"]
            and all(row["passed"] is True and row["verified_content_matches"] is True
                    and row["verified_signer_der_sha256"] == cert["sha256"]
                    for row in signatures["modules"]), "signed module bytes differ from build receipt")
    prefix = "modules/lib/modules/" + RELEASE + "/"
    require(all(name.startswith(prefix + "kernel/") and name.endswith(".ko") and
                ".." not in Path(name).parts for name in build["modules"]),
            "foreign release or invalid module path")
    abis = {prefix + row["path"]: {k: row[k] for k in ("bytes", "sha256")}
            for row in abi["modules"]}
    require(len(abis) == len(abi["modules"]) == count and abis == build["modules"]
            and all(row["imported_symbol_crcs_match"] is True and row["debug_info_stripped"] is True
                    for row in abi["modules"]), "ABI module bytes differ from signed build")
    require(set(build["artifacts"]) == ARTIFACTS and set(build["module_metadata"]) == METADATA,
            "R7 artifact or Kbuild metadata inventory differs")
    require(build["artifacts"]["kernel.config"]["sha256"] == settings["config_sha256"]
            and build["artifacts"]["board.dtb"]["sha256"] == NATIVE_DTB_SHA,
            "R7 config or unchanged native DTB differs")
    require(abi["module_symvers"] == build["artifacts"]["Module.symvers"],
            "ABI CRC export source differs from built artifact")
    for name in METADATA:
        require(build["module_metadata"][name]["installed"] == build["artifacts"][name],
                "installed Kbuild metadata artifact differs: " + name)
    relative = {name[len(prefix):] for name in build["modules"]}
    require(settings["suppliers"] <= relative, "required UFS supplier modules absent from qualified build")
    if native_console:
        require(hashlib.sha256(("\n".join(sorted(relative)) + "\n").encode("ascii")).hexdigest()
                == NATIVE_CONSOLE_MODULE_PATHS_SHA, "native console module path inventory differs")
    return prefix, sorted(relative)


def qualify_kernel(repo, kernel, expected_build_sha, *, native_console=False, native_display=False):
    settings = construction_settings(native_console, native_display)
    receipt = pinned(kernel / "build-result.json", expected_build_sha)
    build = json.loads((kernel / "build-result.json").read_text())
    pinned(kernel / "module-signatures.json", build["offline_signature_result"])
    pinned(kernel / "module-abi.json", build["offline_abi_result"])
    signatures = json.loads((kernel / "module-signatures.json").read_text())
    abi = json.loads((kernel / "module-abi.json").read_text())
    prefix, relative = validate_evidence(build, signatures, abi, native_console=native_console, native_display=native_display)
    r6 = repo / "docs/research/2026-11-26/evidence/tianma-r6-build/build-result.json"
    pinned(r6, R6_BUILD_SHA)
    expected = sorted(name.split("/" + R6_RELEASE + "/", 1)[1]
                      for name in json.loads(r6.read_text())["modules"])
    if native_console:
        require(set(NATIVE_CONSOLE_BUILTINS) <= set(expected), "native builtins absent from R6 baseline")
        expected = sorted(set(expected) - set(NATIVE_CONSOLE_BUILTINS))
    require(relative == expected, "module-relative paths differ from the qualified R6 set")
    files = {}
    for name, wanted in build["modules"].items():
        pinned(kernel / name, wanted)
        files[name] = {**wanted, "mode": stat.S_IMODE((kernel / name).lstat().st_mode)}
    for name, wanted in build["artifacts"].items():
        pinned(kernel / "artifacts" / name, wanted)
    for name in METADATA:
        path = kernel / prefix / name
        pinned(path, build["module_metadata"][name]["installed"])
        files[prefix + name] = {**identity(path), "mode": stat.S_IMODE(path.lstat().st_mode)}
    source = kernel / "source-inventory.json"
    pinned(source, build["source_inventory"])
    require((kernel / "artifacts/kernel.release").read_text() == RELEASE + "\n", "release payload differs")
    if native_console:
        builtin = (kernel / "artifacts/modules.builtin").read_text().splitlines()
        require(all(builtin.count(name) == 1 for name in NATIVE_CONSOLE_BUILTINS),
                "native console providers absent from actual Kbuild builtin metadata")
    if native_display:
        builtin = (kernel / "artifacts/modules.builtin").read_text().splitlines()
        require(all(builtin.count(name) == 1 for name in NATIVE_DISPLAY_BUILTINS),
                "native display suppliers absent from actual Kbuild builtin metadata")
    contract = {"schema_version": 1, "scope": "R7 module identity/depmod contract only; not the R5 boot contract",
                "kernel": {"release": RELEASE, "module_count": settings["module_count"]},
                "kernel_files": [{"path": name, **files[name]} for name in sorted(files)],
                "build_result": receipt, "physical_boot_verified": False}
    return build, contract


def qualify_portable_bootstrap(repo, receipt):
    """Bind the reviewed optional-observation loader; generic checks stay strict."""
    require(receipt.is_absolute() and receipt.resolve(strict=True) == receipt and
            receipt.name == "build-result.json", "canonical portable build receipt required")
    receipt_id = identity(receipt)
    data = json.loads(receipt.read_text())
    require(data.get("completed") is True and
            data.get("derived_source_sha256") == "50b09c3b369951dbf2dd1460bc6b0ab262e32b799f3f4e4e388fe17b8ea2e3db" and
            data.get("candidate_policy", {}).get("sha256") == POLICY and
            data.get("runtime_observation_contract", {}).get("option_required") is False and
            data["runtime_observation_contract"].get("absent_option_changes_printk_or_audit_settings") is False,
            "qualified portable bootstrap required")
    pinned(repo / "scripts/research/selinux/socket-probe-loader/build_early_init_v4.py",
           data["recipe_sha256"])
    pinned(receipt.parent / "early_init.c", data["derived_source_sha256"])
    artifact = receipt.parent / "early-init"
    require(data["artifact"]["path"] == str(artifact) and
            stat.S_IMODE(artifact.stat().st_mode) == 0o755,
            "portable artifact path/mode differs")
    expected = {"bytes": 72528,
                "sha256": "f454b8b3eeaa86d13396ca82b9e1d618741849c2e57e2b35ba2aa2c4a07f925c"}
    pinned(artifact, expected)
    require(data["artifact"]["size"] == expected["bytes"] and
            data["artifact"]["sha256"] == expected["sha256"], "portable receipt artifact differs")
    pinned(receipt, receipt_id)
    return {"build_result_path": str(receipt), "build_result": receipt_id,
            "source_sha256": data["derived_source_sha256"], "recipe_sha256": data["recipe_sha256"],
            "path": str(artifact), **expected, "marker": "TB371FC_EARLY_SELINUX_PORTABLE_V1"}


def derive_recipe(repo, template, recipe, materializer, staging, portable_bootstrap=None, *, native_console=False, native_display=False):
    settings = construction_settings(native_console, native_display)
    original = materializer.derive_sources(repo, template)
    recipe.mkdir()
    values = {name: (template / name).read_bytes() for name in original["derived"]}
    # --collect may unload a successful unit between the first read and stop.
    # Recheck afterward; the existing final collection wait still requires absence.
    protocol = once(values["transient_protocol.py"].decode(),
        "                require(stopped.returncode == 0, 'owned transient unit could not be stopped')\n",
        "                state = show_unit(name, ['LoadState'])['LoadState']\n"
        "                require(stopped.returncode == 0 or state == 'not-found',\n"
        "                        'owned transient unit could not be stopped')\n")
    # TCG observation uses one shared qualification deadline, capped by the
    # operation deadline. These are test-policy bounds, not measured minima.
    for old, new in (
        ("'--property=RuntimeMaxSec=8s'", "'--property=RuntimeMaxSec=15s'"),
        ("deadline = started + 12.0", "deadline = started + 20.0"),
        ("exceeded its 12s deadline", "exceeded its 20s deadline"),
        ("actual_properties['RuntimeMaxUSec'] == '8s'",
         "actual_properties['RuntimeMaxUSec'] == '15s'"),
        ("                        observation_started = time.monotonic()\n",
         "                        observation_started = time.monotonic()\n"
         "                        qualification_deadline = min(deadline, observation_started + 5.0)\n"
         "                        progress('transient_ready_received', {'unit': name, 'mode': mode,\n"
         "                            'ready_received_after_start_seconds': observation_started - started,\n"
         "                            'qualification_budget_seconds': qualification_deadline - observation_started})\n"),
        ("                        # One manager query supplies all relevant unit properties.\n"
         "                        actual_properties = show_unit(name, ['MainPID', 'ControlGroup', 'SELinuxContext',\n"
         "                            'RestrictFileSystems', 'TasksMax', 'RuntimeMaxUSec'], timeout=1.5)\n",
         "                        # One manager query shares the remaining qualification/operation budget.\n"
         "                        query_remaining = qualification_deadline - time.monotonic()\n"
         "                        require(query_remaining > 0, 'external qualification exhausted the worker GO budget')\n"
         "                        actual_properties = show_unit(name, ['MainPID', 'ControlGroup', 'SELinuxContext',\n"
         "                            'RestrictFileSystems', 'TasksMax', 'RuntimeMaxUSec'], timeout=query_remaining)\n"),
        ("                        require(time.monotonic() - observation_started < 2.5,\n",
         "                        qualification_finished = time.monotonic()\n"
         "                        require(qualification_finished < qualification_deadline,\n"),
        ("                            'unit_properties': actual_properties,\n",
         "                            'unit_properties': actual_properties,\n"
         "                            'timing': {'ready_received_after_start_seconds': observation_started - started,\n"
         "                                'qualification_seconds': qualification_finished - observation_started,\n"
         "                                'qualification_finished_after_start_seconds': qualification_finished - started},\n"),
        ("        child.wait(timeout=1)\n",
         "        remaining = deadline - time.monotonic()\n"
         "        require(remaining > 0, 'owned system-bus operation exceeded its 20s deadline')\n"
         "        child.wait(timeout=min(1, remaining))\n"
         "        require(time.monotonic() < deadline, 'owned system-bus operation exceeded its 20s deadline')\n"),
    ):
        protocol = once(protocol, old, new)
    values["transient_protocol.py"] = protocol.encode()
    guest = once(values["guest_verify_system.py"].decode(),
                 "profile['root_label'] == 'tb371fc-r5-f45'",
                 "profile['root_label'] == '" + LABEL + "'")
    # R7-only failure shutdown derivation; the frozen v9/R5 sources stay pinned.
    guest_before = {"bytes": len(guest.encode()), "sha256": hashlib.sha256(guest.encode()).hexdigest()}
    require(guest_before["sha256"] == "31c4aab964d9a771893509bdf680f18f4f1068a50287154e3f3744cc238b2a6c",
            "R7 guest base before failure-shutdown derivation differs")
    guest = once(guest, "        print('TB371FC_R4F_VM_VALIDATION_FAILED', flush=True)\n        sys.exit(1)\n",
                 "        print('TB371FC_R4F_VM_VALIDATION_FAILED', flush=True)\n        if DIAGNOSTICS_READY and RESULT_IDENTITY is not None:\n            # The exact isolated VM/root/profile and Enforcing guards passed.\n            # Keep the failure, but let the evidence filesystem close cleanly.\n            try:\n                subprocess.run(['/usr/bin/systemctl', '--no-block', 'poweroff'], check=True, timeout=30)\n            except Exception as error:\n                print('TB371FC_R4F_FAILURE_POWEROFF_ERROR ' + type(error).__name__ + ': ' +\n                      str(error)[:1024], file=sys.stderr, flush=True)\n        sys.exit(1)\n")
    values["guest_verify_system.py"] = guest.encode()
    require(hashlib.sha256(values["guest_verify_system.py"]).hexdigest() ==
            "79529ba8d7ee80e7195e8a0e250e5eda701fa62e7eafb231e8294909aa3f258b",
            "R7 guest failure-shutdown derivation differs")
    boot = values["boot_system_vm.py"].decode()
    boot_before = {"bytes": len(boot.encode()), "sha256": hashlib.sha256(boot.encode()).hexdigest()}
    require(boot_before["sha256"] == "4d1f59691bb4faccdcdbd791ae2120a89e56f7712fd63270f0a2204662842736",
            "frozen VM driver before failure-shutdown derivation differs")
    boot = once(boot, 'cancelled = None\n',
                'cancelled = None\nFAILURE_SHUTDOWN_GRACE_SECONDS = 60.0\n')
    boot = once(boot, '    reason = None\n    child = None\n',
                '    reason = None\n    failure_shutdown_deadline = None\n    child = None\n')
    boot = once(boot, "                if b'TB371FC_R4F_VM_VALIDATION_FAILED' in tail or b'Kernel panic - not syncing' in tail:\n                    reason = 'guest reported failure'\n                    break\n",
                "                if b'Kernel panic - not syncing' in tail:\n                    reason = 'guest reported failure'\n                    break\n                if failure_shutdown_deadline is None and b'TB371FC_R4F_VM_VALIDATION_FAILED' in tail:\n                    # Preserve failure while the isolated guest closes its evidence\n                    # filesystem. Repeated markers never extend the original bound.\n                    reason = 'guest reported failure'\n                    failure_shutdown_deadline = min(start + 900, time.monotonic() +\n                                                    FAILURE_SHUTDOWN_GRACE_SECONDS)\n                if failure_shutdown_deadline is not None and time.monotonic() >= failure_shutdown_deadline:\n                    reason = 'guest reported failure; shutdown grace expired'\n                    break\n")
    values["boot_system_vm.py"] = boot.encode()
    require(hashlib.sha256(values["boot_system_vm.py"]).hexdigest() ==
            "1843945b757fafd2c3d50753886faa21b13a0aced0f3a4bd894645be4bf038da",
            "VM driver failure-shutdown derivation differs")
    values["guest_verify_system.py"] = once(values["guest_verify_system.py"].decode(),
        "active 12-second budget.", "active operation budget.").encode()
    failure_shutdown = {"scope": "R7 failure evidence shutdown only; acceptance gates unchanged",
        "base": {"guest_verify_system.py": guest_before, "boot_system_vm.py": boot_before},
        "derived": {name: {"bytes": len(values[name]), "sha256": hashlib.sha256(values[name]).hexdigest()}
                    for name in ("guest_verify_system.py", "boot_system_vm.py")}}
    # The independent host descriptor gate must require the same fixed unit
    # runtime as run_transient. Keep this separate from the shutdown checkpoint.
    runtime_base = dict(failure_shutdown["derived"]["boot_system_vm.py"])
    values["boot_system_vm.py"] = once(values["boot_system_vm.py"].decode(),
        "properties['RuntimeMaxUSec'] == '8s'",
        "properties['RuntimeMaxUSec'] == '15s'").encode()
    runtime_driver = {"bytes": len(values["boot_system_vm.py"]),
                      "sha256": hashlib.sha256(values["boot_system_vm.py"]).hexdigest()}
    require(runtime_driver["sha256"] ==
            "bdef52c3de59c4cb134560001b949db7cd82f92dd365cfb5da7f48db1ce950e8",
            "VM driver transient runtime policy derivation differs")
    runtime_policy = {"scope": "R7 fixed 15s host unit-runtime gate, before optional portable marker",
        "unit_runtime_max": "15s", "base": {"boot_system_vm.py": runtime_base},
        "derived": {"boot_system_vm.py": runtime_driver}}
    worker = once(values["guest_transient_worker.py"].decode(),
                  "PROFILE_NAME = 'research5-services-fedora45-derived-v9'", "PROFILE_NAME = '" + PROFILE + "'")
    require(worker.count(R5_RELEASE) == 2, "R5 worker release guards changed")
    worker = worker.replace(R5_RELEASE, RELEASE)
    worker = once(worker, "'worker is limited to the owned research5 ARM64 kernel'",
                  "'worker is limited to the owned research7 ARM64 kernel'")
    worker = once(worker, "profile['root_label'] == 'tb371fc-r5-f45'", "profile['root_label'] == '" + LABEL + "'")
    worker = once(worker, "deadline = time.monotonic() + 3.0", "deadline = time.monotonic() + 6.0")
    worker = once(worker, "    require(bytes(received) == ('GO ' + nonce + '\\n').encode('ascii'),\n",
                  "    require(time.monotonic() < deadline, 'bounded GO input deadline elapsed')\n"
                  "    require(bytes(received) == ('GO ' + nonce + '\\n').encode('ascii'),\n")
    values["guest_transient_worker.py"] = worker.encode()
    common = values["system_common.py"].decode()
    for old, new in (("R5-specific", "R7-specific"), ("tb371fc-r5-f45", LABEL),
                     ("fedora45-research5-services.ext4", "fedora45-research7-rpmh-clock.ext4"),
                     (".before-research5-integration", ".before-research7-integration"),
                     ("fedora-r5-system-", "fedora-r7-system-"),
                     ("r5-runtime-stage.json", "r7-runtime-stage.json"),
                     ("FEDORA_R5_IMAGE_CREATED", "FEDORA_R7_IMAGE_CREATED")):
        require(old in common, "R5 adapter anchor absent: " + old)
        common = common.replace(old, new)
    common = common.replace("staging.RELEASE", repr(RELEASE))
    common = once(common, 'record["stage_source"] != staging.identity(Path(staging.__file__))',
                  'record["staging_helpers"] != staging.identity(Path(staging.__file__))')
    values["system_common.py"] = common.encode()
    values["assemble_system.py"] = once(values["assemble_system.py"].decode(),
        "tb371fc-research5-vm\\n", "tb371fc-research7-vm\\n").encode()
    # Include supplier modules before probing UFS; ordinary depmod expands the
    # dependency closure. This does not force-load unrelated peripheral drivers.
    drivers = " ".join(Path(name).stem for name in sorted(settings["suppliers"]))
    values["early_initramfs.py"] = once(values["early_initramfs.py"].decode(),
        "'--keep', '--modules',", "'--keep', '--add-drivers', " + repr(drivers) + ", '--modules',").encode()
    if portable_bootstrap:
        # Only artifact identities and the diagnostic marker differ. The generic
        # VM verifier still requires its opt-in, interval zero and audit-loss gates.
        checker = values["verify_runtime_policy_initramfs.py"].decode()
        checker = once(checker, BOOTSTRAP, portable_bootstrap["sha256"])
        checker = once(checker, "V4 VM audit observation",
                       "portable early init with optional VM audit observation")
        values["verify_runtime_policy_initramfs.py"] = checker.encode()
        early = values["early_initramfs.py"].decode()
        early = once(early, "/work/early-selinux-socket-probe-20261123/build-01/early-init",
                     portable_bootstrap["path"])
        early = once(early, BOOTSTRAP, portable_bootstrap["sha256"])
        early = once(early, hashlib.sha256((template / "verify_runtime_policy_initramfs.py").read_bytes()).hexdigest(),
                     hashlib.sha256(checker.encode()).hexdigest())
        values["early_initramfs.py"] = early.encode()
        require(b"TB371FC_EARLY_SELINUX_V4" in values["boot_system_vm.py"],
                "generic VM loader marker missing")
        values["boot_system_vm.py"] = values["boot_system_vm.py"].replace(
            b"TB371FC_EARLY_SELINUX_V4", portable_bootstrap["marker"].encode())
    for name, raw in values.items():
        if name.endswith(".py"):
            compile(raw, str(recipe / name), "exec")
        with (recipe / name).open("xb") as stream:
            stream.write(raw)
        (recipe / name).chmod(stat.S_IMODE((template / name).stat().st_mode))
    unchanged = ("verify_initramfs.py", "verify_early_policy_initramfs.py", "verify_runtime_policy_initramfs.py",
                 "initrd-domain-proof.sh", "initrd-domain-proof.service", "guest_result_file.py",
                 "read_vm_result.py", "probe_fd_route_v2.py")
    if portable_bootstrap:
        unchanged = tuple(name for name in unchanged if name != "verify_runtime_policy_initramfs.py")
    for name in unchanged:
        require(values[name] == (template / name).read_bytes(), "frozen acceptance source changed: " + name)
    result = {"schema_version": 1, "r5_template_derivation": identity(template / "derivation.json"),
              "kernel_release": RELEASE, "root_label": LABEL, "profile": PROFILE,
              "derived": {name: staging.identity(recipe / name) for name in sorted(values)},
              "changed_from_r5_template": [name for name in sorted(values) if values[name] != (template / name).read_bytes()],
              "byte_identical_acceptance_sources": list(unchanged), "failure_shutdown_derivation": failure_shutdown,
              "transient_runtime_derivation": runtime_policy,
              "supplier_drivers": drivers.split(), "portable_bootstrap": portable_bootstrap,
              "frozen_recipe_written": False, "runtime_acceptance_verified": False}
    save(recipe / "derivation.json", result)
    return result


def dependency_graph(raw, module_names):
    graph = {}
    for line in raw.decode("utf-8").splitlines():
        if not line:
            continue
        name, sep, dependencies = line.partition(":")
        require(sep and name not in graph and name in module_names, "invalid R7 modules.dep entry")
        graph[name] = dependencies.split()
        require(len(graph[name]) == len(set(graph[name])) and all(x in module_names for x in graph[name]),
                "foreign or duplicate module dependency")
    require(set(graph) == set(module_names), "dependency graph must cover exactly its signed module set")
    return graph


def dependency_closure(graph, *, native_console=False, native_display=False):
    closure, pending = set(), list(construction_settings(native_console, native_display)["suppliers"])
    while pending:
        name = pending.pop()
        if name not in closure:
            require(name in graph, "required supplier absent from dependency graph")
            closure.add(name)
            pending.extend(graph[name])
    return sorted(closure)


def verify_archive_modules(image, recipe, contract, required, root_graph):
    legacy = load_module(recipe / "verify_initramfs.py", "r7_archive_legacy")
    checker = load_module(recipe / "verify_runtime_policy_initramfs.py", "r7_archive_runtime")
    archive, unused = checker.parse_image(legacy, image)
    prefix = "usr/lib/modules/" + RELEASE + "/"
    expected = {row["path"].split("/" + RELEASE + "/", 1)[1]: row for row in contract["kernel_files"]}
    included = {}
    for name, entry in archive.entries.items():
        if name.startswith("usr/lib/modules/") and entry["kind"] == "regular" and (name.endswith(".ko") or ".ko." in name):
            require(name.startswith(prefix), "foreign module release in R7 initramfs")
            rel = name[len(prefix):]
            require(rel in expected and all(entry[key] == expected[rel][key] for key in ("sha256",))
                    and entry["size"] == expected[rel]["bytes"], "initrd changed a signed module: " + rel)
            included[rel] = {"bytes": entry["size"], "sha256": entry["sha256"]}
    require(set(required) <= set(included), "UFS supplier/dependency closure missing from initrd")
    require(not any("signing_key.pem" in name for name in archive.entries), "private signing key in initrd")
    dependency = archive.regular(prefix + "modules.dep")
    graph = dependency_graph(bytes(archive.payload(dependency)), set(included))
    require(graph == {name: root_graph[name] for name in included},
            "initrd dependency graph differs from the qualified root")
    indexes = {}
    for name in ("modules.dep.bin", "modules.alias", "modules.alias.bin", "modules.symbols", "modules.symbols.bin"):
        entry = archive.regular(prefix + name)
        indexes[name] = {"bytes": entry["size"], "sha256": entry["sha256"]}
    return {"passed": True, "image": identity(image), "kernel_release": RELEASE,
            "included_module_count": len(included), "modules": included,
            "required_supplier_closure": required, "signed_bytes_match_qualified_build": True,
            "text_dependency_graph_matches_root": True, "indexes": indexes,
            "binary_index_semantics_verified": False,
            "module_loading_verified": False, "signature_enforcement_runtime_verified": False}


def construct(repo, kernel, expected_build_sha, work, portable_bootstrap_build=None, *, native_console=False, native_display=False):
    global CANCEL_SIGNAL
    settings = construction_settings(native_console, native_display)
    require(not native_console or portable_bootstrap_build is not None,
            "native console construction requires the reviewed portable bootstrap")
    require(work.parent == Path("/work") and work.name.startswith("fedora-r7-system-")
            and work.is_absolute() and not os.path.lexists(work), "fresh /work/fedora-r7-system-* required")
    require(os.environ.get("MAKEFLAGS") == "-j2", "original admitted two-job environment required")
    require(re.fullmatch("[0-9a-f]{64}", expected_build_sha) is not None, "exact build receipt SHA required")
    for path in (repo, kernel, work.parent):
        require(path.is_dir() and not path.is_symlink() and path.resolve(strict=True) == path,
                "canonical input directory required: " + str(path))
    require(shutil.disk_usage(work.parent).free >= 8 * 1024**3, "eight GiB free construction space required")
    os.umask(0o077)
    sys.dont_write_bytecode = True
    frozen = {name: pinned(repo / name, digest) for name, digest in FROZEN.items()}
    if native_console:
        for name, entry in NATIVE_PROBE_FILES.items():
            relative = NATIVE_PROBE_SOURCE_DIR + "/" + name
            frozen[relative] = pinned(repo / relative, {key: entry[key] for key in ("bytes", "sha256")})
    staging = load_module(repo / "scripts/research/rootfs/stage_r5_fedora.py", "stage_r5_fedora")
    materializer = load_module(repo / "scripts/research/rootfs/materialize_r5_fedora_recipe.py", "r7_frozen_materializer")
    inspector = load_module(repo / "scripts/research/boot_rootfs.py", "r7_root_inspector")
    build, contract = qualify_kernel(repo, kernel, expected_build_sha, native_console=native_console, native_display=native_display)
    portable = (qualify_portable_bootstrap(repo, portable_bootstrap_build)
                if portable_bootstrap_build else None)
    work.mkdir(mode=0o700)
    record = {"schema_version": 1, "started_utc": utc(), "complete": False, "kernel_release": RELEASE,
              "scope": "new R7 root/initramfs/ordinary ext4 construction; no VM or native acceptance",
              "owner_native_linux_passes_added": 0, "physical_boot_verified": False,
              "userspace_verified": False, "runtime_signature_enforcement_verified": False,
              "commands": [], "build_result": identity(kernel / "build-result.json"), "frozen_recipe_inputs": frozen,
              "portable_bootstrap": portable, "construction_profile": settings["profile"]}
    started = time.monotonic()
    def on_signal(number, unused):
        global CANCEL_SIGNAL
        if CANCEL_SIGNAL is None:
            CANCEL_SIGNAL = number
    def cancelled():
        if CANCEL_SIGNAL is not None:
            raise InterruptedError("R7 construction interrupted by signal " + str(CANCEL_SIGNAL))
    handlers = {number: signal.signal(number, on_signal) for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    def run(name, argv, *, env=None, timeout=1800, hash_stdout=False):
        cancelled()
        row = {"name": name, "argv": [str(x) for x in argv], "started_utc": utc(), "timeout_seconds": timeout}
        record["commands"].append(row)
        print(json.dumps({"phase_started": name, "argv": row["argv"], "started_utc": row["started_utc"]}), flush=True)
        log_path, err_path = work / (name + ".stdout"), work / (name + ".stderr")
        digest, count = hashlib.sha256(), 0
        try:
            with log_path.open("xb") as log, err_path.open("xb") as err:
                proc = subprocess.Popen(row["argv"], stdout=subprocess.PIPE, stderr=err, env=env,
                                        stdin=subprocess.DEVNULL, start_new_session=True)
                row["pid"] = proc.pid
                try:
                    deadline = time.monotonic() + timeout
                    cancelled()
                    with selectors.DefaultSelector() as selector:
                        selector.register(proc.stdout, selectors.EVENT_READ)
                        while selector.get_map():
                            cancelled()
                            if time.monotonic() >= deadline:
                                raise subprocess.TimeoutExpired(row["argv"], timeout)
                            for key, unused in selector.select(.5):
                                chunk = os.read(key.fd, 65536)
                                if not chunk:
                                    selector.unregister(key.fileobj)
                                    continue
                                digest.update(chunk); count += len(chunk)
                                if not hash_stdout:
                                    log.write(chunk); log.flush()
                                    sys.stdout.buffer.write(chunk); sys.stdout.buffer.flush()
                    while proc.poll() is None:
                        cancelled()
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(.5, remaining))
                        except subprocess.TimeoutExpired:
                            pass
                    cancelled()
                except BaseException:
                    for sig, limit in ((signal.SIGTERM, 10), (signal.SIGKILL, None)):
                        try:
                            os.killpg(proc.pid, sig)
                        except ProcessLookupError:
                            pass
                        try:
                            proc.wait(timeout=limit)
                        except subprocess.TimeoutExpired:
                            pass
                    raise
                finally:
                    proc.stdout.close()
                row.update(exit_code=proc.returncode, stdout_bytes=count, stdout_sha256=digest.hexdigest())
                require(proc.returncode == 0, name + " failed; inspect " + str(err_path))
        finally:
            row.update(finished_utc=utc(), stdout_log=identity(log_path), stderr_log=identity(err_path))
            print(json.dumps(row), flush=True)
        return row
    def canonical(name, root):
        row = run(name, ["tar", "--sort=name", "--format=posix",
            "--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime", "--numeric-owner",
            "--acls", "--selinux", "--xattrs", "--xattrs-include=*", "-cf", "-", "-C", root, "."], hash_stdout=True)
        require(row["stderr_log"]["bytes"] == 0, "canonical baseline emitted warnings")
        result = {"sha256": row["stdout_sha256"], "bytes": row["stdout_bytes"]}
        staging.require_baseline(result)
        return result
    try:
        record["constructor"] = identity(Path(__file__))
        record["baseline_inputs"] = {str(path): staging.check(path, sha) for path, sha in staging.PINS.items()}
        vm = json.loads((staging.BASE / "vm-verify-01/result.json").read_text())
        require(vm["passed"] and vm["guest_gates_match"] and vm["guest_result"]["selinux"] == "Enforcing",
                "historical Fedora baseline acceptance missing")
        record["source_tree"] = canonical("source-tree", staging.BASE / "rootfs")
        root = work / "rootfs"
        run("copy-root", ["cp", "-a", "--reflink=auto", "--", staging.BASE / "rootfs", root])
        record["copied_tree"] = canonical("copied-tree", root)
        if native_console:
            record["native_userspace_probe"] = install_native_probe(repo, root, staging)
        acls = {}
        for key in ("system.posix_acl_access", "system.posix_acl_default"):
            before = os.getxattr(staging.BASE / "rootfs/var/log/journal", key, follow_symlinks=False)
            after = os.getxattr(root / "var/log/journal", key, follow_symlinks=False)
            require(before == after, "journal ACL changed while copying")
            acls[key] = {"sha256": hashlib.sha256(before).hexdigest(), "size": len(before), "byte_identical": True}
        firmware = staging.firmware_inventory(root)
        dest = staging.under(root, "usr/lib/modules/" + RELEASE)
        dest.mkdir()
        prefix = "modules/lib/modules/" + RELEASE + "/"
        for item in contract["kernel_files"]:
            rel = item["path"][len(prefix):]
            staging.copy_exact(kernel / item["path"], staging.under(dest, rel, mkdir=True),
                               {k: item[k] for k in ("bytes", "sha256", "mode")})
        mappings = {"Image": "boot/Image-" + RELEASE,
                    "board.dtb": "boot/dtb-" + RELEASE + "/qcom/sm8250-lenovo-tb371fc.dtb",
                    "kernel.config": "boot/config-" + RELEASE, "System.map": "boot/System.map-" + RELEASE}
        meta = "usr/share/tb371fc/" + RELEASE + "/"
        mappings.update({name: meta + name for name in ("signing-cert.der", "kernel.btf", "Module.symvers", "kernel.release")})
        for name, target in mappings.items():
            staging.copy_exact(kernel / "artifacts" / name, staging.under(root, target, mkdir=True),
                               staging.identity(kernel / "artifacts" / name))
        for name, source in (("research7-build.json", kernel / "build-result.json"),
                             ("source-manifest.json", kernel / "source-inventory.json"),
                             ("module-signatures.json", kernel / "module-signatures.json"),
                             ("module-abi.json", kernel / "module-abi.json")):
            staging.copy_exact(source, staging.under(root, meta + name, mkdir=True), staging.identity(source))
        sums = "".join(item["sha256"] + "  " + item["path"][len(prefix):] + "\n"
                       for item in contract["kernel_files"] if item["path"].endswith(".ko"))
        with staging.under(root, meta + "modules.SHA256SUMS").open("x") as stream:
            stream.write(sums)
        wrapper = [staging.PROOT, "-0", "-r", root, "-q", staging.QEMU,
                   "-b", "/proc", "-b", "/dev/null", "-b", "/dev/zero", "-b", "/dev/random", "-b", "/dev/urandom", "-w", "/"]
        guest_env = dict(os.environ, LD_LIBRARY_PATH=staging.HOST_LIBS, SYSTEMD_OFFLINE="1",
                         TMPDIR="/var/tmp", TMP="/var/tmp", TEMP="/var/tmp", PYTHONDONTWRITEBYTECODE="1")
        run("target-depmod-version", wrapper + ["/usr/sbin/depmod", "--version"], env=guest_env)
        run("target-depmod", wrapper + ["/usr/sbin/depmod", "-a", RELEASE], env=guest_env)
        checked = inspector.inspect_root_module_tree(root, contract)
        require(checked["passed"] and checked["input_snapshot_stable"], "exact R7 root module tree did not qualify")
        save(work / "root-module-report.json", {"root_module_tree": checked})
        module_tree = {str(path.relative_to(dest)): staging.identity(path) for path in sorted(dest.rglob("*")) if path.is_file()}
        graph = dependency_graph((dest / "modules.dep").read_bytes(),
                                 {name for name in module_tree if name.endswith(".ko")})
        required = dependency_closure(graph, native_console=native_console, native_display=native_display)
        save(work / "r7-module-contract.json", contract)
        recipe = work / "recipe"
        derived = derive_recipe(repo, work / "recipe-r5-template", recipe, materializer, staging, portable,
                                native_console=native_console, native_display=native_display)
        stage = {"complete": True, "kernel_release": RELEASE, "owner_native_linux_passes_added": 0,
                 "stage_source": identity(Path(__file__)), "staging_helpers": staging.identity(recipe / "stage_r5_fedora.py"),
                 "root_module_report": staging.identity(work / "root-module-report.json"),
                 "module_tree": module_tree, "journal_acls": acls, "firmware_inventory": firmware,
                 "build_result": identity(kernel / "build-result.json"), "supplier_closure": required}
        save(work / "r7-runtime-stage.json", stage)
        old = root / "usr/share/tb371fc"
        archive = old / "archive/research1"
        archive.mkdir(parents=True)
        moved = []
        for name in ("kernel-build.json", "kernel-source-manifest.json", "modules.SHA256SUMS", "runtime.json"):
            src, dst = old / name, archive / name
            ident = staging.identity(src); src.rename(dst)
            moved.append({"from": str(src.relative_to(root)), "to": str(dst.relative_to(root)), **ident})
        runtime_files = {"usr/lib/modules/" + RELEASE + "/" + name: entry["sha256"] for name, entry in module_tree.items()}
        runtime_files.update({"usr/" + name: entry["sha256"] for name, entry in firmware.items()})
        runtime_files["usr/share/tb371fc/stock-firmware-manifest.json"] = staging.FW_PIN
        runtime_files.update({target: staging.identity(root / target)["sha256"] for target in mappings.values()})
        if native_console:
            runtime_files.update({name: entry["sha256"]
                                  for name, entry in record["native_userspace_probe"]["files"].items()})
        for path in sorted((root / meta).iterdir()):
            runtime_files[str(path.relative_to(root))] = identity(path)["sha256"]
        runtime = {"schema_version": 1, "kernel_release": RELEASE, "module_count": settings["module_count"], "firmware_file_count": 69,
                   "input_profile": settings["profile"],
                   "runtime_files": runtime_files, "old_runtime_metadata_preserved": moved,
                   "physical_tablet_tested": False, "firmware_selection_verified": False}
        save(work / "runtime.json", runtime)
        staging.copy_exact(work / "runtime.json", old / "runtime.json", staging.identity(work / "runtime.json"))
        autofs = [name for name in module_tree if name.endswith("/autofs4.ko")]
        require(len(autofs) == 1, "one signed autofs module required")
        signature = {}
        for field in ("signer", "sig_key", "sig_hashalgo"):
            name = "target-modinfo-" + field
            run(name, wrapper + ["/usr/sbin/modinfo", "-F", field, "/usr/lib/modules/" + RELEASE + "/" + autofs[0]], env=guest_env)
            signature[field] = (work / (name + ".stdout")).read_text().strip()
            require(signature[field], "signed module metadata missing: " + field)
        btf = build["artifacts"]["kernel.btf"]
        profile = {"schema_version": 1, "profile": PROFILE, "kernel_release": RELEASE, "root_label": LABEL,
            "module_count": settings["module_count"], "firmware_file_count": 69, "runtime_manifest_sha256": identity(work / "runtime.json")["sha256"],
            "kernel_image_sha256": build["artifacts"]["Image"]["sha256"], "board_dtb_sha256": NATIVE_DTB_SHA,
            "kernel_btf_sha256": btf["sha256"], "kernel_btf_size": btf["bytes"],
            "public_signing_certificate_sha256": build["artifacts"]["signing-cert.der"]["sha256"],
            "autofs_module_signature": signature, "validation_tasks_max": 128,
            "validation_selinux_context": "system_u:system_r:sysadm_t:s0", "transient_selinux_context": "system_u:system_r:sysadm_t:s0",
            "transient_worker_sha256": derived["derived"]["guest_transient_worker.py"]["sha256"],
            "guest_result_writer_sha256": derived["derived"]["guest_result_file.py"]["sha256"],
            "host_result_reader_sha256": derived["derived"]["read_vm_result.py"]["sha256"],
            "audit_printk_opt_in_required": True, "audit_printk_interval_required": 0,
            "source_policy_sha256": POLICY, "original_source_policy_sha256": OLD_POLICY,
            "actual_exported_kernel_policy_sha256_predetermined": False,
            "early_bootstrap_sha256": portable["sha256"] if portable else BOOTSTRAP,
            "early_bootstrap_build_policy_sha256": POLICY, "early_bootstrap_embeds_policy_hash": False,
            "early_bootstrap_expected_policy_size": 3835468, "early_selinux_required": True,
            "initramfs_root_type_required": "tmpfs", "kernel_rdinit_required": "/init.tmpfs", "journal_acl_check": acls,
            "staging_receipt_sha256": identity(work / "r7-runtime-stage.json")["sha256"],
            "configured_module_sig_force": False, "vm_module_signature_enforcement_required": True,
            "module_enforcement_scope": "unique module.sig_enforce=1 and actual sysfs readback",
            "scope": "R7 construction; generic-VM acceptance remains separate from board-model and native acceptance"}
        save(work / "system-profile.json", profile)
        staging.copy_exact(work / "system-profile.json", old / "system-profile.json", staging.identity(work / "system-profile.json"))
        phase_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        run("configure", [sys.executable, "-B", "-O", recipe / "assemble_system.py", "configure"], env=phase_env)
        record["machine_id_permissions"] = machine_id_permissions(work)
        save(work / "machine-id-permissions.json", record["machine_id_permissions"])
        record["machine_id_permissions_proof"] = identity(work / "machine-id-permissions.json")
        record["public_config_permissions"] = public_config_permissions(work)
        save(work / "public-config-permissions.json", record["public_config_permissions"])
        record["public_config_permissions_proof"] = identity(work / "public-config-permissions.json")
        run("initrd", [sys.executable, "-B", "-O", recipe / "assemble_system.py", "initrd"], env=phase_env, timeout=3600)
        archive_reports = {}
        for role, name in (("production", "initramfs-production-qualified.img"), ("maintenance", "initramfs-maintenance-qualified.img")):
            archive_reports[role] = verify_archive_modules(work / name, recipe, contract, required, graph)
        save(work / "r7-initrd-modules.json", archive_reports)
        run("image", [sys.executable, "-B", "-O", recipe / "assemble_system.py", "image"], env=phase_env, timeout=3600)
        require(inspector.inspect_root_module_tree(root, contract)["passed"], "R7 root module tree changed after construction")
        require(staging.firmware_inventory(root) == firmware, "R7 root firmware changed")
        if native_console:
            for name, expected in record["native_userspace_probe"]["files"].items():
                target = root / name
                require({**identity(target), "mode": stat.S_IMODE(target.lstat().st_mode)} == expected,
                        "native probe payload changed during construction")
            require(os.readlink(root / NATIVE_PROBE_LINK) == NATIVE_PROBE_UNIT,
                    "native probe wants link changed during construction")
        require(qualify_kernel(repo, kernel, expected_build_sha, native_console=native_console, native_display=native_display)[0] == build,
                "R7 build inputs changed")
        if portable:
            require(qualify_portable_bootstrap(repo, portable_bootstrap_build) == portable,
                    "portable bootstrap inputs changed")
        canonical("source-tree-after", staging.BASE / "rootfs")
        for name, expected in frozen.items():
            pinned(repo / name, expected)
        pinned(Path(__file__), record["constructor"])
        for name, expected in derived["derived"].items():
            require(staging.identity(recipe / name) == expected, "derived recipe changed: " + name)
        pinned(work / "machine-id-permissions.json", record["machine_id_permissions_proof"])
        record["machine_id_permissions_reverification"] = machine_id_permissions(work, record["machine_id_permissions"])
        pinned(work / "public-config-permissions.json", record["public_config_permissions_proof"])
        record["public_config_permissions_reverification"] = public_config_permissions(work, record["public_config_permissions"])
        cancelled()
        image = work / "fedora45-research7-rpmh-clock.ext4"
        record.update(complete=True, rootfs={"path": str(image), **identity(image), "label": LABEL},
                      initrd={"path": str(work / "initramfs-production-qualified.img"), **identity(work / "initramfs-production-qualified.img")},
                      module_count=settings["module_count"], supplier_closure=required, archive_module_checks=archive_reports,
                      profile=identity(work / "system-profile.json"), retained_inputs_reverified=True)
    except BaseException as error:
        record["error"] = repr(error)
        raise
    finally:
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic() - started)
        save(work / "r7-construction-result.json", record)
        for number, previous in handlers.items():
            signal.signal(number, previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--kernel-work", type=Path, required=True)
    parser.add_argument("--build-result-sha256", required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--portable-bootstrap-build", type=Path,
                        help="reviewed portable early-init build-result.json; default uses frozen V4")
    parser.add_argument("--native-console", action="store_true",
                        help="construct the fresh 80-module native console profile with builtin ICC providers")
    parser.add_argument("--native-display", action="store_true",
                        help="require the matching fresh builtin DP/Type-C supplier profile")
    args = parser.parse_args()
    construct(args.repo, args.kernel_work, args.build_result_sha256, args.work, args.portable_bootstrap_build,
              native_console=args.native_console, native_display=args.native_display)
