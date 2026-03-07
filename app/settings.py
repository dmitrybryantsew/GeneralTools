from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppSettings:
    theme: str = "copper"
    start_view: str = "classic"
    plugin_open_mode: str = "embedded"
    width: int = 1180
    height: int = 760


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> AppSettings:
        if not self._path.exists():
            return AppSettings()
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            return AppSettings()

        defaults = asdict(AppSettings())
        defaults.update({k: v for k, v in payload.items() if k in defaults})
        return AppSettings(**defaults)

    def save(self, settings: AppSettings) -> None:
        self._path.write_text(
            json.dumps(asdict(settings), indent=2),
            encoding="utf-8",
        )

