"""Free historical providers; network I/O is injectable for offline tests."""

import math
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pandas as pd
import requests

JOLPICA = "https://api.jolpi.ca/ergast/f1"
OPENF1 = "https://api.openf1.org/v1"


class ProviderUnavailable(RuntimeError):
    """A provider cannot supply the requested historical data right now."""


def get_json(url, params):
    """Bound requests and retry transient failures; never use paid credentials."""
    for attempt in range(3):
        time.sleep(0.35)
        try:
            response = requests.get(url, params=params, timeout=(5, 30))
        except requests.RequestException as exc:
            if attempt == 2:
                raise ProviderUnavailable(
                    "Network request failed after retries"
                ) from exc
            time.sleep(2**attempt)
            continue
        if response.status_code in (429, 500, 502, 503, 504):
            if attempt == 2:
                raise ProviderUnavailable(f"HTTP {response.status_code} after retries")
            try:
                delay = float(response.headers.get("Retry-After", 2**attempt))
            except ValueError:
                delay = 2**attempt
            time.sleep(min(30, max(1, delay)))
            continue
        if response.status_code != 200:
            raise ProviderUnavailable(f"HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderUnavailable("Provider did not return JSON") from exc
    raise AssertionError("Unreachable retry state")


def integer(value):
    if value is None or value == "":
        return None
    number = Decimal(str(value))
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"Non-integral provider value: {value!r}")
    return int(number)


def lap_milliseconds(value):
    match = re.fullmatch(r"(\d+):([0-5]\d)\.(\d{3})", str(value))
    if not match:
        raise ValueError(f"Invalid Jolpica lap time: {value!r}")
    minutes, seconds, milliseconds = map(int, match.groups())
    result = 60000 * minutes + 1000 * seconds + milliseconds
    if result <= 0:
        raise ValueError("Lap duration must be positive")
    return result


def race_date(race):
    if not race.get("date") or not race.get("time"):
        return None
    value = datetime.fromisoformat(
        f"{race['date']}T{race['time']}".replace("Z", "+00:00")
    )
    return value.astimezone(timezone.utc) if value.tzinfo else None


def jolpica_pages(season, round_number, endpoint, http=get_json):
    """Follow MRData timing-row pagination, not the number of lap containers."""
    if endpoint not in {"results", "laps"}:
        raise ValueError("Unsupported endpoint")
    if not 1950 <= season <= 2200 or not 1 <= round_number <= 100:
        raise ValueError("Invalid race identity")
    url = f"{JOLPICA}/{season}/{round_number}/{endpoint}/"
    offset, total = 0, None
    metadata, records = None, []
    for _ in range(250):
        body = http(url, {"limit": 100, "offset": offset})["MRData"]
        page_total = integer(body["total"])
        if page_total is None or not 0 <= page_total <= 20000:
            raise ValueError("Invalid provider total")
        if total is None:
            total = page_total
        if page_total != total or integer(body["offset"]) != offset:
            raise ProviderUnavailable("Pagination changed during download")
        limit = integer(body["limit"])
        if limit is None or not 1 <= limit <= 100:
            raise ValueError("Invalid provider page limit")
        table = body["RaceTable"]
        if (integer(table["season"]), integer(table["round"])) != (
            season,
            round_number,
        ):
            raise ValueError("Jolpica returned a different race table")
        races = table["Races"]
        if not races and total == 0:
            return None, []
        if len(races) != 1:
            raise ValueError("Expected exactly one race per page")
        race = races[0]
        if (integer(race["season"]), integer(race["round"])) != (season, round_number):
            raise ValueError("Jolpica returned a different race")
        identity = {k: race.get(k) for k in ("raceName", "date", "time", "Circuit")}
        if metadata is None:
            metadata = identity
        elif metadata != identity:
            raise ProviderUnavailable("Race metadata changed during pagination")
        if endpoint == "results":
            batch = race["Results"]
        else:
            batch = [
                {**timing, "lap_number": integer(lap["number"])}
                for lap in race["Laps"]
                for timing in lap["Timings"]
            ]
        if len(batch) > limit or offset + len(batch) > total:
            raise ValueError("Provider returned inconsistent page length")
        records.extend(batch)
        offset += len(batch)
        if offset == total:
            return metadata, records
        if not batch:
            raise ProviderUnavailable("Empty page before all rows were downloaded")
    raise ProviderUnavailable("Pagination exceeded safety limit")


