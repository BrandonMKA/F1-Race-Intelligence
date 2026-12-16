"""Walk-forward race-start models. Reads staged summaries only."""

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "frontend" / "public"
FEATURES = ["Grid", "Driver form", "Recent form", "Team form", "Prior results"]
TARGETS = ["Finish", "Win", "Podium", "Points", "DNF"]


def retirement(status):
    text = (status or "").strip().lower()
    if re.fullmatch(r"finished|lapped|\+\d+ laps?", text):
        return 0
    if text in {
        "dnf",
        "retired",
        "not finished",
        "did not finish",
        "accident",
        "collision",
        "collision damage",
        "engine",
        "gearbox",
        "transmission",
        "hydraulics",
        "electrical",
        "suspension",
        "brakes",
        "puncture",
        "overheating",
        "power unit",
        "mechanical",
        "damage",
        "wheel",
        "fuel pressure",
    }:
        return 1
    return np.nan


def form(history):
    # Two neutral pseudo-entries keep cold starts finite.
    return (sum(history) + 1) / (len(history) + 2)


def fit(x, y, target):
    """Ridge finish fraction and independent penalized logistic classifiers."""
    mean = x.mean(axis=0)
    scale = np.maximum(x.std(axis=0), 0.01)
    train = np.column_stack([np.ones(len(x)), (x - mean) / scale])
    test = np.column_stack([np.ones(len(target)), (target - mean) / scale])
    penalty = np.diag([0.001] + [5.0] * len(FEATURES))
    beta = np.linalg.solve(train.T @ train + penalty, train.T @ y[:, 0])
    output = [np.clip(test @ beta, 0, 1)]
    effects = [beta[1:]]

    def sigmoid(z):
        return 1 / (1 + np.exp(-np.clip(z, -30, 30)))

    for column in y[:, 1:].T:
        mask = np.isfinite(column)
        inputs = train[mask]
        w = np.zeros(train.shape[1])
        for _ in range(20):
            p = sigmoid(inputs @ w)
            h = inputs.T @ (inputs * (p * (1 - p))[:, None]) + penalty
            step = np.linalg.solve(h, inputs.T @ (p - column[mask]) + penalty @ w)
            w -= step
            if np.linalg.norm(step) < 1e-7:
                break
        output.append(sigmoid(test @ w))
        effects.append(w[1:])
    return np.column_stack(output), np.array(effects).round(4).tolist()


def evaluate(races, warmup=20):
    histories = defaultdict(list)
    features, labels, reports = [], [], {}
    prior = []
    seen = set()
    for index, race in enumerate(races):
        event = race["event"]
        year, key = event["season"], event["event_id"]
        rows = sorted(race["results"], key=lambda r: r["driver_code"])
        n = len(rows)
        if n < 2 or len({r["driver_code"] for r in rows}) != n or key in seen:
            raise ValueError("Invalid classification")
        seen.add(key)
        current = []
        for row in rows:
            driver = histories[year, "driver", row["driver_code"]]
            team = histories[year, "team", row["constructor_name"]]
            grid = row["grid_position"]
            current.append(
                [
                    (grid - 1) / (n - 1) if grid and 1 <= grid <= n else 0.5,
                    form(driver),
                    form(driver[-4:]),
                    form(team),
                    len(driver),
                ]
            )
        if index >= warmup and features:
            y = np.asarray(labels, dtype=float)
            scores, weights = fit(np.array(features), y, np.array(current))
            baseline = np.nansum(y, axis=0) / np.maximum(1, np.isfinite(y).sum(axis=0))
            reports[key] = {
                "digest": event["digest"],
                "history": index,
                "training": len(y),
                "dnf_training": int(np.isfinite(y[:, -1]).sum()),
                "weights": weights,
                "scores": {
                    r["driver_code"]: s
                    for r, s in zip(rows, scores.round(5).tolist(), strict=True)
                },
                "evaluation": prior.copy(),
            }
        # Only after scoring the whole grid may this race enter the training set.
        scored = []
        for i, row in enumerate(rows):
            finish = row["finish_position"]
            if not finish or not 1 <= finish <= n or row["points"] is None:
                continue
            value = (finish - 1) / (n - 1)
            histories[year, "driver", row["driver_code"]].append(value)
            histories[year, "team", row["constructor_name"]].append(value)
            features.append(current[i])
            labels.append(
                [
                    value,
                    finish == 1,
                    finish <= 3,
                    row["points"] > 0,
                    retirement(row.get("status")),
                ]
            )
            if key in reports:
                scored.append((scores[i], labels[-1], current[i][0]))
        if scored:
            predictions = np.array([s[0] for s in scored])
            actual = np.array([s[1] for s in scored])
            naive = np.tile(baseline, (len(scored), 1))
            naive[:, 0] = [s[2] for s in scored]
            errors = []
            for prediction in (predictions, naive):
                diff = np.abs(prediction - actual)
                diff[:, 1:] **= 2
                errors.append(np.nansum(diff, axis=0))
            bins = np.zeros((len(TARGETS) - 1, 10, 3))
            for p, a in zip(predictions, actual, strict=True):
                for j in range(len(TARGETS) - 1):
                    if not np.isfinite(a[j + 1]):
                        continue
                    prob = p[j + 1]
                    bins[j, min(9, int(prob * 10))] += [1, prob, a[j + 1]]
            prior.append((key, len(scored), np.array(errors), bins))
    # Store cumulative diagnostics once per forecast, excluding its outcome.
    for report in reports.values():
        history = report.pop("evaluation")
        if history:
            report["test"] = {
                "count": sum(r[1] for r in history),
                "errors": np.sum([r[2] for r in history], axis=0).round(6).tolist(),
                "bins": np.sum([r[3] for r in history], axis=0).round(5).tolist(),
                "recent": [
                    [r[0], *(r[2][:, 0] / r[1]).round(5).tolist()] for r in history[-8:]
                ],
            }
    return reports


def build(root=ROOT):
    data = root / "data"
    manifest = json.loads((data / "manifest.json").read_text())

    def read(name):
        raw = (data / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"Checksum mismatch for {name}")
        return json.loads(raw)

    events = sorted(read("events.json"), key=lambda e: (e["season"], e["round_number"]))
    races = []
    seen = set()
    for event in events:
        key = event["event_id"]
        order = event["season"], event["round_number"]
        if order in seen or not re.fullmatch(r"\d{4}-\d{2,3}-race", key):
            raise ValueError("Invalid race order or ID")
        seen.add(order)
        race = read(f"races/{key}/summary.json")
        if race["event"] != event or len(race["results"]) != event["result_count"]:
            raise ValueError("Summary mismatch")
        races.append(race)
    reports = evaluate(races)
    export = {
        "version": 1,
        "snapshot": manifest["snapshot_id"],
        "features": FEATURES,
        "targets": TARGETS,
        "reports": reports,
    }
    target = root / "research-model.json"
    target.write_text(json.dumps(export, separators=(",", ":"), allow_nan=False))
    print(len(reports), "forecasts", target.stat().st_size, "bytes")
    if reports and (last := list(reports.values())[-1].get("test")):
        counts = [last["count"]] + [sum(b[0] for b in bins) for bins in last["bins"]]
        print(counts, np.array(last["errors"]) / np.maximum(1, counts))


if __name__ == "__main__":
    build()
