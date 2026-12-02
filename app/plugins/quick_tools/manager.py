from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple


DEFAULT_MERMAID_PROJECT_PATH = Path(
    r"E:\Games\UnityGames\importedUnityPackagesToAIWith\MermaidDiagramExporter"
)


@dataclass
class QuickTool:
    id: str
    name: str
    description: str = ""
    category: str = "General"
    tool_type: str = "executable"  # "mermaid", "executable", "command", "script"
    target_path: str = ""
    gui_target_path: str = ""
    cli_target_path: str = ""
    working_dir: str = ""
    default_args: str = ""
    launch_mode: str = "gui"  # "gui", "console", "both"
    date_added: str = field(default_factory=lambda: datetime.now().isoformat())

    def target_exists(self) -> bool:
        if self.tool_type == "mermaid":
            return Path(self.target_path).exists()
        if self.target_path:
            p = Path(self.target_path)
            if p.exists():
                return True
        return False


def get_default_mermaid_tool() -> QuickTool:
    proj = DEFAULT_MERMAID_PROJECT_PATH
    gui_exe = proj / "src" / "MermaidDiagramExporter.Gui" / "bin" / "Debug" / "net9.0" / "MermaidDiagramExporter.Gui.exe"
    cli_exe = proj / "src" / "MermaidDiagramExporter" / "bin" / "Debug" / "net9.0" / "MermaidDiagramExporter.exe"
    return QuickTool(
        id="mermaid_diagram_exporter",
        name="Mermaid Diagram Exporter",
        description="Generate Mermaid class diagrams from C# source code via Roslyn (Avalonia GUI & CLI)",
        category="Diagrams & Modeling",
        tool_type="mermaid",
        target_path=str(proj),
        gui_target_path=str(gui_exe),
        cli_target_path=str(cli_exe),
        working_dir=str(proj),
        default_args="--format md",
        launch_mode="both",
    )


