# One image for the API and the worker (same code, different command).
# Build from the project root:  docker build -f backend/Dockerfile -t t2v-backend .
FROM python:3.12-slim

# ffmpeg = video assembly, DejaVu = fonts for the renderer (no Arial on Linux), tesseract = OCR for screenshots
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core tesseract-ocr curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY text2video text2video
COPY download_models.py ./
COPY backend backend

ENV PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////data/app.db \
    STORAGE_DIR=/data/storage \
    MODELS_DIR=/app/models
RUN useradd --create-home app && mkdir -p /data /app/models && chown -R app /data /app/models
USER app
EXPOSE 8000

# API (default). The worker service runs:  python -m backend.worker
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
