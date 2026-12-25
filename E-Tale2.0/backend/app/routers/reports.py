"""RPT-01..05: laporan per siswa sampai platform, bulanan (2026-12) atau tahunan (2026), di layar, Excel, dan PDF."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import reports
from ..clock import WIB
from ..db import get_db
from ..deps import audit
from ..excel import workbook
from ..models import School
from ..models_billing import SKILLS
from ..models_content import Attempt
from ..pdf import pdf
from ..rbac import ALL, Ctx, context, deny, foundation_ids, foundation_schools, scope
from .assessments import taught
from .learn import map_json
from .profiles import readable

router = APIRouter(prefix="/reports", tags=["reports"])
Format = Literal["xlsx", "pdf"]
SKILL_NAMES = {"grammar": "Grammar", "vocabulary": "Vocabulary", "reading": "Reading", "listening": "Listening", "speaking": "Speaking", "writing": "Writing"}
SCORES = [f"Rata-rata {SKILL_NAMES[s]}" for s in SKILLS]
STATUS = {"locked": "Terkunci", "not_assessed": "Belum dinilai", "in_progress": "Sedang belajar", "evidence_pending": "Bukti belum cukup",
          "mastered": "Dikuasai", "review_required": "Perlu ditinjau"}


def local(moment) -> str:
    return moment.astimezone(WIB).strftime("%Y-%m-%d %H:%M") if moment else ""


def points(scores: dict) -> list:
    return [scores.get(s) for s in SKILLS]


def send(db: Session, request: Request, ctx: Ctx, name: str, title: str, sheets, form: Format, school=None, target=None):
    audit(db, request, "export_report", actor=ctx.user.id, target=target, school=school, detail={"after": {"report": name, "format": form}})
    db.commit()
    return workbook(sheets, f"{name}.xlsx") if form == "xlsx" else pdf(title, sheets, f"{name}.pdf")


# --- Sekolah ---
def one_school(db: Session, request: Request, ctx: Ctx, school_id: uuid.UUID | None, action: str) -> tuple[School, set | None]:
    """(sekolah, kelas yang boleh dilihat). Guru hanya kelasnya; yayasan boleh memilih sekolahnya. Super Admin tidak melihat siswa."""
    target = school_id or ctx.school_id
    schools = scope(db, ctx, "school_reports", "R")
    if not target or schools is None or schools == ALL or target not in schools:
        deny(db, request, ctx, action, target=target)
    wide = any(r.role in ("principal", "school_admin") and r.school_id == target for r in ctx.roles) or target in foundation_schools(db, ctx)
    if not wide and not ctx.has("teacher"):
        deny(db, request, ctx, action, target=target)
    return db.get(School, target), None if wide else taught(db, ctx)


def school_data(db: Session, request: Request, ctx: Ctx, school_id, period: str, action: str) -> dict:
    school, rooms = one_school(db, request, ctx, school_id, action)
    when = reports.period(period)
    data = reports.school_report(db, school, when, rooms)
    if rooms is None:  # PR-02 dan PR-07 untuk pengelola
        data |= {"teachers": reports.teacher_activity(db, school.id, when), "materials": reports.material_usage(db, [school.id], when)}
    return data


@router.get("/school")
def school_report(request: Request, period: str = "", school_id: uuid.UUID | None = None, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return school_data(db, request, ctx, school_id, period, "read_report")


@router.get("/school/export")
def school_export(request: Request, period: str = "", school_id: uuid.UUID | None = None, format: Format = "xlsx", ctx: Ctx = Depends(context),
                  db: Session = Depends(get_db)):
    data = school_data(db, request, ctx, school_id, period, "export_report")
    counts = ["Assessment", "Subkompetensi dikuasai", "Materi selesai", "Terlambat", "Belum selesai"]

    def numbers(x):
        return [*points(x["scores"]), x["assessments"], x["mastered"], x["done"], x["late"], x["open"]]

    total = data["summary"]
    sheets = [("Ringkasan", ["Siswa", *SCORES, *counts], [[total["students"], *numbers(total)]]),
              ("Tren", ["Bulan", *SCORES], [[t["month"], *points(t["scores"])] for t in data["trend"]]),
              ("Kelas", ["Kelas", "Siswa", *SCORES, *counts], [[c["name"], c["students"], *numbers(c)] for c in data["classes"]]),
              ("Siswa", ["Kode", "Nama", "Kelas", *SCORES, *counts], [[s["code"], s["name"], s["class"] or "", *numbers(s)] for s in data["students"]])]
    if "teachers" in data:
        sheets += [("Guru", ["Kode", "Nama", "Tugas", "Assessment dibuat", "Jawaban dinilai", "Pesan", "Rekomendasi", "Terakhir aktif"],
                    [[t["code"], t["name"], t["tasks"], t["assessments"], t["reviews"], t["messages"], t["recommendations"], local(t["last_seen"])]
                     for t in data["teachers"]]),
                   ("Materi", ["Kode", "Judul", "Skill", "Siswa diberi", "Membuka", "Menyelesaikan"],
                    [[m["code"], m["name"], SKILL_NAMES[m["skill"]], m["given"], m["opened"], m["done"]] for m in data["materials"]])]
    school = data["school"]
    return send(db, request, ctx, f"laporan-{school['code']}-{data['period']}", f"Laporan {school['name']} {data['period']}", sheets, format,
                uuid.UUID(school["id"]), uuid.UUID(school["id"]))


# --- Satu siswa ---
@router.get("/student/{student_id}/export")
def student_export(student_id: uuid.UUID, request: Request, period: str = "", format: Format = "xlsx", ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    user = readable(db, request, ctx, student_id)
    when = reports.period(period)
    from .attempts import title
    rows = db.scalars(select(Attempt).where(Attempt.student_id == user.id, Attempt.status == "submitted", Attempt.mode != "practice",
                                            when.holds(Attempt.submitted_at)).order_by(Attempt.submitted_at))
    tests = [[local(a.submitted_at), title(db, a), *((a.scores or {}).get(s, {}).get("score") for s in SKILLS), "ya" if a.late else ""] for a in rows]
    levels = [[SKILL_NAMES[g["skill"]], i["name"], STATUS[i["status"]], i["level"], i["evidence"]["score"], i["evidence"]["items"], str(i["due_on"] or "")]
              for g in map_json(db, user.id, ctx.school_id)["skills"] for i in g["items"]]
    average = reports.skill_averages(db, Attempt.student_id, [Attempt.student_id == user.id, when.holds(Attempt.submitted_at)]).get(user.id, {})
    sheets = [("Ringkasan", ["Kode", "Nama", *SCORES], [[user.code, user.name, *points(average)]]),
              ("Assessment", ["Selesai", "Nama", *SKILL_NAMES.values(), "Terlambat"], tests),
              ("Learning Map", ["Skill", "Subkompetensi", "Status", "Level", "Nilai bukti", "Jumlah soal", "Tenggat"], levels)]
    return send(db, request, ctx, f"laporan-{user.code}-{when.name}", f"Laporan {user.name} {when.name}", sheets, format, ctx.school_id, user.id)


# --- Yayasan (RPT-02) ---
def foundation_data(db: Session, request: Request, ctx: Ctx, period: str, action: str) -> dict:
    if not ctx.has("foundation"):
        deny(db, request, ctx, action)
    when, ids = reports.period(period), foundation_schools(db, ctx)
    schools = list(db.scalars(select(School).where(School.id.in_(ids)).order_by(School.name)))
    rows = reports.compare_schools(db, schools, when, foundation_ids(ctx))
    shared = reports.money_of(db, list(ids), when, foundation_ids(ctx))[None]
    keys = ("billed", "paid", "overdue", "commission")
    return {"period": when.name, "schools": rows, "shared": shared, "trend": reports.trend(db, [Attempt.school_id.in_(ids)], when),
            "money": {k: sum(r[k] for r in rows) + shared[k] for k in keys}}


@router.get("/foundation")
def foundation_report(request: Request, period: str = "", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return foundation_data(db, request, ctx, period, "read_report")


ROLE_NAMES = {"student": "Siswa", "teacher": "Guru", "parent": "Orang tua", "school_admin": "Admin", "principal": "Kepala sekolah"}


def school_sheets(data: dict) -> list:
    return [("Perbandingan sekolah", ["Kode", "Sekolah", *SCORES, "Materi selesai", "Terlambat", "Dikuasai"],
             [[r["code"], r["name"], *points(r["scores"]), r["done"], r["late"], r["mastered"]] for r in data["schools"]]),
            ("Pengguna aktif", ["Sekolah", *(f"{n} aktif" for n in ROLE_NAMES.values()), *(f"{n} terdaftar" for n in ROLE_NAMES.values())],
             [[r["name"], *(r["active"][k] for k in ROLE_NAMES), *(r["users"][k] for k in ROLE_NAMES)] for r in data["schools"]]),
            ("Tren", ["Bulan", *SCORES], [[t["month"], *points(t["scores"])] for t in data["trend"]])]


@router.get("/foundation/export")
def foundation_export(request: Request, period: str = "", format: Format = "xlsx", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    data = foundation_data(db, request, ctx, period, "export_report")
    money = [[r["name"], r["billed"], r["paid"], r["overdue"], r["commission"]] for r in data["schools"]]
    shared = data["shared"]
    sheets = [*school_sheets(data), ("Keuangan (Rp)", ["Sekolah", "Tagihan", "Sudah dibayar", "Tunggakan", "Komisi sekolah"],
                                     [*money, ["Tagihan gabungan yayasan", shared["billed"], shared["paid"], shared["overdue"], 0]])]
    return send(db, request, ctx, f"laporan-yayasan-{data['period']}", f"Laporan yayasan {data['period']}", sheets, format)


# --- Operasional School Admin (RPT-03) ---
def operations_data(db: Session, request: Request, ctx: Ctx, period: str, action: str) -> dict:
    if not (ctx.has("school_admin") or ctx.has("principal")):
        deny(db, request, ctx, action)
    when, school = reports.period(period), db.get(School, ctx.school_id)
    return {"period": when.name, "school": {"id": str(school.id), "name": school.name, "code": school.code},
            **reports.compare_schools(db, [school], when)[0], "fees": reports.student_fees(db, school.id, when)}


@router.get("/operations")
def operations(request: Request, period: str = "", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return operations_data(db, request, ctx, period, "read_report")


@router.get("/operations/export")
def operations_export(request: Request, period: str = "", format: Format = "xlsx", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    data = operations_data(db, request, ctx, period, "export_report")
    fees, status = data["fees"], {"open": "Belum dibayar", "overdue": "Menunggak", "paid": "Lunas"}
    sheets = [("Pengguna", ["Role", "Terdaftar", "Aktif pada periode"], [[n, data["users"][k], data["active"][k]] for k, n in ROLE_NAMES.items()]),
              ("Belajar", ["Materi selesai", "Terlambat", "Belum selesai", "Subkompetensi dikuasai"], [[data["done"], data["late"], data["open"], data["mastered"]]]),
              ("Keuangan (Rp)", ["Tagihan sekolah", "Sudah dibayar", "Tunggakan", "Komisi sekolah", "Tagihan siswa", "Siswa lunas", "Tunggakan siswa"],
               [[data["billed"], data["paid"], data["overdue"], data["commission"], fees["billed"], fees["paid"], fees["overdue"]]]),
              ("Pembayaran siswa", ["Tagihan", "Kode siswa", "Nama", "Jumlah (Rp)", "Jatuh tempo", "Status"],
               [[i["code"], i["student_code"], i["student"], i["total"], str(i["due_on"]), status[i["status"]]] for i in fees["items"]])]
    school = data["school"]
    return send(db, request, ctx, f"operasional-{school['code']}-{data['period']}", f"Laporan operasional {school['name']} {data['period']}", sheets,
                format, ctx.school_id, ctx.school_id)


# --- Platform (RPT-05) ---
def platform_data(db: Session, request: Request, ctx: Ctx, period: str, action: str) -> dict:
    if not ctx.has("super_admin"):
        deny(db, request, ctx, action)
    return {**reports.platform_report(db, reports.period(period)), "expiring": reports.expiring(db)}


@router.get("/platform")
def platform_report(request: Request, period: str = "", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return platform_data(db, request, ctx, period, "read_report")


@router.get("/platform/export")
def platform_export(request: Request, period: str = "", format: Format = "xlsx", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    data = platform_data(db, request, ctx, period, "export_report")
    sheets = [("Ringkasan", ["MRR (Rp)", "Pendapatan (Rp)", "Perpanjangan (%)", "Akan berakhir 30 hari", "Sekolah pembeli materi", "Lisensi aktif",
                             "Materi selesai (%)", "Subkompetensi dikuasai (%)"],
               [[data["mrr"], data["income"], data["renewal"]["rate"], data["expiring"], data["buyers"]["schools"], data["buyers"]["licenses"],
                 data["completion"]["rate"], data["mastery"]["rate"]]]), *school_sheets(data),
              ("Materi", ["Kode", "Judul", "Skill", "Siswa diberi", "Membuka", "Menyelesaikan"],
               [[m["code"], m["name"], SKILL_NAMES[m["skill"]], m["given"], m["opened"], m["done"]] for m in data["materials"]])]
    return send(db, request, ctx, f"analytics-{data['period']}", f"Analytics E-TALE {data['period']}", sheets, format)
