from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QListView,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugin_loader import load_plugins
from app.plugins.quick_access.manager import QuickAccessFolder, QuickAccessManager
from app.plugins.quick_tools.manager import QuickTool, QuickToolsManager
from app.settings import AppSettings, SettingsStore, sync_project_env
from app.style import available_themes, build_stylesheet


class PluginDialog(QDialog):
    def __init__(self, plugin: ScriptPlugin, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(plugin.name)
        self.resize(640, 360)

        layout = QVBoxLayout(self)
        layout.addWidget(plugin.create_widget())


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(520, 280)

        layout = QVBoxLayout(self)
        grid = QGridLayout()

        grid.addWidget(QLabel("Theme"), 0, 0)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(available_themes())
        self.theme_combo.setCurrentText(settings.theme)
        grid.addWidget(self.theme_combo, 0, 1)

        grid.addWidget(QLabel("Startup View"), 1, 0)
        self.start_view_combo = QComboBox()
        self.start_view_combo.addItems(["classic", "gallery"])
        self.start_view_combo.setCurrentText(settings.start_view)
        grid.addWidget(self.start_view_combo, 1, 1)

        grid.addWidget(QLabel("Tool Open Mode"), 2, 0)
        self.open_mode_combo = QComboBox()
        self.open_mode_combo.addItems(["embedded", "dialog"])
        self.open_mode_combo.setCurrentText(settings.plugin_open_mode)
        grid.addWidget(self.open_mode_combo, 2, 1)

        grid.addWidget(QLabel("OpenRouter Key"), 3, 0)
        self.openrouter_key_input = QLineEdit()
        self.openrouter_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.openrouter_key_input.setText(settings.openrouter_api_key)
        self.openrouter_key_input.setPlaceholderText("sk-or-...")
        grid.addWidget(self.openrouter_key_input, 3, 1)

        grid.addWidget(QLabel("Chutes Key"), 4, 0)
        self.chutes_key_input = QLineEdit()
        self.chutes_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.chutes_key_input.setText(settings.chutes_api_key)
        self.chutes_key_input.setPlaceholderText("Enter Chutes API key")
        grid.addWidget(self.chutes_key_input, 4, 1)

        grid.addWidget(QLabel("Obsidian Root"), 5, 0)
        obsidian_layout = QHBoxLayout()
        self.obsidian_root_input = QLineEdit()
        self.obsidian_root_input.setText(settings.obsidian_database_root)
        self.obsidian_root_input.setPlaceholderText("Path to Obsidian vault root")
        obsidian_browse = QPushButton("Browse")
        obsidian_browse.clicked.connect(self.select_obsidian_root)
        obsidian_layout.addWidget(self.obsidian_root_input, stretch=1)
        obsidian_layout.addWidget(obsidian_browse)
        grid.addLayout(obsidian_layout, 5, 1)

        layout.addLayout(grid)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_settings(self, current: AppSettings) -> AppSettings:
        return AppSettings(
            theme=self.theme_combo.currentText(),
            start_view=self.start_view_combo.currentText(),
            plugin_open_mode=self.open_mode_combo.currentText(),
            width=current.width,
            height=current.height,
            openrouter_api_key=self.openrouter_key_input.text().strip(),
            chutes_api_key=self.chutes_key_input.text().strip(),
            obsidian_database_root=self.obsidian_root_input.text().strip(),
        )

    def select_obsidian_root(self) -> None:
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Obsidian Vault Root",
            self.obsidian_root_input.text().strip() or str(Path.cwd()),
        )
        if selected_dir:
            self.obsidian_root_input.setText(selected_dir)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._settings_store = SettingsStore(self._settings_path())
        self._settings = self._settings_store.load()
        sync_project_env(self._settings, self._bundled_gpt4free_project_path())
        self._active_plugin_widget: QWidget | None = None
        self._selected_plugin: ScriptPlugin | None = None
        self._syncing_selection = False

        self.setWindowTitle("General Tools")
        self.resize(self._settings.width, self._settings.height)

        self._plugins = load_plugins()
        self._filtered_plugins: List[ScriptPlugin] = list(self._plugins)

        central = QWidget(self)
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        hero = QFrame()
        hero.setObjectName("heroPanel")
        hero_layout = QVBoxLayout(hero)
        eyebrow = QLabel("Tool Shelf")
        eyebrow.setObjectName("eyebrow")
        hero_layout.addWidget(eyebrow)
        title = QLabel("General Tools Aggregator")
        title.setObjectName("heroTitle")
        hero_layout.addWidget(title)
        subtitle = QLabel("Searchable utility shelf with classic list mode, gallery mode, and embeddable tool panels.")
        subtitle.setObjectName("heroSubtitle")
        hero_layout.addWidget(subtitle)
        main_layout.addWidget(hero)

        toolbar = QFrame()
        toolbar.setObjectName("toolbarPanel")
        toolbar_layout = QHBoxLayout(toolbar)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by name or description...")
        self.search_input.textChanged.connect(self.refresh_list)
        toolbar_layout.addWidget(self.search_input, stretch=1)

        self.open_button = QPushButton("Open")
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_selected_plugin)
        toolbar_layout.addWidget(self.open_button)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.reload_plugins)
        toolbar_layout.addWidget(self.refresh_button)

        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        toolbar_layout.addWidget(self.settings_button)
        main_layout.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        self.catalog_tabs = QTabWidget()

        self.list_widget = QListWidget()
        self.list_widget.currentRowChanged.connect(self._on_classic_row_changed)
        self.list_widget.itemDoubleClicked.connect(lambda _: self.open_selected_plugin())
        self.catalog_tabs.addTab(self.list_widget, "Classic")

        self.gallery_widget = QListWidget()
        self.gallery_widget.setObjectName("galleryList")
        self.gallery_widget.setViewMode(QListView.ViewMode.IconMode)
        self.gallery_widget.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery_widget.setMovement(QListView.Movement.Static)
        self.gallery_widget.setSpacing(8)
        self.gallery_widget.setWordWrap(True)
        self.gallery_widget.currentRowChanged.connect(self._on_gallery_row_changed)
        self.gallery_widget.itemDoubleClicked.connect(lambda _: self.open_selected_plugin())
        self.catalog_tabs.addTab(self.gallery_widget, "Gallery")
        left_layout.addWidget(self.catalog_tabs)
        splitter.addWidget(left_panel)

        detail_panel = QFrame()
        detail_panel.setObjectName("detailPanel")
        detail_layout = QVBoxLayout(detail_panel)
        detail_eyebrow = QLabel("Selected Tool")
        detail_eyebrow.setObjectName("eyebrow")
        detail_layout.addWidget(detail_eyebrow)

        self.detail_title = QLabel("Choose a tool")
        self.detail_title.setObjectName("heroTitle")
        detail_layout.addWidget(self.detail_title)

        self.detail_description = QLabel("The current searchable list remains in the Classic tab. Use Gallery for a more visual browse mode.")
        self.detail_description.setWordWrap(True)
        self.detail_description.setObjectName("mutedText")
        detail_layout.addWidget(self.detail_description)

        self.detail_meta = QLabel("No tool selected")
        self.detail_meta.setObjectName("mutedText")
        detail_layout.addWidget(self.detail_meta)

        detail_actions = QHBoxLayout()
        self.embed_button = QPushButton("Open Here")
        self.embed_button.setObjectName("primaryButton")
        self.embed_button.clicked.connect(self.open_selected_embedded)
        detail_actions.addWidget(self.embed_button)

        self.dialog_button = QPushButton("Open in Dialog")
        self.dialog_button.clicked.connect(self.open_selected_dialog)
        detail_actions.addWidget(self.dialog_button)
        detail_actions.addStretch()
        detail_layout.addLayout(detail_actions)

        self.plugin_host_frame = QFrame()
        self.plugin_host_frame.setObjectName("pluginHostFrame")
        self.plugin_host_layout = QVBoxLayout(self.plugin_host_frame)
        self.plugin_host_layout.setContentsMargins(12, 12, 12, 12)
        self.plugin_host_placeholder = QLabel("Open a tool here to keep the catalog visible while you work.")
        self.plugin_host_placeholder.setWordWrap(True)
        self.plugin_host_placeholder.setObjectName("mutedText")
        self.plugin_host_layout.addWidget(self.plugin_host_placeholder)
        detail_layout.addWidget(self.plugin_host_frame, stretch=1)
        splitter.addWidget(detail_panel)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 5)

        main_layout.addWidget(splitter, stretch=1)
        self._setup_menu_bar()
        self._apply_settings()
        self.refresh_list()
        self.catalog_tabs.setCurrentIndex(0 if self._settings.start_view == "classic" else 1)

    def _setup_menu_bar(self) -> None:
        menubar = self.menuBar()

        self.quick_access_menu = menubar.addMenu("Quick Access")
        self.quick_access_menu.aboutToShow.connect(self._populate_quick_access_menu)

        self.quick_tools_menu = menubar.addMenu("Quick Tools")
        self.quick_tools_menu.aboutToShow.connect(self._populate_quick_tools_menu)

    def _populate_quick_access_menu(self) -> None:
        self.quick_access_menu.clear()
        manager = QuickAccessManager()
        folders = manager.load_folders()

        if not folders:
            empty_act = self.quick_access_menu.addAction("No folders bookmarked yet")
            empty_act.setEnabled(False)
        else:
            roots = [f for f in folders if not f.is_subfolder]
            subs_by_parent: dict[str, list[QuickAccessFolder]] = {}
            for f in folders:
                if f.is_subfolder and f.parent_path:
                    subs_by_parent.setdefault(f.parent_path, []).append(f)

            for root in roots:
                children = subs_by_parent.get(root.path, [])
                if children:
                    root_submenu = self.quick_access_menu.addMenu(f"📁 {root.name}")
                    open_root_act = root_submenu.addAction(f"Open '{root.name}'")
                    open_root_act.triggered.connect(
                        lambda checked=False, p=root.path: QuickAccessManager.open_in_explorer(p)
                    )
                    root_submenu.addSeparator()
                    for child in children:
                        disp_name = child.name.split("/")[-1] if "/" in child.name else child.name
                        sub_act = root_submenu.addAction(f"↳ {disp_name}")
                        sub_act.triggered.connect(
                            lambda checked=False, p=child.path: QuickAccessManager.open_in_explorer(p)
                        )
                else:
                    act = self.quick_access_menu.addAction(f"📁 {root.name}")
                    act.triggered.connect(
                        lambda checked=False, p=root.path: QuickAccessManager.open_in_explorer(p)
                    )

            orphan_subs = [
                f for f in folders if f.is_subfolder and not any(r.path == f.parent_path for r in roots)
            ]
            if orphan_subs:
                self.quick_access_menu.addSeparator()
                for sub in orphan_subs:
                    act = self.quick_access_menu.addAction(f"📁 {sub.name}")
                    act.triggered.connect(
                        lambda checked=False, p=sub.path: QuickAccessManager.open_in_explorer(p)
                    )

        add_act = self.quick_access_menu.addAction("➕ Add Folder to Quick Access...")
        add_act.triggered.connect(self._menu_add_quick_access_folder)

        split_act = self.quick_access_menu.addAction("✂️ Cut File for Chat...")
        split_act.triggered.connect(self._menu_split_file_for_chat)

        manage_act = self.quick_access_menu.addAction("⚙️ Manage Quick Access...")
        manage_act.triggered.connect(lambda: self.select_and_open_plugin("quick_access"))

    def _menu_split_file_for_chat(self) -> None:
        from app.plugins.quick_access.plugin import SplitForChatDialog
        dialog = SplitForChatDialog(parent=self)
        dialog.exec()

    def _populate_quick_tools_menu(self) -> None:
        self.quick_tools_menu.clear()
        manager = QuickToolsManager()
        tools = manager.load_tools()

        for tool in tools:
            if tool.tool_type == "mermaid":
                mermaid_menu = self.quick_tools_menu.addMenu(f"🧜‍♂️ {tool.name}")
                gui_act = mermaid_menu.addAction("🚀 Launch Avalonia GUI")
                gui_act.triggered.connect(
                    lambda checked=False, t=tool: manager.launch_tool(t, for_gui=True, detached=True)
                )
                cli_act = mermaid_menu.addAction("▶ Open CLI Exporter Panel...")
                cli_act.triggered.connect(lambda: self.select_and_open_plugin("quick_tools"))
                mermaid_menu.addSeparator()
                proj_act = mermaid_menu.addAction("📁 Open Project Folder")
                proj_act.triggered.connect(
                    lambda checked=False, p=tool.target_path: QuickAccessManager.open_in_explorer(p)
                )
            else:
                tool_sub = self.quick_tools_menu.addMenu(f"🔧 {tool.name}")
                if tool.launch_mode in ("gui", "both"):
                    gui_act = tool_sub.addAction("🚀 Launch (GUI)")
                    gui_act.triggered.connect(
                        lambda checked=False, t=tool: manager.launch_tool(t, for_gui=True, detached=True)
                    )
                run_act = tool_sub.addAction("▶ Run in Quick Tools Console...")
                run_act.triggered.connect(lambda: self.select_and_open_plugin("quick_tools"))

        self.quick_tools_menu.addSeparator()
        add_tool_act = self.quick_tools_menu.addAction("➕ Add Quick Tool...")
        add_tool_act.triggered.connect(self._menu_add_quick_tool)

        manage_tools_act = self.quick_tools_menu.addAction("⚙️ Manage Quick Tools...")
        manage_tools_act.triggered.connect(lambda: self.select_and_open_plugin("quick_tools"))

    def _menu_add_quick_access_folder(self) -> None:
        from app.plugins.quick_access.plugin import AddFolderDialog
        dialog = AddFolderDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            manager = QuickAccessManager()
            manager.add_folder(
                target_path=data["path"],
                name=data["name"],
                include_subfolders=data["include_subfolders"],
                max_depth=data["depth"],
                ignore_hidden=data["ignore_hidden"],
                group=data["group"],
            )

    def _menu_add_quick_tool(self) -> None:
        from app.plugins.quick_tools.plugin import ToolDialog
        dialog = ToolDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            manager = QuickToolsManager()
            manager.add_tool(
                name=data["name"],
                target_path=data["target_path"],
                description=data["description"],
                category=data["category"],
                working_dir=data["working_dir"],
                default_args=data["default_args"],
                launch_mode=data["launch_mode"],
            )

    def select_and_open_plugin(self, plugin_id: str) -> None:
        if self.search_input.text():
            self.search_input.clear()

        for row, plugin in enumerate(self._filtered_plugins):
            if plugin.plugin_id == plugin_id:
                self.list_widget.setCurrentRow(row)
                self.gallery_widget.setCurrentRow(row)
                self.open_selected_plugin()
                break

    def reload_plugins(self) -> None:
        self._plugins = load_plugins()
        self._plugins.sort(key=lambda item: item.name.lower())
        self.refresh_list()

    def refresh_list(self) -> None:
        query = self.search_input.text().strip().lower()
        if not query:
            self._filtered_plugins = list(self._plugins)
        else:
            self._filtered_plugins = [
                p
                for p in self._plugins
                if query in p.name.lower() or query in p.description.lower()
            ]

        self._syncing_selection = True
        self.list_widget.clear()
        self.gallery_widget.clear()
        for plugin in self._filtered_plugins:
            classic_item = QListWidgetItem(f"{plugin.name}\n{plugin.description}")
            classic_item.setData(Qt.ItemDataRole.UserRole, plugin.plugin_id)
            self.list_widget.addItem(classic_item)

            gallery_item = QListWidgetItem(plugin.name)
            gallery_item.setData(Qt.ItemDataRole.UserRole, plugin.plugin_id)
            gallery_item.setToolTip(plugin.description)
            self.gallery_widget.addItem(gallery_item)

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
            self.gallery_widget.setCurrentRow(0)
            self._select_plugin_by_row(0)
        else:
            self._selected_plugin = None
            self._update_detail_panel()
        self._syncing_selection = False

    def open_selected_plugin(self) -> None:
        if self._selected_plugin is None:
            QMessageBox.warning(self, "No Selection", "Please select a script first.")
            return
        if self._settings.plugin_open_mode == "embedded":
            self.open_selected_embedded()
        else:
            self.open_selected_dialog()

    def open_selected_dialog(self) -> None:
        plugin = self._require_selected_plugin()
        if plugin is None:
            return
        dialog = PluginDialog(plugin, self)
        dialog.exec()

    def open_selected_embedded(self) -> None:
        plugin = self._require_selected_plugin()
        if plugin is None:
            return

        if self._active_plugin_widget is not None:
            self._active_plugin_widget.setParent(None)
            self._active_plugin_widget.deleteLater()
            self._active_plugin_widget = None

        self.plugin_host_placeholder.hide()
        self._active_plugin_widget = plugin.create_widget()
        self.plugin_host_layout.addWidget(self._active_plugin_widget)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        updated = dialog.selected_settings(self._settings)
        updated.width = self.width()
        updated.height = self.height()
        self._settings = updated
        self._settings_store.save(self._settings)
        sync_project_env(self._settings, self._bundled_gpt4free_project_path())
        self._apply_settings()
        self.catalog_tabs.setCurrentIndex(0 if self._settings.start_view == "classic" else 1)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._settings.width = self.width()
        self._settings.height = self.height()
        self._settings_store.save(self._settings)
        sync_project_env(self._settings, self._bundled_gpt4free_project_path())
        super().closeEvent(event)

    def _on_classic_row_changed(self, row: int) -> None:
        if self._syncing_selection:
            return
        self._sync_lists(row, source="classic")

    def _on_gallery_row_changed(self, row: int) -> None:
        if self._syncing_selection:
            return
        self._sync_lists(row, source="gallery")

    def _sync_lists(self, row: int, source: str) -> None:
        self._syncing_selection = True
        try:
            if source != "classic":
                self.list_widget.setCurrentRow(row)
            if source != "gallery":
                self.gallery_widget.setCurrentRow(row)
            self._select_plugin_by_row(row)
        finally:
            self._syncing_selection = False

    def _select_plugin_by_row(self, row: int) -> None:
        if 0 <= row < len(self._filtered_plugins):
            self._selected_plugin = self._filtered_plugins[row]
        else:
            self._selected_plugin = None
        self._update_detail_panel()

    def _update_detail_panel(self) -> None:
        plugin = self._selected_plugin
        enabled = plugin is not None
        self.open_button.setEnabled(enabled)
        self.embed_button.setEnabled(enabled)
        self.dialog_button.setEnabled(enabled)

        if plugin is None:
            self.detail_title.setText("Choose a tool")
            self.detail_description.setText("The current searchable list remains in the Classic tab. Use Gallery for a more visual browse mode.")
            self.detail_meta.setText("No tool selected")
            return

        self.detail_title.setText(plugin.name)
        self.detail_description.setText(plugin.description)
        self.detail_meta.setText(f"Plugin ID: {plugin.plugin_id}")

    def _require_selected_plugin(self) -> ScriptPlugin | None:
        if self._selected_plugin is None:
            QMessageBox.warning(self, "No Selection", "Please select a script first.")
            return None
        return self._selected_plugin

    def _apply_settings(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(self._settings.theme))

    @staticmethod
    def _settings_path() -> Path:
        return Path(__file__).resolve().parents[1] / "app_data" / "ui_settings.json"

    @staticmethod
    def _bundled_gpt4free_project_path() -> Path:
        return Path(__file__).resolve().parents[1] / "bundled_projects" / "gpt4freeTest"


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
