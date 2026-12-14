-- V2 race warehouse. Session keys are independent of legacy surrogate IDs.
CREATE TABLE IF NOT EXISTS warehouse_version (version INTEGER PRIMARY KEY);
INSERT INTO warehouse_version VALUES (2) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS race_session (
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
CREATE TABLE IF NOT EXISTS race_result (
    season INTEGER NOT NULL,
    round_number INTEGER NOT NULL,
    session_name VARCHAR NOT NULL,
    driver_code VARCHAR NOT NULL,
    driver_number INTEGER,
    first_name VARCHAR,
    last_name VARCHAR,
    full_name VARCHAR,
    constructor_name VARCHAR,
    grid_position INTEGER CHECK (grid_position >= 0),
    finish_position INTEGER CHECK (finish_position > 0),
    points DECIMAL(9, 2) NOT NULL CHECK (points >= 0),
    status VARCHAR,
    PRIMARY KEY (season, round_number, session_name, driver_code)
);
CREATE TABLE IF NOT EXISTS race_lap (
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
-- Cross-table integrity is checked before replacement, in the same transaction.
-- No FK cascade or mutable dimension identity is required for session replacement.
