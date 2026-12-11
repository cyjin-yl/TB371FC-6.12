#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read six existing configuration/source receipts from one fixed artifact. No build."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import zipfile

REPOSITORY = "cyjin-yl/TB371FC-6.12"
BRANCH = "codex/icc-sourcecheck-diagnostic-20261211-847964cc"
RUN = 48733733541
HEAD = "321d7f621dc25d5b7f739240a4a901807c342f15"
CHECKOUT = "b79fbd36689743633a56d6b629fe286b994794dc"
TREE = "fdce903af7c22777e8ad2e77b5860ae7813424de"
ARTIFACT = 16496177941
NAME = "tb371fc-icc-diagnostics-48733733541-1"
ZIP_BYTES = 151408
ZIP_SHA = "554075e7df0e15661014daca52d5844ca46d87a81b91887fd4d67895eef47937"
ROLES = {
    "source-prepared.json": "source-check/prepared/prepared-source.json",
    "build-prepared.json": "build/prepared/prepared-source.json",
    "commands.json": "build/diagnostics/commands.json",
    "config-delta.json": "build/diagnostics/config-delta.json",
    "effective.config": "build/diagnostics/effective.config",
    "build-receipt.json": "build/diagnostics/build-receipt.json",
}
UNEXPECTED_CONFIG = (
    "CONFIG_CC_CAN_LINK", "CONFIG_CC_CAN_LINK_STATIC",
    "CONFIG_DEBUG_INFO_COMPRESSED_ZSTD", "CONFIG_PAHOLE_HAS_LANG_EXCLUDE",
    "CONFIG_PAHOLE_HAS_SPLIT_BTF", "CONFIG_PAHOLE_VERSION", "CONFIG_RELR",
    "CONFIG_RUSTC_HAS_SUSPICIOUS_RUNTIME_SYMBOL_DEFINITIONS",
    "CONFIG_RUSTC_HAS_UNNECESSARY_TRANSMUTES", "CONFIG_RUSTC_LLVM_VERSION",
    "CONFIG_RUSTC_VERSION", "CONFIG_TB371FC_EARLY_FB_MARKER",
    "CONFIG_TB371FC_LATE_FB_MARKER", "CONFIG_TB371FC_POST_MMU_RESET_CHECKPOINT",
    "CONFIG_TOOLS_SUPPORT_RELR",
)
ALLOWED_NAMES = {
    "CONFIG_INTERCONNECT_QCOM_OSM_L3", "CONFIG_LOCALVERSION",
    "CONFIG_CC_VERSION_TEXT", "CONFIG_AS_VERSION", "CONFIG_LD_VERSION",
}
OWN_FILES = (
    ".github/workflows/icc-sourcecheck-diagnostic.yml",
    "scripts/research/build/icc_sourcecheck_diagnostic.py",
)
ROOT = Path(__file__).resolve().parents[3]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def command(argv, stdout=None, timeout=60):
    # Keep the token in the child environment; never serialize it or enable HTTP tracing.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "GH_TOKEN") if k in os.environ}
    env.update({"LC_ALL": "C", "LANG": "C"})
    result = subprocess.run(argv, cwd=ROOT, env=env, stdout=stdout or subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=timeout, check=False)
    require(result.returncode == 0,
            "read command failed: " + result.stderr.decode("utf-8", errors="replace")[:2048])
    return result.stdout


def gh_json(endpoint):
    data = command(["gh", "api", "--hostname", "github.com", "--method", "GET",
                    "-H", "Accept: application/vnd.github+json", endpoint])
    require(len(data) <= 1024 * 1024, "API response exceeds bound")
    return json.loads(data)


def producer():
    actual = command(["git", "rev-parse", "HEAD"]).decode().strip()
    require(actual == os.environ.get("GITHUB_SHA"), "diagnostic checkout mismatch")
    require(command(["git", "status", "--porcelain", "--untracked-files=no"]) == b"",
            "diagnostic tracked edits")
    return {"commit": actual,
            "tree": command(["git", "rev-parse", "HEAD^{tree}"]).decode().strip(),
            "files": {p: identity((ROOT / p).read_bytes()) for p in OWN_FILES}}


def check_metadata(metadata):
    require(metadata.get("id") == ARTIFACT and metadata.get("name") == NAME
            and metadata.get("size_in_bytes") == ZIP_BYTES
            and metadata.get("digest") == "sha256:" + ZIP_SHA
            and metadata.get("expired") is False, "artifact identity/expiry mismatch")
    linked = metadata.get("workflow_run", {})
    require(linked.get("id") == RUN and linked.get("head_sha") == HEAD
            and linked.get("repository_id") == 1467954892
            and linked.get("head_repository_id") == 1467954892,
            "artifact run/source binding mismatch")


def parse_config(data):
    values = {}
    for line in data.decode("utf-8").splitlines():
        enabled = re.fullmatch(r"(CONFIG_[A-Za-z0-9_]+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Za-z0-9_]+) is not set", line)
        if enabled:
            name, value = enabled.groups()
        elif disabled:
            name, value = disabled[1], "n"
        else:
            continue
        require(name not in values, "duplicate effective config symbol")
        values[name] = value
    return values


