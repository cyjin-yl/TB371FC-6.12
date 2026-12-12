#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ordinary hash22 input fixtures. No CMS verifier, module or guest is run."""
import contextlib
import copy
import gzip
import io
import json
from pathlib import Path
from types import SimpleNamespace
import struct
import tempfile
import unittest
from unittest import mock

import mm8013_ktz_consumer as consumer
import test_cpufreq_consumer as cpu
import test_usb_consumer as usb

PROFILE = "usb-qce-hash22-v1"
CONFIG = {
    "CONFIG_ARCH_QCOM": "y",
    "CONFIG_HAS_IOMEM": "y",
    "CONFIG_NET": "y",
    "CONFIG_CRYPTO": "y",
    "CONFIG_CRYPTO_DEV_QCE": "m",
    "CONFIG_CRYPTO_DEV_QCE_SHA": "y",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_SKCIPHER": "n",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_AEAD": "n",
    "CONFIG_CRYPTO_ALGAPI": "y",
    "CONFIG_CRYPTO_ALGAPI2": "y",
    "CONFIG_CRYPTO_HASH": "y",
    "CONFIG_CRYPTO_HASH2": "y",
    "CONFIG_CRYPTO_SHA1": "y",
    "CONFIG_CRYPTO_SHA256": "y",
    "CONFIG_CRYPTO_LIB_SHA1": "y",
    "CONFIG_CRYPTO_LIB_SHA256": "y",
    "CONFIG_CRYPTO_HMAC": "y",
    "CONFIG_CRYPTO_MANAGER2": "y",
    "CONFIG_CRYPTO_MANAGER_DISABLE_TESTS": "y",
    "CONFIG_QCOM_BAM_DMA": "y",
    "CONFIG_DMA_ENGINE": "y",
    "CONFIG_DMA_VIRTUAL_CHANNELS": "y",
    "CONFIG_ARM_SMMU": "y",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": "n",
    "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": "y",
    "CONFIG_CRYPTO_USER_API_HASH": "y",
    "CONFIG_CRYPTO_USER_API": "y"
}
HIDDEN = ("CONFIG_CRYPTO_DEV_QCE_SKCIPHER", "CONFIG_CRYPTO_DEV_QCE_AEAD",
          "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN")
VISIBILITY = ("CONFIG_CRYPTO_USER_API_ENABLE_OBSOLETE", "CONFIG_CRYPTO_ANUBIS",
              "CONFIG_CRYPTO_KHAZAD", "CONFIG_CRYPTO_SEED", "CONFIG_CRYPTO_TEA",
              "CONFIG_CRYPTO_ARC4")
