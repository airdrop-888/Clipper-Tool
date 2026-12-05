"""Pesan error ramah pengguna + log teknis untuk troubleshooting."""
from __future__ import annotations

import re
import traceback
from datetime import datetime

from .config import DATA_DIR

LOG_DIR = DATA_DIR / "logs"

_ANSI = re.compile(r"\x1b\[[0-9;]*m")

_HINTS: list[tuple[tuple[str, ...], str]] = [
    (
        ("http error 404", "not found", "does not exist", "unable to download webpage"),
        "Video tidak ditemukan (404). Periksa lagi link-nya atau pastikan video masih publik.",
    ),
    (
        ("private video", "login required", "sign in", "members-only", "join this channel",
         "confirm you", "not a bot", "cookies", "requires authentication"),
        "Video privat / butuh login. Ekspor cookies browser ke data/cookies.txt lalu coba lagi.",
    ),
    (
        ("age-restricted", "age restricted", "inappropriate for some users"),
        "Video dibatasi usia. Ekspor cookies dari akun yang sudah login ke data/cookies.txt.",
    ),
    (
        ("unsupported url", "no suitable info", "is not a valid url"),
        "Link tidak didukung. Tempel link video YouTube, TikTok, Instagram, atau Facebook.",
    ),
    (
        ("video unavailable", "has been removed", "account has been terminated",
         "no video formats", "this video is not available"),
        "Video tidak tersedia atau sudah dihapus dari sumbernya.",
    ),
    (
        ("no space left", "disk full", "errno 28"),
        "Disk penuh. Buka Pengaturan → Penyimpanan → Hapus cache, lalu coba lagi.",
    ),
    (
        ("cuda", "cudnn", "cublas", "no kernel image", "libcudnn"),
        "GPU/CUDA tidak siap di komputer ini. Ubah Device ke CPU di Pengaturan lalu proses ulang.",
    ),
    (
        ("out of memory", "memoryerror", "cannot allocate memory"),
        "RAM tidak cukup untuk proses ini. Pakai model Whisper lebih kecil (base/small) lalu coba lagi.",
    ),
    (
        ("moov atom", "invalid data found", "could not find codec", "error opening input",
         "ffprobe", "ffmpeg gagal", "hasil render kosong", "tidak bisa dibaca"),
        "File media tidak bisa dibaca. Pastikan formatnya video/audio yang valid (MP4, MOV, MKV, WEBM).",
    ),
    (
        ("permission denied", "access is denied", "winerror 5"),
        "Akses file ditolak. Tutup aplikasi lain yang sedang memakai file ini, atau jalankan ulang ClipForge.",
    ),
    (
        ("timed out", "timeout", "connection reset", "connection aborted", "getaddrinfo",
         "temporary failure in name resolution", "ssl", "network is unreachable"),
        "Koneksi internet gagal / timeout. Periksa jaringan lalu coba lagi.",
    ),
    (
        ("no such file or directory", "file tidak ditemukan"),
        "File sumber tidak ditemukan. Proses ulang video (atau render ulang dari file asli).",
    ),
]

_DEFAULT = "Terjadi kesalahan saat memproses. Coba lagi; kalau tetap gagal, cek log di data/logs/error.log."


def _first_line(text: str, limit: int = 240) -> str:
    text = _ANSI.sub("", text or "").replace("\r", "\n")
    for line in text.split("\n"):
        line = line.strip().strip("'\"")
        if not line or line.startswith(("Traceback ", "File \"", "    ")):
            continue
        line = re.sub(r"^ERROR:\s*", "", line)
        line = re.sub(r"\s+", " ", line)
        return line[:limit]
    return ""


def friendly_error(exc: BaseException | str | None) -> str:
    """Ubah exception teknis jadi satu kalimat yang bisa dibaca pengguna."""
    raw = str(exc or "")
    low = raw.lower()
    for needles, message in _HINTS:
        if any(n in low for n in needles):
            return message
    if "traceback (most recent call last)" in low:
        head = _first_line(raw.split("Traceback (most recent call last)")[0])
        return head or _DEFAULT
    head = _first_line(raw)
    if not head:
        return _DEFAULT
    return head


def log_exception(context: str, exc: BaseException) -> None:
    """Simpan traceback lengkap untuk debugging, tanpa mengganggu pengguna."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / "error.log"
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"\n[{stamp}] {context}\n")
            fh.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        # Jaga ukuran log supaya tidak membengkak.
        if path.stat().st_size > 5 * 1024 * 1024:
            text = path.read_text(encoding="utf-8", errors="replace")[-2 * 1024 * 1024:]
            path.write_text(text, encoding="utf-8")
    except Exception:
        pass
