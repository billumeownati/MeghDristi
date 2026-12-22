"""The past-months test, in the small form the website's accuracy page reads.

Taken from the files `meghdristi models verify-recent` writes, so the page and the report cannot disagree.
The two periods (final IMD grids, near-real-time) are pooled, weighted by the number of comparisons.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from meghdristi.config import project_root

HEADER = re.compile(r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2}), (\d+) places")


def pooled(g: pd.DataFrame) -> dict:
    """Error, bias and band coverage over several periods, as if they had been scored together."""
    weight = g["n"].to_numpy(float)
    out = {
        "rmse": float(np.sqrt(np.average(g["rmse"] ** 2, weights=weight))),
        "bias": float(np.average(g["bias"], weights=weight)),
    }
    if g["coverage"].notna().all():
        out["coverage"] = float(np.average(g["coverage"], weights=weight))
    return out


def past(scores: pd.DataFrame) -> dict:
    """{variable: one entry per day ahead with our forecast's and the raw forecast's errors}."""
    out: dict[str, list] = {}
    for (var, lead), g in scores.groupby(["variable", "lead"], sort=False):
        ours = pooled(g[g.forecast == "MeghDristi"])
        raw = pooled(g[g.forecast == "raw ECMWF"])
        entry = {"lead": int(lead), "ours": ours, "raw": raw}
        out.setdefault(var, []).append(entry)
    return out


def write_past(reports: Path | None = None, out: Path | None = None) -> Path:
    reports = reports or project_root() / "reports"
    found = HEADER.search((reports / "verification.md").read_text(encoding="utf-8"))
    if not found:
        raise ValueError("verification.md does not say which days and places it covers")
    data = {
        "first": found[1],
        "last": found[2],
        "places": int(found[3]),
        "variables": past(pd.read_csv(reports / "verification_scores.csv")),
    }
    out = out or project_root() / "web" / "lib" / "accuracy-past.json"
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return out
