"""Penghubung mesin adaptif dengan database: status siswa, keputusan, dan rekomendasi (Sprint 13 dan 14).

Aturannya ada di app/adaptive. Semua perubahan LearnerState lewat step(), yang selalu mencatat Decision.
"""
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import clock
from .adaptive import dda, fsm, placement, rules, zpd
from .content import student_materials
from .grading import MANUAL
from .models import now
from .models_content import Answer, Attempt, Material, MaterialVersion, Objective, Subcompetency
from .models_learning import ConfigVersion, Decision, LearnerProfile, LearnerState, Prerequisite, StudyItem
from .notify import notify, parents
from .parameters import current

STUDY = ("LEARNING", "REINFORCEMENT")
READY_FOR_CHECK = ("ASSESSMENT", "EVIDENCE_PENDING", "REVIEW", "MASTERED")


def subcompetencies(db: Session, skill: str) -> list[Subcompetency]:
    return list(db.scalars(select(Subcompetency).where(Subcompetency.skill == skill, Subcompetency.status == "active")
                           .order_by(Subcompetency.code)))


def lock_states(db: Session, student_id: uuid.UUID, ids) -> dict[uuid.UUID, LearnerState]:
    """Baris status dibuat bila belum ada, lalu dikunci menurut urutan yang tetap."""
    ids = sorted(set(ids))
    if not ids:
        return {}
    db.execute(insert(LearnerState).values([{"student_id": student_id, "subcompetency_id": i, "state": "NOT_STARTED",
                                             "evidence": {}, "failures": 0, "updated_at": now()} for i in ids])
               .on_conflict_do_nothing())
    rows = db.scalars(select(LearnerState).where(LearnerState.student_id == student_id, LearnerState.subcompetency_id.in_(ids))
                      .order_by(LearnerState.subcompetency_id).with_for_update().execution_options(populate_existing=True))
    return {r.subcompetency_id: r for r in rows}


def prerequisites(db: Session) -> dict[uuid.UUID, set[uuid.UUID]]:
    result: dict = {}
    for sub, needs in db.execute(select(Prerequisite.subcompetency_id, Prerequisite.requires_id)):
        result.setdefault(sub, set()).add(needs)
    return result


def mastered_ids(db: Session, student_id: uuid.UUID) -> set[uuid.UUID]:
    return set(db.scalars(select(LearnerState.subcompetency_id).where(LearnerState.student_id == student_id,
                                                                      LearnerState.state == "MASTERED")))


def missing(db: Session, student_id: uuid.UUID, subcompetency_id: uuid.UUID) -> set[uuid.UUID]:
    """Prasyarat yang belum dikuasai."""
    needs = prerequisites(db).get(subcompetency_id, set())
    return needs - mastered_ids(db, student_id) if needs else set()


def record(db: Session, config: ConfigVersion, student_id, school_id, rule: str, reason: str, *, sub=None, attempt=None,
           evidence: dict | None = None, output: dict | None = None):
    db.add(Decision(student_id=student_id, school_id=school_id, subcompetency_id=sub, attempt_id=attempt.id if attempt else None,
                    config_id=config.id, rule=rule, reason=reason, evidence=evidence or {}, output=output or {}))


def step(db: Session, config: ConfigVersion, st: LearnerState, school_id, event: str, *, rule: str = "FSM", reason: str,
         attempt=None, evidence: dict | None = None, **output):
    """Satu perpindahan FSM. BadMove bila tidak ada di tabel."""
    before, st.state = st.state, fsm.move(st.state, event)
    st.reason, st.updated_at = reason, now()
    if st.state in STUDY:
        st.due_on = clock.today() + timedelta(days=config.values["srs"]["deadline_days"])
        st.first_due_on = None
    if st.state == "MASTERED" and not st.mastered_at:
        st.mastered_at = now()
    record(db, config, st.student_id, school_id, rule, reason, sub=st.subcompetency_id, attempt=attempt, evidence=evidence,
           output={"from": before, "to": st.state, "event": event, **output})


