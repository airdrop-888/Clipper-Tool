"""ClipForge - auto clipper lokal (FastAPI)."""
from __future__ import annotations

import os
import re
import shutil
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from core.config import (
    CAPTION_PRESETS,
    DATA_DIR,
    load_settings,
    resolve_caption_style,
    sanitize_render_cfg,
)
from core.media import MediaError
from core.pipeline import Pipeline
from core.render import clip_words
from core.split import plan_split
from core.store import JobStore
from core.subtitles import build_srt, build_vtt

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ACTIVE_STATES = {"queued", "downloading", "transcribing", "analyzing", "rendering"}
UPLOAD_EXTS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".wmv", ".ts",
    ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".opus",
}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".opus"}
AUDIO_DIR = DATA_DIR / "assets" / "audio"
MAX_AUDIO_MB = max(1, int(os.environ.get("CLIPFORGE_MAX_AUDIO_MB", "64")))
MAX_UPLOAD_MB = max(1, int(os.environ.get("CLIPFORGE_MAX_UPLOAD_MB", "4096")))


def _fmt_limit(mb: int) -> str:
    if mb >= 1024 and mb % 1024 == 0:
        return f"{mb // 1024} GB"
    return f"{mb} MB"


def _sanitize_prefs(mode, clip_count, split_mode, split_value) -> dict:
    """Preferensi proses yang dipilih pengguna sebelum upload.

    mode = "viral"  -> transkripsi + analisis momen (clip_count opsional)
    mode = "split"  -> potong otomatis jadi bagian (split_mode/split_value)
    """
    mode = "split" if str(mode or "").lower() == "split" else "viral"
    prefs: dict = {"mode": mode}
    if mode == "viral":
        try:
            n = int(str(clip_count).strip())
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            prefs["clip_count"] = max(1, min(60, n))
    else:
        sm = str(split_mode or "duration").lower()
        prefs["split_mode"] = sm if sm in {"duration", "count"} else "duration"
        try:
            v = float(str(split_value).strip())
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            prefs["split_value"] = max(1.0, min(600.0, v))
    return prefs

store = JobStore()
pipeline = Pipeline(store)


@asynccontextmanager
async def lifespan(_: FastAPI):
    for job in store.all():
        if job.get("status") in ACTIVE_STATES:
            store.update(job["id"], status="error",
                         message="Proses terhenti karena server restart.",
                         error="Server dihentikan saat proses berjalan. Silakan proses ulang.")
    yield


