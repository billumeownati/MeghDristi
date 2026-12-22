"""Scores, figures and reports/downscaling.md for models/downscale.py."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter

from meghdristi.config import project_root
from meghdristi.data import gee_downscale as G
from meghdristi.evaluation import metrics
from meghdristi.models import downscale as D

BANDS = (
    (-1e9, 200, "below 200 m"), (200, 1000, "200-1000 m"), (1000, 3000, "1000-3000 m"), (3000, 1e9, "above 3000 m"),
)  # fmt: skip
SETTINGS = {"seen": "places with a known past", "unseen": "places left out"}


def errors(pred: np.ndarray, obs: np.ndarray, where: np.ndarray | None = None) -> dict[str, float]:
    ok = np.isfinite(pred) & np.isfinite(obs)
    if where is not None:
        ok &= where
    d = (pred - obs)[ok].astype(np.float64)
    return {"n": int(ok.sum()), "bias": float(d.mean()), "mae": float(np.abs(d).mean()),
            "rmse": float(np.sqrt((d**2).mean()))}  # fmt: skip


def skill_interval(pred: np.ndarray, ref: np.ndarray, obs: np.ndarray, block: int = metrics.BLOCK_DAYS,
                   draws: int = 2000) -> tuple[float, float, float]:  # fmt: skip
    """1 - RMSE(pred) / RMSE(ref), with a 95% interval from resampling blocks of days."""
    ok = np.isfinite(pred) & np.isfinite(ref) & np.isfinite(obs)
    a = np.where(ok, (pred - obs) ** 2, 0.0).sum(axis=1, dtype=np.float64)
    b = np.where(ok, (ref - obs) ** 2, 0.0).sum(axis=1, dtype=np.float64)
    groups = np.arange(len(a)) // block
    a, b = np.bincount(groups, a), np.bincount(groups, b)
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(a), (draws, len(a)))
    boot = 1 - np.sqrt(a[pick].sum(axis=1) / b[pick].sum(axis=1))
    lo, hi = np.quantile(boot, [0.025, 0.975])
    return float(1 - np.sqrt(a.sum() / b.sum())), float(lo), float(hi)


def fine_detail(pred: np.ndarray, truth: np.ndarray, mask: np.ndarray, every: int = 10) -> tuple[float, float]:
    """How much of the sub-coarse-cell pattern is there: its variance against the truth's, and their correlation.

    The pattern is each pixel minus the mean of the 5 x 5 pixels (about 55 km, two ERA5 cells) around it.
    """
    def pattern(flat: np.ndarray) -> np.ndarray:
        field = np.full(mask.shape, np.nanmean(flat), dtype=np.float64)
        field[mask] = flat
        return (field - uniform_filter(field, 5, mode="nearest"))[mask]

    p = np.concatenate([pattern(pred[i]) for i in range(0, len(pred), every)])
    t = np.concatenate([pattern(truth[i]) for i in range(0, len(truth), every)])
    return float((p**2).mean() / (t**2).mean()), float(np.corrcoef(p, t)[0, 1])


def gain(variable: str, setting: str, methods: dict[str, np.ndarray], truth: np.ndarray) -> tuple:
    """The learned method against the best one without learning (by RMSE)."""
    ours = "offset + LightGBM" if "offset + LightGBM" in methods else "LightGBM"
    others = {m: errors(p, truth)["rmse"] for m, p in methods.items() if "LightGBM" not in m and "U-Net" not in m}
    ref = min(others, key=others.get)
    return (variable, setting, ours, ref, *skill_interval(methods[ours], methods[ref], truth))


# The U-Net method to set against each LightGBM one, fixed before looking at scores: both learn the same thing.
PAIRS = (
    ("offset + U-Net", "offset + LightGBM"), ("U-Net", "LightGBM"),
    ("U-Net + quantile mapping", "LightGBM + quantile mapping"),
    ("U-Net, no position", "LightGBM"),  # places left out: the variant `models unet-unseen` chose
)  # fmt: skip


def add_unet(preds: dict[str, dict[str, np.ndarray]], name: str, shape: tuple[int, int]) -> bool:
    """Add the saved U-Net predictions of `models unet` to `preds`, if there are any."""
    path = D.cache_path(name)
    if not path.exists():
        return False
    with np.load(path) as saved:
        for key in saved.files:
            setting, method = key.split("|")
            if saved[key].shape != shape:
                raise ValueError(f"{path.name}: {key} has shape {saved[key].shape}, expected {shape}")
            preds[setting][method] = saved[key]
    return True


def against_lightgbm(variable: str, setting: str, methods: dict[str, np.ndarray], truth: np.ndarray) -> list[tuple]:
    """RMSE gain of the U-Net over the matching LightGBM method, for each pair present."""
    rows = []
    for ours, ref in PAIRS:
        if ours in methods and ref in methods:
            if ours == "U-Net" and "offset + U-Net" in methods:
                continue  # at places with a known past the offset versions are the ones to compare
            rows.append((variable, setting, ours, ref, *skill_interval(methods[ours], methods[ref], truth)))
    return rows


def temperature_scores(t: D.Temperature, region: D.Region, var: str) -> tuple[pd.DataFrame, pd.DataFrame, list, list]:
    truth = t.fine[t.test]
    train = t.fine[D.period(region.dates, D.TRAIN)]
    limit = np.quantile(train, 0.95 if var == "tmax" else 0.05, axis=0)
    extreme = truth > limit if var == "tmax" else truth < limit
    rows, bands, gains, versus = [], [], [], []
    for setting, methods in t.preds.items():
        for method, pred in methods.items():
            ratio, corr = fine_detail(pred, truth, t.mask)
            row = {"variable": var, "setting": setting, "method": method, **errors(pred, truth)}
            row |= {"rmse_extreme": errors(pred, truth, extreme)["rmse"], "detail_variance": ratio, "detail_corr": corr}
            rows.append(row)
            for lo, hi, label in BANDS:
                here = (t.pts.elev >= lo) & (t.pts.elev < hi)
                if here.any():
                    bands.append({"variable": var, "setting": setting, "method": method, "band": label,
                                  "pixels": int(here.sum()), **errors(pred[:, here], truth[:, here])})  # fmt: skip
        gains.append(gain(var, setting, methods, truth))
        versus += against_lightgbm(var, setting, methods, truth)
    return pd.DataFrame(rows), pd.DataFrame(bands), gains, versus


def rain_scores(r: D.Rain, region: D.Region) -> tuple[pd.DataFrame, list, list]:
    obs = r.obs[r.test]
    train = r.obs[D.period(region.dates, D.TRAIN)]
    wet = np.where(train >= 1.0, train, np.nan)
    p95 = np.nanquantile(wet, 0.95, axis=0)
    years = region.dates.year.to_numpy()[r.test]

    def r95p(field: np.ndarray) -> float:
        """Mean yearly rain falling on days above the observed wet-day 95th percentile, averaged over cells."""
        heavy = np.where(np.isfinite(obs) & (field > p95), field, 0.0)
        return float(np.mean([heavy[years == y].sum(axis=0).mean() for y in np.unique(years)]))

    observed = r95p(np.nan_to_num(obs))
    rows, gains, versus = [], [], []
    for setting, methods in r.preds.items():
        for method, pred in methods.items():
            row = {"variable": "rain", "setting": setting, "method": method, **errors(pred, obs)}
            for mm in D.THRESHOLDS_MM:
                c = metrics.categorical_stats(pred, obs, mm, np.isfinite(obs))
                row[f"csi_{mm}"], row[f"freq_{mm}"] = metrics.csi(c), metrics.frequency_bias(c)
            row["r95p_ratio"] = r95p(pred) / observed
            rows.append(row)
        gains.append(gain("rain", setting, methods, obs))
        versus += against_lightgbm("rain", setting, methods, obs)
    return pd.DataFrame(rows), gains, versus


def map_figure(t: D.Temperature, region: D.Region, path: Path) -> str:
    """One hot test day: ERA5 as issued, interpolated, downscaled without this place's past, and ERA5-Land."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    truth = t.fine[t.test]
    i = int(np.argsort(truth.mean(axis=1))[int(0.9 * len(truth))])
    day = region.dates[t.test[i]].date()
    coarse = region.coarse["tmax"][t.test[i]].reshape(G.COARSE.height, G.COARSE.width)

    def fine(values: np.ndarray) -> np.ndarray:
        out = np.full(t.mask.shape, np.nan)
        out[t.mask] = values
        return out

    panels = {
        "ERA5 (0.25 deg)": (coarse, G.COARSE),
        "Bilinear": (fine(t.preds["unseen"]["bilinear"][i]), G.FINE),
        "LightGBM, place left out": (fine(t.preds["unseen"]["LightGBM"][i]), G.FINE),
    }
    networks = {"U-Net": "U-Net, place left out", "U-Net, no position": "U-Net without position, left out"}
    for method, title in networks.items():
        if method in t.preds["unseen"]:
            panels[title] = (fine(t.preds["unseen"][method][i]), G.FINE)
    panels["ERA5-Land (0.1 deg)"] = (fine(truth[i]), G.FINE)
    lo, hi = np.nanpercentile(truth[i], [1, 99])
    columns = (len(panels) + 1) // 2
    fig, axes = plt.subplots(2, columns, figsize=(5.5 * columns, 8), constrained_layout=True)
    for ax in axes.ravel()[len(panels) :]:
        ax.set_axis_off()
    for ax, (title, (field, grid)) in zip(axes.ravel(), panels.items(), strict=False):
        h = grid.step / 2
        image = ax.imshow(field, extent=(grid.lon[0] - h, grid.lon[-1] + h, grid.lat[-1] - h, grid.lat[0] + h),
                          vmin=lo, vmax=hi, cmap="RdYlBu_r", interpolation="nearest")  # fmt: skip
        ax.set_xlim(G.FINE.lon[0], G.FINE.lon[-1])
        ax.set_ylim(G.FINE.lat[-1], G.FINE.lat[0])
        ax.set_title(title)
    fig.colorbar(image, ax=axes, shrink=0.8, label="Daily maximum temperature, degC")
    fig.suptitle(f"{day}")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return str(day)


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(r) + " |" for r in rows), ""]  # fmt: skip


