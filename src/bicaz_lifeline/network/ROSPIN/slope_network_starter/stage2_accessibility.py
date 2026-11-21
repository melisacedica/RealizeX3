#!/usr/bin/env python3
"""Compatibility entry point for the packaged Stage 2 workflow."""

import sys
from pathlib import Path

# Allow the original command from this folder before an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from bicaz_lifeline.network.cli import stage2_main as main  # noqa: E402

if __name__ == "__main__":
    main()
