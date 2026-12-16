#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host gates for the combined source receipt, compiled DTBs and module policy."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import input_audio_cohort as combo
import speaker_cohort as speaker


class Integration(unittest.TestCase):
    def test_static_source_selection_and_passive_pen(self):
        plain = icc.load_recipe()
        charger = icc.pm8150b_charger_recipe(icc.l3_diagnostic_recipe(plain, memory_snapshot=True))
        audio = icc.speaker_recipe(charger)
        selected = icc.input_audio_recipe(audio)
        self.assertEqual([len(r["operations"]) for r in (plain, charger, audio, selected)], [43, 45, 47, 48])
        self.assertEqual(selected["operations"][:-1], audio["operations"])
        self.assertEqual(selected["config"], audio["config"])
        for bad in (plain, charger, selected):
            with self.assertRaises(icc.ContractError):
                icc.input_audio_recipe(bad)
        prepared, _ = combo.preflight(icc, receipt)
        self.assertEqual(prepared["operations"][-1]["sequence"], 48)
        with self.assertRaises(icc.ContractError):
            icc.qualified_preflight(receipt, icc.source_identity(), l3_memory_snapshot=True,
                                    pm8150b_charger=True, speaker=True)
        pen = (receipt.parent / "linux-6.12.114/drivers/input/touchscreen/nt36523/nt36xxx.c").read_text()
        self.assertIn("static int tb371fc_pen_version = -1;", pen)

    def test_compiled_dtbs_reject_accidental_probe(self):
        for layer, status in combo.VARIANTS:
            dtb = dtb_dir / (combo.PREFIX + layer + "-diag-6.12.dtb")
            self.assertEqual(combo.validate_dt(dtb, status)["adsp"], status)
            with tempfile.TemporaryDirectory() as temporary:
                candidate = Path(temporary) / "unsafe.dtb"
                for label in ("pm8150b_charger", "tfa9894_pri_l", "i2c15", "sound"):
                    with self.subTest(layer=layer, label=label):
                        shutil.copyfile(dtb, candidate)
                        path = subprocess.check_output(["fdtget", "-t", "s", dtb, "/__symbols__", label],
                                                       text=True).strip()
                        subprocess.run(["fdtput", "-t", "s", candidate, path, "status", "okay"], check=True)
                        with self.assertRaisesRegex(ValueError, label):
                            combo.validate_dt(candidate, status)

    def test_quarantine_removes_both_from_the_indexed_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            modules = stage / "lib/modules/demo"
            (modules / "kernel").mkdir(parents=True)
            fake = {"kernel/" + name + ".ko": {"name": name}
                    for name in sorted(combo.MANUAL_ONLY | {"gpi"})}
            (modules / "modules.builtin").write_text("")
            (modules / "modules.order").write_text("\n".join(fake) + "\n")
            (modules / "modules.dep").write_text("".join(name + ":\n" for name in fake))
            for name in fake:
                (modules / name).write_bytes(b"test fixture, not a module\n")
            manifest = {"modules": fake, "release": "demo",
                        "dependency_order": list(fake), "module_roots": sorted(combo.MANUAL_ONLY | {"gpi"})}

            def simulate_depmod(*args, **kwargs):
                self.assertEqual(args[0], ["depmod", "--basedir", stage, "demo"])
                self.assertTrue(kwargs["check"])
                (modules / "modules.dep").write_text("kernel/gpi.ko:\n")
                (modules / "modules.alias").write_text("alias platform:geni-dma gpi\n")

            with patch.object(combo.subprocess, "run", side_effect=simulate_depmod):
                combo.quarantine(stage, manifest)
            self.assertEqual(manifest["module_roots"], ["gpi"])
            self.assertEqual(len(manifest["manual_only_modules"]), 2)
            self.assertEqual(list(modules.glob("kernel/*.ko")), [modules / "kernel/gpi.ko"])
            self.assertEqual((modules / "modules.order").read_text(), "kernel/gpi.ko\n")
            self.assertNotIn("dependency_order", manifest)

    def test_quarantine_refuses_a_required_manual_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            modules = stage / "lib/modules/demo"
            modules.mkdir(parents=True)
            charge, codec = "kernel/charge.ko", "kernel/codec.ko"
            (modules / "modules.dep").write_text(
                f"{charge}:\n{codec}:\nkernel/active.ko: {codec}\n")
            manifest = {"modules": {charge: {"name": combo.CHARGER}, codec: {"name": speaker.CODEC},
                                    "kernel/active.ko": {"name": "active"}}, "release": "demo"}
            with self.assertRaisesRegex(ValueError, "depend on a manual-only"):
                combo.quarantine(stage, manifest)
            self.assertFalse((stage / "manual-only").exists())


if __name__ == "__main__":
    root, receipt, dtb_dir = (Path(p).resolve() for p in sys.argv[1:])
    icc = combo.producer(root)
    unittest.main(argv=[sys.argv[0]], verbosity=2)
