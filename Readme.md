# Dota 2 Dashboard

Учебный проект для сбора, хранения и анализа статистики публичных матчей Dota 2.

Данные получаются из OpenDota API, сохраняются в PostgreSQL и отображаются в Metabase.

## 1. Используемые технологии

- Python — загрузка и обработка данных.
- OpenDota API — источник данных.
- PostgreSQL — хранение данных.
- Docker Compose — запуск сервисов.
- Metabase — создание графиков и дашборда.

## 2. Назначение проекта

Проект предназначен для прохождения полного цикла работы с данными:

1. Получение справочника героев из OpenDota API.
2. Загрузка публичных матчей с использованием пагинации.
3. Сохранение исходных ответов API в формате JSONB.
4. Нормализация данных в таблицы PostgreSQL.
5. Построение аналитических SQL-представлений.
6. Визуализация результатов в Metabase.

Целевой объём загрузки — от 3000 до 5000 матчей.

В текущей базе содержится 4900 матчей и 128 героев.

Для анализа используются матчи со следующими параметрами:

- `lobby_type = 7`;
- `game_mode = 22`;
- продолжительность больше нуля;
- пять героев на каждой стороне.

## 3. Структура проекта

```text
Dota2_dashboard/
│
├── src/
│   ├── loader.py
│   └── rebuild_from_raw.py
│
├── sql/
│   ├── schema.sql
│   └── marts.sql
│
├── backups/
│   └── metabase_dashboard.json
│
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── Readme.md
```

## 4. Подготовка к запуску

Необходимые программы:

- Docker Desktop;
- Git.

Склонируйте репозиторий:

```bash
git clone https://github.com/Tribyna/Dota2_dashboard.git
cd Dota2_dashboard
```

Создайте файл `.env` на основе `.env.example`.

В Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Откройте `.env` и измените пароль PostgreSQL:

```dotenv
POSTGRES_DB=dota_warehouse
POSTGRES_USER=dota_user
POSTGRES_PASSWORD=your_password
POSTGRES_PORT=5432
```

Используйте собственный пароль вместо `your_password`.

Файл `.env` не нужно загружать в Git.

## 5. Запуск проекта

Запустите Docker Desktop.

В папке проекта выполните:

```bash
docker compose up --build -d
```

Docker Compose запускает:

1. PostgreSQL;
2. загрузчик данных;
3. создание аналитических представлений;
4. Metabase.

Посмотреть состояние контейнеров:

```bash
docker compose ps -a
```

Посмотреть журнал загрузчика:

```bash
docker compose logs -f loader
```

Открыть Metabase:

http://localhost:3000

При первом запуске Metabase предложит создать учётную запись администратора.

## 6. Подключение PostgreSQL в Metabase

При первом входе добавьте новую базу данных.

Тип базы данных: PostgreSQL.

Параметры подключения:

| Поле | Значение |
|---|---|
| Название | Dota Warehouse |
| Host | postgres |
| Port | 5432 |
| Database name | значение POSTGRES_DB из .env |
| Username | значение POSTGRES_USER из .env |
| Password | значение POSTGRES_PASSWORD из .env |
| SSL | Disabled |

Внутри Docker для подключения используется адрес `postgres`, а не `localhost`.

## 7. Структура базы данных

### raw_api_responses

Хранит исходные ответы OpenDota API в формате JSONB.

Основные поля:

- `id` — идентификатор записи;
- `endpoint` — адрес API;
- `response_data` — исходный JSON;
- `loaded_at` — дата загрузки.

RAW-данные не удаляются при обычной загрузке и используются для восстановления нормализованных таблиц без повторного обращения к API.

### heroes

Справочник героев:

- `hero_id` — идентификатор героя;
- `localized_name` — название героя.

### matches

Основная таблица матчей:

- `match_id` — идентификатор матча;
- `start_time` — дата и время начала;
- `duration` — продолжительность в секундах;
- `radiant_win` — победа Radiant;
- `avg_rank_tier` — средний ранг матча.

