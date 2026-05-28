from __future__ import annotations

import json
import os
import shutil
import subprocess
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
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = Path(__file__).resolve().parent
CHAT_PAGE = PLUGIN_DIR / "llm_chat.html"
DEFAULT_PORT = "8004"
DEFAULT_MODELS_DIR = ROOT / "bundled_projects" / "llm_models"
DEFAULT_MODEL_PATH = DEFAULT_MODELS_DIR / "Qwen_Qwen3.5-4B-Q4_K_M.gguf"
DEFAULT_SERVER_ARGS = "--host 127.0.0.1 --jinja -ngl 999 -fa auto -c 16384 -b 1024 -ub 128 --alias qwen3.5-4b"

MODEL_OPTIONS = {
    "qwen35_4b_q4_k_m": {
        "label": "Qwen3.5 4B Q4_K_M - default, balanced",
        "repo": "bartowski/Qwen_Qwen3.5-4B-GGUF",
        "filename": "Qwen_Qwen3.5-4B-Q4_K_M.gguf",
    },
    "qwen35_4b_q5_k_m": {
        "label": "Qwen3.5 4B Q5_K_M - better quality",
        "repo": "bartowski/Qwen_Qwen3.5-4B-GGUF",
        "filename": "Qwen_Qwen3.5-4B-Q5_K_M.gguf",
    },
    "qwen35_4b_q6_k": {
        "label": "Qwen3.5 4B Q6_K - high quality",
        "repo": "bartowski/Qwen_Qwen3.5-4B-GGUF",
        "filename": "Qwen_Qwen3.5-4B-Q6_K.gguf",
    },
    "qwen35_4b_q8_0": {
        "label": "Qwen3.5 4B Q8_0 - largest 4B quant",
        "repo": "bartowski/Qwen_Qwen3.5-4B-GGUF",
        "filename": "Qwen_Qwen3.5-4B-Q8_0.gguf",
    },
    "qwen3_4b_q4_k_m": {
        "label": "Qwen3 4B Q4_K_M - older fallback",
        "repo": "Qwen/Qwen3-4B-GGUF",
        "filename": "Qwen3-4B-Q4_K_M.gguf",
    },
}


class LocalLlmServerWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._server_process = QProcess(self)
        self._server_process.readyReadStandardOutput.connect(self._append_server_stdout)
        self._server_process.readyReadStandardError.connect(self._append_server_stderr)
        self._server_process.stateChanged.connect(self._on_server_state_changed)
        self._server_process.finished.connect(self._on_server_finished)

        self._task_process = QProcess(self)
        self._task_process.readyReadStandardOutput.connect(self._append_task_stdout)
        self._task_process.readyReadStandardError.connect(self._append_task_stderr)
        self._task_process.stateChanged.connect(self._on_task_state_changed)
        self._task_process.finished.connect(self._on_task_finished)

        self._settings_path = self._resolve_settings_path()
        settings = self._normalize_settings(self._load_settings())

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        exe_row = QHBoxLayout()
        self.server_exe_input = QLineEdit(settings.get("server_exe", self._default_server_exe()))
        browse_exe_btn = QPushButton("Browse")
        browse_exe_btn.clicked.connect(self._browse_server_exe)
        detect_exe_btn = QPushButton("Detect")
        detect_exe_btn.clicked.connect(self.detect_server_exe)
        exe_row.addWidget(self.server_exe_input, stretch=1)
        exe_row.addWidget(browse_exe_btn)
        exe_row.addWidget(detect_exe_btn)
        form.addRow("llama-server.exe:", exe_row)

        self.download_model_combo = QComboBox()
        for model_id, model in MODEL_OPTIONS.items():
            self.download_model_combo.addItem(model["label"], model_id)
        selected_model = settings.get("download_model", "qwen35_4b_q4_k_m")
        selected_index = self.download_model_combo.findData(selected_model)
        self.download_model_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
        self.download_model_combo.currentIndexChanged.connect(self._on_download_model_changed)
        form.addRow("Download Model:", self.download_model_combo)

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
        form.addRow("GGUF Model:", model_row)

        self.port_input = QLineEdit(settings.get("port", DEFAULT_PORT))
        self.port_input.setPlaceholderText("Default 8004, separate from gpt4free/ASR/TTS")
        form.addRow("Server Port:", self.port_input)

        self.server_args_input = QLineEdit(settings.get("server_args", DEFAULT_SERVER_ARGS))
        self.server_args_input.setPlaceholderText("llama-server args, without --port and -m")
        form.addRow("Server Args:", self.server_args_input)

        self.serve_page_checkbox = QCheckBox("Serve bundled chat page from llama-server")
        self.serve_page_checkbox.setChecked(settings.get("serve_page", True))
        form.addRow("Chat Page:", self.serve_page_checkbox)

        self.enable_tools_checkbox = QCheckBox("Enable llama.cpp built-in tools: file read/write/search and shell commands")
        self.enable_tools_checkbox.setChecked(settings.get("enable_tools", False))
        form.addRow("Agent Tools:", self.enable_tools_checkbox)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.install_btn = QPushButton("Install llama.cpp (winget)")
        self.install_btn.clicked.connect(self.install_llama_cpp)
        button_row.addWidget(self.install_btn)

        self.check_btn = QPushButton("Check Requirements")
        self.check_btn.clicked.connect(self.check_requirements)
        button_row.addWidget(self.check_btn)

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

        self.test_btn = QPushButton("Test Prompt")
        self.test_btn.clicked.connect(self.test_prompt)
        button_row.addWidget(self.test_btn)
        main_layout.addLayout(button_row)

        tools_row = QHBoxLayout()
        self.check_port_btn = QPushButton("Check Port")
        self.check_port_btn.clicked.connect(self.check_port_status)
        tools_row.addWidget(self.check_port_btn)

        self.stop_port_owner_btn = QPushButton("Stop Port Owner")
        self.stop_port_owner_btn.clicked.connect(self.stop_port_owner)
        tools_row.addWidget(self.stop_port_owner_btn)

        self.open_server_btn = QPushButton("Open Server UI")
        self.open_server_btn.clicked.connect(self.open_server_url)
        tools_row.addWidget(self.open_server_btn)

        self.open_chat_btn = QPushButton("Open Chat Test Page")
        self.open_chat_btn.clicked.connect(self.open_chat_page)
        tools_row.addWidget(self.open_chat_btn)

        self.open_models_btn = QPushButton("Open Models Folder")
        self.open_models_btn.clicked.connect(self.open_models_folder)
        tools_row.addWidget(self.open_models_btn)

        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        tools_row.addWidget(clear_btn)
        tools_row.addStretch()
        main_layout.addLayout(tools_row)

        self.status_label = QLabel("Status: Idle")
        main_layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("llama.cpp setup, server, and chat output will appear here.")
        main_layout.addWidget(self.log_output, stretch=1)

        self.refresh_local_models()

    def _resolve_settings_path(self) -> Path:
        settings_dir = ROOT / "app_data"
        settings_dir.mkdir(parents=True, exist_ok=True)
        return settings_dir / "local_llm_server.json"

    def _load_settings(self) -> dict:
        if not self._settings_path.exists():
            return {}
        try:
            return json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _normalize_settings(self, settings: dict) -> dict:
        normalized = dict(settings)
        if normalized.get("port") in (None, "", "8001", "8002", "8003", "8082"):
            normalized["port"] = DEFAULT_PORT
        if normalized.get("model_path") in (None, ""):
            normalized["model_path"] = str(DEFAULT_MODEL_PATH)
        if normalized.get("download_model") not in MODEL_OPTIONS:
            normalized["download_model"] = "qwen35_4b_q4_k_m"
        if normalized.get("server_args") in (
            None,
            "",
            "--host 127.0.0.1 --jinja -ngl auto -fa -c 8192 --alias qwen3.5-4b",
            "--host 127.0.0.1 --jinja -ngl 999 -fa -c 16384 -b 1024 -ub 128 --alias qwen3.5-4b",
        ):
            normalized["server_args"] = DEFAULT_SERVER_ARGS
        if normalized.get("serve_page") is None:
            normalized["serve_page"] = True
        if normalized.get("enable_tools") is None:
            normalized["enable_tools"] = False
        return normalized

    def _save_settings(self) -> None:
        payload = {
            "server_exe": self.server_exe_input.text().strip(),
            "model_path": self.model_path_input.text().strip(),
            "port": self.port_input.text().strip(),
            "server_args": self.server_args_input.text().strip(),
            "serve_page": self.serve_page_checkbox.isChecked(),
            "enable_tools": self.enable_tools_checkbox.isChecked(),
            "download_model": self.download_model_combo.currentData(),
        }
        self._settings_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @staticmethod
    def _ps_quote(value: Path | str) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def _default_server_exe(self) -> str:
        found = self._find_llama_server_exe()
        return found or "llama-server.exe"

    def _server_exe(self) -> str:
        return self.server_exe_input.text().strip()

    @staticmethod
    def _find_llama_server_exe() -> str | None:
        found = shutil.which("llama-server.exe") or shutil.which("llama-server")
        if found:
            return found
        search_roots = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
            Path(os.environ.get("ProgramFiles", "")),
        ]
        for root in search_roots:
            if not root.exists():
                continue
            try:
                for candidate in root.rglob("llama-server.exe"):
                    return str(candidate)
            except OSError:
                continue
        return None

    def _resolved_server_exe(self) -> str | None:
        raw = self._server_exe()
        if not raw:
            return self._find_llama_server_exe()
        candidate = Path(raw)
        if candidate.exists():
            return str(candidate)
        return shutil.which(raw) or self._find_llama_server_exe()

    def _model_path(self) -> Path:
        return Path(self.model_path_input.text().strip())

    def _models_dir(self) -> Path:
        return self._model_path().parent if self._model_path().parent else DEFAULT_MODELS_DIR

    def _expected_port(self) -> int | None:
        raw = self.port_input.text().strip()
        try:
            port = int(raw)
        except ValueError:
            return None
        return port if 1 <= port <= 65535 else None

    def _find_port_pid(self, port: int) -> int | None:
        try:
            result = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, check=False)
        except Exception:
            return None
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            if parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
                try:
                    return int(parts[4])
                except ValueError:
                    return None
        return None

    def _selected_download_model(self) -> dict:
        model_id = self.download_model_combo.currentData()
        return MODEL_OPTIONS.get(model_id, MODEL_OPTIONS["qwen35_4b_q4_k_m"])

    def _download_model_path(self) -> Path:
        return DEFAULT_MODELS_DIR / self._selected_download_model()["filename"]

    def _browse_server_exe(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select llama-server.exe",
            self.server_exe_input.text().strip() or str(ROOT),
            "Executables (*.exe);;All files (*.*)",
        )
        if selected:
            self.server_exe_input.setText(selected)
            self._save_settings()

    def _browse_model_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select GGUF Model",
            self.model_path_input.text().strip() or str(DEFAULT_MODELS_DIR),
            "GGUF models (*.gguf);;All files (*.*)",
        )
        if selected:
            self.model_path_input.setText(selected)
            self._save_settings()
            self.refresh_local_models()

    def _on_download_model_changed(self) -> None:
        target_path = self._download_model_path()
        if not self._model_path().exists():
            self.model_path_input.setText(str(target_path))
        self._save_settings()

    def _on_local_model_selected(self) -> None:
        path = self.local_model_combo.currentData()
        if path:
            self.model_path_input.setText(path)
            self._save_settings()

    def detect_server_exe(self) -> None:
        found = self._find_llama_server_exe()
        if found:
            self.server_exe_input.setText(found)
            self.log_output.append(f"> Found llama-server: {found}")
            self.status_label.setText("Status: llama-server detected")
            self._save_settings()
        else:
            QMessageBox.information(self, "Not Found", "llama-server was not found in PATH.")

    def refresh_local_models(self) -> None:
        current_model = str(self._model_path())
        search_dirs = [DEFAULT_MODELS_DIR, self._models_dir()]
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
                self.local_model_combo.addItem(f"{model_path.name} - {model_path.parent}", str(model_path))
                if str(model_path) == current_model:
                    selected_index = self.local_model_combo.count() - 1
            self.local_model_combo.setCurrentIndex(selected_index)
            if not Path(current_model).exists():
                self.model_path_input.setText(self.local_model_combo.currentData())
        self.local_model_combo.blockSignals(False)

    def _can_start_task(self, name: str) -> bool:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Busy", f"A task is already running. Wait before starting {name}.")
            return False
        if self._server_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Server Running", f"Stop the server before starting {name}.")
            return False
        return True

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

    def install_llama_cpp(self) -> None:
        if not self._can_start_task("llama.cpp install"):
            return
        command = "winget install --id ggml.llamacpp --exact --accept-package-agreements --accept-source-agreements"
        self._start_task(command, "> Installing llama.cpp via winget")

    def check_requirements(self) -> None:
        if not self._can_start_task("requirement check"):
            return
        command = (
            "$ErrorActionPreference='Continue'; "
            "Write-Output 'Local LLM server requirements:'; "
            "foreach ($tool in @('llama-server.exe','llama-server','curl.exe','winget')) { "
            "$cmd = Get-Command $tool -ErrorAction SilentlyContinue; "
            "if ($cmd) { Write-Output (\"OK  {0}: {1}\" -f $tool,$cmd.Source) } "
            "else { Write-Output (\"MISSING  {0}\" -f $tool) } "
            "}; "
            "Write-Output ''; "
            f"if (Test-Path {self._ps_quote(self._model_path())}) {{ Write-Output 'OK  selected model exists' }} "
            "else { Write-Output 'MISSING  selected GGUF model' }"
        )
        self._start_task(command, "> Checking local LLM requirements")

    def download_selected_model(self) -> None:
        if not self._can_start_task("model download"):
            return
        model = self._selected_download_model()
        target_path = self._download_model_path()
        model_url = f"https://huggingface.co/{model['repo']}/resolve/main/{model['filename']}"
        self.model_path_input.setText(str(target_path))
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

    def start_server(self) -> None:
        if self._server_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Already Running", "LLM server is already running.")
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
        model_path = self._model_path()
        if not model_path.exists():
            QMessageBox.warning(self, "Missing Model", "Download/select a GGUF model first.")
            return

        exe = self._server_exe()
        resolved_exe = self._resolved_server_exe()
        if resolved_exe is None:
            QMessageBox.warning(
                self,
                "Missing llama-server",
                "llama-server was not found. Install llama.cpp with winget or browse to llama-server.exe.",
            )
            self.log_output.append("> Start blocked: llama-server was not found. Use 'Install llama.cpp (winget)' or browse to llama-server.exe.")
            return
        args = self.server_args_input.text().strip()
        command = f"& {self._ps_quote(resolved_exe)} --port {port} {args} -m {self._ps_quote(model_path)}"
        if self.serve_page_checkbox.isChecked():
            command += f" --path {self._ps_quote(PLUGIN_DIR)}"
        if self.enable_tools_checkbox.isChecked():
            command += " --tools"
            self.log_output.append("> Agent tools enabled: model may read/write/search files and request shell commands.")

        self._save_settings()
        self.log_output.append(f"> Starting LLM server on http://127.0.0.1:{port}")
        self.log_output.append(f"> Command: {command}")
        self._server_process.setWorkingDirectory(str(ROOT))
        self._server_process.start("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
        if not self._server_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start llama-server.")
            return
        self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def stop_server(self) -> None:
        if self._server_process.state() == QProcess.ProcessState.NotRunning:
            self._stop_port_owner(confirm=False)
            return
        self.log_output.append("> Stopping LLM server...")
        self._server_process.terminate()
        if not self._server_process.waitForFinished(2500):
            self._server_process.kill()
            self._server_process.waitForFinished(1000)
        self._stop_port_owner(confirm=False)

    def test_prompt(self) -> None:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Busy", "A task is already running.")
            return
        if self._server_process.state() == QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Server Not Running", "Start the LLM server before testing.")
            return
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        payload = {
            "model": "qwen3.5-4b",
            "messages": [{"role": "user", "content": "/no_think\nReply with one short sentence confirming the local model is running."}],
            "max_tokens": 256,
            "temperature": 0.2,
            "stream": False,
        }
        body = json.dumps(payload).replace("'", "''")
        command = (
            f"$body='{body}'; "
            f"curl.exe -sS --fail-with-body -H 'Content-Type: application/json' -d $body "
            f"http://127.0.0.1:{port}/v1/chat/completions"
        )
        self._start_task(command, "> Testing /v1/chat/completions")

    def check_port_status(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        message = f"Port {port} is free." if pid is None else f"Port {port} is in use by PID {pid}."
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
            answer = QMessageBox.question(self, "Stop Existing Process", f"Kill PID {pid} listening on port {port}?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], check=False, capture_output=True, text=True)
        except Exception as exc:
            if confirm:
                QMessageBox.critical(self, "Kill Failed", f"Failed to stop PID {pid}:\n{exc}")
            self.log_output.append(f"> Failed to stop PID {pid}: {exc}")
            return
        self.log_output.append(f"> Stopped PID {pid} on port {port}")
        self.status_label.setText(f"Stopped PID {pid} on port {port}")

    def open_server_url(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Server port must be an integer between 1 and 65535.")
            return
        os.startfile(f"http://127.0.0.1:{port}")

    def open_chat_page(self) -> None:
        port = self._expected_port()
        if port is not None and self._server_process.state() != QProcess.ProcessState.NotRunning:
            os.startfile(f"http://127.0.0.1:{port}/llm_chat.html")
            return
        if not CHAT_PAGE.exists():
            QMessageBox.warning(self, "Missing Page", f"Chat page not found:\n{CHAT_PAGE}")
            return
        os.startfile(str(CHAT_PAGE))

    def open_models_folder(self) -> None:
        folder = self._models_dir()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))

    def _start_task(self, command: str, log_line: str) -> None:
        self._save_settings()
        self.log_output.append(log_line)
        self.log_output.append(f"> Command: {command}")
        self._task_process.setWorkingDirectory(str(ROOT))
        self._task_process.start("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
        if not self._task_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start task process.")

    def _append_server_stdout(self) -> None:
        self._append_process_text(self._server_process)

    def _append_server_stderr(self) -> None:
        self._append_process_text(self._server_process, stderr=True)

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

    def _on_server_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        elif state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting")
        else:
            self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def _on_server_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> LLM server finished with exit code {exit_code}")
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
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        server_running = self._server_process.state() != QProcess.ProcessState.NotRunning
        task_running = self._task_process.state() != QProcess.ProcessState.NotRunning
        port_occupied = False
        port = self._expected_port()
        if port is not None:
            port_occupied = self._find_port_pid(port) is not None
        self.install_btn.setEnabled(not server_running and not task_running)
        self.check_btn.setEnabled(not server_running and not task_running)
        self.download_model_btn.setEnabled(not server_running and not task_running)
        self.start_btn.setEnabled(not server_running and not task_running)
        self.stop_btn.setEnabled((server_running or port_occupied) and not task_running)
        self.test_btn.setEnabled(server_running and not task_running)
        self.check_port_btn.setEnabled(not task_running)
        self.stop_port_owner_btn.setEnabled(port_occupied and not task_running)
        self.open_server_btn.setEnabled(not task_running)
        self.open_chat_btn.setEnabled(not task_running)
        self.open_models_btn.setEnabled(not task_running)


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="local_llm_server",
        name="Local LLM Server",
        description=(
            "Run llama.cpp directly with a local Qwen GGUF model, expose an OpenAI-compatible "
            "chat endpoint, and test prompts from a bundled browser page."
        ),
        create_widget=LocalLlmServerWidget,
    )
