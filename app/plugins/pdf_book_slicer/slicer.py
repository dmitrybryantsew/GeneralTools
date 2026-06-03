from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader, PdfWriter


@dataclass(frozen=True)
class SliceResult:
    source_path: Path
    output_path: Path
    start_page: int
    end_page: int
    page_count: int
    output_format: str


@dataclass(frozen=True)
class OutlineEntry:
    title: str
    level: int
    page_number: int


@dataclass(frozen=True)
class OutlineSliceTarget:
    title: str
    level: int
    start_page: int
    end_page: int


@dataclass(frozen=True)
class OutlineCollectionResult:
    output_path: Path
    item_count: int
    start_page: int
    end_page: int
    first_title: str
    last_title: str
    output_format: str


@dataclass(frozen=True)
class OutlineExportResult:
    source_path: Path
    output_path: Path
    entry_count: int
    output_format: str


def default_output_root() -> Path:
    return Path(__file__).resolve().parents[3] / "output"


def get_page_count(pdf_path: Path) -> int:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    if not resolved_pdf_path.exists():
        raise FileNotFoundError(f"PDF file does not exist: {resolved_pdf_path}")
    if resolved_pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Source file is not a PDF: {resolved_pdf_path}")

    reader = PdfReader(str(resolved_pdf_path))
    page_count = len(reader.pages)
    if page_count == 0:
        raise ValueError(f"Selected PDF has no pages: {resolved_pdf_path}")
    return page_count


def slice_pdf_book(
    pdf_path: Path,
    *,
    start_page: int,
    end_page: int,
    output_root: Path | None = None,
    output_path: Path | None = None,
    output_format: str = "pdf",
) -> SliceResult:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    page_count = get_page_count(resolved_pdf_path)

    if start_page < 1:
        raise ValueError("Start page must be >= 1.")
    if end_page < 1:
        raise ValueError("End page must be >= 1.")
    if start_page > end_page:
        raise ValueError("Start page must be <= end page.")
    if end_page > page_count:
        raise ValueError(f"End page exceeds page count ({page_count}).")

    range_dir = f"{start_page}-{end_page}"
    book_name = safe_name(resolved_pdf_path.stem)
    resolved_output_path = _build_single_output_path(
        output_root=output_root,
        output_path=output_path,
        book_name=book_name,
        range_dir=range_dir,
        output_format=output_format,
    )

    _write_page_range(
        resolved_pdf_path,
        start_page=start_page,
        end_page=end_page,
        output_path=resolved_output_path,
        output_format=output_format,
    )

    return SliceResult(
        source_path=resolved_pdf_path,
        output_path=resolved_output_path,
        start_page=start_page,
        end_page=end_page,
        page_count=page_count,
        output_format=output_format,
    )


def list_outline_entries(
    pdf_path: Path,
    *,
    level: int | None = None,
    title_pattern: str | None = None,
) -> tuple[OutlineEntry, ...]:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    reader = PdfReader(str(resolved_pdf_path))
    matcher = re.compile(title_pattern) if title_pattern else None

    entries = tuple(_walk_outline_entries(reader, reader.outline))
    filtered: list[OutlineEntry] = []
    for entry in entries:
        if level is not None and entry.level != level:
            continue
        if matcher is not None and matcher.search(entry.title) is None:
            continue
        filtered.append(entry)
    return tuple(filtered)


def build_outline_slice_targets(
    pdf_path: Path,
    *,
    level: int = 0,
    title_pattern: str | None = None,
) -> tuple[OutlineSliceTarget, ...]:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    page_count = get_page_count(resolved_pdf_path)
    entries = list_outline_entries(
        resolved_pdf_path,
        level=level,
        title_pattern=title_pattern,
    )
    if not entries:
        raise ValueError("No outline entries matched the requested filters.")

    targets: list[OutlineSliceTarget] = []
    for index, entry in enumerate(entries):
        next_start_page = entries[index + 1].page_number if index + 1 < len(entries) else page_count + 1
        end_page = max(entry.page_number, next_start_page - 1)
        targets.append(
            OutlineSliceTarget(
                title=entry.title,
                level=entry.level,
                start_page=entry.page_number,
                end_page=end_page,
            )
        )
    return tuple(targets)


