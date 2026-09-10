from __future__ import annotations

import json
import subprocess
import sys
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
DEFAULT_EXE = Path(r"C:\Users\User\source\repos\Whisper\x64\Release\main.exe")
DEFAULT_MODEL = Path(r"E:\folder\ggml-large.bin")


class LocalWhisperAsrWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._settings_path = self._resolve_settings_path()
        settings = self._load_settings()
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._append_output)
        self._process.readyReadStandardError.connect(self._append_output)
        self._process.stateChanged.connect(self._on_state_changed)
        self._process.finished.connect(self._on_finished)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.exe_input = QLineEdit(settings.get("exe", str(DEFAULT_EXE)))
        form.addRow("Whisper exe:", self._path_row(self.exe_input, self._browse_exe))

        self.model_input = QLineEdit(settings.get("model", str(DEFAULT_MODEL)))
        form.addRow("Model:", self._path_row(self.model_input, self._browse_model))

        self.media_input = QLineEdit(settings.get("media", ""))
        form.addRow("Media:", self._path_row(self.media_input, self._browse_media))

        self.output_dir_input = QLineEdit(settings.get("output_dir", str(ROOT / "app_data" / "local_whisper_asr")))
        form.addRow("Output dir:", self._path_row(self.output_dir_input, self._browse_output_dir, folder=True))

        resume_row = QHBoxLayout()
        self.resume_input = QCheckBox("Continue unfinished job")
        self.resume_input.setChecked(settings.get("resume_enabled", False))
        self.resume_job_input = QLineEdit()
        self.resume_job_input.setText(settings.get("resume_job", ""))
        self.resume_job_input.setPlaceholderText("existing job folder with chunks.json")
        resume_browse_btn = QPushButton("Browse")
        resume_browse_btn.clicked.connect(self._browse_resume_job)
        resume_row.addWidget(self.resume_input)
        resume_row.addWidget(self.resume_job_input)
        resume_row.addWidget(resume_browse_btn)
        form.addRow("Resume:", resume_row)

        self.language_input = QLineEdit(settings.get("language", "ru"))
        form.addRow("Language:", self.language_input)

        range_row = QHBoxLayout()
        self.start_input = QLineEdit(settings.get("start", ""))
        self.start_input.setPlaceholderText("start, e.g. 00:10:00")
        self.duration_input = QLineEdit(settings.get("duration", ""))
        self.duration_input.setPlaceholderText("duration, e.g. 00:05:00")
        range_row.addWidget(self.start_input)
        range_row.addWidget(self.duration_input)
        form.addRow("Range:", range_row)

        chunk_row = QHBoxLayout()
        self.smart_chunks = QCheckBox("Silence-aware")
        self.smart_chunks.setChecked(settings.get("smart_chunks", True))
        self.chunk_seconds_input = QLineEdit(settings.get("target_duration", "30"))
        self.chunk_seconds_input.setPlaceholderText("target seconds")
        self.detector_input = QComboBox()
        self.detector_input.addItems(["ffmpeg", "jumpcutter"])
        detector_index = self.detector_input.findText(settings.get("detector", "ffmpeg"))
        self.detector_input.setCurrentIndex(detector_index if detector_index >= 0 else 0)
        chunk_row.addWidget(self.smart_chunks)
        chunk_row.addWidget(self.chunk_seconds_input)
        chunk_row.addWidget(self.detector_input)
        form.addRow("Chunks:", chunk_row)

        whisper_row = QHBoxLayout()
        self.threads_input = QLineEdit(settings.get("threads", "0"))
        self.threads_input.setPlaceholderText("threads")
        self.batch_size_input = QLineEdit(settings.get("batch_size", "24"))
        self.batch_size_input.setPlaceholderText("batch chunks")
        self.gpu_input = QLineEdit(settings.get("gpu", ""))
        self.gpu_input.setPlaceholderText("GPU adapter optional")
        whisper_row.addWidget(self.threads_input)
        whisper_row.addWidget(self.batch_size_input)
        whisper_row.addWidget(self.gpu_input)
        form.addRow("Whisper:", whisper_row)

        retry_row = QHBoxLayout()
        self.timeout_multiplier_input = QLineEdit(settings.get("chunk_timeout_multiplier", "6"))
        self.timeout_multiplier_input.setPlaceholderText("timeout x audio")
        self.min_timeout_input = QLineEdit(settings.get("min_chunk_timeout", "30"))
        self.min_timeout_input.setPlaceholderText("min timeout sec")
        self.chunk_retries_input = QLineEdit(settings.get("chunk_retries", "3"))
        self.chunk_retries_input.setPlaceholderText("attempts")
        retry_row.addWidget(self.timeout_multiplier_input)
        retry_row.addWidget(self.min_timeout_input)
        retry_row.addWidget(self.chunk_retries_input)
        form.addRow("Watchdog:", retry_row)

        self.prompt_input = QLineEdit(settings.get("prompt", ""))
        form.addRow("Prompt:", self.prompt_input)

        options_row = QHBoxLayout()
        self.translate_input = QCheckBox("Translate")
        self.translate_input.setChecked(settings.get("translate", False))
        self.diarize_input = QCheckBox("Diarize")
        self.diarize_input.setChecked(settings.get("diarize", False))
        self.save_timestamps_input = QCheckBox("Save timestamps")
        self.save_timestamps_input.setChecked(settings.get("save_timestamps", True))
        options_row.addWidget(self.translate_input)
        options_row.addWidget(self.diarize_input)
        options_row.addWidget(self.save_timestamps_input)
        form.addRow("Options:", options_row)

        layout.addLayout(form)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("Transcribe")
        self.start_btn.clicked.connect(self.start_transcription)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop_transcription)
        self.stop_btn.setEnabled(False)
        self.list_gpu_btn = QPushButton("List GPUs")
        self.list_gpu_btn.clicked.connect(self.list_gpus)
        button_row.addWidget(self.start_btn)
        button_row.addWidget(self.stop_btn)
        button_row.addWidget(self.list_gpu_btn)
        layout.addLayout(button_row)

        self.status_label = QLabel("Status: Idle")
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("0 / 0 chunks")
        layout.addWidget(self.progress_bar)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("Whisper debug output appears here.")
        layout.addWidget(self.log_output)

    def _resolve_settings_path(self) -> Path:
        settings_dir = ROOT / "app_data"
        settings_dir.mkdir(parents=True, exist_ok=True)
        return settings_dir / "local_whisper_asr.json"

    def _load_settings(self) -> dict:
        if not self._settings_path.exists():
            return {}
        try:
            raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save_settings(self) -> None:
        payload = {
            "exe": self.exe_input.text().strip(),
            "model": self.model_input.text().strip(),
            "media": self.media_input.text().strip(),
            "output_dir": self.output_dir_input.text().strip(),
            "resume_enabled": self.resume_input.isChecked(),
            "resume_job": self.resume_job_input.text().strip(),
            "language": self.language_input.text().strip(),
            "start": self.start_input.text().strip(),
            "duration": self.duration_input.text().strip(),
            "smart_chunks": self.smart_chunks.isChecked(),
            "target_duration": self.chunk_seconds_input.text().strip(),
            "detector": self.detector_input.currentText(),
            "threads": self.threads_input.text().strip(),
            "batch_size": self.batch_size_input.text().strip(),
            "gpu": self.gpu_input.text().strip(),
            "chunk_timeout_multiplier": self.timeout_multiplier_input.text().strip(),
            "min_chunk_timeout": self.min_timeout_input.text().strip(),
            "chunk_retries": self.chunk_retries_input.text().strip(),
            "prompt": self.prompt_input.text().strip(),
            "translate": self.translate_input.isChecked(),
            "diarize": self.diarize_input.isChecked(),
            "save_timestamps": self.save_timestamps_input.isChecked(),
        }
        self._settings_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _path_row(self, line_edit: QLineEdit, callback, folder: bool = False) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(line_edit)
        button = QPushButton("Browse")
        button.clicked.connect(callback)
        row.addWidget(button)
        return widget

    def _browse_exe(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Whisper main.exe", str(DEFAULT_EXE.parent), "Executable (*.exe);;All Files (*)")
        if path:
            self.exe_input.setText(path)
            self._save_settings()

    def _browse_model(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Whisper model", r"E:\folder", "Whisper models (*.bin);;All Files (*)")
        if path:
            self.model_input.setText(path)
            self._save_settings()

    def _browse_media(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select media",
            str(Path.home() / "Downloads"),
            "Media Files (*.mp4 *.mkv *.mov *.avi *.mp3 *.wav *.m4a *.aac *.flac *.ogg);;All Files (*)",
        )
        if path:
            self.media_input.setText(path)
            self._save_settings()

    def _browse_output_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select output directory", self.output_dir_input.text())
        if path:
            self.output_dir_input.setText(path)
            self._save_settings()

    def _browse_resume_job(self) -> None:
        root = self.output_dir_input.text().strip() or str(ROOT / "app_data" / "local_whisper_asr")
        path = QFileDialog.getExistingDirectory(self, "Select unfinished Local Whisper ASR job", root)
        if path:
            self.resume_job_input.setText(path)
            self.resume_input.setChecked(True)
            self._save_settings()

    def _validate(self) -> bool:
        checks = [
            ("Whisper exe", self.exe_input.text().strip()),
            ("Model", self.model_input.text().strip()),
        ]
        if not self.resume_input.isChecked():
            checks.append(("Media", self.media_input.text().strip()))
        else:
            resume_job = Path(self.resume_job_input.text().strip())
            if not resume_job.exists() or not (resume_job / "chunks.json").exists():
                QMessageBox.warning(self, "Missing Resume Job", "Resume job must be an existing folder with chunks.json.")
                return False
        for label, raw_path in checks:
            if not raw_path or not Path(raw_path).exists():
                QMessageBox.warning(self, "Missing Path", f"{label} path does not exist.")
                return False
        try:
            seconds = float(self.chunk_seconds_input.text().strip() or "30")
            if seconds <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Invalid Chunks", "Chunk target seconds must be a positive number.")
            return False
        try:
            batch_size = int(self.batch_size_input.text().strip() or "24")
            if batch_size < 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Invalid Batch", "Batch chunks must be 0 or a positive integer.")
            return False
        try:
            timeout_multiplier = float(self.timeout_multiplier_input.text().strip() or "6")
            min_timeout = float(self.min_timeout_input.text().strip() or "30")
            retries = int(self.chunk_retries_input.text().strip() or "3")
            if timeout_multiplier < 0 or min_timeout < 0 or retries <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(
                self,
                "Invalid Watchdog",
                "Timeout multiplier and minimum timeout must be non-negative; retries must be positive.",
            )
            return False
        return True

    def start_transcription(self) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Task Running", "Stop the current task before starting another one.")
            return
        if not self._validate():
            return
        self._save_settings()

        output_root = Path(self.output_dir_input.text().strip() or str(ROOT / "app_data" / "local_whisper_asr"))
        output_root.mkdir(parents=True, exist_ok=True)
        resume_job = Path(self.resume_job_input.text().strip()).resolve() if self.resume_input.isChecked() else None
        job_dir = resume_job if resume_job else output_root / datetime.now().strftime("%Y%m%d_%H%M%S")

        args = [
            "-m",
            "app.plugins.local_whisper_asr.cli",
            "--exe",
            self.exe_input.text().strip(),
            "--model",
            self.model_input.text().strip(),
            "--language",
            self.language_input.text().strip() or "ru",
            "--output-dir",
            str(job_dir),
            "--target-duration",
            self.chunk_seconds_input.text().strip() or "30",
            "--detector",
            self.detector_input.currentText(),
            "--threads",
            self.threads_input.text().strip() or "0",
            "--batch-size",
            self.batch_size_input.text().strip() or "24",
            "--chunk-timeout-multiplier",
            self.timeout_multiplier_input.text().strip() or "6",
            "--min-chunk-timeout",
            self.min_timeout_input.text().strip() or "30",
            "--chunk-retries",
            self.chunk_retries_input.text().strip() or "3",
        ]
        if resume_job:
            args.extend(["--resume-job", str(resume_job)])
        else:
            args.insert(2, self.media_input.text().strip())
        if self.smart_chunks.isChecked():
            args.append("--smart-chunks")
        if self.start_input.text().strip():
            args.extend(["--start", self.start_input.text().strip()])
        if self.duration_input.text().strip():
            args.extend(["--duration", self.duration_input.text().strip()])
        if self.gpu_input.text().strip():
            args.extend(["--gpu", self.gpu_input.text().strip()])
        if self.prompt_input.text().strip():
            args.extend(["--prompt", self.prompt_input.text().strip()])
        if self.translate_input.isChecked():
            args.append("--translate")
        if self.diarize_input.isChecked():
            args.append("--diarize")
        if not self.save_timestamps_input.isChecked():
            args.append("--no-timestamps")
            args.append("--plain")

        self.log_output.clear()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("0 / 0 chunks")
        self.log_output.append("> " + " ".join([sys.executable, *args]))
        self._process.setWorkingDirectory(str(ROOT))
        self._process.start(sys.executable, args)

    def stop_transcription(self) -> None:
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        pid = self._process.processId()
        self.log_output.append(f"\n> Stop requested for PID {pid}")
        self.status_label.setText("Status: Stopping...")
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
        self._process.kill()

    def list_gpus(self) -> None:
        exe = Path(self.exe_input.text().strip())
        if not exe.exists():
            QMessageBox.warning(self, "Missing Path", "Whisper exe path does not exist.")
            return
        self._save_settings()
        self.log_output.append("> Listing Whisper GPU adapters")
        result = subprocess.run([str(exe), "-la"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if result.stdout:
            self.log_output.append(result.stdout)
        if result.stderr:
            self.log_output.append(result.stderr)

    def _append_output(self) -> None:
        data = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        if data:
            self._update_progress_from_output(data)
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(data)
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)

    def _update_progress_from_output(self, data: str) -> None:
        for line in data.splitlines():
            parts = line.strip().split()
            if len(parts) == 3 and parts[0] == "PROGRESS":
                try:
                    done = int(parts[1])
                    total = int(parts[2])
                except ValueError:
                    continue
                self.progress_bar.setRange(0, max(total, 1))
                self.progress_bar.setValue(min(done, total))
                self.progress_bar.setFormat(f"{done} / {total} chunks")

    def _on_state_changed(self, state: QProcess.ProcessState) -> None:
        running = state != QProcess.ProcessState.NotRunning
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        if state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting...")
        elif state == QProcess.ProcessState.Running:
            self.status_label.setText("Status: Running...")
        else:
            self.status_label.setText("Status: Idle")

    def _on_finished(self, exit_code: int, _exit_status: QProcess.ExitStatus) -> None:
        self.log_output.append(f"\n> Local Whisper ASR finished with exit code {exit_code}")
        self.status_label.setText(f"Status: Finished with exit code {exit_code}")


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="local_whisper_asr",
        name="Local Whisper ASR",
        description="Transcribe media with Const-me Whisper, ffmpeg chunking, silence-aware chunks, stop control, and raw debug output.",
        create_widget=LocalWhisperAsrWidget,
    )
