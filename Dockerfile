FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 autopilot \
    && useradd --system --uid 10001 --gid autopilot --create-home autopilot

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[service,voice,youtube]" \
    && mkdir -p /app/data \
    && chown -R autopilot:autopilot /app

USER autopilot
EXPOSE 8000
VOLUME ["/app/data"]
CMD ["autopilot-api"]
