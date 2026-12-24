"""Sprint 6 (SUB-01..06): tarif, prorata, tagihan, pembayaran, masa tenggang, kuota."""
import uuid
from datetime import date, datetime

import pytest
from sqlalchemy import func, select, update

from app import billing, clock
from app.clock import WIB
from app.db import SessionLocal
from app.models import AuditLog, School, User, UserRole
from app.models_billing import Invoice, LicenseSpan

from .test_rbac import ids, send, signin

TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def moment(value: date, hour=9):
    return datetime(value.year, value.month, value.day, hour, tzinfo=WIB)


def backdate(start=date(2026, 1, 1)):
    """Anggap semua akun contoh sudah aktif sejak tanggal ini."""
    with SessionLocal() as db:
        db.execute(update(LicenseSpan).values(started_at=moment(start)))
        db.commit()


def people(role, count, school_id=None, foundation_id=None):
    with SessionLocal() as db:
        for _ in range(count):
            user = User(name="Akun Uji", email=f"{uuid.uuid4().hex}@example.test", password_hash="-")
            user.roles = [UserRole(role=role, school_id=school_id, foundation_id=foundation_id)]
            db.add(user)
        db.commit()


def only_active(*emails):
    """Nonaktifkan akun contoh lain supaya hitungannya tepat."""
    with SessionLocal() as db:
        db.execute(update(User).where(User.email.not_in(emails) | User.email.is_(None)).values(status="inactive"))
        db.execute(LicenseSpan.__table__.delete())
        db.commit()


def plan(client, price=15000, *, cycle="monthly", quota=None, **rate):
    made = send(client, "POST", "/plans", {"code": f"P{uuid.uuid4().hex[:6]}", "name": "Paket Uji", "quota": quota}).json()
    new = send(client, "POST", "/rates", {"kind": "subscription", "plan_id": made["id"], "cycle": cycle, "price": price,
                                          "valid_from": "2026-01-01", **rate})
    assert new.status_code == 201, new.text
    return made["id"]


def subscribe(client, plan_id, *, students="holder", cycle="monthly", start="2026-01-01", **holder):
    made = send(client, "POST", "/subscriptions", {"plan_id": plan_id, "cycle": cycle, "students_paid_by": students,
                                                   "started_on": start, **holder})
    assert made.status_code == 201, made.text
    return made.json()


def run(client, month="2026-11", preview=False):
    done = send(client, "POST", "/billing/run", {"month": month, "preview": preview})
    assert done.status_code == 200, done.text
    return done.json()


def invoices(client, **params):
    return client.get("/invoices", params=params).json()["items"]


def pay(client, invoice_id, amount):
    made = send(client, "POST", f"/invoices/{invoice_id}/payments", {"amount": amount, "paid_on": "2026-12-05"})
    assert made.status_code == 201, made.text
    return send(client, "POST", f"/payments/{made.json()['payment_id']}/verify")


# --- Hitungan ---
def test_prd_example_539_accounts_is_8085000(client):
    """PRD 3.2: 1 + 4 + 4 + 30 + 500 akun x Rp15.000 = Rp8.085.000."""
    schools, foundations = ids()
    signin(client, "superadmin")
    only_active("superadmin@example.test")
    school, foundation = uuid.UUID(schools["CONTOH"]), uuid.UUID(foundations["CONTOH"])
    people("foundation", 1, foundation_id=foundation)
    for role, count in (("principal", 4), ("school_admin", 4), ("teacher", 30), ("student", 500)):
        people(role, count, school_id=school)
    backdate()
    subscribe(client, plan(client), foundation_id=str(foundation))
    assert run(client)["total"] == 8_085_000
    invoice = client.get(f"/invoices/{invoices(client)[0]['id']}").json()
    assert {i["kind"]: (i["quantity"], i["amount"]) for i in invoice["items"]} == {
        "foundation": (1, 15000), "principal": (4, 60000), "school_admin": (4, 60000), "teacher": (30, 450000),
        "student": (500, 7500000)}
    assert invoice["due_on"] == "2026-12-19"


