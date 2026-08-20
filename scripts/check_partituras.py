#!/usr/bin/env python3
"""Validate the Partituras collection against its README index.

This is the maintenance tool for the repository: the transcriptions live as
PDF files under ``partituras/`` and are catalogued in ``partituras/README.md``.
Keeping the index and the files in sync by hand is error prone, so this script
checks the collection end to end:

* every PDF referenced in the README exists on disk;
* every PDF on disk is referenced in the README;
* file names follow the ``titulo_compositor_bajista_JBT-XXXXXXXX.pdf`` convention;
* the "Páginas" column matches the real page count read from each PDF.

Exit status is 0 when everything is consistent and 1 otherwise, so the script
doubles as a linter for pre-commit hooks or CI.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

REPO_ROOT = Path(__file__).resolve().parent.parent
PARTITURAS_DIR = REPO_ROOT / "partituras"
README_PATH = PARTITURAS_DIR / "README.md"

# titulo_compositor_bajista_JBT-XXXXXXXX.pdf
FILENAME_RE = re.compile(r"^[a-z0-9-]+_[a-z0-9-]+_[a-z0-9-]+_JBT-\d+\.pdf$")

# Markdown table row that links to a .pdf in its last cell.
LINK_RE = re.compile(r"\[[^\]]+\]\((?P<file>[^)]+\.pdf)\)")


@dataclass
class IndexEntry:
    title: str
    pages: int
    filename: str


def parse_index(readme_path: Path) -> list[IndexEntry]:
    """Extract the title/pages/filename triples from the README index table."""
    entries: list[IndexEntry] = []
    for raw_line in readme_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        link = LINK_RE.search(line)
        if not link:
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        # Table layout: Título | Compositor | Bajo | Páginas | Archivo
        if len(cells) < 5:
            continue
        title = cells[0]
        pages_cell = cells[3]
        try:
            pages = int(pages_cell)
        except ValueError:
            continue
        entries.append(
            IndexEntry(title=title, pages=pages, filename=link.group("file"))
        )
    return entries


def pdf_page_count(pdf_path: Path) -> int:
    return len(PdfReader(str(pdf_path)).pages)


def check() -> list[str]:
    """Run all consistency checks and return a list of human-readable problems."""
    problems: list[str] = []

    if not README_PATH.exists():
        return [f"README not found: {README_PATH}"]

    entries = parse_index(README_PATH)
    if not entries:
        problems.append("No index entries found in README (empty catalogue?).")

    indexed = {entry.filename for entry in entries}
    on_disk = {p.name for p in PARTITURAS_DIR.glob("*.pdf")}

    for missing in sorted(indexed - on_disk):
        problems.append(f"Indexed but missing on disk: {missing}")
    for orphan in sorted(on_disk - indexed):
        problems.append(f"On disk but not indexed in README: {orphan}")

    for name in sorted(on_disk):
        if not FILENAME_RE.match(name):
            problems.append(
                f"File name does not match convention "
                f"(titulo_compositor_bajista_JBT-XXXXXXXX.pdf): {name}"
            )

    for entry in entries:
        pdf_path = PARTITURAS_DIR / entry.filename
        if not pdf_path.exists():
            continue
        try:
            actual = pdf_page_count(pdf_path)
        except Exception as exc:  # noqa: BLE001 - report unreadable PDFs
            problems.append(f"Could not read {entry.filename}: {exc}")
            continue
        if actual != entry.pages:
            problems.append(
                f"Page count mismatch for {entry.filename}: "
                f"README says {entry.pages}, PDF has {actual}"
            )

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print output when problems are found.",
    )
    args = parser.parse_args()

    entries = parse_index(README_PATH) if README_PATH.exists() else []
    pdf_count = len(list(PARTITURAS_DIR.glob("*.pdf")))

    problems = check()

    if problems:
        print(f"Found {len(problems)} problem(s):", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    if not args.quiet:
        print(
            f"OK: {len(entries)} indexed entries match {pdf_count} PDF file(s); "
            "page counts and naming convention verified."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
