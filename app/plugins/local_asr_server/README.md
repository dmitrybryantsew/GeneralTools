# Local ASR Server

Builds and runs CrispASR with local ASR GGUF models. It can expose an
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
5. Choose an ASR model in `ASR Preset`.
6. Click `Download Model` if the selected ASR GGUF file is missing.
7. Confirm port, server args, GPU/Vulkan settings, and model path.
8. Click `Start Server`.
9. Use `Test via Server`, `Test via CLI`, or `Open ASR Test Page`.
10. For ffmpeg-based processing, choose a media file in `Test Media`, set
    optional `Media Range` fields, then use `Chunk Media via Server` or
    `Chunk Media via CLI`.
11. Enable `Smart Chunks` to use silence-aware chunk timing instead of fixed
    ffmpeg segment boundaries.

`Media Range` fields:

- Start: blank, seconds, `MM:SS`, or `HH:MM:SS`.
- Duration: blank, seconds, `MM:SS`, or `HH:MM:SS`.
- Chunk seconds: integer from 5 to 600.

`Smart Chunks` calls the `Silence Audio Chunker` CLI internally. It detects
silence, targets the requested chunk seconds, prefers nearby silence boundaries,
combines small speech fragments where possible, and omits long silence gaps.
`Silence Detector` selects either ffmpeg's `silencedetect` filter or the
preserved original jumpcutter-style detector from the old video cutter project.

The ffmpeg chunker writes 16 kHz mono WAV chunks and a combined transcript under:

```text
app_data/asr_chunks/<timestamp>/
```

## ASR Presets

The ASR preset dropdown focuses on newer CrispASR backends whose bundled docs
list Russian and English support:

- `Qwen3-ASR 0.6B`: Q8_0, Q4_K, and F16 variants.
- `Qwen3-ASR 1.7B`: Q4_K variant.
- `Voxtral 4B Realtime`: Q4_K variant.
- `Gemma4 E2B`: Q4_K variant.
- `FunASR MLT Nano`: Q4_K variant.
- `VibeVoice-ASR`: Q4_K variant, heavy, includes diarization/timestamps.

Changing the preset updates:

- the model download repository and filename;
- the selected model path;
- `--backend ...` in server/CLI args;
- `--language ...` where the backend benefits from an explicit language;
- ffmpeg chunk sample rate. Most presets use 16 kHz mono; VibeVoice-ASR uses
  24 kHz mono.

Manual GGUF selection still works. For known filename patterns such as
`qwen3-asr-*`, `voxtral-mini-4b-*`, `gemma4-e2b-*`, `funasr-mlt-*`,
`vibevoice-asr-*`, and `sensevoice-small-*`, the tool updates the backend args
automatically.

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

Choosing an ASR preset rewrites the backend/language part of this field while
keeping other options such as `--gpu-backend vulkan` and `--cors-origin *`.

The saved settings may use:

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
- Some presets are large. VibeVoice-ASR and Gemma4 E2B are much heavier than
  Qwen3-ASR 0.6B or FunASR MLT Nano.
- Building with Vulkan requires a working Vulkan SDK and compatible drivers.
- Uncheck `Build Vulkan backend` for a CPU build when Vulkan SDK is missing.
- Uncheck `Use Vulkan GPU backend` if the runtime Vulkan backend fails.
- Port `8002` is chosen to avoid the gpt4free server on `8001`.
