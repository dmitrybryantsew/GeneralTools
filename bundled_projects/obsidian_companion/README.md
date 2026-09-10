# Obsidian Companion (retrieval/indexing service)

Local FastAPI service for the Obsidian plugin (`gpt4free-text-generator-plugin`,
repo `LLMAutomationForObsidianPlugin`). It scans allowlisted source roots,
parses code with tree-sitter (Python, C#, TypeScript, JavaScript) and Markdown,
and returns `ChunkDraft[]` JSON that the plugin inserts into its FTS5 + vector
stores for hybrid search and LLM context.

This is the **single source of truth** for the companion code. It was moved
here from `LLMAutomationForObsidianPlugin/companion/` — that folder was deleted
after the move. Do not recreate a second copy there.

## What it does

- Loopback-only FastAPI on `127.0.0.1:43110` (config in `app/config.py`).
- Endpoints: `/status`, `/sources`, `/allowlist/add`, `/allowlist/remove`,
  `/source/scan`, `/source/git-info`, `/source/index`.
- Allowlist: the service only touches directories the user explicitly added.
  State lives in a JSON file; override the location with the
  `COMPANION_STATE_DIR` environment variable (the launcher sets it to this
  repo's `app_data/companion-state`).
- Chunking: Markdown by headings, code by AST symbols (tree-sitter), other
  files by line windows. Chunk shape matches the plugin's
  `RetrievalChunkDraft` TS interface exactly.

## Separation from gpt4freeTest

This project is intentionally separate from `bundled_projects/gpt4freeTest`
(the LLM/transcript/YouTube helper on port 8001):

- Different dependencies (tree-sitter wheels vs g4f/yt-dlp stack).
- Different lifecycles; one crashing must not kill the other.
- The Obsidian plugin talks to each over its own port/protocol
  (8001 = `helperServerUrl`, 43110 = `retrieval.companion.endpoint`).

Both are managed from the GeneralTools GUI:
- `app/plugins/obsidian_companion_launcher` (port 43110, this service)
- `app/plugins/gpt4free_server_launcher` (port 8001, untouched)

## Install & run

Use the GeneralTools launcher plugin ("Obsidian Companion Server") which
manages a virtualenv under `app_data/venvs/obsidian_companion_<hash>/`, or run
manually:

```powershell
cd H:\Common\Python\GeneralTools\bundled_projects\obsidian_companion
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 43110
```

Or simply: `.\.venv\Scripts\python.exe -m app.main`

The launcher's "Install Requirements" button does the venv + pip steps.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

The suite is self-contained (tests set `COMPANION_STATE_DIR` to a temp dir in
`tests/conftest.py`, so the real allowlist is never touched).

## Protocol compatibility

`app/config.py::PROTOCOL_VERSION` must stay in sync with the versions the
Obsidian plugin accepts (see `CompanionClient` in the plugin repo). Do not
change the HTTP contract or the `ChunkDraft` field names without bumping the
version on both sides.
