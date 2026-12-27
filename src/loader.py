
import os
import time
import argparse
import requests
import psycopg

from datetime import datetime, timezone
from dotenv import load_dotenv
from psycopg.types.json import Jsonb


load_dotenv()

PUBLIC_MATCHES_URL = "https://api.opendota.com/api/publicMatches"
HEROES_URL = "https://api.opendota.com/api/heroes"

TARGET_MATCHES = 4000
PAGE_SIZE = 100
REQUEST_INTERVAL = 1.1
MAX_RETRIES = 5

_last_request_time = 0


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


def request_json(url, params=None):
    """Запрос к OpenDota с паузой и повторными попытками."""

    global _last_request_time

    for attempt in range(MAX_RETRIES):
        elapsed = time.monotonic() - _last_request_time

        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)

        try:
            response = requests.get(
                url,
                params=params,
                timeout=60
            )

            _last_request_time = time.monotonic()

            if response.status_code == 200:
                return response.json()

            if response.status_code in (429, 500, 502, 503, 504):
                retry_after = response.headers.get("Retry-After")

                if retry_after:
                    try:
                        wait_time = float(retry_after)
                    except ValueError:
                        wait_time = 2 ** (attempt + 1)
                else:
                    wait_time = 2 ** (attempt + 1)

                print(
                    f"HTTP {response.status_code}. "
                    f"Повтор через {wait_time:.1f} сек."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

        except (requests.RequestException, ValueError) as error:
            wait_time = 2 ** (attempt + 1)

            print(f"Ошибка запроса: {error}")
            print(f"Повтор через {wait_time} сек.")

            time.sleep(wait_time)

    raise RuntimeError(
        "Не удалось получить ответ OpenDota после нескольких попыток."
    )


def save_raw(conn, endpoint, data):
    """Сохранение исходного ответа API в RAW."""

    conn.execute(
        """
        INSERT INTO raw_api_responses (endpoint, response_data)
        VALUES (%s, %s)
        """,
        (endpoint, Jsonb(data))
    )


def load_heroes():
    """Загрузка и сохранение справочника героев."""

    heroes = request_json(HEROES_URL)

    if not isinstance(heroes, list):
        raise RuntimeError("OpenDota вернул неверный справочник героев.")

    with get_connection() as conn:
        save_raw(conn, "/heroes", heroes)

        for hero in heroes:
            if not isinstance(hero, dict):
                continue

            hero_id = hero.get("id")
            name = hero.get("localized_name")

            if not isinstance(hero_id, int) or not isinstance(name, str):
                continue

            conn.execute(
                """
                INSERT INTO heroes (hero_id, localized_name)
                VALUES (%s, %s)
                ON CONFLICT (hero_id)
                DO UPDATE SET localized_name = EXCLUDED.localized_name
                """,
                (hero_id, name)
            )

    print(f"Справочник героев обновлён: {len(heroes)} записей.")


def get_hero_ids():
    """Получение ID героев из PostgreSQL."""

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT hero_id FROM heroes"
        ).fetchall()

    return {row[0] for row in rows}


def is_valid_match(match, hero_ids):
    """Проверка матча перед нормализацией."""

    if not isinstance(match, dict):
        return False

    required_fields = (
        "match_id",
        "start_time",
        "duration",
        "radiant_win",
        "lobby_type",
        "game_mode",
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

    if match["lobby_type"] != 7 or match["game_mode"] != 22:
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


def save_match(conn, match):
    """Сохранение матча и десяти героев."""

    match_id = match["match_id"]

    start_time = datetime.fromtimestamp(
        match["start_time"],
        tz=timezone.utc
    ).replace(tzinfo=None)

    inserted = conn.execute(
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

    if inserted is None:
        return False

    for hero_id in match["radiant_team"]:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'radiant')
            ON CONFLICT (match_id, hero_id) DO NOTHING
            """,
            (match_id, hero_id)
        )

    for hero_id in match["dire_team"]:
        conn.execute(
            """
            INSERT INTO match_heroes (match_id, hero_id, side)
            VALUES (%s, %s, 'dire')
            ON CONFLICT (match_id, hero_id) DO NOTHING
            """,
            (match_id, hero_id)
        )

    return True


def count_matches():
    """Количество матчей в основной таблице."""

    with get_connection() as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM matches"
        ).fetchone()

    return result[0]


def load_matches(target_matches=TARGET_MATCHES):
    """Загрузка матчей с пагинацией по match_id."""

    hero_ids = get_hero_ids()

    if not hero_ids:
        raise RuntimeError(
            "Справочник героев пуст. Сначала загрузите героев."
        )

    current_count = count_matches()

    print(f"Матчей уже находится в базе: {current_count}")
    print(f"Целевое количество: {target_matches}")

    if current_count >= target_matches:
        print("Целевое количество уже достигнуто. Загрузка не требуется.")
        return

    less_than_match_id = None
    added_total = 0
    rejected_total = 0
    page_number = 0

    while current_count < target_matches:
        params = {"limit": PAGE_SIZE}

        if less_than_match_id is not None:
            params["less_than_match_id"] = less_than_match_id

        matches = request_json(
            PUBLIC_MATCHES_URL,
            params=params
        )

        if not isinstance(matches, list):
            raise RuntimeError(
                "OpenDota вернул неверный формат списка матчей."
            )

        if not matches:
            print("OpenDota больше не вернул матчи.")
            break

        page_number += 1

        match_ids = [
            match.get("match_id")
            for match in matches
            if isinstance(match, dict)
            and isinstance(match.get("match_id"), int)
        ]

        if not match_ids:
            print("В ответе отсутствуют корректные ID матчей.")
            break

        next_cursor = min(match_ids)

        page_added = 0
        page_rejected = 0

        with get_connection() as conn:
            save_raw(conn, "/publicMatches", matches)

            for match in matches:
                if current_count + page_added >= target_matches:
                    break

                if not is_valid_match(match, hero_ids):
                    page_rejected += 1
                    continue

                if save_match(conn, match):
                    page_added += 1

        added_total += page_added
        rejected_total += page_rejected
        current_count = count_matches()

        print(
            f"Страница {page_number}: "
            f"получено {len(matches)}, "
            f"добавлено {page_added}, "
            f"отклонено {page_rejected}, "
            f"в базе {current_count}"
        )

        if current_count >= target_matches:
            print("Целевое количество матчей достигнуто.")
            break

        if len(matches) < PAGE_SIZE:
            print("Получена последняя доступная страница.")
            break

        if next_cursor >= max(match_ids):
            break

        less_than_match_id = next_cursor

    print("\nЗагрузка завершена.")
    print(f"Добавлено за запуск: {added_total}")
    print(f"Отклонено записей: {rejected_total}")
    print(f"Всего матчей в базе: {count_matches()}")


def main():
    parser = argparse.ArgumentParser(
        description="Загрузка матчей Dota 2 из OpenDota API"
    )

    parser.add_argument(
        "--target-matches",
        type=int,
        default=TARGET_MATCHES,
        help="Целевое общее количество матчей в базе"
    )

    args = parser.parse_args()

    if args.target_matches <= 0:
        parser.error("--target-matches должен быть больше нуля")

    load_heroes()
    load_matches(args.target_matches)


if __name__ == "__main__":
    main()
