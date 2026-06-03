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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugins.markdown_docs_to_pdf.converter import (
    FolderConversionResult,
    convert_markdown_folder,
    default_output_root,
    derive_project_name,
    normalize_project_name,
)


class MarkdownDocsToPdfWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        source_row = QHBoxLayout()
        self.source_input = QLineEdit()
        self.source_input.setPlaceholderText(r"E:\Games\UnityGames\TowerDefence\docs")
        browse_button = QPushButton("Browse")
        browse_button.clicked.connect(self._browse_source_folder)
        source_row.addWidget(self.source_input, stretch=1)
        source_row.addWidget(browse_button)
        form.addRow("Docs Folder:", source_row)

        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Auto-derived from the selected docs folder")
        self.project_name_input.textChanged.connect(self._refresh_output_preview)
        form.addRow("Project Name:", self.project_name_input)

        self.output_root_label = QLabel(str(default_output_root()))
        self.output_root_label.setWordWrap(True)
        form.addRow("Output Root:", self.output_root_label)

        self.output_preview_label = QLabel("Choose a folder to preview the generated output path.")
        self.output_preview_label.setWordWrap(True)
        form.addRow("Final Output:", self.output_preview_label)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        convert_button = QPushButton("Convert Folder")
        convert_button.setObjectName("primaryButton")
        convert_button.clicked.connect(self._convert_folder)
        button_row.addWidget(convert_button)

        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(self._clear)
        button_row.addWidget(clear_button)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel(
            "Recursively converts every .md file and mirrors the docs structure under "
            "output/GeneratedPDFFromMD/<project>/. Markdown headings become PDF bookmarks."
        )
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setPlaceholderText("Conversion summary")
        main_layout.addWidget(self.result_text, stretch=1)

        self.source_input.textChanged.connect(self._on_source_changed)

    def _browse_source_folder(self) -> None:
        selected_folder = QFileDialog.getExistingDirectory(
            self,
            "Select Markdown Docs Folder",
            self.source_input.text().strip() or str(Path.cwd()),
        )
        if not selected_folder:
            return

        self.source_input.setText(selected_folder)
        self.project_name_input.setText(derive_project_name(Path(selected_folder)))

    def _on_source_changed(self) -> None:
        self._refresh_output_preview()

    def _refresh_output_preview(self) -> None:
        source_text = self.source_input.text().strip()
        if not source_text:
            self.output_preview_label.setText("Choose a folder to preview the generated output path.")
            return

        source_dir = Path(source_text)
        project_name = normalize_project_name(
            self.project_name_input.text().strip() or derive_project_name(source_dir)
        )
        preview_path = default_output_root() / project_name
        self.output_preview_label.setText(str(preview_path))

    def _clear(self) -> None:
        self.source_input.clear()
        self.project_name_input.clear()
        self.result_text.clear()
        self.output_preview_label.setText("Choose a folder to preview the generated output path.")
        self.status_label.setText(
            "Recursively converts every .md file and mirrors the docs structure under "
            "output/GeneratedPDFFromMD/<project>/. Markdown headings become PDF bookmarks."
        )

    def _convert_folder(self) -> None:
        source_text = self.source_input.text().strip()
        if not source_text:
            QMessageBox.warning(self, "Missing Folder", "Please choose a docs folder first.")
            return

        try:
            result = convert_markdown_folder(
                Path(source_text),
                project_name=self.project_name_input.text().strip() or None,
            )
        except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot Convert", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Conversion Failed", str(exc))
            return

        self.result_text.setPlainText(_format_summary(result))
        if result.errors:
            self.status_label.setText(
                f"Generated {len(result.generated_files)} PDF(s) with "
                f"{len(result.errors)} failure(s). Output: {result.output_dir}"
            )
            QMessageBox.warning(
                self,
                "Completed With Errors",
                self.status_label.text(),
            )
            return

        self.status_label.setText(
            f"Generated {len(result.generated_files)} PDF(s). Output: {result.output_dir}"
        )
        QMessageBox.information(self, "Done", self.status_label.text())


def _format_summary(result: FolderConversionResult) -> str:
    lines = [
        f"Source: {result.source_dir}",
        f"Output: {result.output_dir}",
        f"Project Name: {result.project_name}",
        f"Generated PDFs: {len(result.generated_files)}",
        f"Failed Files: {len(result.errors)}",
        "",
        "Created Files:",
    ]

    if result.generated_files:
        lines.extend(str(item.output_path) for item in result.generated_files)
    else:
        lines.append("No PDFs were generated.")

    if result.errors:
        lines.extend(["", "Errors:"])
        lines.extend(f"{item.source_path}: {item.message}" for item in result.errors)

    return "\n".join(lines)


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="markdown_docs_to_pdf",
        name="Markdown Docs To PDF",
        description=(
            "Convert every Markdown file in a docs folder into PDFs under "
            "output/GeneratedPDFFromMD/<project>/ while preserving subfolders and heading bookmarks."
        ),
        create_widget=MarkdownDocsToPdfWidget,
    )
