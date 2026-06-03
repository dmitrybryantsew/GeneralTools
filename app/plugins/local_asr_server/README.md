# Local ASR Server

Builds and runs CrispASR with local Qwen3-ASR GGUF models. It can expose an
OpenAI-compatible transcription endpoint and run direct CLI transcription tests.

Qwen3-TTS controls now live in the separate `Local TTS Server` tool. Both tools
share the same bundled CrispASR project, model folder, and settings file.

This tool is useful for:

- Building the bundled CrispASR project.
- Downloading local ASR GGUF models.
- Running a local `/v1/audio/transcriptions` endpoint.
- Testing microphone transcription from a browser page.
- Processing local audio/video files from the desktop tool with ffmpeg chunking
  for faster-than-playback transcription through the server or CLI.

## Location

Plugin folder:

```text
app/plugins/local_asr_server
```

Bundled CrispASR project:

```text
bundled_projects/CrispASR
```

Settings file:

```text
app_data/local_asr_server.json
```

Mic test page:

```text
app/plugins/local_asr_server/mic_test.html
```

## Default Servers

ASR port:

```text
8002
```

ASR endpoint:

```text
http://127.0.0.1:8002/v1/audio/transcriptions
```

## Default Models

Default ASR model:

```text
bundled_projects/CrispASR/models/qwen3-asr-0.6b-q8_0.gguf
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Local ASR Server`.
3. Click `Check Requirements`.
4. Click `Install/Build CrispASR` if `crispasr.exe` is missing.
5. Choose an ASR model in `Download Model`.
6. Click `Download Model` if the selected ASR GGUF file is missing.
7. Confirm port, server args, GPU/Vulkan settings, and model path.
8. Click `Start Server`.
9. Use `Test via Server`, `Test via CLI`, or `Open ASR Test Page`.
10. For ffmpeg-based processing, choose a media file in `Test Media`, set
    optional `Media Range` fields, then use `Chunk Media via Server` or
    `Chunk Media via CLI`.

`Media Range` fields:

- Start: blank, seconds, `MM:SS`, or `HH:MM:SS`.
- Duration: blank, seconds, `MM:SS`, or `HH:MM:SS`.
- Chunk seconds: integer from 5 to 600.

The ffmpeg chunker writes 16 kHz mono WAV chunks and a combined transcript under:

```text
app_data/asr_chunks/<timestamp>/
```

## ASR Models

The ASR download dropdown supports:

- `Q8_0`: recommended quality, about 961 MB.
- `Q4_K`: smaller and faster, about 676 MB.
- `F16`: largest, about 1.88 GB.

Downloads use:

```text
https://huggingface.co/cstr/qwen3-asr-0.6b-GGUF/resolve/main
```

## Build Requirements

`Check Requirements` checks for:

- `git`
- `cmake`
- `curl.exe`
- `ffmpeg` for chunked audio/video processing.
- C++ compiler availability, usually Visual Studio Build Tools.
- Vulkan SDK variables and tools when using the Vulkan backend.

`Install/Build CrispASR` clones CrispASR if needed, configures CMake, and builds
`crispasr-server` and `crispasr-cli`.

The plugin searches for `crispasr.exe` under common build output folders such
as:

```text
bundled_projects/CrispASR/build/bin/Release/crispasr.exe
bundled_projects/CrispASR/build/bin/crispasr.exe
bundled_projects/CrispASR/build/Release/crispasr.exe
bundled_projects/CrispASR/build/crispasr.exe
```

## Runtime Args

Default ASR args:

```text
--backend qwen3 --gpu-backend vulkan --language ru --cors-origin *
```

The saved settings currently use:

```text
--backend qwen3 --gpu-backend vulkan --language auto --cors-origin *
```

## Test Pages

`Open ASR Test Page` opens `mic_test.html`, which records microphone audio,
creates a WAV blob, and posts it as multipart form field `file` to:

```text
http://127.0.0.1:8002/v1/audio/transcriptions
```

## Headless Equivalents

There is no standalone CLI module for this plugin.

Start ASR server:

```powershell
cd H:\Common\Python\GeneralTools\bundled_projects\CrispASR
.\build\bin\Release\crispasr.exe --server --port 8002 --backend qwen3 --gpu-backend vulkan --language auto --cors-origin * -m ".\models\qwen3-asr-0.6b-q8_0.gguf"
```

Transcribe through the ASR server:

```powershell
curl.exe -sS --fail-with-body -F "file=@C:\path\audio.wav" http://127.0.0.1:8002/v1/audio/transcriptions
```

Transcribe directly with the CLI:

```powershell
cd H:\Common\Python\GeneralTools\bundled_projects\CrispASR
.\build\bin\Release\crispasr.exe --backend qwen3 --gpu-backend vulkan --language auto -m ".\models\qwen3-asr-0.6b-q8_0.gguf" -f "C:\path\audio.wav"
```

## Notes

- Model downloads require network access and enough disk space.
- Downloads use `curl.exe -L --fail --progress-bar -C -` and resume partial
  `.part` files.
- Building with Vulkan requires a working Vulkan SDK and compatible drivers.
- Uncheck `Build Vulkan backend` for a CPU build when Vulkan SDK is missing.
- Uncheck `Use Vulkan GPU backend` if the runtime Vulkan backend fails.
- Port `8002` is chosen to avoid the gpt4free server on `8001`.
