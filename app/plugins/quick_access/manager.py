from __future__ import annotations

import json
import os
import subprocess
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional


IGNORED_DIR_NAMES = {
    ".git",
    ".vs",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "bin",
    "obj",
    ".pytest_cache",
    ".mermaid-export",
    ".codex",
    ".agents",
}


@dataclass
class QuickAccessFolder:
    id: str
    name: str
    path: str
    group: str = "General"
    is_subfolder: bool = False
    parent_path: Optional[str] = None
    date_added: str = field(default_factory=lambda: datetime.now().isoformat())

    def exists(self) -> bool:
        return Path(self.path).exists()


class QuickAccessManager:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        if storage_path is None:
            self.storage_path = (
                Path(__file__).resolve().parents[3] / "app_data" / "quick_access.json"
            )
        else:
            self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def load_folders(self) -> List[QuickAccessFolder]:
        if not self.storage_path.exists():
            return []
        try:
            content = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(content)
            folders_raw = data.get("folders", [])
            folders: List[QuickAccessFolder] = []
            for item in folders_raw:
                folders.append(
                    QuickAccessFolder(
                        id=item.get("id", str(uuid.uuid4())),
                        name=item.get("name", ""),
                        path=item.get("path", ""),
                        group=item.get("group", "General"),
                        is_subfolder=item.get("is_subfolder", False),
                        parent_path=item.get("parent_path"),
                        date_added=item.get("date_added", ""),
                    )
                )
            return folders
        except Exception as exc:
            print(f"Error loading quick access folders: {exc}")
            return []

    def save_folders(self, folders: List[QuickAccessFolder]) -> None:
        data = {
            "folders": [asdict(f) for f in folders],
            "updated_at": datetime.now().isoformat(),
        }
        self.storage_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def add_folder(
        self,
        target_path: str | Path,
        name: Optional[str] = None,
        include_subfolders: bool = False,
        max_depth: int = 1,
        ignore_hidden: bool = True,
        group: Optional[str] = None,
    ) -> List[QuickAccessFolder]:
        path_obj = Path(target_path).resolve()
        if not path_obj.exists() or not path_obj.is_dir():
            raise ValueError(f"Path does not exist or is not a directory: {target_path}")

        folders = self.load_folders()
        existing_paths = {Path(f.path).resolve() for f in folders}
        created: List[QuickAccessFolder] = []

        root_name = name.strip() if name and name.strip() else path_obj.name or str(path_obj)
        root_group = group.strip() if group and group.strip() else root_name

        if path_obj not in existing_paths:
            root_folder = QuickAccessFolder(
                id=str(uuid.uuid4()),
                name=root_name,
                path=str(path_obj),
                group=root_group,
                is_subfolder=False,
                parent_path=None,
            )
            folders.append(root_folder)
            existing_paths.add(path_obj)
            created.append(root_folder)

        if include_subfolders:
            subdirs = self._discover_subfolders(
                path_obj, max_depth=max_depth, ignore_hidden=ignore_hidden
            )
            for subdir in subdirs:
                if subdir in existing_paths:
                    continue
                try:
                    rel_name = subdir.relative_to(path_obj).as_posix()
                except ValueError:
                    rel_name = subdir.name

                sub_folder = QuickAccessFolder(
                    id=str(uuid.uuid4()),
                    name=f"{root_name}/{rel_name}",
                    path=str(subdir),
                    group=root_group,
                    is_subfolder=True,
                    parent_path=str(path_obj),
                )
                folders.append(sub_folder)
                existing_paths.add(subdir)
                created.append(sub_folder)

        self.save_folders(folders)
        return created

    def _discover_subfolders(
        self, root_dir: Path, max_depth: int = 1, ignore_hidden: bool = True
    ) -> List[Path]:
        results: List[Path] = []
        root_depth = len(root_dir.parts)

        for current_root, dirs, _ in os.walk(root_dir):
            current_path = Path(current_root)
            depth = len(current_path.parts) - root_depth

            if ignore_hidden:
                dirs[:] = [
                    d
                    for d in dirs
                    if not d.startswith(".") and d.lower() not in IGNORED_DIR_NAMES
                ]

            if depth >= max_depth:
                dirs.clear()

            if current_path != root_dir:
                results.append(current_path)

        return results

    def edit_folder(
        self,
        folder_id: str,
        name: Optional[str] = None,
        path: Optional[str] = None,
        group: Optional[str] = None,
    ) -> bool:
        folders = self.load_folders()
        found = False
        for f in folders:
            if f.id == folder_id:
                if name is not None and name.strip():
                    f.name = name.strip()
                if path is not None and path.strip():
                    f.path = str(Path(path.strip()).resolve())
                if group is not None and group.strip():
                    f.group = group.strip()
                found = True
                break
        if found:
            self.save_folders(folders)
        return found

    def delete_folder(self, folder_id: str, delete_subfolders: bool = True) -> bool:
        folders = self.load_folders()
        target = next((f for f in folders if f.id == folder_id), None)
        if target is None:
            return False

        if delete_subfolders and not target.is_subfolder:
            # Delete root and all its registered subfolders
            folders = [
                f
                for f in folders
                if f.id != folder_id and f.parent_path != target.path
            ]
        else:
            folders = [f for f in folders if f.id != folder_id]

        self.save_folders(folders)
        return True

    def delete_by_path(self, target_path: str | Path, delete_subfolders: bool = True) -> bool:
        resolved = str(Path(target_path).resolve())
        folders = self.load_folders()
        target = next((f for f in folders if str(Path(f.path).resolve()) == resolved), None)
        if target is None:
            return False
        return self.delete_folder(target.id, delete_subfolders=delete_subfolders)

    def rescan_subfolders(
        self, folder_id: str, max_depth: int = 1, ignore_hidden: bool = True
    ) -> List[QuickAccessFolder]:
        folders = self.load_folders()
        target = next((f for f in folders if f.id == folder_id), None)
        if target is None:
            return []

        path_obj = Path(target.path).resolve()
        if not path_obj.exists() or not path_obj.is_dir():
            return []

        # Remove existing subfolders of this parent
        folders = [f for f in folders if f.parent_path != target.path]
        self.save_folders(folders)

        # Re-add with subfolders
        return self.add_folder(
            target_path=target.path,
            name=target.name,
            include_subfolders=True,
            max_depth=max_depth,
            ignore_hidden=ignore_hidden,
            group=target.group,
        )

    @staticmethod
    def open_in_explorer(path: str | Path) -> bool:
        target = Path(path).resolve()
        if not target.exists():
            return False
        try:
            if os.name == "nt":
                os.startfile(str(target))
                return True
            else:
                subprocess.Popen(["xdg-open", str(target)])
                return True
        except Exception as exc:
            print(f"Failed to open explorer for {target}: {exc}")
            try:
                subprocess.Popen(["explorer.exe", str(target)])
                return True
            except Exception:
                return False

    @staticmethod
    def open_in_terminal(path: str | Path) -> bool:
        target = Path(path).resolve()
        if not target.exists():
            return False
        try:
            if os.name == "nt":
                subprocess.Popen(
                    ["powershell.exe", "-NoExit", "-Command", f"Set-Location -LiteralPath '{target}'"],
                    creationflags=subprocess.CREATE_NEW_CONSOLE if hasattr(subprocess, "CREATE_NEW_CONSOLE") else 0,
                )
                return True
            else:
                subprocess.Popen(["x-terminal-emulator"], cwd=str(target))
                return True
        except Exception as exc:
            print(f"Failed to open terminal for {target}: {exc}")
            return False
