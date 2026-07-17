FROM python:3.11-slim

WORKDIR /app

# deps first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# build the synthetic DB into the image (deterministic, no real data)
RUN python data/seed_db.py

EXPOSE 8000

# Render/most PaaS inject $PORT; default to 8000 locally
CMD ["sh", "-c", "uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
