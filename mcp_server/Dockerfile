FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8081

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mcp_server ./mcp_server

EXPOSE 8081

CMD ["sh", "-c", "uvicorn mcp_server.app:app --host 0.0.0.0 --port ${PORT:-8081}"]
