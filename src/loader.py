
import os
import time
import argparse
import requests
import psycopg

from datetime import datetime, date, time as datetime_time, timezone
from dotenv import load_dotenv
from psycopg.types.json import Jsonb


load_dotenv()


API_URL = "https://api.opendota.com/api/explorer"
HEROES_URL = "https://api.opendota.com/api/heroes"

TARGET_PER_DAY = 700


def get_connection():
    """Подключение к PostgreSQL."""

    return psycopg.connect(
        host="localhost",
        port=os.getenv("POSTGRES_PORT"),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD")
    )


def request_json(url, params=None, max_retries=5):
    """Запрос к API с повторными попытками при ошибках."""

    for attempt in range(max_retries):
        try:
            response = requests.get(
                url,
                params=params,
                timeout=90
            )

            if response.status_code == 200:
                return response.json()

            if response.status_code in (429, 500, 502, 503, 504):
                wait_time = 2 ** (attempt + 1)

                print(
                    f"Ошибка HTTP {response.status_code}. "
                    f"Повтор через {wait_time} сек."
                )

                time.sleep(wait_time)
                continue

            if response.status_code == 400:
                if "Query read timeout" in response.text:
                    wait_time = 2 ** (attempt + 1)
                    print(
                        f"Тайм-аут запроса. Повтор через "
                        f"{wait_time} сек."
                    )
                    time.sleep(wait_time)
                    continue

                raise RuntimeError(
                    f"Ошибка запроса Explorer: {response.text}"
                )

            response.raise_for_status()

        except requests.RequestException as error:
            wait_time = 2 ** (attempt + 1)

            print(f"Ошибка соединения: {error}")
            time.sleep(wait_time)

    raise RuntimeError(
        "Не удалось получить данные после нескольких попыток."
    )


def load_heroes():
    """Загрузка и сохранение справочника героев."""

    heroes = request_json(HEROES_URL)

    with get_connection() as conn:

        # Сохраняем исходный ответ API в raw.
        conn.execute(
            """
            INSERT INTO raw_api_responses (
                endpoint,
                response_data
            )
            VALUES (%s, %s)
            """,
            ("/heroes", Jsonb(heroes))
        )

        # Обновляем справочник героев.
        for hero in heroes:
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

    print(f"Загружено героев: {len(heroes)}")


def get_date_bounds(day):
    """Получение границ выбранного дня в UTC."""

    selected_date = date.fromisoformat(day)

    start = datetime.combine(
        selected_date,
        datetime_time.min,
        tzinfo=timezone.utc
    )

    end = datetime.combine(
        selected_date,
        datetime_time.max,
        tzinfo=timezone.utc
    )

    return int(start.timestamp()), int(end.timestamp()) + 1


def get_matches_for_date(day, limit=700, offset=0):
    """Получение матчей за определённую дату через Explorer."""

    start_timestamp, end_timestamp = get_date_bounds(day)

    sql = f"""
        SELECT
            match_id,
            start_time,
            duration,
            radiant_win,
            avg_rank_tier,
            lobby_type,
            game_mode,
            radiant_team,
            dire_team
        FROM public_matches
        WHERE start_time >= {start_timestamp}
          AND start_time < {end_timestamp}
          AND lobby_type = 7
          AND game_mode = 22
          AND duration > 0
        LIMIT {int(limit)}
        OFFSET {int(offset)}
    """

    result = request_json(
        API_URL,
        params={"sql": sql}
    )

    if isinstance(result, dict):
        if result.get("err"):
            raise RuntimeError(
                f"Ошибка OpenDota Explorer: {result['err']}"
            )

        matches = result.get("rows", [])
    else:
        matches = result

    if not isinstance(matches, list):
        raise RuntimeError("API вернул данные в неожиданном формате.")

    return matches, sql, result


def is_valid_match(match, hero_ids):
    """Проверка соответствия матча нашим условиям."""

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

    if match["lobby_type"] != 7 or match["game_mode"] != 22:
        return False

    if not isinstance(match["radiant_win"], bool):
        return False

    radiant_team = match["radiant_team"]
    dire_team = match["dire_team"]

    if not isinstance(radiant_team, list):
        return False

    if not isinstance(dire_team, list):
        return False

    if len(radiant_team) != 5 or len(dire_team) != 5:
        return False

    for hero_id in radiant_team + dire_team:
        if not isinstance(hero_id, int) or hero_id not in hero_ids:
            return False

    return True


