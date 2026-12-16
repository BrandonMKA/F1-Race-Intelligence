"""Verify a staged compact candidate against a pinned stage report."""

import argparse
import gzip
import hashlib
import json
import re
import zlib
from pathlib import Path

from pipeline.v2.capabilities import delivery_bytes, public_events, window
from pipeline.v2.release_audit import PRIVATE, allowed, digest

HEX = re.compile(r"[0-9a-f]{64}")
DETAIL = re.compile(
    r"telemetry-packed/(\d{4}-\d{2,3}-race)/"
    r"(?:([A-Z0-9]{3})-([1-9]\d{0,2})\.pack|"
    r"circuit-(\d+)-([A-Z0-9]{3})\.pack|"
    r"circuit-manifest\.pack|([A-Z0-9]{3})-availability\.json)"
)
LIMIT = 500_000_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def report_id(report):
    return sha(
        json.dumps(
            {k: v for k, v in report.items() if k != "candidate_id"}, sort_keys=True
        ).encode()
    )


def load_report(path):
    text = path.read_text(encoding="utf-8").strip()
    suffix = "Private review only. No publication authorization."
    if text.endswith(suffix):
        text = text[: -len(suffix)].rstrip()
    return json.loads(text)


def audit(root, report, expected, *, production=False, allow_replay_omissions=()):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "Invalid build directory")
    require(isinstance(report, dict), "Invalid stage report")
    require(isinstance(expected, str) and HEX.fullmatch(expected), "Invalid pinned ID")
    require(
        report.get("candidate_id") == expected == report_id(report),
        "Stage report fingerprint mismatch",
    )
    omissions = set(allow_replay_omissions)
    if production:
        from pipeline.v2.release_policy import production_omissions

        production_omissions(allow_replay_omissions)
    require(
        report.get("omitted_replay", []) == sorted(omissions)
        and report["missing_features"] == sorted(omissions),
        "Unapproved replay omissions",
    )
    require(
        report.get("profile") == "public"
        and report.get("compact") is True
        and report.get("private_review_only") is (not production)
        and report.get("publication_authorized") is False,
        "Not a complete public-profile review",
    )
    require(
        isinstance(report.get("previous_snapshot"), str)
        and HEX.fullmatch(report["previous_snapshot"]),
        "Missing baseline identity",
    )
    paths = {}
    total = 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        name = relative.as_posix()
        require(not path.is_symlink(), "Symbolic link: " + name)
        if path.is_dir():
            private = PRIVATE.intersection(relative.parts)
            require(
                not private
                or (
                    private == {"telemetry-packed"}
                    and relative.parts[0] == "telemetry-packed"
                ),
                "Private directory: " + name,
            )
            continue
        require(path.is_file(), "Nonregular entry: " + name)
        paths[name] = path
        total += path.stat().st_size
        require(total < LIMIT, "Hard storage budget exceeded")
    require(total == report["bytes"], "Candidate size mismatch")
    hashes = {name: digest(path) for name, path in paths.items()}
    generated = report["files"]
    require(
        isinstance(generated, dict) and "data/manifest.json" not in generated,
        "Invalid generated inventory",
    )
    for name, meta in generated.items():
        require(
            name in paths
            and hashes[name] == meta["sha256"]
            and paths[name].stat().st_size == meta["bytes"],
            "Generated file mismatch: " + name,
        )
    manifest_name = "data/manifest.json"
    raw = paths[manifest_name].read_bytes()
    manifest = json.loads(raw)
    if production:
        require(
            manifest.get("public_release_authorized") is True,
            "Production snapshot authorization missing",
        )
        require("research-model.json" in paths, "Missing production model")
    delivery = manifest.pop("delivery")
    declared = manifest["files"]
    snapshot = manifest["snapshot_id"]
    require(
        manifest["schema_version"] == 1
        and snapshot == report["snapshot_id"]
        and snapshot
        == sha(
            json.dumps(
                declared,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode()
        ),
        "Snapshot identity mismatch",
    )
    events = json.loads(paths["data/events.json"].read_bytes())
    if production:
        production_omissions(allow_replay_omissions, events)
    seasons = window(events)
    eligible = public_events(events)
    ids = [event["event_id"] for event in events]
    require(
        len(ids) == len(set(ids)) == manifest["race_count"], "Race inventory mismatch"
    )
    require(
        seasons == report["seasons"] and set(eligible) == set(report["events"]),
        "Rolling window mismatch",
    )
    require(omissions <= set(eligible), "Replay omission outside eligible window")
    tracks = [key for key in eligible if key not in omissions]
    expected_delivery = delivery_bytes(
        snapshot, "public", seasons, tracks, eligible, True
    )
    require(
        delivery == json.loads(b"{" + expected_delivery[1:] + b"}")["delivery"],
        "Delivery index or policy mismatch",
    )
    trimmed = raw.rstrip()
    require(trimmed.endswith(expected_delivery + b"}"), "Unexpected manifest encoding")
    original = trimmed[: -len(expected_delivery) - 1] + b"}" + raw[len(trimmed) :]
    base_hashes = {name: h for name, h in hashes.items() if name not in generated}
    base_hashes[manifest_name] = sha(original)
    require(
        report["base_sha256"] == sha(json.dumps(base_hashes, sort_keys=True).encode()),
        "Base tree fingerprint mismatch",
    )
    expected_partitions = {"events.json"} | {
        f"races/{key}/{part}.json" for key in ids for part in ("summary", "laps")
    }
    require(
        set(declared) == expected_partitions, "Historical partition inventory mismatch"
    )
    expected_generated = {"track-index.json", "telemetry-index.json"}
    for index in expected_generated:
        require(
            json.loads(paths[index].read_bytes())
            == (tracks if index == "track-index.json" else eligible),
            "Index mismatch: " + index,
        )
    decoded_total = 0
    for name, meta in declared.items():
        served = "data/" + name
        size = meta["bytes"]
        require(type(size) is int and 0 <= size < LIMIT, "Invalid partition size")
        decoded_total += size
        require(decoded_total < LIMIT, "Decoded snapshot exceeds budget")
        if name.endswith("/laps.json"):
            served = served.removesuffix(".json") + ".bin"
            expected_generated.add(served)
            checksum = hashlib.sha256()
            length = 0
            with gzip.open(paths[served], "rb") as stream:
                while chunk := stream.read(min(1024 * 1024, size - length + 1)):
                    length += len(chunk)
                    require(length <= size, "Decoded lap size mismatch: " + name)
                    checksum.update(chunk)
            require(
                length == size and checksum.hexdigest() == meta["sha256"],
                "Decoded lap checksum mismatch: " + name,
            )
        else:
            require(
                paths[served].stat().st_size == size
                and hashes[served] == meta["sha256"],
                "Historical checksum mismatch: " + name,
            )
    counts = {key: [0, 0] for key in eligible}
    laps = {}
    availability = {}
    manifests = set()
    for name in generated:
        if name in expected_generated:
            continue
        match = DETAIL.fullmatch(name)
        require(
            match is not None and match[1] in counts, "Unexpected detail path: " + name
        )
        event, code, lap, coordinate, _, avail = match.groups()
        if code:
            counts[event][0] += 1
            laps.setdefault((event, code), []).append(int(lap))
        elif coordinate is not None:
            counts[event][1] += 1
        elif avail:
            value = json.loads(paths[name].read_bytes())
            require(
                value["event_id"] == event and value["driver_code"] == avail,
                "Availability identity mismatch",
            )
            availability[event, avail] = value["eligible"]
        else:
            manifests.add(event)
        expected_generated.add(name)
    require(
        set(availability) == set(laps)
        and all(availability[k] == sorted(v) for k, v in laps.items()),
        "Availability inventory mismatch",
    )
    require(manifests == set(tracks), "Circuit manifest inventory mismatch")
    for event, (traces, coordinates) in counts.items():
        require(
            traces > 0
            and (coordinates == 0 if event in omissions else coordinates > 0)
            and report["events"][event]
            == {"telemetry_laps": traces, "coordinate_partitions": coordinates},
            "Detailed coverage mismatch: " + event,
        )
    require(set(generated) == expected_generated, "Generated inventory mismatch")
    base_data = {"data/manifest.json"} | {
        "data/" + p for p in declared if not p.endswith("/laps.json")
    }
    require(
        all(
            allowed(name) and (not name.startswith("data/") or name in base_data)
            for name in base_hashes
        ),
        "Unexpected base file",
    )
    require(
        "index.html" in paths and paths["index.html"].stat().st_size > 0,
        "Missing entrypoint",
    )
    refs = re.findall(
        r"(?:src|href)=[\"']([^\"']+)[\"']", paths["index.html"].read_text()
    )
    require(
        refs and all(ref.startswith("./") and ref[2:] in paths for ref in refs),
        "Invalid entrypoint assets",
    )
    model = paths.get("research-model.json")
    require(
        model is None or json.loads(model.read_bytes())["snapshot"] == snapshot,
        "Research model snapshot mismatch",
    )
    final_paths = set()
    for path in root.rglob("*"):
        require(not path.is_symlink(), "Link appeared during audit")
        if path.is_dir():
            continue
        require(path.is_file(), "Nonregular entry appeared during audit")
        final_paths.add(path.relative_to(root).as_posix())
    require(
        final_paths == set(paths)
        and all(digest(path) == hashes[name] for name, path in paths.items()),
        "Candidate changed during audit",
    )
    return {
        "compact_integrity": "pass",
        "candidate_id": expected,
        "candidate_sha256": sha(
            json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
        ),
        "build_bytes": total,
        "seasons": seasons,
        "historical_races": len(ids),
        "advanced_races": len(eligible),
        "roster_gaps": report["roster_gaps"],
        "release_ready": False,
        "publication_authorized": False,
        "deployment_enabled": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--delivery-report", required=True, type=Path)
    parser.add_argument("--candidate-id", required=True)
    args = parser.parse_args()
    try:
        result = audit(args.build, load_report(args.delivery_report), args.candidate_id)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        EOFError,
        AttributeError,
        zlib.error,
    ) as exc:
        print(
            json.dumps(
                {
                    "compact_integrity": "blocked",
                    "error": str(exc),
                    "release_ready": False,
                    "publication_authorized": False,
                }
            )
        )
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
