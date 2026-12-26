"""Sprint 16 (RPT-01..05): laporan per role, Excel, PDF, dan cakupannya."""
import io

import pytest
from openpyxl import load_workbook

from app import clock
from app.main import app

from .conftest import Client
from .content_helpers import objective, ok
from .learning_helpers import bank, logged, material
from .test_rbac import ids, send, signin
from .test_sprint10 import answers, assessment, begin, put, right, section
from .test_sprint6 import backdate, plan, run, subscribe


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


@pytest.fixture
def busy(client, other, third, users):
    """Dua siswa dengan nilai 100 dan 0, satu materi selesai."""
    signin(client, "superadmin")
    tag = objective(client)
    bank(tag, 30)
    lesson = material(client, tag)
    signin(other, "teacher")
    room = next(c["id"] for c in other.get("/classes").json())
    ok(send(other, "POST", "/tasks", {"material_id": lesson, "class_id": room}), 201)
    row = assessment(other, [section(count=10, max_difficulty=10)])
    for who, good in (("student", True), ("siswa.c@example.test", False)):
        signin(third, who)
        view = begin(third, row)
        if good:
            for a in answers(view["id"]):
                assert put(third, view, a.position, right(a)).status_code == 200
        ok(send(third, "POST", f"/attempts/{view['id']}/sections/0/finish"))
    signin(third, "student")
    ok(third.get(f"/materials/{lesson}"))
    ok(send(third, "POST", f"/materials/{lesson}/complete"))
    return lesson


def sheets(response):
    assert response.status_code == 200, response.text
    return {s.title: [list(r) for r in s.iter_rows(values_only=True)] for s in load_workbook(io.BytesIO(response.content))}


def test_school_report_and_exports(client, other, busy, users):
    schools, _ = ids()
    signin(client, "principal")
    page = ok(client.get("/reports/school"))
    assert page["period"] == clock.today().strftime("%Y-%m") and page["summary"]["students"] == 3
    assert page["summary"]["scores"]["reading"] == 50 and page["summary"]["assessments"] == 2
    assert page["summary"]["done"] == 1 and page["classes"][0]["scores"]["reading"] == 50
    assert page["trend"][-1]["scores"]["reading"] == 50 and len(page["trend"]) == 6
    guru = next(t for t in page["teachers"] if t["name"] == "Guru Contoh")
    assert guru["tasks"] == 1 and guru["assessments"] == 1
    assert page["materials"][0] == {**page["materials"][0], "given": 3, "opened": 1, "done": 1}
    book = sheets(client.get("/reports/school/export"))
    assert set(book) == {"Ringkasan", "Tren", "Kelas", "Siswa", "Guru", "Materi"} and len(book["Siswa"]) == 4
    file = client.get("/reports/school/export?format=pdf&period=2026")
    assert file.status_code == 200 and file.content[:5] == b"%PDF-" and "pdf" in file.headers["content-type"]
    assert [r.detail["after"]["format"] for r in logged("export_report", users["kepsek"].id)] == ["xlsx", "pdf"]
    assert ok(client.get("/reports/school?period=2020-01"))["summary"]["scores"]["reading"] is None
    for bad in ("2026-13", "abc", "1999"):
        assert client.get(f"/reports/school?period={bad}").json()["detail"] == "bad_period"
    assert client.get(f"/reports/school?school_id={schools['CONTOH2']}").status_code == 403
    one = sheets(client.get(f"/reports/student/{users['siswaA'].id}/export"))
    assert one["Ringkasan"][1][4] == 100 or 100 in one["Ringkasan"][1]
    assert client.get(f"/reports/student/{users['siswaD'].id}/export").status_code == 403


def test_teacher_report_covers_own_classes_only(client, other, busy, users):
    page = ok(other.get("/reports/school"))
    assert len(page["students"]) == 3 and "teachers" not in page
    signin(client, "guru2@example.test")
    assert ok(client.get("/reports/school"))["students"] == []
    assert client.get(f"/reports/student/{users['siswaA'].id}/export").status_code == 403


