"""Sprint 13 dan 14 (ADP-01..04, ENG-01..05): placement, learning map, latihan, mastery, dan log keputusan."""
import copy
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError

from app.db import SessionLocal, engine
from app.main import app
from app.models import now
from app.models_content import Answer, Attempt
from app.models_learning import Decision, LearnerState, StudyItem

from .conftest import Client
from .content_helpers import objective, ok
from .learning_helpers import bank, decisions, due, logged, material, notes, put_state, run, state, sub_of
from .test_rbac import send, signin
from .test_sprint10 import answers, question


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


@pytest.fixture
def tag(client):
    signin(client, "superadmin")
    row = objective(client)
    bank(row, 40)
    return row


def engine_values(client, **groups):
    """Buat versi parameter baru."""
    signin(client, "superadmin")
    values = copy.deepcopy(ok(client.get("/config/engine"))["items"][0]["values"])
    for name, change in groups.items():
        values[name] |= change
    return ok(send(client, "POST", "/config/engine", {"values": values, "reason": "Untuk tes"}), 201)


def item(client, skill="reading", place=0):
    page = ok(client.get("/my/learning-map"))
    return next(s for s in page["skills"] if s["skill"] == skill)["items"][place]


def test_goals_do_not_change_level(client, users):
    signin(client, "student")
    assert client.get("/my/learning").json()["goals"] is None
    ok(send(client, "PUT", "/my/goals", {"goals": ["exam"], "focus": ["reading"], "confidence": {"reading": 5}}))
    assert client.get("/my/learning").json()["goals"]["focus"] == ["reading"]
    assert send(client, "PUT", "/my/goals", {"goals": ["lain"], "focus": []}).status_code == 422
    signin(client, "teacher")
    assert send(client, "PUT", "/my/goals", {"goals": [], "focus": []}).status_code == 403


def test_placement_follows_answers(client, tag, users):
    signin(client, "student")
    view = ok(send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}))
    assert view["number"] == 1 and "correct" not in str(view) and "key" not in str(view)
    again = ok(send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}))
    assert again["id"] == view["id"]  # melanjutkan, bukan membuat baru
    first = answers(view["id"])[0]
    assert first.snapshot["data"] and "target level 5" in first.reason
    done = run(client, "placement")
    assert done["status"] == "submitted" and done["scores"]["reading"]["score"] == 100
    rows = answers(view["id"])
    assert rows[1].reason.endswith("jawaban sebelumnya benar") and "target level 6" in rows[1].reason  # AC-04
    st = state(users["siswaA"].id, sub_of(tag))
    assert st.level == 8 and st.state == "PRACTICE"  # tanpa materi: langsung latihan
    assert {a.subcompetency_id for a in rows} == {uuid.UUID(sub_of(tag))}  # AC-03
    moves = decisions(users["siswaA"].id, "PLACEMENT")
    assert [d.output["level"] for d in moves if d.reason == "PLACEMENT_UP"] == [6, 7, 8]
    assert send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}).json()["detail"] == "already_placed"
    assert item(client)["level"] == 8 and item(client)["action"] == "practice"


def test_stopping_early_is_evidence_pending(client, tag, users):
    signin(client, "student")
    done = run(client, "placement", stop=4)
    assert done["status"] == "submitted" and done["reason"] == "STOPPED_EARLY"
    row = item(client)
    assert row["status"] == "evidence_pending" and row["level"] is None and row["action"] == "placement"  # AC-05
    run(client, "placement", correct=lambda n: n % 5 < 3)  # boleh diulang sampai buktinya cukup
    assert item(client)["level"] == 5


def test_bank_too_small_is_refused_at_the_start(client, users):
    signin(client, "superadmin")
    bank(objective(client), 5)
    signin(client, "student")
    assert send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}).json()["detail"] == "bank_not_ready"
    assert item(client)["status"] == "not_assessed"


