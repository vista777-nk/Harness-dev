"""PyInstaller entry point for the Windows desktop build."""

from harness.desktop import main

if __name__ == "__main__":
    raise SystemExit(main())
