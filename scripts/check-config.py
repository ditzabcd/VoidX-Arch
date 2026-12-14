#!/usr/bin/env python3
"""Check the resolved hardware profile after the kernel runs olddefconfig."""

import re
import sys
from pathlib import Path


def read_config(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        match = re.fullmatch(r"(CONFIG_\w+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_\w+) is not set", line)
        if match:
            values[match[1]] = match[2]
        elif disabled:
            values[disabled[1]] = "n"
    return values


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: check-config.py RESOLVED_CONFIG FRAGMENT")
    actual = read_config(sys.argv[1])
    requested = read_config(sys.argv[2])
    failures = []
    if requested.get("CONFIG_ZRAM_DEF_COMP_LZ4") == "y":
        for symbol, value in actual.items():
            if (symbol.startswith("CONFIG_ZRAM_BACKEND_")
                    and symbol != "CONFIG_ZRAM_BACKEND_LZ4" and value != "n"):
                failures.append(f"{symbol}: unexpected ZRAM backend")
    for symbol, expected in requested.items():
        # An absent symbol is disabled, but an enabled request must exist.
        value = actual.get(symbol, "n")
        # Dependencies may promote a module to built-in without losing support.
        if value == expected or (expected == "m" and value == "y"):
            continue
        # Some kernel versions omit this choice entirely when DEBUG_INFO=n.
        if (
            symbol == "CONFIG_DEBUG_INFO_NONE"
            and expected == "y"
            and actual.get("CONFIG_DEBUG_INFO", "n") == "n"
        ):
            continue
        failures.append(f"{symbol}: requested {expected}, resolved {value}")

    if failures:
        sys.exit("VoidX configuration mismatch:\n" + "\n".join(failures))
    print(f"VoidX: validated {len(requested)} configuration requests")


if __name__ == "__main__":
    main()
