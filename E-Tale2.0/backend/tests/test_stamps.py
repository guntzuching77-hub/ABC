"""Kode, pencarian, urutan, dan "dibuat/diubah oleh"."""
from datetime import datetime

from .conftest import Client
from .conftest import level
from .test_rbac import signin

ADMIN, SUPER = "admin@example.test", "superadmin@example.test"


at = datetime.fromisoformat  # zona waktu jawaban bisa berbeda, momennya sama


def patch(client: Client, path, json):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.patch(path, json=json, headers={"x-csrf-token": token})


def test_user_code_and_stamps(client, other):
    client.login(ADMIN)
    school = client.get("/schools").json()[0]["id"]
    new = client.act("/users", {"name": "Zed Baru", "email": "zed@example.test", "role": "teacher",
                                "school_id": school}).json()
    assert new["code"].startswith("USR-") and new["created_by"] == "Admin Sekolah Contoh"
    assert new["updated_by"] == new["created_by"]
    assert [u["id"] for u in client.get(f"/users?q={new['code']}").json()["items"]] == [new["id"]]
    codes = [u["code"] for u in client.get("/users?sort=code&desc=true").json()["items"]]
    assert codes == sorted(codes, reverse=True) and codes[0] == new["code"]
    # masuk dan ganti password bukan "diubah"
    other.login("zed@example.test", new["temporary_password"])
    other.act("/auth/change-password", {"current_password": new["temporary_password"], "new_password": "zed-baru-123"})
    after = client.get(f"/users?q={new['code']}").json()["items"][0]
    assert at(after["updated_at"]) == at(new["updated_at"]) and after["updated_by"] == new["created_by"]
    changed = patch(client, f"/users/{new['id']}", {"name": "Zed Lama"}).json()
    assert at(changed["updated_at"]) > at(new["updated_at"]) and at(changed["created_at"]) == at(new["created_at"])


def test_org_and_class_stamps_are_masked_for_super_admin(client, other):
    client.login(ADMIN)
    room = client.act("/classes", {"name": "9Z", "grade": 9, "level_id": level("SMP")}).json()
    assert room["code"].startswith("KLS-") and room["created_by"] == "Admin Sekolah Contoh"
    school = client.get("/schools").json()[0]
    assert school["created_by"] is None  # dari seed
    assert patch(client, f"/schools/{school['id']}", {"name": "Sekolah Ganti Nama"}).json()["updated_by"] \
        == "Admin Sekolah Contoh"
    other.login("foundation@example.test")
    assert any(s["updated_by"] == "Admin Sekolah Contoh" for s in other.get("/schools").json())


def test_inactive_school_and_foundation_cannot_be_chosen(client):
    signin(client, SUPER)
    foundation = next(f for f in client.get("/foundations").json() if f["code"] == "CONTOH")
    school = next(s for s in client.get("/schools").json() if s["code"] == "CONTOH2")
    user = {"name": "Guru Telat", "email": "telat@example.test", "role": "teacher", "school_id": school["id"]}
    assert patch(client, f"/schools/{school['id']}", {"status": "inactive"}).status_code == 200
    assert client.act("/users", user).json()["detail"] == "inactive_org"
    assert patch(client, f"/foundations/{foundation['id']}", {"status": "inactive"}).status_code == 200
    new = {"name": "Sekolah Baru", "code": "BARU", "foundation_id": foundation["id"]}
    assert client.act("/schools", new).json()["detail"] == "inactive_org"


def test_only_unused_foundation_can_be_deleted(client, other):
    signin(client, SUPER)
    def delete(c, i):
        token = c.get("/auth/csrf").json()["csrf_token"]
        return c.delete(f"/foundations/{i}", headers={"x-csrf-token": token})

    used = next(f for f in client.get("/foundations").json() if f["code"] == "CONTOH")
    assert used["in_use"] and delete(client, used["id"]).json()["detail"] == "in_use"
    new = client.act("/foundations", {"name": "Yayasan Kosong", "code": "KOSONG"}).json()
    other.login(ADMIN)
    assert delete(other, new["id"]).status_code == 403
    assert delete(client, new["id"]).status_code == 204
    assert "KOSONG" not in [f["code"] for f in client.get("/foundations").json()]


def test_class_can_be_renamed(client):
    client.login(ADMIN)
    room = client.act("/classes", {"name": "9Y", "grade": 9, "level_id": level("SMP")}).json()
    assert patch(client, f"/classes/{room['id']}", {"name": "9X", "grade": 10, "level_id": level("SMA")}).json()["name"] == "9X"
    client.act("/classes", {"name": "9W", "grade": 9, "level_id": level("SMP")})
    assert patch(client, f"/classes/{room['id']}", {"name": "9W", "grade": 9, "level_id": level("SMP")}).json()["detail"] == "name_taken"


def delete(c, path):
    return c.delete(path, headers={"x-csrf-token": c.get("/auth/csrf").json()["csrf_token"]})


def test_delete_only_what_is_unused(client, other):
    client.login(ADMIN)
    school = client.get("/schools").json()[0]["id"]
    new = client.act("/users", {"name": "Salah Ketik", "email": "salah@example.test", "role": "teacher",
                                "school_id": school}).json()
    listed = {u["email"]: u for u in client.get("/users?size=100").json()["items"]}
    assert listed["salah@example.test"]["in_use"] is False and listed["guru@example.test"]["in_use"] is True
    assert delete(client, f"/users/{listed['siswa.a@example.test']['id']}").json()["detail"] == "in_use"
    assert delete(client, f"/users/{new['id']}").status_code == 204
    empty = client.act("/classes", {"name": "Kosong", "grade": 8, "level_id": level("SMP")}).json()
    used = next(c for c in client.get("/classes").json() if c["students"])
    assert delete(client, f"/classes/{used['id']}").json()["detail"] == "in_use"
    assert delete(client, f"/classes/{empty['id']}").status_code == 204
    assert delete(client, f"/schools/{school}").status_code == 403  # hanya Super Admin
    signin(other, SUPER)
    fresh = other.act("/schools", {"name": "Sekolah Kosong", "code": "KOSONG"}).json()
    assert delete(other, f"/schools/{school}").json()["detail"] == "in_use"
    assert delete(other, f"/schools/{fresh['id']}").status_code == 204
    assert other.get("/logs").status_code == 200  # log tetap terbaca setelah data dihapus
