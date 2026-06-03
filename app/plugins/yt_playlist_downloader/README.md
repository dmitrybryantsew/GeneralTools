# YT Playlist Downloader

Downloads a YouTube playlist or a single YouTube video from the GeneralTools
UI. It uses `yt-dlp` under the hood and supports audio extraction or best
video/audio download.

This tool is useful for:

- Downloading a full YouTube playlist as audio files.
- Downloading one YouTube video as audio or best available video.
- Retrying unstable downloads and saving a list of failed videos.

## Location

Plugin folder:

```text
app/plugins/yt_playlist_downloader
```

Default output folder:

```text
downloads/yt_audio
```

## Dependencies

- `yt-dlp` must be available in the app environment or one of the managed
  virtualenvs under `app_data/venvs`.
- `ffmpeg` must be installed on `PATH` for MP3, M4A, OPUS extraction, and may
  also be needed for video/audio merging.
- Node.js is optional, but the plugin will use it when found because it can
  make YouTube extraction more reliable.

The plugin searches for `yt-dlp` in:

- The current Python environment.
- Managed virtualenvs under `app_data/venvs`.
- The legacy `H:\Common\pythonProject\gpt4freeTest\venv\Lib\site-packages`
  path, if it exists.

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `YT Playlist Downloader`.
3. Paste a YouTube playlist URL or single video URL.
4. Choose an output directory.
5. Choose a download format.
6. Adjust retry and delay settings if needed.
7. Click `Start Download`.

Use `Stop` to request cancellation. The current `yt-dlp` step may need to
finish before the worker stops.

## Formats

- `MP3 Audio`: extracts best audio to MP3 at 192 kbps. Requires `ffmpeg`.
- `M4A Audio`: extracts best M4A-compatible audio. Requires `ffmpeg`.
- `OPUS Audio`: extracts best WebM/OPUS-compatible audio. Requires `ffmpeg`.
- `Best Video + Audio`: downloads best available video/audio. `ffmpeg` may be
  needed for merging separate streams.

## Retry Behavior

The plugin:

- Extracts playlist entries first, then downloads each video individually.
- Skips existing audio files when the target file already exists.
- Retries each download according to the `Max Retries` setting.
- Uses a short delay between videos from `Delay Between Downloads`.
- Runs an extended recovery pass for failed videos before moving on.

If any videos still fail, it writes:

```text
failed_downloads.txt
```

inside the chosen output directory.

## Direct CLI Examples

There is no separate CLI module for this plugin. For headless use, call
`yt-dlp` directly from a virtualenv that has it installed.

Using the verified managed `gpt4freeTest` virtualenv:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp --version
```

Download one video or playlist as MP3:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  -f "bestaudio/best" `
  --extract-audio `
  --audio-format mp3 `
  --audio-quality 192K `
  -o "downloads\yt_audio\%(title)s.%(ext)s" `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

Download one video or playlist as best video/audio:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  -f "bv*+ba/b" `
  -o "downloads\yt_audio\%(title)s.%(ext)s" `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

List playlist entries without downloading:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  --flat-playlist `
  --print "%(id)s %(title)s" `
  "https://www.youtube.com/playlist?list=PLAYLIST_ID"
```

## Notes

- YouTube can return HTTP 403 or token-gated media URLs. The plugin configures
  safer YouTube clients, but some videos may still need fresh browser cookies.
- Private, members-only, removed, region-restricted, or age-restricted videos
  may fail without additional `yt-dlp` options.
- The GUI does not currently expose a cookies field.
