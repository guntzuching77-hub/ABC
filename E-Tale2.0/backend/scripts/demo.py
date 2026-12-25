"""Isi CONTOH untuk Sprint 6 sampai 10, memakai akun contoh dari seed. Jalankan: python -m scripts.demo

Tidak mengganti password dan aman dijalankan berulang (berhenti bila contohnya sudah ada).
Semua langkah lewat API yang sama dengan layar, jadi aturan dan log ikut berlaku."""
import io
import subprocess
import sys
from datetime import date, datetime, time

from fastapi import Response
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import or_, select, update

from app import clock, config, deps, security
from app.db import SessionLocal
from app.main import app
from app.models import ClassTeacher, Foundation, LoginSession, School, SchoolClass, User, now
from app.models_billing import LicenseSpan, Plan, Subscription


class Actor(TestClient):
    """Bertindak sebagai satu akun contoh, dengan sesi sementara."""

    def __init__(self, email: str):
        super().__init__(app)
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                sys.exit(f"Akun {email} belum ada. Jalankan scripts.seed dulu.")
            self.user_id, response = user.id, Response()
            deps.create_session(db, response, user)
            db.commit()
            for header in response.headers.getlist("set-cookie"):
                name, _, value = header.partition(";")[0].partition("=")
                if value.strip('"'):
                    self.cookies.set(name, value)
        self.token = self.cookies[deps.SESSION_COOKIE]

    def call(self, method: str, path: str, json=None, **extra):
        csrf = self.get("/auth/csrf").json()["csrf_token"]
        answer = self.request(method, path, json=json, headers={"x-csrf-token": csrf}, **extra)
        if answer.status_code >= 400:
            raise RuntimeError(f"{method} {path}: {answer.status_code} {answer.text}")
        return answer.json() if answer.content else None

    def logout(self):
        with SessionLocal() as db:
            db.execute(update(LoginSession).where(LoginSession.token_hash == security.sha256(self.token)).values(revoked_at=now()))
            db.commit()


def ffmpeg(*args) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", *args, "pipe:1"], capture_output=True, check=True).stdout


def picture() -> bytes:
    image = Image.new("RGB", (960, 540), "#fff4d6")
    draw = ImageDraw.Draw(image)
    draw.ellipse((90, 70, 230, 210), fill="#ffb703")
    draw.rectangle((0, 420, 960, 540), fill="#8ecae6")
    draw.rectangle((520, 230, 800, 430), fill="#fb8500")
    draw.polygon([(490, 230), (660, 110), (830, 230)], fill="#9d3c1f")
    draw.rectangle((630, 320, 700, 430), fill="#5c2a14")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def billing(admin: Actor, start: date):
    with SessionLocal() as db:
        schools = {s.code: s.id for s in db.scalars(select(School).where(School.code.in_(["CONTOH", "CONTOH2"])))}
        foundation = db.scalar(select(Foundation.id).where(Foundation.code == "CONTOH"))
        # Akun contoh baru dibuat hari ini; dimundurkan supaya bulan lalu punya tagihan.
        for column in (LicenseSpan.school_id.in_(schools.values()), LicenseSpan.foundation_id == foundation):
            db.execute(update(LicenseSpan).where(column, LicenseSpan.ended_at.is_(None), LicenseSpan.user_id.in_(
                select(User.id).where(or_(User.email.like("%@example.test"), User.phone.like("62812000000%")))),
                LicenseSpan.started_at > datetime.combine(start, time(), clock.WIB)).values(
                    started_at=datetime.combine(start, time(), clock.WIB)))
        subscribed = db.scalar(select(Subscription.id).where(or_(Subscription.foundation_id == foundation,
                                                                 Subscription.school_id.in_(schools.values()))))
        db.commit()
    day = start.isoformat()
    plan = admin.call("POST", "/plans", {"code": "CONTOH", "name": "Paket Contoh", "description": "Harga contoh, bukan harga jual", "quota": 100})
    admin.call("POST", "/rates", {"kind": "subscription", "plan_id": plan["id"], "cycle": "monthly", "price": 15000, "valid_from": day})
    admin.call("POST", "/rates", {"kind": "subscription", "plan_id": plan["id"], "cycle": "yearly", "price": 12500, "valid_from": day})
    admin.call("POST", "/rates", {"kind": "learning", "item": "complete", "cycle": "monthly", "price": 100000, "valid_from": day})
    current = admin.get("/billing/settings").json()
    if not current["bank_account"]:
        admin.call("PATCH", "/billing/settings", {"bank_name": "Bank Contoh", "bank_account": "000-000-0000",
                                                  "bank_holder": "Rekening Contoh", "due_days": current["due_days"]})
    if not admin.get("/commissions").json():
        admin.call("POST", "/commissions", {"kind": "learning", "system_pct": 70, "school_pct": 30, "valid_from": day})
        admin.call("POST", "/commissions", {"kind": "material", "system_pct": 30, "school_pct": 20, "valid_from": day})
    if not subscribed:
        admin.call("POST", "/subscriptions", {"plan_id": plan["id"], "cycle": "monthly", "students_paid_by": "parent",
                                              "started_on": day, "foundation_id": str(foundation)})
    return schools


