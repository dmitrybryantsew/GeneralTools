from __future__ import annotations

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
from app.plugin_base import ScriptPlugin
from app.plugins.pdf_book_slicer.slicer import get_page_count, slice_pdf_book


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
            page_count = get_page_count(pdf_path)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Cannot read PDF:\n{exc}")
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

        try:
            result = slice_pdf_book(
                self._pdf_path,
                start_page=start,
                end_page=end,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Slice Failed", f"Failed to generate output PDF:\n{exc}")
            return

        self.status_label.setText(f"Saved: {result.output_path}")
        QMessageBox.information(self, "Done", f"Created:\n{result.output_path}")


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="pdf_book_slicer",
        name="PDF Book Slicer",
        description="Select a PDF and extract a page range to output/<bookName>/<range>/. CLI: python -m app.plugins.pdf_book_slicer.cli <pdf> --start N --end M",
        create_widget=PdfBookSlicerWidget,
    )
