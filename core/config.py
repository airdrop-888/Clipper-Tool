"""Konfigurasi global ClipForge."""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
JOBS_DIR = DATA_DIR / "jobs"
SETTINGS_FILE = DATA_DIR / "settings.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
JOBS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS: dict = {
    "whisper": {
        "model": "small",
        "device": "cpu",
        "compute_type": "int8",
        "language": "auto",
    },
    "llm": {
        "enabled": False,
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "model": "gpt-4o-mini",
    },
    "analysis": {
        "clip_count": 6,
        "min_sec": 18,
        "max_sec": 50,
    },
    "render": {
        "preset": "hormozi",
        "layout": "crop",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "crf": 20,
        "loudnorm": True,
        "hook": True,
        "smart_crop": True,
        "watermark_text": "",
        "watermark_pos": "top-right",
        "watermark_opacity": 55,
        "watermark_image": "",
        "logo_scale": 0.16,
        "logo_pos": "bottom-right",
    },
    "download": {
        "max_height": 720,
    },
}

CAPTION_PRESETS: dict[str, dict] = {
    "hormozi": {
        "label": "Hormozi",
        "font": "Arial",
        "size": 92,
        "primary": "FFFFFF",
        "highlight": "FFD400",
        "outline": 10,
        "shadow": 2,
        "uppercase": True,
        "margin_v": 300,
        "blur": 0,
    },
    "tiktok": {
        "label": "TikTok",
        "font": "Arial",
        "size": 82,
        "primary": "FFFFFF",
        "highlight": "00F2EA",
        "outline": 8,
        "shadow": 1,
        "uppercase": True,
        "margin_v": 320,
        "blur": 0,
    },
    "neon": {
        "label": "Neon",
        "font": "Arial",
        "size": 84,
        "primary": "FFFFFF",
        "highlight": "FF3DF2",
        "outline": 5,
        "shadow": 0,
        "uppercase": True,
        "margin_v": 310,
        "blur": 6,
    },
    "minimal": {
        "label": "Minimal",
        "font": "Arial",
        "size": 70,
        "primary": "FFFFFF",
        "highlight": "FFFFFF",
        "outline": 5,
        "shadow": 1,
        "uppercase": False,
        "margin_v": 260,
        "blur": 0,
    },
}

_lock = threading.Lock()


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_settings() -> dict:
    with _lock:
        if SETTINGS_FILE.exists():
            try:
                raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            except Exception:
                raw = {}
        else:
            raw = {}
        return _sanitize_settings(_deep_merge(DEFAULT_SETTINGS, raw))


def save_settings(patch: dict) -> dict:
    with _lock:
        merged = _deep_merge(load_settings_unlocked(), patch)
        merged = _sanitize_settings(merged)
        SETTINGS_FILE.write_text(json.dumps(merged, indent=2), encoding="utf-8")
        return merged


def load_settings_unlocked() -> dict:
    if SETTINGS_FILE.exists():
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
    else:
        raw = {}
    return _deep_merge(DEFAULT_SETTINGS, raw)


# --------------------------------------------------------------- validasi
WHISPER_MODELS = {
    "tiny", "tiny.en", "base", "base.en", "small", "small.en",
    "medium", "medium.en", "large-v1", "large-v2", "large-v3",
    "large-v3-turbo", "distil-large-v3",
}
COMPUTE_TYPES = {"int8", "int8_float16", "int8_float32", "float16", "float32", "bfloat16"}
DEVICES = {"cpu", "cuda"}
WM_POSITIONS = {"top-left", "top-center", "top-right",
                "bottom-left", "bottom-center", "bottom-right"}
LAYOUTS = {"crop", "blur", "fit"}
LOGO_POSITIONS = {"top-left", "top-right", "bottom-left", "bottom-right", "center"}
MAX_HEIGHTS = {360, 480, 720, 1080, 1440, 2160}


def _int_in(value, default: int, lo: int, hi: int) -> int:
    try:
        num = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, num))


