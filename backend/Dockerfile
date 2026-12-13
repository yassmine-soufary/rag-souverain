FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home appuser

COPY --chown=appuser:appuser backend/app ./app

RUN mkdir -p /app/data \
    && chown -R appuser:appuser /app

ENV PYTHONUNBUFFERED=1
ENV PERMISSIONS_DB_PATH=/app/data/permissions.sqlite3

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
