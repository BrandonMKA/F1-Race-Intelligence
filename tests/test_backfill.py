from pipeline.v2.backfill import select_batch


def test_detail_batches_are_ordered_and_skip_ineligible():
    events = [
        {"season": 2022, "round_number": 1, "lap_count": 10},
        {"season": 2026, "round_number": 3, "lap_count": 0},
        {"season": 2026, "round_number": 2, "lap_count": 10},
        {"season": 2026, "round_number": 1, "lap_count": 10},
        {"season": 2025, "round_number": 1, "lap_count": 10},
    ]
    assert select_batch(events, 2018, 2026, 0, 2) == [events[2], events[3]]
    assert select_batch(events, 2018, 2026, 2, 2) == [events[4]]
    assert select_batch(events, 2018, 2026, 3, 2) == []