def test_essay_placement_waits_for_teacher(client, other, third, users):
    signin(client, "superadmin")
    row = objective(client, "writing", "Paragraf")
    for _ in range(4):
        question(client, row, "essay")
    signin(third, "student")
    done = run(third, "placement", "writing", correct=lambda n: True)
    assert done["scores"]["writing"] == {"score": None, "pending": 3}
    assert item(third, "writing")["action"] == "wait" and item(third, "writing")["status"] == "evidence_pending"
    signin(other, "teacher")
    keys = ("task", "organization", "vocabulary", "grammar", "mechanics")
    for waiting in ok(other.get("/reviews")):
        ok(send(other, "POST", f"/reviews/{waiting['attempt_id']}/{waiting['position']}", {"dimensions": {k: {"score": 50} for k in keys}}))
    assert item(third, "writing")["level"] == 5 and item(third, "writing")["status"] == "in_progress"


def test_full_road_to_mastery(client, tag, users):
    """LEARNING, PRACTICE, ASSESSMENT, FEEDBACK, MASTERED, dan penurunan setelahnya."""
    lesson, sub, me = material(client, tag), sub_of(tag), users["siswaA"].id
    signin(client, "superadmin")
    second = objective(client, "reading", "Details")
    signin(client, "student")
    run(client, "placement", correct=lambda n: n % 5 < 3)
    row = item(client)
    assert row["status"] == "in_progress" and row["material"]["id"] == lesson and row["days_left"] == 14
    chosen = decisions(me, "ZPD")[0]
    assert chosen.output["material_id"] == lesson and chosen.output["score"]["total"] > 0
    refused = send(client, "POST", "/adaptive", {"mode": "check", "skill": "reading", "subcompetency_id": sub})
    assert refused.json()["detail"] == "not_ready_for_check"
    ok(client.get(f"/materials/{lesson}"))
    ok(send(client, "POST", f"/materials/{lesson}/complete"))
    row = item(client)
    assert row["completion"] == "completed" and row["status"] == "in_progress" and row["action"] == "practice"  # AC-08
    run(client, "practice", sub=sub)
    assert state(me, sub).state == "ASSESSMENT" and state(me, sub).level == 6  # AC-06: naik satu tingkat
    assert decisions(me, "DDA")[-1].reason == "DDA_UP"
    run(client, "check", sub=sub, correct=lambda n: n % 5 < 4)  # 80: belum menguasai
    assert state(me, sub).state in ("LEARNING", "PRACTICE") and item(client)["status"] == "in_progress"
    put_state(me, sub, "ASSESSMENT")
    run(client, "check", sub=sub)
    st = state(me, sub)
    assert st.state == "MASTERED" and st.mastered_at
    assert decisions(me, "R5_MASTERY")[-1].output["matched"][0] == "R5_MASTERY"
    page = {i["id"]: i["status"] for s in ok(client.get("/my/learning-map"))["skills"] for i in s["items"]}
    assert page[sub] == "mastered" and page[sub_of(second)] != "mastered"  # AC-09
    assert len(notes(me, "mastered")) == 1 and len(notes(users["ortu"].id, "mastered")) == 1
    run(client, "check", sub=sub, correct=lambda n: n % 2 == 0)
    assert state(me, sub).state == "REVIEW" and item(client)["status"] in ("review_required", "in_progress")
    run(client, "check", sub=sub)
    assert state(me, sub).state == "MASTERED"
    assert {b["code"] for b in ok(client.get("/my/badges")) if b["earned_at"]} == {"first_step", "material_1", "mastered_1"}


def test_two_failures_lead_to_reinforcement(client, tag, users):
    sub, me = sub_of(tag), users["siswaA"].id
    put_state(me, sub, "ASSESSMENT")
    signin(client, "student")
    run(client, "check", sub=sub, correct=lambda n: False)
    assert state(me, sub).failures == 1
    with SessionLocal() as db:
        db.execute(update(LearnerState).values(state="ASSESSMENT"))
        db.commit()
    run(client, "check", sub=sub, correct=lambda n: False)
    assert decisions(me, "R4_STRUGGLE")[-1].output["to"] == "REINFORCEMENT"


