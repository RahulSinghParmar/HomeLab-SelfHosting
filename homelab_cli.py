"""Checkout entry point preserving the caller's working directory."""
import sys
from pathlib import Path

if sys.version_info < (3, 12):
    raise SystemExit("Python 3.12 or newer is required; install it manually first.")

# The reviewed checkout is explicit even with CPython's isolated embedded runtime.
# Keep the caller's working directory for relative settings/output arguments.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from homelab.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
