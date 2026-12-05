"""Pemilihan momen viral: heuristik lokal + opsional LLM (OpenAI-compatible)."""
from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.request

from .textfix import clean_text, is_junk_text, is_repetitive

HOOK_WORDS = {
    # Indonesia
    "ternyata", "rahasia", "jangan", "kesalahan", "salah", "cara", "kenapa",
    "mengapa", "bagaimana", "gimana", "paling", "pertama", "terakhir", "gratis",
    "untung", "rugi", "tips", "trik", "modal", "hasil", "bukti", "penting",
    "wajib", "harus", "banyak", "sedikit", "cepat", "mudah", "susah", "sulit",
    "bahaya", "hati-hati", "awas", "stop", "mulai", "ubah", "sukses", "gagal",
    "juta", "ribu", "persen", "menit", "detik", "hari", "bulan", "tahun",
    "sebenarnya", "faktanya", "masalahnya", "solusinya", "kuncinya", "intinya",
    "contoh", "misalnya", "bayangkan", "percaya", "saya",
    # English
    "secret", " mistake", "how", "why", "what", "never", "always", "best",
    "worst", "free", "money", "million", "thousand", "percent", "first",
    "last", "tips", "trick", "hack", "truth", "proven", "stop", "start",
}

QUESTION_WORDS = ("?", "kenapa", "mengapa", "gimana", "bagaimana", "apa ", "apakah", "what", "why", "how")

_SENT_END = re.compile(r"[.!?…]$")


def _words(text: str) -> list[str]:
    return re.findall(r"[\w'’-]+", text.lower())


def _energy_mean(energy: list[float], start: float, end: float) -> float:
    if not energy:
        return 0.0
    a = max(0, int(start))
    b = min(len(energy), max(a + 1, int(math.ceil(end))))
    chunk = [e for e in energy[a:b] if e > 0.0005]
    if not chunk:
        return 0.0
    return sum(chunk) / len(chunk)


def _median(values: list[float]) -> float:
    vals = sorted(v for v in values if v > 0.0005)
    if not vals:
        return 0.0
    return vals[len(vals) // 2]


def _score_window(sents: list[dict], energy: list[float], energy_med: float,
                  min_sec: float, max_sec: float) -> tuple[float, str]:
    text = clean_text(" ".join(s["text"] for s in sents))
    words = _words(text)
    if len(words) < 12:
        return -99.0, "terlalu pendek"
    length = sents[-1]["end"] - sents[0]["start"]
    dur_words = len(words) / max(length, 1e-3)
    head = " ".join(_words(" ".join(s["text"] for s in sents[:2]))[:18])

    score = 50.0
    reasons: list[str] = []

    # Transkrip berulang-ulang hampir pasti halusinasi Whisper.
    if len(words) >= 12:
        uniq = len(set(words)) / len(words)
        if uniq < 0.45:
            score -= 15.0
            reasons.append("teks berulang")

    hook_hits = sum(1 for w in words if w in HOOK_WORDS)
    hook_head = sum(1 for w in head.split() if w in HOOK_WORDS)
    score += min(12.0, hook_hits * 1.2)
    score += min(10.0, hook_head * 3.0)
    if hook_hits:
        reasons.append("kata pemicu")

    low = text.lower()
    if "?" in text or any(q in low for q in QUESTION_WORDS):
        score += 6
        reasons.append("ada pertanyaan")
    if re.search(r"\d", text):
        score += 4
        reasons.append("ada angka/data")
    if text.count("!") >= 1:
        score += 3
    if any(w in low for w in ("tertawa", "haha", "wkwk", "anjir", "gilaa")):
        score += 5
        reasons.append("momen lucu")
    if 7.0 <= dur_words <= 14.0:
        score += 4
    elif dur_words < 4.0:
        score -= 5

    if energy_med > 0:
        ratio = _energy_mean(energy, sents[0]["start"], sents[-1]["end"]) / energy_med
        score += max(-4.0, min(12.0, (ratio - 1.0) * 14.0))
        if ratio > 1.25:
            reasons.append("audio ramai")

    ideal = (min_sec + max_sec) / 2
    score -= abs(length - ideal) / max(ideal, 1) * 6.0
    if 24 <= length <= 40:
        score += 2

    last = sents[-1]["text"].strip()
    if _SENT_END.search(last):
        score += 3
        reasons.append("kalimat utuh")
    else:
        score -= 4

    if not reasons:
        reasons.append("pembahasan padat")
    return round(score, 1), ", ".join(reasons[:3])


def _select_non_overlap(cands: list[dict], count: int) -> list[dict]:
    cands.sort(key=lambda c: c["score"], reverse=True)
    chosen: list[dict] = []
    for cand in cands:
        if len(chosen) >= count:
            break
        ok = True
        for c in chosen:
            overlap = min(cand["end"], c["end"]) - max(cand["start"], c["start"])
            if overlap > 0.25 * min(cand["end"] - cand["start"], c["end"] - c["start"]):
                ok = False
                break
        if ok:
            chosen.append(cand)
    chosen.sort(key=lambda c: c["start"])
    return chosen


def _title_from(text: str, limit: int = 64) -> str:
    clean = re.sub(r"\s+", " ", clean_text(text)).strip(" -–—.")
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0]
    return (cut or clean[:limit]).rstrip(" -–—.") + "…"


