"""A U-Net for the downscaling study, scored against the same data, splits and settings as ``downscale.py``.

LightGBM sees one point at a time; the network sees the whole map at once, with terrain as extra channels. It is
given the same information: interpolated ERA5 fields, heights, position and season.

* Temperature: predicts what to add to interpolated ERA5 to get ERA5-Land, maximum and minimum together. At places
  with a known past a second network learns on top of each pixel's monthly offset. At places left out, the held-out
  blocks are removed from the loss (their inputs, which are known everywhere, stay).
* Rain: predicts IMD rain. Squared error or Tweedie loss is chosen on the tuning years.

Predictions for the test years go to ``data/interim/downscale/unet_*.npz``; ``models downscale`` scores them beside the
other methods. Needs PyTorch (``uv sync --extra dl``); one seed per model.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from meghdristi.data import gee_downscale as G
from meghdristi.models import downscale as D

log = logging.getLogger(__name__)

WIDTH = 32
BATCH = 16
MAX_EPOCHS = 60
PATIENCE = 8
LEARNING_RATE = 1e-3
TWEEDIE_POWER = 1.5
LEVELS = 3  # halvings, so that map sides must be multiples of 2 ** LEVELS


# --- network --------------------------------------------------------------------------------------------------


def block(inputs: int, outputs: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    for channels in (inputs, outputs):
        layers += [nn.Conv2d(channels, outputs, 3, padding=1, padding_mode="replicate"),
                   nn.GroupNorm(8, outputs), nn.SiLU()]  # fmt: skip
    return nn.Sequential(*layers)


class UNet(nn.Module):
    def __init__(self, inputs: int, outputs: int, width: int = WIDTH):
        super().__init__()
        sizes = [width * 2**i for i in range(LEVELS + 1)]
        self.down = nn.ModuleList(block(a, b) for a, b in zip([inputs, *sizes[:-1]], sizes, strict=True))
        self.up = nn.ModuleList(block(sizes[i + 1] + sizes[i], sizes[i]) for i in reversed(range(LEVELS)))
        self.head = nn.Conv2d(width, outputs, 1)
        # Start by predicting no change.
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        height, width = x.shape[-2:]
        multiple = 2**LEVELS
        x = F.pad(x, (0, -width % multiple, 0, -height % multiple), mode="replicate")
        kept = []
        for i, layer in enumerate(self.down):
            x = layer(x if i == 0 else F.max_pool2d(x, 2))
            kept.append(x)
        for layer, skip in zip(self.up, reversed(kept[:-1]), strict=True):
            x = layer(torch.cat([F.interpolate(x, scale_factor=2, mode="bilinear", align_corners=False), skip], 1))
        return self.head(x)[..., :height, :width]


# --- inputs ---------------------------------------------------------------------------------------------------


@dataclass
class Inputs:
    """Network inputs on one grid: fields that change by day, fields that do not, and the time of year."""

    daily: torch.Tensor  # (days, fields, height, width), standardised
    fixed: torch.Tensor  # (fields, height, width)
    season: torch.Tensor  # (days, 2)

    @property
    def channels(self) -> int:
        return self.daily.shape[1] + self.fixed.shape[0] + 2

    def __call__(self, days: torch.Tensor) -> torch.Tensor:
        x = self.daily[days]
        n, _, height, width = x.shape
        fixed = self.fixed.expand(n, -1, -1, -1)
        season = self.season[days][:, :, None, None].expand(n, 2, height, width)
        return torch.cat([x, fixed, season], 1)


def on_grid(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """(days, points) onto (days, height, width), NaN off the mask."""
    out = np.full((len(values), *mask.shape), np.nan, dtype=np.float32)
    out[:, mask] = values
    return out


def build_inputs(region: D.Region, pts: D.Points, shape: tuple[int, int], land: np.ndarray, device: str,
                 position: bool = True) -> Inputs:  # fmt: skip
    """`pts` covers every point of the grid, row by row; `land` is the (height, width) mask of scored points.

    `position` gives the network latitude and longitude, as LightGBM has them.
    """
    days = np.arange(len(region.dates))
    train = D.period(region.dates, D.TRAIN)
    fields = []
    for name in ("tmax", "tmin", "rain"):
        value = np.concatenate([D.interpolated(region, pts, name, days[i : i + 365]) for i in range(0, len(days), 365)])
        if name == "rain":
            value = np.log1p(np.maximum(value, 0.0))
        value = (value - value[train].mean()) / value[train].std()
        fields.append(value.reshape(len(days), *shape).astype(np.float32))
    static = [pts.elev / 1000.0, (pts.elev - pts.coarse_elev) / 500.0, pts.elev_std / 300.0,
              land.ravel().astype(np.float32)]  # fmt: skip
    if position:
        static += [(pts.lat - pts.lat.mean()) / pts.lat.std(), (pts.lon - pts.lon.mean()) / pts.lon.std()]
    fixed = np.stack(static).reshape(-1, *shape)
    phase = 2 * np.pi * (region.dates.dayofyear.to_numpy() - 1) / 365.25
    season = np.stack([np.sin(phase), np.cos(phase)], axis=1)
    return Inputs(
        torch.from_numpy(np.stack(fields, axis=1)).to(device),
        torch.from_numpy(fixed.astype(np.float32)).to(device),
        torch.from_numpy(season.astype(np.float32)).to(device),
    )


# --- training -------------------------------------------------------------------------------------------------


def masked_mean(values: torch.Tensor, keep: torch.Tensor) -> torch.Tensor:
    return (values * keep).sum() / keep.sum().clamp(min=1)


def squared_error(out: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    return (out - target) ** 2


def tweedie(out: torch.Tensor, target: torch.Tensor, power: float = TWEEDIE_POWER) -> torch.Tensor:
    """Tweedie deviance (without its constant) for a network that outputs the logarithm of the mean."""
    f = out.clamp(-10, 8)
    return -target * torch.exp((1 - power) * f) / (1 - power) + torch.exp((2 - power) * f) / (2 - power)


def fit(inputs: Inputs, target: torch.Tensor, keep: np.ndarray, train: np.ndarray, val: np.ndarray, loss,
        seed: int = 0, max_epochs: int = MAX_EPOCHS, width: int = WIDTH,
        crop: tuple[int, int] | None = None) -> tuple[UNet, int]:  # fmt: skip
    """Train on the pixels in `keep`; stop when the tuning-year loss stops falling and return the best network.

    `crop` trains on a random (height, width) window of the map each step; tuning always uses whole maps.
    """
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    device = inputs.daily.device
    net = UNet(inputs.channels, target.shape[1], width).to(device)
    best_state, best, best_epoch = None, np.inf, 0
    optimiser = torch.optim.AdamW(net.parameters(), lr=LEARNING_RATE, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimiser, LEARNING_RATE * 2, epochs=max_epochs, steps_per_epoch=-(-len(train) // BATCH), pct_start=0.1
    )
    mixed = device.type == "cuda"
    scaler = torch.amp.GradScaler(enabled=mixed)
    where = torch.from_numpy(keep).to(device)

    everywhere = (slice(None), slice(None))

    def batch_loss(days: torch.Tensor, at: tuple[slice, slice] = everywhere) -> torch.Tensor:
        with torch.autocast(device.type, enabled=mixed):
            out = net(inputs(days)[..., at[0], at[1]])
        y = target[days][..., at[0], at[1]]
        ok = torch.isfinite(y) & where[at]
        return masked_mean(loss(out.float(), torch.nan_to_num(y)), ok)

    def window() -> tuple[slice, slice]:
        if crop is None:
            return everywhere
        top, left = (int(rng.integers(0, full - part + 1)) for full, part in zip(where.shape, crop, strict=True))
        return slice(top, top + crop[0]), slice(left, left + crop[1])

    train_days = torch.from_numpy(train).to(device)
    val_days = torch.from_numpy(val).to(device)
    for epoch in range(max_epochs):
        net.train()
        order = train_days[torch.from_numpy(rng.permutation(len(train))).to(device)]
        for start in range(0, len(order), BATCH):
            optimiser.zero_grad(set_to_none=True)
            value = batch_loss(order[start : start + BATCH], window())
            scaler.scale(value).backward()
            scaler.step(optimiser)
            scaler.update()
            schedule.step()
        net.eval()
        with torch.no_grad():
            parts = [(batch_loss(val_days[i : i + BATCH]).item(), len(val_days[i : i + BATCH]))
                     for i in range(0, len(val_days), BATCH)]  # fmt: skip
        score = sum(v * n for v, n in parts) / len(val_days)
        if score < best:
            best, best_epoch = score, epoch
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        elif epoch - best_epoch >= PATIENCE:
            break
    net.load_state_dict(best_state)
    return net, best_epoch + 1


@torch.no_grad()
def predict(net: UNet, inputs: Inputs, days: np.ndarray) -> np.ndarray:
    """(len(days), outputs, height, width)."""
    net.eval()
    index = torch.from_numpy(days).to(inputs.daily.device)
    parts = [net(inputs(index[i : i + BATCH])).float().cpu().numpy() for i in range(0, len(index), BATCH)]
    return np.concatenate(parts)


# --- temperature ----------------------------------------------------------------------------------------------


@dataclass
class TemperatureTask:
    """Both temperatures on the fine grid: what the network sees and what it has to add to interpolated ERA5."""

    inputs: Inputs
    mask: np.ndarray  # (height, width) land
    land: D.Points
    months: np.ndarray
    train: np.ndarray
    val: np.ndarray
    test: np.ndarray
    base: dict[str, np.ndarray]  # variable -> (days, land pixels) interpolated ERA5
    residual: dict[str, np.ndarray]  # variable -> ERA5-Land minus that
    scale: dict[str, float]


def temperature_task(region: D.Region, device: str, position: bool = True) -> TemperatureTask:
    fine = {v: D.load_fine(v) for v in ("tmax", "tmin")}
    mask = fine["tmax"][1]
    if not np.array_equal(mask, fine["tmin"][1]):
        raise ValueError("maximum and minimum temperature cover different pixels")
    lat, lon = np.meshgrid(G.FINE.lat, G.FINE.lon, indexing="ij")
    pts = D.make_points(region, lat.ravel(), lon.ravel())
    inputs = build_inputs(region, pts, mask.shape, mask, device, position)
    train, val, test = (np.flatnonzero(D.period(region.dates, span)) for span in (D.TRAIN, D.VAL, D.TEST))
    days = np.arange(len(region.dates))
    land = D.make_points(region, lat[mask], lon[mask])
    base, residual = {}, {}
    for var, (values, _) in fine.items():
        base[var] = np.concatenate(
            [D.interpolated(region, land, var, days[i : i + 365]) for i in range(0, len(days), 365)]
        )
        residual[var] = values - base[var]
    scale = {v: float(r[train].std()) for v, r in residual.items()}
    return TemperatureTask(inputs, mask, land, region.dates.month.to_numpy(), train, val, test, base, residual, scale)


def fit_temperature(task: TemperatureTask, name: str, keep_land: np.ndarray, spans: list[np.ndarray],
                    take_off: dict[str, np.ndarray] | None = None, **options) -> tuple[list[dict], int]:  # fmt: skip
    """Train one network on the land pixels in `keep_land`; predict both temperatures there for each set of days."""
    started = time.time()
    months, names = task.months, list(task.residual)
    goal = {v: task.residual[v] - (0 if take_off is None else take_off[v][months - 1]) for v in names}
    target = torch.from_numpy(
        np.stack([on_grid(goal[v] / task.scale[v], task.mask) for v in names], axis=1)
    ).to(task.inputs.daily.device)  # fmt: skip
    keep = np.zeros(task.mask.shape, dtype=bool)
    keep[task.mask] = keep_land
    net, epochs = fit(task.inputs, target, keep, task.train, task.val, squared_error, **options)
    results = []
    for days in spans:
        out = predict(net, task.inputs, days)
        back = {v: 0 if take_off is None else take_off[v][months[days] - 1] for v in names}
        results.append(
            {v: task.base[v][days] + out[:, i][:, task.mask] * task.scale[v] + back[v] for i, v in enumerate(names)}
        )
    log.info("temperature, %s: best epoch %d, %.0f s", name, epochs, time.time() - started)
    return results, epochs


def run_temperature(region: D.Region, device: str, max_epochs: int = MAX_EPOCHS) -> dict[str, int]:
    task = temperature_task(region, device)
    months, train, test, land = task.months, task.train, task.test, task.land
    offsets = {v: D.month_offsets(r[train], months[train]).astype(np.float32) for v, r in task.residual.items()}
    folds = D.blocks_to_folds(land.lat, land.lon)
    preds = {v: {} for v in task.residual}
    epochs: dict[str, int] = {}

    def run(name: str, take_off: dict[str, np.ndarray] | None, keep_land: np.ndarray) -> dict[str, np.ndarray]:
        (values,), epochs[name] = fit_temperature(
            task, name, keep_land, [test], take_off, max_epochs=max_epochs
        )  # fmt: skip
        return values

    every = np.ones(task.mask.sum(), dtype=bool)
    for method, take_off in (("U-Net", None), ("offset + U-Net", offsets)):
        for var, value in run(f"all pixels, {method}", take_off, every).items():
            preds[var][f"seen|{method}"] = value
    for var in preds:
        preds[var]["unseen|U-Net"] = np.empty((len(test), task.mask.sum()), dtype=np.float32)
    for k in range(D.FOLDS):
        held = folds == k
        for var, value in run(f"fold {k + 1} of {D.FOLDS}", None, ~held).items():
            preds[var]["unseen|U-Net"][:, held] = value[:, held]
    for var, methods in preds.items():
        np.savez_compressed(D.cache_path(var), **{k: v.astype(np.float32) for k, v in methods.items()})
    return epochs


# --- rain ------------------------------------------------------------------------------------------------------


def run_rain(region: D.Region, device: str, max_epochs: int = MAX_EPOCHS) -> dict:
    obs, lat, lon = D.load_imd_rain(region.dates)
    shifted = D.rain_region(region)
    # The IMD points of the box as a full grid, north to south.
    lats = np.arange(lat.max(), lat.min() - 0.125, -0.25)
    lons = np.arange(lon.min(), lon.max() + 0.125, 0.25)
    row = np.rint((lat.max() - lat) / 0.25).astype(int)
    col = np.rint((lon - lon.min()) / 0.25).astype(int)
    shape = (len(lats), len(lons))
    land = np.zeros(shape, dtype=bool)
    land[row, col] = True
    grid_lat, grid_lon = np.meshgrid(lats, lons, indexing="ij")
    pts = D.make_points(shifted, grid_lat.ravel(), grid_lon.ravel())
    inputs = build_inputs(shifted, pts, shape, land, device)
    months = region.dates.month.to_numpy()
    train = np.flatnonzero(D.period(region.dates, D.TRAIN))[1:]  # the first day has no day before it
    val, test = (np.flatnonzero(D.period(region.dates, span)) for span in (D.VAL, D.TEST))
    scale = float(np.nanstd(obs[train]))
    grid = np.full((len(region.dates), *shape), np.nan, dtype=np.float32)
    grid[:, row, col] = obs / scale
    target = torch.from_numpy(grid[:, None]).to(device)
    losses = {"squared error": squared_error, "Tweedie": tweedie}
    epochs: dict[str, int] = {}

    def run(name: str, objective: str, keep_cells: np.ndarray) -> UNet:
        started = time.time()
        keep = np.zeros(shape, dtype=bool)
        keep[row[keep_cells], col[keep_cells]] = True
        net, epochs[name] = fit(inputs, target, keep, train, val, losses[objective], max_epochs=max_epochs)
        log.info("rain, %s: best epoch %d, %.0f s", name, epochs[name], time.time() - started)
        return net

    def amounts(net: UNet, days: np.ndarray, objective: str) -> np.ndarray:
        out = predict(net, inputs, days)[:, 0][:, row, col]
        out = np.exp(np.clip(out, -10, 8)) if objective == "Tweedie" else np.maximum(out, 0.0)
        return (out * scale).astype(np.float32)

    every = np.ones(len(lat), dtype=bool)
    tried = {}
    for objective in losses:
        net = run(f"all cells, {objective}", objective, every)
        error = float(np.sqrt(np.nanmean((amounts(net, val, objective) - obs[val]) ** 2)))
        tried[objective] = (error, net)
        log.info("rain, %s: tuning RMSE %.2f", objective, error)
    best = min(tried, key=lambda k: tried[k][0])
    net = tried[best][1]
    plain = amounts(net, test, best)
    mapped = D.map_months(months[train], months[test], amounts(net, train, best), obs[train], plain)

    unseen = np.empty_like(plain)
    folds = D.blocks_to_folds(lat, lon)
    for k in range(D.FOLDS):
        held = folds == k
        model = run(f"fold {k + 1} of {D.FOLDS}", best, ~held)
        unseen[:, held] = amounts(model, test, best)[:, held]
    np.savez_compressed(
        D.cache_path("rain"),
        **{"seen|U-Net": plain, "seen|U-Net + quantile mapping": mapped, "unseen|U-Net": unseen},
    )
    return {"objective": best, "epochs": epochs}


def run_all() -> None:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    log.info("training on %s", device)
    region = D.load_region()
    run_temperature(region, device)
    info = run_rain(region, device)
    log.info("rain loss chosen: %s", info["objective"])