def _float_in(value, default: float, lo: float, hi: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num != num:  # NaN
        return default
    return max(lo, min(hi, num))


def _one_of(value, allowed: set[str], default: str) -> str:
    text = str(value or "").strip().lower()
    return text if text in allowed else default


def _text(value, default: str = "", limit: int = 200) -> str:
    return str(value if value is not None else default).strip()[:limit]


def _bool(value, default: bool) -> bool:
    return bool(value) if isinstance(value, bool) else default


def _safe_relative(value: str) -> str:
    """Tolak path yang keluar dari folder data/."""
    text = _text(value, "", 300).replace("\\", "/")
    if not text:
        return ""
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return ""
    return "/".join(parts)


OVERLAY_POSITIONS = {
    "top-left", "top-center", "top-right",
    "middle-left", "middle-center", "middle-right",
    "bottom-left", "bottom-center", "bottom-right",
}
AUDIO_REL_PREFIX = "assets/audio/"


def _color(value, default: str = "FFFFFF") -> str:
    text = str(value or "").strip().lstrip("#").upper()
    if len(text) == 3 and all(c in "0123456789ABCDEF" for c in text):
        text = "".join(c * 2 for c in text)
    if len(text) == 6 and all(c in "0123456789ABCDEF" for c in text):
        return text
    return default


def sanitize_overlays(value) -> list[dict]:
    """Validasi teks overlay manual per klip (posisi, waktu, warna, ukuran)."""
    out: list[dict] = []
    if not isinstance(value, list):
        return out
    for raw in value[:24]:
        if not isinstance(raw, dict):
            continue
        text = _text(raw.get("text"), "", 200)
        if not text:
            continue
        try:
            start = float(raw.get("start", 0) or 0)
            end = float(raw.get("end", 0) or 0)
        except (TypeError, ValueError):
            continue
        if start != start or end != end:  # NaN guard
            continue
        start = max(0.0, min(7200.0, start))
        end = max(0.0, min(7200.0, end))
        if end <= start:
            end = start + 1.0
        out.append({
            "text": text,
            "start": round(start, 2),
            "end": round(end, 2),
            "pos": _one_of(raw.get("pos"), OVERLAY_POSITIONS, "bottom-center"),
            "size": _int_in(raw.get("size"), 52, 20, 160),
            "color": _color(raw.get("color"), "FFFFFF"),
            "bold": _bool(raw.get("bold"), True),
        })
    return out


def sanitize_audio_cfg(value) -> dict:
    """Validasi audio latar klip (musik) + volume + mode ganti suara asli."""
    default = {"file": "", "volume": 35, "replace": False}
    if not isinstance(value, dict):
        return dict(default)
    rel = _safe_relative(value.get("file") or "")
    if rel and not rel.startswith(AUDIO_REL_PREFIX):
        rel = ""
    return {
        "file": rel,
        "volume": _int_in(value.get("volume"), default["volume"], 0, 200),
        "replace": _bool(value.get("replace"), False),
    }


def sanitize_render_cfg(cfg: dict) -> dict:
    """Batasi nilai render agar payload aneh tidak merusak ffmpeg."""
    base = DEFAULT_SETTINGS["render"]
    data = dict(cfg or {})
    out = dict(base)
    out["preset"] = _one_of(data.get("preset"), set(CAPTION_PRESETS), base["preset"])
    out["layout"] = _one_of(data.get("layout"), LAYOUTS, base["layout"])
    out["width"] = _int_in(data.get("width"), base["width"], 480, 2160)
    out["height"] = _int_in(data.get("height"), base["height"], 854, 3840)
    out["fps"] = _int_in(data.get("fps"), base["fps"], 15, 60)
    out["crf"] = _int_in(data.get("crf"), base["crf"], 14, 32)
    out["hook"] = _bool(data.get("hook"), base["hook"])
    out["smart_crop"] = _bool(data.get("smart_crop"), base["smart_crop"])
    out["loudnorm"] = _bool(data.get("loudnorm"), base["loudnorm"])
    out["watermark_text"] = _text(data.get("watermark_text"), "", 120)
    out["watermark_pos"] = _one_of(data.get("watermark_pos"), WM_POSITIONS,
                                   base["watermark_pos"])
    out["watermark_opacity"] = _float_in(data.get("watermark_opacity"),
                                         base["watermark_opacity"], 5, 100)
    out["watermark_image"] = _safe_relative(data.get("watermark_image") or "")
    out["logo_scale"] = _float_in(data.get("logo_scale"), base["logo_scale"], 0.05, 0.5)
    out["logo_pos"] = _one_of(data.get("logo_pos"), LOGO_POSITIONS, base["logo_pos"])
    out["crop_x"] = _float_in(data.get("crop_x"), 0.5, 0, 1)
    out["crop_y"] = _float_in(data.get("crop_y"), 0.5, 0, 1)
    return out


def _sanitize_settings(data: dict) -> dict:
    """Normalisasi setting: model/device/preset divalidasi, angka di-clamp."""
    out = copy.deepcopy(DEFAULT_SETTINGS)

    whis = data.get("whisper") or {}
    out["whisper"] = {
        "model": _one_of(whis.get("model"), WHISPER_MODELS,
                         DEFAULT_SETTINGS["whisper"]["model"]),
        "device": _one_of(whis.get("device"), DEVICES,
                          DEFAULT_SETTINGS["whisper"]["device"]),
        "compute_type": _one_of(whis.get("compute_type"), COMPUTE_TYPES,
                                DEFAULT_SETTINGS["whisper"]["compute_type"]),
        "language": _one_of(whis.get("language"), {"auto"} | {
            "id", "en", "ms", "jv", "su", "zh", "ja", "ko", "hi", "es",
            "ar", "pt", "ru", "tr", "th", "vi", "fr", "de", "it", "nl",
            "tl", "pl", "uk", "sv", "da", "fi", "no", "cs", "ro", "hu",
            "el", "he", "fa", "ur", "bn", "ta", "te", "sw", "ca",
        }, "auto"),
    }

    llm = data.get("llm") or {}
    out["llm"] = {
        "enabled": _bool(llm.get("enabled"), False),
        "base_url": _text(llm.get("base_url"), "", 300),
        "model": _text(llm.get("model"), "", 100),
        "api_key": _text(llm.get("api_key"), "", 300),
    }
    if out["llm"]["base_url"] and not out["llm"]["base_url"].startswith(("http://", "https://")):
        out["llm"]["base_url"] = ""

    ana = data.get("analysis") or {}
    min_sec = _int_in(ana.get("min_sec"), 18, 5, 120)
    max_sec = _int_in(ana.get("max_sec"), 50, 10, 180)
    if max_sec < min_sec + 2:
        max_sec = min(180, min_sec + 2)
    out["analysis"] = {
        "clip_count": _int_in(ana.get("clip_count"), 6, 1, 20),
        "min_sec": min_sec,
        "max_sec": max_sec,
    }

    out["render"] = sanitize_render_cfg(data.get("render") or {})

    dl = data.get("download") or {}
    try:
        height = int(float(dl.get("max_height")))
    except (TypeError, ValueError):
        height = 720
    out["download"] = {
        "max_height": height if height in MAX_HEIGHTS else 720,
    }
    return out

