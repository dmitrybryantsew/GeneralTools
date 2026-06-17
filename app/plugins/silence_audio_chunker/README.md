# Silence Audio Chunker

Detects silence in audio/video files, creates ASR-friendly timing ranges, and
optionally splits chunks.

The planner targets a requested duration, but prefers silence boundaries. A
chunk can be shorter or longer than the target when that avoids cutting speech.
Long silence gaps are omitted instead of being included in chunk audio.

## CLI

```powershell
python -m app.plugins.silence_audio_chunker.cli "C:\path\lecture.mp4" --target-duration 30 --json-out chunk_plan.json
```

Use the preserved detector style from the old `videoCutter` project:

```powershell
python -m app.plugins.silence_audio_chunker.cli "C:\path\lecture.mp4" --detector jumpcutter --target-duration 30
```

Split to 16 kHz mono WAV chunks:

```powershell
python -m app.plugins.silence_audio_chunker.cli "C:\path\lecture.mp4" --target-duration 30 --split-dir chunks
```

Useful options:

- `--detector ffmpeg`
- `--detector jumpcutter`
- `--silence-threshold-db -35`
- `--min-silence 0.45`
- `--magnitude-threshold-ratio 0.02`
- `--failure-tolerance-ratio 0.1`
- `--space-on-edges 0.1`
- `--max-kept-silence 4`
- `--edge-keep 0.12`
- `--min-ratio 0.7`
- `--max-ratio 1.7`
- `--sample-rate 16000`

For VibeVoice-ASR style chunks, use:

```powershell
--sample-rate 24000
```

## GUI

Open `Silence Audio Chunker` in the GeneralTools app.

1. Select an audio/video file.
2. Choose detector, target seconds, and silence settings.
3. Click `Create Timing Plan` to write `chunk_plan.json`.
4. Click `Plan and Split` to also write chunk audio files.

Detector modes:

- `ffmpeg silencedetect`: uses ffmpeg's `silencedetect` audio filter.
- `original jumpcutter-style`: preserves the old detector algorithm from
  `C:\pythonProjects\videoCutter`: audio magnitude ratio threshold, failure
  tolerance, and trimmed silence edges.

Outputs are written under:

```text
app_data/silence_chunks/<media-name>/
```

## JSON

The JSON plan contains:

- `silence_ranges`
- `speech_ranges`
- `chunks`

Each range has:

```json
{
  "start": 12.34,
  "end": 42.0
}
```