BUILTINS = [
    "crypto/crypto.ko",
    "crypto/crypto_algapi.ko",
    "crypto/crypto_hash.ko",
    "crypto/cryptomgr.ko",
    "crypto/sha1_generic.ko",
    "crypto/sha256_generic.ko",
    "crypto/hmac.ko",
    "crypto/af_alg.ko",
    "crypto/algif_hash.ko",
    "drivers/dma/qcom/bam_dma.ko"
]
SOURCE_IDENTITIES = {
    "drivers/crypto/Kconfig": {
        "bytes": 26406,
        "sha256": "8f4f0677c2fae7bd42ae33e3369970f459e3b248bd6881a83b89a47c72dd2a77",
        "mode": "0644"
    },
    "drivers/crypto/qce/Makefile": {
        "bytes": 274,
        "sha256": "eb9b7bbe2c0721cf04c1baa378ea1e45863a1745fa4a20dec1c0e118c6b913fe",
        "mode": "0644"
    },
    "drivers/crypto/qce/core.c": {
        "bytes": 7033,
        "sha256": "52c8e2822fc43945894009ff68ae65455cf8f9933d9bfe673bc8c929c056b7b2",
        "mode": "0644"
    },
    "drivers/crypto/qce/sha.c": {
        "bytes": 13995,
        "sha256": "79eb37d0a9ceccbf3a2a8a91158409a82975a6b6ce72dad1e6bc5460c9ebd7ae",
        "mode": "0644"
    },
    "crypto/Kconfig": {
        "bytes": 39838,
        "sha256": "ddca23794465dc41fabecfc64b08b79bf69207f4d76d31f86c65282a1d738242",
        "mode": "0644"
    },
    "crypto/Makefile": {
        "bytes": 8399,
        "sha256": "d624d082cab3daa8410a7d3744b8dc073e10b20156b9d29ba0fbed322b5a054f",
        "mode": "0644"
    },
    "crypto/af_alg.c": {
        "bytes": 28378,
        "sha256": "fd2e8ea29c00070d159a02e16bfc81053c374123b709b8041d0facb2f57032b0",
        "mode": "0644"
    },
    "crypto/algif_hash.c": {
        "bytes": 9847,
        "sha256": "23b1d14a7ab6d012769c2fe547c9e8289db49298fcad3ffa957fdd6e03c3360d",
        "mode": "0644"
    },
    "crypto/testmgr.c": {
        "bytes": 156360,
        "sha256": "5350005dd349fa922cfd3b6637895a5b2d8377763035a4bfdfef66ec59dad15f",
        "mode": "0644"
    },
    "drivers/dma/qcom/Kconfig": {
        "bytes": 2159,
        "sha256": "33ea68584e4d55162372828d1dd9421eca851b4c882bfb07ab11ef9f0303ab40",
        "mode": "0644"
    },
    "drivers/dma/qcom/Makefile": {
        "bytes": 329,
        "sha256": "51979a3fb844ef742ffd12c1c8948726dd33666941680b07b3a3be1c14520f60",
        "mode": "0644"
    },
    "scripts/kconfig/symbol.c": {
        "bytes": 28879,
        "sha256": "69628ef36cd38dddf6f80c9be78c2d50d09b18f2d54f975c19355b1be46fcfa0",
        "mode": "0644"
    },
    "scripts/kconfig/confdata.c": {
        "bytes": 22316,
        "sha256": "4f3fbcb2a4e3e21bbd9bf89dd549eb82f1fee4199366fa7e27eb66fdfa1d01f7",
        "mode": "0644"
    }
}


def save_record(root, record):
    raw = (json.dumps(record, sort_keys=True) + "\n").encode("ascii")
    (root / "bundle.json").write_bytes(raw)
    return consumer.sha(raw)


def replace_public(root, record, name, raw):
    (root / name).write_bytes(raw)
    (root / name).chmod(0o644)
    record["public_files"][name] = usb.identity(raw)


def replace_config(root, record, raw):
    replace_public(root, record, "config", raw)
    certificate = (root / "signing-certificate.der").read_bytes()
    header = bytearray(64)
    header[56:60] = b"ARMd"
    image = bytes(header) + certificate + b"IKCFG_ST" + gzip.compress(raw, mtime=0) + b"IKCFG_ED"
    replace_public(root, record, "Image", image)


