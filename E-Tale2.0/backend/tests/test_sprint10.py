"""Sprint 10 (ASM-01..05): bank soal, waktu, simpan otomatis, penilaian, riwayat, Excel."""
import io
import random
import uuid
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select, update

from app import grading
from app.db import SessionLocal
from app.main import app
from app.models import now
from app.models_content import Answer, Attempt, Question
from app.routers import attempts as engine

from .conftest import Client
from .content_helpers import attach, objective, ok, voice
from .test_rbac import ids, send, signin

DATA = {
    "multiple_choice": ("Pilih satu", {"options": ["satu", "dua", "tiga", "empat"], "correct": 2}),
    "true_false": ("Benar atau salah", {"correct": False}),
    "fill": ("I ___ a student and ___ happy.", {"blanks": [["am"], ["am", "I'm"]]}),
    "match": ("Pasangkan", {"pairs": [["cat", "kucing"], ["dog", "anjing"], ["bird", "burung"]]}),
    "order": ("Susun", {"words": ["She", "is", "my", "teacher"]}),
    "essay": ("Ceritakan", {"guide": "rahasia-penilai", "max_words": 100}),
    "recording": ("Bacakan", {"guide": "rahasia-penilai", "max_seconds": 10}),
}


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


def question(client, tag, kind="multiple_choice", publish=True, prompt=None, **extra):
    text, data = DATA[kind]
    row = ok(send(client, "POST", "/questions", {"kind": kind, "objective_id": tag, "difficulty": 2, "prompt": prompt or text,
                                                 "data": data, **extra}), 201)
    if publish:
        ok(send(client, "POST", f"/questions/{row['id']}/submit"))
    return row["id"]


def section(skill="reading", count=1, minutes=10, **extra):
    return {"skill": skill, "count": count, "minutes": minutes, "min_difficulty": 1, "max_difficulty": 5, **extra}


def assessment(teacher, sections, open_it=True, **extra):
    rooms = [c["id"] for c in teacher.get("/classes").json()]
    row = ok(send(teacher, "POST", "/assessments", {"title": "Ulangan", "sections": sections, "class_ids": rooms, **extra}), 201)
    if open_it:
        ok(send(teacher, "POST", f"/assessments/{row['id']}/status", {"status": "open"}))
    return row["id"]


def right(answer):
    """Jawaban benar menurut salinan soal di server."""
    snap = answer.snapshot
    data, order = snap["data"], snap["order"]
    return {"multiple_choice": lambda: {"choice": order.index(data["correct"])}, "true_false": lambda: {"value": data["correct"]},
            "fill": lambda: {"values": [b[0].upper() + " ." for b in data["blanks"]]},
            "match": lambda: {"pairs": [order.index(i) for i in range(len(order))]},
            "order": lambda: {"order": [order.index(i) for i in range(len(order))]},
            "essay": lambda: {"text": "My essay"}}[snap["kind"]]()


def answers(attempt_id):
    with SessionLocal() as db:
        return list(db.scalars(select(Answer).where(Answer.attempt_id == uuid.UUID(attempt_id)).order_by(Answer.position)))


def begin(student, assessment_id, n=0):
    view = ok(send(student, "POST", f"/assessments/{assessment_id}/attempts"))
    return ok(send(student, "POST", f"/attempts/{view['id']}/sections/{n}/start"))


def put(student, view, place, response, seq=1):
    return send(student, "PUT", f"/attempts/{view['id']}/answers/{place}", {"seq": seq, "response": response})


def travel(monkeypatch, **delta):
    """Selisih dari waktu sebenarnya, bukan dari perjalanan sebelumnya."""
    later = now() + timedelta(**delta)
    monkeypatch.setattr(engine, "now", lambda: later)


def consent(parent, student_id):
    ok(send(parent, "POST", f"/users/{student_id}/consent", {"granted": True}))


# --- Penilaian ---
@pytest.mark.parametrize("kind", [k for k in DATA if k not in grading.MANUAL])
def test_grading_right_wrong_empty(kind):
    row = Question(kind=kind, prompt=DATA[kind][0], data=grading.clean(kind, *DATA[kind]), points=1, difficulty=1, code="X")
    for seed in range(20):
        answer = Answer(snapshot=grading.snapshot(row, "reading", random.Random(seed)))
        good = right(answer)
        assert grading.valid_response(answer.snapshot, good) and grading.grade(answer.snapshot, good) == 1
        assert grading.grade(answer.snapshot, None) == 0
        assert "correct" not in str(grading.student_view(answer.snapshot))


