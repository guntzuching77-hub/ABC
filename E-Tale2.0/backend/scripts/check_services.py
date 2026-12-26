"""Periksa layanan luar setelah kuncinya diisi: python -m scripts.check_services [--email alamat] [--wa nomor]

Tanpa pilihan, tidak ada email atau WhatsApp yang dikirim. Pemeriksaan Claude dan Azure memakai satu contoh kecil, jadi ada biaya kecil.
Isi kunci tidak pernah ditampilkan.
"""
import argparse
import io
import json
import sys
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

from sqlalchemy import text

from app import config, mailer, providers, whatsapp
from app.adaptive import params
from app.db import SessionLocal

EMPTY = "belum diisi"


def database(_):
    with SessionLocal() as db:
        return f"versi {db.scalar(text('SELECT version_num FROM alembic_version'))}"


def email(choice):
    if not config.SMTP_HOST:
        return EMPTY
    if choice.email:
        mailer.send(choice.email, "E-TALE: percobaan email", "Email dari E-TALE sudah berfungsi.")
        return f"dikirim ke {choice.email}, periksa kotak masuk dan spam"
    with mailer.connect() as smtp:
        smtp.noop()
    return "bisa masuk; tambah --email untuk mencoba mengirim"


def whatsapp_(choice):
    if not (config.WHATSAPP_TOKEN and config.WHATSAPP_PHONE_ID):
        return EMPTY
    if choice.wa:
        whatsapp.send(choice.wa, "Percobaan", "WhatsApp dari E-TALE sudah berfungsi.")
        return "diterima Meta, periksa HP penerima"
    request = urllib.request.Request(f"{config.WHATSAPP_URL}/{config.WHATSAPP_VERSION}/{config.WHATSAPP_PHONE_ID}?fields=verified_name",
                                     headers={"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return f"nomor {json.load(response).get('verified_name', '')}; tambah --wa untuk mencoba template"


def writing(_):
    if config.WRITING_PROVIDER != "claude":
        return EMPTY
    name, scores, _ = providers.writing({"prompt": "Write two sentences about your school.", "data": {}},
                                        "My school is big. I likes my teacher.", params.DEFAULTS["writing"])
    return f"{name}: " + ", ".join(f"{k} {v['score']}" for k, v in scores.items())


def speaking(_):
    if config.SPEAKING_PROVIDER != "azure":
        return EMPTY
    sound = io.BytesIO()
    with wave.open(sound, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(32000))
    return f"menjawab: {providers.azure(sound.getvalue()).get('RecognitionStatus')} (contohnya hening, jadi belum ada nilai)"


def media(_):
    if not config.S3_BUCKET:
        return f"disk server ({config.MEDIA_DIR})"
    from app.storage import storage
    with tempfile.TemporaryDirectory() as folder:
        sent, back = Path(folder) / "a", Path(folder) / "b"
        sent.write_text("E-TALE")
        storage.put("pemeriksaan/etale.txt", sent, "text/plain")
        storage.fetch("pemeriksaan/etale.txt", back)
        if back.read_text() != "E-TALE":
            raise RuntimeError("isi berbeda")
    return "bisa menulis dan membaca"


def reason(problem: Exception) -> str:
    if isinstance(problem, urllib.error.HTTPError):
        return f"HTTP {problem.code} {problem.read(400).decode(errors='replace')}"
    return f"{type(problem).__name__}: {problem}"[:400]


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Periksa layanan luar E-TALE")
    parser.add_argument("--email", help="kirim satu email percobaan ke alamat ini")
    parser.add_argument("--wa", help="kirim satu WhatsApp percobaan ke nomor ini")
    choice, failed = parser.parse_args(arguments), 0
    for name, test in (("Database", database), ("Email", email), ("WhatsApp", whatsapp_), ("Nilai essay", writing),
                       ("Nilai suara", speaking), ("Media", media)):
        try:
            result = test(choice)
            print(f"{'KOSONG' if result == EMPTY else 'BAIK':7}{name}: {result}")
        except Exception as problem:  # satu layanan gagal, yang lain tetap diperiksa
            failed += 1
            print(f"{'GAGAL':7}{name}: {reason(problem)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
