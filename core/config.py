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
        "auto_render": True,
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
        "position_y": 0.84,
        "words": 4,
        "highlight_mode": "scale",
        "box": False,
        "box_color": "000000",
        "box_opacity": 55,
        "anim": "pop",
        "italic": False,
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
        "position_y": 0.82,
        "words": 4,
        "highlight_mode": "scale",
        "box": False,
        "box_color": "000000",
        "box_opacity": 60,
        "anim": "pop",
        "italic": False,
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
        "position_y": 0.83,
        "words": 4,
        "highlight_mode": "box",
        "box": False,
        "box_color": "120016",
        "box_opacity": 45,
        "anim": "pop",
        "italic": False,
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
        "position_y": 0.86,
        "words": 5,
        "highlight_mode": "none",
        "box": True,
        "box_color": "000000",
        "box_opacity": 40,
        "anim": "fade",
        "italic": False,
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

# Font harus ada di mesin pengguna; daftar ini aman untuk Windows + fallback
# libass. Nama lain akan jatuh ke Arial supaya hasil render tidak acak.
OVERLAY_FONTS = {
    "Arial", "Impact", "Georgia", "Verdana", "Tahoma", "Trebuchet MS",
    "Montserrat", "Poppins", "Anton", "Bangers", "Bebas Neue", "Inter",
    "Plus Jakarta Sans",
}
OVERLAY_ANIMS = {"none", "fade", "pop", "slide-up", "slide-down", "zoom-in"}
CAPTION_HIGHLIGHTS = {"word", "scale", "box", "none"}
CAPTION_ANIMS = {"none", "fade", "pop"}
CAPTION_STYLE_KEYS = {
    "font", "size", "color", "highlight", "highlight_mode", "uppercase",
    "bold", "italic", "outline", "shadow", "box", "box_color",
    "box_opacity", "position_y", "words", "anim",
}

_POS_XY = {
    "top-left": (0.08, 0.10),
    "top-center": (0.5, 0.10),
    "top-right": (0.92, 0.10),
    "middle-left": (0.08, 0.5),
    "middle-center": (0.5, 0.5),
    "middle-right": (0.92, 0.5),
    "bottom-left": (0.08, 0.88),
    "bottom-center": (0.5, 0.88),
    "bottom-right": (0.92, 0.88),
}


def _color(value, default: str = "FFFFFF") -> str:
    text = str(value or "").strip().lstrip("#").upper()
    if len(text) == 3 and all(c in "0123456789ABCDEF" for c in text):
        text = "".join(c * 2 for c in text)
    if len(text) == 6 and all(c in "0123456789ABCDEF" for c in text):
        return text
    return default


def _font(value, default: str = "Arial") -> str:
    text = str(value or "").strip()
    for name in OVERLAY_FONTS:
        if name.lower() == text.lower():
            return name
    return default


