#!/usr/bin/env python3
"""Render bass notation + tablature (score on top, tab below).

The scanned PDFs in ``partituras/`` are images, so this tool does not try to
read notes off the page. It takes a structured score (JSON or MusicXML) and
engraves a dual-staff PDF with LilyPond:

* jazz chord symbols above
* bass-clef staff
* 4-string bass tab underneath, same pitches, aligned by bar

Fingerings stay in walking-bass positions (open strings and frets 0–7 when
possible) and are written into the LilyPond so the tab does not jump to the
12th fret without reason.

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
CHORD_RE = re.compile(r"^([A-G][b#]?)(.*)$")

# Longest quality first so "m7b5" does not match as "m7".
CHORD_QUALITY_TO_LY = (
    ("m7b5", ":m7.5-"),
    ("m7♭5", ":m7.5-"),
    ("dim7", ":dim7"),
    ("maj7", ":maj7"),
    ("7#11", ":7.11+"),
    ("9#11", ":9.11+"),
    ("7#9", ":7.9+"),
    ("7b9", ":7.9-"),
    ("7#5", ":7.5+"),
    ("7b5", ":7.5-"),
    ("m7", ":m7"),
    ("m6", ":m6"),
    ("m9", ":m9"),
    ("13", ":13"),
    ("11", ":11"),
    ("9", ":9"),
    ("6", ":6"),
    ("7", ":7"),
    ("m", ":m"),
    ("ø", ":m7.5-"),
    ("o", ":dim"),
    ("", ""),
)

# 4-string bass, scientific pitch (E1 = MIDI 28).
OPEN_MIDI = (28, 33, 38, 43)  # E A D G
TAB_STRING_NAMES = ("G", "D", "A", "E")  # printed top to bottom


@dataclass
class Note:
    pitch: str | None  # scientific, e.g. "A2"; None = rest
    dur: str  # LilyPond duration token: 1, 2, 4, 8, 4., ...
    chord: str | None = None
    ghost: bool = False
    tie: str | None = None  # start | stop | both
    string: int | None = None  # 0=E .. 3=G after fingering
    fret: int | None = None


@dataclass
class Measure:
    notes: list[Note] = field(default_factory=list)
    section: str | None = None
    chords: list[str] = field(default_factory=list)
    bar: str | None = None  # "||", "|.", "|:"


@dataclass
class Score:
    title: str
    composer: str = ""
    subtitle: str = ""
    bassist: str = ""
    source: str = ""
    key: str = "C"
    time: str = "4/4"
    tempo: int = 160
    feel: str = "Med. Swing"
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


def midi_to_fingering(
    midi: int,
    prev_string: int | None = None,
    prev_fret: int | None = None,
) -> tuple[int, int]:
    """(string_index 0=E..3=G, fret) for walking-bass left-hand positions."""
    candidates: list[tuple[int, int]] = []
    for string_idx, open_midi in enumerate(OPEN_MIDI):
        fret = midi - open_midi
        if 0 <= fret <= 12:
            candidates.append((string_idx, fret))
    if not candidates:
        raise ValueError(f"MIDI {midi} is outside 4-string bass range E1–B3")

    def cost(string_idx: int, fret: int) -> float:
        # First position (0–5) is the walking-bass default.
        if fret <= 5:
            position = 0.0
        elif fret <= 7:
            position = 1.5
        else:
            position = 4.0 + (fret - 7)
        travel = 0.0
        if prev_fret is not None:
            travel += abs(fret - prev_fret) * 1.2
        if prev_string is not None:
            travel += abs(string_idx - prev_string) * 0.7
        open_bonus = -3.0 if fret == 0 else 0.0
        # Notes below E2 belong on E/A, not parked on the G string.
        low_note_penalty = string_idx * 1.3 if midi < 40 else 0.0
        return position + travel + low_note_penalty + open_bonus

    return min(candidates, key=lambda item: cost(*item))


def assign_fingerings(score: Score) -> None:
    prev_string: int | None = None
    prev_fret: int | None = None
    for measure in score.measures:
        for note in measure.notes:
            if note.pitch is None:
                continue
            string_idx, fret = midi_to_fingering(
                scientific_to_midi(note.pitch), prev_string, prev_fret
            )
            note.string = string_idx
            note.fret = fret
            prev_string, prev_fret = string_idx, fret


def lilypond_string_number(string_idx: int) -> int:
    """LilyPond string 1 is the highest (G); 4 is the lowest (E)."""
    return 4 - string_idx


def lilypond_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', r"\"")


def root_to_lilypond(root: str) -> str:
    letter = root[0]
    acc = root[1:]
    if acc.startswith("b"):
        return FLAT_TO_LY[letter]
    if acc.startswith("#"):
        return SHARP_TO_LY[letter]
    return STEP_TO_LY[letter]


def chord_to_chordmode(symbol: str, duration: str) -> str | None:
    match = CHORD_RE.match(symbol.strip())
    if not match:
        return None
    root, quality = match.group(1), match.group(2)
    mapped = None
    for suffix, ly_quality in CHORD_QUALITY_TO_LY:
        if quality == suffix:
            mapped = ly_quality
            break
    if mapped is None:
        return None
    return f"{root_to_lilypond(root)}{duration}{mapped}"


def duration_beats(dur: str) -> float:
    dots = dur.count(".")
    base = int(dur.replace(".", ""))
    beats = 4 / base
    extra = 0.0
    unit = beats
    for _ in range(dots):
        unit /= 2
        extra += unit
    return beats + extra


def _normalize_chords(chords: object) -> list[str]:
    if not chords:
        return []
    if isinstance(chords, list) and chords and isinstance(chords[0], dict):
        ordered = sorted(chords, key=lambda item: int(item["at"]))
        return [str(item["sym"]) for item in ordered]
    return [str(c) for c in chords]  # type: ignore[arg-type]


def _apply_bar_chords(notes: list[Note], chords: object) -> None:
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
        tempo=int(data.get("tempo", 160)),
        feel=data.get("feel", "Med. Swing"),
    )
    for raw in data["measures"]:
        notes = [
            Note(
                pitch=n.get("pitch"),
                dur=str(n["dur"]),
                ghost=bool(n.get("ghost", False)),
                tie=n.get("tie"),
            )
            for n in raw["notes"]
        ]
        _apply_bar_chords(notes, raw.get("chords"))
        score.measures.append(
            Measure(
                notes=notes,
                section=raw.get("section"),
                chords=_normalize_chords(raw.get("chords")),
                bar=raw.get("bar"),
            )
        )
    assign_fingerings(score)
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
        measure_chords: list[str] = []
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
                measure_chords.append(pending_chord)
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
            measures.append(Measure(notes=notes, chords=measure_chords))

    title = work_title or path.stem.replace("_", " ").replace("-", " ").title()
    score = Score(
        title=title,
        composer=composer,
        subtitle="Partitura + tablatura de bajo",
        key=header_key,
        time=header_time,
        measures=measures,
    )
    assign_fingerings(score)
    return score


def _note_to_lilypond(note: Note) -> str:
    dur = note.dur
    if note.pitch is None:
        body = f"r{dur}"
    else:
        body = f"{scientific_to_lilypond(note.pitch)}{dur}"
        if note.string is not None:
            body += f"\\{lilypond_string_number(note.string)}"
        if note.ghost:
            body = rf"\xNote {body}"
        if note.tie in {"start", "both"}:
            body += "~"
    return body


def _measure_chordmode(measure: Measure) -> str:
    chords = measure.chords or [n.chord for n in measure.notes if n.chord]
    if not chords:
        return "s1"
    if len(chords) == 1:
        return chord_to_chordmode(chords[0], "1") or "s1"
    if len(chords) == 2:
        left = chord_to_chordmode(chords[0], "2") or "s2"
        right = chord_to_chordmode(chords[1], "2") or "s2"
        return f"{left} {right}"
    tokens = []
    dur = str(len(chords)) if len(chords) in {1, 2, 4} else "4"
    if len(chords) == 4:
        dur = "4"
    for symbol in chords:
        tokens.append(chord_to_chordmode(symbol, dur) or f"s{dur}")
    return " ".join(tokens)


def score_to_lilypond(score: Score) -> str:
    key_cmd = KEY_TO_LY.get(score.key, r"\key c \major")
    time_cmd = r"\time " + score.time
    subtitle = score.subtitle or "Partitura + tablatura de bajo"
    header_bits = [
        f'  title = "{lilypond_escape(score.title)}"',
        f'  subtitle = "{lilypond_escape(subtitle)}"',
    ]
    if score.composer:
        header_bits.append(f'  composer = "{lilypond_escape(score.composer)}"')
    if score.bassist:
        header_bits.append(
            f'  arranger = "Bass line: {lilypond_escape(score.bassist)}"'
        )
    header_bits.append(f'  meter = "{lilypond_escape(score.feel)}"')
    header_bits.append('  tagline = ##f')

    music_lines: list[str] = []
    chord_lines: list[str] = []
    bars_in_system = 0
    for index, measure in enumerate(score.measures):
        if measure.section:
            if index > 0:
                prev = score.measures[index - 1]
                if prev.bar != "||":
                    music_lines.append(r'    \bar "||"')
                music_lines.append(r"    \break")
                bars_in_system = 0
            music_lines.append(
                rf'    \mark \markup \box \italic "{lilypond_escape(measure.section)}"'
            )
        tokens = [_note_to_lilypond(n) for n in measure.notes]
        bar = rf"    {' '.join(tokens)} |"
        bars_in_system += 1
        if measure.bar == "||":
            bar += r' \bar "||"'
        elif measure.bar == "|.":
            bar += r' \bar "|."'
        if bars_in_system == 4 and index != len(score.measures) - 1:
            bar += r" \break"
            bars_in_system = 0
        music_lines.append(bar)
        chord_lines.append(f"    {_measure_chordmode(measure)} |")

    source = score.source or "Partituras"
    music_body = "\n".join(music_lines)
    chord_body = "\n".join(chord_lines)
    feel = lilypond_escape(score.feel)
    return f"""\\version "2.24.0"

