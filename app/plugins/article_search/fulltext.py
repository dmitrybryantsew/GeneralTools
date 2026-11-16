"""Legal full-text resolver for Article Search.

Finds openly accessible copies of a paper (publisher OA, repository,
CyberLeninka, CORE, OpenAIRE, Unpaywall). It never contacts Sci-Hub or any
other paywall-bypass service and never downloads a full PDF: each candidate
URL is probed with a byte-range request and only the first bytes are read to
confirm it is a PDF.

If no legal OA copy exists, the resolver falls back to the DOI / publisher
page so the user can use a library subscription, interlibrary loan, or an
author-request copy.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Iterable

from . import search_core as core

PDF_MAGIC = b"%PDF"

STATUS_DIRECT = "direct PDF"
STATUS_OA_PAGE = "OA copy (page)"
STATUS_PUBLISHER = "DOI / publisher page"
STATUS_NONE = "no link"
STATUS_ERROR = "lookup failed"

_SKIP_HOSTS = ("doi.org", "dx.doi.org", "namespace.openaire.eu", "openaire.eu/schema", "lens.org", "doaj.org/article")

# Sources whose URL is known to be an HTML landing page, not a PDF. They are
# kept as a legal OA fallback but are never sent through ``probe_pdf``.
_PAGE_SOURCES = ("Unpaywall (OA page)", "OpenAIRE (OA page)", "OA landing page")


def _short_config(config: core.SearchConfig) -> core.SearchConfig:
    return core.SearchConfig(
        email=config.email,
        openalex_api_key=config.openalex_api_key,
        core_api_key=config.core_api_key,
        timeout=min(config.timeout, 15.0),
        retries=1,
        pause=0.0,
        user_agent=config.user_agent,
    )


@dataclass
class _ResolverState:
    """Batch-level circuit breaker for flaky remote OA resolvers.

    CORE regularly answers 429 without an API key, and OpenAIRE can stall.
    Two consecutive failures disable a resolver for the rest of the batch so
    one broken endpoint does not multiply the runtime by the number of papers.
    """

    threshold: int = 2
    failures: dict[str, int] = field(default_factory=dict)
    disabled: set[str] = field(default_factory=set)

    def is_disabled(self, name: str) -> bool:
        return name in self.disabled

    def ok(self, name: str) -> None:
        self.failures[name] = 0

    def fail(self, name: str, reason: str = "") -> bool:
        """Record a failure; return True if this call disabled the resolver."""
        self.failures[name] = self.failures.get(name, 0) + 1
        if self.failures[name] >= self.threshold and name not in self.disabled:
            self.disabled.add(name)
            return True
        return False

    def report(self) -> str:
        return ", ".join(sorted(self.disabled)) if self.disabled else "none"


def probe_pdf(url: str, config: core.SearchConfig) -> tuple[bool, str]:
    """Read at most 16 bytes of a URL to check whether it really is a PDF.

    Returns ``(is_pdf, final_url)``. A PDF signature is authoritative; a bare
    ``application/pdf`` content type is only trusted when the first bytes are
    not an HTML/JSON error page (some proxies mislabel their error responses).
    """
    if not url or not url.startswith(("http://", "https://")):
        return False, url
    headers = {
        "User-Agent": config.user_agent,
        "Accept": "application/pdf,application/octet-stream,*/*",
        "Range": "bytes=0-15",
    }
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=min(config.timeout, 15.0)) as response:
            head = response.read(16)
            content_type = (response.headers.get("Content-Type") or "").lower()
            final_url = response.geturl()
        stripped = head.lstrip()
        looks_like_markup = stripped.startswith((b"<", b"{", b"[", b"<!", b"<?xml"))
        is_pdf = head.startswith(PDF_MAGIC) or ("application/pdf" in content_type and not looks_like_markup)
        return is_pdf, final_url
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        return False, url


def _looks_like_pdf_url(url: str) -> bool:
    lowered = url.lower()
    return (
        ".pdf" in lowered
        or "/pdf" in lowered
        or "/viewfile/" in lowered
        or "/download/" in lowered
        or "core.ac.uk/download" in lowered
    )


def _http_strings(value: object) -> Iterable[str]:
    """Yield every http(s) string found anywhere in a decoded JSON payload."""
    if isinstance(value, str):
        if value.startswith(("http://", "https://")):
            yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _http_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _http_strings(item)


def _usable_url(url: str) -> bool:
    lowered = url.lower()
    return not any(host in lowered for host in _SKIP_HOSTS)


def _cyberleninka_candidates(article: core.Article, config: core.SearchConfig) -> list[tuple[str, str]]:
    page = article.url or ""
    if "cyberleninka.ru/article/n/" not in page:
        return []
    candidates: list[tuple[str, str]] = []
    pdf_url = page.rstrip("/") + "/pdf"
    candidates.append((pdf_url, "CyberLeninka (OA)"))
    # The article page also carries citation_doi / citation_pdf_url metadata.
    if not article.doi:
        try:
            request = urllib.request.Request(page, headers={"User-Agent": config.user_agent})
            with urllib.request.urlopen(request, timeout=min(config.timeout, 15.0)) as response:
                html = response.read(200000).decode("utf-8", "replace")
            doi_match = re.search(r'name=["\']citation_doi["\'][^>]+content=["\']([^"\']+)', html, re.I)
            if doi_match:
                article.doi = core.clean_doi(doi_match.group(1))
            pdf_match = re.search(r'name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)', html, re.I)
            if pdf_match and pdf_match.group(1) not in [u for u, _ in candidates]:
                candidates.insert(0, (pdf_match.group(1), "CyberLeninka (OA)"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
            pass
    return candidates


def _unpaywall_candidates(article: core.Article, config: core.SearchConfig) -> list[tuple[str, str]]:
    if not article.doi or not config.email:
        return []
    result = core.check_unpaywall(article.doi, config)
    if result.get("error"):
        # A missing email / "not OA" is not a broken endpoint, but an HTTP
        # error is: let the batch-level circuit breaker see it.
        if result["error"].startswith("HTTP "):
            raise core.ProviderError(result["error"])
        return []
    if not result.get("is_oa"):
        return []
    urls = [
        result.get("pdf_url") or "",
        result.get("oa_url") or "",
        result.get("landing_page") or "",
    ]
    candidates: list[tuple[str, str]] = []
    for url in dict.fromkeys(u for u in urls if u):
        if not _usable_url(url):
            # Unpaywall often reports an OA location as a DOI link (e.g. an
            # SSRN preprint). Keep it as a page, do not probe it as a PDF.
            if "doi.org/" in url.lower():
                candidates.append((url, "Unpaywall (OA page)"))
            continue
        candidates.append((url, "Unpaywall"))
    return candidates


def _core_candidates(article: core.Article, config: core.SearchConfig) -> list[tuple[str, str]]:
    if not article.doi:
        return []
    url = "https://api.core.ac.uk/v3/search/works?q=" + urllib.parse.quote('doi:"' + article.doi + '"') + "&limit=3"
    headers = {"Authorization": "Bearer " + config.core_api_key} if config.core_api_key else {}
    payload = core._request_json(url, config, headers=headers or None)
    candidates: list[tuple[str, str]] = []
    for item in payload.get("results") or []:
        if core.clean_doi(item.get("doi")) and core.clean_doi(item.get("doi")) != article.doi.lower():
            continue
        for value in [item.get("downloadUrl") or ""] + list(item.get("sourceFulltextUrls") or []):
            if isinstance(value, str) and value and _usable_url(value):
                candidates.append((value, "CORE (OA repository)"))
    return list(dict.fromkeys(candidates))


def _openaire_candidates(article: core.Article, config: core.SearchConfig) -> list[tuple[str, str]]:
    if not article.doi:
        return []
    url = (
        "https://api.openaire.eu/search/publications?doi="
        + urllib.parse.quote(article.doi)
        + "&format=json"
    )
    payload = core._request_json(url, config)
    candidates: list[tuple[str, str]] = []
    for raw in _http_strings(payload):
        if _usable_url(raw) and _looks_like_pdf_url(raw):
            candidates.append((raw, "OpenAIRE (OA repository)"))
    # Prefer explicit PDF / download links over other URLs.
    candidates.sort(key=lambda pair: (0 if ".pdf" in pair[0].lower() else 1, len(pair[0])))
    return list(dict.fromkeys(candidates))[:4]


def resolve_article(
    article: core.Article,
    config: core.SearchConfig | None = None,
    *,
    progress: Callable[[str], None] | None = None,
    check_remote_sources: bool = True,
    state: _ResolverState | None = None,
) -> core.Article:
    """Set ``fulltext_*`` fields on one article. Returns the same object."""
    config = _short_config(config or core.SearchConfig())
    log = progress or (lambda _message: None)
    # A re-resolution starts from a clean slate (no stale links/statuses).
    article.fulltext_url = ""
    article.fulltext_source = ""
    article.fulltext_status = ""
    tried: list[tuple[str, str]] = []

    # 1. CyberLeninka (legal OA; its article pages expose citation_pdf_url).
    # Tried first so a re-resolution of an already-resolved report keeps the
    # correct provenance instead of relabelling it "indexed OA link".
    tried.extend(_cyberleninka_candidates(article, config))

    # 2. Links already harvested from Crossref / OpenAlex / CORE.
    if article.pdf_url:
        tried.append((article.pdf_url, "indexed OA link"))

    # 3-5. Remote legal OA resolvers (only when there is a DOI).
    if check_remote_sources and article.doi:
        for name, resolver in (
            ("Unpaywall", _unpaywall_candidates),
            ("CORE", _core_candidates),
            ("OpenAIRE", _openaire_candidates),
        ):
            if state and state.is_disabled(name):
                continue
            try:
                found = resolver(article, config)
            except core.ProviderError as exc:
                if state and state.fail(name, str(exc)):
                    log(f"    disabling {name} for this batch ({exc})")
                found = []
            else:
                if state:
                    state.ok(name)
            tried.extend(found)

    seen: set[str] = set()
    pages: list[tuple[str, str]] = []
    for url, source in tried:
        if not url or url in seen:
            continue
        seen.add(url)
        if source in _PAGE_SOURCES:
            pages.append((url, source))
            continue
        log(f"    probe {source}: {url[:95]}")
        is_pdf, final_url = probe_pdf(url, config)
        if is_pdf:
            article.fulltext_url = final_url
            article.fulltext_source = source
            article.fulltext_status = STATUS_DIRECT
            # Deliberately do NOT write into ``pdf_url``: that field records
            # what the metadata indexes returned. Overwriting it would make a
            # second resolution lose the provenance of the found PDF.
            article.is_oa = True
            return article

    # No verified PDF. Fall back to an OA page, then DOI / publisher page.
    page_candidate = (
        next(iter(pages), None)
        or next(((url, source) for url, source in tried if source in ("Unpaywall", "CORE (OA repository)") and url), None)
    )
    if page_candidate:
        oa_page, oa_source = page_candidate
        article.fulltext_url = oa_page
        article.fulltext_source = oa_source.removesuffix(" (OA page)") or "OA landing page"
        article.fulltext_status = STATUS_OA_PAGE
    elif article.doi_url or article.url:
        article.fulltext_url = article.doi_url or article.url
        article.fulltext_source = "publisher / DOI"
        article.fulltext_status = STATUS_PUBLISHER
    else:
        article.fulltext_status = STATUS_NONE
    return article


def resolve_many(
    articles: Iterable[core.Article],
    config: core.SearchConfig | None = None,
    *,
    max_items: int = 15,
    only_high: bool = True,
    progress: Callable[[str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
    pause: float = 0.6,
) -> list[core.Article]:
    """Resolve legal full texts for the most relevant articles."""
    config = _short_config(config or core.SearchConfig())
    log = progress or (lambda _message: None)
    state = _ResolverState()
    candidates = [a for a in articles if (a.relevance == "High" or not only_high)]
    candidates.sort(key=lambda a: (a.relevance_rank, -a.score))
    selected = candidates[:max_items]
    for index, article in enumerate(selected, 1):
        if cancel and cancel():
            break
        log(f"[{index}/{len(selected)}] {article.title[:85]}")
        try:
            resolve_article(article, config, progress=log, state=state)
        except Exception as exc:  # noqa: BLE001 - keep the batch going
            article.fulltext_status = STATUS_ERROR
            article.fulltext_source = f"{type(exc).__name__}: {exc}"
            log(f"    {article.fulltext_source}")
        time.sleep(max(0.0, pause))
    if state.disabled:
        log("Disabled resolvers (repeated failures): " + state.report())
    return selected


def summary(resolved: list[core.Article]) -> str:
    counts: dict[str, int] = {}
    for article in resolved:
        counts[article.fulltext_status] = counts.get(article.fulltext_status, 0) + 1
    parts = [f"{status}: {count}" for status, count in sorted(counts.items())]
    return f"{len(resolved)} checked | " + " | ".join(parts)


def reading_list(report: core.SearchReport) -> str:
    """Markdown reading list of verified legal full texts."""
    lines = [
        "# Legal full-text reading list",
        "",
        "Only openly accessible copies (publisher OA, repositories, CyberLeninka, "
        "CORE, OpenAIRE, Unpaywall) are listed. For `DOI / publisher page` items use "
        "a library subscription, interlibrary loan, or an author-request copy.",
        "",
        "| # | Status | Year | Title | Link | Source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for index, article in enumerate(report.articles, 1):
        if not article.fulltext_status:
            continue
        link = article.fulltext_url or article.doi_url or article.url
        link_text = f"[open]({link})" if link else "—"
        title = article.title.replace("|", "/")
        lines.append(
            f"| {index} | {article.fulltext_status} | {article.year or '—'} | {title} | {link_text} | {article.fulltext_source or '—'} |"
        )
    lines += ["", "Generated by `app.plugins.article_search.fulltext`.", ""]
    return "\n".join(lines)
