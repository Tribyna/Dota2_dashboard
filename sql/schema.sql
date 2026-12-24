
-- 1. Сырые ответы API
CREATE TABLE IF NOT EXISTS raw_api_responses (
    id BIGSERIAL PRIMARY KEY,
    endpoint VARCHAR(100) NOT NULL,
    response_data JSONB NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Справочник героев
CREATE TABLE IF NOT EXISTS heroes (
    hero_id INTEGER PRIMARY KEY,
    localized_name VARCHAR(100) NOT NULL
);

-- 3. Матчи
CREATE TABLE IF NOT EXISTS matches (
    match_id BIGINT PRIMARY KEY,
    start_time TIMESTAMP NOT NULL,
    duration INTEGER NOT NULL,
    radiant_win BOOLEAN NOT NULL,
    avg_rank_tier INTEGER
);

-- 4. Герои в матчах
CREATE TABLE IF NOT EXISTS match_heroes (
    match_id BIGINT NOT NULL,
    hero_id INTEGER NOT NULL,
    side VARCHAR(10) NOT NULL,

    PRIMARY KEY (match_id, hero_id),

    FOREIGN KEY (match_id) REFERENCES matches(match_id),
    FOREIGN KEY (hero_id) REFERENCES heroes(hero_id),

    CHECK (side IN ('radiant', 'dire'))
);
