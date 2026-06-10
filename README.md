# Simple Scripts Aggregator (Prototype)

PyQt GUI app that discovers script tools from `app/plugins/`, lists them, and supports search by name/description.

## Included tool

- Browser LLM Proxy Launcher: tabbed launcher for private Qwen, Z.AI, and DeepSeek browser-backed OpenAI-compatible proxies plus Hermes Agent configuration.
  - Clone/pull each proxy repo, run 
pm install, authenticate browser sessions, start/stop proxies, check health, and run chat/tool-call tests.
  - Usage guide: pp/plugins/browser_llm_proxy_launcher/README.md.
- `PDF Book Slicer`: choose a PDF and page range, then create:
  - `output/<bookName>/<start-end>/<bookName>_<start-end>.pdf`
  - Usage guide: `app/plugins/pdf_book_slicer/README.md`.
- `Markdown Docs To PDF`: choose a docs folder and convert all `.md` files
  recursively to:
  - `output/GeneratedPDFFromMD/<projectName>/<relative-doc-path>.pdf`
  - Example: `E:\Games\UnityGames\TowerDefence\docs` becomes
    `output/GeneratedPDFFromMD/TowerDefence/...`
  - Markdown headings are also written as real PDF outline/bookmark entries
  - Usage guide: `app/plugins/markdown_docs_to_pdf/README.md`.
- `gpt4freeTest Server Launcher`: launch your external server project directory
  with a custom command (for your Obsidian plugin backend) without modifying that project.
  - Includes `Install Requirements` and uses a managed venv in `app_data/venvs/...`.
  - Includes quick access to `Transcript API test Page.html` for YouTube transcript checks.
  - The project source is now vendored under `bundled_projects/gpt4freeTest`.
  - Usage guide: `app/plugins/gpt4free_server_launcher/README.md`.
- `Ascii Or Text To Image`: embedded wrapper around your external
  `E:\Programming\PythonProjects\AsciOrTextToImage` project, exposing its `create_*`
  generators directly inside the main app.
  - Usage guide: `app/plugins/asci_or_text_to_image/README.md`.
- `Google Drive AI Conversation To Text`: convert exported Gemini / Google AI
  conversation JSON into readable text with preview and export.
  - Usage guide: `app/plugins/google_drive_ai_conversation_to_text/README.md`.
- `Generic Site Video Downloader`: download a single site video with `yt-dlp`,
  optional browser cookies, and Odin/media-manifest fallback handling.
  - Usage guide: `app/plugins/generic_site_downloader/README.md`.
- `Local LLM Server`: run `llama-server` with a local GGUF model and expose an
  OpenAI-compatible chat endpoint with a bundled test page.
  - Usage guide: `app/plugins/local_llm_server/README.md`.
- `Local ASR Server`: build/run CrispASR with local Qwen3-ASR GGUF models
  for OpenAI-compatible transcription endpoints and local file tests.
  - Usage guide: `app/plugins/local_asr_server/README.md`.
- `Local TTS Server`: focused Qwen3-TTS server controls using the same
  bundled CrispASR project and shared model folder.
  - Usage guide: `app/plugins/local_tts_server/README.md`.
- `OpenRouter Audio Transcriber`: convert local audio or video files to text
  with `qwen/qwen3-asr-flash-2026-02-10`, using the OpenRouter key from Settings.
  - Optional start time and duration fields let you transcribe only a selected range.
  - Video input requires `ffmpeg` on PATH.
  - Usage guide: `app/plugins/openrouter_audio_transcriber/README.md`.
- `YT Playlist Downloader`: download YouTube playlist or single-video audio to MP3
  with retry handling. Requires `ffmpeg` installed on PATH.
  - Usage guide: `app/plugins/yt_playlist_downloader/README.md`.

## Settings

- General app settings now include `OpenRouter` and `Chutes` API keys.
- They are stored in local app settings and mirrored into `bundled_projects/gpt4freeTest/.env`.

## Run

```powershell
.\setup.ps1
.\run.ps1
```

Optional CLI for the Markdown converter:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.markdown_docs_to_pdf.cli "E:\Games\UnityGames\TowerDefence\docs"
```

CLI for the PDF slicer:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35
```

This is the preferred headless entrypoint when you want an agent to cut a PDF page range from the console.

Save to a specific file path:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-path "D:\Exports\chapter-1.pdf"
```

Extract the selected page range as text instead of PDF:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-format txt
```

List embedded PDF outline/bookmarks:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --list-outline
```

Save embedded PDF outline/bookmarks to a text file:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --export-outline --output-path "D:\Exports\book-outline.txt"
```

Save embedded PDF outline/bookmarks to a PDF file:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --export-outline --output-format pdf --output-path "D:\Exports\book-outline.pdf"
```

Build 7 collections from top-level numbered chapter bookmarks without reading the whole book body:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --group-count 7 --outline-level 0 --title-pattern "^\d+\."
```

## Add more tools

1. Create a folder under `app/plugins/<your_tool>/`.
2. Add `plugin.py` with `get_plugin()` returning `ScriptPlugin`.
3. Include a QWidget class for the tool UI.



