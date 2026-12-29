"""PyInstaller entry point. Keep imports identical to the installed GUI script."""

from borrowspace.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
