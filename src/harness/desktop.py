"""Frozen desktop entry point: launcher by default, backend with ``--backend``."""

from __future__ import annotations

import sys

from .__main__ import main as backend_main
from .launcher import main as launcher_main


def main(argv: list[str] | None = None) -> int:
    """Dispatch the packaged executable without changing launcher semantics."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--backend"]:
        return backend_main(args[1:])
    if args[:1] == ["--pick-directory"]:
        return backend_main(args)
    return launcher_main(args)


if __name__ == "__main__":  # pragma: no cover - executable entry
    sys.exit(main())
