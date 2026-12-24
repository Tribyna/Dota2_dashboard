
import os
import time
import requests
import psycopg

from datetime import datetime, timezone
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()


TARGET_MATCHES = 3500

API_URL = "https://api.opendota.com/api/publicMatches"


def get_connection():
    """Подключение к PostgreSQL."""

    return psycopg.connect(
        host="localhost",
        port=os.getenv("POSTGRES_PORT"),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD")
    )


def load_heroes():
    """Загрузка справочника героев."""

    url = "https://api.opendota.com/api/heroes"

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    heroes = response.json()

    with get_connection() as conn:
        for hero in heroes:
            conn.execute(
                """
                INSERT INTO heroes (hero_id, localized_name)
                VALUES (%s, %s)
                ON CONFLICT (hero_id)
                DO UPDATE SET localized_name = EXCLUDED.localized_name
                """,
                (hero["id"], hero["localized_name"])
            )

    print(f"Загружено героев: {len(heroes)}")


def get_matches(url, params, max_retries=5):
    """Получение матчей с повторными попытками при ошибках."""

    for attempt in range(max_retries):
        try:
            response = requests.get(
                url,
                params=params,
                timeout=30
            )

            if response.status_code == 200:
                return response.json()

            if response.status_code in (429, 500, 502, 503, 504):
                wait_time = 2 ** (attempt + 1)

                print(
                    f"Ошибка {response.status_code}. "
                    f"Повтор через {wait_time} сек."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

        except requests.RequestException as error:
            wait_time = 2 ** (attempt + 1)

            print(f"Ошибка соединения: {error}")
            time.sleep(wait_time)

    raise RuntimeError(
        "Не удалось получить матчи после нескольких попыток"
    )


def is_valid_match(match, hero_ids):
    """Проверка соответствия матча нашим условиям."""

    if match.get("lobby_type") != 7:
        return False

    if match.get("game_mode") != 22:
        return False

    if not isinstance(match.get("duration"), int):
        return False

    if match["duration"] <= 0:
        return False

    radiant_team = match.get("radiant_team")
    dire_team = match.get("dire_team")

    if not isinstance(radiant_team, list):
        return False

    if not isinstance(dire_team, list):
        return False

    if len(radiant_team) != 5 or len(dire_team) != 5:
        return False

    # Все 10 игроков должны иметь корректные ID героев.
    for hero_id in radiant_team + dire_team:
        if hero_id not in hero_ids:
            return False

    return True


def save_match(conn, match):
    """Сохранение одного матча и его героев."""

    match_id = match["match_id"]

    start_time = datetime.fromtimestamp(
        match["start_time"],
        tz=timezone.utc
    ).replace(tzinfo=None)

    result = conn.execute(
        """
        INSERT INTO matches (
            match_id,
            start_time,
            duration,
            radiant_win,
            avg_rank_tier
        )
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (match_id) DO NOTHING
        RETURNING match_id
        """,
        (
            match_id,
            start_time,
            match["duration"],
            match["radiant_win"],
            match.get("avg_rank_tier")
        )
    ).fetchone()

    # Если матч уже есть в БД, повторно его не считаем.
    if result is None:
        return False

    radiant_team = match["radiant_team"]
    dire_team = match["dire_team"]

    for hero_id in radiant_team:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'radiant')
            ON CONFLICT (match_id, hero_id) DO NOTHING
            """,
            (match_id, hero_id)
        )

    for hero_id in dire_team:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'dire')
            ON CONFLICT (match_id, hero_id) DO NOTHING
            """,
            (match_id, hero_id)
        )

    return True


def load_matches(target_count=TARGET_MATCHES):
    """Загрузка подходящих матчей до достижения целевого количества."""

    params = {}
    loaded_count = 0
    received_count = 0
    rejected_count = 0

    # Получаем ID существующих героев.
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT hero_id FROM heroes"
        ).fetchall()

    hero_ids = {row[0] for row in rows}

    while loaded_count < target_count:

        matches = get_matches(API_URL, params)

        if not matches:
            print("API больше не вернул матчи.")
            break

        received_count += len(matches)

        # Сохраняем исходную пачку без фильтрации.
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO raw_api_responses (endpoint, response_data)
                VALUES (%s, %s)
                """,
                ("/publicMatches", Jsonb(matches))
            )

            # Проверяем и сохраняем подходящие матчи.
            for match in matches:

                if not is_valid_match(match, hero_ids):
                    rejected_count += 1
                    continue

                if save_match(conn, match):
                    loaded_count += 1

                if loaded_count >= target_count:
                    break

        print(
            f"Получено: {received_count} | "
            f"Подходящих сохранено: {loaded_count}/{target_count} | "
            f"Отклонено: {rejected_count}"
        )

        # Переходим к следующей странице.
        next_cursor = matches[-1]["match_id"]

        if (
            "less_than_match_id" in params
            and next_cursor >= params["less_than_match_id"]
        ):
            raise RuntimeError("Пагинация не продвигается.")

        params["less_than_match_id"] = next_cursor

        time.sleep(1)

    print("Загрузка матчей завершена.")
    print(f"Всего получено: {received_count}")
    print(f"Подходящих сохранено: {loaded_count}")
    print(f"Отклонено: {rejected_count}")


if __name__ == "__main__":
    load_heroes()
    load_matches()