def test_prorata_counts_the_day_of_deactivation_and_parents(client):
    schools, _ = ids()
    school = uuid.UUID(schools["LUAR"])
    signin(client, "superadmin")
    only_active("superadmin@example.test")
    people("parent", 2, school_id=school)
    with SessionLocal() as db:
        first, second = db.scalars(select(LicenseSpan))
        first.started_at, first.ended_at = moment(date(2026, 11, 1)), moment(date(2026, 11, 10), 0)  # 10 hari
        second.started_at = moment(date(2026, 11, 30), 23)                                           # 1 hari
        db.commit()
    subscribe(client, plan(client, 30000), school_id=schools["LUAR"])
    assert run(client)["total"] == 11 * 1000
    item = client.get(f"/invoices/{invoices(client)[0]['id']}").json()["items"][0]
    assert (item["kind"], item["quantity"], item["days"], item["period_days"]) == ("parent", 2, 11, 30)


def test_database_records_active_days_for_every_path(client, users):
    """Nonaktif, aktif lagi, tambah role, dan pindah sekolah tercatat tanpa bantuan kode aplikasi."""
    def spans(user):
        with SessionLocal() as db:
            rows = db.scalars(select(LicenseSpan).where(LicenseSpan.user_id == user.id)).all()
            return sorted((r.role, r.ended_at is None) for r in rows)

    signin(client, "admin")
    a = users["siswaA"]
    assert spans(a) == [("student", True)]
    send(client, "PATCH", f"/users/{a.id}", {"status": "inactive"})
    assert spans(a) == [("student", False)]
    send(client, "PATCH", f"/users/{a.id}", {"status": "active"})
    assert spans(a) == [("student", False), ("student", True)]
    schools, _ = ids()
    signin(client, "foundation")
    assert send(client, "POST", f"/users/{a.id}/transfer", {"school_id": schools["CONTOH2"]}).status_code == 200
    assert spans(a) == [("student", False), ("student", False), ("student", True)]
    with SessionLocal() as db:  # Super Admin dan Pembuat Materi tidak pernah ditagih
        assert not db.scalar(select(func.count()).select_from(LicenseSpan).where(
            LicenseSpan.user_id.in_([users["superadmin"].id, users["pembuat"].id])))
        rows = billing.accounts(db, TODAY, TODAY, school_id=uuid.UUID(schools["CONTOH"]))
        assert all(len(r.days) == 1 for r in rows.values())


def test_teacher_in_two_schools_follows_setting(client, users):
    schools, foundations = ids()
    backdate()
    signin(client, "superadmin")
    subscribe(client, plan(client, 30000), foundation_id=foundations["CONTOH"])
    with SessionLocal() as db:  # CONTOH2 lebih dulu
        db.execute(update(LicenseSpan).where(LicenseSpan.user_id == users["guru"].id,
                                             LicenseSpan.school_id == uuid.UUID(schools["CONTOH2"]))
                   .values(started_at=moment(date(2025, 1, 1))))
        db.commit()

    def teachers():
        with SessionLocal() as db:
            found = {}
            for code in ("CONTOH", "CONTOH2"):
                i = uuid.UUID(schools[code])
                rows = billing.accounts(db, date(2026, 11, 1), date(2026, 11, 30), school_id=i)
                billing.drop_shared_teachers(db, i, rows, date(2026, 11, 1), date(2026, 11, 30))
                found[code] = sum(r.role == "teacher" for r in rows.values())
            return found

    assert teachers() == {"CONTOH": 2, "CONTOH2": 1}
    for code in ("CONTOH", "CONTOH2"):
        send(client, "PATCH", f"/schools/{schools[code]}/settings", {"shared_teacher": "once"})
    assert teachers() == {"CONTOH": 1, "CONTOH2": 1}


