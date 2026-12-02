from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from app.plugins.quick_tools.manager import QuickToolsManager


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.plugins.quick_tools.cli",
        description="Quick Tools CLI: Run and manage custom executables and utilities, including MermaidDiagramExporter.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    list_p = subparsers.add_parser("list", help="List all configured quick tools")
    list_p.add_argument("--category", help="Filter by category")

    # run
    run_p = subparsers.add_parser(
        "run",
        help="Run a configured quick tool by name or ID (or 'mermaid')",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Launch MermaidDiagramExporter Avalonia GUI:
  python -m app.plugins.quick_tools.cli run mermaid --gui

  # Run Mermaid CLI to export C# diagrams:
  python -m app.plugins.quick_tools.cli run mermaid "E:\\Games\\UnityGames\\TowerDefence" --format md

  # Run generic configured tool:
  python -m app.plugins.quick_tools.cli run my_tool --some-arg
""",
    )
    run_p.add_argument("tool", help="Tool ID, name, or 'mermaid'")
    run_p.add_argument("--gui", action="store_true", help="Launch GUI version of the tool if supported")
    run_p.add_argument(
        "tool_args",
        nargs=argparse.REMAINDER,
        help="Arguments forwarded to the tool",
    )

    # add
    add_p = subparsers.add_parser("add", help="Add a new custom tool")
    add_p.add_argument("--name", required=True, help="Display name for the tool")
    add_p.add_argument("--target", required=True, help="Target executable (.exe), script (.py), or path")
    add_p.add_argument("--desc", default="", help="Description")
    add_p.add_argument("--category", default="Custom", help="Category name")
    add_p.add_argument("--working-dir", default="", help="Working directory for execution")
    add_p.add_argument("--args", default="", help="Default arguments string")
    add_p.add_argument("--mode", choices=["gui", "console", "both"], default="gui", help="Launch mode")

    # remove
    rm_p = subparsers.add_parser("remove", help="Remove a tool by ID or name")
    rm_p.add_argument("tool", help="Tool ID or name")

    return parser


def run_mermaid(manager: QuickToolsManager, is_gui: bool, forwarded_args: List[str]) -> int:
    tool = manager.get_tool("mermaid_diagram_exporter")
    if tool is None:
        print("Error: MermaidDiagramExporter tool not found in quick tools registry.", file=sys.stderr)
        return 1

    clean_args = [a for a in forwarded_args if a != "--"]

    if is_gui:
        print(f"Launching Mermaid Diagram Exporter GUI...")
        try:
            manager.launch_tool(tool, for_gui=True, extra_args=clean_args, detached=True)
            print("Avalonia GUI process started.")
            return 0
        except Exception as exc:
            print(f"Failed to launch Mermaid GUI: {exc}", file=sys.stderr)
            return 1
    else:
        cmd, args, cwd = manager.resolve_tool_invocation(tool, for_gui=False, extra_args=clean_args)
        full_cmd = [cmd] + args
        print(f"Executing: {' '.join(full_cmd)}")
        if cwd:
            print(f"Working directory: {cwd}")
        try:
            proc = subprocess.run(full_cmd, cwd=cwd or None)
            return proc.returncode
        except Exception as exc:
            print(f"Execution error: {exc}", file=sys.stderr)
            return 1


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manager = QuickToolsManager()

    if args.command == "list":
        tools = manager.load_tools()
        if args.category:
            tools = [t for t in tools if t.category.lower() == args.category.lower()]

        print(f"Configured Quick Tools ({len(tools)} total):")
        print("=" * 80)
        for t in tools:
            exists = "[EXISTS]" if t.target_exists() else "[MISSING]"
            print(f"- {t.name} ({t.id}) {exists}")
            print(f"    Category: {t.category} | Mode: {t.launch_mode} | Type: {t.tool_type}")
            print(f"    Target:   {t.target_path}")
            if t.description:
                print(f"    Desc:     {t.description}")
        print("=" * 80)
        return 0

    elif args.command == "run":
        target_name = args.tool.lower().strip()
        forwarded = list(args.tool_args or [])
        # Strip leading '--' if present
        if forwarded and forwarded[0] == "--":
            forwarded = forwarded[1:]

        if target_name in ("mermaid", "mermaid_diagram_exporter", "mermaiddiagramexporter"):
            return run_mermaid(manager, is_gui=args.gui, forwarded_args=forwarded)

        tool = manager.get_tool(args.tool)
        if tool is None:
            print(f"Error: Tool '{args.tool}' not found. Use 'list' to see available tools.", file=sys.stderr)
            return 1

        is_gui = args.gui or (tool.launch_mode == "gui")
        cmd, tool_args, cwd = manager.resolve_tool_invocation(tool, for_gui=is_gui, extra_args=forwarded)
        full_cmd = [cmd] + tool_args

        if is_gui:
            print(f"Launching '{tool.name}' (GUI mode)...")
            try:
                manager.launch_tool(tool, for_gui=True, extra_args=forwarded, detached=True)
                print("Process launched.")
                return 0
            except Exception as exc:
                print(f"Failed to launch tool: {exc}", file=sys.stderr)
                return 1
        else:
            print(f"Executing: {' '.join(full_cmd)}")
            try:
                proc = subprocess.run(full_cmd, cwd=cwd or None)
                return proc.returncode
            except Exception as exc:
                print(f"Execution failed: {exc}", file=sys.stderr)
                return 1

    elif args.command == "add":
        try:
            tool = manager.add_tool(
                name=args.name,
                target_path=args.target,
                description=args.desc,
                category=args.category,
                working_dir=args.working_dir,
                default_args=args.args,
                launch_mode=args.mode,
            )
            print(f"Added tool '{tool.name}' (ID: {tool.id}).")
            return 0
        except Exception as exc:
            print(f"Error adding tool: {exc}", file=sys.stderr)
            return 1

    elif args.command == "remove":
        tool = manager.get_tool(args.tool)
        if tool is None:
            print(f"Tool '{args.tool}' not found.", file=sys.stderr)
            return 1
        success = manager.delete_tool(tool.id)
        if success:
            print(f"Removed '{tool.name}' from Quick Tools.")
            return 0
        else:
            print(f"Failed to remove '{args.tool}'.", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
