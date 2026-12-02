# AGENTS.md — GeneralTools Agent & Automation Guide

> **For AI Agents (Antigravity, Cursor, Windsurf, Claude Code, etc.) and Developers:**  
> This file is the primary machine-readable reference for discovering, running, and extending tools in `H:\Common\Python\GeneralTools`.
> When working in this repository, **consult this file first** instead of re-auditing individual plugins.

---

## 1. Quick Decision Matrix: "What do you want to do?"

| Goal / Task | Recommended Tool | Execution Method | Primary Path / Module |
| :--- | :--- | :--- | :--- |
| **Slice PDF by page range** | `pdf_book_slicer` | **Headless CLI** | `app.plugins.pdf_book_slicer.cli` |
| **Extract PDF outline/bookmarks to text/PDF** | `pdf_book_slicer` | **Headless CLI** | `app.plugins.pdf_book_slicer.cli` |
| **Convert Markdown docs to PDF with bookmarks** | `markdown_docs_to_pdf` | **Headless CLI** | `app.plugins.markdown_docs_to_pdf.cli` |
| **Search academic/scientific literature** | `article_search` | **Headless CLI** | `app.plugins.article_search.cli` |
| **Split audio/video by silence into 16kHz WAV** | `silence_audio_chunker` | **Headless CLI** | `app.plugins.silence_audio_chunker.cli` |
| **Transcribe audio/video with local Whisper GPU** | `local_whisper_asr` | **Headless CLI** | `app.plugins.local_whisper_asr.cli` |
| **Transcribe audio/video via OpenRouter API** | `openrouter_audio_transcriber` | GUI / Script | `app.plugins.openrouter_audio_transcriber` |
| **Local Speech Synthesis (TTS: Kokoro/Kitten)** | `neural_tts_tester` | **Headless CLI** / GUI | `app.plugins.neural_tts_tester.cli` |
| **Launch Obsidian Companion service** | `obsidian_companion_launcher` | Background Server | `bundled_projects/obsidian_companion` |
| **Launch Local Embedding Server (Qwen3)** | `local_embedding_server` | Background Server | `app.plugins.local_embedding_server` |
| **Launch Local LLM Server (llama-server)** | `local_llm_server` | Background Server | `app.plugins.local_llm_server` |
| **Launch Local Vulkan ASR/TTS (CrispASR)** | `local_asr_server` / `local_tts_server` | Background Server | `bundled_projects/CrispASR` |
| **Run Roslyn C# Diagram Exporter (Mermaid)** | `quick_tools` | **Headless CLI** / GUI | `app.plugins.quick_tools.cli` |
| **Manage / Open bookmarked project folders** | `quick_access` | **Headless CLI** / GUI | `app.plugins.quick_access.cli` |
| **Download YouTube playlist / audio to MP3** | `yt_playlist_downloader` | GUI (yt-dlp wrapper) | `app.plugins.yt_playlist_downloader` |
| **Download generic video with cookies / Odin** | `generic_site_downloader` | GUI (yt-dlp wrapper) | `app.plugins.generic_site_downloader` |
| **Convert Google Drive AI chat export to text** | `google_drive_ai_conversation_to_text`| GUI / Parser | `app.plugins.google_drive_ai_conversation_to_text` |
| **Browser-backed LLM proxies (Qwen/DeepSeek/ZAI)**| `browser_llm_proxy_launcher` | GUI / Launcher | `app.plugins.browser_llm_proxy_launcher` |

---

## 2. Python Environment & Execution Rules

1. **Virtual Environment:**  
   Always use the project's virtual environment:
   ```powershell
   H:\Common\Python\GeneralTools\.venv\Scripts\python.exe
   ```
2. **Working Directory:**  
   When executing CLI modules, set your working directory to the repo root:
   ```powershell
   H:\Common\Python\GeneralTools
   ```
3. **Managed Tool Venvs:**  
   Some standalone projects (`obsidian_companion`, `gpt4freeTest`) use isolated venvs managed in:
   ```powershell
   app_data\venvs\obsidian_companion_*
   app_data\venvs\gpt4free_*
   ```

---

## 3. Headless CLI Reference (Ready for Agent Terminal Execution)

Agents should execute these tools directly via `run_command` without launching the PyQt GUI.

### A. PDF Book Slicer (`app.plugins.pdf_book_slicer.cli`)
```powershell
# Cut specific page range to new PDF
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-path "D:\Exports\chapter.pdf"

# Extract page range as plain text
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-format txt

# List outline / bookmarks
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --list-outline

# Export outline / bookmarks to text file
.\.venv\Scripts\python.exe -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --export-outline --output-path "D:\Exports\outline.txt"
```