def test_practice_feedback_and_hints(client, users):
    signin(client, "superadmin")
    row = objective(client)
    bank(row, 15, "multiple_choice")
    sub, me = sub_of(row), users["siswaA"].id
    put_state(me, sub, "PRACTICE")
    signin(client, "student")
    view = ok(send(client, "POST", "/adaptive", {"mode": "practice", "skill": "reading", "subcompetency_id": sub}))
    hint = ok(send(client, "POST", f"/adaptive/{view['id']}/hint"))
    assert hint and answers(view["id"])[0].helped
    reply = ok(send(client, "POST", f"/adaptive/{view['id']}/answer", {"position": 0, "response": {"choice": 0}}))
    assert reply["feedback"]["key"] and reply["question"]["position"] == 1
    stale = ok(send(client, "POST", f"/adaptive/{view['id']}/answer", {"position": 0, "response": {"choice": 1}}))
    assert stale["question"]["position"] == 1 and answers(view["id"])[0].response == {"choice": 0}  # kiriman ulang diabaikan
    assert send(client, "POST", f"/adaptive/{view['id']}/answer", {"position": 1, "response": {"choice": 99}}).status_code == 422
    assert "practice" not in str(ok(client.get("/my/progress"))["attempts"])


def test_sessions_belong_to_their_student(client, other, tag, users):
    signin(client, "student")
    view = ok(send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}))
    for path in ("sections/0/start", "sections/0/finish"):
        assert send(client, "POST", f"/attempts/{view['id']}/{path}").json()["detail"] == "wrong_mode"
    assert send(client, "PUT", f"/attempts/{view['id']}/answers/0", {"seq": 1, "response": None}).json()["detail"] == "wrong_mode"
    assert send(client, "POST", f"/adaptive/{view['id']}/hint").json()["detail"] == "no_hint"
    for who in ("siswa.c@example.test", "teacher", "parent", "admin", "superadmin"):
        signin(other, who)
        assert other.get(f"/adaptive/{view['id']}").status_code == 403, who
        assert send(other, "POST", f"/adaptive/{view['id']}/answer", {"position": 0, "response": None}).status_code == 403, who
        assert send(other, "POST", f"/adaptive/{view['id']}/finish").status_code == 403, who
        if who != "siswa.c@example.test":
            assert send(other, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}).status_code == 403, who


def test_abandoned_session_closes_by_itself(client, tag, users):
    from app import jobs
    signin(client, "student")
    view = ok(send(client, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}))
    with SessionLocal() as db:
        row = db.get(Attempt, uuid.UUID(view["id"]))
        row.sections = [{**row.sections[0], "deadline": (now() - timedelta(hours=1)).isoformat()}]
        db.commit()
        jobs.close_expired(db)
    assert ok(client.get(f"/adaptive/{view['id']}"))["status"] == "submitted"
    assert item(client)["status"] == "evidence_pending"


def test_prerequisites_lock_and_unlock(client, tag, users):
    lesson, first = material(client, tag), sub_of(tag)
    next_tag = objective(client, "reading", "Inference")
    bank(next_tag, 20)
    later = material(client, next_tag, "Materi Lanjutan")
    second, me = sub_of(next_tag), users["siswaA"].id
    ok(send(client, "PUT", f"/subcompetencies/{second}/prerequisites", {"requires": [first]}))
    assert send(client, "PUT", f"/subcompetencies/{first}/prerequisites", {"requires": [second]}).json()["detail"] == "prerequisite_loop"
    assert send(client, "PUT", f"/subcompetencies/{first}/prerequisites", {"requires": [first]}).json()["detail"] == "prerequisite_loop"
    signin(client, "student")
    put_state(me, first, "LEARNING")
    put_state(me, second, "LEARNING")
    ok(client.get("/my/learning"))
    page = {i["id"]: i for s in ok(client.get("/my/learning-map"))["skills"] for i in s["items"]}
    assert page[second]["status"] == "locked" and page[second]["reason"] == "PREREQUISITE_NOT_MET" and page[second]["material"] is None
    assert page[first]["material"]["id"] == lesson
    assert [i["material_id"] for i in client.get("/my/learning").json()["items"]] == [lesson]  # AC-17
    assert client.get(f"/materials/{later}").status_code == 403
    for mode in ("practice", "check"):
        assert send(client, "POST", "/adaptive", {"mode": mode, "skill": "reading", "subcompetency_id": second}).json()["detail"] == "locked"
    put_state(me, first, "MASTERED")
    assert later in [i["material_id"] for i in client.get("/my/learning").json()["items"]]


