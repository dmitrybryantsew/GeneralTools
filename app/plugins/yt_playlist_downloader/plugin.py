from __future__ import annotations

import importlib
import importlib.util
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin


FORMAT_OPTIONS = {
    "MP3 Audio": {
        "extension": "mp3",
        "format": "bestaudio/best",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "description": "Requires ffmpeg. Extracts audio to MP3.",
    },
    "M4A Audio": {
        "extension": "m4a",
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
            }
        ],
        "description": "Requires ffmpeg. Extracts audio to M4A.",
    },
    "OPUS Audio": {
        "extension": "opus",
        "format": "bestaudio[ext=webm]/bestaudio/best",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "opus",
            }
        ],
        "description": "Requires ffmpeg. Extracts audio to OPUS.",
    },
    "Best Video + Audio": {
        "extension": None,
        "format": "bv*+ba/b",
        "postprocessors": [],
        "description": "Downloads best merged video/audio. ffmpeg may still be needed for merging.",
    },
}


KNOWN_NODE_LOCATIONS = (
    Path(r"C:\Program Files\nodejs\node.exe"),
    Path(r"C:\Program Files (x86)\nodejs\node.exe"),
    Path(r"C:\nvm4w\nodejs\node.exe"),
)

LEGACY_YT_DLP_PATH = Path(r"H:\Common\pythonProject\gpt4freeTest\venv\Lib\site-packages")


@dataclass(frozen=True)
class YtDlpCandidate:
    site_packages: Path
    version_text: str
    version_key: tuple[int, ...]


class DownloadCancelled(Exception):
    pass


def _parse_version_key(version_text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version_text))


def _read_yt_dlp_version(site_packages: Path) -> str | None:
    version_file = site_packages / "yt_dlp" / "version.py"
    if not version_file.exists():
        return None

    match = re.search(
        r"""__version__\s*=\s*['"]([^'"]+)['"]""",
        version_file.read_text(encoding="utf-8", errors="ignore"),
    )
    return match.group(1) if match else None


def _candidate_site_packages() -> list[Path]:
    discovered: list[Path] = []

    spec = importlib.util.find_spec("yt_dlp")
    if spec and spec.origin:
        discovered.append(Path(spec.origin).resolve().parent.parent)

    managed_venvs_dir = Path.cwd() / "app_data" / "venvs"
    if managed_venvs_dir.exists():
        for venv_dir in managed_venvs_dir.iterdir():
            site_packages = venv_dir / "Lib" / "site-packages"
            if site_packages.exists():
                discovered.append(site_packages)

    if LEGACY_YT_DLP_PATH.exists():
        discovered.append(LEGACY_YT_DLP_PATH)

    unique_paths: list[Path] = []
    seen_paths: set[str] = set()
    for path in discovered:
        normalized = str(path.resolve()).lower()
        if normalized in seen_paths:
            continue
        seen_paths.add(normalized)
        unique_paths.append(path.resolve())
    return unique_paths


def _discover_yt_dlp_candidates() -> list[YtDlpCandidate]:
    candidates: list[YtDlpCandidate] = []
    for site_packages in _candidate_site_packages():
        version_text = _read_yt_dlp_version(site_packages)
        if version_text is None:
            continue
        candidates.append(
            YtDlpCandidate(
                site_packages=site_packages,
                version_text=version_text,
                version_key=_parse_version_key(version_text),
            )
        )

    return sorted(
        candidates,
        key=lambda candidate: (candidate.version_key, candidate.site_packages.stat().st_mtime),
        reverse=True,
    )


def resolve_yt_dlp():
    if "yt_dlp" in sys.modules:
        return sys.modules["yt_dlp"]

    for candidate in _discover_yt_dlp_candidates():
        path_str = str(candidate.site_packages)
        if path_str not in sys.path:
            sys.path.insert(0, path_str)
        try:
            return importlib.import_module("yt_dlp")
        except ModuleNotFoundError:
            if path_str in sys.path:
                sys.path.remove(path_str)
            continue

    try:
        return importlib.import_module("yt_dlp")
    except ModuleNotFoundError:
        return None


