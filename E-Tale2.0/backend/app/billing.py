"""Mesin tagihan (SUB-02, SUB-03, SUB-05, FEE-02, FEE-04, MKT-05).

Aturan PRD 3.2: tagihan = jumlah hari aktif x harga, dan hari saat akun dinonaktifkan tetap dihitung.
Tagihan bulanan terbit setelah bulannya selesai. Tagihan tahunan terbit di muka; selisih karena akun
bertambah atau berkurang masuk sebagai penyesuaian di tagihan tahunan berikutnya.
"""
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import clock
from .clock import WIB, add_months, day, month_end, month_start
from .models import ClassStudent, Foundation, School, SchoolSettings
from .models_billing import (BillingSettings, CommissionRule, Earning, Invoice, InvoiceItem, LicenseSpan, PriceRate,
                             Promo, Subscription)
from .models_content import License, LicenseClass, Material, MaterialVersion, Product

ACCOUNT_ROLES = ("foundation", "principal", "school_admin", "teacher", "parent", "student")
RANK = {role: n for n, role in enumerate(ACCOUNT_ROLES)}
COVERED_BY_FEE = ("student", "parent")  # akunnya sudah termasuk biaya belajar


def rounded(numerator: int, denominator: int) -> int:
    """Pembulatan ke rupiah terdekat; setengah dibulatkan menjauhi nol."""
    sign = -1 if numerator < 0 else 1
    return sign * ((2 * abs(numerator) + denominator) // (2 * denominator))


def split(amount: int, system_pct: int, school_pct: int, has_creator: bool) -> dict[str, tuple[int, int]]:
    """Bagi hasil: {pihak: (persen, rupiah)}. Sisa pembulatan masuk ke sistem, jadi jumlahnya selalu pas."""
    school = amount * school_pct // 100
    creator_pct = 100 - system_pct - school_pct if has_creator else 0
    creator = amount * creator_pct // 100
    parts = {"system": (system_pct, amount - school - creator), "school": (school_pct, school)}
    if has_creator:
        parts["creator"] = (creator_pct, creator)
    return parts


# --- Akun aktif ---
@dataclass
class Account:
    user_id: uuid.UUID
    role: str
    days: set[int] = field(default_factory=set)


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, time.min, WIB), datetime.combine(end, time.min, WIB) + timedelta(days=1)


def _span_days(span: LicenseSpan, start: date, end: date) -> range:
    first = max(day(span.started_at), start)
    last = min(day(span.ended_at), end) if span.ended_at else end
    return range(first.toordinal(), last.toordinal() + 1)


def accounts(db: Session, start: date, end: date, *, school_id=None, foundation_id=None) -> dict[uuid.UUID, Account]:
    """Satu orang dihitung satu akun per sekolah, walaupun rolenya beberapa. Hari yang sama tidak dihitung dua kali."""
    low, high = _bounds(start, end)
    holder = LicenseSpan.school_id == school_id if school_id else LicenseSpan.foundation_id == foundation_id
    found: dict[uuid.UUID, Account] = {}
    for span in db.scalars(select(LicenseSpan).where(holder, LicenseSpan.started_at < high,
                                                     or_(LicenseSpan.ended_at.is_(None), LicenseSpan.ended_at >= low))):
        row = found.setdefault(span.user_id, Account(span.user_id, span.role))
        if RANK[span.role] < RANK[row.role]:
            row.role = span.role
        row.days.update(_span_days(span, start, end))
    return {i: a for i, a in found.items() if a.days}


