from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROJECT_PATH = ROOT / "bundled_projects" / "CrispASR"
DEFAULT_MODEL_PATH = DEFAULT_PROJECT_PATH / "models" / "qwen3-asr-0.6b-q8_0.gguf"
DEFAULT_TTS_MODEL_PATH = DEFAULT_PROJECT_PATH / "models" / "qwen3-tts-12hz-0.6b-customvoice-q8_0.gguf"
DEFAULT_TTS_CODEC_PATH = DEFAULT_PROJECT_PATH / "models" / "qwen3-tts-tokenizer-12hz.gguf"
MIC_TEST_PAGE = Path(__file__).resolve().parent / "mic_test.html"
TTS_TEST_PAGE = Path(__file__).resolve().parent / "tts_test.html"
DEFAULT_PORT = "8002"
DEFAULT_TTS_PORT = "8003"
CRISPASR_REPO = "https://github.com/CrispStrobe/CrispASR"
TTS_CODEC_URL = "https://huggingface.co/cstr/qwen3-tts-tokenizer-12hz-GGUF/resolve/main/qwen3-tts-tokenizer-12hz.gguf"
MODEL_OPTIONS = {
    "qwen3_06b_q8_0": {
        "label": "Qwen3-ASR 0.6B Q8_0 - ru/en, recommended quality, about 961 MB",
        "backend": "qwen3",
        "repo": "cstr/qwen3-asr-0.6b-GGUF",
        "filename": "qwen3-asr-0.6b-q8_0.gguf",
        "language": "ru",
    },
    "qwen3_06b_q4_k": {
        "label": "Qwen3-ASR 0.6B Q4_K - ru/en, smaller/faster, about 676 MB",
        "backend": "qwen3",
        "repo": "cstr/qwen3-asr-0.6b-GGUF",
        "filename": "qwen3-asr-0.6b-q4_k.gguf",
        "language": "ru",
    },
    "qwen3_06b_f16": {
        "label": "Qwen3-ASR 0.6B F16 - ru/en, largest, about 1.88 GB",
        "backend": "qwen3",
        "repo": "cstr/qwen3-asr-0.6b-GGUF",
        "filename": "qwen3-asr-0.6b-f16.gguf",
        "language": "ru",
    },
    "qwen3_17b_q4_k": {
        "label": "Qwen3-ASR 1.7B Q4_K - ru/en, higher quality, about 1.33 GB",
        "backend": "qwen3-1.7b",
        "repo": "cstr/qwen3-asr-1.7b-GGUF",
        "filename": "qwen3-asr-1.7b-q4_k.gguf",
        "language": "ru",
    },
    "voxtral4b_q4_k": {
        "label": "Voxtral 4B Realtime Q4_K - en/ru, heavy, about 2.4 GB",
        "backend": "voxtral4b",
        "repo": "cstr/voxtral-mini-4b-realtime-GGUF",
        "filename": "voxtral-mini-4b-realtime-q4_k.gguf",
        "language": "auto",
    },
    "gemma4_e2b_q4_k": {
        "label": "Gemma4 E2B Q4_K - 140+ langs incl. ru/en, very heavy, about 2.8 GB",
        "backend": "gemma4-e2b",
        "repo": "cstr/gemma4-e2b-it-GGUF",
        "filename": "gemma4-e2b-it-q4_k.gguf",
        "language": "auto",
    },
    "funasr_mlt_nano_q4_k": {
        "label": "FunASR MLT Nano Q4_K - ru/en among 31 langs, about 897 MB",
        "backend": "fun-asr-mlt-nano",
        "repo": "cstr/funasr-mlt-nano-GGUF",
        "filename": "funasr-mlt-nano-2512-q4_k.gguf",
        "language": "ru",
    },
    "vibevoice_asr_q4_k": {
        "label": "VibeVoice-ASR Q4_K - ru/en, diarization/timestamps, very heavy, about 5 GB",
        "backend": "vibevoice",
        "repo": "cstr/vibevoice-asr-GGUF",
        "filename": "vibevoice-asr-q4_k.gguf",
        "language": "auto",
        "sample_rate": 24000,
    },
}
TTS_MODEL_OPTIONS = {
    "0.6b_customvoice_q8_0": {
        "label": "Qwen3-TTS 0.6B CustomVoice Q8_0 - fixed speakers, about 968 MB",
        "repo": "cstr/qwen3-tts-0.6b-customvoice-GGUF",
        "filename": "qwen3-tts-12hz-0.6b-customvoice-q8_0.gguf",
        "backend": "qwen3-tts-customvoice",
    },
    "1.7b_customvoice_q8_0": {
        "label": "Qwen3-TTS 1.7B CustomVoice Q8_0 - heavier, about 2.04 GB",
        "repo": "cstr/qwen3-tts-1.7b-customvoice-GGUF",
        "filename": "qwen3-tts-12hz-1.7b-customvoice-q8_0.gguf",
        "backend": "qwen3-tts-1.7b-customvoice",
    },
}


