#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only tests: pass the prepared producer and its source-only receipt."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import speaker_cohort as cohort


class SpeakerProducerTests(unittest.TestCase):
    def test_pair_is_optional_and_indivisible(self):
        plain = icc.load_recipe()
        snapshot = icc.l3_diagnostic_recipe(plain, memory_snapshot=True)
        charger = icc.pm8150b_charger_recipe(snapshot)
        speaker = icc.speaker_recipe(charger)
        self.assertEqual([len(r["operations"]) for r in (plain, snapshot, charger, speaker)],
                         [43, 44, 45, 47])
        self.assertEqual(speaker["operations"][:45], charger["operations"])
        self.assertEqual(speaker["config"], charger["config"])
        for bad in (plain, snapshot, speaker):
            with self.assertRaises(icc.ContractError):
                icc.speaker_recipe(bad)
        for cut in (45, 46):
            with self.assertRaises(icc.ContractError):
                icc.l3_diagnostic_selected({**speaker, "operations": speaker["operations"][:cut]})
        for op in speaker["operations"][-2:]:
            data = icc.input_bytes(op["input"], speaker)
            self.assertEqual(icc.patch_paths(data), [op["target_identity"]["target"]])
        speaker["operations"][-1]["input"]["sha256"] = "0" * 64
        with self.assertRaises(icc.ContractError):
            icc.pm8150b_charger_selected(speaker)

    def test_actual_source_receipt_is_not_a_platform_receipt(self):
        producer = icc.source_identity()
        source, identity = icc.qualified_preflight(
            receipt, producer, l3_memory_snapshot=True, pm8150b_charger=True, speaker=True)
        self.assertEqual(len(source["operations"]), 47)
        with self.assertRaises(icc.ContractError):
            icc.qualified_preflight(receipt, producer, l3_memory_snapshot=True, pm8150b_charger=True)
        fields = {key: source[key] for key in
                  ("producer", "speaker_profile", "diagnostic_profile", "charger_profile")}
        fields.update(source_only_preflight=identity,
                      source_only_inventory_sha256=source["target_inventory_sha256"])
        cohort.verify_inputs(icc, fields, receipt)
        for name in ("speaker_profile", "source_only_preflight", "source_only_inventory_sha256"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                cohort.verify_inputs(icc, {**fields, name: "wrong"}, receipt)

    def test_changed_operations_fail_before_build(self):
        # Change the in-memory receipt only. Retained target files stay genuine.
        read = icc.regular_bytes
        for path in (("operations", 45, "effective_sha256"),
                     ("operations", 46, "completed"), ("speaker_profile",)):
            value = json.loads(read(receipt))
            item = value
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = False

            def changed(file, *args):
                return icc.json_bytes(value) if file == receipt else read(file, *args)

            with self.subTest(path=path), patch.object(icc, "regular_bytes", changed), \
                    self.assertRaises(icc.ContractError):
                icc.qualified_preflight(receipt, icc.source_identity(), l3_memory_snapshot=True,
                                        pm8150b_charger=True, speaker=True)

    def test_config_has_all_modular_providers(self):
        values = icc.parse_config((receipt.parent / "baseline.config").read_bytes())
        names = ("QCOM_Q6V5_PAS QCOM_PD_MAPPER QRTR_SMD QCOM_APR PINCTRL_SM8250_LPASS_LPI "
                 "SND_SOC_SM8250 SND_SOC_TFA98XX").split()
        names += ["SND_SOC_QDSP6_" + name for name in
                  "CORE AFE AFE_DAI AFE_CLOCKS ASM ASM_DAI ADM ROUTING".split()]
        self.assertEqual(len(names), len(cohort.AUDIO_ROOTS) + 1)
        for name in names:
            self.assertEqual(values.get("CONFIG_" + name), "m", name)

    def test_manifest_requires_complete_roots_and_three_guard_markers(self):
        # Test only the post-seal classifier, not CMS/ELF verification or playback.
        with tempfile.TemporaryDirectory() as temp, patch.object(
                icc, "module_signature", side_effect=lambda data: (data, b"")):
            stage = Path(temp)
            root = stage / "lib/modules/example/kernel"
            root.mkdir(parents=True)
            paths = {"kernel/" + name + ".ko": {"name": name}
                     for name in cohort.AUDIO_ROOTS | {cohort.CODEC}}
            codec = "kernel/" + cohort.CODEC + ".ko"
            stub = {"modules": paths, "module_roots": sorted(cohort.AUDIO_ROOTS),
                    "release": "example", "module_load_order": list(paths)}
            for missing in (None, *cohort.GUARDS):
                data = b"\0".join(m for m in cohort.GUARDS if m != missing)
                (root / Path(codec).name).write_bytes(data)
                paths[codec]["sha256"] = hashlib.sha256(data).hexdigest()
                if missing is not None:
                    with self.assertRaisesRegex(ValueError, "MTP guard"):
                        cohort.diagnostic_manifest(icc, stage, stub)
                    continue
                result = cohort.diagnostic_manifest(icc, stage, stub)
                self.assertFalse(result["automatic_loading"])
                self.assertFalse(result["playback_verified"])
                self.assertNotIn("module_load_order", result)
                for path in paths:
                    bad = copy.deepcopy(stub)
                    del bad["modules"][path]
                    with self.assertRaisesRegex(ValueError, "incomplete"):
                        cohort.diagnostic_manifest(icc, stage, bad)


if __name__ == "__main__":
    producer, receipt = (Path(value).resolve() for value in sys.argv[1:])
    cohort.check_tree(producer, cohort.PRODUCER_TREE)
    sys.path.insert(0, str(producer / "scripts/research/build"))
    import icc_kernel_bundle as icc
    unittest.main(argv=[sys.argv[0]], verbosity=2)
