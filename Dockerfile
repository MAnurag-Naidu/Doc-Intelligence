FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src/ src/
COPY static/ static/
COPY app.py .

# Bake the PaddleOCR models into the image so cold starts don't download them
RUN python -c "from src.ocr import get_ocr; get_ocr()"

CMD exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}