class QuickToolsManager:
    def __init__(self, storage_path: Optional[Path] = None) -> None:
        if storage_path is None:
            self.storage_path = (
                Path(__file__).resolve().parents[3] / "app_data" / "quick_tools.json"
            )
        else:
            self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

    def load_tools(self) -> List[QuickTool]:
        if not self.storage_path.exists():
            default_tools = [get_default_mermaid_tool()]
            self.save_tools(default_tools)
            return default_tools

        try:
            content = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(content)
            tools_raw = data.get("tools", [])
            tools: List[QuickTool] = []
            has_mermaid = False
            for item in tools_raw:
                tool = QuickTool(
                    id=item.get("id", str(uuid.uuid4())),
                    name=item.get("name", "Unnamed Tool"),
                    description=item.get("description", ""),
                    category=item.get("category", "General"),
                    tool_type=item.get("tool_type", "executable"),
                    target_path=item.get("target_path", ""),
                    gui_target_path=item.get("gui_target_path", ""),
                    cli_target_path=item.get("cli_target_path", ""),
                    working_dir=item.get("working_dir", ""),
                    default_args=item.get("default_args", ""),
                    launch_mode=item.get("launch_mode", "gui"),
                    date_added=item.get("date_added", ""),
                )
                if tool.id == "mermaid_diagram_exporter" or tool.tool_type == "mermaid":
                    has_mermaid = True
                tools.append(tool)

            if not has_mermaid:
                tools.insert(0, get_default_mermaid_tool())
                self.save_tools(tools)

            return tools
        except Exception as exc:
            print(f"Error loading quick tools: {exc}")
            default_tools = [get_default_mermaid_tool()]
            return default_tools

    def save_tools(self, tools: List[QuickTool]) -> None:
        data = {
            "tools": [asdict(t) for t in tools],
            "updated_at": datetime.now().isoformat(),
        }
        self.storage_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def get_tool(self, identifier: str) -> Optional[QuickTool]:
        tools = self.load_tools()
        target_lower = identifier.lower().strip()
        for t in tools:
            if t.id.lower() == target_lower or t.name.lower() == target_lower:
                return t
        # Fuzzy match
        for t in tools:
            if target_lower in t.name.lower() or target_lower in t.id.lower():
                return t
        return None

    def add_tool(
        self,
        name: str,
        target_path: str,
        description: str = "",
        category: str = "General",
        tool_type: str = "executable",
        gui_target_path: str = "",
        cli_target_path: str = "",
        working_dir: str = "",
        default_args: str = "",
        launch_mode: str = "gui",
    ) -> QuickTool:
        tools = self.load_tools()
        tool_id = str(uuid.uuid4())
        tool = QuickTool(
            id=tool_id,
            name=name.strip(),
            description=description.strip(),
            category=category.strip() or "General",
            tool_type=tool_type,
            target_path=target_path.strip(),
            gui_target_path=gui_target_path.strip(),
            cli_target_path=cli_target_path.strip(),
            working_dir=working_dir.strip(),
            default_args=default_args.strip(),
            launch_mode=launch_mode,
        )
        tools.append(tool)
        self.save_tools(tools)
        return tool

    def edit_tool(
        self,
        tool_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        category: Optional[str] = None,
        target_path: Optional[str] = None,
        working_dir: Optional[str] = None,
        default_args: Optional[str] = None,
        launch_mode: Optional[str] = None,
    ) -> bool:
        tools = self.load_tools()
        target = next((t for t in tools if t.id == tool_id), None)
        if target is None:
            return False

        if name is not None and name.strip():
            target.name = name.strip()
        if description is not None:
            target.description = description.strip()
        if category is not None and category.strip():
            target.category = category.strip()
        if target_path is not None and target_path.strip():
            target.target_path = target_path.strip()
        if working_dir is not None:
            target.working_dir = working_dir.strip()
        if default_args is not None:
            target.default_args = default_args.strip()
        if launch_mode is not None:
            target.launch_mode = launch_mode

        self.save_tools(tools)
        return True

    def delete_tool(self, tool_id: str) -> bool:
        tools = self.load_tools()
        initial_len = len(tools)
        tools = [t for t in tools if t.id != tool_id]
        if len(tools) < initial_len:
            self.save_tools(tools)
            return True
        return False

    def resolve_tool_invocation(
        self, tool: QuickTool, for_gui: bool = True, extra_args: Optional[List[str]] = None
    ) -> Tuple[str, List[str], str]:
        """
        Returns (executable_or_cmd, arguments_list, working_directory).
        """
        if extra_args is None:
            extra_args = []

        if tool.tool_type == "mermaid":
            proj_root = Path(tool.target_path) if tool.target_path else DEFAULT_MERMAID_PROJECT_PATH
            cwd = str(proj_root)

            if for_gui:
                gui_exe = Path(tool.gui_target_path) if tool.gui_target_path else (
                    proj_root / "src" / "MermaidDiagramExporter.Gui" / "bin" / "Debug" / "net9.0" / "MermaidDiagramExporter.Gui.exe"
                )
                if gui_exe.exists():
                    return str(gui_exe), list(extra_args), cwd
                else:
                    return "dotnet", ["run", "--project", "src/MermaidDiagramExporter.Gui", "--"] + list(extra_args), cwd
            else:
                cli_exe = Path(tool.cli_target_path) if tool.cli_target_path else (
                    proj_root / "src" / "MermaidDiagramExporter" / "bin" / "Debug" / "net9.0" / "MermaidDiagramExporter.exe"
                )
                if cli_exe.exists():
                    return str(cli_exe), list(extra_args), cwd
                else:
                    return "dotnet", ["run", "--project", "src/MermaidDiagramExporter", "--"] + list(extra_args), cwd

        # Custom tool handling
        target = tool.target_path
        cwd = tool.working_dir or (str(Path(target).parent) if Path(target).is_file() else "")
        args = []
        if tool.default_args:
            args.extend(tool.default_args.split())
        args.extend(extra_args)

        # Python script check
        if target.endswith(".py"):
            return sys.executable, [target] + args, cwd

        return target, args, cwd

    def launch_tool(
        self,
        tool: QuickTool,
        for_gui: bool = True,
        extra_args: Optional[List[str]] = None,
        detached: bool = True,
    ) -> subprocess.Popen:
        cmd, args, cwd = self.resolve_tool_invocation(tool, for_gui=for_gui, extra_args=extra_args)
        full_command = [cmd] + args

        creationflags = 0
        if detached and os.name == "nt":
            creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

        process = subprocess.Popen(
            full_command,
            cwd=cwd or None,
            creationflags=creationflags,
            shell=False,
        )
        return process