def objectives(admin: Actor) -> dict[str, str]:
    """Tujuan belajar pertama tiap skill dari daftar awal."""
    found = {}
    for row in admin.get("/objectives").json():
        found.setdefault(row["skill"], row["id"])
    return found


def attach(actor: Actor, name: str, content: bytes, **fields) -> str:
    return actor.call("POST", "/media", files={"file": (name, content)}, data=fields)["id"]


def materials(admin: Actor, creator: Actor, goals: dict[str, str]):
    def write(actor, title, skill, blocks, price=0, media=()):
        data = {"title": title, "objective_id": goals[skill], "difficulty": 2, "summary": "Materi contoh", "price": price, "content": blocks}
        row = actor.call("POST", "/materials", data)
        for kind, name, content, caption in media:
            blocks.append({"type": kind, "media_id": attach(actor, name, content, kind=kind, material_id=row["id"]), "caption": caption})
        actor.call("PATCH", f"/materials/{row['id']}", data)
        actor.call("POST", f"/materials/{row['id']}/submit")
        admin.call("POST", f"/materials/{row['id']}/approve", {"publish": True})
        return row["id"]

    tone = ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-f", "mp3")
    clip = ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=4", "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "libx264",
                  "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "frag_keyframe+empty_moov", "-f", "mp4")
    daily = write(admin, "My Daily Routine", "reading", [
        {"type": "heading", "text": "In the morning"},
        {"type": "text", "text": "I wake up at six o'clock. I take a shower and have breakfast with my family. Then I walk to school with my sister."},
    ], media=[("image", "rumah.png", picture(), "My house"), ("audio", "suara.mp3", tone, "Suara contoh"), ("video", "video.mp4", clip, "Video contoh")])
    admin.call("POST", f"/materials/{daily}/flags", {"is_standard": True})
    pack = [write(admin, title, skill, [{"type": "text", "text": text}]) for title, skill, text in (
        ("Simple Present Tense", "grammar", "We use the simple present for habits.\n\nI play football. She plays football."),
        ("Words at School", "vocabulary", "book, pencil, ruler, desk, blackboard, teacher, classmate"))]
    admin.call("POST", "/products", {"code": "CONTOH", "name": "Paket Dasar", "description": "Produk contoh", "model": "school",
                                     "price": 250000, "is_promoted": True, "material_ids": pack})
    profile = creator.get("/creators/me").json()
    if profile["status"] != "approved":
        creator.call("PATCH", "/creators/me", {"display_name": "Studio Contoh", "kind": "writer", "bank_name": "Bank Contoh",
                                               "bank_account": "111-111-1111", "bank_holder": "Studio Contoh"})
        admin.call("POST", f"/creators/{creator.user_id}/approve")
    write(creator, "A Trip to the Beach", "reading", [{"type": "text", "text": "Last holiday we went to the beach. The sand was white and the water was warm."}], price=20000)


