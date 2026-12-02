from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass
class SplitChunkResult:
    chunk_index: int
    total_chunks: int
    filename: str
    filepath: Path
    line_count: int
    byte_size: int
    description: str


@dataclass
class SplitJobSummary:
    source_file: Path
    output_dir: Path
    total_source_lines: int
    total_source_bytes: int
    chunks: List[SplitChunkResult]
    index_file: Optional[Path] = None


class FileSplitter:
    """
    Splits large files (Mermaid diagrams, Markdown docs, code) into chat-friendly chunks
    (default: <= 10 documents for AI chat upload limits).
    """

    @classmethod
    def is_mermaid_diagram(cls, text: str) -> bool:
        return "classDiagram" in text and "namespace " in text

    @classmethod
    def split_file(
        cls,
        source_path: str | Path,
        output_dir: Optional[str | Path] = None,
        max_chunks: int = 8,
        mode: str = "auto",  # "auto", "mermaid", "markdown", "lines"
        create_index: bool = True,
    ) -> SplitJobSummary:
        source_file = Path(source_path).resolve()
        if not source_file.exists() or not source_file.is_file():
            raise FileNotFoundError(f"Source file not found: {source_file}")

        max_chunks = max(2, min(max_chunks, 10))

        if output_dir is None:
            out_path = source_file.parent / f"{source_file.stem}_chat_chunks"
        else:
            out_path = Path(output_dir).resolve()
        out_path.mkdir(parents=True, exist_ok=True)

        content = source_file.read_text(encoding="utf-8")
        source_lines = content.splitlines()

        if mode == "auto":
            if cls.is_mermaid_diagram(content):
                resolved_mode = "mermaid"
            elif source_file.suffix.lower() == ".md":
                resolved_mode = "markdown"
            else:
                resolved_mode = "lines"
        else:
            resolved_mode = mode

        if resolved_mode == "mermaid":
            chunks = cls._split_mermaid(source_file, source_lines, out_path, max_chunks)
        elif resolved_mode == "markdown":
            chunks = cls._split_markdown(source_file, source_lines, out_path, max_chunks)
        else:
            chunks = cls._split_lines(source_file, source_lines, out_path, max_chunks)

        index_file = None
        if create_index:
            index_file = cls._generate_index(source_file, chunks, out_path)

        return SplitJobSummary(
            source_file=source_file,
            output_dir=out_path,
            total_source_lines=len(source_lines),
            total_source_bytes=len(content.encode("utf-8")),
            chunks=chunks,
            index_file=index_file,
        )

    @classmethod
    def _split_mermaid(
        cls, source_file: Path, lines: List[str], out_dir: Path, max_chunks: int
    ) -> List[SplitChunkResult]:
        header_lines: List[str] = []
        footer_lines: List[str] = ["```"]

        # 1. Parse header (before first namespace)
        first_ns_idx = -1
        for idx, line in enumerate(lines):
            if re.match(r"^\s*namespace\s+", line):
                first_ns_idx = idx
                break

        if first_ns_idx == -1:
            # Fallback to lines if no namespace found
            return cls._split_lines(source_file, lines, out_dir, max_chunks)

        header_lines = lines[:first_ns_idx]

        # 2. Extract all namespace blocks and relationship lines
        namespaces: List[Tuple[str, List[str]]] = []
        relationship_lines: List[str] = []

        cur_ns_name: Optional[str] = None
        cur_ns_lines: List[str] = []
        brace_depth = 0
        in_relationships = False

        rel_markers = ("<--", "-->", "--|>", "<|--", "..|>", "<|..", "o--", "--o", "*--", "--*")

        for line in lines[first_ns_idx:]:
            if line.strip() == "```":
                continue

            # Check if this line is a relationship definition
            is_rel = any(m in line for m in rel_markers)
            if is_rel and brace_depth == 0:
                in_relationships = True
                relationship_lines.append(line)
                continue

            if in_relationships:
                if line.strip():
                    relationship_lines.append(line)
                continue

            m = re.match(r"^\s*namespace\s+([^\s{]+)", line)
            if m and brace_depth == 0:
                if cur_ns_name is not None and cur_ns_lines:
                    namespaces.append((cur_ns_name, cur_ns_lines))
                cur_ns_name = m.group(1).strip()
                cur_ns_lines = [line]
                brace_depth += line.count("{") - line.count("}")
                continue

            if cur_ns_name is not None:
                cur_ns_lines.append(line)
                brace_depth += line.count("{") - line.count("}")
                if brace_depth <= 0:
                    namespaces.append((cur_ns_name, cur_ns_lines))
                    cur_ns_name = None
                    cur_ns_lines = []
                    brace_depth = 0
            else:
                if line.strip():
                    relationship_lines.append(line)

        if cur_ns_name and cur_ns_lines:
            namespaces.append((cur_ns_name, cur_ns_lines))

        # 3. Determine number of namespace chunks
        # Reserve 1 chunk for relationships if there are relationship lines
        has_relationships = len(relationship_lines) > 0
        ns_chunk_count = (max_chunks - 1) if (has_relationships and max_chunks > 2) else max_chunks

        total_ns_lines = sum(len(lines_list) for _, lines_list in namespaces)
        target_lines_per_chunk = math.ceil(total_ns_lines / max(1, ns_chunk_count))

        # Group namespaces into chunks
        ns_groups: List[List[Tuple[str, List[str]]]] = []
        current_group: List[Tuple[str, List[str]]] = []
        current_lines = 0

        for ns_name, ns_body in namespaces:
            body_len = len(ns_body)
            if current_lines + body_len > target_lines_per_chunk and current_group:
                # If we haven't reached ns_chunk_count - 1 yet, flush group
                if len(ns_groups) < ns_chunk_count - 1:
                    ns_groups.append(current_group)
                    current_group = []
                    current_lines = 0
            current_group.append((ns_name, ns_body))
            current_lines += body_len

        if current_group:
            ns_groups.append(current_group)

        # Total parts = ns_groups + (1 if has_relationships)
        total_parts = len(ns_groups) + (1 if has_relationships else 0)
        results: List[SplitChunkResult] = []

        # Standard mermaid header wrapper
        def make_mermaid_header(part_num: int, title_suffix: str) -> List[str]:
            return [
                f"# {source_file.stem} (Part {part_num:02d} of {total_parts:02d} - {title_suffix})",
                "",
                "```mermaid",
                "---",
                f"title: {source_file.stem} (Part {part_num} of {total_parts}: {title_suffix})",
                "---",
                "classDiagram",
                "    direction LR",
            ]

        # 4. Write namespace chunks
        for idx, group in enumerate(ns_groups, start=1):
            first_ns = group[0][0]
            last_ns = group[-1][0]
            label = f"{first_ns} .. {last_ns}" if first_ns != last_ns else first_ns
            slug_label = cls._safe_slug(first_ns)

            chunk_filename = f"{idx:02d}_{source_file.stem}_part{idx:02d}_{slug_label}.md"
            chunk_path = out_dir / chunk_filename

            chunk_lines = make_mermaid_header(idx, label)
            for _, ns_body in group:
                chunk_lines.extend(ns_body)
            chunk_lines.extend(footer_lines)
            chunk_lines.append("")

            text_content = "\n".join(chunk_lines)
            chunk_path.write_text(text_content, encoding="utf-8")

            results.append(
                SplitChunkResult(
                    chunk_index=idx,
                    total_chunks=total_parts,
                    filename=chunk_filename,
                    filepath=chunk_path,
                    line_count=len(chunk_lines),
                    byte_size=len(text_content.encode("utf-8")),
                    description=f"Namespaces: {label} ({len(group)} namespace blocks)",
                )
            )

        # 5. Write relationship chunk if exists
        if has_relationships:
            rel_idx = len(ns_groups) + 1
            rel_filename = f"{rel_idx:02d}_{source_file.stem}_part{rel_idx:02d}_Relationships.md"
            rel_path = out_dir / rel_filename

            rel_chunk_lines = [
                f"# {source_file.stem} (Part {rel_idx:02d} of {total_parts:02d} - Class Relationships & Edges)",
                "",
                "```mermaid",
                "---",
                f"title: {source_file.stem} (Part {rel_idx} of {total_parts}: Relationships)",
                "---",
                "classDiagram",
                "    direction LR",
            ]
            rel_chunk_lines.extend(relationship_lines)
            rel_chunk_lines.extend(footer_lines)
            rel_chunk_lines.append("")

            rel_content = "\n".join(rel_chunk_lines)
            rel_path.write_text(rel_content, encoding="utf-8")

            results.append(
                SplitChunkResult(
                    chunk_index=rel_idx,
                    total_chunks=total_parts,
                    filename=rel_filename,
                    filepath=rel_path,
                    line_count=len(rel_chunk_lines),
                    byte_size=len(rel_content.encode("utf-8")),
                    description=f"Relationships & Hierarchy ({len(relationship_lines)} connection lines)",
                )
            )

        return results

    @classmethod
    def _split_markdown(
        cls, source_file: Path, lines: List[str], out_dir: Path, max_chunks: int
    ) -> List[SplitChunkResult]:
        # Split on top-level markdown headers (# or ##)
        section_starts: List[int] = []
        for idx, line in enumerate(lines):
            if re.match(r"^#{1,2}\s+", line):
                section_starts.append(idx)

        if len(section_starts) < 2:
            return cls._split_lines(source_file, lines, out_dir, max_chunks)

        total_lines = len(lines)
        target_per_chunk = math.ceil(total_lines / max_chunks)

        chunks_indices: List[Tuple[int, int]] = []
        start = 0
        for header_idx in section_starts:
            if header_idx - start >= target_per_chunk and start != header_idx:
                chunks_indices.append((start, header_idx))
                start = header_idx

        if start < total_lines:
            chunks_indices.append((start, total_lines))

        return cls._write_raw_chunks(source_file, lines, chunks_indices, out_dir)

    @classmethod
    def _split_lines(
        cls, source_file: Path, lines: List[str], out_dir: Path, max_chunks: int
    ) -> List[SplitChunkResult]:
        total_lines = len(lines)
        chunk_size = math.ceil(total_lines / max_chunks)
        chunks_indices: List[Tuple[int, int]] = []

        start = 0
        while start < total_lines:
            end = min(start + chunk_size, total_lines)
            chunks_indices.append((start, end))
            start = end

        return cls._write_raw_chunks(source_file, lines, chunks_indices, out_dir)

    @classmethod
    def _write_raw_chunks(
        cls,
        source_file: Path,
        lines: List[str],
        chunks_indices: List[Tuple[int, int]],
        out_dir: Path,
    ) -> List[SplitChunkResult]:
        total_parts = len(chunks_indices)
        results: List[SplitChunkResult] = []

        for idx, (start, end) in enumerate(chunks_indices, start=1):
            filename = f"{idx:02d}_{source_file.stem}_part{idx:02d}.md"
            path = out_dir / filename
            chunk_slice = lines[start:end]

            header = [
                f"# {source_file.stem} (Part {idx:02d} of {total_parts:02d})",
                f"> Lines {start + 1} to {end} of {len(lines)}",
                "",
            ]
            content = "\n".join(header + chunk_slice)
            path.write_text(content, encoding="utf-8")

            results.append(
                SplitChunkResult(
                    chunk_index=idx,
                    total_chunks=total_parts,
                    filename=filename,
                    filepath=path,
                    line_count=len(chunk_slice) + len(header),
                    byte_size=len(content.encode("utf-8")),
                    description=f"Lines {start + 1} to {end}",
                )
            )

        return results

    @classmethod
    def _generate_index(
        cls, source_file: Path, chunks: List[SplitChunkResult], out_dir: Path
    ) -> Path:
        index_path = out_dir / "00_INDEX.md"
        lines = [
            f"# Chat Upload Index: {source_file.name}",
            "",
            f"The original file `{source_file.name}` was sliced into **{len(chunks)} parts** "
            "so that each document stays comfortably below AI chat context and file upload limits (max 10 documents per chat session).",
            "",
            "## Documents in this folder",
            "",
            "| # | File | Size | Lines | Coverage / Description |",
            "|---|---|---|---|---|",
        ]

        for c in chunks:
            kb = c.byte_size / 1024
            lines.append(
                f"| **Part {c.chunk_index:02d}** | [`{c.filename}`]({c.filename}) | {kb:.1f} KB | {c.line_count:,} | {c.description} |"
            )

        lines.extend([
            "",
            "## How to use with AI Chat",
            "1. Select all files in this folder (or drag and drop them).",
            f"2. You can upload all {len(chunks)} files at once into your chat (as the limit is up to 10 documents).",
            "3. Ask the AI assistant to analyze, compare, or explain any namespace, class, or relationship across these files.",
        ])

        index_path.write_text("\n".join(lines), encoding="utf-8")
        return index_path

    @staticmethod
    def _safe_slug(text: str) -> str:
        cleaned = re.sub(r"[^\w\-.]", "_", text).strip("_")
        return cleaned[:30] if cleaned else "section"