def sanitize_filename(title: str | None) -> str:
    if title is None:
        return "unknown_title"

    try:
        sanitized = re.sub(r'[\\/*?:"<>|]', "_", title)
        sanitized = "".join(c for c in sanitized if ord(c) >= 32 or c == "\n")
        return sanitized[:200] if len(sanitized) > 200 else sanitized
    except Exception:
        ascii_title = title.encode("ascii", "ignore").decode("ascii")
        sanitized = re.sub(r'[\\/*?:"<>|]', "_", ascii_title)
        return sanitized[:200] if len(sanitized) > 200 else sanitized


class LogEmitter:
    def __init__(self, callback) -> None:
        self._callback = callback

    def debug(self, message: str) -> None:
        self._callback(message)

    def warning(self, message: str) -> None:
        self._callback(message)

    def error(self, message: str) -> None:
        self._callback(message)


def _find_node_runtime() -> Path | None:
    node_path = shutil.which("node")
    if node_path:
        return Path(node_path)

    for candidate in KNOWN_NODE_LOCATIONS:
        if candidate.exists():
            return candidate
    return None


def _selected_yt_dlp_details() -> tuple[str, Path | None]:
    yt_dlp = resolve_yt_dlp()
    if yt_dlp is None:
        return "unavailable", None

    version_text = getattr(getattr(yt_dlp, "version", None), "__version__", "unknown")
    module_file = getattr(yt_dlp, "__file__", None)
    return version_text, Path(module_file).resolve() if module_file else None


BROWSER_COOKIE_OPTIONS = {
    "None": "",
    "Firefox": "firefox",
    "Chrome": "chrome",
    "Edge": "edge",
}


def _build_cookie_tuple(browser_key: str, profile: str) -> tuple[str, ...] | None:
    if not browser_key:
        return None
    profile = profile.strip()
    if profile:
        return (browser_key, profile)
    return (browser_key,)


def _build_ydl_base_options(log, cookie_tuple: tuple[str, ...] | None = None) -> dict:
    ydl_opts = {
        "compat_opts": ["no-youtube-unavailable-videos"],
        "logger": LogEmitter(log),
    }

    if cookie_tuple:
        ydl_opts["cookiesfrombrowser"] = cookie_tuple

    node_runtime = _find_node_runtime()
    if node_runtime is not None:
        ydl_opts["js_runtimes"] = {"node": {"path": str(node_runtime)}}
        ydl_opts["remote_components"] = ["ejs:github"]

    return ydl_opts


def _ensure_not_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelled("Download stopped by user.")


def _sleep_with_cancellation(seconds: int, cancel_event: threading.Event | None) -> None:
    deadline = time.monotonic() + max(seconds, 0)
    while time.monotonic() < deadline:
        _ensure_not_cancelled(cancel_event)
        time.sleep(min(0.25, deadline - time.monotonic()))


def _looks_like_forbidden_download(exc: Exception) -> bool:
    text = str(exc).lower()
    return "403" in text or "forbidden" in text


def extract_playlist_info(
    playlist_url: str,
    log,
    cancel_event: threading.Event | None = None,
    cookie_tuple: tuple[str, ...] | None = None,
) -> list[dict[str, str]]:
    yt_dlp = resolve_yt_dlp()
    if yt_dlp is None:
        raise ModuleNotFoundError("yt_dlp is not available. Install requirements or provide a venv containing yt-dlp.")

    _ensure_not_cancelled(cancel_event)
    log(f"Extracting video information from playlist: {playlist_url}")
    ydl_opts = {
        **_build_ydl_base_options(log, cookie_tuple=cookie_tuple),
        "quiet": False,
        "no_warnings": False,
        "ignoreerrors": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "noplaylist": False,
    }

    videos: list[dict[str, str]] = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)
            _ensure_not_cancelled(cancel_event)
            if info and "entries" in info:
                log(f"Found playlist: {info.get('title', 'Unknown playlist')}")
                log(f"Total videos found in playlist: {len(info['entries'])}")
                for entry in info["entries"]:
                    if not entry:
                        continue
                    video_id = entry.get("id")
                    if not video_id:
                        continue
                    videos.append(
                        {
                            "url": f"https://www.youtube.com/watch?v={video_id}",
                            "id": str(video_id),
                            "title": str(entry.get("title", "Unknown title")),
                        }
                    )
            elif info:
                video_id = info.get("id")
                if video_id:
                    videos.append(
                        {
                            "url": f"https://www.youtube.com/watch?v={video_id}",
                            "id": str(video_id),
                            "title": str(info.get("title", "Unknown title")),
                        }
                    )
            else:
                log("Warning: Could not extract playlist information.")
    except Exception as exc:
        if isinstance(exc, DownloadCancelled):
            raise
        log(f"Error extracting playlist information: {exc}")

    return videos


