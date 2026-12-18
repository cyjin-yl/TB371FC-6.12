#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build inputs for a signed passive pen, keyboard and isolated ADSP diagnostic."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import speaker_cohort as speaker
from seal_platform_cohort import keyboard_roots

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[2]
TREE = "5693894a425758f14628159248d8e3f334cf3a5e"
PEN_PATCH = speaker.PORT / "0033-input-nt36523-tb371fc-pen-protocol.patch"
CHARGER = "qcom_pm8150b_charger"
MANUAL_ONLY = {speaker.CODEC, CHARGER}
PEN_MODULE = "nt36523_ts"
QCOM = Path("arch/arm64/boot/dts/qcom")
BOARD = "sm8250-lenovo-tb371fc.dts"
PREFIX = "sm8250-lenovo-tb371fc-direct-abl-"
VARIANTS = (("input-safe", "disabled"), ("adsp-only", "okay"))


def prepare(root):
    # Speaker-only and general platform paths continue to work unchanged.
    speaker.check_tree(root, speaker.PRODUCER_TREE)
    speaker.require(speaker.git(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD",
                    "a detached disposable producer is required")
    speaker.require(not (root / PEN_PATCH).exists() and not (root / PEN_PATCH).is_symlink(),
                    "unexpected existing pen patch")
    speaker.git(root, "apply", "--index", str(HERE / "icc-producer-input-audio.patch"))
    shutil.copyfile(TOP / PEN_PATCH, root / PEN_PATCH)
    speaker.git(root, "add", "--", str(PEN_PATCH))
    speaker.require(speaker.git(root, "write-tree") == TREE, "unexpected staged integration tree")
    speaker.git(root, "commit", "-q", "-m", "Select the passive input and isolated ADSP diagnostic")
    speaker.check_tree(root, TREE)


def producer(root):
    speaker.check_tree(root, TREE)
    spec = importlib.util.spec_from_file_location("icc", root / "scripts/research/build/icc_kernel_bundle.py")
    icc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(icc)
    return icc


def preflight(icc, receipt):
    return icc.qualified_preflight(
        receipt, icc.source_identity(), l3_memory_snapshot=True, pm8150b_charger=True,
        speaker=True, input_audio=True)


def validate_dt(dtb, adsp_status):
    def prop(path, name, fmt="s"):
        return subprocess.check_output(
            ["fdtget", "-t", fmt, str(dtb), path, name], text=True).strip()

    # Labels anchor the actual nodes; report their effective policy, not just
    # an overlay grep. DT runtime consumption is still unverified.
    def node(label):
        return prop("/__symbols__", label)

    expected = {
        "i2c13": "okay", "qupv3_id_1": "okay", "gpi_dma1": "okay",
        "spi14": "okay", "touchscreen": "okay", "adsp": adsp_status,
        "sound": "disabled", "pm8150b_charger": "disabled", "i2c15": "disabled",
        "tfa9894_pri_l": "disabled", "tfa9894_pri_r": "disabled",
        "tfa9894_sec_l": "disabled", "tfa9894_sec_r": "disabled",
    }
    for label, status in expected.items():
        speaker.require(prop(node(label), "status") == status, f"wrong DT policy: {label}")
    cover = node("i2c13") + "/keyboard-cover@60"
    speaker.require(prop(cover, "compatible") == "hid-over-i2c" and
                    prop(cover, "hid-descr-addr", "x") == "1" and
                    prop(cover, "reg", "x") == "60", "missing pinned keyboard descriptor")
    speaker.require(prop(node("adsp"), "firmware-name") == "qcom/sm8250/lenovo/tb371fc/adsp.mbn",
                    "unexpected ADSP firmware name")
    return expected


def dtbs(icc, receipt, archive, output):
    source, _ = preflight(icc, receipt)
    arch = icc.identity(archive)
    speaker.require(all(arch[k] == source["archive"][k] for k in ("bytes", "sha256")),
                    "DT dependencies must come from the source-check kernel archive")
    original = receipt.parent / "linux-6.12.114" / QCOM / BOARD
    speaker.require(icc.identity(original) == source["target_inventory"][str(QCOM / BOARD)],
                    "retained board DTS changed")
    speaker.require(not output.exists() and not output.is_symlink(), "DT output already exists")
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        tmp = Path(temporary)
        stage, staged = tmp / "boards", tmp / "dtb"
        stage.mkdir()
        staged.mkdir()
        linux = "linux-6.12.114"
        subprocess.run(["tar", "-xJf", str(archive), "-C", str(tmp),
                        f"{linux}/{QCOM}", f"{linux}/include/dt-bindings",
                        f"{linux}/include/uapi/linux/input-event-codes.h"], check=True)
        # Put the receipt's patched board beside the repo display wrapper:
        # quoted includes otherwise pick up the repo's *unpatched* board.
        shutil.copyfile(original, stage / BOARD)
        wrappers = [("display", "sm8250-lenovo-tb371fc-display-test.dts"),
                    ("port", "sm8250-lenovo-tb371fc-display-test-6.12.dts"),
                    ("port", "sm8250-lenovo-tb371fc-display-input-test-6.12.dts"),
                    ("port", "sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts")]
        layers = ("display", "ufs", "touch", "platform", "keyboard", "input-safe", "adsp-only")
        wrappers += [("port", PREFIX + name + "-diag-6.12.dts") for name in layers]
        for origin, name in wrappers:
            path = TOP / ("mainline-port" / QCOM if origin == "display" else speaker.PORT) / name
            shutil.copyfile(path, stage / name)
        facts = {}
        for layer, adsp_status in VARIANTS:
            stem = PREFIX + layer + "-diag-6.12"
            with (tmp / "pp.dts").open("wb") as preprocessed:
                subprocess.run(["cpp", "-nostdinc", "-undef", "-D__DTS__",
                                "-x", "assembler-with-cpp", "-I", tmp / linux / "include",
                                "-I", tmp / linux / QCOM, stage / (stem + ".dts")],
                               stdout=preprocessed, check=True)
            output_dtb = staged / (stem + ".dtb")
            subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o",
                            output_dtb, tmp / "pp.dts"], check=True)
            facts[output_dtb.name] = {"identity": icc.identity(output_dtb),
                                      "status": validate_dt(output_dtb, adsp_status)}
        speaker.require(icc.identity(original) == source["target_inventory"][str(QCOM / BOARD)]
                        and icc.identity(archive) == arch, "DT inputs changed during compilation")
        (staged / "dtbs.json").write_bytes(icc.json_bytes(facts))
        staged.rename(output)
    return facts