def test_most_specific_rate_and_promo(client):
    schools, _ = ids()
    backdate()
    signin(client, "superadmin")
    send(client, "PATCH", f"/schools/{schools['LUAR']}", {"city": "Bandung", "province": "Jawa Barat", "level": "SMP"})
    p = plan(client, 10000)
    for extra in ({"price": 9000, "area": "Jawa Barat"}, {"price": 8000, "area": "bandung"},
                  {"price": 7000, "area": "Bandung", "level": "SMP"}, {"price": 5000, "area": "Bandung", "level": "SMP", "min_count": 2},
                  {"price": 1, "area": "Surabaya"}, {"price": 2, "valid_from": "2026-12-01"}):
        made = send(client, "POST", "/rates", {"kind": "subscription", "plan_id": p, "cycle": "monthly", "valid_from": "2026-01-01", **extra})
        assert made.status_code == 201, made.text
    subscribe(client, p, school_id=schools["LUAR"])  # 1 akun
    promo = {"applies_to": "subscription", "valid_from": "2026-11-01", "valid_to": "2026-11-30", "name": "Promo"}
    send(client, "POST", "/promos", {**promo, "code": "KECIL", "kind": "percent", "value": 10})
    send(client, "POST", "/promos", {**promo, "code": "BESAR", "kind": "amount", "value": 2000, "area": "Bandung"})
    send(client, "POST", "/promos", {**promo, "code": "LAIN", "kind": "percent", "value": 90, "area": "Medan"})
    assert run(client, preview=True)["total"] == 5000 and invoices(client) == []
    assert run(client)["total"] == 5000
    invoice = client.get(f"/invoices/{invoices(client)[0]['id']}").json()
    assert (invoice["subtotal"], invoice["discount"]) == (7000, 2000)


def test_yearly_is_prepaid_with_bonus_and_settled_next_year(client, monkeypatch):
    schools, _ = ids()
    backdate()
    signin(client, "superadmin")
    subscribe(client, plan(client, 10000, cycle="yearly"), cycle="yearly", start="2026-01-15", school_id=schools["LUAR"])
    monkeypatch.setattr(clock, "today", lambda: date(2026, 1, 20))
    assert run(client, "2026-01")["total"] == 120000
    first = invoices(client)[0]
    assert (first["period_start"], first["period_end"]) == ("2026-01-01", "2026-12-31")
    assert run(client, "2026-06")["rows"][0]["problem"] == "exists"
    people("teacher", 1, school_id=uuid.UUID(schools["LUAR"]))
    with SessionLocal() as db:  # guru baru aktif 73 hari = seperlima tahun
        span = db.scalar(select(LicenseSpan).order_by(LicenseSpan.started_at.desc()))
        span.started_at = moment(date(2026, 10, 20))
        db.commit()
    monkeypatch.setattr(clock, "today", lambda: date(2027, 1, 2))
    send(client, "POST", "/promos", {"code": "BONUS", "name": "Bonus", "applies_to": "subscription", "kind": "months", "value": 1,
                                     "cycle": "yearly", "valid_from": "2027-01-01", "valid_to": "2027-01-31"})
    assert run(client, "2027-01")["total"] == 240000 + 24000
    assert invoices(client)[0]["period_end"] == "2028-01-31"


def test_run_is_repeatable_and_explains_what_is_skipped(client):
    schools, _ = ids()
    backdate()
    signin(client, "superadmin")
    empty = send(client, "POST", "/plans", {"code": "KOSONG", "name": "Tanpa tarif"}).json()["id"]
    subscribe(client, empty, school_id=schools["LUAR"])
    assert run(client)["rows"][0]["problem"] == "no_rate"
    subscribe(client, plan(client), school_id=schools["CONTOH"])
    assert run(client, "2026-12")["rows"][0]["problem"] == "not_finished"
    assert run(client)["created"] == 1
    again = run(client)
    assert again["created"] == 0 and {r["problem"] for r in again["rows"]} == {"exists", "no_rate"}
    # tagihan yang dibatalkan bisa diterbitkan lagi
    first = invoices(client)[0]
    assert send(client, "POST", f"/invoices/{first['id']}/void", {"reason": "salah tarif"}).json()["status"] == "void"
    assert run(client)["created"] == 1


# --- Pembayaran dan masa tenggang ---
def owing(client):
    schools, _ = ids()
    backdate()
    signin(client, "superadmin")
    subscribe(client, plan(client, 10000), school_id=schools["CONTOH"])
    run(client)
    return invoices(client)[0]


