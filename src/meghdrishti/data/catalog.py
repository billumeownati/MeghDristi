"""data/catalog.yaml: source, licence, download date and checksum of every raw file."""

from __future__ import annotations

import hashlib
import os
import time
from contextlib import contextmanager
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


@contextmanager
def _lock(timeout: float = 60.0):
    """Cross-process lock so parallel downloaders cannot overwrite each other's catalog entries."""
    lock = catalog_path().with_suffix(".yaml.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.monotonic() > deadline:
                msg = f"catalog lock held too long: {lock} (delete it if no download is running)"
                raise TimeoutError(msg) from None
            time.sleep(0.1)
    try:
        yield
    finally:
        os.close(fd)
        lock.unlink(missing_ok=True)


def untracked_files() -> list[str]:
    """Raw files under data/raw that have no catalog entry."""
    root = project_root()
    known = set(load_catalog())
    found = (p.relative_to(root).as_posix() for p in (root / "data" / "raw").rglob("*") if p.is_file())
    return sorted(f for f in found if f not in known and not f.endswith(".part"))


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
    with _lock():
        catalog = load_catalog()
        catalog[key] = entry
        catalog_path().write_text(yaml.safe_dump(catalog, sort_keys=True), encoding="utf-8")
    return entry
