
import os
import requests
import psycopg

from dotenv import load_dotenv

load_dotenv()

# Получаем данные из OpenDota
url = "https://api.opendota.com/api/publicMatches"

response = requests.get(url, timeout=30)
response.raise_for_status()

matches = response.json()

# Сохраняем исходный ответ в PostgreSQL
with psycopg.connect(
    host="localhost",
    port=os.getenv("POSTGRES_PORT"),
    dbname=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD")
) as conn:

    conn.execute(
        """
        INSERT INTO raw_api_responses (endpoint, response_data)
        VALUES (%s, %s)
        """,
        ("/publicMatches", psycopg.types.json.Jsonb(matches))
    )

    print("Ответ успешно сохранён!")
    print("Количество матчей:", len(matches))
