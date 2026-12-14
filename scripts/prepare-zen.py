#!/usr/bin/env python3
"""Adapt the Arch linux-zen recipe while retaining its source and patch handling."""

import re
import sys
from pathlib import Path


def adapt(recipe):
    def replace(pattern, replacement):
        nonlocal recipe
        result, count = re.subn(pattern, lambda _: replacement, recipe, flags=re.M)
        if count != 1:
            raise ValueError(f"Expected one Arch linux-zen match for {pattern!r}, got {count}")
        recipe = result

    replace(r"^pkgbase=linux-zen$", "pkgbase=linux-voidx")
    replace(r"^pkgdesc=.*$", "pkgdesc='VoidX Zen for Lenovo IdeaPad 330-14AST'")
    replace(r'^pkgname=\(\s*"\$pkgbase"\s+"\$pkgbase-headers"\s+"\$pkgbase-docs"\s*\)$',
            'pkgname=("$pkgbase")')
    # No Rust, BTF, documentation or headers in this package.
    replace(r"^  # htmldocs\n(?:  [^\n]+\n)+(?=^\))", "")
    recipe = re.sub(r"^  (?:rust(?:-bindgen|-src)?|pahole)\n", "", recipe, flags=re.M)
    replace(r"^  make olddefconfig$", """  LSMOD=/tmp/voidx.lsmod make localmodconfig || return 1
  scripts/kconfig/merge_config.sh -m .config /tmp/voidx.fragment || return 1
  make olddefconfig || return 1
  cp .config /tmp/voidx-resolved.config || return 1
  python3 /tmp/voidx-check-config.py .config /tmp/voidx.fragment || return 1""")
    replace(r"^  make htmldocs [^\n]+\n(?:  .*\n|\n)*?  wait \$pid_docs$",
            """  make -j"$(nproc)" CC='ccache clang' HOSTCC='ccache clang' all || return 1
  cmp .config /tmp/voidx-resolved.config || return 1""")
    # Arch's virtual module provides and optional add-ons don't match this build.
    replace(r"^  provides=\(\n(?:    [^\n]+\n)+  \)$", "  provides=()")
    recipe = re.sub(r'''^    ["'](?:\$pkgbase-headers|scx-scheds):[^\n]*\n''',
                    "", recipe, flags=re.M)
    return recipe


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(adapt(path.read_text()))
