"""Offline checks of model chronology and reporting."""

from copy import deepcopy

import pytest

from pipeline.v2.research_model import evaluate


def fixture():
    return [
        {
            "event": {"season": 2025, "event_id": str(i), "digest": str(i)},
            "results": [
                {
                    "driver_code": str(j),
                    "constructor_name": str(j // 2),
                    "grid_position": j + 1,
                    "finish_position": 1 + (i + j) % 6,
                    "status": "Engine" if j == 1 else "Finished",
                    "points": int((i + j) % 6 < 3),
                }
                for j in range(6)
            ],
        }
        for i in range(6)
    ]


def test_target_and_future_results_do_not_influence_forecast():
    races = fixture()
    changed = deepcopy(races)
    for race in changed[4:]:
        for row in race["results"]:
            row["finish_position"] = 7 - row["finish_position"]
            row["points"] = 1 - row["points"]
    base = evaluate(races, warmup=2)
    other = evaluate(changed, warmup=2)
    assert base["4"] == other["4"]
    assert base["5"]["scores"] != other["5"]["scores"]
    assert base["4"]["training"] == 24
    assert base["4"]["test"]["count"] == 12
    assert "test" not in base["2"]
    assert "1" not in base
    for bins in base["4"]["test"]["bins"]:
        assert sum(cell[0] for cell in bins) == 12
    for values in base["4"]["scores"].values():
        assert all(0 <= value <= 1 for value in values)


def test_unranked_omitted_from_scoring_and_training():
    races = fixture()
    races[2]["results"][2]["finish_position"] = None
    report = evaluate(races, warmup=2)
    assert report["3"]["test"]["count"] == 5
    assert report["3"]["training"] == 17


def test_duplicate_driver_fails():
    races = fixture()
    races[1]["results"].append(races[1]["results"][0])
    with pytest.raises(ValueError):
        evaluate(races, warmup=2)


def test_unknown_status_excluded_only_from_retirement_sample():
    races = fixture()
    races[2]["results"][0]["status"] = "Unrecognized"
    report = evaluate(races, warmup=2)["3"]
    assert report["training"] == 18
    assert report["dnf_training"] == 17
    assert sum(b[0] for b in report["test"]["bins"][-1]) == 5
