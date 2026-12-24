"""Sprint 8 (FEE-01..05): biaya belajar, tagihan siswa, komisi, payout."""
import uuid
from datetime import date

import pytest
from sqlalchemy import select, update

from app import billing, clock
from app.db import SessionLocal
from app.main import app
from app.models import User
from app.models_billing import Earning, Invoice, LicenseSpan
from app.models_content import License, MaterialVersion

from .conftest import Client
from .content_helpers import (commissions, creator_material, creator_ready, learning_rate, objective, ok, paid_by_parents)
from .test_rbac import ids, send, signin
from .test_sprint6 import backdate, invoices, moment, only_active, pay, people, plan, run, subscribe

TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


def adopt(client, other, material, classes=()):
    """Sekolah CONTOH memakai materi Pembuat sejak Oktober."""
    signin(other, "admin")
    asked = ok(send(other, "POST", "/licenses", {"material_id": material, "class_ids": list(classes)}), 201)
    signin(other, "principal")
    ok(send(other, "POST", f"/licenses/{asked['id']}/approve"))
    with SessionLocal() as db:
        db.execute(update(License).values(started_on=date(2026, 10, 1)))
        db.execute(update(MaterialVersion).values(published_at=moment(date(2026, 10, 1))))
        db.commit()


def student_bills(client):
    return [client.get(f"/invoices/{i['id']}").json() for i in invoices(client, kind="student", size=100)]


def test_split_matches_prd_and_never_loses_a_rupiah():
    assert billing.split(2_000_000, 30, 20, True) == {"system": (30, 600_000), "school": (20, 400_000), "creator": (50, 1_000_000)}
    for amount in (1, 7, 99, 101, 12345):
        assert sum(v for _, v in billing.split(amount, 33, 33, True).values()) == amount
        assert sum(v for _, v in billing.split(amount, 65, 35, False).values()) == amount


def test_prd_commission_example_100_students(client, other, third):
    """PRD: Rp20.000 x 100 siswa; sistem 30%, sekolah 20%, Pembuat 50% = 600 ribu, 400 ribu, 1 juta."""
    schools, _ = ids()
    signin(client, "superadmin")
    tag = objective(client)
    creator = creator_ready(client, third)
    material = creator_material(client, third, tag, 20000)
    paid_by_parents(client)
    learning_rate(client, 100000)
    commissions(client)
    adopt(client, other, material)
    only_active("superadmin@example.test")
    people("student", 100, school_id=uuid.UUID(schools["CONTOH"]))
    backdate()
    run(client)
    with SessionLocal() as db:
        db.execute(update(User).where(User.email.in_(["pembuat@example.test", "admin@example.test"])).values(status="active"))
        rows = db.scalars(select(Earning).where(Earning.material_id.is_not(None))).all()
        got = {p: sum(r.amount for r in rows if r.party == p) for p in ("system", "school", "creator")}
        db.commit()
    assert got == {"system": 600_000, "school": 400_000, "creator": 1_000_000}
    # Pembuat hanya melihat jumlah, tanpa nama siswa
    signin(third, "creator")
    seen = third.get("/earnings").json()
    assert [(r["party"], r["students"], r["amount"], r["state"]) for r in seen["rows"]] == [("creator", 100, 1_000_000, "unpaid")]
    assert "Akun Uji" not in third.get("/earnings").text
    signin(other, "admin")
    own = other.get("/earnings").json()["rows"]
    assert {r["party"] for r in own} == {"school"} and sum(r["amount"] for r in own) == 400_000 + 3_000_000
    assert creator


def test_student_invoice_lines_prorata_and_class_scope(client, other, third, users):
    signin(client, "superadmin")
    tag = objective(client)
    creator_ready(client, third)
    material = creator_material(client, third, tag, 20000)
    paid_by_parents(client)
    learning_rate(client, 90000)
    commissions(client)
    signin(other, "admin")
    ok(send(other, "POST", "/users", {"name": "Siswa Baru", "role": "student", "email": "baru@example.test",
                                      "school_id": ids()[0]["CONTOH"]}), 201)
    rooms = [c["id"] for c in other.get("/classes").json()]
    adopt(client, other, material, rooms)
    backdate()
    with SessionLocal() as db:
        db.execute(update(LicenseSpan).where(LicenseSpan.user_id == users["siswaB"].id).values(started_at=moment(date(2026, 11, 21))))
        from app.models import ClassStudent
        db.execute(update(ClassStudent).values(started_at=moment(date(2026, 1, 1))))
        db.commit()
    run(client)
    bills = student_bills(client)
    totals = sorted(b["total"] for b in bills if b["school"] == "Sekolah Contoh")
    # B: 10 dari 30 hari = 30.000 + materi penuh; siswa baru tanpa kelas: tidak kena materi
    assert totals == [50000, 90000, 110000, 110000]
    full = next(b for b in bills if b["total"] == 110000)
    assert [(i["kind"], i["amount"]) for i in full["items"]] == [("fee", 90000), ("material", 20000)]
    # siswa, guru, orang tua, dan admin di tagihan sekolah: siswa dan orang tua sudah termasuk biaya belajar
    school = client.get(f"/invoices/{invoices(client, kind='subscription')[0]['id']}").json()
    assert all(i["amount"] == 0 for i in school["items"] if i["kind"] in ("student", "parent"))
    # orang tua hanya melihat tagihan anaknya, dan bisa membuka kuitansinya
    signin(third, "parent")
    seen = third.get("/invoices").json()["items"]
    assert len(seen) == 1
    mine = third.get(f"/invoices/{seen[0]['id']}").json()
    assert mine["total"] == 110000
    stranger = next(b["id"] for b in bills if b["id"] != seen[0]["id"])
    assert third.get(f"/invoices/{stranger}").status_code == 403
    assert send(third, "POST", f"/invoices/{seen[0]['id']}/payments", {"amount": 1, "paid_on": "2026-12-05"}).status_code == 403
    assert run(client)["created"] == 0  # tidak dobel


