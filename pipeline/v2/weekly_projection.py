"""Private weekly projection bindings and reviewed replay policy."""

import re

from pipeline.v2.capabilities import public_events

OMISSION = "2026-06-race"
OMISSION_DIGEST = "2756ea1542d4298924273cb9224c1433901d8d1a8d883ca3452a268345c60f86"
HEX = re.compile(r"[0-9a-f]{64}")


def reviewed_omissions(events):
    active = set(public_events(events))
    for event in events:
        if event["event_id"] == OMISSION and OMISSION in active:
            if event.get("digest") != OMISSION_DIGEST:
                raise ValueError("Reviewed Monaco identity changed")
            return [OMISSION]
    return []


def validate_delivery(plan, checkpoint):
    if plan.get("seasons") != checkpoint["candidate_seasons"]:
        raise ValueError("Delivery and checkpoint disagree on seasons")
    gaps = plan["missing_features"]
    if "full_snapshot" not in plan:
        if gaps or plan["snapshot_id"] != checkpoint["snapshot"]:
            raise ValueError("Unapproved legacy delivery")
        return
    if (
        plan["full_snapshot"] != checkpoint["snapshot"]
        or not HEX.fullmatch(plan["snapshot_id"])
        or plan.get("private_review_only") is not True
        or plan.get("publication_authorized") is not False
        or plan.get("profile") != "public"
        or plan.get("compact") is not True
        or gaps not in ([], [OMISSION])
        or plan.get("omitted_replay", []) != gaps
    ):
        raise ValueError("Unapproved projected delivery")
    expected = {
        event
        for event, counts in checkpoint["analytics"].items()
        if int(event[:4]) in plan["seasons"] and counts["results"]
    }
    if set(plan["events"]) != expected:
        raise ValueError("Projected delivery event inventory differs")
    for event, counts in plan["events"].items():
        if not counts["telemetry_laps"] or (event in gaps) != (
            counts["coordinate_partitions"] == 0
        ):
            raise ValueError("Unexpected missing feature")
