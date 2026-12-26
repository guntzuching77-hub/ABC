"""RPT-01..05: angka laporan. Semua dihitung di database supaya tetap ringan untuk banyak sekolah."""
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import Float, cast, func, or_, select, true
from sqlalchemy.orm import Session

from . import clock
from .deps import fail
from .models import SCHOOL_ROLES, AuditLog, ClassStudent, LoginSession, School, SchoolClass, User, UserRole
from .models_billing import SKILLS, Earning, Invoice, Payment, Subscription
from .models_content import Attempt, License, Material, MaterialVersion, Objective, Product, Subcompetency
from .models_learning import LearnerState, LearningTask, StudyItem, count_materials


@dataclass(frozen=True)
class Period:
    """Satu bulan (2026-12) atau satu tahun (2026), menurut kalender WIB."""
    name: str
    first: date
    last: date

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first, time.min, clock.WIB)

    @property
    def end(self) -> datetime:
        return datetime.combine(self.last + timedelta(days=1), time.min, clock.WIB)

    def holds(self, column):
        return (column >= self.start) & (column < self.end)

    def before(self) -> "Period":
        previous = self.first - timedelta(days=1)
        return period(previous.strftime("%Y-%m" if "-" in self.name else "%Y"))


def period(text: str) -> Period:
    text = text or clock.today().strftime("%Y-%m")
    if re.fullmatch(r"20\d\d", text):
        return Period(text, date(int(text), 1, 1), date(int(text), 12, 31))
    if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", text):
        first = date(int(text[:4]), int(text[5:]), 1)
        return Period(text, first, clock.month_end(first))
    fail(422, "bad_period")


def by_skill(column, where: list, *more):
    """Rata-rata nilai per skill dari attempts.scores. Latihan tidak dihitung sebagai nilai."""
    parts = func.jsonb_each(Attempt.scores).table_valued("key", "value").lateral("parts")
    value = cast(parts.c.value.op("->>")("score"), Float)
    return (select(column, parts.c.key, *more, func.avg(value), func.count(value)).select_from(Attempt).join(parts, true())
            .where(Attempt.status == "submitted", Attempt.mode != "practice", *where).group_by(column, parts.c.key, *more))


def skill_averages(db: Session, column, where: list) -> dict:
    """{kunci: {skill: rata-rata}}. Tiap siswa dihitung sekali, supaya angka sekolah, kelas, dan tren selalu sama."""
    student = by_skill(column.label("group"), where, Attempt.student_id).subquery()
    group, skill, _, average, _ = student.c
    result: dict = {}
    for key, name, value in db.execute(select(group, skill, func.avg(average)).where(average.is_not(None)).group_by(group, skill)):
        result.setdefault(key, {})[name] = round(value, 1)
    return result


def trend(db: Session, where: list, until: Period, months: int = 6) -> list[dict]:
    """Rata-rata per skill untuk beberapa bulan terakhir."""
    first = clock.add_months(clock.month_start(until.last), 1 - months)
    start = Period("", first, until.last)
    month = func.to_char(func.timezone("Asia/Jakarta", Attempt.submitted_at), "YYYY-MM")
    found = skill_averages(db, month, [start.holds(Attempt.submitted_at), *where])
    names = [clock.add_months(first, n).strftime("%Y-%m") for n in range(months)]
    return [{"month": n, "scores": {s: found.get(n, {}).get(s) for s in SKILLS}} for n in names]


def study_counts(db: Session, column, where: list, when: Period) -> dict:
    """{kunci: {done, late, open}}. Selesai dalam periode; terlambat = selesai lewat tenggat atau belum selesai saat tenggat lewat."""
    today = clock.today()
    done = (StudyItem.status == "done") & when.holds(StudyItem.completed_at)
    late = (done & StudyItem.late) | ((StudyItem.status == "open") & (StudyItem.due_on < today) & StudyItem.due_on.between(when.first, when.last))
    rows = db.execute(select(column, count_materials().filter(done), count_materials().filter(late), count_materials().filter(StudyItem.status == "open"))
                      .where(StudyItem.status != "cancelled", *where).group_by(column))
    return {key: {"done": d, "late": l, "open": o} for key, d, l, o in rows}


