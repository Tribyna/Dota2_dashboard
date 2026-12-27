
-- 1. RAW: исходные ответы OpenDota API.
CREATE TABLE IF NOT EXISTS raw_api_responses (
    id BIGSERIAL PRIMARY KEY,
    endpoint VARCHAR(100) NOT NULL,
    response_data JSONB NOT NULL,
    loaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Справочник героев.
CREATE TABLE IF NOT EXISTS heroes (
    hero_id INTEGER PRIMARY KEY,
    localized_name VARCHAR(100) NOT NULL
);

-- 3. Матчи.
CREATE TABLE IF NOT EXISTS matches (
    match_id BIGINT PRIMARY KEY,
    start_time TIMESTAMP NOT NULL,
    duration INTEGER NOT NULL CHECK (duration > 0),
    radiant_win BOOLEAN NOT NULL,
    avg_rank_tier INTEGER
);

-- 4. Герои, участвовавшие в матчах.
CREATE TABLE IF NOT EXISTS match_heroes (
    match_id BIGINT NOT NULL,
    hero_id INTEGER NOT NULL,
    side VARCHAR(10) NOT NULL,

    PRIMARY KEY (match_id, hero_id),

    CONSTRAINT fk_match_heroes_match
        FOREIGN KEY (match_id)
        REFERENCES matches(match_id)
        ON DELETE CASCADE,

    CONSTRAINT fk_match_heroes_hero
        FOREIGN KEY (hero_id)
        REFERENCES heroes(hero_id),

    CONSTRAINT chk_match_heroes_side
        CHECK (side IN ('radiant', 'dire'))
);

-- Индекс для фильтрации матчей по дате.
CREATE INDEX IF NOT EXISTS idx_matches_start_time
    ON matches(start_time);

-- Индекс для поиска матчей конкретного героя.
CREATE INDEX IF NOT EXISTS idx_match_heroes_hero_id
    ON match_heroes(hero_id);

-- Индекс для группировки по стороне.
CREATE INDEX IF NOT EXISTS idx_match_heroes_side
    ON match_heroes(side);

-- Индекс для поиска RAW-ответов по endpoint.
CREATE INDEX IF NOT EXISTS idx_raw_api_responses_endpoint
    ON raw_api_responses(endpoint);
