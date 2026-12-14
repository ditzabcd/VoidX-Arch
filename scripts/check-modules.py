#!/usr/bin/env python3
"""Reject unreviewed loadable modules in the extracted Arch kernel package."""

import sys
from pathlib import Path


# Helpers selected by the network, HDA, V4L2 and crypto configuration. They
# need not be loaded at the time the laptop's module list is captured.
HELPERS = {
    "acpi_mdio", "fwnode_mdio", "selftests",
    "snd_intel_sdw_acpi",
    "v4l2_async", "v4l2_dv_timings", "v4l2_fwnode",
    "cmac", "ctr", "gcm",
}


def check(directory, inventory):
    allowed = set(inventory.read_text().split()) | HELPERS
    installed = {p.name.split(".ko")[0].replace("-", "_")
                 for p in directory.rglob("*.ko*") if p.is_file()}
    if not installed:
        sys.exit(f"No kernel modules found under {directory}")
    extra = installed - allowed
    if extra:
        sys.exit("Unreviewed kernel modules: " + ", ".join(sorted(extra)))
    print(f"VoidX: validated {len(installed)} loadable modules")


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
