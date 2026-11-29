FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MONI_SKIP_DOTENV=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# DB SQLite đặt trên ổ lưu bền gắn vào /data (host phải mount volume vào đây)
ENV PORT=8000 DATABASE_URL=sqlite:////data/moni.db
RUN mkdir -p /data
EXPOSE 8000

# 1 worker: WebSocket và giới hạn tần suất đang giữ trong bộ nhớ tiến trình.
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
