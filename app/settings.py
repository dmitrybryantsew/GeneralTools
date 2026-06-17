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
    openrouter_api_key: str = ""
    chutes_api_key: str = ""
    obsidian_database_root: str = ""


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


def sync_project_env(settings: AppSettings, project_root: Path) -> bool:
    project_root.mkdir(parents=True, exist_ok=True)
    env_path = project_root / ".env"
    lines = [
        f'OPENROUTER_API_KEY="{settings.openrouter_api_key}"',
        f'CHUTES_API_KEY="{settings.chutes_api_key}"',
        "",
    ]
    try:
        env_path.write_text("\n".join(lines), encoding="utf-8")
        return True
    except OSError:
        return False
