from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QMarginsF, QUrl
from PyQt6.QtCore import QSizeF
from PyQt6.QtGui import QFont, QPageLayout, QPageSize, QTextBlock, QTextDocument
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import QApplication
from pypdf import PdfReader, PdfWriter


DOC_FOLDER_NAMES = {"doc", "docs", "documentation"}
MARKDOWN_ENCODINGS = ("utf-8", "utf-8-sig", "utf-16", "cp1251")


@dataclass(frozen=True)
class GeneratedPdfFile:
    source_path: Path
    output_path: Path


@dataclass(frozen=True)
class ConversionError:
    source_path: Path
    message: str


@dataclass(frozen=True)
class FolderConversionResult:
    source_dir: Path
    output_dir: Path
    project_name: str
    generated_files: tuple[GeneratedPdfFile, ...]
    errors: tuple[ConversionError, ...]


@dataclass(frozen=True)
class OutlineItem:
    title: str
    level: int
    page_number: int


def default_output_root() -> Path:
    return Path(__file__).resolve().parents[3] / "output" / "GeneratedPDFFromMD"


def derive_project_name(source_dir: Path) -> str:
    folder = source_dir.resolve()
    if folder.name.lower() in DOC_FOLDER_NAMES and folder.parent.name:
        return normalize_project_name(folder.parent.name, fallback="project")
    return normalize_project_name(folder.name, fallback="docs")


def normalize_project_name(value: str, *, fallback: str = "docs") -> str:
    return _safe_name(value, fallback=fallback)


def convert_markdown_folder(
    source_dir: Path,
    *,
    output_root: Path | None = None,
    project_name: str | None = None,
) -> FolderConversionResult:
    resolved_source_dir = source_dir.expanduser().resolve()
    if not resolved_source_dir.exists():
        raise FileNotFoundError(f"Source folder does not exist: {resolved_source_dir}")
    if not resolved_source_dir.is_dir():
        raise NotADirectoryError(f"Source path is not a folder: {resolved_source_dir}")

    markdown_files = sorted(
        path
        for path in resolved_source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".md"
    )
    if not markdown_files:
        raise ValueError(f"No Markdown files were found in: {resolved_source_dir}")

    resolved_output_root = (output_root or default_output_root()).expanduser().resolve()
    resolved_project_name = normalize_project_name(
        project_name or derive_project_name(resolved_source_dir),
        fallback="docs",
    )
    batch_output_dir = resolved_output_root / resolved_project_name

    generated_files: list[GeneratedPdfFile] = []
    errors: list[ConversionError] = []

    app = QApplication.instance() or QApplication([])
    _ = app

    for markdown_file in markdown_files:
        relative_pdf_path = markdown_file.relative_to(resolved_source_dir).with_suffix(".pdf")
        output_pdf_path = batch_output_dir / relative_pdf_path

        try:
            output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
            convert_markdown_file(markdown_file, output_pdf_path)
            generated_files.append(
                GeneratedPdfFile(source_path=markdown_file, output_path=output_pdf_path)
            )
        except Exception as exc:
            errors.append(ConversionError(source_path=markdown_file, message=str(exc)))

    return FolderConversionResult(
        source_dir=resolved_source_dir,
        output_dir=batch_output_dir,
        project_name=resolved_project_name,
        generated_files=tuple(generated_files),
        errors=tuple(errors),
    )


def convert_markdown_file(source_path: Path, output_path: Path) -> None:
    markdown_text = _read_markdown_text(source_path)
    document = _build_document(source_path, markdown_text)
    printer = _build_printer(output_path, source_path.stem)
    _apply_page_size(document, printer)
    outline_items = _collect_outline_items(document)
    document.print(printer)

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"PDF was not created for {source_path.name}")

    if outline_items:
        _write_pdf_outline(output_path, outline_items)


def _build_base_url(folder: Path) -> QUrl:
    folder_text = folder.resolve().as_posix()
    if not folder_text.endswith("/"):
        folder_text = f"{folder_text}/"
    return QUrl.fromLocalFile(folder_text)


def _read_markdown_text(source_path: Path) -> str:
    for encoding in MARKDOWN_ENCODINGS:
        try:
            return source_path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return source_path.read_text(encoding="utf-8", errors="replace")


def _build_document(source_path: Path, markdown_text: str) -> QTextDocument:
    document = QTextDocument()
    document.setDefaultFont(QFont("Segoe UI", 10))
    document.setDocumentMargin(24)
    document.setMetaInformation(
        QTextDocument.MetaInformation.DocumentTitle,
        source_path.stem,
    )
    document.setBaseUrl(_build_base_url(source_path.parent))
    document.setMarkdown(
        markdown_text,
        QTextDocument.MarkdownFeature.MarkdownDialectGitHub,
    )
    return document


def _build_printer(output_path: Path, doc_name: str) -> QPrinter:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(output_path))
    printer.setDocName(doc_name)
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageMargins(QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter)
    return printer


def _apply_page_size(document: QTextDocument, printer: QPrinter) -> None:
    paint_rect = printer.pageLayout().paintRectPoints()
    document.setPageSize(QSizeF(paint_rect.width(), paint_rect.height()))


def _collect_outline_items(document: QTextDocument) -> tuple[OutlineItem, ...]:
    layout = document.documentLayout()
    if layout is None:
        return ()

    page_height = document.pageSize().height()
    total_pages = max(document.pageCount(), 1)
    if page_height <= 0:
        return ()

    outline_items: list[OutlineItem] = []
    block = document.begin()
    while block.isValid():
        item = _outline_item_from_block(block, layout, page_height, total_pages)
        if item is not None:
            outline_items.append(item)
        block = block.next()

    return tuple(outline_items)


def _outline_item_from_block(
    block: QTextBlock,
    layout,
    page_height: float,
    total_pages: int,
) -> OutlineItem | None:
    heading_level = block.blockFormat().headingLevel()
    title = block.text().strip()
    if heading_level <= 0 or not title:
        return None

    block_rect = layout.blockBoundingRect(block)
    page_number = int(block_rect.top() // page_height)
    page_number = max(0, min(page_number, total_pages - 1))
    return OutlineItem(title=title, level=heading_level, page_number=page_number)


def _write_pdf_outline(output_path: Path, outline_items: tuple[OutlineItem, ...]) -> None:
    reader = PdfReader(str(output_path))
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)

    parent_stack: list[object] = []
    for item in outline_items:
        while len(parent_stack) >= item.level:
            parent_stack.pop()

        parent = parent_stack[-1] if parent_stack else None
        node = writer.add_outline_item(
            title=item.title,
            page_number=item.page_number,
            parent=parent,
            bold=item.level == 1,
        )
        parent_stack.append(node)

    temp_output_path = output_path.with_name(f"{output_path.stem}.outline_tmp{output_path.suffix}")
    with temp_output_path.open("wb") as handle:
        writer.write(handle)
    temp_output_path.replace(output_path)


def _safe_name(value: str, *, fallback: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in "._-" else "_" for char in value).strip("._-")
    return cleaned or fallback
