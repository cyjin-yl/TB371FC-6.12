#!/usr/bin/env python3
"""Fresh media consumer tests. Tiny files/receipts below are explicit fixtures;
they are not signed modules, kernel outputs or successful runtime qualification.
Every temporary tree is retained; no historical output is touched.
"""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import build_native_display_fresh_hwen_media_v2 as media


def payload(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


class FreshMediaCohortTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="fresh-hwen-media-test-"))
        self.paths = json.loads((media.HERE / "hwen-module-paths.json").read_text())
        self.modules = {}
        for name in self.paths:
            raw = b"synthetic unsigned module fixture: " + name.encode()
            path = self.work / media.BUILD_PREFIX / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            self.modules[media.BUILD_PREFIX + name] = payload(raw)
        self.metadata = {}
        for name in media.KBUILD_METADATA:
            raw = (("".join(p + "\n" for p in self.paths)) if name == "modules.order"
                   else "synthetic metadata\n").encode()
            path = self.work / media.BUILD_PREFIX / name
            path.write_bytes(raw)
            self.metadata[name] = {"installed": payload(raw)}
        cert = payload(b"synthetic fresh public certificate")
        self.build = {
            "schema": "tb371fc-hwen-fresh-ssd-kernel-v2",
            "construction_profile": media.PROFILE, "complete": True, "passed": True,
            "kernel_release": media.RELEASE, "module_count": 84,
            "diagnostic_dtb_role": "diagnostic-only-not-native-board-model",
            "source_inventory": media.FRESH_SOURCE_ID,
            "final_source_inventory": media.FRESH_SOURCE_ID,
            "baseline_source_inventory": media.FRESH_BASELINE_ID,
            "retained_source_inventory": media.FRESH_BASELINE_ID,
            "artifacts": {"signing-cert.der": cert, **{
                n: d["installed"] for n, d in self.metadata.items()}},
            "modules": self.modules, "expected_module_paths": self.paths,
            "module_metadata": self.metadata, "new_signing_certificate": cert,
            "public_certificate_found_in_image": True,
            "offline_signature_result": payload(b"synthetic signature receipt"),
            "offline_abi_result": payload(b"synthetic ABI receipt"),
            "private_key_read": False, "guest_executed": False,
            "runtime_signature_enforcement_verified": False,
        }
        self.qualification = {
            "schema": media.FRESH_QUALIFICATION_SCHEMA,
            "current_public_payload_hashes_reverified": True,
            "compatible_with_old_media_allowlists": False, "module_count": 84,
            "source_inventory": media.FRESH_SOURCE_ID,
            "baseline_inventory": media.FRESH_BASELINE_ID,
            "artifacts": copy.deepcopy(self.build["artifacts"]),
            "module_payloads": copy.deepcopy(self.modules),
            "signature_result": self.build["offline_signature_result"],
            "abi_result": self.build["offline_abi_result"], "public_certificate": cert,
            "private_key_read": False, "guest_executed": False,
            "runtime_signature_enforcement_verified": False,
        }

    def qualify(self):
        return media.module_contract(self.build, self.qualification, self.work)

    def test_current_staging_cohort_is_admitted(self):
        result = self.qualify()
        self.assertEqual(set(result), set(self.paths) | media.KBUILD_METADATA)
        self.assertEqual(len(result), 87)
        self.assertTrue(all(value["mode"] == 0o600 for value in result.values()))

    def test_old_modules_prefix_is_rejected(self):
        changed = {name.replace("staging/", "modules/", 1): value
                   for name, value in self.build["modules"].items()}
        self.build["modules"] = changed
        self.qualification["module_payloads"] = copy.deepcopy(changed)
        with self.assertRaisesRegex(ValueError, "staging module cohort"):
            self.qualify()

    def test_changed_signed_payload_is_rejected(self):
        (self.work / media.BUILD_PREFIX / self.paths[0]).write_bytes(b"another generation")
        with self.assertRaises(ValueError):
            self.qualify()

    def test_missing_member_is_rejected(self):
        del self.qualification["module_payloads"][media.BUILD_PREFIX + self.paths[0]]
        with self.assertRaisesRegex(ValueError, "one cohort"):
            self.qualify()

    def test_changed_installed_metadata_is_rejected(self):
        (self.work / media.BUILD_PREFIX / "modules.order").write_bytes(b"wrong order\n")
        with self.assertRaises(ValueError):
            self.qualify()

    def test_receipt_from_other_signing_generation_is_rejected(self):
        self.qualification["public_certificate"] = payload(b"other generation")
        with self.assertRaisesRegex(ValueError, "certificate"):
            self.qualify()

    def test_coherently_old_certificate_is_rejected(self):
        old = {"bytes": 1000, "sha256": sorted(media.OLD_CERTIFICATES)[0]}
        self.build["artifacts"]["signing-cert.der"] = old
        self.build["new_signing_certificate"] = old
        self.qualification["artifacts"]["signing-cert.der"] = old
        self.qualification["public_certificate"] = old
        with self.assertRaisesRegex(ValueError, "certificate"):
            self.qualify()

    def test_wrong_source_identity_is_rejected(self):
        self.qualification["source_inventory"] = payload(b"wrong source")
        with self.assertRaisesRegex(ValueError, "source ancestry"):
            self.qualify()

    def test_legacy_qualification_is_rejected(self):
        self.qualification["schema"] = "tb371fc-hwen-kernel-qualification-v1"
        with self.assertRaisesRegex(ValueError, "fresh-generation"):
            self.qualify()


    def test_source04_build_schema_is_rejected(self):
        self.build["schema"] = "tb371fc-hwen-fresh-ssd-kernel-v1"
        with self.assertRaisesRegex(ValueError, "completed fresh SSD"):
            self.qualify()

    def test_source04_qualification_schema_is_rejected(self):
        self.qualification["schema"] = "tb371fc-hwen-fresh-ssd-kernel-qualification-v1"
        with self.assertRaisesRegex(ValueError, "fresh-generation"):
            self.qualify()

    def test_source04_construction_profile_is_rejected(self):
        self.build["construction_profile"] = "r7-native-display-hwen-fresh-ssd-v1"
        with self.assertRaisesRegex(ValueError, "completed fresh SSD"):
            self.qualify()


