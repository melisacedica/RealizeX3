"""Bicaz Lifeline — Multi-hazard landslide & road corridor risk package.

Workstreams:
- ``bicaz_lifeline.insar_hydro``: Person 1 — InSAR & Hydrological Signal Processing
- ``bicaz_lifeline.geomorph``:    Person 2 — Geomorphology, Terrain & Historical Validation
- ``bicaz_lifeline.network``:     Person 3 — Road Network Topology & Population Exposure
"""

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import SharedArtifacts

__all__ = ["ProjectPaths", "SharedArtifacts", "load_config"]
__version__ = "0.1.0"