QUESTIONS = [
    ("reading", "multiple_choice", "I wake up at six o'clock. When does the writer wake up?", {"options": ["At five", "At six", "At seven", "At eight"], "correct": 1}),
    ("reading", "true_false", "\"She walks to school with her brother.\" She goes to school alone.", {"correct": False}),
    ("reading", "match", "Match the words.", {"pairs": [["morning", "pagi"], ["night", "malam"], ["today", "hari ini"]]}),
    ("grammar", "fill", "She ___ to school every day. They ___ football.", {"blanks": [["goes", "walks"], ["play"]]}),
    ("grammar", "order", "Make a sentence.", {"words": ["She", "is", "my", "English teacher"]}),
    ("grammar", "multiple_choice", "He ___ breakfast at 6.30.", {"options": ["have", "has", "having"], "correct": 1}),
    ("listening", "multiple_choice", "Listen. What do you hear?", {"options": ["A tone", "A dog", "A song"], "correct": 0}),
    ("writing", "essay", "Write about your morning.", {"guide": "Urutan kegiatan jelas, simple present benar", "max_words": 100}),
    ("speaking", "recording", "Introduce yourself in English.", {"guide": "Nama, umur, hobi", "max_seconds": 60}),
]


def questions(admin: Actor, goals: dict[str, str]):
    tone = ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:duration=2", "-f", "mp3")
    for skill, kind, prompt, data in QUESTIONS:
        body = {"kind": kind, "objective_id": goals[skill], "difficulty": 2, "prompt": prompt, "data": data}
        row = admin.call("POST", "/questions", body)
        if skill == "listening":
            admin.call("PATCH", f"/questions/{row['id']}", {**body, "media_id": attach(admin, "nada.mp3", tone, kind="audio", question_id=row["id"])})
        admin.call("POST", f"/questions/{row['id']}/submit")


def classroom() -> SchoolClass | None:
    """Kelas yang diajar guru contoh di Sekolah Contoh, apa pun nama kelasnya."""
    with SessionLocal() as db:
        return db.scalar(select(SchoolClass).join(School, School.id == SchoolClass.school_id).join(ClassTeacher, ClassTeacher.class_id == SchoolClass.id)
                         .join(User, User.id == ClassTeacher.user_id)
                         .where(School.code == "CONTOH", User.email == "guru@example.test", ClassTeacher.ended_at.is_(None))
                         .order_by(SchoolClass.name).limit(1))


def assessment(teacher: Actor, school):
    teacher.call("POST", "/auth/switch-school", {"school_id": str(school)})
    room = classroom()
    if not room:
        return print("Kelas contoh tidak ditemukan, jadi assessment contoh dilewati.")
    level = {"min_difficulty": 1, "max_difficulty": 5}
    row = teacher.call("POST", "/assessments", {"title": "Latihan Unit 1", "note": "Kerjakan dengan tenang.", "class_ids": [str(room.id)], "sections": [
        {"skill": "reading", "minutes": 10, "count": 3, **level}, {"skill": "grammar", "minutes": 10, "count": 3, **level},
        {"skill": "writing", "minutes": 15, "count": 1, **level}]})
    teacher.call("POST", f"/assessments/{row['id']}/status", {"status": "open"})


def demo():
    with SessionLocal() as db:
        if db.scalar(select(Plan.id).where(Plan.code == "CONTOH")):
            return print("Isi contoh sudah ada.")
    today = clock.today()
    month = clock.add_months(today, -1)
    admin, creator, teacher = Actor("superadmin@example.test"), Actor("pembuat@example.test"), Actor("guru@example.test")
    try:
        schools = billing(admin, month)
        goals = objectives(admin)
        questions(admin, goals)
        assessment(teacher, schools["CONTOH"])
        admin.call("POST", "/billing/run", {"month": month.isoformat()[:7]})
        materials(admin, creator, goals)
    finally:
        for actor in (admin, creator, teacher):
            actor.logout()
    print("Isi contoh selesai dibuat.")


if __name__ == "__main__":
    if config.APP_ENV != "local":
        sys.exit("Isi contoh hanya untuk APP_ENV=local")
    demo()
