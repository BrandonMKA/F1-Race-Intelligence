import pytest

from pipeline.v2.packed_telemetry import pack, unpack


def test_roundtrip():
    record = {
        "duration": 10,
        "samples": [
            {
                "t": 0,
                "speed": 100,
                "throttle": None,
                "brake": 0,
                "n_gear": 3,
                "rpm": 5000,
            }
        ],
    }
    assert unpack(pack(record)) == record


def test_reject_unknown_fields():
    with pytest.raises(ValueError):
        pack({"samples": [{"t": 0}]})