### match_heroes

Связь матчей с героями:

- `match_id` — идентификатор матча;
- `hero_id` — идентификатор героя;
- `side` — сторона Radiant или Dire.

## 8. Аналитические представления

SQL-представления создаются из файла `sql/marts.sql`.

| Представление | Назначение |
|---|---|
| `hero_statistics` | Матчи, победы и винрейт героев по дням |
| `daily_match_duration` | Средняя длительность матчей по дням |
| `team_winrate` | Статистика побед Radiant и Dire |
| `hero_winrate_by_duration` | Винрейт героев по длительности матчей |

Для анализа популярности и винрейта героев в соответствующих запросах дашборда используется ограничение: не менее 30 матчей за выбранный период.

Продолжительность матчей разделяется на три категории:

- до 30 минут;
- от 30 до 45 минут;
- более 45 минут.

## 9. Дашборд Metabase

Дашборд содержит пять графиков:

1. **Hero Popularity** — популярность героев по количеству сыгранных матчей.
2. **Hero Winrate** — винрейт героев.
3. **Team Winrate** — сравнение побед Radiant и Dire.
4. **Hero Winrate by Match Duration** — винрейт героев в зависимости от продолжительности матча.
5. **Daily Match Duration** — изменение средней длительности матчей по дням.

Для графиков используется общий фильтр по дате. Дополнительно предусмотрен фильтр по герою для анализа винрейта в зависимости от продолжительности матча.

## 10. Вопросы для анализа данных

При разработке дашборда были сформулированы три аналитических вопроса.

### Вопрос 1. Какие герои наиболее популярны и какие из них имеют наибольший винрейт?

Для ответа используются графики Hero Popularity и Hero Winrate.

По ним можно определить, какие герои чаще всего встречаются в матчах, а также сравнить процент побед. В анализ включаются герои, сыгравшие не менее 30 матчей за выбранный период.

### Вопрос 2. Какая сторона — Radiant или Dire — чаще побеждает?

Для ответа используется график Team Winrate.

Он позволяет сравнить количество матчей и процент побед обеих сторон. На основании полученных значений можно определить, существует ли преимущество одной из сторон в рассматриваемой выборке.

### Вопрос 3. Как продолжительность матча влияет на винрейт героев?

Для ответа используется график Hero Winrate by Match Duration.

Он позволяет сравнить результаты героев в коротких, средних и длинных матчах. С помощью фильтра по герою можно отдельно рассмотреть статистику выбранного персонажа.

Дополнительно график Daily Match Duration позволяет изучить изменение средней продолжительности матчей по дням.

## 11. SQL-запросы для получения числовых результатов

Следующие запросы позволяют получить фактические показатели из PostgreSQL для подготовки итоговых выводов.

### 11.1. Популярность и винрейт героев

```sql
SELECT
    h.localized_name AS hero,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (
        WHERE
            (mh.side = 'radiant' AND m.radiant_win = TRUE)
            OR
            (mh.side = 'dire' AND m.radiant_win = FALSE)
    ) AS wins,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE
                (mh.side = 'radiant' AND m.radiant_win = TRUE)
                OR
                (mh.side = 'dire' AND m.radiant_win = FALSE)
        ) / COUNT(*),
        2
    ) AS winrate
FROM match_heroes mh
JOIN matches m ON m.match_id = mh.match_id
JOIN heroes h ON h.hero_id = mh.hero_id
GROUP BY h.localized_name
HAVING COUNT(*) >= 30
ORDER BY matches_played DESC
LIMIT 10;
```

Запрос показывает десять наиболее популярных героев, количество их матчей, побед и винрейт.

### 11.2. Сравнение Radiant и Dire