# --- Rekomendasi materi (ENG-04) ---
def candidates(db: Session, student_id, school_id, subcompetency_id) -> list[dict]:
    rows = db.execute(select(Material.id, Material.code, MaterialVersion.difficulty, MaterialVersion.content, Subcompetency.skill)
                      .join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .join(Objective, Objective.id == MaterialVersion.objective_id)
                      .join(Subcompetency, Subcompetency.id == Objective.subcompetency_id)
                      .where(Subcompetency.id == subcompetency_id, Material.status == "active")).all()
    if not rows:
        return []
    licensed, met = student_materials(db, student_id, school_id), not missing(db, student_id, subcompetency_id)
    return [{"id": i, "code": code, "difficulty": level, "skill": skill, "blocks": len(content), "licensed": i in licensed,
             "prerequisites_met": met} for i, code, level, content, skill in rows]


def recommend(db: Session, st: LearnerState, school_id, config: ConfigVersion):
    """Pastikan status belajar punya satu materi terbuka dari mesin; tanpa materi, lanjut ke latihan."""
    if st.state not in STUDY or missing(db, st.student_id, st.subcompetency_id):
        return
    found = candidates(db, st.student_id, school_id, st.subcompetency_id)
    usable = {m["id"] for m in found if m["licensed"]}
    items = list(db.scalars(select(StudyItem).where(StudyItem.student_id == st.student_id, StudyItem.task_id.is_(None),
                                                    StudyItem.subcompetency_id == st.subcompetency_id)))
    opened = [i for i in items if i.status == "open"]
    for item in opened:  # lisensinya berakhir sebelum selesai
        if item.material_id not in usable:
            item.status = "cancelled"
    if any(i.status == "open" for i in opened):
        return
    done = {i.material_id for i in items if i.status == "done"}
    fresh = [m for m in found if m["id"] not in done]
    pool = fresh or (found if st.state == "REINFORCEMENT" else [])  # penguatan boleh memakai materi yang sama lagi
    profile = db.get(LearnerProfile, st.student_id)
    ranked = zpd.rank(pool, {"level": st.level or config.values["placement"]["start"], "focus": profile.focus if profile else []},
                      config.values["zpd"])
    if not ranked:
        event = "material_done" if st.state == "LEARNING" else "reinforced"
        step(db, config, st, school_id, event, rule="ZPD", reason="NO_MATERIAL_LEFT")
        return
    best = ranked[0]
    db.add(StudyItem(student_id=st.student_id, school_id=school_id, material_id=best["id"], subcompetency_id=st.subcompetency_id,
                     due_on=st.due_on or clock.today()))
    db.flush()
    record(db, config, st.student_id, school_id, "ZPD", "MATERIAL_SELECTED", sub=st.subcompetency_id,
           evidence={"level": st.level, "candidates": len(ranked)}, output={"material_id": str(best["id"]), "score": best["score"]})


def refresh(db: Session, student_id, school_id):
    """Lengkapi rekomendasi yang hilang, misalnya setelah prasyarat terbuka atau lisensi berubah."""
    config = current(db)
    ids = db.scalars(select(LearnerState.subcompetency_id).where(LearnerState.student_id == student_id,
                                                                 LearnerState.state.in_(STUDY)))
    for st in lock_states(db, student_id, ids).values():
        recommend(db, st, school_id, config)


def material_done(db: Session, student_id, school_id, subcompetency_id):
    config = current(db)
    st = lock_states(db, student_id, [subcompetency_id])[subcompetency_id]
    if st.state in STUDY and not missing(db, student_id, subcompetency_id):
        step(db, config, st, school_id, "material_done" if st.state == "LEARNING" else "reinforced", reason="MATERIAL_COMPLETED")


# --- Hasil attempt (ENG-02, ENG-03, ENG-05) ---
def weight(answer: Answer, stop: dict) -> int:
    return stop["manual_weight"] if answer.snapshot["kind"] in MANUAL else 1


def trail(answers: list[Answer], stop: dict) -> list[dict]:
    return [{"score": a.score, "weight": weight(a, stop)} for a in answers]


def summary(answers: list[Answer], stop: dict) -> dict:
    known = [(a.score, weight(a, stop)) for a in answers if a.score is not None]
    total = sum(w for _, w in known)
    return {"score": round(100 * sum(s * w for s, w in known) / total, 2) if total else None, "items": total,
            "pending": sum(a.score is None for a in answers)}


def config_of(db: Session, attempt: Attempt) -> ConfigVersion:
    """Assessment yang sudah dimulai tetap memakai versi parameternya sendiri (AC-15)."""
    saved = (attempt.state or {}).get("config_id")
    return db.get(ConfigVersion, uuid.UUID(saved)) if saved else current(db)


