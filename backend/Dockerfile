FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

RUN groupadd --system app && useradd --system --gid app --create-home app
COPY . .
RUN chown -R app:app /app && chmod 755 /app/start.sh

USER app

EXPOSE 8000

ENTRYPOINT ["/app/start.sh"]
