
import os
import argparse

import psycopg

from datetime import datetime, timezone
from dotenv import load_dotenv


load_dotenv()


def get_connection():
    """Подключение к PostgreSQL."""

    required = (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD"
    )

    missing = [name for name in required if not os.getenv(name)]

    if missing:
        raise RuntimeError(
            "Не заданы переменные окружения: " + ", ".join(missing)
        )

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD")
    )


def collect_raw_data(conn):
    """Чтение справочника и матчей из RAW."""

    raw_rows = conn.execute(
        """
        SELECT endpoint, response_data
        FROM raw_api_responses
        ORDER BY id
        """
    ).fetchall()

    heroes = {}
    matches = {}

    for endpoint, data in raw_rows:

        if endpoint == "/heroes" and isinstance(data, list):
            for hero in data:
                if not isinstance(hero, dict):
                    continue

                hero_id = hero.get("id")
                name = hero.get("localized_name")

                if isinstance(hero_id, int) and isinstance(name, str):
                    heroes[hero_id] = name

        elif endpoint == "/publicMatches":
            if not isinstance(data, list):
                continue

            rows = data

        elif endpoint == "/explorer":
            if not isinstance(data, dict):
                continue

            response = data.get("response", {})

            if isinstance(response, dict):
                if response.get("err"):
                    continue
                rows = response.get("rows", [])

            elif isinstance(response, list):
                rows = response

            else:
                rows = []

        else:
            continue

        if not isinstance(rows, list):
            continue

        for match in rows:
            if not isinstance(match, dict):
                continue

            match_id = match.get("match_id")

            if isinstance(match_id, int):
                matches[match_id] = match

    return heroes, matches


def is_valid_match(match, hero_ids):
    """Проверка корректности матча."""

    required_fields = (
        "match_id",
        "start_time",
        "duration",
        "radiant_win",
        "radiant_team",
        "dire_team"
    )

    if not all(field in match for field in required_fields):
        return False

    if not isinstance(match["match_id"], int):
        return False

    if not isinstance(match["start_time"], int):
        return False

    if not isinstance(match["duration"], int) or match["duration"] <= 0:
        return False

    if not isinstance(match["radiant_win"], bool):
        return False

    if match.get("lobby_type") != 7 or match.get("game_mode") != 22:
        return False

    radiant = match["radiant_team"]
    dire = match["dire_team"]

    if not isinstance(radiant, list) or not isinstance(dire, list):
        return False

    if len(radiant) != 5 or len(dire) != 5:
        return False

    if len(set(radiant)) != 5 or len(set(dire)) != 5:
        return False

    if set(radiant) & set(dire):
        return False

    for hero_id in radiant + dire:
        if not isinstance(hero_id, int) or hero_id not in hero_ids:
            return False

    return True


def save_hero(conn, hero_id, name):
    """Добавление или обновление героя."""

    conn.execute(
        """
        INSERT INTO heroes (hero_id, localized_name)
        VALUES (%s, %s)
        ON CONFLICT (hero_id)
        DO UPDATE SET localized_name = EXCLUDED.localized_name
        """,
        (hero_id, name)
    )


def save_match(conn, match):
    """Добавление или обновление матча и его героев."""

    match_id = match["match_id"]

    start_time = datetime.fromtimestamp(
        match["start_time"],
        tz=timezone.utc
    ).replace(tzinfo=None)

    conn.execute(
        """
        INSERT INTO matches (
            match_id,
            start_time,
            duration,
            radiant_win,
            avg_rank_tier
        )
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (match_id)
        DO UPDATE SET
            start_time = EXCLUDED.start_time,
            duration = EXCLUDED.duration,
            radiant_win = EXCLUDED.radiant_win,
            avg_rank_tier = EXCLUDED.avg_rank_tier
        """,
        (
            match_id,
            start_time,
            match["duration"],
            match["radiant_win"],
            match.get("avg_rank_tier")
        )
    )

    conn.execute(
        "DELETE FROM match_heroes WHERE match_id = %s",
        (match_id,)
    )

    for hero_id in match["radiant_team"]:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'radiant')
            """,
            (match_id, hero_id)
        )

    for hero_id in match["dire_team"]:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'dire')
            """,
            (match_id, hero_id)
        )


def rebuild(replace=False):
    """Восстановление нормализованных таблиц из RAW."""

    with get_connection() as conn:
        heroes, matches = collect_raw_data(conn)

        if not heroes:
            raise RuntimeError(
                "В RAW не найден справочник героев. "
                "Невозможно восстановить таблицы."
            )

        if not matches:
            raise RuntimeError(
                "В RAW не найдены матчи. "
                "Сначала выполните загрузку данных."
            )

        if replace:
            print("Очистка нормализованных таблиц...")

            conn.execute(
                """
                TRUNCATE TABLE
                    match_heroes,
                    matches,
                    heroes
                """
            )

        for hero_id, name in heroes.items():
            save_hero(conn, hero_id, name)

        hero_ids = set(heroes)

        restored_matches = 0
        skipped_matches = 0

        for match in matches.values():

            if not is_valid_match(match, hero_ids):
                skipped_matches += 1
                continue

            save_match(conn, match)
            restored_matches += 1

        heroes_count = conn.execute(
            "SELECT COUNT(*) FROM heroes"
        ).fetchone()[0]

        matches_count = conn.execute(
            "SELECT COUNT(*) FROM matches"
        ).fetchone()[0]

        match_heroes_count = conn.execute(
            "SELECT COUNT(*) FROM match_heroes"
        ).fetchone()[0]

        print("\nВосстановление завершено.")
        print(f"Героев найдено в RAW: {len(heroes)}")
        print(f"Уникальных матчей найдено в RAW: {len(matches)}")
        print(f"Обработано матчей: {restored_matches}")
        print(f"Пропущено матчей: {skipped_matches}")

        print("\nТекущее состояние базы:")
        print(f"heroes: {heroes_count}")
        print(f"matches: {matches_count}")
        print(f"match_heroes: {match_heroes_count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Восстановление PostgreSQL из RAW"
    )

    parser.add_argument(
        "--replace",
        action="store_true",
        help="Очистить нормализованные таблицы перед восстановлением"
    )

    args = parser.parse_args()

    rebuild(replace=args.replace)
