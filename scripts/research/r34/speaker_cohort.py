#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare or seal the opt-in TB371FC speaker diagnostic. Never run a guest."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from seal_platform_cohort import EXTRA_ROOTS

HERE = Path(__file__).resolve().parent
PORT = Path("mainline-port/backports/linux-6.12")
PATCHES = ("0031-asoc-qcom-sm8250-primary-tdm-rx.patch",
           "0032-asoc-tfa98xx-block-mtp-writes.patch")
CHARGER_TREE = "072a726910bdee5d985b7a709750cd2f630f8a52"
PRODUCER_TREE = "d228e25d730f83560b2fb58848f344554517c5c7"
WIFI_SEAL_SHA256 = "d0c6afdc79d8fca756126a4578243ac48823ffb64847d0d67e80b3d36ae81924"
AUDIO_ROOTS = {
    "qcom_q6v5_pas", "qcom_pd_mapper", "qrtr_smd", "apr",
    "q6core", "q6afe", "q6afe_dai", "q6afe_clocks", "q6asm", "q6asm_dai",
    "q6adm", "q6routing", "pinctrl_sm8250_lpass_lpi", "snd_soc_sm8250",
}
CODEC = "snd_soc_tfa98xx"  # already in the ICC baseline
GUARDS = (b"R161 MTP guard: KEY2 unlock blocked", b"R161 MTP guard: set_mtp(",
          b"R161 MTP guard: mtp_set(")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def check_tree(root, expected):
    require(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root.resolve(),
            "expected the producer repository root")
    require(git(root, "rev-parse", "HEAD^{tree}") == expected and
            not git(root, "status", "--porcelain", "--untracked-files=normal"),
            "wrong producer tree or dirty checkout")


def prepare(root):
    """Use only a disposable, detached checkout *after* the charger mbox."""
    check_tree(root, CHARGER_TREE)
    require(git(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD",
            "a detached disposable producer is required")
    for name in PATCHES:
        target = root / PORT / name
        require(not target.exists() and not target.is_symlink(), "existing patch path")
    git(root, "apply", "--index", str(HERE / "icc-producer-speaker.patch"))
    for name in PATCHES:
        shutil.copyfile(HERE.parents[2] / PORT / name, root / PORT / name)
        git(root, "add", "--", str(PORT / name))
    require(git(root, "write-tree") == PRODUCER_TREE, "unexpected staged producer tree")
    git(root, "commit", "-q", "-m", "Enable the optional paired speaker diagnostic profile")
    check_tree(root, PRODUCER_TREE)
    print(git(root, "rev-parse", "HEAD"))


def verify_inputs(icc, record, receipt):
    producer = icc.source_identity()
    require(record.get("producer") == producer and producer["tree"] == PRODUCER_TREE and
            record.get("speaker_profile") == icc.SPEAKER_PROFILE and
            record.get("charger_profile") == icc.PM8150B_CHARGER_PROFILE and
            record.get("diagnostic_profile") == icc.L3_MEMORY_PROFILE,
            "not a speaker diagnostic build")
    source, identity = icc.qualified_preflight(
        receipt, producer, l3_memory_snapshot=True, pm8150b_charger=True, speaker=True)
    require(record["source_only_preflight"] == identity and
            record["source_only_inventory_sha256"] == source["target_inventory_sha256"],
            "mismatched source-check and build receipts")


def diagnostic_manifest(icc, stage, manifest):
    """Preserve the dependency graph but never advertise a boot/load recipe."""
    modules = manifest["modules"]
    paths = {entry["name"]: path for path, entry in modules.items()}
    require(len(paths) == len(modules) and AUDIO_ROOTS <= set(manifest["module_roots"]) and
            AUDIO_ROOTS | {CODEC} <= paths.keys(), "incomplete speaker diagnostic closure")
    path = paths[CODEC]
    data = (stage / "lib/modules" / manifest["release"] / path).read_bytes()
    require(hashlib.sha256(data).hexdigest() == modules[path]["sha256"], "changed codec")
    payload, _ = icc.module_signature(data)
    require(all(marker in payload for marker in GUARDS), "missing amplifier MTP guard")
    result = dict(manifest)
    result["schema"] = "tb371fc-signed-speaker-diagnostic-v1"
    result["speaker_profile"] = icc.SPEAKER_PROFILE
    result["speaker_roots"] = sorted(AUDIO_ROOTS)
    result["dependency_order"] = result.pop("module_load_order")
    result["automatic_loading"] = False
    result["playback_verified"] = False
    result["icc_receipt"] = "speaker-icc-receipt.json"
    return result


def load_sealers(root, wifi_seal):
    require(hashlib.sha256(wifi_seal.read_bytes()).hexdigest() == WIFI_SEAL_SHA256,
            "unexpected Wi-Fi sealer")
    spec = importlib.util.spec_from_file_location("wifi_seal", wifi_seal)
    wifi = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wifi)
    wifi.PRODUCER = git(root, "rev-parse", "HEAD")
    wifi.ROOTS = wifi.ROOTS | EXTRA_ROOTS | AUDIO_ROOTS
    return wifi, wifi.load_producer(root)


def seal(root, wifi_seal, receipt, build, output):
    check_tree(root, PRODUCER_TREE)
    require(not output.exists() and not output.is_symlink(), "output already exists")
    wifi, icc = load_sealers(root, wifi_seal)
    record = json.loads(icc.regular_bytes(build / "public/bundle.json"))
    verify_inputs(icc, record, receipt)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "stage"
        # Existing checks include the Image certificate, CMS signatures, vermagic,
        # single signer, all baseline hashes, modinfo and the depmod closure.
        wifi.seal(build, root, stage)
        require(json.loads((stage / "bundle.json").read_bytes()) == record, "build receipt changed")
        candidate = stage / "wifi-cohort.json"
        result = diagnostic_manifest(icc, stage, json.loads(candidate.read_bytes()))
        (stage / "bundle.json").rename(stage / result["icc_receipt"])
        (stage / "speaker-diagnostic.json").write_bytes(icc.json_bytes(result))
        candidate.unlink()
        stage.rename(output)


def main():
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("--producer", type=Path, required=True)
    pack = actions.add_parser("seal")
    for name in ("producer", "wifi-seal", "source-check-receipt", "build", "output"):
        pack.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.producer)
    else:
        seal(args.producer, args.wifi_seal, args.source_check_receipt, args.build, args.output)


if __name__ == "__main__":
    main()
