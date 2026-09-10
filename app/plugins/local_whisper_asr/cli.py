from __future__ import annotations

import argparse
import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from app.plugins.silence_audio_chunker.silence_chunker import (
    ChunkPlan,
    TimeRange,
    create_chunk_plan,
    ffprobe_duration,
    format_timestamp,
    split_chunks,
    write_json_plan,
)


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EXE = Path(r"C:\Users\User\source\repos\Whisper\x64\Release\main.exe")
DEFAULT_MODEL = Path(r"E:\folder\ggml-large.bin")


@dataclass(frozen=True)
class ChunkRecord:
    index: int
    path: str
    start: float
    end: float
    duration: float
    transcript_path: str


def parse_time(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    raw = value.strip()
    if raw.isdigit() or _is_float(raw):
        return float(raw)
    parts = raw.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"Invalid time value: {value!r}")
    numbers = [float(part) for part in parts]
    if len(numbers) == 2:
        minutes, seconds = numbers
        return minutes * 60 + seconds
    hours, minutes, seconds = numbers
    return hours * 3600 + minutes * 60 + seconds


def _is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def make_job_dir(output_dir: Path | None) -> Path:
    if output_dir is not None:
        job_dir = output_dir
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_dir = ROOT / "app_data" / "local_whisper_asr" / stamp
    job_dir.mkdir(parents=True, exist_ok=True)
    return job_dir


def clean_fresh_job_dir(job_dir: Path) -> None:
    for name in ("chunks",):
        path = job_dir / name
        if path.exists():
            shutil.rmtree(path)
    for name in (
        "chunk_plan.json",
        "chunks.json",
        "debug.log",
        "failed_chunks.jsonl",
        "selected_range.wav",
        "transcript.txt",
    ):
        path = job_dir / name
        if path.exists():
            path.unlink()


def default_output_path(args: argparse.Namespace, job_dir: Path) -> Path:
    if args.output:
        return Path(args.output).expanduser()
    if args.source:
        return Path(args.source).expanduser().resolve().with_suffix(".txt")
    return job_dir / "transcript.txt"


def extract_range(source: Path, output_path: Path, start: float | None, duration: float | None) -> Path:
    command = ["ffmpeg", "-y"]
    if start is not None and start > 0:
        command.extend(["-ss", format_timestamp(start)])
    command.extend(["-i", str(source)])
    if duration is not None and duration > 0:
        command.extend(["-t", format_timestamp(duration)])
    command.extend(["-vn", "-ac", "1", "-ar", "16000", str(output_path)])
    run_checked(command, "ffmpeg selected range extraction failed")
    return output_path


def build_fixed_plan(source_path: Path, target_duration: float) -> ChunkPlan:
    duration = ffprobe_duration(source_path)
    chunks: list[TimeRange] = []
    cursor = 0.0
    while duration - cursor > target_duration:
        end = cursor + target_duration
        if duration - end < target_duration:
            break
        chunks.append(TimeRange(cursor, end))
        cursor = end
    if duration > cursor:
        chunks.append(TimeRange(cursor, duration))
    return ChunkPlan(source_path.resolve(), duration, [], chunks, chunks)


