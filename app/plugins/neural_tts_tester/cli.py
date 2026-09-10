from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = ROOT / "app_data" / "neural_tts_tester"
DEFAULT_TEXT = "This is a local text to speech test on this computer."
DEFAULT_ONNX_MODEL = DEFAULT_OUTPUT_DIR / "models" / "kokoro-v1.0.onnx"
DEFAULT_ONNX_VOICES = DEFAULT_OUTPUT_DIR / "models" / "voices-v1.0.bin"


def synthesize_kokoro(text: str, output_path: Path, voice: str, speed: float, lang_code: str) -> None:
    try:
        from kokoro import KPipeline
        import soundfile as sf
    except ImportError as exc:
        raise RuntimeError("Missing Kokoro dependencies. Install: python -m pip install kokoro soundfile") from exc

    pipeline = KPipeline(lang_code=lang_code)
    generator = pipeline(text, voice=voice, speed=speed, split_pattern=r"\n+")
    chunks = []
    sample_rate = 24000
    for _graphemes, _phonemes, audio in generator:
        chunks.append(audio)
    if not chunks:
        raise RuntimeError("Kokoro produced no audio")

    audio = _concat_audio(chunks)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_path), audio, sample_rate)


def synthesize_kitten(text: str, output_path: Path, voice: str, speed: float, model_id: str) -> None:
    try:
        from kittentts import KittenTTS
        import soundfile as sf
    except ImportError as exc:
        raise RuntimeError("Missing KittenTTS dependencies. Install: python -m pip install kittentts soundfile") from exc

    model = KittenTTS(model_id)
    try:
        audio = model.generate(text, voice=voice, speed=speed)
    except TypeError:
        audio = model.generate(text, voice=voice)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_path), audio, 24000)


def synthesize_kokoro_onnx_directml(
    text: str,
    output_path: Path,
    voice: str,
    speed: float,
    lang_code: str,
    model_path: Path,
    voices_path: Path,
) -> None:
    try:
        import onnxruntime as ort
        import soundfile as sf
        from kokoro_onnx import Kokoro
    except ImportError as exc:
        raise RuntimeError(
            "Missing Kokoro ONNX DirectML dependencies. "
            "Install: python -m pip install kokoro-onnx onnxruntime-directml soundfile"
        ) from exc

    if not model_path.exists():
        raise FileNotFoundError(f"Kokoro ONNX model not found: {model_path}")
    if not voices_path.exists():
        raise FileNotFoundError(f"Kokoro voices file not found: {voices_path}")

    providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
    available = set(ort.get_available_providers())
    print(f"ONNX Runtime providers: {', '.join(ort.get_available_providers())}", flush=True)
    if "DmlExecutionProvider" not in available:
        print("Warning: DmlExecutionProvider is not available; this run may fall back to CPU.", flush=True)

    os.environ["ONNX_PROVIDER"] = "DmlExecutionProvider"
    kokoro = _create_kokoro_onnx(Kokoro, model_path, voices_path, providers)
    try:
        audio, sample_rate = kokoro.create(text, voice=voice, speed=speed, lang=lang_code)
    except TypeError:
        audio, sample_rate = kokoro.create(text, voice=voice, speed=speed)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_path), audio, sample_rate)


def _create_kokoro_onnx(kokoro_class, model_path: Path, voices_path: Path, providers: list[str]):
    for kwargs in (
        {"providers": providers},
        {"provider": providers[0]},
        {},
    ):
        try:
            return kokoro_class(str(model_path), str(voices_path), **kwargs)
        except TypeError:
            continue
    return kokoro_class(str(model_path), str(voices_path))


def _concat_audio(chunks):
    try:
        import numpy as np

        return np.concatenate(chunks)
    except Exception:
        combined = []
        for chunk in chunks:
            combined.extend(chunk)
        return combined


def default_output_path(engine: str) -> Path:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return DEFAULT_OUTPUT_DIR / f"{engine}_{stamp}.wav"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test local Python neural TTS engines.")
    parser.add_argument("engine", choices=("kokoro", "kokoro_onnx_directml", "kitten"), help="TTS engine to run")
    parser.add_argument("--text", default=DEFAULT_TEXT, help="Text to synthesize")
    parser.add_argument("--text-file", help="Read synthesis text from a UTF-8 file")
    parser.add_argument("--output", help="Output WAV path")
    parser.add_argument("--voice", help="Voice ID")
    parser.add_argument("--speed", type=float, default=1.0, help="Speech speed")
    parser.add_argument("--lang-code", default="a", help="Kokoro language code, default 'a'")
    parser.add_argument("--model-id", default="KittenML/kitten-tts-nano-0.1", help="KittenTTS model ID")
    parser.add_argument("--onnx-model", default=str(DEFAULT_ONNX_MODEL), help="Kokoro ONNX model path")
    parser.add_argument("--onnx-voices", default=str(DEFAULT_ONNX_VOICES), help="Kokoro ONNX voices file path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        text = Path(args.text_file).read_text(encoding="utf-8") if args.text_file else args.text
        if not text.strip():
            raise ValueError("Text is empty")
        output_path = Path(args.output).expanduser().resolve() if args.output else default_output_path(args.engine)
        started = time.perf_counter()
        print(f"Engine: {args.engine}", flush=True)
        print(f"Output: {output_path}", flush=True)
        if args.engine == "kokoro":
            synthesize_kokoro(
                text,
                output_path,
                voice=args.voice or "af_heart",
                speed=args.speed,
                lang_code=args.lang_code,
            )
        elif args.engine == "kokoro_onnx_directml":
            synthesize_kokoro_onnx_directml(
                text,
                output_path,
                voice=args.voice or "af_heart",
                speed=args.speed,
                lang_code=args.lang_code,
                model_path=Path(args.onnx_model).expanduser().resolve(),
                voices_path=Path(args.onnx_voices).expanduser().resolve(),
            )
        else:
            synthesize_kitten(
                text,
                output_path,
                voice=args.voice or "expr-voice-2-f",
                speed=args.speed,
                model_id=args.model_id,
            )
        elapsed = time.perf_counter() - started
        print(f"Done: {output_path}", flush=True)
        print(f"Elapsed: {elapsed:.2f}s", flush=True)
        return 0
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:
        print(f"TTS failed: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
