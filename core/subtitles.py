"""Generator subtitle ASS (karaoke word-by-word), hook, watermark, SRT/VTT."""
from __future__ import annotations

import re

EMPHASIS = re.compile(r"[.!?…]$")

WM_ALIGN = {
    "top-left": 7,
    "top-center": 8,
    "top-right": 9,
    "bottom-left": 1,
    "bottom-center": 2,
    "bottom-right": 3,
}

OV_ALIGN = {
    "top-left": 7,
    "top-center": 8,
    "top-right": 9,
    "middle-left": 4,
    "middle-center": 5,
    "middle-right": 6,
    "bottom-left": 1,
    "bottom-center": 2,
    "bottom-right": 3,
}


def _ass_color(rgb: str, alpha: str = "00") -> str:
    rgb = str(rgb).strip().lstrip("#").upper()
    if len(rgb) != 6:
        rgb = "FFFFFF"
    rr, gg, bb = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"&H{alpha}{bb}{gg}{rr}"


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", "\\N")
        .strip()
    )


def _cue_words(words: list[dict], max_words: int = 4, max_dur: float = 2.6,
               max_chars: int = 30) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            chars = sum(len(x["word"]) + 1 for x in cur) + len(w["word"])
            too_long = (
                len(cur) >= max_words
                or (w["end"] - cur[0]["start"]) > max_dur
                or gap > 0.7
                or chars > max_chars
            )
            if too_long:
                chunks.append(cur)
                cur = []
        cur.append(w)
        if EMPHASIS.search(w["word"]) and len(cur) >= 1:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


# Nama lama dipertahankan supaya modul lain tidak perlu berubah.
_chunk_words = _cue_words


def _wm_event(watermark: str | dict | None, duration: float, font: str,
              scale: float) -> tuple[str, str]:
    """Kembalikan (style_line, event_line) watermark, atau ("", "")."""
    if not watermark:
        return "", ""
    if isinstance(watermark, str):
        data = {"text": watermark}
    else:
        data = dict(watermark)
    text = str(data.get("text") or "").strip()
    if not text:
        return "", ""

    pos = str(data.get("pos") or "top-right").lower()
    align = WM_ALIGN.get(pos, 9)
    try:
        opacity = float(data.get("opacity", 55))
    except (TypeError, ValueError):
        opacity = 55.0
    opacity = min(100.0, max(5.0, opacity))
    alpha = f"{int(round((100.0 - opacity) / 100.0 * 255)):02X}"
    size = int(max(22, 36 * scale))
    margin = int(max(18, 46 * scale))
    margin_v = int(max(24, 76 * scale))

    style = (
        f"Style: Wm,{font},{size},{_ass_color('FFFFFF', alpha)},"
        f"{_ass_color('FFFFFF', alpha)},&H00000000,&H00000000,"
        f"0,0,0,0,100,100,0,0,1,1,0,{align},"
        f"{margin},{margin},{margin_v},1"
    )
    event = (
        f"Dialogue: 2,0:00:00.00,{{END}},Wm,,0,0,0,,{{\\fad(180,180)}}"
        f"{_escape(text)}"
    )
    return style, event


def _overlay_xy(ov: dict) -> tuple[float, float]:
    try:
        x = float(ov.get("x"))
        y = float(ov.get("y"))
    except (TypeError, ValueError):
        x = y = -1.0
    if x < 0 or y < 0 or x > 1 or y > 1:
        from .config import _POS_XY
        base = _POS_XY.get(str(ov.get("pos") or "bottom-center"), (0.5, 0.88))
        return base
    return x, y


