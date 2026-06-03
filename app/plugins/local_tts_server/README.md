# Local TTS Server

Focused TTS interface for the shared CrispASR tooling.

It uses the same bundled project and settings file as `Local ASR Server`, but
only shows the Qwen3-TTS controls:

- Download/select Qwen3-TTS model.
- Download/select Qwen3-TTS tokenizer/codec.
- Start/stop the local `/v1/audio/speech` server.
- Open the bundled TTS test page.

Default TTS endpoint:

```text
http://127.0.0.1:8003/v1/audio/speech
```

The shared CrispASR project lives at:

```text
bundled_projects/CrispASR
```
