"""Frozen Linux entry point: launcher by default, backend with ``--backend``."""

from __future__ import annotations

import sys

from harness.desktop import main

if __name__ == "__main__":
    sys.exit(main())
