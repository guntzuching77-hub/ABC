"""FEE-01, FEE-04, FEE-05: persentase komisi, pendapatan, dan payout."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import School
from ..models_billing import CommissionRule, Earning, Invoice, Payout
from ..models_content import CreatorProfile, Material, MaterialVersion
from ..rbac import ALL, Ctx, context
from ..schemas_billing import NewCommission, NewPayout, PayoutPaid
from ..stamps import stamps
from .common import change, flush_or, need, one, plain, platform, school_names

router = APIRouter(tags=["fees"])
SAVE = [Depends(require_csrf)]


def commission_json(db: Session, ctx: Ctx, row: CommissionRule):
    return {"id": str(row.id), "kind": row.kind, "system_pct": row.system_pct, "school_pct": row.school_pct,
            "creator_pct": 100 - row.system_pct - row.school_pct, "valid_from": row.valid_from, **stamps(db, ctx, row)}


@router.get("/commissions")
def list_commissions(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "commission", "R", "list_commissions")
    return [commission_json(db, ctx, r) for r in db.scalars(
        select(CommissionRule).order_by(CommissionRule.kind, CommissionRule.valid_from.desc()))]


@router.post("/commissions", status_code=201, dependencies=SAVE)
def create_commission(data: NewCommission, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Perubahan persentase = aturan baru dengan tanggal berlaku; tagihan lama tidak dihitung ulang."""
    platform(db, request, ctx, "commission", "C", "create_commission")
    row = CommissionRule(**data.model_dump())
    db.add(row)
    flush_or(db, "rate_exists")
    audit(db, request, "create_commission", actor=ctx.user.id, target=row.id, detail={"after": plain(data.model_dump())})
    db.commit()
    return commission_json(db, ctx, row)


@router.delete("/commissions/{rule_id}", status_code=204, dependencies=SAVE)
def delete_commission(rule_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "commission", "D", "delete_commission", rule_id)
    row = one(db, request, ctx, CommissionRule, rule_id, "delete_commission")
    if row.valid_from <= clock.today():
        fail(409, "rate_running")
    audit(db, request, "delete_commission", actor=ctx.user.id, target=row.id)
    db.delete(row)
    db.commit()


# --- Pendapatan ---
def titles(db: Session, ids) -> dict:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return dict(db.execute(select(Material.id, MaterialVersion.title).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                           .where(Material.id.in_(wanted))).all())


def creators(db: Session, ids) -> dict:
    wanted = {i for i in ids if i}
    return dict(db.execute(select(CreatorProfile.user_id, CreatorProfile.display_name)
                           .where(CreatorProfile.user_id.in_(wanted))).all()) if wanted else {}


