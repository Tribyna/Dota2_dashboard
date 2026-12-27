
import requests
from datetime import datetime, timezone

API_URL = "https://api.opendota.com/api/explorer"


def check_date(date):
    start = int(
        datetime.strptime(date, "%Y-%m-%d")
        .replace(tzinfo=timezone.utc)
        .timestamp()
    )

    end = start + 86400

    sql = sql = f"""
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
    WHERE start_time >= {start}
      AND start_time < {end}
      AND lobby_type = 7
      AND game_mode = 22
      AND duration > 0
    LIMIT 5
"""

    response = requests.get(
        API_URL,
        params={"sql": sql},
        timeout=60
    )

    print("HTTP статус:", response.status_code)
    print("Ответ API:", response.text)

    if response.status_code != 200:
        return

    result = response.json()

    if result.get("err"):
        print("Ошибка SQL:", result["err"])
        return

    rows = result.get("rows", [])

    print(f"\nДата: {date}")
    print(f"Получено записей: {len(rows)}")

    for match in rows:
        print(match)


if __name__ == "__main__":
    check_date("2026-12-21")