def mastered_counts(db: Session, column, *joins, where=()) -> dict:
    query = select(column, func.count()).select_from(LearnerState)
    for target, on in joins:
        query = query.join(target, on)
    return dict(db.execute(query.where(LearnerState.state == "MASTERED", *where).group_by(column)).all())


def active_users(db: Session, schools, when: Period) -> dict[tuple, int]:
    """{(sekolah, role): user yang membuka E-TALE dalam periode}"""
    seen = select(LoginSession.user_id).where(LoginSession.last_seen_at >= when.start, LoginSession.created_at < when.end)
    rows = db.execute(select(UserRole.school_id, UserRole.role, func.count(UserRole.user_id.distinct()))
                      .where(UserRole.school_id.in_(schools), UserRole.user_id.in_(seen)).group_by(UserRole.school_id, UserRole.role))
    return {(s, r): n for s, r, n in rows}


def attempt_counts(db: Session, column, where: list, when: Period) -> dict:
    return dict(db.execute(select(column, func.count()).where(Attempt.status == "submitted", Attempt.mode != "practice",
                                                              when.holds(Attempt.submitted_at), *where).group_by(column)).all())


# --- Satu sekolah: siswa, kelas, guru, assessment, materi (RPT-01) ---
def school_report(db: Session, school: School, when: Period, class_ids: set[uuid.UUID] | None = None) -> dict:
    """class_ids: batasi ke kelas yang diajar guru."""
    room_rule = [] if class_ids is None else [SchoolClass.id.in_(class_ids)]
    rooms = {r.id: r for r in db.scalars(select(SchoolClass).where(SchoolClass.school_id == school.id, *room_rule).order_by(SchoolClass.name))}
    people = db.execute(select(User.id, User.code, User.name, ClassStudent.class_id).join(ClassStudent, ClassStudent.user_id == User.id)
                        .where(ClassStudent.class_id.in_(rooms), ClassStudent.ended_at.is_(None)).order_by(User.name)).all()
    if class_ids is None:  # siswa sekolah ini yang belum masuk kelas
        placed = {p.id for p in people}
        loose = db.execute(select(User.id, User.code, User.name).join(UserRole, UserRole.user_id == User.id).where(
            UserRole.role == "student", UserRole.school_id == school.id, User.status == "active").order_by(User.name)).all()
        people = [*people, *((i, code, name, None) for i, code, name in loose if i not in placed)]
    ids = {p[0] for p in people}
    mine = [Attempt.school_id == school.id, Attempt.student_id.in_(ids)]
    scores = skill_averages(db, Attempt.student_id, [*mine, when.holds(Attempt.submitted_at)])
    study = study_counts(db, StudyItem.student_id, [StudyItem.school_id == school.id, StudyItem.student_id.in_(ids)], when)
    tests = attempt_counts(db, Attempt.student_id, mine, when)
    mastered = mastered_counts(db, LearnerState.student_id, where=[LearnerState.student_id.in_(ids)])
    none = {"done": 0, "late": 0, "open": 0}
    students = [{"id": str(i), "code": code, "name": name, "class_id": str(room) if room else None, "class": rooms[room].name if room else None,
                 "scores": {s: scores.get(i, {}).get(s) for s in SKILLS}, "assessments": tests.get(i, 0), "mastered": mastered.get(i, 0),
                 **study.get(i, none)} for i, code, name, room in people]
    classes = [{"id": str(i), "name": r.name, "grade": r.grade, **gather([s for s in students if s["class_id"] == str(i)])} for i, r in rooms.items()]
    return {"period": when.name, "school": {"id": str(school.id), "name": school.name, "code": school.code},
            "summary": gather(students), "classes": classes, "students": students, "trend": trend(db, mine, when)}


def gather(students: list[dict]) -> dict:
    """Rata-rata kelas atau sekolah = rata-rata nilai siswanya."""
    scores = {}
    for s in SKILLS:
        known = [x["scores"][s] for x in students if x["scores"][s] is not None]
        scores[s] = round(sum(known) / len(known), 1) if known else None
    return {"students": len(students), "scores": scores, **{k: sum(x[k] for x in students) for k in ("assessments", "mastered", "done", "late", "open")}}


