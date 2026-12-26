"""Orkestrasi pipeline: unduh audio -> transkrip -> analisis -> render (video per-section)."""
from __future__ import annotations

import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .analyze import _pick_hook, _title_from, analyze
from .config import (
    CAPTION_PRESETS,
    DATA_DIR,
    load_settings,
    merge_caption_style,
    sanitize_audio_cfg,
    sanitize_overlays,
    sanitize_render_cfg,
)
from .errors import friendly_error, log_exception
from .framing import speaker_crop_points
from .media import (
    Cancelled,
    MediaError,
    download_audio,
    download_section,
    ensure_ffmpeg,
    extract_audio,
    ffprobe_info,
    make_thumbnail,
    rms_per_second,
)
from .render import render_clip
from .seo import apply_seo_titles
from .split import plan_split
from .store import JobStore
from .textfix import (
    clean_text,
    clean_words,
    is_junk_text,
    is_repetitive,
    span_plausible,
)
from .transcribe import transcribe, warmup


def _clean_transcript(transcript: dict) -> dict:
    """Bersihkan transkrip yang sudah tersimpan (proyek lama)."""
    segments: list[dict] = []
    for seg in transcript.get("segments", []):
        words = seg.get("words") or []
        if words:
            fixed = clean_words(words)
            text = " ".join(w["word"] for w in fixed).strip()
            if (not fixed or not span_plausible(fixed)
                    or is_junk_text(text, min_words=4) or is_repetitive(text)):
                continue
            segments.append({
                **seg,
                "start": fixed[0]["start"],
                "end": fixed[-1]["end"],
                "text": text,
                "words": fixed,
            })
        else:
            raw = seg.get("text", "")
            if is_junk_text(raw) or is_repetitive(raw):
                continue
            text = clean_text(raw)
            if text:
                segments.append({**seg, "text": text})
    return {
        **transcript,
        "segments": segments,
        "text": " ".join(s["text"] for s in segments).strip(),
    }


