import json

from pipeline.v2.rights_inventory import inventory


def test_mixed_and_unknown(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "events.json").write_text(
        json.dumps(
            [
                {"event_id": "2026-01-race", "source": "jolpica+openf1"},
                {"event_id": "2026-02-race", "source": "mystery"},
            ]
        )
    )
    (tmp_path / "research-model.json").write_text("{}")
    report = inventory(tmp_path)
    assert not report["public_release_authorized"]
    assert report["events"][0]["review_dependencies"] == ["jolpica", "openf1"]
    assert report["events"][1]["review_dependencies"] == ["unknown-provenance"]
    assert report["derived_model_present"]
    assert not report["problems"]


def test_symlink(tmp_path):
    (tmp_path / "link").symlink_to(tmp_path / "absent")
    assert inventory(tmp_path)["problems"]


def test_missing(tmp_path):
    assert inventory(tmp_path / "absent")["problems"]


def test_duplicate(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    row = {"event_id": "same", "source": "fastf1"}
    (data / "events.json").write_text(json.dumps([row, row]))
    assert inventory(tmp_path)["problems"]
