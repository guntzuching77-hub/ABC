"""Menu Tanya Jawab: pertanyaan umum per role, pertanyaan pengguna, dan jawaban Super Admin."""
import runpy
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import insert, select

from app.db import SessionLocal
from app.models import AuditLog
from app.models_learning import Notification
from app.models_qna import Faq

from .test_rbac import send, signin

FAQ = {"roles": ["teacher"], "question_id": "Pertanyaan khusus guru?", "answer_id": "Jawaban khusus guru."}


@pytest.fixture
def starting(users):
    """Isi awal dari migrasi; fixture users mengosongkannya bersama tabel user."""
    rows = runpy.run_path(str(Path(__file__).parents[1] / "alembic/versions/0014_tanya_jawab.py"))["FAQS"]
    with SessionLocal() as db:
        db.execute(insert(Faq), [{"id": uuid4(), "roles": r[0], "question_id": r[1], "question_en": r[2], "answer_id": r[3], "answer_en": r[4]} for r in rows])
        db.commit()


def texts(client):
    return [f["question"][0] for f in client.get("/qna").json()]


def notes(user_id, kind):
    with SessionLocal() as db:
        return db.scalars(select(Notification).where(Notification.user_id == user_id, Notification.kind == kind)).all()


@pytest.mark.parametrize("who", ["guru@example.test", "siswa.a@example.test", "081200000002", "admin@example.test", "kepsek@example.test",
                                 "foundation@example.test", "pembuat@example.test"])
def test_starting_faqs_for_every_role(client, starting, who):
    client.login(who)
    rows = client.get("/qna").json()
    assert len(rows) >= 6 and all(len(set(r["question"])) == 2 and len(set(r["answer"])) == 2 for r in rows)
    assert "roles" not in rows[0]  # rincian pengelolaan hanya untuk Super Admin


def test_faq_is_managed_by_super_admin_only(client, other, users):
    signin(client, "superadmin")
    made = send(client, "POST", "/qna", FAQ)
    assert made.status_code == 201 and made.json()["question"] == [FAQ["question_id"]] * 2  # tanpa teks Inggris
    path = f"/qna/{made.json()['id']}"
    other.login("guru@example.test")
    assert FAQ["question_id"] in texts(other)
    assert send(other, "POST", "/qna", FAQ).status_code == send(other, "PUT", path, FAQ).status_code == send(other, "DELETE", path).status_code == 403
    assert send(client, "PUT", path, {**FAQ, "published": False}).status_code == 200
    assert FAQ["question_id"] not in texts(other) and FAQ["question_id"] in texts(client)
    assert send(client, "PUT", path, {**FAQ, "roles": ["student"]}).status_code == 200
    assert FAQ["question_id"] not in texts(other)
    assert send(client, "PUT", path, {**FAQ, "roles": ["raja"]}).status_code == 422
    assert send(client, "DELETE", path).status_code == 204 and FAQ["question_id"] not in texts(client)


def test_question_and_answer(client, other, users):
    other.login("siswa.a@example.test")
    assert send(other, "POST", "/qna/questions", {"question": "   ab  "}).status_code == 422
    made = send(other, "POST", "/qna/questions", {"question": "Kenapa level saya turun?"})
    assert made.status_code == 201
    path = f"/qna/questions/{made.json()['id']}"
    assert len(notes(users["superadmin"].id, "asked")) == 1
    assert send(other, "POST", f"{path}/answer", {"answer": "Jawab sendiri"}).status_code == 403

    signin(client, "superadmin")
    [row] = client.get("/qna/questions?status=waiting").json()["items"]
    assert row["from"].startswith("User-") and row["role"] == "student" and row["school"] == "Sekolah Contoh"
    assert send(client, "POST", f"{path}/answer", {"answer": "Karena latihan terakhir sulit."}).status_code == 200
    assert send(client, "POST", f"{path}/answer", {"answer": "Karena latihan terakhir terlalu sulit."}).status_code == 200
    assert len(notes(users["siswaA"].id, "answered")) == 1  # perbaikan jawaban tidak memberi tahu dua kali
    assert client.get("/qna/questions?status=waiting").json()["total"] == 0
    [mine] = other.get("/qna/questions").json()["items"]
    assert mine["answer"] == "Karena latihan terakhir terlalu sulit."
    assert send(other, "DELETE", path).json()["detail"] == "already_answered"
    assert send(client, "DELETE", path).status_code == 204
    with SessionLocal() as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.action.in_(("ask_question", "answer_question")), AuditLog.result == "ok")).all()
        assert logs and all(not r.detail for r in logs)  # isi pertanyaan tidak tersalin ke log


def test_questions_are_private(client, other):
    client.login("siswa.a@example.test")
    path = f"/qna/questions/{send(client, 'POST', '/qna/questions', {'question': 'Pertanyaan pribadi saya'}).json()['id']}"
    for who in ("guru@example.test", "admin@example.test"):
        other.login(who)
        assert other.get("/qna/questions").json()["total"] == 0
        assert send(other, "DELETE", path).status_code == 403
    assert send(client, "DELETE", path).status_code == 204


def test_waiting_limit(client):
    client.login("081200000002")
    answers = [send(client, "POST", "/qna/questions", {"question": f"Pertanyaan nomor {n}"}).status_code for n in range(11)]
    assert answers == [201] * 10 + [409]