def build_report(temp: pd.DataFrame, bands: pd.DataFrame, rain: pd.DataFrame, gains: list, day: str,
                 objective: str, versus: list) -> str:  # fmt: skip
    lines = [
        "# Downscaling over Northeast India and West Bengal", "",
        "Generated by `meghdristi models downscale`. Trained on 2001-2014, tuned on 2015-2016, scored on 2017-2019.",
        "Box 21.5-29.5 N, 85.8-97.5 E. Reading: `downscaling_notes.md`.", "",
        "**What the temperature result can and cannot say.** The 0.1 degree target is ERA5-Land, a model",
        "driven by ERA5, not a measurement. A good score means the method reproduces that finer model; it does not",
        "show that either is right on the ground.", "",
    ]  # fmt: skip
    for var, name in (("tmax", "Maximum"), ("tmin", "Minimum")):
        lines += [f"## {name} temperature: ERA5 to ERA5-Land, degC", ""]
        for setting, label in SETTINGS.items():
            sub = temp[(temp.variable == var) & (temp.setting == setting)]
            days = "hottest" if var == "tmax" else "coldest"
            lines += [f"### At {label}", ""]
            lines += table(
                ["Method", "bias", "MAE", "RMSE", f"RMSE, {days} 5% of days", "fine pattern: variance", "correlation"],
                [[r.method, f"{r.bias:+.2f}", f"{r.mae:.2f}", f"{r.rmse:.2f}", f"{r.rmse_extreme:.2f}",
                  f"{r.detail_variance:.2f}", f"{r.detail_corr:.2f}"] for r in sub.itertuples()],
            )  # fmt: skip
    lines += ["The fine pattern is each pixel minus the mean of the 55 km around it. Variance 1 means as much",
              "detail as ERA5-Land has; correlation says whether the detail is in the right places.", ""]  # fmt: skip
    lines += ["## RMSE by height, places left out, degC", ""]
    sub = bands[bands.setting == "unseen"]
    order = [label for *_, label in BANDS if label in set(sub.band)]
    for var, name in (("tmax", "Maximum"), ("tmin", "Minimum")):
        wide = sub[sub.variable == var].pivot_table(index="method", columns="band", values="rmse", sort=False)
        lines += [f"{name} temperature.", ""]
        lines += table(["Method", *order], [[m, *(f"{wide.loc[m, b]:.2f}" for b in order)] for m in wide.index])
    lines += ["## Rain: ERA5 to IMD observations, 0.25 degree", "",
              f"LightGBM here uses a {objective} loss, chosen on the tuning years. R95p is the yearly rain on very wet",
              "days (above the observed 95th percentile), as a share of the observed amount.", ""]  # fmt: skip
    for setting, label in SETTINGS.items():
        sub = rain[rain.setting == setting]
        lines += [f"### At {label}", ""]
        lines += table(
            ["Method", "bias, mm", "MAE", "RMSE", "CSI 2.5", "CSI 15.6", "CSI 64.5", "frequency 64.5", "R95p share"],
            [[r["method"], f"{r['bias']:+.2f}", f"{r['mae']:.2f}", f"{r['rmse']:.2f}", f"{r['csi_2.5']:.2f}",
              f"{r['csi_15.6']:.2f}", f"{r['csi_64.5']:.2f}", f"{r['freq_64.5']:.2f}", f"{r['r95p_ratio']:.2f}"]
             for r in sub.to_dict("records")],
        )  # fmt: skip
    lines += ["## LightGBM against the best simple method", "",
              "Share by which RMSE falls, with a 95% interval from resampling 14-day blocks. Below zero: worse.", ""]
    lines += table(
        ["Variable", "Setting", "Learned method", "Best simple method", "RMSE gain", "95% interval"],
        [[v, SETTINGS[s], ours, ref, f"{g:+.1%}", f"{lo:+.1%} to {hi:+.1%}"] for v, s, ours, ref, g, lo, hi in gains],
    )
    if versus:
        lines += ["## U-Net against LightGBM", "",
                  "Share by which the U-Net lowers RMSE below the matching LightGBM method (same target, same data),",
                  "with a 95% interval from resampling 14-day blocks. Below zero: worse. One seed per network.", ""]
        lines += table(
            ["Variable", "Setting", "U-Net method", "Compared with", "RMSE gain", "95% interval"],
            [[v, SETTINGS[s], ours, ref, f"{g:+.1%}", f"{lo:+.1%} to {hi:+.1%}"]
             for v, s, ours, ref, g, lo, hi in versus],
        )  # fmt: skip
    lines += [f"![Downscaled maximum temperature on {day}](downscaling_maps.png)", ""]
    return "\n".join(lines)


