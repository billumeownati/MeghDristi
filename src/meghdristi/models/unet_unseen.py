"""Can the U-Net be made to work at places left out of training?

The published network fails there for temperature (``reports/downscaling_notes.md``). Each variant below is trained
with 2 degree blocks left out, and they are compared **on the tuning years only**, at the left-out blocks. The one
that wins is then run on every fold and its test-year predictions are kept for ``models downscale`` to score.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import torch

from meghdristi.config import project_root
from meghdristi.models import downscale as D
from meghdristi.models import unet as U

log = logging.getLogger(__name__)

CROP = (48, 64)
VARIANTS: dict[str, dict] = {
    "as published": {},
    "no position": {"position": False},
    "no position, crops": {"position": False, "crop": CROP},
    "no position, crops, narrow": {"position": False, "crop": CROP, "width": 16},
}
SELECT_FOLDS = (0, 1)  # enough to tell the variants apart without training every fold of each
METHOD = "U-Net, no position"


def held_error(task: U.TemperatureTask, values: dict, days: np.ndarray, held: np.ndarray) -> np.ndarray:
    """Squared errors of both temperatures at the held-out pixels."""
    parts = [(values[v] - task.base[v][days] - task.residual[v][days])[:, held] for v in values]
    return np.concatenate([p.ravel() for p in parts]) ** 2


def run(max_epochs: int = U.MAX_EPOCHS) -> str:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    region = D.load_region()
    report = project_root() / "reports" / "unet_unseen.csv"
    rows, kept, tasks = [], {}, {}

    def task_for(options: dict) -> U.TemperatureTask:
        position = options.get("position", True)
        if position not in tasks:
            tasks.clear()  # one set of inputs at a time fits on a small graphics card
            tasks[position] = U.temperature_task(region, device, position)
        return tasks[position]

    def fold(name: str, k: int):
        options = {key: value for key, value in VARIANTS[name].items() if key != "position"}
        task = task_for(VARIANTS[name])
        held = D.blocks_to_folds(task.land.lat, task.land.lon) == k
        label = f"{name}, fold {k + 1}"
        (tuning, test), _ = U.fit_temperature(
            task, label, ~held, [task.val, task.test], max_epochs=max_epochs, **options
        )  # fmt: skip
        return task, held, tuning, {v: values[:, held] for v, values in test.items()}

    for name in VARIANTS:
        errors = []
        for k in SELECT_FOLDS:
            task, held, tuning, test = fold(name, k)
            errors.append(held_error(task, tuning, task.val, held))
            kept[name, k] = held, test
        rows.append({"variant": name, "tuning_rmse": float(np.sqrt(np.concatenate(errors).mean()))})
        log.info("%s: tuning-year RMSE at left-out blocks %.3f", name, rows[-1]["tuning_rmse"])
        pd.DataFrame(rows).to_csv(report, index=False)

    best = min(rows, key=lambda r: r["tuning_rmse"])["variant"]
    pd.DataFrame(rows).assign(chosen=lambda t: t["variant"] == best).to_csv(report, index=False)
    log.info("chosen on the tuning years: %s", best)
    if best == "as published":
        return best

    for k in range(D.FOLDS):
        if (best, k) not in kept:
            _, held, _, test = fold(best, k)
            kept[best, k] = held, test
    pixels = len(kept[best, 0][0])
    for var, first in kept[best, 0][1].items():
        out = np.empty((len(first), pixels), dtype=np.float32)
        for k in range(D.FOLDS):
            held, test = kept[best, k]
            out[:, held] = test[var]
        np.savez_compressed(D.cache_path(f"unseen_{var}"), **{f"unseen|{METHOD}": out})
    return best
