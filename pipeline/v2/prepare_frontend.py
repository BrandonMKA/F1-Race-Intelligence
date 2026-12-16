"""Stage a verified local-only publication candidate for Vite."""

import json
import re
import shutil
import tempfile
from pathlib import Path

from pipeline.v2.cold_storage import materialized
from pipeline.v2.publish import verify


def main():
    root = Path(__file__).resolve().parents[2]
    snapshots = root / "local-data/snapshots"
    identity = json.loads((snapshots / "latest.json").read_text())["snapshot_id"]
    if not re.fullmatch(r"[a-f0-9]{64}", identity):
        raise ValueError("Invalid snapshot identifier")
    source = snapshots / identity
    verify(source)
    public = root / "frontend/public"
    target = public / "data"
    if target.exists() and not (target / "manifest.json").is_file():
        raise ValueError("Refusing to replace an unrecognized data directory")
    with tempfile.TemporaryDirectory(dir=public, prefix=".snapshot-") as temp:
        stage = Path(temp) / "data"
        with materialized(source) as restored:
            shutil.copytree(restored, stage)
        verify(stage)
        old = Path(temp) / "previous"
        if target.exists():
            target.rename(old)
        try:
            stage.rename(target)
        except Exception:
            if old.exists():
                old.rename(target)
            raise
    print(f"Prepared local-only snapshot {identity[:12]}. Do not deploy this data.")


if __name__ == "__main__":
    main()
