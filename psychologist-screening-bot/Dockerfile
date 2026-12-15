FROM python:3.12-slim
WORKDIR /app
RUN mkdir -p /app/data
COPY bot.py ./bot.py
ENV PYTHONUNBUFFERED=1 \
    STATS_DB_PATH=/app/data/bot_stats.sqlite3 \
    COHORT_HOURS=24 \
    LEAD_RETENTION_DAYS=30
CMD ["python", "bot.py"]
