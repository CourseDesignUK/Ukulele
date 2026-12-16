#!/usr/bin/env python3
"""
Convert one or more ukulele chord/lyric PDFs into Ciren Uke Group JSON song files,
update songs/index.json, and optionally commit & push to GitHub.

Usage:
  python3 tools/pdf_to_song.py path/to/song.pdf
  python3 tools/pdf_to_song.py song.pdf --title "Sweet Caroline" --artist "Neil Diamond" --level Easy
  python3 tools/pdf_to_song.py *.pdf --no-push
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SONGS_DIR = REPO_ROOT / "songs"
INDEX_FILE = SONGS_DIR / "index.json"
CHORDS_FILE = REPO_ROOT / "chords.json"

CHORD_TOKEN_RE = re.compile(
    r"^\[?([A-G][#b♯♭]?(?:m|maj|min|dim|aug|sus|add)?\d*(?:/[A-G][#b♯♭]?)?)\*?\]?$"
)
INLINE_CHORD_RE = re.compile(
    r"\[([A-G][#b♯♭]?(?:m|maj|min|dim|aug|sus|add)?\d*(?:/[A-G][#b♯♭]?)?)\*?\]"
)
SECTION_RE = re.compile(
    r"^[\[\(]?(intro|verse\s*\d*|pre-?chorus|chorus(?:\s*x\d+)?|bridge|outro|solo|instrumental|interlude|ending|breakdown|tag|riff)[\]\)]?:?$",
    re.IGNORECASE,
)


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract layout-preserved text from a PDF using pdftotext (Poppler) or Python fallbacks."""
    pdftotext = shutil.which("pdftotext") or (
        "/opt/homebrew/bin/pdftotext" if os.path.exists("/opt/homebrew/bin/pdftotext") else None
    )
    if pdftotext:
        res = subprocess.run(
            [pdftotext, "-layout", str(pdf_path), "-"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout

    # Fallback to pypdf / PyPDF2 / pdfplumber / fitz if installed
    for mod_name in ("pdfplumber", "fitz", "pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        if mod_name == "pdfplumber":
            with mod.open(pdf_path) as pdf:
                return "\n".join((p.extract_text(layout=True) or "") for p in pdf.pages)
        if mod_name == "fitz":
            doc = mod.open(pdf_path)
            return "\n".join(page.get_text("text") for page in doc)
        reader = mod.PdfReader(str(pdf_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    sys.exit("Error: No PDF reader found. Install Poppler (`brew install poppler`) or `pip install pypdf`.")


def is_chord_only_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    tokens = stripped.split()
    chord_count = 0
    for tok in tokens:
        if tok in ("|", "/", "-", "–", "x2", "x3", "x4", "(x2)", "(x3)", "(x4)"):
            continue
        if CHORD_TOKEN_RE.match(tok):
            chord_count += 1
        else:
            return False
    return chord_count > 0


def merge_chord_and_lyric_line(chord_line: str, lyric_line: str) -> str:
    """Merge a chords-above-lyrics line into inline [Chord] format using column positions."""
    matches = []
    for m in re.finditer(r"\S+", chord_line):
        tok = m.group(0)
        cm = CHORD_TOKEN_RE.match(tok)
        if cm:
            matches.append((m.start(), f"[{cm.group(1)}]"))

    if not matches:
        return lyric_line

    # Pad lyric line if chords extend past the end of the text
    buf = lyric_line
    max_pos = max(pos for pos, _ in matches)
    if len(buf) < max_pos:
        buf = buf.ljust(max_pos)

    # Insert from right to left so earlier offsets remain valid
    for pos, tag in reversed(matches):
        buf = buf[:pos] + tag + buf[pos:]

    return buf.rstrip()


def bracket_chord_line(line: str) -> str:
    """Ensure chords on a standalone chord line are wrapped in [brackets]."""
    def repl(m: re.Match) -> str:
        tok = m.group(0)
        cm = CHORD_TOKEN_RE.match(tok)
        if cm:
            return f"[{cm.group(1)}]"
        return tok

    return re.sub(r"\S+", repl, line.strip())


def clean_lines(raw_text: str, keep_above: bool = False) -> tuple[list[str], dict]:
    """Parse raw PDF text into cleaned song lines and detected metadata."""
    meta: dict = {}
    # Normalize form-feeds and trailing whitespace
    raw_lines = [ln.rstrip() for ln in raw_text.replace("\f", "\n").splitlines()]

    # Detect key / capo / artist / title hints in first few lines
    for ln in raw_lines[:8]:
        s = ln.strip()
        if not s:
            continue
        m_art = re.search(r"artist\s*:\s*([^·|]+)", s, re.IGNORECASE)
        if m_art and "artist" not in meta:
            meta["artist"] = m_art.group(1).strip()
        m_key = re.search(r"key(?:\s+of)?\s*:?\s*([A-G][#b♯♭]?m?)\b", s, re.IGNORECASE)
        if m_key and "key" not in meta:
            meta["key"] = m_key.group(1).strip()
        m_capo = re.search(r"capo\s*:?\s*(\d+)", s, re.IGNORECASE)
        if m_capo and "capo" not in meta:
            meta["capo"] = int(m_capo.group(1))

    out: list[str] = []
    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        stripped = line.strip()

        if not stripped:
            if out and out[-1] != "":
                out.append("")
            i += 1
            continue

        # Normalize section headings like "Chorus:" or "[Verse 1]"
        sec = SECTION_RE.match(stripped)
        if sec:
            if out and out[-1] != "":
                out.append("")
            out.append(f"=== {sec.group(1).upper()} ===")
            i += 1
            continue

        # Handle chords-above-lyrics lines
        if is_chord_only_line(line) and not keep_above:
            next_line = raw_lines[i + 1] if i + 1 < len(raw_lines) else ""
            if next_line.strip() and not is_chord_only_line(next_line) and not SECTION_RE.match(next_line.strip()):
                out.append(merge_chord_and_lyric_line(line, next_line))
                i += 2
                continue
            else:
                out.append(bracket_chord_line(line))
                i += 1
                continue

        out.append(stripped)
        i += 1

    # Trim leading/trailing blank lines
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()

    return out, meta


def extract_chords(lines: list[str]) -> list[str]:
    found: list[str] = []
    for ln in lines:
        for m in INLINE_CHORD_RE.finditer(ln):
            c = m.group(1)
            if c not in found:
                found.append(c)
    return found


def infer_title_artist_from_filename(pdf_path: Path) -> tuple[str, str]:
    stem = pdf_path.stem.replace("_", " ").strip()
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        return left.strip(), right.strip()
    return stem, "Unknown"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "song"


def update_index(filename: str) -> None:
    if INDEX_FILE.exists():
        items = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    else:
        items = []
    if filename not in items:
        items.append(filename)
        INDEX_FILE.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")


def warn_unknown_chords(song_chords: list[str]) -> None:
    if not CHORDS_FILE.exists():
        return
    known = {c["name"] for c in json.loads(CHORDS_FILE.read_text(encoding="utf-8"))}
    missing = [c for c in song_chords if c not in known]
    if missing:
        print(f"  Note: chords not yet in chords.json: {', '.join(missing)}")


def git_push(files: list[Path], titles: list[str]) -> None:
    rel_files = [str(p.relative_to(REPO_ROOT)) for p in files]
    subprocess.run(["git", "-C", str(REPO_ROOT), "add", *rel_files], check=True)
    msg = f"Add song: {titles[0]}" if len(titles) == 1 else f"Add {len(titles)} songs from PDF"
    subprocess.run(["git", "-C", str(REPO_ROOT), "commit", "-m", msg], check=True)
    subprocess.run(["git", "-C", str(REPO_ROOT), "push", "origin", "main"], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert ukulele chord/lyric PDFs to JSON and push to GitHub.")
    parser.add_argument("pdfs", nargs="+", type=Path, help="Path(s) to PDF file(s)")
    parser.add_argument("--title", help="Override song title (single PDF)")
    parser.add_argument("--artist", help="Override artist name (single PDF)")
    parser.add_argument("--level", default="Easy", choices=["Beginner", "Easy", "Intermediate"], help="Difficulty level")
    parser.add_argument("--style", default="Chords", help="Style label (default: Chords)")
    parser.add_argument("--key", help="Override musical key (e.g. C, G, Am)")
    parser.add_argument("--capo", type=int, help="Override capo fret")
    parser.add_argument("--keep-above", action="store_true", help="Keep chords on separate lines above lyrics instead of merging inline")
    parser.add_argument("--no-push", action="store_true", help="Save JSON locally without committing/pushing to GitHub")
    parser.add_argument("--dry-run", action="store_true", help="Print generated JSON to stdout without writing files")
    args = parser.parse_args()

    SONGS_DIR.mkdir(parents=True, exist_ok=True)
    touched_files: list[Path] = []
    added_titles: list[str] = []

    for pdf_path in args.pdfs:
        if not pdf_path.exists():
            sys.exit(f"File not found: {pdf_path}")

        raw_text = extract_pdf_text(pdf_path)
        lines, detected = clean_lines(raw_text, keep_above=args.keep_above)
        file_title, file_artist = infer_title_artist_from_filename(pdf_path)

        title = args.title if (args.title and len(args.pdfs) == 1) else file_title
        artist = args.artist if (args.artist and len(args.pdfs) == 1) else detected.get("artist", file_artist)
        key = args.key or detected.get("key")
        capo = args.capo if args.capo is not None else detected.get("capo")
        chords = extract_chords(lines)

        desc_parts = []
        if key:
            desc_parts.append(f"Key of {key}")
        if capo:
            desc_parts.append(f"Capo {capo}")
        if chords:
            desc_parts.append("Chords: " + ", ".join(chords))
        desc = ". ".join(desc_parts) + ("." if desc_parts else "")

        slug = slugify(title)
        song_obj: dict = {
            "id": slug,
            "title": title,
            "artist": artist,
            "style": args.style,
            "level": args.level,
        }
        if key:
            song_obj["key"] = key
        if capo:
            song_obj["capo"] = capo
        if chords:
            song_obj["chords"] = chords
        song_obj["desc"] = desc
        song_obj["lines"] = lines

        if args.dry_run:
            print(json.dumps(song_obj, indent=2))
            continue

        out_file = SONGS_DIR / f"{slug}.json"
        out_file.write_text(json.dumps(song_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        update_index(out_file.name)
        touched_files.extend([out_file, INDEX_FILE])
        added_titles.append(title)
        print(f"Saved {out_file.relative_to(REPO_ROOT)} ({len(lines)} lines, {len(chords)} chords)")
        warn_unknown_chords(chords)

    if args.dry_run or args.no_push or not touched_files:
        return

    print("Committing and pushing to GitHub...")
    git_push(list(dict.fromkeys(touched_files)), added_titles)
    print("Done! Live on GitHub.")


if __name__ == "__main__":
    main()
