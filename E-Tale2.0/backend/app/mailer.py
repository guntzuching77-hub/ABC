import smtplib
import ssl
from email.message import EmailMessage

from . import config


def connect() -> smtplib.SMTP:
    """Selalu terenkripsi, dan sertifikat server email diperiksa. Port 465 memakai TLS sejak awal, port lain memakai STARTTLS."""
    secure = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        smtp = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15, context=secure)
    else:
        smtp = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
    try:
        if config.SMTP_PORT != 465:
            smtp.starttls(context=secure)
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
    except Exception:
        smtp.close()
        raise
    return smtp


def send(to: str, subject: str, body: str) -> None:
    if not config.SMTP_HOST:  # hanya mungkin saat APP_ENV=local
        with open(config.OUTBOX_FILE, "a", encoding="utf-8") as f:
            f.write(f"--- To: {to}\nSubject: {subject}\n\n{body}\n\n")
        return
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = config.SMTP_FROM, to, subject
    message.set_content(body)
    with connect() as smtp:
        smtp.send_message(message)
