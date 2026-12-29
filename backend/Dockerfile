FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r factuve && useradd -r -g factuve factuve

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY app ./app
COPY db ./db

RUN mkdir -p /app/data /app/storage_local && chown -R factuve:factuve /app
USER factuve

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
