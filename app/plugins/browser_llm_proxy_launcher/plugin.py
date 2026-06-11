from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


ROOT = Path(__file__).resolve().parents[3]
BUNDLED_PROJECTS = ROOT / "bundled_projects"
SETTINGS_PATH = ROOT / "app_data" / "browser_llm_proxy_launcher.json"


@dataclass(frozen=True)
class ProxyDefinition:
    key: str
    title: str
    repo_url: str
    folder_name: str
    default_port: int
    base_url: str
    model: str
    start_script: str
    auth_script: str
    chrome_auth_script: str | None = None
    chrome_start_script: str | None = None
    health_endpoint: str = "/health"
    chat_endpoint: str = "/chat/completions"


PROXIES = [
    ProxyDefinition(
        key="qwen",
        title="Qwen Free Browser Proxy",
        repo_url="https://github.com/dmitrybryantsew/FreeQwenApi-AgentProxy.git",
        folder_name="FreeQwenApi",
        default_port=3264,
        base_url="http://127.0.0.1:3264/api",
        model="qwen3-coder-plus",
        start_script="START_PROXY.ps1",
        auth_script="AUTH_QWEN.ps1",
        chrome_auth_script="OPEN_QWEN_CHROME.ps1",
        chrome_start_script="START_PROXY_CHROME.ps1",
    ),
    ProxyDefinition(
        key="zai",
        title="Z.AI Free Browser Proxy",
        repo_url="https://github.com/dmitrybryantsew/ZaiFreeChatProxy.git",
        folder_name="ZaiFreeChatProxy",
        default_port=3266,
        base_url="http://127.0.0.1:3266/api",
        model="z-ai-free-chat",
        start_script="START_PROXY.ps1",
        auth_script="AUTH_ZAI.ps1",
        chrome_auth_script="AUTH_ZAI_CHROME.ps1",
    ),
    ProxyDefinition(
        key="deepseek",
        title="DeepSeek Free Browser Proxy",
        repo_url="https://github.com/dmitrybryantsew/FreeDeepseekAPI-AgentProxy.git",
        folder_name="FreeDeepseekAPI",
        default_port=9655,
        base_url="http://127.0.0.1:9655",
        model="deepseek-chat",
        start_script="START_PROXY.ps1",
        auth_script="AUTH_DEEPSEEK.ps1",
        health_endpoint="/health",
        chat_endpoint="/v1/chat/completions",
    ),
]


HERMES_PROVIDER_PRESETS = {
    "deepseek-free": {
        "label": "DeepSeek Free",
        "base_url": "http://localhost:9655/v1",
        "model": "deepseek-chat",
    },
    "qwen-free": {
        "label": "Qwen Free",
        "base_url": "http://localhost:3264/api",
        "model": "qwen3-coder-plus",
    },
    "z-ai-free": {
        "label": "Z.AI Free",
        "base_url": "http://localhost:3266/api",
        "model": "z-ai-free-chat",
    },
}


