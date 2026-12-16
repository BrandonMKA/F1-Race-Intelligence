"""Lossless column encoding of normalized telemetry; local-only publication."""

import argparse
import gzip
import json
import re

KEYS = ("t", "speed", "throttle", "brake", "n_gear", "rpm")


def pack(record):
    rows = record["samples"]
    if not rows or any(set(row) != set(KEYS) for row in rows):
        raise ValueError("Unexpected sample fields")
    value = {k: v for k, v in record.items() if k != "samples"}
    value["encoding"] = "columns-v1"
    value["columns"] = {key: [row[key] for row in rows] for key in KEYS}
    return gzip.compress(
        json.dumps(value, separators=(",", ":"), allow_nan=False).encode(), mtime=0
    )


def unpack(payload):
    value = json.loads(gzip.decompress(payload))
    if value.pop("encoding") != "columns-v1":
        raise ValueError("Unknown encoding")
    columns = value.pop("columns")
    if set(columns) != set(KEYS) or not all(
        isinstance(v, list) for v in columns.values()
    ):
        raise ValueError("Invalid columns")
    count = len(columns["t"])
    if not 0 < count <= 20000 or any(len(v) != count for v in columns.values()):
        raise ValueError("Invalid column lengths")
    value["samples"] = [{k: columns[k][i] for k in KEYS} for i in range(count)]
    return value


def write_packed(record, root, limit):
    from pipeline.v2.full_telemetry import atomic

    event, code, lap = record["event_id"], record["driver_code"], record["lap"]
    if (
        not re.fullmatch(r"\d{4}-\d{2,3}-race", event)
        or not re.fullmatch(r"[A-Z0-9]{3}", code)
        or type(lap) is not int
        or not 1 <= lap <= 300
    ):
        raise ValueError("Invalid trace identity")
    path = root / event / f"{code}-{lap}.pack"
    payload = pack(record)
    if unpack(payload) != record:
        raise ValueError("Round-trip validation failed")
    if path.exists() and path.read_bytes() == payload:
        return path
    atomic(path, payload, root, limit)
    return path


def main():
    from pipeline.v2 import telemetry as t
    from pipeline.v2.full_telemetry import compact, read_archive
    from pipeline.v2.publish import verify

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event")
    p.add_argument("--hz", type=int, default=2)
    p.add_argument("--budget-mb", type=int, default=500)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    if (
        not 1 <= args.hz <= 10
        or args.budget_mb <= 0
        or (args.event and not re.fullmatch(r"\d{4}-\d{2,3}-race", args.event))
    ):
        p.error("Invalid limits or event")
    data = t.ROOT / "frontend/public/data"
    verify(data)
    archive = t.ROOT / "local-data/full-telemetry"
    target = t.ROOT / "frontend/telemetry-packed"
    count = old_bytes = new_bytes = skipped = 0
    summaries = {}
    for path in sorted(archive.glob("*/*.json.gz")):
        event_id = path.parent.name
        if args.event and event_id != args.event:
            continue
        match = re.fullmatch(r"([A-Z0-9]{3})-(\d+)\.json\.gz", path.name)
        if not match or not re.fullmatch(r"\d{4}-\d{2,3}-race", event_id):
            skipped += 1
            continue
        try:
            if event_id not in summaries:
                summaries[event_id] = json.loads(
                    (data / "races" / event_id / "summary.json").read_text()
                )
            summary = summaries[event_id]
            code, lap = match[1], int(match[2])
            result = next(r for r in summary["results"] if r["driver_code"] == code)
            with gzip.open(path, "rt") as stream:
                session = json.load(stream)["session_key"]
            record = read_archive(path, summary["event"], result, lap, session)
            if record is None:
                raise ValueError("Stale or invalid archive")
            reduced = dict(
                record,
                samples=compact(record["samples"], args.hz),
                display_bin_hz=args.hz,
            )
            payload = pack(reduced)
            if unpack(payload) != reduced:
                raise ValueError("Round-trip validation failed")
            if args.apply:
                write_packed(reduced, target, args.budget_mb * 1000000)
            count += 1
            old_bytes += len(json.dumps(reduced, separators=(",", ":")).encode())
            new_bytes += len(payload)
        except (
            OSError,
            ValueError,
            KeyError,
            StopIteration,
            TypeError,
            EOFError,
        ) as exc:
            skipped += 1
            print(f"Skipped {path}: {exc}")
    print(
        f"Processed telemetry traces; skipped {skipped}; "
        f"equivalent JSON {old_bytes:,} bytes; "
        f"packed {new_bytes:,} bytes. "
        "Originals unchanged."
    )
    if skipped or not count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
