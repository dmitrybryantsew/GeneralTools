# OpenRouter Audio Transcriber

Transcribes local audio and common video files through OpenRouter using:

`qwen/qwen3-asr-flash-2026-02-10`

## Usage

1. Add your OpenRouter API key in the main app Settings dialog.
2. Open `OpenRouter Audio Transcriber`.
3. Select an audio file such as MP3, WAV, M4A, FLAC, OGG, OPUS, AAC, or AIFF.
4. Select a video file such as MP4, MKV, MOV, AVI, WEBM, WMV, FLV, MPEG, MPG, or M4V if you want the tool to extract audio first.
5. Optionally set language, output TXT path, and an audio range.
6. Click `Transcribe`.

## Audio Range

- `Start Time` accepts seconds, `MM:SS`, or `HH:MM:SS`.
- `Duration` accepts seconds, `MM:SS`, or `HH:MM:SS`.
- Example: start at `01:15:00` and set duration to `05:00` to transcribe five minutes from that point.
- Ranged clips are converted to a compact 16 kHz mono MP3 before upload.

Video inputs require `ffmpeg` on PATH because the tool extracts MP3 audio before uploading to OpenRouter.
Audio inputs only require `ffmpeg` when `Start Time` or `Duration` is set.
