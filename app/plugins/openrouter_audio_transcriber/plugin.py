from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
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
from app.settings import SettingsStore


MODEL_ID = "qwen/qwen3-asr-flash-2026-02-10"
OPENROUTER_TRANSCRIPTIONS_URL = "https://openrouter.ai/api/v1/audio/transcriptions"
DEFAULT_OUTPUT_DIR = Path.cwd() / "output" / "openrouter_transcripts"
TEMP_AUDIO_BITRATE = "64k"
TEMP_AUDIO_SAMPLE_RATE = "16000"

AUDIO_EXTENSIONS = {
    ".aac",
    ".aiff",
    ".aif",
    ".flac",
    ".m4a",
    ".mp3",
    ".oga",
    ".ogg",
    ".opus",
    ".wav",
    ".weba",
}

VIDEO_EXTENSIONS = {
    ".avi",
    ".flv",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".webm",
    ".wmv",
}


def _settings_path() -> Path:
    return Path(__file__).resolve().parents[3] / "app_data" / "ui_settings.json"


def load_openrouter_api_key() -> str:
    return SettingsStore(_settings_path()).load().openrouter_api_key.strip()


def _default_output_path(input_path: Path) -> Path:
    DEFAULT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return DEFAULT_OUTPUT_DIR / f"{input_path.stem}.txt"


def _audio_format(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".")
    if suffix == "aif":
        return "aiff"
    if suffix == "oga":
        return "ogg"
    return suffix or "mp3"


def _audio_base64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _extract_text_from_response(payload: dict) -> str:
    text = payload.get("text")
    if isinstance(text, str):
        return text

    choices = payload.get("choices")
    if isinstance(choices, list):
        for choice in choices:
            if not isinstance(choice, dict):
                continue
            message = choice.get("message")
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str):
                    return content
            content = choice.get("text")
            if isinstance(content, str):
                return content

    return json.dumps(payload, indent=2, ensure_ascii=False)


