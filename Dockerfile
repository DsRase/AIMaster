FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY rules ./rules
RUN pip install --no-cache-dir . && useradd --system --uid 10001 --create-home aimaster && mkdir /data && chown aimaster /data
USER aimaster
ENV AIMASTER_DB=/data/aimaster.sqlite3 PYTHONPATH=/app/src
ENTRYPOINT ["aimaster"]