### B. Markdown Docs To PDF (`app.plugins.markdown_docs_to_pdf.cli`)
Recursively converts all `.md` files in a folder into structured PDFs with hierarchical bookmarks:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.markdown_docs_to_pdf.cli "E:\Games\UnityGames\MyGame\docs"
```

### C. Scientific Literature Search (`app.plugins.article_search.cli`)
Searches Crossref, OpenAlex, CyberLeninka, CORE, arXiv with automated deduplication and OA full-text resolution:
```powershell
# Run with preset (e.g. silver thiocyanate)
.\.venv\Scripts\python.exe -m app.plugins.article_search.cli --preset silver_thiocyanate --output output\report.md

# Custom query
.\.venv\Scripts\python.exe -m app.plugins.article_search.cli --query "electrodeposition copper pyrophosphate" --max-results 40 --output output\copper.md

# Resolve legal full-text PDFs from a previously saved JSON
.\.venv\Scripts\python.exe -m app.plugins.article_search.cli --from-json output\report.json --resolve 50 --resolve-all --email user@example.org --reading-list output\reading_list.md
```

### D. Local Whisper ASR (`app.plugins.local_whisper_asr.cli`)
Transcribes local audio/video with DirectCompute GPU-accelerated Whisper and silence-aware chunking:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.local_whisper_asr.cli "D:\Audio\recording.wav" --language ru --smart-chunks --output "D:\Audio\transcript.txt"
```

### E. Silence Audio Chunker (`app.plugins.silence_audio_chunker.cli`)
Detects silence in audio/video and creates 16 kHz mono WAV chunks for ASR ingestion:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.silence_audio_chunker.cli "D:\Audio\lecture.mp4" --output-dir "D:\Audio\chunks" --split-wav
```

### F. Neural TTS Tester (`app.plugins.neural_tts_tester.cli`)
Synthesizes speech using local Kokoro models:
```powershell
.\.venv\Scripts\python.exe -m app.plugins.neural_tts_tester.cli "Текст для синтеза речи" -o "output\speech.wav" --voice af_heart
```

### G. Quick Access (`app.plugins.quick_access.cli`)
```powershell
# List bookmarked folders
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli list

# Add bookmark
.\.venv\Scripts\python.exe -m app.plugins.quick_access.cli add "E:\Projects\Game" --name "Game Project" --group "Gamedev"
```

### H. Quick Tools (`app.plugins.quick_tools.cli`)
```powershell
# Run Mermaid C# diagram extractor CLI
.\.venv\Scripts\python.exe -m app.plugins.quick_tools.cli run mermaid "E:\Projects\Game\Scripts" --format md
```

---

## 4. Server Port Allocation Map (Preventing Collisions)

When running background servers or checking for listening ports, consult this registry:

| Port | Service / Tool | Component | Source Location |
| :--- | :--- | :--- | :--- |
| **43110** | **Obsidian Companion Service** | FastAPI HTTP Server (retrieval, indexing, PDF parser) | `bundled_projects/obsidian_companion` |
| **8005** | **Local Embedding Server** | llama-server (Qwen3-Embedding GGUF) | `app/plugins/local_embedding_server` |
| **8000** | **Local LLM Server** | llama-server (GGUF chat models) | `app/plugins/local_llm_server` |
| **8080** / **8090** | **Local CrispASR Server** | CrispASR HTTP `/v1/audio/transcriptions` | `bundled_projects/CrispASR` |
| **3000**–**3010** | **Browser LLM Proxies** | Node.js Playwright proxies (Qwen, DeepSeek, ZAI) | `bundled_projects/Free*` |

---

## 5. Plugin Architecture & Authoring Standard

All plugins live under `app/plugins/<tool_id>/`.
The dynamic loader (`app/plugin_loader.py`) discovers every folder with a `plugin.py` exposing `get_plugin() -> ScriptPlugin`.

### Standard Plugin File Structure:
```text
app/plugins/<tool_id>/
├── __init__.py
├── plugin.py        # Required: returns ScriptPlugin definition
├── ui.py            # Required: QWidget GUI tab implementation
├── cli.py           # Recommended: headless CLI entrypoint for agents/scripts
└── README.md        # Required: documentation, requirements, examples
```

### Minimal `plugin.py` Template:
```python
from __future__ import annotations
from app.plugin_base import ScriptPlugin
from .ui import ToolWidget

def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="my_tool",
        name="My Tool Name",
        description="Clear one-sentence description of what this tool does.",
        create_widget=lambda: ToolWidget(),
    )
```

---

## 6. Testing

Run automated tests using pytest:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/
```
