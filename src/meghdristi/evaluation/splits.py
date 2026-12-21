"""Time splits and the leakage rules that go with them.

Temporal split (blueprint 4.9): train 1981-2018, validation 2019-2021, test 2022-2025 (touch it once the model is
final). The NWP archive only starts in February 2024, so models that use NWP are scored by rolling-origin month
blocks: each test month is predicted by a model fitted on earlier data only, with an embargo in between.

Leakage rules enforced here and in tests/test_baselines.py:
* a model is fitted on dates inside its training period only (climatology, standardisation statistics, ridge weights);
* an input for a forecast issued on day I may use observations up to day I - OBS_LAG only;
* in rolling-origin CV a training target must be known before the earliest forecast of the test month is issued.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd

TRAIN = ("1981-01-01", "2018-12-31")
VAL = ("2019-01-01", "2021-12-31")
TEST = ("2022-01-01", "2025-12-31")

# Forecast for valid day V at lead L is issued on day V - L (00 UTC). The newest complete observed day at that
# moment is the day before the issue day, so a model may read observations up to V - L - OBS_LAG, with OBS_LAG = 1.
OBS_LAG = 1
EMBARGO_DAYS = 7

SEASONS = {
    "winter": (1, 2),
    "pre-monsoon": (3, 4, 5),
    "monsoon": (6, 7, 8, 9),
    "post-monsoon": (10, 11, 12),
}


def period_mask(dates: pd.DatetimeIndex, period: tuple[str, str]) -> np.ndarray:
    """True for dates inside [start, end] (both inclusive)."""
    return np.asarray((dates >= pd.Timestamp(period[0])) & (dates <= pd.Timestamp(period[1])))


def season_of(dates: pd.DatetimeIndex) -> np.ndarray:
    """Season name of every date."""
    out = np.empty(len(dates), dtype=object)
    for name, months in SEASONS.items():
        out[np.isin(dates.month, months)] = name
    return out


def check_periods() -> None:
    """The three periods must be consecutive and must not overlap."""
    bounds = [pd.Timestamp(p[0]) for p in (TRAIN, VAL, TEST)] + [pd.Timestamp(TEST[1])]
    ends = [pd.Timestamp(p[1]) for p in (TRAIN, VAL, TEST)]
    for i in range(2):
        if ends[i] >= bounds[i + 1]:
            raise AssertionError(f"period {i} overlaps the next one")
        if bounds[i + 1] - ends[i] != pd.Timedelta(days=1):
            raise AssertionError(f"gap between period {i} and the next one")


def rolling_origin_months(
    dates: pd.DatetimeIndex,
    first_test_month: str,
    last_test_month: str,
    lead: int,
    embargo_days: int = EMBARGO_DAYS,
) -> Iterator[tuple[str, np.ndarray, np.ndarray]]:
    """Yield (month, train_mask, test_mask) over `dates` (valid days) for forecasts at `lead` days.

    The test mask is one calendar month of valid days. The earliest forecast of that month was issued `lead` days
    earlier, so training targets must lie before (month start - lead - embargo_days): expanding window, past only.
    """
    for month in pd.period_range(first_test_month, last_test_month, freq="M"):
        start = month.start_time
        test = np.asarray((dates >= start) & (dates <= month.end_time.normalize()))
        train = np.asarray(dates < start - pd.Timedelta(days=lead + embargo_days))
        yield str(month), train, test
