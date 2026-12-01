#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recover control inputs and continue the owned HWEN cache after two failures.

Historical receipts and source are immutable. Only attempt01/out is a mutable
cache. No private key is inspected, hashed or copied; Kbuild alone consumes its own key.
This producer requires the separately reviewed, live bounded outer launcher.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import select
import selectors
import subprocess
from pathlib import Path
import shutil
import signal
import stat
import sys
import time

sys.dont_write_bytecode = True
CONTROL_ROOT = Path("/build-hwen-91bf/hwen-control-recovery-01")
PREP = CONTROL_ROOT / "hwen-continuation-preparation03"
SELF = PREP / "continue_hwen.py"
OUTER = PREP / "run_continuation.py"
# Kept unbound until the FD implementation and this exact outer are accepted.
REVIEWED_OUTER_SHA = None
REVIEWED_RECOVERY_SHA = None
REVIEWED_SYSROOT_CLOSURE_SHA = None
RECOVERY_INPUTS = CONTROL_ROOT / "recovery-inputs.json"
SYSROOT_CLOSURE = CONTROL_ROOT / "compiler-closure.json"
BASELINE_QUALIFIER = CONTROL_ROOT / "hwen-baseline-recovery-preparation01/recover_baseline.py"
RECONSTRUCTED_BASELINE = CONTROL_ROOT / "recovered-baseline01/linux"
BASELINE_RESULT = CONTROL_ROOT / "recovered-baseline01/recovery-result.json"
BASELINE_OUTER_RESULT = CONTROL_ROOT / "recovered-baseline01-wrapper-result.json"
BASELINE_INVENTORY = CONTROL_ROOT / "recovered-baseline01/baseline-source-inventory.json"
RECOVERY_READ_LIMIT = 32 * 1024**2
RECOVERY_STAT_KEYS = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink",
                      "st_size", "st_mtime_ns", "st_ctime_ns")
REPO = CONTROL_ROOT / "ktz-sync-repo02"
HERE = REPO / "scripts/research/system-kernel/research7-rpmh-clock"
SUPPORT_SHA = "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
ORIGINAL_RECIPE_SHA = "66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15"
# Pin before import; the import has no build action and bytecode is disabled.
require_support = hashlib.sha256((HERE / "hwen_recipe_support.py").read_bytes()).hexdigest()
if require_support != SUPPORT_SHA:
    raise RuntimeError("frozen public support recipe differs")
sys.path.insert(0, str(HERE))
from hwen_recipe_support import (Runner, canonical_dir, identity, legacy, pin,
                                 read_json, require, save, stamp, utc)
pin(HERE / "hwen_recipe_support.py", SUPPORT_SHA)

SCHEMA = "tb371fc-rpmh-hwen-continuation-v3"
PROFILE = "r7-native-display-hwen-recovered-v3"
LARGE = Path("/build-hwen-91bf")
PARENT = LARGE / "r7-rpmh-clock-display-hwen-91bf-01"
SOURCE = PARENT / "linux"
CACHE = PARENT / "out"
WORK = LARGE / "r7-rpmh-clock-display-hwen-continuation-91bf-03"
CLAIM = LARGE / "hwen-continuation03-launch.json"
OUTER_RESULT = LARGE / "hwen-continuation03-wrapper-result.json"
PARENT_OUTER = Path("/work/continue-91bf-linux/hwen-full-build-wrapper01-result.json")
PARENT_ID = {"bytes": 25644, "sha256": "281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"}
PARENT_LOG_ID = {"bytes": 174274, "sha256": "be4eea809d9f510a9497080f31eb3464c168528423b0c7dd5f6907aca5577c1d"}
PARENT_OUTER_ID = {"bytes": 4836, "sha256": "2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092"}
SOURCE_ID = {"bytes": 17407395, "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"}
ATTEMPT_CERT_ID = {"bytes": 1324, "sha256": "738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d"}
TOTAL_SECONDS = 32400
PHASE_SECONDS = 7200

# Exact second failure: attempt01's bounded outer exhausted descriptors.
# The previous output remains an unqualified mutable cache, never an artifact.
PREVIOUS_WORK = LARGE / "r7-rpmh-clock-display-hwen-continuation-91bf-01"
PREVIOUS_PREP = Path("/work/continue-91bf-linux/hwen-continuation-preparation01")
PREVIOUS_OUTER = LARGE / "hwen-continuation01-wrapper-result.json"
PREVIOUS_CLAIM = LARGE / "hwen-continuation01-launch.json"
PREVIOUS_LOG = LARGE / "hwen-continuation01.log"
PREVIOUS_HOST_COPY = Path("/work/continue-91bf-linux/hwen-continuation-preparation02/public-failure-inputs/continuation01-host-result.json")
PREVIOUS_HOST_ORIGIN = "/home/ezra/tmp/tb371fc-publish-91bf/hwen-continuation-host-01/host-result.json"
PREVIOUS_ID = {"bytes": 22067, "sha256": "b53e8ee8e03b2bdabe4b92f63b84d19d3686eff956050593ef18f2002cca0d0a"}
PREVIOUS_OUTER_ID = {"bytes": 437647, "sha256": "3007731c1bea37a1362250b640a55d0eb1b7712e1bac93aed313fa84bccdef86"}
PREVIOUS_CLAIM_ID = {"bytes": 875, "sha256": "934395931c2071ef604ab11360b35e8d1b667d947cfaeb92d010f1bce8590970"}
PREVIOUS_HOST_ID = {"bytes": 7107, "sha256": "c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1"}
PREVIOUS_PRODUCER_ID = {"bytes": 47975, "sha256": "9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"}
PREVIOUS_WRAPPER_ID = {"bytes": 35980, "sha256": "c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"}
PREVIOUS_LOG_ID = {"bytes": 2881, "sha256": "1098d3dc6da1b3d6e986174ec99f6ae125a5893087c173f03d07b6dcb50572e2"}
PREVIOUS_FAILED_LOG_ID = {"bytes": 378, "sha256": "8c2c7ead8f15b331a05bea028691cdcf27b66288edc81ef5c2728c1249f555ce"}
PREVIOUS_BUDGET = 10800
SPACE_FLOOR = 12 * 1024**3
PARENT_PHASES = [
 "toolchain-clang", "toolchain-ld-lld", "toolchain-pahole", "verify-frozen-source",
 "copy-source", "verify-copied-source", "prepare-hwen-delta", "verify-patched-source",
 "olddefconfig", "kernel-modules"]

RELEASE = "6.12.114-tb371fc-research7-rpmh-clock"
BASE_WORK = Path("/work/r7-rpmh-clock-display-91bf-01")
OUTPUT_PARENTS = frozenset((Path("/work"), Path("/build-hwen-91bf")))
BASE_RECEIPT_SHA = "69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b"
BASE_INVENTORY_SHA = "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"
CONFIG_SHA = "db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"
OLD_CERT_SHA = "8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893"
MODULE_PATHS_SHA = "475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"
SIGNATURE_SHA = "8e7fb179b500bf13cfadd3843fdb3104a5740005f1cd394f2be8112732ee0082"
ABI_SHA = "3006bbbe427c512cf118f9fd7ffc9c08ae2957f9f629cab19b6c00a9f0bc7bbb"
PREPARE_SHA = "66c5997e570d4d2f61a9a74ef53a8158732f7a62964cedac0f6d0fb6bcc6c593"
PATCH = "mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch"
PATCH_SHA = "139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"
DTS_NAME = "sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts"
DTS_REL = "arch/arm64/boot/dts/qcom/" + DTS_NAME
DTS_SOURCE = "mainline-port/backports/linux-6.12/" + DTS_NAME
DTS_ID = {"bytes": 1492, "sha256": "a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"}
DTB_TARGET = "qcom/" + DTS_NAME[:-4] + ".dtb"
DTB_ID = {"bytes": 127320, "sha256": "6739976f03cb2969283f185be821f611c5e6c0714bd1673fd0839374ad68116d"}
CHANGED = {
 "drivers/video/backlight/tb371fc-ktz8866.c":
  {"bytes": 6172, "sha256": "eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99"},
 "drivers/video/backlight/Kconfig":
  {"bytes": 14544, "sha256": "c293ee45e23f5d117f457d06d2b99a60772202fbc1d71c98105ec150ecec7f4c"},
}
BASE_DRIVER = {"bytes": 5311, "sha256": "5e52309b0c1d6b836273efd1161bf862683dbf6b8b58b3095d04a360f9faab59"}
BASE_KCONFIG = {"bytes": 14531, "sha256": "3923e7bb7be44bef64c1eb5241101cf4d7b1dd95710e5c5ee6ea7e59a72df5d6"}
PREFIX = "modules/lib/modules/" + RELEASE + "/"
KTZ_MODULE = "kernel/drivers/video/backlight/tb371fc-ktz8866.ko"
REGULATOR_IMPORT = "devm_regulator_get_enable_optional"
METADATA = ("modules.builtin", "modules.builtin.modinfo", "modules.order")
ARTIFACTS = {"Image", "board.dtb", "kernel.config", "kernel.release", "Module.symvers",
             "System.map", "signing-cert.der", "kernel.btf", *METADATA}
EXPECTED_PHASES = [
 "toolchain-clang", "toolchain-ld-lld", "toolchain-pahole", "verify-continuation-source",
 "continue-kernel-modules", "diagnostic-dtb", "modules-install",
 "module-signatures", "module-abi", "ktz-regulator-import", "extract-kernel-btf",
 "verify-final-source", "verify-recovered-baseline-source"]
TOOLCHAIN = {"clang": "Debian clang version 19.1.7 (3+b1)",
             "ld.lld": "Debian LLD 19.1.7 (compatible with GNU linkers)", "pahole": "v1.30"}


# All of these are public, finite evidence files. Host-origin byte identities
# are retained separately; descriptors always describe their actual C1 copies.
COMPILER_EVIDENCE_ROOT = CONTROL_ROOT / "compiler-evidence01"
COMPILER_PROBE = CONTROL_ROOT / "hwen-compiler-tools-closure-read01/result.json"
COMPILER_CC = "CC=clang --sysroot=/work/research5-services/target-sysroot"
COMPILER_MISSING_SYSROOT = Path("/work/research5-services/target-sysroot")
COMPILER_PATH = "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin"
COMPILER_INCLUDE = "/usr/lib/llvm-19/lib/clang/19/include"
COMPILER_QUERY_ARGV = [
    ["clang", "--version"], ["ld.lld", "--version"], ["pahole", "--version"],
    ["clang", "--sysroot=/work/research5-services/target-sysroot",
     "-print-file-name=include"],
    ["clang", "--sysroot=/work/research5-services/target-sysroot",
     "--target=arm-linux-gnueabi", "-print-file-name=include"],
]
COMPILER_QUERY_NAMES = ["clang-version", "ld-lld-version", "pahole-version",
                        "main-cc-include", "compat-cc-include"]
COMPILER_TOOL_IDS = {
    "clang": {"path": "/usr/lib/llvm-19/bin/clang", "bytes": 132352,
              "sha256": "0a3c55936ac43954fbe4914e6e73b577ca9e35e75d89ef13d3e28c187f41ca1a"},
    "ld.lld": {"path": "/usr/lib/llvm-19/bin/lld", "bytes": 5634096,
               "sha256": "7a2fd87d82662beac4371a1a21067b37cd4b7d43777aa61c089d85c45f772f6e"},
    "pahole": {"path": "/usr/bin/pahole", "bytes": 237184,
               "sha256": "b1e75981a1ef4a79eca394f420f63808ec6a8135ed742b46512430abe69c6134"},
}
COMPILER_EVIDENCE_SPECS = {
    "tools_probe": (COMPILER_PROBE, 29202,
        "33d94ff8c4acf9e00eda0f3012c2fe9e10972b5cafb3a63ecedd43bbe3362bbe"),
    "partial_scan": (COMPILER_EVIDENCE_ROOT / "kernel-userprogs-public-inputs.json", 2822526,
        "b56b790121f73faf4781f0f2e7c4ad3ae2e4fc6639df9f19c039da76860faef6"),
    "partial_host": (COMPILER_EVIDENCE_ROOT / "partial-host-result.json", 6339,
        "51735a8ce1ef61d185751b78b08953b63ab3b848e1da646dad0d71aa4cbdb3b2"),
    "difference_stream": (COMPILER_EVIDENCE_ROOT / "construction-difference-events.jsonl", 2136347,
        "f72b1431b73f9a22964b2a171c6dabd1dfc5398361f63bb62e07e2a685625ff3"),
    "difference_terminal": (COMPILER_EVIDENCE_ROOT / "worker-terminal.json", 58169,
        "3b7eb0b99e76ea61049da0b12902c28318dec92be3a73f54ff5949ccf0efbb41"),
    "difference_host": (COMPILER_EVIDENCE_ROOT / "difference-host-result.json", 32866,
        "05fa842d6cab361c0dda14fff297c4efa05179c66062206d4a6254f8d3f1e524"),
    "compiler_sources": (REPO / "docs/research/2026-11-30/evidence/ktz8866-hwen-fd-recovery/recovery-inputs/compiler-public-inputs.json", 402982,
        "7381cf5be1f4a310fa7cb11ce79da45cf23180f43efd2147c390cdf7b50e64ab"),
    "root_kbuild": (COMPILER_EVIDENCE_ROOT / "Kbuild", 2573,
        "339b9ec44fce768d901a27e9e697f8bb5c924508cfd2c578c9fe03c50c3c32cd"),
    "bpf_makefile": (COMPILER_EVIDENCE_ROOT / "bpf-Makefile", 1999,
        "ae1e87573e14afaf6cf62cbd2c56ed1f2361ad510fae63249c3a6bded873e1fd"),
    "configuration": (CONTROL_ROOT / "public-inputs/baseline-kernel.config", 223595, CONFIG_SHA),
    "source_inventory": (PARENT / "source-inventory.json", SOURCE_ID["bytes"], SOURCE_ID["sha256"]),
}
COMPILER_SAMPLES = frozenset(
    "samples/" + name + "/Makefile" for name in (
        "auxdisplay", "binderfs", "cgroup", "connector", "fanotify", "hidraw",
        "landlock", "mei", "pfsm", "seccomp", "timers", "uhid", "vfs",
        "watch_queue", "watchdog"))
COMPILER_EXPLICIT_ENTRIES = frozenset((
    "samples/Makefile", "kernel/bpf/preload/Makefile", "kernel/Makefile",
    "arch/arm64/kernel/vdso/Makefile", "arch/arm64/kernel/vdso32/Makefile",
    "scripts/Makefile.clang"))
COMPILER_SOURCE_NAMES = frozenset((
    "Makefile", "arch/arm64/Makefile", "scripts/Makefile.build",
    "scripts/Makefile.compiler", "scripts/Makefile.host", "scripts/Makefile.lib",
    "scripts/Makefile.modfinal", "scripts/Makefile.userprogs",
    "scripts/Makefile.vmlinux", "scripts/link-vmlinux.sh"))
