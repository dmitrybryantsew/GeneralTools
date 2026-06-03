from __future__ import annotations

import shutil
import threading
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.plugin_base import ScriptPlugin
from app.plugins.yt_playlist_downloader.plugin import (
    DownloadCancelled,
    _build_ydl_base_options,
    _ensure_not_cancelled,
    _selected_yt_dlp_details,
    resolve_yt_dlp,
)


DEFAULT_OUTPUT_DIR = Path.home() / "Downloads" / "GeneralTools Videos"

BROWSER_COOKIE_OPTIONS = {
    "Firefox": "firefox",
    "Chrome": "chrome",
    "Edge": "edge",
    "None": "",
}

FORMAT_OPTIONS = {
    "Best MP4 video": {
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "description": "Best separate video/audio when available, merged to MP4 with ffmpeg.",
    },
    "Best available": {
        "format": "bestvideo*+bestaudio/best",
        "merge_output_format": None,
        "description": "Best yt-dlp format without forcing the final container.",
    },
}


def _looks_like_cookie_lock(exc: Exception) -> bool:
    text = str(exc).lower()
    return (
        "cookies.sqlite" in text
        or "database is locked" in text
        or "permission denied" in text and "cookie" in text
    )


def _looks_like_auth_failure(exc: Exception) -> bool:
    text = str(exc).lower()
    return "403" in text or "forbidden" in text or "unauthorized" in text or "login" in text


def _looks_like_drm_failure(exc: Exception) -> bool:
    text = str(exc).lower()
    return "drm" in text or "widevine" in text or "encrypted" in text


def _looks_like_unsupported_url(exc: Exception) -> bool:
    text = str(exc).lower()
    return "unsupported url" in text or "no video formats found" in text or "no media links found" in text


def _extract_odin_content_id(url: str) -> str | None:
    ids = _extract_odin_numeric_ids(url)
    return ids[-1] if ids else None