def _xy(value, axis: str, default: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num != num:
        return default
    return round(max(0.0, min(1.0, num)), 3)


def _pos_from_xy(x: float, y: float) -> str:
    """Kembalikan nama grid terdekat (kompatibilitas klip lama & label UI)."""
    col = "left" if x < 0.35 else ("right" if x > 0.65 else "center")
    row = "top" if y < 0.33 else ("bottom" if y > 0.66 else "middle")
    return f"{row}-{col}"


def sanitize_overlays(value) -> list[dict]:
    """Validasi layer teks manual per klip.

    Skema v2: posisi bebas (x/y 0..1), font, opasitas, rotasi, outline, kotak
    latar, dan animasi. `pos` tetap diisi hasil turunan supaya klip lama dan
    kode gaya lama tetap jalan.
    """
    out: list[dict] = []
    if not isinstance(value, list):
        return out
    for raw in value[:40]:
        if not isinstance(raw, dict):
            continue
        text = _text(raw.get("text"), "", 400)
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
        pos = _one_of(raw.get("pos"), OVERLAY_POSITIONS, "")
        base_x, base_y = _POS_XY.get(pos or "bottom-center", (0.5, 0.88))
        x = _xy(raw.get("x"), "x", base_x)
        y = _xy(raw.get("y"), "y", base_y)
        oid = raw.get("id")
        oid = oid[:40] if isinstance(oid, str) else ""
        if oid and not all(c.isalnum() or c in "_-" for c in oid):
            oid = ""
        out.append({
            **({"id": oid} if oid else {}),
            "text": text,
            "start": round(start, 2),
            "end": round(end, 2),
            "x": x,
            "y": y,
            "pos": pos or _pos_from_xy(x, y),
            "size": _int_in(raw.get("size"), 52, 16, 220),
            "color": _color(raw.get("color"), "FFFFFF"),
            "font": _font(raw.get("font"), "Arial"),
            "bold": _bool(raw.get("bold"), True),
            "italic": _bool(raw.get("italic"), False),
            "uppercase": _bool(raw.get("uppercase"), False),
            "opacity": _int_in(raw.get("opacity"), 100, 10, 100),
            "rotate": _int_in(raw.get("rotate"), 0, -180, 180),
            "outline": _int_in(raw.get("outline"), 3, 0, 16),
            "shadow": _int_in(raw.get("shadow"), 1, 0, 8),
            "box": _bool(raw.get("box"), False),
            "box_color": _color(raw.get("box_color"), "000000"),
            "box_opacity": _int_in(raw.get("box_opacity"), 55, 0, 100),
            "anim": _one_of(raw.get("anim"), OVERLAY_ANIMS, "fade"),
        })
    return out


def sanitize_caption_style(value) -> dict:
    """Validasi gaya caption per klip. Hanya key yang dikirim yang dikembalikan.

    Hasilnya sengaja parsial supaya bisa ditumpuk di atas preset yang dipilih
    saat render (clip["style"] menang atas preset).
    """
    if not isinstance(value, dict):
        return {}
    out: dict = {}
    data = dict(value)
    # Alias: "primary" dipakai preset lama, "color" dipakai editor baru.
    if "color" not in data and "primary" in data:
        data["color"] = data["primary"]
    if "color" in data:
        out["color"] = _color(data.get("color"), "FFFFFF")
    if "highlight" in data:
        out["highlight"] = _color(data.get("highlight"), "FFD400")
    if "font" in data:
        out["font"] = _font(data.get("font"), "Arial")
    if "size" in data:
        out["size"] = _int_in(data.get("size"), 92, 36, 180)
    if "outline" in data:
        out["outline"] = _int_in(data.get("outline"), 9, 0, 24)
    if "shadow" in data:
        out["shadow"] = _int_in(data.get("shadow"), 2, 0, 12)
    if "box_opacity" in data:
        out["box_opacity"] = _int_in(data.get("box_opacity"), 55, 0, 100)
    if "box_color" in data:
        out["box_color"] = _color(data.get("box_color"), "000000")
    if "words" in data:
        out["words"] = _int_in(data.get("words"), 4, 1, 10)
    for key in ("uppercase", "bold", "italic", "box"):
        if key in data:
            out[key] = _bool(data.get(key), key in {"uppercase", "bold"})
    if "position_y" in data:
        out["position_y"] = _float_in(data.get("position_y"), 0.84, 0.05, 0.95)
    if "highlight_mode" in data:
        out["highlight_mode"] = _one_of(data.get("highlight_mode"),
                                        CAPTION_HIGHLIGHTS, "scale")
    if "anim" in data:
        out["anim"] = _one_of(data.get("anim"), CAPTION_ANIMS, "pop")
    return out


def merge_caption_style(base, extra) -> dict:
    """Tumpuk override gaya baru di atas gaya tersimpan (partial PATCH aman)."""
    base = base if isinstance(base, dict) else {}
    extra = extra if isinstance(extra, dict) else {}
    return sanitize_caption_style({**base, **extra})


def resolve_caption_style(preset: dict, style: dict | None = None) -> dict:
    """Gabungkan preset + override per klip menjadi nilai siap render."""
    preset = preset or {}
    out = {
        "font": _font(preset.get("font"), "Arial"),
        "size": _int_in(preset.get("size"), 92, 36, 180),
        "color": _color(preset.get("primary"), "FFFFFF"),
        "highlight": _color(preset.get("highlight"), "FFD400"),
        "uppercase": _bool(preset.get("uppercase"), True),
        "bold": _bool(preset.get("bold"), True),
        "italic": _bool(preset.get("italic"), False),
        "outline": _int_in(preset.get("outline"), 9, 0, 24),
        "shadow": _int_in(preset.get("shadow"), 2, 0, 12),
        "blur": _int_in(preset.get("blur"), 0, 0, 20),
        "box": _bool(preset.get("box"), False),
        "box_color": _color(preset.get("box_color"), "000000"),
        "box_opacity": _int_in(preset.get("box_opacity"), 55, 0, 100),
        "position_y": _float_in(preset.get("position_y"), 0.84, 0.05, 0.95),
        "words": _int_in(preset.get("words"), 4, 1, 10),
        "highlight_mode": _one_of(preset.get("highlight_mode"),
                                  CAPTION_HIGHLIGHTS, "scale"),
        "anim": _one_of(preset.get("anim"), CAPTION_ANIMS, "pop"),
    }
    out.update(sanitize_caption_style(style))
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
    out["auto_render"] = _bool(data.get("auto_render"), base["auto_render"])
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

