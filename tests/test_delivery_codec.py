import gzip
import json

from pipeline.v2.delivery_codec import compact, expand


def test_delivery_compaction_keeps_original_precision():
    record = dict(
        columns=dict(
            t=[n / 1000 for n in range(500)],
            x=list(range(-250, 250)),
            y=list(range(600, 100, -1)),
        )
    )
    original = gzip.compress(json.dumps(record).encode())
    result = compact(record, original)
    assert len(result) < len(original)
    assert expand(json.loads(gzip.decompress(result))) == record
    record["columns"]["t"][1] = 0.00101
    original = gzip.compress(json.dumps(record).encode())
    assert compact(record, original) == original


def test_delivery_inventory_rejects_extra_file_or_changed_size(tmp_path):
    import hashlib

    import pytest

    from pipeline.v2.static_delivery import verify_tree

    (tmp_path / "index.html").write_bytes(b"safe")
    hashes = {"index.html": hashlib.sha256(b"safe").hexdigest()}
    verify_tree(tmp_path, hashes, 4)
    with pytest.raises(ValueError, match="budget"):
        verify_tree(tmp_path, hashes, 5)
    (tmp_path / "leak.pack").write_bytes(b"private")
    with pytest.raises(ValueError, match="Unexpected"):
        verify_tree(tmp_path, hashes, 4)
