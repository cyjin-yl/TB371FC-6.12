#!/usr/bin/env python3
"""Check the fixed memory-snapshot MSM28 artifact with the explicit L3 input consumer.

The externally fixed ZIP is the trust anchor. Its manifest digest is derived
after archive verification, not claimed as a second independent source. No
kernel, module, guest or hardware is executed. Only finite JSON is published.
The fixed successful producer and all 28 declared module dependencies are checked;
the MSM-root load plan is derived from this manifest, never a historical list.
The separate installed-MSM diagnostics archive is not read by this data check.
The memory profile and source inventory are fixed to the successful producer;
its manifest preflight identity remains a declaration, not a replayed receipt.
The separately pinned consumer checks the effective public config and Image
IKCONFIG. No debugfs endpoint, extractor, snapshot, or live CPU window is read.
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
SOURCE_RUN = 48975126517
SOURCE_JOB = 150634726560
SOURCE_HEAD = "337fd256fa9120add2280273f820f6979455769b"
SOURCE_BASE = "69fa0bae3fe1440a32c9e9bf9f7811e836de5517"
SOURCE_BRANCH = "codex/l3-icc-memory-snapshot-20261212-847964cc"
PRODUCER_COMMIT = "08eba2752e1796175a43505d6cd0fbb523856f11"
PRODUCER_TREE = "8fda694fd246eca3d4bc139f513f2b2b67dce16c"
PRODUCER_HELPER_PATH = "scripts/research/build/icc_kernel_bundle.py"
PRODUCER_HELPER_PIN = {"bytes": 118640,
    "sha256": "65daa9da6b14b3d360a5e99a7b1df3d3eeb280dcf92d20f7c7c8d176ceb48179"}
CONSUMER_COMMIT = "dd45c4b298212575b02ff32850c40eb6fdac307b"
READER_BRANCH = "refs/heads/codex/icc-provider-config-review-20261212-847964cc"
ARTIFACT_ID = 16618297557
ARTIFACT_NAME = "tb371fc-icc-kernel-48975126517-1"
ZIP_PIN = {"bytes": 15847951,
           "sha256": "50dd480b73ecf4d161e740dd9fe901e5f9d7d9fc09d1e8cb6f16d8087e02f349"}
IMAGE_PIN = {"bytes": 38373384,
             "sha256": "163809e452286e04d4a920894f652aa95860536fc99df7471ef652ab36623257"}
CONFIG_PIN = {"bytes": 297210,
              "sha256": "f183bc48637d4263b74f0fe05abd6ba757f4f120b02e4d5552442f03f1a23bc3"}
QCRYPTO_PIN = {"bytes": 24729,
               "sha256": "ed0e181ca63f42bdb4455a32f87fadbbbab666a36fc20532ab8ccb441e4ab4df"}
BWMON_PIN = {"bytes": 21217,
             "sha256": "4e53e3359c11b5d7a0376edefe2a25a5fafdb2ac644dddcf99ab874c80075930"}
MSM_PIN = {"bytes": 1560953,
           "sha256": "2ed4d4367a82a1e6dc6f11728bb12c37cf8075dea42f11f76478fabcd31fae48"}
RELEASE = "6.12.114-tb371fc-icc1"
PROFILE = "usb-qce-hash-bwmon-msm28-v1"
DIAGNOSTIC_PROFILE = "icc-l3-floor-memory-snapshot-v1"
TARGET_INVENTORY_SHA256 = "7bb1f74db5b6487f8001aa76a63066439ea6eb7dbaa1cabd6e33aa03f76263ec"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CONSUMER_PATH = "scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py"
TSV_PATH = "docs/research/2026-12-09/evidence/round17-modules.tsv"
SOURCE_FILES = {
    CONSUMER_PATH: {"bytes": 443434,
        "sha256": "38f5c93cb33fe8a2c5ec250ab914e4cf94745df1ac84cea0bfdb1546f1c810f8"},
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
}
ARCHIVE_URL = API_URLS["artifact"] + "/zip"
AUTHENTICATED_URLS = set(API_URLS.values()) | {ARCHIVE_URL}

# Reviewed v6.12.114 Kconfig/Kbuild names, not new reader-side source inputs.
# All nine files are outside the fixed producer's 43 base operations and
# the appended 0008 patch, which changes only drivers/interconnect/core.c.
PROVIDER_SOURCE_COMMIT = "85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e"
PROVIDER_SOURCE_FILES = {
    "drivers/interconnect/qcom/Kconfig": {"bytes": 9820,
        "sha256": "015b196c48370f88b78cdf139101fa942579a36a28dcbd40835d5bdf1636b981"},
    "drivers/interconnect/qcom/Makefile": {"bytes": 3371,
        "sha256": "6bfa2d04ddda936d4ebc6c599ebc7b321321ac96f84ef73994e84fefaf35f092"},
    "drivers/base/Kconfig": {"bytes": 8218,
        "sha256": "5098439ddedfbd4dcb32095e43944af77af05d5ddf926ddf114b01ab9218c5fe"},
    "drivers/soc/qcom/Kconfig": {"bytes": 9776,
        "sha256": "e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936"},
    "drivers/soc/qcom/Makefile": {"bytes": 1714,
        "sha256": "9968a6dc2f44fc62eb14432f7a4ef262c70fa784522c09bb8e8430c6fd7a5244"},
    "drivers/clk/qcom/Kconfig": {"bytes": 41796,
        "sha256": "75d1bebd2c88fb738855414a99601ca6f68922995ed895a36e7de2a8e05d5041"},
    "drivers/clk/qcom/Makefile": {"bytes": 7132,
        "sha256": "79f736c6e66856e51e4a72c23efed6c1e1e1202e31d1c9f0056e60d6b698ee22"},
    "drivers/media/platform/qcom/venus/Kconfig": {"bytes": 518,
        "sha256": "5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b"},
    "drivers/media/platform/qcom/venus/Makefile": {"bytes": 511,
        "sha256": "819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66"},
}
PROVIDER_MODULE_PATHS = {
    "CONFIG_INTERCONNECT_QCOM_SM8250": ("drivers/interconnect/qcom/qnoc-sm8250.ko",),
    "CONFIG_INTERCONNECT_QCOM_RPMH": ("drivers/interconnect/qcom/icc-rpmh.ko",),
    "CONFIG_INTERCONNECT_QCOM_BCM_VOTER": ("drivers/interconnect/qcom/icc-bcm-voter.ko",),
    "CONFIG_INTERCONNECT_QCOM_OSM_L3": ("drivers/interconnect/qcom/icc-osm-l3.ko",),
    "CONFIG_FW_DEVLINK_SYNC_STATE_TIMEOUT": (),
    "CONFIG_QCOM_RPMH": ("drivers/soc/qcom/qcom_rpmh.ko",),
    "CONFIG_QCOM_COMMAND_DB": ("drivers/soc/qcom/cmd-db.ko",),
    "CONFIG_SM_VIDEOCC_8250": ("drivers/clk/qcom/videocc-sm8250.ko",),
    "CONFIG_VIDEO_QCOM_VENUS": (
        "drivers/media/platform/qcom/venus/venus-core.ko",
        "drivers/media/platform/qcom/venus/venus-dec.ko",
        "drivers/media/platform/qcom/venus/venus-enc.ko",
    ),
}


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
    headers = {"User-Agent": "tb371fc-l3-icc-memory-input-review",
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
            run["head_commit"].get("tree_id") == PRODUCER_TREE, "fixed-successful-producer-run")
    require(type(job.get("id")) is int and job["id"] == SOURCE_JOB and
            type(job.get("run_id")) is int and job["run_id"] == SOURCE_RUN and
            job.get("head_sha") == SOURCE_HEAD and job.get("name") == "build-kernel-and-modules" and
            job.get("status") == "completed" and job.get("conclusion") == "success",
            "fixed-successful-producer-job")
    # Bind all steps of this one successful producer. The separate installed-MSM
    # diagnostic must also have succeeded, but its artifact is not downloaded.
    expected_steps = (
        (1, "Set up job", "success"),
        (2, "Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262", "success"),
        (3, "Bind historical source objects and create separate run directories", "success"),
        (4, "Ordinary host contracts", "success"),
        (5, "Ordinary host contracts with optimization", "success"),
        (6, "Install normal build dependencies", "success"),
        (7, "Fetch the fixed public source and toolchain archives", "success"),
        (8, "Source-only assembly must pass before any kernel compilation", "success"),
        (9, "Build one new Image with hash-only QCE and the fixed 28 requested modules", "success"),
        (10, "Upload only the qualified public bundle", "success"),
        (11, "Inspect installed MSM closure without expanding the public bundle", "success"),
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



def load_consumer(source_root):
    path = source_root / CONSUMER_PATH
    spec = importlib.util.spec_from_file_location("tb371fc_pinned_l3_icc_consumer", path)
    require(spec is not None and spec.loader is not None, "consumer-module-loader")
    consumer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(consumer)
    return consumer


def unpack_bundle(raw, directory, consumer, deadline):
    require(identity(raw) == ZIP_PIN, "archive-before-unpack")
    modules = tuple(consumer.MSM_MODULES)
    require(len(modules) == len(set(modules)) == 28, "fixed-module-count")
    leaves = {"bundle.json", "Image", "config", "Module.symvers", "modules.builtin",
              "modules.order", "signing-certificate.der"} | {"modules/" + name for name in modules}
    require(len(leaves) == 35, "fixed-leaf-count")
    seen, regular, expanded = set(), set(), 0
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        items = archive.infolist()
        require(35 <= len(items) <= 36, "zip-entry-count")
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
    require(identities["Image"] == IMAGE_PIN and identities["config"] == CONFIG_PIN and
            identities["modules/qcrypto.ko"] == QCRYPTO_PIN and
            identities["modules/icc-bwmon.ko"] == BWMON_PIN and
            identities["modules/msm.ko"] == MSM_PIN,
            "independent-image-config-qcrypto-bwmon-msm-identities")
    return identities, {"regular_files": len(regular), "entries": len(items),
                        "expanded_bytes": expanded, "materialized_mode": "0644"}


def provider_configuration_projection(consumer, raw):
    """Project already-verified bytes; do not change the original bundle verdict."""
    values, disabled = consumer.hash_bundle_config_values(raw["config"])
    builtin = raw["modules.builtin"].decode("ascii").splitlines()
    return {
        "schema": "tb371fc-provider-config-builtin-projection-v1",
        "input_identities": {name: identity(raw[name]) for name in
                             ("bundle.json", "config", "modules.builtin")},
        "configuration": {
            symbol: {"present": symbol in values, "value": values.get(symbol),
                     "not_set_comment": symbol in disabled}
            for symbol in PROVIDER_MODULE_PATHS
        },
        "builtin_paths": {
            symbol: [
                {"path": candidate, "present": candidate in builtin,
                 "occurrences": builtin.count(candidate)}
                for path in paths for candidate in (path, "kernel/" + path)
            ]
            for symbol, paths in PROVIDER_MODULE_PATHS.items()
        },
        "path_match": "exact Kbuild-relative and kernel/ installed forms; no basename matching",
        "mapping_sources": {"repository": "gregkh/linux", "commit": PROVIDER_SOURCE_COMMIT,
                            "files": PROVIDER_SOURCE_FILES, "bytes_read_by_reader": False},
        "projection_only": True, "new_archive_members_read": False,
        "runtime_binding_observed": False, "icc_sync_state_observed": False,
        "runtime_cmdline_overrides_checked": False, "firmware_presence_verified": False,
        "absence_from_builtin_proves_unbuilt": False, "physical_or_guest_qualification": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer-source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "schema": "tb371fc-l3-icc-memory-artifact-input-review-v1",
        "diagnostic_profile": DIAGNOSTIC_PROFILE,
        "kernel_floor_observer_executed": False,
        "consumer_preflight_receipt_read": False,
        "consumer_source_operations_replayed": False,
        "consumer_debugfs_source_bytes_read": False, "consumer_private_baseline_read": False,
        "runtime_cmdline_checked": False, "debugfs_mount_checked": False,
        "snapshot_capture_observed": False, "consumer_extraction_qualified": False,
        "live_seq0_window_associated": False, "synchronous_console_cause_proven": False,
        "data_check_completed": False, "input_bytes_verified": False,
        "producer_overall_success": None, "installed_msm_diagnostic_read": False,
        "modules_loaded": False, "declared_dependency_graph_checked": False,
        "native_pm_qualified": False, "native_display_qualified": False,
        "native_gpu_qualified": False,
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
                            "post_upload_msm_step": "success",
                            "head": SOURCE_HEAD, "actual_producer": PRODUCER_COMMIT,
                            "producer_tree": PRODUCER_TREE, "artifact_id": ARTIFACT_ID,
                            "artifact_name": ARTIFACT_NAME}
        report["download"] = {"original_zip": ZIP_PIN, "redirect_count": hops,
                              "authenticated_host": "api.github.com",
                              "token_forwarded_to_redirect": False}
        phase = "unpack"
        consumer = load_consumer(source_root)
        directory = args.work / "bundle"
        materialized, zip_summary = unpack_bundle(raw_zip, directory, consumer, deadline)
        manifest_raw, _ = snapshot(directory / "bundle.json", MIB)
        manifest = object_json(manifest_raw)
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
        manifest_id = identity(manifest_raw)
        require(materialized["bundle.json"] == manifest_id, "manifest-materialization")
        report["archive"] = zip_summary
        report["manifest_trust"] = {
            "identity": manifest_id, "origin": "member_of_verified_original_zip",
            "external_trust_anchor": ZIP_PIN, "second_independent_manifest_source": False}
        phase = "consumer"
        summary, bundle_raw = consumer.read_cpufreq_bundle(
            directory, manifest_id["sha256"], msm_inputs=True, l3_icc_memory_snapshot_inputs=True)
        consumer.verify_cpufreq_bundle_retained(directory, bundle_raw)
        require(summary["producer_commit"] == PRODUCER_COMMIT and
                summary["producer_tree"] == PRODUCER_TREE and
                summary["new_signed_module_count"] == 28 and
                summary.get("module_profile") == PROFILE and
                len(summary["public_files"]) == 34 and
                summary.get("consumer_msm_declared_dependency_graph_checked") is True and
                summary["consumer_cryptographic_reverification"] is False and
                summary["consumer_dependency_graph_reverification"] is False and
                summary["physical_or_guest_qualification"] is False, "consumer-scope")
        require("l3_icc_diagnostic_inputs" not in summary, "old-printk-input-selector-refused")
        diagnostic = summary.get("l3_icc_memory_snapshot_inputs")
        require(type(diagnostic) is dict and
                diagnostic.get("schema") == "tb371fc-l3-icc-memory-snapshot-inputs-v1" and
                diagnostic.get("diagnostic_profile") == DIAGNOSTIC_PROFILE and
                diagnostic.get("producer_source_only_inventory_sha256") == TARGET_INVENTORY_SHA256 and
                diagnostic.get("consumer_effective_config_reverified") is True and
                diagnostic.get("consumer_image_ikconfig_reverified") is True and
                all(diagnostic.get(key) is False for key in (
                    "consumer_producer_source_bytes_read", "consumer_debugfs_source_bytes_read",
                    "consumer_private_baseline_read", "consumer_preflight_receipt_read",
                    "consumer_operation_receipts_reverified", "consumer_kernel_source_reverified",
                    "runtime_cmdline_checked", "debugfs_mount_checked", "snapshot_capture_observed",
                    "consumer_extraction_qualified", "native_l3_diagnostic_observed",
                    "live_seq0_window_associated", "synchronous_console_cause_proven",
                    "physical_or_guest_qualification")),
                "memory-input-effective-config-and-declaration-scope")
        # The fixed consumer validates every declared edge in all 28 rows before
        # selecting the MSM root. Do not replace this with a historical load list.
        plan = summary["msm_module_plan"]
        require(plan.get("schema") == "tb371fc-msm-module-load-plan-v1" and
                plan.get("module_profile") == PROFILE and plan.get("roots") == ["msm.ko"] and
                plan.get("all_packaged_module_dependencies_checked") is True and
                plan.get("modules_loaded") is False and plan.get("native_binding_qualified") is False and
                plan.get("consumer_modinfo_or_depmod_executed") is False,
                "msm-declared-plan-scope")
        declared = {row["filename"]: row["depends"] for row in manifest["modules"]}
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
        consumer.verify_cpufreq_bundle_retained(directory, bundle_raw)
        deadline_check(deadline)
        report.update(
            input_bytes_verified=True, retained_input_bytes_verified=True,
            consumer_bundle=summary, memory_snapshot_input_declaration=diagnostic,
            independent_Image=IMAGE_PIN, independent_config=CONFIG_PIN,
            independent_qcrypto=QCRYPTO_PIN, independent_bwmon=BWMON_PIN,
            independent_msm=MSM_PIN, declared_module_dependencies=declared,
            declared_dependency_graph_checked=True,
            producer_helper_declaration={"path": PRODUCER_HELPER_PATH,
                "identity": PRODUCER_HELPER_PIN, "source_bytes_read_by_reader": False},
            consumer_sources={path: identity(raw) for path, (raw, _) in snapshots.items()},
            metadata_identities={name: identity(raw) for name, raw in raw_metadata.items()},
            provider_configuration=provider_configuration_projection(consumer, bundle_raw),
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
