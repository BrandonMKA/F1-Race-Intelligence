-- Run within one transaction; legacy archive is never modified.
CREATE TABLE race_session_v2 (
    season INTEGER NOT NULL CHECK (season >= 1950),
    round_number INTEGER NOT NULL CHECK (round_number > 0),
    session_name VARCHAR NOT NULL CHECK (session_name = 'Race'),
    event_name VARCHAR NOT NULL,
    session_date TIMESTAMPTZ,
    source VARCHAR NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    digest VARCHAR NOT NULL,
    result_count INTEGER NOT NULL CHECK (result_count > 0),
    lap_count INTEGER NOT NULL CHECK (lap_count >= 0),
    source_detail VARCHAR,
    PRIMARY KEY (season, round_number, session_name)
);
INSERT INTO race_session_v2 SELECT *, NULL FROM race_session;
CREATE TABLE race_lap_v2 (
    season INTEGER NOT NULL,
    round_number INTEGER NOT NULL,
    session_name VARCHAR NOT NULL,
    driver_code VARCHAR NOT NULL,
    lap_number INTEGER NOT NULL CHECK (lap_number > 0),
    stint_number INTEGER CHECK (stint_number > 0),
    compound VARCHAR,
    tire_life INTEGER CHECK (tire_life >= 0),
    position INTEGER CHECK (position > 0),
    lap_time_ms BIGINT CHECK (lap_time_ms > 0),
    sector_1_ms BIGINT CHECK (sector_1_ms > 0),
    sector_2_ms BIGINT CHECK (sector_2_ms > 0),
    sector_3_ms BIGINT CHECK (sector_3_ms > 0),
    is_personal_best BOOLEAN,
    pit_in BOOLEAN,
    pit_out BOOLEAN,
    PRIMARY KEY (season, round_number, session_name, driver_code, lap_number)
);
INSERT INTO race_lap_v2 SELECT * FROM race_lap;
DROP TABLE race_lap;
ALTER TABLE race_lap_v2 RENAME TO race_lap;
DROP TABLE race_session;
ALTER TABLE race_session_v2 RENAME TO race_session;
UPDATE warehouse_version SET version = 2 WHERE version = 1;