def bundle_fixture(root, *, user_api=None, obsolete=None, software_limit="512", algorithms=None):
    """Reuse old public-byte fixtures; their signatures are not crypto proofs."""
    record, _ = usb.bundle_fixture(root)
    cohort = [row["filename"] for row in record["modules"]] + ["qcrypto.ko"]
    before = {"CONFIG_CRYPTO_USER_API": user_api,
              "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN": software_limit,
              **dict.fromkeys(VISIBILITY)}
    before[VISIBILITY[0]] = obsolete
    before.update(algorithms or {})
    visibility = {VISIBILITY[0]: "y" if obsolete is None else obsolete}
    for key in VISIBILITY[1:]:
        old = before[key]
        visibility[key] = "n" if visibility[VISIBILITY[0]] == "y" and old is None else old
    values = {**CONFIG, **visibility}
    extra = []
    for key, value in values.items():
        if value is not None:
            extra.append(f"# {key} is not set\n" if value == "n" else f"{key}={value}\n")
    replace_config(root, record, (root / "config").read_bytes() + "".join(extra).encode("ascii"))
    builtin = (root / "modules.builtin").read_bytes()
    builtin += "".join("kernel/" + name + "\n" for name in BUILTINS).encode("ascii")
    replace_public(root, record, "modules.builtin", builtin)

    filename = "qcrypto.ko"
    vermagic = "6.12.114-tb371fc-icc1 SMP preempt mod_unload aarch64"
    header = bytearray(64)
    header[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<HH", header, 16, 1, 183)
    payload = bytes(header) + b"vermagic=" + vermagic.encode("ascii") + b"\0qcrypto"
    signature = b"AUTHORED-HASH22-FORMAT-ONLY"
    data = payload + signature + bytes((0, 0, 2, 0, 0, 0, 0, 0))
    data += struct.pack(">I", len(signature)) + b"~Module signature appended~\n"
    replace_public(root, record, "modules/" + filename, data)
    row = {
        "filename": filename, "name": "qcrypto", "identity": usb.identity(data),
        "installed_identity": usb.identity(data),
        "installed_path": "kernel/drivers/crypto/qce/qcrypto.ko", "depends": [],
        "vermagic": vermagic,
        "signature": {
            "sig_id": "PKCS#7", "hash": "sha512", "signer": "synthetic",
            "key_id": "fixture", "detached_bytes": len(signature),
            "detached_sha256": consumer.sha(signature),
            "verified_with_exact_generated_certificate": True,
        },
    }
    record["modules"].append(row)
    record["module_profile"] = PROFILE
    record["dependency_closure"].update(installed_count=22, selected_count=22)
    record["config_delta"].update({
        "CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL": {"from": "y", "to": "n"},
        "CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA": {"from": "n", "to": "y"},
        "CONFIG_CRYPTO_USER_API_HASH": {"from": "n", "to": "y"},
        "CONFIG_CRYPTO_DEV_QCE_SKCIPHER": {"from": "y", "to": None},
        "CONFIG_CRYPTO_DEV_QCE_AEAD": {"from": "y", "to": None},
        "CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN": {"from": software_limit, "to": None},
    })
    for key, value in {"CONFIG_CRYPTO_USER_API": "y", **visibility}.items():
        if before[key] != value:
            record["config_delta"][key] = {"from": before[key], "to": value}
    record["config_dependency_sources"] = {
        # Format-only source claims. The consumer never reads these files.
        "fixed_sources": copy.deepcopy(SOURCE_IDENTITIES),
    }
    record["qce_hash_inputs"] = {
        "schema": "tb371fc-qce-hash-build-inputs-v1",
        "module_profile": PROFILE, "requested_module_count": 22,
        "requested_modules": cohort,
        "configuration": {**CONFIG, **dict.fromkeys(HIDDEN)},
        "builtin_entries": {name: "kernel/" + name for name in BUILTINS},
        "modules_builtin": {"bytes": len(builtin), "sha256": consumer.sha(builtin)},
        "source_driver_names": ["sha256-qce", "hmac-sha256-qce"],
        "af_alg_visibility_configuration": visibility,
        "runtime_self_tests_enabled": False, "self_tests_executed": False,
        "native_probe_qualified": False, "native_requests_executed": False,
        "physical_or_guest_qualification": False,
        "derived_baseline": {key: {"present": value is not None, "value": value}
                             for key, value in before.items()},
        "qcrypto_module": {key: copy.deepcopy(row[key]) for key in
                           ("filename", "name", "identity", "depends", "vermagic", "signature")},
    }
    return record, save_record(root, record)


class QceHashBundleInputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.record, self.pin = bundle_fixture(self.bundle)

    def read(self, record=None):
        pin = self.pin if record is None else save_record(self.bundle, record)
        return consumer.read_cpufreq_bundle(self.bundle, pin, qce_hash_inputs=True)

    def test_selector_keeps_old_profiles_and_rejects_implicit_hash22(self):
        legacy = self.root / "legacy"
        legacy.mkdir()
        legacy_record, legacy_pin = cpu.bundle_fixture(legacy)
        usb_root = self.root / "usb"
        usb_root.mkdir()
        usb_record, usb_pin = usb.bundle_fixture(usb_root)
        self.assertEqual(consumer.read_cpufreq_bundle(legacy, legacy_pin)[0]["new_signed_module_count"], 15)
        self.assertEqual(consumer.read_cpufreq_bundle(usb_root, usb_pin, usb_reference=True)[0]["new_signed_module_count"], 21)
        for options in ({}, {"usb_reference": True},
                        {"qce_hash_inputs": 1}, {"qce_hash_inputs": 0},
                        {"qce_hash_inputs": "true"},
                        {"qce_hash_inputs": True, "usb_reference": True},
                        {"qce_hash_inputs": True, "usb_reference": 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(self.record, **options)
        for record in (legacy_record, usb_record):
            with self.assertRaises(ValueError):
                consumer.cpufreq_bundle_record(record, qce_hash_inputs=True)
        with self.assertRaises(ValueError):
            consumer.usb_module_plan(self.record)
        self.assertEqual(len(consumer.cpufreq_bundle_record(self.record, qce_hash_inputs=True)), 28)

    def test_complete_bytes_keep_producer_scope_without_native_claim(self):
        with mock.patch.object(consumer.subprocess, "run") as run, \
             mock.patch.object(consumer.subprocess, "Popen") as popen:
            summary, raw = self.read()
        run.assert_not_called()
        popen.assert_not_called()
        self.assertEqual(len(raw), 29)
        self.assertEqual(summary["module_profile"], PROFILE)
        self.assertEqual(summary["new_signed_module_count"], 22)
        self.assertEqual(summary["old_modules_reused"], 0)
        self.assertTrue(summary["producer_signature_verification"])
        self.assertFalse(summary["consumer_cryptographic_reverification"])
        self.assertTrue(summary["consumer_qce_config_builtin_reverification"])
        self.assertFalse(summary["consumer_qce_config_source_reverification"])
        self.assertFalse(summary["consumer_qce_baseline_reverification"])
        self.assertFalse(summary["consumer_dependency_graph_reverification"])
        self.assertNotIn("usb_module_plan", summary)
        self.assertFalse(summary["physical_or_guest_qualification"])
        for name in ("native_probe_qualified", "native_requests_executed",
                     "runtime_self_tests_enabled", "self_tests_executed",
                     "physical_or_guest_qualification"):
            self.assertIs(summary["qce_hash_inputs"][name], False)
        consumer.verify_cpufreq_bundle_retained(self.bundle, raw)

    def test_module_inventory_profile_and_closure_remain_exact(self):
        cases = []
        record = copy.deepcopy(self.record)
        record["module_profile"] = "usb21-v1"
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["modules"].reverse()
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["modules"].pop()
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["modules"][-1]["depends"] = ["unselected_dependency"]
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["dependency_closure"]["selected_count"] = 23
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["public_files"]["modules/extra.ko"] = copy.deepcopy(record["modules"][-1]["identity"])
        cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)

    def test_qcrypto_bytes_pass_through_existing_signature_and_abi_gates(self):
        path = self.bundle / "modules/qcrypto.ko"
        original = path.read_bytes()
        changed = bytearray(original)
        changed[18:20] = b"\x3e\0"
        no_vermagic = original.replace(b"vermagic=", b"removed==", 1)
        wrong_signature = bytearray(original)
        signature_offset = len(original) - len(b"~Module signature appended~\n") - 12 - len(b"AUTHORED-HASH22-FORMAT-ONLY")
        wrong_signature[signature_offset] ^= 1
        for data in (original[:-1], bytes(changed), no_vermagic, bytes(wrong_signature)):
            with self.subTest(bytes=len(data)):
                record = copy.deepcopy(self.record)
                replace_public(self.bundle, record, "modules/qcrypto.ko", data)
                row = record["modules"][-1]
                row["identity"] = row["installed_identity"] = usb.identity(data)
                record["qce_hash_inputs"]["qcrypto_module"]["identity"] = usb.identity(data)
                with self.assertRaises(ValueError):
                    self.read(record)
        path.write_bytes(original)
        self.pin = save_record(self.bundle, self.record)

    def test_actual_config_requires_hash_only_and_explicit_disabled_states(self):
        original = (self.bundle / "config").read_bytes()
        cases = (
            original.replace(b"# CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL is not set\n",
                             b"CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL=y\n"),
            original.replace(b"# CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL is not set\n",
                             b"CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL=n\n"),
            original.replace(b"CONFIG_CRYPTO_USER_API_HASH=y\n", b"CONFIG_CRYPTO_USER_API_HASH=m\n"),
            original.replace(b"CONFIG_CRYPTO_DEV_QCE_SHA=y\n", b""),
            original + b"# CONFIG_CRYPTO_DEV_QCE_SKCIPHER is not set\n",
            original + b"CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN=512\n",
            original.replace(b"CONFIG_CRYPTO_MANAGER_DISABLE_TESTS=y\n",
                             b"# CONFIG_CRYPTO_MANAGER_DISABLE_TESTS is not set\n"),
            original + b"CONFIG_CRYPTO_USER_API_HASH=y\n",
        )
        for data in cases:
            with self.subTest(bytes=len(data)):
                record = copy.deepcopy(self.record)
                replace_config(self.bundle, record, data)
                with self.assertRaises(ValueError):
                    self.read(record)
        replace_config(self.bundle, self.record, original)
        self.pin = save_record(self.bundle, self.record)

    def test_actual_builtin_inventory_is_unique_and_excludes_modular_qcrypto(self):
        original = (self.bundle / "modules.builtin").read_bytes()
        cases = (
            original.replace(b"kernel/crypto/algif_hash.ko\n", b""),
            original + b"crypto/af_alg.ko\n",
            original + b"drivers/crypto/qce/qcrypto.ko\n",
            original.replace(b"kernel/drivers/dma/qcom/bam_dma.ko\n", b""),
        )
        for data in cases:
            with self.subTest(bytes=len(data)):
                record = copy.deepcopy(self.record)
                replace_public(self.bundle, record, "modules.builtin", data)
                record["qce_hash_inputs"]["modules_builtin"] = {
                    "bytes": len(data), "sha256": consumer.sha(data)}
                with self.assertRaises(ValueError):
                    self.read(record)
        replace_public(self.bundle, self.record, "modules.builtin", original)
        self.pin = save_record(self.bundle, self.record)

    def test_claims_cross_link_config_selected_qcrypto_and_primary_sources(self):
        cases = []
        for name, value in (("requested_module_count", 21), ("native_requests_executed", True),
                            ("native_probe_qualified", 0), ("self_tests_executed", 0),
                            ("source_driver_names", ["sha256-generic", "hmac-sha256-generic"])):
            record = copy.deepcopy(self.record)
            record["qce_hash_inputs"][name] = value
            cases.append(record)
        record = copy.deepcopy(self.record)
        record["qce_hash_inputs"]["configuration"]["CONFIG_CRYPTO_DEV_QCE"] = "y"
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["qce_hash_inputs"]["qcrypto_module"]["signature"]["detached_sha256"] = "0" * 64
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["qce_hash_inputs"]["modules_builtin"]["sha256"] = "0" * 64
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["config_dependency_sources"]["fixed_sources"]["crypto/algif_hash.c"]["sha256"] = "0" * 64
        cases.append(record)
        record = copy.deepcopy(self.record)
        del record["config_dependency_sources"]["fixed_sources"]["drivers/crypto/qce/sha.c"]
        cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)

    def test_derived_presence_and_finite_visibility_are_not_normalized(self):
        for index, (user, obsolete, limit) in enumerate(((None, None, "512"), ("n", "n", "-7"),
                                                       ("m", "y", "4096"), ("y", "y", "0"))):
            directory = self.root / ("baseline-" + str(index))
            directory.mkdir()
            _, pin = bundle_fixture(directory, user_api=user, obsolete=obsolete, software_limit=limit)
            summary, _ = consumer.read_cpufreq_bundle(directory, pin, qce_hash_inputs=True)
            baseline = summary["qce_hash_inputs"]["derived_baseline"]
            self.assertEqual(baseline["CONFIG_CRYPTO_USER_API"],
                             {"present": user is not None, "value": user})
            self.assertEqual(baseline["CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN"]["value"], limit)
        cases = []
        for name, replacement in (("CONFIG_CRYPTO_USER_API", {"present": True, "value": None}),
                                  ("CONFIG_CRYPTO_USER_API", {"present": 0, "value": None}),
                                  ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", {"present": True, "value": 512}),
                                  ("CONFIG_CRYPTO_DEV_QCE_SW_MAX_LEN", {"present": True, "value": "2147483648"})):
            record = copy.deepcopy(self.record)
            record["qce_hash_inputs"]["derived_baseline"][name] = replacement
            cases.append(record)
        record = copy.deepcopy(self.record)
        record["config_delta"]["CONFIG_CRYPTO_USER_API"]["from"] = "n"
        cases.append(record)
        record = copy.deepcopy(self.record)
        record["qce_hash_inputs"]["derived_baseline"][VISIBILITY[0]] = {"present": True, "value": "n"}
        cases.append(record)
        for index, record in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read(record)

    def test_retention_and_leaf_whitelist_cover_the_extra_module(self):
        _, raw = self.read()
        path = self.bundle / "modules/qcrypto.ko"
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            consumer.verify_cpufreq_bundle_retained(self.bundle, raw)
        path.write_bytes(raw["modules/qcrypto.ko"])
        extra = self.bundle / "modules/extra.ko"
        extra.write_bytes(b"unselected")
        with self.assertRaises(ValueError):
            self.read()
        extra.unlink()
        target = self.root / "qcrypto-copy.ko"
        target.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            self.read()

    def test_cli_reports_only_after_retention_and_requires_external_pin(self):
        argv = ["consumer", "check-qce-hash-bundle", "--icc-kernel-bundle",
                str(self.bundle), "--icc-bundle-sha256", self.pin]
        output = io.StringIO()
        with mock.patch.object(consumer.sys, "argv", argv), \
             mock.patch.object(consumer, "build") as build, \
             mock.patch.object(consumer, "run_guest") as run, \
             contextlib.redirect_stdout(output):
            consumer.main()
        build.assert_not_called()
        run.assert_not_called()
        report = json.loads(output.getvalue())
        self.assertTrue(report["input_bytes_verified"])
        self.assertTrue(report["retained_input_bytes_verified"])
        self.assertIs(report["guest_started"], False)
        self.assertIs(report["native_requests_executed"], False)
        original_read = consumer.read_cpufreq_bundle
        def change_after_snapshot(*args, **kwargs):
            result = original_read(*args, **kwargs)
            path = self.bundle / "modules/qcrypto.ko"
            path.write_bytes(path.read_bytes() + b"after-snapshot")
            return result
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(consumer.sys, "argv", argv), \
             mock.patch.object(consumer, "read_cpufreq_bundle", side_effect=change_after_snapshot), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
             self.assertRaises(SystemExit) as failure:
            consumer.main()
        self.assertEqual(failure.exception.code, 1)
        self.assertEqual(output.getvalue(), "")
        with mock.patch.object(consumer, "read_observation_snapshot") as read:
            for pin in (None, "", "wrong", True):
                with self.subTest(pin=pin), self.assertRaises(ValueError):
                    consumer.read_cpufreq_bundle(self.bundle, pin, qce_hash_inputs=True)
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