def run(out: Path | None = None) -> Path:
    out = out or project_root() / "reports"
    region = D.load_region()
    temps, bands, gains, versus, day = [], [], [], [], ""
    for var in ("tmax", "tmin"):
        result = D.run_temperature(region, var)
        for name in (var, f"unseen_{var}"):  # `models unet`, then `models unet-unseen`
            add_unet(result.preds, name, result.preds["unseen"]["LightGBM"].shape)
        scores, by_band, gain, against = temperature_scores(result, region, var)
        temps.append(scores)
        bands.append(by_band)
        gains += gain
        versus += against
        if var == "tmax":
            day = map_figure(result, region, out / "downscaling_maps.png")
    wet = D.run_rain(region)
    add_unet(wet.preds, "rain", wet.preds["unseen"]["LightGBM"].shape)
    rain, gain, against = rain_scores(wet, region)
    gains += gain
    versus += against
    temp, by_band = pd.concat(temps, ignore_index=True), pd.concat(bands, ignore_index=True)
    pd.concat([temp, rain], ignore_index=True).to_csv(out / "downscaling_scores.csv", index=False, float_format="%.4f")
    path = out / "downscaling.md"
    path.write_text(build_report(temp, by_band, rain, gains, day, wet.objective, versus), encoding="utf-8")
    return path
