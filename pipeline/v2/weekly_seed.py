"""Create a pinned weekly recovery seed from the locally qualified correction."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from pipeline.v2 import durable_bundle, release_transport, weekly_detail
from pipeline.v2.archive_audit import check_snapshot
from pipeline.v2.deployment_plan import fingerprint
from pipeline.v2.retention_activation import qualified_gate, verify_database
from pipeline.v2.weekly_candidate import qualify
from pipeline.v2.weekly_gate import seal


def prepare(root, output, apply=False):
    root, output = map(weekly_detail.safe, (root, output))
    if not output.is_relative_to(root / ".review"):
        raise ValueError("Seed must be under .review")
    durable_bundle.vacant(output, root / "local-data", root / "frontend")
    site = ".review/two-season-qualified/site"
    report = ".review/two-season-qualified/delivery.json"
    history, protected, candidate = qualified_gate(root, site, report)
    state = root / "local-data"
    source = state / "snapshots" / history["current"]
    meta, events, *_ = check_snapshot(source)
    from pipeline.v2.capabilities import public_events

    active = set(public_events(events))
    packed = root / "frontend/telemetry-packed"
    pin, files = fingerprint(packed)
    selected = {
        name: sha for name, sha in files.items() if name.split("/")[0] in active
    }
    if {name.split("/")[0] for name in selected} != active:
        raise ValueError("Missing seed race detail")
    result = dict(
        snapshot=meta["snapshot_id"],
        protected=protected,
        candidate=candidate,
        events=len(active),
        publication_authorized=False,
    )
    if not apply:
        return result
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        incoming = work / "state"
        incoming.mkdir()
        for name in ("warehouse.duckdb", "operations.json"):
            shutil.copyfile(state / name, incoming / name)
        snapshots = incoming / "snapshots"
        snapshots.mkdir()
        shutil.copytree(source, snapshots / source.name)
        verify_database(incoming / "warehouse.duckdb", source.name, work / "verify-db")
        seal(incoming, local_seed=True)
        detail = work / "detail"
        detail.mkdir()
        for name in selected:
            dest = detail / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(packed / name, dest)
        detail_pin, copied = fingerprint(detail)
        if copied != selected or fingerprint(packed)[0] != pin:
            raise ValueError("Seed detail changed")
        if any(
            release_transport.sha(state / name)
            != release_transport.sha(incoming / name)
            for name in ("warehouse.duckdb", "operations.json")
        ):
            raise ValueError("Seed state changed during copy")
        if qualified_gate(root, site, report) != (history, protected, candidate):
            raise ValueError("Local qualification changed during seed")
        proof = qualify(
            incoming, root / site, detail, previous=source, output=work / "compact"
        )
        from pipeline.v2.weekly_projection import validate_delivery

        validate_delivery(
            proof["delivery"], json.loads((incoming / "checkpoint.json").read_bytes())
        )
        result["offline_qualification"] = proof["delivery"]
        bundle = work / "bundle"
        record = durable_bundle.export_bundle(incoming, detail, detail_pin, bundle)
        target = work / "result"
        target.mkdir()
        transport = release_transport.pack(
            bundle, record["bundle_id"], target / "recovery.zip"
        )
        result.update(transport=transport)
        (target / "seed.json").write_text(json.dumps(result, indent=2) + "\n")
        durable_bundle.vacant(output, root / "local-data", root / "frontend")
        target.rename(output)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path(".review/weekly-seed"))
    p.add_argument("--apply", action="store_true")
    p.add_argument("--offline-confirmed", action="store_true")
    a = p.parse_args()
    if a.apply and not a.offline_confirmed:
        p.error("Stop all writers first")
    print(json.dumps(prepare(Path.cwd(), a.output, a.apply), indent=2))


if __name__ == "__main__":
    main()
