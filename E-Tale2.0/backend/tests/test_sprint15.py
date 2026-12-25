"""Sprint 15 (NTF-01..06): tenggat, pemberitahuan di aplikasi, email, WhatsApp, rekomendasi guru, orang tua."""
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app import clock, config, jobs, mailer, notify
from app.db import SessionLocal
from app.main import app
from app.models import LoginSession, now
from app.models_learning import Delivery, NotificationPreference

from .conftest import Client
from .content_helpers import objective, ok
from .learning_helpers import due, logged, material, notes, put_state, state, sub_of
from .test_rbac import send, signin
from .test_sprint10 import consent


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


@pytest.fixture
def tag(client):
    signin(client, "superadmin")
    return objective(client)


@pytest.fixture
def outbox():
    path = Path(config.OUTBOX_FILE)
    path.write_text("")
    return path


def give(client, teacher, tag, users, **extra):
    lesson = material(client, tag)
    signin(teacher, "teacher")
    ok(send(teacher, "POST", "/tasks", {"material_id": lesson, "student_ids": [str(users["siswaA"].id)], **extra}), 201)
    return lesson


def job(task):
    with SessionLocal() as db:
        return task(db)


def test_reminders_once_per_day_mark(client, other, third, tag, users):
    give(client, other, tag, users)
    me, parent = users["siswaA"].id, users["ortu"].id
    for days, expected in ((8, 0), (7, 1), (3, 2), (2, 2), (1, 3)):
        due(me, days)
        job(jobs.remind)
        job(jobs.remind)  # dijalankan ulang: tidak dobel
        assert len(notes(me, "deadline")) == expected, days
    signin(third, "student")
    assert third.get("/my/learning").json()["items"][0]["days_left"] == 1  # AC-10
    due(me, -1)
    job(jobs.remind)
    job(jobs.remind)
    assert len(notes(me, "overdue")) == 1 and len(notes(parent, "overdue")) == 1 and notes(parent, "deadline") == []


def test_reschedule_once_then_late(client, other, third, tag, users):
    """AC-11."""
    lesson = give(client, other, tag, users)
    due(users["siswaA"].id, -2)
    signin(third, "student")
    row = third.get("/my/learning").json()["items"][0]
    assert row["late"] and not row["rescheduled"]
    where, today = f"/my/items/{row['id']}/reschedule", clock.today()
    for bad in (today - timedelta(days=1), today + timedelta(days=15)):
        assert send(third, "POST", where, {"due_on": str(bad)}).json()["detail"] == "bad_due_date"
    ok(send(third, "POST", where, {"due_on": str(today + timedelta(days=5))}))
    assert send(third, "POST", where, {"due_on": str(today + timedelta(days=6))}).json()["detail"] == "already_rescheduled"
    signin(client, "siswa.c@example.test")
    assert send(client, "POST", where, {"due_on": str(today)}).status_code == 403
    due(users["siswaA"].id, -1)
    ok(third.get(f"/materials/{lesson}"))
    ok(send(third, "POST", f"/materials/{lesson}/complete"))
    assert third.get("/my/learning").json()["items"][0]["late"] and third.get("/my/progress").json()["late"] == 1


def test_check_after_the_deadline_is_recorded_late(client, tag, users):
    from .learning_helpers import bank, run
    bank(tag, 40)
    sub, me = sub_of(tag), users["siswaA"].id
    put_state(me, sub, "ASSESSMENT")
    due(me, 2)
    signin(client, "student")
    ok(send(client, "POST", f"/my/map/{sub}/reschedule", {"due_on": str(clock.today() + timedelta(days=4))}))
    assert send(client, "POST", f"/my/map/{sub}/reschedule", {"due_on": str(clock.today())}).json()["detail"] == "already_rescheduled"
    due(me, -3)
    view = run(client, "check", sub=sub)
    assert view["late"] is True and state(me, sub).state == "MASTERED"  # tetap dinilai


def test_email_queue_retries_and_language(client, other, tag, users, outbox, monkeypatch):
    give(client, other, tag, users)
    good = mailer.send

    def broken(*_):
        raise OSError("mati")
    monkeypatch.setattr(mailer, "send", broken)
    assert job(notify.deliver) == {"sent": 0, "failed": 0}
    with SessionLocal() as db:
        row = db.scalar(select(Delivery))
        assert row.status == "queued" and row.tries == 1 and row.next_at > now() and row.error == "OSError"
        db.add(NotificationPreference(user_id=users["siswaA"].id, email=True, whatsapp=False, language="en"))
        row.next_at = now()
        db.commit()
    monkeypatch.setattr(mailer, "send", good)
    assert job(notify.deliver)["sent"] == 1 and job(notify.deliver)["sent"] == 0
    assert "siswa.a@example.test" in outbox.read_text() and "New task" in outbox.read_text()


