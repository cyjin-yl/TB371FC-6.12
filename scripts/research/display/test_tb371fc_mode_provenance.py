#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test provenance decisions and optionally compile three exact callback snippets."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from tb371fc_mode_provenance import evaluate, parse_mode, verify_tree


def mode(hz, clock_delta=0):
    vfp = {30: 6176, 60: 2076, 120: 26, 144: 26}[hz]
    vs = 1840 + vfp
    vt = vs + 184
    clock = 3490 * vt * hz // 1000 + clock_delta
    return f'"2944x1840": {hz} {clock} 2944 3346 3370 3490 1840 {vs} {vs + 2} {vt} 0x40 0x0 skew_scan=0,0'


def sample(hz=144, host_rc=0, peer_rc=0, peer=0, adj=None, startup=120):
    s, a = mode(hz), mode(hz) if adj is None else adj
    pair = f"selected={s} adjusted={a}"
    return [
        f"TB371FC_MODE_SET master=1 peer={peer} host_rc={host_rc} peer_rc={peer_rc} {pair}",
        f"TB371FC_MODE_PRE source=new-crtc active=1 enable=1 {pair}",
        f"TB371FC_MODE_PANEL origin=probe hz={startup} links=2",
    ]


class EvidenceTest(unittest.TestCase):
    def test_separate_stages(self):
        r = evaluate(sample())
        self.assertEqual(r["verdict"], "host-and-bridge-proven-panel-probe-only")
        self.assertTrue(r["new_atomic_mode_before_panel"])
        self.assertTrue(r["two_host_copies_ok"])
        self.assertEqual(r["adjusted_exact_table_hz"], 144)
        self.assertEqual(r["startup_selector_hz"], 120)
        self.assertFalse(r["same_b3_class"])

    def test_b3_classes_do_not_prove_mode_equivalence(self):
        r = evaluate(sample(60))
        self.assertTrue(r["same_b3_class"])
        self.assertEqual(r["startup_selector_hz"], 120)
        self.assertEqual(r["panel_selector_origin"], "probe")
        self.assertNotEqual(parse_mode(mode(60)), parse_mode(mode(120)))

    def test_each_asymmetric_host_failure(self):
        for statuses in ((-12, 0), (0, -12), (-12, -12)):
            with self.subTest(statuses=statuses):
                r = evaluate(sample(host_rc=statuses[0], peer_rc=statuses[1]))
                self.assertTrue(r["adjusted_at_host_entry"])
                self.assertTrue(r["new_atomic_mode_before_panel"])
                self.assertFalse(r["two_host_copies_ok"])
                self.assertEqual(r["verdict"], "host-copy-failure-or-missing-link")

    def test_missing_peer_or_colliding_link(self):
        for peer in (-1, 1):
            self.assertFalse(evaluate(sample(peer=peer))["two_host_copies_ok"])

    def test_active_is_not_provenance(self):
        r = evaluate([], active=parse_mode(mode(144)))
        self.assertFalse(r["adjusted_at_host_entry"])
        self.assertIsNone(r["two_host_copies_ok"])
        self.assertFalse(r["new_atomic_mode_before_panel"])
        self.assertEqual(r["independent_active_readback"]["printed_hz"], 144)
        self.assertEqual(r["verdict"], "inconclusive")

    def test_missing_or_old_state(self):
        for bad in ("TB371FC_MODE_PRE source=missing",
                    sample()[1].replace("source=new-crtc", "source=old-crtc")):
            lines = sample()
            lines[1] = bad
            r = evaluate(lines, active=parse_mode(mode(144)))
            self.assertTrue(r["two_host_copies_ok"])
            self.assertFalse(r["new_atomic_mode_before_panel"])
            self.assertEqual(r["verdict"], "inconclusive")

    def test_same_clock_wrong_timing_and_stale_state(self):
        lines = sample(60)
        lines[1] = sample(120)[1]
        r = evaluate(lines)
        self.assertTrue(r["two_host_copies_ok"])
        self.assertFalse(r["new_atomic_mode_before_panel"])
        self.assertEqual(r["verdict"], "inconclusive")

    def test_older_or_missing_prepare_does_not_get_substituted(self):
        lines = sample()
        for seq in ([lines[1], lines[0], lines[2]], lines[:-1], lines[1:],
                    [lines[0], lines[1].replace("active=1", "active=0"), lines[2]]):
            r = evaluate(seq, active=parse_mode(mode(144)))
            self.assertFalse(r["new_atomic_mode_before_panel"])
            self.assertEqual(r["verdict"], "inconclusive")

    def test_duplicate_commit(self):
        lines = sample()
        r = evaluate(lines[:1] + sample(60)[:1] + lines[1:])
        self.assertIn("ambiguous", r["reason"])
        self.assertEqual(r["verdict"], "inconclusive")

    def test_unknown_adjustment_never_guesses_table(self):
        r = evaluate(sample(144, adj=mode(144, clock_delta=1)))
        self.assertTrue(r["new_atomic_mode_before_panel"])
        self.assertIsNone(r["adjusted_exact_table_hz"])
        self.assertIsNone(r["same_b3_class"])

    def test_forged_panel_origin(self):
        lines = sample()
        lines[2] = lines[2].replace("origin=probe", "origin=atomic")
        self.assertEqual(evaluate(lines)["verdict"], "inconclusive")

    def test_one_link_panel(self):
        lines = sample()
        lines[2] = lines[2].replace("links=2", "links=1")
        self.assertEqual(evaluate(lines)["verdict"], "inconclusive")


