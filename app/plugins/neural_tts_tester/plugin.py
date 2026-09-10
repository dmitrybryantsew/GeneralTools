from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = ROOT / "app_data" / "neural_tts_tester"
DEFAULT_MODEL_DIR = DEFAULT_OUTPUT_DIR / "models"
DEFAULT_ONNX_MODEL = DEFAULT_MODEL_DIR / "kokoro-v1.0.onnx"
DEFAULT_ONNX_VOICES = DEFAULT_MODEL_DIR / "voices-v1.0.bin"
DEFAULT_ONNX_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
DEFAULT_ONNX_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"


ENGINE_DEFAULTS = {
    "kokoro": {
        "label": "Kokoro TTS",
        "install": "kokoro soundfile",
        "voice": "af_heart",
        "lang_code": "a",
        "model_id": "",
    },
    "kokoro_onnx_directml": {
        "label": "Kokoro ONNX DirectML",
        "install": "kokoro-onnx onnxruntime-directml soundfile",
        "voice": "af_heart",
        "lang_code": "a",
        "model_id": "",
    },
    "kitten": {
        "label": "KittenTTS",
        "install": "kittentts soundfile",
        "voice": "expr-voice-2-f",
        "lang_code": "",
        "model_id": "KittenML/kitten-tts-nano-0.1",
    },
}


class NeuralTtsTesterWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._append_output)
        self._process.readyReadStandardError.connect(self._append_output)
        self._process.stateChanged.connect(self._on_state_changed)
        self._process.finished.connect(self._on_finished)
        self._last_output_path: Path | None = None

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.engine_combo = QComboBox()
        for engine_id, config in ENGINE_DEFAULTS.items():
            self.engine_combo.addItem(config["label"], engine_id)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        form.addRow("Engine:", self.engine_combo)

        self.python_input = QLineEdit(sys.executable)
        form.addRow("Python:", self._path_row(self.python_input, self._browse_python))

        self.install_input = QLineEdit()
        form.addRow("Pip Packages:", self.install_input)

        self.voice_input = QLineEdit()
        form.addRow("Voice:", self.voice_input)

        engine_row = QHBoxLayout()
        self.lang_code_input = QLineEdit()
        self.lang_code_input.setPlaceholderText("Kokoro lang code")
        self.model_id_input = QLineEdit()
        self.model_id_input.setPlaceholderText("KittenTTS model id")
        engine_row.addWidget(self.lang_code_input)
        engine_row.addWidget(self.model_id_input)
        form.addRow("Engine Args:", engine_row)

        self.speed_input = QLineEdit("1.0")
        form.addRow("Speed:", self.speed_input)

        self.output_dir_input = QLineEdit(str(DEFAULT_OUTPUT_DIR))
        form.addRow("Output Dir:", self._path_row(self.output_dir_input, self._browse_output_dir, folder=True))

        self.onnx_model_input = QLineEdit(str(DEFAULT_ONNX_MODEL))
        form.addRow("ONNX Model:", self._path_row(self.onnx_model_input, self._browse_onnx_model))

        self.onnx_voices_input = QLineEdit(str(DEFAULT_ONNX_VOICES))
        form.addRow("ONNX Voices:", self._path_row(self.onnx_voices_input, self._browse_onnx_voices))

        layout.addLayout(form)

        self.text_input = QPlainTextEdit()
        self.text_input.setPlainText(
            "This is a local neural text to speech test. "
            "The goal is to compare latency, clarity, and voice quality on this PC."
        )
        layout.addWidget(self.text_input)

        button_row = QHBoxLayout()
        self.install_btn = QPushButton("Install Engine Packages")
        self.install_btn.clicked.connect(self.install_packages)
        button_row.addWidget(self.install_btn)

        self.download_onnx_btn = QPushButton("Download ONNX Assets")
        self.download_onnx_btn.clicked.connect(self.download_onnx_assets)
        button_row.addWidget(self.download_onnx_btn)

        self.run_btn = QPushButton("Generate WAV")
        self.run_btn.clicked.connect(self.generate_audio)
        button_row.addWidget(self.run_btn)

        self.open_btn = QPushButton("Open Output")
        self.open_btn.clicked.connect(self.open_output)
        self.open_btn.setEnabled(False)
        button_row.addWidget(self.open_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop_process)
        self.stop_btn.setEnabled(False)
        button_row.addWidget(self.stop_btn)
        button_row.addStretch()
        layout.addLayout(button_row)

        self.status_label = QLabel("Status: Idle")
        layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(self.log_output, stretch=1)

        self._on_engine_changed()

    def _path_row(self, line_edit: QLineEdit, callback, folder: bool = False) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(line_edit)
        button = QPushButton("Browse")
        button.clicked.connect(callback)
        row.addWidget(button)
        return widget

    def _browse_python(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Python executable",
            str(Path(sys.executable).parent),
            "Python executable (python.exe);;All files (*.*)",
        )
        if selected:
            self.python_input.setText(selected)

    def _browse_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select output directory",
            self.output_dir_input.text().strip() or str(DEFAULT_OUTPUT_DIR),
        )
        if selected:
            self.output_dir_input.setText(selected)

    def _browse_onnx_model(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Kokoro ONNX model",
            str(Path(self.onnx_model_input.text().strip() or str(DEFAULT_ONNX_MODEL)).parent),
            "ONNX model (*.onnx);;All files (*.*)",
        )
        if selected:
            self.onnx_model_input.setText(selected)

    def _browse_onnx_voices(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Kokoro ONNX voices file",
            str(Path(self.onnx_voices_input.text().strip() or str(DEFAULT_ONNX_VOICES)).parent),
            "Kokoro voices (*.bin);;All files (*.*)",
        )
        if selected:
            self.onnx_voices_input.setText(selected)

    def _on_engine_changed(self) -> None:
        config = ENGINE_DEFAULTS[self._engine()]
        self.install_input.setText(config["install"])
        self.voice_input.setText(config["voice"])
        self.lang_code_input.setText(config["lang_code"])
        self.model_id_input.setText(config["model_id"])
        is_onnx = self._engine() == "kokoro_onnx_directml"
        self.onnx_model_input.setEnabled(is_onnx)
        self.onnx_voices_input.setEnabled(is_onnx)
        self.download_onnx_btn.setEnabled(is_onnx and self._process.state() == QProcess.ProcessState.NotRunning)

    def install_packages(self) -> None:
        packages = self.install_input.text().strip()
        if not packages:
            QMessageBox.warning(self, "No Packages", "Enter pip packages to install.")
            return
        python_path = self._python_path()
        if not python_path.exists():
            QMessageBox.warning(self, "Missing Python", "Python executable does not exist.")
            return
        if self._engine() == "kokoro_onnx_directml":
            self._install_directml_packages(python_path)
            return
        args = ["-m", "pip", "install", *packages.split()]
        self._start_process(python_path, args, f"> Installing: {packages}")

    def _install_directml_packages(self, python_path: Path) -> None:
        code = (
            "import subprocess, sys; "
            "commands=["
            "[sys.executable,'-m','pip','install','kokoro-onnx','soundfile','onnxruntime-directml'],"
            "[sys.executable,'-m','pip','uninstall','-y','onnxruntime'],"
            "[sys.executable,'-m','pip','install','--force-reinstall','onnxruntime-directml']"
            "]; "
            "\nfor command in commands:\n"
            "    print('> ' + ' '.join(command), flush=True)\n"
            "    result=subprocess.run(command)\n"
            "    if result.returncode != 0:\n"
            "        raise SystemExit(result.returncode)\n"
            "\nimport onnxruntime as ort\n"
            "print('ONNX providers: ' + ', '.join(ort.get_available_providers()), flush=True)\n"
        )
        self._start_process(python_path, ["-c", code], "> Installing Kokoro ONNX DirectML packages")

    def download_onnx_assets(self) -> None:
        python_path = self._python_path()
        if not python_path.exists():
            QMessageBox.warning(self, "Missing Python", "Python executable does not exist.")
            return
        model_path = Path(self.onnx_model_input.text().strip() or str(DEFAULT_ONNX_MODEL))
        voices_path = Path(self.onnx_voices_input.text().strip() or str(DEFAULT_ONNX_VOICES))
        model_path.parent.mkdir(parents=True, exist_ok=True)
        voices_path.parent.mkdir(parents=True, exist_ok=True)
        code = (
            "import pathlib, urllib.request; "
            f"items=[({DEFAULT_ONNX_MODEL_URL!r},{str(model_path)!r}),({DEFAULT_ONNX_VOICES_URL!r},{str(voices_path)!r})]; "
            "\nfor url,path in items:\n"
            "    target=pathlib.Path(path); target.parent.mkdir(parents=True, exist_ok=True)\n"
            "    if target.exists() and target.stat().st_size > 0:\n"
            "        print(f'Already exists: {target}', flush=True); continue\n"
            "    partial=target.with_suffix(target.suffix + '.part')\n"
            "    print(f'Downloading {url} -> {target}', flush=True)\n"
            "    urllib.request.urlretrieve(url, partial)\n"
            "    partial.replace(target)\n"
            "    print(f'Done: {target}', flush=True)\n"
        )
        self._start_process(python_path, ["-c", code], "> Downloading Kokoro ONNX assets")

    def generate_audio(self) -> None:
        python_path = self._python_path()
        if not python_path.exists():
            QMessageBox.warning(self, "Missing Python", "Python executable does not exist.")
            return
        text = self.text_input.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "No Text", "Enter text to synthesize.")
            return
        try:
            speed = float(self.speed_input.text().strip() or "1.0")
            if speed <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Invalid Speed", "Speed must be a positive number.")
            return

        output_dir = Path(self.output_dir_input.text().strip() or str(DEFAULT_OUTPUT_DIR))
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{self._engine()}_{time.strftime('%Y%m%d_%H%M%S')}.wav"
        text_path = output_dir / "last_input.txt"
        text_path.write_text(text, encoding="utf-8")

        args = [
            "-m",
            "app.plugins.neural_tts_tester.cli",
            self._engine(),
            "--text-file",
            str(text_path),
            "--output",
            str(output_path),
            "--voice",
            self.voice_input.text().strip(),
            "--speed",
            f"{speed:g}",
        ]
        if self._engine() in {"kokoro", "kokoro_onnx_directml"}:
            args.extend(["--lang-code", self.lang_code_input.text().strip() or "a"])
            if self._engine() == "kokoro_onnx_directml":
                model_path = Path(self.onnx_model_input.text().strip() or str(DEFAULT_ONNX_MODEL))
                voices_path = Path(self.onnx_voices_input.text().strip() or str(DEFAULT_ONNX_VOICES))
                args.extend(["--onnx-model", str(model_path), "--onnx-voices", str(voices_path)])
        else:
            args.extend(["--model-id", self.model_id_input.text().strip() or ENGINE_DEFAULTS["kitten"]["model_id"]])

        self._last_output_path = output_path
        self.open_btn.setEnabled(False)
        self._start_process(python_path, args, f"> Generating {output_path.name}")

    def open_output(self) -> None:
        if self._last_output_path is None or not self._last_output_path.exists():
            QMessageBox.warning(self, "Missing Output", "No generated output file exists yet.")
            return
        os.startfile(str(self._last_output_path))

    def stop_process(self) -> None:
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        pid = self._process.processId()
        self.log_output.append(f"\n> Stop requested for PID {pid}")
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True, text=True)
        self._process.kill()

    def _start_process(self, program: Path, args: list[str], heading: str) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Process Running", "Stop the current process before starting another.")
            return
        self.log_output.clear()
        self.log_output.append(heading)
        self.log_output.append("> " + " ".join([str(program), *args]))
        self._process.setWorkingDirectory(str(ROOT))
        self._process.start(str(program), args)

    def _append_output(self) -> None:
        data = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        if data:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(data)
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)

    def _on_state_changed(self, state: QProcess.ProcessState) -> None:
        running = state != QProcess.ProcessState.NotRunning
        self.install_btn.setEnabled(not running)
        self.run_btn.setEnabled(not running)
        self.download_onnx_btn.setEnabled(not running and self._engine() == "kokoro_onnx_directml")
        self.stop_btn.setEnabled(running)
        if state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting")
        elif state == QProcess.ProcessState.Running:
            self.status_label.setText("Status: Running")
        else:
            self.status_label.setText("Status: Idle")

    def _on_finished(self, exit_code: int, _exit_status: QProcess.ExitStatus) -> None:
        self.log_output.append(f"\n> Finished with exit code {exit_code}")
        self.status_label.setText(f"Status: Finished with exit code {exit_code}")
        self.open_btn.setEnabled(exit_code == 0 and self._last_output_path is not None and self._last_output_path.exists())

    def _engine(self) -> str:
        return str(self.engine_combo.currentData() or "kokoro")

    def _python_path(self) -> Path:
        return Path(self.python_input.text().strip())


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="neural_tts_tester",
        name="Neural TTS Tester",
        description="Install and test Kokoro TTS or KittenTTS locally, then compare generated WAV output on this PC.",
        create_widget=NeuralTtsTesterWidget,
    )
