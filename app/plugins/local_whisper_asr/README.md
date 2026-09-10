# Local Whisper ASR

Transcribes local audio/video with the Const-me Windows Whisper executable.

Defaults:

- executable: `C:\Users\User\source\repos\Whisper\x64\Release\main.exe`
- model: `E:\folder\ggml-large.bin`
- language: `ru`

## CLI

```powershell
python -m app.plugins.local_whisper_asr.cli "C:\path\video.mp4" --smart-chunks
```

Range-limited transcription:

```powershell
python -m app.plugins.local_whisper_asr.cli "C:\path\video.mp4" --start 00:10:00 --duration 00:05:00 --smart-chunks
```

By default, the combined transcript is saved next to the media file as
`mediafile_name.txt`. Use `--output` to choose another transcript path.

Use another model:

```powershell
python -m app.plugins.local_whisper_asr.cli "C:\path\video.mp4" --model "E:\folder\ggml-large-v3.bin"
```

Continue an interrupted job from prepared chunks:

```powershell
python -m app.plugins.local_whisper_asr.cli --resume-job "H:\Common\Python\GeneralTools\app_data\local_whisper_asr\20260603_183830"
```

For long jobs, chunks are sent to Whisper in batches by default:

```powershell
python -m app.plugins.local_whisper_asr.cli --resume-job "H:\Common\Python\GeneralTools\app_data\local_whisper_asr\20260603_183830" --batch-size 24
```

Silence-aware chunks now use the target duration as the default minimum aim, so
the planner avoids ending chunks before 30 seconds unless the source/range is
shorter or a long silence boundary forces a split. Fixed chunks merge the tail
into the previous chunk instead of leaving a short final fragment.

If Whisper crashes on a batch, the tool retries that batch one chunk at a time.
Single chunk attempts use a watchdog timeout of `chunk audio duration * 6`, with
a 30 second minimum, and retry up to 3 times before writing an empty marker
transcript and continuing. Tune this with `--chunk-timeout-multiplier`,
`--min-chunk-timeout`, and `--chunk-retries`. Use `--no-skip-failed-chunks` to
stop on the first failing batch instead. Use `--batch-size 0` to restore the
original one-process call for all pending chunks.

The desktop tool persists its paths, chunk settings, and watchdog settings in
`app_data/local_whisper_asr.json` when you start a transcription, list GPUs, or
choose paths with Browse.

## Notes

The tool prepares WAV chunks with ffmpeg, then calls `main.exe` once with all
chunk paths. That keeps the Whisper model loaded for the whole batch instead of
reloading it for every chunk.

Resume mode reads `chunks.json`, skips chunks that already have a matching
`chunks\chunk_*.txt`, transcribes the missing chunks, and rebuilds
`transcript.txt`.

Fresh non-resume runs clean stale chunk metadata, debug logs, failed chunk
markers, and old prepared chunks inside the selected job directory before
splitting media again.

The job directory contains:

- `chunk_plan.json`
- `chunks.json`
- `debug.log`
- `transcript.txt`
- `chunks\chunk_*.wav`
- `chunks\chunk_*.txt`