@router.get("/earnings")
def list_earnings(request: Request, party: Literal["", "system", "school", "creator"] = "",
                  ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Ringkasan per bulan, sekolah, dan materi. Hanya jumlah siswa, tanpa nama (CR-03).
    Yang belum dibayar siswa terpisah dari yang siap dibayarkan."""
    schools = need(db, request, ctx, "commission", "R", "list_earnings")
    rules = [Invoice.status != "void"]
    if schools != ALL:  # tiap pihak hanya melihat bagiannya sendiri
        own = []
        if schools:
            own.append((Earning.party == "school") & Earning.school_id.in_(schools))
        if ctx.has("material_creator"):
            own.append((Earning.party == "creator") & (Earning.creator_id == ctx.user.id))
        if not own:
            return {"rows": [], "totals": {"unpaid": 0, "ready": 0, "processing": 0, "paid": 0}}
        rules.append(own[0] if len(own) == 1 else own[0] | own[1])
    if party:
        rules.append(Earning.party == party)
    # unpaid: siswa belum bayar | ready: siap dibayarkan | processing: payout dibuat | paid: sudah ditransfer
    state = func.coalesce(Payout.status, func.replace(func.replace(Invoice.status, "open", "unpaid"), "paid", "ready"))
    state = func.replace(state, "pending", "processing")
    rows = db.execute(
        select(Earning.period, Earning.party, Earning.school_id, Earning.creator_id, Earning.material_id, Earning.pct,
               state.label("state"), func.count(Earning.invoice_id.distinct()), func.sum(Earning.base), func.sum(Earning.amount))
        .join(Invoice, Invoice.id == Earning.invoice_id).outerjoin(Payout, Payout.id == Earning.payout_id).where(*rules)
        .group_by(Earning.period, Earning.party, Earning.school_id, Earning.creator_id, Earning.material_id, Earning.pct, "state")
        .order_by(Earning.period.desc())).all()
    names, people, books = (school_names(db, {r[2] for r in rows}), creators(db, {r[3] for r in rows}),
                            titles(db, {r[4] for r in rows}))
    totals = {"unpaid": 0, "ready": 0, "processing": 0, "paid": 0}
    result = []
    for n, (period, who, school, creator, material, pct, status, students, base, amount) in enumerate(rows):
        totals[status] += int(amount)
        result.append({"id": str(n), "period": period, "party": who, "school_id": str(school), "school": names.get(school),
                       "creator_id": str(creator) if creator else None, "creator": people.get(creator),
                       "material": books.get(material), "pct": pct, "state": status, "students": students,
                       "base": int(base), "amount": int(amount)})
    return {"rows": result, "totals": totals}


# --- Payout: transfer manual, lalu dicatat ---
def payout_json(db: Session, ctx: Ctx, row: Payout):
    name = (db.get(School, row.school_id).name if row.school_id else creators(db, [row.creator_id]).get(row.creator_id))
    result = {"id": str(row.id), "code": row.code, "party": "school" if row.school_id else "creator", "name": name or "–",
              "amount": row.amount, "status": row.status, "paid_on": row.paid_on, "reference": row.reference,
              **stamps(db, ctx, row)}
    if ctx.has("super_admin") and row.creator_id:
        profile = db.get(CreatorProfile, row.creator_id)
        result["bank"] = {f: getattr(profile, f) for f in ("bank_name", "bank_account", "bank_holder")} if profile else None
    return result


@router.get("/payouts")
def list_payouts(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = need(db, request, ctx, "commission", "R", "list_payouts")
    query = select(Payout).order_by(Payout.created_at.desc())
    if schools != ALL:
        rule = Payout.school_id.in_(schools)
        if ctx.has("material_creator"):
            rule |= Payout.creator_id == ctx.user.id
        query = query.where(rule)
    return [payout_json(db, ctx, r) for r in db.scalars(query)]


@router.get("/payouts/ready")
def ready_payouts(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Siapa yang sudah bisa dibayar: siswanya lunas dan belum masuk payout."""
    platform(db, request, ctx, "commission", "R", "list_payouts")
    rows = db.execute(select(Earning.party, Earning.school_id, Earning.creator_id, Earning.amount)
                      .join(Invoice, Invoice.id == Earning.invoice_id)
                      .where(Invoice.status == "paid", Earning.payout_id.is_(None), Earning.party != "system")).all()
    sums: dict = {}
    for party, school, creator, amount in rows:
        key = (party, school if party == "school" else creator)
        sums[key] = sums.get(key, 0) + amount
    names = {**school_names(db, [k[1] for k in sums]), **creators(db, [k[1] for k in sums])}
    return [{"party": p, "party_id": str(i), "name": names.get(i, "–"), "amount": total}
            for (p, i), total in sorted(sums.items(), key=lambda x: -x[1]) if total > 0]


@router.post("/payouts", status_code=201, dependencies=SAVE)
def create_payout(data: NewPayout, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "commission", "C", "create_payout")
    column = Earning.school_id if data.party == "school" else Earning.creator_id
    rows = list(db.scalars(select(Earning).join(Invoice, Invoice.id == Earning.invoice_id)
                           .where(Invoice.status == "paid", Earning.payout_id.is_(None), Earning.party == data.party,
                                  column == data.party_id).with_for_update(of=Earning)))
    amount = sum(r.amount for r in rows)
    if amount <= 0:
        fail(409, "nothing_to_pay")
    if data.party == "creator":
        profile = db.get(CreatorProfile, data.party_id)
        if not profile or not profile.bank_account:
            fail(409, "no_bank_account")
    payout = Payout(amount=amount, **{f"{data.party}_id": data.party_id})
    db.add(payout)
    db.flush()
    for row in rows:
        row.payout_id = payout.id
    audit(db, request, "create_payout", actor=ctx.user.id, target=data.party_id, school=payout.school_id,
          detail={"after": {"code": payout.code, "amount": amount}})
    db.commit()
    return payout_json(db, ctx, payout)


@router.post("/payouts/{payout_id}/paid", dependencies=SAVE)
def payout_paid(payout_id: uuid.UUID, data: PayoutPaid, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    platform(db, request, ctx, "commission", "U", "pay_payout", payout_id)
    row = one(db, request, ctx, Payout, payout_id, "pay_payout")
    if row.status != "pending":
        fail(409, "payout_closed")
    if data.paid_on > clock.today():
        fail(422, "future_date")
    change(db, request, ctx, row, {"status": "paid", **data.model_dump()}, "pay_payout", school=row.school_id)
    db.commit()
    return payout_json(db, ctx, row)


@router.post("/payouts/{payout_id}/cancel", dependencies=SAVE)
def cancel_payout(payout_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Pendapatannya kembali siap dibayarkan."""
    platform(db, request, ctx, "commission", "U", "cancel_payout", payout_id)
    row = one(db, request, ctx, Payout, payout_id, "cancel_payout")
    if row.status != "pending":
        fail(409, "payout_closed")
    for earning in db.scalars(select(Earning).where(Earning.payout_id == row.id)):
        earning.payout_id = None
    change(db, request, ctx, row, {"status": "cancelled"}, "cancel_payout", school=row.school_id)
    db.commit()
    return payout_json(db, ctx, row)
