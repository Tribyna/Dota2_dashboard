
import os
import sys
import time
import subprocess
from pathlib import Path

import requests
from dotenv import load_dotenv


load_dotenv()

BASE_URL = os.getenv(
    "METABASE_URL",
    "http://localhost:3000"
).rstrip("/")

ADMIN_EMAIL = os.getenv("METABASE_ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("METABASE_ADMIN_PASSWORD")

POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_HOST = os.getenv("METABASE_POSTGRES_HOST", "postgres")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))

ENV_FILE = Path(os.getenv("METABASE_ENV_FILE", ".env"))

API_KEY = os.getenv("METABASE_API_KEY")

SESSION = requests.Session()


def request(method, path, **kwargs):
    response = SESSION.request(
        method,
        f"{BASE_URL}{path}",
        timeout=30,
        **kwargs
    )

    response.raise_for_status()

    if response.content:
        return response.json()

    return {}


def save_api_key(api_key):
    if not ENV_FILE.exists():
        raise FileNotFoundError(
            f"Не найден файл {ENV_FILE}"
        )

    lines = ENV_FILE.read_text(
        encoding="utf-8"
    ).splitlines()

    updated = False

    for index, line in enumerate(lines):
        if line.startswith("METABASE_API_KEY="):
            lines[index] = f"METABASE_API_KEY={api_key}"
            updated = True
            break

    if not updated:
        lines.append(f"METABASE_API_KEY={api_key}")

    # Записываем непосредственно в файл,
    # не используя временный файл и его переименование.
    ENV_FILE.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )


def wait_for_metabase():
    print("Ожидание запуска Metabase...")

    for attempt in range(120):
        try:
            response = requests.get(
                f"{BASE_URL}/api/health",
                timeout=5
            )

            if response.ok:
                print("Metabase запущен.")
                return

        except requests.RequestException:
            pass

        time.sleep(5)

    raise RuntimeError(
        "Metabase не запустился за 10 минут."
    )


def authenticate():
    global API_KEY

    if API_KEY:
        SESSION.headers.update({
            "X-API-Key": API_KEY
        })

        print("Используется API-ключ из .env.")
        return

    if not ADMIN_EMAIL or not ADMIN_PASSWORD:
        raise RuntimeError(
            "Не заданы METABASE_ADMIN_EMAIL "
            "и METABASE_ADMIN_PASSWORD."
        )

    properties = request(
        "GET",
        "/api/session/properties"
    )

    users_exist = properties.get(
        "has-user-setup",
        False
    )

    if not users_exist:
        setup_token = properties.get("setup-token")

        if not setup_token:
            raise RuntimeError(
                "Metabase не вернул setup-token."
            )

        print("Создание администратора Metabase...")

        result = request(
            "POST",
            "/api/setup",
            json={
                "token": setup_token,
                "user": {
                    "email": ADMIN_EMAIL,
                    "password": ADMIN_PASSWORD,
                    "first_name": os.getenv(
                        "METABASE_ADMIN_FIRST_NAME",
                        "Dota"
                    ),
                    "last_name": os.getenv(
                        "METABASE_ADMIN_LAST_NAME",
                        "Admin"
                    )
                },
                "prefs": {
                    "site_name": "Dota 2 Dashboard",
                    "site_locale": "ru"
                }
            }
        )

    else:
        print("Вход в существующую учётную запись...")

        result = request(
            "POST",
            "/api/session",
            json={
                "username": ADMIN_EMAIL,
                "password": ADMIN_PASSWORD
            }
        )

    session_id = result.get("id")

    if not session_id:
        raise RuntimeError(
            "Не удалось получить сессию администратора."
        )

    SESSION.headers.update({
        "X-Metabase-Session": session_id
    })


def create_api_key():
    global API_KEY

    print("Создание API-ключа...")

    groups = request(
        "GET",
        "/api/permissions/group"
    )

    if isinstance(groups, dict):
        groups = groups.get("data", [])

    admin_group = next(
        (
            group for group in groups
            if group.get("magic_group_type") == "admin"
        ),
        None
    )

    if not admin_group:
        raise RuntimeError(
            "Не найдена группа Administrators."
        )

    result = request(
        "POST",
        "/api/api-key",
        json={
            "name": "Dota2DashboardProvisioningRetry",
            "group_id": admin_group["id"]
        }
    )

    API_KEY = result.get("unmasked_key")

    if not API_KEY:
        raise RuntimeError(
            "Metabase не вернул созданный API-ключ."
        )

    save_api_key(API_KEY)

    SESSION.headers.pop(
        "X-Metabase-Session",
        None
    )

    SESSION.headers.update({
        "X-API-Key": API_KEY
    })

    print("API-ключ сохранён в .env.")


def configure_database():
    print("Проверка подключения PostgreSQL...")

    databases = request(
        "GET",
        "/api/database"
    )

    if isinstance(databases, dict):
        databases = databases.get("data", [])

    postgres_databases = [
        database
        for database in databases
        if database.get("engine") == "postgres"
    ]

    if postgres_databases:
        database = postgres_databases[0]

        print(
            "Подключение PostgreSQL уже существует. "
            f"Используется ID: {database['id']}"
        )

        return database["id"]

    print("Создание подключения PostgreSQL...")

    result = request(
        "POST",
        "/api/database",
        json={
            "name": "Dota 2 Warehouse",
            "engine": "postgres",
            "details": {
                "host": POSTGRES_HOST,
                "port": POSTGRES_PORT,
                "dbname": POSTGRES_DB,
                "user": POSTGRES_USER,
                "password": POSTGRES_PASSWORD
            }
        }
    )

    database_id = result["id"]

    print(
        f"PostgreSQL подключена. ID: {database_id}"
    )

    return database_id


def import_dashboard():
    print("\nИмпорт Dota 2 Dashboard...")

    script_path = (
        Path(__file__).resolve().parent
        / "import_metabase.py"
    )

    env = os.environ.copy()

    env["METABASE_URL"] = BASE_URL
    env["METABASE_API_KEY"] = API_KEY

    subprocess.run(
        [sys.executable, str(script_path)],
        env=env,
        check=True
    )


def main():
    required = {
        "POSTGRES_DB": POSTGRES_DB,
        "POSTGRES_USER": POSTGRES_USER,
        "POSTGRES_PASSWORD": POSTGRES_PASSWORD
    }

    missing = [
        name
        for name, value in required.items()
        if not value
    ]

    if missing:
        raise RuntimeError(
            "Не заданы переменные: "
            + ", ".join(missing)
        )

    wait_for_metabase()
    authenticate()

    if not API_KEY:
        create_api_key()

    configure_database()
    import_dashboard()

    print("\nНастройка Metabase завершена!")


if __name__ == "__main__":
    try:
        main()

    except requests.RequestException as error:
        print("\nОшибка Metabase API:")
        print(error)

        if error.response is not None:
            print(error.response.text)

        sys.exit(1)

    except Exception as error:
        print(f"\nОшибка настройки: {error}")
        sys.exit(1)
