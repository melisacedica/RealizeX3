"""Configuration and canonical project paths loader."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "study_area.yaml"


@dataclass(frozen=True)
class ProjectPaths:
    """Canonical workspace paths shared across all three workstreams."""

    root: Path = REPO_ROOT
    configs: Path = REPO_ROOT / "configs"
    data: Path = Path(os.environ.get("BICAZ_DATA_DIR", str(REPO_ROOT / "data")))
    outputs: Path = REPO_ROOT / "outputs"

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def interim(self) -> Path:
        return self.data / "interim"

    @property
    def processed(self) -> Path:
        return self.data / "processed"

    @property
    def shared(self) -> Path:
        return self.data / "shared"

    @property
    def figures(self) -> Path:
        return self.outputs / "figures"

    @property
    def maps(self) -> Path:
        return self.outputs / "maps"

    @property
    def reports(self) -> Path:
        return self.outputs / "reports"


def load_config(config_path: Path | str | None = None) -> dict[str, Any]:
    """Load the study area YAML configuration."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}, got {type(data).__name__}")
    return data
