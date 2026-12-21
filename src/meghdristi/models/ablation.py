"""Which inputs does the LightGBM post-processing need? Drop one group at a time and rescore (time CV, same pairs).

Same table, same fixed settings, same rolling-origin months as `scorecard.py`; only the dropped columns change.
Temperature is scored below 1000 m for the reason given in `reports/baselines_notes.md`.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from meghdristi.models import mos_ml as ML
from meghdristi.models.scorecard import WINDOW

log = logging.getLogger(__name__)

ECMWF_COLS = tuple(f"ecmwf_{v}" for v in ML.NWP_VARIABLES)
GROUPS: dict[str, tuple[str, ...]] = {
    "all inputs": (),
    "no other ECMWF variables": tuple(c for c in ECMWF_COLS),
    "no terrain or land cover": ML.STATIC,
    "no newest observation": ("z_src",),
    "no ECMWF input at all": ("z_nwp", *ECMWF_COLS),
}


def run_ablation(
    leads: tuple[int, ...] = (1, 3, 5, 7), variables: tuple[str, ...] = ("rain", "tmax", "tmin")
) -> pd.DataFrame:
    rows = []
    for su in ML.iter_setups(leads, variables, WINDOW):
        preds = {}
        for name, drop in GROUPS.items():
            out, _ = ML.run_mos_cv(
                su.table, su.nwp.dates, su.lead, WINDOW[0][:7], WINDOW[1][:7], su.rain, drop, ("time",)
            )
            preds[name] = out["lgbm_time"]
            log.info("%s lead %d: %s", su.variable, su.lead, name)
        valid = np.isfinite(su.obs) & np.isfinite(su.clim) & su.window[:, None]
        if not su.rain:
            valid &= su.low
        for p in preds.values():
            valid &= np.isfinite(p)
        mse_clim = float(np.mean((su.clim[valid] - su.obs[valid]) ** 2))
        for name, p in preds.items():
            mse = float(np.mean((p[valid] - su.obs[valid]) ** 2))
            rows.append(
                {"variable": su.variable, "lead": su.lead, "variant": name, "n_pairs": int(valid.sum()),
                 "rmse": mse**0.5, "msess_clim": 1 - mse / mse_clim}
            )  # fmt: skip
    return pd.DataFrame(rows)
