CREATE OR REPLACE VIEW hero_statistics AS
SELECT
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
        ) / COUNT(*),
        2
    ) AS winrate,

    ROUND(
        100.0 * COUNT(*) / (SELECT COUNT(*) FROM matches),
        2
    ) AS pickrate

FROM match_heroes mh

JOIN matches m
    ON mh.match_id = m.match_id

JOIN heroes h
    ON mh.hero_id = h.hero_id

GROUP BY
    h.hero_id,
    h.localized_name
    HAVING COUNT(*) >= 30;

CREATE OR REPLACE VIEW daily_match_duration AS
SELECT
    DATE(start_time) AS match_date,
    COUNT(*) AS matches_played,
    ROUND(AVG(duration) / 60.0, 2) AS avg_duration_minutes
FROM matches
GROUP BY DATE(start_time)
ORDER BY match_date;


-- 3. Процент побед Radiant и Dire

CREATE OR REPLACE VIEW team_winrate AS
SELECT
    'Radiant' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (WHERE radiant_win = TRUE) AS wins,
    ROUND(
        COUNT(*) FILTER (WHERE radiant_win = TRUE) * 100.0
        / COUNT(*),
        2
    ) AS winrate
FROM matches

UNION ALL

SELECT
    'Dire' AS team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (WHERE radiant_win = FALSE) AS wins,
    ROUND(
        COUNT(*) FILTER (WHERE radiant_win = FALSE) * 100.0
        / COUNT(*),
        2
    ) AS winrate
FROM matches;


-- 4. Винрейт героев в зависимости от длительности матча

CREATE OR REPLACE VIEW hero_winrate_by_duration AS
SELECT
    h.localized_name AS hero,
    CASE
        WHEN m.duration <= 1800 THEN 'До 30 минут'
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
        COUNT(*) FILTER (
            WHERE
                (mh.side = 'radiant' AND m.radiant_win = TRUE)
                OR
                (mh.side = 'dire' AND m.radiant_win = FALSE)
        ) * 100.0 / COUNT(*),
        2
    ) AS winrate
FROM match_heroes mh
JOIN matches m ON m.match_id = mh.match_id
JOIN heroes h ON h.hero_id = mh.hero_id
GROUP BY
    h.localized_name,
    CASE
        WHEN m.duration <= 1800 THEN 'До 30 минут'
        WHEN m.duration <= 2700 THEN '30–45 минут'
        ELSE 'Более 45 минут'
    END;
