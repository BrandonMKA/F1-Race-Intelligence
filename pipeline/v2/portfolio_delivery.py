"""Isolated portfolio build with exact, separately approved data projections."""

import argparse
import gzip
import hashlib
import io
import json
import math
import re
import tempfile
from pathlib import Path

KEY = re.compile(r"[0-9a-f]{64}")
EVENT = re.compile(r"\d{4}-\d{2,3}-race")
DRIVER = re.compile(r"[A-Z0-9]{2,5}")
OUTPUT = re.compile(r"portfolio-[a-zA-Z0-9_-]+")
LIMIT = 12_000_000
STATIC = {
    "index.html": (
        "frontend/portfolio/index.html",
        "3094fe620ad84ba70a0a3665fdf9cc6bfd1539e5ada62c55ada031699459dd4b",
    ),
    "portfolio.css": (
        "frontend/portfolio/portfolio.css",
        "19db157a288f97c9338dd7e7894225789a9da7a9ed1a6a3db4e3d705e48075a0",
    ),
    "portfolio.mjs": (
        "frontend/portfolio/portfolio.mjs",
        "7263d33be9efe30ceb113f86354b5edd6334701d29c406b300b64c1f02111276",
    ),
    "strategy.mjs": (
        "frontend/src/utils/strategy.mjs",
        "cd162baf3fb6973ad2338c675fc6c80bd6766970464bf466babb61b4e52588d7",
    ),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(value):
    return (
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def safe(path):
    path = Path(path).absolute()
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Unsafe link")
    require(".." not in path.parts, "Unsafe parent path")
    return path


def read(path):
    path = safe(path)
    require(path.is_file() and path.stat().st_size <= LIMIT, "Invalid input file")
    return path.read_bytes()


def nonblank(value, limit=500):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit


def number(value, *, maximum, integer=False, nullable=False):
    if value is None and nullable:
        return None
    require(
        type(value) in (int, float)
        and (not integer or type(value) is int)
        and math.isfinite(value)
        and 0 <= value <= maximum,
        "Invalid numeric measurement",
    )
    return value


def code(value):
    require(isinstance(value, str) and DRIVER.fullmatch(value), "Invalid driver")
    return value


def index(site):
    rows = json.loads(read(site / "data/events.json"))
    require(isinstance(rows, list) and 0 < len(rows) <= 1000, "Invalid index")
    result = {}
    for row in rows:
        key = row["event_id"]
        require(
            isinstance(key, str) and EVENT.fullmatch(key) and key not in result,
            "Invalid event identity",
        )
        require(nonblank(row["event_name"], 150), "Invalid event name")
        require(nonblank(row["source"], 100), "Missing source")
        result[key] = row
    return result


def lap_input(site, folder, key):
    """Read raw lap JSON or verify the compact gzip partition."""
    plain = safe(folder / "laps.json")
    packed = safe(folder / "laps.bin")
    if plain.is_file():
        require(not packed.exists(), "Ambiguous lap partition: " + key)
        return read(plain)

    manifest = json.loads(read(site / "data/manifest.json"))
    require(
        manifest.get("delivery", {}).get("laps") == "gzip-v1",
        "Missing or unsupported compact lap encoding: " + key,
    )
    meta = manifest["files"][f"races/{key}/laps.json"]
    size = meta["bytes"]
    require(type(size) is int and 0 <= size <= LIMIT, "Invalid decoded lap size")

    with gzip.GzipFile(fileobj=io.BytesIO(read(packed))) as stream:
        raw = stream.read(size + 1)

    require(
        len(raw) == size and digest(raw) == meta["sha256"],
        "Compact lap checksum mismatch: " + key,
    )
    return raw


def subset(site, event, feature):
    """Project only narrow fields, not entire source records or analytics."""
    key = event["event_id"]
    folder = site / "data/races" / key
    require(feature in ("results", "pace"), "Unsupported feature")
    raw = (
        read(folder / "summary.json")
        if feature == "results"
        else lap_input(site, folder, key)
    )
    data = json.loads(raw)
    label = key[:4] + " · " + event["event_name"]
    if feature == "results":
        other = data["event"]
        for field in ("event_id", "source", "digest"):
            require(other[field] == event[field], "Summary identity mismatch")
        rows = data["results"]
        require(isinstance(rows, list) and 0 < len(rows) <= 100, "Invalid results")
        out = [
            {
                "driver_code": code(r["driver_code"]),
                "finish_position": number(
                    r["finish_position"], maximum=100, integer=True, nullable=True
                ),
                "points": number(r["points"], maximum=1000, nullable=True),
            }
            for r in rows
        ]
        require(len({r["driver_code"] for r in out}) == len(out), "Duplicate driver")
        out.sort(key=lambda r: (r["finish_position"] or 1000, r["driver_code"]))
    else:
        require(isinstance(data, list) and 0 < len(data) <= 30_000, "Invalid laps")
        out = []
        seen = set()
        season, round_number, _ = key.split("-")
        for r in data:
            require(
                r["season"] == int(season)
                and r["round_number"] == int(round_number)
                and r["session_name"] == "Race",
                "Lap identity mismatch",
            )
            driver = code(r["driver_code"])
            lap = number(r["lap_number"], maximum=300, integer=True)
            require(lap > 0 and (driver, lap) not in seen, "Duplicate/invalid lap")
            seen.add((driver, lap))
            out.append(
                {
                    "driver_code": driver,
                    "lap_number": lap,
                    "lap_time_ms": number(
                        r["lap_time_ms"], maximum=3_600_000, nullable=True
                    ),
                }
            )
        out.sort(key=lambda r: (r["driver_code"], r["lap_number"]))
    projected = {"event_id": key, "label": label, "feature": feature, "rows": out}
    evidence = {
        "event_id": key,
        "feature": feature,
        "source_label": event["source"],
        "input_sha256": digest(encoded(event) + raw),
        "projection_sha256": digest(encoded(projected)),
        "rows": len(out),
    }
    return evidence, projected


def plan(site):
    site = safe(site)
    rows = []
    for event in index(site).values():
        for feature in ("results", "pace"):
            evidence, _ = subset(site, event, feature)
            rows.append(evidence)
    return {
        "scope": "website-distribution",
        "features": rows,
        "publication_authorized": False,
        "recovery_distribution_authorized": False,
    }


def approved(site, record, pin):
    require(not record.is_relative_to(site), "Rights record must stay outside site")
    raw = read(record)
    require(KEY.fullmatch(pin or "") and digest(raw) == pin, "Rights pin mismatch")
    rights = json.loads(raw)
    require(
        rights.get("schema") == 1
        and rights.get("scope") == "website-distribution"
        and nonblank(rights.get("reviewed_by"))
        and nonblank(rights.get("reviewed_date"))
        and rights.get("recovery_distribution_authorized") is False,
        "Invalid scoped owner review",
    )
    rows = rights.get("features")
    require(isinstance(rows, list) and 0 < len(rows) <= 2000, "Missing feature review")
    events = index(site)
    selected = {}
    for row in rows:
        key, feature = row["event_id"], row["feature"]
        require(
            key in events
            and feature in ("results", "pace")
            and (key, feature) not in selected
            and row.get("approved") is True,
            "Invalid feature approval",
        )
        for field in (
            "license",
            "terms_url",
            "evidence_reference",
            "public_attribution",
            "conditions_reviewed",
        ):
            require(nonblank(row.get(field)), "Incomplete feature rights evidence")
        require(
            row.get("career_portfolio_scope_confirmed") is True
            and row.get("static_redistribution_confirmed") is True,
            "Public delivery scope not confirmed",
        )
        evidence, projected = subset(site, events[key], feature)
        for field in ("input_sha256", "projection_sha256", "source_label"):
            require(row.get(field) == evidence[field], "Feature bytes/source changed")
        selected[key, feature] = (projected, row)
    result = []
    for key in sorted({key for key, _ in selected}):
        require((key, "results") in selected, "Lap pace requires approved results")
        results, rights_row = selected[key, "results"]
        credits = [rights_row["public_attribution"] + " · " + rights_row["license"]]
        pace = []
        if (key, "pace") in selected:
            projection, rights_row = selected[key, "pace"]
            pace = projection["rows"]
            require(
                {r["driver_code"] for r in pace}
                <= {r["driver_code"] for r in results["rows"]},
                "Lap driver absent from results",
            )
            credits.append(
                rights_row["public_attribution"] + " · " + rights_row["license"]
            )
        result.append(
            {
                "event_id": key,
                "label": results["label"],
                "results": results["rows"],
                "pace": pace,
                "credits": sorted(set(credits)),
            }
        )
    return result


def files(root, site=None, record=None, pin=None):
    require(bool(site) == bool(record) == bool(pin), "Supply all scoped rights inputs")
    payload = {}
    for name, (source, expected) in STATIC.items():
        data = read(root / source)
        require(digest(data) == expected, "Reviewed static source changed: " + source)
        payload[name] = data
    events = approved(safe(site), safe(record), pin) if site else []
    payload["research.json"] = encoded({"events": events})
    manifest = {
        "schema": 1,
        "profile": "isolated-portfolio",
        "public_release_authorized": False,
        "recovery_distribution_authorized": False,
        "files": {name: digest(raw) for name, raw in sorted(payload.items())},
    }
    payload["manifest.json"] = encoded(manifest)
    require(sum(map(len, payload.values())) <= LIMIT, "Portfolio budget exceeded")
    return payload


def verify(output, expected):
    output = safe(output)
    require(output.is_dir(), "Missing build")
    paths = list(output.iterdir())
    require(
        {p.name for p in paths} == set(expected)
        and all(p.is_file() and not p.is_symlink() for p in paths),
        "Unexpected/missing build files",
    )
    for name, raw in expected.items():
        require(read(output / name) == raw, "Changed build: " + name)
    return digest(encoded({name: digest(raw) for name, raw in expected.items()}))


def target(root, output):
    output = safe(output)
    require(
        output.parent == safe(root / ".review") and OUTPUT.fullmatch(output.name),
        "Output must be .review/portfolio-NAME",
    )
    return output


def build(root, output, *, site=None, record=None, pin=None, apply=False, audit=False):
    root = safe(root)
    output = target(root, output)
    expected = files(root, site, record, pin)
    report = {
        "profile": "isolated-portfolio",
        "events": len(json.loads(expected["research.json"])["events"]),
        "bytes": sum(map(len, expected.values())),
        "candidate_sha256": digest(
            encoded({name: digest(raw) for name, raw in expected.items()})
        ),
        "publication_authorized": False,
        "recovery_distribution_authorized": False,
        "output": str(output),
        "status": "preview",
    }
    if audit:
        require(
            verify(output, expected) == report["candidate_sha256"], "Audit mismatch"
        )
        report["status"] = "verified"
    elif apply:
        require(not output.exists(), "Output already exists")
        require(output.parent.is_dir(), "Missing review directory")
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            work = Path(temp).resolve() / "site"
            work.mkdir()
            for name, raw in expected.items():
                (work / name).write_bytes(raw)
            verify(work, expected)
            require(not output.exists(), "Output appeared")
            work.rename(output)
        report["status"] = "staged-private"
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "build", "audit"))
    p.add_argument("--site", type=Path)
    p.add_argument("--rights", type=Path)
    p.add_argument("--rights-sha256")
    p.add_argument("--output", type=Path, default=Path(".review/portfolio-preview"))
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    if a.action == "plan":
        require(a.site is not None and not a.apply, "Plan is read-only; supply site")
        result = plan(a.site)
    else:
        require(not (a.action == "audit" and a.apply), "Audit is read-only")
        result = build(
            Path.cwd(),
            a.output,
            site=a.site,
            record=a.rights,
            pin=a.rights_sha256,
            apply=a.apply,
            audit=a.action == "audit",
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
