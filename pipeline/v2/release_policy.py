"""Narrow production replay policy and next-window checks."""

MONACO = "2026-06-race"
MONACO_DIGEST = "2756ea1542d4298924273cb9224c1433901d8d1a8d883ca3452a268345c60f86"


def production_omissions(omissions, events=None):
    """No exception for lap telemetry, analytics, another event or changed identity."""
    values = list(omissions)
    if values not in ([], [MONACO]):
        raise ValueError("Production replay omission forbidden")
    if values and events is not None:
        matches = [e for e in events if e["event_id"] == MONACO]
        if (
            len(matches) != 1
            or matches[0].get("digest") != MONACO_DIGEST
            or matches[0].get("season") != 2026
            or matches[0].get("round_number") != 6
            or matches[0].get("session_name") != "Race"
            or not matches[0].get("result_count")
        ):
            raise ValueError("Production Monaco identity differs from reviewed race")
    return values


def rotation(before, after, omitted):
    """Authorize exclusion from a new bundle, never deletion from the old one."""
    from pipeline.v2.capabilities import (
        check_history,
        coverage_counts,
        historical_events,
        window,
    )

    check_history(coverage_counts(before), coverage_counts(after))
    old, new = window(before), window(after)
    if max(new) < max(old) or max(new) > max(old) + 1:
        raise ValueError("Unexpected annual window transition")
    historic = set(historical_events(after))
    if not set(omitted) <= historic:
        raise ValueError("Rotation omits protected or unknown race")
    return {
        "previous_seasons": old,
        "seasons": new,
        "rotated": old != new,
        "excluded_detail": sorted(omitted),
        "source_deletion_authorized": False,
    }
