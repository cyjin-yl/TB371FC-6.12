# SPDX-License-Identifier: AGPL-3.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "seal", Path(__file__).with_name("seal-r34-wifi-cohort.py"))
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)


class CohortTest(unittest.TestCase):
    def test_closure_preserves_all_explicit_roots_and_baseline(self):
        rows = {f"kernel/{root.replace('_', '-')}.ko": [] for root in seal.ROOTS}
        rows["kernel/ath11k-pci.ko"] = ["kernel/ath11k.ko"]
        rows["kernel/ath11k.ko"] = ["kernel/mac80211.ko"]
        rows["kernel/display.ko"] = ["kernel/drm-extra.ko"]
        rows["kernel/drm-extra.ko"] = []
        rows["kernel/unrelated.ko"] = []
        ordered = seal.closure(rows, seal.ROOTS | {"display"})
        self.assertEqual(len(ordered), len(seal.ROOTS) + 2)
        self.assertLess(ordered.index("kernel/mac80211.ko"), ordered.index("kernel/ath11k-pci.ko"))
        self.assertNotIn("kernel/unrelated.ko", ordered)
        self.assertLess(ordered.index("kernel/michael-mic.ko"), ordered.index("kernel/ath11k-pci.ko"))
        rows.pop("kernel/michael-mic.ko")
        with self.assertRaisesRegex(ValueError, "missing required module: michael_mic"):
            seal.closure(rows, seal.ROOTS | {"display"})

    def test_rejects_ambiguous_missing_or_cyclic_dependencies(self):
        invalid = [
            {"kernel/a-b.ko": [], "kernel/a_b.ko": []},
            {"kernel/a-b.ko": ["kernel/absent.ko"]},
            {"kernel/a-b.ko": ["kernel/a-b.ko"]},
            {"kernel/no.ko": []},
        ]
        for rows in invalid:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                seal.closure(rows, {"a_b"})

    def test_receipt_binds_kernel_key_and_forced_signatures(self):
        cert = b"certificate"
        image = b"image " + cert
        config = b"CONFIG_MODULE_SIG_FORCE=y\n"
        record = dict(producer={"commit": seal.PRODUCER}, source_commit=seal.SOURCE,
                      kernel_release=seal.RELEASE, module_profile=seal.PROFILE,
                      qualified_bundle=True, private_key_removed=True,
                      key_policy={"private_key_uploaded": False},
                      public_files={k: {"sha256": seal.digest(v)} for k, v in
                                    (("Image", image), ("signing-certificate.der", cert),
                                     ("config", config))})
        seal.verify_receipt(record, image, cert, config)
        for key, bad in (("source_commit", "wrong"), ("module_profile", "wrong"),
                         ("private_key_removed", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                seal.verify_receipt({**record, key: bad}, image, cert, config)
        with self.assertRaisesRegex(ValueError, "receipt mismatch"):
            seal.verify_receipt(record, image + b"tamper", cert, config)
        with self.assertRaisesRegex(ValueError, "not uniquely embedded"):
            wrong = {**record, "public_files": {**record["public_files"],
                     "Image": {"sha256": seal.digest(image + cert)}}}
            seal.verify_receipt(wrong, image + cert, cert, config)
        unsigned = b"# CONFIG_MODULE_SIG_FORCE is not set\n"
        wrong = {**record, "public_files": {**record["public_files"],
                 "config": {"sha256": seal.digest(unsigned)}}}
        with self.assertRaisesRegex(ValueError, "not enforced"):
            seal.verify_receipt(wrong, image, cert, unsigned)


if __name__ == "__main__":
    unittest.main()