def test_foundation_compares_its_schools(client, busy):
    schools, _ = ids()
    signin(client, "foundation")
    page = ok(client.get("/reports/foundation"))
    assert {r["code"] for r in page["schools"]} == {"CONTOH", "CONTOH2"}
    first = next(r for r in page["schools"] if r["code"] == "CONTOH")
    assert first["scores"]["reading"] == 50 and first["active"]["student"] == 2 and first["users"]["student"] == 3
    assert "Siswa Contoh" not in str(page)
    assert set(sheets(client.get("/reports/foundation/export"))) == {"Perbandingan sekolah", "Pengguna aktif", "Tren", "Keuangan (Rp)"}
    assert client.get("/reports/foundation/export?format=pdf").content[:5] == b"%PDF-"
    ok(client.get(f"/reports/school?school_id={schools['CONTOH2']}"))
    assert client.get(f"/reports/school?school_id={schools['LUAR']}").status_code == 403
    signin(client, "yayasan.lain@example.test")
    assert ok(client.get("/reports/foundation"))["schools"] == []


def test_money_and_platform_numbers(client, busy):
    from datetime import date
    today = clock.today()
    backdate(date(today.year, 1, 1))
    signin(client, "superadmin")
    subscribe(client, plan(client), foundation_id=ids()[1]["CONTOH"])
    page = ok(client.get("/reports/platform"))
    assert page["users"]["student"] == 4 and page["completion"]["done"] == 1 and page["completion"]["rate"] == 33.3
    assert page["teacher_actions"]["create_task"] >= 1 and page["schools"][0]["code"] == "CONTOH"
    for private in ("Siswa Contoh", "Guru Contoh", "@example.test"):
        assert private not in str(page)
    assert "Ringkasan" in sheets(client.get("/reports/platform/export"))
    assert client.get("/reports/platform/export?format=pdf").content[:5] == b"%PDF-"


def test_monthly_subscription_counts_as_recurring(client, busy):
    """Tagihan bulanan terbit setelah bulannya selesai, tetapi tetap pendapatan berulang selama langganannya aktif."""
    from datetime import timedelta
    before = clock.month_start(clock.today()) - timedelta(days=1)
    backdate(clock.month_start(before))
    signin(client, "superadmin")
    row = subscribe(client, plan(client), foundation_id=ids()[1]["CONTOH"], start=str(clock.month_start(before)))
    run(client, before.strftime("%Y-%m"))
    worth = sum(i["total"] for i in ok(client.get("/invoices"))["items"] if i["kind"] == "subscription")
    assert worth > 0 and ok(client.get("/reports/platform"))["mrr"] == worth
    ok(send(client, "POST", f"/subscriptions/{row['id']}/end"))
    assert ok(client.get("/reports/platform"))["mrr"] == 0


def test_school_class_and_trend_show_the_same_average(client, other, third, busy):
    """Siswa yang mengerjakan lebih banyak assessment tidak dihitung lebih berat di tren."""
    signin(other, "teacher")
    page = ok(other.get("/reports/school"))
    assert page["trend"][-1]["scores"] == page["summary"]["scores"]


def test_pdf_columns_keep_words_whole():
    from reportlab.pdfbase import pdfmetrics

    from app.pdf import BOLD, widths
    header = ["Siswa", "Assessment", "Subkompetensi dikuasai", "Terlambat"]
    got = widths(header, [[9, 14, 0, 0]], 700)
    assert abs(sum(got) - 700) < 0.01
    for h, w in zip(header, got):
        assert max(pdfmetrics.stringWidth(x, BOLD, 7) for x in h.split()) < w - 12


def test_operations_for_school_admin(client, busy):
    signin(client, "admin")
    page = ok(client.get("/reports/operations"))
    assert page["users"]["student"] == 3 and page["fees"]["items"] == []
    assert "Pembayaran siswa" in sheets(client.get("/reports/operations/export"))


ALLOWED = {"school": {"foundation", "principal", "admin", "teacher"}, "foundation": {"foundation"}, "operations": {"principal", "admin"},
           "platform": {"superadmin"}}


def test_who_may_open_which_report(client, users):
    schools, _ = ids()
    for who in ("superadmin", "foundation", "principal", "admin", "teacher", "student", "parent", "creator"):
        signin(client, who)
        for report, allowed in ALLOWED.items():
            for path in ("", "/export"):
                query = f"?school_id={schools['CONTOH']}" if report == "school" else ""
                got = client.get(f"/reports/{report}{path}{query}").status_code
                assert got == (200 if who in allowed else 403), (who, report, path)