# Aplikasi ini hanya untuk dipakai di komputer sendiri: tolak Host asing
# (proteksi DNS rebinding) dan request lintas-origin dari web lain.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "::1"]
app = FastAPI(title="ClipForge", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


@app.middleware("http")
async def local_origin_only(request, call_next):
    origin = request.headers.get("origin")
    if origin:
        host = request.headers.get("host", "")
        if origin not in {f"http://{host}", f"https://{host}"}:
            return JSONResponse({"detail": "Origin tidak diizinkan."}, status_code=403)
    return await call_next(request)


(DATA_DIR / "jobs").mkdir(parents=True, exist_ok=True)
(DATA_DIR / "assets").mkdir(parents=True, exist_ok=True)
# Jangan mount seluruh data/ — settings.json (berisi API key) & jobs.json
# tidak boleh bisa diunduh lewat /media.
app.mount("/media/jobs", StaticFiles(directory=str(DATA_DIR / "jobs")), name="media-jobs")
app.mount("/media/assets", StaticFiles(directory=str(DATA_DIR / "assets")), name="media-assets")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")



def _summary(job: dict) -> dict:
    clips = job.get("clips", [])
    return {
        "id": job["id"],
        "title": job.get("title"),
        "created_at": job.get("created_at"),
        "status": job.get("status"),
        "progress": job.get("progress", 0),
        "message": job.get("message"),
        "error": job.get("error"),
        "source": job.get("source", {}),
        "analysis_mode": job.get("analysis_mode"),
        "clip_count": len(clips),
        "ready_count": sum(1 for c in clips if c.get("status") == "done"),
    }


def _find_clip(job: dict, clip_id: str) -> dict:
    for clip in job.get("clips") or []:
        if clip.get("id") == clip_id:
            return clip
    raise HTTPException(404, "Klip tidak ditemukan")


def _slug(text: str, fallback: str) -> str:
    base = re.sub(r"[^\w-]+", "-", str(text or "").lower()).strip("-")[:60]
    return base or fallback


def _audio_item(path: Path) -> dict:
    rel = path.relative_to(DATA_DIR).as_posix()
    return {
        "name": path.name,
        "file": rel,
        "url": "/media/" + rel,
        "size": path.stat().st_size,
    }


def _audio_files() -> list[Path]:
    if not AUDIO_DIR.exists():
        return []
    return sorted((p for p in AUDIO_DIR.iterdir() if p.is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    import shutil as _shutil

    try:
        import yt_dlp

        ytdlp = bool(getattr(yt_dlp, "version", None))
    except Exception:
        ytdlp = False
    return {
        "ok": True,
        "ffmpeg": bool(_shutil.which("ffmpeg")),
        "ytdlp": ytdlp,
        "max_upload_mb": MAX_UPLOAD_MB,
    }


@app.get("/api/jobs")
def list_jobs():
    return {"jobs": [_summary(j) for j in store.all()]}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    return job


@app.post("/api/jobs")
def create_job(payload: dict = Body(...)):
    url = (payload.get("url") or "").strip()
    path = (payload.get("path") or "").strip()
    if not url and not path:
        raise HTTPException(400, "URL atau path file wajib diisi")

    raw_prefs = payload.get("prefs")
    if isinstance(raw_prefs, dict):
        prefs = _sanitize_prefs(raw_prefs.get("mode"), raw_prefs.get("clip_count"),
                                raw_prefs.get("split_mode"), raw_prefs.get("split_value"))
    else:
        prefs = None

    if path:
        p = Path(path)
        if not p.exists() or not p.is_file():
            raise HTTPException(400, f"File tidak ditemukan: {path}")
        job = store.create(title=p.stem,
                           source={"type": "upload", "url": "", "path": str(p)},
                           prefs=prefs)
        pipeline.submit(job["id"], local_file=p)
        return _summary(store.get(job["id"]))

    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(400, "URL harus diawali http:// atau https://")
    job = store.create(title="Mengambil info video...",
                       source={"type": "url", "url": url}, prefs=prefs)
    pipeline.submit(job["id"])
    return _summary(store.get(job["id"]))


@app.post("/api/upload")
def upload_video(
    file: UploadFile = File(...),
    mode: str = Form(default="viral"),
    clip_count: str = Form(default=""),
    split_mode: str = Form(default="duration"),
    split_value: str = Form(default=""),
):
    name = Path(file.filename or "video.mp4")
    ext = name.suffix.lower() or ".mp4"
    if ext not in UPLOAD_EXTS:
        raise HTTPException(
            400,
            "Format file tidak didukung. Gunakan MP4, MOV, MKV, WEBM, AVI, MP3, M4A, atau WAV.",
        )
    prefs = _sanitize_prefs(mode, clip_count, split_mode, split_value)
    job = store.create(title=name.stem, source={"type": "upload", "url": ""},
                       prefs=prefs)
    job_dir = DATA_DIR / "jobs" / job["id"]
    source_dir = job_dir / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    target = source_dir / f"source{ext}"
    limit = max(1, MAX_UPLOAD_MB) * 1024 * 1024
    size = 0
    try:
        with target.open("wb") as fh:
            while chunk := file.file.read(8 * 1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        413,
                        f"File terlalu besar (maks {_fmt_limit(MAX_UPLOAD_MB)}).",
                    )
                fh.write(chunk)
        if size == 0:
            raise HTTPException(400, "File kosong.")
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        store.delete(job["id"])
        raise
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        store.delete(job["id"])
        raise HTTPException(500, f"Gagal menyimpan file: {exc}") from exc
    store.update(job["id"], source={**job["source"], "filename": target.name})
    pipeline.submit(job["id"], local_file=target)
    return _summary(store.get(job["id"]))


@app.post("/api/jobs/{job_id}/reanalyze")
def reanalyze(job_id: str, payload: dict = Body(default={})):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    if not job.get("transcript"):
        raise HTTPException(400, "Transkrip belum tersedia")
    pipeline.submit_reanalyze(job_id, payload or {})
    return {"ok": True}


@app.post("/api/jobs/{job_id}/retranscribe")
def retranscribe(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    audio = DATA_DIR / "jobs" / job_id / "audio.wav"
    if not audio.exists():
        raise HTTPException(400, "Audio sumber tidak tersedia. Proses ulang video dari URL.")
    pipeline.submit_retranscribe(job_id)
    return {"ok": True}


@app.post("/api/jobs/{job_id}/previews")
def generate_previews(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    if not job.get("clips"):
        raise HTTPException(400, "Belum ada kandidat klip")
    pipeline.submit_previews(job_id)
    return {"ok": True}


@app.post("/api/jobs/{job_id}/render")
def render(job_id: str, payload: dict = Body(...)):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    clips = payload.get("clip_ids") or [c["id"] for c in job.get("clips", [])]
    if not clips:
        raise HTTPException(400, "Tidak ada klip yang dipilih")
    defaults = load_settings()["render"]
    cfg = sanitize_render_cfg({**defaults, **{k: v for k, v in payload.items() if k != "clip_ids"}})
    pipeline.submit_render(job_id, clips, cfg)
    return {"ok": True, "count": len(clips)}


@app.post("/api/jobs/{job_id}/split")
def split_job(job_id: str, payload: dict = Body(...)):
    """Potong otomatis: bagi video jadi beberapa klip (mode durasi / jumlah)."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    if job.get("status") in ACTIVE_STATES:
        raise HTTPException(400, "Proses masih berjalan. Tunggu selesai dulu.")
    duration = float((job.get("source") or {}).get("duration") or 0.0)
    if duration <= 0:
        raise HTTPException(400, "Durasi video tidak diketahui.")

    mode = str(payload.get("mode") or "duration").lower()
    if mode not in {"duration", "count"}:
        mode = "duration"
    try:
        value = float(payload.get("value"))
    except (TypeError, ValueError):
        value = 15.0 if mode == "duration" else 4.0

    start, end = 0.0, duration
    if str(payload.get("ref") or "video").lower() == "clip" and payload.get("clip_id"):
        base = _find_clip(job, str(payload["clip_id"]))
        start = max(0.0, float(base.get("start") or 0.0))
        end = min(duration, float(base.get("end") or duration))

    parts = plan_split(duration, mode, value, start, end)
    if not parts:
        raise HTTPException(
            400, "Tidak bisa memotong dengan pengaturan itu. Coba durasi atau jumlah lain.")
    pipeline.submit_split(job_id, {**payload, "mode": mode, "value": value})
    return {"ok": True, "parts": len(parts)}


@app.delete("/api/jobs/{job_id}/clips/{clip_id}")
def delete_clip(job_id: str, clip_id: str):
    """Hapus satu klip beserta hasil render-nya."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    try:
        return pipeline.delete_clip(job_id, clip_id)
    except MediaError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.patch("/api/jobs/{job_id}/clips/{clip_id}")
def patch_clip(job_id: str, clip_id: str, payload: dict = Body(...)):
    """Edit rentang/judul/hook/koreksi caption satu klip."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    _find_clip(job, clip_id)
    try:
        clip = pipeline.update_clip(job_id, clip_id, payload or {})
    except MediaError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "clip": clip}


def _caption_response(job_id: str, clip_id: str, kind: str) -> Response:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    clip = _find_clip(job, clip_id)
    try:
        duration = float(clip["end"]) - float(clip["start"])
    except (KeyError, TypeError, ValueError):
        duration = 0.0
    words = clip_words(job, clip)
    if kind == "vtt":
        body = build_vtt(words, duration)
        media, ext = "text/vtt", "vtt"
    else:
        body = build_srt(words, duration)
        media, ext = "application/x-subrip", "srt"
    if not body:
        raise HTTPException(400, "Belum ada teks untuk klip ini.")
    name = f"{_slug(clip.get('title') or clip_id, clip_id)}.{ext}"
    return Response(
        content=body,
        media_type=f"{media}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.get("/api/jobs/{job_id}/clips/{clip_id}/srt")
def clip_srt(job_id: str, clip_id: str):
    return _caption_response(job_id, clip_id, "srt")


@app.get("/api/jobs/{job_id}/clips/{clip_id}/vtt")
def clip_vtt(job_id: str, clip_id: str):
    return _caption_response(job_id, clip_id, "vtt")


def _clip_source_info(job: dict, clip: dict) -> dict:
    """URL video untuk preview studio + offset waktu absolut video tsb.

    clip_time = video.currentTime + offset - clip.start
    """
    job_id = job["id"]
    jdir = DATA_DIR / "jobs" / job_id
    src = job.get("source") or {}
    start = float(clip.get("start") or 0.0)
    end = float(clip.get("end") or 0.0)
    info = {
        "clip_id": clip.get("id"),
        "start": round(start, 3),
        "end": round(end, 3),
        "duration": round(max(0.0, end - start), 3),
        "offset": 0.0,
        "url": "",
        "kind": "none",
        "rendered": "",
        "preview": "",
        "needs_section": False,
    }
    if clip.get("preview"):
        info["preview"] = "/media/" + str(clip["preview"]).replace("\\", "/")
    if clip.get("file"):
        info["rendered"] = "/media/" + str(clip["file"]).replace("\\", "/")

    filename = str(src.get("filename") or "")
    if filename:
        local = jdir / "source" / filename
        if local.exists():
            info.update({
                "url": f"/media/jobs/{job_id}/source/{quote(filename)}",
                "offset": 0.0,
                "kind": "source",
            })
            return info

    sec = (job.get("sections") or {}).get(clip.get("id"))
    if isinstance(sec, dict) and sec.get("file"):
        local = jdir / "source" / str(sec["file"])
        if local.exists():
            info.update({
                "url": f"/media/jobs/{job_id}/source/{quote(str(sec['file']))}",
                "offset": float(sec.get("start") or 0.0),
                "kind": "section",
            })
            return info

    if info["rendered"]:
        info.update({
            "url": info["rendered"],
            "offset": start,
            "kind": "rendered",
        })
        return info

    info["needs_section"] = bool(src.get("url"))
    return info


@app.get("/api/jobs/{job_id}/clips/{clip_id}/source")
def clip_source(job_id: str, clip_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    clip = _find_clip(job, clip_id)
    return _clip_source_info(job, clip)


@app.post("/api/jobs/{job_id}/clips/{clip_id}/section")
def clip_section(job_id: str, clip_id: str):
    """Unduh potongan video klip (job URL) untuk dipakai preview studio."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    _find_clip(job, clip_id)
    try:
        pipeline.prepare_section(job_id, clip_id, max_height=480)
    except MediaError as exc:
        raise HTTPException(400, str(exc)) from exc
    fresh = store.get(job_id)
    if not fresh:
        raise HTTPException(404, "Job tidak ditemukan")
    return _clip_source_info(fresh, _find_clip(fresh, clip_id))


@app.get("/api/jobs/{job_id}/clips/{clip_id}/words")
def clip_words_api(job_id: str, clip_id: str):
    """Data kata + gaya caption efektif untuk preview studio."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    clip = _find_clip(job, clip_id)
    start = float(clip.get("start") or 0.0)
    end = float(clip.get("end") or 0.0)
    preset_key = load_settings()["render"].get("preset", "hormozi")
    if preset_key not in CAPTION_PRESETS:
        preset_key = "hormozi"
    preset = CAPTION_PRESETS[preset_key]
    return {
        "clip_id": clip_id,
        "start": round(start, 3),
        "end": round(end, 3),
        "duration": round(max(0.0, end - start), 3),
        "words": clip_words(job, clip),
        "style": clip.get("style") or {},
        "preset_key": preset_key,
        "preset": preset,
        "effective": resolve_caption_style(preset, clip.get("style")),
        "hook": clip.get("hook") or "",
        "caption": clip.get("caption") or "",
        "smart_crop": clip.get("smart_crop"),
    }


@app.get("/api/jobs/{job_id}/zip")
def download_zip(job_id: str):
    """Unduh semua klip yang sudah dirender dalam satu file ZIP (+ SRT)."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    files: list[tuple[dict, Path]] = []
    for clip in job.get("clips") or []:
        if clip.get("status") == "done" and clip.get("file"):
            path = DATA_DIR / clip["file"]
            if path.exists():
                files.append((clip, path))
    if not files:
        raise HTTPException(400, "Belum ada klip yang selesai dirender.")
    target = DATA_DIR / "jobs" / job_id / "clips.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as zf:
        for clip, path in files:
            base = _slug(clip.get("title") or clip["id"], clip["id"])
            name = f"{base}.mp4"
            n = 2
            while name.lower() in used:
                name = f"{base}-{n}.mp4"
                n += 1
            used.add(name.lower())
            zf.write(path, arcname=name)
            try:
                duration = float(clip["end"]) - float(clip["start"])
                srt = build_srt(clip_words(job, clip), duration)
                if srt:
                    zf.writestr(f"{name[:-4]}.srt", srt)
            except Exception:
                pass
    return FileResponse(target, media_type="application/zip",
                        filename=f"clipforge-{job_id}.zip")


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    pipeline.cancel(job_id)
    store.delete(job_id)
    folder = DATA_DIR / "jobs" / job_id
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    return {"ok": True}


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    if job.get("status") not in ACTIVE_STATES:
        return {"ok": True, "status": job.get("status")}
    pipeline.cancel(job_id)
    return {"ok": True, "status": "cancelling"}


@app.post("/api/jobs/{job_id}/reveal")
def reveal(job_id: str):
    folder = DATA_DIR / "jobs" / job_id / "clips"
    if not folder.exists():
        folder = DATA_DIR / "jobs" / job_id
    if not folder.exists():
        raise HTTPException(404, "Folder tidak ditemukan")
    try:
        os.startfile(str(folder))  # type: ignore[attr-defined]
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return {"ok": True}


@app.get("/api/storage")
def storage():
    return pipeline.storage_info()


@app.post("/api/jobs/{job_id}/cleanup")
def cleanup(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan")
    try:
        return pipeline.cleanup(job_id)
    except MediaError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/upload-logo")
async def upload_logo(file: UploadFile = File(...)):
    ext = Path(file.filename or "logo.png").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(400, "Logo harus PNG, JPG, atau WEBP.")
    folder = DATA_DIR / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("logo.*"):
        try:
            old.unlink()
        except OSError:
            pass
    target = folder / f"logo{ext}"
    size = 0
    with target.open("wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > 8 * 1024 * 1024:
                fh.close()
                target.unlink(missing_ok=True)
                raise HTTPException(400, "Logo terlalu besar (maks 8 MB).")
            fh.write(chunk)
    rel = target.relative_to(DATA_DIR).as_posix()
    pipeline.update_settings({"render": {"watermark_image": rel}})
    return {"ok": True, "path": rel}


@app.delete("/api/logo")
def delete_logo():
    folder = DATA_DIR / "assets"
    for old in folder.glob("logo.*") if folder.exists() else []:
        try:
            old.unlink()
        except OSError:
            pass
    pipeline.update_settings({"render": {"watermark_image": ""}})
    return {"ok": True}


@app.get("/api/assets/audio")
def list_audio():
    return {"items": [_audio_item(p) for p in _audio_files()]}


@app.post("/api/assets/audio")
async def upload_audio(file: UploadFile = File(...)):
    ext = Path(file.filename or "audio.mp3").suffix.lower()
    if ext not in AUDIO_EXTS:
        raise HTTPException(400, "Format audio tidak didukung (MP3, M4A, WAV, FLAC, OGG, AAC, OPUS).")
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    stem = _slug(Path(file.filename or "audio").stem[:40], "musik")
    target = AUDIO_DIR / f"{stem}-{uuid.uuid4().hex[:8]}{ext}"
    limit = MAX_AUDIO_MB * 1024 * 1024
    size = 0
    try:
        with target.open("wb") as fh:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"Audio terlalu besar (maks {_fmt_limit(MAX_AUDIO_MB)}).")
                fh.write(chunk)
        if size == 0:
            raise HTTPException(400, "File audio kosong.")
    except HTTPException:
        target.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(500, f"Gagal menyimpan audio: {exc}") from exc
    return {"ok": True, "item": _audio_item(target)}


@app.delete("/api/assets/audio/{name}")
def delete_audio(name: str):
    safe = re.sub(r"[^\w.\-]+", "", name)
    if not safe or safe != name:
        raise HTTPException(400, "Nama file tidak valid.")
    target = AUDIO_DIR / safe
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "Audio tidak ditemukan.")
    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(500, str(exc)) from exc
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    return load_settings()


@app.post("/api/settings")
def update_settings(payload: dict = Body(...)):
    return pipeline.update_settings(payload)


@app.get("/api/presets")
def presets():
    return CAPTION_PRESETS


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
