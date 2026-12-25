"""RUB-01..04, LRN-05, ADP-04: versi rubric dan parameter, penilaian guru, dan uji kesepakatan dengan nilai otomatis."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import learning, scoring
from ..adaptive import params
from ..calibration import compare
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..grading import student_view
from ..models import User, now
from ..models_content import Answer, Attempt, Subcompetency
from ..models_learning import ConfigVersion, Prerequisite, RubricScore
from ..parameters import current
from ..rbac import Ctx, assigned_students, context, deny
from ..schemas_learning import Approval, NewVersion, Prerequisites, Review
from .attempts import may_see, title
from .common import flush_or, platform
from .teaching import pending_reviews

router = APIRouter(tags=["rubrics"])
SAVE = [Depends(require_csrf)]
Kind = Literal["engine", "speaking", "writing"]


# --- Versi parameter dan rubric ---
def version_json(row: ConfigVersion, active: ConfigVersion, names: dict, ctx: Ctx) -> dict:
    who = names.get(row.created_by)
    return {"id": str(row.id), "kind": row.kind, "number": row.number, "values": row.values, "effective_at": row.effective_at,
            "reason": row.reason, "active": row.id == active.id, "is_draft": row.approved_at is None, "approved_by": row.approved_by,
            "approved_at": row.approved_at, "approved_note": row.approved_note, "created_at": row.created_at,
            "created_by": who if row.created_by == ctx.user.id else (f"User-{str(row.created_by)[:8]}" if row.created_by else None)}


def versions(db: Session, ctx: Ctx, kind: str) -> dict:
    active = current(db, kind)
    db.commit()
    rows = list(db.scalars(select(ConfigVersion).where(ConfigVersion.kind == kind).order_by(ConfigVersion.number.desc())))
    return {"kind": kind, "tbd": list(params.TBD) if kind == "engine" else [],
            "items": [version_json(r, active, {ctx.user.id: ctx.user.name}, ctx) for r in rows]}


@router.get("/config/{kind}")
def read_config(kind: Kind, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Guru melihat rubric (PRD 7.4). Parameter mesin hanya untuk Super Admin."""
    if not ctx.has("super_admin") and not (kind != "engine" and any(ctx.has(r) for r in ("teacher", "principal", "school_admin"))):
        deny(db, request, ctx, "read_config")
    return versions(db, ctx, kind)


