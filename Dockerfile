FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/data

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN groupadd --system scyth && \
    useradd --system --gid scyth --create-home scyth && \
    mkdir -p /app/data && \
    chown -R scyth:scyth /app

USER scyth

VOLUME ["/app/data"]

CMD ["python", "main.py"]
