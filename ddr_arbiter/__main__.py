"""Allow running as `python -m ddr_arbiter`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
