# Simple Scripts Aggregator (Prototype)

PyQt GUI app that discovers script tools from `app/plugins/`, lists them, and supports search by name/description.

> 🤖 **For AI Agents & Automation:** See [AGENTS.md](AGENTS.md) for the complete headless CLI reference, tool selection matrix, server port allocation map, and developer guidelines.

## Included tools

- `Quick Access`: bookmark folders and all child subfolders with configurable depth, edit and delete entries, and click any folder in the app menu or UI to open it instantly in Windows Explorer or PowerShell without navigating the Windows file manager.
  - Usage guide: `app/plugins/quick_access/README.md`.
  - CLI: `.venv\Scripts\python.exe -m app.plugins.quick_access.cli list`
- `Quick Tools`: launcher for external tools, executables, and scripts, pre-configured with `MermaidDiagramExporter` (`E:\Games\UnityGames\importedUnityPackagesToAIWith\MermaidDiagramExporter`) for both GUI (Avalonia desktop) and CLI (Roslyn C# class diagram generator) execution.
  - Usage guide: `app/plugins/quick_tools/README.md`.
  - CLI: `.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid --gui`
  - CLI diagram export: `.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid "E:\path\to\csharp\project" --format md`
- Browser LLM Proxy Launcher: tabbed launcher for private Qwen, Z.AI, and DeepSeek browser-backed OpenAI-compatible proxies plus Hermes Agent configuration.
  - Clone/pull each proxy repo, run `npm install`, authenticate browser sessions, start/stop proxies, check health, and run chat/tool-call tests.
  - Usage guide: `app/plugins/browser_llm_proxy_launcher/README.md`.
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
- `Obsidian Companion Server`: launch the Obsidian retrieval companion service
  (the FastAPI scanner/indexer/tree-sitter chunker used by the Obsidian plugin
  for external code/docs indexing on port 43110).
  - Managed venv in `app_data/venvs/obsidian_companion_*`, allowlist state in
    `app_data/companion-state`.
  - The project source lives under `bundled_projects/obsidian_companion`
    (single copy; moved from the plugin repo).
  - Usage guide: `app/plugins/obsidian_companion_launcher/README.md`.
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
- `Local Embedding Server`: run `llama-server` with a Qwen3-Embedding GGUF and
  expose an OpenAI-compatible `/v1/embeddings` endpoint on port 8005 for the
  Obsidian plugin's semantic search.
  - Usage guide: `app/plugins/local_embedding_server/README.md`.
- `Local ASR Server`: build/run CrispASR with local Qwen3-ASR GGUF models
  for OpenAI-compatible transcription endpoints and local file tests.
  - Usage guide: `app/plugins/local_asr_server/README.md`.
- `Local TTS Server`: focused Qwen3-TTS server controls using the same
  bundled CrispASR project and shared model folder.
  - Usage guide: `app/plugins/local_tts_server/README.md`.
- `Neural TTS Tester`: install and test Python TTS engines, currently Kokoro
  TTS, Kokoro ONNX DirectML, and KittenTTS, and compare generated WAV output on this PC.
  - Usage guide: `app/plugins/neural_tts_tester/README.md`.
- `OpenRouter Audio Transcriber`: convert local audio or video files to text
  with `qwen/qwen3-asr-flash-2026-02-10`, using the OpenRouter key from Settings.
  - Optional start time and duration fields let you transcribe only a selected range.
  - Video input requires `ffmpeg` on PATH.
  - Usage guide: `app/plugins/openrouter_audio_transcriber/README.md`.
- `Local Whisper ASR`: transcribe local audio/video with the Const-me Windows
  Whisper executable, with ffmpeg chunking, silence-aware chunks, stop control,
  resume-from-job, and batch retries. Also exposes a CLI.
  - Usage guide: `app/plugins/local_whisper_asr/README.md`.
- `Silence Audio Chunker`: detect silence in audio/video, create ASR-friendly
  timing ranges, and optionally split to 16 kHz mono WAV chunks. Also exposes a CLI.
  - Usage guide: `app/plugins/silence_audio_chunker/README.md`.
- `YT Playlist Downloader`: download YouTube playlist or single-video audio to MP3
  with retry handling. Requires `ffmpeg` installed on PATH.
  - Usage guide: `app/plugins/yt_playlist_downloader/README.md`.
- `Article Search (Scientific Literature)`: multi-source literature discovery
  (Crossref, OpenAlex, CyberLeninka, CORE, arXiv) with RU/EN queries, topic
  keyword ranking, deduplication, OA/Unpaywall checks, legal full-text
  resolution (verified OA PDFs / OA pages / DOI fallback) and CSV/JSON/Markdown
  export. Includes a preset for bright silver plating in thiocyanate
  electrolyte. Metadata + legal OA links only; no paywall-bypass services.
  - Usage guide: `app/plugins/article_search/README.md`.
  - CLI: `.venv\Scripts\python.exe -m app.plugins.article_search.cli --preset silver_thiocyanate --output output\report.md`
  - Resolve full texts offline from a saved report: `.venv\Scripts\python.exe -m app.plugins.article_search.cli --from-json output\article_search_silver_thiocyanate.json --resolve 50 --resolve-all --email you@example.org --reading-list output\article_search_legal_reading_list.md`

## Settings

- General app settings now include `OpenRouter` and `Chutes` API keys.
- They are stored in local app settings and mirrored into `bundled_projects/gpt4freeTest/.env`.

## Server Ports Map

| Port | Service | Project / Plugin | Description |
| :--- | :--- | :--- | :--- |
| **43110** | Obsidian Companion | `bundled_projects/obsidian_companion` | FastAPI scanner, indexer, and PDF reader for Obsidian |
| **8005** | Local Embedding | `app/plugins/local_embedding_server` | llama-server with Qwen3-Embedding GGUF |
| **8000** | Local LLM | `app/plugins/local_llm_server` | llama-server with GGUF chat models |
| **8080** / **8090** | CrispASR | `bundled_projects/CrispASR` | Vulkan-accelerated ASR and TTS server |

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