def slice_outline_collections(
    pdf_path: Path,
    *,
    group_count: int,
    level: int = 0,
    title_pattern: str | None = None,
    output_root: Path | None = None,
    output_format: str = "pdf",
) -> tuple[OutlineCollectionResult, ...]:
    if group_count < 1:
        raise ValueError("Group count must be >= 1.")

    resolved_pdf_path = pdf_path.expanduser().resolve()
    targets = build_outline_slice_targets(
        resolved_pdf_path,
        level=level,
        title_pattern=title_pattern,
    )
    if group_count > len(targets):
        raise ValueError(
            f"Group count ({group_count}) exceeds matching outline item count ({len(targets)})."
        )

    resolved_output_root = (output_root or default_output_root()).expanduser().resolve()
    book_name = safe_name(resolved_pdf_path.stem)
    collection_root = resolved_output_root / book_name / f"outline_groups_{group_count}"
    collection_root.mkdir(parents=True, exist_ok=True)

    results: list[OutlineCollectionResult] = []
    start_index = 0
    for group_index, size in enumerate(_distribute_evenly(len(targets), group_count), start=1):
        group_targets = targets[start_index:start_index + size]
        start_index += size

        group_start_page = group_targets[0].start_page
        group_end_page = group_targets[-1].end_page
        chapter_range = f"{group_targets[0].title}__to__{group_targets[-1].title}"
        safe_range = safe_name(chapter_range)
        output_path = collection_root / (
            f"{group_index:02d}_of_{group_count}_{safe_range}_{group_start_page}-{group_end_page}.{output_format}"
        )
        _write_page_range(
            resolved_pdf_path,
            start_page=group_start_page,
            end_page=group_end_page,
            output_path=output_path,
            output_format=output_format,
        )
        results.append(
            OutlineCollectionResult(
                output_path=output_path,
                item_count=len(group_targets),
                start_page=group_start_page,
                end_page=group_end_page,
                first_title=group_targets[0].title,
                last_title=group_targets[-1].title,
                output_format=output_format,
            )
        )
    return tuple(results)


def export_outline(
    pdf_path: Path,
    *,
    output_root: Path | None = None,
    output_path: Path | None = None,
    level: int | None = None,
    title_pattern: str | None = None,
    output_format: str = "txt",
) -> OutlineExportResult:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    entries = list_outline_entries(
        resolved_pdf_path,
        level=level,
        title_pattern=title_pattern,
    )
    book_name = safe_name(resolved_pdf_path.stem)
    resolved_output_path = _build_outline_output_path(
        output_root=output_root,
        output_path=output_path,
        book_name=book_name,
        output_format=output_format,
    )
    lines = [
        f"Source: {resolved_pdf_path}",
        f"Outline Entries: {len(entries)}",
    ]
    if level is not None:
        lines.append(f"Level Filter: {level}")
    if title_pattern:
        lines.append(f"Title Filter: {title_pattern}")
    lines.append("")

    for entry in entries:
        indent = "  " * entry.level
        lines.append(f"{indent}L{entry.level} P{entry.page_number}: {entry.title}")

    outline_text = "\n".join(lines).rstrip() + "\n"
    _write_outline_export(
        outline_text,
        output_path=resolved_output_path,
        output_format=output_format,
    )

    return OutlineExportResult(
        source_path=resolved_pdf_path,
        output_path=resolved_output_path,
        entry_count=len(entries),
        output_format=output_format,
    )


def _walk_outline_entries(reader: PdfReader, items, level: int = 0):
    for item in items:
        if isinstance(item, list):
            yield from _walk_outline_entries(reader, item, level + 1)
            continue

        try:
            page_number = reader.get_destination_page_number(item) + 1
        except Exception:
            continue

        title = getattr(item, "title", str(item)).strip()
        if not title:
            continue

        yield OutlineEntry(title=title, level=level, page_number=page_number)


def _distribute_evenly(item_count: int, group_count: int) -> tuple[int, ...]:
    base = item_count // group_count
    remainder = item_count % group_count
    return tuple(base + (1 if index < remainder else 0) for index in range(group_count))


def _build_single_output_path(
    *,
    output_root: Path | None,
    output_path: Path | None,
    book_name: str,
    range_dir: str,
    output_format: str,
) -> Path:
    if output_path is not None:
        resolved_output_path = output_path.expanduser().resolve()
        if resolved_output_path.suffix.lower() != f".{output_format}":
            resolved_output_path = resolved_output_path.with_suffix(f".{output_format}")
        return resolved_output_path

    resolved_output_root = (output_root or default_output_root()).expanduser().resolve()
    output_dir = resolved_output_root / book_name / range_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / f"{book_name}_{range_dir}.{output_format}"


def _build_outline_output_path(
    *,
    output_root: Path | None,
    output_path: Path | None,
    book_name: str,
    output_format: str,
) -> Path:
    if output_path is not None:
        resolved_output_path = output_path.expanduser().resolve()
        if resolved_output_path.suffix.lower() != f".{output_format}":
            resolved_output_path = resolved_output_path.with_suffix(f".{output_format}")
        return resolved_output_path

    resolved_output_root = (output_root or default_output_root()).expanduser().resolve()
    output_dir = resolved_output_root / book_name
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / f"{book_name}_outline.{output_format}"


