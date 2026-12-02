---
name: general-tools
description: >-
  Guide and headless CLI dispatcher for H:\Common\Python\GeneralTools: PDF book slicer,
  markdown-to-pdf converter, academic literature search, local Whisper GPU transcription,
  silence audio chunking, neural TTS, Obsidian companion retrieval server, and local LLM/embedding servers.
---

# GeneralTools Helper Skill

This skill allows agents to immediately discover, run, and integrate the tools in `H:\Common\Python\GeneralTools` without opening the PyQt GUI.

## Quick CLI Execution Commands

Always run using the project virtual environment from `H:\Common\Python\GeneralTools`:

```powershell
# Python executable
$PYTHON = "H:\Common\Python\GeneralTools\.venv\Scripts\python.exe"
```

### 1. PDF Book Slicer
Extract a specific page range as PDF or text:
```powershell
& $PYTHON -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-path "D:\Exports\chapter.pdf"
& $PYTHON -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --start 10 --end 35 --output-format txt
& $PYTHON -m app.plugins.pdf_book_slicer.cli "C:\path\book.pdf" --list-outline
```

### 2. Markdown Docs to PDF
Recursively compile Markdown folders into PDFs with bookmarks:
```powershell
& $PYTHON -m app.plugins.markdown_docs_to_pdf.cli "E:\path\to\docs"
```

### 3. Scientific Literature Search
Search Crossref, OpenAlex, CyberLeninka, CORE, arXiv:
```powershell
& $PYTHON -m app.plugins.article_search.cli --query "your research topic" --max-results 30 --output "output\results.md"
& $PYTHON -m app.plugins.article_search.cli --preset silver_thiocyanate --output "output\silver.md"
```

### 4. Local GPU Whisper ASR
Transcribe audio/video locally with Const-me Whisper (Vulkan/DirectCompute):
```powershell
& $PYTHON -m app.plugins.local_whisper_asr.cli "D:\audio.wav" --language ru --smart-chunks --output "D:\transcript.txt"
```

### 5. Silence Audio Chunker
Split audio/video into clean silence-aware chunks for speech models:
```powershell
& $PYTHON -m app.plugins.silence_audio_chunker.cli "D:\audio.mp3" --output-dir "D:\chunks" --split-wav
```

### 6. Neural TTS Tester
Synthesize text to WAV via local Kokoro/Kitten models:
```powershell
& $PYTHON -m app.plugins.neural_tts_tester.cli "Текст для синтеза" -o "output\speech.wav"
```

---

## Server Ports & Services

* **Obsidian Companion Service (Port 43110):** `bundled_projects/obsidian_companion`
* **Local Embedding Server (Port 8005):** `app/plugins/local_embedding_server` (Qwen3-Embedding GGUF)
* **Local LLM Server (Port 8000):** `app/plugins/local_llm_server`
* **CrispASR (Port 8080/8090):** `bundled_projects/CrispASR`

Full documentation and plugin creation details are in [AGENTS.md](file:///H:/Common/Python/GeneralTools/AGENTS.md).