def test_whatsapp_needs_consent(client, other, third, tag, users, outbox, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_READY", True)
    signin(third, "siswa.a@example.test")
    assert third.get("/notifications/preferences").json()["has_phone"] is False
    signin(client, "parent")
    assert client.get("/notifications/preferences").json()["whatsapp"] is False
    with SessionLocal() as db:
        notify.notify(db, users["ortu"].id, "inactive", {"student": "A", "days": 7}, key="a")
        db.commit()
    job(notify.deliver)
    assert "WhatsApp" not in outbox.read_text()  # belum setuju
    ok(send(client, "PUT", "/notifications/preferences", {"whatsapp": True}))
    assert logged("change_notifications", users["ortu"].id)
    with SessionLocal() as db:
        notify.notify(db, users["ortu"].id, "inactive", {"student": "A", "days": 7}, key="b")
        # siswa B punya HP dan memilih WhatsApp, tetapi orang tuanya belum menyetujui
        db.add(NotificationPreference(user_id=users["siswaB"].id, email=True, whatsapp=True, language="id"))
        db.flush()
        notify.notify(db, users["siswaB"].id, "inactive", {"student": "B", "days": 7}, key="b")
        db.commit()
    job(notify.deliver)
    text = outbox.read_text()
    assert text.count("WhatsApp") == 1 and "6281200000002" in text
    with SessionLocal() as db:
        notify.notify(db, users["ortu"].id, "inactive", {"student": "A", "days": 7}, key="c")
        db.commit()
    ok(send(client, "PUT", "/notifications/preferences", {"whatsapp": False}))  # dicabut sebelum terkirim
    job(notify.deliver)
    assert outbox.read_text().count("WhatsApp") == 1


def test_inbox_is_private(client, other, tag, users):
    give(client, other, tag, users)
    signin(client, "student")
    box = ok(client.get("/notifications"))
    assert box["unread"] == 1 and box["items"][0]["data"]["title"] == "Materi Uji"
    assert send(other, "POST", f"/notifications/{box['items'][0]['id']}/read").status_code == 403
    ok(send(client, "POST", f"/notifications/{box['items'][0]['id']}/read"))
    assert ok(client.get("/notifications"))["unread"] == 0
    ok(send(client, "POST", "/notifications/read"))


def test_inactivity_reaches_student_parent_and_teacher(client, other, users):
    signin(client, "student")
    job(jobs.inactive)
    assert notes(users["siswaA"].id, "inactive") == []
    with SessionLocal() as db:
        db.execute(update(LoginSession).where(LoginSession.user_id == users["siswaA"].id).values(last_seen_at=now() - timedelta(days=8)))
        db.commit()
    job(jobs.inactive)
    job(jobs.inactive)
    for who in ("siswaA", "ortu", "guru"):
        assert len(notes(users[who].id, "inactive")) == 1, who
    assert notes(users["guru2"].id) == []


def test_teacher_recommendation_keeps_status(client, other, tag, users):
    """NTF-04: rekomendasi guru menambah materi, tidak mengubah status mesin."""
    sub, me = sub_of(tag), users["siswaA"].id
    put_state(me, sub, "MASTERED")
    lesson = give(client, other, tag, users, kind="recommendation", note="Untuk persiapan lomba")
    assert state(me, sub).state == "MASTERED"
    signin(client, "student")
    row = client.get("/my/learning").json()["items"][0]
    assert row["source"] == "recommendation" and row["note"] == "Untuk persiapan lomba" and row["material_id"] == lesson
    ok(client.get(f"/materials/{lesson}"))
    ok(send(client, "POST", f"/materials/{lesson}/complete"))
    assert state(me, sub).state == "MASTERED"
    assert logged("create_recommendation", users["guru"].id)[0].detail["after"]["note"] == "Untuk persiapan lomba"


def test_parent_sees_own_child_only(client, users):
    signin(client, "parent")
    for path in ("learning-map", "progress"):
        assert client.get(f"/users/{users['siswaA'].id}/{path}").status_code == 200
        assert client.get(f"/users/{users['siswaB'].id}/{path}").status_code == 403


def test_jobs_run_end_to_end(users, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOBS_BEAT", str(tmp_path / "beat"))
    monkeypatch.setattr("sys.argv", ["jobs", "--once"])
    jobs.main()
    assert (tmp_path / "beat").exists()