def test_payment_needs_verification_and_cannot_exceed(client):
    invoice = owing(client)
    path = f"/invoices/{invoice['id']}"
    too_much = {"amount": invoice["total"] + 1, "paid_on": "2026-12-05"}
    assert send(client, "POST", f"{path}/payments", too_much).json()["detail"] == "payment_too_big"
    part = send(client, "POST", f"{path}/payments", {"amount": 5000, "paid_on": "2026-12-05", "reference": "TRF1"}).json()
    assert part["status"] == "open" and part["waiting"]
    assert send(client, "POST", f"/payments/{part['payment_id']}/reject", {"reason": "uang belum masuk"}).status_code == 200
    assert pay(client, invoice["id"], 5000).json()["status"] == "open"
    done = pay(client, invoice["id"], invoice["total"] - 5000).json()
    assert done["status"] == "paid" and done["paid_at"] and done["paid"] == invoice["total"]
    assert send(client, "POST", f"{path}/payments", {"amount": 1, "paid_on": "2026-12-05"}).json()["detail"] == "invoice_closed"
    assert send(client, "POST", f"{path}/void", {"reason": "coba"}).status_code == 409


@pytest.mark.parametrize("late,read,write,edit,login", [
    (-1, 200, 201, 200, 200), (0, 200, 201, 200, 200), (6, 200, 201, 200, 200), (7, 200, 403, 200, 200),
    (8, 403, 403, 403, 200), (13, 403, 403, 403, 200), (14, 401, 401, 401, 403)])
def test_late_payment_rules(client, other, late, read, write, edit, login):
    """PRD 3.2.1: peringatan, H+7 baca saja, H+8 sampai H+13 disembunyikan, H+14 tidak bisa login."""
    invoice = owing(client)
    with SessionLocal() as db:
        db.execute(update(Invoice).values(due_on=date.fromordinal(TODAY.toordinal() - late)))
        db.commit()
    schools, _ = ids()
    signed = other.login("admin@example.test")
    assert signed.status_code == login
    room = {"name": "8X", "grade": 8, "level_id": __import__("tests.conftest", fromlist=["level"]).level("SMP")}
    assert other.get("/classes").status_code == read
    assert send(other, "POST", "/classes", room).status_code == write
    assert send(other, "PATCH", f"/schools/{schools['CONTOH']}", {"address": "Jl. Uji"}).status_code == edit
    if login == 200:
        me = other.get("/auth/me").json()
        assert me["billing"]["level"] == ("ok" if late < 0 else billing.level_for(late))
        assert len(other.get("/invoices").json()["items"]) == 1  # tagihannya tetap terlihat
    else:
        assert signed.json()["detail"] == "suspended"
    # sekolah lain tidak terpengaruh, dan data tidak dihapus
    assert other.login("admin.lain@example.test").status_code == 200
    assert other.get("/classes").status_code == 200
    # lunas = langsung aktif lagi
    pay(client, invoice["id"], invoice["total"])
    assert other.login("admin@example.test").status_code == 200
    assert other.get("/classes").status_code == 200


def test_blocked_during_session_and_extension(client, other):
    invoice = owing(client)
    signin(other, "teacher")  # guru di dua sekolah; hanya CONTOH yang menunggak
    with SessionLocal() as db:
        db.execute(update(Invoice).values(due_on=date(2026, 11, 1), issued_on=date(2026, 10, 1)))
        db.commit()
    assert [s["name"] for s in other.get("/auth/me").json()["schools"]] == ["Sekolah Contoh Dua"]
    signin(client, "superadmin")
    assert send(client, "PATCH", f"/invoices/{invoice['id']}", {"due_on": "2026-12-20"}).status_code == 200
    assert len(other.get("/auth/me").json()["schools"]) == 2