def drop_shared_teachers(db: Session, school_id: uuid.UUID, rows: dict[uuid.UUID, Account], start: date, end: date):
    """Pengaturan "guru di dua sekolah dihitung satu": harinya hanya dihitung di sekolah tempat ia lebih dulu bertugas."""
    setting = db.get(SchoolSettings, school_id)
    teachers = [i for i, a in rows.items() if a.role == "teacher"]
    if not setting or setting.shared_teacher != "once" or not teachers:
        return
    spans = defaultdict(lambda: defaultdict(list))
    for span in db.scalars(select(LicenseSpan).where(LicenseSpan.user_id.in_(teachers), LicenseSpan.role == "teacher")):
        spans[span.user_id][span.school_id].append(span)
    for user_id, by_school in spans.items():
        first = {s: (min(x.started_at for x in found), str(s)) for s, found in by_school.items()}
        for other, found in by_school.items():
            if other != school_id and first[other] < first[school_id] and covering(db, db.get(School, other)):
                for span in found:
                    rows[user_id].days.difference_update(_span_days(span, start, end))
        if not rows[user_id].days:
            del rows[user_id]


# --- Langganan ---
def covering(db: Session, school: School, month: date | None = None) -> Subscription | None:
    """Langganan yang berlaku untuk sekolah ini: miliknya sendiri, atau milik yayasannya.
    Dengan month: termasuk yang baru berakhir di bulan itu, supaya bulan terakhirnya tetap ditagih."""
    running = Subscription.status == "active"
    if month:
        running = running | (Subscription.ended_on >= month)
    holders = [Subscription.school_id == school.id]
    if school.foundation_id:
        holders.append(Subscription.foundation_id == school.foundation_id)
    for holder in holders:
        found = db.scalar(select(Subscription).where(holder, running)
                          .order_by(Subscription.ended_on.desc().nulls_first()).limit(1))
        if found:
            return found
    return None


def covered_schools(db: Session, sub: Subscription) -> list[School]:
    if sub.school_id:
        return [db.get(School, sub.school_id)]
    own = select(Subscription.school_id).where(Subscription.school_id.is_not(None), Subscription.status == "active")
    return list(db.scalars(select(School).where(School.foundation_id == sub.foundation_id, School.id.not_in(own))
                           .order_by(School.code)))


def quota_of(sub: Subscription) -> int | None:
    return sub.quota if sub.quota is not None else sub.plan.quota


def usage_now(db: Session, sub: Subscription) -> dict:
    """Akun aktif saat ini per sekolah dan role."""
    today = clock.today()
    schools = []
    for school in covered_schools(db, sub):
        by_role: dict[str, int] = defaultdict(int)
        for a in active_now(accounts(db, today, today, school_id=school.id), db).values():
            by_role[a.role] += 1
        schools.append({"id": str(school.id), "code": school.code, "name": school.name, "roles": dict(by_role),
                        "total": sum(by_role.values())})
    admins = len(active_now(accounts(db, today, today, foundation_id=sub.foundation_id), db)) if sub.foundation_id else 0
    return {"schools": schools, "foundation_admins": admins, "total": admins + sum(s["total"] for s in schools)}


def active_now(rows: dict[uuid.UUID, Account], db: Session) -> dict[uuid.UUID, Account]:
    """Akun yang dinonaktifkan hari ini masih ditagih hari ini, tetapi tidak lagi memakai kuota."""
    open_ids = set(db.scalars(select(LicenseSpan.user_id).where(LicenseSpan.user_id.in_(rows),
                                                                LicenseSpan.ended_at.is_(None)))) if rows else set()
    return {i: a for i, a in rows.items() if i in open_ids}


def quota_left(db: Session, school_id: uuid.UUID) -> int | None:
    """Sisa kuota untuk sekolah ini. None = tidak dibatasi."""
    school = db.get(School, school_id)
    sub = covering(db, school) if school else None
    quota = quota_of(sub) if sub else None
    if quota is None:
        return None
    db.refresh(sub, with_for_update=True)  # dua admin yang menambah bersamaan diantrikan
    db.flush()
    return quota - usage_now(db, sub)["total"]


# --- Tarif dan promo ---
def in_area(area: str | None, school: School | None) -> int:
    """0 = tidak cocok, 1 = berlaku umum, 2 = provinsi, 3 = kota."""
    if not area:
        return 1
    wanted = area.strip().lower()
    if school and (school.city or "").strip().lower() == wanted:
        return 3
    return 2 if school and (school.province or "").strip().lower() == wanted else 0


def fits_level(level: str | None, school: School | None) -> bool:
    return not level or bool(school and school.level == level)


