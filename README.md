# Simple Scripts Aggregator (Prototype)

PyQt GUI app that discovers script tools from `app/plugins/`, lists them, and supports search by name/description.

## Included tool

- `PDF Book Slicer`: choose a PDF and page range, then create:
  - `output/<bookName>/<start-end>/<bookName>_<start-end>.pdf`
- `gpt4freeTest Server Launcher`: launch your external server project directory
  with a custom command (for your Obsidian plugin backend) without modifying that project.
  - Includes `Install Requirements` and uses a managed venv in `app_data/venvs/...`.
  - Includes quick access to `Transcript API test Page.html` for YouTube transcript checks.
- `Ascii Or Text To Image`: embedded wrapper around your external
  `E:\Programming\PythonProjects\AsciOrTextToImage` project, exposing its `create_*`
  generators directly inside the main app.
- `Google Drive AI Conversation To Text`: convert exported Gemini / Google AI
  conversation JSON into readable text with preview and export.
- `YT Playlist Downloader`: download YouTube playlist or single-video audio to MP3
  with retry handling. Requires `ffmpeg` installed on PATH.

## Run

```powershell
.\setup.ps1
.\run.ps1
```

## Add more tools

1. Create a folder under `app/plugins/<your_tool>/`.
2. Add `plugin.py` with `get_plugin()` returning `ScriptPlugin`.
3. Include a QWidget class for the tool UI.
