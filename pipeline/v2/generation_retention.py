"""Plan or authorize recovery-object retirement; never expire live source data."""

import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path

from pipeline.v2 import generation_pointer as gp
from pipeline.v2 import recovery_objects as objects


def choose(records, active, action):
    """Protect the active and two distinct predecessors, not ZIP revisions."""
    current = next((row for row in records if row["key"] == active), None)
    if current is None:
        return [], ["Missing active qualified generation"]
    protected = [current]
    seen = {current["snapshot"]}
    if action != "promote" or any(row["time"] > current["time"] for row in records):
        return records, [
            "Rollback or newer retained generation; review before retirement"
        ]
    for row in sorted(records, key=lambda row: row["time"], reverse=True):
        if row["snapshot"] not in seen and len(seen) < 3:
            protected.append(row)
            seen.add(row["snapshot"])
    if len(seen) < 3:
        return records, [
            "Need three distinct weekly analytical snapshots before pruning"
        ]
    protected.extend(row for row in records if row["legacy"] and row not in protected)
    return protected, []


def manifest_state(db):
    manifests = dict(db.execute("SELECT id,data FROM manifests"))
    pins = sorted(row[0] for row in db.execute("SELECT id FROM pins"))
    retired = sorted(db.execute("SELECT generation,asset,approval FROM retired"))
    return manifests, pins, retired


def plan(root):
    root = gp.safe(root)
    pointer = gp.read_pointer(root)
    database = root / "recovery-objects.sqlite"
    if not database.is_file():
        return {
            "blocked": ["No recovery object store"],
            "eligible": [],
            "deletion_performed": False,
        }
    with closing(objects.connect(database, readonly=True)) as db:
        manifests, pins, retired = manifest_state(db)
    past = {key for key, _, _ in retired}
    records = []
    blocked = []
    for key in dict.fromkeys(row["key"] for row in reversed(pointer["history"])):
        if key in past:
            if key == pointer["active"]:
                raise ValueError("Active generation is retired")
            continue
        loaded = gp.load_generation(root / "retained", key)
        folder = gp.safe(root / "retained" / key)
        compact = gp.safe(folder / "object-storage.json").is_file()
        path = gp.safe(root / "assets" / key / "transport.json")
        transport = json.loads(path.read_bytes()) if path.is_file() else None
        if compact and (not transport or transport["asset_sha256"] not in manifests):
            raise ValueError("Missing retained recovery manifest")
        records.append(
            dict(
                key=key,
                snapshot=loaded["checkpoint"]["snapshot"],
                time=loaded["time"].isoformat(),
                seasons=loaded["plan"]["seasons"],
                legacy=not compact,
                transport=transport,
            )
        )
    if pointer["history"]:
        # All existing timestamps are aware; compare absolute instants, not strings.
        from datetime import datetime

        ordered = [
            {**r, "time": datetime.fromisoformat(r["time"]).timestamp()}
            for r in records
        ]
        selected, blocked = choose(
            ordered, pointer["active"], pointer["history"][-1]["action"]
        )
        keep = {r["key"] for r in selected}
    else:
        keep = set()
        blocked = ["No promoted weekly generation"]
    protected = [r for r in records if r["key"] in keep]
    eligible = (
        [r for r in records if r["key"] not in keep and not r["legacy"]]
        if not blocked
        else []
    )
    if any(not r["transport"] for r in protected):
        blocked.append("Protected checkpoint lacks a transport asset")
        eligible = []
    # Manual imports and unassociated/orphan manifests remain pinned by policy.
    candidates = {r["transport"]["asset_sha256"] for r in eligible}
    remaining = {
        r["transport"]["asset_sha256"]
        for r in records
        if r["key"] not in {e["key"] for e in eligible} and r["transport"]
    }
    known = {row["key"] for row in pointer["history"]}
    assets = gp.safe(root / "assets")
    if assets.is_dir():
        for folder in assets.iterdir():
            if folder.name not in known:
                path = gp.safe(folder / "transport.json")
                if path.is_file():
                    remaining.add(json.loads(path.read_bytes())["asset_sha256"])
    remove = sorted(candidates - remaining - set(pins))
    protected_seasons = sorted({year for row in protected for year in row["seasons"]})
    expiry_seasons = sorted(
        {year for row in eligible for year in row["seasons"]} - set(protected_seasons)
    )
    value = dict(
        pointer=pointer,
        protected=protected,
        eligible=eligible,
        protected_seasons=protected_seasons,
        archived_expiry_seasons=expiry_seasons,
        remove_manifests=remove,
        pinned_assets=pins,
        manifest_inventory=hashlib.sha256(
            json.dumps([manifests, pins, retired], sort_keys=True).encode()
        ).hexdigest(),
        blocked=blocked,
        deletion_performed=False,
        publication_authorized=False,
    )
    value["approval_id"] = gp.digest(value)
    return value