def process(db: Session, attempt: Attempt):
    """Pakai hasil satu attempt yang sudah dikirim, satu kali saja. Yang menunggu penilaian diproses setelah dinilai."""
    db.flush()
    db.refresh(attempt, with_for_update=True)
    if attempt.status != "submitted" or attempt.processed_at:
        return
    config = config_of(db, attempt)
    answers = list(db.scalars(select(Answer).where(Answer.attempt_id == attempt.id).order_by(Answer.position)))
    pending = any(a.score is None for a in answers)
    grouped: dict = {}
    for a in answers:
        grouped.setdefault(a.subcompetency_id, []).append(a)
    ids = {attempt.subcompetency_id} if attempt.subcompetency_id else set(grouped)
    if attempt.mode == "placement":
        ids = {s.id for s in subcompetencies(db, attempt.skill)} | set(grouped)
    states = lock_states(db, attempt.student_id, ids)
    args = (db, attempt, config, states, grouped, pending)
    if attempt.mode == "placement":
        _placement(*args, answers)
    elif attempt.mode == "practice":
        _practice(*args)
    else:
        for sub, st in states.items():
            _assessment(db, attempt, config, st, grouped.get(sub, []), pending)
    if not pending:
        for sub in grouped:
            adjust(db, attempt, config, states[sub])
        attempt.processed_at = now()
    db.flush()
    refresh(db, attempt.student_id, attempt.school_id)


def _placement(db, attempt, config, states, grouped, pending, answers):
    p = config.values
    result = placement.evaluate(trail(answers, p["stopping"]), p["placement"]["start"], p["placement"], p["stopping"])
    evidence = {"items": result["items"], "scored": result["scored"], "moves": result["moves"], "attempt_id": str(attempt.id)}
    waiting = [st for st in states.values() if st.state == "INITIAL_ASSESSMENT"]
    if pending or not result["done"]:  # AC-05
        for st in waiting:
            st.evidence = {**evidence, "score": None, "incomplete": True, "pending": pending, "at": now().isoformat()}
            st.reason = "WAITING_FOR_SCORE" if pending else "EVIDENCE_NOT_ENOUGH"
        record(db, config, attempt.student_id, attempt.school_id, "R1_EVIDENCE",
               "WAITING_FOR_SCORE" if pending else "EVIDENCE_NOT_ENOUGH", attempt=attempt, evidence=evidence,
               output={"skill": attempt.skill})
        return
    for st in waiting:
        for n, moved in enumerate(result["moves"]):
            step(db, config, st, attempt.school_id, "level_moved", rule="PLACEMENT",
                 reason="PLACEMENT_UP" if moved["to"] > moved["from"] else "PLACEMENT_DOWN", attempt=attempt,
                 evidence={"score": moved["score"], "items": moved["items"]}, level=moved["to"], move=n + 1)
        st.level, st.level_since = result["level"], now()
        step(db, config, st, attempt.school_id, "placed", rule="PLACEMENT", reason=result["reason"], attempt=attempt,
             evidence=evidence, level=result["level"])
        mine = summary(grouped.get(st.subcompetency_id, []), p["stopping"])
        st.evidence = {**mine, "attempt_id": str(attempt.id), "at": now().isoformat()}
        good = mine["items"] > 0
        step(db, config, st, attempt.school_id, "evidence_ok" if good else "evidence_weak", rule="PLACEMENT",
             reason="PROFILE_READY" if good else "EVIDENCE_NOT_ENOUGH", attempt=attempt, evidence=mine)


def _practice(db, attempt, config, states, grouped, pending):
    for sub, st in states.items():
        if st.state == "PRACTICE" and any(a.response for a in grouped.get(sub, [])):
            step(db, config, st, attempt.school_id, "practice_sent", reason="PRACTICE_SENT", attempt=attempt,
                 evidence=summary(grouped[sub], config.values["stopping"]))


