#!/usr/bin/env python3
"""Seal an opt-in QCA6390 cohort from a completed, exact-producer R34 rebuild."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile

PRODUCER = "bf6038b13a3483406a99a3eee9647f9ae67e392d"
SOURCE = "920e1db2525283d98831803c4be2ee217c396aa6"
RELEASE = "6.12.114-tb371fc-icc1"
PROFILE = "usb-qce-hash-bwmon-msm-venus-core-v1"
ROOTS = {
    "phy_qcom_qmp_pcie", "pwrseq_core", "pwrseq_qcom_wcn",
    "pci_pwrctl_core", "pci_pwrctl_pwrseq", "ath11k", "ath11k_pci",
    "cfg80211", "mac80211", "qrtr", "qrtr_mhi", "michael_mic",
}
PUBLIC = {"Image", "config", "signing-certificate.der", "Module.symvers",
          "modules.builtin", "modules.order", "bundle.json"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def module_name(path):
    name = PurePosixPath(path).name
    require(name.endswith(".ko"), f"expected uncompressed module: {path}")
    return name[:-3].replace("-", "_")


def closure(rows, roots):
    by_name = {}
    for path in rows:
        require(path.startswith("kernel/") and ".." not in PurePosixPath(path).parts,
                f"invalid module path: {path}")
        name = module_name(path)
        require(name not in by_name, f"duplicate module name: {name}")
        by_name[name] = path
    done, visiting, order = set(), set(), []

    def visit(path):
        require(path not in visiting, f"module dependency cycle: {path}")
        if path in done:
            return
        require(path in rows, f"missing dependency: {path}")
        visiting.add(path)
        for dep in rows[path]:
            visit(dep)
        visiting.remove(path)
        done.add(path)
        order.append(path)

    for root in sorted(roots, key=lambda name: (name != "michael_mic", name)):
        require(root in by_name, f"missing required module: {root}")
        visit(by_name[root])
    return order


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def load_producer(root):
    require(cmd("git", "-C", root, "rev-parse", "HEAD") == PRODUCER,
            "wrong ICC producer checkout")
    require(not cmd("git", "-C", root, "status", "--porcelain", "--untracked-files=normal"),
            "ICC producer checkout changed or contains untracked files")
    spec = importlib.util.spec_from_file_location(
        "icc_kernel_bundle", root / "scripts/research/build/icc_kernel_bundle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_receipt(record, image, cert, config):
    require(record["producer"]["commit"] == PRODUCER and
            record["source_commit"] == SOURCE and record["kernel_release"] == RELEASE and
            record["module_profile"] == PROFILE and record["qualified_bundle"] is True and
            record["private_key_removed"] is True and
            record["key_policy"]["private_key_uploaded"] is False,
            "unexpected ICC producer/qualification")
    for name, data in (("Image", image), ("signing-certificate.der", cert), ("config", config)):
        require(digest(data) == record["public_files"][name]["sha256"],
                f"ICC receipt mismatch: {name}")
    require(image.count(cert) == 1, "certificate not uniquely embedded in Image")
    require(b"CONFIG_MODULE_SIG_FORCE=y" in config.splitlines(), "signatures not enforced")


def seal(build, producer, output):
    icc = load_producer(producer)
    public = build / "public"
    installed = build / "installed/lib/modules" / RELEASE
    receipt = (public / "bundle.json").read_bytes()
    record = json.loads(receipt)
    image = (public / "Image").read_bytes()
    cert = (public / "signing-certificate.der").read_bytes()
    config = (public / "config").read_bytes()
    verify_receipt(record, image, cert, config)
    require(icc.extract_ikconfig(image) == config, "Image/config mismatch")
    rows = {}
    for line in (installed / "modules.dep").read_text().splitlines():
        path, sep, deps = line.partition(":")
        require(sep and path not in rows, "invalid modules.dep line")
        rows[path] = deps.split()
    baseline = {m["installed_path"]: m for m in record["modules"]}
    require(len(baseline) == len(record["modules"]) and bool(baseline), "invalid baseline list")
    order = closure(rows, ROOTS | {module_name(p) for p in baseline})
    require(set(baseline) <= set(order), "baseline modules lost")
    known = {module_name(p): p for p in order}
    require(not output.exists(), "output already exists")
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temp = Path(temporary)
        staging = temp / "cohort"
        staging.mkdir()
        for name in PUBLIC:
            src = public / name
            require(src.is_file() and not src.is_symlink(), f"invalid public input: {name}")
            if name != "bundle.json":
                require(digest(src.read_bytes()) == record["public_files"][name]["sha256"],
                        f"public file changed: {name}")
            shutil.copyfile(src, staging / name)
        cert_pem = temp / "certificate.pem"
        cmd("openssl", "x509", "-inform", "DER", "-in", public / "signing-certificate.der",
            "-out", cert_pem)
        manifest = {}
        for path in order:
            src = installed / path
            require(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(installed.resolve()),
                    f"invalid module input: {path}")
            data = src.read_bytes()
            payload, signature = icc.module_signature(data)
            icc.require_arm64_module(payload)
            (temp / "payload").write_bytes(payload)
            (temp / "signature").write_bytes(signature)
            cmd("openssl", "cms", "-verify", "-binary", "-inform", "DER",
                "-in", temp / "signature", "-content", temp / "payload", "-certfile",
                cert_pem, "-nointern", "-noverify", "-out", "/dev/null")
            name, vermagic, deps, signer, key, sig_id, algo = [
                cmd("modinfo", "-F", f, src) for f in
                ("name", "vermagic", "depends", "signer", "sig_key", "sig_id", "sig_hashalgo")]
            require(name == module_name(path) and
                    vermagic == RELEASE + " SMP preempt mod_unload aarch64" and
                    signer and key and sig_id == "PKCS#7" and algo == "sha512",
                    f"module metadata mismatch: {path}")
            require(all(d.replace("-", "_") in known for d in deps.split(",") if d),
                    f"modinfo dependency missing: {path}")
            if path in baseline:
                require(digest(data) == baseline[path]["identity"]["sha256"],
                        f"baseline module changed: {path}")
            dst = staging / "lib/modules" / RELEASE / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            manifest[path] = {"name": name, "sha256": digest(data), "vermagic": vermagic,
                              "signer": signer, "key_id": key, "signature_hash": algo}
        require(len({m["key_id"] for m in manifest.values()}) == 1, "mixed module signing keys")
        module_dir = staging / "lib/modules" / RELEASE
        for name in ("modules.builtin", "modules.builtin.modinfo", "modules.order"):
            src = installed / name
            require(src.is_file() and not src.is_symlink(), f"missing kmod input: {name}")
            shutil.copyfile(src, module_dir / name)
        cmd("depmod", "--basedir", staging, RELEASE)
        staged_rows = dict(line.split(":", 1) for line in
                           (module_dir / "modules.dep").read_text().splitlines())
        require(set(staged_rows) == set(order) and
                all(set(staged_rows[p].split()) == set(rows[p]) for p in order),
                "staged depmod closure changed")
        aliases = (module_dir / "modules.alias").read_text().splitlines()
        require("alias crypto-michael_mic michael_mic" in aliases,
                "missing configured crypto-michael_mic module alias")
        (staging / "wifi-cohort.json").write_text(json.dumps({
            "schema": "tb371fc-r34-qca6390-signed-cohort-v1", "producer": PRODUCER,
            "source": SOURCE, "release": RELEASE, "baseline_profile": PROFILE,
            "base_bundle_receipt_sha256": digest(receipt), "image_sha256": digest(image),
            "signing_certificate_sha256": digest(cert), "module_roots": sorted(ROOTS),
            "modules": manifest, "module_load_order": order,
            "firmware_included": False, "hardware_verified": False,
        }, indent=2, sort_keys=True) + "\n")
        staging.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--producer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    seal(args.build, args.producer, args.output)