class ProxyTab(QWidget):
    def __init__(self, definition: ProxyDefinition, settings: dict) -> None:
        super().__init__()
        self.definition = definition
        self._process = QProcess(self)
        self._process.readyReadStandardOutput.connect(self._append_stdout)
        self._process.readyReadStandardError.connect(self._append_stderr)
        self._process.stateChanged.connect(self._on_process_state_changed)
        self._process.finished.connect(self._on_process_finished)

        self._task_process = QProcess(self)
        self._task_process.readyReadStandardOutput.connect(self._append_task_stdout)
        self._task_process.readyReadStandardError.connect(self._append_task_stderr)
        self._task_process.stateChanged.connect(self._on_task_state_changed)
        self._task_process.finished.connect(self._on_task_finished)

        proxy_settings = settings.get(definition.key, {})
        default_path = BUNDLED_PROJECTS / definition.folder_name

        layout = QVBoxLayout(self)
        form = QFormLayout()

        path_row = QHBoxLayout()
        self.project_path_input = QLineEdit(proxy_settings.get("project_path", str(default_path)))
        self.open_folder_btn = QPushButton("Open Folder")
        self.open_folder_btn.clicked.connect(self.open_project_folder)
        path_row.addWidget(self.project_path_input, stretch=1)
        path_row.addWidget(self.open_folder_btn)
        form.addRow("Project Path:", path_row)

        self.repo_url_input = QLineEdit(proxy_settings.get("repo_url", definition.repo_url))
        form.addRow("Git Repo:", self.repo_url_input)

        self.base_url_input = QLineEdit(proxy_settings.get("base_url", definition.base_url))
        form.addRow("Base URL:", self.base_url_input)

        self.model_input = QLineEdit(proxy_settings.get("model", definition.model))
        form.addRow("Model:", self.model_input)

        self.port_input = QLineEdit(str(proxy_settings.get("port", definition.default_port)))
        form.addRow("Port:", self.port_input)

        layout.addLayout(form)

        row1 = QHBoxLayout()
        self.clone_btn = QPushButton("Clone / Pull")
        self.clone_btn.clicked.connect(self.clone_or_pull)
        row1.addWidget(self.clone_btn)

        self.install_btn = QPushButton("npm install")
        self.install_btn.clicked.connect(self.install_dependencies)
        row1.addWidget(self.install_btn)

        self.auth_btn = QPushButton("Auth")
        self.auth_btn.clicked.connect(lambda: self.run_script(self.definition.auth_script, "auth"))
        row1.addWidget(self.auth_btn)

        self.chrome_auth_btn = QPushButton("Chrome Auth")
        self.chrome_auth_btn.clicked.connect(lambda: self.run_script(self.definition.chrome_auth_script or "", "chrome auth"))
        self.chrome_auth_btn.setEnabled(bool(self.definition.chrome_auth_script))
        row1.addWidget(self.chrome_auth_btn)

        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.start_btn = QPushButton("Start Proxy")
        self.start_btn.clicked.connect(lambda: self.start_proxy())
        row2.addWidget(self.start_btn)

        self.chrome_start_btn = QPushButton("Start Chrome/CDP Proxy")
        self.chrome_start_btn.clicked.connect(lambda: self.start_proxy(self.definition.chrome_start_script))
        self.chrome_start_btn.setEnabled(bool(self.definition.chrome_start_script))
        row2.addWidget(self.chrome_start_btn)

        self.stop_btn = QPushButton("Stop Started Proxy")
        self.stop_btn.clicked.connect(self.stop_proxy)
        self.stop_btn.setEnabled(False)
        row2.addWidget(self.stop_btn)

        self.check_port_btn = QPushButton("Check Port")
        self.check_port_btn.clicked.connect(self.check_port_status)
        row2.addWidget(self.check_port_btn)

        self.stop_port_btn = QPushButton("Stop Port Owner")
        self.stop_port_btn.clicked.connect(self.stop_port_owner)
        row2.addWidget(self.stop_port_btn)

        self.open_url_btn = QPushButton("Open URL")
        self.open_url_btn.clicked.connect(self.open_base_url)
        row2.addWidget(self.open_url_btn)

        layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.health_btn = QPushButton("Health")
        self.health_btn.clicked.connect(self.check_health)
        row3.addWidget(self.health_btn)

        self.chat_test_btn = QPushButton("Test Chat")
        self.chat_test_btn.clicked.connect(self.test_chat)
        row3.addWidget(self.chat_test_btn)

        self.tool_test_btn = QPushButton("Test Tool Call")
        self.tool_test_btn.clicked.connect(self.test_tool_call)
        row3.addWidget(self.tool_test_btn)

        self.open_docs_btn = QPushButton("Open README")
        self.open_docs_btn.clicked.connect(self.open_readme)
        row3.addWidget(self.open_docs_btn)

        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        row3.addWidget(clear_btn)
        row3.addStretch()
        layout.addLayout(row3)

        self.status_label = QLabel("Status: Idle")
        layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("Proxy setup, process output, health checks, and test responses appear here.")
        layout.addWidget(self.log_output, stretch=1)

    def settings_payload(self) -> dict:
        return {
            "project_path": self.project_path_input.text().strip(),
            "repo_url": self.repo_url_input.text().strip(),
            "base_url": self.base_url_input.text().strip(),
            "model": self.model_input.text().strip(),
            "port": self.port_input.text().strip(),
        }

    def project_path(self) -> Path:
        return Path(self.project_path_input.text().strip())

    def _port(self) -> int | None:
        raw = self.port_input.text().strip()
        try:
            port = int(raw)
        except ValueError:
            return None
        return port if 1 <= port <= 65535 else None

    def _find_port_pid(self, port: int) -> int | None:
        result = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, check=False)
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

    def _run_task(self, command: str, label: str) -> None:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Busy", "Wait for the current setup task to finish.")
            return
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Proxy Running", "Stop the proxy before running setup tasks.")
            return
        self.log_output.append(f"> {label}")
        self.log_output.append(f"> {command}")
        self._task_process.setWorkingDirectory(str(ROOT))
        self._task_process.start("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
        if not self._task_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", f"Could not start task: {label}")

    @staticmethod
    def _ps_quote(value: str | Path) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def clone_or_pull(self) -> None:
        repo_url = self.repo_url_input.text().strip()
        project_path = self.project_path()
        if not repo_url:
            QMessageBox.warning(self, "Missing Repo URL", "Enter a Git repository URL first.")
            return
        parent = project_path.parent
        command = (
            f"$ErrorActionPreference='Stop'; "
            f"New-Item -ItemType Directory -Force -Path {self._ps_quote(parent)} | Out-Null; "
            f"if (Test-Path {self._ps_quote(project_path / '.git')}) "
            f"{{ git -C {self._ps_quote(project_path)} pull --ff-only }} "
            f"elseif (Test-Path {self._ps_quote(project_path)}) "
            f"{{ Write-Error 'Project folder exists but is not a git repository.' }} "
            f"else {{ git clone {self._ps_quote(repo_url)} {self._ps_quote(project_path)} }}"
        )
        self._run_task(command, "Clone or pull proxy repo")

    def install_dependencies(self) -> None:
        project_path = self.project_path()
        if not project_path.exists():
            QMessageBox.warning(self, "Missing Project", "Clone the project first.")
            return
        command = f"$ErrorActionPreference='Stop'; Set-Location -LiteralPath {self._ps_quote(project_path)}; npm install"
        self._run_task(command, "Install npm dependencies")

    def run_script(self, script_name: str, label: str) -> None:
        if not script_name:
            return
        project_path = self.project_path()
        script_path = project_path / script_name
        if not script_path.exists():
            QMessageBox.warning(self, "Missing Script", f"Script not found:\n{script_path}")
            return
        command = f"$ErrorActionPreference='Stop'; Set-Location -LiteralPath {self._ps_quote(project_path)}; & {self._ps_quote(script_path)}"
        self._run_task(command, f"Run {label}")

    def start_proxy(self, start_script: str | None = None) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Already Running", "This proxy process is already running.")
            return
        project_path = self.project_path()
        script_path = project_path / (start_script or self.definition.start_script)
        if not script_path.exists():
            QMessageBox.warning(self, "Missing Script", f"Start script not found:\n{script_path}")
            return
        port = self._port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Port must be between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        if pid is not None:
            QMessageBox.warning(self, "Port In Use", f"Port {port} is already used by PID {pid}.")
            self.log_output.append(f"> Start blocked: port {port} used by PID {pid}")
            return
        command = f"$env:PORT='{port}'; & {self._ps_quote(script_path)}"
        self.log_output.append(f"> Starting proxy with {script_path}")
        self._process.setWorkingDirectory(str(project_path))
        self._process.start("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
        if not self._process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start proxy process.")

    def stop_proxy(self) -> None:
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        self.log_output.append("> Stopping proxy...")
        self._process.terminate()
        if not self._process.waitForFinished(2500):
            self._process.kill()
            self._process.waitForFinished(1000)

    def check_port_status(self) -> None:
        port = self._port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Port must be between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        message = f"Port {port} is free." if pid is None else f"Port {port} is used by PID {pid}."
        self.status_label.setText(message)
        self.log_output.append(f"> {message}")

    def stop_port_owner(self) -> None:
        port = self._port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Port must be between 1 and 65535.")
            return
        pid = self._find_port_pid(port)
        if pid is None:
            QMessageBox.information(self, "Port Free", f"No process is listening on port {port}.")
            return
        answer = QMessageBox.question(self, "Stop Port Owner", f"Kill PID {pid} on port {port}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, text=True, check=False)
        self.log_output.append(f"> Stopped PID {pid}")

    def open_project_folder(self) -> None:
        path = self.project_path()
        if not path.exists():
            QMessageBox.warning(self, "Missing Folder", f"Folder not found:\n{path}")
            return
        os.startfile(str(path))

    def open_base_url(self) -> None:
        os.startfile(self.base_url_input.text().strip().removesuffix("/api") or "http://127.0.0.1")

    def open_readme(self) -> None:
        readme = self.project_path() / "README.md"
        if not readme.exists():
            QMessageBox.warning(self, "Missing README", f"README not found:\n{readme}")
            return
        os.startfile(str(readme))

    def _request_json(self, endpoint: str, body: dict | None = None) -> tuple[int, str]:
        import urllib.error
        import urllib.request

        url = self.base_url_input.text().strip().rstrip("/") + endpoint
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return response.status, response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")
        except Exception as exc:
            return 0, str(exc)

    def check_health(self) -> None:
        status, text = self._request_json(self.definition.health_endpoint)
        self.log_output.append(f"> Health status: {status}")
        self.log_output.append(text)
        self.status_label.setText("Health OK" if 200 <= status < 300 else "Health failed")

    def test_chat(self) -> None:
        body = {
            "model": self.model_input.text().strip(),
            "messages": [{"role": "user", "content": f"Reply with exactly: {self.definition.key.upper()}_PROXY_OK"}],
            "stream": False,
        }
        status, text = self._request_json(self.definition.chat_endpoint, body)
        self.log_output.append(f"> Chat test status: {status}")
        self.log_output.append(text)
        self.status_label.setText("Chat test done" if 200 <= status < 300 else "Chat test failed")

    def test_tool_call(self) -> None:
        body = {
            "model": self.model_input.text().strip(),
            "messages": [{"role": "user", "content": "Call the echo_tool with message set to TOOL_PROXY_OK."}],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "echo_tool",
                        "description": "Echo a message for proxy tool-call testing.",
                        "parameters": {
                            "type": "object",
                            "properties": {"message": {"type": "string"}},
                            "required": ["message"],
                        },
                    },
                }
            ],
            "tool_choice": "auto",
            "stream": False,
        }
        status, text = self._request_json(self.definition.chat_endpoint, body)
        self.log_output.append(f"> Tool-call test status: {status}")
        self.log_output.append(text)
        self.status_label.setText("Tool-call test done" if 200 <= status < 300 else "Tool-call test failed")

    def _append_stdout(self) -> None:
        self._append_process_text(self._process)

    def _append_stderr(self) -> None:
        self._append_process_text(self._process, stderr=True)

    def _append_task_stdout(self) -> None:
        self._append_process_text(self._task_process)

    def _append_task_stderr(self) -> None:
        self._append_process_text(self._task_process, stderr=True)

    def _append_process_text(self, process: QProcess, stderr: bool = False) -> None:
        raw = process.readAllStandardError() if stderr else process.readAllStandardOutput()
        text = bytes(raw).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)

    def _on_process_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        elif state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting")
        else:
            self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def _on_process_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> Proxy process finished with exit code {exit_code}")
        self._refresh_buttons()

    def _on_task_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Running task")
        elif state == QProcess.ProcessState.NotRunning and self._process.state() == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        self._refresh_buttons()

    def _on_task_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> Task finished with exit code {exit_code}")
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        running = self._process.state() != QProcess.ProcessState.NotRunning
        busy = self._task_process.state() != QProcess.ProcessState.NotRunning
        self.start_btn.setEnabled(not running and not busy)
        self.chrome_start_btn.setEnabled(bool(self.definition.chrome_start_script) and not running and not busy)
        self.stop_btn.setEnabled(running)
        for button in (
            self.clone_btn,
            self.install_btn,
            self.auth_btn,
            self.chrome_auth_btn,
            self.check_port_btn,
            self.stop_port_btn,
            self.health_btn,
            self.chat_test_btn,
            self.tool_test_btn,
        ):
            if button is self.chrome_auth_btn and not self.definition.chrome_auth_script:
                button.setEnabled(False)
            else:
                button.setEnabled(not busy)