def find_rate(db: Session, kind: str, cycle: str, count: int, on: date, school: School | None, *, plan_id=None,
              item: str | None = None) -> PriceRate | None:
    """Tarif paling khusus yang cocok: kota, provinsi, lalu umum; jenjang; tingkat jumlah; yang terbaru."""
    rows = db.scalars(select(PriceRate).where(
        PriceRate.kind == kind, PriceRate.cycle == cycle, PriceRate.plan_id == plan_id if plan_id else PriceRate.item == item,
        PriceRate.min_count <= max(count, 1), PriceRate.valid_from <= on,
        or_(PriceRate.valid_to.is_(None), PriceRate.valid_to >= on)))
    fitting = [r for r in rows if in_area(r.area, school) and fits_level(r.level, school)]
    return max(fitting, key=lambda r: (in_area(r.area, school), bool(r.level), r.min_count, r.valid_from, r.created_at),
               default=None)


def promos(db: Session, target: str, cycle: str, start: date, end: date) -> list[Promo]:
    return list(db.scalars(select(Promo).where(
        Promo.applies_to == target, Promo.status == "active", or_(Promo.cycle.is_(None), Promo.cycle == cycle),
        Promo.valid_from <= end, Promo.valid_to >= start).order_by(Promo.code)))


# --- Rancangan tagihan: dihitung dulu, baru disimpan ---
@dataclass
class Line:
    kind: str
    label: str
    quantity: int
    unit_price: int
    amount: int
    school: School | None = None
    days: int | None = None
    period_days: int | None = None
    ref_id: uuid.UUID | None = None
    creator_id: uuid.UUID | None = None


@dataclass
class Draft:
    kind: str
    holder: str
    start: date
    end: date
    lines: list[Line] = field(default_factory=list)
    problem: str | None = None  # kenapa tidak terbit
    subscription: Subscription | None = None
    school: School | None = None
    foundation: Foundation | None = None
    student_id: uuid.UUID | None = None
    promo: Promo | None = None
    discount: int = 0

    @property
    def subtotal(self) -> int:
        return sum(line.amount for line in self.lines)

    @property
    def total(self) -> int:
        return max(self.subtotal - self.discount, 0)

    def json(self) -> dict:
        return {"kind": self.kind, "holder": self.holder, "period_start": self.start, "period_end": self.end,
                "total": self.total, "problem": self.problem}


def best_promo(draft: Draft, found: list[Promo], eligible: set[str], months_value: int = 0):
    """Satu promo per tagihan: yang potongannya paling besar. Bonus bulan memperpanjang masa, bukan memotong harga."""
    best_worth = 0
    for promo in found:
        base = sum(x.amount for x in draft.lines
                   if x.kind in eligible and in_area(promo.area, x.school) and fits_level(promo.level, x.school))
        if base <= 0:
            continue
        cut = {"percent": rounded(base * promo.value, 100), "amount": min(promo.value, base), "months": 0}[promo.kind]
        worth = cut or months_value * promo.value
        if worth > best_worth:
            best_worth, draft.promo, draft.discount = worth, promo, cut
    if draft.promo and draft.promo.kind == "months":
        draft.end = month_end(add_months(month_start(draft.end), draft.promo.value))


def _role_lines(db: Session, sub: Subscription, school: School | None, rows: dict, price: int, start: date, end: date,
                yearly: bool) -> list[Line]:
    length = (end - start).days + 1
    lines = []
    for role in ACCOUNT_ROLES:
        group = [a for a in rows.values() if a.role == role]
        if not group:
            continue
        free = role in COVERED_BY_FEE and sub.students_paid_by == "parent"
        unit = 0 if free else price
        days = sum(len(a.days) for a in group)
        amount = unit * len(group) * 12 if yearly else rounded(unit * days, length)
        lines.append(Line(role, role, len(group), unit, amount, school, None if yearly else days,
                          None if yearly else length))
    return lines


