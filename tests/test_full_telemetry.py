from pipeline.v2.full_telemetry import compact, windows


def test_windows_bounded():
    rows = {
        i: {"date_start": f"2026-01-01T00:{i:02d}:00+00:00", "lap_duration": 60}
        for i in range(1, 11)
    }
    groups = list(windows(rows, list(rows), seconds=180))
    assert [len(g) for g in groups] == [3, 3, 3, 1]
    assert [x[0] for g in groups for x in g] == list(rows)


def test_compact_retains_transitions():
    rows = [
        {"t": i / 10, "brake": 100 if i == 3 else 0, "n_gear": 4} for i in range(10)
    ]
    out = compact(rows, 1)
    assert [r["t"] for r in out] == [0, 0.2, 0.3, 0.4, 0.9]
