# Generic Site Video Downloader

Downloads a single video from a generic site URL using `yt-dlp`. It supports
direct video/player pages, direct `.m3u8` and `.mpd` manifest URLs, optional
browser cookies, and a site-specific Odin API fallback.

This tool is useful for:

- Downloading a non-YouTube video page supported by `yt-dlp`.
- Downloading direct HLS/DASH manifest URLs.
- Using browser cookies for authenticated video pages.
- Handling Odin pages that require a `jwtToken`/auth token fallback.

## Location

Plugin folder:

```text
app/plugins/generic_site_downloader
```

Default output folder:

```text
%USERPROFILE%\Downloads\GeneralTools Videos
```

## GUI Usage

From the GeneralTools app:

1. Run `.\run.ps1` from the repository root.
2. Open `Generic Site Video Downloader`.
3. Paste a video page, `.m3u8`, or `.mpd` URL.
4. Choose an output directory.
5. Choose a browser cookie source if the page requires login.
6. Optionally enter a browser profile.
7. Optionally enter an Odin auth token for Odin fallback.
8. Choose a download format.
9. Click `Start Download`.

Use `Stop` to request cancellation. The current `yt-dlp` step may need to
finish before the worker stops.

## Formats

- `Best MP4 video`: downloads best available separate video/audio when
  possible and merges to MP4. Requires `ffmpeg` for merging.
- `Best available`: uses `yt-dlp` best video/audio selection without forcing
  the final container.

## Browser Cookies

Cookie sources:

- `Firefox`
- `Chrome`
- `Edge`
- `None`

Use browser cookies when a page is available only after login. If cookie access
fails, close the browser and retry, or choose another browser source.

The optional `Cookie Profile` field is passed to `yt-dlp` as the browser
profile name/path.

## Odin Auth Token

For `odin.study` URLs, some media URLs are loaded through an authenticated API.
If regular `yt-dlp` extraction and page scanning fail, the plugin can use an
Odin `jwtToken`/auth token.

The token field accepts:

- A raw JWT token.
- A JSON value containing `jwtToken`.
- Text that contains a JWT token.

The plugin sends it as a bearer token when trying Odin API and discovered media
URL fallbacks.

## Fallback Behavior

The plugin first tries normal `yt-dlp` extraction. If that reports an
unsupported URL or no media formats, it then:

1. Tries Odin API endpoints when the URL is an Odin page and a token is set.
2. Scans the authenticated page and linked same-site assets for `.m3u8` and
   `.mpd` manifests.
3. Tries each discovered media URL with the original page as `Referer`.

The log panel shows each fallback step and the final path when it can identify
one.

## Dependencies

- `yt-dlp` must be available through the app environment or managed virtualenvs.
- `ffmpeg` should be installed on `PATH`, especially for merged video/audio.
- Browser-cookie extraction depends on the selected browser profile being
  readable.

This plugin reuses the `yt-dlp` discovery helpers from `YT Playlist Downloader`.

## CLI Usage

There is no standalone CLI module for this plugin.

For headless use, call `yt-dlp` directly from a virtualenv that has it
installed.

Download a direct page or manifest URL:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  -f "bv*+ba/b" `
  --merge-output-format mp4 `
  -o "$env:USERPROFILE\Downloads\GeneralTools Videos\%(title)s.%(ext)s" `
  "https://example.com/video-page-or-manifest"
```

Use browser cookies:

```powershell
cd H:\Common\Python\GeneralTools
.\app_data\venvs\gpt4freeTest_5d23e72355\Scripts\python.exe -m yt_dlp `
  --cookies-from-browser firefox `
  -f "bv*+ba/b" `
  --merge-output-format mp4 `
  -o "$env:USERPROFILE\Downloads\GeneralTools Videos\%(title)s.%(ext)s" `
  "https://example.com/video-page"
```

## Notes

- DRM-protected or encrypted media cannot be decrypted by this tool.
- Private, paid, region-restricted, or login-only pages may still fail without
  valid cookies or direct manifest URLs.
- If the plugin cannot find a manifest, open browser developer tools, locate
  the direct `.m3u8` or `.mpd` URL, and paste that URL into the tool.
- The auth token field is password-masked in the GUI but is still process
  input; treat tokens as sensitive.
