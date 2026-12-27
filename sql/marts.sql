
-- Удаляем старые представления, чтобы изменить структуру их столбцов.
DROP VIEW IF EXISTS hero_statistics;
DROP VIEW IF EXISTS daily_match_duration;
DROP VIEW IF EXISTS team_winrate;
DROP VIEW IF EXISTS hero_winrate_by_duration;


-- 1. Статистика героев по дням.
-- Винрейт и популярность за выбранный период
-- рассчитываются в Metabase через сумму побед и матчей.

CREATE VIEW hero_statistics AS
SELECT
    DATE(m.start_time) AS match_date,
    h.hero_id,
    h.localized_name,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE
            (mh.side = 'radiant' AND m.radiant_win = TRUE)
            OR
            (mh.side = 'dire' AND m.radiant_win = FALSE)
    ) AS wins,
    daily.total_matches
FROM match_heroes mh
JOIN matches m
    ON mh.match_id = m.match_id
JOIN heroes h
    ON mh.hero_id = h.hero_id
JOIN (
    SELECT
        DATE(start_time) AS match_date,
        COUNT(*) AS total_matches
    FROM matches
    GROUP BY DATE(start_time)
) daily
    ON daily.match_date = DATE(m.start_time)
GROUP BY
    DATE(m.start_time),
    h.hero_id,
    h.localized_name,
    daily.total_matches;


-- 2. Средняя длительность матчей по дням.

CREATE VIEW daily_match_duration AS
SELECT
    DATE(start_time) AS match_date,
    COUNT(*) AS matches_played,
    ROUND(AVG(duration) / 60.0, 2) AS avg_duration_minutes
FROM matches
GROUP BY DATE(start_time);


-- 3. Победы Radiant и Dire по дням.

CREATE VIEW team_winrate AS
SELECT
    DATE(start_time) AS match_date,
    'Radiant' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE radiant_win = TRUE
    ) AS wins
FROM matches
GROUP BY DATE(start_time)

UNION ALL

SELECT
    DATE(start_time) AS match_date,
    'Dire' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE radiant_win = FALSE
    ) AS wins
FROM matches
GROUP BY DATE(start_time);


-- 4. Винрейт героев по длительности матчей и дням.

CREATE VIEW hero_winrate_by_duration AS
SELECT
    DATE(m.start_time) AS match_date,
    h.localized_name AS hero,
    CASE
        WHEN m.duration < 1800 THEN 'До 30 минут'
        WHEN m.duration <= 2700 THEN '30–45 минут'
        ELSE 'Более 45 минут'
    END AS duration_range,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE
            (mh.side = 'radiant' AND m.radiant_win = TRUE)
            OR
            (mh.side = 'dire' AND m.radiant_win = FALSE)
    ) AS wins
FROM match_heroes mh
JOIN matches m
    ON m.match_id = mh.match_id
JOIN heroes h
    ON h.hero_id = mh.hero_id
GROUP BY
    DATE(m.start_time),
    h.localized_name,
    CASE
        WHEN m.duration < 1800 THEN 'До 30 минут'
        WHEN m.duration <= 2700 THEN '30–45 минут'
        ELSE 'Более 45 минут'
    END;
