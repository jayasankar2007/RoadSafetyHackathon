FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
# Migrate, load synthetic demo data (only adds what is missing), then serve.
CMD ["sh", "-c", "alembic upgrade head && python -m app.demo.seed_demo && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