def prepare_chunks(args: argparse.Namespace, job_dir: Path) -> tuple[list[ChunkRecord], Path, float]:
    source = Path(args.source).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(source)

    start = parse_time(args.start)
    requested_duration = parse_time(args.duration)
    selected_source = source
    base_offset = start or 0.0
    if start is not None or requested_duration is not None:
        selected_source = extract_range(source, job_dir / "selected_range.wav", start, requested_duration)

    chunks_dir = job_dir / "chunks"
    plan_path = job_dir / "chunk_plan.json"
    if args.smart_chunks:
        plan = create_chunk_plan(
            selected_source,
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
    else:
        plan = build_fixed_plan(selected_source, args.target_duration)

    write_json_plan(plan, plan_path)
    chunk_paths = split_chunks(plan, chunks_dir, audio_format="wav", sample_rate=16000, mono=True)
    records = []
    for index, chunk_path in enumerate(chunk_paths, start=1):
        planned = plan.chunks[index - 1]
        transcript_path = chunk_path.with_suffix(".txt")
        records.append(
            ChunkRecord(
                index=index,
                path=str(chunk_path),
                start=base_offset + planned.start,
                end=base_offset + planned.end,
                duration=planned.duration,
                transcript_path=str(transcript_path),
            )
        )
    (job_dir / "chunks.json").write_text(
        json.dumps([asdict(item) for item in records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return records, plan_path, base_offset


def load_chunk_records(job_dir: Path) -> list[ChunkRecord]:
    chunks_path = job_dir / "chunks.json"
    if not chunks_path.exists():
        raise FileNotFoundError(f"Resume job has no chunks.json: {chunks_path}")
    raw_items = json.loads(chunks_path.read_text(encoding="utf-8"))
    records = [ChunkRecord(**item) for item in raw_items]
    missing_audio = [record.path for record in records if not Path(record.path).exists()]
    if missing_audio:
        raise FileNotFoundError(f"Resume job is missing chunk audio: {missing_audio[0]}")
    return records


def find_pending_chunks(chunks: list[ChunkRecord]) -> list[ChunkRecord]:
    return [record for record in chunks if not Path(record.transcript_path).exists()]


def count_finished_chunks(chunks: list[ChunkRecord]) -> int:
    return sum(1 for record in chunks if Path(record.transcript_path).exists())


def emit_progress(done: int, total: int) -> None:
    print(f"PROGRESS {done} {total}", flush=True)


def batched(items: list[ChunkRecord], batch_size: int) -> list[list[ChunkRecord]]:
    if batch_size <= 0:
        return [items]
    return [items[index : index + batch_size] for index in range(0, len(items), batch_size)]


def run_checked(command: list[str], message: str) -> None:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{message}: {detail}")


def run_whisper(
    args: argparse.Namespace,
    chunks: list[ChunkRecord],
    job_dir: Path,
    label: str = "",
    timeout_seconds: float | None = None,
) -> tuple[int, bool]:
    exe = Path(args.exe).expanduser()
    model = Path(args.model).expanduser()
    if not exe.exists():
        raise FileNotFoundError(exe)
    if not model.exists():
        raise FileNotFoundError(model)
    if not chunks:
        raise RuntimeError("No chunks were produced")

    command = [
        str(exe),
        "-m",
        str(model),
        "-l",
        args.language,
        "-otxt",
        "-nc",
    ]
    if args.no_timestamps:
        command.append("-nt")
    if args.translate:
        command.append("-tr")
    if args.diarize:
        command.append("-di")
    if args.gpu:
        command.extend(["-gpu", args.gpu])
    if args.threads > 0:
        command.extend(["-t", str(args.threads)])
    if args.prompt:
        command.extend(["--prompt", args.prompt])
    command.extend(record.path for record in chunks)

    debug_path = job_dir / "debug.log"
    print(f"Whisper exe: {exe}", flush=True)
    print(f"Model: {model}", flush=True)
    print(f"Chunks: {len(chunks)}", flush=True)
    if label:
        print(f"Batch: {label}", flush=True)
    print(f"Debug log: {debug_path}", flush=True)
    if timeout_seconds is not None:
        print(f"Timeout: {timeout_seconds:.1f}s", flush=True)
    print("Starting Whisper process. Model should load once for this chunk batch.", flush=True)

    with debug_path.open("a", encoding="utf-8", errors="replace") as debug_file:
        if debug_file.tell():
            debug_file.write("\n\n")
        if label:
            debug_file.write(f"## {label}\n")
        debug_file.write(" ".join(_quote_for_log(part) for part in command) + "\n\n")
        return run_process_with_watchdog(command, debug_file, timeout_seconds)


def run_process_with_watchdog(command: list[str], debug_file, timeout_seconds: float | None) -> tuple[int, bool]:
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert process.stdout is not None
    lines: queue.Queue[str | None] = queue.Queue()

    def read_stdout() -> None:
        try:
            for line in process.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    reader = threading.Thread(target=read_stdout, daemon=True)
    reader.start()
    started = time.monotonic()
    stdout_done = False
    timed_out = False

    while True:
        try:
            line = lines.get(timeout=0.1)
        except queue.Empty:
            line = None
        if line is None:
            stdout_done = stdout_done or not reader.is_alive()
        else:
            safe_print(line, end="")
            debug_file.write(line)
            debug_file.flush()

        if (
            timeout_seconds is not None
            and not timed_out
            and process.poll() is None
            and time.monotonic() - started > timeout_seconds
        ):
            timed_out = True
            message = f"\nWhisper timeout after {timeout_seconds:.1f}s; terminating process tree.\n"
            safe_print(message, end="", stream=sys.stderr)
            debug_file.write(message)
            terminate_process_tree(process)

        if process.poll() is not None and stdout_done:
            break

    while True:
        try:
            line = lines.get_nowait()
        except queue.Empty:
            break
        if line is not None:
            safe_print(line, end="")
            debug_file.write(line)
    return process.wait(), timed_out


def terminate_process_tree(process: subprocess.Popen) -> None:
    if sys.platform.startswith("win"):
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    else:
        process.kill()


def chunk_timeout_seconds(args: argparse.Namespace, chunks: list[ChunkRecord]) -> float | None:
    if args.chunk_timeout_multiplier <= 0:
        return None
    total_duration = sum(max(0.0, record.duration) for record in chunks)
    return max(args.min_chunk_timeout, total_duration * args.chunk_timeout_multiplier)


def run_whisper_fault_tolerant(
    args: argparse.Namespace,
    chunks: list[ChunkRecord],
    job_dir: Path,
    all_chunks: list[ChunkRecord],
) -> int:
    if not chunks:
        return 0
    batches = batched(chunks, args.batch_size)
    failed: list[ChunkRecord] = []
    for batch_index, batch in enumerate(batches, start=1):
        if len(batch) == 1:
            single_exit = retry_single_chunk(args, batch[0], job_dir)
            if single_exit != 0:
                mark_failed_chunk(batch[0], job_dir, single_exit)
                failed.append(batch[0])
            emit_progress(count_finished_chunks(all_chunks), len(all_chunks))
            continue

        label = f"{batch_index}/{len(batches)} chunks {batch[0].index}-{batch[-1].index}"
        timeout = chunk_timeout_seconds(args, batch)
        exit_code, timed_out = run_whisper(args, batch, job_dir, label=label, timeout_seconds=timeout)
        if exit_code == 0 and not timed_out:
            emit_progress(count_finished_chunks(all_chunks), len(all_chunks))
            continue
        reason = "timed out" if timed_out else f"failed with exit code {exit_code}"
        safe_print(f"Whisper crashed/failed for batch {label}: {reason}", stream=sys.stderr)
        if len(batch) == 1 or not args.skip_failed_chunks:
            return exit_code
        for record in batch:
            single_exit = retry_single_chunk(args, record, job_dir)
            if single_exit != 0:
                mark_failed_chunk(record, job_dir, single_exit)
                failed.append(record)
            emit_progress(count_finished_chunks(all_chunks), len(all_chunks))
    if failed:
        safe_print(f"Skipped {len(failed)} failed chunk(s): {', '.join(str(item.index) for item in failed)}", stream=sys.stderr)
    return 0


def retry_single_chunk(args: argparse.Namespace, record: ChunkRecord, job_dir: Path) -> int:
    attempts = max(1, args.chunk_retries)
    timeout = chunk_timeout_seconds(args, [record])
    last_exit = 1
    for attempt in range(1, attempts + 1):
        label = f"chunk {record.index} attempt {attempt}/{attempts}"
        exit_code, timed_out = run_whisper(args, [record], job_dir, label=label, timeout_seconds=timeout)
        if exit_code == 0 and not timed_out:
            return 0
        last_exit = exit_code
        reason = "timed out" if timed_out else f"exit code {exit_code}"
        safe_print(f"Chunk {record.index} attempt {attempt}/{attempts} {reason}", stream=sys.stderr)
    return last_exit


def mark_failed_chunk(record: ChunkRecord, job_dir: Path, exit_code: int) -> None:
    text_path = Path(record.transcript_path)
    text_path.write_text("", encoding="utf-8")
    failed_path = job_dir / "failed_chunks.jsonl"
    failed = {
        "index": record.index,
        "path": record.path,
        "start": record.start,
        "end": record.end,
        "exit_code": exit_code,
    }
    with failed_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(failed, ensure_ascii=False) + "\n")
    safe_print(f"Skipping failed chunk {record.index}; wrote marker transcript {text_path}", stream=sys.stderr)


def _quote_for_log(value: str) -> str:
    return f'"{value}"' if " " in value else value


def safe_print(value: str, *, end: str = "\n", stream=None) -> None:
    target = stream or sys.stdout
    try:
        print(value, end=end, file=target, flush=True)
    except UnicodeEncodeError:
        encoding = target.encoding or "utf-8"
        safe_value = value.encode(encoding, errors="replace").decode(encoding, errors="replace")
        print(safe_value, end=end, file=target, flush=True)


def combine_transcripts(chunks: list[ChunkRecord], output_path: Path, no_headings: bool = False) -> None:
    lines: list[str] = []
    for record in chunks:
        text_path = Path(record.transcript_path)
        try:
            text = text_path.read_text(encoding="utf-8", errors="replace").strip() if text_path.exists() else ""
        except OSError as exc:
            safe_print(
                f"Skipping chunk {record.index}: failed to read transcript {text_path}: {exc}",
                stream=sys.stderr,
            )
            continue
        if not no_headings:
            lines.append(f"[{format_timestamp(record.start)} - {format_timestamp(record.end)}]")
        if text:
            if no_headings:
                text = strip_whisper_timestamps(text)
            lines.append(text)
        else:
            lines.append("")
        lines.append("")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def strip_whisper_timestamps(text: str) -> str:
    return re.sub(r"^\s*\[\d\d:\d\d:\d\d[.,]\d{3}\s*-->\s*\d\d:\d\d:\d\d[.,]\d{3}\]\s*", "", text, flags=re.MULTILINE)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Transcribe media with Const-me Whisper and optional silence-aware chunks.")
    parser.add_argument("source", nargs="?", help="Input audio or video file")
    parser.add_argument("--exe", default=str(DEFAULT_EXE), help="Path to Whisper main.exe")
    parser.add_argument("--model", default=str(DEFAULT_MODEL), help="Path to ggml Whisper .bin model")
    parser.add_argument("--language", default="ru", help="Spoken language, for example ru or en")
    parser.add_argument("--output-dir", help="Job output directory")
    parser.add_argument("--resume-job", help="Existing job directory with chunks.json and chunks")
    parser.add_argument("--output", help="Combined transcript path")
    parser.add_argument("--start", help="Optional range start: seconds, mm:ss, or hh:mm:ss")
    parser.add_argument("--duration", help="Optional range duration: seconds, mm:ss, or hh:mm:ss")
    parser.add_argument("--target-duration", type=float, default=30.0, help="Target chunk duration in seconds")
    parser.add_argument("--smart-chunks", action="store_true", help="Use silence-aware chunking")
    parser.add_argument("--detector", choices=["ffmpeg", "jumpcutter"], default="ffmpeg", help="Silence detector")
    parser.add_argument("--silence-threshold-db", type=float, default=-35.0)
    parser.add_argument("--min-silence", type=float, default=0.45)
    parser.add_argument("--magnitude-threshold-ratio", type=float, default=0.02)
    parser.add_argument("--failure-tolerance-ratio", type=float, default=0.1)
    parser.add_argument("--space-on-edges", type=float, default=0.1)
    parser.add_argument("--min-ratio", type=float, default=1.0)
    parser.add_argument("--max-ratio", type=float, default=1.7)
    parser.add_argument("--max-kept-silence", type=float, default=4.0)
    parser.add_argument("--edge-keep", type=float, default=0.12)
    parser.add_argument("--threads", type=int, default=0, help="Whisper CPU thread count; 0 keeps executable default")
    parser.add_argument("--batch-size", type=int, default=24, help="Whisper chunk batch size; 0 uses one process for all pending chunks")
    parser.add_argument("--skip-failed-chunks", action=argparse.BooleanOptionalAction, default=True, help="Retry crashed batches per chunk and skip chunks that still fail")
    parser.add_argument("--chunk-timeout-multiplier", type=float, default=6.0, help="Per-single-chunk timeout as chunk audio duration multiplied by this value; 0 disables")
    parser.add_argument("--min-chunk-timeout", type=float, default=30.0, help="Minimum per-single-chunk timeout in seconds")
    parser.add_argument("--chunk-retries", type=int, default=3, help="Single chunk retry attempts before skipping")
    parser.add_argument("--gpu", default="", help="Optional DirectCompute GPU adapter name")
    parser.add_argument("--prompt", default="", help="Initial prompt")
    parser.add_argument("--translate", action="store_true", help="Translate source language to English")
    parser.add_argument("--diarize", action="store_true", help="Stereo audio diarization")
    parser.add_argument("--no-timestamps", action="store_true", help="Ask Whisper not to print timestamps")
    parser.add_argument("--plain", action="store_true", help="Do not add chunk headings to combined transcript")
    parser.add_argument("--prepare-only", action="store_true", help="Prepare chunks and metadata without running Whisper")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.resume_job:
            job_dir = Path(args.resume_job).expanduser().resolve()
            if not job_dir.exists():
                raise FileNotFoundError(job_dir)
        else:
            if not args.source:
                raise ValueError("source is required unless --resume-job is used")
            job_dir = make_job_dir(Path(args.output_dir).expanduser() if args.output_dir else None)
            clean_fresh_job_dir(job_dir)
        output_path = default_output_path(args, job_dir)
        print(f"Job dir: {job_dir}", flush=True)
        if args.resume_job:
            chunks = load_chunk_records(job_dir)
            plan_path = job_dir / "chunk_plan.json"
            print(f"Resuming from chunks: {job_dir / 'chunks.json'}", flush=True)
            if plan_path.exists():
                print(f"Chunk plan: {plan_path}", flush=True)
        else:
            chunks, plan_path, _base_offset = prepare_chunks(args, job_dir)
            print(f"Chunk plan: {plan_path}", flush=True)
        for record in chunks:
            print(
                f"Prepared chunk {record.index}/{len(chunks)} "
                f"{format_timestamp(record.start)} -> {format_timestamp(record.end)}",
                flush=True,
            )
        if args.prepare_only:
            print("Prepare-only mode: Whisper was not started.", flush=True)
            return 0
        pending_chunks = find_pending_chunks(chunks) if args.resume_job else chunks
        emit_progress(count_finished_chunks(chunks), len(chunks))
        if pending_chunks:
            if args.resume_job:
                print(f"Resume mode: {len(pending_chunks)} of {len(chunks)} chunks need transcription.", flush=True)
            exit_code = run_whisper_fault_tolerant(args, pending_chunks, job_dir, chunks)
            if exit_code != 0:
                print(f"Whisper failed with exit code {exit_code}", file=sys.stderr, flush=True)
                return exit_code
        else:
            print("Resume mode: all chunk transcripts already exist.", flush=True)
        combine_transcripts(chunks, output_path, no_headings=args.plain)
        print(f"Combined transcript: {output_path}", flush=True)
        return 0
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:
        print(f"Local Whisper ASR failed: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