def _assessment(db, attempt: Attempt, config, st: LearnerState, answers, pending):
    """Check dari mesin, atau assessment guru yang cukup banyak soalnya untuk subkompetensi ini."""
    p = config.values
    result = summary(answers, p["stopping"])
    mastery = p["mastery"]
    if attempt.mode == "check":
        full = placement.evaluate(trail(answers, p["stopping"]), st.level or p["placement"]["start"], p["placement"], p["stopping"])
        valid = full["done"] and not pending
    else:
        needed = mastery["retention_items"] if st.state == "MASTERED" else mastery["min_items"]
        if st.state not in READY_FOR_CHECK or pending or result["items"] < needed:
            return
        valid = True
    evidence = {**result, "attempt_id": str(attempt.id), "at": now().isoformat(), "late": attempt.late}
    if st.state == "MASTERED" and not valid:
        return
    if st.state == "EVIDENCE_PENDING":
        if not valid:
            st.evidence = evidence
            return
        step(db, config, st, attempt.school_id, "ready", reason="STUDENT_READY", attempt=attempt)
    if st.state not in READY_FOR_CHECK:
        return
    if valid:
        st.failures = st.failures + 1 if result["score"] < mastery["struggle"] else 0
    facts = {"valid": valid, "prerequisites_met": not missing(db, st.student_id, st.subcompetency_id),
             "was_mastered": st.state == "MASTERED", "failures": st.failures, "score": result["score"] or 0,
             "items": result["items"]}
    choice = rules.decide(facts, mastery)
    st.evidence = evidence
    log = {"rule": choice["rule"], "reason": choice["reason"], "attempt": attempt, "evidence": {**result, **facts},
           "matched": choice["matched"]}
    if st.state == "MASTERED":
        if choice["event"] == "declined":
            step(db, config, st, attempt.school_id, "declined", **log)
        return
    if st.state == "REVIEW":
        if valid:
            good = result["score"] >= mastery["retention"]
            step(db, config, st, attempt.school_id, "retention_ok" if good else "retention_low",
                 **{**log, "rule": "R3_REVIEW", "reason": "RETENTION_OK" if good else "RETENTION_LOW"})
        return
    if not valid:
        step(db, config, st, attempt.school_id, "invalid", **{**log, "reason": "WAITING_FOR_SCORE" if pending else log["reason"]})
        return
    step(db, config, st, attempt.school_id, "graded", reason="ASSESSMENT_GRADED", attempt=attempt, evidence=result)
    step(db, config, st, attempt.school_id, choice["event"], **log)
    if st.state == "MASTERED":
        name = db.get(Subcompetency, st.subcompetency_id).name
        for user in (st.student_id, *parents(db, st.student_id)):
            notify(db, user, "mastered", {"title": name}, key=f"mastered:{st.student_id}:{st.subcompetency_id}:{attempt.id}",
                   link="/learning-map")


def adjust(db: Session, attempt: Attempt, config: ConfigVersion, st: LearnerState):
    """DDA: bukti dari latihan dan assessment sejak level terakhir berubah."""
    if st.level is None:
        return
    p = config.values["dda"]
    rows = list(db.scalars(select(Answer).join(Attempt, Attempt.id == Answer.attempt_id).where(
        Attempt.student_id == st.student_id, Attempt.status == "submitted", Attempt.mode != "placement",
        Answer.subcompetency_id == st.subcompetency_id, Answer.score.is_not(None), Answer.response.is_not(None),
        Answer.saved_at > st.level_since)
        .order_by(Answer.saved_at.desc(), Answer.position.desc()).limit(p["window"])))
    result = dda.evaluate([{"score": a.score, "helped": a.helped} for a in reversed(rows)], st.level, p)
    if result["reason"] != "DDA_NOT_ENOUGH":
        record(db, config, st.student_id, attempt.school_id, "DDA", result["reason"], sub=st.subcompetency_id, attempt=attempt,
               evidence=result["evidence"], output={"from": st.level, "to": result["level"]})
    if result["level"] != st.level:
        st.level, st.level_since = result["level"], now()


def completion(db: Session, student_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """Selesai atau belumnya materi, terpisah dari mastery (AC-08)."""
    rows = db.execute(select(StudyItem.subcompetency_id, func.count().filter(StudyItem.status == "open"),
                             func.count().filter(StudyItem.status == "done"), func.count(StudyItem.opened_at))
                      .where(StudyItem.student_id == student_id, StudyItem.status != "cancelled")
                      .group_by(StudyItem.subcompetency_id))
    return {i: "completed" if done and not opened else "in_progress" if done or seen else "not_started"
            for i, opened, done, seen in rows}
