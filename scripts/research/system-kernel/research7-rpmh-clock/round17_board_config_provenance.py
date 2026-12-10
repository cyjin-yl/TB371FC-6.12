#!/usr/bin/env python3
"""Strict Round 17 board-config provenance checks shared by validators."""

from __future__ import annotations

import pathlib
import subprocess

ROUND17_BASE_COMMIT = "f6c1ef42ad0f8e8e35146557874106347e7b5ede"
BOARD_CONFIG_PATH = "mainline-port/tb371fc-arch.config"
PM_CONFIG = (
    "CONFIG_PM=y",
    "CONFIG_PM_SLEEP=y",
    "CONFIG_PM_GENERIC_DOMAINS=y",
    "CONFIG_PM_GENERIC_DOMAINS_OF=y",
    "CONFIG_ARM_PSCI_CPUIDLE=y",
    "CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y",
)
PM_CONFIG_BLOCK = """# Runtime/CPU power management and PM-domain providers. The SM8250 apps_rsc
# RPMh node consumes the PSCI cluster domain; without these providers its
# regulators defer instead of registering on the live board.
CONFIG_PM=y
CONFIG_PM_SLEEP=y
CONFIG_PM_GENERIC_DOMAINS=y
CONFIG_PM_GENERIC_DOMAINS_OF=y
CONFIG_ARM_PSCI_CPUIDLE=y
CONFIG_ARM_PSCI_CPUIDLE_DOMAIN=y

"""


def verify_round17_board_config_delta(repo_root: pathlib.Path) -> None:
    """Require the board config to differ from PR #76 only by the PM block."""
    base = subprocess.run(
        ["git", "-C", str(repo_root), "show", f"{ROUND17_BASE_COMMIT}:{BOARD_CONFIG_PATH}"],
        check=True, capture_output=True, text=True,
    ).stdout
    current = (repo_root / BOARD_CONFIG_PATH).read_text(encoding="utf-8")
    if current.count(PM_CONFIG_BLOCK) != 1:
        raise ValueError("Round 17 board config must contain exactly one six-option PM append block")
    if current.replace(PM_CONFIG_BLOCK, "", 1) != base:
        raise ValueError("Round 17 board config may only append the six PM options to the PR #76 base")
    for token in PM_CONFIG:
        if current.splitlines().count(token) != 1:
            raise ValueError(f"Board config must contain exactly one {token}")
