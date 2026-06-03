from __future__ import annotations

from app.plugin_base import ScriptPlugin
from app.plugins.local_asr_server.plugin import LocalAsrServerWidget


def get_plugin() -> ScriptPlugin:
    return ScriptPlugin(
        plugin_id="local_tts_server",
        name="Local TTS Server",
        description=(
            "Build and run CrispASR with local Qwen3-TTS GGUF models, expose an "
            "OpenAI-compatible speech endpoint, and open the TTS test page."
        ),
        create_widget=lambda: LocalAsrServerWidget(mode="tts"),
    )