\\header {{
{chr(10).join(header_bits)}
}}

\\paper {{
  #(set-paper-size "a4")
  indent = 14\\mm
  short-indent = 0\\mm
  ragged-right = ##f
  ragged-last-bottom = ##t
  top-margin = 12\\mm
  bottom-margin = 12\\mm
  left-margin = 12\\mm
  right-margin = 12\\mm
  max-systems-per-page = 4
  system-system-spacing.basic-distance = #18
  system-system-spacing.minimum-distance = #14
  system-system-spacing.padding = #3
  score-system-spacing.basic-distance = #16
  markup-system-spacing.basic-distance = #10
  last-bottom-spacing.basic-distance = #12
  print-page-number = ##t
  oddFooterMarkup = \\markup \\fill-line {{
    \\fontsize #-1 \\italic "{lilypond_escape(source)}"
    \\fontsize #-1 \\fromproperty #'page:page-number-string
  }}
  evenFooterMarkup = \\oddFooterMarkup
}}

harmony = \\chordmode {{
  \\set majorSevenSymbol = \\markup {{ maj7 }}
{chord_body}
}}

music = {{
  \\tag #'notated {{ \\clef bass }}
  \\tag #'notated {{ {key_cmd} }}
  \\tag #'tabbed {{ \\clef moderntab }}
  {time_cmd}
  \\tag #'notated {{ \\tempo "{feel}" 4 = {score.tempo} }}
{music_body}
  \\bar "|."
}}

