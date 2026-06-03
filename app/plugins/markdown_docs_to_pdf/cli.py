from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.plugins.markdown_docs_to_pdf.converter import (
    convert_markdown_folder,
    default_output_root,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Convert every Markdown file in a folder into PDFs under "
            "output/GeneratedPDFFromMD/<project>/."
        )
    )
    parser.add_argument("source_dir", help="Folder that contains Markdown files")
    parser.add_argument(
        "--project-name",
        help="Optional output project folder name override",
    )
    parser.add_argument(
        "--output-root",
        default=str(default_output_root()),
        help="Optional output root override",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        result = convert_markdown_folder(
            Path(args.source_dir),
            output_root=Path(args.output_root),
            project_name=args.project_name,
        )
    except Exception as exc:
        print(f"Conversion failed: {exc}", file=sys.stderr)
        return 1

    print(f"Source: {result.source_dir}")
    print(f"Output: {result.output_dir}")
    print(f"Generated PDFs: {len(result.generated_files)}")

    if result.errors:
        print(f"Failed Files: {len(result.errors)}", file=sys.stderr)
        for item in result.errors:
            print(f"- {item.source_path}: {item.message}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
