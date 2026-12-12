#!/usr/bin/env python3
"""Check one fixed public BWMON23 artifact with the existing input-only consumer.

The externally fixed ZIP is the trust anchor. Its manifest digest is derived
after archive verification, not claimed as a second independent source. No
kernel, module, guest or hardware is executed. Only finite JSON is published.
This one fixed producer run passed build/upload before its separate MSM diagnostic
failed. The overall failure remains explicit; this reader does not turn CI green.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import importlib.util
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
SOURCE_RUN = 48909628306
SOURCE_JOB = 150421398160
SOURCE_HEAD = "ec0a9d13d75d107cae06b297696db45d447a2252"
SOURCE_BASE = "84f38aca613deb20d7d2abd312e7b0e997aea64c"
SOURCE_BRANCH = "codex/qce-bwmon23-kernel-20261212-847964cc"
PRODUCER_COMMIT = "ff4b0fe58cb903ec050a4d53f36ce0edae84db65"
PRODUCER_TREE = "8803d4eb584cf5146b5ffb69053d63e6d482b4c5"
CONSUMER_COMMIT = "f33fb54272b2eee875c6cf379803bf15c06e717c"
READER_BRANCH = "refs/heads/codex/bwmon23-artifact-review-20261212-847964cc"
ARTIFACT_ID = 16590211172
ARTIFACT_NAME = "tb371fc-icc-kernel-48909628306-1"
ZIP_PIN = {"bytes": 15384776,
           "sha256": "46939e992b67ac7f047fa738c1805378dde197d5678d520b04a83a35bd05e55b"}
IMAGE_PIN = {"bytes": 38373384,
             "sha256": "dd9dcf7eb72e9e80eda92caf757ace13c45d0efc373b28b6b7e18151d6ee5eb8"}
QCRYPTO_PIN = {"bytes": 24729,
               "sha256": "53cfcddae3216e26f9a5b913c38b4c278b48fb0171c13458d34aeb2b73eb444a"}
BWMON_PIN = {"bytes": 21217,
             "sha256": "c8a09e2b1a2a8dcc16c84d88f3d8ffe686a9f292ce5883b19cd42bc978eb2088"}
BWMON_DEPENDS = []
RELEASE = "6.12.114-tb371fc-icc1"
PROFILE = "usb-qce-hash-bwmon23-v1"
DIAGNOSTIC_ARTIFACT_ID = 16590051325
DIAGNOSTIC_ARTIFACT_NAME = "tb371fc-icc-diagnostics-48909628306-1"
DIAGNOSTIC_ZIP_PIN = {"bytes": 386674,
    "sha256": "336f324640e8923a3025d923eb86436a10b371e483ccec5f296c1ff1149d8e82"}
MSM_DIAGNOSTIC_PATH = "build/diagnostics/msm-installed-diagnostic.json"
MSM_DIAGNOSTIC_PIN = {"bytes": 3221,
    "sha256": "9c111da7841b02d26e6779f278b80d55afdff5678bd545e0ec0823917518420d"}
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CONSUMER_PATH = "scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py"
TSV_PATH = "docs/research/2026-12-09/evidence/round17-modules.tsv"
SOURCE_FILES = {
    CONSUMER_PATH: {"bytes": 324568,
        "sha256": "1b7823701e71936f9880b88891f2478fc307c80020fb570d4499744fc43dbd46"},
    TSV_PATH: {"bytes": 1417,
        "sha256": "1f0fc946ea73b01561607a1efdf9adf324f1c28594585797e1ec3c2c092f6c96"},
}
MIB = 1024 * 1024
METADATA_LIMIT = 2 * MIB
MEMBER_LIMIT = 128 * MIB
ARCHIVE_LIMIT = 256 * MIB
REPORT_LIMIT = 128 * 1024
API_ROOT = "https://api.github.com/repos/" + REPOSITORY
API_URLS = {
    "repository": API_ROOT,
    "run": API_ROOT + "/actions/runs/" + str(SOURCE_RUN),
    "job": API_ROOT + "/actions/jobs/" + str(SOURCE_JOB),
    "artifact": API_ROOT + "/actions/artifacts/" + str(ARTIFACT_ID),
    "producer": API_ROOT + "/git/commits/" + PRODUCER_COMMIT,
    "diagnostic": API_ROOT + "/actions/artifacts/" + str(DIAGNOSTIC_ARTIFACT_ID),
}
ARCHIVE_URL = API_URLS["artifact"] + "/zip"
DIAGNOSTIC_ARCHIVE_URL = API_URLS["diagnostic"] + "/zip"
AUTHENTICATED_URLS = set(API_URLS.values()) | {ARCHIVE_URL, DIAGNOSTIC_ARCHIVE_URL}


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
    headers = {"User-Agent": "tb371fc-bwmon23-input-review",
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
                        "diagnostic-archive-api" if url == DIAGNOSTIC_ARCHIVE_URL else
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


def fetch_inputs(work, deadline, token):
    raw_metadata, metadata = {}, {}
    for name, url in API_URLS.items():
        raw, redirect = http_get_once(url, METADATA_LIMIT, deadline, token)
        require(redirect is None, "metadata-redirect-refused")
        metadata[name] = object_json(raw)
        raw_metadata[name] = raw
        write_new(work / (name + ".json"), raw)
    validate_metadata(metadata)
    url, hops = ARCHIVE_URL, 0
    raw, redirect = http_get_once(url, ZIP_PIN["bytes"], deadline, token)
    while redirect is not None:
        hops += 1
        require(hops <= 3, "archive-redirect-count")
        # Each redirected request is a fresh HTTPS connection without any token.
        # Redirect locations are never printed or persisted in the finite report.
        url = redirect
        raw, redirect = http_get_once(url, ZIP_PIN["bytes"], deadline)
    require(identity(raw) == ZIP_PIN, "archive-external-identity")
    write_new(work / "original-public.zip", raw)
    diagnostic, redirect = http_get_once(DIAGNOSTIC_ARCHIVE_URL,
                                        DIAGNOSTIC_ZIP_PIN["bytes"], deadline, token)
    diagnostic_hops = 0
    while redirect is not None:
        diagnostic_hops += 1
        require(diagnostic_hops <= 3, "diagnostic-redirect-count")
        diagnostic, redirect = http_get_once(redirect, DIAGNOSTIC_ZIP_PIN["bytes"], deadline)
    require(identity(diagnostic) == DIAGNOSTIC_ZIP_PIN, "diagnostic-archive-identity")
    write_new(work / "original-diagnostics.zip", diagnostic)
    return raw_metadata, metadata, raw, hops, diagnostic, diagnostic_hops


def validate_metadata(data):
    repository, run, job, artifact, producer = (data[key] for key in
                                                ("repository", "run", "job", "artifact", "producer"))
    require(repository.get("full_name") == REPOSITORY and
            type(repository.get("id")) is int and repository["id"] == REPOSITORY_ID and
            repository.get("private") is False, "public-repository")
    require(type(run.get("id")) is int and run["id"] == SOURCE_RUN and
            run.get("head_sha") == SOURCE_HEAD and run.get("head_branch") == SOURCE_BRANCH and
            run.get("event") == "pull_request" and run.get("status") == "completed" and
            run.get("conclusion") == "failure" and type(run.get("run_attempt")) is int and
            run["run_attempt"] == 1 and run.get("path") == ".github/workflows/icc-kernel-bundle.yml" and
            type(run.get("repository")) is dict and
            run["repository"].get("full_name") == REPOSITORY and
            run["repository"].get("id") == REPOSITORY_ID and
            run["repository"].get("private") is False and
            type(run.get("head_commit")) is dict and
            run["head_commit"].get("id") == SOURCE_HEAD and
            run["head_commit"].get("tree_id") == PRODUCER_TREE, "fixed-producer-run-with-post-upload-failure")
    require(type(job.get("id")) is int and job["id"] == SOURCE_JOB and
            type(job.get("run_id")) is int and job["run_id"] == SOURCE_RUN and
            job.get("head_sha") == SOURCE_HEAD and job.get("name") == "build-kernel-and-modules" and
            job.get("status") == "completed" and job.get("conclusion") == "failure",
            "fixed-producer-job-with-post-upload-failure")
    # This single fixed run qualified and uploaded its public bundle before the
    # separate installed-MSM diagnostic failed. Do not accept arbitrary failed CI.
    expected_steps = (
        (1, "Set up job", "success"),
        (2, "Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262", "success"),
        (3, "Bind historical source objects and create separate run directories", "success"),
        (4, "Ordinary host contracts", "success"),
        (5, "Ordinary host contracts with optimization", "success"),
        (6, "Install normal build dependencies", "success"),
        (7, "Fetch the fixed public source and toolchain archives", "success"),
        (8, "Source-only assembly must pass before any kernel compilation", "success"),
        (9, "Build one new Image with hash-only QCE and the fixed 23 requested modules", "success"),
        (10, "Upload only the qualified public bundle", "success"),
        (11, "Inspect installed MSM closure without expanding the public bundle", "failure"),
        (12, "Retain bounded-scope build diagnostics on success or failure", "success"),
        (24, "Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262", "success"),
        (25, "Complete job", "success"),
    )
    steps = job.get("steps")
    require(type(steps) is list and len(steps) == len(expected_steps), "producer-step-count")
    for item, expected in zip(steps, expected_steps):
        require(type(item) is dict and type(item.get("number")) is int and
                (item["number"], item.get("name"), item.get("conclusion")) == expected and
                item.get("status") == "completed", "producer-exact-step-results")
    require(type(artifact.get("id")) is int and artifact["id"] == ARTIFACT_ID and
            artifact.get("name") == ARTIFACT_NAME and artifact.get("expired") is False and
            type(artifact.get("size_in_bytes")) is int and artifact["size_in_bytes"] == ZIP_PIN["bytes"] and
            artifact.get("digest") == "sha256:" + ZIP_PIN["sha256"], "public-artifact-metadata")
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
    diagnostic = data["diagnostic"]
    require(type(diagnostic.get("id")) is int and
            diagnostic["id"] == DIAGNOSTIC_ARTIFACT_ID and
            diagnostic.get("name") == DIAGNOSTIC_ARTIFACT_NAME and
            diagnostic.get("expired") is False and
            type(diagnostic.get("size_in_bytes")) is int and
            diagnostic["size_in_bytes"] == DIAGNOSTIC_ZIP_PIN["bytes"] and
            diagnostic.get("digest") == "sha256:" + DIAGNOSTIC_ZIP_PIN["sha256"],
            "diagnostic-artifact-metadata")
    association = diagnostic.get("workflow_run")
    require(type(association) is dict and type(association.get("id")) is int and
            association["id"] == SOURCE_RUN and association.get("head_sha") == SOURCE_HEAD and
            association.get("head_branch") == SOURCE_BRANCH and
            association.get("repository_id") == REPOSITORY_ID and
            association.get("head_repository_id") == REPOSITORY_ID, "diagnostic-source-association")


def read_msm_diagnostic(raw, deadline):
    """Read only the externally pinned finite JSON; do not unpack the other entries."""
    require(identity(raw) == DIAGNOSTIC_ZIP_PIN, "diagnostic-before-read")
    deadline_check(deadline)
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        items = archive.infolist()
        require(0 < len(items) <= 1024, "diagnostic-entry-budget")
        names = [item.filename for item in items]
        require(len(names) == len(set(names)) and
                all(item.orig_filename == item.filename and len(item.filename) <= 1024
                    for item in items), "diagnostic-entry-names")
        require(names.count(MSM_DIAGNOSTIC_PATH) == 1, "diagnostic-selected-member")
        item = archive.getinfo(MSM_DIAGNOSTIC_PATH)
        require(not item.is_dir() and not item.flag_bits & 1 and
                stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG) and
                item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) and
                item.file_size == MSM_DIAGNOSTIC_PIN["bytes"], "diagnostic-member-kind")
        with archive.open(item, "r") as stream:
            encoded = stream.read(MSM_DIAGNOSTIC_PIN["bytes"] + 1)
            require(len(encoded) == MSM_DIAGNOSTIC_PIN["bytes"] and stream.read(1) == b"",
                    "diagnostic-member-length")
    require(identity(encoded) == MSM_DIAGNOSTIC_PIN, "diagnostic-member-identity")
    value = object_json(encoded)
    require(value.get("schema") == "tb371fc-msm-installed-diagnostic-v1" and
            value.get("diagnostic_complete") is False and
            value.get("root") == "kernel/drivers/gpu/drm/msm/msm.ko" and
            value.get("native_probe_executed") is False and
            value.get("physical_hardware_tested") is False, "diagnostic-scope")
    require(value.get("error") == {
        "code": "msm.command_failed", "module": "kernel/drivers/gpu/drm/msm/msm.ko",
        "stage": "module_closure", "type": "ContractError"}, "diagnostic-exact-failure")
    require(type(value.get("binding")) is dict and
            value["binding"].get("producer_commit") == PRODUCER_COMMIT and
            value["binding"].get("producer_tree") == PRODUCER_TREE and
            value["binding"].get("module_profile") == PROFILE and
            value["binding"].get("public_module_count") == 23, "diagnostic-producer-binding")
    return {"member": MSM_DIAGNOSTIC_PATH, "identity": identity(encoded),
            "archive_identity": DIAGNOSTIC_ZIP_PIN, "unselected_members_read": False,
            "record": value}


def load_consumer():
    path = REPO / CONSUMER_PATH
    spec = importlib.util.spec_from_file_location("tb371fc_pinned_bwmon23_consumer", path)
    require(spec is not None and spec.loader is not None, "consumer-module-loader")
    consumer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(consumer)
    return consumer


def unpack_bundle(raw, directory, consumer, deadline):
    require(identity(raw) == ZIP_PIN, "archive-before-unpack")
    modules = tuple(consumer.BWMON_MODULES)
    require(len(modules) == len(set(modules)) == 23, "fixed-module-count")
    leaves = {"bundle.json", "Image", "config", "Module.symvers", "modules.builtin",
              "modules.order", "signing-certificate.der"} | {"modules/" + name for name in modules}
    require(len(leaves) == 30, "fixed-leaf-count")
    seen, regular, expanded = set(), set(), 0
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        items = archive.infolist()
        require(30 <= len(items) <= 31, "zip-entry-count")
        for item in items:
            name = item.filename
            require(item.orig_filename == name and name not in seen and name in leaves | {"modules/"} and
                    not item.flag_bits & 1 and
                    item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "zip-entry")
            seen.add(name)
            mode = stat.S_IFMT(item.external_attr >> 16)
            if item.is_dir():
                require(name == "modules/" and mode in (0, stat.S_IFDIR) and
                        item.file_size == 0, "zip-directory")
                continue
            require(name in leaves and mode in (0, stat.S_IFREG) and
                    0 < item.file_size <= (MIB if name == "bundle.json" else MEMBER_LIMIT),
                    "zip-member")
            regular.add(name)
            expanded += item.file_size
            require(expanded <= ARCHIVE_LIMIT, "zip-expanded-budget")
        require(regular == leaves, "zip-exact-leaf-set")
        directory.mkdir(mode=0o700)
        (directory / "modules").mkdir(mode=0o700)
        identities = {}
        for name in sorted(leaves):
            deadline_check(deadline)
            item = archive.getinfo(name)
            with archive.open(item, "r") as stream:
                data = stream.read(item.file_size + 1)
                require(len(data) == item.file_size and stream.read(1) == b"", "zip-member-length")
            write_new(directory / name, data, 0o644)
            identities[name] = identity(data)
    require(identities["Image"] == IMAGE_PIN and identities["modules/qcrypto.ko"] == QCRYPTO_PIN and
            identities["modules/icc-bwmon.ko"] == BWMON_PIN,
            "independent-image-qcrypto-bwmon-identities")
    return identities, {"regular_files": len(regular), "entries": len(items),
                        "expanded_bytes": expanded, "materialized_mode": "0644"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "schema": "tb371fc-bwmon23-artifact-input-review-v1",
        "data_check_completed": False, "input_bytes_verified": False,
        "producer_overall_success": False, "overall_workflow_passed": False,
        "msm_diagnostic_complete": False,
        "kernel_built": False, "modules_built": False, "guest_started": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "native_binding_qualified": False, "native_mmio_observed": False,
        "native_traffic_accounted": False, "native_irq_observed": False,
        "native_icc_request_observed": False,
        "self_tests_executed": False, "physical_or_guest_qualification": False,
        "consumer_cryptographic_reverification": False,
        "consumer_dependency_graph_reverification": False,
        "raw_payload_or_metadata_published": False,
        "started_utc": datetime.now(timezone.utc).isoformat(),
    }
    status, phase, snapshots = 1, "workflow", {}
    try:
        require(os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
                os.environ.get("GITHUB_EVENT_NAME") == "push" and
                os.environ.get("GITHUB_RUN_ATTEMPT") == "1" and
                os.environ.get("GITHUB_REF") == READER_BRANCH and
                re.fullmatch(r"[0-9a-f]{40}", os.environ.get("GITHUB_SHA", "")) and
                re.fullmatch(r"[1-9][0-9]{0,19}", os.environ.get("GITHUB_RUN_ID", "")),
                "normal-data-workflow")
        report["reader"] = {"workflow_commit": os.environ["GITHUB_SHA"],
                            "workflow_run": os.environ["GITHUB_RUN_ID"],
                            "fixed_consumer_origin": CONSUMER_COMMIT}
        require(args.work.is_absolute() and args.output.is_absolute() and
                args.work != args.output and not args.work.exists() and not args.output.exists(),
                "new-private-directories")
        args.work.mkdir(mode=0o700, parents=False)
        token = os.environ.pop("GITHUB_TOKEN", "")
        require(token and "\n" not in token and "\r" not in token, "readonly-token-required")
        deadline = time.monotonic() + 480
        phase = "source"
        for path, wanted in SOURCE_FILES.items():
            before = snapshot(REPO / path, wanted["bytes"])
            require(identity(before[0]) == wanted, "fixed-consumer-source")
            snapshots[path] = before
        own = snapshot(Path(__file__), MIB)
        phase = "download"
        raw_metadata, metadata, raw_zip, hops, raw_diagnostic_zip, diagnostic_hops = (
            fetch_inputs(args.work, deadline, token))
        del token
        phase = "post-upload-diagnostic"
        diagnostic = read_msm_diagnostic(raw_diagnostic_zip, deadline)
        report["post_upload_msm_diagnostic"] = diagnostic
        report["source"] = {"repository": REPOSITORY, "run_id": SOURCE_RUN, "job_id": SOURCE_JOB,
                            "event": "pull_request", "attempt": 1, "conclusion": "failure",
                            "public_build_step": "success", "public_upload_step": "success",
                            "post_upload_msm_step": "failure",
                            "head": SOURCE_HEAD, "actual_producer": PRODUCER_COMMIT,
                            "producer_tree": PRODUCER_TREE, "artifact_id": ARTIFACT_ID,
                            "artifact_name": ARTIFACT_NAME}
        report["download"] = {"original_zip": ZIP_PIN, "redirect_count": hops,
                              "diagnostic_zip": DIAGNOSTIC_ZIP_PIN,
                              "diagnostic_redirect_count": diagnostic_hops,
                              "authenticated_host": "api.github.com",
                              "token_forwarded_to_redirect": False}
        phase = "unpack"
        consumer = load_consumer()
        directory = args.work / "bundle"
        materialized, zip_summary = unpack_bundle(raw_zip, directory, consumer, deadline)
        manifest_raw, _ = snapshot(directory / "bundle.json", MIB)
        manifest = object_json(manifest_raw)
        require(type(manifest.get("producer")) is dict and
                manifest["producer"].get("commit") == PRODUCER_COMMIT and
                manifest["producer"].get("tree") == PRODUCER_TREE and
                manifest.get("module_profile") == PROFILE and
                manifest.get("kernel_release") == RELEASE, "manifest-producer-cohort")
        qcrypto = [row for row in manifest.get("modules", []) if row.get("filename") == "qcrypto.ko"]
        require(len(qcrypto) == 1 and qcrypto[0].get("depends") == [], "actual-qcrypto-depends")
        bwmon = [row for row in manifest.get("modules", []) if row.get("filename") == "icc-bwmon.ko"]
        require(len(bwmon) == 1 and bwmon[0].get("depends") == BWMON_DEPENDS,
                "actual-bwmon-depends")
        manifest_id = identity(manifest_raw)
        require(materialized["bundle.json"] == manifest_id, "manifest-materialization")
        report["archive"] = zip_summary
        report["manifest_trust"] = {
            "identity": manifest_id, "origin": "member_of_verified_original_zip",
            "external_trust_anchor": ZIP_PIN, "second_independent_manifest_source": False}
        phase = "consumer"
        summary, bundle_raw = consumer.read_cpufreq_bundle(
            directory, manifest_id["sha256"], bwmon_inputs=True)
        consumer.verify_cpufreq_bundle_retained(directory, bundle_raw)
        require(summary["producer_commit"] == PRODUCER_COMMIT and
                summary["producer_tree"] == PRODUCER_TREE and
                summary["new_signed_module_count"] == 23 and
                summary["consumer_cryptographic_reverification"] is False and
                summary["consumer_dependency_graph_reverification"] is False and
                summary["physical_or_guest_qualification"] is False, "consumer-scope")
        phase = "retention"
        for path, before in snapshots.items():
            require(snapshot(REPO / path, SOURCE_FILES[path]["bytes"]) == before,
                    "retained-consumer-source")
        require(snapshot(Path(__file__), MIB) == own, "retained-reader-source")
        for name, raw in raw_metadata.items():
            require(snapshot(args.work / (name + ".json"), METADATA_LIMIT)[0] == raw,
                    "retained-metadata")
        require(snapshot(args.work / "original-public.zip", ZIP_PIN["bytes"])[0] == raw_zip,
                "retained-archive")
        consumer.verify_cpufreq_bundle_retained(directory, bundle_raw)
        require(snapshot(args.work / "original-diagnostics.zip", DIAGNOSTIC_ZIP_PIN["bytes"])[0] ==
                raw_diagnostic_zip, "retained-diagnostic-archive")
        deadline_check(deadline)
        report.update(
            input_bytes_verified=True, retained_input_bytes_verified=True,
            consumer_bundle=summary, independent_Image=IMAGE_PIN,
            independent_qcrypto=QCRYPTO_PIN, qcrypto_depends_observed=[],
            independent_bwmon=BWMON_PIN, bwmon_depends_observed=BWMON_DEPENDS,
            consumer_sources={path: identity(raw) for path, (raw, _) in snapshots.items()},
            metadata_identities={name: identity(raw) for name, raw in raw_metadata.items()},
            reader_source=identity(own[0]), data_check_completed=True)
        status = 0
    except Exception as error:
        report["data_check_completed"] = False
        report["input_bytes_verified"] = False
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
                  "input_bytes_verified": False, "raw_payload_or_metadata_published": False,
                  "error": {"label": "finite-report-budget"}, "unemitted_report": identity(raw)}
        raw = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("ascii")
        status = 1
    args.output.mkdir(mode=0o700, parents=False, exist_ok=False)
    write_new(args.output / "review.json", raw, 0o644)
    print(raw.decode("utf-8"), end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
