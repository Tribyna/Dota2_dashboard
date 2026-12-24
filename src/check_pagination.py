
import requests
import time


def get_matches(url, params, max_retries=5):
    """Получение матчей с повторными попытками при ошибках."""

    for attempt in range(max_retries):
        try:
            response = requests.get(url, params=params, timeout=30)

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

            print(
                f"Ошибка соединения: {error}. "
                f"Повтор через {wait_time} сек."
            )

            time.sleep(wait_time)

    raise RuntimeError(
        "Не удалось получить данные после нескольких попыток"
    )


def main():
    url = "https://api.opendota.com/api/publicMatches"

    params = {
        "less_than_match_id": 9000000000
    }

    for page in range(3):

        matches = get_matches(url, params)

        if not matches:
            print("Матчи закончились")
            break

        print(f"\nСтраница {page + 1}: {len(matches)} матчей")
        print("Первый ID:", matches[0]["match_id"])
        print("Последний ID:", matches[-1]["match_id"])

        # Переходим к следующей странице
        params["less_than_match_id"] = matches[-1]["match_id"]

        # Пауза между запросами
        time.sleep(1)


if __name__ == "__main__":
    main()
