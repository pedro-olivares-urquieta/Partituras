#!/usr/bin/env python3
"""Unit tests for the notation+tab renderer (no LilyPond required)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import render_tabs as rt  # noqa: E402


class PitchTests(unittest.TestCase):
    def test_lilypond_absolute_octaves(self) -> None:
        self.assertEqual(rt.scientific_to_lilypond("E1"), "e,,")
        self.assertEqual(rt.scientific_to_lilypond("A1"), "a,,")
        self.assertEqual(rt.scientific_to_lilypond("D2"), "d,")
        self.assertEqual(rt.scientific_to_lilypond("G2"), "g,")
        self.assertEqual(rt.scientific_to_lilypond("A2"), "a,")
        self.assertEqual(rt.scientific_to_lilypond("C3"), "c")
        self.assertEqual(rt.scientific_to_lilypond("F2"), "f,")
        self.assertEqual(rt.scientific_to_lilypond("Bb2"), "bes,")
        self.assertEqual(rt.scientific_to_lilypond("Db2"), "des,")
        self.assertEqual(rt.scientific_to_lilypond("F#2"), "fis,")
        self.assertEqual(rt.scientific_to_lilypond("C4"), "c'")

    def test_midi(self) -> None:
        self.assertEqual(rt.scientific_to_midi("C4"), 60)
        self.assertEqual(rt.scientific_to_midi("E1"), 28)
        self.assertEqual(rt.scientific_to_midi("A1"), 33)

    def test_fingering_prefers_low_frets(self) -> None:
        string_idx, fret = rt.midi_to_fingering(rt.scientific_to_midi("A1"))
        self.assertEqual((string_idx, fret), (1, 0))  # open A
        string_idx, fret = rt.midi_to_fingering(rt.scientific_to_midi("G2"))
        self.assertEqual(fret, 0)  # open G


class MusicXmlTests(unittest.TestCase):
    def test_simple_part_imports(self) -> None:
        xml = """<?xml version="1.0"?>
        <score-partwise version="3.1">
          <work><work-title>Test Blues</work-title></work>
          <part id="P1">
            <measure number="1">
              <harmony>
                <root><root-step>F</root-step></root>
                <kind>dominant</kind>
              </harmony>
              <note>
                <pitch><step>F</step><octave>2</octave></pitch>
                <duration>1</duration>
                <type>quarter</type>
              </note>
              <note>
                <pitch><step>A</step><octave>2</octave></pitch>
                <duration>1</duration>
                <type>quarter</type>
              </note>
              <note>
                <rest/>
                <duration>2</duration>
                <type>half</type>
              </note>
            </measure>
          </part>
        </score-partwise>
        """
        path = ROOT / "tabs" / "out" / "_test_part.xml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(xml, encoding="utf-8")
        self.addCleanup(path.unlink)
        score = rt.score_from_musicxml(path)
        self.assertEqual(score.title, "Test Blues")
        self.assertEqual(len(score.measures), 1)
        self.assertEqual([n.pitch for n in score.measures[0].notes], ["F2", "A2", None])
        self.assertEqual(score.measures[0].notes[0].chord, "F7")


class JsonScoreTests(unittest.TestCase):
    def test_example_loads_and_emits_lilypond(self) -> None:
        path = ROOT / "tabs" / "src" / "billies-bounce.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        score = rt.score_from_json(data)
        self.assertGreaterEqual(len(score.measures), 17)
        ly = rt.score_to_lilypond(score)
        self.assertIn("\\new TabStaff", ly)
        self.assertIn("stringTunings = #bass-tuning", ly)
        self.assertIn("\\clef bass", ly)
        self.assertIn("\\clef moderntab", ly)
        self.assertIn("Billie's Bounce", ly)
        ascii_tab = rt.score_to_ascii(score)
        self.assertIn("G|", ascii_tab)
        self.assertIn("E|", ascii_tab)


if __name__ == "__main__":
    unittest.main()
