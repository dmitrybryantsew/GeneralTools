from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugins.quick_access.manager import QuickAccessFolder, QuickAccessManager


class AddFolderDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Quick Access Folder")
        self.resize(520, 260)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        path_row = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select or paste folder path...")
        self.path_input.textChanged.connect(self._on_path_changed)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        path_row.addWidget(self.path_input, stretch=1)
        path_row.addWidget(browse_btn)
        form.addRow("Folder Path:", path_row)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Display name (defaults to folder name)")
        form.addRow("Display Name:", self.name_input)

        self.group_input = QLineEdit()
        self.group_input.setPlaceholderText("Category or group (optional)")
        form.addRow("Group:", self.group_input)

        self.include_subfolders_cb = QCheckBox("Include subfolders into Quick Access")
        self.include_subfolders_cb.setChecked(True)
        self.include_subfolders_cb.toggled.connect(self._toggle_subfolder_options)
        form.addRow("Subfolders:", self.include_subfolders_cb)

        self.depth_spin = QSpinBox()
        self.depth_spin.setRange(1, 10)
        self.depth_spin.setValue(1)
        self.depth_spin.setSuffix(" level(s)")
        form.addRow("Scan Depth:", self.depth_spin)

        self.ignore_hidden_cb = QCheckBox("Skip hidden and build folders (.git, node_modules, bin, obj, etc.)")
        self.ignore_hidden_cb.setChecked(True)
        form.addRow("", self.ignore_hidden_cb)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Folder for Quick Access")
        if chosen:
            self.path_input.setText(chosen)

    def _on_path_changed(self, text: str) -> None:
        if not self.name_input.text().strip() and text.strip():
            p = Path(text.strip())
            self.name_input.setText(p.name or str(p))

    def _toggle_subfolder_options(self, checked: bool) -> None:
        self.depth_spin.setEnabled(checked)
        self.ignore_hidden_cb.setEnabled(checked)

    def _on_accept(self) -> None:
        p = Path(self.path_input.text().strip())
        if not p.exists() or not p.is_dir():
            QMessageBox.warning(self, "Invalid Folder", "Please select a valid, existing folder directory.")
            return
        self.accept()

    def get_data(self) -> dict:
        return {
            "path": self.path_input.text().strip(),
            "name": self.name_input.text().strip(),
            "group": self.group_input.text().strip(),
            "include_subfolders": self.include_subfolders_cb.isChecked(),
            "depth": self.depth_spin.value(),
            "ignore_hidden": self.ignore_hidden_cb.isChecked(),
        }


class EditFolderDialog(QDialog):
    def __init__(self, folder: QuickAccessFolder, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Edit Folder - {folder.name}")
        self.resize(500, 200)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit(folder.name)
        form.addRow("Display Name:", self.name_input)

        path_row = QHBoxLayout()
        self.path_input = QLineEdit(folder.path)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        path_row.addWidget(self.path_input, stretch=1)
        path_row.addWidget(browse_btn)
        form.addRow("Folder Path:", path_row)

        self.group_input = QLineEdit(folder.group)
        form.addRow("Group:", self.group_input)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Folder", self.path_input.text().strip() or str(Path.cwd())
        )
        if chosen:
            self.path_input.setText(chosen)

    def _on_accept(self) -> None:
        p = Path(self.path_input.text().strip())
        if not p.exists() or not p.is_dir():
            QMessageBox.warning(self, "Invalid Folder", "The specified folder does not exist.")
            return
        self.accept()

    def get_data(self) -> dict:
        return {
            "name": self.name_input.text().strip(),
            "path": self.path_input.text().strip(),
            "group": self.group_input.text().strip(),
        }


