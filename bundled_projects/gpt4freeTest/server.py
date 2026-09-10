import os
from datetime import datetime
from typing import Dict, List, Optional

import yt_dlp
from fastapi import FastAPI, HTTPException
from g4f.client.service import get_last_provider
from pydantic import BaseModel
from g4f.client import Client
from fastapi.middleware.cors import CORSMiddleware
from youtube_transcript_api import YouTubeTranscriptApi
from langdetect import detect, DetectorFactory
from yt_dlp import YoutubeDL
import httpx
import time
import re
from newspaper import Article
import requests
from bs4 import BeautifulSoup

# TODO Move to environmental variable or settings
# Removed FIXME_KEYS and OPENROUTER_API_KEY for security and flexibility

APPLICATION_URL = "http://localhost:8001"
# Removed OPENROUTER_API_KEY and OPENROUTER_REFERER global variables
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"


from MyUtils import debug
import YoutubeParser

# Set a seed for consistent language detection
DetectorFactory.seed = 0

# Constants
DOWNLOADS_FOLDER = os.path.join(os.path.expanduser("~"), "Downloads")
LANGUAGE_CODES = {
    "english": "en",
    "russian": "ru"
}

# --- YouTube anti-bot workaround ---
# yt-dlp needs (1) a JS runtime to solve YouTube's JS challenges and
# (2) browser cookies to pass the "Sign in to confirm you're not a bot" check.
# Both are injected into every YoutubeDL() call via _ydl_base_opts().

_YDL_COOKIE_BROWSER = os.environ.get("YDL_COOKIE_BROWSER", "firefox")
_YDL_JS_RUNTIMES = os.environ.get("YDL_JS_RUNTIMES", "node")


def _ensure_node_on_path() -> None:
    """Resolve the nvm-managed node and add it to PATH if missing.

    yt-dlp's js_runtimes feature looks up the runtime by name on PATH.
    When the launcher app starts before `nvm use` creates the symlink,
    the server process inherits a PATH without node.  This probes the
    common nvm symlink locations and, if found, prepends them to PATH so
    yt-dlp can solve YouTube's nsig/throttling challenges.
    """
    import shutil

    if shutil.which("node"):
        return

    candidates = [
        os.environ.get("NVM_SYMLINK"),
        r"C:\nvm4w\nodejs",
        os.path.join(os.environ.get("NVM_HOME", r"C:\Users\User\AppData\Local\nvm"), "v24.18.1"),
        os.path.join(os.environ.get("NVM_HOME", r"C:\Users\User\AppData\Local\nvm"), "v22.13.0"),
    ]
    for c in candidates:
        if not c:
            continue
        node_exe = os.path.join(c, "node.exe")
        if os.path.isfile(node_exe):
            os.environ["PATH"] = c + os.pathsep + os.environ.get("PATH", "")
            debug(f"Added node to PATH from {c}", "NOTIFICATION")
            return
    debug("node not found on PATH or via nvm; YouTube nsig challenges will fail", "WARNING")


_ensure_node_on_path()


def _ydl_base_opts(**overrides) -> dict:
    """Return a base dict of yt-dlp options with cookies + JS runtime.

    Every YoutubeDL() call in the server should merge these into its own
    options dict so that YouTube anti-bot checks are handled consistently.
    """
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
    }
    # Cookies from browser — lets yt-dlp reuse an existing login session.
    # Set YDL_COOKIE_BROWSER= (empty) to disable.
    if _YDL_COOKIE_BROWSER:
        try:
            # Quick probe: try extracting cookies; if it fails we skip silently
            # so the server still starts even without the browser installed.
            opts["cookiesfrombrowser"] = (_YDL_COOKIE_BROWSER,)
        except Exception:
            debug(f"Could not configure cookie browser {_YDL_COOKIE_BROWSER}", "WARNING")
    # JS runtime — needed to solve YouTube's nsig/throttling challenges.
    if _YDL_JS_RUNTIMES:
        opts["js_runtimes"] = {r: {} for r in _YDL_JS_RUNTIMES.split(",")}
    opts.update(overrides)
    return opts

# FastAPI setup
app = FastAPI()

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    #llow_origins=["app://obsidian.md", "http://127.0.0.1", "http://localhost"],
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request Models
class BaseRequest(BaseModel):
    model: str


class ArticleRequest(BaseModel):
    url: str


class PlaylistRequest(BaseModel):
    playlist_url: str


