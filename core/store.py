"""Penyimpanan job sederhana berbasis JSON (thread-safe)."""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import DATA_DIR

STORE_FILE = DATA_DIR / "jobs.json"


def new_id(prefix: str = "job") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now() -> float:
    return time.time()


class JobStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if STORE_FILE.exists():
            try:
                data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._jobs = data
            except Exception:
                self._jobs = {}

    def _flush(self) -> None:
        tmp = STORE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._jobs, ensure_ascii=False), encoding="utf-8")
        tmp.replace(STORE_FILE)

    def all(self) -> list[dict]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.get("created_at", 0), reverse=True)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return json.loads(json.dumps(job)) if job else None

    def create(self, **fields: Any) -> dict:
        job_id = new_id()
        job = {
            "id": job_id,
            "created_at": now(),
            "status": "queued",
            "progress": 0,
            "message": "Menunggu antrean...",
            "title": fields.pop("title", "Job baru"),
            "source": {},
            "transcript": None,
            "clips": [],
            "sections": {},
            "settings": {},
            "error": None,
        }
        job.update(fields)
        with self._lock:
            self._jobs[job_id] = job
            self._flush()
        return json.loads(json.dumps(job))

    def update(self, job_id: str, **fields: Any) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            job.update(fields)
            job["updated_at"] = now()
            self._flush()
            return json.loads(json.dumps(job))

    def patch_clip(self, job_id: str, clip_id: str, **fields: Any) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            for clip in job.get("clips", []):
                if clip.get("id") == clip_id:
                    clip.update(fields)
                    job["updated_at"] = now()
                    self._flush()
                    return json.loads(json.dumps(job))
            return None

    def delete(self, job_id: str) -> bool:
        with self._lock:
            existed = self._jobs.pop(job_id, None) is not None
            if existed:
                self._flush()
            return existed

    def job_dir(self, job_id: str) -> Path:
        return DATA_DIR / "jobs" / job_id
