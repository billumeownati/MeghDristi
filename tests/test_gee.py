import json

import pandas as pd
import pytest

from meghdristi.data import gee


def test_histogram_fractions_sum_to_one_and_map_class_codes():
    f = gee.histogram_to_fractions({"10": 60.0, "40": 30.0, "50": 10.0})
    assert f["lc_tree"] == pytest.approx(0.6)
    assert f["lc_crop"] == pytest.approx(0.3)
    assert f["lc_built"] == pytest.approx(0.1)
    assert f["lc_water"] == 0.0
    assert sum(f.values()) == pytest.approx(1.0)
    assert len(f) == len(gee.LC_CLASSES) == 11  # all ESA WorldCover v200 classes, incl. 100 = moss and lichen
    assert gee.histogram_to_fractions({"100": 5.0})["lc_moss"] == 1.0


def test_histogram_fractions_handles_empty_and_unknown_codes():
    assert sum(gee.histogram_to_fractions(None).values()) == 0.0
    assert sum(gee.histogram_to_fractions({}).values()) == 0.0
    f = gee.histogram_to_fractions({"10": 1.0, "255": 1.0})  # 255 is not a WorldCover class
    assert f["lc_tree"] == pytest.approx(0.5)


def test_cells_frame_matches_web_cells_file():
    cells = gee.cells_frame()
    assert list(cells.columns) == ["cell_id", "lat", "lon"]
    assert cells["cell_id"].tolist() == list(range(len(cells)))
    assert len(cells) == 4964


def test_assemble_joins_groups_and_derives_tpi_and_built_fraction(tmp_path, monkeypatch):
    monkeypatch.setenv("MEGHDRISTI_ROOT", str(tmp_path))
    root = tmp_path / "data" / "raw" / "gee"
    for group, rows in {
        "dem": [{"cell_id": 0, "elev_mean": 500.0}, {"cell_id": 1, "elev_mean": 100.0}],
        "tpi": [{"cell_id": 0, "elev_r25": 400.0}, {"cell_id": 1, "elev_r25": 150.0}],
        "built": [{"cell_id": 0, "ghsl_mean_m2": 2500.0}, {"cell_id": 1, "ghsl_mean_m2": 20000.0}],
        "landcover": [
            {"cell_id": 0, "histogram": {"10": 1.0}},
            {"cell_id": 1, "histogram": None},
        ],
    }.items():
        (root / group).mkdir(parents=True)
        (root / group / "batch_000.json").write_text(json.dumps(rows), encoding="utf-8")
    cells = pd.DataFrame({"cell_id": [0, 1], "lat": [10.0, 11.0], "lon": [70.0, 71.0]})
    t = gee.assemble(cells).set_index("cell_id")
    assert t.loc[0, "tpi25"] == 100.0 and t.loc[1, "tpi25"] == -50.0  # ridge vs valley
    assert "elev_r25" not in t.columns
    assert t.loc[0, "ghsl_built_frac"] == pytest.approx(0.25)
    assert t.loc[1, "ghsl_built_frac"] == 1.0  # clipped: a pixel cannot be more than fully built
    assert t.loc[0, "lc_tree"] == 1.0 and t.loc[1, "lc_tree"] == 0.0
