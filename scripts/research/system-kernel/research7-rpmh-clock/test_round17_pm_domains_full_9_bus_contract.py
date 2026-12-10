#!/usr/bin/env python3
"""Unit tests for the Round 17 PM-domain and full-9-bus QEMU receipts."""

from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import round11_build_qemu_smoke_validators as r11
import round17_pm_domains_full_9_bus_validators as val


class TestRound17Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = val.CONTRACT_PATH.read_text(encoding="utf-8")
        self.contract = json.loads(self.raw)

    def test_real_receipts_validate(self) -> None:
        r11.check_sanitized(self.raw, str(val.CONTRACT_PATH))
        report = val.validate_round17_contract(self.contract, val.REPO_ROOT)
        self.assertEqual(report["deliverables_verified"], 11)
        self.assertEqual(report["board_config"]["pm_config_options"], 6)
        self.assertEqual(report["modules"]["signed_module_count"], 15)
        self.assertEqual(report["modules"]["initramfs_module_count"], 15)
        self.assertEqual(report["kernel_image"]["sha256"], "f43cf4aed1fbd5e9152b8dd31bb42c3c6be5501df024726eb386aa3b275ddddd")
        self.assertEqual(report["qemu"]["adapters"], val.EXPECTED_ADAPTERS)
        self.assertEqual(report["qemu"]["modules_loaded"], 15)
        self.assertEqual(report["qemu"]["taint"], 0)

    def test_rejects_overclaims(self) -> None:
        for flag in self.contract["scope_flags"]:
            if flag == "full_9_bus_i2c_companion_probe_completed_in_qemu":
                continue
            bad = copy.deepcopy(self.contract)
            bad["scope_flags"][flag] = True
            with self.assertRaisesRegex(ValueError, "no overclaim"):
                val.validate_round17_contract(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["scope_flags"]["full_9_bus_i2c_companion_probe_completed_in_qemu"] = False
        with self.assertRaisesRegex(ValueError, "no overclaim"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_rejects_missing_pm_config_and_wrong_log_hash(self) -> None:
        bad = copy.deepcopy(self.contract)
        bad["full_9_bus_probe_receipt"]["serial_log_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "serial log hash"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_rejects_initramfs_hash_and_companion_count_tampering(self) -> None:
        bad = copy.deepcopy(self.contract)
        bad["initramfs_receipt"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "initramfs whole-archive"):
            val.validate_round17_contract(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["full_9_bus_probe_receipt"]["companion_device_count"] = 11
        with self.assertRaisesRegex(ValueError, "companion count"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_rejects_kernel_image_hash_or_payload_tampering(self) -> None:
        bad = copy.deepcopy(self.contract)
        bad["kernel_image_receipt"]["compressed_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "kernel Image compressed bytes/SHA-256"):
            val.verify_kernel_image_receipt(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["kernel_image_receipt"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "kernel Image uncompressed bytes/SHA-256"):
            val.verify_kernel_image_receipt(bad, val.REPO_ROOT)
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-image-") as td:
            root = pathlib.Path(td)
            rel = self.contract["kernel_image_receipt"]["path"]
            path = root / rel
            path.parent.mkdir(parents=True)
            payload = bytearray(val.KERNEL_IMAGE_PATH.read_bytes())
            payload[-1] ^= 1
            path.write_bytes(payload)
            with self.assertRaisesRegex(ValueError, "kernel Image compressed bytes/SHA-256"):
                val.verify_kernel_image_receipt(self.contract, root)

    def test_rejects_module_tsv_bytes_or_hash_mismatch(self) -> None:
        original_rows = (val.REPO_ROOT / "docs/research/2026-12-09/evidence/round17-modules.tsv").read_text(encoding="utf-8").splitlines()
        for field_index in (1, 2):
            with self.subTest(field=("bytes", "sha256")[field_index - 1]):
                with tempfile.TemporaryDirectory(prefix="tb371fc-r17-modules-") as td:
                    root = pathlib.Path(td)
                    evidence = root / "docs/research/2026-12-09/evidence"
                    evidence.mkdir(parents=True)
                    (evidence / "round17-initramfs.cpio.gz").write_bytes(val.INITRAMFS_PATH.read_bytes())
                    rows = list(original_rows)
                    fields = rows[1].split("\t")
                    fields[field_index] = str(int(fields[1]) + 1) if field_index == 1 else "0" * 64
                    rows[1] = "\t".join(fields)
                    (evidence / "round17-modules.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "bytes/SHA-256 mismatch"):
                        val.verify_module_receipt(self.contract, root)

    def test_rejects_runtime_hash_and_contract_metadata_tampering(self) -> None:
        bad = copy.deepcopy(self.contract)
        bad["deliverable_sha256"]["docs/research/2026-12-09/evidence/round17-pm-runtime.log"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            val.validate_round17_contract(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["base_commit"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "base_commit"):
            val.validate_round17_contract(bad, val.REPO_ROOT)
        bad = copy.deepcopy(self.contract)
        bad["qemu_artifact"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "qemu_artifact metadata"):
            val.validate_round17_contract(bad, val.REPO_ROOT)

    def test_live_serial_path_uses_same_semantic_checks(self) -> None:
        report = val.verify_qemu_receipts(
            self.contract,
            val.REPO_ROOT,
            live_serial_path=val.SERIAL_PATH,
        )
        self.assertEqual(report["adapters"], val.EXPECTED_ADAPTERS)
        self.assertEqual(report["modules_loaded"], 15)

    def test_live_runtime_comparison_ignores_only_timestamps(self) -> None:
        text = val.SERIAL_PATH.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-live-") as td:
            path = pathlib.Path(td) / "serial.log"
            path.write_text(re.sub(r"\[    4\.658067\]", "[ 9999.000000]", text, count=1), encoding="utf-8")
            report = val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)
            self.assertEqual(report["modules_loaded"], 15)
            path.write_text(text.replace("vreg_s4a_1p8: Setting", "vreg_s4a_1p8: Corrupted", 1), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "runtime evidence"):
                val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)

    def test_rejects_serial_with_removed_companions_and_rewritten_count(self) -> None:
        text = val.SERIAL_PATH.read_text(encoding="utf-8")
        companion_names = set(re.findall(r"TB371FC_R17_CLASS i2c-device ([0-9]+-[0-9a-f]{4})\s*$", text, re.MULTILINE))
        self.assertEqual(len(companion_names), 12)
        for name in sorted(companion_names)[:4]:
            text = re.sub(rf"^.*TB371FC_R17_CLASS i2c-device {name}\s*$\n?", "", text, flags=re.MULTILINE)
        text = text.replace("TB371FC_R17_I2C_DEVICE_COUNT=21", "TB371FC_R17_I2C_DEVICE_COUNT=17")
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-companions-") as td:
            path = pathlib.Path(td) / "serial.log"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Expected 12 companion devices"):
                val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)

    def test_rejects_runtime_deferred_line_even_with_updated_hash(self) -> None:
        serial_rel = self.contract["full_9_bus_probe_receipt"]["serial_log_path"]
        runtime_rel = self.contract["pm_rpmh_regulator_receipt"]["runtime_evidence"]
        serial = (val.REPO_ROOT / serial_rel).read_text(encoding="utf-8")
        runtime = (val.REPO_ROOT / runtime_rel).read_text(encoding="utf-8")
        runtime += "/soc@0/rsc@18200000: probe deferred (-517)\n"
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-runtime-") as td:
            root = pathlib.Path(td)
            (root / serial_rel).parent.mkdir(parents=True)
            (root / serial_rel).write_text(serial, encoding="utf-8")
            (root / runtime_rel).write_text(runtime, encoding="utf-8")
            contract = copy.deepcopy(self.contract)
            contract["deliverable_sha256"][runtime_rel] = val.hashlib.sha256(runtime.encode()).hexdigest()
            with self.assertRaisesRegex(ValueError, "runtime evidence is not a subset"):
                val.verify_qemu_receipts(contract, root, live_serial_path=root / serial_rel)

    def test_rejects_added_i2c_disable_and_obsolete_pdc_mapping(self) -> None:
        overlay = val.QEMU_DTS_PATH.read_text(encoding="utf-8")
        base = (val.QEMU_DTS_PATH.parent / "sm8250-lenovo-tb371fc-round16-qemu-full-probe-6.12.dts").read_text(encoding="utf-8")
        run_sh = (val.REPO_ROOT / val.RUN_SH_PATH.relative_to(val.REPO_ROOT)).read_text(encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must not disable required I2C adapter"):
            val.verify_qemu_overlay_text(overlay + '\n&i2c19 { status = "disabled"; };\n', base, run_sh)
        with self.assertRaisesRegex(ValueError, "obsolete 0x4000-byte mapping"):
            val.verify_qemu_overlay_text(overlay.replace("0x30000", "0x4000"), base, run_sh)

    def test_rejects_false_ktz8866_binding_claim(self) -> None:
        text = val.SERIAL_PATH.read_text(encoding="utf-8")
        text += "tb371fc_ktz8866 5-0011: registered primary TB371FC backlight half\n"
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-ktz-") as td:
            path = pathlib.Path(td) / "serial.log"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must not claim a registered backlight"):
                val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)

    def test_board_config_delta_rejects_unrelated_edits(self) -> None:
        base = subprocess.check_output(
            ["git", "-C", str(val.REPO_ROOT), "show", f"{val.BASE_COMMIT}:mainline-port/tb371fc-arch.config"],
            text=True,
        )
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-config-") as td:
            root = pathlib.Path(td)
            path = root / "mainline-port/tb371fc-arch.config"
            path.parent.mkdir(parents=True)
            path.write_text(base + val.board_provenance.PM_CONFIG_BLOCK + "CONFIG_UNRELATED=y\n", encoding="utf-8")
            with mock.patch.object(val.board_provenance.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, stdout=base, stderr="")
                with self.assertRaisesRegex(ValueError, "only append"):
                    val.board_provenance.verify_round17_board_config_delta(root)
            path.write_text((base + val.board_provenance.PM_CONFIG_BLOCK).replace("CONFIG_ARCH_QCOM=y\n", "", 1), encoding="utf-8")
            with mock.patch.object(val.board_provenance.subprocess, "run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, stdout=base, stderr="")
                with self.assertRaisesRegex(ValueError, "only append"):
                    val.board_provenance.verify_round17_board_config_delta(root)

    def test_provenance_anchors_cover_pr62_through_pr76(self) -> None:
        self.assertEqual(len(val.ADD_ONLY_ANCHORS), 15)
        self.assertEqual(val.ADD_ONLY_ANCHORS[-1], ("PR #76", "f6c1ef42ad0f8e8e35146557874106347e7b5ede"))

    def test_dtb_builder_requires_uapi_input_event_code_symlink_target(self) -> None:
        workflow = (val.REPO_ROOT / ".github/workflows/round17-pm-domains-full-9-bus-qemu-probe.yml").read_text(encoding="utf-8")
        self.assertIn("linux-6.12.114/include/uapi/linux \\", workflow)
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-dtb-inputs-") as td:
            root = pathlib.Path(td)
            linux = root / "linux-6.12.114"
            qcom = linux / "arch/arm64/boot/dts/qcom"
            qcom.mkdir(parents=True)
            (qcom / "sm8250.dtsi").write_text("/dts-v1/;\n", encoding="utf-8")
            dtc = linux / "scripts/dtc/dtc"
            dtc.parent.mkdir(parents=True)
            dtc.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
            dtc.chmod(0o755)
            bindings = linux / "include/dt-bindings/input"
            bindings.mkdir(parents=True)
            (bindings / "linux-event-codes.h").symlink_to("../../uapi/linux/input-event-codes.h")
            env = os.environ.copy()
            env.update(
                LINUX_SRC=str(linux),
                OUTPUT_DTB=str(root / "out.dtb"),
                DTC=str(dtc),
            )
            proc = subprocess.run(
                ["bash", str(HERE / "round17-build-dtb.sh")],
                cwd=val.REPO_ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("missing Linux UAPI input-event-codes.h", proc.stderr)

    def test_live_runtime_comparison_normalizes_only_trailing_whitespace(self) -> None:
        text = val.SERIAL_PATH.read_text(encoding="utf-8")
        # Linux preserves the runner's historical trailing command-line space,
        # and QEMU's live serial backend emits CRLF rather than the checked-in
        # receipt's LF line endings.
        text = text.replace("clk_disable_unused\n", "clk_disable_unused \n", 1)
        # dump_line_file() can leave the sysfs value's trailing space before
        # the receipt newline; it is formatting, not a failed status value.
        text = text.replace("TB371FC_R17_CTN730_PSY_STATUS=Discharging\n", "TB371FC_R17_CTN730_PSY_STATUS=Discharging \n", 1)
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-whitespace-") as td:
            path = pathlib.Path(td) / "serial.log"
            path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            report = val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)
            self.assertEqual(report["modules_loaded"], 15)
            # Internal whitespace and all non-whitespace content remain exact.
            text = text.replace("clk_disable_unused \n", "clk_disable_unused  loglevel=6\n", 1)
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "runtime evidence is not a subset"):
                val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)

    def test_rejects_failed_smb1396_or_ctn730_readbacks(self) -> None:
        text = val.SERIAL_PATH.read_text(encoding="utf-8")
        cases = (
            ("TB371FC_R17_SMB1396 rc=2 id=0x0901", "TB371FC_R17_SMB1396 rc=2 id=0x0000", "SMB1396 readback"),
            ("TB371FC_R17_SMB1396 rc=2 id=0x0901", "TB371FC_R17_SMB1396 rc=2", "SMB1396 readback"),
            ("TB371FC_R17_CTN730_PSY_STATUS=Discharging", "TB371FC_R17_CTN730_PSY_STATUS=(err -5)", "CTN730 power-supply status"),
        )
        for old, new, error in cases:
            with self.subTest(receipt=new):
                mutated = text.replace(old, new, 1)
                self.assertNotEqual(mutated, text)
                with tempfile.TemporaryDirectory(prefix="tb371fc-r17-peripheral-") as td:
                    path = pathlib.Path(td) / "serial.log"
                    path.write_text(mutated, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        val.verify_qemu_receipts(self.contract, val.REPO_ROOT, live_serial_path=path)

    def test_qemu_runner_rejects_non_executable_artifact(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tb371fc-r17-exec-") as td:
            root = pathlib.Path(td)
            qemu = root / "qemu-system-aarch64"
            qemu.write_bytes(b"not executable\n")
            qemu.chmod(0o644)
            paths = []
            for name in ("Image", "probe.dtb", "initramfs.cpio.gz"):
                path = root / name
                path.write_bytes(b"placeholder\n")
                paths.append(path)
            env = os.environ.copy()
            env.update(
                QEMU_BINARY=str(qemu),
                KERNEL_IMAGE=str(paths[0]),
                QEMU_DTB=str(paths[1]),
                INITRAMFS=str(paths[2]),
                SERIAL_LOG=str(root / "serial.log"),
            )
            proc = subprocess.run(
                ["bash", str(HERE / "round17-qemu-run.sh")],
                cwd=val.REPO_ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("QEMU binary is not executable", proc.stderr)

    def test_ci_qualifies_qemu_dependencies_and_restores_execute_bit(self) -> None:
        workflow = (val.REPO_ROOT / ".github/workflows/round17-pm-domains-full-9-bus-qemu-probe.yml").read_text(encoding="utf-8")
        self.assertIn("sudo apt-get install -y libfdt1", workflow)
        self.assertIn('chmod 0755 "$artifact_dir/qemu-build/qemu-system-aarch64"', workflow)
        self.assertIn('test -x "$artifact_dir/qemu-build/qemu-system-aarch64"', workflow)
        self.assertIn("unresolved shared libraries", workflow)
        self.assertLess(workflow.index("sha256sum -c -", workflow.index("qemu-build/qemu-system-aarch64")), workflow.index("chmod 0755"))

    def test_binary_attributes_are_scoped_to_new_evidence_file(self) -> None:
        root = val.REPO_ROOT
        nested = root / "docs/research/2026-12-09/evidence/.gitattributes"
        self.assertTrue(nested.is_file())
        attrs = nested.read_text(encoding="utf-8")
        self.assertIn("round17-Image.xz binary", attrs)
        self.assertIn("round17-initramfs.cpio.gz binary", attrs)
        root_attrs = (root / ".gitattributes").read_text(encoding="utf-8")
        self.assertNotIn("round17-Image.xz", root_attrs)
        self.assertNotIn("round17-initramfs.cpio.gz", root_attrs)
        for name in ("round17-Image.xz", "round17-initramfs.cpio.gz"):
            got = subprocess.check_output(
                ["git", "-C", str(root), "check-attr", "binary", "--", f"docs/research/2026-12-09/evidence/{name}"],
                text=True,
            )
            self.assertIn(": binary: set", got)

    def test_readme_separates_boot_probe_and_pm_and_cites_receipts(self) -> None:
        self.assertTrue(val.README_PATH.is_file())
        readme = val.README_PATH.read_text(encoding="utf-8")
        r11.check_sanitized(readme, str(val.README_PATH))
        for token in (
            "CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y",
            "round17-config-pm.log",
            "round17-pm-runtime.log",
            "round17-qemu-tb371fc-full-9-bus-serial.log",
            "round17-modules.tsv",
            "round17-initramfs.cpio.gz",
            "round17-Image.xz",
            "round17-build-receipts.log",
            "15/15",
            "9/9",
            "MM8013_NOT_MODELED",
            "不表示十二个 companion 全部绑定成功",
            "18200000.rsc",
            "rpmh-profile=reference",
            "epss_l3",
            "boot-collapsed-reference=off",
            "device_flashed_or_modified: false",
            "booted_on_physical_tb371fc: false",
        ):
            self.assertIn(token, readme)


def main() -> int:
    if "--verify-git-add-only" in sys.argv:
        val.verify_git_provenance(val.REPO_ROOT)
        print("OK: Round 17 add-only provenance verified (PR #62 through PR #76)")
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRound17Contract)
    result = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
