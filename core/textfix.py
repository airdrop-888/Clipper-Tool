"""Bersihkan hasil Whisper dari pengulangan dan halusinasi.

Whisper (terutama mode batch) kadang mengulang satu kata/frasa puluhan kali
saat audio ramai, musik, atau tawa. Kalau dibiarkan, teks itu ikut jadi
subtitle dan terlihat tidak nyambung dengan pembicara. Modul ini dipakai
oleh transcribe, render, dan analyze supaya teks selalu bersih.
"""
from __future__ import annotations

import re

_STRIP = re.compile(r"[^\w'’-]+", re.UNICODE)
_SENT_END = re.compile(r"[.!?…]")


def norm(token: str) -> str:
    """Bentuk pembanding kata: huruf kecil tanpa tanda baca."""
    return _STRIP.sub("", (token or "").lower())


def _best_repeat(tokens: list[str], i: int, max_period: int = 6) -> tuple[int, int] | None:
    """Cari pengulangan n-gram mulai index i. Kembalikan (jumlah, panjang)."""
    n = len(tokens)
    best: tuple[int, int] | None = None
    for period in range(1, min(max_period, (n - i) // 2) + 1):
        base = tokens[i:i + period]
        if not all(base):
            continue
        reps = 1
        while (
            i + (reps + 1) * period <= n
            and tokens[i + reps * period:i + (reps + 1) * period] == base
        ):
            reps += 1
        if reps >= 3 and (best is None or reps * period > best[0] * best[1]):
            best = (reps, period)
    return best


def _keep_indexes(tokens: list[str], max_repeat: int = 2) -> list[int]:
    keep: list[int] = []
    i = 0
    n = len(tokens)
    while i < n:
        run = _best_repeat(tokens, i)
        if run:
            reps, period = run
            limit = max_repeat if period == 1 else 1
            keep.extend(range(i, i + min(reps, limit) * period))
            i += reps * period
        else:
            keep.append(i)
            i += 1
    return keep


def collapse_text_repeats(text: str, max_repeat: int = 2) -> str:
    """Buang pengulangan kata/frasa pada teks biasa."""
    parts = (text or "").split()
    if not parts:
        return ""
    tokens = [norm(p) for p in parts]
    keep = _keep_indexes(tokens, max_repeat)
    return " ".join(parts[k] for k in keep).strip()


def collapse_word_repeats(words: list[dict], max_repeat: int = 2) -> list[dict]:
    """Buang pengulangan pada daftar kata bertimestamp."""
    if not words:
        return []
    tokens = [norm(w.get("word", "")) for w in words]
    keep = _keep_indexes(tokens, max_repeat)
    return [words[k] for k in keep]


def diversity(tokens: list[str]) -> float:
    vals = [t for t in tokens if t]
    if not vals:
        return 0.0
    return len(set(vals)) / len(vals)


def is_junk_words(words: list[dict], min_words: int = 12, min_ratio: float = 0.25) -> bool:
    """Teks panjang yang isinya cuma 1-2 kata berulang = halusinasi."""
    if len(words) < min_words:
        return False
    return diversity([norm(w.get("word", "")) for w in words]) < min_ratio


def is_junk_text(text: str, min_words: int = 6, min_ratio: float = 0.35) -> bool:
    tokens = [norm(t) for t in (text or "").split()]
    tokens = [t for t in tokens if t]
    if len(tokens) < min_words:
        return False
    return diversity(tokens) < min_ratio


def span_plausible(words: list[dict], max_sec_per_word: float = 1.5,
                   min_span: float = 4.0) -> bool:
    """Cek apakah rentang waktu kata masuk akal untuk jumlah katanya.

    Whisper yang berhalusinasi sering menaruh sisa kata hasil kolaps di
    rentang puluhan detik. Kalau rentangnya jauh lebih panjang daripada
    kecepatan bicara wajar, kata-kata itu tidak bisa dipercaya.
    """
    if not words:
        return False
    try:
        span = float(words[-1]["end"]) - float(words[0]["start"])
    except (KeyError, TypeError, ValueError):
        return True
    return span <= max(min_span, len(words) * max_sec_per_word)


def is_repetitive(text: str, max_ratio: float = 0.5) -> bool:
    """Teks pendek yang isinya kata sama semua (mis. 'kamu kamu')."""
    tokens = [norm(t) for t in (text or "").split()]
    tokens = [t for t in tokens if t]
    if len(tokens) < 2:
        return False
    return diversity(tokens) <= max_ratio


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return ""
    return collapse_text_repeats(text, 2)


def clean_words(words: list[dict], max_repeat: int = 2) -> list[dict]:
    """Buang pengulangan + pastikan waktu kata selalu maju (tidak tumpang tindih)."""
    out: list[dict] = []
    prev_end = -1.0
    for w in collapse_word_repeats(words, max_repeat):
        try:
            start = float(w.get("start", 0.0))
            end = float(w.get("end", 0.0))
        except (TypeError, ValueError):
            continue
        if end <= start:
            end = start + 0.06
        # Kata dengan durasi tidak wajar (sisa halusinasi) bisa membuat
        # caption "nyangkut" belasan detik; batasi durasinya.
        if end - start > 1.5:
            end = start + 1.0
        if start < prev_end:
            start = prev_end
        if end <= start:
            end = start + 0.06
        out.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "word": str(w.get("word", "")).strip(),
        })
        prev_end = end
    return [w for w in out if w["word"]]


def shorten(text: str, limit: int = 48) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip(" -–—.,")
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return (cut or text[:limit]).rstrip(" -–—.,") + "…"


def words_from_text(text: str, duration: float, lead: float = 0.08,
                    tail: float = 0.18) -> list[dict]:
    """Bagi teks yang diedit user ke seluruh durasi klip.

    Dipakai saat caption dikoreksi manual: jumlah kata bisa berubah, jadi
    timing dibagi proporsional berdasarkan panjang kata supaya karaoke tetap
    sinkron dan tidak ada caption yang tumpang tindih.
    """
    tokens = [t for t in re.sub(r"\s+", " ", text or "").strip().split(" ") if t]
    if not tokens:
        return []
    span = max(0.6, float(duration) - lead - tail)
    weights = [max(2, len(t) + 1) for t in tokens]
    total = float(sum(weights))
    words: list[dict] = []
    cursor = float(lead)
    for token, weight in zip(tokens, weights):
        chunk = span * weight / total
        start = cursor
        end = min(float(duration), cursor + chunk)
        words.append({
            "start": round(start, 3),
            "end": round(max(start + 0.05, end - 0.03), 3),
            "word": token,
        })
        cursor += chunk
    return words


def hook_from_words(words: list[dict], limit: int = 48) -> str:
    """Ambil kalimat hook dari caption: kalimat utuh pertama, bukan potongan kata."""
    if not words:
        return ""
    text = clean_text(" ".join(str(w.get("word", "")) for w in words[:80]))
    if not text:
        return ""
    match = _SENT_END.search(text)
    if match and 8 <= match.start() <= limit:
        text = text[:match.start()]
    hook = shorten(text, limit)
    if not hook or is_junk_text(hook) or is_repetitive(hook):
        return ""
    return hook
