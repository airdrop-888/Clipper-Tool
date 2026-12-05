"""Smoke test inti yang tidak butuh ffmpeg/GPU/jaringan.

Jalankan: .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest

from core.config import (
    CAPTION_PRESETS,
    DEFAULT_SETTINGS,
    _sanitize_settings,
    sanitize_render_cfg,
)
from core.errors import friendly_error
from core.subtitles import build_ass, build_srt, build_vtt

WORDS = [
    {"word": "halo", "start": 0.0, "end": 0.5},
    {"word": "dunia", "start": 0.5, "end": 1.0},
]


class RenderConfigTest(unittest.TestCase):
    def test_render_cfg_clamps_junk(self) -> None:
        cfg = sanitize_render_cfg({
            "preset": "ngawur",
            "layout": "weird",
            "width": 10,
            "height": 999999,
            "fps": 999,
            "crf": 1,
            "watermark_opacity": 900,
            "logo_scale": 9,
            "watermark_image": "../../main.py",
            "crop_x": 5,
        })
        self.assertEqual(cfg["preset"], DEFAULT_SETTINGS["render"]["preset"])
        self.assertEqual(cfg["layout"], "crop")
        self.assertGreaterEqual(cfg["width"], 480)
        self.assertLessEqual(cfg["height"], 3840)
        self.assertLessEqual(cfg["fps"], 60)
        self.assertGreaterEqual(cfg["crf"], 14)
        self.assertEqual(cfg["watermark_opacity"], 100)
        self.assertLessEqual(cfg["logo_scale"], 0.5)
        self.assertEqual(cfg["watermark_image"], "")
        self.assertLessEqual(cfg["crop_x"], 1)

    def test_settings_reject_unknown_enum(self) -> None:
        out = _sanitize_settings({
            "whisper": {"model": "bogus", "device": "quantum", "language": "xx"},
            "analysis": {"clip_count": 999, "min_sec": 50, "max_sec": 10},
            "download": {"max_height": 9999},
        })
        self.assertEqual(out["whisper"]["model"], DEFAULT_SETTINGS["whisper"]["model"])
        self.assertEqual(out["whisper"]["device"], "cpu")
        self.assertEqual(out["whisper"]["language"], "auto")
        self.assertEqual(out["analysis"]["clip_count"], 20)
        self.assertGreaterEqual(out["analysis"]["max_sec"],
                                out["analysis"]["min_sec"] + 2)
        self.assertEqual(out["download"]["max_height"], 720)


class ErrorMessageTest(unittest.TestCase):
    def test_404_is_friendly(self) -> None:
        msg = friendly_error("yt_dlp: HTTP Error 404: Not Found")
        self.assertIn("tidak ditemukan", msg.lower())

    def test_traceback_is_summarized(self) -> None:
        msg = friendly_error(
            "Traceback (most recent call last):\n"
            '  File "x.py", line 1, in <module>\n'
            "RuntimeError: ffmpeg gagal\n"
        )
        self.assertTrue(msg)
        self.assertNotIn("Traceback", msg)

    def test_empty_has_default(self) -> None:
        self.assertTrue(friendly_error(None))


class SubtitleTest(unittest.TestCase):
    def test_srt(self) -> None:
        srt = build_srt(WORDS, duration=1.0)
        self.assertIn("-->", srt)
        self.assertIn("halo dunia", srt)

    def test_vtt_header(self) -> None:
        vtt = build_vtt(WORDS, duration=1.0)
        self.assertTrue(vtt.startswith("WEBVTT"))

    def test_poster_mode_has_hook_without_captions(self) -> None:
        preset = CAPTION_PRESETS[DEFAULT_SETTINGS["render"]["preset"]]
        ass = build_ass(WORDS, 4.0, preset, 1080, 1920,
                        hook="Gimana doa ibu tuh?", captions=False)
        self.assertIn("GIMANA DOA IBU TUH?", ass)
        self.assertNotIn("dunia", ass.lower())
        # Tidak ada event caption (layer 0) sama sekali.
        self.assertNotIn("Dialogue: 0,", ass)


if __name__ == "__main__":
    unittest.main()
