# Neural TTS Tester

Quick local tester for Python TTS engines:

- Kokoro TTS
- Kokoro ONNX DirectML
- KittenTTS

The plugin can install optional Python packages into the currently selected
Python environment, synthesize a short WAV file, and open the generated output.
The ONNX DirectML mode is intended for Windows AMD GPU testing; it falls back to
CPU if ONNX Runtime does not expose `DmlExecutionProvider`.

Default install commands:

```powershell
python -m pip install kokoro soundfile
python -m pip install kokoro-onnx onnxruntime-directml soundfile
python -m pip install kittentts soundfile
```

If KittenTTS is not available from the configured package index, install it from
the official project wheel/repository, then run the tester again.

For Kokoro ONNX DirectML, use `Download ONNX Assets` in the UI or provide paths
to `kokoro-v1.0.onnx` and `voices-v1.0.bin` manually.

CLI examples:

```powershell
python -m app.plugins.neural_tts_tester.cli kokoro --text "Hello from Kokoro" --output output/kokoro.wav
python -m app.plugins.neural_tts_tester.cli kokoro_onnx_directml --text "Hello from Kokoro ONNX" --output output/kokoro-dml.wav
python -m app.plugins.neural_tts_tester.cli kitten --text "Hello from KittenTTS" --output output/kitten.wav
```