LAP_EXTRA = {
    "stint_number": None,
    "compound": None,
    "tire_life": None,
    "sector_1_ms": None,
    "sector_2_ms": None,
    "sector_3_ms": None,
    "is_personal_best": None,
    "pit_in": None,
    "pit_out": None,
}
LAP_COLUMNS = ["driver_code", "lap_number", "position", "lap_time_ms", *LAP_EXTRA]


def load_jolpica(season, round_number, *, http=get_json):
    """Verified classification + lap timing, or explicit results-only coverage."""
    race, raw_results = jolpica_pages(season, round_number, "results", http)
    if not race or not raw_results:
        raise ProviderUnavailable("Race classification is not available")
    name = race["raceName"]
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Race name is missing")
    metadata = dict(
        season=season,
        round_number=round_number,
        event_name=name.strip(),
        session_name="Race",
        session_date=race_date(race),
        source="jolpica",
        source_detail={"results": "jolpica", "laps": None},
    )
    country = (race.get("Circuit") or {}).get("Location", {}).get("country")
    metadata["source_detail"]["country"] = country
    base = {
        k: metadata[k] for k in ("season", "round_number", "event_name", "session_name")
    }
    drivers, codes, numbers, expected, results = {}, set(), set(), {}, []
    for item in raw_results:
        driver = item["Driver"]
        driver_id, code = driver["driverId"], driver.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9]{3}", code):
            raise ProviderUnavailable(
                "Driver abbreviation unavailable; no guessed identity"
            )
        if driver_id in drivers or code in codes:
            raise ValueError("Duplicate Jolpica driver identity")
        drivers[driver_id] = code
        codes.add(code)
        number = integer(item.get("number"))
        if number is not None:
            if number in numbers:
                raise ValueError("Duplicate race driver number")
            numbers.add(number)
        completed = integer(item["laps"])
        if completed is None or not 0 <= completed <= 200:
            raise ValueError("Invalid completed lap count")
        expected[driver_id] = completed
        first, last = driver.get("givenName"), driver.get("familyName")
        results.append(
            dict(
                **base,
                driver_code=code,
                driver_number=number,
                first_name=first,
                last_name=last,
                full_name=f"{first} {last}" if first and last else None,
                constructor_name=item["Constructor"]["name"],
                grid_position=integer(item.get("grid")),
                finish_position=integer(item.get("position")),
                points=Decimal(str(item["points"])),
                status=item.get("status"),
            )
        )
    laps = []
    try:
        lap_race, raw_laps = jolpica_pages(season, round_number, "laps", http)
        if not raw_laps:
            raise ProviderUnavailable("Lap timing not available")
        if not lap_race or lap_race["raceName"] != race["raceName"]:
            raise ValueError("Results and lap metadata do not match")
        for field in ("date", "time"):
            if (
                lap_race.get(field)
                and race.get(field)
                and lap_race[field] != race[field]
            ):
                raise ValueError("Results and lap session times do not match")
        seen = {driver_id: set() for driver_id in drivers}
        for row in raw_laps:
            driver_id = row["driverId"]
            if driver_id not in drivers:
                raise ValueError("Lap driver missing from classification")
            lap_number = row["lap_number"]
            if not lap_number or lap_number < 1 or lap_number in seen[driver_id]:
                raise ValueError("Duplicate or invalid lap identity")
            seen[driver_id].add(lap_number)
            laps.append(
                dict(
                    **base,
                    driver_code=drivers[driver_id],
                    lap_number=lap_number,
                    position=integer(row.get("position")),
                    lap_time_ms=lap_milliseconds(row["time"]),
                    **LAP_EXTRA,
                )
            )
        if any(
            seen[driver_id] != set(range(1, count + 1))
            for driver_id, count in expected.items()
        ):
            raise ProviderUnavailable("Lap coverage does not match completed laps")
        metadata["source_detail"]["laps"] = "jolpica"
    except ProviderUnavailable as exc:
        # Classification is independent. Never publish a partly fetched timing table.
        laps = []
        metadata["source_detail"]["timing_note"] = str(exc)
        print(f"{season} round {round_number}: results only ({exc})", file=sys.stderr)
    lap_columns = [*base, *LAP_COLUMNS]
    return pd.DataFrame(results), pd.DataFrame(laps, columns=lap_columns), metadata


