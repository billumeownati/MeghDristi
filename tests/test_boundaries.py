import pandas as pd
import pytest

from meghdristi.data.boundaries import LAYERS, layer_path
from meghdristi.db.geography import district_ids


def test_layers_unpack_under_their_own_folders():
    assert layer_path("states").parts[-3:] == ("state", "unpacked", "state_NWIC.GeoJSON")
    assert all(spec["url"].startswith("https://nwdp.nwic.gov.in/") for spec in LAYERS.values())


def test_district_ids_keep_the_codes_and_number_the_uncoded_ones():
    assert district_ids(pd.Series(["006", "999", "525", "999"])).tolist() == [6, 1000, 525, 1001]


def test_district_ids_refuse_repeated_codes():
    with pytest.raises(ValueError):
        district_ids(pd.Series(["006", "006"]))


def test_outline_drops_the_gaps_and_specks_between_states():
    pytest.importorskip("shapely")
    from shapely.geometry import Polygon, box

    from meghdristi.data.boundaries_web import outline_of

    ring = Polygon(box(70, 10, 80, 20).exterior, [box(74, 14, 74.01, 14.01).exterior])  # a gap between two states
    island, speck = box(92, 11, 93, 12), box(90, 9, 90.0001, 9.0001)
    out = outline_of([ring, island, speck])
    assert len(out.geoms) == 2
    assert not any(len(p.interiors) for p in out.geoms)