```sql
SELECT
    team,
    COUNT(*) AS matches_played,
    COUNT(*) FILTER (WHERE won) AS wins,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE won) / COUNT(*),
        2
    ) AS winrate
FROM (
    SELECT
        'Radiant' AS team,
        radiant_win AS won
    FROM matches

    UNION ALL

    SELECT
        'Dire' AS team,
        NOT radiant_win AS won
    FROM matches
) AS teams
GROUP BY team
ORDER BY team;
```

Запрос показывает количество побед и винрейт каждой стороны.

### 11.3. Винрейт героев в зависимости от длительности матча

```sql
WITH hero_totals AS (
    SELECT
        hero_id,
        COUNT(*) AS total_matches
    FROM match_heroes
    GROUP BY hero_id
    HAVING COUNT(*) >= 30
)
SELECT
    h.localized_name AS hero,
    CASE
        WHEN m.duration < 1800 THEN 'До 30 минут'
        WHEN m.duration <= 2700 THEN '30–45 минут'
        ELSE 'Более 45 минут'
    END AS duration_range,
    COUNT(*) AS matches_played,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE
                (mh.side = 'radiant' AND m.radiant_win = TRUE)
                OR
                (mh.side = 'dire' AND m.radiant_win = FALSE)
        ) / COUNT(*),
        2
    ) AS winrate
FROM match_heroes mh
JOIN matches m ON m.match_id = mh.match_id
JOIN heroes h ON h.hero_id = mh.hero_id
JOIN hero_totals ht ON ht.hero_id = mh.hero_id
GROUP BY
    h.localized_name,
    duration_range
ORDER BY
    h.localized_name,
    duration_range;
```

Запрос позволяет сравнить винрейт героев в разных категориях продолжительности матчей. В выборку включаются герои, сыгравшие не менее 30 матчей в целом.

## 12. Восстановление данных из RAW

Для повторного построения нормализованных таблиц без обращения к API выполните:

```bash
docker compose run --rm loader python src/rebuild_from_raw.py
```

Команда читает сохранённые ответы API и восстанавливает таблицы `heroes`, `matches` и `match_heroes`.

Для полной замены нормализованных таблиц предусмотрен дополнительный параметр:

```bash
docker compose run --rm loader python src/rebuild_from_raw.py --replace
```

Не используйте `--replace` без необходимости.

Таблица `raw_api_responses` при восстановлении не очищается.

## 13. Основные команды Docker

| Команда | Назначение |
|---|---|
| `docker compose up --build -d` | Сборка и запуск |
| `docker compose ps -a` | Состояние контейнеров |
| `docker compose logs -f loader` | Журнал загрузчика |
| `docker compose logs` | Общие журналы |
| `docker compose stop` | Остановка |
| `docker compose start` | Повторный запуск |
| `docker compose down` | Остановка и удаление контейнеров |

Не используйте `docker compose down -v`, если необходимо сохранить данные PostgreSQL и настройки Metabase.

## 14. Резервная копия дашборда

В папке `backups` хранится JSON-файл с экспортированными настройками дашборда.

Он предназначен для сохранения конфигурации визуализаций. При переносе между экземплярами Metabase может потребоваться настройка подключения к базе данных и привязок фильтров.

## 15. Итог

В результате выполнения проекта реализован полный процесс работы с данными Dota 2: получение информации из открытого API, сохранение исходных ответов, нормализация данных в PostgreSQL, построение аналитических представлений и визуализация результатов в Metabase.

В текущей базе содержится 4900 матчей и 128 героев. Проверка связей показала, что каждый матч содержит десять героев. Также была проверена возможность восстановления всех 4900 матчей из сохранённых RAW-данных без обращения к API.

Созданный дашборд включает пять графиков и общий фильтр по дате. Он позволяет исследовать популярность и винрейт героев, сравнивать стороны Radiant и Dire, а также анализировать зависимость результатов героев от продолжительности матчей.

Числовые результаты трёх аналитических вопросов заполняются по результатам выполнения SQL-запросов из раздела 11.