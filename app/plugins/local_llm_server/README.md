# Local LLM Server

Runs `llama-server` from llama.cpp with a local GGUF model and exposes an
OpenAI-compatible chat endpoint. The plugin also includes a browser chat test
page.

This tool is useful for:

- Running a local Qwen GGUF chat model.
- Starting and stopping `llama-server` from the GeneralTools UI.
- Downloading supported GGUF models into the local model folder.
- Testing `/v1/chat/completions` from the UI or bundled chat page.

## Location

Plugin folder:

```text
app/plugins/local_llm_server
```

Bundled chat page:

```text
app/plugins/local_llm_server/llm_chat.html
```

Settings file:

```text
app_data/local_llm_server.json
```

Default model folder:

```text
bundled_projects/llm_models
```

## Default Server

Default port:

```text
8004
```

Default chat endpoint:

```text
http://127.0.0.1:8004/v1/chat/completions
```

Default model path:

```text
bundled_projects/llm_models/Qwen_Qwen3.5-4B-Q4_K_M.gguf
```

Default server args:

```text
--host 127.0.0.1 --jinja -ngl 999 -fa auto -c 16384 -b 1024 -ub 128 --alias qwen3.5-4b
```

The plugin adds `--port <port>` and `-m <model>` automatically.

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Local LLM Server`.
3. Click `Check Requirements`.
4. Install llama.cpp with `Install llama.cpp (winget)` if needed.
5. Choose a model in `Download Model`.
6. Click `Download Model` if the selected GGUF file is missing.
7. Confirm `llama-server.exe`, model path, port, and server args.
8. Click `Start Server`.
9. Use `Test Prompt` or `Open Chat Test Page`.

Use `Stop Server` to terminate the server. `Check Port` and `Stop Port Owner`
help diagnose stale processes on the configured port.

## Model Options

The download dropdown supports:

- `Qwen3.5 4B Q4_K_M`: default, balanced.
- `Qwen3.5 4B Q5_K_M`: better quality.
- `Qwen3.5 4B Q6_K`: high quality.
- `Qwen3.5 4B Q8_0`: largest 4B quant.
- `Qwen3 4B Q4_K_M`: older fallback.

Downloads use Hugging Face URLs from the configured model repositories and
write files under `bundled_projects/llm_models`.

## Controls

- `llama-server.exe`: executable path or command name.
- `Download Model`: model option used by `Download Model`.
- `Local Models`: detected `.gguf` files in the default/current model folder.
- `GGUF Model`: exact model file passed to `llama-server`.
- `Server Port`: local port, default `8004`.
- `Server Args`: extra `llama-server` args, excluding `--port` and `-m`.
- `Serve bundled chat page from llama-server`: adds `--path` for this plugin
  folder so `/llm_chat.html` is served by `llama-server`.
- `Enable llama.cpp built-in tools`: adds `--tools`.

## Agent Tools Warning

When `Enable llama.cpp built-in tools` is checked, the plugin starts
`llama-server` with `--tools`.

The label describes the built-in tool capability as file read/write/search and
shell commands. Enable this only when you intend to expose those capabilities
to the local model/server session.

## Chat Page

`Open Chat Test Page` opens:

```text
http://127.0.0.1:8004/llm_chat.html
```

when the server is running and serving the plugin folder. If the server is not
running, it opens the local `llm_chat.html` file directly.

The page sends requests to the configured `/v1/chat/completions` endpoint.

## Requirement Checks

`Check Requirements` reports whether these tools are available:

- `llama-server.exe`
- `llama-server`
- `curl.exe`
- `winget`

It also checks whether the selected GGUF model exists.

## Headless Equivalent

There is no standalone CLI module for this plugin. The server command it
builds is equivalent to:

```powershell
cd H:\Common\Python\GeneralTools
llama-server.exe --port 8004 --host 127.0.0.1 --jinja -ngl 999 -fa auto -c 16384 -b 1024 -ub 128 --alias qwen3.5-4b -m "H:\Common\Python\GeneralTools\bundled_projects\llm_models\Qwen_Qwen3.5-4B-Q4_K_M.gguf"
```

If serving the bundled chat page, add:

```powershell
--path "H:\Common\Python\GeneralTools\app\plugins\local_llm_server"
```

Test the endpoint:

```powershell
curl.exe -sS -H "Content-Type: application/json" `
  -d "{\"model\":\"qwen3.5-4b\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with one short sentence.\"}],\"stream\":false}" `
  http://127.0.0.1:8004/v1/chat/completions
```

## Notes

- Model downloads require network access and enough disk space.
- `Download Model` uses `curl.exe -L --fail --progress-bar -C -` and resumes
  partial `.part` downloads.
- GPU offload is controlled by the `-ngl` argument in `Server Args`.
- The plugin normalizes old/conflicting default ports to `8004`.
- `Stop Port Owner` uses `taskkill` on the process listening on the configured
  port after confirmation.
