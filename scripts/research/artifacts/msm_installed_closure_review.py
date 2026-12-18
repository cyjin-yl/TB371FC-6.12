#!/usr/bin/env python3
"""Read one fixed successful producer's installed-MSM diagnostic as data only.

Verify GitHub metadata, the original diagnostic ZIP and one externally pinned
JSON member. Preserve the producer's nine-node report and its scope explicitly.
No production validator, modinfo, OpenSSL/CMS, kernel, module or guest is run.
The public 23-module bundle is neither downloaded nor expanded or modified.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import ssl
import stat
import time
from urllib.parse import urljoin, urlsplit
import zipfile

REPOSITORY = "cyjin-yl/TB371FC-6.12"
REPOSITORY_ID = 1467954892
SOURCE_RUN = 48916138037
SOURCE_JOB = 150443489469
SOURCE_HEAD = "009f553456c79abd81524c43cae162ee8552c95e"
SOURCE_BASE = "84f38aca613deb20d7d2abd312e7b0e997aea64c"
SOURCE_BRANCH = "codex/qce-bwmon23-kernel-20261212-847964cc"
PRODUCER_COMMIT = "f2ce7ad8566c83d2cd8be6d6d42b5386205a0f7b"
PRODUCER_TREE = "6b9ba4c98742104659958a17fc93c1cc7e3b7bf8"
READER_BRANCH = "refs/heads/codex/msm-installed-closure-review-20261212-847964cc"
ARTIFACT_ID = 16592838796
ARTIFACT_NAME = "tb371fc-icc-diagnostics-48916138037-1"
ZIP_PIN = {"bytes": 389010,
           "sha256": "3443714f7196be4815696e49b7170fc1f9e602f82e09c3c5055a22b49ce4b487"}
MEMBER = "build/diagnostics/msm-installed-diagnostic.json"
MEMBER_PIN = {"bytes": 23986,
              "sha256": "92affa1497826f99b264f336a40fd44ddf4f76a99b3c951b37585cdae695731c"}
PROFILE = "usb-qce-hash-bwmon23-v1"
RELEASE = "6.12.114-tb371fc-icc1"
MSM_ROOT = "kernel/drivers/gpu/drm/msm/msm.ko"
MIB = 1024 * 1024
METADATA_LIMIT = 2 * MIB
REPORT_LIMIT = 128 * 1024
API_ROOT = "https://api.github.com/repos/" + REPOSITORY
API_URLS = {
    "repository": API_ROOT,
    "run": API_ROOT + "/actions/runs/" + str(SOURCE_RUN),
    "job": API_ROOT + "/actions/jobs/" + str(SOURCE_JOB),
    "artifact": API_ROOT + "/actions/artifacts/" + str(ARTIFACT_ID),
    "producer": API_ROOT + "/git/commits/" + PRODUCER_COMMIT,
}
ARCHIVE_URL = API_URLS["artifact"] + "/zip"
AUTHENTICATED_URLS = set(API_URLS.values()) | {ARCHIVE_URL}
EXPECTED_STEPS = (
    (1, "Set up job"),
    (2, "Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262"),
    (3, "Bind historical source objects and create separate run directories"),
    (4, "Ordinary host contracts"),
    (5, "Ordinary host contracts with optimization"),
    (6, "Install normal build dependencies"),
    (7, "Fetch the fixed public source and toolchain archives"),
    (8, "Source-only assembly must pass before any kernel compilation"),
    (9, "Build one new Image with hash-only QCE and the fixed 23 requested modules"),
    (10, "Upload only the qualified public bundle"),
    (11, "Inspect installed MSM closure without expanding the public bundle"),
    (12, "Retain bounded-scope build diagnostics on success or failure"),
    (24, "Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262"),
    (25, "Complete job"),
)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def object_json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            require(key not in value, "duplicate-json-key")
            value[key] = item
        return value
    def constant(_value):
        raise ValueError("nonfinite-json")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    require(type(value) is dict, "json-object-required")
    return value


def deadline_check(deadline):
    require(time.monotonic() < deadline, "review-deadline")


def snapshot(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= maximum, "snapshot-bound")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        named = os.stat(path, follow_symlinks=False)
    fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns", "st_mode")
    require(all(getattr(before, key) == getattr(after, key) == getattr(named, key)
                for key in fields) and len(raw) == before.st_size, "snapshot-changed")
    return raw, tuple(getattr(before, key) for key in fields)


def write_new(path, raw, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    try:
        view = memoryview(raw)
        while view:
            count = os.write(fd, view)
            require(count > 0, "short-file-write")
            view = view[count:]
        os.fchmod(fd, mode)
        os.fsync(fd)
    finally:
        os.close(fd)


def http_get_once(url, maximum, deadline, token=None):
    """No automatic redirects; credentials are admitted only for fixed API URLs."""
    deadline_check(deadline)
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname and
            parsed.username is None and parsed.password is None and
            parsed.port in (None, 443) and not parsed.fragment and
            len(url) <= 16384 and all(ord(char) >= 32 for char in url),
            "https-download-url")
    # The fixed /zip URL is an API redirect endpoint, not the binary body.
    headers = {"User-Agent": "tb371fc-msm-installed-review",
               "Accept": "application/vnd.github+json" if url in AUTHENTICATED_URLS
                         else "application/octet-stream",
               "Accept-Encoding": "identity"}
    if token is not None:
        require(url in AUTHENTICATED_URLS and parsed.hostname == "api.github.com",
                "credential-target")
        headers["Authorization"] = "Bearer " + token
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    connection = http.client.HTTPSConnection(
        parsed.hostname, port=parsed.port, timeout=min(30, max(1, deadline - time.monotonic())),
        context=ssl.create_default_context())
    try:
        target = parsed.path + ("?" + parsed.query if parsed.query else "")
        connection.request("GET", target or "/", headers=headers)
        response = connection.getresponse()
        if response.status in (301, 302, 303, 307, 308):
            location = response.getheader("Location")
            require(type(location) is str and 0 < len(location) <= 16384, "redirect-location")
            return None, urljoin(url, location)
        endpoint = next(("metadata-" + name for name, fixed in API_URLS.items()
                         if url == fixed),
                        "archive-api" if url == ARCHIVE_URL else
                        "archive-redirect")
        require(response.status == 200,
                "http-status-" + str(response.status) + "-" + endpoint)
        require(response.getheader("Content-Encoding") in (None, "identity"), "content-encoding")
        length = response.getheader("Content-Length")
        if length is not None:
            require(re.fullmatch(r"[0-9]{1,12}", length) and int(length) <= maximum,
                    "http-content-length")
        chunks, total = [], 0
        while True:
            deadline_check(deadline)
            chunk = response.read(min(MIB, maximum + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            require(total <= maximum, "http-byte-budget")
        raw = b"".join(chunks)
        require(raw and (length is None or len(raw) == int(length)), "http-body-length")
        return raw, None
    finally:
        connection.close()


def validate_metadata(data):
    repository, run, job, artifact, producer = (data[key] for key in
                                                ("repository", "run", "job", "artifact", "producer"))
    require(repository.get("full_name") == REPOSITORY and
            type(repository.get("id")) is int and repository["id"] == REPOSITORY_ID and
            repository.get("private") is False, "public-repository")
    require(type(run.get("id")) is int and run["id"] == SOURCE_RUN and
            run.get("head_sha") == SOURCE_HEAD and run.get("head_branch") == SOURCE_BRANCH and
            run.get("event") == "pull_request" and run.get("status") == "completed" and
            run.get("conclusion") == "success" and type(run.get("run_attempt")) is int and
            run["run_attempt"] == 1 and run.get("path") == ".github/workflows/icc-kernel-bundle.yml",
            "fixed-successful-producer-run")
    for field in ("repository", "head_repository"):
        value = run.get(field)
        require(type(value) is dict and value.get("full_name") == REPOSITORY and
                type(value.get("id")) is int and value["id"] == REPOSITORY_ID and
                value.get("private") is False, "run-repository-association")
    require(type(run.get("head_commit")) is dict and
            run["head_commit"].get("id") == SOURCE_HEAD and
            run["head_commit"].get("tree_id") == PRODUCER_TREE, "run-source-tree")
    require(type(job.get("id")) is int and job["id"] == SOURCE_JOB and
            type(job.get("run_id")) is int and job["run_id"] == SOURCE_RUN and
            job.get("head_sha") == SOURCE_HEAD and job.get("name") == "build-kernel-and-modules" and
            job.get("status") == "completed" and job.get("conclusion") == "success",
            "fixed-successful-producer-job")
    steps = job.get("steps")
    require(type(steps) is list and len(steps) == len(EXPECTED_STEPS), "producer-step-count")
    for item, expected in zip(steps, EXPECTED_STEPS):
        require(type(item) is dict and type(item.get("number")) is int and
                (item["number"], item.get("name")) == expected and
                item.get("status") == "completed" and item.get("conclusion") == "success",
                "producer-successful-step")
    require(type(artifact.get("id")) is int and artifact["id"] == ARTIFACT_ID and
            artifact.get("name") == ARTIFACT_NAME and artifact.get("expired") is False and
            type(artifact.get("size_in_bytes")) is int and artifact["size_in_bytes"] == ZIP_PIN["bytes"] and
            artifact.get("digest") == "sha256:" + ZIP_PIN["sha256"], "diagnostic-artifact-metadata")
    association = artifact.get("workflow_run")
    require(type(association) is dict and type(association.get("id")) is int and
            association["id"] == SOURCE_RUN and association.get("head_sha") == SOURCE_HEAD and
            association.get("head_branch") == SOURCE_BRANCH and
            association.get("repository_id") == REPOSITORY_ID and
            association.get("head_repository_id") == REPOSITORY_ID, "artifact-source-association")
    require(producer.get("sha") == PRODUCER_COMMIT and type(producer.get("tree")) is dict and
            producer["tree"].get("sha") == PRODUCER_TREE and
            [row.get("sha") for row in producer.get("parents", [])] == [SOURCE_BASE, SOURCE_HEAD],
            "actual-producer-merge")


def fetch_inputs(work, deadline, token):
    raw_metadata, metadata = {}, {}
    for name, url in API_URLS.items():
        raw, redirect = http_get_once(url, METADATA_LIMIT, deadline, token)
        require(redirect is None, "metadata-redirect-refused")
        metadata[name] = object_json(raw)
        raw_metadata[name] = raw
        write_new(work / (name + ".json"), raw)
    validate_metadata(metadata)
    raw, redirect = http_get_once(ARCHIVE_URL, ZIP_PIN["bytes"], deadline, token)
    hops = 0
    while redirect is not None:
        hops += 1
        require(hops <= 3, "archive-redirect-count")
        # A fresh request carries no token. Signed redirect URLs are not logged.
        raw, redirect = http_get_once(redirect, ZIP_PIN["bytes"], deadline)
    require(identity(raw) == ZIP_PIN, "archive-external-identity")
    write_new(work / "original-diagnostics.zip", raw)
    return raw_metadata, metadata, raw, hops


def read_selected_member(raw, deadline):
    """Open one finite member without an extraction API or payload execution."""
    require(identity(raw) == ZIP_PIN, "archive-before-read")
    deadline_check(deadline)
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        items = archive.infolist()
        require(0 < len(items) <= 1024, "archive-entry-budget")
        names = [item.filename for item in items]
        require(len(names) == len(set(names)) and
                all(item.orig_filename == item.filename and len(item.filename) <= 1024
                    for item in items), "archive-entry-names")
        require(names.count(MEMBER) == 1, "diagnostic-selected-member")
        item = archive.getinfo(MEMBER)
        require(not item.is_dir() and not item.flag_bits & 1 and
                stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG) and
                item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) and
                item.file_size == MEMBER_PIN["bytes"], "diagnostic-member-kind")
        with archive.open(item, "r") as stream:
            encoded = stream.read(MEMBER_PIN["bytes"] + 1)
            require(len(encoded) == MEMBER_PIN["bytes"] and stream.read(1) == b"",
                    "diagnostic-member-length")
    require(identity(encoded) == MEMBER_PIN, "diagnostic-member-identity")
    deadline_check(deadline)
    return encoded, len(items)


def check_report(value):
    """Check data shape/association, not modules or cryptographic signatures."""
    require(value.get("schema") == "tb371fc-msm-installed-diagnostic-v1" and
            value.get("diagnostic_complete") is True and value.get("root") == MSM_ROOT and
            value.get("error") is None and value.get("temporary_materials_removed") is True,
            "completed-msm-diagnostic")
    for key in ("public_cohort_modified", "native_probe_executed", "physical_hardware_tested"):
        require(value.get(key) is False, "producer-scope")
    binding = value.get("binding")
    require(type(binding) is dict and binding.get("producer_commit") == PRODUCER_COMMIT and
            binding.get("producer_tree") == PRODUCER_TREE and
            binding.get("kernel_release") == RELEASE and binding.get("module_profile") == PROFILE and
            type(binding.get("public_module_count")) is int and binding["public_module_count"] == 23,
            "diagnostic-producer-binding")
    require(type(binding.get("bundle")) is dict and
            type(binding.get("build_receipt")) is dict and
            type(binding["bundle"].get("bytes")) is int and binding["bundle"]["bytes"] > 0 and
            type(binding["bundle"].get("sha256")) is str and
            re.fullmatch(r"[0-9a-f]{64}", binding["bundle"]["sha256"]) and
            all(binding["bundle"].get(key) == binding["build_receipt"].get(key)
                for key in ("bytes", "sha256")), "declared-bundle-receipt-association")
    modules = value.get("modules")
    require(type(modules) is list and len(modules) == 9, "reported-node-count")
    paths = []
    for row in modules:
        require(type(row) is dict and type(row.get("installed_path")) is str and
                len(row["installed_path"].encode("utf-8")) <= 512 and
                re.fullmatch(r"kernel/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_+-]+\.ko",
                             row["installed_path"]), "reported-module-path")
        ident = row.get("identity")
        require(type(ident) is dict and type(ident.get("bytes")) is int and
                0 < ident["bytes"] <= 64 * MIB and
                type(ident.get("sha256")) is str and
                re.fullmatch(r"[0-9a-f]{64}", ident["sha256"]), "reported-module-identity")
        signature = row.get("signature")
        require(type(signature) is dict and signature.get("sig_id") == "PKCS#7" and
                signature.get("hash") == "sha512" and
                signature.get("verified_with_exact_generated_certificate") is True and
                type(row.get("already_in_public_cohort")) is bool, "producer-signature-claim")
        paths.append(row["installed_path"])
    require(len(set(paths)) == 9 and MSM_ROOT in paths, "reported-module-set")
    for field in ("modinfo_graph", "depmod_graph"):
        graph = value.get(field)
        require(type(graph) is dict and set(graph) == set(paths), "reported-graph-nodes")
        for edges in graph.values():
            require(type(edges) is list and all(type(edge) is str for edge in edges) and
                    len(edges) == len(set(edges)) and set(edges) <= set(paths), "reported-graph-edges")
    order = value.get("load_order")
    require(type(order) is list and all(type(path) is str for path in order) and
            len(order) == len(set(order)) == 9 and set(order) == set(paths), "reported-load-order")
    positions = {path: index for index, path in enumerate(order)}
    require(all(positions[dependency] < positions[path]
                for path, dependencies in value["modinfo_graph"].items()
                for dependency in dependencies), "reported-modinfo-order")
    for field in ("modinfo_reachable", "depmod_reachable"):
        reach = value.get(field)
        require(type(reach) is list and all(type(path) is str for path in reach) and
                len(reach) == len(set(reach)) == 9 and set(reach) == set(paths),
                "reported-reachable-set")
    require(value.get("closure_sets_equal") is True and
            value.get("direct_edges_required_equal") is False, "producer-closure-claim")
    return {"node_count": len(modules),
            "already_in_public_cohort_count": sum(row["already_in_public_cohort"] for row in modules),
            "reported_graph_structure_checked": True,
            "producer_cms_claim_count": len(modules),
            "original_error_field_present": "error" in value}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "schema": "tb371fc-msm-installed-closure-data-review-v1",
        "data_check_completed": False, "input_bytes_verified": False,
        "retained_input_bytes_verified": False,
        "producer_overall_success": False, "producer_diagnostic_complete": False,
        "kernel_built_by_reader": False, "modules_built_by_reader": False,
        "modules_loaded_by_reader": False, "modinfo_executed_by_reader": False,
        "cms_executed_by_reader": False, "production_validator_imported": False,
        "reader_cryptographic_reverification": False,
        "reader_installed_module_bytes_read": False,
        "reader_public_bundle_bytes_read": False,
        "public_cohort_modified": False, "native_probe_executed": False,
        "guest_started": False, "physical_hardware_tested": False,
        "raw_job_log_or_api_metadata_published": False, "unselected_member_payloads_read": False,
        "started_utc": datetime.now(timezone.utc).isoformat(),
    }
    status, phase = 1, "workflow"
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
                os.environ.get("GITHUB_EVENT_NAME") == "push" and
                os.environ.get("GITHUB_RUN_ATTEMPT") == "1" and
                os.environ.get("GITHUB_REF") == READER_BRANCH and
                re.fullmatch(r"[0-9a-f]{40}", os.environ.get("GITHUB_SHA", "")) and
                re.fullmatch(r"[1-9][0-9]{0,19}", os.environ.get("GITHUB_RUN_ID", "")),
                "normal-data-workflow")
        report["reader"] = {"workflow_commit": os.environ["GITHUB_SHA"],
                            "workflow_run": os.environ["GITHUB_RUN_ID"]}
        require(args.work.is_absolute() and args.output.is_absolute() and
                args.work != args.output and not args.work.exists() and not args.output.exists(),
                "new-private-directories")
        args.work.mkdir(mode=0o700, parents=False)
        token = os.environ.pop("GITHUB_TOKEN", "")
        require(token and "\n" not in token and "\r" not in token, "readonly-token-required")
        deadline = time.monotonic() + 480
        own = snapshot(Path(__file__), MIB)
        phase = "download"
        raw_metadata, metadata, raw_zip, hops = fetch_inputs(args.work, deadline, token)
        del token
        report["source"] = {
            "repository": REPOSITORY, "run_id": SOURCE_RUN, "job_id": SOURCE_JOB,
            "event": "pull_request", "attempt": 1, "run_conclusion": "success",
            "job_conclusion": "success", "head": SOURCE_HEAD,
            "actual_producer": PRODUCER_COMMIT, "producer_tree": PRODUCER_TREE,
            "artifact_id": ARTIFACT_ID, "artifact_name": ARTIFACT_NAME,
            "official_metadata_verified": True,
        }
        report["producer_overall_success"] = True
        report["download"] = {"original_zip": ZIP_PIN, "redirect_count": hops,
                              "authenticated_host": "api.github.com",
                              "token_forwarded_to_redirect": False}
        phase = "selected-json"
        encoded, entry_count = read_selected_member(raw_zip, deadline)
        value = object_json(encoded)
        finite = check_report(value)
        write_new(args.work / "selected-diagnostic.json", encoded)
        report["archive"] = {
            "identity": ZIP_PIN, "central_directory_entries": entry_count,
            "opened_member_count": 1, "member": MEMBER, "member_identity": identity(encoded),
            "unselected_member_payloads_read": False, "zip_extract_api_used": False,
            "selected_json_copy_private": True,
        }
        report["producer_report"] = value
        report["report_summary"] = finite
        report["producer_fact_boundary"] = {
            "cms_verification": "recorded_by_fixed_producer_not_reexecuted_by_reader",
            "dependency_graphs": "fixed_diagnostic_metadata_not_fresh_modinfo_or_depmod",
            "module_identities": "producer_declared_no_installed_module_payloads_read",
            "public_bundle_binding": "producer_declared_no_public_manifest_reread",
            "diagnostic_trust": "externally_pinned_zip_and_selected_member_bytes",
        }
        phase = "retention"
        require(snapshot(Path(__file__), MIB) == own, "retained-reader-source")
        for name, raw in raw_metadata.items():
            require(snapshot(args.work / (name + ".json"), METADATA_LIMIT)[0] == raw,
                    "retained-metadata")
        require(snapshot(args.work / "original-diagnostics.zip", ZIP_PIN["bytes"])[0] == raw_zip,
                "retained-archive")
        require(snapshot(args.work / "selected-diagnostic.json", MEMBER_PIN["bytes"])[0] == encoded,
                "retained-selected-member")
        deadline_check(deadline)
        report.update(
            input_bytes_verified=True, retained_input_bytes_verified=True,
            producer_diagnostic_complete=True,
            metadata_identities={name: identity(raw) for name, raw in raw_metadata.items()},
            reader_source=identity(own[0]), data_check_completed=True)
        status = 0
    except Exception as error:
        report["data_check_completed"] = False
        report["retained_input_bytes_verified"] = False
        report["error"] = {"phase": phase, "type": type(error).__name__}
        message = str(error)
        if type(error) is ValueError and re.fullmatch(r"[a-z0-9-]{1,96}", message):
            report["error"]["label"] = message
        else:
            report["error"]["message_identity"] = identity(message.encode("utf-8", errors="replace"))
    report["completed_utc"] = datetime.now(timezone.utc).isoformat()
    raw = (json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(raw) > REPORT_LIMIT:
        report = {"schema": report["schema"], "data_check_completed": False,
                  "input_bytes_verified": False, "retained_input_bytes_verified": False,
                  "kernel_built_by_reader": False, "modules_loaded_by_reader": False,
                  "modinfo_executed_by_reader": False, "cms_executed_by_reader": False,
                  "native_probe_executed": False, "guest_started": False,
                  "physical_hardware_tested": False,
                  "raw_job_log_or_api_metadata_published": False,
                  "error": {"label": "finite-report-budget"}, "unemitted_report": identity(raw)}
        raw = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("ascii")
        status = 1
    args.output.mkdir(mode=0o700, parents=False, exist_ok=False)
    write_new(args.output / "review.json", raw, 0o644)
    print(raw.decode("utf-8"), end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
