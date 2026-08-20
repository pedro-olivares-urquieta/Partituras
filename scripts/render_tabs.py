#!/usr/bin/env python3
"""Render bass notation + tablature (score on top, tab below).

The scanned PDFs in ``partituras/`` are images, so this tool does not try to
read notes off the page. It takes a structured score (JSON or MusicXML) and
engraves a dual-staff PDF with LilyPond:

* bass-clef staff on top (with chord symbols)
* 4-string bass tab underneath, same pitches, aligned by bar

JSON example::

    python3 scripts/render_tabs.py tabs/src/billies-bounce.json

MusicXML (from Audiveris, MuseScore, etc.)::

    python3 scripts/render_tabs.py path/to/score.musicxml -o tabs/out/tune
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TABS_SRC = REPO_ROOT / "tabs" / "src"
TABS_OUT = REPO_ROOT / "tabs" / "out"

STEP_TO_LY = {
    "C": "c",
    "D": "d",
    "E": "e",
    "F": "f",
    "G": "g",
    "A": "a",
    "B": "b",
}

FLAT_TO_LY = {
    "C": "ces",
    "D": "des",
    "E": "ees",
    "F": "fes",
    "G": "ges",
    "A": "aes",
    "B": "bes",
}

SHARP_TO_LY = {
    "C": "cis",
    "D": "dis",
    "E": "eis",
    "F": "fis",
    "G": "gis",
    "A": "ais",
    "B": "bis",
}

KEY_TO_LY = {
    "C": r"\key c \major",
    "G": r"\key g \major",
    "D": r"\key d \major",
    "A": r"\key a \major",
    "F": r"\key f \major",
    "Bb": r"\key bes \major",
    "Eb": r"\key ees \major",
    "Ab": r"\key aes \major",
    "Db": r"\key des \major",
    "Gm": r"\key g \minor",
    "Cm": r"\key c \minor",
    "Dm": r"\key d \minor",
}

PITCH_RE = re.compile(r"^([A-G])([b#]?)(\d)$")

# 4-string bass, scientific pitch (E1 = MIDI 28).
OPEN_MIDI = (28, 33, 38, 43)  # E A D G
TAB_STRING_NAMES = ("G", "D", "A", "E")  # printed top to bottom


@dataclass
class Note:
    pitch: str | None  # scientific, e.g. "A2"; None = rest
    dur: str  # LilyPond duration token: 1, 2, 4, 8, 4., ...
    chord: str | None = None  # printed above this note if set


@dataclass
class Measure:
    notes: list[Note] = field(default_factory=list)
    section: str | None = None  # e.g. "intro", "head"


@dataclass
class Score:
    title: str
    composer: str = ""
    subtitle: str = ""
    bassist: str = ""
    source: str = ""
    key: str = "C"
    time: str = "4/4"
    measures: list[Measure] = field(default_factory=list)


def parse_pitch(pitch: str) -> tuple[str, int, int]:
    """Return (letter, accidental -1/0/1, octave)."""
    m = PITCH_RE.match(pitch)
    if not m:
        raise ValueError(f"Bad pitch: {pitch!r} (use scientific, e.g. A2, Db3, F#2)")
    letter, acc, octave = m.group(1), m.group(2), int(m.group(3))
    alter = {"b": -1, "#": 1, "": 0}[acc]
    return letter, alter, octave


def scientific_to_lilypond(pitch: str) -> str:
    letter, alter, octave = parse_pitch(pitch)
    if alter == -1:
        name = FLAT_TO_LY[letter]
    elif alter == 1:
        name = SHARP_TO_LY[letter]
    else:
        name = STEP_TO_LY[letter]
    delta = octave - 3  # LilyPond unmarked octave is C3–B3
    if delta > 0:
        name += "'" * delta
    elif delta < 0:
        name += "," * (-delta)
    return name


def scientific_to_midi(pitch: str) -> int:
    letter, alter, octave = parse_pitch(pitch)
    semis = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[letter]
    return 12 * (octave + 1) + semis + alter


def midi_to_fingering(midi: int) -> tuple[int, int]:
    """(string_index 0=E..3=G, fret) preferring open strings and low positions."""
    candidates: list[tuple[int, int]] = []
    for string_idx, open_midi in enumerate(OPEN_MIDI):
        fret = midi - open_midi
        if 0 <= fret <= 16:
            candidates.append((string_idx, fret))
    if not candidates:
        raise ValueError(f"MIDI {midi} is outside 4-string bass range E1–B3")
    candidates.sort(key=lambda item: (item[1], -item[0]))
    return candidates[0]


def lilypond_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', r"\"")


def _apply_bar_chords(notes: list[Note], chords: object) -> None:
    """Attach chord symbols to notes.

    * ``["F7"]`` → first note
    * ``["F7", "D7"]`` → first note and the note that starts beat 3 (if 4 quarters)
    * ``[{"at": 0, "sym": "F7"}, ...]`` → explicit note index
    """
    if not chords or not notes:
        return
    if isinstance(chords, list) and chords and isinstance(chords[0], dict):
        for item in chords:
            idx = int(item["at"])
            if 0 <= idx < len(notes):
                notes[idx].chord = str(item["sym"])
        return
    symbols = [str(c) for c in chords]  # type: ignore[arg-type]
    if len(symbols) == 1:
        notes[0].chord = symbols[0]
        return
    if len(symbols) == 2 and len(notes) >= 3:
        notes[0].chord = symbols[0]
        notes[len(notes) // 2].chord = symbols[1]
        return
    for idx, sym in enumerate(symbols):
        if idx < len(notes):
            notes[idx].chord = sym


def score_from_json(data: dict) -> Score:
    score = Score(
        title=data["title"],
        composer=data.get("composer", ""),
        subtitle=data.get("subtitle", ""),
        bassist=data.get("bassist", ""),
        source=data.get("source", ""),
        key=data.get("key", "C"),
        time=data.get("time", "4/4"),
    )
    for raw in data["measures"]:
        notes = [
            Note(pitch=n.get("pitch"), dur=str(n["dur"]))
            for n in raw["notes"]
        ]
        _apply_bar_chords(notes, raw.get("chords"))
        score.measures.append(Measure(notes=notes, section=raw.get("section")))
    return score


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el: ET.Element | None) -> str:
    return (el.text or "").strip() if el is not None else ""


def _child(el: ET.Element, name: str) -> ET.Element | None:
    for child in el:
        if _local(child.tag) == name:
            return child
    return None


def score_from_musicxml(path: Path) -> Score:
    """Import a monophonic bass part plus harmony tags."""
    tree = ET.parse(path)
    root = tree.getroot()
    work_title = ""
    composer = ""
    for el in root.iter():
        name = _local(el.tag)
        if name == "work-title" and el.text:
            work_title = el.text.strip()
        elif name == "creator" and el.text and el.get("type") == "composer":
            composer = el.text.strip()

    measures: list[Measure] = []
    header_key = "C"
    header_time = "4/4"

    for measure_el in root.iter():
        if _local(measure_el.tag) != "measure":
            continue
        notes: list[Note] = []
        pending_chord: str | None = None
        for child in measure_el:
            tag = _local(child.tag)
            if tag == "attributes":
                beats, beat_type = "4", "4"
                for sub in child.iter():
                    n = _local(sub.tag)
                    if n == "fifths" and sub.text:
                        fifths = int(sub.text)
                        header_key = {
                            0: "C",
                            1: "G",
                            2: "D",
                            3: "A",
                            -1: "F",
                            -2: "Bb",
                            -3: "Eb",
                            -4: "Ab",
                        }.get(fifths, "C")
                    elif n == "beats" and sub.text:
                        beats = sub.text.strip()
                    elif n == "beat-type" and sub.text:
                        beat_type = sub.text.strip()
                header_time = f"{beats}/{beat_type}"
            elif tag == "harmony":
                step = ""
                alter = 0
                kind = "major"
                for sub in child.iter():
                    n = _local(sub.tag)
                    if n == "root-step":
                        step = (sub.text or "").strip()
                    elif n == "root-alter" and sub.text:
                        alter = int(float(sub.text))
                    elif n == "kind" and sub.text:
                        kind = sub.text.strip()
                acc = {1: "#", -1: "b", 0: ""}.get(alter, "")
                kind_map = {
                    "major": "",
                    "minor": "m",
                    "dominant": "7",
                    "major-seventh": "maj7",
                    "minor-seventh": "m7",
                    "half-diminished": "m7b5",
                    "diminished-seventh": "dim7",
                    "dominant-ninth": "9",
                }
                pending_chord = f"{step}{acc}{kind_map.get(kind, '')}"
            elif tag == "note":
                if _child(child, "chord") is not None:
                    continue
                rest = _child(child, "rest") is not None
                pitch_el = _child(child, "pitch")
                type_el = _child(child, "type")
                dur_map = {
                    "whole": "1",
                    "half": "2",
                    "quarter": "4",
                    "eighth": "8",
                    "16th": "16",
                }
                dur = dur_map.get(_text(type_el), "4")
                if _child(child, "dot") is not None:
                    dur += "."
                pitch = None
                if not rest and pitch_el is not None:
                    step = _text(_child(pitch_el, "step"))
                    octave = _text(_child(pitch_el, "octave"))
                    alter_el = _child(pitch_el, "alter")
                    acc = ""
                    if alter_el is not None and alter_el.text:
                        a = int(float(alter_el.text))
                        acc = {1: "#", -1: "b"}.get(a, "")
                    pitch = f"{step}{acc}{octave}"
                note = Note(pitch=pitch, dur=dur, chord=pending_chord)
                pending_chord = None
                notes.append(note)
        if notes:
            measures.append(Measure(notes=notes))

    title = work_title or path.stem.replace("_", " ").replace("-", " ").title()
    return Score(
        title=title,
        composer=composer,
        subtitle="Partitura + tablatura de bajo",
        key=header_key,
        time=header_time,
        measures=measures,
    )


def _note_to_lilypond(note: Note) -> str:
    dur = note.dur
    if note.pitch is None:
        body = f"r{dur}"
    else:
        body = f"{scientific_to_lilypond(note.pitch)}{dur}"
    if note.chord:
        body += f'^\\markup \\bold "{lilypond_escape(note.chord)}"'
    return body


def score_to_lilypond(score: Score) -> str:
    key_cmd = KEY_TO_LY.get(score.key, r"\key c \major")
    time_cmd = r"\time " + score.time
    header_bits = [f'  title = "{lilypond_escape(score.title)}"']
    subtitle = score.subtitle
    if score.bassist and "tab" not in subtitle.lower():
        extra = f"Línea de bajo: {score.bassist}"
        subtitle = f"{subtitle} — {extra}" if subtitle else extra
    if not subtitle:
        subtitle = "Partitura + tablatura de bajo"
    header_bits.append(f'  subtitle = "{lilypond_escape(subtitle)}"')
    if score.composer:
        header_bits.append(f'  composer = "{lilypond_escape(score.composer)}"')
    header_bits.append('  instrument = "Bass"')

    bars: list[str] = []
    for measure in score.measures:
        tokens = [_note_to_lilypond(n) for n in measure.notes]
        if measure.section:
            tokens[0] += f'_\\markup \\italic "{lilypond_escape(measure.section)}"'
        bars.append("    " + " ".join(tokens) + " |")

    source_line = ""
    if score.source:
        source_line = f'  tagline = "Fuente: {lilypond_escape(score.source)}"'
    else:
        source_line = '  tagline = "Partituras — partitura arriba, tab abajo"'

    music_body = "\n".join(bars)
    return f"""\\version "2.24.0"