def save_match(conn, match):
    """Сохранение матча и его героев."""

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

    if result is None:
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


def count_matches_for_date(day):
    """Подсчёт уже загруженных матчей за выбранную дату."""

    start_timestamp, end_timestamp = get_date_bounds(day)

    start_time = datetime.fromtimestamp(
        start_timestamp,
        tz=timezone.utc
    ).replace(tzinfo=None)

    end_time = datetime.fromtimestamp(
        end_timestamp,
        tz=timezone.utc
    ).replace(tzinfo=None)

    with get_connection() as conn:
        result = conn.execute(
            """
            SELECT COUNT(*)
            FROM matches
            WHERE start_time >= %s
              AND start_time < %s
            """,
            (start_time, end_time)
        ).fetchone()

    return result[0]


def load_matches_for_date(day, target_count=TARGET_PER_DAY):
    """Загрузка заданного количества матчей за один день."""

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT hero_id FROM heroes"
        ).fetchall()

    hero_ids = {row[0] for row in rows}

    if not hero_ids:
        raise RuntimeError("Справочник героев пуст. Сначала загрузите героев.")

    existing_count = count_matches_for_date(day)

    if existing_count >= target_count:
        print(
            f"{day}: уже есть {existing_count} матчей. "
            "Дополнительная загрузка не требуется."
        )
        return

    loaded_count = 0
    rejected_count = 0
    offset = existing_count

    print(f"\nЗагрузка матчей за {day}")

    while existing_count + loaded_count < target_count:

        remaining = target_count - existing_count - loaded_count
        batch_limit = min(700, remaining)

        matches, sql, raw_response = get_matches_for_date(
            day,
            limit=batch_limit,
            offset=offset
        )

        if not matches:
            print("API больше не вернул матчи за эту дату.")
            break

        with get_connection() as conn:

            # Сохраняем исходный ответ API.
            conn.execute(
                """
                INSERT INTO raw_api_responses (
                    endpoint,
                    response_data
                )
                VALUES (%s, %s)
                """,
                (
                    "/explorer",
                    Jsonb({
                        "date": day,
                        "sql": sql,
                        "response": raw_response
                    })
                )
            )

            for match in matches:

                if not is_valid_match(match, hero_ids):
                    rejected_count += 1
                    continue

                if save_match(conn, match):
                    loaded_count += 1

                if existing_count + loaded_count >= target_count:
                    break

        offset += len(matches)

        print(
            f"{day} | "
            f"Уже было: {existing_count} | "
            f"Добавлено: {loaded_count} | "
            f"Отклонено: {rejected_count} | "
            f"Цель: {target_count}"
        )

        if len(matches) < batch_limit:
            break

        time.sleep(1)

    final_count = count_matches_for_date(day)

    print(
        f"Завершено за {day}. "
        f"Всего матчей за день в БД: {final_count}"
    )


def load_matches_for_period(start_date, end_date, target_per_day):
    """Загрузка матчей за каждый день выбранного периода."""

    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("Конечная дата не может быть раньше начальной.")

    current = start

    while current <= end:
        load_matches_for_date(
            current.isoformat(),
            target_count=target_per_day
        )

        current += datetime.resolution * 0 + __import__("datetime").timedelta(days=1)


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Загрузка матчей Dota 2 из OpenDota Explorer"
    )

    parser.add_argument("--date", help="Загрузить один день: YYYY-MM-DD")
    parser.add_argument("--start-date", help="Начало периода: YYYY-MM-DD")
    parser.add_argument("--end-date", help="Конец периода: YYYY-MM-DD")

    parser.add_argument(
        "--target-per-day",
        type=int,
        default=TARGET_PER_DAY,
        help="Количество матчей за день"
    )

    args = parser.parse_args()

    if args.target_per_day <= 0:
        parser.error("--target-per-day должен быть больше нуля")

    if args.date and (args.start_date or args.end_date):
        parser.error("Укажите либо --date, либо период.")

    if args.date:
        load_heroes()
        load_matches_for_date(args.date, args.target_per_day)

    elif args.start_date and args.end_date:
        load_heroes()
        load_matches_for_period(
            args.start_date,
            args.end_date,
            args.target_per_day
        )

    else:
        parser.error(
            "Укажите --date или одновременно --start-date и --end-date."
        )

    print("\nЗагрузка завершена.")
