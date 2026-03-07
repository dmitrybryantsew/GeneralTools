from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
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


class GoogleDriveAiConversationToTextWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._formatted_output = ""

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        input_row = QHBoxLayout()
        self.input_path = QLineEdit()
        self.input_path.setPlaceholderText("Select exported Gemini / Google AI JSON file")
        input_browse = QPushButton("Browse")
        input_browse.clicked.connect(self._browse_input)
        input_row.addWidget(self.input_path, stretch=1)
        input_row.addWidget(input_browse)
        form.addRow("Input JSON:", input_row)

        output_row = QHBoxLayout()
        self.output_path = QLineEdit()
        self.output_path.setPlaceholderText("Optional output .txt path")
        output_browse = QPushButton("Save As")
        output_browse.clicked.connect(self._browse_output)
        output_row.addWidget(self.output_path, stretch=1)
        output_row.addWidget(output_browse)
        form.addRow("Output TXT:", output_row)

        self.include_thoughts = QCheckBox("Include model thought blocks if present")
        form.addRow("Options:", self.include_thoughts)
        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.preview_button = QPushButton("Preview")
        self.preview_button.setObjectName("primaryButton")
        self.preview_button.clicked.connect(self.preview_output)
        button_row.addWidget(self.preview_button)

        self.export_button = QPushButton("Export TXT")
        self.export_button.clicked.connect(self.export_output)
        button_row.addWidget(self.export_button)

        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self._clear_all)
        button_row.addWidget(self.clear_button)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel("Load a Google AI/Gemini conversation JSON to preview and export it.")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText("Formatted conversation preview")
        main_layout.addWidget(self.preview_text, stretch=1)

    def _browse_input(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Conversation JSON",
            str(Path.cwd()),
            "JSON files (*.json);;All files (*.*)",
        )
        if selected:
            self.input_path.setText(selected)
            if not self.output_path.text().strip():
                self.output_path.setText(str(Path(selected).with_suffix(".txt")))

    def _browse_output(self) -> None:
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Save Formatted Text",
            self.output_path.text().strip() or str(Path.cwd() / "formatted_conversation.txt"),
            "Text files (*.txt)",
        )
        if selected:
            self.output_path.setText(selected)

    def _clear_all(self) -> None:
        self.input_path.clear()
        self.output_path.clear()
        self.preview_text.clear()
        self.status_label.setText("Load a Google AI/Gemini conversation JSON to preview and export it.")
        self._formatted_output = ""

    def preview_output(self) -> None:
        source = self._load_json()
        if source is None:
            return

        self._formatted_output = format_gemini_json(
            source,
            include_thoughts=self.include_thoughts.isChecked(),
        )
        self.preview_text.setPlainText(self._formatted_output)
        self.status_label.setText("Preview generated.")

    def export_output(self) -> None:
        if not self._formatted_output:
            self.preview_output()
            if not self._formatted_output:
                return

        output_path_text = self.output_path.text().strip()
        if not output_path_text:
            QMessageBox.warning(self, "Missing Output", "Please choose an output .txt path.")
            return

        output_path = Path(output_path_text)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(self._formatted_output, encoding="utf-8")
        self.status_label.setText(f"Exported: {output_path}")
        QMessageBox.information(self, "Done", f"Formatted text saved to:\n{output_path}")

    def _load_json(self) -> dict | None:
        input_path_text = self.input_path.text().strip()
        if not input_path_text:
            QMessageBox.warning(self, "Missing Input", "Please select an input JSON file.")
            return None

        input_path = Path(input_path_text)
        if not input_path.exists():
            QMessageBox.warning(self, "Missing File", f"Input file not found:\n{input_path}")
            return None

        try:
            return json.loads(input_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            QMessageBox.critical(self, "Invalid JSON", f"Failed to parse JSON:\n{exc}")
        except OSError as exc:
            QMessageBox.critical(self, "Read Failed", f"Could not read file:\n{exc}")
        return None


def format_gemini_json(json_data: dict, include_thoughts: bool = False) -> str:
    chunks = json_data.get("chunkedPrompt", {}).get("chunks", [])
    if not isinstance(chunks, list):
        return ""

    formatted_blocks: list[str] = []
    for chunk in chunks:
        role = str(chunk.get("role", "")).lower()
        text = chunk.get("text", "")

        if role == "user":
            if text:
                formatted_blocks.append(f"#### User\n{text.strip()}\n")
            continue

        if role == "model":
            thoughts: list[str] = []
            final_parts: list[str] = []

            for part in chunk.get("parts", []):
                part_text = str(part.get("text", "")).strip()
                if not part_text:
                    continue
                is_thought = bool(part.get("thought", False) or part.get("isThought", False))
                if is_thought:
                    thoughts.append(part_text)
                else:
                    final_parts.append(part_text)

            full_response = "\n".join(final_parts).strip()
            if not full_response and isinstance(text, str):
                full_response = text.strip()

            if include_thoughts and thoughts:
                formatted_blocks.append(f"#### Model Thought\n" + "\n\n".join(thoughts) + "\n")

            if full_response:
                formatted_blocks.append(f"#### Model\n{full_response}\n")
            continue

        if text:
            role_name = role.title() if role else "Unknown"
            formatted_blocks.append(f"#### {role_name}\n{str(text).strip()}\n")

    return "\n".join(block for block in formatted_blocks if block).strip() + "\n"


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="google_drive_ai_conversation_to_text",
        name="Google Drive AI Conversation To Text",
        description=(
            "Convert exported Gemini / Google AI conversation JSON into readable "
            "role-based text with preview and TXT export."
        ),
        create_widget=GoogleDriveAiConversationToTextWidget,
    )