\\header {{
{chr(10).join(header_bits)}
}}

\\paper {{
  indent = 16\\mm
  ragged-right = ##f
{source_line}
}}

music = {{
  \\clef bass
  {key_cmd}
  {time_cmd}
{music_body}
  \\bar "|."
}}

\\score {{
  \\new StaffGroup <<
    \\new Staff \\with {{
      instrumentName = "Bass"
    }} {{
      \\override StringNumber.stencil = ##f
      \\music
    }}
    \\new TabStaff \\with {{
      stringTunings = #bass-tuning
      instrumentName = "Tab"
    }} {{
      \\clef moderntab
      \\music
    }}
  >>
  \\layout {{ }}
}}
"""


def score_to_ascii(score: Score) -> str:
    """Four-line bass tab (G D A E), one bar per chunk of 4 beats."""
    lines = {name: [] for name in TAB_STRING_NAMES}
    for measure in score.measures:
        cells = {name: [] for name in TAB_STRING_NAMES}
        for note in measure.notes:
            if note.pitch is None:
                token = "-" * 3
                for name in TAB_STRING_NAMES:
                    cells[name].append(token)
                continue
            string_idx, fret = midi_to_fingering(scientific_to_midi(note.pitch))
            for s, name in enumerate(("E", "A", "D", "G")):
                cells[name].append(f"{fret:>2}-" if s == string_idx else "---")
        for name in TAB_STRING_NAMES:
            lines[name].append("".join(cells[name]))

    out = [f"{score.title} — tab de bajo (E A D G)\n"]
    cols = 4
    chunks = list(zip(*[lines[n] for n in TAB_STRING_NAMES]))
    for start in range(0, len(chunks), cols):
        block = chunks[start : start + cols]
        for name in TAB_STRING_NAMES:
            row = "|".join(bar[TAB_STRING_NAMES.index(name)] for bar in block)
            out.append(f"{name}|{row}|")
        out.append("")
    return "\n".join(out)


def load_score(path: Path) -> Score:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return score_from_json(json.loads(path.read_text(encoding="utf-8")))
    if suffix in {".musicxml", ".xml"}:
        return score_from_musicxml(path)
    raise ValueError(f"Unsupported score format: {path}")


def render_pdf(ly_path: Path, pdf_base: Path) -> Path:
    lilypond = shutil.which("lilypond")
    if not lilypond:
        raise RuntimeError(
            "LilyPond no está instalado. En Debian/Ubuntu: sudo apt-get install lilypond"
        )
    subprocess.run(
        [lilypond, "-o", str(pdf_base), str(ly_path)],
        check=True,
        cwd=str(pdf_base.parent),
    )
    pdf_path = pdf_base.with_suffix(".pdf")
    if not pdf_path.exists():
        raise RuntimeError(f"LilyPond did not write {pdf_path}")
    return pdf_path


def render_score(score: Score, output_base: Path, ascii_tab: bool = False) -> Path:
    output_base.parent.mkdir(parents=True, exist_ok=True)
    ly_path = output_base.with_suffix(".ly")
    ly_path.write_text(score_to_lilypond(score), encoding="utf-8")
    pdf_path = render_pdf(ly_path, output_base)
    if ascii_tab:
        output_base.with_suffix(".txt").write_text(score_to_ascii(score), encoding="utf-8")
    return pdf_path


def default_output_base(source: Path) -> Path:
    return TABS_OUT / source.stem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "scores",
        nargs="*",
        type=Path,
        help="JSON or MusicXML files (default: everything in tabs/src/)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output base path without extension (single-file mode only)",
    )
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="Also write a .txt ASCII tab next to the PDF",
    )
    args = parser.parse_args(argv)

    paths = list(args.scores)
    if not paths:
        paths = sorted(TABS_SRC.glob("*.json"))
        if not paths:
            print("No score files given and tabs/src/ is empty.", file=sys.stderr)
            return 1

    if args.output and len(paths) != 1:
        print("--output only works with a single input file", file=sys.stderr)
        return 2

    for path in paths:
        score = load_score(path)
        base = args.output or default_output_base(path)
        pdf_path = render_score(score, base, ascii_tab=args.ascii)
        print(f"{path.name} -> {pdf_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
