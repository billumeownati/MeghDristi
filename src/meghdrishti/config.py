"""Project paths and YAML config loading."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml


def project_root() -> Path:
    """Repository root. Override with MEGHDRISHTI_ROOT (useful for tests and Kaggle)."""
    env = os.environ.get("MEGHDRISHTI_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2]


def data_dir(stage: str = "raw") -> Path:
    """data/<stage>/ where stage is raw | interim | features. Created on demand."""
    if stage not in {"raw", "interim", "features"}:
        raise ValueError(f"unknown data stage: {stage!r}")
    path = project_root() / "data" / stage
    path.mkdir(parents=True, exist_ok=True)
    return path


@cache
def load_config(name: str) -> dict[str, Any]:
    """Load configs/<name>.yaml."""
    with (project_root() / "configs" / f"{name}.yaml").open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)