class SplitForChatDialog(QDialog):
    def __init__(self, initial_path: Optional[str] = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cut / Split Large File for AI Chat (Max 10 Docs)")
        self.resize(600, 380)

        layout = QVBoxLayout(self)

        info_label = QLabel(
            "Splits large Mermaid diagrams, Markdown docs, or code into clean, self-contained chunks.\n"
            "AI chat sessions accept up to 10 documents without truncating content."
        )
        info_label.setObjectName("mutedText")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        form = QFormLayout()

        file_row = QHBoxLayout()
        self.file_input = QLineEdit(initial_path or "")
        self.file_input.setPlaceholderText("Select file to cut (e.g. _PFE.md)...")
        self.file_input.textChanged.connect(self._on_file_changed)
        browse_file_btn = QPushButton("Browse...")
        browse_file_btn.clicked.connect(self._browse_file)
        file_row.addWidget(self.file_input, stretch=1)
        file_row.addWidget(browse_file_btn)
        form.addRow("File to Cut:", file_row)

        out_row = QHBoxLayout()
        self.out_input = QLineEdit()
        self.out_input.setPlaceholderText("Output folder for chat chunks...")
        browse_out_btn = QPushButton("Browse...")
        browse_out_btn.clicked.connect(self._browse_out)
        out_row.addWidget(self.out_input, stretch=1)
        out_row.addWidget(browse_out_btn)
        form.addRow("Output Folder:", out_row)

        chunks_row = QHBoxLayout()
        self.chunks_spin = QSpinBox()
        self.chunks_spin.setRange(2, 10)
        self.chunks_spin.setValue(8)
        self.chunks_spin.setSuffix(" chunks (max 10)")
        chunks_row.addWidget(self.chunks_spin)
        chunks_row.addStretch()
        form.addRow("Target Parts:", chunks_row)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "auto (Auto-detect Mermaid/Markdown/Lines)",
            "mermaid (Smart Mermaid Namespace Grouping)",
            "markdown (Markdown Headings)",
            "lines (Line count blocks)",
        ])
        form.addRow("Split Mode:", self.mode_combo)

        self.create_index_cb = QCheckBox("Generate 00_INDEX.md overview manifest")
        self.create_index_cb.setChecked(True)
        form.addRow("Manifest:", self.create_index_cb)

        self.open_explorer_cb = QCheckBox("Open output folder in Windows Explorer when done")
        self.open_explorer_cb.setChecked(True)
        form.addRow("Post-Action:", self.open_explorer_cb)

        layout.addLayout(form)

        self.status_box = QLabel("")
        self.status_box.setWordWrap(True)
        layout.addWidget(self.status_box)

        btn_row = QHBoxLayout()
        self.split_btn = QPushButton("✂️ Cut File for Chat")
        self.split_btn.setObjectName("primaryButton")
        self.split_btn.clicked.connect(self._execute_split)
        btn_row.addWidget(self.split_btn)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(close_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        if initial_path:
            self._on_file_changed(initial_path)

    def _browse_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Large File to Cut for Chat",
            self.file_input.text().strip() or str(Path.cwd()),
            "Markdown & Mermaid (*.md *.mmd);;Text Files (*.txt);;All Files (*.*)",
        )
        if file_path:
            self.file_input.setText(file_path)

    def _browse_out(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Output Directory", self.out_input.text().strip() or str(Path.cwd())
        )
        if chosen:
            self.out_input.setText(chosen)

    def _on_file_changed(self, text: str) -> None:
        p = Path(text.strip())
        if p.exists() and p.is_file():
            default_out = p.parent / f"{p.stem}_chat_chunks"
            self.out_input.setText(str(default_out))

    def _execute_split(self) -> None:
        from app.plugins.quick_access.file_splitter import FileSplitter

        f = Path(self.file_input.text().strip())
        if not f.exists() or not f.is_file():
            QMessageBox.warning(self, "Invalid File", "Please select a valid, existing file to split.")
            return

        out = self.out_input.text().strip() or str(f.parent / f"{f.stem}_chat_chunks")
        raw_mode = self.mode_combo.currentText().split()[0]
        max_c = self.chunks_spin.value()

        try:
            summary = FileSplitter.split_file(
                source_path=f,
                output_dir=out,
                max_chunks=max_c,
                mode=raw_mode,
                create_index=self.create_index_cb.isChecked(),
            )
            self.status_box.setText(
                f"✅ Successfully sliced '{f.name}' into {len(summary.chunks)} parts in:\n{summary.output_dir}"
            )
            if self.open_explorer_cb.isChecked():
                QuickAccessManager.open_in_explorer(summary.output_dir)
        except Exception as exc:
            QMessageBox.critical(self, "Split Error", str(exc))


class QuickAccessWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.manager = QuickAccessManager()
        self._all_folders: List[QuickAccessFolder] = []
        self._displayed_folders: List[QuickAccessFolder] = []

        main_layout = QVBoxLayout(self)

        # Header bar
        header_layout = QHBoxLayout()
        title_label = QLabel("Quick Access Folders")
        title_label.setObjectName("heroTitle")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        self.add_btn = QPushButton("➕ Add Folder")
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.clicked.connect(self._add_folder_dialog)
        header_layout.addWidget(self.add_btn)

        self.open_btn = QPushButton("📂 Open in Explorer")
        self.open_btn.clicked.connect(self._open_selected_explorer)
        header_layout.addWidget(self.open_btn)

        self.open_term_btn = QPushButton("💻 Open in Terminal")
        self.open_term_btn.clicked.connect(self._open_selected_terminal)
        header_layout.addWidget(self.open_term_btn)

        self.edit_btn = QPushButton("✏️ Edit")
        self.edit_btn.clicked.connect(self._edit_selected_dialog)
        header_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("🗑️ Delete")
        self.delete_btn.clicked.connect(self._delete_selected)
        header_layout.addWidget(self.delete_btn)

        self.rescan_btn = QPushButton("🔄 Rescan Subfolders")
        self.rescan_btn.clicked.connect(self._rescan_selected)
        header_layout.addWidget(self.rescan_btn)

        self.split_btn = QPushButton("✂️ Cut File for Chat...")
        self.split_btn.clicked.connect(lambda: self._open_split_dialog())
        header_layout.addWidget(self.split_btn)

        main_layout.addLayout(header_layout)

        # Search / filter bar
        filter_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter folders by name or path...")
        self.search_input.textChanged.connect(self._filter_folders)
        filter_layout.addWidget(self.search_input, stretch=1)

        copy_path_btn = QPushButton("📋 Copy Path")
        copy_path_btn.clicked.connect(self._copy_selected_path)
        filter_layout.addWidget(copy_path_btn)

        refresh_btn = QPushButton("Refresh List")
        refresh_btn.clicked.connect(self.refresh_list)
        filter_layout.addWidget(refresh_btn)

        main_layout.addLayout(filter_layout)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Name", "Type", "Status", "Path"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.itemDoubleClicked.connect(lambda _: self._open_selected_explorer())
        main_layout.addWidget(self.table, stretch=1)

        # Status Bar
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("mutedText")
        main_layout.addWidget(self.status_label)

        self.refresh_list()

    def refresh_list(self) -> None:
        self._all_folders = self.manager.load_folders()
        self._filter_folders()

    def _filter_folders(self) -> None:
        query = self.search_input.text().strip().lower()
        if not query:
            self._displayed_folders = list(self._all_folders)
        else:
            self._displayed_folders = [
                f
                for f in self._all_folders
                if query in f.name.lower() or query in f.path.lower() or query in f.group.lower()
            ]

        self.table.setRowCount(len(self._displayed_folders))
        for row, folder in enumerate(self._displayed_folders):
            name_item = QTableWidgetItem(folder.name)
            name_item.setData(Qt.ItemDataRole.UserRole, folder.id)

            kind_str = "Subfolder" if folder.is_subfolder else "Root Folder"
            kind_item = QTableWidgetItem(kind_str)

            exists = folder.exists()
            status_item = QTableWidgetItem("✓ Exists" if exists else "✗ Missing")
            if not exists:
                status_item.setForeground(Qt.GlobalColor.red)

            path_item = QTableWidgetItem(folder.path)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, kind_item)
            self.table.setItem(row, 2, status_item)
            self.table.setItem(row, 3, path_item)

        if self.table.rowCount() > 0 and self.table.currentRow() < 0:
            self.table.selectRow(0)

        self.status_label.setText(
            f"Showing {len(self._displayed_folders)} of {len(self._all_folders)} bookmarked folders. "
            "Double-click any folder or press 'Open in Explorer' to open it directly."
        )

    def _get_selected_folder(self) -> Optional[QuickAccessFolder]:
        row = self.table.currentRow()
        if 0 <= row < len(self._displayed_folders):
            return self._displayed_folders[row]
        return None

    def _add_folder_dialog(self) -> None:
        dialog = AddFolderDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            try:
                created = self.manager.add_folder(
                    target_path=data["path"],
                    name=data["name"],
                    include_subfolders=data["include_subfolders"],
                    max_depth=data["depth"],
                    ignore_hidden=data["ignore_hidden"],
                    group=data["group"],
                )
                self.refresh_list()
                self.status_label.setText(f"Added {len(created)} folder(s) to Quick Access.")
            except Exception as exc:
                QMessageBox.critical(self, "Error Adding Folder", str(exc))

    def _edit_selected_dialog(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            QMessageBox.information(self, "No Selection", "Please select a folder to edit.")
            return

        dialog = EditFolderDialog(folder, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            success = self.manager.edit_folder(
                folder.id, name=data["name"], path=data["path"], group=data["group"]
            )
            if success:
                self.refresh_list()
                self.status_label.setText(f"Updated '{data['name']}'.")

    def _delete_selected(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            QMessageBox.information(self, "No Selection", "Please select a folder to delete.")
            return

        is_parent = not folder.is_subfolder
        has_subfolders = any(f.parent_path == folder.path for f in self._all_folders)

        msg = f"Remove '{folder.name}' from Quick Access?"
        if is_parent and has_subfolders:
            msg += "\n\nAlso remove all of its subfolders from Quick Access?"
            reply = QMessageBox.question(
                self,
                "Confirm Removal",
                msg,
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            del_sub = reply == QMessageBox.StandardButton.Yes
        else:
            reply = QMessageBox.question(
                self,
                "Confirm Removal",
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            del_sub = False

        self.manager.delete_folder(folder.id, delete_subfolders=del_sub)
        self.refresh_list()
        self.status_label.setText(f"Removed '{folder.name}' from Quick Access.")

    def _open_selected_explorer(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            QMessageBox.information(self, "No Selection", "Please select a folder first.")
            return

        if not folder.exists():
            QMessageBox.warning(self, "Folder Missing", f"Folder path not found:\n{folder.path}")
            return

        QuickAccessManager.open_in_explorer(folder.path)
        self.status_label.setText(f"Opened: {folder.path}")

    def _open_selected_terminal(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            QMessageBox.information(self, "No Selection", "Please select a folder first.")
            return

        if not folder.exists():
            QMessageBox.warning(self, "Folder Missing", f"Folder path not found:\n{folder.path}")
            return

        QuickAccessManager.open_in_terminal(folder.path)
        self.status_label.setText(f"Launched terminal in: {folder.path}")

    def _copy_selected_path(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            return
        QApplication.clipboard().setText(folder.path)
        self.status_label.setText(f"Copied to clipboard: {folder.path}")

    def _rescan_selected(self) -> None:
        folder = self._get_selected_folder()
        if not folder:
            QMessageBox.information(self, "No Selection", "Please select a root folder to rescan.")
            return

        target_id = folder.id
        if folder.is_subfolder and folder.parent_path:
            parent = next((f for f in self._all_folders if f.path == folder.parent_path), None)
            if parent:
                target_id = parent.id

        created = self.manager.rescan_subfolders(target_id, max_depth=1)
        self.refresh_list()
        self.status_label.setText(f"Rescanned subfolders. Discovered {len(created)} folder(s).")

    def _open_split_dialog(self, initial_path: Optional[str] = None) -> None:
        if not initial_path:
            folder = self._get_selected_folder()
            if folder and folder.exists():
                initial_path = folder.path
        dialog = SplitForChatDialog(initial_path=initial_path, parent=self)
        dialog.exec()

    def _show_context_menu(self, pos) -> None:
        folder = self._get_selected_folder()
        if not folder:
            return

        menu = QMenu(self)
        open_action = menu.addAction("📂 Open in Explorer")
        open_term_action = menu.addAction("💻 Open in Terminal")
        copy_action = menu.addAction("📋 Copy Path")
        menu.addSeparator()
        split_action = menu.addAction("✂️ Cut Large File in this Folder for Chat...")
        menu.addSeparator()
        edit_action = menu.addAction("✏️ Edit...")
        rescan_action = menu.addAction("🔄 Rescan Subfolders")
        menu.addSeparator()
        delete_action = menu.addAction("🗑️ Remove from Quick Access")

        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == open_action:
            self._open_selected_explorer()
        elif chosen == open_term_action:
            self._open_selected_terminal()
        elif chosen == copy_action:
            self._copy_selected_path()
        elif chosen == split_action:
            self._open_split_dialog(folder.path)
        elif chosen == edit_action:
            self._edit_selected_dialog()
        elif chosen == rescan_action:
            self._rescan_selected()
        elif chosen == delete_action:
            self._delete_selected()


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="quick_access",
        name="Quick Access",
        description="Bookmark folders and subfolders with instant opening from the app menu or interface without navigating Windows Explorer",
        create_widget=QuickAccessWidget,
    )