def test_unlicensed_material_is_never_recommended(client, tag, users):
    lesson, me = material(client, tag), users["siswaA"].id
    ok(send(client, "POST", f"/materials/{lesson}/flags", {"is_standard": False}))
    put_state(me, sub_of(tag), "LEARNING")
    signin(client, "student")
    assert client.get("/my/learning").json()["items"] == []
    assert state(me, sub_of(tag)).state == "PRACTICE"


def test_running_session_keeps_its_parameters(client, other, tag, users):
    """AC-15."""
    signin(other, "student")
    view = ok(send(other, "POST", "/adaptive", {"mode": "placement", "skill": "reading"}))
    engine_values(client, stopping={"min_items": 5, "max_items": 5})
    done = run(other, "placement")
    assert done["id"] == view["id"] and done["number"] > 5
    old = decisions(users["siswaA"].id, "PLACEMENT")[-1].config_id
    signin(client, "siswa.c@example.test")
    assert run(client, "placement")["number"] <= 6
    assert decisions(users["siswaC"].id, "PLACEMENT")[-1].config_id != old


def test_nobody_changes_mastery_by_hand(client, tag, users):
    """AC-12, AC-13."""
    sub, me = sub_of(tag), users["siswaA"].id
    put_state(me, sub, "PRACTICE")
    for who in ("teacher", "principal", "admin", "superadmin", "student", "parent"):
        signin(client, who)
        assert send(client, "PATCH", f"/users/{me}/learning-map/{sub}", {"state": "MASTERED"}).status_code == 403, who
    assert logged("change_mastery", users["guru"].id, "denied") and state(me, sub).state == "PRACTICE"
    signin(client, "student")
    run(client, "practice", sub=sub)
    signin(client, "teacher")
    page = ok(client.get(f"/users/{me}/learning-map"))
    assert next(s for s in page["skills"] if s["skill"] == "reading")["items"][0]["reason"]
    reasons = ok(client.get(f"/users/{me}/decisions"))
    assert reasons[0]["version"] == 1 and {r["rule"] for r in reasons} >= {"FSM", "DDA"}
    assert client.get(f"/users/{users['siswaA'].id}/decisions?subcompetency_id={sub}").json() == reasons
    signin(client, "parent")
    assert client.get(f"/users/{me}/learning-map").status_code == 200 and client.get(f"/users/{me}/decisions").status_code == 403
    assert client.get(f"/users/{users['siswaB'].id}/learning-map").status_code == 403
    for who in ("guru2@example.test", "admin.lain@example.test", "superadmin", "siswa.c@example.test"):
        signin(client, who)
        assert client.get(f"/users/{me}/learning-map").status_code == 403, who
        assert client.get(f"/users/{me}/progress").status_code == 403, who


def test_decisions_are_append_only(client, tag, users):
    signin(client, "student")
    run(client, "placement", stop=1)
    for sql in ("UPDATE decisions SET rule = 'X'", "DELETE FROM decisions"):
        with pytest.raises(DBAPIError), engine.begin() as c:
            c.execute(text(sql))


def test_class_assessment_also_feeds_the_map(client, other, third, tag, users):
    from .test_sprint10 import assessment, begin, put, right, section
    sub, me = sub_of(tag), users["siswaA"].id
    put_state(me, sub, "ASSESSMENT")
    signin(other, "teacher")
    row = assessment(other, [section(count=10, max_difficulty=10)])
    signin(third, "student")
    view = begin(third, row)
    for a in answers(view["id"]):
        assert put(third, view, a.position, right(a)).status_code == 200
    ok(send(third, "POST", f"/attempts/{view['id']}/sections/0/finish"))
    assert state(me, sub).state == "MASTERED"
