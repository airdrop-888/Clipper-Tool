"""Smoke test inti yang tidak butuh ffmpeg/GPU/jaringan.

Jalankan: .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest

from core.config import (
    CAPTION_PRESETS,
    DEFAULT_SETTINGS,
    _sanitize_settings,
    sanitize_audio_cfg,
    sanitize_overlays,
    sanitize_render_cfg,
)
from core.errors import friendly_error
from core.seo import apply_seo_titles, seo_title
from core.split import plan_split
from core.subtitles import build_ass, build_srt, build_vtt
from core.transcribe import _plausible_speech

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


class SplitPlannerTest(unittest.TestCase):
    def test_count_mode_is_contiguous(self) -> None:
        parts = plan_split(60.0, "count", 4)
        self.assertEqual(len(parts), 4)
        self.assertAlmostEqual(parts[0][0], 0.0)
        self.assertAlmostEqual(parts[-1][1], 60.0)
        for a, b in zip(parts, parts[1:]):
            self.assertAlmostEqual(a[1], b[0])

    def test_duration_mode(self) -> None:
        parts = plan_split(60.0, "duration", 15)
        self.assertEqual(len(parts), 4)
        for s, e in parts:
            self.assertAlmostEqual(e - s, 15.0)

    def test_duration_absorbs_short_tail(self) -> None:
        parts = plan_split(61.0, "duration", 15)
        self.assertEqual(len(parts), 4)
        self.assertAlmostEqual(parts[-1][1], 61.0)
        self.assertGreaterEqual(parts[-1][1] - parts[-1][0], 1.5)

    def test_count_reduces_when_too_short(self) -> None:
        parts = plan_split(5.0, "count", 50)
        self.assertLessEqual(len(parts), 5)
        self.assertTrue(all(e - s >= 1.5 for s, e in parts))

    def test_invalid_inputs(self) -> None:
        self.assertEqual(plan_split(0, "duration", 15), [])
        self.assertEqual(plan_split(-4, "count", 3), [])
        self.assertEqual(plan_split(30, "count", 0), [])
        self.assertEqual(plan_split(30, "duration", 0.5), [])

    def test_range_subset(self) -> None:
        parts = plan_split(120.0, "duration", 10, start=30.0, end=60.0)
        self.assertEqual(len(parts), 3)
        self.assertAlmostEqual(parts[0][0], 30.0)
        self.assertAlmostEqual(parts[-1][1], 60.0)


class SpeechGateTest(unittest.TestCase):
    """Gate penolak halusinasi Whisper pada pass permisif."""

    class _Info:
        def __init__(self, lp: float) -> None:
            self.language_probability = lp

    def _segs(self, text: str) -> list[dict]:
        return [{"start": 0.0, "end": 2.0, "text": text, "words": []}]

    def test_accepts_confident_latin_speech(self) -> None:
        ok = _plausible_speech(self._segs("ini contoh kalimat yang wajar"), self._Info(0.95))
        self.assertTrue(ok)

    def test_rejects_low_language_confidence(self) -> None:
        ok = _plausible_speech(self._segs("අපි කරසය කර් පිරතිම"), self._Info(0.47))
        self.assertFalse(ok)

    def test_rejects_symbol_garbage(self) -> None:
        ok = _plausible_speech(self._segs("༼ ༼ ༼ ༼ ༼ 2 .5 km 3. 1ve"), self._Info(0.95))
        self.assertFalse(ok)

    def test_rejects_empty(self) -> None:
        self.assertFalse(_plausible_speech([], self._Info(0.99)))


class OverlayTest(unittest.TestCase):
    def test_sanitize_clamps(self) -> None:
        ov = sanitize_overlays([{
            "text": " promo ", "start": -5, "end": "1e999", "size": 9999,
            "color": "zz", "pos": "nope", "bold": "yes",
        }])
        self.assertEqual(len(ov), 1)
        self.assertEqual(ov[0]["start"], 0.0)
        self.assertEqual(ov[0]["end"], 7200.0)
        self.assertEqual(ov[0]["size"], 220)
        self.assertEqual(ov[0]["color"], "FFFFFF")
        self.assertEqual(ov[0]["pos"], "bottom-center")
        self.assertTrue(ov[0]["bold"])
        self.assertEqual(ov[0]["x"], 0.5)
        self.assertEqual(ov[0]["y"], 0.88)
        self.assertEqual(ov[0]["anim"], "fade")

    def test_sanitize_drops_junk(self) -> None:
        self.assertEqual(sanitize_overlays("bukan list"), [])
        self.assertEqual(sanitize_overlays([{"text": ""}]), [])
        self.assertEqual(sanitize_overlays([{"text": "x", "start": "nan", "end": 1}]), [])

    def test_overlay_event_in_ass(self) -> None:
        preset = CAPTION_PRESETS[DEFAULT_SETTINGS["render"]["preset"]]
        ass = build_ass(
            WORDS, 4.0, preset, 1080, 1920,
            overlays=[{"text": "Promo", "start": 0.5, "end": 3.0,
                       "pos": "top-center", "size": 60, "color": "#ff0000",
                       "bold": True}],
        )
        self.assertIn("Dialogue: 3,", ass)
        self.assertIn("\\an5\\pos(540,192)", ass)
        self.assertIn("&H000000FF", ass)
        self.assertIn("PROMO", ass)

    def test_audio_cfg(self) -> None:
        good = sanitize_audio_cfg({"file": "assets/audio/x.mp3", "volume": 500, "replace": 1})
        self.assertEqual(good["file"], "assets/audio/x.mp3")
        self.assertEqual(good["volume"], 200)
        self.assertFalse(good["replace"])
        self.assertEqual(sanitize_audio_cfg({"file": "../../etc/passwd"})["file"], "")
        self.assertEqual(sanitize_audio_cfg({"file": "assets/logo.png"})["file"], "")


class SeoTitleTest(unittest.TestCase):
    TR = {
        "segments": [
            {"start": 0.0, "end": 3.0, "words": [
                {"word": "Jadi", "start": 0.0, "end": 0.3},
                {"word": "tiga", "start": 0.3, "end": 0.6},
                {"word": "kesalahan", "start": 0.6, "end": 1.0},
                {"word": "fatal", "start": 1.0, "end": 1.4},
                {"word": "waktu", "start": 1.4, "end": 1.8},
                {"word": "mulai", "start": 1.8, "end": 2.2},
                {"word": "investasi.", "start": 2.2, "end": 2.6},
            ]},
        ],
    }

    def test_full_sentence_from_transcript(self) -> None:
        title = seo_title({"start": 0, "end": 3, "score": 90, "hook": "Jadi tiga"}, None, self.TR)
        self.assertEqual(title, "Tiga Kesalahan Fatal Waktu Mulai Investasi")

    def test_no_trailing_conjunction(self) -> None:
        title = seo_title({"score": 80, "title": "Ini yang harus kamu tahu dan"}, None)
        self.assertFalse(title.lower().endswith(" dan"))
        self.assertTrue(title)

    def test_question_mark(self) -> None:
        title = seo_title({"score": 70, "title": "kenapa orang gagal terus"}, None)
        self.assertTrue(title.endswith("?"))

    def test_titles_are_unique(self) -> None:
        clips = [{"score": 90, "title": "Tips investasi pemula"},
                 {"score": 80, "title": "Tips investasi pemula"}]
        apply_seo_titles(clips)
        self.assertEqual(len({c["title"].lower() for c in clips}), 2)

    def test_auto_render_default_on(self) -> None:
        self.assertTrue(DEFAULT_SETTINGS["render"]["auto_render"])
        self.assertTrue(sanitize_render_cfg({})["auto_render"])
        self.assertFalse(sanitize_render_cfg({"auto_render": False})["auto_render"])


if __name__ == "__main__":
    unittest.main()