def _overlay_tags(ov: dict, width: int, height: int, scale: float,
                  upper: bool) -> tuple[str, str]:
    """Kembalikan (nama_style, tag override) untuk satu layer teks."""
    x, y = _overlay_xy(ov)
    px = int(round(x * width))
    py = int(round(y * height))
    try:
        fsize = int(round(float(ov.get("size", 52)) * scale))
    except (TypeError, ValueError):
        fsize = int(52 * scale)
    fsize = max(14, min(400, fsize))
    try:
        opacity = int(round(float(ov.get("opacity", 100))))
    except (TypeError, ValueError):
        opacity = 100
    opacity = max(10, min(100, opacity))
    alpha = f"{int(round((100 - opacity) / 100 * 255)):02X}"
    try:
        rotate = int(round(float(ov.get("rotate", 0))))
    except (TypeError, ValueError):
        rotate = 0
    rotate = max(-180, min(180, rotate))
    try:
        pad = int(round(float(ov.get("outline", 3)) * scale))
    except (TypeError, ValueError):
        pad = int(3 * scale)
    pad = max(0, min(24, pad))
    try:
        shadow = int(round(float(ov.get("shadow", 1)) * scale))
    except (TypeError, ValueError):
        shadow = int(scale)
    shadow = max(0, min(12, shadow))

    color = _ass_color(str(ov.get("color") or "FFFFFF"))
    font = str(ov.get("font") or "Arial").replace(",", " ")
    bold = "\\b1" if ov.get("bold", True) else "\\b0"
    italic = "\\i1" if ov.get("italic") else "\\i0"
    anim = str(ov.get("anim") or "fade").lower()

    box = bool(ov.get("box"))
    style = "OvBox" if box else "Ov"
    if box:
        pad = max(6, int(14 * scale))

    tags = [f"\\an5", f"\\pos({px},{py})", f"\\fn{font}", f"\\fs{fsize}",
            f"\\bord{pad}", f"\\shad{shadow}", f"\\c{color}", f"\\1a&H{alpha}&",
            bold, italic]
    if rotate:
        tags.append(f"\\frz{rotate}")
    if box:
        try:
            box_op = int(round(float(ov.get("box_opacity", 55))))
        except (TypeError, ValueError):
            box_op = 55
        box_op = max(0, min(100, box_op))
        box_alpha = f"{int(round((100 - box_op) / 100 * 255)):02X}"
        box_color = _ass_color(str(ov.get("box_color") or "000000"))
        tags.append(f"\\3c{box_color}\\3a&H{box_alpha}&")

    if anim in {"fade", "pop", "zoom-in", "slide-up", "slide-down"}:
        tags.append("\\fad(140,160)")
    if anim == "pop":
        tags.append("\\fscx70\\fscy70\\t(0,140,\\fscx100\\fscy100)")
    elif anim == "zoom-in":
        tags.append("\\fscx40\\fscy40\\t(0,240,\\fscx100\\fscy100)")
    elif anim in {"slide-up", "slide-down"}:
        dy = int(0.05 * height) * (1 if anim == "slide-up" else -1)
        tags = [t for t in tags if not t.startswith("\\pos")]
        tags.append(f"\\move({px},{py + dy},{px},{py},0,260)")

    text = str(ov.get("text") or "").strip()
    if upper or ov.get("uppercase"):
        text = text.upper()
    return style, "{" + "".join(tags) + "}" + _escape(text)


def build_ass(words: list[dict], duration: float, preset: dict, width: int,
              height: int, hook: str | None = None,
              watermark: str | dict | None = None,
              captions: bool = True,
              overlays: list[dict] | None = None,
              style: dict | None = None) -> str:
    from .config import resolve_caption_style

    st = resolve_caption_style(preset, style)
    scale = height / 1920.0
    size = int(st["size"] * scale)
    outline = max(1, int(st["outline"] * scale))
    shadow = max(0, int(st["shadow"] * scale))
    margin_v = max(60, min(height - 90, int((1.0 - st["position_y"]) * height)))
    font = st["font"]
    primary = _ass_color(st["color"])
    highlight = _ass_color(st["highlight"])
    upper = bool(st["uppercase"])
    bold = -1 if st["bold"] else 0
    italic = -1 if st["italic"] else 0
    blur = int(st.get("blur", 0))
    same_color = st["color"].upper() == st["highlight"].upper()
    mode = st["highlight_mode"]
    box_style = bool(st["box"])
    box_pad = max(6, int(14 * scale))
    box_color = _ass_color(st["box_color"],
                           f"{int(round((100 - st['box_opacity']) / 100 * 255)):02X}")
    border = 3 if box_style else 1
    cap_outline = box_pad if box_style else outline

    wm_style, wm_event = _wm_event(watermark, duration, font, scale)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{primary},{primary},{box_color if box_style else '&H00000000'},&H99000000,{bold},{italic},0,0,100,100,0,0,{border},{cap_outline},{shadow},2,{int(70 * scale)},{int(70 * scale)},{margin_v},1