def test_partial_scores_and_bad_responses():
    def snap(kind):
        row = Question(kind=kind, prompt=DATA[kind][0], data=grading.clean(kind, *DATA[kind]), points=1, difficulty=1, code="X")
        return grading.snapshot(row, "reading", random.Random(1))
    fill, match, choice, order = snap("fill"), snap("match"), snap("multiple_choice"), snap("order")
    assert grading.grade(fill, {"values": ["AM", "salah"]}) == 0.5
    assert grading.grade(fill, {"values": ["am", "I\u2019m"]}) == 1
    assert grading.grade(match, {"pairs": [match["order"].index(0), None, None]}) == 0.3333
    assert grading.grade(snap("essay"), {"text": "isi"}) is None and grading.grade(snap("essay"), {"text": " "}) == 0
    for shot, bad in ((choice, {"choice": 4}), (choice, {"choice": True}), (choice, {"choice": -1}), (choice, {"x": 1}), (choice, {}),
                      (fill, {"values": ["a"]}), (match, {"pairs": [9, 0, 1]}), (order, {"order": [0, 0]}),
                      (snap("recording"), {"media_id": "x"})):
        assert not grading.valid_response(shot, bad), bad


def test_question_shapes_are_validated(client):
    signin(client, "superadmin")
    tag = objective(client)
    base = {"objective_id": tag, "difficulty": 1, "prompt": "Soal ___"}
    for kind, data in (("multiple_choice", {"options": ["a"], "correct": 0}), ("multiple_choice", {"options": ["a", "b"], "correct": 2}),
                       ("multiple_choice", {"options": ["a", "a"], "correct": 0}), ("fill", {"blanks": [["a"], ["b"]]}),
                       ("match", {"pairs": [["a", "b"]]}), ("true_false", {"correct": "ya"}), ("order", {"words": ["a"]}),
                       ("recording", {"max_seconds": 9999}), ("essay", {"lain": 1})):
        assert send(client, "POST", "/questions", {**base, "kind": kind, "data": data}).json()["detail"] == "bad_question", (kind, data)


