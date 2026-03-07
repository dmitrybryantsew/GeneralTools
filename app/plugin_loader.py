from __future__ import annotations

import importlib
import importlib.util
import pkgutil
from typing import List

from app.plugin_base import ScriptPlugin
import app.plugins as plugins_package


def load_plugins() -> List[ScriptPlugin]:
    loaded: List[ScriptPlugin] = []

    for module_info in pkgutil.iter_modules(plugins_package.__path__):
        if module_info.name.startswith("_") or module_info.name == "__pycache__":
            continue
        plugin_module_name = f"{plugins_package.__name__}.{module_info.name}.plugin"
        if importlib.util.find_spec(plugin_module_name) is None:
            continue
        try:
            module = importlib.import_module(plugin_module_name)
            plugin = module.get_plugin()
            loaded.append(plugin)
        except Exception as exc:
            print(f"Failed to load plugin {plugin_module_name}: {exc}")

    loaded.sort(key=lambda item: item.name.lower())
    return loaded
