# Obsidian Companion Server Launcher

Launches the Obsidian retrieval companion service — the FastAPI app under
`bundled_projects/obsidian_companion` that the Obsidian plugin
(`gpt4free-text-generator-plugin`) uses for external code/docs indexing.

- Default port: `43110` (must stay in sync with `retrieval.companion.endpoint`
  in the Obsidian plugin settings).
- Default command: `python -m app.main`.
- The companion is intentionally separate from the gpt4freeTest server
  (port 8001): different dependencies (tree-sitter vs g4f/yt-dlp), different
  lifecycles, one crash must not kill the other.

## Buttons

- `Install Requirements` — creates a managed venv under
  `app_data/venvs/obsidian_companion_<hash>/` (hash of the project path) and
  installs `requirements.txt` plus `pytest` into it.
- `Start Server` — runs the start command with the managed venv on `PATH` and
  sets `COMPANION_STATE_DIR` to `app_data/companion-state` so the allowlist
  file lives with the rest of the app state. Refuses to start if the port is
  already in use.
- `Stop Server` — terminates the managed process.
- `Check Port` — netstat check for the expected port.
- `Stop Port Owner` — kills whatever PID holds the expected port (with
  confirmation). Needed when GeneralTools was closed without stopping the
  server: the orphaned python process keeps the port and blocks Start.
- `Health Check` — hits `http://127.0.0.1:43110/status` and reports version and
  allowlist size.
- `Open Server URL` — opens the `/status` page in the browser.

## Notes

- Allowlist management (add/remove source roots) is done in the Obsidian plugin
  settings or via the companion HTTP API (`/allowlist/add`, `/allowlist/remove`).
- To run the test suite manually:

```powershell
.\app_data\venvs\obsidian_companion_<hash>\Scripts\python.exe -m pytest bundled_projects\obsidian_companion\tests -q
```
