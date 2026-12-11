#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read four small members of one fixed failed source-check artifact. No build."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import zipfile

REPOSITORY = "cyjin-yl/TB371FC-6.12"
BRANCH = "codex/icc-sourcecheck-diagnostic-20261211-847964cc"
RUN = 48729729698
HEAD = "2821f9aa6f5acb1e8bb1dc6f2e6db14241f178ab"
CHECKOUT = "924152154c37c51f278b423d58a2c2ef39b344c9"
TREE = "2cadc7513898d52ae8ede0d9a025c398989da280"
ARTIFACT = 16493039255
NAME = "tb371fc-icc-diagnostics-48729729698-1"
ZIP_BYTES = 30930
ZIP_SHA = "4a0648dec255886d67413471dc58b1633040d424b3899309ee886a34097cf0bc"
ROLES = {
    "commands.json": "source-check/diagnostics/commands.json",
    "059.stdout": "source-check/diagnostics/059.stdout",
    "059.stderr": "source-check/diagnostics/059.stderr",
    "prepared-source.json": "source-check/prepared/prepared-source.json",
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(not output.exists(), "diagnostic output must be new")
    output.mkdir(parents=True)
    report = output / "report"
    report.mkdir()
    result = {"schema": "tb371fc-icc-sourcecheck-readonly-diagnostic-v1",
              "diagnostic_completed": False, "original_run_qualified": False,
              "assembly_or_kernel_or_guest_executed": False}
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
            require(1 <= len(members) <= 256, "ZIP member count")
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
        require(type(records) is list and len(records) == 59
                and all(r["number"] == i + 1 for i, r in enumerate(records)),
                "command sequence differs")
        require(all(r["exit_code"] == 0 for r in records[:-1]), "earlier command failed")
        last = records[-1]
        require(last["number"] == 59 and last["exit_code"] == 1
                and last["argv"][:-1] ==
                    ["git", "apply", "--recount", "--whitespace=nowarn", "--check"]
                and last["argv"][-1].endswith("/patches/39.patch"),
                "command 59 is not the recorded operation 39 check")
        for role in ("059.stdout", "059.stderr"):
            original = last["stdout" if role.endswith("stdout") else "stderr"]
            require(original["name"] == role and original["bytes"] == len(raw[role])
                    and original["sha256"] == identity(raw[role])["sha256"],
                    "raw command output differs from original receipt")
        prepared = json.loads(raw["prepared-source.json"])
        require(prepared.get("schema") == "tb371fc-icc-prepared-source-v1"
                and prepared.get("qualified_source") is False
                and prepared.get("mode") == "patch-targets-only"
                and prepared.get("source_commit") == "920e1db2525283d98831803c4be2ee217c396aa6"
                and prepared.get("producer", {}).get("commit") == CHECKOUT
                and prepared["producer"].get("tree") == TREE,
                "failed source receipt identity mismatch")
        operations = prepared["operations"]
        require(len(operations) == 39
                and all(r["completed"] is True for r in operations[:-1])
                and operations[-1]["sequence"] == 39
                and operations[-1]["completed"] is False
                and operations[-1]["input"]["sha256"] ==
                    "bf2494508449c3afc8ae014f86b446e00aa67ff2fc51e8a3b2b9eb03338a6f8b",
                "failed operation differs")
        require(archive.read_bytes() == zipped and producer() == initial,
                "diagnostic source or retained ZIP changed")
        require(all((report / role).read_bytes() == data for role, data in raw.items()),
                "retained member changed")
        result.update({"diagnostic_completed": True, "selected_members": selections,
                       "command_59": last, "operation_39": operations[-1],
                       "source_error": prepared.get("error"),
                       "stderr_utf8": raw["059.stderr"].decode("utf-8"),
                       "stderr_base64": base64.b64encode(raw["059.stderr"]).decode("ascii")})
    except Exception as error:
        result["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        (report / "diagnostic.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n")
        summary = {k: v for k, v in result.items()
                   if k not in ("zip_inventory", "gh_version", "artifact")}
        print("ICC_SOURCECHECK_DIAGNOSTIC_V1 " +
              json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
