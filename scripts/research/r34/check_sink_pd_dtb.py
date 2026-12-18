#!/usr/bin/env python3
"""Check an offline TB371FC DTB; never enable or probe charging hardware."""
from pathlib import Path
import argparse
import subprocess
import unittest


def validate(get, children, port, vbus, pump=None):
    """Validate only the inactive staging contract, not electrical readiness."""
    def need(condition, description):
        if not condition:
            raise ValueError(description)

    need("qcom,pm8150b-typec" in get(port, "compatible").split(),
         "not the PM8150B Type-C port")
    need([int(cell, 16) for cell in get(port, "reg", "x").split()] == [0x1500, 0x1700],
         "expected PM8150B CC and PD PHY register windows")
    need(get(port, "status") == "disabled",
         "Type-C/TCPM must remain explicitly disabled")
    need("qcom,pm8150b-vbus-reg" in get(vbus, "compatible").split(),
         "not the PM8150B VBUS regulator")
    need(get(vbus, "status") == "disabled",
         "VBUS source must remain explicitly disabled")
    connector = port + "/connector"
    need("usb-c-connector" in get(connector, "compatible").split(),
         "not a USB-C connector")
    need(get(connector, "power-role") == "sink",
         "connector must declare the sink role only")
    need(not get(connector, "source-pdos", "x") and
         not get(connector, "sink-pdos", "x") and
         not get(connector, "op-sink-microwatt", "x"),
         "source/contract limits or PPS values must not be staged")
    need(not any(name.split('@', 1)[0] == 'capabilities' for name in children(connector)),
         "nested PD capabilities are forbidden in inactive staging")
    if pump:
        need("qcom,smb1396-div2-cp-master" in get(pump, "compatible").split(),
             "not the known TB371FC charge pump")
        need(get(pump, "status") == "disabled", "charge pump must remain disabled")


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.fields = {
            ("p", "compatible"): "qcom,pm8150b-typec",
            ("p", "reg"): "1500 1700",
            ("p", "status"): "disabled",
            ("p/connector", "power-role"): "sink",
            ("p/connector", "compatible"): "usb-c-connector",
            ("v", "compatible"): "qcom,pm8150b-vbus-reg",
            ("v", "status"): "disabled",
            ("pump", "compatible"): "qcom,smb1396-div2-cp-master",
            ("pump", "status"): "disabled",
        }

    def get(self, node, prop, fmt="s"):
        return self.fields.get((node, prop), "")

    def children(self, node):
        self.assertEqual(node, "p/connector")
        return ["ports"]

    def test_passive_staging_only(self):
        validate(self.get, self.children, "p", "v", "pump")

    def test_no_nested_pd_capability_policy(self):
        for node in ("capabilities", "capabilities@0"):
            with self.subTest(node=node):
                with self.assertRaisesRegex(ValueError, "nested PD capabilities"):
                    validate(self.get, lambda _: ["ports", node], "p", "v", "pump")

    def test_failed_child_enumeration_is_not_absence(self):
        def children(_):
            raise subprocess.CalledProcessError(1, "fdtget")
        with self.assertRaises(subprocess.CalledProcessError):
            validate(self.get, children, "p", "v", "pump")

    def test_forbidden_or_missing_values_rejected(self):
        for key, value in (
            (("p", "status"), ""), (("p", "status"), "okay"),
            (("p", "reg"), "1500 1600"), (("v", "status"), "okay"),
            (("p/connector", "power-role"), "dual"),
            (("p/connector", "compatible"), ""),
            (("p/connector", "source-pdos"), "1"),
            (("p/connector", "sink-pdos"), "1"),
            (("p/connector", "op-sink-microwatt"), "1"),
            (("pump", "status"), "okay"),
        ):
            with self.subTest(key=key, value=value):
                old = self.fields.get(key, "")
                self.fields[key] = value
                with self.assertRaises(ValueError):
                    validate(self.get, self.children, "p", "v", "pump")
                self.fields[key] = old


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--self-test", action="store_true")
    cli.add_argument("--dtb", type=Path)
    cli.add_argument("--port")
    cli.add_argument("--vbus")
    cli.add_argument("--pump")
    args = cli.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner().run(
            unittest.defaultTestLoader.loadTestsFromTestCase(ContractTests)).wasSuccessful() else 1
    if (not args.dtb or not args.port or not args.vbus or
            not args.dtb.is_file() or not args.dtb.name.endswith(".dtb")):
        cli.error("built offline .dtb and --port/--vbus node paths are required")
    with args.dtb.open("rb") as src:
        if src.read(4) != bytes.fromhex("d00dfeed"):
            cli.error("not a flattened device tree")

    def get(node, prop, fmt="s"):
        props = subprocess.check_output(
            ["fdtget", "-p", str(args.dtb), node], text=True).split()
        if prop not in props:
            return ""
        return subprocess.check_output(
            ["fdtget", "-t", fmt, str(args.dtb), node, prop], text=True).strip()

    def children(node):
        return subprocess.check_output(
            ["fdtget", "-l", str(args.dtb), node], text=True).split()

    try:
        validate(get, children, args.port, args.vbus, args.pump)
    except (ValueError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
    print("Inactive sink-only staging contract passed; no runtime support claimed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
