
import os
import argparse
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD")
    )


def rebuild(replace=False):
    with get_connection() as conn:

        # Читаем все сохранённые RAW-ответы.
        raw_rows = conn.execute(
            """
            SELECT endpoint, response_data
            FROM raw_api_responses
            ORDER BY id
            """
        ).fetchall()

        heroes_data = []
        matches_data = []

        for endpoint, data in raw_rows:

            if endpoint == "/heroes":
                if isinstance(data, list):
                    heroes_data.extend(data)

            elif endpoint == "/explorer":
                response = data.get("response", {})

                if isinstance(response, dict):
                    matches = response.get("rows", [])
                elif isinstance(response, list):
                    matches = response
                else:
                    matches = []

                matches_data.extend(matches)

        if not heroes_data:
            raise RuntimeError("В RAW нет данных о героях.")

        if not matches_data:
            raise RuntimeError("В RAW нет данных о матчах.")

        # Полная очистка нормализованных таблиц
        # выполняется только по явному запросу.
        if replace:
            conn.execute(
                "TRUNCATE TABLE match_heroes, matches, heroes"
            )

        # Восстанавливаем героев.
        for hero in heroes_data:
            conn.execute(
                """
                INSERT INTO heroes (hero_id, localized_name)
                VALUES (%s, %s)
                ON CONFLICT (hero_id)
                DO UPDATE SET
                    localized_name = EXCLUDED.localized_name
                """,
                (hero["id"], hero["localized_name"])
            )

        # Восстанавливаем матчи и героев в матчах.
        for match in matches_data:

            if not all(
                key in match for key in (
                    "match_id", "start_time", "duration",
                    "radiant_win", "radiant_team", "dire_team"
                )
            ):
                continue

            start_time = datetime.fromtimestamp(
                match["start_time"],
                tz=timezone.utc
            ).replace(tzinfo=None)

            conn.execute(
                """
                INSERT INTO matches (
                    match_id, start_time, duration,
                    radiant_win, avg_rank_tier
                )
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (match_id) DO NOTHING
                """,
                (
                    match["match_id"],
                    start_time,
                    match["duration"],
                    match["radiant_win"],
                    match.get("avg_rank_tier")
                )
            )

            for hero_id in match["radiant_team"]:
                conn.execute(
                    """
                    INSERT INTO match_heroes
                    (match_id, hero_id, side)
                    VALUES (%s, %s, 'radiant')
                    ON CONFLICT DO NOTHING
                    """,
                    (match["match_id"], hero_id)
                )

            for hero_id in match["dire_team"]:
                conn.execute(
                    """
                    INSERT INTO match_heroes
                    (match_id, hero_id, side)
                    VALUES (%s, %s, 'dire')
                    ON CONFLICT DO NOTHING
                    """,
                    (match["match_id"], hero_id)
                )

        print("Восстановление завершено.")

        for table in ("heroes", "matches", "match_heroes"):
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(f"{table}: {count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Полностью пересоздать нормализованные данные из RAW"
    )
    args = parser.parse_args()

    rebuild(replace=args.replace)
