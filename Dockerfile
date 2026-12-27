
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY sql/ ./sql/
COPY backups/ ./backups/

CMD ["python", "src/loader.py", "--start-date", "2026-12-21", "--end-date", "2026-12-27", "--target-per-day", "700"]
