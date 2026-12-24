"""Pengaturan dari environment. Secret tidak pernah disimpan di GitHub."""
import os
import secrets
from pathlib import Path

APP_ENV = os.getenv("APP_ENV", "local")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://etale:etale@localhost:5432/etale")


def _secret_key() -> str:
    value = os.getenv("SECRET_KEY", "")
    if value:
        if len(value) < 32:
            raise RuntimeError("SECRET_KEY minimal 32 karakter")
        return value
    if APP_ENV != "local":
        raise RuntimeError("SECRET_KEY wajib diisi di server")
    # Khusus trial di laptop: dibuat sekali, disimpan di file yang diabaikan git.
    path = Path(os.getenv("SECRET_KEY_FILE", ".secret_key"))
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600)
        path.write_text(secrets.token_urlsafe(48))
    return path.read_text().strip()


SECRET_KEY = _secret_key()
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() != "false"
# Lewati verifikasi 2 langkah, hanya berlaku saat trial di laptop (APP_ENV=local).
MFA_SKIP = APP_ENV == "local" and os.getenv("SKIP_MFA", "").lower() == "true"
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Angka keamanan yang disetujui 23 Desember 2026
PASSWORD_MIN = 8
PASSWORD_MAX = 128
MAX_FAILED = 5
LOCK_MINUTES = 15
SESSION_IDLE_MINUTES = 30
SESSION_MAX_HOURS = 12
CODE_DIGITS = 6
CODE_HOURS = 1
CODE_MAX_ATTEMPTS = 5
MFA_PENDING_MINUTES = 5

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "no-reply@etale.local")
OUTBOX_FILE = os.getenv("OUTBOX_FILE", "outbox.log")
if APP_ENV != "local" and not SMTP_HOST:
    raise RuntimeError("SMTP_HOST wajib diisi di server")

# Media (MAT-03). Tanpa S3_BUCKET, file disimpan di folder MEDIA_DIR.
# Kunci S3 dibaca dari AWS_ACCESS_KEY_ID dan AWS_SECRET_ACCESS_KEY.
MEDIA_DIR = os.getenv("MEDIA_DIR", "media")
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "")  # kosong = AWS; isi untuk penyedia lain
S3_REGION = os.getenv("S3_REGION", "")
