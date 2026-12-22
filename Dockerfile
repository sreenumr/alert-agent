FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Run as a non-root user; SQLite files go to a volume
RUN useradd --create-home appuser && mkdir -p /data && chown appuser /data
USER appuser

ENV DATA_DIR=/data LLM_PROVIDER=mock
VOLUME ["/data"]
EXPOSE 8000

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]