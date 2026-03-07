from __future__ import annotations

import re
import sys
import time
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


def resolve_yt_dlp():
    try:
        import yt_dlp as module

        return module
    except ModuleNotFoundError:
        pass

    fallback_paths = [
        Path.cwd() / "app_data" / "venvs" / "gpt4freeTest_5d23e72355" / "Lib" / "site-packages",
        Path(r"H:\Common\pythonProject\gpt4freeTest\venv\Lib\site-packages"),
    ]
    for path in fallback_paths:
        if path.exists():
            path_str = str(path)
            if path_str not in sys.path:
                sys.path.insert(0, path_str)
            try:
                import yt_dlp as module

                return module
            except ModuleNotFoundError:
                continue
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


def extract_playlist_info(playlist_url: str, log) -> list[dict[str, str]]:
    yt_dlp = resolve_yt_dlp()
    if yt_dlp is None:
        raise ModuleNotFoundError("yt_dlp is not available. Install requirements or provide a venv containing yt-dlp.")

    log(f"Extracting video information from playlist: {playlist_url}")
    ydl_opts = {
        "quiet": False,
        "no_warnings": False,
        "ignoreerrors": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "noplaylist": False,
        "compat_opts": ["no-youtube-unavailable-videos"],
        "logger": LogEmitter(log),
    }

    videos: list[dict[str, str]] = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)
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
        log(f"Error extracting playlist information: {exc}")

    return videos


def download_video(
    video_info: dict[str, str],
    output_dir: Path,
    log,
    format_choice: str,
    max_retries: int = 3,
    delay_between_retries: int = 5,
) -> bool:
    yt_dlp = resolve_yt_dlp()
    if yt_dlp is None:
        raise ModuleNotFoundError("yt_dlp is not available. Install requirements or provide a venv containing yt-dlp.")

    video_url = video_info["url"]
    video_title = video_info["title"]
    video_id = video_info["id"]
    sanitized_title = sanitize_filename(video_title)
    format_config = FORMAT_OPTIONS[format_choice]

    log(f"Processing: {video_title} (ID: {video_id})")
    target_extension = format_config["extension"]
    if target_extension:
        target_path = output_dir / f"{sanitized_title}.{target_extension}"
        if target_path.exists():
            log(f"Skipping, already downloaded: {target_path}")
            return True

    ydl_opts = {
        "format": format_config["format"],
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "postprocessors": format_config["postprocessors"],
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 10,
        "fragment_retries": 10,
        "skip_unavailable_fragments": True,
        "hls_prefer_native": False,
        "logger": LogEmitter(log),
    }

    for attempt in range(1, max_retries + 1):
        try:
            log(f"Download attempt {attempt}/{max_retries}")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])
            log(f"Successfully downloaded: {video_title}")
            return True
        except Exception as exc:
            log(f"Error downloading {video_title} (attempt {attempt}/{max_retries}): {exc}")
            if attempt < max_retries:
                log(f"Retrying in {delay_between_retries} seconds...")
                time.sleep(delay_between_retries)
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
) -> bool:
    for _ in range(max_attempts):
        success = download_video(
            video_info,
            output_dir,
            log,
            format_choice=format_choice,
            max_retries=max_retries,
        )
        if success:
            return True
        log(f"Network issue detected. Waiting {cooldown_period} seconds before trying again...")
        time.sleep(cooldown_period)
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
    ) -> None:
        super().__init__()
        self.playlist_url = playlist_url
        self.output_dir = output_dir
        self.format_choice = format_choice
        self.max_retries = max_retries
        self.delay_between_downloads = delay_between_downloads

    def run(self) -> None:
        try:
            self._run_download()
        except Exception as exc:
            self.failed.emit(str(exc))

    def _run_download(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log_message.emit(f"Output directory: {self.output_dir}")
        videos = extract_playlist_info(self.playlist_url, self.log_message.emit)
        if not videos:
            self.failed.emit("No videos found to download. Check the playlist URL.")
            return

        self.log_message.emit(f"Found {len(videos)} videos to download")
        success_count = 0
        failed_videos: list[dict[str, str]] = []

        for index, video in enumerate(videos):
            success = download_video(
                video,
                self.output_dir,
                self.log_message.emit,
                format_choice=self.format_choice,
                max_retries=self.max_retries,
            )
            if not success:
                self.log_message.emit("Attempting extended recovery for this video...")
                success = handle_network_failures(
                    video,
                    self.output_dir,
                    self.log_message.emit,
                    format_choice=self.format_choice,
                    max_retries=self.max_retries,
                )

            if success:
                success_count += 1
            else:
                failed_videos.append(video)

            if index < len(videos) - 1:
                self.log_message.emit(
                    f"Waiting {self.delay_between_downloads} seconds before next download..."
                )
                time.sleep(self.delay_between_downloads)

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

        main_layout.addLayout(form)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("Start Download")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.clicked.connect(self.start_download)
        button_row.addWidget(self.start_btn)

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
        self.start_btn.setEnabled(False)

        self._worker = DownloadWorker(
            playlist_url=playlist_url,
            output_dir=output_dir,
            format_choice=self.format_input.currentText(),
            max_retries=self.max_retries_input.value(),
            delay_between_downloads=self.delay_input.value(),
        )
        self._worker.log_message.connect(self.log_output.append)
        self._worker.completed.connect(self._on_completed)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_completed(self, message: str) -> None:
        self.status_label.setText(message)
        self.log_output.append(message)
        self.start_btn.setEnabled(True)

    def _on_failed(self, message: str) -> None:
        self.status_label.setText(message)
        self.log_output.append(f"Error: {message}")
        self.start_btn.setEnabled(True)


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
