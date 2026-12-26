"""Helper ffmpeg / ffprobe / yt-dlp."""
from __future__ import annotations

import array
import json
import math
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

from .config import DATA_DIR

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class MediaError(RuntimeError):
    pass


class Cancelled(RuntimeError):
    pass


def ensure_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise MediaError(
            "ffmpeg tidak ditemukan di PATH. Install ffmpeg lalu buka ulang aplikasi."
        )
    return exe


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-1200:]
        raise MediaError(f"Perintah gagal: {' '.join(cmd[:3])}...\n{tail}")
    return proc


def ffprobe_info(path: Path) -> dict:
    proc = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    data = json.loads(proc.stdout or "{}")
    info = {
        "duration": float(data.get("format", {}).get("duration") or 0.0),
        "width": 0,
        "height": 0,
        "fps": 30.0,
        "has_audio": False,
        "has_video": False,
    }
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and not info["has_video"]:
            info["has_video"] = True
            info["width"] = int(st.get("width") or 0)
            info["height"] = int(st.get("height") or 0)
            rate = st.get("avg_frame_rate") or st.get("r_frame_rate") or "30/1"
            try:
                num, den = rate.split("/")
                info["fps"] = float(num) / float(den or 1)
            except Exception:
                info["fps"] = 30.0
        elif st.get("codec_type") == "audio":
            info["has_audio"] = True
    return info


def make_thumbnail(src: Path, dst: Path, at: float = 1.0) -> None:
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{max(at, 0):.3f}",
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-vf",
            "scale=640:-2,format=yuvj420p",
            str(dst),
        ]
    )


def extract_audio(src: Path, dst: Path) -> None:
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ]
    )