class LocalAsrServerWidget(QWidget):
    def __init__(self, mode: str = "asr") -> None:
        super().__init__()
        self._mode = mode
        self._server_process = QProcess(self)
        self._server_process.readyReadStandardOutput.connect(self._append_server_stdout)
        self._server_process.readyReadStandardError.connect(self._append_server_stderr)
        self._server_process.stateChanged.connect(self._on_server_state_changed)
        self._server_process.finished.connect(self._on_server_finished)

        self._tts_process = QProcess(self)
        self._tts_process.readyReadStandardOutput.connect(self._append_tts_stdout)
        self._tts_process.readyReadStandardError.connect(self._append_tts_stderr)
        self._tts_process.stateChanged.connect(self._on_tts_state_changed)
        self._tts_process.finished.connect(self._on_tts_finished)

        self._task_process = QProcess(self)
        self._task_process.readyReadStandardOutput.connect(self._append_task_stdout)
        self._task_process.readyReadStandardError.connect(self._append_task_stderr)
        self._task_process.stateChanged.connect(self._on_task_state_changed)
        self._task_process.finished.connect(self._on_task_finished)

        self._settings_path = self._resolve_settings_path()
        settings = self._normalize_settings(self._load_settings())

        main_layout = QVBoxLayout(self)
        form = QFormLayout()
        self._form = form

        project_row = QHBoxLayout()
        self.project_path_input = QLineEdit(settings.get("project_path", str(DEFAULT_PROJECT_PATH)))
        browse_project_btn = QPushButton("Browse")
        browse_project_btn.clicked.connect(self._browse_project_path)
        bundled_btn = QPushButton("Use Bundled")
        bundled_btn.clicked.connect(self.use_bundled_paths)
        project_row.addWidget(self.project_path_input, stretch=1)
        project_row.addWidget(browse_project_btn)
        project_row.addWidget(bundled_btn)
        form.addRow("CrispASR Path:", project_row)

        self.download_model_combo = QComboBox()
        for model_id, model in MODEL_OPTIONS.items():
            self.download_model_combo.addItem(model["label"], model_id)
        selected_download_model = settings.get("download_model", "qwen3_06b_q8_0")
        selected_index = self.download_model_combo.findData(selected_download_model)
        self.download_model_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
        self.download_model_combo.currentIndexChanged.connect(self._on_download_model_changed)
        form.addRow("ASR Preset:", self.download_model_combo)

        local_model_row = QHBoxLayout()
        self.local_model_combo = QComboBox()
        self.local_model_combo.currentIndexChanged.connect(self._on_local_model_selected)
        refresh_models_btn = QPushButton("Refresh")
        refresh_models_btn.clicked.connect(self.refresh_local_models)
        local_model_row.addWidget(self.local_model_combo, stretch=1)
        local_model_row.addWidget(refresh_models_btn)
        form.addRow("Local Models:", local_model_row)

        model_row = QHBoxLayout()
        self.model_path_input = QLineEdit(settings.get("model_path", str(DEFAULT_MODEL_PATH)))
        browse_model_btn = QPushButton("Browse")
        browse_model_btn.clicked.connect(self._browse_model_path)
        model_row.addWidget(self.model_path_input, stretch=1)
        model_row.addWidget(browse_model_btn)
        form.addRow("ASR Model:", model_row)

        self.port_input = QLineEdit(settings.get("port", DEFAULT_PORT))
        self.port_input.setPlaceholderText("ASR server port, default 8002 avoids gpt4free 8001")
        form.addRow("Server Port:", self.port_input)

        self.extra_args_input = QLineEdit(
            settings.get("extra_args", "--backend qwen3 --gpu-backend vulkan --language ru --cors-origin *")
        )
        self.extra_args_input.setPlaceholderText("Extra crispasr args")
        form.addRow("Server Args:", self.extra_args_input)

        self.use_vulkan = QCheckBox("Use Vulkan GPU backend")
        self.use_vulkan.setChecked(settings.get("use_vulkan", True))
        form.addRow("GPU:", self.use_vulkan)

        self.build_vulkan = QCheckBox("Build Vulkan backend")
        self.build_vulkan.setChecked(settings.get("build_vulkan", True))
        form.addRow("Build:", self.build_vulkan)

        audio_row = QHBoxLayout()
        self.audio_path_input = QLineEdit(settings.get("audio_path", ""))
        self.audio_path_input.setPlaceholderText("Audio/video test file")
        browse_audio_btn = QPushButton("Browse")
        browse_audio_btn.clicked.connect(self._browse_audio_path)
        audio_row.addWidget(self.audio_path_input, stretch=1)
        audio_row.addWidget(browse_audio_btn)
        form.addRow("Test Media:", audio_row)

        media_range_row = QHBoxLayout()
        self.media_start_input = QLineEdit(settings.get("media_start", ""))
        self.media_start_input.setPlaceholderText("Start, e.g. 01:15:00")
        self.media_duration_input = QLineEdit(settings.get("media_duration", ""))
        self.media_duration_input.setPlaceholderText("Duration, e.g. 05:00")
        self.media_chunk_seconds_input = QLineEdit(settings.get("media_chunk_seconds", "30"))
        self.media_chunk_seconds_input.setPlaceholderText("Chunk seconds")
        media_range_row.addWidget(self.media_start_input)
        media_range_row.addWidget(self.media_duration_input)
        media_range_row.addWidget(self.media_chunk_seconds_input)
        form.addRow("Media Range:", media_range_row)

        self.media_silence_chunks = QCheckBox("Use silence-aware chunking")
        self.media_silence_chunks.setChecked(settings.get("media_silence_chunks", False))
        form.addRow("Smart Chunks:", self.media_silence_chunks)

        self.media_silence_detector_combo = QComboBox()
        self.media_silence_detector_combo.addItem("ffmpeg silencedetect", "ffmpeg")
        self.media_silence_detector_combo.addItem("original jumpcutter-style", "jumpcutter")
        selected_detector = settings.get("media_silence_detector", "ffmpeg")
        selected_detector_index = self.media_silence_detector_combo.findData(selected_detector)
        self.media_silence_detector_combo.setCurrentIndex(selected_detector_index if selected_detector_index >= 0 else 0)
        form.addRow("Silence Detector:", self.media_silence_detector_combo)

        self.download_tts_model_combo = QComboBox()
        for model_id, model in TTS_MODEL_OPTIONS.items():
            self.download_tts_model_combo.addItem(model["label"], model_id)
        selected_tts_download_model = settings.get("download_tts_model", "0.6b_customvoice_q8_0")
        selected_tts_index = self.download_tts_model_combo.findData(selected_tts_download_model)
        self.download_tts_model_combo.setCurrentIndex(selected_tts_index if selected_tts_index >= 0 else 0)
        self.download_tts_model_combo.currentIndexChanged.connect(self._on_download_tts_model_changed)
        form.addRow("Download TTS Model:", self.download_tts_model_combo)

        local_tts_model_row = QHBoxLayout()
        self.local_tts_model_combo = QComboBox()
        self.local_tts_model_combo.currentIndexChanged.connect(self._on_local_tts_model_selected)
        refresh_tts_models_btn = QPushButton("Refresh")
        refresh_tts_models_btn.clicked.connect(self.refresh_local_tts_models)
        local_tts_model_row.addWidget(self.local_tts_model_combo, stretch=1)
        local_tts_model_row.addWidget(refresh_tts_models_btn)
        form.addRow("Local TTS Models:", local_tts_model_row)

        tts_model_row = QHBoxLayout()
        self.tts_model_path_input = QLineEdit(settings.get("tts_model_path", str(DEFAULT_TTS_MODEL_PATH)))
        browse_tts_model_btn = QPushButton("Browse")
        browse_tts_model_btn.clicked.connect(self._browse_tts_model_path)
        tts_model_row.addWidget(self.tts_model_path_input, stretch=1)
        tts_model_row.addWidget(browse_tts_model_btn)
        form.addRow("Qwen3-TTS Model:", tts_model_row)

        tts_codec_row = QHBoxLayout()
        self.tts_codec_path_input = QLineEdit(settings.get("tts_codec_path", str(DEFAULT_TTS_CODEC_PATH)))
        browse_tts_codec_btn = QPushButton("Browse")
        browse_tts_codec_btn.clicked.connect(self._browse_tts_codec_path)
        tts_codec_row.addWidget(self.tts_codec_path_input, stretch=1)
        tts_codec_row.addWidget(browse_tts_codec_btn)
        form.addRow("Qwen3-TTS Codec:", tts_codec_row)

        self.tts_port_input = QLineEdit(settings.get("tts_port", DEFAULT_TTS_PORT))
        self.tts_port_input.setPlaceholderText("TTS server port, default 8003")
        form.addRow("TTS Port:", self.tts_port_input)

        self.tts_extra_args_input = QLineEdit(
            settings.get("tts_extra_args", "--backend qwen3-tts-customvoice --gpu-backend vulkan --voice aiden --cors-origin *")
        )
        self.tts_extra_args_input.setPlaceholderText("Extra crispasr args for TTS server")
        form.addRow("TTS Server Args:", self.tts_extra_args_input)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.requirements_btn = QPushButton("Check Requirements")
        self.requirements_btn.clicked.connect(self.check_requirements)
        button_row.addWidget(self.requirements_btn)

        self.setup_btn = QPushButton("Install/Build CrispASR")
        self.setup_btn.clicked.connect(self.setup_crispasr)
        button_row.addWidget(self.setup_btn)

        self.download_model_btn = QPushButton("Download Model")
        self.download_model_btn.clicked.connect(self.download_selected_model)
        button_row.addWidget(self.download_model_btn)

        self.start_btn = QPushButton("Start Server")
        self.start_btn.clicked.connect(self.start_server)
        button_row.addWidget(self.start_btn)

        self.stop_btn = QPushButton("Stop Server")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_server)
        button_row.addWidget(self.stop_btn)

        self.server_test_btn = QPushButton("Test via Server")
        self.server_test_btn.clicked.connect(self.transcribe_via_server)
        button_row.addWidget(self.server_test_btn)

        self.cli_test_btn = QPushButton("Test via CLI")
        self.cli_test_btn.clicked.connect(self.transcribe_via_cli)
        button_row.addWidget(self.cli_test_btn)

        self.chunk_server_test_btn = QPushButton("Chunk Media via Server")
        self.chunk_server_test_btn.clicked.connect(self.transcribe_chunked_via_server)
        button_row.addWidget(self.chunk_server_test_btn)

        self.chunk_cli_test_btn = QPushButton("Chunk Media via CLI")
        self.chunk_cli_test_btn.clicked.connect(self.transcribe_chunked_via_cli)
        button_row.addWidget(self.chunk_cli_test_btn)

        self.stop_task_btn = QPushButton("Stop Task")
        self.stop_task_btn.setEnabled(False)
        self.stop_task_btn.clicked.connect(self.stop_task)
        button_row.addWidget(self.stop_task_btn)
        main_layout.addLayout(button_row)

        tts_button_row = QHBoxLayout()
        self.download_tts_model_btn = QPushButton("Download TTS Model")
        self.download_tts_model_btn.clicked.connect(self.download_selected_tts_model)
        tts_button_row.addWidget(self.download_tts_model_btn)

        self.download_tts_codec_btn = QPushButton("Download TTS Codec")
        self.download_tts_codec_btn.clicked.connect(self.download_tts_codec)
        tts_button_row.addWidget(self.download_tts_codec_btn)

        self.start_tts_btn = QPushButton("Start TTS Server")
        self.start_tts_btn.clicked.connect(self.start_tts_server)
        tts_button_row.addWidget(self.start_tts_btn)

        self.stop_tts_btn = QPushButton("Stop TTS Server")
        self.stop_tts_btn.setEnabled(False)
        self.stop_tts_btn.clicked.connect(self.stop_tts_server)
        tts_button_row.addWidget(self.stop_tts_btn)

        self.open_tts_test_btn = QPushButton("Open TTS Test Page")
        self.open_tts_test_btn.clicked.connect(self.open_tts_test_page)
        tts_button_row.addWidget(self.open_tts_test_btn)

        self.check_tts_port_btn = QPushButton("Check TTS Port")
        self.check_tts_port_btn.clicked.connect(self.check_tts_port_status)
        tts_button_row.addWidget(self.check_tts_port_btn)
        tts_button_row.addStretch()
        main_layout.addLayout(tts_button_row)

        tools_row = QHBoxLayout()
        self.check_port_btn = QPushButton("Check Port")
        self.check_port_btn.clicked.connect(self.check_port_status)
        tools_row.addWidget(self.check_port_btn)

        self.stop_port_owner_btn = QPushButton("Stop Port Owner")
        self.stop_port_owner_btn.clicked.connect(self.stop_port_owner)
        tools_row.addWidget(self.stop_port_owner_btn)

        self.open_server_btn = QPushButton("Open Server URL")
        self.open_server_btn.clicked.connect(self.open_server_url)
        tools_row.addWidget(self.open_server_btn)

        self.open_mic_test_btn = QPushButton("Open ASR Test Page")
        self.open_mic_test_btn.clicked.connect(self.open_mic_test_page)
        tools_row.addWidget(self.open_mic_test_btn)

        self.open_project_btn = QPushButton("Open Project Folder")
        self.open_project_btn.clicked.connect(self.open_project_folder)
        tools_row.addWidget(self.open_project_btn)

        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        tools_row.addWidget(clear_btn)
        tools_row.addStretch()
        main_layout.addLayout(tools_row)

        self.status_label = QLabel("Status: Idle")
        main_layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        main_layout.addWidget(self.progress_bar)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("CrispASR setup, server, and transcription output will appear here.")
        main_layout.addWidget(self.log_output, stretch=1)
        self.refresh_local_models()
        self.refresh_local_tts_models()
        self._apply_mode_visibility()

    def _resolve_settings_path(self) -> Path:
        settings_dir = ROOT / "app_data"
        settings_dir.mkdir(parents=True, exist_ok=True)
        return settings_dir / "local_asr_server.json"

    def _load_settings(self) -> dict:
        if not self._settings_path.exists():
            return {}
        try:
            return json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _normalize_settings(self, settings: dict) -> dict:
        normalized = dict(settings)
        # The ASR server must not inherit the gpt4free port. Also migrate the
        # first implementation's temporary default to the requested ASR default.
        if normalized.get("port") in (None, "", "8001", "8082"):
            normalized["port"] = DEFAULT_PORT
        if normalized.get("model_path") in (None, ""):
            normalized["model_path"] = str(DEFAULT_MODEL_PATH)
        legacy_model_map = {
            "q8_0": "qwen3_06b_q8_0",
            "q4_k": "qwen3_06b_q4_k",
            "f16": "qwen3_06b_f16",
        }
        if normalized.get("download_model") in legacy_model_map:
            normalized["download_model"] = legacy_model_map[normalized["download_model"]]
        if normalized.get("download_model") not in MODEL_OPTIONS:
            normalized["download_model"] = "qwen3_06b_q8_0"
        if normalized.get("tts_port") in (None, "", "8001", "8002", "8082"):
            normalized["tts_port"] = DEFAULT_TTS_PORT
        if normalized.get("tts_model_path") in (None, ""):
            normalized["tts_model_path"] = str(DEFAULT_TTS_MODEL_PATH)
        if normalized.get("tts_codec_path") in (None, ""):
            normalized["tts_codec_path"] = str(DEFAULT_TTS_CODEC_PATH)
        if normalized.get("download_tts_model") not in TTS_MODEL_OPTIONS:
            normalized["download_tts_model"] = "0.6b_customvoice_q8_0"
        if normalized.get("tts_extra_args") in (None, ""):
            normalized["tts_extra_args"] = "--backend qwen3-tts-customvoice --gpu-backend vulkan --voice aiden --cors-origin *"
        elif "--cors-origin" not in str(normalized.get("tts_extra_args", "")):
            normalized["tts_extra_args"] = f"{normalized['tts_extra_args']} --cors-origin *"
        if normalized.get("extra_args") in (None, "", "--language auto"):
            normalized["extra_args"] = "--backend qwen3 --gpu-backend vulkan --language ru --cors-origin *"
        elif "--cors-origin" not in str(normalized.get("extra_args", "")):
            normalized["extra_args"] = f"{normalized['extra_args']} --cors-origin *"
        return normalized

    def _apply_mode_visibility(self) -> None:
        is_tts = self._mode == "tts"
        self.setWindowTitle("Local TTS Server" if is_tts else "Local ASR Server")
        self.log_output.setPlaceholderText(
            "CrispASR TTS setup and server output will appear here."
            if is_tts
            else "CrispASR ASR setup, server, and transcription output will appear here."
        )
        self.progress_bar.setVisible(not is_tts)

        hidden_labels = (
            (
                "ASR Preset",
                "Local Models",
                "ASR Model",
                "Server Port",
                "Server Args",
                "Test Media",
                "Media Range",
                "Smart Chunks",
                "Silence Detector",
            )
            if is_tts
            else ("Download TTS Model", "Local TTS Models", "Qwen3-TTS Model", "Qwen3-TTS Codec", "TTS Port", "TTS Server Args")
        )
        for row in range(self._form.rowCount()):
            label_item = self._form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            label_widget = label_item.widget() if label_item is not None else None
            label_text = label_widget.text().rstrip(":") if isinstance(label_widget, QLabel) else ""
            should_hide = label_text in hidden_labels
            self._set_form_row_visible(row, not should_hide)

        for widget in (
            self.download_model_btn,
            self.start_btn,
            self.stop_btn,
            self.server_test_btn,
            self.cli_test_btn,
            self.chunk_server_test_btn,
            self.chunk_cli_test_btn,
            self.check_port_btn,
            self.stop_port_owner_btn,
            self.open_server_btn,
            self.open_mic_test_btn,
        ):
            widget.setVisible(not is_tts)

        for widget in (
            self.download_tts_model_btn,
            self.download_tts_codec_btn,
            self.start_tts_btn,
            self.stop_tts_btn,
            self.open_tts_test_btn,
            self.check_tts_port_btn,
        ):
            widget.setVisible(is_tts)

    def _set_form_row_visible(self, row: int, visible: bool) -> None:
        try:
            self._form.setRowVisible(row, visible)
            return
        except AttributeError:
            pass
        for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole):
            item = self._form.itemAt(row, role)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.setVisible(visible)
            layout = item.layout()
            if layout is not None:
                for index in range(layout.count()):
                    nested = layout.itemAt(index).widget()
                    if nested is not None:
                        nested.setVisible(visible)

    def _save_settings(self) -> None:
        payload = {
            "project_path": self.project_path_input.text().strip(),
            "model_path": self.model_path_input.text().strip(),
            "port": self.port_input.text().strip(),
            "extra_args": self.extra_args_input.text().strip(),
            "use_vulkan": self.use_vulkan.isChecked(),
            "build_vulkan": self.build_vulkan.isChecked(),
            "audio_path": self.audio_path_input.text().strip(),
            "media_start": self.media_start_input.text().strip(),
            "media_duration": self.media_duration_input.text().strip(),
            "media_chunk_seconds": self.media_chunk_seconds_input.text().strip(),
            "media_silence_chunks": self.media_silence_chunks.isChecked(),
            "media_silence_detector": self.media_silence_detector_combo.currentData(),
            "download_model": self.download_model_combo.currentData(),
            "tts_model_path": self.tts_model_path_input.text().strip(),
            "tts_codec_path": self.tts_codec_path_input.text().strip(),
            "tts_port": self.tts_port_input.text().strip(),
            "tts_extra_args": self.tts_extra_args_input.text().strip(),
            "download_tts_model": self.download_tts_model_combo.currentData(),
        }
        self._settings_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @staticmethod
    def _ps_quote(value: Path | str) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def _project_path(self) -> Path:
        return Path(self.project_path_input.text().strip())

    def _model_path(self) -> Path:
        return Path(self.model_path_input.text().strip())

    def _tts_model_path(self) -> Path:
        return Path(self.tts_model_path_input.text().strip())

    def _tts_codec_path(self) -> Path:
        return Path(self.tts_codec_path_input.text().strip())

    def _models_dir(self) -> Path:
        return self._project_path() / "models"

    def _audio_path(self) -> Path:
        return Path(self.audio_path_input.text().strip())

    def _chunk_seconds(self) -> int | None:
        raw = self.media_chunk_seconds_input.text().strip() or "30"
        try:
            value = int(raw)
        except ValueError:
            return None
        return value if 5 <= value <= 600 else None

    def _expected_port(self) -> int | None:
        raw = self.port_input.text().strip()
        try:
            port = int(raw)
        except ValueError:
            return None
        return port if 1 <= port <= 65535 else None

    def _expected_tts_port(self) -> int | None:
        raw = self.tts_port_input.text().strip()
        try:
            port = int(raw)
        except ValueError:
            return None
        return port if 1 <= port <= 65535 else None

    def _find_port_pid(self, port: int) -> int | None:
        try:
            result = subprocess.run(
                ["netstat", "-ano", "-p", "tcp"],
                capture_output=True,
                text=True,
                check=False,
            )
        except Exception:
            return None

        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            local_address = parts[1]
            state = parts[3]
            pid = parts[4]
            if local_address.endswith(f":{port}") and state.upper() == "LISTENING":
                try:
                    return int(pid)
                except ValueError:
                    return None
        return None

    def _crispasr_cli_exe(self) -> Path | None:
        project_path = self._project_path()
        candidates = [
            project_path / "build" / "bin" / "Release" / "crispasr.exe",
            project_path / "build" / "bin" / "crispasr.exe",
            project_path / "build" / "Release" / "crispasr.exe",
            project_path / "build" / "crispasr.exe",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    def _base_runtime_args(self) -> str:
        args = self.extra_args_input.text().strip()
        return args

    def _build_asr_args_for_model(self, model: dict, existing_args: str | None = None) -> str:
        args = existing_args if existing_args is not None else self.extra_args_input.text().strip()
        if not args:
            args = "--gpu-backend vulkan --cors-origin *"

        backend = model.get("backend", "qwen3")
        language = model.get("language", "auto")

        if re.search(r"(^|\s)--backend\s+\S+", args):
            args = re.sub(r"(^|\s)--backend\s+\S+", f" --backend {backend}", args).strip()
        else:
            args = f"--backend {backend} {args}".strip()

        if re.search(r"(^|\s)(--language|-l)\s+\S+", args):
            args = re.sub(r"(^|\s)(--language|-l)\s+\S+", f" --language {language}", args).strip()
        else:
            args = f"{args} --language {language}".strip()

        if "--cors-origin" not in args:
            args = f"{args} --cors-origin *".strip()
        return args

    def _infer_asr_model_from_path(self, path: Path | str) -> dict | None:
        name = Path(path).name.lower()
        for model in MODEL_OPTIONS.values():
            if name == model["filename"].lower():
                return model

        patterns = (
            ("qwen3-asr-1.7b", "qwen3-1.7b", "ru"),
            ("qwen3-asr-0.6b", "qwen3", "ru"),
            ("voxtral-mini-4b", "voxtral4b", "auto"),
            ("gemma4-e2b", "gemma4-e2b", "auto"),
            ("funasr-mlt-nano", "fun-asr-mlt-nano", "ru"),
            ("vibevoice-asr", "vibevoice", "auto"),
            ("sensevoice-small", "sensevoice", "auto"),
        )
        for needle, backend, language in patterns:
            if needle in name:
                result = {"backend": backend, "language": language}
                if backend == "vibevoice":
                    result["sample_rate"] = 24000
                return result
        return None

    def _selected_asr_sample_rate(self) -> int:
        inferred = self._infer_asr_model_from_path(self._model_path())
        if inferred and inferred.get("sample_rate"):
            return int(inferred["sample_rate"])
        args = self._base_runtime_args().lower()
        if re.search(r"(^|\s)--backend\s+vibevoice(\s|$)", args):
            return 24000
        return 16000

    def _native_guard_script(self) -> str:
        return (
            "function Invoke-Native { "
            "$cmd=$args[0]; "
            "$cmdArgs=@(); "
            "if ($args.Count -gt 1) { $cmdArgs=$args[1..($args.Count-1)] }; "
            "& $cmd @cmdArgs; "
            "if ($LASTEXITCODE -ne 0) { throw (\"Native command failed with exit code {0}: {1}\" -f $LASTEXITCODE, ($args -join ' ')) } "
            "}; "
        )

    def _vulkan_sdk_env_script(self) -> str:
        return (
            "$vulkanSdk=$env:VULKAN_SDK; "
            "if (-not $vulkanSdk -and (Test-Path 'C:\\VulkanSDK')) { "
            "$sdkDir=Get-ChildItem -LiteralPath 'C:\\VulkanSDK' -Directory | Sort-Object Name -Descending | Select-Object -First 1; "
            "if ($sdkDir) { $vulkanSdk=$sdkDir.FullName } "
            "}; "
            "if ($vulkanSdk) { "
            "$env:VULKAN_SDK=$vulkanSdk; "
            "$env:PATH=(Join-Path $vulkanSdk 'Bin') + ';' + $env:PATH; "
            "$env:Vulkan_INCLUDE_DIR=(Join-Path $vulkanSdk 'Include'); "
            "$env:Vulkan_LIBRARY=(Join-Path $vulkanSdk 'Lib\\vulkan-1.lib'); "
            "Write-Output (\"Using Vulkan SDK: {0}\" -f $vulkanSdk); "
            "} "
        )

    def _selected_download_model(self) -> dict:
        model_id = self.download_model_combo.currentData()
        return MODEL_OPTIONS.get(model_id, MODEL_OPTIONS["qwen3_06b_q8_0"])

    def _download_model_path(self) -> Path:
        return self._models_dir() / self._selected_download_model()["filename"]

    def _selected_tts_download_model(self) -> dict:
        model_id = self.download_tts_model_combo.currentData()
        return TTS_MODEL_OPTIONS.get(model_id, TTS_MODEL_OPTIONS["0.6b_customvoice_q8_0"])

    def _download_tts_model_path(self) -> Path:
        return self._models_dir() / self._selected_tts_download_model()["filename"]

    def _browse_project_path(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select CrispASR Directory",
            self.project_path_input.text().strip() or str(ROOT),
        )
        if selected:
            self.project_path_input.setText(selected)

    def _browse_model_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select GGUF Model",
            self.model_path_input.text().strip() or str(self._project_path()),
            "GGUF models (*.gguf);;All files (*.*)",
        )
        if selected:
            self.model_path_input.setText(selected)
            inferred = self._infer_asr_model_from_path(selected)
            if inferred:
                self.extra_args_input.setText(self._build_asr_args_for_model(inferred))
            self._save_settings()

    def _browse_tts_model_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Qwen3-TTS GGUF Model",
            self.tts_model_path_input.text().strip() or str(self._project_path()),
            "GGUF models (*.gguf);;All files (*.*)",
        )
        if selected:
            self.tts_model_path_input.setText(selected)
            self._save_settings()

    def _browse_tts_codec_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Qwen3-TTS Codec GGUF",
            self.tts_codec_path_input.text().strip() or str(self._project_path()),
            "GGUF models (*.gguf);;All files (*.*)",
        )
        if selected:
            self.tts_codec_path_input.setText(selected)
            self._save_settings()

    def _browse_audio_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Test Media",
            self.audio_path_input.text().strip() or str(ROOT),
            (
                "Media files (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac "
                "*.mp4 *.mkv *.mov *.avi *.webm *.wmv *.flv *.mpeg *.mpg *.m4v);;All files (*.*)"
            ),
        )
        if selected:
            self.audio_path_input.setText(selected)

    def use_bundled_paths(self) -> None:
        self.project_path_input.setText(str(DEFAULT_PROJECT_PATH))
        self.port_input.setText(DEFAULT_PORT)
        self.extra_args_input.setText(self._build_asr_args_for_model(self._selected_download_model()))
        self.model_path_input.setText(str(self._download_model_path()))
        self.tts_port_input.setText(DEFAULT_TTS_PORT)
        self.tts_model_path_input.setText(str(self._download_tts_model_path()))
        self.tts_codec_path_input.setText(str(DEFAULT_TTS_CODEC_PATH))
        self._save_settings()
        self.refresh_local_models()
        self.refresh_local_tts_models()

    def _on_download_model_changed(self) -> None:
        target_path = self._download_model_path()
        selected = self._selected_download_model()
        if not self._model_path().exists() or self._model_path().name.startswith(
            ("qwen3-asr-", "voxtral-mini-4b-", "gemma4-e2b-", "funasr-mlt-", "vibevoice-asr-", "sensevoice-small-")
        ):
            self.model_path_input.setText(str(target_path))
        self.extra_args_input.setText(self._build_asr_args_for_model(selected))
        self._save_settings()

    def _on_local_model_selected(self) -> None:
        path = self.local_model_combo.currentData()
        if path:
            self.model_path_input.setText(path)
            inferred = self._infer_asr_model_from_path(path)
            if inferred:
                self.extra_args_input.setText(self._build_asr_args_for_model(inferred))
            self._save_settings()

    def _on_download_tts_model_changed(self) -> None:
        target_path = self._download_tts_model_path()
        selected = self._selected_tts_download_model()
        if not self._tts_model_path().exists():
            self.tts_model_path_input.setText(str(target_path))
        args = self.tts_extra_args_input.text().strip()
        for model in TTS_MODEL_OPTIONS.values():
            args = args.replace(model["backend"], selected["backend"])
        self.tts_extra_args_input.setText(args)
        self._save_settings()

    def _on_local_tts_model_selected(self) -> None:
        path = self.local_tts_model_combo.currentData()
        if path:
            self.tts_model_path_input.setText(path)
            self._save_settings()

    def refresh_local_models(self) -> None:
        current_model = str(self._model_path())
        search_dirs = [self._models_dir(), DEFAULT_PROJECT_PATH / "models"]
        if self._model_path().parent:
            search_dirs.append(self._model_path().parent)

        discovered: list[Path] = []
        seen: set[str] = set()
        for directory in search_dirs:
            if not directory.exists():
                continue
            for model_path in sorted(directory.glob("*.gguf")):
                normalized = str(model_path.resolve()).lower()
                if normalized in seen:
                    continue
                seen.add(normalized)
                discovered.append(model_path.resolve())

        self.local_model_combo.blockSignals(True)
        self.local_model_combo.clear()
        if not discovered:
            self.local_model_combo.addItem("No local GGUF models found", "")
        else:
            selected_index = 0
            for model_path in discovered:
                label = f"{model_path.name} - {model_path.parent}"
                self.local_model_combo.addItem(label, str(model_path))
                if str(model_path) == current_model:
                    selected_index = self.local_model_combo.count() - 1
            self.local_model_combo.setCurrentIndex(selected_index)
            if not Path(current_model).exists():
                self.model_path_input.setText(self.local_model_combo.currentData())
        self.local_model_combo.blockSignals(False)

    def refresh_local_tts_models(self) -> None:
        current_model = str(self._tts_model_path())
        search_dirs = [self._models_dir(), DEFAULT_PROJECT_PATH / "models"]
        if self._tts_model_path().parent:
            search_dirs.append(self._tts_model_path().parent)

        discovered: list[Path] = []
        seen: set[str] = set()
        for directory in search_dirs:
            if not directory.exists():
                continue
            for model_path in sorted(directory.glob("*.gguf")):
                lower_name = model_path.name.lower()
                if "tts" not in lower_name or "tokenizer" in lower_name or "codec" in lower_name:
                    continue
                normalized = str(model_path.resolve()).lower()
                if normalized in seen:
                    continue
                seen.add(normalized)
                discovered.append(model_path.resolve())

        self.local_tts_model_combo.blockSignals(True)
        self.local_tts_model_combo.clear()
        if not discovered:
            self.local_tts_model_combo.addItem("No local Qwen3-TTS GGUF models found", "")
        else:
            selected_index = 0
            for model_path in discovered:
                label = f"{model_path.name} - {model_path.parent}"
                self.local_tts_model_combo.addItem(label, str(model_path))
                if str(model_path) == current_model:
                    selected_index = self.local_tts_model_combo.count() - 1
            self.local_tts_model_combo.setCurrentIndex(selected_index)
            if not Path(current_model).exists():
                self.tts_model_path_input.setText(self.local_tts_model_combo.currentData())
        self.local_tts_model_combo.blockSignals(False)

    def _can_start_task(self, task_name: str) -> bool:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Busy", f"A task is already running. Wait before starting {task_name}.")
            return False
        if (
            self._server_process.state() != QProcess.ProcessState.NotRunning
            or self._tts_process.state() != QProcess.ProcessState.NotRunning
        ):
            QMessageBox.warning(self, "Server Running", f"Stop running servers before starting {task_name}.")
            return False
        return True

    def check_requirements(self) -> None:
        if not self._can_start_task("requirement check"):
            return

        command = (
            "$ErrorActionPreference='Continue'; "
            f"{self._vulkan_sdk_env_script()}"
            "Write-Output 'Required external tools for ASR setup:'; "
            "Write-Output ''; "
            "foreach ($tool in @('git','cmake','curl.exe')) { "
            "$cmd = Get-Command $tool -ErrorAction SilentlyContinue; "
            "if ($cmd) { Write-Output (\"OK  {0}: {1}\" -f $tool,$cmd.Source) } "
            "else { Write-Output (\"MISSING  {0}\" -f $tool) } "
            "}; "
            "Write-Output ''; "
            "Write-Output 'C++ compiler check:'; "
            "$cl = Get-Command cl.exe -ErrorAction SilentlyContinue; "
            "$vswhere = Get-Command vswhere.exe -ErrorAction SilentlyContinue; "
            "if (-not $vswhere) { $vswherePath='C:\\Program Files (x86)\\Microsoft Visual Studio\\Installer\\vswhere.exe'; "
            "if (Test-Path $vswherePath) { $vswhere=Get-Item $vswherePath } }; "
            "if ($cl) { Write-Output (\"OK  cl.exe: {0}\" -f $cl.Source) } "
            "elseif ($vswhere) { Write-Output (\"Visual Studio locator found: {0}\" -f $vswhere.Source) } "
            "else { Write-Output 'MISSING  cl.exe in PATH. Install Visual Studio Build Tools with C++ workload if CMake cannot configure.' }; "
            "Write-Output ''; "
            "Write-Output 'Vulkan SDK check:'; "
            "$glslc = Get-Command glslc.exe -ErrorAction SilentlyContinue; "
            "$vulkanSdk = $env:VULKAN_SDK; "
            "$vulkanInfo = Get-Command vulkaninfo.exe -ErrorAction SilentlyContinue; "
            "if ($vulkanSdk) { Write-Output (\"VULKAN_SDK: {0}\" -f $vulkanSdk) } else { Write-Output 'MISSING  VULKAN_SDK environment variable' }; "
            "if ($glslc) { Write-Output (\"OK  glslc.exe: {0}\" -f $glslc.Source) } else { Write-Output 'MISSING  glslc.exe. Install Vulkan SDK or uncheck Build Vulkan backend.' }; "
            "if ($vulkanInfo) { Write-Output (\"OK  vulkaninfo.exe: {0}\" -f $vulkanInfo.Source) } else { Write-Output 'NOTE  vulkaninfo.exe not found. Runtime Vulkan may still work if drivers are installed.' }; "
            "Write-Output ''; "
            "Write-Output 'If Vulkan SDK is missing, uncheck Build Vulkan backend for a CPU build, or install LunarG Vulkan SDK for GPU backend builds.'"
        )
        self._start_task(command, "> Checking CrispASR build/download requirements")

    def setup_crispasr(self) -> None:
        if not self._can_start_task("CrispASR setup"):
            return

        self._save_settings()
        project_path = self._project_path()
        build_path = project_path / "build"
        vulkan_flag = "ON" if self.build_vulkan.isChecked() else "OFF"

        command = (
            "$ErrorActionPreference='Stop'; "
            f"{self._vulkan_sdk_env_script()}"
            f"{self._native_guard_script()}"
            f"$project={self._ps_quote(project_path)}; "
            f"$build={self._ps_quote(build_path)}; "
            "$projectParent=Split-Path $project; "
            "New-Item -ItemType Directory -Force -Path $projectParent | Out-Null; "
            "if (-not (Test-Path (Join-Path $project 'CMakeLists.txt'))) { "
            "if (Test-Path $project) { throw \"CrispASR path exists but is not a source checkout: $project\" }; "
            f"Invoke-Native git clone {CRISPASR_REPO} $project "
            "}; "
            "$cachePath=Join-Path $build 'CMakeCache.txt'; "
            "if (Test-Path $cachePath) { Remove-Item -LiteralPath $cachePath -Force }; "
            f"$cmakeArgs=@('-S',$project,'-B',$build,'-DCMAKE_BUILD_TYPE=Release','-DCMAKE_CXX_FLAGS=/D_USE_MATH_DEFINES /DM_PI=3.14159265358979323846','-DGGML_VULKAN={vulkan_flag}'); "
            "if ('ON' -eq '" + vulkan_flag + "') { "
            "$cmakeArgs += \"-DVulkan_INCLUDE_DIR=$($env:Vulkan_INCLUDE_DIR)\"; "
            "$cmakeArgs += \"-DVulkan_LIBRARY=$($env:Vulkan_LIBRARY)\"; "
            "}; "
            "Invoke-Native cmake @cmakeArgs; "
            "Invoke-Native cmake --build $build --config Release --target crispasr-server -j6; "
            "Invoke-Native cmake --build $build --config Release --target crispasr-cli -j6"
        )

        self.log_output.append(f"> Setting up CrispASR in: {project_path}")
        self.log_output.append(f"> Vulkan build backend: {vulkan_flag}")
        self._task_process.setWorkingDirectory(str(ROOT))
        self._task_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        )
        if not self._task_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start setup process.")

    def download_selected_model(self) -> None:
        if not self._can_start_task("model download"):
            return

        model = self._selected_download_model()
        target_path = self._download_model_path()
        model_url = f"https://huggingface.co/{model['repo']}/resolve/main/{model['filename']}"
        self.model_path_input.setText(str(target_path))
        self.extra_args_input.setText(self._build_asr_args_for_model(model))
        self._save_settings()

        command = (
            "$ErrorActionPreference='Stop'; "
            f"{self._native_guard_script()}"
            f"$model={self._ps_quote(target_path)}; "
            "$partial=\"$model.part\"; "
            "New-Item -ItemType Directory -Force -Path (Split-Path $model) | Out-Null; "
            f"if (Test-Path $model) {{ Write-Output 'Model already exists: {target_path}' }} "
            "else { "
            "if (Test-Path $partial) { Write-Output (\"Resuming partial download: {0}\" -f $partial) } "
            f"Invoke-Native curl.exe -L --fail --progress-bar -C - -o $partial {model_url}; "
            "Move-Item -LiteralPath $partial -Destination $model -Force; "
            "Write-Output (\"Model download complete: {0}\" -f $model) "
            "}"
        )
        self._start_task(command, f"> Downloading model: {model['filename']}")

    def download_selected_tts_model(self) -> None:
        if not self._can_start_task("TTS model download"):
            return

        model = self._selected_tts_download_model()
        target_path = self._download_tts_model_path()
        model_url = f"https://huggingface.co/{model['repo']}/resolve/main/{model['filename']}"
        self.tts_model_path_input.setText(str(target_path))
        self._save_settings()

        command = (
            "$ErrorActionPreference='Stop'; "
            f"{self._native_guard_script()}"
            f"$model={self._ps_quote(target_path)}; "
            "$partial=\"$model.part\"; "
            "New-Item -ItemType Directory -Force -Path (Split-Path $model) | Out-Null; "
            f"if (Test-Path $model) {{ Write-Output 'TTS model already exists: {target_path}' }} "
            "else { "
            "if (Test-Path $partial) { Write-Output (\"Resuming partial download: {0}\" -f $partial) } "
            f"Invoke-Native curl.exe -L --fail --progress-bar -C - -o $partial {model_url}; "
            "Move-Item -LiteralPath $partial -Destination $model -Force; "
            "Write-Output (\"TTS model download complete: {0}\" -f $model) "
            "}"
        )
        self._start_task(command, f"> Downloading TTS model: {model['filename']}")

    def download_tts_codec(self) -> None:
        if not self._can_start_task("TTS codec download"):
            return

        target_path = self._tts_codec_path()
        if not str(target_path):
            target_path = DEFAULT_TTS_CODEC_PATH
            self.tts_codec_path_input.setText(str(target_path))
        self._save_settings()

        command = (
            "$ErrorActionPreference='Stop'; "
            f"{self._native_guard_script()}"
            f"$model={self._ps_quote(target_path)}; "
            "$partial=\"$model.part\"; "
            "New-Item -ItemType Directory -Force -Path (Split-Path $model) | Out-Null; "
            f"if (Test-Path $model) {{ Write-Output 'TTS codec already exists: {target_path}' }} "
            "else { "
            "if (Test-Path $partial) { Write-Output (\"Resuming partial download: {0}\" -f $partial) } "
            f"Invoke-Native curl.exe -L --fail --progress-bar -C - -o $partial {TTS_CODEC_URL}; "
            "Move-Item -LiteralPath $partial -Destination $model -Force; "
            "Write-Output (\"TTS codec download complete: {0}\" -f $model) "
            "}"
        )
        self._start_task(command, "> Downloading Qwen3-TTS tokenizer/codec")

    def start_server(self) -> None:
        if self._server_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Already Running", "ASR server is already running.")
            return
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Busy", "Wait for the current task to finish first.")
            return

        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        if pid is not None:
            QMessageBox.warning(self, "Port In Use", f"Port {port} is already in use by PID {pid}.")
            self.log_output.append(f"> Start blocked: port {port} is already in use by PID {pid}")
            self._refresh_buttons()
            return

        exe = self._crispasr_cli_exe()
        model_path = self._model_path()
        if exe is None:
            QMessageBox.warning(self, "Missing crispasr.exe", "Run setup first or select a built CrispASR folder.")
            return
        if not model_path.exists():
            QMessageBox.warning(self, "Missing Model", "Run setup first or select the downloaded Qwen3-ASR GGUF model.")
            return

        self._save_settings()
        args = self._base_runtime_args()
        command = f"& {self._ps_quote(exe)} --server --port {port} {args} -m {self._ps_quote(model_path)}"
        if self.use_vulkan.isChecked():
            command = f"{self._vulkan_sdk_env_script()}{command}"
        self.log_output.append(f"> Starting ASR server on http://127.0.0.1:{port}")
        self.log_output.append(f"> Command: {command}")

        self._server_process.setWorkingDirectory(str(self._project_path()))
        self._server_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        )
        if not self._server_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start ASR server.")
            return
        self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def start_tts_server(self) -> None:
        if self._tts_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Already Running", "TTS server is already running.")
            return
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Busy", "Wait for the current task to finish first.")
            return

        port = self._expected_tts_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "TTS port must be an integer between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        if pid is not None:
            QMessageBox.warning(self, "Port In Use", f"Port {port} is already in use by PID {pid}.")
            self.log_output.append(f"> TTS start blocked: port {port} is already in use by PID {pid}")
            self._refresh_buttons()
            return

        exe = self._crispasr_cli_exe()
        model_path = self._tts_model_path()
        codec_path = self._tts_codec_path()
        if exe is None:
            QMessageBox.warning(self, "Missing crispasr.exe", "Run setup first or select a built CrispASR folder.")
            return
        if not model_path.exists():
            QMessageBox.warning(self, "Missing TTS Model", "Download/select the Qwen3-TTS GGUF model first.")
            return
        if not codec_path.exists():
            QMessageBox.warning(self, "Missing TTS Codec", "Download/select qwen3-tts-tokenizer-12hz.gguf first.")
            return

        self._save_settings()
        args = self.tts_extra_args_input.text().strip()
        if "--codec-model" not in args:
            args = f"{args} --codec-model {self._ps_quote(codec_path)}"
        command = f"& {self._ps_quote(exe)} --server --port {port} {args} -m {self._ps_quote(model_path)}"
        if self.use_vulkan.isChecked():
            command = f"{self._vulkan_sdk_env_script()}{command}"
        self.log_output.append(f"> Starting TTS server on http://127.0.0.1:{port}")
        self.log_output.append(f"> Command: {command}")

        self._tts_process.setWorkingDirectory(str(self._project_path()))
        self._tts_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        )
        if not self._tts_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start TTS server.")
            return
        self.status_label.setText("Status: TTS running")
        self._refresh_buttons()

    def stop_server(self) -> None:
        if self._server_process.state() == QProcess.ProcessState.NotRunning:
            self._stop_port_owner(confirm=False)
            return
        self.log_output.append("> Stopping ASR server...")
        self._server_process.terminate()
        if not self._server_process.waitForFinished(2500):
            self._server_process.kill()
            self._server_process.waitForFinished(1000)
        self._stop_port_owner(confirm=False)

    def stop_tts_server(self) -> None:
        if self._tts_process.state() == QProcess.ProcessState.NotRunning:
            self._stop_tts_port_owner(confirm=False)
            return
        self.log_output.append("> Stopping TTS server...")
        self._tts_process.terminate()
        if not self._tts_process.waitForFinished(2500):
            self._tts_process.kill()
            self._tts_process.waitForFinished(1000)
        self._stop_tts_port_owner(confirm=False)

    def transcribe_via_server(self) -> None:
        if not self._validate_task_ready(require_server=True):
            return
        port = self._expected_port()
        audio_path = self._audio_path()
        command = (
            f"curl.exe -sS --fail-with-body -F {self._ps_quote(f'file=@{audio_path}')} "
            f"http://127.0.0.1:{port}/v1/audio/transcriptions"
        )
        self._start_task(command, f"> Transcribing via server: {audio_path}")

    def transcribe_via_cli(self) -> None:
        if not self._validate_task_ready(require_server=False):
            return
        exe = self._crispasr_cli_exe()
        assert exe is not None
        command = (
            f"& {self._ps_quote(exe)} {self._base_runtime_args()} "
            f"-m {self._ps_quote(self._model_path())} -f {self._ps_quote(self._audio_path())}"
        )
        if self.use_vulkan.isChecked():
            command = f"{self._vulkan_sdk_env_script()}{command}"
        self._start_task(command, f"> Transcribing via CLI: {self._audio_path()}")

    def transcribe_chunked_via_server(self) -> None:
        if not self._validate_chunked_task_ready(require_server=True):
            return
        port = self._expected_port()
        assert port is not None
        endpoint = f"http://127.0.0.1:{port}/v1/audio/transcriptions"
        command = self._build_chunked_transcription_command(mode="server", endpoint=endpoint)
        self._start_task(command, f"> Chunked media transcription via server: {self._audio_path()}")

    def transcribe_chunked_via_cli(self) -> None:
        if not self._validate_chunked_task_ready(require_server=False):
            return
        command = self._build_chunked_transcription_command(mode="cli", endpoint="")
        self._start_task(command, f"> Chunked media transcription via CLI: {self._audio_path()}")

    def _validate_chunked_task_ready(self, require_server: bool) -> bool:
        if not self._validate_task_ready(require_server=require_server):
            return False
        if shutil.which("ffmpeg") is None:
            QMessageBox.warning(self, "Missing ffmpeg", "ffmpeg was not found on PATH.")
            return False
        if self._chunk_seconds() is None:
            QMessageBox.warning(self, "Invalid Chunk Size", "Chunk seconds must be an integer from 5 to 600.")
            return False
        return True

    def _chunk_output_dir(self) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return ROOT / "app_data" / "asr_chunks" / timestamp

    def _build_chunked_transcription_command(self, mode: str, endpoint: str) -> str:
        chunk_dir = self._chunk_output_dir()
        transcript_path = chunk_dir / "transcript.txt"
        chunk_seconds = self._chunk_seconds()
        assert chunk_seconds is not None
        source = self._audio_path()
        start_time = self.media_start_input.text().strip()
        duration = self.media_duration_input.text().strip()
        sample_rate = self._selected_asr_sample_rate()
        use_silence_chunks = self.media_silence_chunks.isChecked()
        silence_detector = self.media_silence_detector_combo.currentData() or "ffmpeg"

        command_parts = [
            "$ErrorActionPreference='Stop'; ",
            f"$src={self._ps_quote(source)}; ",
            f"$chunkDir={self._ps_quote(chunk_dir)}; ",
            f"$transcript={self._ps_quote(transcript_path)}; ",
            "New-Item -ItemType Directory -Force -Path $chunkDir | Out-Null; ",
            "Remove-Item -LiteralPath $transcript -Force -ErrorAction SilentlyContinue; ",
            "if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw 'ffmpeg was not found on PATH.' }; ",
            "$pattern=Join-Path $chunkDir 'chunk_%04d.wav'; ",
        ]
        if use_silence_chunks:
            plan_path = chunk_dir / "chunk_plan.json"
            command_parts.extend(
                [
                    f"$env:PYTHONPATH={self._ps_quote(ROOT)}; ",
                    "$planner=@('-m','app.plugins.silence_audio_chunker.cli',$src,"
                    f"'--detector','{silence_detector}',"
                    f"'--target-duration','{chunk_seconds}',"
                    f"'--json-out',{self._ps_quote(plan_path)},"
                    "'--split-dir',$chunkDir,"
                    f"'--sample-rate','{sample_rate}'); ",
                ]
            )
            if start_time or duration:
                ranged_source = chunk_dir / "selected_range.wav"
                command_parts.extend(
                    [
                        "$range=@('-y'); ",
                    ]
                )
                if start_time:
                    command_parts.append(f"$range += @('-ss',{self._ps_quote(start_time)}); ")
                command_parts.append("$range += @('-i',$src); ")
                if duration:
                    command_parts.append(f"$range += @('-t',{self._ps_quote(duration)}); ")
                command_parts.extend(
                    [
                        f"$range += @('-vn','-ac','1','-ar','{sample_rate}',{self._ps_quote(ranged_source)}); ",
                        "Write-Output ('Preparing selected range for silence-aware chunking: {0}' -f $chunkDir); ",
                        "& ffmpeg @range; ",
                        "if ($LASTEXITCODE -ne 0) { throw ('ffmpeg range extraction failed with exit code {0}' -f $LASTEXITCODE) }; ",
                        f"$planner[2]={self._ps_quote(ranged_source)}; ",
                    ]
                )
            command_parts.extend(
                [
                    "Write-Output ('Preparing silence-aware chunks in: {0}' -f $chunkDir); ",
                    "& python @planner; ",
                    "if ($LASTEXITCODE -ne 0) { throw ('silence chunk planner failed with exit code {0}' -f $LASTEXITCODE) }; ",
                ]
            )
        else:
            command_parts.append("$ff=@('-y'); ")
            if start_time:
                command_parts.append(f"$ff += @('-ss',{self._ps_quote(start_time)}); ")
            command_parts.append("$ff += @('-i',$src); ")
            if duration:
                command_parts.append(f"$ff += @('-t',{self._ps_quote(duration)}); ")
            command_parts.extend(
                [
                    f"$ff += @('-vn','-ac','1','-ar','{sample_rate}','-f','segment','-segment_time','{chunk_seconds}',"
                    "'-reset_timestamps','1',$pattern); ",
                    f"Write-Output ('Preparing {sample_rate} Hz chunks in: {{0}}' -f $chunkDir); ",
                    "& ffmpeg @ff; ",
                    "if ($LASTEXITCODE -ne 0) { throw ('ffmpeg failed with exit code {0}' -f $LASTEXITCODE) }; ",
                ]
            )
        command_parts.extend(
            [
                "$chunks=Get-ChildItem -LiteralPath $chunkDir -Filter 'chunk_*.wav' | Sort-Object Name; ",
                "if (-not $chunks) { throw 'No chunks were produced.' }; ",
                "$total=$chunks.Count; $i=0; ",
                "foreach ($chunk in $chunks) { ",
                "$i++; ",
                "Write-Output ('[{0}/{1}] Transcribing {2}' -f $i,$total,$chunk.Name); ",
            ]
        )

        if mode == "server":
            command_parts.extend(
                [
                    f"$response = curl.exe -sS --fail-with-body -F ('file=@' + $chunk.FullName) {endpoint}; ",
                    "if ($LASTEXITCODE -ne 0) { throw ('curl failed with exit code {0}' -f $LASTEXITCODE) }; ",
                ]
            )
        else:
            exe = self._crispasr_cli_exe()
            assert exe is not None
            cli_command = (
                f"& {self._ps_quote(exe)} {self._base_runtime_args()} "
                f"-m {self._ps_quote(self._model_path())} -f $chunk.FullName"
            )
            if self.use_vulkan.isChecked():
                cli_command = f"{self._vulkan_sdk_env_script()}{cli_command}"
            command_parts.append(f"$response = ({cli_command} | Out-String); ")

        command_parts.extend(
            [
                "$display=$response; ",
                "try { $parsed=$response | ConvertFrom-Json; if ($parsed.text) { $display=$parsed.text } } catch { }; ",
                "$block = \"`n### Chunk $i/$total - $($chunk.Name)`n$display`n\"; ",
                "Write-Output $block; ",
                "Add-Content -LiteralPath $transcript -Value $block -Encoding UTF8; ",
                "Write-Output ('Progress: {0:P1}' -f ($i / [double]$total)); ",
                "} ",
                "Write-Output ('Chunked transcript saved to: {0}' -f $transcript); ",
            ]
        )
        return "".join(command_parts)

    def _validate_task_ready(self, require_server: bool) -> bool:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Busy", "A setup or transcription task is already running.")
            return False
        if require_server and self._server_process.state() == QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Server Not Running", "Start the ASR server before testing via server.")
            return False
        if require_server:
            missing_exe = self._crispasr_cli_exe() is None
            missing_title = "Missing crispasr.exe"
        else:
            missing_exe = self._crispasr_cli_exe() is None
            missing_title = "Missing crispasr.exe"
        if missing_exe:
            QMessageBox.warning(self, missing_title, "Run setup first or select a built CrispASR folder.")
            return False
        if not self._model_path().exists():
            QMessageBox.warning(self, "Missing Model", "Run setup first or select the downloaded Qwen3-ASR GGUF model.")
            return False
        if not self._audio_path().exists():
            QMessageBox.warning(self, "Missing Audio", "Select a test audio file first.")
            return False
        return True

    def _start_task(self, command: str, log_line: str) -> None:
        self._save_settings()
        self.log_output.append(log_line)
        self.log_output.append(f"> Command: {command}")
        self.progress_bar.setValue(0)
        working_dir = self._project_path() if self._project_path().exists() else ROOT
        self._task_process.setWorkingDirectory(str(working_dir))
        self._task_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        )
        if not self._task_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start task process.")

    def stop_task(self) -> None:
        if self._task_process.state() == QProcess.ProcessState.NotRunning:
            return
        pid = int(self._task_process.processId())
        self.log_output.append(f"\n> Stop requested for task PID {pid}...")
        self.status_label.setText("Status: Stopping task...")
        if pid > 0:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True, text=True)
        self._task_process.kill()
        self._task_process.waitForFinished(3000)
        self.progress_bar.setValue(0)
        self._refresh_buttons()

    def check_port_status(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        message = f"Port {port} is free." if pid is None else f"Port {port} is in use by PID {pid}."
        self.status_label.setText(message)
        self.log_output.append(f"> {message}")

    def check_tts_port_status(self) -> None:
        port = self._expected_tts_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "TTS port must be an integer between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        message = f"TTS port {port} is free." if pid is None else f"TTS port {port} is in use by PID {pid}."
        self.status_label.setText(message)
        self.log_output.append(f"> {message}")

    def stop_port_owner(self) -> None:
        self._stop_port_owner(confirm=True)

    def _stop_port_owner(self, confirm: bool) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return

        pid = self._find_port_pid(port)
        if pid is None:
            if confirm:
                QMessageBox.information(self, "Port Free", f"No listening process found on port {port}.")
            return

        if confirm:
            answer = QMessageBox.question(
                self,
                "Stop Existing Process",
                f"Kill PID {pid} that is listening on port {port}?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], check=False, capture_output=True, text=True)
        except Exception as exc:
            if confirm:
                QMessageBox.critical(self, "Kill Failed", f"Failed to stop PID {pid}:\n{exc}")
            self.log_output.append(f"> Failed to stop PID {pid} on port {port}: {exc}")
            return

        self.log_output.append(f"> Stopped PID {pid} on port {port}")
        self.status_label.setText(f"Stopped PID {pid} on port {port}")

    def _stop_tts_port_owner(self, confirm: bool) -> None:
        port = self._expected_tts_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "TTS port must be an integer between 1 and 65535.")
            return

        pid = self._find_port_pid(port)
        if pid is None:
            if confirm:
                QMessageBox.information(self, "Port Free", f"No listening process found on TTS port {port}.")
            return

        if confirm:
            answer = QMessageBox.question(
                self,
                "Stop Existing Process",
                f"Kill PID {pid} that is listening on TTS port {port}?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], check=False, capture_output=True, text=True)
        except Exception as exc:
            if confirm:
                QMessageBox.critical(self, "Kill Failed", f"Failed to stop PID {pid}:\n{exc}")
            self.log_output.append(f"> Failed to stop PID {pid} on TTS port {port}: {exc}")
            return

        self.log_output.append(f"> Stopped PID {pid} on TTS port {port}")
        self.status_label.setText(f"Stopped PID {pid} on TTS port {port}")

    def open_server_url(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        os.startfile(f"http://127.0.0.1:{port}/health")

    def open_mic_test_page(self) -> None:
        if not MIC_TEST_PAGE.exists():
            QMessageBox.warning(self, "Missing Page", f"Mic test page not found:\n{MIC_TEST_PAGE}")
            return
        os.startfile(str(MIC_TEST_PAGE))

    def open_tts_test_page(self) -> None:
        if not TTS_TEST_PAGE.exists():
            QMessageBox.warning(self, "Missing Page", f"TTS test page not found:\n{TTS_TEST_PAGE}")
            return
        os.startfile(str(TTS_TEST_PAGE))

    def open_project_folder(self) -> None:
        project_path = self._project_path()
        if not project_path.exists():
            QMessageBox.warning(self, "Missing Folder", f"Project folder not found:\n{project_path}")
            return
        os.startfile(str(project_path))

    def _append_server_stdout(self) -> None:
        self._append_process_text(self._server_process)

    def _append_server_stderr(self) -> None:
        self._append_process_text(self._server_process, stderr=True)

    def _append_tts_stdout(self) -> None:
        self._append_process_text(self._tts_process)

    def _append_tts_stderr(self) -> None:
        self._append_process_text(self._tts_process, stderr=True)

    def _append_task_stdout(self) -> None:
        self._append_process_text(self._task_process)

    def _append_task_stderr(self) -> None:
        self._append_process_text(self._task_process, stderr=True)

    def _append_process_text(self, process: QProcess, stderr: bool = False) -> None:
        data = process.readAllStandardError() if stderr else process.readAllStandardOutput()
        text = bytes(data).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)
            self._update_progress_from_text(text)

    def _update_progress_from_text(self, text: str) -> None:
        matches = re.findall(r"Progress:\s*([0-9]+(?:\.[0-9]+)?)\s*%", text)
        if not matches:
            return
        value = max(0, min(100, round(float(matches[-1]))))
        self.progress_bar.setValue(value)

    def _on_server_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        elif state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting")
        else:
            self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def _on_server_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> ASR server finished with exit code {exit_code}")
        self._refresh_buttons()

    def _on_tts_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.NotRunning:
            if self._server_process.state() == QProcess.ProcessState.NotRunning:
                self.status_label.setText("Status: Idle")
        elif state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: TTS starting")
        else:
            self.status_label.setText("Status: TTS running")
        self._refresh_buttons()

    def _on_tts_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> TTS server finished with exit code {exit_code}")
        self._refresh_buttons()

    def _on_task_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Task running...")
        elif state == QProcess.ProcessState.NotRunning and self._server_process.state() == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        self._refresh_buttons()

    def _on_task_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> Task finished with exit code {exit_code}")
        self.refresh_local_models()
        self.refresh_local_tts_models()
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        server_running = self._server_process.state() != QProcess.ProcessState.NotRunning
        tts_running = self._tts_process.state() != QProcess.ProcessState.NotRunning
        task_running = self._task_process.state() != QProcess.ProcessState.NotRunning
        port_occupied = False
        port = self._expected_port()
        if port is not None:
            port_occupied = self._find_port_pid(port) is not None
        tts_port_occupied = False
        tts_port = self._expected_tts_port()
        if tts_port is not None:
            tts_port_occupied = self._find_port_pid(tts_port) is not None
        any_server_running = server_running or tts_running
        self.requirements_btn.setEnabled(not any_server_running and not task_running)
        self.setup_btn.setEnabled(not any_server_running and not task_running)
        self.download_model_btn.setEnabled(not any_server_running and not task_running)
        self.start_btn.setEnabled(not server_running and not task_running)
        self.stop_btn.setEnabled((server_running or port_occupied) and not task_running)
        self.server_test_btn.setEnabled(server_running and not task_running)
        self.cli_test_btn.setEnabled(not task_running)
        self.chunk_server_test_btn.setEnabled(server_running and not task_running)
        self.chunk_cli_test_btn.setEnabled(not task_running)
        self.stop_task_btn.setEnabled(task_running)
        self.check_port_btn.setEnabled(not task_running)
        self.stop_port_owner_btn.setEnabled(port_occupied and not task_running)
        self.download_tts_model_btn.setEnabled(not any_server_running and not task_running)
        self.download_tts_codec_btn.setEnabled(not any_server_running and not task_running)
        self.start_tts_btn.setEnabled(not tts_running and not task_running)
        self.stop_tts_btn.setEnabled((tts_running or tts_port_occupied) and not task_running)
        self.open_tts_test_btn.setEnabled(not task_running)
        self.check_tts_port_btn.setEnabled(not task_running)
        self.open_server_btn.setEnabled(not task_running)
        self.open_mic_test_btn.setEnabled(not task_running)
        self.open_project_btn.setEnabled(not task_running)


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="local_asr_server",
        name="Local ASR Server",
        description=(
            "Build and run CrispASR with the Qwen3-ASR Q8 GGUF model, expose an "
            "OpenAI-compatible transcription server, and test audio files directly."
        ),
        create_widget=lambda: LocalAsrServerWidget(mode="asr"),
    )
