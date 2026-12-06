FROM python:3.12.7-slim

WORKDIR /app

COPY pyproject.toml requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

COPY src/ ./src/
COPY config/ ./config/
COPY data/sample/ ./data/sample/

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "market_maker.main", "--mode", "replay", "--data", "data/sample/events.jsonl"]
