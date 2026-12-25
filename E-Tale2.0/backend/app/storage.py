"""MAT-03: tempat menyimpan file media. Folder lokal untuk laptop, S3 (atau yang sejenis) untuk server.

File tidak punya alamat umum: selalu lewat /media/{id}/file yang memeriksa hak akses.
"""
import re
import shutil
from pathlib import Path

from fastapi import Request, Response
from fastapi.responses import FileResponse, StreamingResponse

from . import config

CHUNK = 256 * 1024
HEADERS = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}


class LocalStorage:
    def __init__(self, folder: str):
        self.folder = Path(folder)

    def put(self, key: str, source: Path, mime: str):
        target = self.folder / key
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        shutil.copyfile(source, partial)
        partial.replace(target)

    def fetch(self, key: str, target: Path):
        shutil.copyfile(self.folder / key, target)

    def exists(self, key: str) -> bool:
        return (self.folder / key).is_file()

    def response(self, key: str, mime: str, request: Request) -> Response:
        return FileResponse(self.folder / key, media_type=mime, headers=HEADERS)  # mendukung Range untuk video


class S3Storage:
    """Semua penyedia yang memakai API S3. Bucket harus privat."""

    def __init__(self, bucket: str):
        import boto3  # hanya diperlukan di server
        from botocore.config import Config
        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=config.S3_ENDPOINT or None, region_name=config.S3_REGION or None,
                                   config=Config(retries={"max_attempts": 4, "mode": "standard"}, connect_timeout=5))

    def put(self, key: str, source: Path, mime: str):
        self.client.upload_file(str(source), self.bucket, key, ExtraArgs={"ContentType": mime})

    def fetch(self, key: str, target: Path):
        self.client.download_file(self.bucket, key, str(target))

    def exists(self, key: str) -> bool:
        return self.client.list_objects_v2(Bucket=self.bucket, Prefix=key, MaxKeys=1).get("KeyCount", 0) > 0

    def response(self, key: str, mime: str, request: Request) -> Response:
        wanted = request.headers.get("range", "")
        extra = {"Range": wanted} if re.fullmatch(r"bytes=\d*-\d*", wanted) and wanted != "bytes=-" else {}
        try:
            found = self.client.get_object(Bucket=self.bucket, Key=key, **extra)
        except self.client.exceptions.ClientError as error:
            if error.response["Error"]["Code"] == "InvalidRange":
                return Response(status_code=416)
            raise
        headers = {**HEADERS, "Accept-Ranges": "bytes", "Content-Length": str(found["ContentLength"])}
        if extra:
            headers["Content-Range"] = found["ContentRange"]
        return StreamingResponse(found["Body"].iter_chunks(CHUNK), status_code=206 if extra else 200, media_type=mime,
                                 headers=headers)


storage = S3Storage(config.S3_BUCKET) if config.S3_BUCKET else LocalStorage(config.MEDIA_DIR)
