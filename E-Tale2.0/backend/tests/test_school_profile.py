"""Profil sekolah dan logo."""
from .test_rbac import signin
from .test_stamps import ADMIN, SUPER, at, patch

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


def logo(client, school, content, name="logo.png"):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(f"/schools/{school}/logo", files={"file": (name, content)}, headers={"x-csrf-token": token})


def test_profile_saved_cleared_and_stamped(client):
    client.login(ADMIN)
    school = client.get("/schools").json()[0]
    done = patch(client, f"/schools/{school['id']}", {
        "npsn": "20101234", "city": " Bandung ", "website": "sekolah.sch.id", "permit_date": "2020-01-31",
        "level": "SMP"}).json()
    assert (done["npsn"], done["city"], done["website"]) == ("20101234", "Bandung", "https://sekolah.sch.id")
    assert done["permit_date"] == "2020-01-31" and at(done["updated_at"]) > at(school["updated_at"])
    cleared = patch(client, f"/schools/{school['id']}", {"city": ""}).json()
    assert cleared["city"] is None and cleared["npsn"] == "20101234"  # yang tidak dikirim tetap
    for bad in ({"npsn": "12"}, {"website": "javascript:alert(1)"}, {"email": "x"}, {"postal_code": "abc"},
                {"code": "LAIN"}):
        assert patch(client, f"/schools/{school['id']}", bad).status_code == 422, bad


def test_logo_upload_checks_content_and_size(client):
    client.login(ADMIN)
    school = client.get("/schools").json()[0]["id"]
    assert client.get(f"/schools/{school}/logo").status_code == 404
    assert logo(client, school, b"<svg onload=alert(1)>", "a.png").json()["detail"] == "bad_image"
    assert logo(client, school, PNG + b"0" * 600_000).json()["detail"] == "logo_too_big"
    assert logo(client, school, PNG).json()["has_logo"] is True
    got = client.get(f"/schools/{school}/logo")
    assert got.content == PNG and got.headers["content-type"] == "image/png"
    token = client.get("/auth/csrf").json()["csrf_token"]
    assert client.delete(f"/schools/{school}/logo", headers={"x-csrf-token": token}).json()["has_logo"] is False


def test_super_admin_creates_school_with_profile_and_others_cannot_edit(client, other):
    signin(client, SUPER)
    new = client.act("/schools", {"name": "Sekolah Baru", "code": "BARU", "city": "Bogor", "email": ""}).json()
    assert new["city"] == "Bogor" and new["email"] is None
    other.login(ADMIN)  # admin sekolah lain
    assert patch(other, f"/schools/{new['id']}", {"city": "X"}).status_code == 403
    assert logo(other, new["id"], PNG).status_code == 403


def photo(client, foundation, content, image="photo"):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(f"/foundations/{foundation}/{image}", files={"file": ("foto.png", content)},
                       headers={"x-csrf-token": token})


def test_foundation_profile_and_photo(client, other):
    signin(client, SUPER)
    made = client.act("/foundations", {"name": "Yayasan Baru", "code": "YB", "full_name": " Budi Contoh ",
                                       "phone": "0812 3456 789", "email": "", "address": "Jl. Contoh 1"}).json()
    assert (made["full_name"], made["email"], made["has_photo"]) == ("Budi Contoh", None, False)
    url = f"/foundations/{made['id']}"
    changed = patch(client, url, {"address": ""}).json()
    assert changed["address"] is None and changed["phone"] == "0812 3456 789"
    assert at(changed["updated_at"]) > at(made["updated_at"])
    for bad in ({"phone": "abc"}, {"email": "x"}, {"full_name": "x" * 121}, {"npsn": "20101234"}):
        assert patch(client, url, bad).status_code == 422, bad
    assert client.get(f"{url}/photo").status_code == 404
    assert photo(client, made["id"], b"<svg/>").json()["detail"] == "bad_image"
    assert photo(client, made["id"], PNG).json()["has_photo"] is True
    assert client.get(f"{url}/photo").content == PNG
    both = photo(client, made["id"], PNG + b"1", "logo").json()  # logo terpisah dari foto pengurus
    assert both["has_photo"] and both["has_logo"] and client.get(f"{url}/logo").content == PNG + b"1"
    assert photo(client, made["id"], PNG, "name").status_code == 422
    # Pengurus yayasan lain tidak bisa melihat atau mengubahnya.
    signin(other, "foundation")
    assert other.get(f"{url}/photo").status_code == 403 and photo(other, made["id"], PNG).status_code == 403
    assert made["id"] not in [f["id"] for f in other.get("/foundations").json()]
    mine = other.get("/foundations").json()[0]["id"]
    assert patch(other, f"/foundations/{mine}", {"full_name": "Pengurus"}).json()["full_name"] == "Pengurus"
    token = client.get("/auth/csrf").json()["csrf_token"]
    assert client.delete(f"{url}/photo", headers={"x-csrf-token": token}).json()["has_photo"] is False
    assert client.get("/foundations").json() and client.get(f"{url}/logo").status_code == 200


def test_foundation_list_counts_its_schools(client):
    signin(client, SUPER)
    rows = {f["code"]: f for f in client.get("/foundations").json()}
    schools = client.get("/schools").json()
    for code, row in rows.items():
        assert row["school_count"] == sum(1 for s in schools if s["foundation_id"] == row["id"]), code
    assert rows["CONTOH"]["school_count"] >= 1
