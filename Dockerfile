# Image dasar yang relatif minimal
FROM python:3.12-slim

# Variabel lingkungan dasar (BUKAN secret)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/app/data/glowup.db

WORKDIR /app

# Install dependency lebih dulu agar layer cache efisien
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Salin source code
COPY app.py .
COPY templates/ templates/
COPY static/ static/

# Buat user non-root dan folder data yang bisa ditulis
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

# Jalankan sebagai non-root
USER appuser

EXPOSE 5000

# Secret (SECRET_KEY, ADMIN_PASSWORD, USER_PASSWORD) diberikan saat docker run
# --preload: aplikasi dimuat sekali (init_db tidak balapan antar worker)
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
