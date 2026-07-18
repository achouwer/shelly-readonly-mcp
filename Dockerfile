FROM python:3.12-slim

ARG APP_UID=1000

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN useradd --uid "${APP_UID}" --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data \
    && chown appuser:appuser /data

EXPOSE 3001
USER appuser:appuser
CMD ["shelly-readonly-mcp"]