def _write_page_range(
    pdf_path: Path,
    *,
    start_page: int,
    end_page: int,
    output_path: Path,
    output_format: str,
) -> None:
    if output_format == "pdf":
        _write_page_range_pdf(
            pdf_path,
            start_page=start_page,
            end_page=end_page,
            output_path=output_path,
        )
        return
    if output_format == "txt":
        _write_page_range_text(
            pdf_path,
            start_page=start_page,
            end_page=end_page,
            output_path=output_path,
        )
        return
    raise ValueError(f"Unsupported output format: {output_format}")


def _write_page_range_pdf(
    pdf_path: Path,
    *,
    start_page: int,
    end_page: int,
    output_path: Path,
) -> None:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(resolved_pdf_path))
    writer = PdfWriter()
    for index in range(start_page - 1, end_page):
        writer.add_page(reader.pages[index])

    with output_path.open("wb") as handle:
        writer.write(handle)


def _write_page_range_text(
    pdf_path: Path,
    *,
    start_page: int,
    end_page: int,
    output_path: Path,
) -> None:
    resolved_pdf_path = pdf_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(resolved_pdf_path))
    parts: list[str] = []
    for index in range(start_page - 1, end_page):
        page_number = index + 1
        text = reader.pages[index].extract_text() or ""
        if parts:
            parts.append("")
        parts.append(f"=== Page {page_number} ===")
        parts.append(text.rstrip())

    output_path.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")


def _write_outline_export(
    outline_text: str,
    *,
    output_path: Path,
    output_format: str,
) -> None:
    if output_format == "txt":
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(outline_text, encoding="utf-8")
        return
    if output_format == "pdf":
        _write_outline_pdf(
            outline_text,
            output_path=output_path,
        )
        return
    raise ValueError(f"Unsupported outline export format: {output_format}")


def _write_outline_pdf(
    outline_text: str,
    *,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_simple_text_pdf(
        outline_text,
        output_path=output_path,
        title=output_path.stem,
    )


def _write_simple_text_pdf(
    text: str,
    *,
    output_path: Path,
    title: str,
) -> None:
    page_width = 595
    page_height = 842
    margin_left = 52
    margin_top = 52
    font_size = 10
    line_height = 12
    lines_per_page = max(1, int((page_height - (margin_top * 2)) // line_height))

    lines = text.rstrip().splitlines()
    if not lines:
        lines = [""]
    pages = [
        lines[index:index + lines_per_page]
        for index in range(0, len(lines), lines_per_page)
    ]

    objects: list[bytes] = []

    def add_object(data: str | bytes) -> int:
        payload = data.encode("latin-1") if isinstance(data, str) else data
        objects.append(payload)
        return len(objects)

    font_object = add_object("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    pages_object_index = len(objects) + 1
    content_object_ids: list[int] = []
    page_object_ids: list[int] = []

    for page_lines in pages:
        content_stream = _build_pdf_text_stream(
            page_lines,
            margin_left=margin_left,
            page_height=page_height,
            margin_top=margin_top,
            font_size=font_size,
            line_height=line_height,
        )
        content_object_ids.append(
            add_object(
                (
                    f"<< /Length {len(content_stream)} >>\nstream\n".encode("latin-1")
                    + content_stream
                    + b"\nendstream"
                )
            )
        )
        page_object_ids.append(
            add_object(
                (
                    f"<< /Type /Page /Parent {pages_object_index} 0 R "
                    f"/MediaBox [0 0 {page_width} {page_height}] "
                    f"/Resources << /Font << /F1 {font_object} 0 R >> >> "
                    f"/Contents {content_object_ids[-1]} 0 R >>"
                )
            )
        )

    kids = " ".join(f"{page_id} 0 R" for page_id in page_object_ids)
    add_object(f"<< /Type /Pages /Count {len(page_object_ids)} /Kids [{kids}] >>")
    catalog_object = add_object(f"<< /Type /Catalog /Pages {pages_object_index} 0 R >>")
    info_object = add_object(f"<< /Title ({_escape_pdf_text(title)}) >>")

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, payload in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("latin-1"))
        pdf.extend(payload)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_object} 0 R /Info {info_object} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )

    output_path.write_bytes(bytes(pdf))


def _build_pdf_text_stream(
    lines: list[str],
    *,
    margin_left: int,
    page_height: int,
    margin_top: int,
    font_size: int,
    line_height: int,
) -> bytes:
    start_y = page_height - margin_top
    commands = [f"BT /F1 {font_size} Tf {margin_left} {start_y} Td"]
    first = True
    for line in lines:
        if first:
            first = False
        else:
            commands.append(f"0 -{line_height} Td")
        commands.append(f"({_escape_pdf_text(line)}) Tj")
    commands.append("ET")
    return "\n".join(commands).encode("latin-1", errors="replace")


def _escape_pdf_text(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return "".join(char if ord(char) < 256 else "?" for char in escaped)


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
    return cleaned or "book"
