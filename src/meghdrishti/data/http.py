"""Idempotent HTTP download with retries."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import httpx

log = logging.getLogger(__name__)


def download(url: str, dest: Path, *, retries: int = 4, timeout: float = 60.0, force: bool = False) -> Path:
    """Download url to dest unless it already exists. Writes atomically via a .part file."""
    if dest.exists() and not force:
        log.info("skip (exists): %s", dest.name)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as r:
                r.raise_for_status()
                with part.open("wb") as fh:
                    for chunk in r.iter_bytes(1 << 16):
                        fh.write(chunk)
            part.replace(dest)
            return dest
        except httpx.HTTPError as exc:
            log.warning("download failed (%d/%d) %s: %s", attempt, retries, url, exc)
            if attempt == retries:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")
