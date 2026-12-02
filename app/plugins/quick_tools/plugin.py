from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugins.quick_tools.manager import (
    DEFAULT_MERMAID_PROJECT_PATH,
    QuickTool,
    QuickToolsManager,
)


class ToolDialog(QDialog):
    def __init__(self, tool: Optional[QuickTool] = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tool = tool
        self.setWindowTitle("Edit Tool" if tool else "Add Custom Quick Tool")
        self.resize(540, 360)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit(tool.name if tool else "")
        self.name_input.setPlaceholderText("Tool display name")
        form.addRow("Tool Name:", self.name_input)

        self.category_input = QLineEdit(tool.category if tool else "General")
        self.category_input.setPlaceholderText("Category or group")
        form.addRow("Category:", self.category_input)

        self.desc_input = QLineEdit(tool.description if tool else "")
        self.desc_input.setPlaceholderText("Short description")
        form.addRow("Description:", self.desc_input)

        target_row = QHBoxLayout()
        self.target_input = QLineEdit(tool.target_path if tool else "")
        self.target_input.setPlaceholderText("Path to .exe, .py, or script")
        browse_file_btn = QPushButton("File...")
        browse_file_btn.clicked.connect(self._browse_file)
        browse_dir_btn = QPushButton("Folder...")
        browse_dir_btn.clicked.connect(self._browse_dir)
        target_row.addWidget(self.target_input, stretch=1)
        target_row.addWidget(browse_file_btn)
        target_row.addWidget(browse_dir_btn)
        form.addRow("Target Path:", target_row)

        cwd_row = QHBoxLayout()
        self.cwd_input = QLineEdit(tool.working_dir if tool else "")
        self.cwd_input.setPlaceholderText("Optional working directory")
        browse_cwd_btn = QPushButton("Browse...")
        browse_cwd_btn.clicked.connect(self._browse_cwd)
        cwd_row.addWidget(self.cwd_input, stretch=1)
        cwd_row.addWidget(browse_cwd_btn)
        form.addRow("Working Dir:", cwd_row)

        self.args_input = QLineEdit(tool.default_args if tool else "")
        self.args_input.setPlaceholderText("Default arguments string")
        form.addRow("Default Args:", self.args_input)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["gui", "console", "both"])
        if tool:
            self.mode_combo.setCurrentText(tool.launch_mode)
        form.addRow("Launch Mode:", self.mode_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Executable or Script",
            self.target_input.text().strip() or str(Path.cwd()),
            "Executables & Scripts (*.exe *.bat *.cmd *.py *.ps1);;All Files (*.*)",
        )
        if file_path:
            self.target_input.setText(file_path)
            if not self.name_input.text().strip():
                self.name_input.setText(Path(file_path).stem.replace("_", " ").title())
            if not self.cwd_input.text().strip():
                self.cwd_input.setText(str(Path(file_path).parent))

    def _browse_dir(self) -> None:
        dir_path = QFileDialog.getExistingDirectory(
            self, "Select Tool Folder", self.target_input.text().strip() or str(Path.cwd())
        )
        if dir_path:
            self.target_input.setText(dir_path)

    def _browse_cwd(self) -> None:
        dir_path = QFileDialog.getExistingDirectory(
            self, "Select Working Directory", self.cwd_input.text().strip() or str(Path.cwd())
        )
        if dir_path:
            self.cwd_input.setText(dir_path)

    def _on_accept(self) -> None:
        if not self.name_input.text().strip():
            QMessageBox.warning(self, "Missing Name", "Please enter a tool name.")
            return
        if not self.target_input.text().strip():
            QMessageBox.warning(self, "Missing Target", "Please select a target executable or path.")
            return
        self.accept()

    def get_data(self) -> dict:
        return {
            "name": self.name_input.text().strip(),
            "category": self.category_input.text().strip(),
            "description": self.desc_input.text().strip(),
            "target_path": self.target_input.text().strip(),
            "working_dir": self.cwd_input.text().strip(),
            "default_args": self.args_input.text().strip(),
            "launch_mode": self.mode_combo.currentText(),
        }


class QuickToolsWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.manager = QuickToolsManager()
        self._process = QProcess(self)
        self._process.readyReadStandardOutput.connect(self._on_stdout)
        self._process.readyReadStandardError.connect(self._on_stderr)
        self._process.finished.connect(self._on_process_finished)

        self._tools: List[QuickTool] = []
        self._displayed_tools: List[QuickTool] = []

        main_layout = QVBoxLayout(self)

        self.tabs = QTabWidget()
        self.mermaid_tab = QWidget()
        self.custom_tools_tab = QWidget()

        self._build_mermaid_tab()
        self._build_custom_tools_tab()

        self.tabs.addTab(self.mermaid_tab, "Mermaid Diagram Exporter")
        self.tabs.addTab(self.custom_tools_tab, "All Tools / Library")
        main_layout.addWidget(self.tabs)

        self.reload_tools()

    # ---------------- Mermaid Tab ----------------
    def _build_mermaid_tab(self) -> None:
        layout = QVBoxLayout(self.mermaid_tab)

        # Hero / Banner
        banner_box = QGroupBox("Mermaid Diagram Exporter (.NET 9 + Roslyn)")
        banner_layout = QVBoxLayout(banner_box)

        desc_label = QLabel(
            "Scans C# source code and generates interactive Mermaid class diagrams with Roslyn.\n"
            f"Project Location: {DEFAULT_MERMAID_PROJECT_PATH}"
        )
        desc_label.setObjectName("mutedText")
        desc_label.setWordWrap(True)
        banner_layout.addWidget(desc_label)

        action_row = QHBoxLayout()
        self.launch_mermaid_gui_btn = QPushButton("🚀 Launch Avalonia GUI")
        self.launch_mermaid_gui_btn.setObjectName("primaryButton")
        self.launch_mermaid_gui_btn.clicked.connect(self._launch_mermaid_gui)
        action_row.addWidget(self.launch_mermaid_gui_btn)

        self.open_mermaid_dir_btn = QPushButton("📁 Open Project Folder")
        self.open_mermaid_dir_btn.clicked.connect(self._open_mermaid_folder)
        action_row.addWidget(self.open_mermaid_dir_btn)

        action_row.addStretch()
        banner_layout.addLayout(action_row)
        layout.addWidget(banner_box)

        # CLI Runner Group
        cli_box = QGroupBox("C# Class Diagram Generator (CLI Runner)")
        cli_layout = QVBoxLayout(cli_box)
        form = QFormLayout()

        # Input source folder
        src_row = QHBoxLayout()
        self.mermaid_src_input = QLineEdit(str(DEFAULT_MERMAID_PROJECT_PATH / "src" / "MermaidDiagramExporter"))
        src_browse = QPushButton("Browse...")
        src_browse.clicked.connect(self._browse_mermaid_src)
        src_row.addWidget(self.mermaid_src_input, stretch=1)
        src_row.addWidget(src_browse)
        form.addRow("C# Source Folder:", src_row)

        # Output folder
        out_row = QHBoxLayout()
        self.mermaid_out_input = QLineEdit(str(Path(__file__).resolve().parents[3] / "output" / "mermaid_diagrams"))
        out_browse = QPushButton("Browse...")
        out_browse.clicked.connect(self._browse_mermaid_out)
        out_row.addWidget(self.mermaid_out_input, stretch=1)
        out_row.addWidget(out_browse)
        form.addRow("Output Directory:", out_row)

        # Options row
        opt_layout = QHBoxLayout()
        self.mermaid_format_combo = QComboBox()
        self.mermaid_format_combo.addItems(["md", "mmd", "both"])
        opt_layout.addWidget(QLabel("Format:"))
        opt_layout.addWidget(self.mermaid_format_combo)

        self.mermaid_max_members_spin = QSpinBox()
        self.mermaid_max_members_spin.setRange(0, 500)
        self.mermaid_max_members_spin.setValue(0)
        self.mermaid_max_members_spin.setSpecialValueText("Unlimited")
        opt_layout.addWidget(QLabel("Max Members:"))
        opt_layout.addWidget(self.mermaid_max_members_spin)
        opt_layout.addStretch()
        form.addRow("Options:", opt_layout)

        # Flags checkboxes
        flags_row1 = QHBoxLayout()
        self.cb_no_fields = QCheckBox("Exclude Fields (--no-fields)")
        self.cb_no_props = QCheckBox("Exclude Properties (--no-properties)")
        self.cb_no_methods = QCheckBox("Exclude Methods (--no-methods)")
        flags_row1.addWidget(self.cb_no_fields)
        flags_row1.addWidget(self.cb_no_props)
        flags_row1.addWidget(self.cb_no_methods)
        flags_row1.addStretch()
        form.addRow("Exclusions:", flags_row1)

        flags_row2 = QHBoxLayout()
        self.cb_no_interfaces = QCheckBox("Exclude Interfaces (--no-interfaces)")
        self.cb_no_associations = QCheckBox("Exclude Associations (--no-associations)")
        self.cb_open_after = QCheckBox("Open file after export (--open)")
        flags_row2.addWidget(self.cb_no_interfaces)
        flags_row2.addWidget(self.cb_no_associations)
        flags_row2.addWidget(self.cb_open_after)
        flags_row2.addStretch()
        form.addRow("", flags_row2)

        cli_layout.addLayout(form)

        # Execute buttons
        run_row = QHBoxLayout()
        self.mermaid_run_btn = QPushButton("▶ Generate Diagram")
        self.mermaid_run_btn.setObjectName("primaryButton")
        self.mermaid_run_btn.clicked.connect(self._run_mermaid_cli)
        run_row.addWidget(self.mermaid_run_btn)

        self.mermaid_stop_btn = QPushButton("⏹ Stop")
        self.mermaid_stop_btn.setEnabled(False)
        self.mermaid_stop_btn.clicked.connect(self._stop_process)
        run_row.addWidget(self.mermaid_stop_btn)

        self.mermaid_open_out_btn = QPushButton("📂 Open Output Folder")
        self.mermaid_open_out_btn.clicked.connect(self._open_mermaid_output_folder)
        run_row.addWidget(self.mermaid_open_out_btn)

        self.mermaid_split_btn = QPushButton("✂️ Split for Chat (Max 10 Docs)")
        self.mermaid_split_btn.clicked.connect(self._split_mermaid_for_chat)
        run_row.addWidget(self.mermaid_split_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(lambda: self.mermaid_log.clear())
        run_row.addWidget(clear_btn)
        run_row.addStretch()
        cli_layout.addLayout(run_row)

        # Log viewer
        self.mermaid_log = QTextEdit()
        self.mermaid_log.setReadOnly(True)
        self.mermaid_log.setPlaceholderText("Exporter console output will appear here...")
        cli_layout.addWidget(self.mermaid_log, stretch=1)

        layout.addWidget(cli_box, stretch=1)

    def _browse_mermaid_src(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select C# Source Folder", self.mermaid_src_input.text().strip() or str(Path.cwd())
        )
        if chosen:
            self.mermaid_src_input.setText(chosen)

    def _browse_mermaid_out(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Output Directory", self.mermaid_out_input.text().strip() or str(Path.cwd())
        )
        if chosen:
            self.mermaid_out_input.setText(chosen)

    def _launch_mermaid_gui(self) -> None:
        tool = self.manager.get_tool("mermaid_diagram_exporter")
        if not tool:
            QMessageBox.critical(self, "Error", "Mermaid Diagram Exporter tool definition not found.")
            return

        try:
            self.manager.launch_tool(tool, for_gui=True, detached=True)
            self._log_mermaid("Launched Mermaid Diagram Exporter Avalonia GUI.")
        except Exception as exc:
            QMessageBox.critical(self, "Launch Error", f"Failed to launch Mermaid GUI: {exc}")

    def _open_mermaid_folder(self) -> None:
        path = DEFAULT_MERMAID_PROJECT_PATH
        if path.exists():
            os.startfile(str(path))
        else:
            QMessageBox.warning(self, "Path Not Found", f"Project folder not found: {path}")

    def _open_mermaid_output_folder(self) -> None:
        out_path = Path(self.mermaid_out_input.text().strip())
        out_path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(out_path))

    def _split_mermaid_for_chat(self) -> None:
        out_dir = Path(self.mermaid_out_input.text().strip())
        if not out_dir.exists():
            QMessageBox.warning(self, "Folder Missing", f"Output directory not found: {out_dir}")
            return

        candidates = [
            f for f in out_dir.glob("*.md")
            if not f.name.startswith("00_INDEX") and "_chat_chunks" not in str(f)
        ]
        if not candidates:
            QMessageBox.warning(
                self,
                "No Diagram Found",
                f"No markdown diagram (.md) found in {out_dir}.\nPlease click 'Generate Diagram' first.",
            )
            return

        target_file = candidates[0]
        chunks_out = out_dir / f"{target_file.stem}_chat_chunks"

        from app.plugins.quick_access.file_splitter import FileSplitter

        try:
            summary = FileSplitter.split_file(
                source_path=target_file,
                output_dir=chunks_out,
                max_chunks=8,
                mode="mermaid",
                create_index=True,
            )
            self._log_mermaid(
                f"\n[Split for Chat Completed]\n"
                f"Sliced '{target_file.name}' into {len(summary.chunks)} chunks in:\n{summary.output_dir}\n"
                f"Manifest index: {summary.index_file.name if summary.index_file else 'None'}"
            )
            os.startfile(str(summary.output_dir))
        except Exception as exc:
            QMessageBox.critical(self, "Split Error", f"Failed to split diagram: {exc}")

    def _run_mermaid_cli(self) -> None:
        src = self.mermaid_src_input.text().strip()
        if not src or not Path(src).exists():
            QMessageBox.warning(self, "Invalid Source", "Please select a valid C# source folder.")
            return

        tool = self.manager.get_tool("mermaid_diagram_exporter")
        if not tool:
            QMessageBox.critical(self, "Error", "Tool definition not found.")
            return

        out = self.mermaid_out_input.text().strip()
        Path(out).mkdir(parents=True, exist_ok=True)

        args = [src, "-o", out, "--format", self.mermaid_format_combo.currentText()]
        if self.cb_no_fields.isChecked():
            args.append("--no-fields")
        if self.cb_no_props.isChecked():
            args.append("--no-properties")
        if self.cb_no_methods.isChecked():
            args.append("--no-methods")
        if self.cb_no_interfaces.isChecked():
            args.append("--no-interfaces")
        if self.cb_no_associations.isChecked():
            args.append("--no-associations")
        if self.cb_open_after.isChecked():
            args.append("--open")
        max_m = self.mermaid_max_members_spin.value()
        if max_m > 0:
            args.extend(["--max-members", str(max_m)])

        cmd, extra_args, cwd = self.manager.resolve_tool_invocation(tool, for_gui=False, extra_args=args)

        self.mermaid_log.append(f"\n--- Running: {cmd} {' '.join(extra_args)} ---")
        if cwd:
            self._process.setWorkingDirectory(cwd)
        self._process.start(cmd, extra_args)

        self.mermaid_run_btn.setEnabled(False)
        self.mermaid_stop_btn.setEnabled(True)

    def _log_mermaid(self, text: str) -> None:
        self.mermaid_log.append(text)
        self.mermaid_log.moveCursor(QTextCursor.MoveOperation.End)

    # ---------------- Custom Tools Tab ----------------
    def _build_custom_tools_tab(self) -> None:
        layout = QVBoxLayout(self.custom_tools_tab)

        # Toolbar
        toolbar = QHBoxLayout()
        self.add_tool_btn = QPushButton("➕ Add Tool")
        self.add_tool_btn.setObjectName("primaryButton")
        self.add_tool_btn.clicked.connect(self._add_tool_dialog)
        toolbar.addWidget(self.add_tool_btn)

        self.run_gui_btn = QPushButton("🚀 Launch (GUI)")
        self.run_gui_btn.clicked.connect(self._run_selected_gui)
        toolbar.addWidget(self.run_gui_btn)

        self.run_cli_btn = QPushButton("▶ Run (Console)")
        self.run_cli_btn.clicked.connect(self._run_selected_console)
        toolbar.addWidget(self.run_cli_btn)

        self.edit_tool_btn = QPushButton("✏️ Edit")
        self.edit_tool_btn.clicked.connect(self._edit_selected_dialog)
        toolbar.addWidget(self.edit_tool_btn)

        self.delete_tool_btn = QPushButton("🗑️ Delete")
        self.delete_tool_btn.clicked.connect(self._delete_selected_tool)
        toolbar.addWidget(self.delete_tool_btn)

        toolbar.addStretch()

        self.refresh_tools_btn = QPushButton("Refresh")
        self.refresh_tools_btn.clicked.connect(self.reload_tools)
        toolbar.addWidget(self.refresh_tools_btn)
        layout.addLayout(toolbar)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Name", "Category", "Mode", "Status", "Target Path"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemDoubleClicked.connect(lambda _: self._run_selected_gui())
        layout.addWidget(self.table, stretch=2)

        # Bottom Runner Details / Console
        details_box = QGroupBox("Tool Runner Console & Custom Arguments")
        details_layout = QVBoxLayout(details_box)

        args_row = QHBoxLayout()
        args_row.addWidget(QLabel("Arguments:"))
        self.custom_args_input = QLineEdit()
        self.custom_args_input.setPlaceholderText("Optional extra arguments for selected tool...")
        args_row.addWidget(self.custom_args_input, stretch=1)
        details_layout.addLayout(args_row)

        self.console_log = QTextEdit()
        self.console_log.setReadOnly(True)
        self.console_log.setPlaceholderText("Command output will appear here...")
        details_layout.addWidget(self.console_log, stretch=1)
        layout.addWidget(details_box, stretch=3)

    def reload_tools(self) -> None:
        self._tools = self.manager.load_tools()
        self.table.setRowCount(len(self._tools))
        for row, tool in enumerate(self._tools):
            name_item = QTableWidgetItem(tool.name)
            name_item.setData(Qt.ItemDataRole.UserRole, tool.id)

            cat_item = QTableWidgetItem(tool.category)
            mode_item = QTableWidgetItem(tool.launch_mode)

            exists = tool.target_exists()
            status_item = QTableWidgetItem("✓ Ready" if exists else "✗ Missing")
            if not exists:
                status_item.setForeground(Qt.GlobalColor.red)

            target_item = QTableWidgetItem(tool.target_path)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, cat_item)
            self.table.setItem(row, 2, mode_item)
            self.table.setItem(row, 3, status_item)
            self.table.setItem(row, 4, target_item)

        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)

    def _get_selected_tool(self) -> Optional[QuickTool]:
        row = self.table.currentRow()
        if 0 <= row < len(self._tools):
            return self._tools[row]
        return None

    def _add_tool_dialog(self) -> None:
        dialog = ToolDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            self.manager.add_tool(
                name=data["name"],
                target_path=data["target_path"],
                description=data["description"],
                category=data["category"],
                working_dir=data["working_dir"],
                default_args=data["default_args"],
                launch_mode=data["launch_mode"],
            )
            self.reload_tools()

    def _edit_selected_dialog(self) -> None:
        tool = self._get_selected_tool()
        if not tool:
            QMessageBox.information(self, "No Selection", "Please select a tool to edit.")
            return

        dialog = ToolDialog(tool=tool, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            self.manager.edit_tool(
                tool.id,
                name=data["name"],
                target_path=data["target_path"],
                description=data["description"],
                category=data["category"],
                working_dir=data["working_dir"],
                default_args=data["default_args"],
                launch_mode=data["launch_mode"],
            )
            self.reload_tools()

    def _delete_selected_tool(self) -> None:
        tool = self._get_selected_tool()
        if not tool:
            QMessageBox.information(self, "No Selection", "Please select a tool to delete.")
            return

        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Remove tool '{tool.name}' from Quick Tools?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.manager.delete_tool(tool.id)
            self.reload_tools()

    def _run_selected_gui(self) -> None:
        tool = self._get_selected_tool()
        if not tool:
            QMessageBox.information(self, "No Selection", "Please select a tool first.")
            return

        if tool.tool_type == "mermaid":
            self.tabs.setCurrentIndex(0)
            self._launch_mermaid_gui()
            return

        try:
            extra_args = self.custom_args_input.text().strip().split() if self.custom_args_input.text().strip() else []
            self.manager.launch_tool(tool, for_gui=True, extra_args=extra_args, detached=True)
            self.console_log.append(f"Launched {tool.name} in GUI mode.")
        except Exception as exc:
            QMessageBox.critical(self, "Execution Error", f"Failed to run tool: {exc}")

    def _run_selected_console(self) -> None:
        tool = self._get_selected_tool()
        if not tool:
            QMessageBox.information(self, "No Selection", "Please select a tool first.")
            return

        if tool.tool_type == "mermaid":
            self.tabs.setCurrentIndex(0)
            return

        extra_args = self.custom_args_input.text().strip().split() if self.custom_args_input.text().strip() else []
        cmd, tool_args, cwd = self.manager.resolve_tool_invocation(tool, for_gui=False, extra_args=extra_args)

        self.console_log.append(f"\n--- Running: {cmd} {' '.join(tool_args)} ---")
        if cwd:
            self._process.setWorkingDirectory(cwd)
        self._process.start(cmd, tool_args)

    # ---------------- Process Callbacks ----------------
    def _on_stdout(self) -> None:
        raw = self._process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        if self.tabs.currentIndex() == 0:
            self.mermaid_log.append(raw)
        else:
            self.console_log.append(raw)

    def _on_stderr(self) -> None:
        raw = self._process.readAllStandardError().data().decode("utf-8", errors="replace")
        if self.tabs.currentIndex() == 0:
            self.mermaid_log.append(raw)
        else:
            self.console_log.append(raw)

    def _on_process_finished(self, exit_code: int) -> None:
        msg = f"\n[Process completed with exit code {exit_code}]"
        if self.tabs.currentIndex() == 0:
            self.mermaid_log.append(msg)
            self.mermaid_run_btn.setEnabled(True)
            self.mermaid_stop_btn.setEnabled(False)
        else:
            self.console_log.append(msg)

    def _stop_process(self) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="quick_tools",
        name="Quick Tools",
        description="Target custom executables, scripts, and CLI utilities, featuring MermaidDiagramExporter GUI & CLI",
        create_widget=QuickToolsWidget,
    )
