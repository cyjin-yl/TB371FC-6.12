#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Negative acceptance tests; generated marker strings are not guest evidence."""
import unittest

import mm8013_ktz_consumer as consumer


class ConsumerAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.lines = [f"{consumer.MARKER}step={step} actual={value} expected={value}"
                      for step, value in consumer.expected_steps()]

    def test_definition_is_accepted_without_promoting_battery_binding(self):
        # Synthetic parser fixture only. It must not populate runtime receipts.
        result = consumer.validate_log("\n".join(self.lines))
        self.assertTrue(result["guest_checks_completed"])
        self.assertFalse(result["mm8013_power_supply_bound"])
        self.assertFalse(result["mm8013_samples_injected"])
        self.assertFalse(result["gpio54_settle_time_measured"])

    def test_complete_marker_alone_is_rejected(self):
        with self.assertRaises(ValueError):
            consumer.validate_log(self.lines[-1])

    def test_missing_secondary_readback_is_rejected(self):
        index = next(i for i, line in enumerate(self.lines) if "step=ktz-register-read " in line)
        del self.lines[index:index + 6]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_duplicate_or_reordered_marker_is_rejected(self):
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines + self.lines[-1:]))
        self.lines[0], self.lines[1] = self.lines[1], self.lines[0]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_foreign_driver_errno_is_not_the_mainline_contract(self):
        log = "\n".join(self.lines).replace("actual=-6 expected=-6", "actual=-107 expected=-107", 1)
        with self.assertRaises(ValueError):
            consumer.validate_log(log)

    def test_nack_without_preceding_batid_exchange_is_rejected(self):
        index = next(i for i, line in enumerate(self.lines) if "step=mm-batid-command " in line)
        del self.lines[index:index + 3]
        with self.assertRaises(ValueError):
            consumer.validate_log("\n".join(self.lines))

    def test_fake_successful_sample_or_battery_binding_is_rejected(self):
        for old, new in (("actual=-6 expected=-6", "actual=2 expected=2"),
                         ("step=mm-driver-unbound actual=0 expected=0", "step=mm-driver-unbound actual=1 expected=1"),
                         ("step=mm-batid-command actual=1 expected=1", "step=mm-batid-command actual=-6 expected=-6")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                consumer.validate_log("\n".join(self.lines).replace(old, new, 1))

    def test_failed_value_and_kernel_fault_are_rejected(self):
        log = "\n".join(self.lines)
        with self.assertRaises(ValueError):
            consumer.validate_log(log.replace("step=ktz5-bound actual=1", "step=ktz5-bound actual=0"))
        for fault in (consumer.MARKER + "FAIL", "Kernel panic - not syncing", "Internal error: Oops"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                consumer.validate_log(log + "\n" + fault)

    def test_boot_exit_without_pid1_is_rejected(self):
        with self.assertRaises(ValueError):
            consumer.validate_log("Booting Linux on physical CPU\nreboot: Power down\n")


if __name__ == "__main__":
    unittest.main()
