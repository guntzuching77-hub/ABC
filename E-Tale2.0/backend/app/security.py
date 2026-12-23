import base64
import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from cryptography.fernet import Fernet

from . import config

hasher = PasswordHasher()  # Argon2id
# Dipakai saat akun tidak ada, supaya waktu respons tidak membocorkan keberadaan akun.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def mac(purpose: str, value: str) -> str:
    """HMAC berkunci: kode 6 angka tidak bisa ditebak hanya dari isi database."""
    return hmac.new(config.SECRET_KEY.encode(), f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def numeric_code() -> str:
    return f"{secrets.randbelow(10 ** config.CODE_DIGITS):0{config.CODE_DIGITS}d}"


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(bytes.fromhex(mac("fernet", "mfa"))))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


def normalize_identifier(raw: str) -> tuple[str, str]:
    """('email', alamat) atau ('phone', 62812...)."""
    value = raw.strip()
    if "@" in value:
        return "email", value.lower()
    digits = re.sub(r"\D", "", value)
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return "phone", digits