Style: Hook,{font},{int(62 * scale)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,1,{max(2, outline - 2)},{shadow},8,90,90,{int(170 * scale)},1
Style: Ov,{font},{int(52 * scale)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,1,{max(1, outline)},{shadow},5,{int(60 * scale)},{int(60 * scale)},{int(60 * scale)},1
Style: OvBox,{font},{int(52 * scale)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,3,{box_pad},0,5,{int(60 * scale)},{int(60 * scale)},{int(60 * scale)},1
"""
    if wm_style:
        header += wm_style + "\n"

    header += """
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def ts(t: float) -> str:
        t = max(0.0, min(duration, t))
        cs = int(round(t * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    events: list[str] = []

    # Watermark layer paling bawah, tampil sepanjang klip.
    if wm_event:
        events.append(wm_event.replace("{END}", ts(duration)))

    # Hook overlay di atas selama ~3.6 detik pertama.
    if hook and duration > 2.0:
        hook_text = _escape(hook.upper() if upper else hook)
        end = min(3.8, max(1.5, duration - 0.2))
        blur_tag = "\\blur4" if blur else ""
        events.append(
            f"Dialogue: 1,{ts(0.06)},{ts(end)},Hook,,0,0,0,,{{\\fad(180,220){blur_tag}}}{hook_text}"
        )

    # Layer teks manual dari editor: posisi bebas + gaya lengkap.
    for ov in overlays or []:
        if not isinstance(ov, dict):
            continue
        if not str(ov.get("text") or "").strip():
            continue
        try:
            s = max(0.0, float(ov.get("start", 0.0)))
            e = min(duration, float(ov.get("end", 0.0)))
        except (TypeError, ValueError):
            continue
        if e - s < 0.15:
            continue
        ov_style, text = _overlay_tags(ov, width, height, scale, upper)
        if not text.strip():
            continue
        events.append(
            f"Dialogue: 3,{ts(s)},{ts(e)},{ov_style},,0,0,0,,{text}"
        )

    # captions=False dipakai untuk poster/thumbnail: hanya hook + watermark,
    # supaya teks caption tidak menumpuk dengan hook di frame pertama.
    words_per = max(1, min(10, int(st["words"])))
    chunks = _cue_words(words, max_words=words_per) if captions else []
    anim = st["anim"]
    anim_tag = {"fade": "\\fad(90,90)", "pop": "\\fscx88\\fscy88\\t(0,110,\\fscx100\\fscy100)"}.get(anim, "")
    word_anim = "\\fad(90,90)" if anim == "fade" else ""
    cursor = 0.0
    for chunk in chunks:
        if not chunk:
            continue
        start = max(0.0, chunk[0]["start"] - 0.03, cursor)
        end = min(duration, chunk[-1]["end"] + 0.14)
        if end <= start:
            continue
        display = [
            _escape(w["word"].upper() if upper else w["word"]) for w in chunk
        ]
        if same_color or mode == "none":
            text = " ".join(display)
            events.append(
                f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{{{anim_tag}}}{text}"
            )
            cursor = end
            continue
        # Satu event per kata: kata aktif diberi warna sorotan.
        for k, word in enumerate(chunk):
            seg_start = max(start, chunk[k]["start"], cursor)
            if k + 1 < len(chunk):
                seg_end = min(end, chunk[k + 1]["start"])
            else:
                seg_end = end
            if seg_end <= seg_start:
                continue
            parts = []
            for idx, text in enumerate(display):
                if idx != k:
                    parts.append(text)
                    continue
                tags = f"\\c{highlight}"
                reset_tags = f"\\c{primary}"
                if mode == "scale":
                    tags += "\\fscx104\\fscy104"
                    reset_tags += "\\fscx100\\fscy100"
                elif mode == "box" and not box_style:
                    halo = max(6, int(14 * scale))
                    tags += f"\\bord{halo}\\3c{highlight}"
                    reset_tags += f"\\bord{outline}\\3c&H00000000&"
                if blur:
                    tags = f"\\blur{blur}" + tags
                parts.append(f"{{{tags}}}{text}{{{reset_tags}}}")
            line = ((f"{{{word_anim}}}" if word_anim else "") + " ".join(parts))
            events.append(
                f"Dialogue: 0,{ts(seg_start)},{ts(seg_end)},Cap,,0,0,0,,{line}"
            )
            cursor = seg_end

    return header + "\n".join(events) + "\n"


# ------------------------------------------------------------------ SRT/VTT
def _srt_ts(t: float, sep: str = ",") -> str:
    t = max(0.0, float(t))
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _cue_blocks(words: list[dict], duration: float | None) -> list[tuple[float, float, str]]:
    """Gabungkan kata jadi cue yang enak dibaca (maks ~9 kata / 4 detik)."""
    cues: list[tuple[float, float, str]] = []
    for chunk in _cue_words(words, max_words=9, max_dur=4.2, max_chars=48):
        if not chunk:
            continue
        start = max(0.0, float(chunk[0]["start"]) - 0.04)
        end = float(chunk[-1]["end"]) + 0.16
        if duration:
            end = min(float(duration), end)
        text = " ".join(str(w.get("word", "")).strip() for w in chunk).strip()
        text = re.sub(r"\s+", " ", text)
        if not text or end <= start:
            continue
        cues.append((start, end, text))
    # Jaga urutan dan hindari tumpang tindih.
    fixed: list[tuple[float, float, str]] = []
    prev_end = 0.0
    for start, end, text in sorted(cues, key=lambda c: c[0]):
        start = max(start, prev_end)
        if end <= start:
            end = start + 0.3
        fixed.append((start, end, text))
        prev_end = end
    return fixed


def build_srt(words: list[dict], duration: float | None = None) -> str:
    cues = _cue_blocks(words, duration)
    out: list[str] = []
    for i, (start, end, text) in enumerate(cues, start=1):
        out.append(str(i))
        out.append(f"{_srt_ts(start)} --> {_srt_ts(end)}")
        out.append(text)
        out.append("")
    return "\n".join(out).strip() + "\n" if out else ""


def build_vtt(words: list[dict], duration: float | None = None) -> str:
    cues = _cue_blocks(words, duration)
    out: list[str] = ["WEBVTT", ""]
    for start, end, text in cues:
        out.append(f"{_srt_ts(start, '.')} --> {_srt_ts(end, '.')}")
        out.append(text)
        out.append("")
    return "\n".join(out).strip() + "\n"
