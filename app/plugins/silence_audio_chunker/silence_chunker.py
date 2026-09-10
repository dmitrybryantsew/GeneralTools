from __future__ import annotations

import json
import re
import subprocess
import tempfile
import wave
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class TimeRange:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass(frozen=True)
class ChunkPlan:
    source_path: Path
    duration: float
    silence_ranges: list[TimeRange]
    speech_ranges: list[TimeRange]
    chunks: list[TimeRange]

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["source_path"] = str(self.source_path)
        return payload


SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")


def format_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds - hours * 3600 - minutes * 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def ffprobe_duration(source_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffprobe failed")
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read media duration from ffprobe output: {result.stdout!r}") from exc


def detect_silence(
    source_path: Path,
    silence_threshold_db: float = -35.0,
    min_silence_duration: float = 0.45,
) -> list[TimeRange]:
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(source_path),
            "-af",
            f"silencedetect=noise={silence_threshold_db}dB:d={min_silence_duration}",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg silencedetect failed")

    ranges: list[TimeRange] = []
    current_start: float | None = None
    for line in result.stderr.splitlines():
        start_match = SILENCE_START_RE.search(line)
        if start_match:
            current_start = float(start_match.group(1))
            continue
        end_match = SILENCE_END_RE.search(line)
        if end_match and current_start is not None:
            end = float(end_match.group(1))
            if end > current_start:
                ranges.append(TimeRange(current_start, end))
            current_start = None
    return ranges


def detect_silence_jumpcutter_style(
    source_path: Path,
    magnitude_threshold_ratio: float = 0.02,
    duration_threshold: float = 0.5,
    failure_tolerance_ratio: float = 0.1,
    space_on_edges: float = 0.1,
    analysis_sample_rate: int = 16000,
) -> list[TimeRange]:
    with tempfile.TemporaryDirectory(prefix="generaltools_jumpcutter_") as temp_dir:
        wav_path = Path(temp_dir) / "analysis.wav"
        result = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(source_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                str(analysis_sample_rate),
                str(wav_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "ffmpeg audio extraction failed")

        with wave.open(str(wav_path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_rate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
            raw = wav_file.readframes(frame_count)

    if not raw:
        return []

    samples = array("h")
    samples.frombytes(raw)
    if channels <= 0:
        channels = 1

    min_sample = min(samples)
    max_sample = max(samples)
    min_magnitude = min(abs(min_sample), max_sample)
    magnitude_threshold = min_magnitude * magnitude_threshold_ratio
    failure_tolerance = max(1, int(sample_rate * failure_tolerance_ratio))
    duration_threshold_samples = max(1, int(sample_rate * duration_threshold))

    silence_counter = 0
    failure_counter = 0
    intervals: list[TimeRange] = []
    total_frames = len(samples) // channels

    for frame_index in range(total_frames):
        start = frame_index * channels
        values = samples[start : start + channels]
        silence = all(abs(value) < magnitude_threshold for value in values)
        if silence:
            silence_counter += 1
        else:
            failure_counter += 1

        if failure_counter >= failure_tolerance:
            if silence_counter >= duration_threshold_samples:
                interval_end = (frame_index - failure_counter) / sample_rate
                interval_start = interval_end - (silence_counter / sample_rate)
                interval_start = abs(interval_start + space_on_edges)
                interval_end = interval_end - space_on_edges
                if interval_end > interval_start:
                    intervals.append(TimeRange(interval_start, interval_end))
            silence_counter = 0
            failure_counter = 0

    if silence_counter >= duration_threshold_samples:
        interval_end = total_frames / sample_rate
        interval_start = interval_end - (silence_counter / sample_rate)
        interval_start = abs(interval_start + space_on_edges)
        interval_end = interval_end - space_on_edges
        if interval_end > interval_start:
            intervals.append(TimeRange(interval_start, interval_end))

    return intervals


def build_speech_ranges(
    duration: float,
    silence_ranges: list[TimeRange],
    edge_keep: float = 0.12,
    min_speech_duration: float = 0.1,
) -> list[TimeRange]:
    if duration <= 0:
        return []

    normalized = sorted(
        (TimeRange(max(0.0, item.start), min(duration, item.end)) for item in silence_ranges if item.end > item.start),
        key=lambda item: item.start,
    )

    raw_ranges: list[TimeRange] = []
    cursor = 0.0
    for silence in normalized:
        speech_start = cursor
        speech_end = silence.start
        if speech_end - speech_start >= min_speech_duration:
            raw_ranges.append(
                TimeRange(max(0.0, speech_start - edge_keep), min(duration, speech_end + edge_keep))
            )
        cursor = max(cursor, silence.end)

    if duration - cursor >= min_speech_duration:
        raw_ranges.append(TimeRange(max(0.0, cursor - edge_keep), duration))

    return merge_overlaps(raw_ranges)


def merge_overlaps(ranges: list[TimeRange]) -> list[TimeRange]:
    merged: list[TimeRange] = []
    for item in sorted(ranges, key=lambda value: value.start):
        if not merged or item.start > merged[-1].end:
            merged.append(item)
        elif item.end > merged[-1].end:
            merged[-1] = TimeRange(merged[-1].start, item.end)
    return merged


def split_long_range(item: TimeRange, target_duration: float, max_duration: float) -> list[TimeRange]:
    if item.duration <= max_duration:
        return [item]

    pieces: list[TimeRange] = []
    cursor = item.start
    while item.end - cursor > max_duration:
        end = min(item.end, cursor + target_duration)
        pieces.append(TimeRange(cursor, end))
        cursor = end
    if item.end - cursor > 0.01:
        if pieces and item.end - cursor < target_duration * 0.35:
            previous = pieces[-1]
            pieces[-1] = TimeRange(previous.start, item.end)
        else:
            pieces.append(TimeRange(cursor, item.end))
    return pieces


def plan_chunks(
    speech_ranges: list[TimeRange],
    target_duration: float = 30.0,
    min_duration_ratio: float = 0.7,
    max_duration_ratio: float = 1.7,
    max_kept_silence: float = 4.0,
) -> list[TimeRange]:
    if target_duration <= 0:
        raise ValueError("target_duration must be positive")
    min_duration = max(1.0, target_duration * min_duration_ratio)
    max_duration = max(min_duration, target_duration * max_duration_ratio)

    chunks: list[TimeRange] = []
    current: TimeRange | None = None

    for speech in sorted(speech_ranges, key=lambda item: item.start):
        if speech.duration > max_duration:
            if current is not None:
                chunks.append(current)
                current = None
            chunks.extend(split_long_range(speech, target_duration, max_duration))
            continue

        if current is None:
            current = speech
            continue

        gap = speech.start - current.end
        candidate = TimeRange(current.start, speech.end)
        current_score = abs(current.duration - target_duration)
        candidate_score = abs(candidate.duration - target_duration)

        hard_gap = gap > max_kept_silence
        current_big_enough = current.duration >= min_duration
        candidate_too_large = candidate.duration > max_duration

        if hard_gap or (current_big_enough and candidate_too_large) or (
            current_big_enough and candidate_score > current_score
        ):
            chunks.append(current)
            current = speech
        else:
            current = candidate

    if current is not None:
        if chunks and current.duration < min_duration:
            previous = chunks[-1]
            gap = current.start - previous.end
            merged = TimeRange(previous.start, current.end)
            if gap <= max_kept_silence and merged.duration <= max_duration:
                chunks[-1] = merged
            else:
                chunks.append(current)
        else:
            chunks.append(current)

    return chunks


def create_chunk_plan(
    source_path: Path,
    detector: str = "ffmpeg",
    silence_threshold_db: float = -35.0,
    min_silence_duration: float = 0.45,
    magnitude_threshold_ratio: float = 0.02,
    failure_tolerance_ratio: float = 0.1,
    space_on_edges: float = 0.1,
    target_duration: float = 30.0,
    min_duration_ratio: float = 0.7,
    max_duration_ratio: float = 1.7,
    max_kept_silence: float = 4.0,
    edge_keep: float = 0.12,
) -> ChunkPlan:
    source_path = source_path.resolve()
    if not source_path.exists():
        raise FileNotFoundError(source_path)
    duration = ffprobe_duration(source_path)
    if detector == "ffmpeg":
        silence_ranges = detect_silence(source_path, silence_threshold_db, min_silence_duration)
    elif detector == "jumpcutter":
        silence_ranges = detect_silence_jumpcutter_style(
            source_path,
            magnitude_threshold_ratio=magnitude_threshold_ratio,
            duration_threshold=min_silence_duration,
            failure_tolerance_ratio=failure_tolerance_ratio,
            space_on_edges=space_on_edges,
        )
    else:
        raise ValueError(f"Unknown detector: {detector}")
    speech_ranges = build_speech_ranges(duration, silence_ranges, edge_keep=edge_keep)
    chunks = plan_chunks(
        speech_ranges,
        target_duration=target_duration,
        min_duration_ratio=min_duration_ratio,
        max_duration_ratio=max_duration_ratio,
        max_kept_silence=max_kept_silence,
    )
    return ChunkPlan(source_path, duration, silence_ranges, speech_ranges, chunks)


def write_json_plan(plan: ChunkPlan, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")


def split_chunks(
    plan: ChunkPlan,
    output_dir: Path,
    audio_format: str = "wav",
    sample_rate: int = 16000,
    mono: bool = True,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    for index, chunk in enumerate(plan.chunks, start=1):
        output_path = output_dir / f"chunk_{index:04d}.{audio_format.lstrip('.')}"
        command = [
            "ffmpeg",
            "-y",
            "-ss",
            format_timestamp(chunk.start),
            "-i",
            str(plan.source_path),
            "-t",
            f"{chunk.duration:.3f}",
            "-vn",
        ]
        if mono:
            command.extend(["-ac", "1"])
        if sample_rate > 0:
            command.extend(["-ar", str(sample_rate)])
        command.append(str(output_path))
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"ffmpeg split failed for {output_path}")
        outputs.append(output_path)
    return outputs
