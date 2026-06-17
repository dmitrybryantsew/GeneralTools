from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.plugins.silence_audio_chunker.silence_chunker import (
    create_chunk_plan,
    format_timestamp,
    split_chunks,
    write_json_plan,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Detect silence and plan/split silence-aware ASR chunks with ffmpeg."
    )
    parser.add_argument("source", help="Input audio or video file")
    parser.add_argument(
        "--detector",
        choices=["ffmpeg", "jumpcutter"],
        default="ffmpeg",
        help="Silence detector implementation",
    )
    parser.add_argument("--target-duration", type=float, default=30.0, help="Target chunk duration in seconds")
    parser.add_argument("--silence-threshold-db", type=float, default=-35.0, help="ffmpeg silencedetect threshold")
    parser.add_argument("--min-silence", type=float, default=0.45, help="Minimum silence duration in seconds")
    parser.add_argument(
        "--magnitude-threshold-ratio",
        type=float,
        default=0.02,
        help="Original jumpcutter magnitude threshold ratio",
    )
    parser.add_argument(
        "--failure-tolerance-ratio",
        type=float,
        default=0.1,
        help="Original jumpcutter failure tolerance ratio",
    )
    parser.add_argument(
        "--space-on-edges",
        type=float,
        default=0.1,
        help="Original jumpcutter silence edge trim",
    )
    parser.add_argument("--min-ratio", type=float, default=0.7, help="Minimum chunk duration ratio")
    parser.add_argument("--max-ratio", type=float, default=1.7, help="Maximum chunk duration ratio")
    parser.add_argument("--max-kept-silence", type=float, default=4.0, help="Silence gap longer than this is cut out")
    parser.add_argument("--edge-keep", type=float, default=0.12, help="Silence padding kept around speech")
    parser.add_argument("--json-out", help="Optional JSON plan output path")
    parser.add_argument("--split-dir", help="Optional output directory for actual audio chunks")
    parser.add_argument("--format", default="wav", help="Audio chunk extension/format, default wav")
    parser.add_argument("--sample-rate", type=int, default=16000, help="Output sample rate for --split-dir")
    parser.add_argument("--keep-stereo", action="store_true", help="Do not downmix split chunks to mono")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        plan = create_chunk_plan(
            Path(args.source),
            detector=args.detector,
            silence_threshold_db=args.silence_threshold_db,
            min_silence_duration=args.min_silence,
            magnitude_threshold_ratio=args.magnitude_threshold_ratio,
            failure_tolerance_ratio=args.failure_tolerance_ratio,
            space_on_edges=args.space_on_edges,
            target_duration=args.target_duration,
            min_duration_ratio=args.min_ratio,
            max_duration_ratio=args.max_ratio,
            max_kept_silence=args.max_kept_silence,
            edge_keep=args.edge_keep,
        )
        if args.json_out:
            write_json_plan(plan, Path(args.json_out))
        outputs = []
        if args.split_dir:
            outputs = split_chunks(
                plan,
                Path(args.split_dir),
                audio_format=args.format,
                sample_rate=args.sample_rate,
                mono=not args.keep_stereo,
            )
    except Exception as exc:
        print(f"Silence chunking failed: {exc}", file=sys.stderr)
        return 1

    print(f"Source: {plan.source_path}")
    print(f"Duration: {plan.duration:.3f}s")
    print(f"Silence ranges: {len(plan.silence_ranges)}")
    print(f"Speech ranges: {len(plan.speech_ranges)}")
    print(f"Chunks: {len(plan.chunks)}")
    for index, chunk in enumerate(plan.chunks, start=1):
        print(
            f"{index:04d} {format_timestamp(chunk.start)} -> "
            f"{format_timestamp(chunk.end)} ({chunk.duration:.3f}s)"
        )
    if args.json_out:
        print(f"JSON plan: {Path(args.json_out)}")
    if outputs:
        print(f"Split files: {len(outputs)}")
        print(f"Split dir: {Path(args.split_dir)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
