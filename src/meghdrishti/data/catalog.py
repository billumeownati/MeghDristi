"""data/catalog.yaml: source, licence, download date and checksum of every raw file."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import yaml

from meghdrishti.config import project_root


def catalog_path() -> Path:
    return project_root() / "data" / "catalog.yaml"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_catalog() -> dict[str, dict]:
    path = catalog_path()
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def record(file: Path, *, source_url: str, licence: str, version: str = "", note: str = "") -> dict:
    """Add or update the catalog entry for a downloaded file and return it."""
    root = project_root()
    key = file.resolve().relative_to(root).as_posix()
    entry = {
        "source_url": source_url,
        "licence": licence,
        "version": version,
        "downloaded_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bytes": file.stat().st_size,
        "sha256": sha256(file),
    }
    if note:
        entry["note"] = note
    catalog = load_catalog()
    catalog[key] = entry
    catalog_path().parent.mkdir(parents=True, exist_ok=True)
    catalog_path().write_text(yaml.safe_dump(catalog, sort_keys=True), encoding="utf-8")
    return entry
