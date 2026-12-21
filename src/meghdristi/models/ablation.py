"""Which inputs does the LightGBM post-processing need? Drop one group at a time and rescore (time CV, same pairs).

Same table, same fixed settings, same rolling-origin months as `scorecard.py`; only the dropped columns change.
Temperature is scored below 1000 m for the reason given in `reports/baselines_notes.md`.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from meghdristi.evaluation.splits import TRAIN, check_periods, period_mask
from meghdristi.models import baselines as B
from meghdristi.models import mos_ml as ML
from meghdristi.models import nwp as N
from meghdristi.models.scorecard import WINDOW
from meghdristi.models.truth import load_truth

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
    check_periods()
    truth = load_truth(variables=variables)
    dates = truth.dates
    train_idx = np.flatnonzero(period_mask(dates, TRAIN))
    nwp = N.load_nwp(truth.cells, ML.NWP_VARIABLES)
    cids = nwp.cell_ids
    pos = dates.get_indexer(nwp.dates)
    cells = truth.cells.iloc[cids].reset_index(drop=True)
    window = np.asarray((nwp.dates >= pd.Timestamp(WINDOW[0])) & (nwp.dates <= pd.Timestamp(WINDOW[1])))
    low = (cells["elev_mean"].to_numpy() < 1000)[None, :]
    rows = []
    for var in variables:
        rain = var == "rain"
        obs = truth.data[var]
        k = B.choose_harmonics(obs, dates, var)
        clim = B.Climatology(k, non_negative=rain).fit(obs[train_idx], dates[train_idx])
        clim_all = clim.predict(dates)
        z = ((obs - clim_all) / clim.sigma[None, :]).astype(np.float32)
        for lead in leads:
            src = B.source_index(pos, lead)
            z_src = np.where((src >= 0)[:, None], z[np.maximum(src, 0)][:, cids], np.nan)
            table = ML.build_table(
                var, lead, nwp, obs[pos][:, cids], clim_all[pos][:, cids], clim.sigma[cids], z_src, cells
            )
            obs_n, clim_n = obs[pos][:, cids], clim_all[pos][:, cids]
            preds = {}
            for name, drop in GROUPS.items():
                out, _ = ML.run_mos_cv(table, nwp.dates, lead, WINDOW[0][:7], WINDOW[1][:7], rain, drop, ("time",))
                preds[name] = out["lgbm_time"]
                log.info("%s lead %d: %s", var, lead, name)
            valid = np.isfinite(obs_n) & np.isfinite(clim_n) & window[:, None]
            if not rain:
                valid &= low
            for p in preds.values():
                valid &= np.isfinite(p)
            mse_clim = float(np.mean((clim_n[valid] - obs_n[valid]) ** 2))
            for name, p in preds.items():
                mse = float(np.mean((p[valid] - obs_n[valid]) ** 2))
                rows.append(
                    {"variable": var, "lead": lead, "variant": name, "n_pairs": int(valid.sum()),
                     "rmse": mse**0.5, "msess_clim": 1 - mse / mse_clim}
                )  # fmt: skip
    return pd.DataFrame(rows)