\\score {{
  <<
    \\new ChordNames \\with {{
      \\override ChordName.font-size = #1.2
      \\override ChordName.font-series = #'bold
    }} {{ \\harmony }}
    \\new StaffGroup \\with {{
      \\consists "Span_bar_engraver"
    }} <<
      \\new Staff \\with {{
        instrumentName = "Bass"
        shortInstrumentName = ""
      }} {{
        \\omit StringNumber
        \\keepWithTag #'notated \\music
      }}
      \\new TabStaff \\with {{
        stringTunings = #bass-tuning
        instrumentName = "Tab"
        shortInstrumentName = ""
        \\omit TimeSignature
        \\omit KeySignature
        \\override TabNoteHead.font-size = #3
        \\override Stem.stencil = ##f
        \\override Beam.stencil = ##f
        \\override Flag.stencil = ##f
      }} {{
        \\keepWithTag #'tabbed \\music
      }}
    >>
  >>
  \\layout {{
    \\context {{
      \\Score
      \\override RehearsalMark.break-align-symbols = #'(time-signature)
      \\override RehearsalMark.self-alignment-X = #LEFT
      \\override RehearsalMark.font-size = #0.5
      \\override SpacingSpanner.base-shortest-duration = #(ly:make-moment 1/8)
    }}
    \\context {{
      \\Staff
      \\override VerticalAxisGroup.staff-staff-spacing.basic-distance = #12
    }}
  }}
}}

\\score {{
  \\unfoldRepeats \\keepWithTag #'notated \\music
  \\midi {{ }}
}}
"""


def score_to_ascii(score: Score) -> str:
    """Four-line bass tab, 4 beats × 4 dashes per bar."""
    beat_width = 4
    lines = {name: [] for name in TAB_STRING_NAMES}

    def empty_bar() -> dict[str, list[str]]:
        width = beat_width * 4
        return {name: ["-"] * width for name in TAB_STRING_NAMES}

    for measure in score.measures:
        cells = empty_bar()
        cursor = 0.0
        for note in measure.notes:
            start = int(round(cursor * beat_width))
            beats = duration_beats(note.dur)
            if note.pitch is not None and note.string is not None and note.fret is not None:
                name = ("E", "A", "D", "G")[note.string]
                token = "x" if note.ghost else str(note.fret)
                for i, ch in enumerate(token):
                    idx = start + i
                    if 0 <= idx < len(cells[name]):
                        cells[name][idx] = ch
            cursor += beats
        for name in TAB_STRING_NAMES:
            lines[name].append("".join(cells[name]))

    out = [
        f"{score.title}  ·  {score.feel} ♩={score.tempo}",
        "Afinación E A D G (4ª a 1ª)",
        "",
    ]
    cols = 4
    n_bars = len(next(iter(lines.values())))
    for start in range(0, n_bars, cols):
        end = min(start + cols, n_bars)
        out.append(f"  compases {start + 1}–{end}")
        for name in TAB_STRING_NAMES:
            chunk = "|".join(lines[name][start:end])
            out.append(f"{name} |{chunk}|")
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
        [
            lilypond,
            "--pdf",
            "--png",
            "-dresolution=140",
            "-o",
            str(pdf_base),
            str(ly_path),
        ],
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
