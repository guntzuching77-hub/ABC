"""Sprint 9 (MAT-01..06): tag, editor, media, materi sekolah, berbagi, perpustakaan."""
import io
import uuid
from datetime import timedelta

import pytest
from PIL import Image
from sqlalchemy import select, update

from app import convert
from app.db import SessionLocal
from app.main import app
from app.models import now
from app.models_content import Media

from .conftest import Client
from .content_helpers import attach, body, ffmpeg, objective, ok, published
from .test_rbac import ids, send, signin


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


def picture(size=(2400, 1800)):
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "lokasi rahasia"
    Image.effect_noise(size, 60).convert("RGB").save(out, "JPEG", exif=exif)
    return out.getvalue()


def allow_school_materials(client, code="CONTOH"):
    ok(send(client, "PATCH", f"/schools/{ids()[0][code]}/settings", {"teacher_materials": True}))


def school_material(teacher, principal, tag, title="Materi Guru"):
    row = ok(send(teacher, "POST", "/materials", body(tag, title)), 201)
    ok(send(teacher, "POST", f"/materials/{row['id']}/submit"))
    ok(send(principal, "POST", f"/materials/{row['id']}/approve", {"publish": True}))
    return row["id"]


def test_tags_are_mandatory_and_start_as_draft(client, other):
    signin(client, "superadmin")
    tag = objective(client)
    row = next(o for o in client.get("/objectives").json() if o["id"] == tag)
    assert row["is_draft"] and row["skill"] == "reading"
    no_tag = body(tag)
    del no_tag["objective_id"]
    assert send(client, "POST", "/materials", no_tag).status_code == 422
    assert send(client, "POST", "/materials", {**body(tag), "difficulty": 11}).status_code == 422
    made = ok(send(client, "POST", "/materials", body(tag)), 201)
    assert made["shown"]["tag_draft"]
    assert send(client, "DELETE", f"/objectives/{tag}").json()["detail"] == "in_use"
    ok(send(client, "PATCH", f"/objectives/{tag}", {"status": "inactive"}))
    assert send(client, "POST", "/materials", body(tag)).json()["detail"] == "bad_objective"
    ok(send(client, "PATCH", f"/materials/{made['id']}", body(tag, "Judul lain")))  # yang sudah memakai tetap bisa
    signin(other, "teacher")
    assert len(other.get("/objectives").json()) == 1
    assert send(other, "PATCH", f"/objectives/{tag}", {"is_draft": False}).status_code == 403


