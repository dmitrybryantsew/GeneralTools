"""PyQt tool: multi-source scientific literature search."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from . import fulltext, search_core as core


def _config_path() -> Path:
    return Path(__file__).resolve().parents[3] / "app_data" / "article_search_config.json"


class SearchWorker(QThread):
    progress = pyqtSignal(str)
    finished_report = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        queries: Sequence[str],
        groups: Sequence[core.KeywordGroup],
        sources: Sequence[str],
        limit: int,
        config: core.SearchConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.queries = list(queries)
        self.groups = list(groups)
        self.sources = list(sources)
        self.limit = limit
        self.config = config
        self._cancelled = False

    def stop(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            report = core.run_search(
                self.queries,
                self.groups,
                self.sources,
                self.limit,
                self.config,
                progress=self.progress.emit,
                cancel=lambda: self._cancelled,
            )
            self.finished_report.emit(report)
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class OpenAccessWorker(QThread):
    finished_result = pyqtSignal(object)

    def __init__(self, doi: str, config: core.SearchConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.doi = doi
        self.config = config

    def run(self) -> None:
        try:
            self.finished_result.emit(core.check_unpaywall(self.doi, self.config))
        except Exception as exc:  # noqa: BLE001
            self.finished_result.emit({"error": f"{type(exc).__name__}: {exc}"})


class ResolveWorker(QThread):
    progress = pyqtSignal(str)
    finished_list = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        articles: Sequence[core.Article],
        max_items: int,
        config: core.SearchConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.articles = list(articles)
        self.max_items = max_items
        self.config = config
        self._cancelled = False

    def stop(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            resolved = fulltext.resolve_many(
                self.articles,
                self.config,
                max_items=self.max_items,
                only_high=True,
                progress=self.progress.emit,
                cancel=lambda: self._cancelled,
                pause=0.6,
            )
            self.finished_list.emit(resolved)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ArticleSearchWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._articles: list[core.Article] = []
        self._rows: list[core.Article] = []
        self._report: core.SearchReport | None = None
        self._worker: SearchWorker | None = None
        self._oa_worker: OpenAccessWorker | None = None
        self._resolve_worker: ResolveWorker | None = None
        self._source_checks: dict[str, QCheckBox] = {}

        self._build_ui()
        self._load_config()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Topic preset:"))
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("(custom)", "")
        for key, preset in core.TOPIC_PRESETS.items():
            self.preset_combo.addItem(str(preset["label"]), key)
        self.preset_combo.setCurrentIndex(min(1, self.preset_combo.count() - 1))
        preset_row.addWidget(self.preset_combo, stretch=1)
        self.load_preset_button = QPushButton("Load preset")
        self.load_preset_button.clicked.connect(self._load_preset)
        preset_row.addWidget(self.load_preset_button)
        layout.addLayout(preset_row)

        layout.addWidget(QLabel("Search queries (one per line; use RU + EN variants):"))
        self.queries_edit = QTextEdit()
        self.queries_edit.setPlaceholderText("thiocyanate silver plating brightener\nроданистый электролит серебрения")
        self.queries_edit.setMaximumHeight(105)
        layout.addWidget(self.queries_edit)

        layout.addWidget(QLabel(
            "Topic keyword groups (groups separated by ';' or new lines, synonyms by '|', optional ':weight'):"
        ))
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("silver|серебр;thiocyanate|роданист|SCN:2;bright|блеск;temperature|температур")
        layout.addWidget(self.keywords_edit)

        sources_row = QHBoxLayout()
        sources_row.addWidget(QLabel("Sources:"))
        for source in core.ALL_SOURCES:
            checkbox = QCheckBox(core.SOURCE_LABELS[source])
            checkbox.setChecked(source in core.DEFAULT_SOURCES)
            self._source_checks[source] = checkbox
            sources_row.addWidget(checkbox)
        sources_row.addStretch()
        layout.addLayout(sources_row)

        options_row = QHBoxLayout()
        options_row.addWidget(QLabel("Hits/query:"))
        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 50)
        self.limit_spin.setValue(10)
        options_row.addWidget(self.limit_spin)
        options_row.addWidget(QLabel("Email:"))
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("you@example.org (polite pools + Unpaywall)")
        options_row.addWidget(self.email_edit, stretch=1)
        options_row.addWidget(QLabel("OpenAlex key:"))
        self.openalex_key_edit = QLineEdit()
        self.openalex_key_edit.setPlaceholderText("optional")
        options_row.addWidget(self.openalex_key_edit)
        options_row.addWidget(QLabel("CORE key:"))
        self.core_key_edit = QLineEdit()
        self.core_key_edit.setPlaceholderText("optional")
        options_row.addWidget(self.core_key_edit)
        layout.addLayout(options_row)

        actions_row = QHBoxLayout()
        self.search_button = QPushButton("Search")
        self.search_button.setObjectName("primaryButton")
        self.search_button.clicked.connect(self._start_search)
        actions_row.addWidget(self.search_button)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop_search)
        actions_row.addWidget(self.stop_button)
        actions_row.addWidget(QLabel("Sort:"))
        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Relevance", "Year (newest)", "Citations", "Title"])
        self.sort_combo.currentIndexChanged.connect(lambda *_: self._populate_table())
        actions_row.addWidget(self.sort_combo)
        self.resolve_button = QPushButton("Resolve legal PDFs (High)")
        self.resolve_button.clicked.connect(self._start_resolve)
        actions_row.addWidget(self.resolve_button)
        self.export_button = QPushButton("Export report")
        self.export_button.clicked.connect(self._export)
        actions_row.addWidget(self.export_button)
        actions_row.addStretch()
        layout.addLayout(actions_row)

        browser_row = QHBoxLayout()
        browser_row.addWidget(QLabel("Also search in browser:"))
        self.browser_combo = QComboBox()
        self.browser_combo.addItems([label for label, _ in core.browser_links("")])
        browser_row.addWidget(self.browser_combo, stretch=1)
        self.browser_button = QPushButton("Open")
        self.browser_button.clicked.connect(self._open_browser_link)
        browser_row.addWidget(self.browser_button)
        layout.addLayout(browser_row)

        self.status_label = QLabel("Ready. Metadata + legal open-access links only; no paywall-bypass services.")
        self.status_label.setObjectName("mutedText")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            ["#", "Score", "Relevance", "Year", "Title", "Journal", "Sources", "DOI", "OA", "Full text"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.table.setColumnWidth(0, 38)
        self.table.setColumnWidth(1, 60)
        self.table.setColumnWidth(2, 78)
        self.table.setColumnWidth(3, 58)
        self.table.setColumnWidth(4, 360)
        self.table.setColumnWidth(5, 170)
        self.table.setColumnWidth(6, 135)
        self.table.setColumnWidth(7, 165)
        self.table.setColumnWidth(9, 130)
        self.table.currentCellChanged.connect(lambda *_: self._show_details())
        self.table.itemDoubleClicked.connect(lambda *_: self._open_article())
        splitter.addWidget(self.table)

        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Select a result to see its metadata, abstract and links.")
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, stretch=1)

        details_row = QHBoxLayout()
        self.open_page_button = QPushButton("Open page / DOI")
        self.open_page_button.clicked.connect(self._open_article)
        details_row.addWidget(self.open_page_button)
        self.open_pdf_button = QPushButton("Open OA PDF")
        self.open_pdf_button.clicked.connect(self._open_pdf)
        details_row.addWidget(self.open_pdf_button)
        self.copy_doi_button = QPushButton("Copy DOI")
        self.copy_doi_button.clicked.connect(self._copy_doi)
        details_row.addWidget(self.copy_doi_button)
        self.check_oa_button = QPushButton("Check OA (Unpaywall)")
        self.check_oa_button.clicked.connect(self._check_oa)
        details_row.addWidget(self.check_oa_button)
        details_row.addStretch()
        layout.addLayout(details_row)

    # -------------------------------------------------------------- config

    def _load_config(self) -> None:
        try:
            data = json.loads(_config_path().read_text(encoding="utf-8"))
        except Exception:
            self._load_preset()
            return
        if not isinstance(data, dict):
            self._load_preset()
            return
        self.queries_edit.setPlainText(str(data.get("queries", "")))
        self.keywords_edit.setText(str(data.get("keywords", "")))
        self.email_edit.setText(str(data.get("email", "")))
        self.openalex_key_edit.setText(str(data.get("openalex_api_key", "")))
        self.core_key_edit.setText(str(data.get("core_api_key", "")))
        self.limit_spin.setValue(int(data.get("limit", 10)))
        preset = str(data.get("preset", ""))
        index = self.preset_combo.findData(preset)
        if index >= 0:
            self.preset_combo.setCurrentIndex(index)
        checked = set(data.get("sources", core.DEFAULT_SOURCES))
        for source, checkbox in self._source_checks.items():
            checkbox.setChecked(source in checked)
        if not self.queries_edit.toPlainText().strip():
            if not str(self.preset_combo.currentData() or ""):
                self.preset_combo.setCurrentIndex(min(1, self.preset_combo.count() - 1))
            self._load_preset()

    def _save_config(self) -> None:
        payload = {
            "queries": self.queries_edit.toPlainText(),
            "keywords": self.keywords_edit.text(),
            "email": self.email_edit.text().strip(),
            "openalex_api_key": self.openalex_key_edit.text().strip(),
            "core_api_key": self.core_key_edit.text().strip(),
            "limit": self.limit_spin.value(),
            "preset": self.preset_combo.currentData(),
            "sources": self._sources(),
        }
        try:
            path = _config_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _load_preset(self) -> None:
        key = str(self.preset_combo.currentData() or "")
        preset = core.TOPIC_PRESETS.get(key)
        if not preset:
            return
        self.queries_edit.setPlainText("\n".join(str(q) for q in preset["queries"]))
        self.keywords_edit.setText(str(preset["keywords"]))
        self.status_label.setText(f"Loaded preset: {preset['label']}")

    def _sources(self) -> list[str]:
        return [name for name, checkbox in self._source_checks.items() if checkbox.isChecked()]

    # ------------------------------------------------------------- searching

    def _start_search(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        queries = [line.strip() for line in self.queries_edit.toPlainText().splitlines() if line.strip()]
        sources = self._sources()
        if not queries or not sources:
            QMessageBox.warning(self, "Missing input", "Enter at least one query and select at least one source.")
            return
        self._save_config()
        config = core.SearchConfig(
            email=self.email_edit.text().strip(),
            openalex_api_key=self.openalex_key_edit.text().strip(),
            core_api_key=self.core_key_edit.text().strip(),
        )
        groups = core.parse_keyword_groups(self.keywords_edit.text())
        self._worker = SearchWorker(queries, groups, sources, self.limit_spin.value(), config)
        self._worker.progress.connect(self._append_status)
        self._worker.finished_report.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_worker_done)
        self.search_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_label.setText("Searching...")
        self.table.setRowCount(0)
        self.details.clear()
        self._worker.start()

    def _stop_search(self) -> None:
        if self._worker is not None:
            self._worker.stop()
            self.status_label.setText("Stopping after the current request...")

    def _append_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _on_finished(self, report: core.SearchReport) -> None:
        self._report = report
        self._articles = list(report.articles)
        self._populate_table()
        summary = ", ".join(
            f"{core.SOURCE_LABELS.get(p.name, p.name)}: {'OK' if p.ok else 'FAILED'} {p.count}"
            for p in report.providers
        )
        self.status_label.setText(
            f"{len(self._articles)} unique results from {len(report.queries)} queries. {summary}"
        )
        self._show_details()

    def _on_failed(self, message: str) -> None:
        self.status_label.setText("Search failed: " + message)
        QMessageBox.warning(self, "Search failed", message)

    def _on_worker_done(self) -> None:
        self.search_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    # ---------------------------------------------------------- full texts

    def _start_resolve(self) -> None:
        if self._report is None:
            QMessageBox.information(self, "Nothing to resolve", "Run a search first.")
            return
        if self._resolve_worker is not None and self._resolve_worker.isRunning():
            return
        high_count = sum(1 for a in self._articles if a.relevance == "High")
        if not high_count:
            QMessageBox.information(self, "No High results", "No High-relevance results to resolve.")
            return
        config = core.SearchConfig(
            email=self.email_edit.text().strip(),
            core_api_key=self.core_key_edit.text().strip(),
            timeout=15.0,
            retries=1,
        )
        self._resolve_worker = ResolveWorker(self._articles, high_count, config)
        self._resolve_worker.progress.connect(self._append_status)
        self._resolve_worker.finished_list.connect(self._on_resolve_finished)
        self._resolve_worker.failed.connect(self._on_resolve_failed)
        self._resolve_worker.finished.connect(self._on_resolve_done)
        self.resolve_button.setEnabled(False)
        self.status_label.setText(f"Resolving legal full texts for {high_count} High results...")
        self._resolve_worker.start()

    def _on_resolve_finished(self, resolved: list[core.Article]) -> None:
        self._populate_table()
        self.status_label.setText("Full text: " + fulltext.summary(resolved))
        self._show_details()

    def _on_resolve_failed(self, message: str) -> None:
        self.status_label.setText("Full-text resolution failed: " + message)
        QMessageBox.warning(self, "Resolution failed", message)

    def _on_resolve_done(self) -> None:
        self.resolve_button.setEnabled(True)

    def _sorted_articles(self) -> list[core.Article]:
        mode = self.sort_combo.currentText()
        if mode == "Year (newest)":
            return sorted(self._articles, key=lambda a: (-(a.year or 0), a.relevance_rank, -a.score))
        if mode == "Citations":
            return sorted(self._articles, key=lambda a: (-a.cited_by, a.relevance_rank, -a.score))
        if mode == "Title":
            return sorted(self._articles, key=lambda a: a.title.lower())
        return sorted(
            self._articles,
            key=lambda a: (a.relevance_rank, -a.score, -(a.year or 0), a.title.lower()),
        )

    def _populate_table(self) -> None:
        self._rows = self._sorted_articles()
        self.table.setRowCount(len(self._rows))
        for index, article in enumerate(self._rows):
            oa = "yes" if article.is_oa else ("no" if article.is_oa is False else "?")
            values = [
                str(index + 1),
                f"{article.score:.1f}",
                article.relevance,
                str(article.year or ""),
                article.title,
                article.journal,
                ", ".join(sorted(article.sources)),
                article.doi,
                oa,
                article.fulltext_status or "—",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, index)
                self.table.setItem(index, column, item)
        if self._rows:
            self.table.selectRow(0)

    def _selected_article(self) -> core.Article | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        index = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(index, int) and 0 <= index < len(self._rows):
            return self._rows[index]
        return None

    def _show_details(self) -> None:
        article = self._selected_article()
        self.details.setPlainText(core.format_article_details(article) if article else "")

    # --------------------------------------------------------------- actions

    def _open_url(self, url: str, fallback_message: str) -> None:
        if not url:
            QMessageBox.information(self, "No link", fallback_message)
            return
        QDesktopServices.openUrl(QUrl(url))

    def _open_article(self) -> None:
        article = self._selected_article()
        if not article:
            return
        self._open_url(article.url or article.doi_url, "This record has no publisher page or DOI.")

    def _open_pdf(self) -> None:
        article = self._selected_article()
        if not article:
            return
        url = ""
        if article.fulltext_status in (fulltext.STATUS_DIRECT, fulltext.STATUS_OA_PAGE):
            url = article.fulltext_url
        url = url or article.pdf_url
        if not url:
            QMessageBox.information(
                self,
                "No OA PDF",
                "No legal open-access PDF is known for this record. Use "
                "'Resolve legal PDFs (High)', 'Check OA (Unpaywall)', the DOI/publisher "
                "page, your library, or an author-request copy.",
            )
            return
        self._open_url(url, "No PDF link.")

    def _copy_doi(self) -> None:
        article = self._selected_article()
        if not article or not article.doi:
            QMessageBox.information(self, "No DOI", "This record has no DOI (typical for older Russian journal articles).")
            return
        QApplication.clipboard().setText(article.doi)
        self.status_label.setText("Copied DOI: " + article.doi)

    def _check_oa(self) -> None:
        article = self._selected_article()
        if not article:
            return
        if not article.doi:
            QMessageBox.information(self, "No DOI", "Unpaywall needs a DOI; this record has none.")
            return
        if self._oa_worker is not None and self._oa_worker.isRunning():
            return
        config = core.SearchConfig(email=self.email_edit.text().strip())
        self._oa_worker = OpenAccessWorker(article.doi, config)
        self._oa_worker.finished_result.connect(self._on_oa_result)
        self.check_oa_button.setEnabled(False)
        self.status_label.setText("Checking Unpaywall for " + article.doi)
        self._oa_worker.start()

    def _on_oa_result(self, result: dict) -> None:
        self.check_oa_button.setEnabled(True)
        if result.get("error"):
            QMessageBox.warning(self, "Unpaywall", str(result["error"]))
            self.status_label.setText("Unpaywall: " + str(result["error"]))
            return
        article = self._selected_article()
        if article and (result.get("pdf_url") or result.get("oa_url")):
            article.pdf_url = article.pdf_url or result.get("pdf_url") or ""
            article.url = article.url or result.get("landing_page") or ""
            article.is_oa = bool(result.get("is_oa"))
            self._show_details()
        link = result.get("pdf_url") or result.get("oa_url") or result.get("landing_page") or ""
        message = (
            f"DOI: {result.get('doi', '')}\n"
            f"Open access: {'yes' if result.get('is_oa') else 'no'}\n"
            f"Version: {result.get('version', '') or '—'}   License: {result.get('license', '') or '—'}\n"
            f"Legal OA link: {link or 'none found'}"
        )
        QMessageBox.information(self, "Unpaywall result", message)
        self.status_label.setText("Unpaywall: " + ("OA copy found" if link else "no legal OA copy found"))

    def _export(self) -> None:
        if self._report is None:
            QMessageBox.information(self, "Nothing to export", "Run a search first.")
            return
        default_path = Path(__file__).resolve().parents[3] / "output" / "article_search_report.md"
        path_text, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export report",
            str(default_path),
            "Markdown (*.md);;CSV (*.csv);;JSON (*.json)",
        )
        if not path_text:
            return
        path = Path(path_text)
        if not path.suffix:
            suffix = {"Markdown (*.md)": ".md", "CSV (*.csv)": ".csv", "JSON (*.json)": ".json"}.get(selected_filter, ".md")
            path = path.with_suffix(suffix)
        try:
            saved = core.export_report(self._report, path, path.suffix.lstrip("."))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        extra = ""
        if any(a.fulltext_status for a in self._report.articles):
            list_path = saved.with_name(saved.stem + "_reading_list.md")
            list_path.write_text(fulltext.reading_list(self._report), encoding="utf-8")
            extra = f"\nReading list:\n{list_path}"
        self.status_label.setText("Report saved: " + str(saved))
        QMessageBox.information(self, "Export", f"Report saved:\n{saved}{extra}")

    def _open_browser_link(self) -> None:
        queries = [line.strip() for line in self.queries_edit.toPlainText().splitlines() if line.strip()]
        query = queries[0] if queries else self.keywords_edit.text().strip()
        if not query:
            QMessageBox.information(self, "No query", "Enter a search query first.")
            return
        label = self.browser_combo.currentText()
        links = dict(core.browser_links(query))
        self._open_url(links.get(label, ""), "No browser link for this entry.")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._worker is not None and self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(3000)
        if self._oa_worker is not None and self._oa_worker.isRunning():
            self._oa_worker.wait(3000)
        if self._resolve_worker is not None and self._resolve_worker.isRunning():
            self._resolve_worker.stop()
            self._resolve_worker.wait(3000)
        self._save_config()
        super().closeEvent(event)


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="article_search",
        name="Article Search (Scientific Literature)",
        description=(
            "Search Crossref, OpenAlex, CyberLeninka, CORE and arXiv by RU/EN queries; "
            "rank by topic keywords, dedupe, check OA and export CSV/JSON/Markdown."
        ),
        create_widget=ArticleSearchWidget,
    )
