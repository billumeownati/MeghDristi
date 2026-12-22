import pandas as pd
import pytest

pytest.importorskip("scipy")
pytest.importorskip("pyarrow")

from meghdristi.models import retrain  # noqa: E402


def table(tmax, tmin, rain):
    return pd.DataFrame(
        {"current": [2.0, 2.0, 10.0], "candidate": [tmax, tmin, rain]}, index=["tmax", "tmin", "rain"]
    )


def test_switch_needs_two_better_variables_and_none_clearly_worse():
    assert retrain.rule(table(1.9, 1.9, 10.0))
    assert retrain.rule(table(1.9, 1.9, 10.09))
    assert not retrain.rule(table(1.9, 2.0, 10.0))  # only one better
    assert not retrain.rule(table(1.9, 1.9, 10.2))  # rain 2% worse