class TextRequest(BaseModel):
    message: str
    files: List[dict] = []  # List of {path: str, name: str}
    model: str
    text_type: str
    language: str
    openrouter_api_key: Optional[str] = None # Added for OpenRouter API key
    backend: Optional[str] = None
    numberOfOutputTokens: Optional[int] = 2000  # FIX: Add this field with a default value


class ImageRequest(BaseRequest):
    prompt: str


class VisionRequest(BaseModel):
    image_url: str  # URL or base64 encoded image
    prompt: str
    model: str = "qwen/qwen2.5-vl-32b-instruct:free"
    openrouter_api_key: Optional[str] = None # Added for OpenRouter API key
    backend: Optional[str] = None


# Update TranscriptRequest model
class TranscriptRequest(BaseModel):
    video_url: str
    transcript_language: str
    output_language: str


class SummaryRequest(BaseRequest):
    video_url: str
    prompt: str
    videoLanguage: str
    GPTOutputLanguage: str
    numberOfOutputTokens: int
    openrouter_api_key: Optional[str] = None # Added for OpenRouter API key
    backend: Optional[str] = None

class SummaryChunkRequest(SummaryRequest):
    transcriptPart: str


# YouTube Data Handler
class YouTubeDataHandler:
    def __init__(self):
        self.ydl_opts = _ydl_base_opts(extract_flat=True)
        self.parser = YoutubeParser.YoutubeParser()

    def extract_video_data(self, video_id: str) -> Dict:
        debug(f"Starting video data extraction for ID: {video_id}", "NOTIFICATION")
        start_time = time.time()

        try:
            with YoutubeDL(self.ydl_opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)

            video_data = {
                'title': info.get('title'),
                'channel': info.get('uploader'),
                'channel_id': info.get('channel_id'),
                'description': info.get('description'),
                'duration': info.get('duration'),
                'view_count': info.get('view_count'),
                'like_count': info.get('like_count'),
                'upload_date': info.get('upload_date'),
                'thumbnail': info.get('thumbnail'),
                'tags': info.get('tags', []),
            }

            debug(f"Video data extracted in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
            return video_data

        except Exception as e:
            debug(f"Error extracting video data: {str(e)}", "ERROR")
            return {
                'title': None,
                'channel': None,
                'channel_id': None,
                'description': None,
                'duration': None,
                'view_count': None,
                'like_count': None,
                'upload_date': None,
                'thumbnail': None,
                'tags': [],
                'video_id': video_id,
            }

    def save_transcript(self, video_id: str, transcript: str) -> str:
        """
        Save a transcript to a file.

        Args:
            video_id: YouTube video ID
            transcript: Transcript text

        Returns:
            Path where the transcript was saved
        """
        file_name = f"transcript_{video_id}.txt"
        file_path = os.path.join(DOWNLOADS_FOLDER, file_name)

        try:
            # Make sure the DOWNLOADS_FOLDER exists
            os.makedirs(DOWNLOADS_FOLDER, exist_ok=True)

            with open(file_path, 'w', encoding='utf-8') as file:
                file.write(str(transcript))
                debug(f"Transcript saved to {file_path}", "NOTIFICATION")

            return file_path

        except Exception as e:
            debug(f"Error saving transcript: {str(e)}", "WARNING")
            # Don't raise an exception here, as this is not critical functionality
            # Just return None to indicate saving failed
            return None

    def fetch_transcript(self, video_id: str, language: str, include_timestamps: bool = False) -> str:
        """
        Fetch transcript for a YouTube video with a robust two-step process to avoid rate-limiting.

        Args:
            video_id: YouTube video ID
            language: Desired language code (e.g., 'en', 'ru')
            include_timestamps: This is not supported in this implementation and will be ignored.

        Returns:
            Transcript as a string.

        Raises:
            HTTPException: If the transcript cannot be fetched.
        """
        debug(f"Fetching transcript for video {video_id} in language '{language}'", "NOTIFICATION")
        start_time = time.time()
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        preferred_languages = [language]
        if language != "en":
            preferred_languages.append("en")

        # Step 0: try youtube_transcript_api first. It is lighter than yt-dlp and avoids format issues.
        try:
            debug("Step 0: Trying youtube_transcript_api...", "NOTIFICATION")
            transcript_api = YouTubeTranscriptApi()
            fetched = transcript_api.fetch(video_id, languages=preferred_languages)
            snippets = []
            for item in fetched:
                text = getattr(item, "text", None)
                if text is None and isinstance(item, dict):
                    text = item.get("text")
                if text:
                    snippets.append(str(text).strip())

            full_transcript = " ".join(snippets).strip()
            if full_transcript:
                debug(
                    f"Transcript fetched via youtube_transcript_api in {time.time() - start_time:.2f} seconds",
                    "NOTIFICATION",
                )
                return full_transcript
        except Exception as e:
            debug(f"youtube_transcript_api fallback failed: {str(e)}", "WARNING")

        # === STEP 1: Get a list of all available subtitles ===
        try:
            debug("Step 1: Listing available subtitles...", "NOTIFICATION")
            list_opts = _ydl_base_opts(
                listsubtitles=True,
                skip_download=True,
            )
            with yt_dlp.YoutubeDL(list_opts) as ydl:
                info = ydl.extract_info(video_url, download=False)

            # Combine manually uploaded and automatic captions into one list of language codes
            available_subs = set()
            if info.get('subtitles'):
                available_subs.update(info['subtitles'].keys())
            if info.get('automatic_captions'):
                available_subs.update(info['automatic_captions'].keys())

            if not available_subs:
                raise ValueError("No subtitles or automatic captions found for this video.")
            debug(f"Available subtitles: {list(available_subs)}", "NOTIFICATION")

        except Exception as e:
            error_msg = f"Failed to list subtitles for video {video_id}. Reason: {str(e)}"
            debug(error_msg, "ERROR")
            raise HTTPException(status_code=404, detail=error_msg)

        # === STEP 2: Decide which language to download ===
        target_lang = None
        if language in available_subs:
            target_lang = language
            debug(f"Step 2: Found requested language '{language}' in available subtitles.", "NOTIFICATION")
        elif 'en' in available_subs:
            target_lang = 'en'
            debug(f"Step 2: Requested language not found. Falling back to English 'en'.", "WARNING")
        else:
            # As a last resort, grab the first available language
            target_lang = list(available_subs)[0]
            debug(
                f"Step 2: Neither requested language nor English found. Falling back to first available: '{target_lang}'.",
                "WARNING")

        if not target_lang:
            raise HTTPException(status_code=404, detail=f"No suitable subtitles found for video {video_id}.")

        # === STEP 3: Download only the chosen subtitle ===
        downloaded_sub_path = None
        temp_sub_path = os.path.join(DOWNLOADS_FOLDER, f"temp_sub_{video_id}_{time.time()}")
        try:
            debug(f"Step 3: Downloading subtitle for language '{target_lang}'...", "NOTIFICATION")
            download_opts = _ydl_base_opts(
                writesubtitles=True,
                writeautomaticsub=True,
                subtitleslangs=[target_lang],  # IMPORTANT: Request only ONE language
                skip_download=True,
                outtmpl=temp_sub_path,
                encoding='utf-8',
            )

            with yt_dlp.YoutubeDL(download_opts) as ydl:
                info_dict = ydl.extract_info(video_url, download=True)
                requested_subs = info_dict.get('requested_subtitles')
                if requested_subs and requested_subs.get(target_lang):
                    downloaded_sub_path = requested_subs[target_lang].get('filepath')

            if not downloaded_sub_path or not os.path.exists(downloaded_sub_path):
                raise FileNotFoundError("yt-dlp did not download a subtitle file.")

            debug(f"Subtitle file downloaded to: {downloaded_sub_path}", "NOTIFICATION")

            # Read and parse the file
            with open(downloaded_sub_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                transcript_lines = []
                for line in lines:
                    if "-->" in line or line.strip().isdigit() or "WEBVTT" in line or "<c>" in line:
                        continue
                    clean_line = re.sub(r'<[^>]+>', '', line).strip()
                    if clean_line:
                        transcript_lines.append(clean_line)

            full_transcript = " ".join(transcript_lines)
            if not full_transcript:
                raise ValueError("Extracted transcript is empty.")

            debug(f"Transcript extraction completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
            return full_transcript

        except Exception as e:
            error_msg = f"Failed to download or parse transcript for video {video_id}. Reason: {str(e)}"
            debug(error_msg, "ERROR")
            raise HTTPException(status_code=404, detail=error_msg)
        finally:
            # Cleanup
            if downloaded_sub_path and os.path.exists(downloaded_sub_path):
                try:
                    os.remove(downloaded_sub_path)
                    debug(f"Cleaned up subtitle file: {downloaded_sub_path}", "NOTIFICATION")
                except OSError as e:
                    debug(f"Error removing subtitle file: {e}", "WARNING")
# AI Client Handler
class AIClientHandler:
    def __init__(self):
        self.client = Client()
        # Add async HTTP client for OpenRouter
        self.http_client = httpx.AsyncClient(timeout=60.0)

    async def generate_text(self, message: str, model: str, max_token_count: int = 2000, openrouter_api_key: Optional[str] = None, backend: Optional[str] = "openrouter") -> str:
        debug(f"Attempting text generation with model: {model} {backend} {openrouter_api_key}",  "NOTIFICATION")
        backend = "openrouter"
        # TODO tags use this - must fix and reroute openrouter tag generation to openrouter
        #if backend == "None": raise HTTPException(status_code=400, detail="No backend specified")
        if backend == "openrouter":
            if not openrouter_api_key:
                raise HTTPException(status_code=400, detail="OpenRouter API key is required for OpenRouter models.")
            print('here')
            return await self._generate_text_openrouter(message, model, max_token_count, openrouter_api_key)
        else:
            # Get the completions instance
            completions = self.client.chat.completions

            response = completions.create(
                model=model,
                messages=[{"role": "user", "content": message}]
            )

            # Get the actual provider used
            last_provider = get_last_provider(as_dict=True)
            if last_provider:
                debug("Provider details:", "NOTIFICATION")
                debug(f"- Name: {last_provider.get('name')}", "NOTIFICATION")
                debug(f"- URL: {last_provider.get('url')}", "NOTIFICATION")
                debug(f"- Model: {last_provider.get('model')}", "NOTIFICATION")
                debug(f"- Label: {last_provider.get('label')}", "NOTIFICATION")

            # Log response details
            debug(f"Response details:", "NOTIFICATION")
            debug(f"- ID: {response.id}", "NOTIFICATION")
            debug(f"- Created: {response.created}", "NOTIFICATION")
            debug(f"- Model: {response.model}", "NOTIFICATION")
            debug(f"- Provider: {response.provider}", "NOTIFICATION")

            return response.choices[0].message.content

    async def _generate_text_openrouter(self, message: str, model: str, max_token_count: int, openrouter_api_key: str) -> str:
        """Generate text using OpenRouter API"""
        start_time = time.time()
        debug(f"Using OpenRouter for model: {model} with max tokens of {max_token_count}: ", "NOTIFICATION")

        # Remove 'openrouter/' prefix if present
        if model.startswith("openrouter/"):
            model = model[len("openrouter/"):]

        # Prepare the request payload
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": message}],
            "temperature": 0.7,  # Adjust as needed
            "max_tokens": max_token_count  # Adjust as needed
        }

        # Prepare the headers with API key
        headers = {
            "Authorization": f"Bearer {openrouter_api_key}", # Use key from request
            "HTTP-Referer": APPLICATION_URL,  # Required by OpenRouter
            "Content-Type": "application/json"
        }

        try:
            # Make the API call
            response = await self.http_client.post(
                OPENROUTER_API_URL,
                json=payload,
                headers=headers
            )
            response.raise_for_status()

            # Process the response
            result = response.json()

            # Log details similar to your existing code
            debug(f"OpenRouter response details:", "NOTIFICATION")
            debug(f"- ID: {result.get('id')}", "NOTIFICATION")
            debug(f"- Model: {result.get('model')}", "NOTIFICATION")

            provider = result.get('provider', '')
            if isinstance(provider, dict) and 'name' in provider:
                debug(f"- Provider: {provider['name']}", "NOTIFICATION")
            else:
                debug(f"- Provider: {provider}", "NOTIFICATION")

            # Extract the generated text
            content = result["choices"][0]["message"]["content"]

            debug(f"Text generation completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
            return content

        except Exception as e:
            debug(f"Error in OpenRouter text generation: {str(e)}", "ERROR")
            raise HTTPException(status_code=500, detail=f"OpenRouter text generation error: {str(e)}")

    async def analyze_image_openrouter(self, image_url: str, prompt: str,
                                       model: str = "qwen/qwen2.5-vl-32b-instruct:free", openrouter_api_key: Optional[str] = None, backend: Optional[str] = None) -> str:
        """Analyze image using OpenRouter Vision API"""
        start_time = time.time()
        debug(f"Using OpenRouter Vision for model: {model}", "NOTIFICATION")

        if not openrouter_api_key:
            raise HTTPException(status_code=400, detail="OpenRouter API key is required for OpenRouter models.")

        # Prepare the request payload for vision
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_url
                            }
                        }
                    ]
                }
            ],
            "temperature": 0.7,
            "max_tokens": 2000
        }

        # Prepare the headers with API key
        headers = {
            "Authorization": f"Bearer {openrouter_api_key}", # Use key from request
            "HTTP-Referer": APPLICATION_URL,
            "Content-Type": "application/json"
        }

        try:
            # Make the API call
            response = await self.http_client.post(
                OPENROUTER_API_URL,
                json=payload,
                headers=headers
            )
            response.raise_for_status()

            # Process the response
            result = response.json()

            # Log details
            debug(f"OpenRouter Vision response details:", "NOTIFICATION")
            debug(f"- ID: {result.get('id')}", "NOTIFICATION")
            debug(f"- Model: {result.get('model')}", "NOTIFICATION")

            provider = result.get('provider', '')
            if isinstance(provider, dict) and 'name' in provider:
                debug(f"- Provider: {provider['name']}", "NOTIFICATION")
            else:
                debug(f"- Provider: {provider}", "NOTIFICATION")

            # Extract the generated text
            content = result["choices"][0]["message"]["content"]

            debug(f"Image analysis completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
            return content

        except Exception as e:
            debug(f"Error in OpenRouter vision analysis: {str(e)}", "ERROR")
            raise HTTPException(status_code=500, detail=f"OpenRouter vision analysis error: {str(e)}")

    async def generate_image(self, prompt: str, model: str) -> str:
        debug(f"Attempting image generation with model: {model}", "NOTIFICATION")

        response = self.client.images.generate(
            model=model,
            prompt=prompt,
            response_format="url"
        )

        # Get the actual provider used
        last_provider = get_last_provider(as_dict=True)
        if last_provider:
            debug("Provider details:", "NOTIFICATION")
            debug(f"- Name: {last_provider.get('name')}", "NOTIFICATION")
            debug(f"- URL: {last_provider.get('url')}", "NOTIFICATION")
            debug(f"- Model: {last_provider.get('model')}", "NOTIFICATION")
            debug(f"- Label: {last_provider.get('label')}", "NOTIFICATION")

        return response.data[0].url


# API Endpoints
youtube_handler = YouTubeDataHandler()
ai_handler = AIClientHandler()

# Helper function to get full language name
def get_language_name(lang_code: str) -> str:
    language_names = {
        "en": "English",
        "ru": "Russian",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "ja": "Japanese",
        "zh": "Chinese",
        "ko": "Korean",
        "it": "Italian",
        "pt": "Portuguese",
        # Add more as needed
    }
    return language_names.get(lang_code, lang_code)

@app.post("/get-transcript")
async def get_transcript(request: TranscriptRequest):
    debug(f"Received transcript request for video {request.video_url}", "NOTIFICATION")
    debug(f"Languages: transcript={request.transcript_language}, output={request.output_language}", "NOTIFICATION")
    start_time = time.time()

    try:
        video_info = youtube_handler.parser.extract_info(request.video_url)
        if not video_info:
            raise HTTPException(status_code=400, detail="Could not extract video ID from the provided URL.")
        video_id = video_info.get('video_id')
        if not video_id:
            raise HTTPException(status_code=400, detail="Video ID is missing from the provided URL.")
        video_data = youtube_handler.extract_video_data(video_id)

        # First check if transcript is available
        try:
            lang_code = LANGUAGE_CODES.get(request.transcript_language.lower(), request.transcript_language)
            transcript = youtube_handler.fetch_transcript(video_id, request.transcript_language)
            # youtube_handler.save_transcript(video_id, transcript) TODO it saves into pc DL folder - main plugin can handle that need to rework it
            transcript_available = True
        except Exception as transcript_error:
            debug(f"Transcript not available: {str(transcript_error)}", "WARNING")
            transcript = "Transcript not available for this video. Subtitles may be disabled."
            transcript_available = False

        # Return response with transcript status
        debug(f"Total request processed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
        return {
            "video_data": video_data,
            "transcript": transcript,
            "transcript_available": transcript_available
        }

    except Exception as e:
        debug(f"Error processing request: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-text")
async def generate_text(request: TextRequest):
    # TODO here too it seems i need openrouter key update or logic
    debug(f"Received text generation request", "NOTIFICATION")
    start_time = time.time()
    request_time = datetime.now().isoformat()

    try:
        # Process each file's content directly
        files_content = []
        for file_info in request.files:
            if file_info.get("content"):
                files_content.append(f"// {file_info['name']} contents:\n{file_info['content']}\n")
                debug(f"Added file content for: {file_info['name']}", "NOTIFICATION")
            else:
                debug(f"No content provided for file: {file_info['name']}", "WARNING")

        # Combine files content with the message
        if files_content:
            context_content = "\n".join(files_content)
            full_message = f"{request.message}\n\nContext Files:\n{context_content}"
            debug(f"Added {len(files_content)} files to context", "NOTIFICATION")
        else:
            full_message = request.message
            debug("No context files were added", "NOTIFICATION")

        language_prompt = f" always answer in {request.language}"
        full_message += language_prompt

        # FIX: Pass the token count from the request to the AI handler
        output = await ai_handler.generate_text(
            full_message,
            request.model,
            max_token_count=request.numberOfOutputTokens,  # Pass the value here
            openrouter_api_key=request.openrouter_api_key,
            backend=request.backend
        )

        request.backend = "openrouter"  # FIXME
        # Check if we used OpenRouter or G4F
        if request.backend == "openrouter":
            # For OpenRouter, we can't get the provider details the same way
            # Create metadata directly
            provider_metadata = {
                "provider_name": "OpenRouter",
                "provider_url": "https://openrouter.ai",
                "actual_model": request.model,
                "request_time": request_time,
                "completion_time": datetime.now().isoformat(),
                "elapsed_time": f"{time.time() - start_time:.2f}"
            }
        else:
            # Use existing G4F last_provider
            last_provider = get_last_provider(as_dict=True)
            provider_metadata = {
                "provider_name": last_provider.get('name'),
                "provider_url": last_provider.get('url'),
                "actual_model": last_provider.get('model'),
                "request_time": request_time,
                "completion_time": datetime.now().isoformat(),
                "elapsed_time": f"{time.time() - start_time:.2f}"
            }

        elapsed_time = time.time() - start_time
        debug(f"Text generation completed in {elapsed_time:.2f} seconds", "NOTIFICATION")

        return {
            "output": output,
            "metadata": provider_metadata
        }

    except Exception as e:
        debug(f"Error in text generation: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Text generation error: {str(e)}")

@app.post("/generate-image")
async def generate_image(request: ImageRequest):
    debug("Received image generation request", "NOTIFICATION")
    start_time = time.time()

    try:
        image_url = await ai_handler.generate_image(request.prompt, request.model)
        debug(f"Image generation completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
        return {"image_url": image_url}

    except Exception as e:
        debug(f"Error in image generation: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Image generation error: {str(e)}")


@app.post("/generate-summary")
async def generate_summary(request: SummaryRequest):
    debug("Received summary generation request", "NOTIFICATION")
    start_time = time.time()

    try:
        video_info = youtube_handler.parser.extract_info(request.video_url)
        if not video_info:
            raise HTTPException(status_code=400, detail="Could not extract video ID from the provided URL.")
        video_id = video_info.get('video_id')
        if not video_id:
            raise HTTPException(status_code=400, detail="Video ID is missing from the provided URL.")
        transcript = youtube_handler.fetch_transcript(video_id, request.videoLanguage)
        language = " Please, use " + request.GPTOutputLanguage + " language for answer"
        print("using model for summary: " + request.model)
        summary_text = await ai_handler.generate_text(
            f"{request.prompt + language}\n\nTranscript:\n{transcript}",
            request.model,
            request.numberOfOutputTokens,
            openrouter_api_key=request.openrouter_api_key,
            backend=request.backend
        )
        #print(transcript)
        # Extract tags from the summary
        tags = []
        if 'tags:' in summary_text.lower():
            tags_match = re.search(r'tags:(.*?);', summary_text.lower())
            if tags_match:
                tags = [tag.strip() for tag in tags_match.group(1).split(',')]
                summary_text = summary_text[summary_text.find(';') + 1:].strip()

        debug(f"Summary generation completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
        return {"summary": summary_text, "tags": tags}

    except Exception as e:
        debug(f"Error in summary generation: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Summary generation error: {str(e)}")


@app.post("/generate_chunk_summary")
async def generate_chunk_summary(request: SummaryChunkRequest):
    debug("Received summary generation request", "NOTIFICATION")
    start_time = time.time()

    try:

        transcript = request.transcriptPart
        language = " Please, use " + request.GPTOutputLanguage + " language for answer"
        print("using model for summary: " + request.model)
        summary_text = await ai_handler.generate_text(
            f"{request.prompt + language}\n\nTranscript:\n{transcript}",
            request.model,
            request.numberOfOutputTokens,
            openrouter_api_key=request.openrouter_api_key,
            backend=request.backend
        )
        print(transcript)
        # Extract tags from the summary
        tags = []
        if 'tags:' in summary_text.lower():
            tags_match = re.search(r'tags:(.*?);', summary_text.lower())
            if tags_match:
                tags = [tag.strip() for tag in tags_match.group(1).split(',')]
                summary_text = summary_text[summary_text.find(';') + 1:].strip()

        debug(f"Summary generation completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
        return {"summary": summary_text, "tags": tags}

    except Exception as e:
        debug(f"Error in summary generation: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Summary generation error: {str(e)}")

@app.post("/fetch-article")
async def fetch_article(request: ArticleRequest):
    debug(f"Received article fetch request for URL: {request.url}", "NOTIFICATION")
    start_time = time.time()

    try:
        # Use newspaper3k for article extraction
        article = Article(request.url)
        article.download()
        article.parse()

        # Try to improve extraction if content is too short
        if len(article.text) < 500:
            debug("Article content too short, trying alternative extraction", "NOTIFICATION")
            response = requests.get(request.url, headers={'User-Agent': 'Mozilla/5.0'})
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find main content (customize this for different sites if needed)
            main_content = soup.find('article') or soup.find('main') or soup.find('div', class_='content')
            if main_content:
                article.text = main_content.get_text(separator='\n\n')
            else:
                # Strip scripts, styles, etc
                for script in soup(["script", "style", "nav", "footer", "header"]):
                    script.extract()
                article.text = soup.get_text(separator='\n\n')

        article_data = {
            'title': article.title,
            'author': article.authors[0] if article.authors else None,
            'date_published': article.publish_date.isoformat() if article.publish_date else None,
            'content': article.text,
            'url': request.url,
            'site_name': article.meta_data.get('og:site_name'),
            'image_url': article.top_image
        }

        debug(f"Article extraction completed in {time.time() - start_time:.2f} seconds", "NOTIFICATION")
        return article_data

    except Exception as e:
        debug(f"Error extracting article: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Article extraction error: {str(e)}")

# Add this new endpoint after your existing endpoints
@app.post("/analyze-image")
async def analyze_image(request: VisionRequest):
    debug("Received image analysis request", "NOTIFICATION")
    start_time = time.time()
    request_time = datetime.now().isoformat()

    try:
        # Analyze the image using OpenRouter Vision
        analysis = await ai_handler.analyze_image_openrouter(
            request.image_url,
            request.prompt,
            request.model,
            openrouter_api_key=request.openrouter_api_key,
            backend=request.backend
        )

        # Create metadata for the response
        provider_metadata = {
            "provider_name": "OpenRouter",
            "provider_url": "https://openrouter.ai",
            "actual_model": request.model,
            "request_time": request_time,
            "completion_time": datetime.now().isoformat(),
            "elapsed_time": f"{time.time() - start_time:.2f}"
        }

        elapsed_time = time.time() - start_time
        debug(f"Image analysis completed in {elapsed_time:.2f} seconds", "NOTIFICATION")

        return {
            "analysis": analysis,
            "metadata": provider_metadata
        }

    except Exception as e:
        debug(f"Error in image analysis: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Image analysis error: {str(e)}")

# Optional: Add a file upload endpoint for local images
@app.post("/analyze-image-upload")
async def analyze_image_upload(request: dict):
    """
    Analyze an uploaded image (base64 encoded)
    Expected format: {
        "image_data": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQ...",
        "prompt": "Describe this image",
        "model": "qwen/qwen2.5-vl-32b-instruct:free"
    }
    """
    debug("Received image upload analysis request", "NOTIFICATION")
    start_time = time.time()
    request_time = datetime.now().isoformat()

    try:
        image_data = request.get("image_data")
        prompt = request.get("prompt", "Describe this image in detail")
        model = request.get("model", "qwen/qwen2.5-vl-32b-instruct:free")
        openrouter_api_key = request.get("openrouter_api_key") # Get API key from request
        backend = request.get("backend")

        if not image_data:
            raise HTTPException(status_code=400, detail="image_data is required")

        # Analyze the image using OpenRouter Vision
        analysis = await ai_handler.analyze_image_openrouter(image_data, prompt, model, openrouter_api_key, backend)

        # Create metadata for the response
        provider_metadata = {
            "provider_name": "OpenRouter",
            "provider_url": "https://openrouter.ai",
            "actual_model": model,
            "request_time": request_time,
            "completion_time": datetime.now().isoformat(),
            "elapsed_time": f"{time.time() - start_time:.2f}"
        }

        elapsed_time = time.time() - start_time
        debug(f"Image upload analysis completed in {elapsed_time:.2f} seconds", "NOTIFICATION")

        return {
            "analysis": analysis,
            "metadata": provider_metadata
        }

    except Exception as e:
        debug(f"Error in image upload analysis: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Image upload analysis error: {str(e)}")


@app.post("/extract-playlist")
async def extract_playlist(request: PlaylistRequest):
    debug(f"Received playlist extraction request: {request.playlist_url}", "NOTIFICATION")

    try:
        playlist_url = request.playlist_url
        if not playlist_url:
            raise HTTPException(status_code=400, detail="Playlist URL is required")

        # Clean up the URL to get a proper playlist format
        if 'list=' in playlist_url:
            # Extract playlist ID
            playlist_id = re.search(r'list=([^&]+)', playlist_url).group(1)
            # Create a clean playlist URL
            clean_playlist_url = f"https://www.youtube.com/playlist?list={playlist_id}"
            debug(f"Cleaned playlist URL: {clean_playlist_url}", "NOTIFICATION")
        else:
            clean_playlist_url = playlist_url

        # Use the extract_playlist_info function with the clean URL
        videos = extract_playlist_info(clean_playlist_url)

        if len(videos) == 0:
            debug("No videos found in playlist, trying direct URL as fallback", "WARNING")
            # If no videos found, try the original URL as a fallback
            videos = extract_playlist_info(playlist_url)

        video_urls = [video['url'] for video in videos]

        debug(f"Extracted {len(video_urls)} videos from playlist", "NOTIFICATION")
        return {"video_urls": video_urls, "count": len(video_urls)}

    except Exception as e:
        debug(f"Error extracting playlist: {str(e)}", "ERROR")
        raise HTTPException(status_code=500, detail=f"Playlist extraction error: {str(e)}")

# Import the extract_playlist_info function from paste-2.txt
# This is the function that does the actual work of extracting videos from a playlist
def extract_playlist_info(playlist_url):
    """
    Extract all video information from a playlist.
    Returns a list of video entries with their URLs and titles.
    """
    debug(f"Extracting video information from playlist: {playlist_url}", "NOTIFICATION")

    # More robust options for extracting playlist info
    ydl_opts = _ydl_base_opts(
        quiet=False,
        no_warnings=False,
        ignoreerrors=True,
        extract_flat=True,
        skip_download=True,
        noplaylist=False,
        playlistrandom=False,
        compat_opts=['no-youtube-unavailable-videos'],
    )

    videos = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)

            debug(f"Extracted info: {type(info)}", "NOTIFICATION")

            if info and 'entries' in info:
                debug(f"Found playlist with {len(info['entries'])} entries", "NOTIFICATION")

                for entry in info['entries']:
                    if entry:
                        video_id = entry.get('id')
                        if video_id:
                            video_url = f"https://www.youtube.com/watch?v={video_id}"
                            videos.append({
                                'url': video_url,
                                'id': video_id,
                                'title': entry.get('title', 'Unknown title')
                            })
                            debug(f"Added video: {video_url}", "NOTIFICATION")
            elif info:
                # Single video case
                debug("No playlist entries found, trying single video", "WARNING")
                video_id = info.get('id')
                if video_id:
                    video_url = f"https://www.youtube.com/watch?v={video_id}"
                    videos.append({
                        'url': video_url,
                        'id': video_id,
                        'title': info.get('title', 'Unknown title')
                    })
                    debug(f"Added single video: {video_url}", "NOTIFICATION")
    except Exception as e:
        debug(f"Error extracting playlist information: {e}", "ERROR")

    debug(f"Total videos extracted: {len(videos)}", "NOTIFICATION")
    return videos

if __name__ == "__main__":
    debug("Starting server...", "NOTIFICATION")
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
