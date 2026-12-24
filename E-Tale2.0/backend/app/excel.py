"""Baca dan tulis Excel yang aman: batas ukuran, dan teks tidak pernah dibaca sebagai rumus."""
import io
import zipfile

from fastapi import Response
from openpyxl import Workbook, load_workbook

from .deps import fail

MAX_IMPORT_BYTES, MAX_IMPORT_ROWS = 1_000_000, 500


def open_book(content: bytes):
    if len(content) > MAX_IMPORT_BYTES:
        fail(422, "file_too_big")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:  # tolak "zip bomb"
            if sum(i.file_size for i in z.infolist()) > 20_000_000:
                fail(422, "file_too_big")
        return load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        fail(422, "bad_file")


def table(sheet, required: set[str], limit: int = MAX_IMPORT_ROWS) -> list[dict]:
    """Baris pertama adalah judul kolom. Baris kosong dilewati; nomor baris sama seperti di Excel."""
    def clean(value) -> str:
        if isinstance(value, float) and value.is_integer():
            value = int(value)  # 7.0 dari Excel dibaca 7
        return "" if value is None else str(value).strip()

    try:
        rows = sheet.iter_rows(values_only=True)
        header = [clean(h).lower() for h in next(rows, [])]
        if not required <= set(header):
            fail(422, "bad_columns")
        result = []
        for number, row in enumerate(rows, start=2):
            values = {h: clean(v) for h, v in zip(header, row)}
            if any(values.values()):
                result.append({"row": number, **values})
            if len(result) > limit:
                fail(422, "too_many_rows")
        return result
    except (KeyError, ValueError, OSError):
        fail(422, "bad_file")


def workbook(sheets: list[tuple[str, list[str], list[list]]], filename: str) -> Response:
    book = Workbook()
    book.remove(book.active)
    for title, header, rows in sheets:
        sheet = book.create_sheet(title)
        for r, row in enumerate([header, *rows], start=1):
            for c, value in enumerate(row, start=1):
                cell = sheet.cell(r, c, value)
                if isinstance(value, str):
                    cell.data_type = "s"  # "=1+1" tetap teks, bukan rumus
        sheet.freeze_panes = "A2"
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 50)
    out = io.BytesIO()
    book.save(out)
    return Response(out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