# --- Bank soal ---
def test_teacher_question_needs_principal(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    signin(other, "teacher")
    signin(third, "principal")
    row = question(other, tag)
    assert other.get(f"/questions/{row}").json()["status"] == "submitted"
    assert send(other, "POST", f"/questions/{row}/approve").status_code == 403
    assert client.get(f"/questions/{row}").status_code == 403  # soal sekolah bukan urusan Super Admin
    assert ok(send(third, "POST", f"/questions/{row}/reject", {"reason": "kunci salah"}))["reject_reason"] == "kunci salah"
    ok(send(other, "POST", f"/questions/{row}/submit"))
    assert ok(send(third, "POST", f"/questions/{row}/approve"))["status"] == "published"
    changed = {"kind": "true_false", "objective_id": tag, "difficulty": 3, "prompt": "Baru", "data": {"correct": True}}
    assert ok(send(other, "PATCH", f"/questions/{row}", changed))["status"] == "draft"  # diubah = diperiksa lagi
    signin(third, "admin.lain@example.test")
    assert third.get(f"/questions/{row}").status_code == 403
    signin(third, "student")
    assert third.get("/questions").status_code == 403 and third.get(f"/questions/{row}").status_code == 403


# --- Mengerjakan ---
def test_full_run_every_kind_without_leaking_keys(client, other, third, users):
    signin(client, "superadmin")
    read, speak = objective(client), objective(client, "speaking", "Fluency")
    for kind in DATA:
        question(client, speak if kind == "recording" else read, kind)
    signin(other, "teacher")
    row = assessment(other, [section(count=6), section("speaking", minutes=5)])
    signin(third, "student")
    assert send(third, "POST", f"/assessments/{row}/attempts").json()["detail"] == "consent_needed"
    signin(client, "parent")
    consent(client, users["siswaA"].id)
    mine = third.get("/my/assessments").json()[0]
    assert mine["open"] and mine["left"] == 1 and "min_difficulty" not in mine["sections"][0]
    waiting = ok(send(third, "POST", f"/assessments/{row}/attempts"))
    assert waiting["questions"] == [] and not waiting["running"]  # soal belum dikirim sebelum waktunya mulai
    view = ok(send(third, "POST", f"/attempts/{waiting['id']}/sections/0/start"))
    assert len(view["questions"]) == 6 and 590 < view["seconds_left"] <= 600
    for secret in ("correct", "rahasia-penilai", "I'm", '"order"', "SOAL-", '"data"', "belum pernah"):
        assert secret not in str(view).replace("'kind': 'order'", ""), secret
    for a in answers(view["id"])[:6]:
        assert put(third, view, a.position, right(a)).status_code == 200
    assert put(third, view, 6, {"choice": 0}).json()["detail"] == "section_closed"  # bagian lain belum dibuka
    middle = ok(send(third, "POST", f"/attempts/{view['id']}/sections/0/finish"))
    assert middle["current"] == 1 and middle["questions"] == []
    assert put(third, view, 0, {"choice": 0}, 9).json()["detail"] == "section_closed"
    ok(send(third, "POST", f"/attempts/{view['id']}/sections/1/start"))
    where = f"/attempts/{view['id']}/answers/6/recording"
    assert attach(third, where, b"bukan suara", seq=1).json()["detail"] == "bad_media"
    assert attach(third, where, voice(17), seq=1).json()["detail"] == "recording_too_long"
    saved = ok(attach(third, where, voice(2), seq=2))
    done = ok(send(third, "POST", f"/attempts/{view['id']}/sections/1/finish"))
    assert done["scores"] == {"reading": {"score": 100.0, "pending": 1}, "speaking": {"score": None, "pending": 1}}
    assert send(third, "POST", f"/assessments/{row}/attempts").json()["detail"] == "no_attempts_left"
    mine = ok(third.get(f"/attempts/{view['id']}/review"))
    assert "key" not in str(mine) and "rahasia-penilai" not in str(mine)
    media = f"/media/{saved['response']['media_id']}/file"
    assert third.get(media).status_code == 200 and other.get(media).status_code == 200  # siswa dan gurunya
    staff = ok(other.get(f"/attempts/{view['id']}/review"))
    assert staff["answers"][0]["key"] and "belum pernah dikerjakan" in staff["answers"][0]["reason"]
    # orang tua melihat nilai saja; orang lain tidak melihat apa pun
    assert client.get(f"/children/{users['siswaA'].id}/scores").json()[0]["scores"] == done["scores"]
    assert client.get(f"/children/{users['siswaB'].id}/scores").status_code == 403
    assert client.get(f"/attempts/{view['id']}/review").status_code == 403 and client.get(media).status_code == 403
    for who in ("siswa.c@example.test", "guru2@example.test", "admin.lain@example.test", "superadmin", "creator", "foundation"):
        signin(client, who)
        assert client.get(f"/attempts/{view['id']}/review").status_code == 403, who
        assert client.get(f"/attempts/{view['id']}").status_code == 403, who
        assert client.get(media).status_code == 403, who


def test_autosave_resume_and_old_saves_ignored(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    question(client, tag, "essay")
    signin(other, "teacher")
    row = assessment(other, [section()])
    signin(third, "student")
    view = begin(third, row)
    assert put(third, view, 0, {"text": "kedua"}, 5).json()["seq"] == 5
    assert put(third, view, 0, {"text": "pertama"}, 3).json()["seq"] == 5  # datang terlambat
    third.cookies.clear()
    signin(third, "student")  # login lagi: lanjut dari tempat yang sama
    again = ok(send(third, "POST", f"/assessments/{row}/attempts"))
    assert again["id"] == view["id"] and again["questions"][0]["response"] == {"text": "kedua"}
    assert again["seconds_left"] <= view["seconds_left"]
    assert put(third, view, 0, None, 6).status_code == 200


def test_server_enforces_time(client, other, third, monkeypatch, users):
    signin(client, "superadmin")
    tag, speak = objective(client), objective(client, "speaking", "Fluency")
    question(client, tag, "true_false")
    question(client, speak, "recording")
    signin(client, "parent")
    consent(client, users["siswaA"].id)
    signin(other, "teacher")
    row = assessment(other, [section(minutes=10), section("speaking", minutes=5)])
    signin(third, "student")
    view = begin(third, row)
    assert put(third, view, 0, {"value": False}).status_code == 200
    travel(monkeypatch, minutes=10, seconds=10)  # masih dalam toleransi
    assert put(third, view, 0, {"value": False}, 2).status_code == 200
    travel(monkeypatch, minutes=11)
    assert put(third, view, 0, {"value": True}, 3).json()["detail"] == "section_closed"
    later = ok(third.get(f"/attempts/{view['id']}"))
    assert later["current"] == 1 and not later["running"]  # bagian berikut menunggu siswa kembali
    ok(send(third, "POST", f"/attempts/{view['id']}/sections/1/start"))
    travel(monkeypatch, minutes=17)
    done = ok(third.get(f"/attempts/{view['id']}"))
    assert done["status"] == "submitted" and done["scores"]["reading"]["score"] == 100 and done["scores"]["speaking"]["score"] == 0
    # rekaman yang masih diunggah saat waktu habis tetap diterima
    ok(attach(third, f"/attempts/{view['id']}/answers/1/recording", voice(), seq=1))
    assert ok(third.get(f"/attempts/{view['id']}"))["scores"]["speaking"] == {"score": None, "pending": 1}
    travel(monkeypatch, minutes=28)
    assert attach(third, f"/attempts/{view['id']}/answers/1/recording", voice(), seq=2).json()["detail"] == "section_closed"


def test_random_questions_repeats_and_isolation(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    for n in range(4):
        question(client, tag, prompt=f"Soal {n}")
    question(client, tag, prompt="Terlalu sulit", difficulty=9)
    signin(other, "admin")
    ok(send(other, "PATCH", f"/schools/{ids()[0]['CONTOH']}/settings", {"assessment_repeats": 2}))
    signin(other, "teacher")
    assert send(other, "POST", f"/assessments/{assessment(other, [section(count=5)], False)}/status", {"status": "open"}).json()["detail"] \
        == "not_enough_questions"
    row = assessment(other, [section(count=2)])
    signin(third, "student")
    seen = []
    for _ in range(2):
        view = begin(third, row)
        seen += [q["prompt"] for q in view["questions"]]
        ok(send(third, "POST", f"/attempts/{view['id']}/sections/0/finish"))
    assert sorted(seen) == [f"Soal {n}" for n in range(4)]  # percobaan kedua memakai soal yang belum dikerjakan
    assert send(third, "POST", f"/assessments/{row}/attempts").json()["detail"] == "no_attempts_left"
    signin(third, "siswa.d@example.test")  # sekolah lain
    assert third.get("/my/assessments").json() == []
    assert send(third, "POST", f"/assessments/{row}/attempts").status_code == 403
    signin(other, "guru2@example.test")  # bukan pengajar kelas itu
    assert other.get(f"/assessments/{row}/results").status_code == 403
    assert send(other, "PATCH", f"/assessments/{row}", {"title": "Ubah", "sections": [section()], "class_ids": [str(uuid.uuid4())]}).status_code == 403


def test_opening_hours_and_closing(client, other, third, monkeypatch):
    signin(client, "superadmin")
    question(client, objective(client), "true_false")
    signin(other, "teacher")
    soon = (now() + timedelta(hours=1)).isoformat()
    row = assessment(other, [section(minutes=30)], opens_at=soon, closes_at=(now() + timedelta(hours=2)).isoformat())
    signin(third, "student")
    assert third.get("/my/assessments").json()[0]["open"] is False
    assert send(third, "POST", f"/assessments/{row}/attempts").json()["detail"] == "assessment_closed"
    travel(monkeypatch, minutes=110)
    view = begin(third, row)
    assert view["seconds_left"] <= 600  # tidak melewati jam tutup
    travel(monkeypatch, minutes=121)
    result = other.get(f"/assessments/{row}/results").json()["items"]  # selesai sendiri walaupun siswa tidak kembali
    assert next(r for r in result if r["attempt_id"])["status"] == "submitted"
    assert {r["status"] for r in result} == {"submitted", "not_started"}


def test_results_and_excel(client, other, third):
    signin(client, "superadmin")
    question(client, objective(client), "fill", prompt="=1+1 ___ ___")
    signin(other, "teacher")
    row = assessment(other, [section()])
    signin(third, "student")
    view = begin(third, row)
    put(third, view, 0, {"values": ["am", "=SUM(A1)"]})
    ok(send(third, "POST", f"/attempts/{view['id']}/sections/0/finish"))
    got = other.get(f"/assessments/{row}/results/export")
    book = load_workbook(io.BytesIO(got.content))
    header, line = [[c.value for c in r] for r in book["Jawaban"].iter_rows(max_row=2)]
    data = dict(zip(header, line))
    assert (data["jawaban"], data["kunci"], data["nilai (0-1)"], data["nama"]) == ("am | =SUM(A1)", "am | am / I'm", 0.5, "Siswa Contoh A")
    assert all(c.data_type != "f" for r in book["Jawaban"].iter_rows() for c in r)
    summary = [[c.value for c in r] for r in book["Ringkasan"].iter_rows()]
    assert "nilai reading" in summary[0] and any(50 in r for r in summary[1:])
    for who in ("principal", "admin"):
        signin(client, who)
        assert client.get(f"/assessments/{row}/results").status_code == 200
        assert send(client, "POST", f"/assessments/{row}/status", {"status": "closed"}).status_code == 403
    signin(client, "student")
    assert client.get(f"/assessments/{row}/results").status_code == 403
    # soal yang sudah dikerjakan tidak hilang dari riwayat walaupun diubah
    with SessionLocal() as db:
        db.execute(update(Question).values(prompt="Diubah"))
        db.commit()
        assert db.scalar(select(Answer.snapshot)).get("prompt") == "=1+1 ___ ___" and db.scalar(select(Attempt.scores))
