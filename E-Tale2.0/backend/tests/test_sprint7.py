"""Sprint 7 (MKT-01..06): Pembuat Materi, persetujuan, katalog, lisensi, rating."""
import uuid
from datetime import date

import pytest
from sqlalchemy import select, update

from app import clock
from app.db import SessionLocal
from app.main import app
from app.models_billing import Invoice
from app.models_content import License, Material

from .conftest import Client, level
from .content_helpers import (body, creator_material, creator_ready, objective, ok, paid_by_parents, published)
from .test_rbac import send, signin
from .test_sprint6 import run

TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


def product(client, materials, model="monthly", price=300000, **extra):
    return ok(send(client, "POST", "/products", {"code": f"P{uuid.uuid4().hex[:6]}", "name": f"Produk {model}", "model": model,
                                                 "price": price, "material_ids": materials, **extra}), 201)["id"]


def library(client):
    return {i["name"]: i["source"] for i in client.get("/library").json()["items"]}


def test_creator_needs_approval_and_bank_data_is_private(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    signin(other, "creator")
    assert other.get("/creators/me").json()["status"] == "empty"
    row = ok(send(other, "POST", "/materials", body(tag, price=5000)), 201)
    assert send(other, "POST", f"/materials/{row['id']}/submit").json()["detail"] == "creator_not_approved"
    creator = creator_ready(client, other)
    listed = client.get("/creators").json()[0]
    assert (listed["status"], listed["bank_account"], listed["name"]) == ("approved", "123456", "Studio Contoh")
    # ganti rekening tidak perlu persetujuan ulang; ganti nama perlu
    me = {"display_name": "Studio Contoh", "kind": "writer", "bank_name": "Bank Lain", "bank_account": "999", "bank_holder": "S"}
    assert ok(send(other, "PATCH", "/creators/me", me))["status"] == "approved"
    assert ok(send(other, "PATCH", "/creators/me", {**me, "display_name": "Nama Baru"}))["status"] == "pending"
    assert ok(send(client, "POST", f"/creators/{creator}/reject", {"reason": "nama tidak sesuai"}))["status"] == "rejected"
    for who in ("admin", "teacher", "creator", "foundation"):
        signin(other, who)
        assert other.get("/creators").status_code == 403


def test_versions_stay_until_new_one_is_published(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    creator_ready(client, other)
    row = ok(send(other, "POST", "/materials", body(tag, "Versi 1", price=5000)), 201)
    path = f"/materials/{row['id']}"
    assert client.get("/materials").json()["total"] == 0  # draf belum terlihat pemeriksa
    assert ok(send(other, "POST", f"{path}/submit"))["status"] == "submitted"
    assert send(other, "PATCH", path, body(tag, "Diam-diam")).json()["detail"] == "under_review"
    assert send(other, "POST", f"{path}/approve", {"publish": True}).status_code == 403  # tidak bisa menyetujui sendiri
    assert send(client, "POST", f"{path}/reject", {"reason": " "}).status_code == 422
    assert ok(send(client, "POST", f"{path}/reject", {"reason": "gambar kurang jelas"}))["reject_reason"] == "gambar kurang jelas"
    ok(send(other, "POST", f"{path}/submit"))
    waiting = ok(send(client, "POST", f"{path}/approve", {"publish": False}))
    assert waiting["status"] == "approved" and not waiting["has_live"]
    assert ok(send(client, "POST", f"{path}/publish"))["status"] == "published"
    for reader in (client, other):  # tetap ada di daftar walau tidak punya draf
        assert [m["name"] for m in reader.get("/materials").json()["items"]] == ["Versi 1"]
    # isi dan harga baru = versi baru; yang lama tetap berlaku
    changed = ok(send(other, "PATCH", path, body(tag, "Versi 2", price=9000)))
    assert (changed["status"], changed["version"]) == ("draft", 2)
    assert client.get("/catalog").json()["materials"][0]["name"] == "Versi 1"
    ok(send(other, "POST", f"{path}/submit"))
    assert client.get("/catalog").json()["materials"][0]["price"] == 5000
    ok(send(client, "POST", f"{path}/approve", {"publish": True}))
    first = client.get("/catalog").json()["materials"][0]
    assert (first["name"], first["price"], first["creator"]) == ("Versi 2", 9000, "Studio Contoh")
    assert [v["status"] for v in other.get(path).json()["history"]] == ["published", "archived"]
    assert send(other, "DELETE", path).json()["detail"] == "in_use"
    assert send(other, "POST", f"{path}/flags", {"is_promoted": True}).status_code == 403
    assert ok(send(client, "POST", f"{path}/flags", {"is_promoted": True}))["is_promoted"]
    assert send(client, "POST", f"{path}/flags", {"is_standard": True}).json()["detail"] == "standard_platform_only"


def test_four_license_models_and_access(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    books = {m: published(client, tag, f"Buku {m}") for m in ("monthly", "package", "level", "school")}
    published(client, tag, "Buku standar", is_standard=True)
    products = {m: product(client, [i], m, **({"level_id": level("SMA")} if m == "level" else {})) for m, i in books.items()}
    signin(other, "admin")
    signin(third, "teacher")
    assert library(third) == {"Buku standar": "standard"}
    asked = {m: ok(send(other, "POST", "/licenses", {"product_id": p}), 201)["id"] for m, p in products.items()}
    assert send(other, "POST", "/licenses", {"product_id": products["monthly"]}).json()["detail"] == "license_exists"
    assert send(other, "POST", f"/licenses/{asked['monthly']}/approve").status_code == 403  # admin tidak menyetujui sendiri
    assert library(third) == {"Buku standar": "standard"}
    signin(third, "principal")
    for item in asked.values():
        ok(send(third, "POST", f"/licenses/{item}/approve"))
    assert set(library(third)) == {"Buku standar", "Buku monthly", "Buku package", "Buku level", "Buku school"}
    signin(third, "teacher")  # kelasnya SMP: paket SMA tidak terlihat
    assert "Buku level" not in library(third) and library(third)["Buku school"] == "licensed"
    signin(third, "admin.lain@example.test")
    assert library(third) == {"Buku standar": "standard"}
    # harga produk berubah, lisensi lama tetap
    ok(send(client, "PATCH", f"/products/{products['monthly']}", {"name": "Baru", "price": 1, "material_ids": [books["monthly"]]}))
    assert {i["name"]: i["price"] for i in other.get("/licenses").json()}["Baru"] == 300000
    assert ok(send(other, "POST", f"/licenses/{asked['monthly']}/end"))["status"] == "ended"
    assert "Buku monthly" not in library(other)


def test_unpaid_license_stops_access(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    item = product(client, [published(client, tag, "Buku berbayar")], price=310000)
    published(client, tag, "Buku standar", is_standard=True)
    signin(other, "admin")
    asked = ok(send(other, "POST", "/licenses", {"product_id": item, "contract_until": "2027-06-30"}), 201)
    signin(other, "foundation")
    ok(send(other, "POST", f"/licenses/{asked['id']}/approve"))
    signin(other, "admin")
    assert send(other, "POST", f"/licenses/{asked['id']}/end").json()["detail"] == "contract_running"
    with SessionLocal() as db:
        db.execute(update(License).values(started_on=date(2026, 11, 16)))  # 15 dari 30 hari
        db.commit()
    assert run(client)["total"] == 155000
    assert "Buku berbayar" in library(other)
    with SessionLocal() as db:
        db.execute(update(Invoice).values(due_on=date(2026, 12, 4)))
        db.commit()
    assert library(other) == {"Buku standar": "standard"}
    assert other.get("/licenses").json()[0]["status"] == "stopped"
    assert other.get("/classes").status_code == 200  # hanya materinya yang berhenti


def test_creator_material_needs_student_billing(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    creator_ready(client, third)
    material = creator_material(client, third, tag)
    signin(other, "admin")
    assert send(other, "POST", "/licenses", {"material_id": material}).json()["detail"] == "student_fees_off"
    paid_by_parents(client)
    asked = ok(send(other, "POST", "/licenses", {"material_id": material}), 201)
    signin(other, "principal")
    ok(send(other, "POST", f"/licenses/{asked['id']}/approve"))
    assert library(other) == {"Materi Pembuat": "creator"}
    # Pembuat melihat pemakaian tanpa nama orang
    ok(other.get(f"/materials/{material}"))
    logs = third.get("/logs").json()["items"]
    opened = next(x for x in logs if x["action"] == "open_material")
    assert opened["actor"].startswith("User-") and opened["object"] == "Materi Pembuat" and opened["ip"] is None


def test_one_rating_per_user_who_opened_it(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    book = published(client, tag, "Buku standar", is_standard=True)
    signin(other, "teacher")
    assert send(other, "POST", f"/materials/{book}/rating", {"stars": 5}).json()["detail"] == "not_used_yet"
    ok(other.get(f"/materials/{book}"))
    ok(send(other, "POST", f"/materials/{book}/rating", {"stars": 5}))
    assert ok(send(other, "POST", f"/materials/{book}/rating", {"stars": 3})) == {"my_stars": 3, "stars": 3.0, "votes": 1}
    signin(other, "student")
    assert send(other, "POST", f"/materials/{book}/rating", {"stars": 5}).status_code == 403
    assert other.get("/library").status_code == 403 and other.get(f"/materials/{book}").status_code == 403


def test_only_platform_material_in_products_and_no_foreign_access(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    creator_ready(client, other)
    mine = creator_material(client, other, tag)
    bad = {"code": "X1", "name": "Produk", "model": "monthly", "price": 1, "material_ids": [mine]}
    assert send(client, "POST", "/products", bad).json()["detail"] == "bad_material"
    assert send(other, "POST", "/products", bad).status_code == 403
    paid = published(client, tag, "Rahasia")
    for who in ("creator", "teacher", "admin", "parent", "foundation"):
        signin(other, who)
        assert other.get(f"/materials/{paid}").status_code == 403, who
        assert send(other, "PATCH", f"/materials/{paid}", body(tag)).status_code == 403, who
    with SessionLocal() as db:
        assert db.scalar(select(Material.status).where(Material.id == uuid.UUID(paid))) == "active"