COMPILER_COMMAND_IDS = {
    "drivers/video/backlight/.tb371fc-ktz8866.o.cmd":
        {"bytes": 100492, "sha256": "54a71e0415abc7cfbeec8fe5da043b7fcf8cad4045966e4275721137d02b36aa"},
    "init/.main.o.cmd":
        {"bytes": 126599, "sha256": "10b3f016d389f8a5d7350a9767d26a63859842e89856d089fd38b54f7ffb0f7c"},
}


# Exact historical origins; these strings do not name a recreated old namespace.
ORIGIN_BINDINGS = {
    "/build-hwen-91bf/hwen-continuation01-launch.json": {
        "identity": {
            "bytes": 875,
            "sha256": "934395931c2071ef604ab11360b35e8d1b667d947cfaeb92d010f1bce8590970"
        },
        "actual_path": "/build-hwen-91bf/hwen-continuation01-launch.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/hwen-continuation01-wrapper-result.json": {
        "identity": {
            "bytes": 437647,
            "sha256": "3007731c1bea37a1362250b640a55d0eb1b7712e1bac93aed313fa84bccdef86"
        },
        "actual_path": "/build-hwen-91bf/hwen-continuation01-wrapper-result.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/hwen-continuation01.log": {
        "identity": {
            "bytes": 2881,
            "sha256": "1098d3dc6da1b3d6e986174ec99f6ae125a5893087c173f03d07b6dcb50572e2"
        },
        "actual_path": "/build-hwen-91bf/hwen-continuation01.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/baseline-source-inventory.json": {
        "identity": {
            "bytes": 17407164,
            "sha256": "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/baseline-source-inventory.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/build-result.json": {
        "identity": {
            "bytes": 25644,
            "sha256": "281fd993d581305bbc6d36fc7d9648ab3463dc729bc37758e76e72c733da3d49"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/build-result.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/copied-source-inventory.json": {
        "identity": {
            "bytes": 17407164,
            "sha256": "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/copied-source-inventory.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/copy-source.log": {
        "identity": {
            "bytes": 0,
            "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/copy-source.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/hwen-delta/prepare-result.json": {
        "identity": {
            "bytes": 2320,
            "sha256": "6000b911ccae170d1f7f50a0f923de05dea730e03d00c6a2a894e0db1c75b2ef"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/hwen-delta/prepare-result.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/kernel-modules.log": {
        "identity": {
            "bytes": 174274,
            "sha256": "be4eea809d9f510a9497080f31eb3464c168528423b0c7dd5f6907aca5577c1d"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/kernel-modules.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/olddefconfig.log": {
        "identity": {
            "bytes": 848,
            "sha256": "9badb31fdf18927dfba3e7a569252fab85ce3d361279845598ca4ac78a45e7b3"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/olddefconfig.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/prepare-hwen-delta.log": {
        "identity": {
            "bytes": 2320,
            "sha256": "6000b911ccae170d1f7f50a0f923de05dea730e03d00c6a2a894e0db1c75b2ef"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/prepare-hwen-delta.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/source-inventory.json": {
        "identity": {
            "bytes": 17407395,
            "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/source-inventory.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-clang.log": {
        "identity": {
            "bytes": 118,
            "sha256": "d55fcb3e9abb393ac95ffffa5fe52c13c79abead018abb911a0f46a324b0f91d"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-clang.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-ld-lld.log": {
        "identity": {
            "bytes": 48,
            "sha256": "e3d624696544a4d73ac6c4f364ddf6f6fbcd9b1b959025c7997f02fe2ffa4a13"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-ld-lld.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-pahole.log": {
        "identity": {
            "bytes": 6,
            "sha256": "fc151023d2b883ab5535ed5fde59110788a12fa1e6f179a30992d81bee72c311"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/toolchain-pahole.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-copied-source.log": {
        "identity": {
            "bytes": 131,
            "sha256": "0e7388f9e7184b8e20cf47fc35446ec78d8cd264cfc7e71f5646bcf86e54b54f"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-copied-source.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-frozen-source.log": {
        "identity": {
            "bytes": 131,
            "sha256": "0e7388f9e7184b8e20cf47fc35446ec78d8cd264cfc7e71f5646bcf86e54b54f"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-frozen-source.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-patched-source.log": {
        "identity": {
            "bytes": 131,
            "sha256": "2ca6f7dd179119ec496c2924f3ad971f67a1a0323d6a63332b17e832bf68be51"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/verify-patched-source.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/build-result.json": {
        "identity": {
            "bytes": 22067,
            "sha256": "b53e8ee8e03b2bdabe4b92f63b84d19d3686eff956050593ef18f2002cca0d0a"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/build-result.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/continue-kernel-modules.log": {
        "identity": {
            "bytes": 378,
            "sha256": "8c2c7ead8f15b331a05bea028691cdcf27b66288edc81ef5c2728c1249f555ce"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/continue-kernel-modules.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/source-inventory.json": {
        "identity": {
            "bytes": 17407395,
            "sha256": "7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/source-inventory.json",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-clang.log": {
        "identity": {
            "bytes": 118,
            "sha256": "d55fcb3e9abb393ac95ffffa5fe52c13c79abead018abb911a0f46a324b0f91d"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-clang.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-ld-lld.log": {
        "identity": {
            "bytes": 48,
            "sha256": "e3d624696544a4d73ac6c4f364ddf6f6fbcd9b1b959025c7997f02fe2ffa4a13"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-ld-lld.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-pahole.log": {
        "identity": {
            "bytes": 6,
            "sha256": "fc151023d2b883ab5535ed5fde59110788a12fa1e6f179a30992d81bee72c311"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/toolchain-pahole.log",
        "resolution": "preserved-public-path"
    },
    "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/verify-continuation-source.log": {
        "identity": {
            "bytes": 131,
            "sha256": "2ca6f7dd179119ec496c2924f3ad971f67a1a0323d6a63332b17e832bf68be51"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/verify-continuation-source.log",
        "resolution": "preserved-public-path"
    },
    "/work/continue-91bf-linux/hwen-continuation-preparation01/continue_hwen.py": {
        "identity": {
            "bytes": 47975,
            "sha256": "9bba36d7f58e1ad94b335416206f32ed62b1ec0a4dea40e43c49013861917b3e"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/continuation01-producer.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/hwen-continuation-preparation01/run_continuation.py": {
        "identity": {
            "bytes": 35980,
            "sha256": "c704f289544caf167fda77d6bc61bff27541bf8fb99deea48e6b54a42f8df634"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/continuation01-outer.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/hwen-continuation-preparation02/public-failure-inputs/continuation01-host-result.json": {
        "identity": {
            "bytes": 7107,
            "sha256": "c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/continuation01-host-result.json",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/hwen-full-build-wrapper01-result.json": {
        "identity": {
            "bytes": 4836,
            "sha256": "2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/parent-wrapper.json",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch": {
        "identity": {
            "bytes": 5513,
            "sha256": "139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts": {
        "identity": {
            "bytes": 1492,
            "sha256": "a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/display/prepare_ktz_hwen.py": {
        "identity": {
            "bytes": 5951,
            "sha256": "66c5997e570d4d2f61a9a74ef53a8158732f7a62964cedac0f6d0fb6bcc6c593"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/display/prepare_ktz_hwen.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/display/verify_module_signatures.py": {
        "identity": {
            "bytes": 13706,
            "sha256": "8e7fb179b500bf13cfadd3843fdb3104a5740005f1cd394f2be8112732ee0082"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/display/verify_module_signatures.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py": {
        "identity": {
            "bytes": 33925,
            "sha256": "de6d56c3db0c8b2c3a31d2ca72de9a0524ebc815a15841918e862aa81202482a"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_hwen_candidate.py": {
        "identity": {
            "bytes": 27036,
            "sha256": "66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_hwen_candidate.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen-module-paths.json": {
        "identity": {
            "bytes": 4104,
            "sha256": "475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen-module-paths.json",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py": {
        "identity": {
            "bytes": 9459,
            "sha256": "9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/verify_module_abi.py": {
        "identity": {
            "bytes": 8756,
            "sha256": "3006bbbe427c512cf118f9fd7ffc9c08ae2957f9f629cab19b6c00a9f0bc7bbb"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/verify_module_abi.py",
        "resolution": "recovered-public-bytes"
    },
    "/work/r7-rpmh-clock-display-91bf-01/build-result.json": {
        "identity": {
            "bytes": 36127,
            "sha256": "69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/baseline-build.json",
        "resolution": "recovered-public-bytes"
    },
    "/work/r7-rpmh-clock-display-91bf-01/expected-module-paths.json": {
        "identity": {
            "bytes": 4104,
            "sha256": "475a7e0e910618d540c7690eea60c7085e4c725d2c099a3eeda64ec65758eb97"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02/scripts/research/system-kernel/research7-rpmh-clock/hwen-module-paths.json",
        "resolution": "recovered-public-bytes"
    },
    "/work/r7-rpmh-clock-display-91bf-01/out/.config": {
        "identity": {
            "bytes": 223595,
            "sha256": "db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381"
        },
        "actual_path": "/build-hwen-91bf/hwen-control-recovery-01/public-inputs/baseline-kernel.config",
        "resolution": "recovered-public-bytes"
    },
    "/work/r7-rpmh-clock-display-91bf-01/out/certs/signing_key.x509": {
        "identity": {
            "bytes": 1324,
            "sha256": "8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893"
        },
        "actual_path": None,
        "resolution": "historical-unavailable"
    },
    "/work/r7-rpmh-clock-display-91bf-01/source-inventory.json": {
        "identity": {
            "bytes": 17407164,
            "sha256": "e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31"
        },
        "actual_path": "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/baseline-source-inventory.json",
        "resolution": "recovered-public-bytes"
    }
}
HISTORICAL_PARENT_ARGV = [
    [
        "clang",
        "--version"
    ],
    [
        "ld.lld",
        "--version"
    ],
    [
        "pahole",
        "--version"
    ],
    [
        "python3",
        "-B",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py",
        "inventory",
        "--legacy",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py",
        "--source",
        "/work/r7-rpmh-clock-display-91bf-01/linux",
        "--output",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/baseline-source-inventory.json"
    ],
    [
        "cp",
        "-a",
        "--reflink=auto",
        "--no-clobber",
        "/work/r7-rpmh-clock-display-91bf-01/linux",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux"
    ],
    [
        "python3",
        "-B",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py",
        "inventory",
        "--legacy",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py",
        "--source",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "--output",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/copied-source-inventory.json"
    ],
    [
        "python3",
        "-B",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/display/prepare_ktz_hwen.py",
        "--repo",
        "/work/continue-91bf-linux/ktz-sync-repo",
        "--kernel-source",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "--output",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/hwen-delta"
    ],
    [
        "python3",
        "-B",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py",
        "inventory",
        "--legacy",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py",
        "--source",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "--output",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/source-inventory.json"
    ],
    [
        "make",
        "-C",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "O=/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out",
        "KCONFIG_CONFIG=.config",
        "ARCH=arm64",
        "LLVM=1",
        "CC=clang --sysroot=/work/research5-services/target-sysroot",
        "olddefconfig"
    ],
    [
        "make",
        "-C",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "O=/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out",
        "KCONFIG_CONFIG=.config",
        "ARCH=arm64",
        "LLVM=1",
        "CC=clang --sysroot=/work/research5-services/target-sysroot",
        "Image",
        "modules"
    ]
]
HISTORICAL_PREVIOUS_ARGV = [
    [
        "clang",
        "--version"
    ],
    [
        "ld.lld",
        "--version"
    ],
    [
        "pahole",
        "--version"
    ],
    [
        "python3",
        "-B",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/hwen_recipe_support.py",
        "inventory",
        "--legacy",
        "/work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py",
        "--source",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "--output",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-continuation-91bf-01/source-inventory.json"
    ],
    [
        "make",
        "-C",
        "/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux",
        "O=/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/out",
        "KCONFIG_CONFIG=.config",
        "ARCH=arm64",
        "LLVM=1",
        "CC=clang --sysroot=/work/research5-services/target-sysroot",
        "Image",
        "modules"
    ]
]


def require_recovery_gates():
    """None means preparation only, before any claim, output, or tool spawn."""
    for name, value in (("recovery inputs", REVIEWED_RECOVERY_SHA),
                        ("compiler/sysroot closure", REVIEWED_SYSROOT_CLOSURE_SHA)):
        require(type(value) is str, "unbound preparation: reviewed " + name + " SHA required")
        digest(value)
    return {"recovery_inputs_sha256": REVIEWED_RECOVERY_SHA,
            "compiler_closure_sha256": REVIEWED_SYSROOT_CLOSURE_SHA}

def payload_id(row):
    require(type(row) is dict and type(row.get("bytes")) is int and row["bytes"] >= 0,
            "public payload identity required")
    return {"bytes": row["bytes"], "sha256": digest(row["sha256"])}

def validate_descriptor(row, path, wanted=None):
    require(type(row) is dict and set(row) == {"path", "bytes", "sha256", "stat"}
            and row["path"] == str(path), "exact current-namespace descriptor required")
    value = payload_id(row)
    if wanted is not None:
        require(value == wanted if type(wanted) is dict else value["sha256"] == wanted,
                "current public copy identity differs")
    stamp_row = row["stat"]
    require(type(stamp_row) is dict and set(stamp_row) == set(RECOVERY_STAT_KEYS)
            and all(type(stamp_row[k]) is int for k in RECOVERY_STAT_KEYS)
            and stat.S_ISREG(stamp_row["st_mode"]) and stamp_row["st_nlink"] == 1
            and stamp_row["st_size"] == row["bytes"] and stamp_row["st_uid"] == 0
            and stamp_row["st_gid"] == 0, "ordinary root-owned current file/full integer stat required")
    return row

def read_current(path, wanted=None):
    """Read actual public bytes; never resolves, manufactures, or skips an origin."""
    path = Path(path)
    require(path.is_absolute() and path.resolve(strict=True) == path and not path.is_symlink(),
            "canonical actual public input required")
    before = stamp(path)
    require(stat.S_ISREG(before["st_mode"]) and before["st_nlink"] == 1
            and before["st_uid"] == before["st_gid"] == 0
            and before["st_size"] <= RECOVERY_READ_LIMIT, "bounded ordinary public input required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        require(all(getattr(os.fstat(fd), k) == v for k, v in before.items()), "opened input changed")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(RECOVERY_READ_LIMIT + 1)
        require(len(raw) == before["st_size"] and stamp(path) == before
                and all(getattr(os.fstat(fd), k) == v for k, v in before.items()),
                "actual public input changed while reading")
    finally:
        os.close(fd)
    row = {"path": str(path), "bytes": len(raw),
           "sha256": hashlib.sha256(raw).hexdigest(), "stat": before}
    validate_descriptor(row, path, wanted)
    return raw, row

def historical_certificate_loss():
    return {
        "role": "baseline-public-certificate",
        "origin_path": str(BASE_WORK / "out/certs/signing_key.x509"),
        "historical_identity": {"bytes": 1324, "sha256": OLD_CERT_SHA},
        "availability": "not-recovered-in-declared-input-set",
        "actual_file": None,
        "payload_bytes_read_this_attempt": False,
        "payload_sha256_recomputed_this_attempt": False,
        "cryptographic_reverification_this_attempt": False,
        "original_namespace_stat_reproduced": False,
        "replacement_payload_used": False,
        "required_by_current_module_signature_algorithm": False,
        "historical_attestations": [
            {"receipt": {"bytes": 36127, "sha256": BASE_RECEIPT_SHA},
             "field": "new_signing_certificate"},
            {"receipt": PARENT_ID, "field": "inputs.baseline_public_certificate"},
            {"receipt": PREVIOUS_ID, "field": "inputs.parent-input-baseline_public_certificate"},
        ],
    }

def validate_recovery_manifest(record):
    require(type(record) is dict
            and record.get("schema") == "tb371fc-hwen-recovered-public-inputs-v3"
            and record.get("complete") is True and record.get("passed") is True
            and record.get("control_root") == str(CONTROL_ROOT)
            and record.get("repository") == str(REPO)
            and record.get("source") == str(SOURCE)
            and record.get("mutable_cache") == str(CACHE)
            and record.get("original_namespace_continuity_claimed") is False
            and record.get("original_receipts_modified") is False
            and record.get("private_key_read") is False
            and record.get("attempt02_executed") is False,
            "explicit completed recovery contract required; no original namespace continuity")
    bindings = record.get("origin_bindings")
    require(type(bindings) is dict and set(bindings) == set(ORIGIN_BINDINGS),
            "origin-to-actual table must be the exact closed public input set")
    for origin, spec in ORIGIN_BINDINGS.items():
        row = bindings[origin]
        require(type(row) is dict
                and set(row) == {"origin_path", "historical_identity", "resolution", "actual_file"}
                and row["origin_path"] == origin and row["historical_identity"] == spec["identity"]
                and row["resolution"] == spec["resolution"], "historical origin/pin changed: " + origin)
        if spec["actual_path"] is None:
            require(row["actual_file"] is None, "lost historical certificate cannot be replaced")
        else:
            validate_descriptor(row["actual_file"], spec["actual_path"], spec["identity"])
    require(record.get("unavailable_inputs") == [historical_certificate_loss()],
            "exactly the old 8415 public certificate payload may remain unavailable")
    baseline = record.get("baseline_source_recovery")
    require(type(baseline) is dict
            and set(baseline) == {"qualifier", "producer_receipt", "outer_receipt", "inventory",
                                 "source_path", "original_baseline_directory_preserved"}
            and baseline["source_path"] == str(RECONSTRUCTED_BASELINE)
            and baseline["original_baseline_directory_preserved"] is False,
            "reconstructed source cannot masquerade as the original baseline directory")
    validate_descriptor(baseline["qualifier"], BASELINE_QUALIFIER)
    validate_descriptor(baseline["producer_receipt"], BASELINE_RESULT)
    validate_descriptor(baseline["outer_receipt"], BASELINE_OUTER_RESULT)
    validate_descriptor(baseline["inventory"], BASELINE_INVENTORY,
                        {"bytes": 17407164, "sha256": BASE_INVENTORY_SHA})
    return record

def compiler_payload(raw):
    require(type(raw) is bytes, "compiler evidence must retain original bytes")
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def compiler_stat(value, kind, size=None):
    require(type(value) is dict and set(value) == set(RECOVERY_STAT_KEYS)
            and all(type(value[k]) is int for k in RECOVERY_STAT_KEYS)
            and value["st_dev"] >= 0 and value["st_ino"] > 0
            and value["st_nlink"] > 0 and value["st_size"] >= 0
            and value["st_uid"] == value["st_gid"] == 0,
            "compiler evidence requires full current integer metadata")
    mode_ok = {"file": stat.S_ISREG, "directory": stat.S_ISDIR, "symlink": stat.S_ISLNK}
    require(kind in mode_ok and mode_ok[kind](value["st_mode"])
            and (size is None or value["st_size"] == size),
            "compiler evidence metadata type/size differs")
    return value


def compiler_read_row(row, path, wanted):
    require(type(row) is dict and row.get("path") == str(path)
            and payload_id(row) == wanted,
            "sampled compiler input path/byte identity differs")
    before = compiler_stat(row.get("stat_before"), "file", wanted["bytes"])
    after = compiler_stat(row.get("stat_after"), "file", wanted["bytes"])
    require(before == after, "sampled compiler input changed during read")
    return before


def compiler_utf8(row, path, wanted):
    require(type(row) is dict and row.get("path") == str(path)
            and payload_id(row) == wanted and type(row.get("raw_utf8")) is str,
            "complete original compiler text required")
    raw = row["raw_utf8"].encode("utf-8")
    require(compiler_payload(raw) == wanted, "compiler raw text/identity differs")
    return row["raw_utf8"]


def validate_compiler_probe(probe, inventory):
    require(type(probe) is dict
            and probe.get("schema") == "tb371fc-hwen-compiler-tools-resource-probe-v1"
            and probe.get("complete") is True and probe.get("passed") is True
            and probe.get("cancelled_signal") is None
            and probe.get("complete_sysroot_closure_claimed") is False
            and probe.get("cc_argument") == COMPILER_CC
            and probe.get("source_inventory_reference") == SOURCE_ID
            and probe.get("historical_binary_hashes_available") is False
            and probe.get("query_count") == 5 and probe.get("query_seconds") == 45
            and probe.get("worker_budget_seconds") == 600
            and type(probe.get("elapsed_seconds")) in (int, float)
            and math.isfinite(probe["elapsed_seconds"]) and 0 <= probe["elapsed_seconds"] < 600
            and probe.get("total_executable_content_bytes_read") ==
                2 * sum(row["bytes"] for row in COMPILER_TOOL_IDS.values()),
            "exact completed finite compiler probe required")
    for key in ("compile_or_make_executed", "full_source_inventory_performed",
                "include_file_contents_read", "missing_sysroot_recreated",
                "old_initramfs_read", "private_key_read", "automatic_retry_permitted"):
        require(probe.get(key) is False, "compiler probe scope differs: " + key)
    require(probe.get("historical_recorded_versions") == TOOLCHAIN
            and probe.get("current_version_first_lines") == TOOLCHAIN
            and probe.get("exact_env") == {"PATH": COMPILER_PATH, "LC_ALL": "C",
                "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1"},
            "compiler version observations/environment differ")
    missing = probe.get("missing_sysroot_stat", {})
    require(missing.get("path") == str(COMPILER_MISSING_SYSROOT)
            and missing.get("observation") == "ENOENT" and type(missing.get("errno")) is int
            and missing["errno"] == 2, "actual missing sysroot observation required")
    tools = probe.get("resolved_tools_after")
    require(type(tools) is dict and set(tools) == set(COMPILER_TOOL_IDS)
            and tools == probe.get("resolved_tools_before")
            and probe.get("tool_identities_before_after_equal") is True,
            "current tool before/after identities differ")
    for name, wanted in COMPILER_TOOL_IDS.items():
        tool = tools[name]
        selected = "/usr/lib/llvm-19/bin/ld.lld" if name == "ld.lld" else wanted["path"]
        require(tool.get("name") == name and tool.get("PATH") == COMPILER_PATH
                and tool.get("selected_path") == selected
                and tool.get("requested_path") == selected
                and tool.get("canonical_path") == wanted["path"]
                and payload_id(tool) == payload_id(wanted),
                "probe's actual executable identity differs: " + name)
        mode = compiler_stat(tool.get("stat"), "file", wanted["bytes"])
        require(mode["st_mode"] & 0o111, "compiler executable is not executable")
        links = tool.get("symlink_chain")
        require(type(links) is list and len(links) == (1 if name == "ld.lld" else 0),
                "compiler symlink chain differs")
        for link in links:
            require(set(link) == {"path", "target", "stat"}
                    and link["path"] == selected and link["target"] == "lld",
                    "ld.lld symlink target differs")
            compiler_stat(link["stat"], "symlink", 3)
    sources = probe.get("source_inputs_after")
    expected_sources = {
        str(CONTROL_ROOT / "hwen-compiler-tools-closure-read01-preparation/probe.py"):
            {"bytes": 18964, "sha256": "e2bc63242728df5a693dfd077c8153fad9aff03092ce96333fab49116c8e5984"},
        str(CONTROL_ROOT / "hwen-owned-tree-fd-preparation01/owned_tree.py"):
            {"bytes": 13904, "sha256": "5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6"},
        str(CACHE / ".config"): {"bytes": 223595, "sha256": CONFIG_SHA},
    }
    for rel in ("arch/arm64/Makefile", "arch/arm64/kernel/vdso32/Makefile"):
        require(rel in inventory, "compiler lookup source absent from inventory")
        expected_sources[str(SOURCE / rel)] = payload_id(inventory[rel])
    require(type(sources) is dict and set(sources) == set(expected_sources)
            and sources == probe.get("source_inputs_before")
            and probe.get("source_identities_before_after_equal") is True,
            "compiler probe public source before/after differs")
    for path, wanted in expected_sources.items():
        validate_descriptor(sources[path], path, wanted)
    require(probe.get("cc_compat_definition") == {
        "CLANG_FLAGS_added_to_lookup": False, "added_argv": ["--target=arm-linux-gnueabi"],
        "inherits_main_CC": True,
        "source_path": str(SOURCE / "arch/arm64/kernel/vdso32/Makefile"),
        "source_sha256": "04e158ea1d56c6c4269a3a0d0afa1cb93222d447d4f0669f8c53e4503a7acd92"},
        "CC_COMPAT must retain the exact inherited sysroot lookup")
    rows = probe.get("commands")
    require(type(rows) is list and [r.get("name") for r in rows] == COMPILER_QUERY_NAMES
            and [r.get("argv") for r in rows] == COMPILER_QUERY_ARGV,
            "both exact CC resource queries and three actual version queries required")
    for index, row in enumerate(rows):
        require(row.get("child_started") is True and row.get("child_reaped") is True
                and row.get("already_reaped_ECHILD") is True
                and type(row.get("exit_code")) is int and row["exit_code"] == 0
                and row.get("forced_cleanup") is False and not row.get("error")
                and row.get("timeout_seconds") == 45
                and type(row.get("pid")) is int and row["pid"] > 0,
                "compiler query did not complete with actual wait/reap")
        executable = COMPILER_TOOL_IDS[COMPILER_QUERY_ARGV[index][0]]["path"]
        require(row.get("resolved_executable") == executable,
                "query used a different resolved executable")
        tree = row.get("process_tree", {})
        validate_pidfd_lifecycle(tree)
        require(tree.get("backend") == "Linux-subreaper-and-pidfd"
                and tree.get("root_pid") == row["pid"]
                and tree.get("root_actually_reaped") is True
                and tree.get("remaining_owned") == [] and tree.get("signals") == []
                and tree.get("adopted_actual_reaps") == []
                and tree.get("root_waits") == [
                    {"called": "Popen.wait", "exit_code": 0, "timeout_seconds": 1}]
                and tree.get("historical_node_count") == 1,
                "compiler query ownership/wait proof differs")
        for stream in ("stdout", "stderr"):
            item = row.get(stream, {})
            require(item.get("path") == str(COMPILER_PROBE.parent / (row["name"] + "." + stream))
                    and type(item.get("text")) is str,
                    "query output path/original text missing")
            require(compiler_payload(item["text"].encode()) == payload_id(item),
                    "query output text/identity differs")
        require(row["stderr"]["text"] == "", "unexpected compiler query diagnostics")
        if index < 3:
            require(row["stdout"]["text"].splitlines()[0] == TOOLCHAIN[COMPILER_QUERY_ARGV[index][0]],
                    "query version text differs")
        else:
            require(row["stdout"]["text"] == COMPILER_INCLUDE + "\n",
                    "resource query did not return the reviewed canonical directory")
    directories, after = probe.get("include_directories"), probe.get("include_directories_after")
    require(type(directories) is dict and type(after) is dict
            and set(directories) == set(after) == set(COMPILER_QUERY_NAMES[3:])
            and probe.get("include_directory_metadata_stable") is True,
            "both independently observed include directories required")
    common = ("requested_path", "canonical_path", "stat", "symlink_chain")
    for index, name in enumerate(COMPILER_QUERY_NAMES[3:], 3):
        row = directories[name]
        require(all(row.get(key) == after[name].get(key) for key in common)
                and row.get("requested_path") == row.get("canonical_path") == COMPILER_INCLUDE
                and row.get("stdout_path") == COMPILER_INCLUDE
                and row.get("lookup_argv") == COMPILER_QUERY_ARGV[index]
                and row.get("include_file_contents_read") is False
                and row.get("symlink_chain") == [],
                "CC include lookup and its before/after directory metadata differ")
        compiler_stat(row.get("stat"), "directory")
    return {"tools": tools, "include_directories": after}


def validate_compiler_coverage(partial, events, terminal, inventory):
    require(type(inventory) is dict and len(inventory) == 92484,
            "exact full preserved source inventory required")
    selected = {path: row for path, row in inventory.items()
                if type(row) is dict and row.get("type") == "file"
                and Path(path).name in ("Makefile", "Kbuild")}
    links = [path for path, row in inventory.items()
             if type(row) is dict and row.get("type") == "symlink"
             and Path(path).name in ("Makefile", "Kbuild")]
    require(len(selected) == 3165 and links == [], "construction source closure differs")
    require(type(partial) is dict
            and partial.get("schema") == "tb371fc-kernel-userprogs-public-closure-read-v1"
            and partial.get("complete") is False and partial.get("passed") is False
            and partial.get("source_root") == str(SOURCE)
            and "read-only scan working deadline reached" in str(partial.get("error"))
            and partial.get("construction_files_read") == 1702
            and partial.get("matched_files") == []
            and partial.get("matching_construction_file_count") == 0,
            "partial first scan must remain its actual failed observation")
    rows = partial.get("construction_inputs")
    require(type(rows) is list and len(rows) == 1703, "partial read rows differ")
    prior = {}
    config_rows = []
    for row in rows:
        rel = row.get("relative_path")
        if rel is None:
            config_rows.append(row)
            compiler_read_row(row, CACHE / ".config", {"bytes": 223595, "sha256": CONFIG_SHA})
        else:
            require(type(rel) is str and rel in inventory and rel not in prior,
                    "unknown/duplicate partial source path")
            before = compiler_read_row(row, SOURCE / rel, payload_id(inventory[rel]))
            require(bool(before["st_mode"] & 0o111) == inventory[rel]["executable"],
                    "partial executable metadata differs")
            prior[rel] = row
        require(row.get("matched_userprogs") is False and row.get("stat_final") is None,
                "partial scan cannot acquire later final-stat or hit claims")
    require(len(config_rows) == 1 and set(prior) - set(selected) == {"scripts/Makefile.clang"},
            "only the explicit non-basename Makefile.clang observation is outside the queue")
    prior_selected = set(prior) & set(selected)
    remaining = sorted(set(selected) - prior_selected)
    require(len(prior_selected) == 1701 and len(remaining) == 1464,
            "prior and remaining source-set sizes differ")
    require(type(events) is list and len(events) == len(remaining) + 2
            and all(type(row) is dict and row.get("schema") == "tb371fc-userprogs-difference-stream-v1"
                    and type(row.get("event")) is int and row["event"] == i
                    for i, row in enumerate(events)),
            "complete contiguous difference stream required")
    queue, last = events[0], events[-1]
    expected_selected = [{"relative_path": rel, "inventory_row": selected[rel]} for rel in sorted(selected)]
    expected_remaining = [{"relative_path": rel, "inventory_row": selected[rel]} for rel in remaining]
    require(queue.get("kind") == "queue" and queue.get("source_root") == str(SOURCE)
            and queue.get("inventory_entries") == len(inventory)
            and queue.get("selected_regular") == expected_selected
            and queue.get("remaining_regular") == expected_remaining
            and queue.get("same_basename_symlinks") == []
            and queue.get("prior_regular_selected_count") == len(prior_selected)
            and queue.get("prior_construction_file_count") == len(prior)
            and queue.get("remaining_count") == len(remaining)
            and queue.get("remaining_expected_bytes") == sum(selected[r]["bytes"] for r in remaining)
            and queue.get("prior_partial_capture") == {
                "bytes": 2822526, "sha256": COMPILER_EVIDENCE_SPECS["partial_scan"][2]},
            "difference queue is not the exact inventory minus observed prior set")
    compiler_read_row(queue.get("inventory"), PARENT / "source-inventory.json", SOURCE_ID)
    matches = {}
    for index, (row, rel) in enumerate(zip(events[1:-1], remaining)):
        require(row.get("kind") == "item" and type(row.get("index")) is int
                and row["index"] == index and row.get("relative_path") == rel,
                "difference item ordering/path differs")
        before = compiler_read_row(row.get("identity"), SOURCE / rel, payload_id(selected[rel]))
        require(bool(before["st_mode"] & 0o111) == selected[rel]["executable"]
                and type(row.get("matched_userprogs")) is bool,
                "difference executable/hit metadata differs")
        if row["matched_userprogs"]:
            require(row.get("encoding") == "utf-8-original-bytes"
                    and type(row.get("raw_utf8")) is str,
                    "matched construction file needs complete original text")
            text = row["raw_utf8"]
            require(compiler_payload(text.encode()) == payload_id(selected[rel]),
                    "matched construction raw bytes differ from inventory")
            found = [{"line": n, "text": line} for n, line in enumerate(text.splitlines(), 1)
                     if re.search(r"\buserprogs", line)]
            require(found and found == row.get("matched_lines"),
                    "userprogs matches must be independently derived from raw text")
            matches[rel] = found
        else:
            require("raw_utf8" not in row and "matched_lines" not in row,
                    "non-hit item carries contradictory hit data")
    require(set(matches) == set(COMPILER_SAMPLES), "userprogs hits outside disabled samples or missing hits")
    require(last == terminal and last.get("kind") == "terminal"
            and last.get("complete") is True and last.get("passed") is True
            and last.get("error") is None and last.get("current_attempted_path") is None
            and last.get("completed_paths") == remaining
            and last.get("remaining_unread_paths") == []
            and last.get("selected_regular_count") == 3165
            and last.get("prior_file_count") == 1702
            and last.get("new_completed_count") == 1464
            and last.get("same_basename_symlink_count") == 0
            and last.get("inventory") == queue["inventory"]
            and last.get("inventory_stat_final") == queue["inventory"]["stat_before"],
            "difference scan final completeness/identity proof differs")
    for flag in ("walk_performed", "prior_files_reopened", "config_reopened",
                 "project_code_or_subprocess_executed", "c_h_private_key_or_archive_payload_read",
                 "prior_attempt_relabelled_success", "prior_global_final_stat_claimed"):
        require(last.get(flag) is False, "difference scan scope differs: " + flag)
    require(type(last.get("read_bytes")) is int
            and last["read_bytes"] == SOURCE_ID["bytes"] + sum(selected[r]["bytes"] for r in remaining)
            and type(last.get("elapsed_seconds")) in (int, float)
            and math.isfinite(last["elapsed_seconds"]) and 0 <= last["elapsed_seconds"] < 1790,
            "difference scan finite byte/time evidence differs")
    return {"inventory_entries": len(inventory), "regular_construction_files": 3165,
            "prior_regular": 1701, "new_regular": 1464, "remaining_unread_paths": [],
            "same_basename_symlinks": [], "matched_files": sorted(matches),
            "partial01_remains_failed": True, "global_final_source_stat_claimed": False}


def validate_compiler_source_texts(public, partial, inventory, configuration,
                                   root_kbuild, bpf_makefile):
    require(compiler_payload(configuration) == {"bytes": 223595, "sha256": CONFIG_SHA},
            "actual db7 configuration bytes required")
    config = configuration.decode("utf-8")
    lines = config.splitlines()
    for setting in ("# CONFIG_SAMPLES is not set", "# CONFIG_BPF_PRELOAD is not set",
                    "CONFIG_COMPAT_VDSO=y", "CONFIG_CC_IS_CLANG=y"):
        require(lines.count(setting) == 1, "exact configuration reachability setting missing")
    require(re.search(r"^obj-\$\(CONFIG_SAMPLES\)\s*\+=\s*samples/$",
                      root_kbuild.decode(), re.M)
            and re.search(r"^obj-\$\(CONFIG_BPF_PRELOAD\)\s*\+=\s*preload/$",
                          bpf_makefile.decode(), re.M),
            "exact root samples/BPF branch gates are absent")
    require(compiler_payload(root_kbuild) == payload_id(inventory["Kbuild"])
            and compiler_payload(bpf_makefile) == payload_id(inventory["kernel/bpf/Makefile"]),
            "reviewed primary Kbuild text does not match actual source inventory")
    captures = partial.get("captured_files")
    require(type(captures) is list and len(captures) == 7, "config and six explicit source texts required")
    captured = {}
    for row in captures:
        rel = row.get("relative_path")
        require(rel not in captured and row.get("encoding") == "utf-8-original-bytes",
                "duplicate/misencoded explicit compiler source")
        path, wanted = (CACHE / ".config", {"bytes": 223595, "sha256": CONFIG_SHA}) if rel is None else (
            SOURCE / rel, payload_id(inventory[rel]))
        text = compiler_utf8(row, path, wanted)
        captured[rel] = text
    require(set(captured) == set(COMPILER_EXPLICIT_ENTRIES) | {None}
            and captured[None].encode() == configuration,
            "captured configuration or explicit source set differs")
    require(type(public) is dict and public.get("schema") == "tb371fc-compiler-closure-public-read-v1"
            and public.get("complete") is True and public.get("passed") is True
            and public.get("read_only") is True
            and public.get("compiler_or_build_executed") is False
            and public.get("private_key_or_old_initrd_read") is False
            and public.get("unconfirmed_driver_sources_read") is False
            and set(public.get("source_files", {})) == set(COMPILER_SOURCE_NAMES),
            "finite actual Kbuild source capture differs")
    source_ids = {}
    for rel, row in public["source_files"].items():
        wanted = payload_id(inventory[rel])
        compiler_read_row(row, SOURCE / rel, wanted)
        compiler_utf8(row, SOURCE / rel, wanted)
        require(row.get("exists") is True and row.get("contents_opened") is True
                and row.get("stat_stable") is True, "compiler source capture incomplete")
        source_ids[rel] = wanted
    commands = public.get("cache_command_files", {})
    require(set(commands) == set(COMPILER_COMMAND_IDS) | {".vmlinux.cmd"},
            "only the two actual existing command files are source evidence")
    for rel, wanted in COMPILER_COMMAND_IDS.items():
        row = commands[rel]
        compiler_read_row(row, CACHE / rel, wanted)
        text = compiler_utf8(row, CACHE / rel, wanted)
        first = text.splitlines()[0]
        require(":= clang --sysroot=/work/research5-services/target-sysroot " in first
                and " -nostdinc " in first,
                "actual preserved C command does not retain reviewed CC/nostdinc")
    require(commands[".vmlinux.cmd"].get("exists") is False
            and commands[".vmlinux.cmd"].get("contents_opened") is False,
            "missing vmlinux command may not become invented evidence")
    return {"configuration": {"bytes": 223595, "sha256": CONFIG_SHA},
            "samples": "disabled-by-CONFIG_SAMPLES",
            "bpf_preload": "disabled-by-CONFIG_BPF_PRELOAD",
            "compat_vdso": "enabled-and-separately-resource-probed",
            "fixed_kbuild_source_identities": source_ids,
            "historical_command_files": COMPILER_COMMAND_IDS,
            "actual_translation_unit_execution_count_claimed": False}


def validate_sysroot_closure(record, evidence):
    require(type(record) is dict
            and record.get("schema") == "tb371fc-hwen-compiler-sysroot-closure-v2"
            and record.get("complete") is True and record.get("passed") is True
            and record.get("decision") == "retain-exact-original-cc-argument"
            and record.get("cc_argument") == COMPILER_CC
            and record.get("source_path") == str(SOURCE)
            and record.get("source_inventory") == SOURCE_ID
            and record.get("config") == {"bytes": 223595, "sha256": CONFIG_SHA}
            and record.get("toolchain") == TOOLCHAIN
            and record.get("kernel_targets") == ["Image", "modules", DTB_TARGET, "modules_install"]
            and record.get("missing_sysroot_path") == str(COMPILER_MISSING_SYSROOT)
            and record.get("missing_sysroot_recreated") is False
            and record.get("target_userprogs_reachable") is False
            and record.get("target_headers_from_missing_sysroot") is False
            and record.get("target_libraries_from_missing_sysroot") is False
            and record.get("private_key_read") is False,
            "completed configuration-specific compiler closure required")
    require(type(evidence) is dict and type(record.get("evidence")) is dict
            and set(evidence) == set(record["evidence"]) == set(COMPILER_EVIDENCE_SPECS),
            "exact compiler evidence roles required; arbitrary evidence list is not closure")
    for role, (path, size, sha) in COMPILER_EVIDENCE_SPECS.items():
        wanted = {"bytes": size, "sha256": sha}
        validate_descriptor(record["evidence"][role], path, wanted)
        require(compiler_payload(evidence[role]) == wanted,
                "compiler evidence original bytes differ: " + role)
    inventory = json.loads(evidence["source_inventory"])
    partial = json.loads(evidence["partial_scan"])
    events = [json.loads(line) for line in evidence["difference_stream"].decode().splitlines()]
    terminal = json.loads(evidence["difference_terminal"])
    host = json.loads(evidence["difference_host"])
    require(host.get("schema") == "tb371fc-kernel-userprogs-difference-host-v1"
            and host.get("complete") is True and host.get("passed") is True
            and host.get("commands_retried") is False
            and host.get("source_or_out_writes") is False
            and host.get("guest_build_make_clang_or_media_started") is False
            and host.get("instance_before") == host.get("instance_after")
            and type(host.get("elapsed_seconds")) in (int, float)
            and math.isfinite(host["elapsed_seconds"])
            and 0 <= host["elapsed_seconds"] < host.get("host_budget_seconds", 0) == 2100,
            "actual completed bounded difference-scan host evidence required")
    clients = host.get("commands")
    require(type(clients) is list and [r.get("name") for r in clients] == [
        "c1-inspect-before", "construction-difference-read", "c1-inspect-after"]
        and all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0
                and r.get("wait_calls") == [
                    {"called": "Popen.wait", "timeout_seconds": 1, "returned_exit_code": 0}]
                and not r.get("signal_events") and not r.get("cleanup_error")
                and not r.get("error") and not r.get("remote_state_requires_inspection")
                for r in clients), "difference host client wait/reap evidence differs")
    coverage = validate_compiler_coverage(partial, events, terminal, inventory)
    source_scope = validate_compiler_source_texts(
        json.loads(evidence["compiler_sources"]), partial, inventory,
        evidence["configuration"], evidence["root_kbuild"], evidence["bpf_makefile"])
    probe = json.loads(evidence["tools_probe"])
    live = validate_compiler_probe(probe, inventory)
    require(record.get("coverage") == coverage and record.get("source_scope") == source_scope,
            "compiler closure projection must be derived from actual evidence")
    return {"schema": "tb371fc-hwen-compiler-admission-v2",
            "evidence": record["evidence"], "coverage": coverage,
            "source_scope": source_scope, "current_tools": live["tools"],
            "include_directories": live["include_directories"],
            "tool_byte_hashes_actually_computed_by_probe": True,
            "tool_binary_bytes_rehashed_at_live_admission": False,
            "live_admission_scope": "full-nine-integer-stat-and-link-targets-only",
            "version_checks_remain_required_construction_phases": EXPECTED_PHASES[:3],
            "include_file_contents_read": False,
            "historical_tool_binary_hashes_claimed": False,
            "full_recompilation_claimed": False}


def verify_live_compiler_metadata(admission):
    # No binary/header content read and no subprocess. Query results remain
    # actual probe evidence; the 13 construction phases still run versions.
    require(admission.get("schema") == "tb371fc-hwen-compiler-admission-v2",
            "validated compiler admission required before live metadata")
    observed = {}
    for name, row in admission["current_tools"].items():
        selected, target = Path(row["selected_path"]), Path(row["canonical_path"])
        require(str(selected) == row["requested_path"]
                and selected.resolve(strict=True) == target
                and target.resolve(strict=True) == target,
                "current executable resolution differs from probe")
        require(stamp(target) == row["stat"], "current executable metadata differs: " + name)
        for link in row["symlink_chain"]:
            path = Path(link["path"])
            require(stamp(path) == link["stat"] and path.is_symlink()
                    and os.readlink(path) == link["target"],
                    "current compiler link differs from probe")
        observed[name] = row
    directories = {}
    for name, row in admission["include_directories"].items():
        path = Path(row["requested_path"])
        require(path.resolve(strict=True) == Path(row["canonical_path"])
                and not path.is_symlink() and stamp(path) == row["stat"]
                and row["symlink_chain"] == [],
                "current include directory metadata differs from probe")
        directories[name] = row
    try:
        COMPILER_MISSING_SYSROOT.lstat()
    except FileNotFoundError as error:
        require(error.errno == 2, "missing sysroot observation changed")
    else:
        raise ValueError("historical sysroot path reappeared; reviewed absent+unused contract differs")
    return {"tools": observed, "include_directories": directories,
            "missing_sysroot": "ENOENT", "tool_binary_bytes_read": False,
            "include_file_contents_read": False, "compiler_queries_executed": False}

class RecoveryResolver:
    """Closed public-copy resolver with an explicit non-readable loss variant."""

    def __init__(self, read=None):
        require_recovery_gates()
        self.reader = read_current if read is None else read
        self.actual_reads = {}
        self.origins_read = set()
        raw, self.manifest_id = self._read(RECOVERY_INPUTS, REVIEWED_RECOVERY_SHA)
        self.manifest = validate_recovery_manifest(json.loads(raw))
        raw, self.closure_id = self._read(SYSROOT_CLOSURE, REVIEWED_SYSROOT_CLOSURE_SHA)
        self.closure = json.loads(raw)
        require(type(self.closure) is dict and type(self.closure.get("evidence")) is dict
                and set(self.closure["evidence"]) == set(COMPILER_EVIDENCE_SPECS),
                "fixed compiler evidence role map required before any evidence read")
        evidence = {}
        for role, (path, size, sha) in COMPILER_EVIDENCE_SPECS.items():
            wanted = {"bytes": size, "sha256": sha}
            validate_descriptor(self.closure["evidence"][role], path, wanted)
            evidence[role], actual = self._read(path, wanted)
            require(actual == self.closure["evidence"][role],
                    "actual compiler evidence copy/full stat differs: " + role)
        self.compiler_admission = validate_sysroot_closure(self.closure, evidence)
        # Discard the decoded full inventory/raw evidence after pure validation.
        # Metadata and pinned evidence descriptors suffice for later live checks.
        del evidence
        self.compiler_live = verify_live_compiler_metadata(self.compiler_admission)
        baseline = self.manifest["baseline_source_recovery"]
        for name, path in (("qualifier", BASELINE_QUALIFIER),
                           ("producer_receipt", BASELINE_RESULT),
                           ("outer_receipt", BASELINE_OUTER_RESULT),
                           ("inventory", BASELINE_INVENTORY)):
            raw, actual = self._read(path, payload_id(baseline[name]))
            require(actual == baseline[name], "recovered baseline public input changed: " + name)
            if name == "producer_receipt":
                producer = json.loads(raw)
            elif name == "outer_receipt":
                outer = json.loads(raw)
        # Only the fixed reviewed public qualifier can be imported.
        module_name = "hwen_recovered_baseline_metadata_qualifier"
        require(module_name not in sys.modules, "baseline qualifier already loaded")
        spec = importlib.util.spec_from_file_location(module_name, BASELINE_QUALIFIER)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
            module.validate_recovery(producer, outer,
                                     {"path": str(BASELINE_RESULT), **payload_id(baseline["producer_receipt"])})
        finally:
            del sys.modules[module_name]
        unused, after = self._read(BASELINE_QUALIFIER, payload_id(baseline["qualifier"]))
        require(after == baseline["qualifier"], "public baseline qualifier changed during import")
        self.baseline_jointly_qualified = True

    def _read(self, path, wanted):
        raw, row = self.reader(Path(path), wanted)
        validate_descriptor(row, path, wanted)
        old = self.actual_reads.get(str(path))
        require(old is None or old == row, "actual public input changed between reads")
        self.actual_reads[str(path)] = row
        return raw, row

    def read_origin(self, origin, wanted):
        origin = str(origin)
        require(origin in ORIGIN_BINDINGS and str(Path(origin)) == origin,
                "unknown or aliased historical origin")
        spec = ORIGIN_BINDINGS[origin]
        require(spec["identity"] == wanted if type(wanted) is dict
                else spec["identity"]["sha256"] == wanted, "historical input pin differs")
        declared = self.manifest["origin_bindings"][origin]
        if spec["actual_path"] is None:
            self.origins_read.add(origin)
            return None, historical_certificate_loss()
        raw, actual = self._read(spec["actual_path"], spec["identity"])
        require(actual == declared["actual_file"], "recovered public copy/full stat changed")
        self.origins_read.add(origin)
        return raw, declared

    def json_origin(self, origin, wanted):
        raw, unused = self.read_origin(origin, wanted)
        require(raw is not None, "historically unavailable payload is not readable")
        return json.loads(raw)

    def read_all(self):
        for origin, spec in ORIGIN_BINDINGS.items():
            self.read_origin(origin, spec["identity"])

    def projection(self):
        require(self.origins_read == set(ORIGIN_BINDINGS), "all actual historical inputs must be read before projection")
        self.compiler_live = verify_live_compiler_metadata(self.compiler_admission)
        return {
            "schema": "tb371fc-hwen-recovery-admission-v3",
            "recovery_manifest": self.manifest_id,
            "compiler_closure": self.closure_id,
            "compiler_admission": self.compiler_admission,
            "compiler_live_metadata": self.compiler_live,
            "origin_bindings": self.manifest["origin_bindings"],
            "unavailable_inputs": self.manifest["unavailable_inputs"],
            "baseline_source_recovery": self.manifest["baseline_source_recovery"],
            "baseline_joint_producer_outer_qualified": self.baseline_jointly_qualified,
            "historical_paths_are_origins_not_current_namespace_claims": True,
            "original_namespace_continuity_claimed": False,
            "old_certificate_payload_reverified": False,
            "baseline_receipt_bytes_reverified": True,
            "old_baseline_module_payloads_reverified": False,
            "current_signature_certificate": ATTEMPT_CERT_ID,
            "incremental_unqualified_cache_reused": True,
            "full_recompilation_claimed": False,
        }

def validate_recovery_projection(record, recovery):
    require_recovery_gates()
    require(type(recovery) is dict and record.get("recovery") == recovery
            and recovery.get("schema") == "tb371fc-hwen-recovery-admission-v3"
            and recovery.get("baseline_joint_producer_outer_qualified") is True
            and recovery.get("unavailable_inputs") == [historical_certificate_loss()]
            and recovery.get("original_namespace_continuity_claimed") is False
            and recovery.get("old_certificate_payload_reverified") is False
            and recovery.get("baseline_receipt_bytes_reverified") is True
            and recovery.get("old_baseline_module_payloads_reverified") is False
            and recovery.get("current_signature_certificate") == ATTEMPT_CERT_ID
            and recovery.get("incremental_unqualified_cache_reused") is True
            and recovery.get("full_recompilation_claimed") is False,
            "recovered input, historical loss, or current cryptographic scope differs")
    validate_descriptor(recovery["recovery_manifest"], RECOVERY_INPUTS, REVIEWED_RECOVERY_SHA)
    validate_descriptor(recovery["compiler_closure"], SYSROOT_CLOSURE, REVIEWED_SYSROOT_CLOSURE_SHA)
    admission = recovery.get("compiler_admission", {})
    require(admission.get("schema") == "tb371fc-hwen-compiler-admission-v2"
            and admission.get("tool_byte_hashes_actually_computed_by_probe") is True
            and admission.get("tool_binary_bytes_rehashed_at_live_admission") is False
            and admission.get("version_checks_remain_required_construction_phases") == EXPECTED_PHASES[:3]
            and admission.get("full_recompilation_claimed") is False
            and recovery.get("compiler_live_metadata") == verify_live_compiler_metadata(admission),
            "compiler probe/source evidence and actual live metadata scope differ")
    require(set(recovery.get("origin_bindings", {})) == set(ORIGIN_BINDINGS),
            "recovery projection omits or adds a historical origin")
    for origin, spec in ORIGIN_BINDINGS.items():
        row = recovery["origin_bindings"][origin]
        require(row["origin_path"] == origin and row["historical_identity"] == spec["identity"]
                and row["resolution"] == spec["resolution"], "origin projection differs")
        if spec["actual_path"] is None:
            require(row["actual_file"] is None, "lost payload cannot be reported as read")
        else:
            validate_descriptor(row["actual_file"], spec["actual_path"], spec["identity"])


def file_row(value):
    return {"type": "file", "executable": False, **value}

def expected_inventory(original):
    require(original.get("drivers/video/backlight/tb371fc-ktz8866.c") == file_row(BASE_DRIVER)
            and original.get("drivers/video/backlight/Kconfig") == file_row(BASE_KCONFIG),
            "ancestral backlight files differ")
    require(DTS_REL not in original, "HWEN DTS already present in ancestor")
    result = dict(original)
    for rel, wanted in {**CHANGED, DTS_REL: DTS_ID}.items():
        result[rel] = file_row(wanted)
    return result

def check_inventory_delta(original, actual):
    expected = expected_inventory(original)
    require(actual == expected, "source delta exceeds the exact HWEN three-file change")
    return sorted([*CHANGED, DTS_REL])

def module_paths_from_receipt(receipt):
    require(receipt.get("passed") is True and receipt.get("construction_profile") == "r7-native-display-v1"
            and receipt.get("kernel_release") == RELEASE and receipt.get("module_count") == 84
            and receipt.get("source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and receipt.get("candidate_config", {}).get("sha256") == CONFIG_SHA
            and receipt.get("new_signing_certificate", {}).get("sha256") == OLD_CERT_SHA,
            "exact completed native-display ancestor required")
    rows = receipt["modules"]
    require(len(rows) == 84 and all(x.startswith(PREFIX + "kernel/") and x.endswith(".ko")
            and ".." not in Path(x).parts for x in rows), "ancestral module namespace differs")
    return sorted(x[len(PREFIX):] for x in rows)


def digest(value):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value), "explicit lowercase SHA256 required")
    return value

def require_reviewed_outer():
    require(type(REVIEWED_OUTER_SHA) is str,
            "unbound preparation: an explicitly reviewed final outer SHA is required")
    require_recovery_gates()
    return digest(REVIEWED_OUTER_SHA)

def public(path, wanted=None):
    path = Path(path)
    require(path.resolve(strict=True) == path and not path.is_symlink(),
            "canonical public path required: " + str(path))
    return pin(path, wanted) if wanted is not None else identity(path)

def parent_identity():
    return {"path": str(PARENT / "build-result.json"), **PARENT_ID}

def validate_parent(parent, outer):
    require(parent.get("schema") == "tb371fc-rpmh-hwen-candidate-v1"
            and parent.get("construction_profile") == "r7-native-display-hwen-v1"
            and parent.get("complete") is False and parent.get("passed") is False
            and bool(parent.get("finished_utc")) and parent.get("cancelled_signal") is None,
            "exact completed failed attempt required")
    rows = parent.get("commands", [])
    require([r.get("name") for r in rows] == PARENT_PHASES,
            "parent must retain the exact ten real phases")
    require(all(r.get("child_started") is True and r.get("child_reaped") is True
                and type(r.get("exit_code")) is int and r["exit_code"] == 0
                and "error" not in r for r in rows[:9]),
            "nine historical successes not proved")
    require([row.get("argv") for row in rows] == HISTORICAL_PARENT_ARGV,
            "original parent argv paths must remain historical bytes")
    failed = rows[-1]
    require(failed.get("child_started") is True and failed.get("child_reaped") is True
            and failed.get("exit_code") == -15 and failed.get("termination_requested") is True
            and failed.get("timeout_seconds") == 7200 and failed.get("log") == PARENT_LOG_ID
            and type(failed.get("error")) is str and failed["error"].startswith("TimeoutExpired(")
            and parent.get("error") == failed["error"],
            "historical timeout/-15 must remain a real failure")
    require(parent.get("recipe", {}).get("sha256") == ORIGINAL_RECIPE_SHA
            and parent.get("support_recipe", {}).get("sha256") == SUPPORT_SHA
            and parent.get("source_inventory") == SOURCE_ID
            and parent.get("candidate_config", {}).get("sha256") == CONFIG_SHA
            and parent.get("baseline_build", {}).get("sha256") == BASE_RECEIPT_SHA
            and parent.get("baseline_source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and parent.get("candidate_source_delta") == sorted([*CHANGED, DTS_REL]),
            "parent source/config lineage differs")
    require(parent.get("copy_isolation", {}).get("all_inventory_entries_have_distinct_input_inodes") is True
            and parent.get("old_objects_copied") is False and parent.get("old_private_key_copied") is False
            and parent.get("private_key_read") is False and parent.get("source_inputs_reverified") is False
            and "modules" not in parent and "artifacts" not in parent,
            "parent is not the exact unqualified fresh-output attempt")
    require(outer.get("schema") == "tb371fc-hwen-fullbuild-wrapper-v1"
            and outer.get("passed") is False and outer.get("child_exit_code") == 1
            and outer.get("child_reaped") is True and bool(outer.get("finished_utc"))
            and outer.get("work") == str(PARENT)
            and {k: outer.get("candidate_result", {}).get(k) for k in ("bytes", "sha256")} == PARENT_ID
            and outer.get("input_before") == outer.get("input_after"),
            "parent outer failure/reap/source proof differs")

def load_parent(recovery):
    parent = recovery.json_origin(PARENT / "build-result.json", PARENT_ID)
    recovery.read_origin(PARENT / "kernel-modules.log", PARENT_LOG_ID)
    outer = recovery.json_origin(PARENT_OUTER, PARENT_OUTER_ID)
    validate_parent(parent, outer)
    return parent, outer

def previous_inputs():
    """Public immutable inputs; the host JSON copy makes no host-stat claim."""
    return {
        "producer": (PREVIOUS_WORK / "build-result.json", PREVIOUS_ID),
        "outer": (PREVIOUS_OUTER, PREVIOUS_OUTER_ID),
        "launch": (PREVIOUS_CLAIM, PREVIOUS_CLAIM_ID),
        "host": (PREVIOUS_HOST_COPY, PREVIOUS_HOST_ID),
        "producer_recipe": (PREVIOUS_PREP / "continue_hwen.py", PREVIOUS_PRODUCER_ID),
        "outer_recipe": (PREVIOUS_PREP / "run_continuation.py", PREVIOUS_WRAPPER_ID),
        "outer_log": (PREVIOUS_LOG, PREVIOUS_LOG_ID),
    }

def previous_failure_identity(previous):
    return {
        "producer_receipt": {"path": str(PREVIOUS_WORK / "build-result.json"), **PREVIOUS_ID},
        "bounded_outer_receipt": {"path": str(PREVIOUS_OUTER), **PREVIOUS_OUTER_ID},
        "launch_claim": {"path": str(PREVIOUS_CLAIM), **PREVIOUS_CLAIM_ID},
        "host_receipt_copy": {
            "path": str(PREVIOUS_HOST_COPY), **PREVIOUS_HOST_ID,
            "source_path": PREVIOUS_HOST_ORIGIN,
            "copy_relation": "exact original JSON bytes; original host stat is not reproduced",
            "original_namespace_stat_reproduced": False,
        },
        "producer_recipe": {"path": str(PREVIOUS_PREP / "continue_hwen.py"), **PREVIOUS_PRODUCER_ID},
        "outer_recipe": {"path": str(PREVIOUS_PREP / "run_continuation.py"), **PREVIOUS_WRAPPER_ID},
        "outer_log": {"path": str(PREVIOUS_LOG), **PREVIOUS_LOG_ID},
        "paths_are_historical_origins": True,
        "failure_kind": "outer-EMFILE-and-producer-SIGTERM",
        "historical_successful_phases": EXPECTED_PHASES[:4],
        "historical_failed_phase": previous["producer"]["commands"][-1],
        "historical_successes_are_not_current_phase_successes": True,
    }

def validate_previous_failure(previous, parent, parent_outer):
    validate_parent(parent, parent_outer)
    require(set(previous) == {"producer", "outer", "host", "launch"},
            "exact previous-failure documents required")
    record, outer, host, launch = (previous[k] for k in ("producer", "outer", "host", "launch"))
    require(record.get("schema") == "tb371fc-rpmh-hwen-continuation-v1"
            and record.get("construction_profile") == "r7-native-display-hwen-continuation-v1"
            and record.get("complete") is False and record.get("passed") is False
            and bool(record.get("finished_utc")) and record.get("cancelled_signal") == 15
            and record.get("construction_budget_seconds") == PREVIOUS_BUDGET
            and type(record.get("elapsed_seconds")) in (int, float)
            and math.isfinite(record["elapsed_seconds"])
            and 0 <= record["elapsed_seconds"] < PREVIOUS_BUDGET,
            "previous continuation must remain its actual terminal failed attempt")
    require(record.get("parent_failure") == parent_identity()
            and record.get("parent_outer_failure") == {"path": str(PARENT_OUTER), **PARENT_OUTER_ID}
            and record.get("historical_successful_phases") == PARENT_PHASES[:9]
            and record.get("historical_failed_phase") == parent["commands"][-1],
            "previous continuation rewrote the original nine-success/timeout history")
    rows = record.get("commands", [])
    require([r.get("name") for r in rows] == EXPECTED_PHASES[:5]
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                    and type(r.get("exit_code")) is int and r["exit_code"] == 0
                    and "error" not in r for r in rows[:4]),
            "previous continuation's four real successes are not proved")
    old_argv = HISTORICAL_PREVIOUS_ARGV
    require([r.get("argv") for r in rows] == old_argv,
            "previous continuation phase paths or arguments differ")
    failed = rows[-1]
    require(failed.get("child_started") is True and failed.get("child_reaped") is True
            and type(failed.get("exit_code")) is int and failed["exit_code"] == -15
            and failed.get("termination_requested") is True and failed.get("timeout_seconds") == 7200
            and failed.get("log") == PREVIOUS_FAILED_LOG_ID
            and failed.get("error") == "InterruptedError('construction interrupted by signal 15')"
            and record.get("error") == failed["error"],
            "previous SIGTERM/-15 failure cannot become timeout or success")
    require(record.get("recipe") == PREVIOUS_PRODUCER_ID
            and record.get("bounded_outer_recipe") == {
                "path": str(PREVIOUS_PREP / "run_continuation.py"), **PREVIOUS_WRAPPER_ID}
            and record.get("outer_launch") == {"path": str(PREVIOUS_CLAIM), **PREVIOUS_CLAIM_ID}
            and record.get("source_path") == str(SOURCE)
            and record.get("mutable_output_cache") == str(CACHE)
            and record.get("source_inventory") == SOURCE_ID
            and record.get("candidate_config", {}).get("sha256") == CONFIG_SHA
            and record.get("public_signing_certificate_before") == ATTEMPT_CERT_ID
            and record.get("candidate_source_delta") == sorted([*CHANGED, DTS_REL])
            and record.get("copy_isolation") == parent["copy_isolation"]
            and record.get("source_inputs_reverified") is False
            and record.get("preserved_parent_inputs_unchanged") is False
            and "modules" not in record and "artifacts" not in record,
            "previous failed cache is not a qualified artifact or different source")
    require(all(record.get(key) is False for key in (
        "prior_qualified_output_reused", "output_cache_copied", "old_objects_copied",
        "old_private_key_copied", "private_key_read", "signing_key_copied", "guest_executed")),
        "previous continuation contains unsupported cache/key/guest claims")
    require(outer.get("schema") == "tb371fc-hwen-continuation-outer-v1"
            and outer.get("complete") is False and outer.get("passed") is False
            and bool(outer.get("ended_utc")) and outer.get("cancelled_signal") is None
            and outer.get("error") == "OSError(24, 'Too many open files')"
            and outer.get("child_started") is True and outer.get("child_reaped") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"] == 1
            and outer.get("already_reaped_ECHILD") is True
            and outer.get("owned_tree_recovered") is True
            and outer.get("construction_budget_seconds") == PREVIOUS_BUDGET
            and type(outer.get("elapsed_seconds")) in (int, float)
            and math.isfinite(outer["elapsed_seconds"])
            and 0 <= outer["elapsed_seconds"] < PREVIOUS_BUDGET
            and outer.get("source_before_after_equal") is True
            and outer.get("source_before") == outer.get("source_after")
            and outer.get("parent_inputs_unchanged") is True,
            "previous EMFILE outer failure/cleanup/input evidence differs")
    tree = outer.get("process_tree", {})
    require(tree.get("backend") == "Linux-subreaper-and-pidfd"
            and tree.get("root_actually_reaped") is True and tree.get("remaining_owned") == []
            and tree.get("signals_to_preexisting_processes") is False
            and len(tree.get("observed_owned_processes", [])) == 1018
            and len(tree.get("signals", [])) == 9
            and all(r.get("signal") == "SIGTERM" and r.get("via") == "pidfd_send_signal"
                    for r in tree["signals"])
            and tree.get("root_waits") == [{"called": "Popen.wait", "exit_code": 1, "timeout_seconds": 1.0}],
            "full previous owned history/actual root wait must remain intact")
    require({k: outer.get("producer_receipt_on_failure", {}).get(k)
             for k in ("path", "bytes", "sha256")} == {
                "path": str(PREVIOUS_WORK / "build-result.json"), **PREVIOUS_ID}
            and outer.get("wrapper_recipe") == {
                "path": str(PREVIOUS_PREP / "run_continuation.py"), **PREVIOUS_WRAPPER_ID}
            and outer.get("producer_recipe") == {
                "path": str(PREVIOUS_PREP / "continue_hwen.py"), **PREVIOUS_PRODUCER_ID}
            and outer.get("launch_claim") == {"path": str(PREVIOUS_CLAIM), **PREVIOUS_CLAIM_ID},
            "previous outer/producer/launch identity binding differs")
    require(launch.get("schema") == "tb371fc-hwen-continuation-launch-v1"
            and launch.get("budget_seconds") == PREVIOUS_BUDGET
            and launch.get("recipe_sha256") == PREVIOUS_PRODUCER_ID["sha256"]
            and launch.get("wrapper_sha256") == PREVIOUS_WRAPPER_ID["sha256"]
            and launch.get("parent_failure") == parent_identity()
            and launch.get("work") == str(PREVIOUS_WORK)
            and launch.get("source") == str(SOURCE) and launch.get("mutable_cache") == str(CACHE),
            "previous launch claim differs")
    clients = host.get("commands", [])
    require(host.get("schema") == "tb371fc-hwen-continuation-host-launch-v1"
            and host.get("launched") is True and host.get("outer_client_success") is False
            and bool(host.get("finished_utc")) and bool(host.get("error"))
            and host.get("producer_sha256") == PREVIOUS_PRODUCER_ID["sha256"]
            and host.get("outer_sha256") == PREVIOUS_WRAPPER_ID["sha256"]
            and len(clients) == 3 and all(r.get("child_reaped") is True
                    and type(r.get("exit_code")) is int for r in clients)
            and [r.get("exit_code") for r in clients] == [0, 0, 1]
            and clients[-1].get("name") == "bounded-continuation-outer",
            "host failure copy cannot be presented as successful construction")

def load_previous_failure(parent, parent_outer, recovery):
    for path, wanted in previous_inputs().values():
        recovery.read_origin(path, wanted)
    result = {key: recovery.json_origin(*previous_inputs()[key])
              for key in ("producer", "outer", "host", "launch")}
    validate_previous_failure(result, parent, parent_outer)
    for row in result["producer"]["commands"]:
        recovery.read_origin(PREVIOUS_WORK / (row["name"] + ".log"), row["log"])
    return result

def validate_lineage(record, parent, previous):
    require(record.get("parent_failure") == parent_identity()
            and record.get("parent_outer_failure") == {"path": str(PARENT_OUTER), **PARENT_OUTER_ID}
            and record.get("historical_successful_phases") == PARENT_PHASES[:9]
            and record.get("historical_failed_phase") == parent["commands"][-1]
            and record.get("previous_failed_continuation") == previous_failure_identity(previous)
            and record.get("available_previous_inputs_unchanged") is True,
            "continuation erased or rewrote either failed history")
    require(record.get("source_path") == str(SOURCE) and record.get("mutable_output_cache") == str(CACHE)
            and record.get("unqualified_attempt_output_reused") is True
            and record.get("prior_qualified_output_reused") is False
            and record.get("output_cache_copied") is False
            and record.get("signing_key_copied") is False,
            "only this owned unqualified output may be reused in place")
    require(record.get("source_inventory") == SOURCE_ID
            and record.get("public_signing_certificate_before") == ATTEMPT_CERT_ID
            and record.get("new_signing_certificate") == ATTEMPT_CERT_ID
            and record.get("artifacts", {}).get("signing-cert.der") == ATTEMPT_CERT_ID
            and record.get("signing_certificate_origin") == "parent-attempt-Kbuild-generated",
            "continuation source or original attempt public certificate changed")
    require(record.get("copy_isolation") == parent["copy_isolation"]
            and record.get("copy_isolation_provenance") == parent_identity()
            and record.get("available_parent_inputs_unchanged") is True
            and record.get("current_source_and_available_inputs_reverified") is True
            and record.get("copy_isolation_is_historical_parent_fact") is True
            and record.get("original_namespace_continuity_claimed") is False
            and record.get("recovered_baseline_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and record.get("construction_budget_seconds") == TOTAL_SECONDS
            and record.get("space_floor_bytes") == SPACE_FLOOR,
            "historical copy proof or continuation bounds missing")

def make_argv():
    return ["make", "-C", SOURCE, "O=" + str(CACHE), "KCONFIG_CONFIG=.config",
            "ARCH=arm64", "LLVM=1", "CC=clang --sysroot=/work/research5-services/target-sysroot"]

def phase_argv():
    inventory = lambda source, output: ["python3", "-B", HERE / "hwen_recipe_support.py",
        "inventory", "--legacy", HERE / "build_rpmh_candidate.py",
        "--source", source, "--output", WORK / output]
    installed = WORK / PREFIX
    return [
        ["clang", "--version"], ["ld.lld", "--version"], ["pahole", "--version"],
        inventory(SOURCE, "source-inventory.json"),
        make_argv() + ["Image", "modules"],
        make_argv() + [DTB_TARGET],
        make_argv() + ["INSTALL_MOD_PATH=" + str(WORK / "modules"), "INSTALL_MOD_STRIP=1", "modules_install"],
        ["python3", "-B", REPO / "scripts/research/display/verify_module_signatures.py",
         "--modules", WORK / "modules", "--certificate", CACHE / "certs/signing_key.x509",
         "--expected-count", "84", "--output", WORK / "module-signatures.json"],
        ["python3", "-B", HERE / "verify_module_abi.py", "--modules", installed,
         "--release", RELEASE, "--symvers", CACHE / "Module.symvers",
         "--expected-paths", WORK / "expected-module-paths.json", "--expected-count", "84",
         "--output", WORK / "module-abi.json"],
        ["llvm-nm", "--undefined-only", installed / KTZ_MODULE],
        ["llvm-objcopy", "--dump-section", ".BTF=" + str(WORK / "artifacts/kernel.btf"),
         CACHE / "vmlinux", "/dev/null"],
        inventory(SOURCE, "final-source-inventory.json"),
        inventory(RECONSTRUCTED_BASELINE, "recovered-baseline-source-inventory.json"),
    ]

def process_identity(pid):
    raw = Path("/proc/%d/stat" % pid).read_text()
    parts = raw[raw.rindex(")") + 2:].split()
    return {"pid": pid, "starttime_ticks": int(parts[19])}

class ContinuationRunner(Runner):
    def __init__(self, work, record, env, deadline_ns):
        super().__init__(work, record, env)
        self.deadline_ns = deadline_ns
        self.terminal_sealed = False

    def install(self):
        def latch(number, unused):
            if not self.terminal_sealed and self.cancelled is None:
                self.cancelled = number
        self.handlers = {s: signal.signal(s, latch) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def check(self):
        super().check()
        if time.monotonic_ns() >= self.deadline_ns:
            self.record["deadline_trigger"] = "shared-total-deadline"
            raise TimeoutError("continuation total deadline expired")
        require(shutil.disk_usage(LARGE).free >= SPACE_FLOOR, "12 GiB continuation running floor reached")

    def run(self, name, argv, timeout=7200, limit=64 * 1024**2):
        self.check()
        require(re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name), "unsafe phase name")
        require(isinstance(argv, (list, tuple)) and argv and all("\0" not in str(x) for x in argv),
                "explicit argv required")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= PHASE_SECONDS
                and type(limit) is int and 0 < limit <= 64 * 1024**2, "positive finite phase limits required")
        row = {"name": name, "argv": list(map(str, argv)), "started_utc": utc(),
               "timeout_seconds": timeout, "log_limit_bytes": limit,
               "child_started": False, "child_reaped": False, "exit_code": None}
        require(not any(old["name"] == name for old in self.record["commands"]), "duplicate phase")
        row["phase_deadline_monotonic_ns"] = time.monotonic_ns() + int(timeout * 10**9)
        deadline = row["phase_deadline_monotonic_ns"] / 10**9
        self.record["commands"].append(row)
        self.checkpoint()
        path, proc = self.work / (name + ".log"), None
        try:
            with path.open("xb") as log:
                proc = subprocess.Popen(row["argv"], cwd=self.work, env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                try:
                    # Ownership begins immediately after successful Popen.
                    # Even receipt publication or deadline setup can fail.
                    row.update(pid=proc.pid, child_started=True)
                    self.checkpoint()
                    with selectors.DefaultSelector() as poller:
                        poller.register(proc.stdout, selectors.EVENT_READ)
                        while poller.get_map():
                            self.check()
                            if time.monotonic() >= deadline:
                                row["deadline_trigger"] = "phase-deadline"
                                raise subprocess.TimeoutExpired(row["argv"], timeout)
                            for key, unused in poller.select(min(0.25, max(0, deadline-time.monotonic()))):
                                chunk = os.read(key.fd, 65536)
                                if not chunk:
                                    poller.unregister(key.fileobj)
                                    continue
                                kept = chunk[:max(0, limit-log.tell())]
                                log.write(kept); log.flush()
                                if self.echo and kept:
                                    os.write(1, kept)
                                require(len(kept) == len(chunk), name + " exceeded log limit")
                    while proc.poll() is None:
                        self.check()
                        if time.monotonic() >= deadline:
                            row["deadline_trigger"] = "phase-deadline"
                            raise subprocess.TimeoutExpired(row["argv"], timeout)
                        try:
                            proc.wait(timeout=min(0.25, max(0.001, deadline-time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                    proc.wait(timeout=1)
                    self.check()
                except BaseException:
                    row["termination_requested"] = True
                    row["cleanup_started_utc"] = utc()
                    row["cleanup_grace_seconds"] = {"term":10, "final_wait":1}
                    cleanup_start = time.monotonic()
                    row["cleanup_signals"] = []
                    if self.record.get("deadline_trigger"):
                        row["deadline_trigger"] = self.record["deadline_trigger"]
                    try:
                        # An unreaped direct child reserves this numeric PID.
                        # Once reaped, only the outer's identity-pinned tree may
                        # signal surviving descendants; the old PGID may be reused.
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGTERM)
                                row["cleanup_signals"].append("SIGTERM")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGTERM-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGTERM-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            row["kill_required"] = True
                        if proc.returncode is None:
                            try:
                                os.killpg(proc.pid, signal.SIGKILL)
                                row["cleanup_signals"].append("SIGKILL")
                            except ProcessLookupError:
                                row["cleanup_signals"].append("SIGKILL-group-absent")
                        else:
                            row["cleanup_signals"].append("SIGKILL-skipped-direct-already-reaped")
                        try:
                            proc.wait(timeout=1)
                        except subprocess.TimeoutExpired as error:
                            row["cleanup_error"] = repr(error)
                            row["direct_child_unreaped"] = True
                    finally:
                        row["cleanup_finished_utc"] = utc()
                        row["cleanup_elapsed_seconds"] = time.monotonic()-cleanup_start
                        row["remaining_descendants_delegated_to_bounded_outer"] = True
                    raise
                finally:
                    proc.stdout.close()
                    if proc.returncode is not None:
                        row.update(exit_code=proc.returncode, child_reaped=True)
                require(proc.returncode == 0, name + " failed")
        except BaseException as error:
            row["error"] = repr(error)
            raise
        finally:
            row["finished_utc"] = utc()
            if path.exists():
                row["log"] = identity(path)
            self.checkpoint()
            if self.echo:
                print(json.dumps(row), flush=True)
        return path

def publish_producer(record, runner, started):
    """Same private-draft publication order as reviewed outer03; no success rewrite."""
    watched = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, watched)
    target = WORK / "build-result.json"
    published = False
    def outcome():
        pending = set(signal.sigpending()) & watched
        if runner.cancelled is None and pending:
            runner.cancelled = min(map(int, pending))
        record.update(finished_utc=utc(), elapsed_seconds=time.monotonic()-started,
                      cancelled_signal=runner.cancelled)
        if runner.cancelled is not None or time.monotonic_ns() >= runner.deadline_ns:
            record.update(complete=False, passed=False)
            record.setdefault("error", "cancelled or deadline expired before producer seal")
    try:
        before = stamp(target)
        outcome()
        for number in range(1, 4):
            state = (record["complete"], record["passed"], runner.cancelled, record.get("error"))
            draft = target.with_name(target.name + ".terminal-draft-%02d" % number)
            raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
            fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            require(stamp(target) == before, "owned producer checkpoint changed")
            outcome()
            if state != (record["complete"], record["passed"], runner.cancelled, record.get("error")):
                continue
            runner.terminal_sealed = True
            os.replace(draft, target)
            published = True
            break
        require(published, "producer terminal state did not stabilize")
    except BaseException as error:
        record.update(complete=False, passed=False, receipt_write_error=repr(error))
        runner.terminal_sealed = True
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)
    return published

def validate_evidence(record, signatures, abi, parent, parent_outer, previous, *, terminal=True, recovery=None):
    validate_parent(parent, parent_outer)
    validate_previous_failure(previous, parent, parent_outer)
    validate_lineage(record, parent, previous)
    validate_recovery_projection(record, recovery)
    require(record.get("schema") == SCHEMA and record.get("construction_profile") == PROFILE,
            "dedicated HWEN construction contract required")
    if terminal:
        require(record.get("complete") is True and record.get("passed") is True,
                "incomplete HWEN construction")
    require(record.get("kernel_release") == RELEASE and record.get("module_count") == 84
            and record.get("candidate_config", {}).get("sha256") == CONFIG_SHA,
            "HWEN release/config/module count differs")
    require(record.get("candidate_source_delta") == sorted([*CHANGED, DTS_REL])
            and record.get("baseline_source_inventory", {}).get("sha256") == BASE_INVENTORY_SHA
            and record.get("baseline_build", {}).get("sha256") == BASE_RECEIPT_SHA
            and record.get("current_source_and_available_inputs_reverified") is True,
            "HWEN ancestry/source delta not verified")
    for key in ("old_objects_copied", "old_private_key_copied", "private_key_read",
                "guest_executed", "runtime_signature_enforcement_verified",
                "runtime_board_model_dtb_replaced"):
        require(record.get(key) is False, "unsupported construction claim: " + key)
    require(record.get("diagnostic_dtb_role") == "diagnostic-only-not-native-board-model",
            "diagnostic DT must not masquerade as runtime board-model input")
    rows = record.get("commands", [])
    require([r.get("name") for r in rows] == EXPECTED_PHASES
            and all(r.get("child_started") is True and r.get("child_reaped") is True
                    and type(r.get("exit_code")) is int and r["exit_code"] == 0
                    and "error" not in r and type(r.get("timeout_seconds")) in (int, float)
                    and math.isfinite(r["timeout_seconds"]) and 0 < r["timeout_seconds"] <= PHASE_SECONDS
                    and type(r.get("log_limit_bytes")) is int
                    and 0 < r["log_limit_bytes"] <= 64 * 1024**2 for r in rows),
            "all 13 continuation phases must actually succeed and be reaped")
    require([r["argv"] for r in rows] == [list(map(str, x)) for x in phase_argv()],
            "continuation command paths or arguments differ")
    require(set(record["artifacts"]) == ARTIFACTS and set(record["module_metadata"]) == set(METADATA),
            "artifact/metadata inventory differs")
    require(record["artifacts"]["kernel.config"]["sha256"] == CONFIG_SHA
            and record["artifacts"]["board.dtb"] == DTB_ID,
            "config or qualified diagnostic DT differs")
    cert = record["artifacts"]["signing-cert.der"]
    require(record.get("new_signing_certificate") == cert and cert["sha256"] != OLD_CERT_SHA
            and record.get("public_certificate_found_in_image") is True,
            "new public certificate/Image binding missing")
    require(signatures.get("passed") is True and signatures.get("input_snapshot_stable") is True
            and signatures.get("private_key_accessed") is False
            and signatures.get("module_count") == 84
            and signatures.get("public_certificate", {}).get("der_sha256") == cert["sha256"],
            "fresh public signature verification required")
    require(all(row["path"].startswith("lib/modules/" + RELEASE + "/kernel/")
                and ".." not in Path(row["path"]).parts for row in signatures["modules"]),
            "signature module namespace differs")
    signed = {"modules/" + row["path"]: {k: row[k] for k in ("bytes", "sha256")}
              for row in signatures["modules"]}
    require(len(signed) == len(signatures["modules"]) == 84 and signed == record["modules"]
            and all(row.get("passed") is True and row.get("verified_content_matches") is True
                    and row.get("verified_signer_der_sha256") == cert["sha256"]
                    for row in signatures["modules"]), "signature payload/signer binding differs")
    require(abi.get("passed") is True and abi.get("input_snapshot_stable") is True
            and abi.get("module_count") == 84 and abi.get("kernel_release") == RELEASE
            and abi.get("module_symvers") == record["artifacts"]["Module.symvers"],
            "fresh ABI verification required")
    abis = {PREFIX + row["path"]: {k: row[k] for k in ("bytes", "sha256")} for row in abi["modules"]}
    require(len(abis) == len(abi["modules"]) == 84 and abis == record["modules"]
            and all(row.get("imported_symbol_crcs_match") is True and row.get("debug_info_stripped") is True
                    for row in abi["modules"]), "ABI payload/import binding differs")
    relative = sorted(name[len(PREFIX):] for name in record["modules"])
    require(all(name.startswith(PREFIX + "kernel/") and name.endswith(".ko")
                and ".." not in Path(name).parts for name in record["modules"])
            and relative == record["expected_module_paths"] and len(set(relative)) == 84,
            "exact installed module path set differs")
    path_bytes = (json.dumps(relative, indent=2, sort_keys=True) + "\n").encode()
    require(hashlib.sha256(path_bytes).hexdigest() == MODULE_PATHS_SHA,
            "module path set is not the pinned 84-module cohort")
    require(record.get("ktz_regulator_import_verified") is True
            and record.get("copy_isolation", {}).get("all_inventory_entries_have_distinct_input_inodes") is True,
            "import or historical parent source-copy proof missing")
    for name in METADATA:
        require(record["module_metadata"][name]["installed"] == record["artifacts"][name],
                "installed metadata differs: " + name)
    return relative


def producer_argv(recipe_sha, wrapper_sha, launch_sha):
    return ["nice", "-n", "10", "ionice", "-c", "2", "-n", "7",
            "python3", "-u", "-B", str(SELF),
            "--recipe-sha256", digest(recipe_sha), "--wrapper-sha256", digest(wrapper_sha),
            "--launch-sha256", digest(launch_sha)]


def validate_pidfd_lifecycle(tree):
    """A successful outer must retire every owned handle before final close."""
    require(type(tree) is dict and tree.get("pidfd_evidence_precedes_final_close") is True
            and type(tree.get("open_owned_pidfd_count")) is int
            and tree["open_owned_pidfd_count"] == 0
            and tree.get("pidfd_errors") == [] and tree.get("scan_errors") == [],
            "normal outer has open pidfds or recorded pidfd/scan errors")
    counts = tree.get("pidfd_lifecycle", {})
    keys = {"owned_opened", "owned_closed", "retired_on_poll_exit",
            "retired_after_actual_wait", "closed_at_finalization", "peak_owned_handles"}
    nodes = tree.get("observed_owned_processes", [])
    require(set(counts) == keys and all(type(counts[k]) is int and counts[k] >= 0 for k in keys)
            and type(tree.get("historical_node_count")) is int
            and tree["historical_node_count"] == len(nodes) == counts["owned_opened"]
            and counts["owned_opened"] > 0 and counts["owned_opened"] == counts["owned_closed"]
            and counts["retired_on_poll_exit"] + counts["retired_after_actual_wait"] == counts["owned_closed"]
            and counts["closed_at_finalization"] == 0
            and 0 < counts["peak_owned_handles"] <= counts["owned_opened"],
            "pidfd lifecycle counts must retain all history and close on proven exit/wait")
    reasons = {"pidfd-poll-exit", "waitpid-reaped", "Popen.wait-reaped"}
    require(all(node.get("pidfd_retirement", {}).get("reason") in reasons for node in nodes),
            "successful owned history lacks exit/wait retirement evidence")
    for node in nodes:
        retired = node["pidfd_retirement"]
        if retired["reason"] == "pidfd-poll-exit":
            events = retired.get("poll_events")
            require(type(events) is int and events >= 0
                    and events & (select.POLLIN | select.POLLHUP)
                    and not events & select.POLLNVAL,
                    "poll retirement needs an actual exit-ready, non-invalid event mask")
    identities = [(node["identity"]["pid"], node["identity"]["starttime_ticks"]) for node in nodes]
    require(len(set(identities)) == len(nodes)
            and sum(node["pidfd_retirement"]["reason"] == "pidfd-poll-exit" for node in nodes)
                == counts["retired_on_poll_exit"]
            and sum(node["pidfd_retirement"]["reason"] in ("waitpid-reaped", "Popen.wait-reaped")
                    for node in nodes) == counts["retired_after_actual_wait"]
            and all(node.get("actually_reaped_by_outer") is True for node in nodes
                    if node["pidfd_retirement"]["reason"] in ("waitpid-reaped", "Popen.wait-reaped")),
            "historical identity/retirement counts or actual-wait evidence differs")


def validate_outer(record, outer, receipt_id):
    require(outer.get("schema") == "tb371fc-hwen-continuation-outer-v3"
            and outer.get("complete") is True and outer.get("passed") is True
            and "error" not in outer and outer.get("cancelled_signal") is None
            and outer.get("child_started") is True and outer.get("child_reaped") is True
            and type(outer.get("exit_code")) is int and outer["exit_code"] == 0
            and outer.get("already_reaped_ECHILD") is True
            and outer.get("owned_tree_recovered") is True,
            "completed bounded outer is required for continuation admission")
    tree = outer.get("process_tree", {})
    validate_pidfd_lifecycle(tree)
    require(tree.get("backend") == "Linux-subreaper-and-pidfd"
            and tree.get("root_actually_reaped") is True and tree.get("remaining_owned") == []
            and tree.get("signals_to_preexisting_processes") is False
            and outer.get("construction_budget_seconds") == TOTAL_SECONDS
            and type(outer.get("elapsed_seconds")) in (int, float)
            and math.isfinite(outer["elapsed_seconds"]) and 0 <= outer["elapsed_seconds"] < TOTAL_SECONDS
            and outer.get("source_before_after_equal") is True
            and outer.get("available_parent_inputs_unchanged") is True
            and outer.get("available_previous_inputs_unchanged") is True
            and outer.get("previous_failed_continuation") == record["previous_failed_continuation"]
            and outer.get("recovery") == record["recovery"],
            "outer ownership/time/immutable-input proof missing")
    require(outer.get("completed_continuation_receipt") == receipt_id
            and outer.get("wrapper_recipe") == record["bounded_outer_recipe"]
            and outer.get("argv") == producer_argv(record["recipe"]["sha256"],
                 record["bounded_outer_recipe"]["sha256"], record["outer_launch"]["sha256"]),
            "outer/producer/launch identity binding differs")
    require(outer.get("phase_count") == 13 and outer.get("continuation_contract_validated") is True,
            "outer did not validate all continuation phases")

def qualify_candidate(repo, work, receipt_sha):
    reviewed_outer_sha = require_reviewed_outer()
    public(OUTER, reviewed_outer_sha)
    require(repo == REPO and work == WORK, "dedicated continuation namespace required")
    canonical_dir(repo); canonical_dir(work)
    public(work / "build-result.json", digest(receipt_sha))
    record = read_json(work / "build-result.json")
    public(Path(__file__), record["recipe"])
    public(HERE / "hwen_recipe_support.py", record["support_recipe"])
    recovery = RecoveryResolver()
    recovery.read_all()
    parent, outer = load_parent(recovery)
    previous = load_previous_failure(parent, outer, recovery)
    public(work / "module-signatures.json", record["offline_signature_result"])
    public(work / "module-abi.json", record["offline_abi_result"])
    relative = validate_evidence(record, read_json(work / "module-signatures.json"),
                                 read_json(work / "module-abi.json"), parent, outer, previous,
                                 recovery=recovery.projection())
    public(work / "source-inventory.json", SOURCE_ID)
    public(work / "final-source-inventory.json", SOURCE_ID)
    public(work / "baseline-source-inventory.json", BASE_INVENTORY_SHA)
    public(work / "recovered-baseline-source-inventory.json", BASE_INVENTORY_SHA)
    public(work / "expected-module-paths.json", MODULE_PATHS_SHA)
    check_inventory_delta(read_json(work / "baseline-source-inventory.json"),
                          read_json(work / "source-inventory.json"))
    files = {}
    for name, wanted in record["modules"].items():
        public(work / name, wanted)
        files[name] = {**wanted, "mode": stat.S_IMODE((work / name).lstat().st_mode)}
    installed = work / PREFIX
    require(sorted(str(p.relative_to(installed)) for p in installed.rglob("*.ko")) == relative,
            "continuation installed module closure differs")
    for name, wanted in record["artifacts"].items():
        public(work / "artifacts" / name, wanted)
    for name in METADATA:
        public(installed / name, record["module_metadata"][name]["installed"])
        files[PREFIX+name] = {**identity(installed/name), "mode": stat.S_IMODE((installed/name).lstat().st_mode)}
    require((work / "artifacts/kernel.release").read_bytes() == (RELEASE + "\n").encode(),
            "continuation release payload differs")
    require((work / "artifacts/signing-cert.der").read_bytes() in
            (work / "artifacts/Image").read_bytes(), "continuation public certificate absent from Image")
    public(CLAIM, {k: record["outer_launch"][k] for k in ("bytes", "sha256")})
    public(OUTER, {k: record["bounded_outer_recipe"][k] for k in ("bytes", "sha256")})
    outer_id = {"path": str(OUTER_RESULT), **public(OUTER_RESULT)}
    validate_outer(record, read_json(OUTER_RESULT),
                   {"path": str(work/"build-result.json"), **identity(work/"build-result.json")})
    return record, {"release": RELEASE, "files": files, "relative_modules": relative,
                    "diagnostic_dtb_role": record["diagnostic_dtb_role"],
                    "continuation_outer": outer_id,
                    "previous_failed_continuation": record["previous_failed_continuation"],
                    "recovery": record["recovery"],
                    "old_certificate_payload_reverified": False,
                    "old_namespace_continuity_claimed": False}

def admit_launch(args):
    require(digest(args.wrapper_sha256) == require_reviewed_outer(),
            "launch wrapper must match the explicitly bound reviewed outer")
    require(Path(__file__).resolve() == SELF and os.geteuid() == 0,
            "reviewed producer inside existing Linux Docker required")
    public(SELF, digest(args.recipe_sha256)); public(OUTER, digest(args.wrapper_sha256))
    public(CLAIM, digest(args.launch_sha256))
    claim = read_json(CLAIM)
    require(claim.get("schema") == "tb371fc-hwen-continuation-launch-v3"
            and claim.get("recipe_sha256") == args.recipe_sha256
            and claim.get("wrapper_sha256") == args.wrapper_sha256
            and claim.get("parent_failure") == parent_identity()
            and claim.get("work") == str(WORK)
            and claim.get("source") == str(SOURCE) and claim.get("mutable_cache") == str(CACHE)
            and claim.get("budget_seconds") == TOTAL_SECONDS,
            "dedicated outer launch claim differs")
    require(claim.get("wrapper_identity") == process_identity(os.getppid()),
            "producer is not a child of the exact live bounded outer")
    require(type(claim.get("deadline_monotonic_ns")) is int
            and time.monotonic_ns() < claim["deadline_monotonic_ns"]
            <= time.monotonic_ns() + TOTAL_SECONDS * 10**9,
            "invalid shared outer deadline")
    require(os.getpriority(os.PRIO_PROCESS, 0) == 10, "producer must inherit nice 10")
    for p in (PREP, REPO, HERE, LARGE, PARENT, SOURCE, CACHE, CONTROL_ROOT, RECONSTRUCTED_BASELINE):
        canonical_dir(p)
    require(WORK.parent == LARGE and not os.path.lexists(WORK), "fresh fixed continuation work required")
    require(shutil.disk_usage(LARGE).free >= SPACE_FLOOR, "12 GiB admission floor required")
    recovery = RecoveryResolver()
    recovery.read_all()
    require(claim.get("recovery") == recovery.projection(), "launch recovery admission differs")
    return claim, recovery

def build(args):
    claim, recovery = admit_launch(args)
    parent, parent_outer = load_parent(recovery)
    previous = load_previous_failure(parent, parent_outer, recovery)
    require(claim.get("previous_failed_continuation") == previous_failure_identity(previous),
            "new launch did not preserve the exact prior failed continuation")
    os.umask(0o077)
    WORK.mkdir(mode=0o700)
    started = time.monotonic()
    record = {
        "schema": SCHEMA, "construction_profile": PROFILE, "complete": False, "passed": False,
        "started_utc": utc(), "kernel_release": RELEASE, "commands": [], "inputs": {},
        "parent_failure": parent_identity(),
        "parent_outer_failure": {"path": str(PARENT_OUTER), **PARENT_OUTER_ID},
        "historical_successful_phases": PARENT_PHASES[:9],
        "historical_failed_phase": parent["commands"][-1],
        "previous_failed_continuation": previous_failure_identity(previous),
        "available_previous_inputs_unchanged": False,
        "source_path": str(SOURCE), "mutable_output_cache": str(CACHE),
        "unqualified_attempt_output_reused": True, "prior_qualified_output_reused": False,
        "output_cache_copied": False, "signing_key_copied": False,
        "signing_key_handling": "Kbuild-only consumption in original owned out; not inspected/copied",
        "signing_certificate_origin": "parent-attempt-Kbuild-generated",
        "construction_budget_seconds": TOTAL_SECONDS, "space_floor_bytes": SPACE_FLOOR,
        "old_objects_copied": False, "old_private_key_copied": False, "private_key_read": False,
        "guest_executed": False, "runtime_signature_enforcement_verified": False,
        "runtime_board_model_dtb_replaced": False,
        "diagnostic_dtb_role": "diagnostic-only-not-native-board-model",
        "copy_isolation": parent["copy_isolation"], "copy_isolation_provenance": parent_identity(),
        "copy_isolation_is_historical_parent_fact": True,
        "original_namespace_continuity_claimed": False,
        "recovery": recovery.projection(), "historical_origin_resolutions": {},
        "unavailable_historical_inputs": {},
        "current_source_and_available_inputs_reverified": False, "available_parent_inputs_unchanged": False,
        "outer_launch": {"path": str(CLAIM), **identity(CLAIM)},
        "bounded_outer_recipe": {"path": str(OUTER), **identity(OUTER)},
    }
    env = {"PATH": "/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "LC_ALL": "C", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1", "MAKEFLAGS": "-j2"}
    runner = ContinuationRunner(WORK, record, env, claim["deadline_monotonic_ns"])
    runner.install()
    tracked = {path: {"identity": payload_id(row), "stat": row["stat"]}
               for path, row in recovery.actual_reads.items()}
    def track(name, path, wanted):
        value = public(path, wanted)
        tracked[str(path)] = {"identity": value, "stat": stamp(path)}
        record["inputs"][name] = {"path": str(path), **value}
        return value
    def track_history(name, origin, wanted):
        raw, resolution = recovery.read_origin(origin, wanted)
        record["historical_origin_resolutions"][name] = resolution
        if raw is None:
            record["unavailable_historical_inputs"][name] = resolution
            return None
        actual = resolution["actual_file"]
        path = actual["path"]
        value = payload_id(actual)
        row = {"identity": value, "stat": actual["stat"]}
        require(path not in tracked or tracked[path] == row, "recovered input changed")
        tracked[path] = row
        record["inputs"][name] = {"path": path, **value}
        return value
    published = False
    try:
        runner.checkpoint()
        record["recipe"] = track("recipe", SELF, args.recipe_sha256)
        record["support_recipe"] = track("support", HERE/"hwen_recipe_support.py", SUPPORT_SHA)
        track("bounded_outer", OUTER, args.wrapper_sha256)
        track_history("parent_failure", PARENT/"build-result.json", PARENT_ID)
        track_history("parent_outer_failure", PARENT_OUTER, PARENT_OUTER_ID)
        for name, (path, wanted) in previous_inputs().items():
            track_history("previous-" + name, path, wanted)
        for row in previous["producer"]["commands"]:
            track_history("previous-log-" + row["name"], PREVIOUS_WORK / (row["name"] + ".log"), row["log"])
        for name, row in previous["producer"]["inputs"].items():
            track_history("previous-input-" + name, Path(row["path"]), {k: row[k] for k in ("bytes", "sha256")})
        track_history("previous-source-inventory", PREVIOUS_WORK / "source-inventory.json", SOURCE_ID)
        for row in parent["commands"]:
            track_history("historical-log-"+row["name"], PARENT/(row["name"]+".log"), row["log"])
        for name,row in parent["inputs"].items():
            track_history("parent-input-"+name, Path(row["path"]), {k:row[k] for k in ("bytes","sha256")})
        for name,wanted in (("baseline-source-inventory.json", BASE_INVENTORY_SHA),
                            ("copied-source-inventory.json", BASE_INVENTORY_SHA),
                            ("source-inventory.json", SOURCE_ID)):
            track_history("historical-"+name, PARENT/name, wanted)
        track_history("historical-hwen-preparation", PARENT/"hwen-delta/prepare-result.json", parent["hwen_preparation"])
        public(CACHE/".config", CONFIG_SHA)
        require((CACHE/"include/config/kernel.release").read_bytes() == (RELEASE+"\n").encode(),
                "owned cache release differs")
        record["public_signing_certificate_before"] = public(CACHE/"certs/signing_key.x509", ATTEMPT_CERT_ID)
        require(ATTEMPT_CERT_ID["sha256"] != OLD_CERT_SHA, "old qualified certificate cannot be reused")
        original = read_json(PARENT/"baseline-source-inventory.json")
        expected = expected_inventory(original)
        require(read_json(PARENT/"source-inventory.json") == expected, "historical source inventory delta differs")
        record["baseline_build"] = parent["baseline_build"]
        record["baseline_source_inventory"] = parent["baseline_source_inventory"]
        record["candidate_config"] = identity(CACHE/".config")
        record["candidate_source_delta"] = sorted([*CHANGED, DTS_REL])
        record["expected_module_paths"] = module_paths_from_receipt(recovery.json_origin(BASE_WORK/"build-result.json", BASE_RECEIPT_SHA))
        require(record["expected_module_paths"] == parent["expected_module_paths"], "module cohort drift")
        shutil.copyfile(PARENT/"baseline-source-inventory.json", WORK/"baseline-source-inventory.json")
        public(WORK/"baseline-source-inventory.json", BASE_INVENTORY_SHA)
        save(WORK/"expected-module-paths.json", record["expected_module_paths"])
        public(WORK/"expected-module-paths.json", MODULE_PATHS_SHA)
        old_api = legacy(HERE/"build_rpmh_candidate.py")
        commands = phase_argv()
        def run(index, timeout=PHASE_SECONDS, limit=64*1024**2):
            return runner.run(EXPECTED_PHASES[index], commands[index], timeout=timeout, limit=limit)
        versions = {}
        for i,name in enumerate(TOOLCHAIN):
            lines = run(i, timeout=120, limit=65536).read_text().splitlines()
            require(lines, "empty toolchain version")
            versions[name] = lines[0]
        require(versions == TOOLCHAIN, "fresh continuation toolchain differs")
        record["toolchain"] = versions
        run(3)
        record["source_inventory"] = public(WORK/"source-inventory.json", SOURCE_ID)
        require(read_json(WORK/"source-inventory.json") == expected, "actual continuation source delta differs")
        run(4)
        record["new_signing_certificate"] = public(CACHE/"certs/signing_key.x509", ATTEMPT_CERT_ID)
        require((CACHE/"certs/signing_key.x509").read_bytes() in
                (CACHE/"arch/arm64/boot/Image").read_bytes(), "attempt certificate missing from new Image")
        record["public_certificate_found_in_image"] = True
        run(5)
        public(CACHE/"arch/arm64/boot/dts"/DTB_TARGET, DTB_ID)
        public(CACHE/".config", CONFIG_SHA)
        require((CACHE/"include/config/kernel.release").read_bytes() == (RELEASE+"\n").encode(),
                "completed release differs")
        run(6)
        installed = WORK/PREFIX
        record["module_metadata"] = {}
        for name in METADATA:
            raw = (CACHE/name).read_bytes()
            wanted = old_api.installed_module_order(raw) if name == "modules.order" else raw
            require((installed/name).read_bytes() == wanted, "installed metadata differs: "+name)
            record["module_metadata"][name] = {"built":identity(CACHE/name), "installed":identity(installed/name),
                "relationship":"Kbuild kernel-prefix and .o-to-.ko transform" if name=="modules.order" else "byte-identical"}
        require(sorted((installed/"modules.order").read_text().splitlines()) == record["expected_module_paths"],
                "installed module order differs")
        require(set(old_api.NATIVE_DISPLAY_BUILTINS) <= set((installed/"modules.builtin").read_text().splitlines()),
                "native display builtins absent")
        run(7);run(8)
        symbols = run(9,timeout=120,limit=65536).read_text()
        require(any(line.split()==["U",REGULATOR_IMPORT] for line in symbols.splitlines()),
                "KTZ supplier import missing")
        require(any(line.split()[1:3]==[REGULATOR_IMPORT,"vmlinux"]
                    for line in (CACHE/"Module.symvers").read_text().splitlines()),
                "regulator API absent from completed kernel exports")
        record["ktz_regulator_import_verified"] = True
        modules = sorted(installed.rglob("*.ko"))
        require([str(p.relative_to(installed)) for p in modules] == record["expected_module_paths"],
                "installed 84-module closure differs")
        record["module_count"] = len(modules)
        record["modules"] = {str(p.relative_to(WORK)):identity(p) for p in modules}
        record["offline_signature_result"] = identity(WORK/"module-signatures.json")
        record["offline_abi_result"] = identity(WORK/"module-abi.json")
        artifacts = WORK/"artifacts";artifacts.mkdir()
        record["vmlinux"] = identity(CACHE/"vmlinux")
        run(10,timeout=120)
        require(identity(CACHE/"vmlinux")==record["vmlinux"] and (artifacts/"kernel.btf").stat().st_size>24,
                "vmlinux changed during BTF extraction")
        outputs={"Image":CACHE/"arch/arm64/boot/Image", "board.dtb":CACHE/"arch/arm64/boot/dts"/DTB_TARGET,
                 "kernel.config":CACHE/".config", "kernel.release":CACHE/"include/config/kernel.release",
                 "Module.symvers":CACHE/"Module.symvers", "System.map":CACHE/"System.map",
                 "signing-cert.der":CACHE/"certs/signing_key.x509", **{n:installed/n for n in METADATA}}
        for name,path in outputs.items():
            shutil.copyfile(path,artifacts/name)
        record["artifacts"]={name:identity(artifacts/name) for name in ARTIFACTS}
        run(11);run(12)
        public(WORK/"final-source-inventory.json",SOURCE_ID)
        record["recovered_baseline_inventory"] = public(
            WORK/"recovered-baseline-source-inventory.json", BASE_INVENTORY_SHA)
        public(CACHE/".config",CONFIG_SHA)
        public(CACHE/"certs/signing_key.x509",ATTEMPT_CERT_ID)
        after={}
        for name,wanted in tracked.items():
            runner.check()
            after[name]={"identity":identity(Path(name)),"stat":stamp(Path(name))}
            require(after[name]==wanted,"immutable parent/control input changed: "+name)
        record["public_inputs_before"]=tracked
        record["public_inputs_after"]=after
        record["current_source_and_available_inputs_reverified"]=True
        record["available_parent_inputs_unchanged"]=True
        record["available_previous_inputs_unchanged"]=True
        runner.check()
        validate_evidence(record,read_json(WORK/"module-signatures.json"),
                          read_json(WORK/"module-abi.json"),parent,parent_outer,previous,terminal=False,
                          recovery=recovery.projection())
        record.update(complete=True,passed=True)
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        # Existing canonical checkpoint remains incomplete if terminal writing fails.
        if not (WORK/"build-result.json").exists():
            try: runner.checkpoint()
            except BaseException as error:record["checkpoint_failure"]=repr(error)
        try:
            published=publish_producer(record,runner,started)
        finally:
            runner.close()
        print(json.dumps({"schema":SCHEMA,"complete":record["complete"],"passed":record["passed"],
                          "terminal_published":published,"error":record.get("error"),
                          "receipt_write_error":record.get("receipt_write_error")}),flush=True)
    return 0 if published and record["passed"] else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe-sha256",required=True)
    parser.add_argument("--wrapper-sha256",required=True)
    parser.add_argument("--launch-sha256",required=True)
    raise SystemExit(build(parser.parse_args()))
if __name__=="__main__":
    main()
