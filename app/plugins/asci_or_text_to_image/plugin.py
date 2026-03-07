from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path
from typing import Any

from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


DEFAULT_PROJECT_PATH = Path(r"E:\Programming\PythonProjects\AsciOrTextToImage")


class AsciiOrTextToImageWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._functions: dict[str, Any] = {}
        self._field_widgets: dict[str, QWidget] = {}

        main_layout = QVBoxLayout(self)

        path_row = QHBoxLayout()
        self.project_path_input = QLineEdit(str(DEFAULT_PROJECT_PATH))
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_project)
        load_btn = QPushButton("Load Templates")
        load_btn.clicked.connect(self.load_templates)
        path_row.addWidget(self.project_path_input, stretch=1)
        path_row.addWidget(browse_btn)
        path_row.addWidget(load_btn)
        main_layout.addWidget(QLabel("External project path"))
        main_layout.addLayout(path_row)

        top_form = QFormLayout()
        self.template_combo = QComboBox()
        self.template_combo.currentTextChanged.connect(self._rebuild_dynamic_form)
        top_form.addRow("Template", self.template_combo)

        self.output_name_input = QLineEdit()
        self.output_name_input.setPlaceholderText("Optional override, e.g. my_card.png")
        top_form.addRow("Output File", self.output_name_input)
        main_layout.addLayout(top_form)

        self.dynamic_form = QFormLayout()
        dynamic_host = QWidget()
        dynamic_host.setLayout(self.dynamic_form)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(dynamic_host)
        main_layout.addWidget(scroll, stretch=1)

        button_row = QHBoxLayout()
        self.generate_btn = QPushButton("Generate Image")
        self.generate_btn.setObjectName("primaryButton")
        self.generate_btn.clicked.connect(self.generate_image)
        button_row.addWidget(self.generate_btn)

        self.open_folder_btn = QPushButton("Open Project Folder")
        self.open_folder_btn.clicked.connect(self.open_project_folder)
        button_row.addWidget(self.open_folder_btn)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel("Load templates from the external project.")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

        self.load_templates()

    def _browse_project(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select AsciOrTextToImage Project",
            self.project_path_input.text().strip() or str(DEFAULT_PROJECT_PATH),
        )
        if selected:
            self.project_path_input.setText(selected)

    def load_templates(self) -> None:
        project_path = Path(self.project_path_input.text().strip())
        module_path = project_path / "main.py"
        if not module_path.exists():
            QMessageBox.warning(self, "Missing main.py", f"File not found:\n{module_path}")
            return

        external_site_packages = project_path / "venv" / "Lib" / "site-packages"
        if external_site_packages.exists():
            site_packages_str = str(external_site_packages)
            if site_packages_str not in sys.path:
                sys.path.insert(0, site_packages_str)

        spec = importlib.util.spec_from_file_location("asci_or_text_to_image_external", module_path)
        if spec is None or spec.loader is None:
            QMessageBox.critical(self, "Load Failed", f"Could not load module:\n{module_path}")
            return

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        functions: dict[str, Any] = {}
        for name, value in inspect.getmembers(module, inspect.isfunction):
            if name.startswith("create_") and value.__module__ == module.__name__:
                functions[name] = value

        if not functions:
            QMessageBox.warning(self, "No templates", "No create_* functions were found in the external project.")
            return

        current = self.template_combo.currentText()
        self._functions = dict(sorted(functions.items()))
        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        self.template_combo.addItems(list(self._functions.keys()))
        if current and current in self._functions:
            self.template_combo.setCurrentText(current)
        self.template_combo.blockSignals(False)
        self._rebuild_dynamic_form()
        self.status_label.setText(f"Loaded {len(self._functions)} template functions from {project_path}")

    def _clear_form(self) -> None:
        while self.dynamic_form.rowCount():
            self.dynamic_form.removeRow(0)
        self._field_widgets.clear()

    def _rebuild_dynamic_form(self) -> None:
        self._clear_form()
        function = self._selected_function()
        if function is None:
            return

        for name, parameter in inspect.signature(function).parameters.items():
            if parameter.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
                continue
            default = None if parameter.default is inspect.Parameter.empty else parameter.default
            widget = self._build_editor(name, default)
            self._field_widgets[name] = widget
            self.dynamic_form.addRow(self._pretty_name(name), widget)

    def _build_editor(self, name: str, default: Any) -> QWidget:
        if isinstance(default, int):
            widget = QSpinBox()
            widget.setRange(1, 20000)
            widget.setValue(default)
            return widget

        text_value = "" if default is None else str(default)
        if isinstance(default, str) and ("\n" in default or len(text_value) > 60):
            widget = QTextEdit()
            widget.setPlainText(text_value)
            widget.setMinimumHeight(90)
            return widget

        widget = QLineEdit()
        widget.setText(text_value)
        if name == "output_path":
            widget.setPlaceholderText("Relative paths are resolved inside the external project")
        return widget

    def _selected_function(self):
        return self._functions.get(self.template_combo.currentText())

    def _collect_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        for name, widget in self._field_widgets.items():
            if isinstance(widget, QSpinBox):
                kwargs[name] = widget.value()
            elif isinstance(widget, QTextEdit):
                kwargs[name] = widget.toPlainText()
            elif isinstance(widget, QLineEdit):
                kwargs[name] = widget.text()

        output_override = self.output_name_input.text().strip()
        if output_override:
            kwargs["output_path"] = output_override
        return kwargs

    def generate_image(self) -> None:
        function = self._selected_function()
        if function is None:
            QMessageBox.warning(self, "No Template", "Load templates and select one first.")
            return

        project_path = Path(self.project_path_input.text().strip())
        if not project_path.exists():
            QMessageBox.warning(self, "Invalid Path", f"Project folder not found:\n{project_path}")
            return

        kwargs = self._collect_kwargs()
        output_path = kwargs.get("output_path")
        if isinstance(output_path, str) and output_path and not Path(output_path).is_absolute():
            kwargs["output_path"] = str(project_path / output_path)

        try:
            function(**kwargs)
        except Exception as exc:
            QMessageBox.critical(self, "Generation Failed", f"{type(exc).__name__}: {exc}")
            return

        final_output = kwargs.get("output_path", "(function default)")
        self.status_label.setText(f"Generated with {function.__name__}: {final_output}")
        QMessageBox.information(self, "Done", f"Image generated:\n{final_output}")

    def open_project_folder(self) -> None:
        project_path = Path(self.project_path_input.text().strip())
        if not project_path.exists():
            QMessageBox.warning(self, "Invalid Path", f"Project folder not found:\n{project_path}")
            return

        import os

        os.startfile(str(project_path))

    @staticmethod
    def _pretty_name(name: str) -> str:
        return name.replace("_", " ").title()


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="asci_or_text_to_image",
        name="Ascii Or Text To Image",
        description=(
            "Embedded wrapper around E:\\Programming\\PythonProjects\\AsciOrTextToImage "
            "so you can generate image cards from this main app."
        ),
        create_widget=AsciiOrTextToImageWidget,
    )
