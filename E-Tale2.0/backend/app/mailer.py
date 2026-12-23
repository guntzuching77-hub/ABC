import smtplib
from email.message import EmailMessage

from . import config


def send(to: str, subject: str, body: str) -> None:
    if not config.SMTP_HOST:  # hanya mungkin saat APP_ENV=local
        with open(config.OUTBOX_FILE, "a", encoding="utf-8") as f:
            f.write(f"--- To: {to}\nSubject: {subject}\n\n{body}\n\n")
        return
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = config.SMTP_FROM, to, subject
    message.set_content(body)
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
        smtp.starttls()
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(message)
