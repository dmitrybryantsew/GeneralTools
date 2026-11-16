"""Headless CLI for the Article Search tool.

Examples (run from the repository root):

    .venv\\Scripts\\python.exe -m app.plugins.article_search.cli --preset silver_thiocyanate --limit 10
    .venv\\Scripts\\python.exe -m app.plugins.article_search.cli -q "silver thiocyanate plating" -q "роданистый электролит" --format md --output output/report.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from app.plugins.article_search import search_core as core
else:
    from . import search_core as core


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="article_search",
        description="Search open scholarly metadata (Crossref / OpenAlex / CyberLeninka / CORE / arXiv).",
    )
    parser.add_argument("-q", "--query", action="append", default=[], help="Search query; repeat for RU/EN variants.")
    parser.add_argument("--keywords", default="", help="Synonym groups: 'silver|серебр;thiocyanate|роданист:2'.")
    parser.add_argument("--preset", default="", help="Load a built-in topic preset (see --list-presets).")
    parser.add_argument("--list-presets", action="store_true", help="List built-in topic presets and exit.")
    parser.add_argument("--sources", default=",".join(core.DEFAULT_SOURCES), help="Comma-separated sources to query.")
    parser.add_argument("--limit", type=int, default=10, help="Max raw hits per source per query.")
    parser.add_argument("--min-score", type=float, default=0.0, help="Hide results below this relevance score.")
    parser.add_argument("--email", default="", help="Contact email for polite API pools and Unpaywall.")
    parser.add_argument("--openalex-key", default="", help="Optional OpenAlex API key.")
    parser.add_argument("--core-key", default="", help="Optional CORE API key.")
    parser.add_argument("--pause", type=float, default=1.1, help="Seconds between requests.")
    parser.add_argument("--timeout", type=float, default=25.0, help="Per-request timeout.")
    parser.add_argument("--retries", type=int, default=3, help="Retries on 429/5xx.")
    parser.add_argument("--format", choices=("table", "json", "csv", "md"), default="table", help="Console output format.")
    parser.add_argument(
        "--output", action="append", default=[],
        help="Save a report to this path (repeatable; format is taken from the extension).",
    )
    parser.add_argument("--max-rows", type=int, default=25, help="Rows shown in console table.")
    parser.add_argument(
        "--resolve", type=int, default=0, metavar="N",
        help="Resolve legal open-access full texts for the top N High-relevance results.",
    )
    parser.add_argument("--resolve-all", action="store_true", help="With --resolve, include Medium/Low results too.")
    parser.add_argument("--reading-list", default="", help="Write a Markdown legal full-text reading list here.")
    parser.add_argument(
        "--from-json", default="",
        help="Load a previously exported JSON report instead of querying providers again.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.list_presets:
        for key, preset in core.TOPIC_PRESETS.items():
            print(f"{key}: {preset['label']} ({len(preset['queries'])} queries)")
        return 0

    if args.from_json:
        import json
        source_path = Path(args.from_json)
        if not source_path.is_file():
            print(f"Report not found: {source_path}", file=sys.stderr)
            return 2
        try:
            report = core.report_from_dict(json.loads(source_path.read_text(encoding="utf-8")))
        except (ValueError, OSError, TypeError) as exc:
            print(f"Could not read report: {exc}", file=sys.stderr)
            return 2
        print(f"Loaded {len(report.articles)} records from {source_path}", file=sys.stderr)
        if args.keywords:
            groups = core.parse_keyword_groups(args.keywords)
            report.keyword_groups = groups
            for article in report.articles:
                core.score_article(article, groups, report.queries)
            report.articles.sort(key=lambda a: (a.relevance_rank, -a.score, -(a.year or 0), a.title.lower()))
    else:
        queries = list(args.query)
        keywords = args.keywords
        if args.preset:
            preset = core.TOPIC_PRESETS.get(args.preset)
            if not preset:
                print(f"Unknown preset '{args.preset}'. Available: {', '.join(core.TOPIC_PRESETS)}", file=sys.stderr)
                return 2
            queries = queries + list(preset["queries"])
            keywords = keywords or str(preset["keywords"])

        if not queries:
            print("No queries given. Use --query, --preset, --from-json, or --list-presets.", file=sys.stderr)
            return 2

        sources = [s.strip() for s in args.sources.split(",") if s.strip()]
        unknown = [s for s in sources if s not in core.PROVIDERS]
        if unknown:
            print(f"Unknown sources: {', '.join(unknown)}. Available: {', '.join(core.PROVIDERS)}", file=sys.stderr)
            return 2

        config = core.SearchConfig(
            email=args.email.strip(),
            openalex_api_key=args.openalex_key.strip(),
            core_api_key=args.core_key.strip(),
            timeout=args.timeout,
            retries=args.retries,
            pause=args.pause,
        )
        groups = core.parse_keyword_groups(keywords)

        try:
            report = core.run_search(
                queries,
                groups,
                sources,
                args.limit,
                config,
                progress=lambda message: print(message, file=sys.stderr, flush=True),
            )
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    if args.min_score > 0:
        report.articles = [a for a in report.articles if a.score >= args.min_score]

    if args.resolve > 0:
        if __package__ in (None, ""):
            from app.plugins.article_search import fulltext
        else:
            from . import fulltext
        resolver_config = core.SearchConfig(
            email=args.email.strip(),
            core_api_key=args.core_key.strip(),
            timeout=15.0,
            retries=1,
        )
        resolved = fulltext.resolve_many(
            report.articles,
            resolver_config,
            max_items=args.resolve,
            only_high=not args.resolve_all,
            progress=lambda message: print(message, file=sys.stderr, flush=True),
            pause=min(args.pause, 0.8),
        )
        print("Full text: " + fulltext.summary(resolved))
        if args.reading_list:
            list_path = Path(args.reading_list)
            list_path.parent.mkdir(parents=True, exist_ok=True)
            list_path.write_text(fulltext.reading_list(report), encoding="utf-8")
            print(f"Reading list saved: {list_path}")

    print()
    print(f"Sources: " + ", ".join(
        f"{core.SOURCE_LABELS.get(p.name, p.name)} {'OK' if p.ok else 'FAILED'} ({p.count} hits"
        + (f", {p.error}" if p.error else "") + ")"
        for p in report.providers
    ))
    print(f"Queries: {len(report.queries)} | unique results after dedupe/ranking: {len(report.articles)}")
    print()

    if args.format == "table":
        print(core.format_table(report, args.max_rows))
    elif args.format == "json":
        import json
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    elif args.format == "csv":
        import io
        buffer = io.StringIO()
        import csv
        writer = csv.DictWriter(buffer, fieldnames=core.CSV_COLUMNS)
        writer.writeheader()
        for index, article in enumerate(report.articles, 1):
            writer.writerow(core._csv_row(index, article))
        print(buffer.getvalue())
    else:
        lines = [f"# Search: {', '.join(report.queries)}", ""]
        for index, article in enumerate(report.articles, 1):
            link = article.doi_url or article.url
            lines.append(
                f"{index}. [{article.score}] {article.title} ({article.year or '—'}) "
                f"— {', '.join(sorted(article.sources))} — {link}"
            )
        print("\n".join(lines))

    for output in args.output:
        path = Path(output)
        suffix = path.suffix.lower().lstrip(".")
        fmt = {"csv": "csv", "json": "json", "md": "md", "markdown": "md"}.get(suffix, "md")
        saved = core.export_report(report, path, fmt)
        print(f"\nReport saved: {saved}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