def dep_rows(module_dir):
    return {path: set(deps.split()) for path, deps in
            (line.split(":", 1) for line in (module_dir / "modules.dep").read_text().splitlines())}


def quarantine(stage, manifest):
    """Move optional risky modules outside lib/modules and rebuild indexes."""
    where = {path: val["name"] for path, val in manifest["modules"].items()
             if val["name"] in MANUAL_ONLY}
    speaker.require(set(where.values()) == MANUAL_ONLY and len(where) == len(MANUAL_ONLY),
                    "missing manual-only modules")
    module_dir = stage / "lib/modules" / manifest["release"]
    before = dep_rows(module_dir)
    speaker.require(set(before) == set(manifest["modules"]), "not the full verified closure")
    expected = {path: deps for path, deps in before.items() if path not in where}
    speaker.require(not any(deps.intersection(where) for deps in expected.values()),
                    "active modules depend on a manual-only module")
    builtin = (module_dir / "modules.builtin").read_text().splitlines()
    for path in builtin:
        speaker.require(Path(path).stem.replace("-", "_") not in MANUAL_ONLY,
                        "manual-only module built into Image")
    manual = {}
    for path in sorted(where):
        identity = manifest["modules"].pop(path)
        dst = stage / "manual-only" / Path(path).name
        dst.parent.mkdir(exist_ok=True)
        (module_dir / path).rename(dst)
        manual[dst.relative_to(stage).as_posix()] = {**identity, "original_path": path}
    order = module_dir / "modules.order"
    order.write_text("".join(line + "\n" for line in order.read_text().splitlines() if line not in where))
    subprocess.run(["depmod", "--basedir", stage, manifest["release"]], check=True)
    speaker.require(dep_rows(module_dir) == expected, "module closure changed during quarantine")
    for alias in (module_dir / "modules.alias").read_text().splitlines():
        if alias.startswith("alias "):
            speaker.require(alias.split()[-1].replace("-", "_") not in MANUAL_ONLY,
                            "manual-only alias leaked into the load tree")
    manifest["manual_only_modules"] = manual
    manifest.pop("dependency_order")
    manifest["module_roots"] = [name for name in manifest["module_roots"] if name not in MANUAL_ONLY]


