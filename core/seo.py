"""Judul SEO otomatis untuk klip: ringkas, enak dibaca, sesuai skor viral.

Sumber judul adalah kata-kata transkrip di rentang klip (bukan `hook` yang
sudah dipotong), jadi judul selalu kalimat utuh — tidak berakhir di tengah kata.
"""
from __future__ import annotations

import re

from .textfix import clean_text

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
_QUESTION_START = (
    "kenapa", "mengapa", "gimana", "bagaimana", "apakah", "apa", "siapa",
    "kapan", "dimana", "di mana", "berapa", "how", "why", "what", "who",
)
# Kata pengisi di awal kalimat lisan: dibuang supaya judul tidak bertele-tele.
_LEAD_FILLER = {
    "jadi", "nah", "oke", "ok", "iya", "eh", "terus", "lalu", "dan", "tapi",
    "ya", "sih", "kan", "gitu", "begini", "gini", "kayak", "kaya", "soalnya",
    "sebenarnya", "makanya", "padahal", "cuma", "hanya", "oh", "wah", "terus",
}
# Partikel yang tetap huruf kecil di tengah judul (gaya Title Case Indonesia).
_KEEP_LOWER = {
    "yang", "dan", "di", "ke", "dari", "itu", "ini", "gak", "ga", "nggak",
    "sama", "buat", "untuk", "dengan", "pada", "akan", "juga", "tapi", "kalau",
    "kalo", "karena", "jadi", "sudah", "belum", "masih", "aja", "lah", "sih",
    "deh", "ya", "the", "of", "and", "to", "in", "a", "an", "on", "for",
    "with", "at", "by", "as", "or", "if", "is", "are", "but", "not",
}
# Kata yang tidak boleh jadi akhir judul.
_TRAILING_CUT = {
    "dan", "atau", "tapi", "karena", "yang", "di", "ke", "dari", "itu",
    "ini", "sama", "buat", "untuk", "dengan", "pada", "akan", "juga", "lalu",
    "kalau", "kalo", "si", "sang", "the", "of", "and", "to", "in", "a", "an",
    "on", "for", "with", "at", "by", "as", "or", "if", "is", "are", "but",
    "dalam", "adalah", "jadi", "gak", "ga", "nggak", "lebih", "paling",
}
_PUNCT_TRIM = " ,.;:-–—“”\"'…"

# Kata pemicu kecil untuk memilih kalimat terbaik di dalam klip.
_HOOK_WORDS = {
    "ternyata", "rahasia", "jangan", "salah", "kesalahan", "cara", "kenapa",
    "gimana", "paling", "pertama", "terakhir", "gratis", "tips", "trik",
    "modal", "hasil", "penting", "wajib", "harus", "bahaya", "gagal", "sukses",
    "juta", "ribu", "persen", "tahun", "bulan", "sebenarnya", "faktanya",
    "masalahnya", "kuncinya", "contoh", "bayangin", "percaya",
    "secret", "how", "why", "never", "always", "best", "worst", "free",
    "money", "first", "last",
}


def _sentences(text: str) -> list[str]:
    text = clean_text(text or "").strip()
    if not text:
        return []
    return [p.strip() for p in _SENT_SPLIT.split(text) if p.strip()]


def _score_sentence(sent: str, index: int) -> float:
    words = sent.split()
    n = len(words)
    score = 3.0 - index if index < 3 else 0.0
    if any(ch.isdigit() for ch in sent):
        score += 2.0
    if sent.lower().startswith(_QUESTION_START):
        score += 1.5
    hits = sum(1 for w in words if w.lower().strip(_PUNCT_TRIM) in _HOOK_WORDS)
    score += min(3.0, hits)
    if n < 5:
        score -= 2.5
    elif n > 22:
        score -= 2.0
    if n == 0:
        score -= 5.0
    return score


def _pick_sentence(spoken: str) -> str:
    """Ambil kalimat paling 'berisi' dari ucapan klip, bukan selalu yang pertama."""
    sents = _sentences(spoken)
    if not sents:
        return ""
    best = max(range(len(sents)), key=lambda i: (_score_sentence(sents[i], i), -i))
    return sents[best]



def _words_in_range(transcript: dict, start: float, end: float) -> list[dict]:
    """Ambil kata transkrip yang jatuh di rentang klip (toleransi 0.3 dtk)."""
    out: list[dict] = []
    lo = float(start) - 0.3
    hi = float(end) + 0.4 if end else float("inf")
    for seg in transcript.get("segments", []):
        words = seg.get("words")
        if not words:
            s_at = float(seg.get("start", 0))
            if lo <= s_at <= hi:
                out.append({"start": s_at, "end": float(seg.get("end", s_at)),
                            "word": seg.get("text", "")})
            continue
        for w in words:
            at = float(w.get("start", 0))
            if lo <= at <= hi:
                out.append(w)
    return out


