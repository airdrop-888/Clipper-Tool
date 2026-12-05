"""Transkripsi audio dengan faster-whisper (lokal, gratis)."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from .media import Cancelled
from .textfix import (
    clean_text,
    clean_words,
    is_junk_text,
    is_repetitive,
    span_plausible,
)

_model_cache: dict[tuple, object] = {}
_pipe_cache: dict[tuple, object] = {}
_lock = threading.RLock()


def _threads() -> int:
    return max(2, (os.cpu_count() or 4) - 1)


def _get_model(model_name: str, device: str, compute_type: str):
    key = (model_name, device, compute_type)
    with _lock:
        if key not in _model_cache:
            from faster_whisper import WhisperModel

            _model_cache[key] = WhisperModel(
                model_name,
                device=device,
                compute_type=compute_type,
                cpu_threads=_threads(),
            )
        return _model_cache[key]


def _get_batched(model_name: str, device: str, compute_type: str):
    """Pipeline batch: jauh lebih cepat di CPU karena memproses beberapa chunk sekaligus."""
    key = (model_name, device, compute_type)
    model = _get_model(model_name, device, compute_type)
    with _lock:
        if key not in _pipe_cache:
            from faster_whisper import BatchedInferencePipeline

            _pipe_cache[key] = BatchedInferencePipeline(model=model)
        return _pipe_cache[key]


def warmup(model_name: str = "small", device: str = "cpu", compute_type: str = "int8"):
    """Pastikan model sudah diunduh + dimuat (unduhan pertama bisa lama)."""
    return _get_model(model_name, device, compute_type)


def _read_wav(path: Path):
    """Baca WAV 16k mono langsung ke float32 (hindari bug PyAV)."""
    import numpy as np
    import wave

    with wave.open(str(path), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getframerate() != 16000:
            raise RuntimeError("Audio harus mono 16kHz.")
        frames = wf.readframes(wf.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def _segments_stream(audio, model_name: str, device: str, compute_type: str,
                     language: str | None):
    common = dict(
        language=language,
        beam_size=5,
        best_of=5,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 350},
        condition_on_previous_text=False,
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
    )
    try:
        pipe = _get_batched(model_name, device, compute_type)
        return pipe.transcribe(
            audio,
            batch_size=16 if device == "cuda" else 8,
            **common,
        )
    except (TypeError, AttributeError, RuntimeError):
        # Versi faster-whisper lama / batch gagal: pakai jalur biasa.
        model = _get_model(model_name, device, compute_type)
        return model.transcribe(audio, **common)


def _resegment(segments: list[dict]) -> list[dict]:
    """Pecah segmen batch (bisa 30 detik) jadi kalimat pendek berbasis word timestamp.

    Analisis klip butuh batas kalimat yang rapat supaya potongan pas.
    """
    out: list[dict] = []
    for seg in segments:
        words = seg.get("words") or []
        if not words:
            if seg.get("text"):
                out.append(seg)
            continue
        buf: list[dict] = []

        def flush() -> None:
            if not buf:
                return
            text = " ".join((w["word"] or "").strip() for w in buf).strip()
            if text:
                out.append({
                    "start": buf[0]["start"],
                    "end": buf[-1]["end"],
                    "text": text,
                    "words": list(buf),
                })
            buf.clear()

        prev_end = None
        for w in words:
            if buf and prev_end is not None and w["start"] - prev_end >= 0.7:
                flush()
            buf.append(w)
            prev_end = w["end"]
            word = (w["word"] or "").strip()
            dur = buf[-1]["end"] - buf[0]["start"]
            if word.endswith((".", "!", "?", "…")) or dur >= 14.0 or len(buf) >= 34:
                flush()
        flush()

    # Gabung potongan yang terlalu pendek ke tetangganya.
    merged: list[dict] = []
    for seg in out:
        if merged and (
            seg["end"] - seg["start"] < 0.7
            or (seg["end"] - merged[-1]["start"] <= 6.0 and len(seg["words"]) <= 2)
        ):
            prev = merged[-1]
            prev["end"] = seg["end"]
            prev["text"] = f"{prev['text']} {seg['text']}".strip()
            prev["words"].extend(seg["words"])
        else:
            merged.append(seg)
    return merged


def _sanitize(segments: list[dict]) -> list[dict]:
    """Buang halusinasi Whisper dan rapikan pengulangan sebelum dianalisis."""
    clean: list[dict] = []
    for seg in segments:
        words = seg.get("words") or []
        if words:
            # Jangan buang seluruh segmen: bagian uniknya masih berguna.
            # Cukup padatkan pengulangannya, lalu cek sisanya.
            fixed = clean_words(words)
            text = " ".join(w["word"] for w in fixed).strip()
            if (not fixed or not span_plausible(fixed)
                    or is_junk_text(text, min_words=4) or is_repetitive(text)):
                continue
            clean.append({
                "start": fixed[0]["start"],
                "end": fixed[-1]["end"],
                "text": text,
                "words": fixed,
            })
        else:
            raw = seg.get("text") or ""
            if is_junk_text(raw) or is_repetitive(raw):
                continue
            text = clean_text(raw)
            if text:
                clean.append({**seg, "text": text})
    return clean


def _fix_timing(segments: list[dict]) -> list[dict]:
    """Pastikan timestamp kata selalu naik supaya subtitle tidak tumpang tindih."""
    prev_end = 0.0
    for seg in segments:
        words = seg.get("words") or []
        fixed: list[dict] = []
        for w in words:
            start = max(float(w["start"]), prev_end)
            end = max(float(w["end"]), start + 0.05)
            fixed.append({"start": round(start, 3), "end": round(end, 3),
                          "word": w["word"]})
            prev_end = end
        if fixed:
            seg["words"] = fixed
            seg["start"] = round(fixed[0]["start"], 3)
            seg["end"] = round(fixed[-1]["end"], 3)
        else:
            seg["start"] = round(max(float(seg["start"]), prev_end), 3)
            seg["end"] = round(max(float(seg["end"]), seg["start"] + 0.1), 3)
            prev_end = seg["end"]
    return segments


def transcribe(
    audio_path: Path,
    duration: float,
    model_name: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    language: str | None = None,
    progress_cb=None,
    is_cancelled=None,
) -> dict:
    warmup(model_name, device, compute_type)
    audio = _read_wav(audio_path)
    segments_iter, info = _segments_stream(
        audio, model_name, device, compute_type, language
    )

    segments: list[dict] = []
    for seg in segments_iter:
        if is_cancelled and is_cancelled():
            raise Cancelled("Dibatalkan")
        words = [
            {
                "start": round(float(w.start or 0), 3),
                "end": round(float(w.end or 0), 3),
                "word": (w.word or "").strip(),
            }
            for w in (seg.words or [])
            if (w.word or "").strip()
        ]
        segments.append(
            {
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": (seg.text or "").strip(),
                "words": words,
            }
        )
        if progress_cb and duration:
            progress_cb(min(99.0, float(seg.end) / duration * 100.0))

    full_text = " ".join(s["text"] for s in segments).strip()
    cleaned = _fix_timing(_resegment(_sanitize(segments)))
    return {
        "language": getattr(info, "language", language or "auto"),
        "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 3),
        "segments": cleaned,
        "text": " ".join(s["text"] for s in cleaned).strip() or full_text,
    }