def subscription_draft(db: Session, sub: Subscription, month: date) -> Draft | None:
    """None = tidak ada yang perlu ditagih untuk bulan ini (sudah tercakup tagihan tahunan, atau belum mulai)."""
    school = db.get(School, sub.school_id) if sub.school_id else None
    foundation = db.get(Foundation, sub.foundation_id) if sub.foundation_id else None
    yearly = sub.cycle == "yearly"
    end = month_end(month)
    if sub.started_on > end or (sub.ended_on and sub.ended_on < month):
        return None
    past = list(db.scalars(select(Invoice).where(Invoice.subscription_id == sub.id, Invoice.status != "void")
                           .order_by(Invoice.period_start)))
    draft = Draft("subscription", (school or foundation).name, month, end, subscription=sub, school=school,
                  foundation=foundation)
    if any(i.period_start <= month <= i.period_end for i in past):
        draft.problem = "exists"
        return draft
    if yearly:
        draft.end = month_end(add_months(month, 11))
        if month > clock.today():
            draft.problem = "not_finished"
            return draft
        first = last = max(month, min(clock.today(), end))  # jumlah akun pada hari tagihan dihitung
    else:
        if end >= clock.today():
            draft.problem = "not_finished"
            return draft
        first, last = max(month, sub.started_on), min(end, sub.ended_on or end)

    parts: list[tuple[School | None, dict]] = []
    for unit in covered_schools(db, sub):
        rows = accounts(db, first, last, school_id=unit.id)
        drop_shared_teachers(db, unit.id, rows, first, last)
        parts.append((unit, rows))
    if foundation:
        parts.insert(0, (None, accounts(db, first, last, foundation_id=foundation.id)))
    count = sum(len(rows) for _, rows in parts)
    prices = {}
    for unit, _ in parts:
        rate = find_rate(db, "subscription", sub.cycle, count, draft.start, unit, plan_id=sub.plan_id)
        prices[unit and unit.id] = rate.price if rate else None
    if foundation and prices.get(None) is None:  # tidak ada tarif umum: pakai yang termurah dari sekolahnya
        prices[None] = min((p for p in prices.values() if p is not None), default=None)
    for unit, rows in parts:
        price = prices[unit and unit.id]
        if rows and price is None:
            draft.problem = "no_rate"
            return draft
        if rows:
            draft.lines += _role_lines(db, sub, unit, rows, price, month, end, yearly)
    if yearly:
        previous = next((i for i in reversed(past) if i.period_end < month and (i.period_end - i.period_start).days > 40), None)
        if previous:
            draft.lines += adjustments(db, sub, previous)
    best_promo(draft, promos(db, "subscription", sub.cycle, draft.start, end), set(ACCOUNT_ROLES),
               months_value=rounded(sum(x.amount for x in draft.lines if x.kind != "adjustment"), 12))
    if draft.total == 0:
        draft.problem = "zero"
    return draft


def adjustments(db: Session, sub: Subscription, previous: Invoice) -> list[Line]:
    """Selisih pemakaian sebenarnya dengan yang sudah ditagih di muka, per sekolah."""
    lines = []
    length = (previous.period_end - previous.period_start).days + 1
    schools = {i.school_id for i in previous.items if i.kind in ACCOUNT_ROLES}
    for school_id in schools:
        billed = [i for i in previous.items if i.school_id == school_id and i.kind in ACCOUNT_ROLES]
        price = max((i.unit_price for i in billed), default=0)
        rows = (accounts(db, previous.period_start, previous.period_end, school_id=school_id) if school_id else
                accounts(db, previous.period_start, previous.period_end, foundation_id=sub.foundation_id))
        if school_id:
            drop_shared_teachers(db, school_id, rows, previous.period_start, previous.period_end)
        free = COVERED_BY_FEE if sub.students_paid_by == "parent" else ()
        days = sum(len(a.days) for a in rows.values() if a.role not in free)
        used = rounded(price * 12 * days, length)
        difference = used - sum(i.amount for i in billed)
        if difference:
            lines.append(Line("adjustment", f"{previous.code}", 1, difference, difference,
                              db.get(School, school_id) if school_id else None, days, length))
    return lines