def fixed_source_callbacks(tree):
    verify_tree(tree, "diagnostic")
    callbacks = {
        "drivers/gpu/drm/msm/dsi/dsi_manager.c": "dsi_mgr_bridge_mode_set",
        "drivers/gpu/drm/panel/panel-novatek-nt36523.c": "nt36523_prepare",
        "drivers/gpu/drm/bridge/panel.c": "panel_bridge_atomic_pre_enable",
    }
    fragments = []
    for path, symbol in callbacks.items():
        source = (tree / path).read_text()
        body = re.search(rf"^static (?:int|void) {symbol}\([^;]*?\n\{{.*?^\}}",
                         source, flags=re.M | re.S)
        if body is None:
            raise ValueError(f"fixed callback missing: {symbol}")
        fragments.append(body.group(0))
    with tempfile.TemporaryDirectory(prefix="tb371fc-mode-callback-host-") as d:
        work = Path(d)
        (work / "drm-mode-provenance.inc").write_text("\n\n".join(fragments))
        seed = Path(__file__).with_name("fixtures") / "tb371fc_mode_provenance_host.c"
        stub = work / "mode-host"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", d, str(seed), "-o", str(stub)], check=True)
        expected = {
            "60": "host-and-bridge-proven-panel-probe-only",
            "144": "host-and-bridge-proven-panel-probe-only",
            "host-fail": "host-copy-failure-or-missing-link",
            "peer-fail": "host-copy-failure-or-missing-link",
            "no-peer": "host-copy-failure-or-missing-link",
            "no-new-crtc": "inconclusive",
            "self-refresh": "inconclusive",
            "other-board": "inconclusive",
            # Approval of callsite order does not say whether prepare succeeds.
            "init-fail": "host-and-bridge-proven-panel-probe-only",
            "power-fail": "host-and-bridge-proven-panel-probe-only",
        }
        for case, verdict in expected.items():
            lines = subprocess.check_output([str(stub), case], text=True).splitlines()
            r = evaluate(lines)
            if r["verdict"] != verdict:
                raise ValueError(f"{case}: {r}")
            if case == "other-board" and lines:
                raise ValueError("diagnostic leaked to the other board")
    print(f"PASS: {len(expected)} exact debug callsite fixtures; mock host and power call order retained")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostic-tree", type=Path,
                        help="also compile the observed callbacks from three exact, patched files")
    a = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceTest)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        return 1
    if a.diagnostic_tree is not None:
        fixed_source_callbacks(a.diagnostic_tree)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