def teacher_activity(db: Session, school_id: uuid.UUID, when: Period) -> list[dict]:
    """PR-02: yang dilakukan guru dalam periode, dari data dan log."""
    teachers = db.execute(select(User.id, User.code, User.name).join(UserRole, UserRole.user_id == User.id).where(
        UserRole.role == "teacher", UserRole.school_id == school_id, User.status == "active").order_by(User.name)).all()
    ids = [t.id for t in teachers]
    logged: dict = {}
    for actor, action, n in db.execute(select(AuditLog.actor_id, AuditLog.action, func.count()).where(
            AuditLog.actor_id.in_(ids), AuditLog.school_id == school_id, AuditLog.result == "ok", when.holds(AuditLog.time),
            AuditLog.action.in_(("create_assessment", "score_answer", "send_message", "create_recommendation", "create_question")))
            .group_by(AuditLog.actor_id, AuditLog.action)):
        logged.setdefault(actor, {})[action] = n
    tasks = dict(db.execute(select(LearningTask.teacher_id, func.count()).where(
        LearningTask.school_id == school_id, LearningTask.kind == "task", when.holds(LearningTask.created_at)).group_by(LearningTask.teacher_id)).all())
    seen = dict(db.execute(select(LoginSession.user_id, func.max(LoginSession.last_seen_at)).where(LoginSession.user_id.in_(ids))
                           .group_by(LoginSession.user_id)).all())
    return [{"id": str(i), "code": code, "name": name, "tasks": tasks.get(i, 0), "assessments": logged.get(i, {}).get("create_assessment", 0),
             "reviews": logged.get(i, {}).get("score_answer", 0), "messages": logged.get(i, {}).get("send_message", 0),
             "recommendations": logged.get(i, {}).get("create_recommendation", 0), "last_seen": seen.get(i)} for i, code, name in teachers]


def material_usage(db: Session, schools, when: Period) -> list[dict]:
    """PR-07: siapa saja yang diberi, membuka, dan menyelesaikan tiap materi."""
    done = (StudyItem.status == "done") & when.holds(StudyItem.completed_at)
    opened = when.holds(StudyItem.opened_at)
    rows = db.execute(select(Material.id, Material.code, MaterialVersion.title, Subcompetency.skill, func.count(StudyItem.student_id.distinct()),
                             func.count(StudyItem.student_id.distinct()).filter(opened), func.count(StudyItem.student_id.distinct()).filter(done))
                      .join(StudyItem, StudyItem.material_id == Material.id).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .join(Objective, Objective.id == MaterialVersion.objective_id)
                      .join(Subcompetency, Subcompetency.id == Objective.subcompetency_id)
                      .where(StudyItem.school_id.in_(schools), StudyItem.status != "cancelled",
                             or_(when.holds(StudyItem.created_at), opened, done))
                      .group_by(Material.id, Material.code, MaterialVersion.title, Subcompetency.skill).order_by(Material.code))
    return [{"id": str(i), "code": code, "name": title, "skill": skill, "given": g, "opened": o, "done": d}
            for i, code, title, skill, g, o, d in rows]


# --- Keuangan ---
def money_of(db: Session, schools, when: Period, foundations=()) -> dict:
    """Tagihan dalam periode, tunggakan hari ini, dan komisi sekolah. {sekolah: {...}}; None = tagihan gabungan yayasan."""
    today = clock.today()
    result: dict = {s: {"billed": 0, "paid": 0, "overdue": 0, "commission": 0} for s in (*schools, None)}
    mine = or_(Invoice.school_id.in_(schools), Invoice.foundation_id.in_(foundations)) if foundations else Invoice.school_id.in_(schools)
    inside = Invoice.issued_on.between(when.first, when.last)
    for school_id, billed, paid, overdue in db.execute(
            select(Invoice.school_id, func.coalesce(func.sum(Invoice.total).filter(inside), 0),
                   func.coalesce(func.sum(Invoice.total).filter(inside & (Invoice.status == "paid")), 0),
                   func.coalesce(func.sum(Invoice.total).filter((Invoice.status == "open") & (Invoice.due_on < today)), 0))
            .where(mine, Invoice.status != "void", Invoice.kind != "student").group_by(Invoice.school_id)):
        result[school_id if school_id in result else None] = {"billed": int(billed), "paid": int(paid), "overdue": int(overdue), "commission": 0}
    for school_id, amount in db.execute(select(Earning.school_id, func.sum(Earning.amount)).where(
            Earning.school_id.in_(schools), Earning.party == "school", Earning.period.between(when.first, when.last)).group_by(Earning.school_id)):
        result[school_id]["commission"] = int(amount)
    return result


