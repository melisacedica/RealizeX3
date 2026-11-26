#!/usr/bin/env python3
"""Compatibility entry point for the packaged Stage 1 workflow."""

import sys
from pathlib import Path

# Allow the original command from this folder before an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from bicaz_lifeline.network.cli import stage1_main as main  # noqa: E402
from bicaz_lifeline.network.graph import edge_is_dn15 as edge_is_dn15  # noqa: E402
from bicaz_lifeline.network.population import snap_endpoint as snap_endpoint  # noqa: E402
from bicaz_lifeline.network.simulation import (  # noqa: E402
    physical_link_edges as physical_link_edges,
)

if __name__ == "__main__":
    main()
