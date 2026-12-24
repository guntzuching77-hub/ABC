"""Langkah yang berulang di tes Sprint 7 sampai 10."""
import subprocess

from .test_rbac import ids, send, signin
from .test_sprint6 import plan, subscribe

RATES = {"valid_from": "2026-01-01", "cycle": "monthly"}


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def objective(client, skill="reading", name="Main ideas") -> str:
    """client harus Super Admin."""
    found = [s for s in client.get("/subcompetencies").json() if s["skill"] == skill and s["name"] == name]
    sub = found[0] if found else ok(send(client, "POST", "/subcompetencies", {"skill": skill, "name": name}), 201)
    return ok(send(client, "POST", "/objectives", {"subcompetency_id": sub["id"], "name": f"Tujuan {name}"}), 201)["id"]


def body(objective_id, title="Materi Uji", **extra):
    return {"title": title, "objective_id": objective_id, "difficulty": 2,
            "content": [{"type": "text", "text": "Isi materi"}], "price": 0, **extra}


def published(client, objective_id, title="Materi Platform", **flags) -> str:
    """Materi platform yang sudah terbit."""
    row = ok(send(client, "POST", "/materials", body(objective_id, title)), 201)
    ok(send(client, "POST", f"/materials/{row['id']}/submit"))
    ok(send(client, "POST", f"/materials/{row['id']}/approve", {"publish": True}))
    if flags:
        ok(send(client, "POST", f"/materials/{row['id']}/flags", flags))
    return row["id"]


def creator_ready(client, creator):
    """client = Super Admin, creator = Pembuat Materi yang disetujui."""
    signin(creator, "creator")
    me = ok(send(creator, "PATCH", "/creators/me", {"display_name": "Studio Contoh", "kind": "writer", "bank_name": "Bank Uji",
                                                    "bank_account": "123456", "bank_holder": "Studio"}))
    ok(send(client, "POST", f"/creators/{me['id']}/approve"))
    return me["id"]


def creator_material(client, creator, objective_id, price=20000, title="Materi Pembuat") -> str:
    row = ok(send(creator, "POST", "/materials", body(objective_id, title, price=price)), 201)
    ok(send(creator, "POST", f"/materials/{row['id']}/submit"))
    ok(send(client, "POST", f"/materials/{row['id']}/approve", {"publish": True}))
    return row["id"]


def paid_by_parents(client, **holder):
    """Langganan yang siswanya ditagih lewat orang tua."""
    if not holder:
        holder = {"foundation_id": ids()[1]["CONTOH"]}
    return subscribe(client, plan(client), students="parent", **holder)


def learning_rate(client, price=100000, item="complete", **extra):
    return ok(send(client, "POST", "/rates", {"kind": "learning", "item": item, "price": price, **RATES, **extra}), 201)


def commissions(client, start="2026-01-01"):
    ok(send(client, "POST", "/commissions", {"kind": "learning", "system_pct": 70, "school_pct": 30, "valid_from": start}), 201)
    ok(send(client, "POST", "/commissions", {"kind": "material", "system_pct": 30, "school_pct": 20, "valid_from": start}), 201)


def attach(client, path, content, name="file", **data):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(path, files={"file": (name, content)}, data=data, headers={"x-csrf-token": token})


def ffmpeg(*args) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", *args, "pipe:1"], capture_output=True, check=True).stdout


def voice(seconds=2) -> bytes:
    """Seperti hasil MediaRecorder di Chrome: webm/opus tanpa durasi."""
    return ffmpeg("-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "libopus", "-f", "webm")
