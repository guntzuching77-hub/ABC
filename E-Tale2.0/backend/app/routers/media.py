"""MAT-03: unggah, kompres, dan kirim media. File hanya keluar setelah hak akses diperiksa."""
import logging
import shutil
import tempfile
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import convert
from ..content import manages, may_read, reviews
from ..db import SessionLocal, get_db
from ..deps import audit, fail, require_csrf
from ..models import now
from ..models_content import Answer, Attempt, Material, MaterialVersion, Media, Question
from ..rbac import Ctx, context, deny
from ..storage import storage

router = APIRouter(prefix="/media", tags=["media"])
SLOW = ("video", "animation", "audio")  # dikompres di belakang layar; yang lain langsung selesai
WORKERS = threading.Semaphore(2)        # ffmpeg berat: paling banyak dua sekaligus
STUCK = timedelta(hours=1)
log = logging.getLogger(__name__)


def key(media: Media, low: bool = False) -> str:
    return f"{media.kind}/{media.id}/{'low' if low else 'full'}{convert.OUTPUT[media.kind][1]}"


def media_json(row: Media):
    # Server mati di tengah kompresi: minta unggah ulang, jangan menunggu selamanya.
    status = "failed" if row.status == "processing" and now() - row.created_at > STUCK else row.status
    return {"id": str(row.id), "kind": row.kind, "status": status, "size": row.size, "low_size": row.low_size,
            "seconds": row.seconds}


def compress(row: Media, fmt: str, folder: Path):
    """Isi ukuran dan status baris media; file asli dihapus setelahnya."""
    with WORKERS:
        full, low, length = convert.convert(row.kind, fmt, folder / "source", folder)
        mime = convert.OUTPUT[row.kind][0]
        storage.put(key(row), full, mime)
        storage.put(key(row, True), low, mime)
        row.mime, row.size, row.low_size, row.seconds = mime, full.stat().st_size, low.stat().st_size, length
        row.status = "ready"


def compress_later(media_id: uuid.UUID, fmt: str, folder: Path):
    with SessionLocal() as db:
        try:
            row = db.get(Media, media_id)
            db.commit()  # jangan menahan koneksi selama ffmpeg bekerja
            if not row:
                return
            try:
                compress(row, fmt, folder)
            except Exception:
                log.exception("kompresi media %s gagal", media_id)
                db.rollback()
                row = db.get(Media, media_id)
                if row:
                    row.status = "failed"
            db.commit()
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def store(db: Session, kind: str, upload: UploadFile, user_id: uuid.UUID, tasks: BackgroundTasks | None = None, **owner) -> Media:
    """Periksa dan simpan unggahan. Tanpa tasks: selesai dikompres sebelum fungsi ini kembali."""
    head = upload.file.read(16)
    fmt = convert.sniff(head)
    if fmt not in convert.ALLOWED[kind]:
        fail(422, "bad_media")
    folder = Path(tempfile.mkdtemp(prefix="etale-media-"))
    later = False
    try:
        upload.file.seek(0)
        left = convert.MAX_BYTES[kind]
        with (folder / "source").open("wb") as target:
            while chunk := upload.file.read(1024 * 1024):
                left -= len(chunk)
                if left < 0:
                    fail(422, "media_too_big")
                target.write(chunk)
        row = Media(id=uuid.uuid4(), kind=kind, uploaded_by=user_id, **owner)
        db.add(row)
        if tasks:
            db.commit()
            tasks.add_task(compress_later, row.id, fmt, folder)
            later = True
        else:
            try:
                compress(row, fmt, folder)
            except convert.BadMedia:
                db.rollback()
                fail(422, "bad_media")
            db.flush()
        return row
    finally:
        if not later:
            shutil.rmtree(folder, ignore_errors=True)


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def upload(request: Request, tasks: BackgroundTasks, file: UploadFile,
           kind: Literal["image", "audio", "video", "animation"] = Form(), material_id: uuid.UUID | None = Form(None),
           question_id: uuid.UUID | None = Form(None), ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    from .questions import manages as manages_question
    if (material_id is None) == (question_id is None):
        fail(422, "invalid_input")
    row = db.get(Material, material_id) if material_id else db.get(Question, question_id)
    if not row or not (manages(ctx, row) if material_id else manages_question(ctx, row)):
        deny(db, request, ctx, "upload_media", target=material_id or question_id)
    school = row.school_id
    media = store(db, kind, file, ctx.user.id, tasks if kind in SLOW else None, material_id=material_id, question_id=question_id)
    audit(db, request, "upload_media", actor=ctx.user.id, target=material_id or question_id, school=school,
          detail={"after": {"kind": kind}})
    db.commit()
    return media_json(media)


def readable(db: Session, ctx: Ctx, row: Media) -> bool:
    if row.material_id:
        material = db.get(Material, row.material_id)
        if manages(ctx, material):
            return True
        versions = [material.live] if material.live else []
        if reviews(db, ctx, material):  # pemeriksa juga membuka versi yang diajukan
            versions += db.scalars(select(MaterialVersion).where(MaterialVersion.material_id == material.id,
                                                                 MaterialVersion.status != "draft"))
        elif not may_read(db, ctx, material):
            return False
        return any(b.get("media_id") == str(row.id) for v in versions for b in v.content)
    from .attempts import may_see
    if row.attempt_id:
        return may_see(db, ctx, db.get(Attempt, row.attempt_id))
    from .questions import may_read as may_read_question
    if may_read_question(db, ctx, db.get(Question, row.question_id)):
        return True
    asked = db.scalars(select(Attempt).join(Answer, Answer.attempt_id == Attempt.id)
                       .where(Answer.question_id == row.question_id,
                              Answer.snapshot["media_id"].astext == str(row.id),
                              Attempt.student_id == ctx.user.id if ctx.has("student") else Attempt.school_id == ctx.school_id))
    return any(may_see(db, ctx, a) for a in asked)


def one_media(db: Session, request: Request, ctx: Ctx, media_id: uuid.UUID) -> Media:
    row = db.get(Media, media_id)
    if not row or not readable(db, ctx, row):
        deny(db, request, ctx, "read_media", target=media_id)
    return row


@router.get("/{media_id}")
def read_media(media_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return media_json(one_media(db, request, ctx, media_id))


@router.get("/{media_id}/file")
def read_file(media_id: uuid.UUID, request: Request, q: Literal["full", "low"] = "full", ctx: Ctx = Depends(context),
              db: Session = Depends(get_db)):
    row = one_media(db, request, ctx, media_id)
    if row.status != "ready":
        fail(409, "media_not_ready")
    name, mime = key(row, q == "low"), row.mime
    db.close()  # pengiriman video bisa lama: koneksi database dilepas dulu
    if not storage.exists(name):
        fail(404, "media_missing")
    return storage.response(name, mime, request)
