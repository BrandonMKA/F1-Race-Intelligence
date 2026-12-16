from pipeline.v2.full_circuit import bounds, partition, valid_partition


def test_partition_validation():
    identity = {"duration": 300, "index": 0}
    value = partition(identity, [{"t": 0, "x": 1, "y": 2}])
    assert valid_partition(value, identity)
    assert not valid_partition(value, {"duration": 300, "index": 1})
    value["columns"]["t"].append(1)
    assert not valid_partition(value, identity)


def test_bounds_include_retirement_and_complete_laps():
    rows = {
        1: {"date_start": "2026-01-01T00:00:00+00:00", "lap_duration": 90},
        2: {"date_start": "2026-01-01T00:02:00+00:00", "lap_duration": None},
    }
    start, end = bounds([(1, 2, rows)])
    assert (end - start).total_seconds() == 120