def download_video(
    video_info: dict[str, str],
    output_dir: Path,
    log,
    format_choice: str,
    max_retries: int = 3,
    delay_between_retries: int = 5,
    cancel_event: threading.Event | None = None,
    cookie_tuple: tuple[str, ...] | None = None,
) -> bool:
    yt_dlp = resolve_yt_dlp()
    if yt_dlp is None:
        raise ModuleNotFoundError("yt_dlp is not available. Install requirements or provide a venv containing yt-dlp.")

    _ensure_not_cancelled(cancel_event)
    video_url = video_info["url"]
    video_title = video_info["title"]
    video_id = video_info["id"]
    sanitized_title = yt_dlp.utils.sanitize_filename(video_title or "unknown_title")
    format_config = FORMAT_OPTIONS[format_choice]

    log(f"Processing: {video_title} (ID: {video_id})")
    target_extension = format_config["extension"]
    if target_extension:
        target_path = output_dir / f"{sanitized_title}.{target_extension}"
        if target_path.exists():
            log(f"Skipping, already downloaded: {target_path}")
            return True

    def _cancel_hook(_status: dict) -> None:
        _ensure_not_cancelled(cancel_event)

    ydl_opts = {
        **_build_ydl_base_options(log, cookie_tuple=cookie_tuple),
        "format": format_config["format"],
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "postprocessors": format_config["postprocessors"],
        "noplaylist": True,
        "socket_timeout": 120,
        "retries": 10,
        "fragment_retries": 10,
        "skip_unavailable_fragments": True,
        "hls_prefer_native": False,
        "progress_hooks": [_cancel_hook],
        "postprocessor_hooks": [_cancel_hook],
    }

    forbidden_hint_logged = False
    for attempt in range(1, max_retries + 1):
        try:
            _ensure_not_cancelled(cancel_event)
            log(f"Download attempt {attempt}/{max_retries}")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])
            _ensure_not_cancelled(cancel_event)
            log(f"Successfully downloaded: {video_title}")
            return True
        except DownloadCancelled:
            raise
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise DownloadCancelled("Download stopped by user.") from exc
            log(f"Error downloading {video_title} (attempt {attempt}/{max_retries}): {exc}")
            if not forbidden_hint_logged and _looks_like_forbidden_download(exc):
                log(
                    "HTTP 403 usually means YouTube rejected the selected media URL. "
                    "The downloader is now forcing safer YouTube clients, but if this persists "
                    "you may still need fresh browser cookies for this video."
                )
                forbidden_hint_logged = True
            if attempt < max_retries:
                log(f"Retrying in {delay_between_retries} seconds...")
                _sleep_with_cancellation(delay_between_retries, cancel_event)
            else:
                log(f"Failed to download after {max_retries} attempts: {video_title}")
                return False
    return False


def handle_network_failures(
    video_info: dict[str, str],
    output_dir: Path,
    log,
    format_choice: str,
    max_attempts: int = 2,
    cooldown_period: int = 60,
    max_retries: int = 3,
    cancel_event: threading.Event | None = None,
    cookie_tuple: tuple[str, ...] | None = None,
) -> bool:
    for _ in range(max_attempts):
        success = download_video(
            video_info,
            output_dir,
            log,
            format_choice=format_choice,
            max_retries=max_retries,
            cancel_event=cancel_event,
            cookie_tuple=cookie_tuple,
        )
        if success:
            return True
        log(f"Network issue detected. Waiting {cooldown_period} seconds before trying again...")
        _sleep_with_cancellation(cooldown_period, cancel_event)
        log("Resuming downloads after cooldown period")

    log(f"All attempts failed for video {video_info['title']}. Moving to next video.")
    return False


