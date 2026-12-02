# Quick Access Plugin

A folder bookmarking and rapid navigation tool for GeneralTools.

## Features

- **Folder & Subfolder Import**: Select any root folder, and all child subfolders can be automatically discovered and bookmarked up to a configurable depth (skipping hidden or build dirs like `.git`, `node_modules`, `bin`, `obj`).
- **Single-Click Opening**: Open any folder directly in Windows Explorer or open a PowerShell terminal with working directory set to that folder.
- **Full Edit & Delete Operations**: Edit display names, paths, or groups. Remove single folders or parent folders with their subfolders.
- **Cut / Split Large Files for AI Chat**: Split massive files (such as 30,000+ line Mermaid diagrams or documents) into clean, self-contained chunks (max 10 docs, each under 350 KB) with complete namespaces and relationships so AI chat bots do not truncate them.
- **Application Menu Integration**: Access all quick access folders directly from the top menu bar (`Quick Access` menu) of GeneralTools without having to switch windows or navigate Explorer.
- **Full Headless CLI Support**: Manage and launch bookmarks from the terminal or scripts.

## CLI Usage

List all bookmarked folders:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli list
```

Cut / Split a large file for AI Chat (e.g. 8 chunks + index manifest):
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli split "H:\path\to\_PFE.md" --max-chunks 8 --open
```

Add a folder and its immediate subfolders:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli add "E:\Games\UnityGames" --subfolders --depth 1
```

Add just a single folder:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli add "H:\Common\Python\GeneralTools"
```

Open a folder in Windows Explorer:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli open "GeneralTools"
```

Open in PowerShell:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli open "GeneralTools" --terminal
```

Remove a folder:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli remove "GeneralTools"
```
