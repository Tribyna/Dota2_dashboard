# Dota 2 Dashboard

Проект для сбора, хранения и анализа статистики матчей Dota 2. Данные загружаются из OpenDota API, сохраняются в PostgreSQL и анализируются с помощью SQL. Для визуализации используется Metabase.

## 1. Архитектура проекта

Общая схема работы:

**OpenDota API → Python → PostgreSQL → SQL Views → Metabase**

- **OpenDota API** — источник данных о героях и матчах.
- **Python** — получение, обработка и загрузка данных.
- **PostgreSQL 16** — хранение исходных и обработанных данных.
- **RAW-слой** — сохранение ответов API в исходном JSON-формате.
- **SQL Views** — подготовка аналитических данных.
- **Metabase** — создание графиков и интерактивного дашборда.
- **Docker Compose** — запуск PostgreSQL и Metabase.

## 2. Используемые технологии

| Технология | Назначение |
|---|---|
| Python | Загрузка и обработка данных |
| OpenDota API | Получение статистики матчей |
| PostgreSQL 16 | Хранение данных |
| SQL | Создание таблиц и аналитических представлений |
| Docker | Запуск контейнеров |
| Docker Compose | Управление сервисами |
| Metabase | Визуализация данных |
| Git и GitHub | Хранение исходного кода |

## 3. Структура проекта

```text
Dota2_dashboard/
│
├── src/
│   ├── loader.py
│   ├── rebuild_from_raw.py
│   ├── check_api.py
│   ├── check_db.py
│   ├── check_explorer.py
│   ├── check_explorer_batch.py
│   ├── check_pagination.py
│   └── check_save_raw.py
│
├── sql/
│   ├── schema.sql
│   └── marts.sql
│
├── samples/
│   └── raw_explorer_sample.json
│
├── .env.example
├── .gitignore
├── docker-compose.yml
├── requirements.txt
└── Readme.md
```

## 4. Требования

Для запуска проекта необходимы:

- Windows 10/11 или другая совместимая операционная система.
- Установленный Git.
- Python 3.10 или новее.
- Docker Desktop с Docker Compose.
- Доступ к интернету для загрузки данных из OpenDota API.

## 5. Установка проекта

### Шаг 1. Клонирование репозитория

Откройте PowerShell и выполните:

```powershell
git clone https://github.com/Tribyna/Dota2_dashboard.git
cd Dota2_dashboard
```

### Шаг 2. Создание виртуального окружения

```powershell
python -m venv .venv
```

Активация окружения:

```powershell
.\.venv\Scripts\Activate.ps1
```

Если PowerShell блокирует активацию, можно разрешить её для текущего процесса:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

После этого повторите активацию.

### Шаг 3. Установка библиотек

```powershell
pip install -r requirements.txt
```

### Шаг 4. Настройка переменных окружения

Создайте файл `.env` на основе примера:

```powershell
Copy-Item .env.example .env
```

Откройте `.env` и при необходимости измените параметры:

```env
POSTGRES_DB=dota_warehouse
POSTGRES_USER=dota_user
POSTGRES_PASSWORD=change_me
POSTGRES_PORT=5432
```

Вместо `change_me` рекомендуется установить собственный надёжный пароль.

Файл `.env` содержит настройки подключения и не должен загружаться в GitHub.

### Шаг 5. Создание Docker Volumes

Проект использует отдельные Docker Volumes для хранения данных PostgreSQL и Metabase.

Перед первым запуском выполните:

```powershell
docker volume create dota2_dashboard_postgres_data
docker volume create metabase_data
```

Если Volumes уже существуют, Docker сохранит имеющиеся данные.

### Шаг 6. Запуск сервисов

Убедитесь, что Docker Desktop запущен.

Выполните:

```powershell
docker compose up -d
```

Проверить состояние контейнеров:

```powershell
docker ps
```

Должны работать два контейнера:

- `dota_postgres`
- `dota_metabase`

PostgreSQL должен пройти проверку готовности перед запуском Metabase.

## 6. Создание структуры базы данных

После запуска PostgreSQL необходимо создать таблицы.

Выполните из корневой папки проекта:

```powershell
Get-Content .\sql\schema.sql | docker exec -i dota_postgres psql -U dota_user -d dota_warehouse
```

В результате будут созданы основные таблицы:

| Таблица | Назначение |
|---|---|
| `raw_api_responses` | Хранение исходных ответов API в JSONB |
| `heroes` | Информация о героях |
| `matches` | Основная информация о матчах |
| `match_heroes` | Информация об участии героев в матчах |

## 7. Загрузка данных

Для получения данных используется скрипт `src/loader.py`.

Загрузка героев и матчей выполняется автоматически при запуске скрипта.

Для загрузки матчей за период с 21 по 27 декабря 2026 года с целевым количеством 700 матчей в день выполните:

```powershell
python src/loader.py --start-date 2026-12-21 --end-date 2026-12-27 --target-per-day 700
```

