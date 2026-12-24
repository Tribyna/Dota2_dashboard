
import requests

url = "https://api.opendota.com/api/publicMatches"

params = {
    "less_than_match_id": 9000000000
}

response = requests.get(url, params=params, timeout=30)

print("Статус ответа:", response.status_code)

if response.status_code == 200:
    matches = response.json()

    print("Получено матчей:", len(matches))

    if matches:
        print("Первый матч:")
        print(matches[0])
else:
    print("Ошибка:", response.text)