# --- Lisensi produk (Sprint 7) ---
def overlap_days(start: date | None, stop: date | None, low: date, high: date) -> int:
    if not start:
        return 0
    return max((min(stop or high, high) - max(start, low)).days + 1, 0)


def license_drafts(db: Session, month: date) -> list[Draft]:
    end = month_end(month)
    length = (end - month).days + 1
    drafts: dict[uuid.UUID, Draft] = {}
    rows = db.execute(select(License, Product, School).join(Product, Product.id == License.product_id)
                      .join(School, School.id == License.school_id)
                      .where(License.status.in_(("active", "ended")), License.started_on <= end,
                             or_(License.ended_on.is_(None), License.ended_on >= month))
                      .order_by(School.code, License.code))
    for item, product, school in rows:
        stop = min((d for d in (item.ended_on, item.contract_until) if d), default=None)
        days = overlap_days(item.started_on, stop, month, end)
        if not days:
            continue
        draft = drafts.setdefault(school.id, Draft("license", school.name, month, end, school=school))
        if product.per_user:
            first, last = max(item.started_on, month), min(stop or end, end)
            students = [a for a in accounts(db, first, last, school_id=school.id).values() if a.role == "student"]
            used = sum(len(a.days) for a in students)
            draft.lines.append(Line("license", product.name, len(students), item.price, rounded(item.price * used, length),
                                    school, used, length, product.id))
        else:
            draft.lines.append(Line("license", product.name, 1, item.price, rounded(item.price * days, length), school,
                                    days, length, product.id))
    for draft in drafts.values():
        if db.scalar(select(Invoice.id).where(Invoice.kind == "license", Invoice.school_id == draft.school.id,
                                              Invoice.period_start == month, Invoice.status != "void")):
            draft.problem = "exists"
        elif end >= clock.today():
            draft.problem = "not_finished"
        elif draft.total == 0:
            draft.problem = "zero"
    return list(drafts.values())


# --- Biaya belajar siswa (Sprint 8) ---
def commission_rule(db: Session, kind: str, on: date) -> CommissionRule | None:
    return db.scalar(select(CommissionRule).where(CommissionRule.kind == kind, CommissionRule.valid_from <= on)
                     .order_by(CommissionRule.valid_from.desc()).limit(1))


def version_on(db: Session, material_id: uuid.UUID, on: date) -> MaterialVersion | None:
    """Versi (dan harga) yang berlaku pada akhir hari itu."""
    _, high = _bounds(on, on)
    return db.scalar(select(MaterialVersion).where(
        MaterialVersion.material_id == material_id, MaterialVersion.published_at < high,
        or_(MaterialVersion.archived_at.is_(None), MaterialVersion.archived_at >= high))
        .order_by(MaterialVersion.number.desc()).limit(1))


def scope_students(db: Session, item: License, active: set[uuid.UUID], start: date, end: date) -> set[uuid.UUID]:
    """Siswa aktif yang mendapat materi ini: seluruh sekolah, atau anggota kelas yang dipilih pada periode itu."""
    classes = list(db.scalars(select(LicenseClass.class_id).where(LicenseClass.license_id == item.id)))
    if not classes:
        return set(active)
    low, high = _bounds(start, end)
    return active & set(db.scalars(select(ClassStudent.user_id).where(
        ClassStudent.class_id.in_(classes), ClassStudent.started_at < high,
        or_(ClassStudent.ended_at.is_(None), ClassStudent.ended_at >= low))))


def creator_licenses(db: Session, school_id: uuid.UUID, start: date, end: date):
    return db.execute(select(License, Material).join(Material, Material.id == License.material_id)
                      .where(License.school_id == school_id, License.status.in_(("active", "ended")),
                             License.started_on <= end, or_(License.ended_on.is_(None), License.ended_on >= start))
                      .order_by(License.code)).all()


def fee_items(setting: SchoolSettings | None) -> list[str]:
    if setting and setting.selling == "skill":
        return [s for s in (setting.fee_skills or "").split(",") if s]
    return ["complete"]


