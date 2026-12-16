"""Run weekly refreshes and build local-only publication candidates."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")


def week_key(now):
    local = now.astimezone(EASTERN).date()
    return (local - timedelta(days=local.weekday())).isoformat()


def should_run(trigger, now, state):
    if trigger == "manual":
        return True
    # The two UTC cron entries cover daylight and standard time. Use the
    # scheduled slot (not actual runner start) to tolerate scheduler delays.
    if trigger not in {
        "0 10 * * 1,2",
        "0 11 * * 1,2",
        "17 10 * * 1,2",
        "17 11 * * 1,2",
    }:
        raise ValueError("Unexpected schedule")
    local = now.astimezone(EASTERN)
    if local.weekday() not in (0, 1):
        raise ValueError("Scheduled run outside Monday/Tuesday; dispatch manually")
    utc_hour = int(trigger.split()[1])
    offset = local.utcoffset()
    if offset is None or utc_hour + offset.total_seconds() / 3600 != 6:
        return False
    return state.get("last_success_week") != week_key(now)


def read_state(path):
    if not path.exists():
        return {}
    state = json.loads(path.read_text())
    if not isinstance(state, dict):
        raise ValueError("Invalid operations state")
    return state


def write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".status-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(state, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def refresh_season(db, season, provider):
    command = [
        sys.executable,
        "-m",
        "pipeline.v2.ingest",
        "--db",
        str(db),
        "refresh",
        "--season",
        str(season),
        "--provider",
        provider,
        "--correction-window",
        "2",
    ]
    return subprocess.run(command, check=False).returncode


def build_snapshot(db, snapshots):
    from pipeline.v2.publish import build

    return build(db, snapshots)


def run(
    root,
    trigger,
    now,
    *,
    seasons=None,
    provider="jolpica",
    refresh=refresh_season,
    publish=build_snapshot,
):
    root = Path(root)
    status = root / "operations.json"
    state = read_state(status)
    if not should_run(trigger, now, state):
        return "skipped"
    if seasons is None:
        seasons = [now.astimezone(EASTERN).year]
    if not seasons or any(not 1950 <= year <= 2200 for year in seasons):
        raise ValueError("Invalid season selection")
    state.update(last_attempt=now.isoformat(), outcome="running")
    write_state(status, state)
    try:
        codes = {
            str(year): refresh(root / "warehouse.duckdb", year, provider)
            for year in sorted(set(seasons))
        }
        state["refresh_codes"] = codes
        if any(codes.values()):
            # Exit 2 from ingestion is degraded coverage, not full success.
            state["outcome"] = "incomplete"
            write_state(status, state)
            return "incomplete"
        report = publish(root / "warehouse.duckdb", root / "snapshots")
        changed = state.get("snapshot_id") != Path(report["path"]).name
        if changed:
            state["last_snapshot_change"] = now.isoformat()
        state.update(
            snapshot_changed=changed,
            outcome="success",
            last_success=now.isoformat(),
            snapshot_id=Path(report["path"]).name,
            snapshot_bytes=report["bytes"],
            races=report["races"],
        )
        if now.astimezone(EASTERN).year in seasons:
            state["last_success_week"] = week_key(now)
        write_state(status, state)
        return "success"
    except Exception:
        state["outcome"] = "failed"
        write_state(status, state)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("local-data"))
    parser.add_argument("--trigger", default="manual")
    parser.add_argument("--season", type=int, action="append")
    parser.add_argument(
        "--provider", choices=("jolpica", "combined"), default="jolpica"
    )
    args = parser.parse_args()
    outcome = run(
        args.root,
        args.trigger,
        datetime.now(EASTERN),
        seasons=args.season,
        provider=args.provider,
    )
    print(outcome)
    if outcome == "incomplete":
        raise SystemExit(1)
    output = os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"outcome={outcome}\n")


if __name__ == "__main__":
    main()