def stable_json_sha(value):
    return identity((json.dumps(value, indent=2, sort_keys=True) + "\n").encode())["sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(not output.exists(), "diagnostic output must be new")
    output.mkdir(parents=True)
    report = output / "report"
    report.mkdir()
    result = {"schema": "tb371fc-icc-config-readonly-diagnostic-v1",
              "diagnostic_completed": False, "original_run_qualified": False,
              "assembly_or_kernel_or_guest_executed": False,
              "execution_scope": "read existing artifact bytes only"}
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == REPOSITORY
                and os.environ.get("GITHUB_EVENT_NAME") == "push"
                and os.environ.get("GITHUB_REF") == "refs/heads/" + BRANCH
                and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
                "only the authorized diagnostic push attempt 1 is admitted")
        initial = producer()
        result["producer"] = initial
        result["diagnostic_run_id"] = os.environ.get("GITHUB_RUN_ID")
        result["gh_version"] = command(["gh", "--version"]).decode()
        run = gh_json("repos/" + REPOSITORY + "/actions/runs/" + str(RUN))
        require(run.get("id") == RUN and run.get("head_sha") == HEAD
                and run.get("run_attempt") == 1 and run.get("event") == "pull_request"
                and run.get("status") == "completed" and run.get("conclusion") == "failure"
                and run.get("repository", {}).get("full_name") == REPOSITORY,
                "fixed failed run identity mismatch")
        result["failed_run"] = {k: run[k] for k in
                                ("id", "head_sha", "run_attempt", "event",
                                 "status", "conclusion", "html_url")}
        endpoint = "repos/" + REPOSITORY + "/actions/artifacts/" + str(ARTIFACT)
        metadata = gh_json(endpoint)
        check_metadata(metadata)
        result["artifact"] = metadata
        archive = output / "archive.zip"
        with archive.open("xb") as binary:
            command(["gh", "api", "--hostname", "github.com", "--method", "GET",
                     "-H", "Accept: application/vnd.github+json", endpoint + "/zip"],
                    stdout=binary, timeout=120)
        zipped = archive.read_bytes()
        require(identity(zipped) == {"bytes": ZIP_BYTES, "sha256": ZIP_SHA},
                "downloaded ZIP bytes mismatch")
        result["zip"] = identity(zipped)
        raw, selections, prefixes = {}, {}, set()
        with zipfile.ZipFile(archive) as package:
            members = package.infolist()
            require(1 <= len(members) <= 384, "ZIP member count")
            # The original uploader reported 299 files; this is not a guessed ZIP count.
            require(len({m.filename for m in members}) == len(members), "ZIP duplicate name")
            require(sum(m.file_size for m in members) <= 8 * 1024 * 1024,
                    "ZIP uncompressed bound")
            for member in members:
                path = PurePosixPath(member.filename)
                require(not path.is_absolute() and ".." not in path.parts
                        and "\\" not in member.filename
                        and member.filename.rstrip("/") == path.as_posix(),
                        "ZIP member path")
                require(not (member.flag_bits & 1)
                        and member.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        and stat.S_IFMT(member.external_attr >> 16) in
                            (0, stat.S_IFREG, stat.S_IFDIR), "ZIP unsupported member")
            result["zip_inventory"] = [
                {"path": m.filename, "bytes": m.file_size, "crc32": m.CRC}
                for m in members]
            for role, suffix in ROLES.items():
                hits = [m for m in members if m.filename == suffix
                        or m.filename.endswith("/" + suffix)]
                require(len(hits) == 1 and not hits[0].is_dir(), "missing/ambiguous role " + role)
                member = hits[0]
                require(member.file_size <= 2 * 1024 * 1024, "member bound")
                prefixes.add(member.filename[:-len(suffix)])
                data = package.read(member)
                require(len(data) == member.file_size, "member length changed")
                raw[role] = data
                (report / role).write_bytes(data)
                selections[role] = {"archive_path": member.filename, **identity(data)}
        require(len(prefixes) == 1, "selected members have different archive roots")
        records = json.loads(raw["commands.json"])
        require(type(records) is list and len(records) == 81
                and all(r["number"] == i + 1 and r["exit_code"] == 0
                        for i, r in enumerate(records)), "full command sequence differs")
        last = records[-1]
        require(last["argv"][0] == "make" and last["argv"][-1] == "olddefconfig",
                "last completed command is not olddefconfig")
        require(not any(x in ("Image", "modules", "modules_install", "kernelrelease")
                        for r in records for x in r["argv"]),
                "unexpected later build command")
        source = json.loads(raw["source-prepared.json"])
        full = json.loads(raw["build-prepared.json"])
        for prepared, mode in ((source, "patch-targets-only"), (full, "full")):
            require(prepared.get("schema") == "tb371fc-icc-prepared-source-v1"
                    and prepared.get("qualified_source") is True
                    and prepared.get("mode") == mode
                    and prepared.get("source_commit") == "920e1db2525283d98831803c4be2ee217c396aa6"
                    and prepared.get("producer", {}).get("commit") == CHECKOUT
                    and prepared["producer"].get("tree") == TREE
                    and prepared["producer"].get("tracked_status") == "",
                    "completed source receipt identity mismatch")
            operations = prepared["operations"]
            require(len(operations) == 41
                    and all(r["sequence"] == i + 1 and r["completed"] is True
                            for i, r in enumerate(operations)),
                    "source did not complete all 41 operations")
            require(prepared["baseline_config"]["bytes"] == 297075
                    and prepared["baseline_config"]["sha256"] ==
                    "fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30",
                    "baseline IKCONFIG identity mismatch")
            require(stable_json_sha(prepared["target_inventory"]) ==
                    prepared["target_inventory_sha256"], "target inventory hash mismatch")
        require(source["producer"] == full["producer"]
                and source["operations"] == full["operations"]
                and source["target_inventory"] == full["target_inventory"]
                and source["target_inventory_sha256"] ==
                    "9e0c6d8218b2bed2e753c7e1c4d22e5dce2069c0f613c216f3f623fe0dbbdacc",
                "partial/full source identity or operation mismatch")
        coverage = source["operations"][38]["upstream_coverage"]
        require(coverage["contract"]["target"] == "drivers/gpu/drm/panel/Kconfig"
                and coverage["before"]["bytes"] == 31759
                and coverage["before"]["sha256"] ==
                    "49daab2a6bf5b553b9d8d9a3d48e81cb0473d8153ba4033903a182b4474b4bca"
                and coverage["after"]["bytes"] == 31816
                and coverage["after"]["sha256"] ==
                    "25ae68e0997715712b920938d063bc051ff18543db22b8799cc257e5f81d7a0a",
                "actual R14 target identities differ")
        header = source["operations"][40]
        header_target = "drivers/misc/tb371fc-ctn730-proto.h"
        header_identity = source["target_inventory"][header_target]
        require(header["op"] == "copy" and header["target"] == header_target
                and header["input"]["bytes"] == 9037
                and header["input"]["sha256"] ==
                    "d0a2d9f7ae47defa44566eba75eb5d6f98d75f423868d77328f5d61e6d7cb973"
                and header_identity["bytes"] == 9037
                and header_identity["sha256"] == header["input"]["sha256"],
                "actual protocol header copy differs")
        build = json.loads(raw["build-receipt.json"])
        expected_error = "ContractError: unexpected olddefconfig changes: " + \
                         ", ".join(UNEXPECTED_CONFIG)
        require(build.get("schema") == "tb371fc-icc-kernel-bundle-v1"
                and build.get("qualified_bundle") is False
                and build.get("physical_or_guest_qualification") is False
                and build.get("producer") == source["producer"]
                and build.get("error") == expected_error
                and "kernel_release" not in build and "config_delta" not in build,
                "build failure phase or identity differs")
        prior = identity(raw["source-prepared.json"])
        require(all(build["source_only_preflight"][k] == v for k, v in prior.items()),
                "build admission used another source-only receipt")
        delta = json.loads(raw["config-delta.json"])
        require(type(delta) is dict and sorted(set(delta) - ALLOWED_NAMES) ==
                list(UNEXPECTED_CONFIG), "unexpected config-name set differs")
        effective = parse_config(raw["effective.config"])
        for name, change in delta.items():
            require(type(change) is dict and set(change) == {"from", "to"}
                    and all(v is None or (type(v) is str and len(v) <= 4096)
                            for v in change.values())
                    and change["from"] != change["to"],
                    "malformed config delta")
            require(effective.get(name) == change["to"],
                    "delta/effective config target mismatch")
        require(archive.read_bytes() == zipped and producer() == initial,
                "diagnostic source or retained ZIP changed")
        require(all((report / role).read_bytes() == data for role, data in raw.items()),
                "retained member changed")
        result.update({
            "diagnostic_completed": True, "selected_members": selections,
            "actual_zip_entries": len(members),
            "original_uploader_reported_files": 299,
            "original_source_assembly": {
                "source_only_qualified": True, "full_qualified": True,
                "operations_each": 41, "target_inventory_sha256":
                    source["target_inventory_sha256"],
                "baseline_config": source["baseline_config"],
                "operation39_upstream_coverage": coverage,
                "operation41_header": {"operation": header, "target": header_identity}},
            "last_completed_command": last,
            "original_build_error": build["error"],
            "original_bundle_qualified": False,
            "original_configuration_accepted": False,
            "config_delta": delta, "unexpected_config_names": list(UNEXPECTED_CONFIG),
            "effective_config_identity": identity(raw["effective.config"]),
            "effective_config_declared_symbols": len(effective),
            "effective_requested_values": {
                name: effective.get(name) for name in
                ("CONFIG_INTERCONNECT_QCOM_OSM_L3", "CONFIG_LOCALVERSION")},
            "kernel_Image_modules_commands_observed": False,
        })
    except Exception as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        (report / "diagnostic.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n")
        summary = {k: v for k, v in result.items()
                   if k not in ("zip_inventory", "gh_version", "artifact")}
        print("ICC_CONFIG_DIAGNOSTIC_V1 " +
              json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
