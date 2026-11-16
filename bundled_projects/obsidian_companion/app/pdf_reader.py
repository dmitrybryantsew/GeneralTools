"""PDF reading for external books (outside the Obsidian vault).

Provides page-accurate text extraction and outline (bookmark) parsing for
PDFs reachable on disk. All entry points take an absolute path; callers
(main.py endpoints) are responsible for allowlist enforcement.

Built on pypdf — the same library used by the ``pdf_book_slicer`` tool.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class PdfOutlineEntry:
    title: str
    level: int
    page_number: int  # 1-based


@dataclass(frozen=True)
class PdfChapterRange:
    title: str
    level: int
    start_page: int  # 1-based inclusive
    end_page: int  # 1-based inclusive


@dataclass(frozen=True)
class PdfPageText:
    page_number: int  # 1-based
    text: str


def _resolve(pdf_path: str | Path) -> Path:
    resolved = Path(pdf_path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"PDF file does not exist: {resolved}")
    if resolved.suffix.lower() != ".pdf":
        raise ValueError(f"Source file is not a PDF: {resolved}")
    return resolved


def _open_reader(pdf_path: str | Path) -> PdfReader:
    reader = PdfReader(str(_resolve(pdf_path)))
    if len(reader.pages) == 0:
        raise ValueError(f"Selected PDF has no pages: {pdf_path}")
    return reader


def get_page_count(pdf_path: str | Path) -> int:
    return len(_open_reader(pdf_path).pages)


def list_pdfs(root_path: str | Path, *, max_results: int = 500) -> list[dict]:
    """List ``*.pdf`` files under an allowlisted root, newest first.

    Returns relative paths (POSIX style) so the plugin can pass them back
    joined with the root.
    """
    root = Path(root_path).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Root is not a directory: {root}")

    results: list[dict] = []
    for path in sorted(root.rglob("*.pdf")):
        if len(results) >= max_results:
            break
        try:
            stat = path.stat()
        except OSError:
            continue
        results.append(
            {
                "relativePath": path.relative_to(root).as_posix(),
                "bytes": stat.st_size,
                "modifiedAt": stat.st_mtime,
            }
        )

    results.sort(key=lambda item: item["modifiedAt"], reverse=True)
    return results


def read_outline(pdf_path: str | Path) -> list[PdfOutlineEntry]:
    """Read the embedded outline (bookmarks) with 1-based page numbers.

    Falls back to an empty list when the PDF has no outline.
    """
    reader = _open_reader(pdf_path)

    def _walk(items, level: int, out: list[PdfOutlineEntry]) -> None:
        for item in items:
            if isinstance(item, list):
                _walk(item, level + 1, out)
                continue
            title = (item.title or "").strip()
            if not title:
                continue
            try:
                page_idx = reader.get_destination_page_number(item)
            except Exception:
                continue
            out.append(PdfOutlineEntry(title=title, level=level, page_number=page_idx + 1))

    entries: list[PdfOutlineEntry] = []
    try:
        outline = reader.outline
    except Exception:
        outline = None
    if outline:
        _walk(outline, 0, entries)
    return entries


def build_chapter_ranges(pdf_path: str | Path) -> list[PdfChapterRange]:
    """Convert outline entries into contiguous [start, end] page ranges.

    Each chapter ends where the next same-or-shaller-level entry begins;
    the last chapter runs to the end of the book.
    """
    entries = read_outline(pdf_path)
    page_count = get_page_count(pdf_path)
    if not entries:
        return []

    ranges: list[PdfChapterRange] = []
    for index, entry in enumerate(entries):
        start = entry.page_number
        end = page_count
        for later in entries[index + 1 :]:
            if later.level <= entry.level:
                end = max(later.page_number - 1, start)
                break
        ranges.append(
            PdfChapterRange(
                title=entry.title,
                level=entry.level,
                start_page=start,
                end_page=end,
            )
        )
    return ranges


def extract_pages(
    pdf_path: str | Path,
    *,
    start_page: int,
    end_page: int,
) -> list[PdfPageText]:
    """Extract text for a 1-based inclusive page range."""
    reader = _open_reader(pdf_path)
    page_count = len(reader.pages)
    if start_page < 1:
        raise ValueError("Start page must be >= 1.")
    if end_page < 1:
        raise ValueError("End page must be >= 1.")
    if start_page > end_page:
        raise ValueError("Start page must be <= end page.")
    if end_page > page_count:
        raise ValueError(f"End page exceeds page count ({page_count}).")

    pages: list[PdfPageText] = []
    for page_number in range(start_page, end_page + 1):
        try:
            page = reader.pages[page_number - 1]
            try:
                raw = page.extract_text(extraction_mode="layout") or ""
            except Exception:
                raw = page.extract_text() or ""
        except Exception:
            raw = ""
        pages.append(PdfPageText(page_number=page_number, text=_clean_page_text(raw)))
    return pages


def split_pages_into_paragraphs(
    pdf_path: str | Path,
    *,
    start_page: int,
    end_page: int,
) -> list[dict]:
    """Extract pages and split each into paragraphs.

    Returns ``[{"page": int, "paragraphIndex": int, "text": str}]``.
    """
    paragraphs: list[dict] = []
    for page in extract_pages(pdf_path, start_page=start_page, end_page=end_page):
        for paragraph_index, paragraph in enumerate(_split_paragraphs(page.text)):
            paragraphs.append(
                {
                    "page": page.page_number,
                    "paragraphIndex": paragraph_index,
                    "text": paragraph,
                }
            )
    return paragraphs


def _split_paragraphs(text: str) -> list[str]:
    paragraphs = [chunk.strip() for chunk in re.split(r"\n\s*\n", text)]
    return [p for p in paragraphs if p]


def _clean_page_text(text: str) -> str:
    # Normalize runaway horizontal whitespace but keep line structure —
    # paragraph splitting depends on blank-line boundaries.
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    return cleaned.strip()
