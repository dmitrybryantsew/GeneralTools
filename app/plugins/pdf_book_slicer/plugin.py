from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from pypdf import PdfReader, PdfWriter

from app.plugin_base import ScriptPlugin


class PdfBookSlicerWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._pdf_path: Path | None = None
        self._page_count = 0

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setReadOnly(True)
        browse_btn = QPushButton("Select PDF")
        browse_btn.clicked.connect(self.select_pdf)
        path_layout.addWidget(self.path_input, stretch=1)
        path_layout.addWidget(browse_btn)
        form.addRow("Book File:", path_layout)

        self.start_page = QSpinBox()
        self.start_page.setMinimum(1)
        self.start_page.setMaximum(1)
        form.addRow("Start Page:", self.start_page)

        self.end_page = QSpinBox()
        self.end_page.setMinimum(1)
        self.end_page.setMaximum(1)
        form.addRow("End Page:", self.end_page)

        self.page_info = QLabel("No PDF selected")
        form.addRow("Info:", self.page_info)

        main_layout.addLayout(form)

        run_button = QPushButton("Slice PDF")
        run_button.clicked.connect(self.slice_pdf)
        main_layout.addWidget(run_button)

        self.status_label = QLabel("")
        main_layout.addWidget(self.status_label)
        main_layout.addStretch()

    def select_pdf(self) -> None:
        selected_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select PDF Book",
            str(Path.cwd()),
            "PDF files (*.pdf)",
        )
        if not selected_file:
            return

        pdf_path = Path(selected_file)
        try:
            reader = PdfReader(str(pdf_path))
            page_count = len(reader.pages)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Cannot read PDF:\n{exc}")
            return

        if page_count == 0:
            QMessageBox.warning(self, "Invalid PDF", "Selected PDF has no pages.")
            return

        self._pdf_path = pdf_path
        self._page_count = page_count
        self.path_input.setText(str(pdf_path))
        self.start_page.setMaximum(page_count)
        self.end_page.setMaximum(page_count)
        self.start_page.setValue(1)
        self.end_page.setValue(page_count)
        self.page_info.setText(f"Pages: {page_count}")
        self.status_label.setText("")

    def slice_pdf(self) -> None:
        if self._pdf_path is None:
            QMessageBox.warning(self, "No PDF", "Select a PDF first.")
            return

        start = self.start_page.value()
        end = self.end_page.value()
        if start > end:
            QMessageBox.warning(self, "Invalid Range", "Start page must be <= end page.")
            return
        if end > self._page_count:
            QMessageBox.warning(self, "Invalid Range", "Range exceeds page count.")
            return

        range_dir = f"{start}-{end}"
        book_name = _safe_name(self._pdf_path.stem)
        project_root = Path(__file__).resolve().parents[3]
        output_dir = project_root / "output" / book_name / range_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"{book_name}_{range_dir}.pdf"

        try:
            reader = PdfReader(str(self._pdf_path))
            writer = PdfWriter()
            for index in range(start - 1, end):
                writer.add_page(reader.pages[index])

            with output_file.open("wb") as f:
                writer.write(f)
        except Exception as exc:
            QMessageBox.critical(self, "Slice Failed", f"Failed to generate output PDF:\n{exc}")
            return

        self.status_label.setText(f"Saved: {output_file}")
        QMessageBox.information(self, "Done", f"Created:\n{output_file}")


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
    return cleaned or "book"


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="pdf_book_slicer",
        name="PDF Book Slicer",
        description="Select a PDF and extract a page range to output/<bookName>/<range>/.",
        create_widget=PdfBookSlicerWidget,
    )

