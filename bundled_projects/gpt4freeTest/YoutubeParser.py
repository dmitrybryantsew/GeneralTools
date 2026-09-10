from yt_dlp import YoutubeDL
import logging
import os
from typing import Dict, Optional
from urllib.parse import parse_qs, urlparse


# Reuse the same env vars as server.py for consistency
_YDL_COOKIE_BROWSER = os.environ.get("YDL_COOKIE_BROWSER", "firefox")
_YDL_JS_RUNTIMES = os.environ.get("YDL_JS_RUNTIMES", "node")


class YoutubeParser:
    def __init__(self):
        """Initialize the YouTube parser with yt-dlp configuration"""
        self.logger = logging.getLogger(__name__)

        # Configure yt-dlp options with cookies + JS runtime
        self.ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,
        }
        if _YDL_COOKIE_BROWSER:
            self.ydl_opts['cookiesfrombrowser'] = (_YDL_COOKIE_BROWSER,)
        if _YDL_JS_RUNTIMES:
            self.ydl_opts['js_runtimes'] = {r: {} for r in _YDL_JS_RUNTIMES.split(",")}

        self.ydl = YoutubeDL(self.ydl_opts)

    def extract_info(self, url: str) -> Optional[Dict]:
        """
        Extract all available information for a given YouTube URL.

        Args:
            url (str): The YouTube video URL

        Returns:
            dict: Dictionary containing video information or None if extraction fails
        """
        try:
            info = self.ydl.extract_info(url, download=False)

            # Extract the relevant information
            video_data = {
                'title': info.get('title'),
                'video_id': info.get('id'),
                'author': info.get('uploader'),
                'channel_id': info.get('channel_id'),
                'description': info.get('description'),
                'duration': info.get('duration'),  # in seconds
                'view_count': info.get('view_count'),
                'like_count': info.get('like_count'),
                'upload_date': info.get('upload_date'),
                'thumbnail': info.get('thumbnail'),
                'tags': info.get('tags', []),
                'categories': info.get('categories', []),
                'url': info.get('webpage_url')
            }

            return video_data

        except Exception as e:
            self.logger.error(f"Error extracting video info: {e}")
            video_id = self.extract_video_id(url)
            if video_id:
                return {
                    'title': None,
                    'video_id': video_id,
                    'author': None,
                    'channel_id': None,
                    'description': None,
                    'duration': None,
                    'view_count': None,
                    'like_count': None,
                    'upload_date': None,
                    'thumbnail': None,
                    'tags': [],
                    'categories': [],
                    'url': url,
                }
            return None

    def extract_video_id(self, url: str) -> Optional[str]:
        try:
            parsed = urlparse(url)
        except Exception:
            return None

        if parsed.hostname in {"youtu.be", "www.youtu.be"}:
            video_id = parsed.path.strip("/")
            return video_id or None

        if parsed.hostname and "youtube.com" in parsed.hostname:
            query_id = parse_qs(parsed.query).get("v", [None])[0]
            if query_id:
                return query_id

            path_parts = [part for part in parsed.path.split("/") if part]
            if len(path_parts) >= 2 and path_parts[0] in {"embed", "shorts", "live", "v"}:
                return path_parts[1]

        return None

    def get_title(self, url: str) -> Optional[str]:
        """Get just the video title"""
        info = self.extract_info(url)
        return info.get('title') if info else None

    def get_video_id(self, url: str) -> Optional[str]:
        """Get just the video ID"""
        info = self.extract_info(url)
        return info.get('video_id') if info else None

    def get_author(self, url: str) -> Optional[str]:
        """Get just the video author"""
        info = self.extract_info(url)
        return info.get('author') if info else None

    def get_description(self, url: str) -> Optional[str]:
        """Get just the video description"""
        info = self.extract_info(url)
        return info.get('description') if info else None


# Example usage
if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(level=logging.INFO)

    # Example video URL
    video_url = 'https://www.youtube.com/watch?v=r8JLa4X7yXQ'

    # Initialize parser
    parser = YoutubeParser()

    try:
        # Get all video information
        info = parser.extract_info(video_url)

        if info:
            print("\nVideo Information:")
            print("-----------------")
            for key, value in info.items():
                # Skip printing large arrays and long text
                if isinstance(value, (list, str)) and len(str(value)) > 100:
                    print(f"{key}: [Too long to display]")
                else:
                    print(f"{key}: {value}")
        else:
            print("Failed to extract video information")

    except Exception as e:
        print(f"Error processing video: {e}")
