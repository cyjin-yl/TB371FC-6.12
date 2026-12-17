import unittest
from qca6390_address_preflight import decision, parse_addr


class Address(unittest.TestCase):
    case = dict(board="TB371FC", transport="uart6:QCA6390", firmware_ok=True,
                membership="unconfigured", supported_options=2, missing_options=2)
    fixture = "02:11:22:33:44:55"

    def case_result(self, expected, **changes):
        self.assertEqual(decision(self.case | changes), expected)

    def test_configured_wins(self):
        d = self.case | dict(membership="configured", controller_addr=self.fixture)
        self.assertEqual(decision(d, "02:11:22:33:44:66", test_local=True), "preserve-configured")
        self.assertEqual(decision(d), "block-configured-address-unclear")
        del d["controller_addr"]
        self.assertEqual(decision(d, self.fixture, test_local=True), "block-configured-address-unclear")

    def test_exact_clear_gate(self):
        self.case_result("await-explicit-device-address")
        for mask in (0, 1, 3, "2", True):
            self.case_result("block-public-address-not-sole-missing-option", missing_options=mask)
        self.case_result("block-public-address-not-sole-missing-option", supported_options=3)

    def test_no_live_setter(self):
        result = decision(self.case, self.fixture, test_local=True)
        self.assertEqual(result, "candidate-only-controller-write-volatility-unverified")
        self.assertNotIn(self.fixture, result)

    def test_wrong_target_and_ambiguous_index(self):
        self.case_result("block-unverified-transport-or-firmware", board="different")
        self.case_result("block-unverified-transport-or-firmware", firmware_ok=1)
        self.case_result("block-ambiguous-controller", membership="both")

    def test_invalid_addresses(self):
        self.assertIsNone(parse_addr(self.fixture))
        for a in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF", "01:11:22:33:44:55",
                  self.fixture+"\n", "02-11-22-33-44-55", "", 0):
            self.assertIsNone(parse_addr(a, test_local=True))


if __name__ == "__main__":
    unittest.main()