def rms_per_second(wav_path: Path) -> list[float]:
    """Energi audio per detik (0..1) untuk mendeteksi bagian ramai/tertawa."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            rate = wf.getframerate()
            total = wf.getnframes()
            values: list[float] = []
            chunk = rate
            while True:
                frames = wf.readframes(chunk)
                if not frames:
                    break
                samples = array.array("h")
                samples.frombytes(frames)
                if not samples:
                    break
                acc = 0
                for s in samples:
                    acc += s * s
                values.append(math.sqrt(acc / len(samples)) / 32768.0)
            if not values and total:
                values = [0.0]
            return values
    except Exception:
        return []


def _fmt_bytes(n: float) -> str:
    n = float(n or 0)
    if n >= 1 << 30:
        return f"{n / (1 << 30):.2f} GB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.1f} MB"
    return f"{n / 1024:.0f} KB"


def _fmt_eta(sec) -> str:
    try:
        sec = int(sec or 0)
    except (TypeError, ValueError):
        return ""
    if sec <= 0:
        return ""
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _progress_text(d: dict, label: str) -> tuple[float, str]:
    """Hitung persen + teks status dari hook yt-dlp."""
    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
    got = d.get("downloaded_bytes") or 0
    pct = (got / total * 100.0) if total else 0.0
    if not pct:
        frag, fragc = d.get("fragment_index"), d.get("fragment_count")
        if frag and fragc:
            pct = frag / fragc * 100.0
    speed = d.get("speed") or 0
    eta = _fmt_eta(d.get("eta"))
    parts = [label]
    if total:
        parts.append(f"{_fmt_bytes(got)} / {_fmt_bytes(total)}")
    elif got:
        parts.append(_fmt_bytes(got))
    if speed:
        parts.append(f"{speed / 1e6:.1f} MB/s")
    if eta:
        parts.append(f"ETA {eta}")
    return min(99.0, pct), " • ".join(parts)


def _cookie_opts(opts: dict) -> None:
    cookies = DATA_DIR / "cookies.txt"
    if cookies.exists():
        opts["cookiefile"] = str(cookies)


def _base_opts() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "retries": 5,
        "fragment_retries": 10,
        "socket_timeout": 30,
        "concurrent_fragment_downloads": 6,
        "http_chunk_size": 10 * 1024 * 1024,
    }


def _video_format(max_height: int) -> str:
    h = int(max_height or 720)
    return (
        f"bv*[height<={h}][vcodec^=avc1][protocol^=http]+ba[ext=m4a]/"
        f"bv*[height<={h}][vcodec^=avc1]+ba/"
        f"bv*[height<={h}]+ba/"
        f"b[height<={h}]/b"
    )


def download_audio(url: str, dest_dir: Path, progress_cb=None, is_cancelled=None) -> dict:
    """Unduh audio saja (cepat) untuk transkripsi. Video diambil per-section saat render."""
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(dest_dir / "audio_src.%(ext)s")

    def hook(d: dict) -> None:
        if is_cancelled and is_cancelled():
            raise Cancelled("Dibatalkan")
        if progress_cb and d.get("status") == "downloading":
            pct, text = _progress_text(d, "Mengunduh audio")
            progress_cb(pct, text)
        elif progress_cb and d.get("status") == "finished":
            progress_cb(100.0, "Audio terunduh, memproses...")

    opts = _base_opts()
    opts.update({
        "outtmpl": outtmpl,
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "progress_hooks": [hook],
        "noplaylist": True,
    })
    _cookie_opts(opts)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    files = sorted(
        [p for p in dest_dir.glob("audio_src.*")
         if p.suffix.lower() not in {".part", ".ytdl"}],
        key=lambda p: p.stat().st_size, reverse=True,
    )
    if not files:
        raise MediaError("Download audio selesai tapi file tidak ditemukan.")

    thumb = None
    thumb_url = (info or {}).get("thumbnail")
    if thumb_url:
        raw = dest_dir / "thumb_raw"
        try:
            req = urllib.request.Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw.write_bytes(resp.read())
            thumb = dest_dir / "cover.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-i", str(raw),
                 "-frames:v", "1", "-vf", "scale=640:-2", str(thumb)])
        except Exception:
            thumb = None
        finally:
            raw.unlink(missing_ok=True)

    return {
        "path": files[0],
        "title": (info or {}).get("title") or "Video",
        "uploader": (info or {}).get("uploader") or "",
        "webpage_url": (info or {}).get("webpage_url") or url,
        "duration": float((info or {}).get("duration") or 0.0),
        "thumbnail": thumb,
    }


def download_section(url: str, dest_dir: Path, name: str, start: float, end: float,
                     max_height: int = 720, progress_cb=None, is_cancelled=None) -> tuple[Path, float]:
    """Unduh hanya potongan video yang dibutuhkan untuk satu klip."""
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)
    # Nama file section dipakai ulang per klip (section_clip_1.*). Setelah
    # analisis/transkrip ulang, rentang klip bisa berubah, jadi file lama
    # harus dibuang dulu supaya yt-dlp tidak memakai video dengan waktu salah.
    for stale in dest_dir.glob(f"{name}.*"):
        if stale.suffix.lower() not in {".part", ".ytdl"}:
            try:
                stale.unlink()
            except OSError:
                pass
    start = max(0.0, float(start))
    end = max(start + 0.5, float(end))
    margin = 2.0
    s = max(0.0, start - margin)
    e = end + margin
    outtmpl = str(dest_dir / f"{name}.%(ext)s")

    def hook(d: dict) -> None:
        if is_cancelled and is_cancelled():
            raise Cancelled("Dibatalkan")
        if progress_cb and d.get("status") == "downloading":
            pct, text = _progress_text(d, "Mengunduh bagian video")
            progress_cb(pct, text)

    opts = _base_opts()
    opts.update({
        "outtmpl": outtmpl,
        "format": _video_format(max_height),
        "merge_output_format": "mp4",
        "download_ranges": lambda info, ydl: [{"start_time": s, "end_time": e}],
        "force_keyframes_at_cuts": True,
        "progress_hooks": [hook],
        "noplaylist": True,
    })
    _cookie_opts(opts)
    def _clean_parts() -> None:
        # `.part`/`.ytdl` sisa unduhan gagal bisa membuat retry crash lagi.
        for junk in list(dest_dir.glob(f"{name}.*")):
            if junk.suffix.lower() in {".part", ".ytdl"}:
                try:
                    junk.unlink()
                except OSError:
                    pass

    last_exc: Exception | None = None
    for attempt in (1, 2):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.extract_info(url, download=True)
            last_exc = None
            break
        except Cancelled:
            raise
        except Exception as exc:
            last_exc = exc
            _clean_parts()
            if attempt == 1:
                if progress_cb:
                    progress_cb(0.0, "Unduhan bagian gagal, mencoba ulang...")
                time.sleep(1.5)
    if last_exc is not None:
        raise MediaError(f"Gagal mengunduh bagian video: {last_exc}")

    files = sorted(
        [p for p in dest_dir.glob(f"{name}.*")
         if p.suffix.lower() not in {".part", ".ytdl"}],
        key=lambda p: p.stat().st_size, reverse=True,
    )
    if not files:
        raise MediaError("Gagal mengunduh bagian video untuk klip ini.")
    return files[0], s