def _first_sentence(text: str, min_words: int = 4) -> str:
    """Kalimat utuh pertama; gabung kalimat pendek supaya judul bermakna."""
    text = clean_text(text or "").strip()
    if not text:
        return ""
    parts = [p.strip() for p in _SENT_SPLIT.split(text) if p.strip()]
    if not parts:
        return ""
    out = parts[0]
    i = 1
    while len(out.split()) < min_words and i < len(parts):
        out = f"{out} {parts[i]}".strip()
        i += 1
    return out


def _strip_lead(text: str) -> str:
    words = text.split()
    while words and words[0].lower().strip(",.;:!?") in _LEAD_FILLER:
        words.pop(0)
    return " ".join(words)


def _limit_for(score: float) -> int:
    """Skor tinggi boleh judul lebih panjang; skor rendah dibuat padat."""
    if score >= 85:
        return 64
    if score >= 70:
        return 54
    return 44


def _clip_at_boundary(text: str, limit: int) -> str:
    """Potong di koma/kata terdekat sebelum limit, jangan di tengah klausa."""
    text = re.sub(r"\s+", " ", text).strip(_PUNCT_TRIM)
    if len(text) <= limit:
        return text
    window = text[:limit]
    comma = window.rfind(",")
    if comma >= max(18, int(limit * 0.45)):
        return window[:comma].strip(_PUNCT_TRIM)
    if " " in window:
        window = window.rsplit(" ", 1)[0]
    return window.strip(_PUNCT_TRIM)


def _drop_tail(text: str) -> str:
    words = text.split()
    while words and words[-1].lower().strip(_PUNCT_TRIM) in _TRAILING_CUT:
        words.pop()
    return " ".join(words).strip(_PUNCT_TRIM)


def _title_case(text: str) -> str:
    out: list[str] = []
    for i, raw in enumerate(text.split()):
        core = raw.strip(_PUNCT_TRIM)
        low = core.lower()
        if i == 0:
            out.append(raw[:1].upper() + raw[1:])
        elif core.isupper() and len(core) > 1:
            out.append(raw)  # akronim: IM, AS, AI
        elif low in _KEEP_LOWER:
            out.append(raw.lower())
        elif any(ch.isupper() for ch in core[1:]):
            out.append(raw)  # camelCase / merek
        else:
            out.append(raw[:1].upper() + raw[1:])
    return " ".join(out)


def _finish(base: str, score: float) -> str:
    base = _strip_lead(base)
    base = _clip_at_boundary(base, _limit_for(score))
    base = _drop_tail(base)
    if len(base.split()) < 2:
        return ""
    base = _title_case(base)
    low = base.lower()
    if not base.endswith("?") and low.startswith(_QUESTION_START):
        base = base.rstrip(".!,") + "?"
    return base


def seo_title(clip: dict, used: set[str] | None = None,
              transcript: dict | None = None) -> str:
    """Judul siap tayang: kalimat utuh dari transkrip klip, panjang sesuai skor."""
    try:
        score = float(clip.get("score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    used = used if used is not None else set()

    candidates: list[str] = []
    if transcript:
        try:
            words = _words_in_range(transcript, clip.get("start") or 0,
                                    clip.get("end") or 0)
        except (TypeError, ValueError):
            words = []
        if words:
            spoken = " ".join(str(w.get("word") or "").strip() for w in words)
            candidates.append(_pick_sentence(spoken))
    candidates.append(_first_sentence(str(clip.get("hook") or "")))
    candidates.append(_first_sentence(str(clip.get("title") or "")))
    candidates.append(_first_sentence(str(clip.get("caption") or "")))

    for cand in candidates:
        title = _finish(cand, score)
        if not title:
            continue
        if title.lower() not in used:
            return title
        for suffix in ("Bagian 2", "Bagian 3", "Bagian 4"):
            alt = _finish(f"{title}, {suffix}", _limit_for(score) + 10)
            if alt and alt.lower() not in used:
                return alt
    return ""


def apply_seo_titles(clips: list[dict], transcript: dict | None = None) -> list[dict]:
    """Timpa `title` tiap klip dengan versi SEO yang unik & rapi."""
    if not clips:
        return clips
    # Skor tertinggi dapat kesempatan pertama memakai kalimat terbaik.
    order = sorted(range(len(clips)),
                   key=lambda i: float(clips[i].get("score") or 0), reverse=True)
    used: set[str] = set()
    for i in order:
        clip = clips[i]
        title = seo_title(clip, used, transcript)
        if title:
            clip["title"] = title
            used.add(title.lower())
    return clips
