"""Tests for the PDF reading module and /pdf/* endpoints."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from app.main import app

client = TestClient(app)


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    """Create a 5-page PDF with an outline (bookmarks)."""
    writer = PdfWriter()
    for page_number in range(1, 6):
        writer.add_blank_page(width=612, height=792)

    # pypdf cannot easily inject extractable text into blank pages, so this
    # PDF exercises outline/geometry paths. Text extraction is covered by
    # test_extract_pages_returns_empty_for_blank_pages.
    writer.add_outline_item("Chapter 1", 0)
    writer.add_outline_item("Chapter 2", 2)
    child = writer.add_outline_item("Chapter 2.1", 3)
    writer.add_outline_item("Chapter 3", 4)

    pdf_path = tmp_path / "book.pdf"
    with pdf_path.open("wb") as handle:
        writer.write(handle)
    return pdf_path


@pytest.fixture
def allowlisted_book_root(sample_pdf: Path):
    """A directory containing the sample PDF, added to the allowlist."""
    from app.allowlist import add_root

    root = sample_pdf.parent
    add_root("books", str(root))
    yield str(root)
    shutil.rmtree(root, ignore_errors=True)


class TestPdfListEndpoint:
    def test_blocked_without_allowlist(self, sample_pdf: Path):
        resp = client.post("/pdf/list", json={"path": str(sample_pdf.parent)})
        assert resp.status_code == 403

    def test_lists_pdfs_with_relative_paths(self, allowlisted_book_root):
        resp = client.post("/pdf/list", json={"path": allowlisted_book_root})
        assert resp.status_code == 200
        data = resp.json()
        assert data["root"] == allowlisted_book_root
        rel_paths = [f["relativePath"] for f in data["files"]]
        assert "book.pdf" in rel_paths

    def test_nonexistent_root_rejected(self, allowlisted_book_root):
        resp = client.post("/pdf/list", json={"path": str(Path(allowlisted_book_root) / "missing")})
        assert resp.status_code == 400


class TestPdfInfoEndpoint:
    def test_blocked_without_allowlist(self, sample_pdf: Path):
        resp = client.post("/pdf/info", json={"path": str(sample_pdf)})
        assert resp.status_code == 403

    def test_info_with_chapters(self, allowlisted_book_root, sample_pdf: Path):
        resp = client.post("/pdf/info", json={"path": str(sample_pdf)})
        assert resp.status_code == 200
        data = resp.json()
        assert data["pageCount"] == 5
        assert data["hasOutline"] is True
        titles = [c["title"] for c in data["chapters"]]
        assert titles == ["Chapter 1", "Chapter 2", "Chapter 2.1", "Chapter 3"]

        by_title = {c["title"]: c for c in data["chapters"]}
        assert by_title["Chapter 1"]["startPage"] == 1
        assert by_title["Chapter 1"]["endPage"] == 2  # next same-level starts p3
        assert by_title["Chapter 2"]["startPage"] == 3
        assert by_title["Chapter 2"]["endPage"] == 3  # "Chapter 2.1" is deeper (level 1)
        assert by_title["Chapter 2.1"]["startPage"] == 4
        assert by_title["Chapter 2.1"]["endPage"] == 4  # next same level = Chapter 3 (p5)
        assert by_title["Chapter 3"]["startPage"] == 5
        assert by_title["Chapter 3"]["endPage"] == 5  # last runs to book end

    def test_missing_file_404(self, allowlisted_book_root):
        resp = client.post("/pdf/info", json={"path": str(Path(allowlisted_book_root) / "nope.pdf")})
        assert resp.status_code == 404

    def test_non_pdf_rejected(self, allowlisted_book_root, tmp_path: Path):
        txt = tmp_path / "notes.txt"
        txt.write_text("not a pdf", encoding="utf-8")
        resp = client.post("/pdf/info", json={"path": str(txt)})
        assert resp.status_code == 400


class TestPdfTextEndpoint:
    def test_blocked_without_allowlist(self, sample_pdf: Path):
        resp = client.post(
            "/pdf/text",
            json={"path": str(sample_pdf), "startPage": 1, "endPage": 2},
        )
        assert resp.status_code == 403

    def test_extract_page_range(self, allowlisted_book_root, sample_pdf: Path):
        resp = client.post(
            "/pdf/text",
            json={"path": str(sample_pdf), "startPage": 2, "endPage": 4},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert [p["page"] for p in data["pages"]] == [2, 3, 4]
        assert all(p["text"] == "" for p in data["pages"])  # blank pages

    def test_invalid_range_rejected(self, allowlisted_book_root, sample_pdf: Path):
        resp = client.post(
            "/pdf/text",
            json={"path": str(sample_pdf), "startPage": 4, "endPage": 2},
        )
        assert resp.status_code == 400

        resp = client.post(
            "/pdf/text",
            json={"path": str(sample_pdf), "startPage": 1, "endPage": 99},
        )
        assert resp.status_code == 400

    def test_missing_file_404(self, allowlisted_book_root):
        resp = client.post(
            "/pdf/text",
            json={"path": str(Path(allowlisted_book_root) / "nope.pdf"), "startPage": 1, "endPage": 1},
        )
        assert resp.status_code == 404


class TestPdfReaderUnit:
    def test_get_page_count(self, sample_pdf: Path):
        from app.pdf_reader import get_page_count

        assert get_page_count(str(sample_pdf)) == 5

    def test_chapter_ranges_geometry(self, sample_pdf: Path):
        from app.pdf_reader import build_chapter_ranges

        ranges = build_chapter_ranges(str(sample_pdf))
        assert [(r.title, r.start_page, r.end_page) for r in ranges] == [
            ("Chapter 1", 1, 2),
            ("Chapter 2", 3, 3),
            ("Chapter 2.1", 4, 4),
            ("Chapter 3", 5, 5),
        ]

    def test_no_outline_returns_empty_chapters(self, tmp_path: Path):
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        pdf_path = tmp_path / "plain.pdf"
        with pdf_path.open("wb") as handle:
            writer.write(handle)

        from app.pdf_reader import build_chapter_ranges, read_outline

        assert read_outline(str(pdf_path)) == []
        assert build_chapter_ranges(str(pdf_path)) == []

    def test_paragraph_splitting_blank_pages(self, sample_pdf: Path):
        from app.pdf_reader import split_pages_into_paragraphs

        paragraphs = split_pages_into_paragraphs(str(sample_pdf), start_page=1, end_page=2)
        assert paragraphs == []

    def test_paragraph_splitting_text(self, tmp_path: Path):
        from app.pdf_reader import _split_paragraphs

        assert _split_paragraphs("Para one.\n\nPara two.\n\n\n   \nPara three.") == [
            "Para one.",
            "Para two.",
            "Para three.",
        ]

    def test_reader_rejects_nonexistent(self, tmp_path: Path):
        from app.pdf_reader import get_page_count

        with pytest.raises(FileNotFoundError):
            get_page_count(str(tmp_path / "missing.pdf"))

    def test_reader_rejects_non_pdf(self, tmp_path: Path):
        txt = tmp_path / "notes.txt"
        txt.write_text("x", encoding="utf-8")
        from app.pdf_reader import get_page_count

        with pytest.raises(ValueError):
            get_page_count(str(txt))


class TestStatusCapability:
    def test_status_reports_pdf_capability(self):
        resp = client.get("/status")
        assert resp.status_code == 200
        assert "pdf" in resp.json()["capabilities"]