def openf1_rows(endpoint, params, http=get_json):
    rows = http(f"{OPENF1}/{endpoint}", params)
    if (
        not isinstance(rows, list)
        or len(rows) > 20000
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise ProviderUnavailable("Unexpected OpenF1 response")
    return rows


def normalize_country(value):
    text = str(value or "").strip().casefold()
    return {
        "uk": "united kingdom",
        "usa": "united states",
        "uae": "united arab emirates",
    }.get(text, text)


def match_session(metadata, http=get_json):
    date = metadata["session_date"]
    country = normalize_country(metadata["source_detail"].get("country"))
    if date is None or not country:
        raise ProviderUnavailable("Insufficient metadata to match OpenF1 safely")
    candidates = []
    for row in openf1_rows(
        "sessions", {"year": metadata["season"], "session_name": "Race"}, http
    ):
        if row.get("is_cancelled") or row.get("session_name") != "Race":
            continue
        if integer(row.get("year")) != metadata["season"]:
            continue
        if normalize_country(row.get("country_name")) != country:
            continue
        start = datetime.fromisoformat(row["date_start"].replace("Z", "+00:00"))
        if start.tzinfo and abs((start - date).total_seconds()) <= 7200:
            candidates.append(integer(row["session_key"]))
    if len(candidates) != 1 or not candidates[0]:
        raise ProviderUnavailable("No unique OpenF1 race match by country/start time")
    return candidates[0]


def seconds_ms(value):
    if value is None:
        return None
    number = float(value)
    return round(number * 1000) if math.isfinite(number) and number > 0 else None


def enrich_openf1(results, laps, metadata, *, http=get_json):
    """Add measured sectors, stints and pit-out flags only to reconciled laps."""
    if laps.empty:
        return results, laps, metadata
    key = match_session(metadata, http)
    params = {"session_key": key}
    drivers = openf1_rows("drivers", params, http)
    timing = openf1_rows("laps", params, http)
    stints = openf1_rows("stints", params, http)
    mapping = {}
    for row in drivers:
        if integer(row.get("session_key")) != key:
            raise ValueError("OpenF1 driver session mismatch")
        number, code = integer(row["driver_number"]), row.get("name_acronym")
        if number in mapping:
            raise ValueError("Duplicate OpenF1 driver number")
        mapping[number] = code
    verified = {
        int(row.driver_number): row.driver_code
        for row in results.itertuples()
        if pd.notna(row.driver_number)
        and mapping.get(int(row.driver_number)) == row.driver_code
    }
    known_laps = {}
    for row in timing:
        if integer(row.get("session_key")) != key:
            raise ValueError("OpenF1 lap session mismatch")
        code = verified.get(integer(row["driver_number"]))
        if not code:
            continue
        lap_id = code, integer(row["lap_number"])
        if lap_id in known_laps:
            raise ValueError("Duplicate OpenF1 lap identity")
        known_laps[lap_id] = row
    stint_rows = {}
    for row in stints:
        if integer(row.get("session_key")) != key:
            raise ValueError("OpenF1 stint session mismatch")
        code = verified.get(integer(row["driver_number"]))
        start, end = integer(row.get("lap_start")), integer(row.get("lap_end"))
        if not code or start is None or end is None or not 1 <= start <= end <= 200:
            continue
        for number in range(start, end + 1):
            lap_id = code, number
            if lap_id in stint_rows:
                raise ValueError("Overlapping OpenF1 stints")
            stint_rows[lap_id] = row
    enriched = laps.copy()
    count = 0
    for index, row in laps.iterrows():
        lap_id = row["driver_code"], int(row["lap_number"])
        sample = known_laps.get(lap_id)
        if sample is None:
            continue
        elapsed = seconds_ms(sample.get("lap_duration"))
        # Do not join unrelated or differently timed laps. 50 ms is a tolerance,
        # not a claim that the two providers measure exactly the same instant.
        if elapsed is None or abs(elapsed - row["lap_time_ms"]) > 50:
            continue
        added = False
        for sector in (1, 2, 3):
            duration = seconds_ms(sample.get(f"duration_sector_{sector}"))
            if duration is not None:
                enriched.at[index, f"sector_{sector}_ms"] = duration
                added = True
        pit_out = sample.get("is_pit_out_lap")
        if isinstance(pit_out, bool):
            enriched.at[index, "pit_out"] = pit_out
            added = True
        stint = stint_rows.get(lap_id)
        if stint:
            number = integer(stint.get("stint_number"))
            if number and number > 0:
                enriched.at[index, "stint_number"] = number
                added = True
            compound = stint.get("compound")
            if isinstance(compound, str) and compound.strip() and compound != "UNKNOWN":
                enriched.at[index, "compound"] = compound.strip().upper()
                added = True
        if added:
            count += 1
    if not count:
        raise ProviderUnavailable("No safely reconciled OpenF1 laps")
    detail = {
        **metadata["source_detail"],
        "openf1_session_key": key,
        "enriched_laps": count,
    }
    return (
        results,
        enriched,
        {**metadata, "source": "jolpica+openf1", "source_detail": detail},
    )


def load_combined(season, round_number, *, http=get_json):
    results, laps, metadata = load_jolpica(season, round_number, http=http)
    try:
        return enrich_openf1(results, laps, metadata, http=http)
    except (ProviderUnavailable, ValueError, KeyError, TypeError) as exc:
        # Optional enrichment must never invalidate a verified classification.
        # Discard the entire enrichment candidate on any mismatch/schema change.
        print(f"OpenF1 enrichment skipped: {exc}", file=sys.stderr)
        detail = {**metadata["source_detail"], "enrichment_note": str(exc)}
        return results, laps, {**metadata, "source_detail": detail}


def completed_rounds(season, *, http=get_json, now=None):
    """Jolpica schedule, using start+6h as a readiness heuristic only."""
    now = now or datetime.now(timezone.utc)
    body = http(f"{JOLPICA}/{season}/", {"limit": 100, "offset": 0})["MRData"]
    table = body["RaceTable"]
    races = table["Races"]
    if integer(table["season"]) != season or integer(body["offset"]) != 0:
        raise ValueError("Jolpica returned a different season schedule")
    if integer(body["total"]) != len(races):
        raise ProviderUnavailable("Incomplete Jolpica schedule")
    rounds = set()
    seen = set()
    for race in races:
        if integer(race["season"]) != season:
            raise ValueError("Mixed schedule season")
        number = integer(race["round"])
        if not number or number < 1 or number in seen:
            raise ValueError("Invalid schedule round")
        seen.add(number)
        date = race_date(race)
        if date is None and race.get("date"):
            date = datetime.fromisoformat(race["date"]).replace(tzinfo=timezone.utc)
            date += timedelta(days=1)
        if date is not None and date + timedelta(hours=6) <= now:
            rounds.add(number)
    return sorted(rounds)