class FreshQualifierSourceTests(unittest.TestCase):
    def setUp(self):
        self.source = (media.REPO /
            "docs/research/2026-12-01/evidence/fresh-ssd-controls/kernel-builder/source05/build_fresh_kernel.py"
        ).read_bytes()

    def bound(self):
        result = self.source
        for name, digit in (("REVIEWED_OUTER_SHA", "a"), ("REVIEWED_INPUT_BINDING_SHA", "b")):
            result = result.replace((name + " = None").encode(),
                                    (name + ' = "' + digit * 64 + '"').encode())
        return result

    def test_bound_source05_is_admitted_without_importing_or_running_it(self):
        media.validate_fresh_template(self.bound())

    def test_unbound_source05_is_rejected(self):
        with self.assertRaises(ValueError):
            media.validate_fresh_template(self.source)

    def test_non_binding_source_change_is_rejected(self):
        changed = self.bound().replace(b"fresh_legacy_algorithms", b"changed_legacy_algorithms")
        self.assertNotEqual(changed, self.bound())
        with self.assertRaisesRegex(ValueError, "beyond the two"):
            media.validate_fresh_template(changed)


    def test_other_generation_template_is_rejected(self):
        old = (media.REPO /
            "docs/research/2026-12-01/evidence/fresh-ssd-controls/kernel-builder/source04/build_fresh_kernel.py"
        ).read_bytes()
        for name, digit in (("REVIEWED_OUTER_SHA", "a"), ("REVIEWED_INPUT_BINDING_SHA", "b")):
            old = old.replace((name + " = None").encode(),
                              (name + ' = "' + digit * 64 + '"').encode())
        with self.assertRaisesRegex(ValueError, "beyond the two"):
            media.validate_fresh_template(old)
        import build_native_display_fresh_hwen_media as v1
        with self.assertRaisesRegex(ValueError, "beyond the two"):
            v1.validate_fresh_template(self.bound())

    def test_exact_v2_namespace_is_required(self):
        self.assertEqual(media.FRESH_KERNEL_WORK,
                         Path("/build-hwen-ssd-91bf/kernel-build02-1c9330"))
        self.assertEqual(media.FRESH_QUALIFIER,
                         Path("/build-hwen-ssd-91bf/control-source02-1c9330/build_fresh_kernel.py"))
        self.assertEqual(media.output_parent(
            Path("/build-hwen-ssd-91bf/native-display-fresh-hwen-media-v2-fixture")),
            Path("/build-hwen-ssd-91bf"))
        with self.assertRaises(ValueError):
            media.output_parent(Path("/build-hwen-ssd-91bf/native-display-fresh-hwen-media-fixture"))


if __name__ == "__main__":
    unittest.main()
