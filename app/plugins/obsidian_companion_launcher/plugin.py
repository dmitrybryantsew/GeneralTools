from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtGui import QTextCursor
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


_BUNDLED_PROJECT_PATH = Path(__file__).resolve().parents[3] / "bundled_projects" / "obsidian_companion"
DEFAULT_PROJECT_PATH = str(_BUNDLED_PROJECT_PATH)
DEFAULT_COMMAND = "python -m app.main"
DEFAULT_PORT = "43110"


class ObsidianCompanionLauncherWidget(QWidget):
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

        self._root = Path(__file__).resolve().parents[3]
        self._settings_path = self._resolve_settings_path()
        settings = self._load_settings()

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        path_row = QHBoxLayout()
        self.project_path_input = QLineEdit(settings.get("project_path", DEFAULT_PROJECT_PATH))
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_project_path)
        bundled_btn = QPushButton("Use Bundled")
        bundled_btn.clicked.connect(self.use_bundled_project)
        path_row.addWidget(self.project_path_input, stretch=1)
        path_row.addWidget(browse_btn)
        path_row.addWidget(bundled_btn)
        form.addRow("Project Path:", path_row)

        self.command_input = QLineEdit(settings.get("command", DEFAULT_COMMAND))
        self.command_input.setPlaceholderText("Example: python -m app.main")
        form.addRow("Start Command:", self.command_input)

        self.port_input = QLineEdit(settings.get("port", DEFAULT_PORT))
        self.port_input.setPlaceholderText("Expected server port")
        form.addRow("Expected Port:", self.port_input)

        self.use_managed_venv = QCheckBox("Use managed virtualenv for this project")
        self.use_managed_venv.setChecked(settings.get("use_managed_venv", True))
        form.addRow("Environment:", self.use_managed_venv)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.install_btn = QPushButton("Install Requirements")
        self.install_btn.clicked.connect(self.install_requirements)
        button_row.addWidget(self.install_btn)

        self.start_btn = QPushButton("Start Server")
        self.start_btn.clicked.connect(self.start_server)
        button_row.addWidget(self.start_btn)

        self.stop_btn = QPushButton("Stop Server")
        self.stop_btn.clicked.connect(self.stop_server)
        self.stop_btn.setEnabled(False)
        button_row.addWidget(self.stop_btn)

        self.check_port_btn = QPushButton("Check Port")
        self.check_port_btn.clicked.connect(self.check_port_status)
        button_row.addWidget(self.check_port_btn)

        self.stop_port_owner_btn = QPushButton("Stop Port Owner")
        self.stop_port_owner_btn.clicked.connect(self.stop_port_owner)
        button_row.addWidget(self.stop_port_owner_btn)

        self.health_btn = QPushButton("Health Check")
        self.health_btn.clicked.connect(self.health_check)
        button_row.addWidget(self.health_btn)

        self.open_url_btn = QPushButton("Open Server URL")
        self.open_url_btn.clicked.connect(self.open_server_url)
        button_row.addWidget(self.open_url_btn)

        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        button_row.addWidget(clear_btn)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel("Status: Idle")
        main_layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("Server stdout/stderr will appear here.")
        main_layout.addWidget(self.log_output, stretch=1)

    def _resolve_settings_path(self) -> Path:
        settings_dir = self._root / "app_data"
        settings_dir.mkdir(parents=True, exist_ok=True)
        return settings_dir / "obsidian_companion_launcher.json"

    def _load_settings(self) -> dict:
        if not self._settings_path.exists():
            return {}
        try:
            return json.loads(self._settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_settings(self) -> None:
        payload = {
            "project_path": self.project_path_input.text().strip(),
            "command": self.command_input.text().strip(),
            "port": self.port_input.text().strip(),
            "use_managed_venv": self.use_managed_venv.isChecked(),
        }
        self._settings_path.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )

    def _browse_project_path(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select Server Project Directory",
            self.project_path_input.text().strip() or str(Path.home()),
        )
        if selected:
            self.project_path_input.setText(selected)

    def use_bundled_project(self) -> None:
        self.project_path_input.setText(str(_BUNDLED_PROJECT_PATH))
        self._save_settings()

    def _server_project_path(self) -> Path:
        return Path(self.project_path_input.text().strip())

    def _expected_port(self) -> int | None:
        raw = self.port_input.text().strip()
        if not raw:
            return None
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

        target = f"127.0.0.1:{port}"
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
            if local_address == target and state.upper() == "LISTENING":
                try:
                    return int(pid)
                except ValueError:
                    return None
        return None

    def _managed_venv_python(self, project_path: Path) -> Path:
        venvs_root = self._root / "app_data" / "venvs"
        venvs_root.mkdir(parents=True, exist_ok=True)
        base_name = re.sub(r"[^A-Za-z0-9._-]+", "_", project_path.name).strip("_") or "project"
        key = hashlib.sha1(str(project_path).encode("utf-8")).hexdigest()[:10]
        return venvs_root / f"{base_name}_{key}" / "Scripts" / "python.exe"

    def _managed_env_path(self, project_path: Path) -> str:
        return str(self._root / "app_data" / "companion-state")

    @staticmethod
    def _ps_quote(path: Path | str) -> str:
        return "'" + str(path).replace("'", "''") + "'"

    def install_requirements(self) -> None:
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Busy", "A setup task is already running.")
            return
        if self._server_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Server Running", "Stop the server before installing dependencies.")
            return

        project_path = self._server_project_path()
        if not project_path.exists() or not project_path.is_dir():
            QMessageBox.warning(self, "Invalid Path", "Project path does not exist or is not a directory.")
            return

        requirements_file = project_path / "requirements.txt"
        if not requirements_file.exists():
            QMessageBox.warning(
                self,
                "requirements.txt Missing",
                f"No requirements.txt found in:\n{project_path}",
            )
            return

        self._save_settings()

        self.log_output.append(f"> Installing dependencies for: {project_path}")
        if self.use_managed_venv.isChecked():
            venv_python = self._managed_venv_python(project_path)
            venv_dir = venv_python.parent.parent
            command = (
                f"$venv={self._ps_quote(venv_python)}; "
                f"if (-not (Test-Path $venv)) {{ python -m venv {self._ps_quote(venv_dir)} }}; "
                f"& $venv -m pip install --upgrade pip; "
                f"& $venv -m pip install -r {self._ps_quote(requirements_file)} pytest"
            )
            self.log_output.append(f"> Managed venv: {venv_python}")
        else:
            command = f"python -m pip install -r {self._ps_quote(requirements_file)}"

        self._task_process.setWorkingDirectory(str(project_path))
        self._task_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        )

        if not self._task_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start install process.")
            self.status_label.setText("Status: Install start failed")
            return

    def health_check(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Expected port must be an integer between 1 and 65535.")
            return

        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=3) as response:
                payload = json.loads(response.read().decode("utf-8"))
            message = (
                f"Companion up (v{payload.get('version', '?')}, "
                f"{payload.get('allowlistSize', '?')} allowlisted source(s))"
            )
            self.status_label.setText(f"Status: {message}")
            self.log_output.append(f"> {message}")
        except Exception as exc:
            self.status_label.setText("Status: offline")
            self.log_output.append(f"> Health check failed: {exc}")

    def open_server_url(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Expected port must be an integer between 1 and 65535.")
            return
        os.startfile(f"http://127.0.0.1:{port}/status")

    def check_port_status(self) -> None:
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Expected port must be an integer between 1 and 65535.")
            return

        pid = self._find_port_pid(port)
        if pid is None:
            message = f"Port {port} is free."
        else:
            message = f"Port {port} is already in use by PID {pid}."
        self.status_label.setText(message)
        log_message = f"> {message}"
        self.log_output.append(log_message)

    def stop_port_owner(self) -> None:
        """Kill whatever process holds the expected port.

        Needed when GeneralTools was closed without stopping the server: the
        orphaned python process keeps the port and Start would be blocked.
        """
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Expected port must be an integer between 1 and 65535.")
            return

        pid = self._find_port_pid(port)
        if pid is None:
            QMessageBox.information(self, "Port Free", f"No listening process found on port {port}.")
            return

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
            QMessageBox.critical(self, "Kill Failed", f"Failed to stop PID {pid}:\n{exc}")
            return

        self.log_output.append(f"> Stopped PID {pid} on port {port}")
        self.status_label.setText(f"Stopped PID {pid} on port {port}")

    def start_server(self) -> None:
        if self._server_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.information(self, "Already Running", "Server process is already running.")
            return
        if self._task_process.state() != QProcess.ProcessState.NotRunning:
            QMessageBox.warning(self, "Busy", "Wait for the setup task to finish first.")
            return

        project_path = self._server_project_path()
        command = self.command_input.text().strip()

        if not project_path.exists() or not project_path.is_dir():
            QMessageBox.warning(self, "Invalid Path", "Project path does not exist or is not a directory.")
            return
        if not command:
            QMessageBox.warning(self, "Invalid Command", "Please provide a start command.")
            return
        port = self._expected_port()
        if port is None:
            QMessageBox.warning(self, "Invalid Port", "Expected port must be an integer between 1 and 65535.")
            return

        pid = self._find_port_pid(port)
        if pid is not None:
            QMessageBox.warning(
                self,
                "Port In Use",
                f"Port {port} is already in use by PID {pid}. "
                "Use the 'Stop Port Owner' button to kill the orphaned process, "
                "or change the server port before starting.",
            )
            self.log_output.append(f"> Start blocked: port {port} is already in use by PID {pid}")
            self.status_label.setText(f"Status: Port {port} already in use")
            return

        self._save_settings()

        self.log_output.append(f"> Starting in {project_path}")
        self.log_output.append(f"> Command: {command}")

        final_command = command
        if self.use_managed_venv.isChecked():
            venv_python = self._managed_venv_python(project_path)
            if not venv_python.exists():
                QMessageBox.warning(
                    self,
                    "Managed venv missing",
                    "Run 'Install Requirements' first to create the managed virtualenv.",
                )
                return
            venv_scripts = venv_python.parent
            state_dir = self._managed_env_path(project_path)
            final_command = (
                f"$env:PATH={self._ps_quote(str(venv_scripts) + ';')} + $env:PATH; "
                f"$env:COMPANION_STATE_DIR={self._ps_quote(state_dir)}; "
                f"{command}"
            )
            self.log_output.append(f"> Using managed venv: {venv_python}")
            self.log_output.append(f"> COMPANION_STATE_DIR: {state_dir}")

        self._server_process.setWorkingDirectory(str(project_path))
        self._server_process.start(
            "powershell",
            ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", final_command],
        )

        if not self._server_process.waitForStarted(3000):
            QMessageBox.critical(self, "Start Failed", "Could not start server process.")
            self.status_label.setText("Status: Start failed")
            return

        self.status_label.setText("Status: Running")
        self._refresh_buttons()

    def stop_server(self) -> None:
        if self._server_process.state() == QProcess.ProcessState.NotRunning:
            return

        self.log_output.append("> Stopping server...")
        self._server_process.terminate()
        if not self._server_process.waitForFinished(2500):
            self._server_process.kill()
            self._server_process.waitForFinished(1000)

    def _append_server_stdout(self) -> None:
        text = bytes(self._server_process.readAllStandardOutput()).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)

    def _append_server_stderr(self) -> None:
        text = bytes(self._server_process.readAllStandardError()).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)

    def _append_task_stdout(self) -> None:
        text = bytes(self._task_process.readAllStandardOutput()).decode(errors="replace")
        if text:
            self.log_output.moveCursor(QTextCursor.MoveOperation.End)
            self.log_output.insertPlainText(text)

    def _append_task_stderr(self) -> None:
        text = bytes(self._task_process.readAllStandardError()).decode(errors="replace")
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
        self.log_output.append(f"\n> Process finished with exit code {exit_code}")
        self._refresh_buttons()

    def _on_task_state_changed(self, state: QProcess.ProcessState) -> None:
        if state == QProcess.ProcessState.Starting:
            self.status_label.setText("Status: Installing dependencies...")
        elif state == QProcess.ProcessState.NotRunning and self._server_process.state() == QProcess.ProcessState.NotRunning:
            self.status_label.setText("Status: Idle")
        self._refresh_buttons()

    def _on_task_finished(self, exit_code: int, _exit_status) -> None:
        self.log_output.append(f"\n> Install task finished with exit code {exit_code}")
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        server_running = self._server_process.state() != QProcess.ProcessState.NotRunning
        task_running = self._task_process.state() != QProcess.ProcessState.NotRunning
        self.start_btn.setEnabled(not server_running and not task_running)
        self.stop_btn.setEnabled(server_running)
        self.install_btn.setEnabled(not server_running and not task_running)
        self.check_port_btn.setEnabled(not task_running)
        self.stop_port_owner_btn.setEnabled(not task_running)
        self.health_btn.setEnabled(not task_running)
        self.open_url_btn.setEnabled(not task_running)


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="obsidian_companion_launcher",
        name="Obsidian Companion Server",
        description=(
            "Launch the Obsidian retrieval companion service (scan, git-info, "
            "index endpoints on port 43110) used by the Obsidian plugin for "
            "external code/docs indexing."
        ),
        create_widget=ObsidianCompanionLauncherWidget,
    )