def prune(root, approval):
    root = gp.safe(root)
    with objects.store_lock(root), gp.locked(root):
        value = plan(root)
        if (
            value.get("approval_id") != approval
            or value["blocked"]
            or not value["eligible"]
        ):
            raise ValueError("Retirement not approved or no eligible generations")
        # Prove that every protected recovery bundle still independently restores.
        for row in value["protected"]:
            loaded = gp.load_generation(root / "retained", row["key"])
            objects.verify_retained(root, row["key"], loaded["state"])
        database = root / "recovery-objects.sqlite"
        with closing(objects.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            manifests, pins, retired = manifest_state(db)
            inventory = hashlib.sha256(
                json.dumps([manifests, pins, retired], sort_keys=True).encode()
            ).hexdigest()
            if (
                inventory != value["manifest_inventory"]
                or gp.read_pointer(root) != value["pointer"]
            ):
                raise ValueError("Retention inputs changed")
            for row in value["eligible"]:
                db.execute(
                    "INSERT INTO retired VALUES (?,?,?)",
                    (row["key"], row["transport"]["asset_sha256"], approval),
                )
            for key in value["remove_manifests"]:
                db.execute("DELETE FROM manifests WHERE id=?", (key,))
            db.execute("CREATE TEMP TABLE reachable (id TEXT PRIMARY KEY)")
            for key in set(manifests) - set(value["remove_manifests"]):
                manifest = objects.read_manifest(db, key)
                ids = set(manifest["objects"])
                # The checkpoint index may not point outside the archive objects.
                if any(
                    not set(items) <= ids
                    for items in manifest["state_members"].values()
                ):
                    raise ValueError("Invalid retained checkpoint index")
                db.executemany(
                    "INSERT OR IGNORE INTO reachable VALUES (?)",
                    ((item,) for item in ids),
                )
            if db.execute(
                "SELECT 1 FROM reachable LEFT JOIN objects USING(id) "
                "WHERE objects.id IS NULL LIMIT 1"
            ).fetchone():
                raise ValueError("Protected objects missing")
            deleted = db.execute(
                "DELETE FROM objects WHERE id NOT IN (SELECT id FROM reachable)"
            ).rowcount
        # SQLite frees pages for future writes; compacting the file is a separate task.
        return dict(
            approval_id=approval,
            retired=[r["key"] for r in value["eligible"]],
            removed_manifests=value["remove_manifests"],
            removed_objects=deleted,
            storage=objects.status(database),
            deletion_performed=True,
            physical_reclamation_verified=False,
            publication_authorized=False,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "prune"))
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--approval")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--offline-confirmed", action="store_true")
    a = p.parse_args()
    if a.action == "prune" and not (a.approval and a.apply and a.offline_confirmed):
        p.error("Prune requires exact approval, apply and offline confirmation")
    result = plan(a.store) if a.action == "plan" else prune(a.store, a.approval)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
