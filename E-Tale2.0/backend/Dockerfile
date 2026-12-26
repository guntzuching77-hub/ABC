FROM python:3.13-slim
# ffmpeg mengompres gambar, audio, dan video (MAT-03); font untuk laporan PDF (RPT-04).
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# CVE-2026-137940 (KEA-071): Pillow 13.0.0 belum punya perbaikan. Modul ImageMath yang bermasalah tidak dipakai, jadi dihapus dari image.
# Hapus baris ini setelah Pillow yang sudah diperbaiki dipasang.
RUN find "$(python -c 'import PIL; print(PIL.__path__[0])')" -name '_imagingmath*' -delete && ! python -c 'from PIL import ImageMath' 2>/dev/null
COPY . .
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
