"""Deteksi pembicara aktif dan jalur crop untuk render 9:16.

Pendekatan:
1. Deteksi wajah (YuNet) pada frame sampel + lacak tiap wajah.
2. Deteksi pergantian shot (camera cut) dari perbedaan frame.
3. Per shot, ukur gerak mulut tiap wajah (dikurangi gerak mata) dan ukuran
   wajah. Pilih wajah yang paling aktif; kalau seri, pilih yang paling besar.
4. Hasilnya keyframe posisi horizontal (0..1) yang dipakai ffmpeg untuk
   menggeser crop. Pergantian shot = lompatan crop (natural, seperti cut).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .config import BASE_DIR

MODEL_PATH = BASE_DIR / "models" / "face_detection_yunet_2023mar.onnx"

ANALYZE_WIDTH = 640
SAMPLE_FPS = 8.0
CUT_MAD = 0.12             # ambang pergantian shot (median frame ~0.01)
MIN_TRACK_COVERAGE = 0.30  # wajah harus muncul >=30% durasi shot
SWITCH_RATIO = 1.35        # penantang harus 35% lebih aktif untuk pindah
MIN_HOLD = 2.0             # minimal 2 dtk bertahan sebelum ganti pembicara
MIN_MOTION = 0.004


@dataclass
class _Track:
    cid: int
    cx: float
    cy: float
    fw: float
    fh: float
    last_t: float
    motion: float = 0.0
    motions: list[float] = field(default_factory=list)
    xs: list[float] = field(default_factory=list)
    sizes: list[float] = field(default_factory=list)
    seen: int = 1
    prev_mouth: np.ndarray | None = None
    prev_eye: np.ndarray | None = None


def _roi(gray: np.ndarray, cx: float, cy: float, w: float, h: float) -> np.ndarray | None:
    x1 = int(max(0, cx - w / 2))
    x2 = int(min(gray.shape[1], cx + w / 2))
    y1 = int(max(0, cy - h / 2))
    y2 = int(min(gray.shape[0], cy + h / 2))
    if x2 - x1 < 8 or y2 - y1 < 6:
        return None
    return cv2.resize(gray[y1:y2, x1:x2], (48, 32), interpolation=cv2.INTER_AREA)


def _mouth_roi(gray: np.ndarray, landmarks: np.ndarray, fh: float) -> np.ndarray | None:
    lm = landmarks.reshape(-1, 2)
    rmx, rmy = lm[3]
    lmx, lmy = lm[4]
    mx = (rmx + lmx) / 2
    my = (rmy + lmy) / 2 + fh * 0.03
    mw = max(12.0, abs(lmx - rmx) * 1.9)
    mh = max(10.0, fh * 0.34)
    return _roi(gray, mx, my, mw, mh)


def _eye_roi(gray: np.ndarray, landmarks: np.ndarray, fh: float) -> np.ndarray | None:
    lm = landmarks.reshape(-1, 2)
    ex = (lm[0][0] + lm[1][0]) / 2
    ey = (lm[0][1] + lm[1][1]) / 2
    ew = max(16.0, abs(lm[1][0] - lm[0][0]) * 1.5)
    eh = max(10.0, fh * 0.24)
    return _roi(gray, ex, ey, ew, eh)


def _diff(a: np.ndarray | None, b: np.ndarray | None) -> float:
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    return float(np.mean(cv2.absdiff(a, b))) / 255.0


def _fmt(x: float) -> float:
    return round(float(x), 4)


def _choose(tracks: list[_Track], shot_samples: int) -> _Track | None:
    candidates = []
    for tr in tracks:
        coverage = len(tr.motions) / max(1, shot_samples)
        if coverage < MIN_TRACK_COVERAGE or not tr.motions:
            continue
        motions = tr.motions[-shot_samples:]
        candidates.append({
            "tr": tr,
            "coverage": coverage,
            "motion": float(np.median(motions)) if motions else 0.0,
            "x": float(np.median(tr.xs[-shot_samples:])) if tr.xs else tr.cx,
            "size": float(np.median(tr.sizes[-shot_samples:])) if tr.sizes else tr.fw * tr.fh,
        })
    if not candidates:
        return None

    # Wajah yang menempel di tepi frame tidak mungkin ditaruh di tengah
    # (crop 9:16 cuma selebar 56% frame). Kalau ada pilihan lain, buang.
    inside = [c for c in candidates if 0.12 <= c["x"] <= 0.88]
    if inside:
        candidates = inside

    candidates.sort(key=lambda c: (c["motion"], c["size"]), reverse=True)
    best = candidates[0]
    if len(candidates) == 1 or best["motion"] <= MIN_MOTION:
        biggest = max(candidates, key=lambda c: c["size"])
        best = biggest
    else:
        second = candidates[1]
        # Kalau gerak mulut tidak jelas bedanya, pilih wajah yang lebih besar.
        if best["motion"] < second["motion"] * SWITCH_RATIO:
            best = max(candidates[:2], key=lambda c: c["size"])
    tr = best["tr"]
    tr.motion = best["motion"]
    tr.cx = best["x"]
    return tr


def _analyze_faces(video: Path, start: float, duration: float,
                   sample_fps: float = SAMPLE_FPS) -> dict:
    if not MODEL_PATH.exists():
        return {"info": {"points": [], "reason": "model wajah tidak ada"}, "frames": []}

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return {"info": {"points": [], "reason": "video tidak bisa dibuka"}, "frames": []}
    try:
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        step = max(1, int(round(src_fps / sample_fps)))
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, start) * 1000.0)

        tracks: list[_Track] = []
        next_id = 0
        prev_small = None
        shots: list[dict] = []
        shot_start = 0.0
        shot_n = 0
        frames = []
        analyzed = 0
        idx = 0
        det = None
        det_w = det_h = 0

        def close_shot(end_t: float) -> None:
            # Cut kilat (< 0,45 dtk) biasanya flash/glitch; biarkan target
            # sebelumnya bertahan supaya crop tidak berkedip.
            if end_t - shot_start < 0.45 and shots:
                return
            if not tracks:
                return
            chosen = _choose(tracks, shot_n)
            if chosen is None:
                return
            shots.append({"start": round(shot_start, 3), "end": round(end_t, 3),
                          "x": round(chosen.cx, 4),
                          "candidates": [
                              {"cid": tr.cid,
                               "cov": _fmt(len(tr.motions) / max(1, shot_n)),
                               "motion": _fmt(np.median(tr.motions)) if tr.motions else 0.0,
                               "x": _fmt(np.median(tr.xs)) if tr.xs else _fmt(tr.cx),
                               "size": _fmt(np.median(tr.sizes)) if tr.sizes else 0.0}
                              for tr in tracks if tr.motions
                          ]})

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t_local = idx / src_fps
            idx += 1
            if idx % step != 0:
                continue
            if t_local > duration + 0.05:
                break

            scale = ANALYZE_WIDTH / frame.shape[1]
            small = cv2.resize(frame, (ANALYZE_WIDTH,
                                       max(2, int(round(frame.shape[0] * scale)))),
                               interpolation=cv2.INTER_AREA)
            h, w = small.shape[:2]
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            cut = False
            if prev_small is not None and prev_small.shape == gray.shape:
                mad = float(np.mean(cv2.absdiff(
                    cv2.resize(gray, (160, 90)),
                    cv2.resize(prev_small, (160, 90))))) / 255.0
                cut = mad > CUT_MAD
            prev_small = gray
            if cut:
                close_shot(t_local)
                tracks = []
                next_id = 0
                shot_start = t_local
                shot_n = 0

            if det is None or (w, h) != (det_w, det_h):
                det = cv2.FaceDetectorYN_create(str(MODEL_PATH), "", (w, h), 0.6, 0.3, 5000)
                det_w, det_h = w, h
            det.setInputSize((w, h))
            _, faces = det.detect(small)
            analyzed += 1
            shot_n += 1

            seen_ids: set[int] = set()
            if faces is not None:
                # Satu wajah hanya boleh memakai satu track, dan satu track
                # hanya boleh dipakai satu wajah per frame.
                used: set[int] = set()
                order = sorted(faces, key=lambda f: float(f[2]) * float(f[3]), reverse=True)
                for f in order:
                    fx, fy, fw, fh = [float(v) for v in f[:4]]
                    score = float(f[-1])
                    if score < 0.55 or fw < 20:
                        continue
                    cx = (fx + fw / 2) / w
                    cy = (fy + fh / 2) / h

                    best = None
                    best_d = 0.12
                    for tr in tracks:
                        if tr.cid in used or t_local - tr.last_t > 1.2:
                            continue
                        d = abs(tr.cx - cx) + 0.4 * abs(tr.cy - cy)
                        if d < best_d:
                            best, best_d = tr, d
                    if best is None:
                        best = _Track(cid=next_id, cx=cx, cy=cy, fw=fw / w, fh=fh / h,
                                      last_t=t_local)
                        next_id += 1
                        tracks.append(best)
                    used.add(best.cid)

                    mouth = _mouth_roi(gray, f[4:14], fh)
                    eye = _eye_roi(gray, f[4:14], fh)
                    mdiff = _diff(best.prev_mouth, mouth)
                    ediff = _diff(best.prev_eye, eye)
                    motion = max(0.0, mdiff - 0.55 * ediff)
                    if t_local - best.last_t > 0.4:
                        motion = 0.0
                    if best.seen > 1:
                        best.motion = 0.55 * best.motion + 0.45 * motion
                    else:
                        best.motion = motion
                    best.motions.append(motion)
                    best.xs.append(cx)
                    best.sizes.append((fw / w) * (fh / h))
                    best.prev_mouth = mouth
                    best.prev_eye = eye
                    best.cx = 0.7 * best.cx + 0.3 * cx
                    best.cy = 0.7 * best.cy + 0.3 * cy
                    best.fw = 0.7 * best.fw + 0.3 * (fw / w)
                    best.fh = 0.7 * best.fh + 0.3 * (fh / h)
                    best.last_t = t_local
                    best.seen += 1
                    seen_ids.add(best.cid)

            if len(frames) < 400:
                boxes = ([(float(f[0]), float(f[1]), float(f[2]), float(f[3])) for f in faces]
                         if faces is not None else [])
                frames.append((t_local, small.copy(), boxes))

        close_shot(duration)

        info = {"width": det_w, "height": det_h, "analyzed": analyzed,
                "shots": shots,
                "reason": "" if shots else "tidak ada wajah terdeteksi"}
        points: list[tuple[float, float]] = []
        if shots:
            points.append((0.0, shots[0]["x"]))
            for prev, cur in zip(shots, shots[1:]):
                a = max(0.0, cur["start"] - 0.04)
                points.append((a, prev["x"]))
                points.append((cur["start"], cur["x"]))
            points.append((duration, shots[-1]["x"]))
            clean: list[tuple[float, float]] = []
            for t, x in points:
                if clean and abs(t - clean[-1][0]) < 0.02:
                    clean[-1] = (t, x)
                else:
                    clean.append((t, x))
            points = clean
        info["points"] = points
        return {"info": info, "frames": frames}
    finally:
        cap.release()


def speaker_crop_points(video: Path, start: float, duration: float) -> list[tuple[float, float]]:
    """Keyframe (detik, x 0..1) pembicara aktif; [] jika tidak ada wajah."""
    if not MODEL_PATH.exists() or duration <= 0.5:
        return []
    try:
        data = _analyze_faces(video, start, duration)
    except Exception:
        return []
    return list(data.get("info", {}).get("points") or [])


def render_debug(video: Path, start: float, duration: float, out_dir: Path) -> Path:
    """Simpan kontak sheet + JSON untuk memeriksa hasil pelacakan."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data = _analyze_faces(video, start, duration)
    info = data["info"]
    (out_dir / "framing.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

    frames = data.get("frames") or []
    picks = frames[:: max(1, len(frames) // 15)][:15]
    if not picks:
        return out_dir
    points = info.get("points") or []

    def target_x(t: float) -> float:
        if not points:
            return 0.5
        if t <= points[0][0]:
            return points[0][1]
        for (t0, x0), (t1, x1) in zip(points, points[1:]):
            if t0 <= t <= t1:
                if t1 <= t0:
                    return x1
                return x0 + (x1 - x0) * (t - t0) / (t1 - t0)
        return points[-1][1]

    tiles = []
    shot_of = lambda t: next((s for s in info.get("shots", [])
                              if s["start"] - 0.05 <= t < s["end"]), None)
    for t, img, boxes in picks:
        im = img.copy()
        h, w = im.shape[:2]
        tx = int(target_x(t) * w)
        cw = int(h * 9 / 16)
        x1 = max(0, min(w - cw, tx - cw // 2))
        cv2.rectangle(im, (x1, 0), (x1 + cw, h - 1), (0, 220, 120), 2)
        cv2.line(im, (tx, 0), (tx, h - 1), (0, 220, 120), 1)
        for (bx, by, bw, bh) in boxes:
            cv2.rectangle(im, (int(bx), int(by)), (int(bx + bw), int(by + bh)),
                          (80, 180, 255), 1)
        sh = shot_of(t)
        label = f"{t:.1f}s" + (" | cut" if sh and abs(t - sh["start"]) < 0.15 else "")
        cv2.putText(im, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        tiles.append(im)

    th, tw = tiles[0].shape[:2]
    cols = 4
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.zeros((rows * th, cols * tw, 3), dtype=np.uint8)
    for i, im in enumerate(tiles):
        r, c = divmod(i, cols)
        sheet[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = im
    cv2.imwrite(str(out_dir / "contact_sheet.jpg"), sheet)
    return out_dir