class HermesTab(QWidget):
    def __init__(self, settings: dict) -> None:
        super().__init__()
        self._process = QProcess(self)
        self._process.readyReadStandardOutput.connect(self._append_stdout)
        self._process.readyReadStandardError.connect(self._append_stderr)
        self._process.stateChanged.connect(self._on_process_state_changed)
        self._process.finished.connect(self._on_process_finished)

        hermes_settings = settings.get("hermes", {})
        default_root = Path(r"E:\agent coding\hermes-agent")
        default_launcher = Path(r"E:\agent coding\LAUNCH_HERMES.ps1")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.hermes_root_input = QLineEdit(hermes_settings.get("hermes_root", str(default_root)))
        form.addRow("Hermes Root:", self.hermes_root_input)

        self.launcher_input = QLineEdit(hermes_settings.get("launcher", str(default_launcher)))
        form.addRow("Launcher:", self.launcher_input)

        self.config_path_input = QLineEdit(
            hermes_settings.get("config_path", str(default_root / ".hermes-home" / "config.yaml"))
        )
        form.addRow("Config:", self.config_path_input)

        detected_provider, detected_model = self._read_current_config_defaults(Path(self.config_path_input.text().strip()))
        self.provider_combo = QComboBox()
        for provider_id, preset in HERMES_PROVIDER_PRESETS.items():
            self.provider_combo.addItem(preset["label"], provider_id)
        selected_provider = hermes_settings.get("provider", detected_provider or "qwen-free")
        selected_index = self.provider_combo.findData(selected_provider)
        self.provider_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow("Default Provider:", self.provider_combo)

        fallback_provider = selected_provider if selected_provider in HERMES_PROVIDER_PRESETS else "qwen-free"
        self.model_input = QLineEdit(hermes_settings.get("model", detected_model or HERMES_PROVIDER_PRESETS[fallback_provider]["model"]))
        form.addRow("Default Model:", self.model_input)

        layout.addLayout(form)

        row1 = QHBoxLayout()
        self.save_config_btn = QPushButton("Write Hermes Config")
        self.save_config_btn.clicked.connect(self.write_hermes_config)
        row1.addWidget(self.save_config_btn)

        self.doctor_btn = QPushButton("Doctor")
        self.doctor_btn.clicked.connect(self.run_doctor)
        row1.addWidget(self.doctor_btn)

        self.smoke_btn = QPushButton("Smoke Test")
        self.smoke_btn.clicked.connect(self.run_smoke_test)
        row1.addWidget(self.smoke_btn)

        self.open_config_btn = QPushButton("Open Config")
        self.open_config_btn.clicked.connect(self.open_config)
        row1.addWidget(self.open_config_btn)

        self.open_folder_btn = QPushButton("Open Hermes Folder")
        self.open_folder_btn.clicked.connect(self.open_hermes_folder)
        row1.addWidget(self.open_folder_btn)

        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        row1.addWidget(clear_btn)
        row1.addStretch()
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.prompt_input = QLineEdit(hermes_settings.get("smoke_prompt", "Reply with exactly: HERMES_TOOLBOX_OK"))
        row2.addWidget(QLabel("Smoke Prompt:"))
        row2.addWidget(self.prompt_input, stretch=1)
        layout.addLayout(row2)

        self.status_label = QLabel("Status: Idle")
        layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("Hermes config writes, doctor output, and smoke-test output appear here.")
        layout.addWidget(self.log_output, stretch=1)

    def settings_payload(self) -> dict:
        return {
            "hermes_root": self.hermes_root_input.text().strip(),
            "launcher": self.launcher_input.text().strip(),
            "config_path": self.config_path_input.text().strip(),
            "provider": self.provider_combo.currentData(),
            "model": self.model_input.text().strip(),
            "smoke_prompt": self.prompt_input.text().strip(),
        }

    def _on_provider_changed(self) -> None:
        provider = self.provider_combo.currentData()
        preset = HERMES_PROVIDER_PRESETS.get(provider)
        if preset:
            self.model_input.setText(preset["model"])

    @staticmethod
    def _read_current_config_defaults(config_path: Path) -> tuple[str | None, str | None]:
        if not config_path.exists():
            return None, None
        try:
            text = config_path.read_text(encoding="utf-8")
        except Exception:
            return None, None
        provider = None
        model = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("provider:"):
                raw = stripped.split(":", 1)[1].strip()
                provider = raw.removeprefix("custom:")
            elif stripped.startswith("default:"):
                model = stripped.split(":", 1)[1].strip()
            if provider and model:
                break
        return provider, model

    @staticmethod
    def _ps_quote(value: str | Path) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def _config_yaml(self) -> str:
        provider = self.provider_combo.currentData()
        model = self.model_input.text().strip() or HERMES_PROVIDER_PRESETS[provider]["model"]
        lines = [
            "model:",
            f"  provider: custom:{provider}",
            f"  default: {model}",
            "display:",
            "  streaming: false",
            "custom_providers:",
        ]
        for name, preset in HERMES_PROVIDER_PRESETS.items():
            provider_model = model if name == provider else preset["model"]
            lines.extend([
                f"- name: {name}",
                f"  base_url: {preset['base_url']}",
                "  api_mode: chat_completions",
                f"  model: {provider_model}",
                "  api_key: dummy-key",
            ])
        lines.extend([
            "onboarding:",
            "  seen:",
            "    tool_progress_prompt: true",
            "",
        ])
        return "\n".join(lines)

    def write_hermes_config(self) -> None:
        config_path = Path(self.config_path_input.text().strip())
        try:
            config_path.parent.mkdir(parents=True, exist_ok=True)
            if config_path.exists():
                backup = config_path.with_suffix(config_path.suffix + ".bak")
                backup.write_text(config_path.read_text(encoding="utf-8"), encoding="utf-8")
                self.log_output.append(f"> Backed up existing config to {backup}")
            config_path.write_text(self._config_yaml(), encoding="utf-8")
        except Exception as exc:
            QMessageBox.critical(self, "Config Failed", f"Could not write Hermes config:\n{exc}")
            return
        self.status_label.setText("Status: Hermes config written")
        self.log_output.append(f"> Wrote Hermes config: {config_path}")
        self.log_output.append(f"> Default provider: custom:{self.provider_combo.currentData()}")

    def run_doctor(self) -> None:
        hermes_root = Path(self.hermes_root_input.text().strip())
        doctor = hermes_root / "HERMES_DOCTOR.ps1"
        if not doctor.exists():
            QMessageBox.warning(self, "Missing Doctor", f"Doctor script not found:\n{doctor}")
            return
        self._run_command(f"& {self._ps_quote(doctor)}", hermes_root, "Run Hermes doctor")

    def run_smoke_test(self) -> None:
        launcher = Path(self.launcher_input.text().strip())
        if not launcher.exists():
            QMessageBox.warning(self, "Missing Launcher", f"Launcher not found:\n{launcher}")
            return
        prompt = self.prompt_input.text().strip() or "Reply with exactly: HERMES_TOOLBOX_OK"
        command = f"& {self._ps_quote(launcher)} --ignore-rules -z {self._ps_quote(prompt)}"
        self._run_command(command, launcher.parent, "Run Hermes smoke test")

    def _run_command(self, command: str, working_dir: Path, label: str) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Busy", "Wait for the current Hermes command to finish.")
            return
        self.log_output.append(f"> {label}")
        self.log_output.append(f"> {command}")
        self._process.setWorkingDirectory(str(working_dir))
        self._process.start("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
        if not self._process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", f"Could not start: {label}")

    def open_config(self) -> None:
        path = Path(self.config_path_input.text().strip())
        if not path.exists():
            QMessageBox.warning(self, "Missing Config", f"Config not found:\n{path}")
            return
        os.startfile(str(path))

    def open_hermes_folder(self) -> None:
        path = Path(self.hermes_root_input.text().strip())
        if not path.exists():
            QMessageBox.warning(self, "Missing Folder", f"Hermes folder not found:\n{path}")
            return
        os.startfile(str(path))

    def _append_stdout(self) -> None:
        self._append_process_text(False)

    def _append_stderr(self) -> None:
        self._append_process_text(True)

    def _append_process_text(self, stderr: bool = False) -> None:
        raw = self._process.readAllStandardError() if stderr else self._process.readAllStandardOutput()
        text = bytes(raw).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)

    def _on_process_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        elif state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Starting")
        else:
            self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def _on_process_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> Hermes command finished with exit code {exit_code}")
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        running = self._process.state() != QProcess.ProcessState.NotRunning
        for button in (self.save_config_btn, self.doctor_btn, self.smoke_btn, self.open_config_btn, self.open_folder_btn):
            button.setEnabled(not running)


class BrowserLlmProxyLauncherWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._settings = self._load_settings()
        self._tabs: list[ProxyTab] = []

        layout = QVBoxLayout(self)
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)

        for definition in PROXIES:
            tab = ProxyTab(definition, self._settings)
            self._tabs.append(tab)
            self.tab_widget.addTab(tab, definition.title)

        self.hermes_tab = HermesTab(self._settings)
        self.tab_widget.addTab(self.hermes_tab, "Hermes Agent")

        save_row = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.clicked.connect(self.save_settings)
        save_row.addWidget(save_btn)
        save_row.addStretch()
        layout.addLayout(save_row)

    def _load_settings(self) -> dict:
        if not SETTINGS_PATH.exists():
            return {}
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_settings(self) -> None:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {tab.definition.key: tab.settings_payload() for tab in self._tabs}
        payload["hermes"] = self.hermes_tab.settings_payload()
        SETTINGS_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        QMessageBox.information(self, "Saved", f"Settings saved to:\n{SETTINGS_PATH}")


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="browser_llm_proxy_launcher",
        name="Browser LLM Proxy Launcher",
        description="Clone, start, monitor, authenticate, and test Qwen/Z.AI browser-based OpenAI-compatible proxies.",
        create_widget=BrowserLlmProxyLauncherWidget,
    )