def student_fees(db: Session, school_id: uuid.UUID, when: Period) -> dict:
    """RPT-03: tagihan siswa sekolah ini."""
    today = clock.today()
    rows = db.execute(select(Invoice, User.code, User.name).join(User, User.id == Invoice.student_id).where(
        Invoice.kind == "student", Invoice.school_id == school_id, Invoice.status != "void",
        Invoice.issued_on.between(when.first, when.last)).order_by(Invoice.due_on, User.name)).all()
    items = [{"id": str(i.id), "code": i.code, "student_code": code, "student": name, "total": i.total, "due_on": i.due_on,
              "status": "overdue" if i.status == "open" and i.due_on < today else i.status} for i, code, name in rows]
    return {"billed": sum(i["total"] for i in items), "paid": sum(i["total"] for i in items if i["status"] == "paid"),
            "overdue": sum(i["total"] for i in items if i["status"] == "overdue"), "items": items}


# --- Yayasan (RPT-02) ---
def compare_schools(db: Session, schools: list[School], when: Period, foundations=()) -> list[dict]:
    ids = [s.id for s in schools]
    if not ids:
        return []
    now_scores = skill_averages(db, Attempt.school_id, [Attempt.school_id.in_(ids), when.holds(Attempt.submitted_at)])
    old_scores = skill_averages(db, Attempt.school_id, [Attempt.school_id.in_(ids), when.before().holds(Attempt.submitted_at)])
    study = study_counts(db, StudyItem.school_id, [StudyItem.school_id.in_(ids)], when)
    active, money = active_users(db, ids, when), money_of(db, ids, when, foundations)
    total = {(s, r): n for s, r, n in db.execute(select(UserRole.school_id, UserRole.role, func.count()).join(User, User.id == UserRole.user_id).where(
        UserRole.school_id.in_(ids), User.status == "active").group_by(UserRole.school_id, UserRole.role))}
    mastered = mastered_counts(db, UserRole.school_id, (UserRole, (UserRole.user_id == LearnerState.student_id) & (UserRole.role == "student")),
                               where=[UserRole.school_id.in_(ids)])
    result = []
    for s in schools:
        scores, old = now_scores.get(s.id, {}), old_scores.get(s.id, {})
        result.append({"id": str(s.id), "code": s.code, "name": s.name, "scores": {k: scores.get(k) for k in SKILLS},
                       "change": {k: round(scores[k] - old[k], 1) if k in scores and k in old else None for k in SKILLS},
                       **{k: study.get(s.id, {}).get(k, 0) for k in ("done", "late", "open")}, "mastered": mastered.get(s.id, 0),
                       "users": {r: total.get((s.id, r), 0) for r in SCHOOL_ROLES}, "active": {r: active.get((s.id, r), 0) for r in SCHOOL_ROLES},
                       **money[s.id]})
    return result


