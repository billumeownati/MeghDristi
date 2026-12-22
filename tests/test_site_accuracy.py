import json

import pytest

from meghdristi.evaluation.site_accuracy import write_past

SCORES = """period,variable,lead,forecast,n,bias,mae,rmse,coverage
2025,tmax,1,MeghDristi,100,0.5,1.0,1.0,0.9
2025,tmax,1,raw ECMWF,100,-1.0,2.0,2.0,
2025,tmax,1,climatology,100,0.0,3.0,3.0,
2026,tmax,1,MeghDristi,300,-0.1,1.5,2.0,0.7
2026,tmax,1,raw ECMWF,300,-1.0,2.0,2.0,
2026,tmax,1,climatology,300,0.0,3.0,3.0,
"""


def test_periods_are_pooled_by_number_of_comparisons(tmp_path):
    (tmp_path / "verification_scores.csv").write_text(SCORES, encoding="utf-8")
    (tmp_path / "verification.md").write_text("Generated. 2025-08-01 to 2026-07-31, 100 places,\n", encoding="utf-8")

    data = json.loads(write_past(tmp_path, tmp_path / "past.json").read_text(encoding="utf-8"))

    assert (data["first"], data["last"], data["places"]) == ("2025-08-01", "2026-07-31", 100)
    [day] = data["variables"]["tmax"]
    assert day["ours"]["rmse"] == pytest.approx((0.25 * 1.0 + 0.75 * 4.0) ** 0.5)
    assert day["ours"]["bias"] == pytest.approx(0.05)
    assert day["ours"]["coverage"] == pytest.approx(0.75)
    assert day["raw"] == {"rmse": pytest.approx(2.0), "bias": pytest.approx(-1.0)}
