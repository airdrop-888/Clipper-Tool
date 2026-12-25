"""Test fitur Edit Studio: gaya caption per klip, overlay v2, poster cover.

Jalankan: py -3.12 -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest

from core.config import (
    CAPTION_PRESETS,
    DEFAULT_SETTINGS,
    merge_caption_style,
    resolve_caption_style,
    sanitize_caption_style,
    sanitize_overlays,
)
from core.render import poster_time
from core.subtitles import build_ass, _cue_words

WORDS = [
    {"word": "satu", "start": 0.0, "end": 0.5},
    {"word": "dua", "start": 0.5, "end": 1.0},
    {"word": "tiga", "start": 1.0, "end": 1.5},
    {"word": "empat", "start": 1.5, "end": 2.0},
]
PRESET = CAPTION_PRESETS[DEFAULT_SETTINGS["render"]["preset"]]


def cap_style_line(ass: str) -> str:
    return next(line for line in ass.splitlines() if line.startswith("Style: Cap,"))


def cap_events(ass: str) -> list[str]:
    return [line for line in ass.splitlines() if ",Cap,," in line]


class CaptionStyleTest(unittest.TestCase):
    def test_partial_sanitize_only_known_keys(self) -> None:
        style = sanitize_caption_style({
            "size": 999, "color": "#abc", "words": 0, "position_y": 2,
            "bogus": "x",
        })
        self.assertEqual(style, {
            "size": 180, "color": "AABBCC", "words": 1, "position_y": 0.95,
        })
        self.assertNotIn("bogus", style)

    def test_sanitize_accepts_aliases_and_bools(self) -> None:
        style = sanitize_caption_style({"primary": "ff0000", "uppercase": False})
        self.assertEqual(style["color"], "FF0000")
        self.assertFalse(style["uppercase"])

    def test_sanitize_rejects_non_dict(self) -> None:
        self.assertEqual(sanitize_caption_style(None), {})
        self.assertEqual(sanitize_caption_style("size=90"), {})

    def test_resolve_stacks_partial_over_preset(self) -> None:
        eff = resolve_caption_style(PRESET, {"size": 120, "highlight_mode": "box"})
        self.assertEqual(eff["size"], 120)
        self.assertEqual(eff["highlight_mode"], "box")
        self.assertEqual(eff["font"], PRESET["font"])
        self.assertEqual(eff["position_y"], PRESET["position_y"])

    def test_resolve_ignores_junk(self) -> None:
        eff = resolve_caption_style(PRESET, {"size": "besar", "words": 99})
        self.assertEqual(eff["size"], PRESET["size"])
        self.assertEqual(eff["words"], 10)

    def test_defaults_without_style(self) -> None:
        eff = resolve_caption_style(PRESET)
        for key in ("font", "size", "color", "highlight", "position_y", "words"):
            self.assertIn(key, eff)

    def test_partial_patch_keeps_stored_style(self) -> None:
        stored = {"size": 120, "position_y": 0.7, "highlight_mode": "box"}
        merged = merge_caption_style(stored, {"box": True})
        self.assertEqual(merged["size"], 120)
        self.assertEqual(merged["position_y"], 0.7)
        self.assertEqual(merged["highlight_mode"], "box")
        self.assertTrue(merged["box"])

    def test_partial_patch_sanitizes_and_survives_junk(self) -> None:
        self.assertEqual(merge_caption_style(None, None), {})
        merged = merge_caption_style({"size": 90}, {"size": 9999, "bogus": 1})
        self.assertEqual(merged, {"size": 180})


class CaptionAssTest(unittest.TestCase):
    def test_position_y_moves_margin(self) -> None:
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920,
                        style={"position_y": 0.5})
        self.assertEqual(int(cap_style_line(ass).split(",")[-2]), 960)

    def test_words_per_cue_limits_chunks(self) -> None:
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920,
                        style={"words": 2, "highlight_mode": "none"})
        self.assertEqual(len(cap_events(ass)), 2)

    def test_highlight_none_has_no_color_override(self) -> None:
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920,
                        style={"highlight_mode": "none"})
        events = cap_events(ass)
        self.assertTrue(events)
        for line in events:
            self.assertNotIn("\\c&H", line)
            self.assertIn("SATU", line)

    def test_cue_words_never_empty_words(self) -> None:
        self.assertEqual(_cue_words([]), [])
        chunks = _cue_words(WORDS, max_words=3)
        self.assertEqual([len(c) for c in chunks], [3, 1])

    def test_caption_box_uses_border_style_three(self) -> None:
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920,
                        style={"box": True, "box_opacity": 40})
        fields = cap_style_line(ass).split(",")
        self.assertEqual(fields[15], "3")  # BorderStyle
        self.assertIn("&H", fields[5])     # OutlineColour membawa alpha kotak


class OverlayV2Test(unittest.TestCase):
    def test_sanitize_keeps_id_and_derives_pos(self) -> None:
        ov = sanitize_overlays([{
            "id": "ov_abc123", "text": "Halo", "x": 0.1, "y": 0.2,
            "font": "impact", "box": True, "rotate": 400, "anim": "zoom-in",
        }])
        self.assertEqual(len(ov), 1)
        self.assertEqual(ov[0]["id"], "ov_abc123")
        self.assertEqual(ov[0]["font"], "Impact")
        self.assertEqual(ov[0]["pos"], "top-left")
        self.assertEqual(ov[0]["rotate"], 180)
        self.assertTrue(ov[0]["box"])

    def test_sanitize_drops_unsafe_id(self) -> None:
        ov = sanitize_overlays([{"id": "<script>", "text": "x"}])
        self.assertNotIn("id", ov[0])

    def test_overlay_ass_uses_position_font_and_box(self) -> None:
        overlays = sanitize_overlays([{
            "text": "promo", "start": 0.2, "end": 2.0, "x": 0.2, "y": 0.3,
            "font": "Georgia", "size": 60, "box": True, "box_color": "112233",
            "box_opacity": 60, "rotate": -12, "anim": "slide-up",
        }])
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920, overlays=overlays)
        event = next(l for l in ass.splitlines() if l.startswith("Dialogue: 3,"))
        self.assertIn("OvBox", event)
        self.assertIn("\\an5", event)
        self.assertIn("\\fnGeorgia", event)
        self.assertIn("\\frz-12", event)
        self.assertIn("\\move(216,", event)
        self.assertNotIn("\\pos(", event)
        self.assertIn("PROMO", event)

    def test_overlay_fade_keeps_pos(self) -> None:
        overlays = sanitize_overlays([{
            "text": "x", "start": 0, "end": 1, "x": 0.5, "y": 0.5,
            "anim": "fade",
        }])
        ass = build_ass(WORDS, 3.0, PRESET, 1080, 1920, overlays=overlays)
        event = next(l for l in ass.splitlines() if l.startswith("Dialogue: 3,"))
        self.assertIn("\\pos(540,960)", event)
        self.assertNotIn("\\move(", event)


class CoverTest(unittest.TestCase):
    def test_default_is_near_start(self) -> None:
        self.assertEqual(poster_time(20.0), 0.9)
        self.assertEqual(poster_time(2.0), 0.6)
        self.assertEqual(poster_time(0.0), 0.0)

    def test_cover_at_wins_and_clamps(self) -> None:
        self.assertEqual(poster_time(20.0, 5.0), 5.0)
        self.assertEqual(poster_time(20.0, -3), 0.0)
        self.assertAlmostEqual(poster_time(20.0, 99), 19.95)
        self.assertEqual(poster_time(20.0, float("nan")), 0.9)
        self.assertEqual(poster_time(20.0, "5"), 0.9)


if __name__ == "__main__":
    unittest.main()