def student_drafts(db: Session, month: date) -> list[Draft]:
    """Satu tagihan per siswa: biaya belajar, ditambah materi Pembuat sebagai baris terpisah."""
    end = month_end(month)
    length = (end - month).days + 1
    result: list[Draft] = []
    for school in db.scalars(select(School).order_by(School.code)):
        sub = covering(db, school, month)
        if not sub or sub.students_paid_by != "parent" or sub.started_on > end:
            continue
        shell = Draft("student", school.name, month, end, school=school)
        if end >= clock.today():
            result.append(Draft(**{**shell.__dict__, "problem": "not_finished"}))
            continue
        students = {i: a for i, a in accounts(db, max(month, sub.started_on), end, school_id=school.id).items()
                    if a.role == "student"}
        if not students:
            continue
        setting = db.get(SchoolSettings, school.id)
        cycle = setting.fee_cycle if setting else "monthly"
        items = fee_items(setting)
        rates = {i: find_rate(db, "learning", cycle, len(students), month, school, item=i) for i in items}
        # Materi pembuat: harga per siswa aktif per bulan, tidak prorata.
        extras = []
        for item, material in creator_licenses(db, school.id, month, end):
            version = version_on(db, material.id, end)
            if version and version.price:
                extras.append((material, version, scope_students(db, item, set(students), max(month, item.started_on),
                                                                 min(end, item.ended_on or end))))
        problem = ("no_items" if not items else "no_rate" if not all(rates.values()) else
                   "no_commission" if not commission_rule(db, "learning", end)
                   or (extras and not commission_rule(db, "material", end)) else None)
        if problem:
            result.append(Draft(**{**shell.__dict__, "problem": problem}))
            continue
        billed = set(db.scalars(select(Invoice.student_id).where(
            Invoice.kind == "student", Invoice.school_id == school.id, Invoice.period_start == month,
            Invoice.status != "void")))
        prepaid = set(db.scalars(select(Invoice.student_id).join(InvoiceItem).where(
            Invoice.kind == "student", Invoice.school_id == school.id, Invoice.status != "void", InvoiceItem.kind == "fee",
            Invoice.period_start < month, Invoice.period_end >= end)))
        found = promos(db, "learning", cycle, month, end)
        for student_id, account in sorted(students.items(), key=lambda x: str(x[0])):
            draft = Draft("student", school.name, month, end, school=school, student_id=student_id)
            result.append(draft)
            if student_id in billed:
                draft.problem = "exists"
                continue
            if student_id not in prepaid:
                for item in items:
                    price = rates[item].price
                    if cycle == "yearly":
                        draft.lines.append(Line("fee", item, 1, price, price * 12, school))
                    else:
                        days = len(account.days)
                        draft.lines.append(Line("fee", item, 1, price, rounded(price * days, length), school, days, length))
                if cycle == "yearly":
                    draft.end = month_end(add_months(month, 11))
                best_promo(draft, found, {"fee"}, months_value=sum(r.price for r in rates.values()))
            for material, version, users in extras:
                if student_id in users:
                    draft.lines.append(Line("material", version.title, 1, version.price, version.price, school,
                                            ref_id=material.id, creator_id=material.creator_id))
            if draft.total == 0:
                draft.problem = "zero"
    return result


# --- Simpan ---
def due_days(db: Session) -> int:
    row = db.get(BillingSettings, 1)
    return row.due_days if row else 14


def save(db: Session, draft: Draft) -> Invoice:
    today = clock.today()
    invoice = Invoice(kind=draft.kind, subscription_id=draft.subscription.id if draft.subscription else None,
                      school_id=draft.school.id if draft.school else None,
                      foundation_id=draft.foundation.id if draft.foundation else None, student_id=draft.student_id,
                      period_start=draft.start, period_end=draft.end, issued_on=today,
                      due_on=today + timedelta(days=due_days(db)), subtotal=draft.subtotal, discount=draft.discount,
                      total=draft.total, promo_id=draft.promo.id if draft.promo else None)
    invoice.items = [InvoiceItem(position=n, kind=x.kind, school_id=x.school.id if x.school else None, ref_id=x.ref_id,
                                 label=x.label, quantity=x.quantity, days=x.days, period_days=x.period_days,
                                 unit_price=x.unit_price, amount=x.amount) for n, x in enumerate(draft.lines)]
    db.add(invoice)
    db.flush()
    if draft.kind == "student":
        add_earnings(db, draft, invoice)
    return invoice


