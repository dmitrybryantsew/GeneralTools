from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PyQt6.QtWidgets import QWidget


@dataclass(frozen=True)
class ScriptPlugin:
    plugin_id: str
    name: str
    description: str
    create_widget: Callable[[], QWidget]

