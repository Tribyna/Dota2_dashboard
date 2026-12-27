
-- Удаляем старые представления.
DROP VIEW IF EXISTS hero_winrate_by_duration;
DROP VIEW IF EXISTS team_winrate;
DROP VIEW IF EXISTS daily_match_duration;
DROP VIEW IF EXISTS hero_statistics;


-- 1. Статистика героев по дням.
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
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE
                (mh.side = 'radiant' AND m.radiant_win = TRUE)
                OR
                (mh.side = 'dire' AND m.radiant_win = FALSE)
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS winrate
FROM match_heroes mh
JOIN matches m
    ON m.match_id = mh.match_id
JOIN heroes h
    ON h.hero_id = mh.hero_id
GROUP BY
    DATE(m.start_time),
    h.hero_id,
    h.localized_name;


-- 2. Средняя длительность матчей по дням.
CREATE VIEW daily_match_duration AS
SELECT
    DATE(start_time) AS match_date,
    COUNT(*) AS matches_played,
    ROUND(AVG(duration) / 60.0, 2) AS avg_duration_minutes
FROM matches
GROUP BY DATE(start_time);


-- 3. Количество матчей и винрейт Radiant и Dire по дням.
CREATE VIEW team_winrate AS
SELECT
    DATE(start_time) AS match_date,
    'Radiant' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE radiant_win = TRUE
    ) AS wins,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE radiant_win = TRUE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS winrate
FROM matches
GROUP BY DATE(start_time)

UNION ALL

SELECT
    DATE(start_time) AS match_date,
    'Dire' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE radiant_win = FALSE
    ) AS wins,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE radiant_win = FALSE
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS winrate
FROM matches
GROUP BY DATE(start_time);


-- 4. Винрейт героев в зависимости от длительности матча.
CREATE VIEW hero_winrate_by_duration AS
SELECT
    DATE(m.start_time) AS match_date,
    h.hero_id,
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
    ) AS wins,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE
                (mh.side = 'radiant' AND m.radiant_win = TRUE)
                OR
                (mh.side = 'dire' AND m.radiant_win = FALSE)
        ) / NULLIF(COUNT(*), 0),
        2
    ) AS winrate
FROM match_heroes mh
JOIN matches m
    ON m.match_id = mh.match_id
JOIN heroes h
    ON h.hero_id = mh.hero_id
GROUP BY
    DATE(m.start_time),
    h.hero_id,
    h.localized_name,
    CASE
        WHEN m.duration < 1800 THEN 'До 30 минут'
        WHEN m.duration <= 2700 THEN '30–45 минут'
        ELSE 'Более 45 минут'
    END;
