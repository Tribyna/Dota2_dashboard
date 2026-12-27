import requests
from datetime import datetime, timezone

API_URL = "https://api.opendota.com/api/explorer"


def get_matches_for_date(date, limit=100, offset=0):
    """Получение порции матчей за указанную дату через OpenDota Explorer."""

    start = int(
        datetime.strptime(date, "%Y-%m-%d")
        .replace(tzinfo=timezone.utc)
        .timestamp()
    )

    end = start + 86400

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
        WHERE start_time >= {start}
          AND start_time < {end}
          AND lobby_type = 7
          AND game_mode = 22
          AND duration > 0
        LIMIT {limit}
        OFFSET {offset}
    """
    response = requests.get(
            API_URL,
            params={"sql": sql},
            timeout=60
        )

    print("HTTP статус:", response.status_code)
    response.raise_for_status()

    result = response.json()

    if result.get("err"):
        raise RuntimeError(f"Ошибка OpenDota Explorer: {result['err']}")

    return result.get("rows", [])


if __name__ == "__main__":
        # Проверяем, что OFFSET позволяет получить следующую порцию.
        matches = get_matches_for_date(
            date="2026-12-21",
            limit=5,
            offset=700
        )

        print("Получено матчей:", len(matches))

        if matches:
            print("Первый матч:")
            print(matches[0])