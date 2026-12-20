import math

import pandas as pd
import pytest

from meghdrishti.data.climate_indices import parse_psl_monthly

SAMPLE = """          1870        2026
 1870    -1.00   -1.20   -0.83   -0.81   -1.27   -1.08   -1.04   -0.88   -0.53   -0.92   -0.79   -0.79
 2026     0.10    0.20  -99.99  -99.99  -99.99  -99.99  -99.99  -99.99  -99.99  -99.99  -99.99  -99.99
  -99.99
  NINA34
 5N-5S 170W-120W
"""


def test_parses_years_and_months():
    s = parse_psl_monthly(SAMPLE, "nino34")
    assert s.index[0] == pd.Timestamp("1870-01-01")
    assert s.loc["1870-03-01"] == pytest.approx(-0.83)


def test_fill_values_dropped_and_header_footer_ignored():
    s = parse_psl_monthly(SAMPLE, "nino34")
    assert s.index[-1] == pd.Timestamp("2026-02-01")
    assert not any(math.isnan(v) for v in s)
    assert len(s) == 12 + 2


def test_empty_input_raises():
    with pytest.raises(ValueError):
        parse_psl_monthly("nothing here", "x")
