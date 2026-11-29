#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Derive the existing policy build/comparison/query tools for one new AV.

The historical socket-probe recipes remain byte-for-byte unchanged.  This
derivation admits one exact CIL rule and preserves their tool identities,
source inventory checks, full-policy comparison and all 19 prior AV queries.
"""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path("/work/selinux-oomd-journal-cf805-20261129")
PINS = {'build_policy.py': '5bece11e18eac452206be0fb6ca19a5c4887a05b89b5cd93d65e4172db85a030', 'compare_policy.py': 'cb52113795010fc56887ca1708dbb064bcbbe349fb39a49c4570d28c0072c723', 'query_candidate.py': '34e2b4a250bceca14d30a56b84437a45b9d57bf3ebf5c8d4cba152a0a2206e8d', 'tb371fc_socket_probe.cil': '72a3dc94296a5b99b6c6b2cd6fc376f88129c73c211035065e6109f44eaf3cde'}
RULE = "(allow systemd_oomd_t syslogd_t (unix_dgram_socket (sendto)))"
OLD_POLICY = (3835468, "ff65a5f262d917891e9c3b85283052e4cb9f6f3cb17e04ab8abf971d2a693798")


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError("historical source anchor differs: " + old[:100])
    return text.replace(old, new)


def derive():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.parent != BASE or args.output.exists():
        parser.error("require a fresh immediate recipe directory under " + str(BASE))
    source = Path(__file__).resolve().parent.parent / "socket-probe"
    original = {}
    for name, expected in PINS.items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("historical source identity differs: " + name)
        original[name] = data.decode()
    rule = Path(__file__).with_name("tb371fc_oomd_journal.cil").read_text()
    if rule != RULE + "\n":
        raise ValueError("only the reviewed oomd datagram sendto rule is admitted")
    old_rules = original["tb371fc_socket_probe.cil"].splitlines()
    if len(old_rules) != 6:
        raise ValueError("historical six-rule module changed")
    produced = {"tb371fc_oomd_journal.cil":
                original["tb371fc_socket_probe.cil"] + rule}

    text = original["build_policy.py"]
    text = replace(text,
        "Rebuild a fresh Fedora policy with the seven reviewed permissions, including the socket-xattr feature probe.",
        "Build the existing Fedora candidate plus only oomd-to-journald datagram sendto.")
    text = replace(text, "/work/selinux-socket-probe-20261123", str(BASE), 2)
    text = replace(text, repr(old_rules), repr(old_rules + [RULE]))
    text = replace(text, "exactly the six reviewed allow rules",
                   "exactly the seven reviewed allow rules")
    text = replace(text, '"tb371fc_socket_probe.cil"', '"tb371fc_oomd_journal.cil"')
    produced["build_policy.py"] = text

    text = original["compare_policy.py"]
    text = replace(text,
        'OLD = (3835456, "727cd98e5b9e13deb9999dedd17fcd95f73c01aa1541c97e9bda127df02a6502")',
        'OLD = ' + repr(OLD_POLICY))
    text = replace(text, "/work/selinux-socket-probe-20261123", str(BASE))
    text = replace(text,
        "        # Relative to the frozen six-permission candidate, only this exact\n"
        "        # self datagram-socket create permission may be added. Reversing it\n"
        "        # must reproduce the entire previous CIL export byte for byte.",
        "        # Only oomd-to-journald datagram sendto may be added. Reverting\n"
        "        # that rule must reproduce the entire prior CIL export byte for byte.")
    text = replace(text, '"socket_probe_create"', '"oomd_journal_sendto"')
    text = replace(text, "allow journalctl_t self", "allow systemd_oomd_t syslogd_t")
    text = replace(text, '{b"create"}', '{b"sendto"}')
    text = replace(text, "only_socket_probe_create_added",
                   "only_oomd_journal_sendto_added", 2)
    text = replace(text, "complete_cil_identical_after_reverting_exact_create_rule_change",
                   "complete_cil_identical_after_reverting_exact_sendto_rule_change", 2)
    text = replace(text, "the one reviewed socket creation permission",
                   "the one reviewed oomd datagram sendto permission")
    produced["compare_policy.py"] = text

    text = original["query_candidate.py"]
    text = replace(text, "Qualify the new socket-probe candidate in private libsepol memory.",
                   "Query the oomd candidate while retaining the complete prior AV matrix.")
    text = replace(text, "the seven reviewed\npermissions", "the eight reviewed\npermissions")
    text = replace(text, "    if len(rows) != 19 or",
        "    add('required_oomd_journal_sendto', subject('systemd_oomd_t'),\n"
        "        subject('syslogd_t'), 'unix_dgram_socket', ('sendto',))\n"
        "    if len(rows) != 20 or")
    text = replace(text, "        out['all_candidate_contracts_satisfied'] = (",
        "        out['required_oomd_journal_sendto_allowed'] = all(\n"
        "            row['permission_allowed'] is True for row in out['queries']\n"
        "            if row['group'] == 'required_oomd_journal_sendto')\n"
        "        out['all_candidate_contracts_satisfied'] = (")
    text = replace(text,
        "out['required_socket_create_allowed'] and out['unrequested_permissions_remain_denied'])",
        "out['required_socket_create_allowed'] and out['unrequested_permissions_remain_denied'] and\n"
        "            out['required_oomd_journal_sendto_allowed'])")
    text = replace(text, "len(out['queries']) == 19", "len(out['queries']) == 20")
    produced["query_candidate.py"] = text

    # Validate every derived Python file before publishing any derived input.
    for name, text in produced.items():
        if name.endswith(".py"):
            compile(text, str(args.output / name), "exec")
    args.output.mkdir(mode=0o700, parents=True)
    identities = {}
    for name, text in produced.items():
        path = args.output / name
        with path.open("x") as stream:
            stream.write(text)
        data = path.read_bytes()
        identities[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    result = {
        "schema": 1, "scope": "one explicit oomd-to-journald datagram sendto addition",
        "historical_inputs": PINS, "original_policy": dict(zip(("bytes", "sha256"), OLD_POLICY)),
        "derived_inputs": identities, "new_rule": RULE,
        "prior_av_queries_retained": 19, "new_candidate_av_queries": 20,
        "policy_built": False, "runtime_verified": False,
    }
    with (args.output / "derivation.json").open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    derive()