def test_six_skills_and_every_block(client):
    signin(client, "superadmin")
    for skill in ("listening", "speaking", "reading", "writing", "grammar", "vocabulary"):
        tag = objective(client, skill, f"Sub {skill}")
        assert ok(send(client, "POST", "/materials", body(tag, f"Materi {skill}")), 201)["skill"] == skill
    row = client.get("/materials?skill=grammar").json()["items"][0]
    path = f"/materials/{row['id']}"
    gif = ffmpeg("-f", "lavfi", "-i", "testsrc=size=120x90:duration=1:rate=5", "-f", "gif")
    files = {"image": picture(), "audio": ffmpeg("-f", "lavfi", "-i", "sine=duration=1", "-f", "wav"), "animation": gif,
             "video": ffmpeg("-f", "lavfi", "-i", "testsrc=size=1281x721:duration=1", "-f", "lavfi", "-i", "sine=duration=1",
                             "-c:v", "libx264", "-preset", "ultrafast", "-f", "matroska")}
    media = {k: ok(attach(client, "/media", v, kind=k, material_id=row["id"]), 201) for k, v in files.items()}
    blocks = [{"type": "heading", "text": "Judul"}, {"type": "text", "text": "Isi"},
              *({"type": k, "media_id": m["id"], "caption": k} for k, m in media.items())]
    tag = client.get(path).json()["shown"]["objective_id"]
    saved = ok(send(client, "PATCH", path, body(tag, content=blocks)))
    assert [b["type"] for b in saved["shown"]["content"]] == [b["type"] for b in blocks]
    for kind, m in media.items():
        state = client.get(f"/media/{m['id']}").json()
        assert state["status"] == "ready", kind
        full, low = (client.get(f"/media/{m['id']}/file?q={q}") for q in ("full", "low"))
        assert full.headers["content-type"] == convert.OUTPUT[kind][0] and len(low.content) < len(full.content) == state["size"]
        assert full.headers["cache-control"].startswith("private")
    photo = Image.open(io.BytesIO(client.get(f"/media/{media['image']['id']}/file").content))
    assert max(photo.size) == 1600 and not photo.getexif()
    part = client.get(f"/media/{media['video']['id']}/file", headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    # media materi lain tidak bisa ditempel
    elsewhere = client.get("/materials?skill=reading").json()["items"][0]["id"]
    stolen = body(tag, content=[{"type": "image", "media_id": media["image"]["id"]}])
    assert send(client, "PATCH", f"/materials/{elsewhere}", stolen).json()["detail"] == "bad_media_ref"
    wrong = body(tag, content=[{"type": "video", "media_id": media["image"]["id"]}])
    assert send(client, "PATCH", path, wrong).json()["detail"] == "bad_media_ref"


def test_media_is_checked_and_private(client, other, monkeypatch):
    signin(client, "superadmin")
    tag = objective(client)
    row = ok(send(client, "POST", "/materials", body(tag)), 201)
    where = {"kind": "image", "material_id": row["id"]}
    for bad in (b"<svg onload=alert(1)>", b"#EXTM3U\nfile:///etc/passwd", b"", b"\x89PNG\r\n\x1a\nrusak"):
        assert attach(client, "/media", bad, **where).json()["detail"] == "bad_media"
    monkeypatch.setitem(convert.MAX_BYTES, "image", 100)
    assert attach(client, "/media", picture((300, 300)), **where).json()["detail"] == "media_too_big"
    monkeypatch.undo()
    broken = ok(attach(client, "/media", b"RIFF\0\0\0\0WAVErusak", kind="audio", material_id=row["id"]), 201)
    assert client.get(f"/media/{broken['id']}").json()["status"] == "failed"
    good = ok(attach(client, "/media", picture((300, 300)), **where), 201)
    content = [{"type": "image", "media_id": good["id"]}, {"type": "audio", "media_id": broken["id"]}]
    ok(send(client, "PATCH", f"/materials/{row['id']}", body(tag, content=content)))
    assert send(client, "POST", f"/materials/{row['id']}/submit").json()["detail"] == "media_not_ready"
    ok(send(client, "PATCH", f"/materials/{row['id']}", body(tag, content=content[:1])))
    signin(other, "teacher")
    assert other.get(f"/media/{good['id']}/file").status_code == 403
    assert attach(other, "/media", picture((300, 300)), **where).status_code == 403
    ok(send(client, "POST", f"/materials/{row['id']}/submit"))
    ok(send(client, "POST", f"/materials/{row['id']}/approve", {"publish": True}))
    assert other.get(f"/media/{good['id']}/file").status_code == 403  # terbit, tetapi belum berlisensi
    ok(send(client, "POST", f"/materials/{row['id']}/flags", {"is_standard": True}))
    assert other.get(f"/media/{good['id']}/file").status_code == 200
    signin(other, "student")
    assert other.get(f"/media/{good['id']}/file").status_code == 403
    other.cookies.clear()
    assert other.get(f"/media/{good['id']}/file").status_code == 401
    with SessionLocal() as db:  # server mati di tengah kompresi
        db.execute(update(Media).values(status="processing", created_at=now() - timedelta(hours=2)))
        db.commit()
    assert client.get(f"/media/{good['id']}").json()["status"] == "failed"


def test_school_materials_follow_setting_and_principal(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    signin(other, "teacher")
    signin(third, "principal")
    assert other.get("/materials").json()["can_create"] is False
    assert send(other, "POST", "/materials", body(tag)).status_code == 403
    allow_school_materials(client)
    assert send(other, "POST", "/materials", body(tag, price=100)).json()["detail"] == "price_not_allowed"
    mine = school_material(other, third, tag)
    assert {i["name"]: i["source"] for i in other.get("/library").json()["items"]} == {"Materi Guru": "school"}
    draft = ok(send(other, "POST", "/materials", body(tag, "Draf")), 201)["id"]
    # Super Admin tidak melihat materi sekolah; guru lain tidak bisa mengubah
    assert client.get(f"/materials/{mine}").status_code == 403 and client.get("/materials").json()["total"] == 0
    assert send(client, "POST", f"/materials/{draft}/approve", {"publish": True}).status_code == 403
    signin(third, "guru2@example.test")
    assert third.get(f"/materials/{mine}").status_code == 200 and third.get(f"/materials/{draft}").status_code == 403
    assert send(third, "PATCH", f"/materials/{mine}", body(tag)).status_code == 403
    signin(third, "admin.lain@example.test")
    assert third.get(f"/materials/{mine}").status_code == 403
    assert send(other, "DELETE", f"/materials/{draft}").status_code == 204


def test_share_needs_both_foundations(client, other, third):
    signin(client, "superadmin")
    tag = objective(client)
    allow_school_materials(client)
    signin(other, "teacher")
    signin(third, "principal")
    material = school_material(other, third, tag)
    assert send(other, "POST", "/shares", {"material_id": material, "to_code": "LUAR"}).status_code == 403
    signin(other, "admin")
    assert send(other, "POST", "/shares", {"material_id": material, "to_code": "TIDAKADA"}).json()["detail"] == "school_not_found"
    assert send(other, "POST", "/shares", {"material_id": material, "to_code": "CONTOH"}).json()["detail"] == "same_school"
    outside = ok(send(other, "POST", "/shares", {"material_id": material, "to_code": "luar"}), 201)
    inside = ok(send(other, "POST", "/shares", {"material_id": material, "to_code": "CONTOH2"}), 201)
    assert send(other, "POST", f"/shares/{outside['id']}/approve").status_code == 403
    assert send(third, "POST", f"/shares/{outside['id']}/approve").status_code == 403  # kepala sekolah bukan yayasan
    signin(third, "foundation")
    assert ok(send(third, "POST", f"/shares/{inside['id']}/approve"))["status"] == "active"  # satu yayasan, satu persetujuan
    assert ok(send(third, "POST", f"/shares/{outside['id']}/approve"))["status"] == "pending"
    signin(third, "yayasan.lain@example.test")
    assert third.get("/shares").json() == []
    assert send(third, "POST", f"/shares/{outside['id']}/approve").status_code == 403
    # LUAR berdiri sendiri: kepala sekolahnya yang menerima
    with SessionLocal() as db:
        from app.models import User, UserRole
        user = db.scalar(select(User).where(User.email == "admin.lain@example.test"))
        user.roles.append(UserRole(role="principal", school_id=uuid.UUID(ids()[0]["LUAR"])))
        db.commit()
    signin(third, "admin.lain@example.test")
    assert third.get("/library").json()["total"] == 0
    assert ok(third.get(f"/materials/{material}"))["name"] == "Materi Guru"  # boleh dibaca sebelum menyetujui
    assert ok(send(third, "POST", f"/shares/{outside['id']}/approve"))["status"] == "active"
    assert third.get("/library").json()["items"][0]["source"] == "shared"
    assert ok(send(other, "POST", f"/shares/{outside['id']}/end"))["status"] == "ended"
    assert third.get("/library").json()["total"] == 0


def test_library_filters(client, other):
    signin(client, "superadmin")
    read, listen = objective(client), objective(client, "listening", "Details")
    published(client, read, "Alpha", is_standard=True)
    published(client, listen, "Beta", is_standard=True)
    signin(other, "teacher")
    names = lambda query: [i["name"] for i in other.get(f"/library?{query}").json()["items"]]  # noqa: E731
    assert names("") == ["Alpha", "Beta"]
    assert names("skill=listening") == ["Beta"] and names("q=alp") == ["Alpha"] and names("source=licensed") == []
    assert names("difficulty=3") == [] and names("sort=new") == ["Beta", "Alpha"]