class DownloadWorker(QThread):
    log_message = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        playlist_url: str,
        output_dir: Path,
        format_choice: str,
        max_retries: int,
        delay_between_downloads: int,
        browser_key: str = "",
        browser_profile: str = "",
    ) -> None:
        super().__init__()
        self.playlist_url = playlist_url
        self.output_dir = output_dir
        self.format_choice = format_choice
        self.max_retries = max_retries
        self.delay_between_downloads = delay_between_downloads
        self._cancel_event = threading.Event()
        self._cookie_tuple = _build_cookie_tuple(browser_key, browser_profile)

    def run(self) -> None:
        try:
            self._run_download()
        except DownloadCancelled as exc:
            self.completed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(str(exc))

    def request_stop(self) -> None:
        if self._cancel_event.is_set():
            return
        self._cancel_event.set()
        self.requestInterruption()
        self.log_message.emit("Stop requested. Waiting for the current yt-dlp step to finish...")

    def _run_download(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log_message.emit(f"Output directory: {self.output_dir}")
        yt_dlp_version, yt_dlp_path = _selected_yt_dlp_details()
        if yt_dlp_path is not None:
            self.log_message.emit(f"Using yt-dlp {yt_dlp_version} from {yt_dlp_path}")
        else:
            self.log_message.emit(f"Using yt-dlp {yt_dlp_version}")

        node_runtime = _find_node_runtime()
        if node_runtime is not None:
            self.log_message.emit(f"Using Node.js runtime: {node_runtime}")
        else:
            self.log_message.emit(
                "Node.js runtime not found. yt-dlp will fall back to JS-less extraction, "
                "which is less reliable for YouTube."
            )

        if self._cookie_tuple:
            self.log_message.emit(f"Using cookies from browser: {self._cookie_tuple[0]}")
            if len(self._cookie_tuple) > 1:
                self.log_message.emit(f"Using browser profile: {self._cookie_tuple[1]}")
        else:
            self.log_message.emit("Browser cookies disabled.")

        videos = extract_playlist_info(
            self.playlist_url,
            self.log_message.emit,
            cancel_event=self._cancel_event,
            cookie_tuple=self._cookie_tuple,
        )
        if not videos:
            self.failed.emit("No videos found to download. Check the playlist URL.")
            return

        self.log_message.emit(f"Found {len(videos)} videos to download")
        success_count = 0
        failed_videos: list[dict[str, str]] = []
        started_count = 0

        try:
            for index, video in enumerate(videos):
                _ensure_not_cancelled(self._cancel_event)
                started_count = index + 1
                success = download_video(
                    video,
                    self.output_dir,
                    self.log_message.emit,
                    format_choice=self.format_choice,
                    max_retries=self.max_retries,
                    cancel_event=self._cancel_event,
                    cookie_tuple=self._cookie_tuple,
                )
                if not success:
                    self.log_message.emit("Attempting extended recovery for this video...")
                    success = handle_network_failures(
                        video,
                        self.output_dir,
                        self.log_message.emit,
                        format_choice=self.format_choice,
                        max_retries=self.max_retries,
                        cancel_event=self._cancel_event,
                        cookie_tuple=self._cookie_tuple,
                    )

                if success:
                    success_count += 1
                else:
                    failed_videos.append(video)

                if index < len(videos) - 1:
                    self.log_message.emit(
                        f"Waiting {self.delay_between_downloads} seconds before next download..."
                    )
                    _sleep_with_cancellation(self.delay_between_downloads, self._cancel_event)
        except DownloadCancelled:
            stopped_message = (
                "Download stopped. "
                f"Successfully downloaded {success_count} out of {started_count} started videos."
            )
            self.log_message.emit(stopped_message)
            self.completed.emit(stopped_message)
            return

        if failed_videos:
            failed_path = self.output_dir / "failed_downloads.txt"
            failed_path.write_text(
                "".join(f"{video['url']},{video['title']}\n" for video in failed_videos),
                encoding="utf-8",
            )
            self.log_message.emit(
                f"Saved {len(failed_videos)} failed downloads to {failed_path}"
            )

        self.completed.emit(
            f"Download process completed. Successfully downloaded {success_count} out of {len(videos)} videos."
        )


class YtPlaylistDownloaderWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker: DownloadWorker | None = None

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("YouTube playlist or video URL")
        form.addRow("Playlist URL:", self.url_input)

        output_row = QHBoxLayout()
        self.output_dir_input = QLineEdit(str(Path.cwd() / "downloads" / "yt_audio"))
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_output_dir)
        output_row.addWidget(self.output_dir_input, stretch=1)
        output_row.addWidget(browse_btn)
        form.addRow("Output Dir:", output_row)

        self.format_input = QComboBox()
        self.format_input.addItems(FORMAT_OPTIONS.keys())
        self.format_input.currentTextChanged.connect(self._on_format_changed)
        form.addRow("Download Format:", self.format_input)

        self.max_retries_input = QSpinBox()
        self.max_retries_input.setRange(1, 20)
        self.max_retries_input.setValue(4)
        form.addRow("Max Retries:", self.max_retries_input)

        self.delay_input = QSpinBox()
        self.delay_input.setRange(0, 120)
        self.delay_input.setValue(5)
        form.addRow("Delay Between Downloads:", self.delay_input)

        self.browser_input = QComboBox()
        self.browser_input.addItems(BROWSER_COOKIE_OPTIONS.keys())
        form.addRow("Browser Cookies:", self.browser_input)

        self.profile_input = QLineEdit()
        self.profile_input.setPlaceholderText("Optional browser profile name/path")
        form.addRow("Cookie Profile:", self.profile_input)

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("Start Download")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.clicked.connect(self.start_download)
        button_row.addWidget(self.start_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_download)
        button_row.addWidget(self.stop_btn)

        self.clear_btn = QPushButton("Clear Log")
        self.clear_btn.clicked.connect(lambda: self.log_output.clear())
        button_row.addWidget(self.clear_btn)
        button_row.addStretch()
        main_layout.addLayout(button_row)

        self.status_label = QLabel(
            FORMAT_OPTIONS[self.format_input.currentText()]["description"]
        )
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setPlaceholderText("Download log")
        main_layout.addWidget(self.log_output, stretch=1)

    def _on_format_changed(self, format_name: str) -> None:
        self.status_label.setText(FORMAT_OPTIONS[format_name]["description"])

    def _browse_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            self.output_dir_input.text().strip() or str(Path.cwd()),
        )
        if selected:
            self.output_dir_input.setText(selected)

    def _set_busy_state(self, is_busy: bool) -> None:
        self.start_btn.setEnabled(not is_busy)
        self.stop_btn.setEnabled(is_busy)

    def start_download(self) -> None:
        if resolve_yt_dlp() is None:
            QMessageBox.warning(
                self,
                "Missing yt-dlp",
                "yt-dlp is not available in this app environment. Run setup/install requirements, or keep using the existing gpt4free managed venv if it contains yt-dlp.",
            )
            return
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, "Busy", "A download is already running.")
            return

        playlist_url = self.url_input.text().strip()
        if not playlist_url:
            QMessageBox.warning(self, "Missing URL", "Please provide a YouTube playlist or video URL.")
            return

        output_dir = Path(self.output_dir_input.text().strip())
        self.log_output.append(f"Starting download for: {playlist_url}")
        self.status_label.setText("Download running...")
        self._set_busy_state(True)

        self._worker = DownloadWorker(
            playlist_url=playlist_url,
            output_dir=output_dir,
            format_choice=self.format_input.currentText(),
            max_retries=self.max_retries_input.value(),
            delay_between_downloads=self.delay_input.value(),
            browser_key=BROWSER_COOKIE_OPTIONS[self.browser_input.currentText()],
            browser_profile=self.profile_input.text().strip(),
        )
        self._worker.log_message.connect(self.log_output.append)
        self._worker.completed.connect(self._on_completed)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def stop_download(self) -> None:
        if self._worker is None or not self._worker.isRunning():
            return
        self.status_label.setText("Stopping download...")
        self.stop_btn.setEnabled(False)
        self._worker.request_stop()

    def _on_completed(self, message: str) -> None:
        self.status_label.setText(message)
        self.log_output.append(message)
        self._set_busy_state(False)

    def _on_failed(self, message: str) -> None:
        self.status_label.setText(message)
        self.log_output.append(f"Error: {message}")
        self._set_busy_state(False)

    def _on_worker_finished(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="yt_playlist_downloader",
        name="YT Playlist Downloader",
        description=(
            "Download YouTube playlist or video as MP3, M4A, OPUS, or best video "
            "with retry handling. ffmpeg is required for audio conversion."
        ),
        create_widget=YtPlaylistDownloaderWidget,
    )
