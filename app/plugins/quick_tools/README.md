# Quick Tools Plugin

Custom tool and executable launcher for GeneralTools, featuring built-in support for **MermaidDiagramExporter** (.NET 9 + Roslyn) and user-configurable custom applications and scripts.

## Features

- **Mermaid Diagram Exporter Integration**:
  - Direct 1-click launch for the Avalonia GUI desktop app (`MermaidDiagramExporter.Gui.exe` or `dotnet run`).
  - Embedded CLI diagram runner: scan any C# folder, pick format (`md`, `mmd`, `both`), toggle exclusions (`--no-fields`, `--no-methods`, etc.), and view live compiler output.
- **Custom Tool Library**:
  - Add any `.exe`, `.py` script, or console command.
  - Configure working directory, default arguments, and launch mode (GUI detached window or console with captured output).
  - Edit and delete operations.
- **Top Menu Bar Integration**:
  - Run tools directly from the `Quick Tools` menu in the application menu bar.
- **Headless CLI Support**:
  - Run tools and Mermaid exporter directly from PowerShell / terminal.

## CLI Usage

### Mermaid Diagram Exporter

Launch the Avalonia GUI:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid --gui
```

Generate diagrams from C# source code (Markdown format):
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid "E:\Games\UnityGames\TowerDefence" --format md
```

Generate both `.md` and `.mmd` diagrams with options:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid "E:\Games\UnityGames\importedUnityPackagesToAIWith\MermaidDiagramExporter\src" -o "output\diagrams" --format both --no-fields --no-methods
```

Show Mermaid CLI options:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid --help
```

### Custom Tools Management

List all configured quick tools:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli list
```

Add a custom tool:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli add --name "Obsidian" --target "C:\Users\User\AppData\Local\Obsidian\Obsidian.exe" --category "Notes" --mode gui
```

Run a custom tool by name or ID:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run "Obsidian"
```

Remove a tool:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli remove "Obsidian"
```
