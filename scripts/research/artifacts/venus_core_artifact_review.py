#!/usr/bin/env python3
"""Review one fixed public Venus-core bundle with the pinned input-only CLI.

Only the complete externally pinned ZIP authenticates its member manifest. The
manifest identity is computed after ZIP verification, not treated as a second
independent attestation. The pinned consumer first admits its bounded declared
inventory, then its real check-venus-core-bundle CLI checks public payload bytes.
Installed-tree, source-operation, CMS, modinfo and depmod work is not replayed.
No guest, module, firmware, PAS9, HFI, debugfs endpoint or hardware is executed.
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
import subprocess
import sys
import time
from urllib.parse import urljoin, urlsplit
import zipfile

REPOSITORY = "cyjin-yl/TB371FC-6.12"
REPOSITORY_ID = 1467954892
SOURCE_RUN = 49031390643
SOURCE_JOB = 150815981682
SOURCE_HEAD = "6e56f9e87acccaa7f07099057d2e5e917fbcfb28"
SOURCE_HEAD_TREE = "c4b7668ff2a3268092c9337701887d3090885b1e"
SOURCE_BASE = "69c07eb4ea2e197026de0e45d221dc0bdfc936f7"
SOURCE_BRANCH = "codex/l3-global-sync-venus-bundle-20261212-847964cc"
PRODUCER_COMMIT = "e97922bcabc7478edc4e31586da43faf3c7a7152"
PRODUCER_TREE = "c4b7668ff2a3268092c9337701887d3090885b1e"
PRODUCER_HELPER_PATH = "scripts/research/build/icc_kernel_bundle.py"
PRODUCER_HELPER_PIN = {"bytes": 146426,
    "sha256": "ea896d251f78f63d15c5d0b9bec797e2d27ebb03cd1fe419bfb5bc58263d091f"}
# The fixed V2 consumer passed its ordinary source CI.
# Source qualification does not establish this public bundle's input verdict.
CONSUMER_COMMIT = "43b449e43433ccdbd7dc69241b78a33ebf0d388c"
CONSUMER_TREE = "1da2d32e0161b7a1d855ed1dd01af63c2d0b79cc"
READER_BRANCH = "refs/heads/codex/venus-v2-global-sync-artifact-review-20261212-847964cc"
ARTIFACT_ID = 16642506883
ARTIFACT_NAME = "tb371fc-icc-kernel-49031390643-1"
ZIP_PIN = {"bytes": 15958653,
           "sha256": "569b964cf520e5dcaab6fae12852bf6a26712616341cc5eb6d9ef0b612c7b2ea"}
IMAGE_PIN = {"bytes": 38373384,
             "sha256": "611ec8ab398ea8643174c863c983b3be914bb33128c320a4da5f5ea45c5b5f70"}
CONFIG_PIN = {"bytes": 297210,
              "sha256": "f183bc48637d4263b74f0fe05abd6ba757f4f120b02e4d5552442f03f1a23bc3"}
QCRYPTO_PIN = {"bytes": 24729,
               "sha256": "67996e5614155f0a22c68fceebe0677d0b9da793c3a1cfab631f9cf055139750"}
BWMON_PIN = {"bytes": 21217,
             "sha256": "bcc657e33180c20629896d38429fd94f82fa8c5b26f88a9261945b6eb6eb2498"}
MSM_PIN = {"bytes": 1560953,
           "sha256": "3091f6adf519c5042d37488f32c02edcd34241bb444201ab402a44edebea2dbd"}
VENUS_CORE_PIN = {"bytes": 164145,
                  "sha256": "81f79256625ed00ce030bde57247d4d821c1ca10c73f89f35e4e49c132069cf3"}
MODULE_COUNT = 32
RELEASE = "6.12.114-tb371fc-icc1"
PROFILE = "usb-qce-hash-bwmon-msm-venus-core-v1"
DIAGNOSTIC_PROFILE = "icc-l3-floor-memory-snapshot-v1"
VENUS_ROOT = "kernel/drivers/media/platform/qcom/venus/venus-core.ko"
TARGET_INVENTORY_SHA256 = "23ab1b8932f9878d336ee29384c67d05aba0767f9284c0ad4fcddd6bcf59fff7"
# These canonical identities bind already-read producer declarations. They are
# not independently read manifest or installed-tree bytes.
VENUS_DECLARATION_CANONICAL_PIN = {"bytes": 29192,
    "sha256": "3995b72eae26dd48c50f5ca3a72c78fb5a51e4374a9882a058776ee3531b3810"}
QUALIFIED_SUMMARY_PROJECTION_PIN = {"bytes": 40796,
    "sha256": "e3909d8839f731bf26b90b9c76c8ad8120ff5df86fd7e0e1b3193c8c0d5b3969"}
PINS_READY = True

EXPECTED_STEPS = (
    (1, "Set up job", "success"),
    (2, "Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262", "success"),
    (3, "Bind historical source objects and create separate run directories", "success"),
    (4, "Ordinary host contracts", "success"),
    (5, "Ordinary host contracts with optimization", "success"),
    (6, "Install normal build dependencies", "success"),
    (7, "Fetch the fixed public source and toolchain archives", "success"),
    (8, "Source-only assembly must pass before any kernel compilation", "success"),
    (9, "Build one new Image with MSM28 and the installed Venus-core closure", "success"),
    (10, "Upload only the qualified public bundle", "success"),
    (11, "Inspect installed MSM closure without expanding the public bundle", "success"),
    (12, "Retain bounded-scope build diagnostics on success or failure", "success"),
    (24, "Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262", "success"),
    (25, "Complete job", "success"),
)
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CONSUMER_PATH = "scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py"
CONSUMER_TEST_PATH = "scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_venus_core_bundle.py"
CONSUMER_README_PATH = "scripts/research/system-kernel/research7-rpmh-clock/README-cpufreq-venus-core-bundle.md"
TSV_PATH = "docs/research/2026-12-09/evidence/round17-modules.tsv"
SOURCE_FILES = {
    CONSUMER_PATH: {"bytes": 562249,
        "sha256": "4c6ac3f6cc71d587f9e66022244b1207d44f32e90e13560c64c67d2bcbd3d76b"},
    CONSUMER_TEST_PATH: {"bytes": 34252,
        "sha256": "7d70988485eed16ab0415f786c5c5c89db57f70b7f12baea7651976f8e75d7bc"},
    CONSUMER_README_PATH: {"bytes": 8711,
        "sha256": "dc20625a32b6f49695d71c5b0b24c126f65877f1d7fab61ff0f25badc4c4c9aa"},
    TSV_PATH: {"bytes": 1417,
        "sha256": "1f0fc946ea73b01561607a1efdf9adf324f1c28594585797e1ec3c2c092f6c96"},
}
MIB = 1024 * 1024
METADATA_LIMIT = 2 * MIB
MEMBER_LIMIT = 128 * MIB
ARCHIVE_LIMIT = 256 * MIB
REPORT_LIMIT = 128 * 1024
VENUS_SCOPE_FALSE = (
    "module_load_executed", "native_probe_qualified", "firmware_loading_qualified",
    "pas9_qualified", "hfi_initialization_qualified", "video_session_qualified",
    "physical_or_guest_qualification",
)
MEMORY_SCOPE_FALSE = (
    "consumer_producer_source_bytes_read", "consumer_debugfs_source_bytes_read",
    "consumer_private_baseline_read", "consumer_preflight_receipt_read",
    "consumer_operation_receipts_reverified", "consumer_kernel_source_reverified",
    "runtime_cmdline_checked", "debugfs_mount_checked", "snapshot_capture_observed",
    "consumer_extraction_qualified", "native_l3_diagnostic_observed",
    "live_seq0_window_associated", "synchronous_console_cause_proven",
    "physical_or_guest_qualification",
)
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


def snapshot(path, maximum, *, empty=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and
                (0 if empty else 1) <= before.st_size <= maximum, "snapshot-bound")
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
    require_fixed_pins()
    deadline_check(deadline)
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname and
            parsed.username is None and parsed.password is None and
            parsed.port in (None, 443) and not parsed.fragment and
            len(url) <= 16384 and all(ord(char) >= 32 for char in url),
            "https-download-url")
    # The fixed /zip URL is an API redirect endpoint, not the binary body.
    headers = {"User-Agent": "tb371fc-venus-core-input-review",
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


def fetch_inputs(work, deadline, token):
    require_fixed_pins()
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
    return raw_metadata, metadata, raw, hops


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
            run["run_attempt"] == 1 and run.get("path") == ".github/workflows/icc-kernel-bundle.yml" and
            type(run.get("repository")) is dict and
            run["repository"].get("full_name") == REPOSITORY and
            run["repository"].get("id") == REPOSITORY_ID and
            run["repository"].get("private") is False and
            type(run.get("head_commit")) is dict and
            run["head_commit"].get("id") == SOURCE_HEAD and
            run["head_commit"].get("tree_id") == SOURCE_HEAD_TREE, "fixed-successful-producer-run")
    require(type(job.get("id")) is int and job["id"] == SOURCE_JOB and
            type(job.get("run_id")) is int and job["run_id"] == SOURCE_RUN and
            job.get("head_sha") == SOURCE_HEAD and job.get("name") == "build-kernel-and-modules" and
            job.get("status") == "completed" and job.get("conclusion") == "success",
            "fixed-successful-producer-job")
    # Bind all steps of this one successful producer. The separate installed-MSM
    # diagnostic must also have succeeded, but its artifact is not downloaded.
    expected_steps = EXPECTED_STEPS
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


def canonical_json(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def require_fixed_pins():
    """Refuse every network path unless the one complete cohort is fixed."""
    require(PINS_READY is True, "fixed-producer-pins-not-ready")
    require(all(type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value)
                for value in (SOURCE_HEAD, SOURCE_HEAD_TREE, SOURCE_BASE,
                              PRODUCER_COMMIT, PRODUCER_TREE, CONSUMER_COMMIT, CONSUMER_TREE)),
            "fixed-source-pins")
    require(all(type(value) is int and value > 0
                for value in (REPOSITORY_ID, SOURCE_RUN, SOURCE_JOB, ARTIFACT_ID)) and
            type(MODULE_COUNT) is int and 28 < MODULE_COUNT <= 64 and
            type(SOURCE_BRANCH) is str and SOURCE_BRANCH and
            type(ARTIFACT_NAME) is str and ARTIFACT_NAME,
            "fixed-cohort-pins")
    for value in (ZIP_PIN, IMAGE_PIN, CONFIG_PIN, QCRYPTO_PIN, BWMON_PIN, MSM_PIN,
                  VENUS_CORE_PIN, PRODUCER_HELPER_PIN, VENUS_DECLARATION_CANONICAL_PIN,
                  QUALIFIED_SUMMARY_PROJECTION_PIN, *SOURCE_FILES.values()):
        require(type(value) is dict and set(value) == {"bytes", "sha256"} and
                type(value["bytes"]) is int and 0 < value["bytes"] <= ARCHIVE_LIMIT and
                type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]),
                "fixed-byte-pins")
    require(type(TARGET_INVENTORY_SHA256) is str and
            re.fullmatch(r"[0-9a-f]{64}", TARGET_INVENTORY_SHA256) and
            type(EXPECTED_STEPS) is tuple and len(EXPECTED_STEPS) == 14 and
            all(type(row) is tuple and len(row) == 3 and type(row[0]) is int and
                type(row[1]) is str and row[2] == "success" for row in EXPECTED_STEPS),
            "fixed-success-metadata-pins")


def load_consumer(source_root, verified_source):
    """Admit declarations using the exact bytes already authenticated as source."""
    require(identity(verified_source) == SOURCE_FILES[CONSUMER_PATH], "consumer-loader-source")
    path = source_root / CONSUMER_PATH
    spec = importlib.util.spec_from_file_location("tb371fc_pinned_venus_input_consumer", path)
    require(spec is not None and spec.loader is not None, "consumer-module-loader")
    consumer = importlib.util.module_from_spec(spec)
    exec(compile(verified_source, str(path), "exec"), consumer.__dict__)
    return consumer


def manifest_cohort(manifest):
    require(type(manifest.get("producer")) is dict and
            manifest["producer"].get("commit") == PRODUCER_COMMIT and
            manifest["producer"].get("tree") == PRODUCER_TREE and
            manifest.get("module_profile") == PROFILE and
            manifest.get("kernel_release") == RELEASE and
            manifest.get("diagnostic_profile") == DIAGNOSTIC_PROFILE and
            manifest.get("source_only_inventory_sha256") == TARGET_INVENTORY_SHA256,
            "manifest-producer-cohort")
    require(type(manifest["producer"].get("files")) is dict and
            manifest["producer"]["files"].get(PRODUCER_HELPER_PATH) ==
            dict(PRODUCER_HELPER_PIN, mode="0644"), "manifest-producer-helper")
    venus = manifest.get("venus_core_inputs")
    require(type(venus) is dict and identity(canonical_json(venus)) == VENUS_DECLARATION_CANONICAL_PIN,
            "producer-venus-declaration-identity")
    # Match the complete known producer summary projection. The local output
    # path and literal guest_executed=False are not fields in bundle.json.
    fields = ("qualified_bundle", "module_profile", "ufs_phy_builtin", "qce_hash_inputs",
              "bwmon_inputs", "msm_inputs", "venus_core_inputs",
              "diagnostic_profile", "l3_memory_snapshot")
    projection = {key: manifest[key] for key in fields}
    projection["Image"] = manifest["public_files"]["Image"]
    projection["signed_modules"] = len(manifest["modules"])
    require(identity(canonical_json(projection)) == QUALIFIED_SUMMARY_PROJECTION_PIN,
            "producer-qualified-summary-projection")


def unpack_bundle(raw, directory, consumer, deadline):
    require(identity(raw) == ZIP_PIN, "archive-before-unpack")
    common = {"Image", "config", "Module.symvers", "modules.builtin",
              "modules.order", "signing-certificate.der"}
    seen, regular, expanded = set(), set(), 0
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        items = archive.infolist()
        # General Venus admission remains bounded by 29..64 modules. The fixed
        # count and complete exact set are checked from its admitted manifest.
        require(36 <= len(items) <= 72, "zip-entry-count")
        for item in items:
            name = item.filename
            allowed = name in common | {"bundle.json", "modules/"} or (
                len(name) <= 256 and re.fullmatch(r"modules/[A-Za-z0-9_+-]+\.ko", name))
            require(item.orig_filename == name and name not in seen and allowed and
                    not item.flag_bits & 1 and
                    item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "zip-entry")
            seen.add(name)
            mode = stat.S_IFMT(item.external_attr >> 16)
            if item.is_dir():
                require(name == "modules/" and mode in (0, stat.S_IFDIR) and
                        item.file_size == 0, "zip-directory")
                continue
            require(name != "modules/" and mode in (0, stat.S_IFREG) and
                    0 < item.file_size <= (MIB if name == "bundle.json" else MEMBER_LIMIT),
                    "zip-member")
            regular.add(name)
            expanded += item.file_size
            require(expanded <= ARCHIVE_LIMIT, "zip-expanded-budget")
        require("bundle.json" in regular, "zip-manifest-missing")

        def read_member(name):
            deadline_check(deadline)
            item = archive.getinfo(name)
            with archive.open(item, "r") as stream:
                data = stream.read(item.file_size + 1)
                require(len(data) == item.file_size and stream.read(1) == b"", "zip-member-length")
            return data

        manifest_raw = read_member("bundle.json")
        manifest = object_json(manifest_raw)
        # This entry validates declarations only. The actual CLI below is the
        # byte/ABI/config/IKCONFIG check; admitting names is not that verdict.
        files = consumer.cpufreq_bundle_record(
            manifest, venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)
        require(len(manifest["modules"]) == MODULE_COUNT and len(files) == MODULE_COUNT + 6,
                "fixed-dynamic-module-count")
        leaves = set(files) | {"bundle.json"}
        require(regular == leaves and len(regular) == MODULE_COUNT + 7, "zip-exact-leaf-set")
        manifest_cohort(manifest)
        directory.mkdir(mode=0o700)
        (directory / "modules").mkdir(mode=0o700)
        payloads, identities = {}, {}
        for name in sorted(leaves):
            data = manifest_raw if name == "bundle.json" else read_member(name)
            if name != "bundle.json":
                require(identity(data) == {key: files[name][key] for key in ("bytes", "sha256")},
                        "zip-public-file-identity")
            write_new(directory / name, data, 0o644)
            payloads[name] = data
            identities[name] = identity(data)
    independent = {
        "Image": IMAGE_PIN, "config": CONFIG_PIN, "modules/qcrypto.ko": QCRYPTO_PIN,
        "modules/icc-bwmon.ko": BWMON_PIN, "modules/msm.ko": MSM_PIN,
        "modules/venus-core.ko": VENUS_CORE_PIN,
    }
    require(all(identities[name] == pin for name, pin in independent.items()),
            "independent-image-config-and-module-identities")
    return (manifest, payloads, identities,
            {"regular_files": len(regular), "entries": len(items), "expanded_bytes": expanded,
             "selected_modules": MODULE_COUNT, "materialized_mode": "0644"})


def run_consumer_cli(source_root, directory, manifest_id, work, deadline, report):
    """Run the fixed source checker, never an artifact program or module."""
    deadline_check(deadline)
    command = [sys.executable, "-B", str(source_root / CONSUMER_PATH), "check-venus-core-bundle",
               "--l3-icc-memory-snapshot-inputs", "--icc-kernel-bundle", str(directory),
               "--icc-bundle-sha256", manifest_id["sha256"]]
    execution = {"argv": command, "exit_code": None, "artifact_code_executed": False,
                 "launch_attempted": False}
    report["consumer_cli"] = execution
    stdout_path, stderr_path = work / "consumer.stdout", work / "consumer.stderr"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    # Finite output is captured in owned files, not unbounded subprocess pipes.
    # The authenticated CLI itself has a 128 KiB output gate.
    with os.fdopen(os.open(stdout_path, flags, 0o600), "wb") as stdout, \
            os.fdopen(os.open(stderr_path, flags, 0o600), "wb") as stderr:
        execution["launch_attempted"] = True
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                    cwd=source_root, check=False, timeout=min(120, max(
                                        1, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            # run() reached a started child, but provides no CompletedProcess
            # exit status here. Preserve that distinction without guessing one.
            report["consumer_cli_executed"] = True
            execution["timed_out"] = True
            raise
        report["consumer_cli_executed"] = True
        execution["exit_code"] = result.returncode
        del execution["launch_attempted"]
        stdout.flush()
        stderr.flush()
        os.fsync(stdout.fileno())
        os.fsync(stderr.fileno())
    captures = {}
    for name, path, limit in (("stdout", stdout_path, REPORT_LIMIT),
                              ("stderr", stderr_path, 64 * 1024)):
        captured = snapshot(path, limit, empty=True)
        captures["consumer." + name] = captured
        execution[name] = identity(captured[0])
    require(result.returncode == 0, "consumer-cli-exit")
    require(captures["consumer.stderr"][0] == b"", "consumer-cli-stderr")
    raw = captures["consumer.stdout"][0]
    checked = object_json(raw)
    require(raw == canonical_json(checked), "consumer-cli-single-canonical-report")
    return checked, execution, captures


def check_cli_result(checked, manifest, manifest_id):
    required = {"schema", "input_bytes_verified", "retained_input_bytes_verified", "bundle",
                "guest_started", "modules_loaded", "consumer_modinfo_or_depmod_executed",
                "consumer_cryptographic_reverification"} | set(VENUS_SCOPE_FALSE)
    require(set(checked) == required and
            checked.get("schema") == "tb371fc-venus-core-bundle-input-check-v1" and
            checked.get("input_bytes_verified") is True and
            checked.get("retained_input_bytes_verified") is True and
            all(checked.get(key) is False for key in (
                "guest_started", "modules_loaded", "consumer_modinfo_or_depmod_executed",
                "consumer_cryptographic_reverification", *VENUS_SCOPE_FALSE)),
            "consumer-cli-report-scope")
    summary = checked.get("bundle")
    require(type(summary) is dict and summary.get("producer_commit") == PRODUCER_COMMIT and
            summary.get("producer_tree") == PRODUCER_TREE and summary.get("manifest") == manifest_id and
            type(summary.get("new_signed_module_count")) is int and
            summary["new_signed_module_count"] == MODULE_COUNT and summary.get("module_profile") == PROFILE and
            canonical_json(summary.get("public_files")) == canonical_json(manifest["public_files"]) and
            len(summary["public_files"]) == MODULE_COUNT + 6 and
            summary.get("consumer_msm_declared_dependency_graph_checked") is True and
            summary.get("consumer_cryptographic_reverification") is False and
            summary.get("consumer_dependency_graph_reverification") is False and
            summary.get("physical_or_guest_qualification") is False,
            "consumer-bundle-scope")
    require(not ({"l3_icc_diagnostic_inputs", "msm_module_plan", "usb_module_plan"} & set(summary)),
            "legacy-input-or-native-plan-refused")
    diagnostic = summary.get("l3_icc_memory_snapshot_inputs")
    require(type(diagnostic) is dict and
            diagnostic.get("schema") == "tb371fc-l3-icc-memory-snapshot-inputs-v1" and
            diagnostic.get("diagnostic_profile") == DIAGNOSTIC_PROFILE and
            diagnostic.get("producer_source_only_inventory_sha256") == TARGET_INVENTORY_SHA256 and
            diagnostic.get("consumer_effective_config_reverified") is True and
            diagnostic.get("consumer_image_ikconfig_reverified") is True and
            all(diagnostic.get(key) is False for key in MEMORY_SCOPE_FALSE),
            "memory-input-effective-config-and-declaration-scope")
    venus = summary.get("venus_core_inputs")
    require(type(venus) is dict and venus.get("schema") == "tb371fc-venus-core-bundle-inputs-v1" and
            venus.get("requested_root") == VENUS_ROOT and
            type(venus.get("requested_module_count")) is int and venus["requested_module_count"] == MODULE_COUNT and
            venus.get("consumer_config_builtin_reverified") is True and
            venus.get("consumer_declared_graph_consistency_checked") is True and
            all(venus.get(key) is False for key in (
                "consumer_private_baseline_read", "consumer_kernel_source_reverified",
                "consumer_installed_tree_retention_reperformed", "consumer_cryptographic_reverification",
                "consumer_modinfo_or_depmod_executed", "external_firmware_input_added", *VENUS_SCOPE_FALSE)),
            "venus-public-input-and-declaration-scope")
    plan = summary.get("venus_core_declared_module_plan")
    require(type(plan) is dict and plan.get("schema") == "tb371fc-venus-core-declared-module-plan-v1" and
            plan.get("module_profile") == PROFILE and plan.get("manifest_sha256") == manifest_id["sha256"] and
            plan.get("requested_root") == VENUS_ROOT and type(plan.get("selected_module_count")) is int and
            plan["selected_module_count"] == MODULE_COUNT and
            plan.get("load_order") == [Path(path).name for path in
                                      manifest["venus_core_inputs"]["selection"]["load_order"]] and
            all(plan.get(key) is False for key in (
                "consumer_modinfo_or_depmod_executed", "modules_loaded",
                "native_probe_qualified", "physical_or_guest_qualification")),
            "venus-declared-plan-scope")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer-source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "schema": "tb371fc-venus-core-artifact-input-review-v1",
        "module_profile": PROFILE, "diagnostic_profile": DIAGNOSTIC_PROFILE,
        "pins_ready": PINS_READY is True,
        "data_check_completed": False, "input_bytes_verified": False,
        "retained_input_bytes_verified": False, "producer_overall_success": None,
        "declared_dependency_graph_checked": False,
        "consumer_cli_executed": False, "installed_msm_diagnostic_read": False,
        "consumer_source_operations_replayed": False, "consumer_producer_source_bytes_read": False,
        "consumer_debugfs_source_bytes_read": False, "consumer_private_baseline_read": False,
        "consumer_preflight_receipt_read": False, "consumer_operation_receipts_reverified": False,
        "consumer_kernel_source_reverified": False, "consumer_installed_tree_retention_reperformed": False,
        "consumer_cryptographic_reverification": False, "consumer_modinfo_or_depmod_executed": False,
        "consumer_dependency_graph_reverification": False,
        "runtime_cmdline_checked": False, "debugfs_mount_checked": False,
        "snapshot_capture_observed": False, "consumer_extraction_qualified": False,
        "kernel_floor_observer_executed": False, "live_seq0_window_associated": False,
        "synchronous_console_cause_proven": False, "strict_l3_qualified": False,
        "kernel_built": False, "modules_built": False, "modules_loaded": False,
        "guest_started": False, "native_binding_qualified": False,
        "native_pm_qualified": False, "native_display_qualified": False, "native_gpu_qualified": False,
        "native_requests_executed": False, "native_mmio_observed": False,
        "native_traffic_accounted": False, "native_irq_observed": False,
        "native_icc_request_observed": False, "self_tests_executed": False,
        "raw_payload_or_metadata_published": False,
        **{key: False for key in VENUS_SCOPE_FALSE},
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
                            "fixed_consumer_origin": CONSUMER_COMMIT,
                            "fixed_consumer_tree": CONSUMER_TREE}
        phase = "fixed-pins"
        require_fixed_pins()
        require(args.work.is_absolute() and args.output.is_absolute() and
                args.work != args.output and not args.work.exists() and not args.output.exists(),
                "new-private-directories")
        args.work.mkdir(mode=0o700, parents=False)
        token = os.environ.pop("GITHUB_TOKEN", "")
        require(token and "\n" not in token and "\r" not in token, "readonly-token-required")
        deadline = time.monotonic() + 480
        phase = "source"
        source_root = args.consumer_source
        require(source_root.is_absolute() and source_root.is_dir() and
                not source_root.is_symlink() and source_root != REPO,
                "separate-fixed-consumer-checkout")
        for path, wanted in SOURCE_FILES.items():
            before = snapshot(source_root / path, wanted["bytes"])
            require(identity(before[0]) == wanted, "fixed-consumer-source")
            snapshots[path] = before
        own = snapshot(Path(__file__), MIB)
        phase = "download"
        raw_metadata, metadata, raw_zip, hops = fetch_inputs(args.work, deadline, token)
        del token
        report["producer_overall_success"] = True
        report["source"] = {"repository": REPOSITORY, "run_id": SOURCE_RUN, "job_id": SOURCE_JOB,
                            "event": "pull_request", "attempt": 1, "conclusion": "success",
                            "public_build_step": "success", "public_upload_step": "success",
                            "post_upload_msm_step": "success", "head": SOURCE_HEAD,
                            "head_tree": SOURCE_HEAD_TREE, "actual_producer": PRODUCER_COMMIT,
                            "producer_tree": PRODUCER_TREE, "artifact_id": ARTIFACT_ID,
                            "artifact_name": ARTIFACT_NAME}
        report["download"] = {"original_zip": ZIP_PIN, "redirect_count": hops,
                              "authenticated_host": "api.github.com",
                              "token_forwarded_to_redirect": False}
        phase = "unpack"
        consumer = load_consumer(source_root, snapshots[CONSUMER_PATH][0])
        directory = args.work / "bundle"
        manifest, payloads, materialized, zip_summary = unpack_bundle(raw_zip, directory, consumer, deadline)
        manifest_id = identity(payloads["bundle.json"])
        require(materialized["bundle.json"] == manifest_id, "manifest-materialization")
        report["archive"] = zip_summary
        report["manifest_trust"] = {
            "identity": manifest_id, "manifest_identity_preknown": False,
            "pin_source": "same authenticated fixed ZIP",
            "origin": "member_of_verified_original_zip", "external_trust_anchor": ZIP_PIN,
            "second_independent_manifest_source": False}
        report["producer_declaration_bindings"] = {
            "venus_core_inputs": VENUS_DECLARATION_CANONICAL_PIN,
            "qualified_summary_projection": QUALIFIED_SUMMARY_PROJECTION_PIN,
            "representation": "ensure_ascii sort_keys compact JSON followed by one LF",
            "projection_omits": ["bundle local path", "guest_executed literal absent from manifest"],
            "origin": "already-read producer main summary; declarations, not separate manifest bytes"}
        phase = "consumer-cli"
        # Check the source again immediately before its real subprocess entry.
        for path, before in snapshots.items():
            require(snapshot(source_root / path, SOURCE_FILES[path]["bytes"]) == before,
                    "consumer-source-before-cli")
        checked, _execution, captures = run_consumer_cli(
            source_root, directory, manifest_id, args.work, deadline, report)
        check_cli_result(checked, manifest, manifest_id)
        phase = "retention"
        for path, before in snapshots.items():
            require(snapshot(source_root / path, SOURCE_FILES[path]["bytes"]) == before,
                    "retained-consumer-source")
        require(snapshot(Path(__file__), MIB) == own, "retained-reader-source")
        for name, raw in raw_metadata.items():
            require(snapshot(args.work / (name + ".json"), METADATA_LIMIT)[0] == raw,
                    "retained-metadata")
        require(snapshot(args.work / "original-public.zip", ZIP_PIN["bytes"])[0] == raw_zip,
                "retained-archive")
        for name, before in captures.items():
            limit = REPORT_LIMIT if name == "consumer.stdout" else 64 * 1024
            require(snapshot(args.work / name, limit, empty=True) == before, "retained-consumer-output")
        # This remains byte/mode/inventory equality across opens. It does not
        # attest the producer's installed inodes, tool output or private tree.
        consumer.verify_cpufreq_bundle_retained(directory, payloads)
        deadline_check(deadline)
        report.update(
            input_bytes_verified=True, retained_input_bytes_verified=True,
            consumer_input_check=checked, independent_Image=IMAGE_PIN, independent_config=CONFIG_PIN,
            independent_qcrypto=QCRYPTO_PIN, independent_bwmon=BWMON_PIN,
            independent_msm=MSM_PIN, independent_venus_core=VENUS_CORE_PIN,
            declared_dependency_graph_checked=True,
            producer_helper_declaration={"path": PRODUCER_HELPER_PATH,
                "identity": PRODUCER_HELPER_PIN, "source_bytes_read_by_reader": False},
            consumer_sources={path: identity(raw) for path, (raw, _) in snapshots.items()},
            metadata_identities={name: identity(raw) for name, raw in raw_metadata.items()},
            reader_source=identity(own[0]), data_check_completed=True)
        status = 0
    except Exception as error:
        report["data_check_completed"] = False
        report["input_bytes_verified"] = False
        report["retained_input_bytes_verified"] = False
        report["error"] = {"phase": phase, "type": type(error).__name__}
        message = str(error)
        if type(error) is ValueError and re.fullmatch(r"[a-z0-9-]{1,96}", message):
            report["error"]["label"] = message
        else:
            report["error"]["message_identity"] = identity(message.encode("utf-8", errors="replace"))
    report["completed_utc"] = datetime.now(timezone.utc).isoformat()
    raw = canonical_json(report)
    if len(raw) > REPORT_LIMIT:
        # Explicit failure, never silently truncate a success report.
        report = {"schema": report["schema"], "data_check_completed": False,
                  "input_bytes_verified": False, "retained_input_bytes_verified": False,
                  "raw_payload_or_metadata_published": False,
                  **{key: False for key in VENUS_SCOPE_FALSE},
                  "error": {"label": "finite-report-budget"}, "unemitted_report": identity(raw)}
        raw = canonical_json(report)
        status = 1
    args.output.mkdir(mode=0o700, parents=False, exist_ok=False)
    write_new(args.output / "review.json", raw, 0o644)
    print(raw.decode("ascii"), end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