class Pipeline:
    def __init__(self, store: JobStore) -> None:
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="clipforge")
        self.preview_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clipforge-preview")
        self._job_locks: dict[str, threading.Lock] = {}
        self._preview_locks: dict[str, threading.Lock] = {}
        self._cancel: set[str] = set()
        self._guard = threading.Lock()

    def _lock_for(self, job_id: str) -> threading.Lock:
        with self._guard:
            if job_id not in self._job_locks:
                self._job_locks[job_id] = threading.Lock()
            return self._job_locks[job_id]

    def _preview_lock_for(self, job_id: str) -> threading.Lock:
        with self._guard:
            if job_id not in self._preview_locks:
                self._preview_locks[job_id] = threading.Lock()
            return self._preview_locks[job_id]

    # ------------------------------------------------------------------ util
    def _progress(self, job_id: str, pct: float, message: str, **extra) -> None:
        self.store.update(job_id, progress=round(max(0.0, min(100.0, pct)), 1),
                          message=message, **extra)

    def _stage(self, job_id: str, stage: str) -> None:
        self.store.update(job_id, status=stage)

    def cancel(self, job_id: str) -> None:
        with self._guard:
            self._cancel.add(job_id)
        self.store.update(job_id, message="Membatalkan proses...")

    def _cancelled(self, job_id: str) -> bool:
        with self._guard:
            return job_id in self._cancel

    def _check(self, job_id: str) -> None:
        if self._cancelled(job_id):
            raise Cancelled("Dibatalkan")

    def _clear_cancel(self, job_id: str) -> None:
        with self._guard:
            self._cancel.discard(job_id)

    def _watch_model(self, job_id: str, model_name: str, stop: threading.Event) -> None:
        """Update pesan selama model Whisper diunduh pertama kali."""
        try:
            from huggingface_hub.constants import HF_HUB_CACHE

            repo = Path(HF_HUB_CACHE) / f"models--Systran--faster-whisper-{model_name}"
            while not stop.wait(3.0):
                size = 0
                if repo.exists():
                    size = sum(f.stat().st_size for f in repo.rglob("*") if f.is_file())
                self._progress(job_id, 36,
                               f"Mengunduh model Whisper '{model_name}' "
                               f"({size / 1e6:.0f} MB, sekali saja)...")
        except Exception:
            return

    def _analyze_with_fallback(self, transcript: dict, duration: float, count: int,
                               min_sec: float, max_sec: float, energy, llm) -> tuple[list, str]:
        clips, mode = analyze(transcript, duration, count, min_sec, max_sec,
                              energy=energy, llm=llm)
        if clips:
            return clips, mode
        # Video pendek / ucapan sedikit: longgarkan durasi minimum.
        relaxed_min = max(6.0, min(min_sec, duration * 0.6))
        relaxed_max = max(relaxed_min + 5.0, min(max_sec, max(10.0, duration)))
        if relaxed_min < min_sec - 0.5 or relaxed_max > max_sec + 0.5:
            clips2, mode2 = analyze(transcript, duration, count, relaxed_min,
                                    relaxed_max, energy=energy, llm=llm)
            if clips2:
                return clips2, mode2
        return clips, mode

    # ------------------------------------------------------------- submit API
    def submit(self, job_id: str, local_file: Path | None = None) -> None:
        self.pool.submit(self._run_ingest, job_id, local_file)

    def submit_render(self, job_id: str, clip_ids: list[str], render_cfg: dict) -> None:
        self.pool.submit(self._run_render, job_id, clip_ids, render_cfg)

    def submit_reanalyze(self, job_id: str, opts: dict) -> None:
        self.pool.submit(self._run_reanalyze, job_id, opts)

    def submit_retranscribe(self, job_id: str) -> None:
        """Transkrip ulang audio yang sudah tersimpan dengan decoder lebih akurat."""
        self.pool.submit(self._run_retranscribe, job_id)

    def submit_split(self, job_id: str, opts: dict) -> None:
        """Potong otomatis: bagi video jadi beberapa klip (durasi/jumlah)."""
        self.pool.submit(self._run_split, job_id, opts)

    def submit_previews(self, job_id: str) -> None:
        """Buat thumbnail per klip di background (tidak menahan status ready)."""
        self.preview_pool.submit(self._run_previews, job_id)

    def _auto_render(self, job_id: str, clips: list[dict]) -> bool:
        """Render semua klip baru otomatis (default menyala di pengaturan)."""
        if not clips:
            return False
        try:
            rcfg = load_settings().get("render") or {}
        except Exception:
            return False
        if rcfg.get("auto_render") is False:
            return False
        ids = [c["id"] for c in clips if not c.get("file")]
        if not ids:
            return False
        cfg = sanitize_render_cfg({k: v for k, v in rcfg.items() if k != "auto_render"})
        cfg["_auto"] = True
        self.submit_render(job_id, ids, cfg)
        return True

    # --------------------------------------------------------------- pipeline
    def _run_ingest(self, job_id: str, local_file: Path | None) -> None:
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            return
        try:
            ensure_ffmpeg()
            job = self.store.get(job_id)
            if not job:
                return
            settings = load_settings()
            job_dir = DATA_DIR / "jobs" / job_id
            source_dir = job_dir / "source"
            source_dir.mkdir(parents=True, exist_ok=True)

            if local_file is not None:
                self._stage(job_id, "downloading")
                self._progress(job_id, 8, "Menyiapkan file...")
                target = source_dir / f"source{local_file.suffix.lower() or '.mp4'}"
                if local_file.resolve() != target.resolve():
                    shutil.copy2(local_file, target)
                title = local_file.stem
                url = ""
                probe = ffprobe_info(target)
                if not probe["has_video"]:
                    raise MediaError("File tidak punya stream video.")
                if probe["duration"] < 5:
                    raise MediaError("Durasi video terlalu pendek (minimal 5 detik).")
                video_file = target.name
                cover = job_dir / "cover.jpg"
                try:
                    make_thumbnail(target, cover, at=min(2.0, probe["duration"] * 0.1))
                except Exception:
                    cover = None
                self._progress(job_id, 32, "Mengekstrak audio...")
                audio_src = target
            else:
                self._stage(job_id, "downloading")

                def on_dl(pct: float, msg: str) -> None:
                    self._progress(job_id, max(1.0, 3.0 + pct * 0.27), msg)

                info = download_audio(
                    job["source"].get("url", ""), source_dir, on_dl,
                    lambda: self._cancelled(job_id),
                )
                target = info["path"]
                title = info.get("title") or "Video"
                url = info.get("webpage_url") or job["source"].get("url", "")
                self.store.update(job_id, title=title[:160])
                probe = ffprobe_info(target)
                probe["width"] = 0
                probe["height"] = 0
                if probe["duration"] < 5:
                    probe["duration"] = float(info.get("duration") or 0.0)
                if probe["duration"] < 5:
                    raise MediaError("Durasi video terlalu pendek (minimal 5 detik).")
                video_file = None
                cover = info.get("thumbnail")
                self._progress(job_id, 30, "Mengekstrak audio...")
                audio_src = target

            cover_rel = None
            if cover is not None:
                cover_rel = cover.relative_to(DATA_DIR).as_posix()

            self.store.update(job_id, source={
                "type": "upload" if local_file else "url",
                "url": url,
                "filename": video_file,
                "partial": bool(local_file is None),
                "title": title,
                "duration": round(probe["duration"], 2),
                "width": probe["width"],
                "height": probe["height"],
                "fps": round(probe["fps"], 2),
                "has_audio": probe["has_audio"],
                "cover": cover_rel,
            })
            self._check(job_id)

            prefs = job.get("prefs") or {}
            if str(prefs.get("mode") or "").lower() == "split":
                # Pengguna minta "potong semua jadi bagian": lewati transkripsi,
                # langsung bagi video jadi bagian-bagian sama panjang.
                self._progress(job_id, 60, "Membagi video jadi bagian...")
                smode = str(prefs.get("split_mode") or "duration").lower()
                if smode not in {"duration", "count"}:
                    smode = "duration"
                try:
                    svalue = float(prefs.get("split_value"))
                except (TypeError, ValueError):
                    svalue = 15.0 if smode == "duration" else 4.0
                clips = self._split_clips(probe["duration"], [], smode, svalue,
                                          0.0, probe["duration"])
                apply_seo_titles(clips)
                self.store.update(
                    job_id, clips=clips, sections={}, analysis_mode="split",
                    status="ready", progress=100, error=None,
                    message=f"{len(clips)} bagian siap. Render otomatis...")
                self.submit_previews(job_id)
                self._auto_render(job_id, clips)
                return
            self._check(job_id)

            if not probe["has_audio"]:
                raise MediaError("Video tidak memiliki audio, tidak bisa ditranskrip.")

            audio = job_dir / "audio.wav"
            extract_audio(audio_src, audio)
            if video_file is None:
                # tidak butuh file audio asli lagi; hemat disk
                try:
                    target.unlink(missing_ok=True)
                except Exception:
                    pass
            self._check(job_id)

            wcfg = settings["whisper"]
            model_name = wcfg.get("model", "small")
            device = wcfg.get("device", "cpu")
            compute_type = wcfg.get("compute_type", "int8")
            self._progress(job_id, 36, f"Menyiapkan model Whisper '{model_name}'...")
            stop_watch = threading.Event()
            threading.Thread(target=self._watch_model,
                             args=(job_id, model_name, stop_watch),
                             daemon=True).start()
            try:
                warmup(model_name, device, compute_type)
            finally:
                stop_watch.set()
            self._check(job_id)

            lang = wcfg.get("language") or "auto"
            last = {"pct": 0.0}

            def on_tr(pct: float) -> None:
                mapped = 36 + pct * 0.40
                if mapped - last["pct"] >= 1.5:
                    last["pct"] = mapped
                    self._progress(job_id, mapped,
                                   f"Mentranskrip audio... {pct:.0f}%")

            self._stage(job_id, "transcribing")
            transcript = transcribe(
                audio, probe["duration"],
                model_name=model_name,
                device=device,
                compute_type=compute_type,
                language=None if lang in {"auto", ""} else lang,
                progress_cb=on_tr,
                is_cancelled=lambda: self._cancelled(job_id),
            )
            if not transcript["segments"]:
                # Tidak ada ucapan (mis. video musik). Bukan error: video tetap
                # bisa dipotong & dirender lewat Potong otomatis.
                self.store.update(
                    job_id, status="ready", progress=100, clips=[], sections={},
                    analysis_mode=None, error=None,
                    message="Tidak ada ucapan yang terdeteksi. Pakai Potong otomatis untuk membagi video.")
                return
            self._check(job_id)

            self._progress(job_id, 78, "Menganalisis momen viral...")
            self._stage(job_id, "analyzing")

            energy = rms_per_second(audio)
            acfg = settings["analysis"]
            target_count = int(acfg.get("clip_count", 6))
            if prefs.get("clip_count"):
                try:
                    target_count = int(prefs["clip_count"])
                except (TypeError, ValueError):
                    pass
            clips, mode = self._analyze_with_fallback(
                transcript,
                probe["duration"],
                target_count,
                float(acfg.get("min_sec", 18)),
                float(acfg.get("max_sec", 50)),
                energy,
                settings.get("llm"),
            )
            if not clips:
                raise MediaError("Tidak ada kandidat klip yang lolos skor. Coba durasi lain.")
            apply_seo_titles(clips, transcript)
            self._check(job_id)

            if video_file is not None:
                preview_dir = job_dir / "previews"
                preview_dir.mkdir(parents=True, exist_ok=True)
                src_dur = probe["duration"]
                for clip in clips:
                    clip.setdefault("preview", None)
                    try:
                        pv = preview_dir / f"{clip['id']}.jpg"
                        make_thumbnail(target, pv,
                                       at=min(clip["start"] + 1.2, src_dur - 0.3))
                        clip["preview"] = pv.relative_to(DATA_DIR).as_posix()
                    except Exception:
                        pass
            else:
                for clip in clips:
                    clip["preview"] = None

            self._progress(job_id, 96, "Menyiapkan preview...")
            self.store.update(
                job_id, clips=clips, analysis_mode=mode, sections={},
                status="ready", progress=100,
                message=f"{len(clips)} kandidat klip siap. Render otomatis...",
                transcript={
                    "language": transcript["language"],
                    "language_probability": transcript["language_probability"],
                    "segments": transcript["segments"],
                    "text": transcript["text"],
                },
            )
            self._auto_render(job_id, clips)
        except Cancelled:
            self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                              error=None)
        except Exception as exc:
            if self._cancelled(job_id):
                self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                                  error=None)
            else:
                log_exception(f"ingest {job_id}", exc)
                self.store.update(job_id, status="error", error=friendly_error(exc),
                                  message="Gagal memproses video.")
        finally:
            lock.release()
            self._clear_cancel(job_id)

    def _run_reanalyze(self, job_id: str, opts: dict) -> None:
        try:
            job = self.store.get(job_id)
            if not job or not job.get("transcript"):
                return
            settings = load_settings()
            job_dir = DATA_DIR / "jobs" / job_id
            audio = job_dir / "audio.wav"
            energy = rms_per_second(audio) if audio.exists() else []
            transcript = _clean_transcript(job["transcript"])
            if transcript["segments"] != job["transcript"].get("segments"):
                self.store.update(job_id, transcript=transcript)
            count = int(opts.get("count") or settings["analysis"].get("clip_count", 6))
            min_sec = float(opts.get("min_sec") or settings["analysis"].get("min_sec", 18))
            max_sec = float(opts.get("max_sec") or settings["analysis"].get("max_sec", 50))
            llm = settings.get("llm") or {}
            if opts.get("use_llm") is False:
                llm = dict(llm, enabled=False)
            self._stage(job_id, "analyzing")
            self._progress(job_id, 15, "Menganalisis ulang...")
            clips, mode = self._analyze_with_fallback(
                transcript, job["source"]["duration"],
                count, min_sec, max_sec, energy, llm)
            apply_seo_titles(clips, transcript)
            pdir = job_dir / "previews"
            pdir.mkdir(parents=True, exist_ok=True)
            src = job_dir / "source" / str(job["source"].get("filename") or "")
            for clip in clips:
                clip["preview"] = None
                if not src.exists():
                    continue
                try:
                    pv = pdir / f"{clip['id']}.jpg"
                    make_thumbnail(src, pv, at=min(clip["start"] + 1.2,
                                                   job["source"]["duration"] - 0.3))
                    clip["preview"] = pv.relative_to(DATA_DIR).as_posix()
                except Exception:
                    pass
            self.store.update(job_id, clips=clips, analysis_mode=mode, status="ready",
                              progress=100, sections={},
                              message=f"{len(clips)} kandidat klip (analisis ulang).")
            (job_dir / "clips.zip").unlink(missing_ok=True)
            if any(not c.get("preview") for c in clips):
                self.submit_previews(job_id)
            self._auto_render(job_id, clips)
        except Exception as exc:
            log_exception(f"reanalyze {job_id}", exc)
            self.store.update(job_id, status="error", error=friendly_error(exc),
                              message="Analisis ulang gagal.")

    def _run_retranscribe(self, job_id: str) -> None:
        """Transkrip ulang audio.wav tanpa mengunduh ulang video."""
        lock = self._lock_for(job_id)
        with lock:
            job = self.store.get(job_id)
            if not job:
                return
            try:
                job_dir = DATA_DIR / "jobs" / job_id
                audio = job_dir / "audio.wav"
                if not audio.exists():
                    raise MediaError(
                        "Audio sumber tidak tersedia. Proses ulang video dari URL.")
                settings = load_settings()
                wcfg = settings["whisper"]
                model_name = wcfg.get("model", "small")
                device = wcfg.get("device", "cpu")
                compute_type = wcfg.get("compute_type", "int8")
                lang = wcfg.get("language") or "auto"
                # Kalau pengaturan auto, pakai bahasa yang sudah terdeteksi di
                # transkrip lama: lebih akurat & hemat waktu.
                if lang in {"auto", ""}:
                    lang = (job.get("transcript") or {}).get("language") or ""
                duration = float(job["source"].get("duration") or 0.0)

                self._check(job_id)
                self.store.update(job_id, status="transcribing", progress=2,
                                  error=None, message="Transkrip ulang: menyiapkan model...")
                warmup(model_name, device, compute_type)
                self._check(job_id)

                last = {"pct": -10.0}

                def on_tr(pct: float) -> None:
                    mapped = 4.0 + pct * 0.72
                    if mapped - last["pct"] >= 1.5:
                        last["pct"] = mapped
                        self._progress(job_id, mapped,
                                       f"Transkrip ulang... {pct:.0f}%")

                transcript = transcribe(
                    audio, duration,
                    model_name=model_name,
                    device=device,
                    compute_type=compute_type,
                    language=None if lang in {"auto", ""} else lang,
                    progress_cb=on_tr,
                    is_cancelled=lambda: self._cancelled(job_id),
                )
                if not transcript["segments"]:
                    raise MediaError("Tidak ada ucapan yang terdeteksi.")
                self._check(job_id)

                self._progress(job_id, 78, "Menyusun ulang klip...")
                self._stage(job_id, "analyzing")
                energy = rms_per_second(audio)
                acfg = settings["analysis"]
                clips, mode = self._analyze_with_fallback(
                    transcript, duration,
                    int(acfg.get("clip_count", 6)),
                    float(acfg.get("min_sec", 18)),
                    float(acfg.get("max_sec", 50)),
                    energy, settings.get("llm"))
                if not clips:
                    raise MediaError("Tidak ada kandidat klip yang lolos skor.")
                apply_seo_titles(clips, transcript)
                self._check(job_id)

                for clip in clips:
                    clip.setdefault("preview", None)
                # Hasil render lama memakai caption lama: buang supaya tidak bingung.
                for sub in ("clips", "work", "previews"):
                    shutil.rmtree(job_dir / sub, ignore_errors=True)
                (job_dir / "clips.zip").unlink(missing_ok=True)
                # Section video lama tidak cocok lagi dengan rentang klip baru.
                for stale in (job_dir / "source").glob("section_*"):
                    try:
                        stale.unlink()
                    except OSError:
                        pass

                self.store.update(
                    job_id,
                    transcript={
                        "language": transcript["language"],
                        "language_probability": transcript["language_probability"],
                        "segments": transcript["segments"],
                        "text": transcript["text"],
                    },
                    clips=clips, analysis_mode=mode, sections={},
                    status="ready", progress=100,
                    message=f"{len(clips)} klip baru dari transkrip ulang. Render otomatis...",
                )
                self.submit_previews(job_id)
                self._auto_render(job_id, clips)
            except Cancelled:
                self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                                  error=None)
            except Exception as exc:
                if self._cancelled(job_id):
                    self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                                      error=None)
                else:
                    log_exception(f"retranscribe {job_id}", exc)
                    self.store.update(job_id, status="error", error=friendly_error(exc),
                                      message="Gagal transkrip ulang.")
            finally:
                self._clear_cancel(job_id)

    def _split_clips(self, duration: float, segments: list, mode: str,
                     value: float, start: float, end: float) -> list[dict]:
        """Bagi [start, end] jadi klip-klip bagian (dipakai Potong otomatis)."""
        parts = plan_split(duration, mode, value, start, end)
        if not parts:
            raise MediaError(
                "Tidak bisa memotong dengan pengaturan itu. Coba durasi/jumlah lain.")
        clips: list[dict] = []
        for i, (s, e) in enumerate(parts):
            segs = [x for x in segments if x["end"] > s and x["start"] < e]
            text = clean_text(" ".join(str(x.get("text") or "") for x in segs))
            title = (_title_from(text) if text else "") or f"Bagian {i + 1}"
            clips.append({
                "id": f"clip_{i + 1}",
                "start": round(s, 3),
                "end": round(e, 3),
                "title": title,
                "hook": _pick_hook(segs) if segs else "",
                "score": None,
                "reason": "potong otomatis",
                "source": "split",
                "status": "candidate",
                "file": None,
                "thumb": None,
                "preview": None,
                "error": None,
                "overlays": [],
                "audio": {"file": "", "volume": 35, "replace": False},
            })
        return clips

    def _run_split(self, job_id: str, opts: dict) -> None:
        """Buat ulang daftar klip dari potong-otomatis (bagi video)."""
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            self.store.update(job_id, message="Proses lain sedang berjalan. Tunggu sebentar.")
            return
        try:
            job = self.store.get(job_id)
            if not job:
                return
            src = job.get("source") or {}
            duration = float(src.get("duration") or 0.0)
            if duration <= 0:
                raise MediaError("Durasi video tidak diketahui.")

            mode = str(opts.get("mode") or "duration").lower()
            if mode not in {"duration", "count"}:
                mode = "duration"
            try:
                value = float(opts.get("value"))
            except (TypeError, ValueError):
                value = 15.0 if mode == "duration" else 4.0

            start = 0.0
            end = duration
            if str(opts.get("ref") or "video").lower() == "clip" and opts.get("clip_id"):
                base = next((c for c in job.get("clips", [])
                             if c.get("id") == opts["clip_id"]), None)
                if base:
                    start = max(0.0, float(base.get("start") or 0.0))
                    end = min(duration, float(base.get("end") or duration))

            segments = (job.get("transcript") or {}).get("segments", [])
            clips = self._split_clips(duration, segments, mode, value, start, end)
            apply_seo_titles(clips)

            job_dir = DATA_DIR / "jobs" / job_id
            for sub in ("clips", "work", "previews"):
                shutil.rmtree(job_dir / sub, ignore_errors=True)
            for stale in (job_dir / "source").glob("section_*"):
                try:
                    stale.unlink()
                except OSError:
                    pass
            (job_dir / "clips.zip").unlink(missing_ok=True)

            self.store.update(
                job_id, clips=clips, sections={}, status="ready", progress=100,
                analysis_mode="split", error=None,
                message=f"{len(clips)} bagian siap. Render otomatis...")
            self.submit_previews(job_id)
            self._auto_render(job_id, clips)
        except MediaError as exc:
            self.store.update(job_id, message=str(exc))
        except Exception as exc:
            log_exception(f"split {job_id}", exc)
            self.store.update(job_id, message=f"Gagal memotong video: {friendly_error(exc)}")
        finally:
            lock.release()

    def _run_previews(self, job_id: str) -> None:
        """Ambil frame per klip tanpa mengunduh video penuh.

        URL: unduh section kecil 480p di sekitar awal klip lalu ekstrak 1 frame.
        Upload: ekstrak langsung dari file sumber.
        """
        lock = self._preview_lock_for(job_id)
        if not lock.acquire(blocking=False):
            return
        job_dir = DATA_DIR / "jobs" / job_id
        pdir = job_dir / "previews"
        tmp_dir = pdir / "_tmp"
        try:
            job = self.store.get(job_id)
            if not job:
                return
            clips = job.get("clips") or []
            missing = [c for c in clips if not c.get("preview")]
            if not missing:
                return

            src = job.get("source") or {}
            pdir.mkdir(parents=True, exist_ok=True)
            tmp_dir.mkdir(parents=True, exist_ok=True)

            src_file = None
            if src.get("filename"):
                candidate = job_dir / "source" / str(src["filename"])
                if candidate.exists():
                    src_file = candidate
            url = str(src.get("url") or "")
            duration = float(src.get("duration") or 0.0)

            def make_one(clip):
                if self._cancelled(job_id):
                    return
                try:
                    at_abs = float(clip.get("start") or 0.0) + 1.2
                    if duration > 2:
                        at_abs = min(at_abs, duration - 0.3)
                    pv = pdir / f"{clip['id']}.jpg"

                    if src_file is not None:
                        make_thumbnail(src_file, pv, at=at_abs)
                    elif url:
                        section, offset = download_section(
                            url, tmp_dir, f"pv_{clip['id']}",
                            at_abs, at_abs + 0.8, max_height=480,
                            is_cancelled=lambda: self._cancelled(job_id),
                        )
                        try:
                            make_thumbnail(section, pv, at=max(0.0, at_abs - offset))
                        finally:
                            for leftover in tmp_dir.glob(f"pv_{clip['id']}.*"):
                                leftover.unlink(missing_ok=True)
                    else:
                        return

                    rel = pv.relative_to(DATA_DIR).as_posix()
                    self.store.patch_clip(job_id, clip["id"], preview=rel)
                except Cancelled:
                    return
                except Exception:
                    return

            # 3 section-download paralel: 6 preview biasanya selesai < 20 detik.
            with ThreadPoolExecutor(max_workers=min(3, len(missing)),
                                    thread_name_prefix="clipforge-pv") as pv_pool:
                list(pv_pool.map(make_one, missing))
        finally:
            try:
                if tmp_dir.exists():
                    for leftover in tmp_dir.glob("*"):
                        leftover.unlink(missing_ok=True)
                    tmp_dir.rmdir()
            except Exception:
                pass
            lock.release()

    def _section_for(self, job: dict, clip: dict, max_height: int,
                     progress_cb=None) -> tuple[Path, float]:
        """Path video klip + offset waktu klip di dalam file tsb."""
        job_dir = DATA_DIR / "jobs" / job["id"]
        source_dir = job_dir / "source"
        filename = job["source"].get("filename")
        if filename:
            full = source_dir / filename
            if full.exists():
                return full, 0.0

        # Salin dict supaya penambahan section klip ini tidak menghapus
        # catatan section klip lain (job dipakai ulang sepanjang loop render).
        sections = dict(job.get("sections") or {})
        sec = sections.get(clip["id"])
        if sec:
            cached = source_dir / sec["file"]
            if cached.exists() and cached.stat().st_size > 10_000:
                return cached, float(sec.get("start", 0))

        name = f"section_{clip['id']}"
        path, base = download_section(
            job["source"]["url"], source_dir, name,
            float(clip["start"]), float(clip["end"]),
            max_height,
            progress_cb=progress_cb,
            is_cancelled=lambda: self._cancelled(job["id"]),
        )
        sections[clip["id"]] = {"file": path.name, "start": round(base, 3)}
        self.store.update(job["id"], sections=sections)
        job["sections"] = sections
        return path, base

    def _run_render(self, job_id: str, clip_ids: list[str], render_cfg: dict) -> None:
        lock = self._lock_for(job_id)
        with lock:
            job = self.store.get(job_id)
            if not job:
                return
            try:
                ensure_ffmpeg()
                targets = [c for c in job.get("clips", []) if c["id"] in clip_ids]
                if not targets:
                    return

                def hook_for(cid: str):
                    state = {"last": -10.0}

                    def on_progress(pct: float) -> None:
                        if pct - state["last"] >= 4.0 or pct >= 100:
                            state["last"] = pct
                            self.store.patch_clip(job_id, cid, progress=round(pct, 1))

                    return on_progress

                def dl_progress(cid: str, pct: float, msg: str) -> None:
                    self.store.patch_clip(job_id, cid, progress=round(pct * 0.35, 1))
                    self.store.update(job_id, message=f"Klip {cid}: {msg}")

                max_height = int(load_settings()["download"].get("max_height", 720))
                auto = bool(render_cfg.get("_auto"))
                label = "Render otomatis" if auto else "Render"
                self.store.update(job_id, status="rendering", progress=0,
                                  message=f"{label} 0/{len(targets)} klip...")
                for i, clip in enumerate(targets):
                    self._check(job_id)
                    self.store.patch_clip(job_id, clip["id"], status="rendering",
                                          error=None, file=None, thumb=None,
                                          progress=0)
                    # Unduhan bagian video kadang gagal sesaat: coba ulang sekali
                    # (percobaan kedua tanpa pelacakan pembicara supaya cepat).
                    for attempt in (1, 2):
                        try:
                            source_path, offset = self._section_for(
                                job, clip, max_height,
                                progress_cb=lambda pct, msg, cid=clip["id"]: dl_progress(cid, pct, msg),
                            )
                            self._check(job_id)
                            points: list[tuple[float, float]] = []
                            clip_smart = clip.get("smart_crop")
                            smart = (bool(render_cfg.get("smart_crop", True))
                                     if clip_smart is None else bool(clip_smart))
                            if attempt == 1 and smart and render_cfg.get("layout", "crop") == "crop":
                                self.store.update(
                                    job_id,
                                    message=f"Klip {clip['id']}: melacak pembicara...")
                                c_start = max(0.0, float(clip["start"]) - offset)
                                c_end = max(c_start + 1.0, float(clip["end"]) - offset)
                                points = speaker_crop_points(
                                    source_path, c_start, max(1.0, c_end - c_start))
                                self._check(job_id)
                            result = render_clip(
                                job, clip, render_cfg, hook_for(clip["id"]),
                                source_path=source_path, offset=offset,
                                crop_points=points or None,
                            )
                            self.store.patch_clip(job_id, clip["id"], status="done",
                                                  progress=100, error=None, **result)
                            break
                        except Cancelled:
                            raise
                        except Exception as exc:
                            if attempt == 1:
                                log_exception(f"render-retry {job_id}/{clip['id']}", exc)
                                self.store.update(
                                    job_id,
                                    message=f"Klip {clip['id']}: gagal, mencoba ulang...")
                                self.store.patch_clip(job_id, clip["id"], progress=0)
                                continue
                            log_exception(f"render {job_id}/{clip['id']}", exc)
                            self.store.patch_clip(job_id, clip["id"], status="error",
                                                  error=friendly_error(exc))
                    self.store.update(job_id, progress=round((i + 1) / len(targets) * 100, 1),
                                      message=f"{label} {i + 1}/{len(targets)} klip...")
                self.store.update(job_id, status="ready", progress=100,
                                  message="Render selesai. Klik klip untuk download.")
            except Cancelled:
                self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                                  error=None)
            except Exception as exc:
                if self._cancelled(job_id):
                    self.store.update(job_id, status="cancelled", message="Dibatalkan.",
                                      error=None)
                else:
                    log_exception(f"render-run {job_id}", exc)
                    self.store.update(job_id, status="error", error=friendly_error(exc))
            finally:
                self._clear_cancel(job_id)

    # ------------------------------------------------------------------ misc
    def update_clip(self, job_id: str, clip_id: str, patch: dict) -> dict:
        """Simpan perubahan klip (judul/hook/gaya/teks/audio/rentang).

        `invalidate=False` dipakai autosave studio: hasil render lama tetap
        dipakai sampai pengguna menekan render. Perubahan rentang waktu selalu
        membatalkan hasil render karena durasinya sudah tidak cocok.
        """
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            raise MediaError("Klip sedang dirender. Tunggu selesai lalu coba lagi.")
        try:
            job = self.store.get(job_id)
            if not job:
                raise MediaError("Job tidak ditemukan.")
            clip = next((c for c in job.get("clips", []) if c.get("id") == clip_id), None)
            if not clip:
                raise MediaError("Klip tidak ditemukan.")

            src_dur = float(job.get("source", {}).get("duration") or 0.0)
            old_start = float(clip.get("start") or 0.0)
            old_end = float(clip.get("end") or 0.0)
            start = float(patch.get("start", old_start))
            end = float(patch.get("end", old_end))
            if not (start == start and end == end):  # NaN guard
                raise MediaError("Waktu klip tidak valid.")
            start = max(0.0, start)
            if src_dur > 0:
                end = min(src_dur, end)
            if end - start < 2.0:
                raise MediaError("Durasi klip minimal 2 detik.")
            if end > old_end and src_dur > 0:
                end = min(end, src_dur)

            range_changed = abs(start - old_start) > 0.001 or abs(end - old_end) > 0.001
            invalidate = patch.get("invalidate", True) is not False
            reset = invalidate or range_changed

            fields: dict = {
                "start": round(start, 3),
                "end": round(end, 3),
            }
            if reset:
                fields.update({
                    "status": "candidate",
                    "file": None,
                    "thumb": None,
                    "progress": 0,
                    "error": None,
                })
            for key, limit in (("title", 160), ("hook", 160), ("caption", 2000)):
                if key in patch:
                    value = str(patch.get(key) or "").strip()
                    fields[key] = value[:limit]
            if "overlays" in patch:
                fields["overlays"] = sanitize_overlays(patch.get("overlays"))
            if "style" in patch:
                fields["style"] = merge_caption_style(clip.get("style"), patch.get("style"))
            if "audio" in patch:
                fields["audio"] = sanitize_audio_cfg(patch.get("audio"))
            if "smart_crop" in patch:
                fields["smart_crop"] = bool(patch.get("smart_crop"))
            if "cover_at" in patch:
                cover = patch.get("cover_at")
                if cover is None:
                    fields["cover_at"] = None
                else:
                    try:
                        cover = float(cover)
                    except (TypeError, ValueError):
                        cover = 0.0
                    if cover != cover:  # NaN guard
                        cover = 0.0
                    fields["cover_at"] = round(
                        max(0.0, min(max(0.0, end - start - 0.05), cover)), 3
                    )
            self.store.patch_clip(job_id, clip_id, **fields)

            job_dir = DATA_DIR / "jobs" / job_id
            if reset:
                for stale in (job_dir / "clips" / f"{clip_id}.mp4",
                              job_dir / "clips" / f"{clip_id}.jpg",
                              job_dir / "previews" / f"{clip_id}.jpg"):
                    try:
                        stale.unlink(missing_ok=True)
                    except OSError:
                        pass
                shutil.rmtree(job_dir / "work" / clip_id, ignore_errors=True)
                (job_dir / "clips.zip").unlink(missing_ok=True)

            if range_changed:
                for stale in (job_dir / "source").glob(f"section_{clip_id}.*"):
                    try:
                        stale.unlink()
                    except OSError:
                        pass
                sections = dict(job.get("sections") or {})
                if sections.pop(clip_id, None) is not None:
                    self.store.update(job_id, sections=sections)
                self.store.patch_clip(job_id, clip_id, preview=None)
                self.submit_previews(job_id)

            updated = self.store.get(job_id) or {}
            return next((c for c in updated.get("clips", [])
                         if c.get("id") == clip_id), {})
        finally:
            lock.release()

    def prepare_section(self, job_id: str, clip_id: str, max_height: int = 480) -> dict:
        """Siapkan potongan video klip untuk preview studio (job dari URL)."""
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            raise MediaError("Proses sedang berjalan. Tunggu selesai dulu.")
        try:
            job = self.store.get(job_id)
            if not job:
                raise MediaError("Job tidak ditemukan.")
            clip = next((c for c in job.get("clips", []) if c.get("id") == clip_id), None)
            if not clip:
                raise MediaError("Klip tidak ditemukan.")
            source_dir = DATA_DIR / "jobs" / job_id / "source"
            filename = job.get("source", {}).get("filename")
            if filename and (source_dir / str(filename)).exists():
                return {"ok": True, "cached": True}
            url = str(job.get("source", {}).get("url") or "")
            if not url:
                raise MediaError("Sumber video tidak tersedia.")
            cached = (job.get("sections") or {}).get(clip_id)
            if cached and (source_dir / str(cached.get("file"))).exists():
                return {"ok": True, "cached": True}
            ensure_ffmpeg()
            path, base = download_section(
                url, source_dir, f"section_{clip_id}",
                float(clip.get("start") or 0.0), float(clip.get("end") or 0.0),
                max_height=max_height,
                is_cancelled=lambda: self._cancelled(job_id),
            )
            sections = dict(job.get("sections") or {})
            sections[clip_id] = {"file": path.name, "start": round(base, 3)}
            self.store.update(job_id, sections=sections)
            return {"ok": True, "cached": False, "start": round(base, 3)}
        finally:
            lock.release()

    def delete_clip(self, job_id: str, clip_id: str) -> dict:
        """Hapus satu klip (beserta hasil render & cache-nya)."""
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            raise MediaError("Proses sedang berjalan. Tunggu selesai dulu.")
        try:
            job = self.store.get(job_id)
            if not job:
                raise MediaError("Job tidak ditemukan.")
            all_clips = list(job.get("clips") or [])
            clips = [c for c in all_clips if c.get("id") != clip_id]
            if len(clips) == len(all_clips):
                raise MediaError("Klip tidak ditemukan.")

            job_dir = DATA_DIR / "jobs" / job_id
            for stale in (job_dir / "clips" / f"{clip_id}.mp4",
                          job_dir / "clips" / f"{clip_id}.jpg",
                          job_dir / "previews" / f"{clip_id}.jpg"):
                try:
                    stale.unlink(missing_ok=True)
                except OSError:
                    pass
            shutil.rmtree(job_dir / "work" / clip_id, ignore_errors=True)
            for stale in (job_dir / "source").glob(f"section_{clip_id}.*"):
                try:
                    stale.unlink()
                except OSError:
                    pass
            (job_dir / "clips.zip").unlink(missing_ok=True)

            sections = dict(job.get("sections") or {})
            sections.pop(clip_id, None)
            self.store.update(job_id, clips=clips, sections=sections,
                              message=f"Klip dihapus. {len(clips)} klip tersisa.")
            return {"ok": True, "clip_count": len(clips)}
        finally:
            lock.release()

    def cleanup(self, job_id: str) -> dict:
        """Hapus file besar yang bisa dibuat ulang (audio + section video + work)."""
        job = self.store.get(job_id)
        if not job:
            raise MediaError("Job tidak ditemukan.")
        if job.get("status") in {"queued", "downloading", "transcribing",
                                 "analyzing", "rendering"}:
            raise MediaError("Proses masih berjalan. Tunggu selesai dulu.")
        lock = self._lock_for(job_id)
        if not lock.acquire(blocking=False):
            raise MediaError("Proses masih berjalan. Tunggu selesai dulu.")
        try:
            return self._cleanup_locked(job_id)
        finally:
            lock.release()

    def _cleanup_locked(self, job_id: str) -> dict:
        job_dir = DATA_DIR / "jobs" / job_id
        freed = 0
        removed: list[str] = []

        def drop(path: Path) -> None:
            nonlocal freed
            try:
                size = path.stat().st_size
                path.unlink()
                freed += size
                removed.append(path.name)
            except OSError:
                pass

        drop(job_dir / "audio.wav")
        for stale in (job_dir / "source").glob("section_*"):
            drop(stale)
        for name in ("work", "tmp"):
            folder = job_dir / name
            if folder.exists():
                freed += sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
                shutil.rmtree(folder, ignore_errors=True)
                removed.append(name + "/")
        tmp_preview = job_dir / "previews" / "_tmp"
        if tmp_preview.exists():
            freed += sum(f.stat().st_size for f in tmp_preview.rglob("*") if f.is_file())
            shutil.rmtree(tmp_preview, ignore_errors=True)
            removed.append("previews/_tmp/")

        self.store.update(job_id, sections={})
        return {"ok": True, "freed_bytes": freed, "removed": removed}

    def storage_info(self) -> dict:
        jobs: list[dict] = []
        total = 0
        for job in self.store.all():
            job_dir = DATA_DIR / "jobs" / job["id"]
            audio = 0
            clips = 0
            other = 0
            cache = 0
            if job_dir.exists():
                for f in job_dir.rglob("*"):
                    if not f.is_file():
                        continue
                    try:
                        size = f.stat().st_size
                    except OSError:
                        continue
                    rel = f.relative_to(job_dir)
                    parts = rel.parts
                    is_cache = (
                        f.name == "audio.wav"
                        or parts[0] in {"work", "tmp"}
                        or (len(parts) >= 3 and parts[0] == "previews" and parts[1] == "_tmp")
                        or (parts[0] == "source" and f.name.startswith("section_"))
                    )
                    if is_cache:
                        cache += size
                    if f.name == "audio.wav":
                        audio += size
                    elif f.parent.name == "clips" and f.suffix.lower() in {".mp4", ".jpg"}:
                        clips += size
                    else:
                        other += size
            job_total = audio + clips + other
            total += job_total
            jobs.append({
                "id": job["id"],
                "title": job.get("title"),
                "status": job.get("status"),
                "total_bytes": job_total,
                "audio_bytes": audio,
                "clips_bytes": clips,
                "cache_bytes": cache,
                "other_bytes": other,
            })
        assets = DATA_DIR / "assets"
        assets_bytes = sum(f.stat().st_size for f in assets.rglob("*")
                           if f.is_file()) if assets.exists() else 0
        total += assets_bytes
        try:
            usage = shutil.disk_usage(DATA_DIR)
            free_bytes = usage.free
        except OSError:
            free_bytes = 0
        return {
            "total_bytes": total,
            "assets_bytes": assets_bytes,
            "free_bytes": free_bytes,
            "data_dir": str(DATA_DIR),
            "jobs": jobs,
        }

    def update_settings(self, patch: dict) -> dict:
        from .config import save_settings

        return save_settings(patch)

    @staticmethod
    def presets() -> dict:
        return CAPTION_PRESETS