# --- Platform (RPT-05) ---
def platform_report(db: Session, when: Period) -> dict:
    """Hanya angka gabungan, tanpa data pribadi."""
    today = clock.today()
    schools = list(db.scalars(select(School).where(School.status == "active").order_by(School.name)))
    ids = [s.id for s in schools]
    rows = compare_schools(db, schools, when)
    # MRR: tagihan terbaru tiap langganan yang masih aktif, dibagi jumlah bulannya, ditambah lisensi bulanan. Tagihan bulanan
    # baru terbit setelah bulannya selesai, jadi yang dihitung adalah tagihan yang mencakup akhir bulan lalu atau sesudahnya.
    recurring = 0.0
    recent = (select(Invoice.period_start, Invoice.period_end, Invoice.total).distinct(Invoice.kind, Invoice.subscription_id, Invoice.school_id)
              .outerjoin(Subscription, Subscription.id == Invoice.subscription_id)
              .where(Invoice.kind.in_(("subscription", "license")), Invoice.status != "void", Invoice.period_start <= today,
                     Invoice.period_end >= clock.month_start(today) - timedelta(days=1),
                     or_(Invoice.subscription_id.is_(None), Subscription.status == "active"))
              .order_by(Invoice.kind, Invoice.subscription_id, Invoice.school_id, Invoice.period_start.desc()))
    for first, last, total in db.execute(recent):
        months = max((last.year - first.year) * 12 + last.month - first.month + 1, 1)
        recurring += total / months
    # Perpanjangan: langganan yang aktif sejak sebelum periode dan masih aktif sampai akhirnya.
    old = list(db.execute(select(Subscription.ended_on).where(Subscription.started_on < when.first,
                                                              or_(Subscription.ended_on.is_(None), Subscription.ended_on >= when.first))))
    kept = sum(ended is None or ended > min(when.last, today) for ended, in old)
    buyers = db.execute(select(func.count(License.school_id.distinct()), func.count()).where(License.status == "active")).one()
    income = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).join(Invoice, Invoice.id == Payment.invoice_id).where(
        Payment.status == "verified", Payment.paid_on.between(when.first, when.last)))
    sales = db.execute(select(Product.name, func.count(License.id)).join(License, License.product_id == Product.id).where(License.status == "active")
                       .group_by(Product.name).order_by(func.count(License.id).desc()).limit(10)).all()
    study = [sum(r[k] for r in rows) for k in ("done", "late", "open")]
    states = dict(db.execute(select(LearnerState.state, func.count()).group_by(LearnerState.state)).all())
    assessed = sum(states.values()) - states.get("NOT_STARTED", 0)
    actions = dict(db.execute(select(AuditLog.action, func.count()).where(when.holds(AuditLog.time), AuditLog.result == "ok", AuditLog.action.in_(
        ("create_task", "create_assessment", "score_answer", "send_message", "create_recommendation"))).group_by(AuditLog.action)).all())
    return {"period": when.name, "mrr": round(recurring), "income": int(income), "renewal": {"due": len(old), "kept": kept,
            "rate": round(100 * kept / len(old), 1) if old else None},
            "buyers": {"schools": buyers[0], "licenses": buyers[1], "of": len(schools)}, "products": [{"name": n, "schools": c} for n, c in sales],
            "completion": {"done": study[0], "late": study[1], "open": study[2], "rate": round(100 * study[0] / (study[0] + study[2]), 1) if study[0] + study[2] else None},
            "mastery": {"mastered": states.get("MASTERED", 0), "assessed": assessed, "rate": round(100 * states.get("MASTERED", 0) / assessed, 1) if assessed else None},
            "active": {r: sum(x["active"][r] for x in rows) for r in SCHOOL_ROLES}, "users": {r: sum(x["users"][r] for x in rows) for r in SCHOOL_ROLES},
            "teacher_actions": actions, "trend": trend(db, [Attempt.school_id.in_(ids)], when),
            "schools": sorted(rows, key=lambda r: -sum(r["active"].values()))[:100],
            "materials": sorted(material_usage(db, ids, when), key=lambda m: -m["opened"])[:50]}


def expiring(db: Session, days: int = 30) -> int:
    """Langganan aktif yang tagihan periodenya berakhir dalam sekian hari (SA-01)."""
    today = clock.today()
    last = (select(Invoice.subscription_id, func.max(Invoice.period_end).label("until")).where(Invoice.kind == "subscription", Invoice.status != "void")
            .group_by(Invoice.subscription_id).subquery())
    return db.scalar(select(func.count()).select_from(Subscription).join(last, last.c.subscription_id == Subscription.id).where(
        Subscription.status == "active", last.c.until.between(today, today + timedelta(days=days))))