def _pick_hook(sents: list[dict], limit: int = 48) -> str:
    """Hook = kalimat utuh yang menarik, bukan potongan kata acak."""
    for s in sents[:4]:
        text = clean_text(s.get("text", "")).strip(" -–—")
        if len(text.split()) < 3:
            continue
        if _SENT_END.search(text) or "?" in text or "!" in text:
            hook = _title_from(text, limit)
            if hook and not is_junk_text(hook) and not is_repetitive(hook):
                return hook
    for s in sents:
        hook = _title_from(s.get("text", ""), limit)
        if hook and not is_junk_text(hook) and not is_repetitive(hook):
            return hook
    return ""


def heuristic_clips(transcript: dict, duration: float, count: int,
                    min_sec: float, max_sec: float,
                    energy: list[float] | None = None) -> list[dict]:
    sents = [s for s in transcript.get("segments", []) if s.get("text")]
    if not sents:
        return []
    energy = energy or []
    emed = _median(energy)
    cands: list[dict] = []
    n = len(sents)
    for i in range(n):
        start = sents[i]["start"]
        if start >= duration - 6:
            break
        end = start
        j = i
        while j < n and sents[j]["end"] - start <= max_sec + 0.5:
            end = sents[j]["end"]
            j += 1
            length = end - start
            if length >= min_sec:
                score, reason = _score_window(sents[i:j], energy, emed, min_sec, max_sec)
                if score > 0:
                    text = " ".join(s["text"] for s in sents[i:j]).strip()
                    cands.append({
                        "start": round(start, 2),
                        "end": round(min(end, duration), 2),
                        "title": _title_from(text),
                        "hook": _pick_hook(sents[i:j]),
                        "score": score,
                        "reason": reason,
                        "source": "heuristic",
                    })
    chosen = _select_non_overlap(cands, count)
    for idx, c in enumerate(chosen):
        c["id"] = f"clip_{idx + 1}"
        c["status"] = "candidate"
        c["file"] = None
        c["thumb"] = None
        c["error"] = None
    return chosen


def _segments_text(segments: list[dict]) -> str:
    lines = []
    for s in segments:
        lines.append(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}")
    return "\n".join(lines)


