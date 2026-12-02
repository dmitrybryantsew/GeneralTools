from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.plugins.quick_access.manager import QuickAccessManager


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.plugins.quick_access.cli",
        description="Quick Access CLI: Manage and open bookmarked folders and subfolders.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    list_p = subparsers.add_parser("list", help="List all quick access folders")
    list_p.add_argument("--group", help="Filter by group name")

    # add
    add_p = subparsers.add_parser("add", help="Add a folder to quick access")
    add_p.add_argument("path", help="Path to folder to bookmark")
    add_p.add_argument("--name", help="Custom display name (defaults to folder name)")
    add_p.add_argument("--group", help="Group/category name")
    add_p.add_argument(
        "--subfolders",
        action="store_true",
        help="Also discover and add subfolders into quick access",
    )
    add_p.add_argument(
        "--depth",
        type=int,
        default=1,
        help="Depth of subfolder discovery (default: 1)",
    )
    add_p.add_argument(
        "--include-hidden",
        action="store_true",
        help="Do not ignore hidden/build directories like .git or node_modules",
    )

    # remove
    rm_p = subparsers.add_parser("remove", help="Remove a folder by name, id, or path")
    rm_p.add_argument("target", help="Folder ID, exact display name, or path")
    rm_p.add_argument(
        "--no-subfolders",
        action="store_true",
        help="Keep subfolders when removing a root folder",
    )

    # open
    open_p = subparsers.add_parser("open", help="Open a folder in Windows Explorer")
    open_p.add_argument("target", help="Folder ID, exact display name, or path")
    open_p.add_argument(
        "--terminal",
        action="store_true",
        help="Open in terminal / PowerShell instead of Explorer",
    )

    # rescan
    rescan_p = subparsers.add_parser("rescan", help="Rescan subfolders for an existing folder")
    rescan_p.add_argument("target", help="Folder ID, display name, or path")
    rescan_p.add_argument("--depth", type=int, default=1, help="Subfolder depth (default: 1)")

    # split (cut large file for chat)
    split_p = subparsers.add_parser(
        "split",
        help="Cut/split a large file (e.g. Mermaid diagram or doc) into chat-friendly chunks (max 10 docs)",
    )
    split_p.add_argument("file", help="Path to large file to split")
    split_p.add_argument("-o", "--output", help="Output directory for chunks (default: <file>_chat_chunks)")
    split_p.add_argument("--max-chunks", type=int, default=8, help="Max chunks (2-10, default: 8)")
    split_p.add_argument(
        "--mode",
        choices=["auto", "mermaid", "markdown", "lines"],
        default="auto",
        help="Splitting mode (default: auto)",
    )
    split_p.add_argument("--open", action="store_true", help="Open chunks folder in Explorer when done")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manager = QuickAccessManager()

    if args.command == "list":
        folders = manager.load_folders()
        if args.group:
            folders = [f for f in folders if f.group.lower() == args.group.lower()]

        if not folders:
            print("No quick access folders found.")
            return 0

        print(f"Total folders: {len(folders)}")
        print("-" * 75)
        for f in folders:
            status = " [EXISTS]" if f.exists() else " [NOT FOUND]"
            kind = " (Subfolder)" if f.is_subfolder else " (Root)"
            print(f"- {f.name}{kind}{status}")
            print(f"    Path:  {f.path}")
            print(f"    ID:    {f.id} | Group: {f.group}")
        print("-" * 75)
        return 0

    elif args.command == "add":
        target = Path(args.path)
        if not target.exists():
            print(f"Error: Folder does not exist: {target}", file=sys.stderr)
            return 1

        created = manager.add_folder(
            target_path=target,
            name=args.name,
            include_subfolders=args.subfolders,
            max_depth=args.depth,
            ignore_hidden=not args.include_hidden,
            group=args.group,
        )
        print(f"Added {len(created)} folder(s) to Quick Access:")
        for f in created:
            kind = "Subfolder" if f.is_subfolder else "Root"
            print(f"  + [{kind}] {f.name} -> {f.path}")
        return 0

    elif args.command == "remove":
        folders = manager.load_folders()
        target = None
        for f in folders:
            if (
                f.id == args.target
                or f.name.lower() == args.target.lower()
                or Path(f.path).resolve() == Path(args.target).resolve()
            ):
                target = f
                break

        if target is None:
            print(f"Folder not found: {args.target}", file=sys.stderr)
            return 1

        delete_subs = not args.no_subfolders
        success = manager.delete_folder(target.id, delete_subfolders=delete_subs)
        if success:
            print(f"Removed '{target.name}' ({target.path}) from Quick Access.")
            return 0
        else:
            print(f"Failed to remove '{args.target}'.", file=sys.stderr)
            return 1

    elif args.command == "open":
        folders = manager.load_folders()
        target_path: Path | None = None
        for f in folders:
            if (
                f.id == args.target
                or f.name.lower() == args.target.lower()
                or Path(f.path).resolve() == Path(args.target).resolve()
            ):
                target_path = Path(f.path)
                break

        if target_path is None:
            direct_candidate = Path(args.target)
            if direct_candidate.exists():
                target_path = direct_candidate

        if target_path is None or not target_path.exists():
            print(f"Error: Could not find or resolve target folder '{args.target}'.", file=sys.stderr)
            return 1

        if args.terminal:
            print(f"Opening terminal in: {target_path}")
            success = QuickAccessManager.open_in_terminal(target_path)
        else:
            print(f"Opening explorer for: {target_path}")
            success = QuickAccessManager.open_in_explorer(target_path)

        return 0 if success else 1

    elif args.command == "rescan":
        folders = manager.load_folders()
        target = None
        for f in folders:
            if (
                f.id == args.target
                or f.name.lower() == args.target.lower()
                or Path(f.path).resolve() == Path(args.target).resolve()
            ):
                target = f
                break

        if target is None:
            print(f"Error: Folder '{args.target}' not found.", file=sys.stderr)
            return 1

        created = manager.rescan_subfolders(target.id, max_depth=args.depth)
        print(f"Rescanned '{target.name}'. Discovered/updated {len(created)} folder(s).")
        return 0

    elif args.command == "split":
        from app.plugins.quick_access.file_splitter import FileSplitter

        file_path = Path(args.file)
        if not file_path.exists() or not file_path.is_file():
            print(f"Error: Target file not found: {args.file}", file=sys.stderr)
            return 1

        try:
            summary = FileSplitter.split_file(
                source_path=file_path,
                output_dir=args.output,
                max_chunks=args.max_chunks,
                mode=args.mode,
                create_index=True,
            )
            print(f"Successfully sliced '{summary.source_file.name}' into {len(summary.chunks)} chunks:")
            print(f"Output folder: {summary.output_dir}")
            print("-" * 75)
            for c in summary.chunks:
                print(f"  Part {c.chunk_index:02d}: {c.filename} ({c.line_count:,} lines, {c.byte_size / 1024:.1f} KB)")
                print(f"          {c.description}")
            if summary.index_file:
                print(f"  Index:   {summary.index_file.name}")
            print("-" * 75)
            print(f"Total size: {summary.total_source_bytes / 1024:.1f} KB across {summary.total_source_lines:,} lines.")

            if args.open:
                QuickAccessManager.open_in_explorer(summary.output_dir)

            return 0
        except Exception as exc:
            print(f"Error splitting file: {exc}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