@router.post("/config/{kind}", status_code=201, dependencies=SAVE)
def new_version(kind: Kind, data: NewVersion, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """AC-15: versi lama tetap dipakai oleh keputusan dan assessment yang sudah berjalan."""
    platform(db, request, ctx, "platform", "U", "change_config")
    try:
        values = params.checked(kind, data.values)
    except (ValueError, TypeError):
        fail(422, "bad_config")
    start = data.effective_at or now()
    if start.tzinfo is None or start < now() and data.effective_at:
        fail(422, "bad_effective_date")
    before = current(db, kind)
    if values == before.values:
        fail(409, "nothing_changed")
    last = db.scalar(select(func.max(ConfigVersion.number)).where(ConfigVersion.kind == kind))
    row = ConfigVersion(kind=kind, number=last + 1, values=values, effective_at=start, reason=data.reason)
    db.add(row)
    flush_or(db, "try_again")
    audit(db, request, "change_config", actor=ctx.user.id, target=row.id,
          detail={"before": {"kind": kind, "version": before.number, "values": before.values},
                  "after": {"kind": kind, "version": row.number, "values": values, "reason": data.reason}})
    db.commit()
    return versions(db, ctx, kind)


@router.post("/config/{kind}/{number}/approve", dependencies=SAVE)
def approve(kind: Kind, number: int, data: Approval, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """REL-04: ahli bahasa Inggris mengesahkan satu versi; namanya dicatat."""
    platform(db, request, ctx, "platform", "U", "approve_config")
    row = db.scalar(select(ConfigVersion).where(ConfigVersion.kind == kind, ConfigVersion.number == number).with_for_update())
    if not row or row.approved_at:
        fail(409, "wrong_status")
    row.approved_at, row.approved_by, row.approved_note = now(), data.approved_by, data.note
    audit(db, request, "approve_config", actor=ctx.user.id, target=row.id,
          detail={"after": {"kind": kind, "version": number, "approved_by": data.approved_by}})
    db.commit()
    return versions(db, ctx, kind)


# --- Prasyarat ---
@router.get("/prerequisites")
def list_prerequisites(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "R", "list_prerequisites")
    return {str(k): [str(i) for i in v] for k, v in learning.prerequisites(db).items()}


@router.put("/subcompetencies/{row_id}/prerequisites", dependencies=SAVE)
def set_prerequisites(row_id: uuid.UUID, data: Prerequisites, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "U", "set_prerequisites", row_id)
    wanted = set(data.requires)
    known = set(db.scalars(select(Subcompetency.id).where(Subcompetency.id.in_(wanted | {row_id}))))
    if known != wanted | {row_id}:
        fail(422, "invalid_input")
    graph = learning.prerequisites(db)
    before = graph.get(row_id, set())
    graph[row_id] = wanted
    queue, seen = list(wanted), set()
    while queue:  # prasyarat melingkar membuat semuanya terkunci selamanya
        item = queue.pop()
        if item == row_id:
            fail(422, "prerequisite_loop")
        if item not in seen:
            seen.add(item)
            queue += graph.get(item, ())
    db.execute(delete(Prerequisite).where(Prerequisite.subcompetency_id == row_id))
    db.add_all(Prerequisite(subcompetency_id=row_id, requires_id=i) for i in wanted)
    audit(db, request, "set_prerequisites", actor=ctx.user.id, target=row_id,
          detail={"before": {"requires": ", ".join(sorted(map(str, before)))}, "after": {"requires": ", ".join(sorted(map(str, wanted)))}})
    db.commit()
    return {"requires": sorted(map(str, wanted))}


# --- Penilaian guru (LRN-05) ---
@router.get("/reviews")
def list_reviews(request: Request, done: bool = False, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("teacher"):
        deny(db, request, ctx, "list_reviews")
    mine = assigned_students(ctx.user.id, ctx.school_id)
    if done:
        keys = (select(RubricScore.attempt_id, RubricScore.position).where(RubricScore.scored_by == ctx.user.id, RubricScore.status == "final"))
    else:
        keys = pending_reviews(mine)
    keys = keys.subquery()
    rows = db.execute(select(Answer, Attempt, User.name).join(keys, (keys.c.attempt_id == Answer.attempt_id) & (keys.c.position == Answer.position))
                      .join(Attempt, Attempt.id == Answer.attempt_id).join(User, User.id == Attempt.student_id)
                      .where(Attempt.student_id.in_(mine), Attempt.school_id == ctx.school_id)
                      .order_by(Attempt.submitted_at.desc() if done else Attempt.submitted_at, Answer.position).limit(200)).all()
    status = {}
    for r in db.scalars(select(RubricScore).where(RubricScore.attempt_id.in_({a.attempt_id for a, _, _ in rows}))
                        .order_by(RubricScore.created_at)):
        status[r.attempt_id, r.position] = r.status
    return [{"id": f"{a.attempt_id}:{a.position}", "attempt_id": str(a.attempt_id), "position": a.position, "student": name,
             "name": title(db, attempt), "skill": a.snapshot["skill"], "kind": a.snapshot["kind"], "submitted_at": attempt.submitted_at,
             "auto": status.get((a.attempt_id, a.position))} for a, attempt, name in rows]


def one_review(db: Session, request: Request, ctx: Ctx, attempt_id: uuid.UUID, position: int, action: str) -> tuple[Attempt, Answer]:
    attempt = db.get(Attempt, attempt_id)
    answer = db.get(Answer, (attempt_id, position)) if attempt else None
    if not answer or not ctx.has("teacher") or not may_see(db, ctx, attempt) or attempt.student_id == ctx.user.id:
        deny(db, request, ctx, action, target=attempt_id)
    if attempt.status != "submitted" or answer.snapshot["kind"] not in scoring.RUBRIC_OF or not answer.response:
        fail(409, "nothing_to_review")
    return attempt, answer


@router.get("/reviews/{attempt_id}/{position}")
def read_review(attempt_id: uuid.UUID, position: int, request: Request, proposal: bool = False, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    """Usulan otomatis hanya dibuka bila diminta, supaya penilaian guru bisa dibandingkan dengan jujur (RUB-04)."""
    attempt, answer = one_review(db, request, ctx, attempt_id, position, "read_review")
    rubric = current(db, scoring.RUBRIC_OF[answer.snapshot["kind"]])
    history = list(db.scalars(select(RubricScore).where(RubricScore.attempt_id == attempt_id, RubricScore.position == position)
                              .order_by(RubricScore.created_at.desc())))
    hidden = [r for r in history if r.status == "proposed" and r.opened_at is None]
    if proposal:
        for r in hidden:
            r.opened_at = now()
        hidden = []
    db.commit()
    return {"attempt_id": str(attempt_id), "position": position, "student": db.get(User, attempt.student_id).name, "name": title(db, attempt),
            "response": answer.response, "guide": answer.snapshot["data"].get("guide"), **student_view(answer.snapshot),
            "rubric": {"version": rubric.number, "is_draft": rubric.approved_at is None, **rubric.values},
            "proposal_waiting": bool(hidden), "history": [scoring.rubric_json(db, r, staff=True) for r in history if r not in hidden]}


@router.post("/reviews/{attempt_id}/{position}", dependencies=SAVE)
def save_review(attempt_id: uuid.UUID, position: int, data: Review, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    """Nilai guru menjadi nilai yang sah. Nilai otomatis dan nilai lama tetap tersimpan."""
    attempt, answer = one_review(db, request, ctx, attempt_id, position, "save_review")
    db.refresh(attempt, with_for_update=True)
    rubric = current(db, scoring.RUBRIC_OF[answer.snapshot["kind"]])
    if set(data.dimensions) != {d["key"] for d in rubric.values["dimensions"]}:
        fail(422, "rubric_incomplete")
    dimensions = {k: v.model_dump() for k, v in data.dimensions.items()}
    old = scoring.latest(db, attempt_id).get(position)
    row = RubricScore(attempt_id=attempt_id, position=position, config_id=rubric.id, method="teacher", scored_by=ctx.user.id,
                      dimensions=dimensions, total=params.total(rubric.values, dimensions), feedback=data.feedback, status="proposed",
                      finished_at=now())
    db.add(row)
    db.flush()
    scoring.finalize(db, row)
    audit(db, request, "score_answer", actor=ctx.user.id, target=attempt.student_id, school=attempt.school_id,
          detail={"before": {"total": old.total if old and old.status == "final" else None},
                  "after": {"total": row.total, "rubric": rubric.number}})
    db.commit()
    return scoring.rubric_json(db, row, staff=True)


# --- RUB-04 ---
@router.get("/calibration/{kind}")
def calibration(kind: Literal["speaking", "writing"], request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Bandingkan nilai otomatis dengan nilai guru untuk jawaban yang sama. Hanya angka, tanpa data siswa."""
    platform(db, request, ctx, "platform", "R", "read_calibration")
    limit = current(db).values["scoring"]
    names = [d["key"] for d in current(db, kind).values["dimensions"]]
    db.commit()
    rows = db.scalars(select(RubricScore).join(ConfigVersion, ConfigVersion.id == RubricScore.config_id).where(
        ConfigVersion.kind == kind, RubricScore.total.is_not(None)).order_by(RubricScore.created_at))
    pairs: dict = {}
    for r in rows:
        pairs.setdefault((r.attempt_id, r.position), {}).setdefault(r.method, r)  # penilaian pertama tiap pihak, belum saling terpengaruh
    both = [(p["auto"], p["teacher"]) for p in pairs.values() if len(p) == 2  # hanya guru yang menilai sebelum melihat usulan
            and (p["auto"].opened_at is None or p["auto"].opened_at > p["teacher"].finished_at)]
    result = {"samples": len(both), "needed": limit["min_samples"], "max_gap": limit["max_gap"],
              "total": compare([(a.total, t.total) for a, t in both]),
              "dimensions": [{"key": k, **compare([(a.dimensions[k]["score"], t.dimensions[k]["score"]) for a, t in both
                                                   if k in a.dimensions and k in t.dimensions])} for k in names]}
    enough = result["samples"] >= limit["min_samples"]
    result["verdict"] = "not_enough" if not enough else "pass" if result["total"]["gap"] <= limit["max_gap"] else "fail"
    return result
