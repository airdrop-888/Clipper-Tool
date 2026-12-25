"""Render klip vertikal dengan ffmpeg."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import CAPTION_PRESETS, DATA_DIR
from .media import CREATE_NO_WINDOW, MediaError, make_thumbnail, run
from .subtitles import build_ass
from .textfix import (
    clean_text,
    clean_words,
    hook_from_words,
    is_junk_text,
    is_repetitive,
    words_from_text,
)


def poster_time(duration: float, cover_at=None) -> float:
    """Waktu frame poster: `cover_at` (detik relatif klip) atau 30% durasi."""
    duration = max(0.0, float(duration or 0.0))
    base = min(0.9, max(0.25, duration * 0.3)) if duration else 0.0
    if isinstance(cover_at, (int, float)) and cover_at == cover_at:
        base = min(max(0.0, float(cover_at)), max(0.0, duration - 0.05))
    return base


def _words_in_range(job: dict, start: float, end: float) -> list[dict]:
    tr = job.get("transcript") or {}
    words: list[dict] = []
    for seg in tr.get("segments", []):
        if seg["end"] <= start - 0.3 or seg["start"] >= end + 0.3:
            continue
        for w in seg.get("words", []):
            if w["end"] <= start or w["start"] >= end:
                continue
            words.append({
                "start": max(0.0, w["start"] - start),
                "end": max(0.0, w["end"] - start),
                "word": w["word"],
            })
    # fallback: kalau tidak ada word timestamp, pecah per segmen
    if not words:
        for seg in tr.get("segments", []):
            if seg["end"] <= start or seg["start"] >= end:
                continue
            parts = seg["text"].split()
            if not parts:
                continue
            dur = (min(end, seg["end"]) - max(start, seg["start"])) / len(parts)
            base = max(0.0, seg["start"] - start)
            for i, word in enumerate(parts):
                words.append({
                    "start": base + i * dur,
                    "end": base + (i + 1) * dur,
                    "word": word,
                })
    words.sort(key=lambda w: w["start"])
    # Pembersihan defensif: proyek lama masih menyimpan transkrip yang bisa
    # mengandung pengulangan/halusinasi Whisper.
    return clean_words(words)


def clip_words(job: dict, clip: dict) -> list[dict]:
    """Kata untuk caption klip: pakai koreksi manual kalau ada.

    User bisa mengedit teks caption per klip (mis. nama/slang yang salah dengar).
    Karena jumlah kata bisa berubah, timing dibagi proporsional sepanjang durasi
    klip supaya karaoke tetap sinkron.
    """
    start = float(clip.get("start") or 0.0)
    end = float(clip.get("end") or 0.0)
    duration = max(1.0, end - start)
    caption = clean_text(str(clip.get("caption") or ""))
    if caption:
        words = words_from_text(caption, duration)
        if words:
            return words
    return _words_in_range(job, start, end)


def _crop_x_expression(points: list[tuple[float, float]]) -> str:
    """Ubah keyframe (detik, x 0..1) jadi ekspresi crop x untuk ffmpeg."""
    pts: list[tuple[float, float]] = []
    for t, x in points:
        t = max(0.0, float(t))
        x = min(1.0, max(0.0, float(x)))
        if pts and t - pts[-1][0] < 0.02:
            pts[-1] = (t, x)
        else:
            pts.append((t, x))
    if not pts:
        return "(iw-ow)/2"

    def seg(i: int) -> str:
        if i >= len(pts) - 1:
            return f"{pts[-1][1]:.5f}"
        t0, x0 = pts[i]
        t1, x1 = pts[i + 1]
        return (f"if(lt(t,{t1:.3f}),{x0:.5f}+({x1:.5f}-{x0:.5f})"
                f"*(t-{t0:.3f})/{max(t1 - t0, 0.001):.3f},{seg(i + 1)})")

    return f"clip(({seg(0)})*iw-ow/2,0,iw-ow)"


def _filter_graph(layout: str, width: int, height: int, fps: int,
                  crop_x: float, crop_y: float, ass_name: str,
                  crop_expr: str | None = None,
                  out_label: str = "v") -> str:
    if layout == "blur":
        return (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},gblur=sigma=32,eq=brightness=-0.10:saturation=1.15[bg2];"
            f"[fg]scale={width}:-2[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,"
            f"fps={fps},ass={ass_name}[{out_label}]"
        )
    if layout == "fit":
        return (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"fps={fps},ass={ass_name}[{out_label}]"
        )
    if crop_expr:
        return (
            f"[0:v]crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':x='{crop_expr}':"
            f"y='(ih-oh)/2',scale={width}:{height},"
            f"fps={fps},ass={ass_name}[{out_label}]"
        )
    return (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}:(iw-ow)*{crop_x:.3f}:(ih-oh)*{crop_y:.3f},"
        f"fps={fps},ass={ass_name}[{out_label}]"
    )


def _logo_overlay(width: int, height: int, logo_path: Path,
                  cfg: dict, logo_idx: int = 1) -> str:
    """Rantai filter overlay logo (input `logo_idx`) di atas video berlabel [vb]."""
    try:
        ratio = float(cfg.get("logo_scale", 0.16))
    except (TypeError, ValueError):
        ratio = 0.16
    ratio = min(0.5, max(0.05, ratio))
    logo_w = max(48, int(width * ratio))
    margin = max(16, int(width * 0.035))
    pos = str(cfg.get("logo_pos") or "top-right").lower()
    edges = {
        "top-left": (f"{margin}", f"{margin}"),
        "top-right": (f"W-w-{margin}", f"{margin}"),
        "bottom-left": (f"{margin}", f"H-h-{margin}"),
        "bottom-right": (f"W-w-{margin}", f"H-h-{margin}"),
        "center": ("(W-w)/2", "(H-h)/2"),
    }
    x, y = edges.get(pos, edges["top-right"])
    return (
        f";[{logo_idx}:v]scale={logo_w}:-1:flags=lanczos[lg];"
        f"[vb][lg]overlay={x}:{y}:eof_action=repeat[v]"
    )


def _resolve_music(clip: dict) -> Path | None:
    """Path audio latar klip bila ada & valid (harus di dalam data/assets/audio)."""
    cfg = clip.get("audio") or {}
    if not isinstance(cfg, dict):
        return None
    rel = str(cfg.get("file") or "").strip().replace("\\", "/")
    if not rel or ".." in rel.split("/"):
        return None
    root = (DATA_DIR / "assets" / "audio").resolve()
    cand = (DATA_DIR / rel).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        return None
    return cand if cand.exists() and cand.is_file() else None


def render_clip(job: dict, clip: dict, render_cfg: dict, on_progress=None,
                source_path: Path | None = None, offset: float = 0.0,
                crop_points: list[tuple[float, float]] | None = None,
                thumb_only: bool = False) -> dict:
    job_dir = DATA_DIR / "jobs" / job["id"]
    if source_path is None:
        source = job_dir / "source" / str(job["source"].get("filename") or "")
    else:
        source = source_path
    if not source.exists():
        raise MediaError("File sumber tidak ditemukan.")

    work_dir = job_dir / "work" / clip["id"]
    out_dir = job_dir / "clips"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    width = int(render_cfg.get("width", 1080))
    height = int(render_cfg.get("height", 1920))
    fps = int(render_cfg.get("fps", 30))
    layout = render_cfg.get("layout", "crop")
    preset_key = render_cfg.get("preset", "hormozi")
    preset = CAPTION_PRESETS.get(preset_key, CAPTION_PRESETS["hormozi"])
    show_hook = bool(render_cfg.get("hook", True))

    clip_start = float(clip["start"])
    clip_end = float(clip["end"])
    start = max(0.0, clip_start - offset)
    end = max(start + 1.0, clip_end - offset)
    duration = max(1.0, end - start)

    words = clip_words(job, clip)
    hook = None
    if show_hook:
        hook = clean_text(str(clip.get("hook") or ""))
        # Hook lama bisa berupa pengulangan ("kamu kamu kamu"); kalau begitu
        # ambil kalimat utuh pertama dari caption klip.
        if not hook or is_junk_text(hook) or is_repetitive(hook):
            hook = hook_from_words(words) or None
        if hook and (is_junk_text(hook) or is_repetitive(hook)):
            hook = None

    overlays = clip.get("overlays") or []
    if not isinstance(overlays, list):
        overlays = []

    wm_text = clean_text(str(render_cfg.get("watermark_text") or ""))
    watermark = None
    if wm_text:
        watermark = {
            "text": wm_text,
            "pos": render_cfg.get("watermark_pos", "top-right"),
            "opacity": render_cfg.get("watermark_opacity", 55),
        }

    logo_path: Path | None = None
    raw_logo = str(render_cfg.get("watermark_image") or "").strip()
    if raw_logo:
        candidate = Path(raw_logo)
        if not candidate.is_absolute():
            candidate = DATA_DIR / candidate
        if candidate.exists() and candidate.is_file():
            logo_path = candidate

    ass_text = build_ass(
        words, duration, preset, width, height,
        hook=hook, watermark=watermark, overlays=overlays,
        style=clip.get("style") if isinstance(clip.get("style"), dict) else None,
    )
    ass_path = work_dir / "sub.ass"
    ass_path.write_text(ass_text, encoding="utf-8")

    out_path = out_dir / f"{clip['id']}.mp4"
    thumb_path = out_dir / f"{clip['id']}.jpg"

    crop_x = float(render_cfg.get("crop_x", 0.5))
    crop_y = float(render_cfg.get("crop_y", 0.5))
    crop_expr = _crop_x_expression(crop_points) if crop_points else None
    out_label = "vb" if logo_path else "v"

    graph = _filter_graph(layout, width, height, fps, crop_x, crop_y,
                          "sub.ass", crop_expr, out_label=out_label)
    if logo_path:
        graph += _logo_overlay(width, height, logo_path, render_cfg)

    # Poster/thumbnail diambil dari frame bersih dengan hook saja (tanpa
    # caption), supaya saat video belum diputar tidak ada dua blok teks
    # bertumpuk di kartu klip. `cover_at` (detik relatif klip) menang atas
    # waktu otomatis; dipakai skill Smart Cover di studio.
    poster_at = poster_time(duration, clip.get("cover_at"))

    def make_poster() -> bool:
        poster_ass = build_ass(
            words, duration, preset, width, height,
            hook=hook, watermark=watermark, captions=False, overlays=overlays,
            style=clip.get("style") if isinstance(clip.get("style"), dict) else None,
        )
        (work_dir / "poster.ass").write_text(poster_ass, encoding="utf-8")
        pgraph = _filter_graph(layout, width, height, fps, crop_x, crop_y,
                               "poster.ass", crop_expr, out_label=out_label)
        if logo_path:
            pgraph += _logo_overlay(width, height, logo_path, render_cfg)
        pcmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{start:.3f}", "-i", str(source)]
        if logo_path:
            pcmd += ["-i", str(logo_path)]
        pcmd += [
            "-filter_complex", pgraph, "-map", "[v]",
            "-ss", f"{poster_at:.3f}", "-frames:v", "1", "-q:v", "3",
            str(thumb_path),
        ]
        try:
            run(pcmd, cwd=work_dir)
        except Exception:
            return False
        return thumb_path.exists() and thumb_path.stat().st_size > 1_000

    if thumb_only:
        make_poster()
        rel_thumb = thumb_path.relative_to(DATA_DIR).as_posix() if thumb_path.exists() else None
        return {"thumb": rel_thumb}

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source)]
    logo_idx = None
    if logo_path:
        logo_idx = 1
        cmd += ["-i", str(logo_path)]

    music_path = _resolve_music(clip)
    music_cfg = clip.get("audio") if isinstance(clip.get("audio"), dict) else {}
    music_idx = (logo_idx + 1) if logo_idx else 1
    if music_path:
        cmd += ["-stream_loop", "-1", "-i", str(music_path)]

    has_audio = bool(job["source"].get("has_audio", True))
    want_audio = has_audio or bool(music_path)
    if music_path:
        try:
            vol = float(music_cfg.get("volume", 35))
        except (TypeError, ValueError):
            vol = 35.0
        vol = min(2.0, max(0.0, vol / 100.0))
        replace = bool(music_cfg.get("replace"))
        music_in = f"[{music_idx}:a]" if music_idx else "[1:a]"
        if has_audio and not replace:
            graph += (
                f";{music_in}volume={vol:.4f},atrim=0:{duration:.3f},"
                f"asetpts=PTS-STARTPTS[mt];"
                f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[voice];"
                f"[voice][mt]amix=inputs=2:duration=first:dropout_transition=0:"
                f"normalize=0[a]"
            )
        else:
            graph += (
                f";{music_in}volume={vol:.4f},atrim=0:{duration:.3f},"
                f"asetpts=PTS-STARTPTS[a]"
            )
    elif has_audio:
        graph += (
            f";[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
        )

    cmd += ["-filter_complex", graph, "-map", "[v]"]
    if want_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    cmd += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(render_cfg.get("crf", 20)),
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
        "-movflags", "+faststart", "-progress", "pipe:1", "-nostats",
        str(out_path),
    ]

    proc = subprocess.Popen(
        cmd, cwd=str(work_dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line or "=" not in line or not on_progress:
            continue
        key, value = line.split("=", 1)
        if key in {"out_time_ms", "out_time_us"}:
            try:
                secs = float(value) / 1_000_000
                on_progress(min(99.0, secs / duration * 100.0))
            except ValueError:
                pass
    proc.wait()
    if proc.returncode != 0:
        err = (proc.stderr.read() if proc.stderr else "")[-1500:]
        raise MediaError(f"ffmpeg gagal render {clip['id']}:\n{err}")
    if not out_path.exists() or out_path.stat().st_size < 10_000:
        raise MediaError("Hasil render kosong / gagal.")

    if not make_poster():
        try:
            make_thumbnail(out_path, thumb_path, at=min(0.8, duration / 2))
        except Exception:
            thumb_path = None

    rel = out_path.relative_to(DATA_DIR).as_posix()
    rel_thumb = thumb_path.relative_to(DATA_DIR).as_posix() if thumb_path else None
    if on_progress:
        on_progress(100.0)
    return {"file": rel, "thumb": rel_thumb, "duration": round(duration, 2)}