def _post_chat(base_url: str, api_key: str, model: str, prompt: str) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps({
        "model": model,
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": "Kamu editor short-form yang jago menemukan momen viral. Balas HANYA JSON valid."},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    })
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"[\[{]", text)
    if not m:
        return None
    for i in range(len(text) - 1, m.start(), -1):
        try:
            return json.loads(text[m.start():i + 1])
        except Exception:
            continue
    return None


def _snap(t: float, segments: list[dict], limit: float, prefer_end: bool = False) -> float:
    best = t
    best_d = 2.5
    for s in segments:
        for val in ((s["end"],) if prefer_end else (s["start"],)):
            d = abs(val - t)
            if d < best_d:
                best, best_d = val, d
    return min(max(best, 0.0), limit)


def llm_clips(transcript: dict, duration: float, count: int, min_sec: float,
              max_sec: float, llm: dict) -> list[dict]:
    segments = transcript.get("segments", [])
    if not segments:
        return []
    base_url = (llm.get("base_url") or "").strip()
    api_key = (llm.get("api_key") or "").strip()
    model = (llm.get("model") or "").strip()
    if not (base_url and model):
        return []

    # Bagi transkrip panjang menjadi beberapa blok.
    blocks: list[str] = []
    current: list[str] = []
    size = 0
    for s in segments:
        line = f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}"
        if size + len(line) > 12000 and current:
            blocks.append("\n".join(current))
            current = current[-3:]
            size = sum(len(x) for x in current)
        current.append(line)
        size += len(line)
    if current:
        blocks.append("\n".join(current))

    per_block = max(2, math.ceil(count / max(1, len(blocks))) + 1)
    raw_clips: list[dict] = []
    for block in blocks:
        prompt = (
            f"Transkrip video berdurasi {duration:.0f} detik (format [mulai-akhir] teks per baris).\n"
            f"Pilih maksimal {per_block} momen paling berpotensi viral untuk dijadikan Shorts/Reels/TikTok.\n"
            f"Aturan: durasi tiap klip {min_sec:.0f}-{max_sec:.0f} detik, mulai & selesai di batas kalimat, "
            "ada hook kuat di 2 detik pertama, satu ide utuh, hindari iklan/opening/outro.\n"
            'Balas JSON: {"clips":[{"start":12.3,"end":42.0,"title":"judul singkat","hook":"kalimat hook","score":87,"reason":"alasan singkat"}]}\n\n'
            f"TRANSKRIP:\n{block}"
        )
        try:
            content = _post_chat(base_url, api_key, model, prompt)
            parsed = _parse_json(content)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, ValueError) as exc:
            raise RuntimeError(f"LLM gagal: {exc}") from exc
        if isinstance(parsed, dict):
            parsed = parsed.get("clips") or parsed.get("data") or []
        if isinstance(parsed, list):
            raw_clips.extend(c for c in parsed if isinstance(c, dict))

    clips: list[dict] = []
    for c in raw_clips:
        try:
            start = float(c.get("start"))
            end = float(c.get("end"))
        except (TypeError, ValueError):
            continue
        if duration and start >= duration - 3:
            continue
        start = _snap(max(0.0, start), segments, duration)
        end = _snap(min(duration, end), segments, duration, prefer_end=True)
        if end - start < 6:
            continue
        if end - start > max_sec * 1.35:
            end = start + max_sec
        if end - start < min_sec * 0.6:
            continue
        seg_in = [s for s in segments if s["end"] > start and s["start"] < end]
        text = clean_text(" ".join(s["text"] for s in seg_in))
        try:
            score = float(c.get("score", 70))
        except (TypeError, ValueError):
            score = 70.0
        hook = clean_text(str(c.get("hook") or ""))
        if not hook or is_junk_text(hook):
            hook = _pick_hook(seg_in)
        clips.append({
            "start": round(start, 2),
            "end": round(end, 2),
            "title": clean_text(str(c.get("title") or ""))[:120] or _title_from(text),
            "hook": hook[:80],
            "score": round(max(1.0, min(100.0, score)), 1),
            "reason": (c.get("reason") or "dipilih AI").strip()[:160],
            "source": "llm",
        })

    clips.sort(key=lambda c: c["score"], reverse=True)
    seen: list[dict] = []
    for c in clips:
        if len(seen) >= count:
            break
        if all(
            min(c["end"], x["end"]) - max(c["start"], x["start"]) <= 0 for x in seen
        ):
            seen.append(c)
    seen.sort(key=lambda c: c["start"])
    for idx, c in enumerate(seen):
        c["id"] = f"clip_{idx + 1}"
        c["status"] = "candidate"
        c["file"] = None
        c["thumb"] = None
        c["error"] = None
    return seen


def analyze(transcript: dict, duration: float, count: int, min_sec: float,
            max_sec: float, energy: list[float] | None = None,
            llm: dict | None = None) -> tuple[list[dict], str]:
    """Kembalikan (clips, mode)."""
    if llm and llm.get("enabled") and llm.get("api_key") and llm.get("model"):
        try:
            clips = llm_clips(transcript, duration, count, min_sec, max_sec, llm)
            if clips:
                return clips, "llm"
        except Exception:
            # Kalau LLM gagal, tetap kasih hasil lokal.
            pass
    return heuristic_clips(transcript, duration, count, min_sec, max_sec, energy), "heuristic"
