
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("METABASE_URL")
API_KEY = os.getenv("METABASE_API_KEY")
DASHBOARD_ID = 2

if not BASE_URL or not API_KEY:
    raise ValueError("Не найдены METABASE_URL или METABASE_API_KEY в .env")

headers = {
    "X-API-KEY": API_KEY
}

response = requests.get(
    f"{BASE_URL}/api/dashboard/{DASHBOARD_ID}",
    headers=headers,
    timeout=30
)
response.raise_for_status()

dashboard = response.json()

# Убираем личные данные и технические поля,
# которые не нужны для восстановления дашборда.
export_data = {
    "name": dashboard["name"],
    "description": dashboard.get("description"),
    "width": dashboard.get("width"),
    "auto_apply_filters": dashboard.get("auto_apply_filters", True),
    "parameters": dashboard.get("parameters", []),
    "dashcards": []
}

for item in dashboard.get("dashcards", []):
    card = item.get("card")

    if card is None:
        export_data["dashcards"].append({
            "type": "text",
            "row": item.get("row"),
            "col": item.get("col"),
            "size_x": item.get("size_x"),
            "size_y": item.get("size_y"),
            "text": item.get("visualization_settings", {}).get("text", "")
        })
        continue

    export_data["dashcards"].append({
        "name": card.get("name"),
        "display": card.get("display"),
        "dataset_query": card.get("dataset_query"),
        "visualization_settings": item.get("visualization_settings"),
        "parameter_mappings": item.get("parameter_mappings", []),
        "row": item.get("row"),
        "col": item.get("col"),
        "size_x": item.get("size_x"),
        "size_y": item.get("size_y")
    })

output_dir = Path("backups")
output_dir.mkdir(exist_ok=True)

output_file = output_dir / "metabase_dashboard.json"

with output_file.open("w", encoding="utf-8") as file:
    json.dump(export_data, file, ensure_ascii=False, indent=4)

print(f"Экспорт завершён: {output_file}")
print(f"Карточек экспортировано: {len(export_data['dashcards'])}")
