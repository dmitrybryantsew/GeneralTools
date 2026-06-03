# gpt4freeTest Server Launcher

Launches the bundled `gpt4freeTest` FastAPI server and keeps the YouTube
transcript test page available from the GeneralTools UI.

This tool is useful for:

- Fetching plain YouTube transcript text through the `/get-transcript` API.
- Opening `Transcript API test Page.html` for browser-based transcript checks.
- Running direct `yt-dlp` subtitle commands from the managed virtualenv.

## Location

Plugin folder:

```text
app/plugins/gpt4free_server_launcher
```

Bundled server project:

```text
bundled_projects/gpt4freeTest
```

Managed virtualenv:

```text
app_data/venvs/gpt4freeTest_5d23e72355
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `gpt4freeTest Server Launcher`.
3. Use `Install Requirements` if the managed virtualenv is missing packages.
4. Use `Start Server`.
5. Use `Open Transcript Page`.

The server is expected to run on:

```text
http://127.0.0.1:8001
```

## Headless Server Usage

Start the transcript server from PowerShell:

```powershell
cd H:\Common\Python\GeneralTools\bundled_projects\gpt4freeTest
..\..\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe server.py
```

Fetch a transcript through the API:

```powershell
$body = @{
  video_url = "https://www.youtube.com/watch?v=VIDEO_ID"
  transcript_language = "English"
  output_language = "English"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8001/get-transcript" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

The response includes `video_data`, `transcript`, and
`transcript_available`.

## Direct Subtitle CLI

The managed virtualenv also has `yt-dlp`, which can list or download YouTube
subtitles without starting the server.

List available subtitles:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp --list-subs "https://www.youtube.com/watch?v=VIDEO_ID"
```

Download manual and automatic English subtitles only:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  --skip-download `
  --write-subs `
  --write-auto-subs `
  --sub-langs "en.*" `
  --sub-format "vtt/srt/best" `
  -o "downloads\%(title)s.%(ext)s" `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

Change `--sub-langs` for other languages, for example `ru.*` or `en,ru`.

## Notes

- The top-level `.venv` may not have `yt-dlp` or `youtube_transcript_api`
  installed. Use the managed virtualenv above unless you reinstall
  requirements.
- `yt-dlp` can download subtitle files such as `.vtt` or `.srt`; the server
  endpoint returns plain transcript text.
- Some videos have no subtitles, disabled subtitles, region restrictions, or
  subtitle languages that do not match the requested language.
