
import os

import psycopg
from dotenv import load_dotenv

# Загружаем настройки из .env
load_dotenv()

# Подключаемся к PostgreSQL
with psycopg.connect(
    host="localhost",
    port=os.getenv("POSTGRES_PORT"),
    dbname=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD")
) as conn:

    # Проверяем подключение
    result = conn.execute("SELECT version()").fetchone()

    print("Подключение успешно!")
    print("Версия PostgreSQL:")
    print(result[0])