def _api_error_message(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read().decode("utf-8", errors="replace")
    except Exception:
        body = ""
    detail = f": {body}" if body else ""
    return f"OpenRouter request failed with HTTP {exc.code}{detail}"


def parse_media_time(value: str, field_name: str, allow_zero: bool = True) -> str:
    text = value.strip()
    if not text:
        return ""

    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError(f"{field_name} must be seconds, MM:SS, or HH:MM:SS.")

    try:
        numbers = [float(part) for part in parts]
    except ValueError as exc:
        raise ValueError(f"{field_name} contains an invalid number.") from exc

    if any(number < 0 for number in numbers):
        raise ValueError(f"{field_name} cannot be negative.")
    if any(number >= 60 for number in numbers[1:]):
        raise ValueError(f"{field_name} minutes and seconds must be below 60.")

    seconds = 0.0
    for number in numbers:
        seconds = seconds * 60 + number

    if seconds == 0 and not allow_zero:
        raise ValueError(f"{field_name} must be greater than zero.")
    return f"{seconds:.3f}".rstrip("0").rstrip(".")


def normalize_language(value: str) -> str:
    text = value.strip().lower()
    if not text or text == "auto":
        return ""
    if len(text) != 2 or not text.isalpha():
        raise ValueError("Language must be blank, auto, or a two-letter ISO-639-1 code such as en or ru.")
    return text


class TranscriptionWorker(QThread):
    log_message = pyqtSignal(str)
    completed = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        input_path: Path,
        output_path: Path | None,
        language: str,
        start_time: str,
        duration: str,
        save_output: bool,
    ) -> None:
        super().__init__()
        self.input_path = input_path
        self.output_path = output_path
        self.language = language
        self.start_time = start_time
        self.duration = duration
        self.save_output = save_output
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None

    def run(self) -> None:
        try:
            api_key = load_openrouter_api_key()
            if not api_key:
                raise RuntimeError("OpenRouter API key is missing. Add it in Settings and retry.")

            upload_path = self._prepare_upload_file()
            self.log_message.emit(f"Uploading: {upload_path.name}")
            text = self._transcribe(upload_path, api_key)

            saved_to = ""
            if self.save_output:
                output_path = self.output_path or _default_output_path(self.input_path)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(text, encoding="utf-8")
                saved_to = str(output_path)

            self.completed.emit(text, saved_to)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if self._temp_dir is not None:
                self._temp_dir.cleanup()

    def _prepare_upload_file(self) -> Path:
        suffix = self.input_path.suffix.lower()
        has_range = bool(self.start_time or self.duration)
        if suffix in AUDIO_EXTENSIONS and not has_range:
            return self.input_path
        if suffix not in AUDIO_EXTENSIONS and suffix not in VIDEO_EXTENSIONS:
            raise RuntimeError(f"Unsupported input format: {self.input_path.suffix or '(no extension)'}")

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError(
                "ffmpeg is required for video files and for trimming audio ranges, but it was not found on PATH."
            )

        self._temp_dir = tempfile.TemporaryDirectory(prefix="generaltools_asr_")
        extracted_path = Path(self._temp_dir.name) / f"{self.input_path.stem}.mp3"
        if has_range:
            range_text = f" from {self.start_time or '0'}s"
            if self.duration:
                range_text += f" for {self.duration}s"
            self.log_message.emit(f"Preparing selected audio range{range_text} with ffmpeg...")
        else:
            self.log_message.emit("Extracting audio from video with ffmpeg...")

        command = [ffmpeg, "-y"]
        if self.start_time:
            command.extend(["-ss", self.start_time])
        command.extend(["-i", str(self.input_path)])
        if self.duration:
            command.extend(["-t", self.duration])
        command.extend(
            [
                "-vn",
                "-ac",
                "1",
                "-ar",
                TEMP_AUDIO_SAMPLE_RATE,
                "-acodec",
                "libmp3lame",
                "-b:a",
                TEMP_AUDIO_BITRATE,
                str(extracted_path),
            ]
        )

        result = subprocess.run(command, capture_output=True, text=True, timeout=None)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown ffmpeg error"
            raise RuntimeError(f"ffmpeg audio extraction failed: {detail}")
        size_mb = extracted_path.stat().st_size / (1024 * 1024)
        self.log_message.emit(f"Prepared upload audio: {size_mb:.2f} MB MP3, mono {TEMP_AUDIO_SAMPLE_RATE} Hz.")
        return extracted_path

    def _transcribe(self, upload_path: Path, api_key: str) -> str:
        upload_size_mb = upload_path.stat().st_size / (1024 * 1024)
        self.log_message.emit(f"Sending {upload_size_mb:.2f} MB to OpenRouter model {MODEL_ID}.")
        payload: dict[str, object] = {
            "model": MODEL_ID,
            "input_audio": {
                "data": _audio_base64(upload_path),
                "format": _audio_format(upload_path),
            },
        }
        if self.language:
            payload["language"] = self.language

        request = urllib.request.Request(
            OPENROUTER_TRANSCRIPTIONS_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "HTTP-Referer": "https://localhost/generaltools",
                "X-Title": "General Tools",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                response_payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(_api_error_message(exc)) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach OpenRouter: {exc}") from exc

        if not isinstance(response_payload, dict):
            raise RuntimeError("OpenRouter returned an unexpected response.")
        return _extract_text_from_response(response_payload).strip() + "\n"


class OpenRouterAudioTranscriberWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker: TranscriptionWorker | None = None

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        input_row = QHBoxLayout()
        self.input_path = QLineEdit()
        self.input_path.setPlaceholderText("Select audio or video file")
        browse_input = QPushButton("Browse")
        browse_input.clicked.connect(self._browse_input)
        input_row.addWidget(self.input_path, stretch=1)
        input_row.addWidget(browse_input)
        form.addRow("Input File:", input_row)

        output_row = QHBoxLayout()
        self.output_path = QLineEdit()
        self.output_path.setPlaceholderText("Optional output .txt path")
        browse_output = QPushButton("Save As")
        browse_output.clicked.connect(self._browse_output)
        output_row.addWidget(self.output_path, stretch=1)
        output_row.addWidget(browse_output)
        form.addRow("Output TXT:", output_row)

        self.language_input = QLineEdit()
        self.language_input.setPlaceholderText("Optional, e.g. en or ru. Blank/auto = detect")
        form.addRow("Language:", self.language_input)

        self.start_time_input = QLineEdit()
        self.start_time_input.setPlaceholderText("Optional, seconds, MM:SS, or HH:MM:SS")
        form.addRow("Start Time:", self.start_time_input)

        self.duration_input = QLineEdit()
        self.duration_input.setPlaceholderText("Optional, e.g. 300 or 05:00")
        form.addRow("Duration:", self.duration_input)

        self.save_output = QCheckBox("Save transcript to TXT")
        self.save_output.setChecked(True)
        form.addRow("Options:", self.save_output)
        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("Transcribe")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.clicked.connect(self.start_transcription)
        button_row.addWidget(self.start_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self._clear)
        button_row.addWidget(self.clear_btn)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel("Uses the OpenRouter key saved in Settings.")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

        self.transcript_output = QTextEdit()
        self.transcript_output.setReadOnly(False)
        self.transcript_output.setPlaceholderText("Transcript output")
        main_layout.addWidget(self.transcript_output, stretch=1)

    def _browse_input(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio or Video",
            str(Path.home()),
            (
                "Media files (*.mp3 *.wav *.m4a *.flac *.ogg *.opus *.aac *.aiff *.aif "
                "*.mp4 *.mkv *.mov *.avi *.webm *.wmv *.flv *.mpeg *.mpg *.m4v);;All files (*.*)"
            ),
        )
        if selected:
            input_path = Path(selected)
            self.input_path.setText(str(input_path))
            if not self.output_path.text().strip():
                self.output_path.setText(str(_default_output_path(input_path)))

    def _browse_output(self) -> None:
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Save Transcript",
            self.output_path.text().strip() or str(DEFAULT_OUTPUT_DIR / "transcript.txt"),
            "Text files (*.txt)",
        )
        if selected:
            self.output_path.setText(selected)

    def _clear(self) -> None:
        self.input_path.clear()
        self.output_path.clear()
        self.language_input.clear()
        self.start_time_input.clear()
        self.duration_input.clear()
        self.transcript_output.clear()
        self.status_label.setText("Uses the OpenRouter key saved in Settings.")

    def _set_busy_state(self, is_busy: bool) -> None:
        self.start_btn.setEnabled(not is_busy)
        self.clear_btn.setEnabled(not is_busy)

    def start_transcription(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, "Busy", "A transcription is already running.")
            return

        input_text = self.input_path.text().strip()
        if not input_text:
            QMessageBox.warning(self, "Missing Input", "Please select an audio or video file.")
            return

        input_path = Path(input_text)
        if not input_path.exists():
            QMessageBox.warning(self, "Missing File", f"Input file not found:\n{input_path}")
            return

        output_path_text = self.output_path.text().strip()
        output_path = Path(output_path_text) if output_path_text else None
        try:
            language = normalize_language(self.language_input.text())
            start_time = parse_media_time(
                self.start_time_input.text(),
                "Start Time",
                allow_zero=True,
            )
            duration = parse_media_time(
                self.duration_input.text(),
                "Duration",
                allow_zero=False,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Input", str(exc))
            return

        self.transcript_output.clear()
        self.status_label.setText("Transcription running...")
        self._set_busy_state(True)

        self._worker = TranscriptionWorker(
            input_path=input_path,
            output_path=output_path,
            language=language,
            start_time=start_time,
            duration=duration,
            save_output=self.save_output.isChecked(),
        )
        self._worker.log_message.connect(self._on_log)
        self._worker.completed.connect(self._on_completed)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def _on_log(self, message: str) -> None:
        self.status_label.setText(message)

    def _on_completed(self, text: str, saved_to: str) -> None:
        self.transcript_output.setPlainText(text)
        if saved_to:
            self.status_label.setText(f"Transcript saved: {saved_to}")
        else:
            self.status_label.setText("Transcript completed.")
        self._set_busy_state(False)

    def _on_failed(self, message: str) -> None:
        self.status_label.setText(message)
        QMessageBox.critical(self, "Transcription Failed", message)
        self._set_busy_state(False)

    def _on_worker_finished(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="openrouter_audio_transcriber",
        name="OpenRouter Audio Transcriber",
        description=(
            "Convert local audio or video files to text with OpenRouter "
            "Qwen3 ASR Flash, using the saved OpenRouter API key."
        ),
        create_widget=OpenRouterAudioTranscriberWidget,
    )
