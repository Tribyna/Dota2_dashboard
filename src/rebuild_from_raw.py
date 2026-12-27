
import os
import argparse
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    """Подключение к PostgreSQL."""

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD")
    )


def collect_raw_data(conn):
    """Чтение и подготовка данных из RAW."""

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
                if (
                    isinstance(hero, dict)
                    and isinstance(hero.get("id"), int)
                    and isinstance(hero.get("localized_name"), str)
                ):
                    heroes[hero["id"]] = hero["localized_name"]

        elif endpoint == "/explorer" and isinstance(data, dict):
            response = data.get("response", {})

            if isinstance(response, dict):
                if response.get("err"):
                    continue
                rows = response.get("rows", [])
            elif isinstance(response, list):
                rows = response
            else:
                rows = []

            if not isinstance(rows, list):
                continue

            for match in rows:
                if isinstance(match, dict) and isinstance(
                    match.get("match_id"), int
                ):
                    matches[match["match_id"]] = match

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

    if not isinstance(match["start_time"], int):
        return False

    if not isinstance(match["duration"], int) or match["duration"] <= 0:
        return False

    if not isinstance(match["radiant_win"], bool):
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


def rebuild(replace=False):

    with get_connection() as conn:

        heroes, matches = collect_raw_data(conn)

        if not heroes:
            raise RuntimeError(
                "В RAW не найдены данные о героях. "
                "Сначала загрузите /heroes."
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

        # Восстановление справочника героев.
        for hero_id, name in heroes.items():
            conn.execute(
                """
                INSERT INTO heroes (hero_id, localized_name)
                VALUES (%s, %s)
                ON CONFLICT (hero_id)
                DO UPDATE SET
                    localized_name = EXCLUDED.localized_name
                """,
                (hero_id, name)
            )

        restored_matches = 0
        skipped_matches = 0

        # Восстановление матчей.
        for match in matches.values():

            if not is_valid_match(match, set(heroes)):
                skipped_matches += 1
                continue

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

            # Удаляем старые связи этого матча.
            conn.execute(
                "DELETE FROM match_heroes WHERE match_id = %s",
                (match_id,)
            )

            # Восстанавливаем героев Radiant.
            for hero_id in match["radiant_team"]:
                conn.execute(
                    """
                    INSERT INTO match_heroes (match_id, hero_id, side)
                    VALUES (%s, %s, 'radiant')
                    """,
                    (match_id, hero_id)
                )

            # Восстанавливаем героев Dire.
            for hero_id in match["dire_team"]:
                conn.execute(
                    """
                    INSERT INTO match_heroes (match_id, hero_id, side)
                    VALUES (%s, %s, 'dire')
                    """,
                    (match_id, hero_id)
                )

            restored_matches += 1

        print("\nВосстановление завершено.")
        print(f"Героев в RAW: {len(heroes)}")
        print(f"Уникальных матчей в RAW: {len(matches)}")
        print(f"Восстановлено матчей: {restored_matches}")
        print(f"Пропущено матчей: {skipped_matches}")

        print("\nТекущее состояние таблиц:")

        for table in ("heroes", "matches", "match_heroes"):
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(f"{table}: {count}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Восстановление базы из RAW-данных"
    )

    parser.add_argument(
        "--replace",
        action="store_true",
        help="Полностью очистить нормализованные таблицы перед восстановлением"
    )

    args = parser.parse_args()

    rebuild(replace=args.replace)
