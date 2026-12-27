# Dota 2 Dashboard

Аналитический проект для сбора, хранения и визуализации статистики матчей Dota 2 на основе OpenDota API.

## О проекте

Проект предназначен для анализа матчей Dota 2. Данные загружаются из OpenDota API с помощью Python, сохраняются в PostgreSQL и используются для построения аналитического дашборда в Metabase.

В базе данных содержится 4900 матчей за период с 21.12.2026 по 27.12.2026 — по 700 матчей за каждый день.

## Используемые технологии

- Python — получение и обработка данных.
- OpenDota API — источник данных о матчах и героях.
- PostgreSQL 16 — хранение данных.
- Docker Compose — запуск PostgreSQL.
- Metabase — визуализация и анализ данных.
- SQL — создание таблиц, представлений и аналитических запросов.
- Git и GitHub — хранение исходного кода проекта.

## Архитектура проекта

Работа проекта состоит из нескольких этапов:

1. Python отправляет запросы к OpenDota API.
2. Полученные данные проверяются и обрабатываются.
3. Информация о матчах и героях сохраняется в PostgreSQL.
4. В PostgreSQL формируются аналитические представления (Views).
5. Metabase подключается к базе данных и отображает результаты в виде графиков.

## Структура проекта

```text
Dota2_dashboard/
│
├── sql/
│   ├── schema.sql
│   └── marts.sql
│
├── src/
│   ├── loader.py
│   ├── check_api.py
│   ├── check_db.py
│   ├── check_pagination.py
│   └── check_save_raw.py
│
├── .env.example
├── .gitignore
├── docker-compose.yml
└── requirements.txt
```

## Структура базы данных

В PostgreSQL используются четыре основные таблицы:

| Таблица | Назначение |
|---|---|
| `matches` | Информация о матчах |
| `heroes` | Справочник героев |
| `match_heroes` | Герои, участвовавшие в матчах, и их стороны |
| `raw_api_responses` | Исходные ответы OpenDota API |

Для аналитики используются четыре представления:

- `hero_statistics` — статистика героев, количество матчей, победы и винрейт.
- `daily_match_duration` — количество матчей и средняя продолжительность по дням.
- `team_winrate` — статистика побед Radiant и Dire.
- `hero_winrate_by_duration` — винрейт героев в зависимости от продолжительности матча.

## Установка и запуск

### 1. Клонирование репозитория

```bash
git clone https://github.com/Tribyna/Dota2_dashboard.git
cd Dota2_dashboard
```

### 2. Создание виртуального окружения

```powershell
python -m venv .venv
```

Активация в Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Установка зависимостей

```powershell
pip install -r requirements.txt
```

### 4. Настройка переменных окружения

Создать файл `.env` на основе примера:

```powershell
Copy-Item .env.example .env
```

Пример содержимого `.env`:

```env
POSTGRES_DB=dota_warehouse
POSTGRES_USER=dota_user
POSTGRES_PASSWORD=your_password
POSTGRES_PORT=5432
```

При необходимости можно изменить пароль на собственный.

### 5. Запуск PostgreSQL

Для запуска контейнера выполнить:

```powershell
docker compose up -d
```

Проверить состояние контейнера:

```powershell
docker ps
```

Данные PostgreSQL сохраняются в Docker Volume `postgres_data` (с префиксом имени проекта Compose).

### 6. Создание таблиц

SQL-структура базы данных находится в файле `sql/schema.sql`.

При первоначальной настройке выполнить его содержимое в базе `dota_warehouse`.

### 7. Загрузка данных

Для загрузки матчей за определённый период используется файл `src/loader.py`.

Пример загрузки:

```powershell
python src/loader.py --start-date 2026-12-21 --end-date 2026-12-27 --target-per-day 700
```

Для загрузки одного дня:

```powershell
python src/loader.py --date 2026-12-27 --target-per-day 700
```

Загрузчик получает данные из OpenDota Explorer, проверяет их и сохраняет в PostgreSQL.

### 8. Создание аналитических представлений

SQL-запросы для создания представлений находятся в `sql/marts.sql`.

Их необходимо выполнить в базе данных после создания таблиц и загрузки данных.

### 9. Запуск Metabase

Для запуска Metabase используется Docker:

```powershell
docker run -d --name dota_metabase -p 3000:3000 -v metabase_data:/metabase-data -e MB_DB_FILE=/metabase-data/metabase.db metabase/metabase:latest
```

После запуска открыть в браузере:

http://localhost:3000

В Metabase необходимо добавить подключение к PostgreSQL:

- Host: `host.docker.internal`
- Port: `5432`
- Database name: `dota_warehouse`
- Username: `dota_user`
- Password: пароль из `.env`

## Аналитический дашборд

В Metabase создан дашборд **Dota 2 Dashboard**, состоящий из пяти визуализаций.

### 1. Hero Popularity

Показывает популярность героев по количеству матчей. В графике отображаются герои, встретившиеся не менее 30 раз.

### 2. Hero Winrate

Отображает процент побед героев на основе сыгранных матчей.

### 3. Team Winrate

Сравнивает показатели Radiant и Dire, включая количество побед и процент побед.

### 4. Daily Match Duration

Показывает среднюю продолжительность матчей по дням.

### 5. Hero Winrate by Match Duration

Отображает винрейт выбранного героя в зависимости от продолжительности матча:

- До 30 минут.
- От 30 до 45 минут.
- Более 45 минут.

### Фильтры дашборда

В дашборде предусмотрены фильтры:

- **Дата** — позволяет выбирать период анализа матчей.
- **Герой** — позволяет выбрать конкретного героя для анализа винрейта по продолжительности матча.

## Хранение данных

PostgreSQL работает в Docker-контейнере, а данные базы сохраняются в отдельном Docker Volume.

Это позволяет сохранить информацию при остановке или пересоздании контейнера.

Настройки подключения и пароли хранятся в `.env`, который исключён из Git с помощью `.gitignore`.

## Автор

GitHub: https://github.com/Tribyna