def seal(root, wifi_seal, receipt, archive, build, output):
    icc = producer(root)
    source, identity = preflight(icc, receipt)
    wifi, _ = speaker.load_sealers(root, wifi_seal)
    record = json.loads(icc.regular_bytes(build / "public/bundle.json"))
    speaker.require(record.get("producer") == source["producer"] and
                    record.get("input_audio_profile") == icc.INPUT_AUDIO_PROFILE and
                    record.get("speaker_profile") == icc.SPEAKER_PROFILE and
                    record.get("charger_profile") == icc.PM8150B_CHARGER_PROFILE and
                    record.get("diagnostic_profile") == icc.L3_MEMORY_PROFILE and
                    record.get("source_only_preflight") == identity and
                    record.get("source_only_inventory_sha256") == source["target_inventory_sha256"],
                    "build receipt is not from this input/audio source-check")
    config = icc.regular_bytes(build / "public/config")
    speaker.require(b'CONFIG_EXTRA_FIRMWARE=""' in config.splitlines(),
                    "requires kernel built without embedded blobs")
    wifi.ROOTS.update(keyboard_roots(config.decode()))
    speaker.require(not output.exists() and not output.is_symlink(), "output already exists")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "stage"
        wifi.seal(build, root, stage)
        speaker.require(json.loads((stage / "bundle.json").read_bytes()) == record and
                        (stage / "config").read_bytes() == config, "build inputs changed")
        candidate = stage / "wifi-cohort.json"
        manifest = speaker.diagnostic_manifest(icc, stage, json.loads(candidate.read_bytes()))
        matches = [path for path, row in manifest["modules"].items() if row["name"] == PEN_MODULE]
        speaker.require(len(matches) == 1, "missing signed pen-capable digitizer")
        modinfo = subprocess.check_output(
            ["modinfo", "-F", "parm", stage / "lib/modules" / manifest["release"] / matches[0]],
            text=True)
        speaker.require(any(row.startswith("tb371fc_pen_version:") for row in modinfo.splitlines()),
                        "signed digitizer lacks the explicit generation parameter")
        quarantine(stage, manifest)
        (stage / "input-audio-source-check.json").write_bytes(icc.regular_bytes(receipt))
        speaker.require(icc.identity(stage / "input-audio-source-check.json")["sha256"] == identity["sha256"],
                        "input/audio source receipt changed")
        manifest["source_check"] = {"path": "input-audio-source-check.json", "sha256": identity["sha256"]}
        manifest["dtbs"] = dtbs(icc, receipt, archive, stage / "dtb")
        manifest["schema"] = "tb371fc-signed-input-audio-diagnostic-v1"
        manifest["input_audio_profile"] = icc.INPUT_AUDIO_PROFILE
        manifest["pen_generation"] = "passive_-1"
        (stage / "bundle.json").rename(stage / manifest["icc_receipt"])
        (stage / "input-audio-diagnostic.json").write_bytes(icc.json_bytes(manifest))
        candidate.unlink()
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    opts = dict(type=Path, required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("--producer", **opts)
    dts = actions.add_parser("dtbs")
    pack = actions.add_parser("seal")
    for subparser in (dts, pack):
        for arg in ("producer", "kernel-archive", "source-check-receipt", "output"):
            subparser.add_argument("--" + arg, **opts)
    for arg in ("build", "wifi-seal"):
        pack.add_argument("--" + arg, **opts)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.producer)
    elif args.action == "dtbs":
        dtbs(producer(args.producer), args.source_check_receipt, args.kernel_archive, args.output)
    else:
        seal(args.producer, args.wifi_seal, args.source_check_receipt, args.kernel_archive,
             args.build, args.output)


if __name__ == "__main__":
    main()