def _extract_odin_numeric_ids(url: str) -> list[str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.hostname not in {"odin.study", "www.odin.study"}:
        return []

    parts = [part for part in parsed.path.split("/") if part]
    return [part for part in parts if part.isdigit()]


def _clean_auth_token(raw_token: str) -> str:
    raw_token = raw_token.strip()
    if not raw_token:
        return ""
    try:
        parsed = json.loads(raw_token)
        if isinstance(parsed, dict) and isinstance(parsed.get("jwtToken"), str):
            return parsed["jwtToken"].strip()
    except Exception:
        pass

    match = re.search(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", raw_token)
    if match:
        return match.group(0)
    return raw_token


def _find_media_urls_in_json(value) -> list[str]:
    urls: list[str] = []
    if isinstance(value, dict):
        for key, nested in value.items():
            if isinstance(nested, str):
                key_lower = key.lower()
                value_lower = nested.lower()
                if (
                    key_lower in {"streamingurl", "filepath", "posterlink", "url", "sourceurl"}
                    or ".m3u8" in value_lower
                    or ".mpd" in value_lower
                    or value_lower.startswith(("http://", "https://"))
                ):
                    urls.append(nested)
            urls.extend(_find_media_urls_in_json(nested))
    elif isinstance(value, list):
        for nested in value:
            urls.extend(_find_media_urls_in_json(nested))

    unique_urls: list[str] = []
    for url in urls:
        if url and url not in unique_urls:
            unique_urls.append(url)
    return unique_urls


def _fetch_odin_api_json(endpoint: str, token: str, referer: str) -> dict:
    request = urllib.request.Request(
        endpoint,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
            "Referer": referer,
            "Canary": "never",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    return json.loads(raw.decode("utf-8", errors="replace"))


def _summarize_json_shape(value, max_items: int = 14) -> str:
    if isinstance(value, dict):
        keys = list(value.keys())
        return "object keys: " + ", ".join(str(key) for key in keys[:max_items])
    if isinstance(value, list):
        return f"list length: {len(value)}"
    return type(value).__name__


def _discover_odin_api_media_urls(url: str, token: str, log) -> list[str]:
    content_ids = _extract_odin_numeric_ids(url)
    token = _clean_auth_token(token)
    if not content_ids or not token:
        return []

    log(f"Trying Odin API fallback with URL ids: {', '.join(content_ids)}")
    endpoints = []
    for content_id in reversed(content_ids):
        endpoints.extend(
            [
                f"https://odin.study/api/Content/GetContentFullScreenInfo?contentId={content_id}&lifeTimeInMinutes=60",
                f"https://odin.study/api/Content/GetFileFullScreenInfo?fileId={content_id}&playNotEncodedVideo=false&lifeTimeInMinutes=60",
            ]
        )

    media_urls: list[str] = []
    for endpoint in endpoints:
        try:
            payload = _fetch_odin_api_json(endpoint, token, url)
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                log("Odin API rejected the auth token with 401 Unauthorized.")
            else:
                log(f"Odin API request failed: HTTP {exc.code} for {endpoint}")
            continue
        except Exception as exc:
            log(f"Odin API request failed for {endpoint}: {exc}")
            continue

        urls = _find_media_urls_in_json(payload)
        if urls:
            log(f"Odin API returned {len(urls)} candidate media URL(s).")
        else:
            log(f"Odin API returned no media URL candidates ({_summarize_json_shape(payload)}).")
            if isinstance(payload, dict):
                error_text = payload.get("message") or payload.get("error") or payload.get("errors")
                if error_text:
                    log(f"Odin API response detail: {str(error_text)[:500]}")
        for media_url in urls:
            normalized = _normalize_discovered_url(media_url, url)
            if normalized and normalized not in media_urls:
                media_urls.append(normalized)

    return media_urls


def _build_cookie_tuple(browser_key: str, profile: str) -> tuple[str, ...] | None:
    if not browser_key:
        return None
    profile = profile.strip()
    if profile:
        return (browser_key, profile)
    return (browser_key,)


def _best_effort_final_path(ydl, info: dict, output_dir: Path) -> Path | None:
    requested_downloads = info.get("requested_downloads") if isinstance(info, dict) else None
    if requested_downloads:
        for download in requested_downloads:
            filepath = download.get("filepath") or download.get("filename")
            if filepath and Path(filepath).exists():
                return Path(filepath)

    try:
        prepared = Path(ydl.prepare_filename(info))
    except Exception:
        prepared = None

    candidates: list[Path] = []
    if prepared is not None:
        candidates.append(prepared)
        candidates.append(prepared.with_suffix(".mp4"))
        candidates.append(prepared.with_suffix(".mkv"))
        candidates.append(prepared.with_suffix(".webm"))

    for candidate in candidates:
        if candidate.exists():
            return candidate

    files = [path for path in output_dir.iterdir() if path.is_file()]
    if not files:
        return None
    return max(files, key=lambda path: path.stat().st_mtime)


def _normalize_discovered_url(raw_url: str, base_url: str) -> str | None:
    cleaned = html.unescape(raw_url).strip().strip("'\"")
    cleaned = cleaned.replace("\\/", "/")
    cleaned = cleaned.encode("utf-8").decode("unicode_escape", errors="ignore")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme and parsed.scheme not in {"http", "https"}:
        return None
    if cleaned.startswith("assets/"):
        base_parts = urllib.parse.urlparse(base_url)
        return urllib.parse.urlunparse((base_parts.scheme, base_parts.netloc, "/" + cleaned, "", "", ""))
    return urllib.parse.urljoin(base_url, cleaned)


def _extract_urls_from_text(text: str, base_url: str) -> tuple[list[str], list[str]]:
    manifest_urls: list[str] = []
    page_urls: list[str] = []
    searchable_text = html.unescape(text).replace("\\/", "/")

    manifest_patterns = (
        r"""https?://[^"'<>\s]+?\.(?:m3u8|mpd)(?:\?[^"'<>\s]*)?""",
        r"""[^"'<>\s]+?\.(?:m3u8|mpd)(?:\?[^"'<>\s]*)?""",
    )
    for pattern in manifest_patterns:
        for match in re.finditer(pattern, searchable_text, flags=re.IGNORECASE):
            normalized = _normalize_discovered_url(match.group(0), base_url)
            if normalized and normalized not in manifest_urls:
                manifest_urls.append(normalized)

    linked_url_pattern = r"""(?:src|href|data-src|data-url)\s*=\s*["']([^"']+)["']"""
    for match in re.finditer(linked_url_pattern, searchable_text, flags=re.IGNORECASE):
        normalized = _normalize_discovered_url(match.group(1), base_url)
        if not normalized:
            continue
        parsed = urllib.parse.urlparse(normalized)
        if parsed.scheme not in {"http", "https"}:
            continue
        if normalized not in page_urls:
            page_urls.append(normalized)

    quoted_asset_pattern = r"""["']((?:/)?assets/[^"']+\.(?:js|json|html|htm))["']"""
    for match in re.finditer(quoted_asset_pattern, searchable_text, flags=re.IGNORECASE):
        normalized = _normalize_discovered_url(match.group(1), base_url)
        if normalized and normalized not in page_urls:
            page_urls.append(normalized)

    return manifest_urls, page_urls


def _same_site(url: str, base_url: str) -> bool:
    url_host = urllib.parse.urlparse(url).hostname
    base_host = urllib.parse.urlparse(base_url).hostname
    return bool(url_host and base_host and url_host == base_host)


def _fetch_text_with_cookies(
    yt_dlp,
    url: str,
    cookie_tuple: tuple[str, ...] | None,
    log,
    referer: str | None = None,
) -> str:
    cookie_jar = None
    if cookie_tuple:
        cookie_jar = yt_dlp.cookies.extract_cookies_from_browser(*cookie_tuple)

    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cookie_jar) if cookie_jar is not None else urllib.request.BaseHandler()
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if referer:
        headers["Referer"] = referer

    request = urllib.request.Request(url, headers=headers)
    with opener.open(request, timeout=30) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read(5_000_000)
    log(f"Fetched {len(body)} bytes from {url}")
    return body.decode(charset, errors="replace")


def _discover_manifest_urls(
    yt_dlp,
    url: str,
    cookie_tuple: tuple[str, ...] | None,
    log,
) -> list[str]:
    log("Direct yt-dlp extraction failed. Scanning authenticated page for media manifests...")
    manifest_urls: list[str] = []
    seen_pages: set[str] = set()
    pending_pages = [url]

    while pending_pages and len(seen_pages) < 60:
        page_url = pending_pages.pop(0)
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)

        try:
            text = _fetch_text_with_cookies(yt_dlp, page_url, cookie_tuple, log, referer=url if page_url != url else None)
        except Exception as exc:
            log(f"Could not scan {page_url}: {exc}")
            continue

        page_manifests, linked_pages = _extract_urls_from_text(text, page_url)
        for manifest_url in page_manifests:
            if manifest_url not in manifest_urls:
                manifest_urls.append(manifest_url)
                log(f"Found candidate manifest: {manifest_url}")

        def _priority(candidate_url: str) -> int:
            path = urllib.parse.urlparse(candidate_url).path.lower()
            if any(part in path for part in ("video", "player", "media", "stream", "file", "content", "library")):
                return 0
            if path.endswith((".json", ".js")):
                return 1
            return 2

        for linked_page in sorted(linked_pages, key=_priority):
            if linked_page in seen_pages or linked_page in pending_pages:
                continue
            parsed_path = urllib.parse.urlparse(linked_page).path.lower()
            is_interesting_asset = parsed_path.endswith((".js", ".json", ".html", ".htm")) or "/video" in parsed_path
            if _same_site(linked_page, url) and is_interesting_asset:
                pending_pages.append(linked_page)

    return manifest_urls


class GenericDownloadWorker(QThread):
    log_message = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        url: str,
        output_dir: Path,
        browser_key: str,
        browser_profile: str,
        auth_token: str,
        format_choice: str,
    ) -> None:
        super().__init__()
        self.url = url
        self.output_dir = output_dir
        self.browser_key = browser_key
        self.browser_profile = browser_profile
        self.auth_token = auth_token
        self.format_choice = format_choice
        self._cancel_event = threading.Event()

    def request_stop(self) -> None:
        if self._cancel_event.is_set():
            return
        self._cancel_event.set()
        self.requestInterruption()
        self.log_message.emit("Stop requested. Waiting for the current yt-dlp step to finish...")

    def run(self) -> None:
        try:
            self._run_download()
        except DownloadCancelled as exc:
            self.completed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(self._friendly_error(exc))

    def _friendly_error(self, exc: Exception) -> str:
        if _looks_like_cookie_lock(exc):
            return (
                "Could not read browser cookies. Close the browser and retry, "
                f"or try a different cookie source. Raw error: {exc}"
            )
        if _looks_like_drm_failure(exc):
            return f"This video appears to use DRM/encrypted media, which yt-dlp cannot decrypt. Raw error: {exc}"
        if _looks_like_auth_failure(exc):
            return (
                "The site rejected the request. Check that you are logged in in the selected browser "
                f"and that the URL is the actual video/player page. Raw error: {exc}"
            )
        return str(exc)

    def _run_download(self) -> None:
        yt_dlp = resolve_yt_dlp()
        if yt_dlp is None:
            raise ModuleNotFoundError("yt_dlp is not available. Install requirements or provide a venv containing yt-dlp.")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log_message.emit(f"URL: {self.url}")
        self.log_message.emit(f"Output directory: {self.output_dir}")

        yt_dlp_version, yt_dlp_path = _selected_yt_dlp_details()
        if yt_dlp_path is not None:
            self.log_message.emit(f"Using yt-dlp {yt_dlp_version} from {yt_dlp_path}")
        else:
            self.log_message.emit(f"Using yt-dlp {yt_dlp_version}")

        ffmpeg_path = shutil.which("ffmpeg")
        if ffmpeg_path:
            self.log_message.emit(f"Using ffmpeg: {ffmpeg_path}")
        else:
            self.log_message.emit("Warning: ffmpeg was not found on PATH. Split audio/video downloads may not merge.")

        def _cancel_hook(_status: dict) -> None:
            _ensure_not_cancelled(self._cancel_event)

        format_config = FORMAT_OPTIONS[self.format_choice]
        ydl_opts = {
            **_build_ydl_base_options(self.log_message.emit),
            "format": format_config["format"],
            "outtmpl": str(self.output_dir / "%(title)s.%(ext)s"),
            "noplaylist": True,
            "retries": 10,
            "fragment_retries": 10,
            "skip_unavailable_fragments": True,
            "socket_timeout": 30,
            "progress_hooks": [_cancel_hook],
            "postprocessor_hooks": [_cancel_hook],
        }

        merge_output_format = format_config["merge_output_format"]
        if merge_output_format:
            ydl_opts["merge_output_format"] = merge_output_format

        cookie_tuple = _build_cookie_tuple(self.browser_key, self.browser_profile)
        if cookie_tuple:
            ydl_opts["cookiesfrombrowser"] = cookie_tuple
            self.log_message.emit(f"Using cookies from browser: {cookie_tuple[0]}")
            if len(cookie_tuple) > 1:
                self.log_message.emit(f"Using browser profile: {cookie_tuple[1]}")
        else:
            self.log_message.emit("Browser cookies disabled.")

        _ensure_not_cancelled(self._cancel_event)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(self.url, download=True)
            except Exception as exc:
                if not _looks_like_unsupported_url(exc):
                    raise

                manifest_urls = _discover_odin_api_media_urls(
                    self.url,
                    self.auth_token,
                    self.log_message.emit,
                )
                manifest_urls.extend(
                    url
                    for url in _discover_manifest_urls(
                        yt_dlp,
                        self.url,
                        cookie_tuple,
                        self.log_message.emit,
                    )
                    if url not in manifest_urls
                )

                if not manifest_urls:
                    if _extract_odin_content_id(self.url) and not _clean_auth_token(self.auth_token):
                        raise RuntimeError(
                            "yt-dlp could access the Odin page with cookies, but Odin's media URL is loaded "
                            "through an authenticated API. Paste a fresh Odin jwtToken/Auth token from browser "
                            "localStorage into the Odin Auth Token field and retry."
                        ) from exc
                    raise RuntimeError(
                        "yt-dlp could access the page with cookies, but no .m3u8, .mpd, or API media URL was found. "
                        "Try opening browser dev tools, copy the direct manifest URL, and paste that URL here."
                    ) from exc

                ydl.params.setdefault("http_headers", {})
                ydl.params["http_headers"]["Referer"] = self.url
                auth_token = _clean_auth_token(self.auth_token)
                if auth_token:
                    ydl.params["http_headers"]["Authorization"] = f"Bearer {auth_token}"
                last_error: Exception | None = None
                info = None
                for manifest_url in manifest_urls:
                    _ensure_not_cancelled(self._cancel_event)
                    self.log_message.emit(f"Trying discovered media URL: {manifest_url}")
                    try:
                        info = ydl.extract_info(manifest_url, download=True)
                        break
                    except Exception as manifest_exc:
                        last_error = manifest_exc
                        self.log_message.emit(f"Media URL failed: {manifest_exc}")

                if info is None:
                    raise RuntimeError(f"Found media URLs, but none downloaded successfully. Last error: {last_error}") from exc

            _ensure_not_cancelled(self._cancel_event)
            final_path = _best_effort_final_path(ydl, info, self.output_dir)

        if final_path is not None:
            self.completed.emit(f"Download completed: {final_path}")
        else:
            self.completed.emit(f"Download completed. Check output directory: {self.output_dir}")


class GenericSiteDownloaderWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker: GenericDownloadWorker | None = None

        main_layout = QVBoxLayout(self)
        form = QFormLayout()

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Video page, .m3u8, or .mpd URL")
        form.addRow("URL:", self.url_input)

        output_row = QHBoxLayout()
        self.output_dir_input = QLineEdit(str(DEFAULT_OUTPUT_DIR))
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_output_dir)
        output_row.addWidget(self.output_dir_input, stretch=1)
        output_row.addWidget(browse_btn)
        form.addRow("Output Dir:", output_row)

        self.browser_input = QComboBox()
        self.browser_input.addItems(BROWSER_COOKIE_OPTIONS.keys())
        form.addRow("Browser Cookies:", self.browser_input)

        self.profile_input = QLineEdit()
        self.profile_input.setPlaceholderText("Optional browser profile name/path")
        form.addRow("Cookie Profile:", self.profile_input)

        self.auth_token_input = QLineEdit()
        self.auth_token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.auth_token_input.setPlaceholderText("Optional Odin jwtToken/Auth token for Odin API fallback")
        form.addRow("Odin Auth Token:", self.auth_token_input)

        self.format_input = QComboBox()
        self.format_input.addItems(FORMAT_OPTIONS.keys())
        self.format_input.currentTextChanged.connect(self._on_format_changed)
        form.addRow("Download Format:", self.format_input)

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

        self.status_label = QLabel(FORMAT_OPTIONS[self.format_input.currentText()]["description"])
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
            self.output_dir_input.text().strip() or str(Path.home()),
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
                "yt-dlp is not available in this app environment. Run setup/install requirements, or use an environment that contains yt-dlp.",
            )
            return
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, "Busy", "A download is already running.")
            return

        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Missing URL", "Please provide a video page, .m3u8, or .mpd URL.")
            return

        output_dir = Path(self.output_dir_input.text().strip()).expanduser()
        browser_key = BROWSER_COOKIE_OPTIONS[self.browser_input.currentText()]

        self.log_output.append(f"Starting download for: {url}")
        self.status_label.setText("Download running...")
        self._set_busy_state(True)

        self._worker = GenericDownloadWorker(
            url=url,
            output_dir=output_dir,
            browser_key=browser_key,
            browser_profile=self.profile_input.text().strip(),
            auth_token=self.auth_token_input.text().strip(),
            format_choice=self.format_input.currentText(),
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
        plugin_id="generic_site_downloader",
        name="Generic Site Video Downloader",
        description="Download a single site video using yt-dlp with optional browser cookies.",
        create_widget=GenericSiteDownloaderWidget,
    )