def add_earnings(db: Session, draft: Draft, invoice: Invoice):
    """FEE-04. Potongan promo mengurangi dasar komisi biaya belajar, bukan harga materi Pembuat."""
    on = month_end(draft.start)
    fees = [n for n, x in enumerate(draft.lines) if x.kind == "fee"]
    fee_total = sum(draft.lines[n].amount for n in fees)
    left = draft.discount
    for n, (line, item) in enumerate(zip(draft.lines, invoice.items)):
        base = line.amount
        if line.kind == "fee" and fee_total:
            cut = left if n == fees[-1] else draft.discount * line.amount // fee_total
            left -= cut
            base -= cut
        rule = commission_rule(db, "material" if line.kind == "material" else "learning", on)
        for party, (pct, amount) in split(base, rule.system_pct, rule.school_pct, bool(line.creator_id)).items():
            db.add(Earning(item_id=item.id, invoice_id=invoice.id, period=draft.start, party=party,
                           school_id=draft.school.id, creator_id=line.creator_id if party == "creator" else None,
                           material_id=line.ref_id, pct=pct, base=base, amount=amount))


def drafts_for(db: Session, month: date) -> list[Draft]:
    subs = db.scalars(select(Subscription).where(or_(Subscription.status == "active", Subscription.ended_on >= month))
                      .order_by(Subscription.code))
    return [d for d in (subscription_draft(db, s, month) for s in subs) if d] + license_drafts(db, month) + student_drafts(db, month)


# --- Tunggakan (PRD 3.2.1) ---
LEVELS = ("ok", "warning", "read_only", "hidden", "blocked")


def level_for(days_late: int) -> str:
    """Hari 0 = tanggal jatuh tempo."""
    if days_late < 0:
        return "ok"
    if days_late < 7:
        return "warning"
    if days_late == 7:
        return "read_only"
    return "hidden" if days_late < 14 else "blocked"


def worst(levels) -> str:
    return max(levels, key=LEVELS.index, default="ok")


def arrears(db: Session, school_ids, foundation_ids) -> tuple[dict, dict]:
    """Tagihan langganan terlama yang belum dibayar, per sekolah dan per yayasan: {id: (level, invoice)}."""
    today = clock.today()
    schools: dict = {}
    foundations: dict = {}
    overdue = list(db.scalars(select(Invoice).where(Invoice.kind == "subscription", Invoice.status == "open",
                                                    Invoice.due_on <= today).order_by(Invoice.due_on)))
    if not overdue:
        return schools, foundations
    owner = {s: f for s, f in db.execute(select(School.id, School.foundation_id).where(School.id.in_(school_ids)))}
    for invoice in overdue:
        state = (level_for((today - invoice.due_on).days), invoice)
        if invoice.foundation_id in foundation_ids:
            foundations.setdefault(invoice.foundation_id, state)
        if invoice.school_id in owner:
            schools.setdefault(invoice.school_id, state)
        elif invoice.foundation_id:
            # Sekolah yang ikut tagihan gabungan, selama masih di yayasan itu.
            for school_id in {i.school_id for i in invoice.items} & set(owner):
                if owner[school_id] == invoice.foundation_id:
                    schools.setdefault(school_id, state)
    return schools, foundations


def license_overdue(db: Session, school_id: uuid.UUID) -> bool:
    """Akses materi berbayar berhenti bila tagihan lisensinya lewat jatuh tempo (PRD 3.4)."""
    return db.scalar(select(func.count()).select_from(Invoice).where(
        Invoice.kind == "license", Invoice.school_id == school_id, Invoice.status == "open",
        Invoice.due_on < clock.today())) > 0
