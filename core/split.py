"""Perencanaan potong-otomatis (auto trim): bagi video jadi beberapa bagian.

Fungsi murni tanpa I/O supaya mudah diuji. Dua mode:
- "duration": setiap bagian ± (value) detik → jumlah bagian ditentukan otomatis.
- "count": video dibagi rata jadi (value) bagian → durasi tiap bagian otomatis.
"""
from __future__ import annotations

MIN_PART = 1.5      # bagian lebih pendek dari ini di bagian akhir akan digabung
MAX_PARTS = 60


def plan_split(duration: float, mode: str, value: float,
               start: float = 0.0, end: float | None = None,
               min_part: float = MIN_PART) -> list[tuple[float, float]]:
    """Kembalikan daftar (mulai, selesai) untuk tiap bagian."""
    try:
        duration = float(duration)
    except (TypeError, ValueError):
        return []
    if duration <= 0:
        return []

    try:
        a = max(0.0, float(start))
    except (TypeError, ValueError):
        a = 0.0
    try:
        b = float(end) if end is not None else duration
    except (TypeError, ValueError):
        b = duration

    b = min(duration, b)
    if b - a < min_part:
        return []
    span = b - a

    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0

    if mode == "count":
        n = int(round(value))
        if n < 1:
            return []
        n = min(n, MAX_PARTS)
        # Bagian < min_part tidak ada gunanya; kurangi jumlahnya.
        while n > 1 and span / n < min_part:
            n -= 1
        step = span / n
        parts = [(a + i * step, a + (i + 1) * step if i < n - 1 else b)
                 for i in range(n)]
    else:  # duration
        if value < min_part:
            return []
        parts = []
        t = a
        while t < b - 1e-6 and len(parts) < MAX_PARTS:
            nxt = min(b, t + value)
            if b - nxt < min_part:
                nxt = b  # serap sisa pendek ke bagian terakhir
            parts.append((t, nxt))
            if nxt >= b - 1e-6:
                break
            t = nxt

    return [(round(s, 3), round(e, 3)) for s, e in parts if e - s >= min_part or len(parts) == 1]