Скрипт выполняет следующие действия:

1. Получает информацию о героях из OpenDota API.
2. Сохраняет исходный ответ API в RAW-слой.
3. Загружает и обрабатывает данные о матчах.
4. Сохраняет исходные ответы API.
5. Записывает обработанные данные в PostgreSQL.

В результате первоначальной загрузки в базе данных находится около 4900 матчей.

Фактическое количество загруженных записей может отличаться в зависимости от доступности данных API.

## 8. Создание аналитических представлений

После загрузки данных необходимо создать SQL-представления.

Выполните:

```powershell
Get-Content .\sql\marts.sql | docker exec -i dota_postgres psql -U dota_user -d dota_warehouse
```

Создаются четыре аналитических представления:

| Представление | Назначение |
|---|---|
| `hero_statistics` | Статистика героев и их винрейт |
| `daily_match_duration` | Количество и средняя длительность матчей по дням |
| `team_winrate` | Сравнение побед Radiant и Dire |
| `hero_winrate_by_duration` | Винрейт героев в зависимости от длительности матча |

## 9. Проверка данных

Для проверки количества записей в основных таблицах выполните:

```powershell
docker exec -it dota_postgres psql -U dota_user -d dota_warehouse -c "SELECT 'heroes' AS table_name, COUNT(*) FROM heroes UNION ALL SELECT 'matches', COUNT(*) FROM matches UNION ALL SELECT 'match_heroes', COUNT(*) FROM match_heroes UNION ALL SELECT 'raw_api_responses', COUNT(*) FROM raw_api_responses;"
```

Для проверки аналитических представлений:

```powershell
docker exec -it dota_postgres psql -U dota_user -d dota_warehouse -c "SELECT 'hero_statistics' AS view_name, COUNT(*) AS rows_count FROM hero_statistics UNION ALL SELECT 'daily_match_duration', COUNT(*) FROM daily_match_duration UNION ALL SELECT 'hero_winrate_by_duration', COUNT(*) FROM hero_winrate_by_duration UNION ALL SELECT 'team_winrate', COUNT(*) FROM team_winrate;"
```

## 10. Восстановление данных из RAW

В проекте предусмотрен механизм восстановления обработанных данных из сохранённых ответов API.

Исходные ответы находятся в таблице `raw_api_responses` и хранятся в формате JSONB.

Для восстановления данных выполните:

```powershell
python src/rebuild_from_raw.py
```

Скрипт использует сохранённые RAW-ответы для повторного заполнения нормализованных таблиц.

Для полной очистки нормализованных таблиц перед восстановлением предусмотрен параметр:

```powershell
python src/rebuild_from_raw.py --replace
```

**Важно:**

- RAW-данные при восстановлении сохраняются.
- Восстановление возможно только при наличии соответствующих записей в `raw_api_responses`.
- Файл `samples/raw_explorer_sample.json` содержит пример ответа API и не является полной резервной копией базы данных.
- Для восстановления на другом компьютере необходимо предварительно перенести RAW-данные или резервную копию базы данных.

## 11. Работа с Metabase

После запуска Docker Compose Metabase доступен в браузере:

[http://localhost:3000](http://localhost:3000)

При первоначальной настройке необходимо создать подключение к PostgreSQL.

Параметры подключения:

| Поле | Значение |
|---|---|
| Database type | PostgreSQL |
| Host | `postgres` |
| Port | `5432` |
| Database name | `dota_warehouse` |
| Username | `dota_user` |
| Password | Значение `POSTGRES_PASSWORD` из `.env` |

После подключения можно использовать аналитические представления для создания графиков и дашбордов.

## 12. Хранение данных

Для сохранения данных между перезапусками используются Docker Volumes:

- `dota2_dashboard_postgres_data` — данные PostgreSQL.
- `metabase_data` — настройки и данные Metabase.

Обычный перезапуск контейнеров не удаляет содержимое Volumes.

**Важно:** не используйте `docker compose down -v` и не удаляйте используемые Volumes, если хотите сохранить данные базы и настройки Metabase.

## 13. Основные команды

| Команда | Назначение |
|---|---|
| `docker compose up -d` | Запуск сервисов |
| `docker compose stop` | Остановка сервисов |
| `docker compose start` | Повторный запуск остановленных сервисов |
| `docker compose ps` | Проверка состояния сервисов |
| `docker compose logs` | Просмотр журналов |
| `docker compose down` | Остановка и удаление контейнеров и сети Compose |
| `python src/loader.py --help` | Справка по загрузчику |
| `python src/rebuild_from_raw.py --help` | Справка по восстановлению |

## 14. Репозиторий

Исходный код проекта доступен на GitHub:

https://github.com/Tribyna/Dota2_dashboard

Проект демонстрирует получение данных из внешнего API, их загрузку и хранение в PostgreSQL, использование RAW-слоя для восстановления данных и создание аналитических представлений для дальнейшей визуализации в Metabase.