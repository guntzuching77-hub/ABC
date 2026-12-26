"""Kompresi media menjadi dua ukuran: biasa dan hemat data (MAT-03, PRD 6.5).

Jenis file ditentukan dari isinya, dan ffmpeg dipaksa membaca format itu saja: file yang menyamar sebagai
daftar putar tidak bisa membuat server membuka alamat atau file lain.
"""
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 40_000_000
LIMIT_SECONDS = {"audio": 1800, "video": 1200, "animation": 60, "recording": 600}
MAX_BYTES = {"image": 10_000_000, "audio": 40_000_000, "video": 200_000_000, "animation": 20_000_000, "recording": 20_000_000}
OUTPUT = {"image": ("image/webp", ".webp"), "audio": ("audio/mp4", ".m4a"), "recording": ("audio/mp4", ".m4a"),
          "video": ("video/mp4", ".mp4"), "animation": ("video/mp4", ".mp4")}


class BadMedia(Exception):
    pass


def sniff(head: bytes) -> str | None:
    """Nama format untuk ffmpeg, atau 'image'."""
    if head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return "image"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[4:8] == b"ftyp":
        return "mov"
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "matroska"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE6 == 0xE2):
        return "mp3"
    return None


ALLOWED = {"image": {"image"}, "audio": {"mp3", "wav", "ogg", "mov", "matroska"}, "recording": {"wav", "ogg", "mov", "matroska"},
           "video": {"mov", "matroska"}, "animation": {"gif", "mov", "matroska"}}


def _run(args: list[str], timeout: int) -> bytes:
    try:
        done = subprocess.run(args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise BadMedia("timeout") from error
    if done.returncode:
        raise BadMedia(done.stderr.decode(errors="replace")[-300:])
    return done.stdout


def _input(fmt: str, source: Path) -> list[str]:
    return ["-protocol_whitelist", "file", "-f", fmt, "-i", str(source)]


def seconds(fmt: str, source: Path) -> float | None:
    out = _run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", fmt, "-show_entries", "format=duration",
                "-of", "json", str(source)], 30)
    value = json.loads(out).get("format", {}).get("duration")
    return float(value) if value not in (None, "N/A") else None


def _scale(height: int) -> str:
    return f"scale=w=-2:h='min({height},trunc(ih/2)*2)',format=yuv420p"


def convert(kind: str, fmt: str, source: Path, folder: Path) -> tuple[Path, Path, float | None]:
    """Hasilkan (biasa, hemat, durasi)."""
    ending = OUTPUT[kind][1]
    full, low = folder / f"full{ending}", folder / f"low{ending}"
    if kind == "image":
        try:
            with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as opened:  # pembaca TIFF Pillow tidak pernah dipakai
                picture = ImageOps.exif_transpose(opened)  # EXIF (termasuk lokasi foto) tidak ikut disimpan
                picture = picture.convert("RGBA" if "A" in picture.getbands() or "transparency" in picture.info else "RGB")
        except Exception as error:  # Pillow melempar banyak jenis galat untuk file rusak
            raise BadMedia(str(error)[:200]) from error
        for target, side, quality in ((full, 1600, 80), (low, 640, 55)):
            copy = picture.copy()
            copy.thumbnail((side, side))
            copy.save(target, "WEBP", quality=quality)
        return full, low, None

    length = seconds(fmt, source)
    if length and length > LIMIT_SECONDS[kind]:
        raise BadMedia("too_long")
    base = ["ffmpeg", "-v", "error", "-y", "-nostdin", "-t", str(LIMIT_SECONDS[kind]), *_input(fmt, source), "-map_metadata", "-1"]
    done = ["-movflags", "+faststart"]
    if kind in ("audio", "recording"):
        _run([*base, "-map", "0:a:0", "-ac", "1" if kind == "recording" else "2", "-c:a", "aac",
              "-b:a", "64k" if kind == "recording" else "96k", *done, str(full),
              "-map", "0:a:0", "-ac", "1", "-ar", "24000", "-c:a", "aac", "-b:a", "32k", "-map_metadata", "-1", *done, str(low)], 300)
    else:
        sound = kind == "video"
        for target, height, crf, rate in ((full, 720, "26", "96k"), (low, 360, "31", "40k")):
            audio = ["-map", "0:a:0?", "-c:a", "aac", "-b:a", rate, "-ac", "2"] if sound else ["-an"]
            _run([*base, "-map", "0:v:0", "-vf", _scale(height), "-c:v", "libx264", "-preset", "veryfast", "-crf", crf,
                  *audio, *done, str(target)], 1800)
    return full, low, seconds("mov", full)
