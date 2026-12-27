
import argparse
import copy
import json
import os
import traceback
from pathlib import Path

import requests
from dotenv import load_dotenv


# ==================================================
# НАСТРОЙКИ
# ==================================================

load_dotenv()

BASE_URL = os.getenv("METABASE_URL", "").rstrip("/")
API_KEY = os.getenv("METABASE_API_KEY")

BACKUP_FILE = Path("backups/metabase_dashboard.json")
DASHBOARD_NAME = "Dota 2 Dashboard"

HEADERS = {
    "X-API-KEY": API_KEY or "",
    "Content-Type": "application/json"
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

if not BASE_URL or not API_KEY:
    raise ValueError(
        "Не найдены METABASE_URL или METABASE_API_KEY в .env"
    )


# ==================================================
# API METABASE
# ==================================================

def api_get(path):
    response = SESSION.get(
        f"{BASE_URL}{path}",
        timeout=30
    )
    response.raise_for_status()
    return response.json()


def api_post(path, payload):
    response = SESSION.post(
        f"{BASE_URL}{path}",
        json=payload,
        timeout=60
    )
    response.raise_for_status()
    return response.json()


def api_put(path, payload):
    response = SESSION.put(
        f"{BASE_URL}{path}",
        json=payload,
        timeout=60
    )
    response.raise_for_status()
    return response.json()


def get_list(result):
    if isinstance(result, dict):
        return result.get("data", [])
    return result


# ==================================================
# ПОИСК POSTGRESQL
# ==================================================

def get_database():
    databases = get_list(api_get("/api/database"))

    for database in databases:
        if database.get("engine") == "postgres":
            print(
                f"PostgreSQL: {database['name']} "
                f"(ID: {database['id']})"
            )
            return database["id"]

    raise RuntimeError("PostgreSQL не найдена")


def get_database_fields(database_id):
    result = api_get(
        f"/api/database/{database_id}/metadata"
    )
    return result.get("tables", [])


def find_field_id(tables, table_name, field_name):
    for table in tables:
        if table.get("name") == table_name:
            for field in table.get("fields", []):
                if field.get("name") == field_name:
                    return field["id"]

    raise RuntimeError(
        f"Не найдено поле {table_name}.{field_name}"
    )


# ==================================================
# ОПРЕДЕЛЕНИЕ ТИПА КАРТОЧКИ
# ==================================================

def is_text_card(item):
    if item.get("type") == "text":
        return True

    if item.get("dataset_query") is None:
        settings = item.get("visualization_settings") or {}

        if "text" in settings:
            return True

    return False


# ==================================================
# ЗАМЕНА ID ПОЛЕЙ В MBQL5
# ==================================================

def replace_field_id(tag, tables):
    alias = tag.get("alias")

    alias_fields = {
        "m.start_time": ("matches", "start_time"),
        "h.localized_name": ("heroes", "localized_name")
    }

    if alias in alias_fields:
        table_name, field_name = alias_fields[alias]

        return find_field_id(
            tables,
            table_name,
            field_name
        )

    old_id = tag.get("field-id")

    if old_id is not None:
        return old_id

    return None


def prepare_dataset_query(dataset_query, database_id, tables):
    if dataset_query is None:
        raise ValueError(
            "У SQL-карточки отсутствует dataset_query"
        )

    query = copy.deepcopy(dataset_query)

    query["database"] = database_id

    for stage in query.get("stages", []):
        for tag in stage.get("template-tags", []):
            new_id = replace_field_id(tag, tables)

            if new_id is not None:
                tag["field-id"] = new_id

    return query


# ==================================================
# ФИЛЬТРЫ И ПРИВЯЗКИ
# ==================================================

def get_template_tags(dataset_query):
    result = []

    for stage in dataset_query.get("stages", []):
        result.extend(stage.get("template-tags", []))

    return result


def find_tag_for_parameter(mapping, tags, parameters):
    target = mapping.get("target", [])

    old_tag_name = None

    if (
        len(target) >= 2
        and isinstance(target[1], list)
        and len(target[1]) >= 2
    ):
        old_tag_name = target[1][1]

    for tag in tags:
        if tag.get("name") == old_tag_name:
            return tag

    parameter_id = mapping.get("parameter_id")

    parameter = next(
        (
            p for p in parameters
            if p.get("id") == parameter_id
        ),
        None
    )

    if parameter:
        parameter_name = parameter.get("name", "")

        if parameter_name == "Дата":
            for tag in tags:
                if str(
                    tag.get("widget-type", "")
                ).startswith("date/"):
                    return tag

        if parameter_name == "Герой":
            for tag in tags:
                if str(
                    tag.get("widget-type", "")
                ).startswith("string/"):
                    return tag

    raise RuntimeError(
        f"Не удалось найти SQL-фильтр "
        f"для параметра {parameter_id}"
    )


def prepare_mappings(
    mappings,
    card_id,
    dataset_query,
    parameters
):
    tags = get_template_tags(dataset_query)

    result = []

    for mapping in mappings:
        item = copy.deepcopy(mapping)

        tag = find_tag_for_parameter(
            item,
            tags,
            parameters
        )

        item["card_id"] = card_id

        item["target"] = [
            "dimension",
            ["template-tag", tag["name"]],
            {"stage-number": 0}
        ]

        result.append(item)

    return result


# ==================================================
# ПОИСК СУЩЕСТВУЮЩЕГО ДАШБОРДА И КАРТОЧЕК
# ==================================================

def find_dashboard():
    dashboards = get_list(
        api_get("/api/dashboard?f=all")
    )

    for dashboard in dashboards:
        if dashboard.get("name") == DASHBOARD_NAME:
            print(
                f"Найден существующий дашборд: "
                f"ID {dashboard['id']}"
            )
            return dashboard["id"]

    print("Дашборд пока не существует.")
    return None


def get_dashboard_details(dashboard_id):
    return api_get(
        f"/api/dashboard/{dashboard_id}"
    )


def find_existing_cards(existing_dashboard):
    result = {}

    if not existing_dashboard:
        return result

    for dashcard in existing_dashboard.get("dashcards", []):
        card = dashcard.get("card")

        if not isinstance(card, dict):
            continue

        card_id = card.get("id")
        name = card.get("name")

        if card_id is not None and name:
            result[name] = card

    return result


# ==================================================
# СОЗДАНИЕ И ОБНОВЛЕНИЕ SQL-КАРТОЧЕК
# ==================================================

def save_card(item, database_id, tables, existing_cards):
    name = item["name"]

    dataset_query = prepare_dataset_query(
        item["dataset_query"],
        database_id,
        tables
    )

    existing_card = existing_cards.get(name)

    # Сохраняем настройки существующей карточки,
    # если они есть в Metabase.
    visualization_settings = {}

    if existing_card:
        visualization_settings = copy.deepcopy(
            existing_card.get("visualization_settings") or {}
        )

    payload = {
        "name": name,
        "display": item.get("display", "table"),
        "dataset_query": dataset_query,
        "visualization_settings": visualization_settings
    }

    if existing_card:
        card_id = existing_card["id"]

        api_put(
            f"/api/card/{card_id}",
            payload
        )

        print(
            f"Обновлена карточка: {name} "
            f"(ID: {card_id})"
        )

    else:
        created = api_post(
            "/api/card",
            payload
        )

        card_id = created["id"]

        print(
            f"Создана карточка: {name} "
            f"(ID: {card_id})"
        )

        existing_cards[name] = {
            "id": card_id,
            "name": name,
            "visualization_settings": visualization_settings
        }

    return card_id, dataset_query


# ==================================================
# ТЕКСТОВАЯ КАРТОЧКА
# ==================================================

def prepare_text_settings(item):
    settings = copy.deepcopy(
        item.get("visualization_settings", {})
    )

    virtual_card = settings.setdefault(
        "virtual_card",
        {}
    )

    virtual_card.setdefault("name", None)
    virtual_card.setdefault("display", "text")
    virtual_card.setdefault(
        "visualization_settings",
        {}
    )
    virtual_card.setdefault("dataset_query", {})
    virtual_card.setdefault("archived", False)

    return settings


# ==================================================
# СБОРКА DASHCARDS
# ==================================================

def build_dashcards(
    backup,
    database_id,
    tables,
    existing_dashboard,
    existing_cards
):
    old_dashcards = []

    if existing_dashboard:
        old_dashcards = existing_dashboard.get(
            "dashcards", []
        )

    old_dashcards_by_card = {}
    old_text_dashcards = []

    for dashcard in old_dashcards:
        card = dashcard.get("card")

        # У некоторых элементов card отсутствует
        # или не содержит ID. Такие элементы
        # нельзя добавлять в словарь SQL-карточек.
        if isinstance(card, dict):
            card_id = card.get("id")

            if card_id is not None:
                old_dashcards_by_card[card_id] = dashcard

        elif dashcard.get("card_id") is None:
            old_text_dashcards.append(dashcard)

    result = []
    next_id = -1

    parameters = backup.get("parameters", [])

    for item in backup.get("dashcards", []):

        # Текстовая карточка.
        if is_text_card(item):
            text = (
                item.get("text")
                or (item.get("visualization_settings") or {}).get(
                    "text", ""
                )
            )

            old_text = next(
                (
                    card for card in old_text_dashcards
                    if (
                        card.get("visualization_settings") or {}
                    ).get("text") == text
                ),
                None
            )

            dashcard_id = (
                old_text["id"] if old_text else next_id
            )

            if old_text is None:
                next_id -= 1

            text_item = copy.deepcopy(item)
            text_item["text"] = text

            result.append({
                "id": dashcard_id,
                "card_id": None,
                "row": item.get("row", 0),
                "col": item.get("col", 0),
                "size_x": item.get("size_x", 12),
                "size_y": item.get("size_y", 3),
                "parameter_mappings": [],
                "visualization_settings": prepare_text_settings(
                    text_item
                )
            })

            continue

        # Обычный SQL-график.
        card_id, dataset_query = save_card(
            item,
            database_id,
            tables,
            existing_cards
        )

        old_dashcard = old_dashcards_by_card.get(card_id)

        dashcard_id = (
            old_dashcard["id"] if old_dashcard else next_id
        )

        if old_dashcard is None:
            next_id -= 1

        mappings = prepare_mappings(
            item.get("parameter_mappings", []),
            card_id,
            dataset_query,
            parameters
        )

        result.append({
            "id": dashcard_id,
            "card_id": card_id,
            "row": item.get("row", 0),
            "col": item.get("col", 0),
            "size_x": item.get("size_x", 12),
            "size_y": item.get("size_y", 6),
            "parameter_mappings": mappings,
            "visualization_settings": (
                item.get("visualization_settings") or {}
            )
        })

    return result


# ==================================================
# СОЗДАНИЕ И ОБНОВЛЕНИЕ DASHBOARD
# ==================================================

def save_dashboard(backup, dashcards, dashboard_id=None):

    payload = {
        "name": DASHBOARD_NAME,
        "description": backup.get("description"),
        "width": backup.get("width", "fixed"),
        "auto_apply_filters": backup.get(
            "auto_apply_filters", True
        ),
        "parameters": backup.get("parameters", []),
        "dashcards": dashcards
    }

    if dashboard_id:
        api_put(
            f"/api/dashboard/{dashboard_id}",
            payload
        )

        print("\nДашборд обновлён.")

    else:
        created = api_post(
            "/api/dashboard",
            {
                "name": DASHBOARD_NAME,
                "description": backup.get("description"),
                "parameters": backup.get("parameters", [])
            }
        )

        dashboard_id = created["id"]

        api_put(
            f"/api/dashboard/{dashboard_id}",
            payload
        )

        print("\nДашборд создан.")

    print(
        f"Ссылка: {BASE_URL}/dashboard/{dashboard_id}"
    )


# ==================================================
# ПРОВЕРКА БЕЗ ИЗМЕНЕНИЙ
# ==================================================

def dry_run(backup, database_id, tables):
    print("\nПРОВЕРКА РЕЗЕРВНОЙ КОПИИ\n")

    parameters = backup.get("parameters", [])

    graph_count = 0
    text_count = 0

    for item in backup.get("dashcards", []):

        if is_text_card(item):
            text_count += 1
            print("\nТекстовая карточка: найдена")
            continue

        query = prepare_dataset_query(
            item["dataset_query"],
            database_id,
            tables
        )

        tags = get_template_tags(query)

        mappings = prepare_mappings(
            item.get("parameter_mappings", []),
            1,
            query,
            parameters
        )

        graph_count += 1

        print(f"\nГрафик: {item['name']}")
        print(
            "SQL-фильтры:",
            [tag["name"] for tag in tags]
        )
        print(
            "Привязки:",
            [
                mapping["target"][1][1]
                for mapping in mappings
            ]
        )

    print("\nПроверка завершена.")
    print(f"Графиков проверено: {graph_count}")
    print(f"Текстовых блоков: {text_count}")
    print("Metabase не изменялся.")


# ==================================================
# ГЛАВНАЯ ФУНКЦИЯ
# ==================================================

def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Проверить импорт без изменений в Metabase"
    )

    args = parser.parse_args()

    if not BACKUP_FILE.exists():
        raise FileNotFoundError(
            f"Не найден файл {BACKUP_FILE}"
        )

    with BACKUP_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:
        backup = json.load(file)

    print("Импорт:", backup.get("name"))

    database_id = get_database()

    tables = get_database_fields(database_id)

    if args.dry_run:
        dry_run(
            backup,
            database_id,
            tables
        )
        return

    dashboard_id = find_dashboard()

    existing_dashboard = None

    if dashboard_id:
        existing_dashboard = get_dashboard_details(
            dashboard_id
        )

    existing_cards = find_existing_cards(
        existing_dashboard
    )

    dashcards = build_dashcards(
        backup,
        database_id,
        tables,
        existing_dashboard,
        existing_cards
    )

    save_dashboard(
        backup,
        dashcards,
        dashboard_id
    )

    print("\nИмпорт завершён!")


if __name__ == "__main__":
    try:
        main()

    except requests.RequestException as error:
        print("\nОшибка Metabase API:")
        print(error)

        if error.response is not None:
            print(error.response.text)

    except Exception:
        print("\nПодробная ошибка:")
        traceback.print_exc()