# --- Hak akses, kuota, pemakaian ---
@pytest.mark.parametrize("who", ["foundation", "principal", "admin", "teacher", "student", "parent", "creator"])
def test_only_super_admin_manages_billing(client, who):
    signin(client, who)
    some = str(uuid.uuid4())
    for method, path, body in (("GET", "/plans", None), ("GET", "/rates?kind=learning", None), ("GET", "/promos", None),
                               ("GET", "/billing/settings", None), ("POST", "/billing/run", {"month": "2026-11"}),
                               ("POST", "/plans", {"code": "XX", "name": "Paket"}), ("POST", f"/payments/{some}/verify", None),
                               ("POST", f"/invoices/{some}/payments", {"amount": 1, "paid_on": "2026-12-01"}),
                               ("PATCH", f"/invoices/{some}", {"due_on": "2026-12-31"}),
                               ("POST", "/commissions", {"kind": "learning", "system_pct": 50, "school_pct": 50, "valid_from": "2026-01-01"})):
        assert send(client, method, path, body).status_code == 403, path
    expected = 200 if who in ("foundation", "principal", "admin") else 403
    assert client.get("/subscriptions").status_code == expected


def test_usage_and_invoices_stay_inside_own_organisation(client, other):
    schools, foundations = ids()
    backdate()
    signin(client, "superadmin")
    p = plan(client, quota=50)
    subscribe(client, p, foundation_id=foundations["CONTOH"])
    subscribe(client, p, school_id=schools["LUAR"])
    run(client)
    assert len(invoices(client)) == 2
    signin(other, "foundation")
    mine = other.get("/subscriptions").json()
    assert len(mine) == 1 and {s["code"] for s in mine[0]["usage"]["schools"]} == {"CONTOH", "CONTOH2"}
    assert [i["name"] for i in invoices(other)] == ["Yayasan Contoh"]
    signin(other, "admin")  # tagihan gabungan yayasan tidak dirinci ke satu sekolah
    mine = other.get("/subscriptions").json()[0]
    assert [s["code"] for s in mine["usage"]["schools"]] == ["CONTOH"] and mine["shared"] and mine["owed"] is None
    assert invoices(other) == []
    signin(client, "admin.lain@example.test")
    alien = invoices(client)
    assert [i["name"] for i in alien] == ["Sekolah Luar (berdiri sendiri)"]
    assert other.get(f"/invoices/{alien[0]['id']}").status_code == 403


def test_full_quota_blocks_new_accounts(client, other):
    schools, _ = ids()
    signin(client, "superadmin")
    with SessionLocal() as db:
        now = billing.accounts(db, clock.today(), clock.today(), school_id=uuid.UUID(schools["LUAR"]))
    real_today = __import__("datetime").datetime.now(WIB).date()
    clock.today = lambda: real_today  # akun contoh dibuat hari ini
    sub = subscribe(client, plan(client), start="2026-01-01", school_id=schools["LUAR"], quota=2)
    assert now is not None and sub["usage"]["total"] == 1
    signin(other, "admin.lain@example.test")
    new = lambda n: send(other, "POST", "/users", {"name": f"Guru {n}", "role": "teacher", "email": f"g{n}@example.test",  # noqa: E731
                                                   "school_id": schools["LUAR"]})
    first = new(1)
    assert first.status_code == 201 and new(2).json()["detail"] == "quota_full"
    body = {"plan_id": sub["plan_id"], "cycle": "monthly", "students_paid_by": "holder"}
    assert send(client, "PATCH", f"/subscriptions/{sub['id']}", {**body, "quota": 1}).json()["detail"] == "quota_below_usage"
    send(other, "PATCH", f"/users/{first.json()['id']}", {"status": "inactive"})
    assert new(3).status_code == 201
    assert send(other, "PATCH", f"/users/{first.json()['id']}", {"status": "active"}).json()["detail"] == "quota_full"
    assert send(client, "PATCH", f"/subscriptions/{sub['id']}", {**body, "quota": 9}).json()["quota"] == 9
    assert new(4).status_code == 201


def test_billing_changes_are_logged_and_used_school_is_kept(client):
    schools, _ = ids()
    owing(client)
    with SessionLocal() as db:
        actions = set(db.scalars(select(AuditLog.action)))
        assert db.get(School, uuid.UUID(schools["CONTOH"]))
    assert {"create_plan", "create_rate", "create_subscription", "run_billing"} <= actions
    assert next(s for s in client.get("/schools").json() if s["code"] == "CONTOH")["in_use"]
