"""Read-only decision on a caller-supplied QCA6390 observation; no HCI writes."""
import re

PUBLIC_ADDRESS = 0x02


def parse_addr(value, *, test_local=False):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", value):
        return None
    octets = bytes.fromhex(value.replace(":", ""))
    if not any(octets) or octets[0] & 1 or (octets[0] & 2 and not test_local):
        return None
    return octets


def decision(observation, requested=None, *, test_local=False):
    """Return a bounded status string. Never return or log a Bluetooth address."""
    if (observation.get("board") != "TB371FC" or
            observation.get("transport") != "uart6:QCA6390" or
            observation.get("firmware_ok") is not True):
        return "block-unverified-transport-or-firmware"
    member = observation.get("membership")
    if member == "configured":
        # Even an invalid or unavailable configured readback is never an
        # authorization to reconfigure. Existing addresses win over requests.
        original = parse_addr(observation.get("controller_addr"), test_local=test_local)
        return "preserve-configured" if original is not None else "block-configured-address-unclear"
    if member != "unconfigured":
        return "block-ambiguous-controller"
    supported = observation.get("supported_options")
    missing = observation.get("missing_options")
    if type(supported) is not int or type(missing) is not int or supported != PUBLIC_ADDRESS or missing != PUBLIC_ADDRESS:
        return "block-public-address-not-sole-missing-option"
    if requested is None:
        return "await-explicit-device-address"
    if parse_addr(requested, test_local=test_local) is None:
        return "block-invalid-public-address"
    # No address setter. Both DT and MGMT use the QCA write-address opcode.
    return "candidate-only-controller-write-volatility-unverified"