def test_fee_per_skill_and_missing_setup(client):
    schools, _ = ids()
    signin(client, "superadmin")
    subscribe(client, plan(client), students="parent", school_id=schools["CONTOH"])
    backdate()
    problems = lambda: {r["problem"] for r in run(client, preview=True)["rows"] if r["kind"] == "student" and r["problem"]}  # noqa: E731
    assert problems() == {"no_rate"}
    learning_rate(client, 100000)
    assert problems() == {"no_commission"}
    commissions(client)
    ok(send(client, "PATCH", f"/schools/{schools['CONTOH']}/settings", {"selling": "skill"}))
    assert problems() == {"no_items"}
    ok(send(client, "PATCH", f"/schools/{schools['CONTOH']}/settings", {"fee_skills": "reading,writing"}))
    learning_rate(client, 30000, "reading")
    learning_rate(client, 45000, "writing", level="SD")  # jenjang lain: tidak cocok
    assert problems() == {"no_rate"}
    learning_rate(client, 40000, "writing")
    run(client)
    assert {b["total"] for b in student_bills(client)} == {70000}


def test_payout_only_after_students_paid(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    creator = creator_ready(client, third)
    material = creator_material(client, third, tag, 20000)
    paid_by_parents(client)
    learning_rate(client, 100000)
    commissions(client)
    adopt(client, other, material)
    backdate()
    run(client)
    ask = {"party": "creator", "party_id": creator}
    assert client.get("/payouts/ready").json() == []
    assert send(client, "POST", "/payouts", ask).json()["detail"] == "nothing_to_pay"
    bills = [b for b in student_bills(client) if b["school"] == "Sekolah Contoh"]
    for b in bills[:2]:
        pay(client, b["id"], b["total"])
    ready = {r["party"]: r["amount"] for r in client.get("/payouts/ready").json()}
    assert ready == {"creator": 20000, "school": 2 * (30000 + 4000)}
    made = ok(send(client, "POST", "/payouts", ask), 201)
    assert made["amount"] == 20000 and made["bank"]["bank_account"] == "123456"
    assert send(client, "POST", "/payouts", ask).json()["detail"] == "nothing_to_pay"  # tidak dibayar dua kali
    signin(third, "creator")
    assert third.get("/earnings").json()["totals"] == {"unpaid": 10000, "ready": 0, "processing": 20000, "paid": 0}
    ok(send(client, "POST", f"/payouts/{made['id']}/paid", {"paid_on": "2026-12-05", "reference": "TRF-1"}))
    assert third.get("/earnings").json()["totals"]["paid"] == 20000
    assert third.get("/payouts").json()[0]["status"] == "paid" and "bank" not in third.get("/payouts").json()[0]
    # tagihan yang pendapatannya sudah dibayarkan tidak bisa dibatalkan
    assert send(client, "POST", f"/invoices/{bills[0]['id']}/void", {"reason": "coba"}).status_code == 409
    signin(third, "admin.lain@example.test")
    assert third.get("/payouts").json() == [] and third.get("/earnings").json()["rows"] == []
    for who in ("teacher", "student", "parent"):
        signin(third, who)
        assert third.get("/earnings").status_code == 403


def test_yearly_fee_is_billed_once(client):
    schools, _ = ids()
    signin(client, "superadmin")
    subscribe(client, plan(client), students="parent", school_id=schools["CONTOH"])
    ok(send(client, "PATCH", f"/schools/{schools['CONTOH']}/settings", {"fee_cycle": "yearly"}))
    learning_rate(client, 100000, cycle="yearly")
    commissions(client)
    backdate()
    run(client, "2026-10")
    with SessionLocal() as db:
        rows = db.scalars(select(Invoice).where(Invoice.kind == "student")).all()
        assert {(r.total, r.period_end) for r in rows} == {(1_200_000, date(2027, 9, 30))}
        count = len(rows)
    run(client, "2026-11")
    assert len(student_bills(client)) == count
