"""NTF-03: WhatsApp Business Platform (Cloud API resmi dari Meta).

Pesan yang dimulai oleh aplikasi harus memakai template yang sudah disetujui Meta. Template E-TALE berisi dua isian:
{{1}} judul dan {{2}} isi. Tanpa token, trial di laptop menulis pesan ke OUTBOX_FILE.
"""
import json
import urllib.request

from . import config


def international(phone: str) -> str:
    """0812... menjadi 62812..."""
    digits = "".join(c for c in phone if c.isdigit())
    return "62" + digits[1:] if digits.startswith("0") else digits


def flat(value: str) -> str:
    """Meta menolak isian yang berisi baris baru, tab, atau banyak spasi, dan yang terlalu panjang."""
    return " ".join(value.split())[:900] or "-"


def send(phone: str, title: str, body: str, language: str = "id") -> None:
    if not config.WHATSAPP_TOKEN:  # hanya mungkin saat APP_ENV=local
        with open(config.OUTBOX_FILE, "a", encoding="utf-8") as f:
            f.write(f"--- WhatsApp: {international(phone)}\n{title}: {body}\n\n")
        return
    parameters = [{"type": "text", "text": flat(value)} for value in (title, body)]
    payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": international(phone), "type": "template",
               "template": {"name": config.WHATSAPP_TEMPLATE, "language": {"code": language},
                            "components": [{"type": "body", "parameters": parameters}]}}
    request = urllib.request.Request(
        f"{config.WHATSAPP_URL}/{config.WHATSAPP_VERSION}/{config.WHATSAPP_PHONE_ID}/messages",
        data=json.dumps(payload).encode(), method="POST",
        headers={"Authorization": f"Bearer {config.WHATSAPP_TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()
