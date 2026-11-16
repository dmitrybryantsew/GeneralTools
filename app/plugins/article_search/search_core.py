"""Pure-stdlib literature search engine used by the Article Search plugin.

Only public, legal metadata services are queried:

* Crossref        - DOI registry / bibliographic metadata
* OpenAlex        - metadata, citation counts, open-access locations
* CyberLeninka    - Russian-language open-access articles (unofficial JSON endpoint)
* CORE            - open-access repository full texts
* arXiv           - preprints

The tool deliberately does NOT contact Sci-Hub or any other paywall-bypass
service. It returns DOI / publisher pages plus links to legal open-access
copies. Nothing in this module requires third-party Python packages.
"""

from __future__ import annotations

import csv
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Sequence

USER_AGENT = "GeneralTools-ArticleSearch/1.0 (academic metadata search)"

SOURCE_LABELS = {
    "crossref": "Crossref",
    "openalex": "OpenAlex",
    "cyberleninka": "CyberLeninka (RU, unofficial API)",
    "core": "CORE (OA full texts)",
    "arxiv": "arXiv",
}

ALL_SOURCES = tuple(SOURCE_LABELS)
DEFAULT_SOURCES = ("crossref", "openalex", "cyberleninka", "core")

RETRY_STATUS = (429, 500, 502, 503, 504)

TOPIC_PRESETS: dict[str, dict[str, str | list[str]]] = {
    "silver_thiocyanate": {
        "label": "Блестящее серебрение на роданистом электролите",
        "queries": [
            "роданистый электролит серебрения",
            "блескообразующие добавки серебрение",
            "дицианоаргентатный роданистый электролит",
            "серебрение режимы температура состав электролита",
            "thiocyanate silver plating brightener",
            "silver electrodeposition thiocyanate electrolyte",
            "dicyanoargentate thiocyanate electrolyte silver",
            "mirror bright silver plating bath additives temperature",
        ],
        "keywords": (
            "silver|серебр|серебрян|argentate|аргентат;"
            "thiocyanate|роданист|тиоцианат|роданид|SCN|thiocyanide;"
            "bright|блеск|блестящ|mirror|зеркальн;"
            "electrolyte|электролит|bath|ванна|electrodeposition|электроосаждени;"
            "additive|добавк|brightener|блескообраз|composition|состав;"
            "temperature|температур|режим|current density|плотность тока|mode"
        ),
    },
}


class ProviderError(RuntimeError):
    """A single metadata provider failed for one query."""


@dataclass
class SearchConfig:
    email: str = ""                    # polite-pool contact + Unpaywall
    openalex_api_key: str = ""         # optional, avoids the shared free budget
    core_api_key: str = ""             # optional, raises CORE rate limits
    timeout: float = 25.0
    retries: int = 3
    pause: float = 1.1                 # seconds between HTTP requests
    user_agent: str = USER_AGENT


@dataclass(frozen=True)
class KeywordGroup:
    label: str
    terms: tuple[str, ...]
    weight: float = 1.0


@dataclass
class Article:
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    journal: str = ""
    doi: str = ""
    url: str = ""
    pdf_url: str = ""
    abstract: str = ""
    language: str = ""
    cited_by: int = 0
    is_oa: bool | None = None
    fulltext_url: str = ""
    fulltext_source: str = ""
    fulltext_status: str = ""
    sources: set[str] = field(default_factory=set)
    queries: set[str] = field(default_factory=set)
    score: float = 0.0
    coverage: float = 0.0
    core_coverage: float = 0.0
    context_title_hits: int = 0
    matched: list[str] = field(default_factory=list)

    @property
    def relevance(self) -> str:
        # The first two keyword groups are treated as the core topic
        # (e.g. "silver" + "thiocyanate"). High also needs a contextual
        # term (electrolyte / additive / bright / temperature) in the title.
        if (
            self.core_coverage >= 0.999
            and self.coverage >= 0.5
            and self.context_title_hits >= 1
        ):
            return "High"
        if self.core_coverage >= 0.5 or self.coverage >= 0.5:
            return "Medium"
        return "Low"

    @property
    def relevance_rank(self) -> int:
        return {"High": 0, "Medium": 1, "Low": 2}[self.relevance]

    @property
    def doi_url(self) -> str:
        return "https://doi.org/" + self.doi if self.doi else ""

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "journal": self.journal,
            "doi": self.doi,
            "doi_url": self.doi_url,
            "url": self.url,
            "pdf_url": self.pdf_url,
            "abstract": self.abstract,
            "language": self.language,
            "cited_by": self.cited_by,
            "is_oa": self.is_oa,
            "fulltext_url": self.fulltext_url,
            "fulltext_source": self.fulltext_source,
            "fulltext_status": self.fulltext_status,
            "sources": sorted(self.sources),
            "queries": sorted(self.queries),
            "score": round(self.score, 2),
            "coverage": round(self.coverage, 2),
            "core_coverage": round(self.core_coverage, 2),
            "context_title_hits": self.context_title_hits,
            "relevance": self.relevance,
            "matched": list(self.matched),
        }


@dataclass
class ProviderStatus:
    name: str
    ok: bool
    count: int
    error: str = ""
    seconds: float = 0.0


@dataclass
class SearchReport:
    queries: list[str]
    keyword_groups: list[KeywordGroup]
    articles: list[Article]
    providers: list[ProviderStatus]
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> dict:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "queries": self.queries,
            "keyword_groups": [
                {"label": g.label, "terms": list(g.terms), "weight": g.weight}
                for g in self.keyword_groups
            ],
            "providers": [
                {
                    "name": p.name,
                    "ok": p.ok,
                    "count": p.count,
                    "error": p.error,
                    "seconds": round(p.seconds, 2),
                }
                for p in self.providers
            ],
            "articles": [a.to_dict() for a in self.articles],
        }


def report_from_dict(data: dict) -> SearchReport:
    """Rebuild a SearchReport from an exported JSON report.

    Lets the CLI / GUI resolve full texts or re-export an earlier search
    without hitting Crossref, OpenAlex, CyberLeninka and CORE again.
    Unknown / missing fields fall back to the dataclass defaults.
    """
    articles: list[Article] = []
    for item in data.get("articles") or []:
        if not isinstance(item, dict):
            continue
        articles.append(
            Article(
                title=str(item.get("title") or ""),
                authors=[str(a) for a in (item.get("authors") or [])],
                year=_int_year(item.get("year")),
                journal=str(item.get("journal") or ""),
                doi=clean_doi(item.get("doi")),
                url=str(item.get("url") or ""),
                pdf_url=str(item.get("pdf_url") or ""),
                abstract=str(item.get("abstract") or ""),
                language=str(item.get("language") or ""),
                cited_by=int(item.get("cited_by") or 0),
                is_oa=item.get("is_oa") if isinstance(item.get("is_oa"), bool) else None,
                fulltext_url=str(item.get("fulltext_url") or ""),
                fulltext_source=str(item.get("fulltext_source") or ""),
                fulltext_status=str(item.get("fulltext_status") or ""),
                sources=set(str(s) for s in (item.get("sources") or [])),
                queries=set(str(q) for q in (item.get("queries") or [])),
                score=float(item.get("score") or 0.0),
                coverage=float(item.get("coverage") or 0.0),
                core_coverage=float(item.get("core_coverage") or 0.0),
                context_title_hits=int(item.get("context_title_hits") or 0),
                matched=[str(m) for m in (item.get("matched") or [])],
            )
        )
    groups = [
        KeywordGroup(
            label=str(g.get("label") or ""),
            terms=tuple(str(t) for t in (g.get("terms") or [])),
            weight=float(g.get("weight") or 1.0),
        )
        for g in (data.get("keyword_groups") or [])
        if isinstance(g, dict)
    ]
    providers = [
        ProviderStatus(
            name=str(p.get("name") or ""),
            ok=bool(p.get("ok")),
            count=int(p.get("count") or 0),
            error=str(p.get("error") or ""),
            seconds=float(p.get("seconds") or 0.0),
        )
        for p in (data.get("providers") or [])
        if isinstance(p, dict)
    ]
    return SearchReport(
        queries=[str(q) for q in (data.get("queries") or [])],
        keyword_groups=groups,
        articles=articles,
        providers=providers,
        started_at=str(data.get("started_at") or ""),
        finished_at=str(data.get("finished_at") or ""),
    )


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def strip_markup(value: object, limit: int | None = None) -> str:
    """Remove HTML/JATS tags, unescape entities, collapse whitespace."""
    if not isinstance(value, str):
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if limit:
        text = text[:limit].rstrip()
    return text


def normalize_key(text: str) -> str:
    text = unicodedata.normalize("NFKC", strip_markup(text)).lower()
    chars = [ch if ch.isalnum() else " " for ch in text]
    return re.sub(r"\s+", " ", "".join(chars)).strip()


def clean_doi(value: object) -> str:
    if not isinstance(value, str):
        return ""
    doi = value.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "http://dx.doi.org/", "https://dx.doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
            break
    return doi.strip().strip("/")


def _first(value: object) -> str:
    if isinstance(value, list):
        return strip_markup(value[0]) if value else ""
    return strip_markup(value)


def _int_year(value: object) -> int | None:
    if isinstance(value, int):
        return value if 1900 <= value <= 2100 else None
    if isinstance(value, str):
        match = re.search(r"(19|20)\d{2}", value)
        if match:
            return int(match.group(0))
    return None


def _date_parts_year(item: dict, key: str) -> int | None:
    block = item.get(key) or {}
    parts = block.get("date-parts") or []
    if parts and isinstance(parts[0], list) and parts[0]:
        return _int_year(parts[0][0])
    return None


def _request(
    url: str,
    config: SearchConfig,
    *,
    payload: dict | None = None,
    headers: dict | None = None,
    accept: str = "application/json",
) -> bytes:
    body = None
    request_headers = {"User-Agent": config.user_agent, "Accept": accept}
    if config.email:
        request_headers["X-Contact-Email"] = config.email
    if headers:
        request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json")

    last_error = "request failed"
    for attempt in range(config.retries + 1):
        try:
            request = urllib.request.Request(url, data=body, headers=request_headers)
            with urllib.request.urlopen(request, timeout=config.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code} {exc.reason}"
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            wait = float(retry_after) if retry_after and retry_after.isdigit() else min(6.0, 1.2 * (2 ** attempt))
            if exc.code in RETRY_STATUS and attempt < config.retries:
                time.sleep(wait)
                continue
            raise ProviderError(last_error) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < config.retries:
                time.sleep(min(6.0, 1.2 * (2 ** attempt)))
                continue
            raise ProviderError(last_error) from exc
    raise ProviderError(last_error)


def _request_json(url: str, config: SearchConfig, **kwargs) -> dict:
    raw = _request(url, config, **kwargs)
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProviderError(f"invalid JSON: {exc}") from exc


def _mailto(config: SearchConfig) -> dict:
    return {"mailto": config.email} if config.email else {}


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------

def search_crossref(query: str, limit: int, config: SearchConfig) -> list[Article]:
    params = {
        "query.bibliographic": query,
        "rows": str(limit),
        "select": "DOI,title,author,issued,published,container-title,URL,link,abstract,type,subject",
        **_mailto(config),
    }
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    payload = _request_json(url, config)
    items = (payload.get("message") or {}).get("items") or []

    results: list[Article] = []
    for item in items:
        title = _first(item.get("title"))
        if not title:
            continue
        authors = []
        for author in item.get("author") or []:
            if isinstance(author, dict):
                name = " ".join(p for p in (author.get("given"), author.get("family")) if p).strip()
                if name:
                    authors.append(name)
        pdf_url = ""
        for link in item.get("link") or []:
            if isinstance(link, dict) and "pdf" in str(link.get("content-type", "")).lower():
                pdf_url = link.get("URL") or ""
                break
        results.append(
            Article(
                title=title,
                authors=authors,
                year=_date_parts_year(item, "issued") or _date_parts_year(item, "published"),
                journal=_first(item.get("container-title")),
                doi=clean_doi(item.get("DOI")),
                url=item.get("URL") or "",
                pdf_url=pdf_url,
                abstract=strip_markup(item.get("abstract"), 1200),
                language="",
                sources={"crossref"},
                queries={query},
            )
        )
    return results


def _openalex_abstract(inverted: object) -> str:
    if not isinstance(inverted, dict):
        return ""
    positions: list[tuple[int, str]] = []
    for word, places in inverted.items():
        if isinstance(places, list):
            for place in places:
                if isinstance(place, int):
                    positions.append((place, word))
    positions.sort()
    return strip_markup(" ".join(word for _, word in positions), 1200)


def search_openalex(query: str, limit: int, config: SearchConfig) -> list[Article]:
    params = {
        "filter": "default.search:" + query,
        "per-page": str(limit),
        **_mailto(config),
    }
    if config.openalex_api_key:
        params["api_key"] = config.openalex_api_key
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    payload = _request_json(url, config)
    results: list[Article] = []

    for work in payload.get("results") or []:
        title = strip_markup(work.get("display_name"))
        if not title:
            continue
        authors = [
            str((a.get("author") or {}).get("display_name"))
            for a in (work.get("authorships") or [])
            if isinstance(a, dict) and (a.get("author") or {}).get("display_name")
        ]
        primary = work.get("primary_location") or {}
        source = (primary.get("source") or {}).get("display_name") or ""
        best_oa = work.get("best_oa_location") or {}
        oa = work.get("open_access") or {}
        doi = clean_doi(work.get("doi") or (work.get("ids") or {}).get("doi"))
        landing = primary.get("landing_page_url") or ""
        pdf = best_oa.get("pdf_url") or ""
        results.append(
            Article(
                title=title,
                authors=authors,
                year=_int_year(work.get("publication_year")),
                journal=strip_markup(source),
                doi=doi,
                url=("https://doi.org/" + doi) if doi else (landing or work.get("id") or ""),
                pdf_url=pdf,
                abstract=_openalex_abstract(work.get("abstract_inverted_index")),
                language=str(work.get("language") or ""),
                cited_by=int(work.get("cited_by_count") or 0),
                is_oa=bool(oa.get("is_oa")) if oa else None,
                sources={"openalex"},
                queries={query},
            )
        )
    return results


def search_cyberleninka(query: str, limit: int, config: SearchConfig) -> list[Article]:
    """Unofficial JSON endpoint behind cyberleninka.ru/search (may change)."""
    payload = {"mode": "articles", "q": query, "size": max(1, min(limit, 50)), "from": 0}
    data = _request_json(
        "https://cyberleninka.ru/api/search",
        config,
        payload=payload,
        headers={"Origin": "https://cyberleninka.ru", "Referer": "https://cyberleninka.ru/search"},
    )
    results: list[Article] = []
    for item in data.get("articles") or []:
        title = strip_markup(item.get("name"))
        if not title:
            continue
        link = item.get("link") or ""
        if link.startswith("/"):
            link = "https://cyberleninka.ru" + link
        ocr_text = " ".join(strip_markup(part) for part in (item.get("ocr") or [])[:2])
        abstract = strip_markup(item.get("annotation"), 1200)
        if ocr_text:
            abstract = (abstract + " " + ocr_text).strip()[:1400]
        results.append(
            Article(
                title=title,
                authors=[strip_markup(a) for a in (item.get("authors") or []) if a],
                year=_int_year(item.get("year")),
                journal=strip_markup(item.get("journal")),
                doi="",
                url=link,
                abstract=abstract,
                language="ru",
                is_oa=True,               # CyberLeninka is an open-access library
                sources={"cyberleninka"},
                queries={query},
            )
        )
    return results


def search_core(query: str, limit: int, config: SearchConfig) -> list[Article]:
    params = {"q": query, "limit": str(max(1, min(limit, 100)))}
    headers = {}
    if config.core_api_key:
        headers["Authorization"] = "Bearer " + config.core_api_key
    url = "https://api.core.ac.uk/v3/search/works?" + urllib.parse.urlencode(params)
    payload = _request_json(url, config, headers=headers or None)
    results: list[Article] = []

    for item in payload.get("results") or []:
        title = strip_markup(item.get("title"))
        if not title:
            continue
        authors = []
        for author in item.get("authors") or []:
            if isinstance(author, dict) and author.get("name"):
                authors.append(strip_markup(author["name"]))
            elif isinstance(author, str):
                authors.append(strip_markup(author))
        journals = item.get("journals") or []
        journal = ""
        if journals:
            first = journals[0]
            journal = strip_markup(first if isinstance(first, str) else (first.get("title") or first.get("name") or ""))
        language = item.get("language")
        if isinstance(language, dict):
            language = language.get("code") or language.get("name") or ""
        doi = clean_doi(item.get("doi"))
        pdf = item.get("downloadUrl") or ""
        if not pdf and item.get("sourceFulltextUrls"):
            urls = item["sourceFulltextUrls"]
            if isinstance(urls, list) and urls:
                pdf = str(urls[0])
        results.append(
            Article(
                title=title,
                authors=authors,
                year=_int_year(item.get("yearPublished") or item.get("publishedDate")),
                journal=journal or strip_markup(item.get("publisher")),
                doi=doi,
                url=("https://doi.org/" + doi) if doi else (pdf or "https://core.ac.uk/search?q=" + urllib.parse.quote(query)),
                pdf_url=pdf,
                abstract=strip_markup(item.get("abstract"), 1200),
                language=strip_markup(language),
                cited_by=int(item.get("citationCount") or 0),
                is_oa=bool(pdf),
                sources={"core"},
                queries={query},
            )
        )
    return results


def search_arxiv(query: str, limit: int, config: SearchConfig) -> list[Article]:
    terms = [t for t in query.split() if len(t) > 2][:6]
    if not terms:
        return []
    expression = " AND ".join('all:"' + t.replace('"', "") + '"' for t in terms)
    params = {"search_query": expression, "start": "0", "max_results": str(max(1, min(limit, 50)))}
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    raw = _request(url, config, accept="application/atom+xml")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ProviderError(f"invalid Atom XML: {exc}") from exc

    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    results: list[Article] = []
    for entry in root.findall("a:entry", ns):
        title = strip_markup(entry.findtext("a:title", "", ns))
        if not title:
            continue
        summary = strip_markup(entry.findtext("a:summary", "", ns), 1200)
        authors = [strip_markup(node.text or "") for node in entry.findall("a:author/a:name", ns)]
        pdf_url = ""
        page_url = strip_markup(entry.findtext("a:id", "", ns))
        for link in entry.findall("a:link", ns):
            if link.get("title") == "pdf":
                pdf_url = link.get("href") or ""
                break
        doi = clean_doi(entry.findtext("arxiv:doi", "", ns))
        results.append(
            Article(
                title=title,
                authors=[a for a in authors if a],
                year=_int_year(entry.findtext("a:published", "", ns)),
                journal="arXiv preprint",
                doi=doi,
                url=page_url,
                pdf_url=pdf_url,
                abstract=summary,
                language="en",
                is_oa=True,
                sources={"arxiv"},
                queries={query},
            )
        )
    return results


PROVIDERS: dict[str, Callable[[str, int, SearchConfig], list[Article]]] = {
    "crossref": search_crossref,
    "openalex": search_openalex,
    "cyberleninka": search_cyberleninka,
    "core": search_core,
    "arxiv": search_arxiv,
}


# ---------------------------------------------------------------------------
# Ranking, deduplication, orchestration
# ---------------------------------------------------------------------------

def parse_keyword_groups(text: str) -> list[KeywordGroup]:
    """Groups separated by ';' or newlines; synonyms inside a group by '|'.

    Optional weight suffix: ``silver|серебр:2``.
    """
    groups: list[KeywordGroup] = []
    for raw_line in re.split(r"[;\n]", text or ""):
        line = raw_line.strip()
        if not line:
            continue
        weight = 1.0
        if ":" in line:
            head, tail = line.rsplit(":", 1)
            try:
                weight = max(0.1, min(5.0, float(tail.strip())))
                line = head
            except ValueError:
                pass
        terms = tuple(dict.fromkeys(t.strip().lower() for t in line.split("|") if t.strip()))
        if terms:
            groups.append(KeywordGroup(label=terms[0], terms=terms, weight=weight))
    return groups


def score_article(article: Article, groups: Sequence[KeywordGroup], queries: Sequence[str]) -> None:
    title = normalize_key(article.title)
    text = title + " " + normalize_key(article.abstract)
    score = 0.0
    matched: list[str] = []

    core_count = min(2, len(groups))
    core_hits = 0
    context_title_hits = 0
    if groups:
        for index, group in enumerate(groups):
            hit_title = any(term in title for term in group.terms)
            hit_text = any(term in text for term in group.terms)
            if hit_title:
                score += 3.0 * group.weight
                matched.append(group.label)
                if index < core_count:
                    core_hits += 1
                    score += 2.0
                else:
                    context_title_hits += 1
                    score += 1.5
            elif hit_text:
                score += 1.0 * group.weight
                matched.append(group.label + " (full text)")
                if index < core_count:
                    core_hits += 1
        coverage = len(matched) / len(groups)
        score += 4.0 * coverage
        core_coverage = core_hits / core_count
        if len(groups) < 3 and core_coverage >= 0.999:
            # With only 1-2 groups there are no contextual groups to hit.
            # A full core match must still be able to reach "High" relevance.
            context_title_hits = max(context_title_hits, 1)
    else:
        tokens = [t for t in normalize_key(" ".join(queries)).split() if len(t) > 3]
        title_hits = [t for t in tokens if t in title]
        text_hits = [t for t in tokens if t in text]
        score = 2.0 * len(set(title_hits)) + 1.0 * len(set(text_hits))
        matched = sorted(set(title_hits + text_hits))
        coverage = len(set(title_hits + text_hits)) / max(1, len(set(tokens)))
        core_coverage = coverage
        context_title_hits = len(set(title_hits))

    if article.doi:
        score += 0.3
    if article.is_oa:
        score += 0.4

    article.score = round(score, 2)
    article.coverage = round(coverage, 3)
    article.core_coverage = round(core_coverage, 3)
    article.context_title_hits = context_title_hits
    article.matched = matched


def _merge(base: Article, incoming: Article) -> None:
    if len(incoming.title) > len(base.title):
        base.title = incoming.title
    base.doi = base.doi or incoming.doi
    base.url = base.url or incoming.url
    base.pdf_url = base.pdf_url or incoming.pdf_url
    base.fulltext_url = base.fulltext_url or incoming.fulltext_url
    base.fulltext_source = base.fulltext_source or incoming.fulltext_source
    base.fulltext_status = base.fulltext_status or incoming.fulltext_status
    base.journal = base.journal or incoming.journal
    base.year = base.year or incoming.year
    base.language = base.language or incoming.language
    if len(incoming.abstract) > len(base.abstract):
        base.abstract = incoming.abstract
    if len(incoming.authors) > len(base.authors):
        base.authors = list(incoming.authors)
    base.cited_by = max(base.cited_by, incoming.cited_by)
    if incoming.is_oa is True:
        base.is_oa = True
    elif base.is_oa is None:
        base.is_oa = incoming.is_oa
    base.sources.update(incoming.sources)
    base.queries.update(incoming.queries)
    base.score = max(base.score, incoming.score)
    base.coverage = max(base.coverage, incoming.coverage)
    base.core_coverage = max(base.core_coverage, incoming.core_coverage)
    base.context_title_hits = max(base.context_title_hits, incoming.context_title_hits)
    base.matched = sorted(set(base.matched) | set(incoming.matched))


def deduplicate(articles: Iterable[Article]) -> list[Article]:
    merged: dict[str, Article] = {}
    for article in articles:
        key = "doi:" + article.doi.lower() if article.doi else "title:" + normalize_key(article.title)
        if key in ("doi:", "title:"):
            continue
        if key in merged:
            _merge(merged[key], article)
        else:
            merged[key] = article
    return sorted(
        merged.values(),
        key=lambda a: (a.relevance_rank, -a.score, -(a.year or 0), a.title.lower()),
    )


def run_search(
    queries: Sequence[str],
    keyword_groups: Sequence[KeywordGroup],
    sources: Sequence[str],
    limit: int,
    config: SearchConfig | None = None,
    *,
    progress: Callable[[str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> SearchReport:
    config = config or SearchConfig()
    log = progress or (lambda _message: None)
    queries = [q.strip() for q in queries if q and q.strip()]
    if not queries:
        raise ValueError("Enter at least one search query.")
    sources = [s for s in sources if s in PROVIDERS]
    if not sources:
        raise ValueError("Select at least one metadata source.")

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    collected: list[Article] = []
    statuses: list[ProviderStatus] = []

    for source in sources:
        started_at = time.time()
        total = 0
        errors: list[str] = []
        ok = False
        consecutive_failures = 0
        for query in queries:
            if cancel and cancel():
                break
            log(f"[{SOURCE_LABELS.get(source, source)}] {query}")
            try:
                found = PROVIDERS[source](query, limit, config)
                ok = True
                consecutive_failures = 0
                total += len(found)
                collected.extend(found)
                log(f"    {len(found)} raw hits")
            except ProviderError as exc:
                consecutive_failures += 1
                errors.append(f"{query[:38]}: {exc}")
                log(f"    failed: {exc}")
                # Don't burn the whole run on a provider that is rate-limiting
                # every request (e.g. CORE 429 on the keyless tier).
                if consecutive_failures >= 2:
                    log("    skipping the remaining queries for this source (repeated failures)")
                    break
            if cancel and cancel():
                break
            time.sleep(max(0.0, config.pause))
        statuses.append(
            ProviderStatus(
                name=source,
                ok=ok,
                count=total,
                error=" | ".join(errors[:3]),
                seconds=time.time() - started_at,
            )
        )
        if cancel and cancel():
            break

    for article in collected:
        score_article(article, keyword_groups, queries)
    articles = deduplicate(collected)

    return SearchReport(
        queries=list(queries),
        keyword_groups=list(keyword_groups),
        articles=articles,
        providers=statuses,
        started_at=started,
        finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


# ---------------------------------------------------------------------------
# Open-access check and external handoff links
# ---------------------------------------------------------------------------

def check_unpaywall(doi: str, config: SearchConfig) -> dict:
    doi = clean_doi(doi)
    if not doi:
        return {"error": "This record has no DOI."}
    if not config.email:
        return {"error": "Set a contact email in the Email field to use Unpaywall."}
    url = "https://api.unpaywall.org/v2/" + urllib.parse.quote(doi, safe="") + "?email=" + urllib.parse.quote(config.email)
    try:
        data = _request_json(url, config)
    except ProviderError as exc:
        return {"error": str(exc)}
    best = data.get("best_oa_location") or {}
    return {
        "doi": doi,
        "is_oa": bool(data.get("is_oa")),
        "title": strip_markup(data.get("title")),
        "journal": strip_markup(data.get("journal_name")),
        "oa_url": best.get("url") or data.get("oa_link") or "",
        "pdf_url": best.get("url_for_pdf") or best.get("pdf_url") or "",
        "landing_page": best.get("url_for_landing_page") or "",
        "version": best.get("version") or "",
        "license": best.get("license") or "",
    }


def browser_links(query: str) -> list[tuple[str, str]]:
    q = urllib.parse.quote(query)
    labeled_queries = {
        "Google Scholar": "https://scholar.google.com/scholar?q=" + q,
        "CyberLeninka (web search)": "https://cyberleninka.ru/search?q=" + q,
        "Semantic Scholar": "https://www.semanticscholar.org/search?q=" + q,
        "Crossref Search": "https://search.crossref.org/search/works?q=" + q,
        "eLIBRARY.RU": "https://elibrary.ru/querybox.asp?scope=newquery&query=" + q,
        "Google: site:cyberleninka.ru": "https://www.google.com/search?q=site%3Acyberleninka.ru+" + q,
        "Google: site:dissercat.com (диссертации)": "https://www.google.com/search?q=site%3Adissercat.com+" + q,
        "Google Patents": "https://patents.google.com/?q=" + q,
    }
    return list(labeled_queries.items())


# ---------------------------------------------------------------------------
# Export and display helpers
# ---------------------------------------------------------------------------

CSV_COLUMNS = [
    "rank", "score", "relevance", "coverage", "core_coverage", "context_title_hits", "title", "authors",
    "year", "journal", "doi", "sources", "is_oa", "url", "pdf_url", "cited_by",
    "fulltext_url", "fulltext_source", "fulltext_status", "matched", "abstract",
]


def _csv_row(index: int, article: Article) -> dict:
    return {
        "rank": index,
        "score": article.score,
        "relevance": article.relevance,
        "coverage": article.coverage,
        "core_coverage": article.core_coverage,
        "context_title_hits": article.context_title_hits,
        "title": article.title,
        "authors": "; ".join(article.authors),
        "year": article.year or "",
        "journal": article.journal,
        "doi": article.doi,
        "sources": ", ".join(sorted(article.sources)),
        "is_oa": "yes" if article.is_oa else ("no" if article.is_oa is False else ""),
        "url": article.url,
        "pdf_url": article.pdf_url,
        "cited_by": article.cited_by,
        "fulltext_url": article.fulltext_url,
        "fulltext_source": article.fulltext_source,
        "fulltext_status": article.fulltext_status,
        "matched": ", ".join(article.matched),
        "abstract": article.abstract,
    }


def export_csv(report: SearchReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for index, article in enumerate(report.articles, 1):
            writer.writerow(_csv_row(index, article))
    return path


def export_json(report: SearchReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_markdown(report: SearchReport, path: Path) -> Path:
    lines = [
        "# Literature search report",
        "",
        f"- Generated: {report.finished_at}",
        f"- Queries: {', '.join(report.queries)}",
        f"- Keyword groups: {', '.join(g.label for g in report.keyword_groups) or '(none)'}",
        f"- Unique results: {len(report.articles)}",
        "",
        "## Sources",
        "",
        "| Source | Status | Raw hits | Note |",
        "| --- | --- | --- | --- |",
    ]
    for status in report.providers:
        note = status.error.replace("|", "/")[:160]
        lines.append(f"| {SOURCE_LABELS.get(status.name, status.name)} | {'OK' if status.ok else 'FAILED'} | {status.count} | {note} |")

    lines += [
        "",
        "## Ranked results",
        "",
        "| # | Score | Relevance | Year | Title | Source | DOI / link | OA |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for index, article in enumerate(report.articles, 1):
        title = article.title.replace("|", "/")
        link = article.doi_url or article.url
        link_text = f"[{article.doi or 'link'}]({link})" if link else "—"
        oa = "yes" if article.is_oa else ("no" if article.is_oa is False else "?")
        sources = ", ".join(sorted(article.sources))
        lines.append(
            f"| {index} | {article.score} | {article.relevance} | {article.year or '—'} | {title} | {sources} | {link_text} | {oa} |"
        )

    lines += [
        "",
        "## Legal full texts",
        "",
        "`direct PDF` = a verified openly accessible PDF (only the first bytes were "
        "checked). `OA copy (page)` = legal open-access landing page. "
        "`DOI / publisher page` = use a library subscription, interlibrary loan, "
        "or an author-request copy. Paywall-bypass services are never used.",
        "",
        "| # | Status | Title | Link |",
        "| --- | --- | --- | --- |",
    ]
    for index, article in enumerate(report.articles, 1):
        link = article.fulltext_url or article.pdf_url or article.doi_url or article.url
        if not link:
            continue
        status = article.fulltext_status or ("OA link" if article.is_oa else "DOI / publisher page")
        link_text = f"[open]({link})" if link else "—"
        lines.append(f"| {index} | {status} | {article.title.replace('|', '/')} | {link_text} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def export_report(report: SearchReport, path: Path, fmt: str) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt in ("csv",):
        return export_csv(report, path)
    if fmt in ("json",):
        return export_json(report, path)
    if fmt in ("md", "markdown"):
        return export_markdown(report, path)
    raise ValueError(f"Unsupported export format: {fmt}")


def format_article_details(article: Article) -> str:
    lines = [
        article.title,
        "",
        f"Year:        {article.year or '—'}",
        f"Journal:     {article.journal or '—'}",
        f"Authors:     {', '.join(article.authors) or '—'}",
        f"DOI:         {article.doi or '—'}",
        f"Sources:     {', '.join(sorted(article.sources))}",
        f"OA:          {'yes' if article.is_oa else ('no' if article.is_oa is False else 'unknown')}",
        f"Cited by:    {article.cited_by}",
        f"Score:       {article.score} ({article.relevance}, coverage {article.coverage:.0%}, core {article.core_coverage:.0%})",
        f"Matched:     {', '.join(article.matched) or '—'}",
        f"Queries:     {', '.join(sorted(article.queries))}",
        "",
        f"Page:        {article.url or article.doi_url or '—'}",
        f"PDF:         {article.pdf_url or '—'}",
        f"Full text:   {article.fulltext_status or 'not resolved yet'} — {article.fulltext_source or '—'}",
        f"FT link:     {article.fulltext_url or '—'}",
        "",
        "Abstract / snippet:",
        article.abstract or "—",
    ]
    return "\n".join(lines)


def format_table(report: SearchReport, max_rows: int = 25) -> str:
    lines = [
        f"{len(report.articles)} unique results from "
        + ", ".join(f"{SOURCE_LABELS.get(p.name, p.name)}={p.count}{'' if p.ok else ' (FAILED)'}" for p in report.providers),
        "",
    ]
    for index, article in enumerate(report.articles[:max_rows], 1):
        lines.append(
            f"{index:>2}. [{article.score:>5.1f} {article.relevance:<6}] "
            f"{article.year or '----'}  {article.title[:110]}"
        )
        lines.append(
            f"     {article.journal[:60] or '—'} | {', '.join(sorted(article.sources))} | "
            f"{article.doi or article.url[:70]}"
        )
    if len(report.articles) > max_rows:
        lines.append(f"... {len(report.articles) - max_rows} more (see the exported report)")
    return "\n".join(lines)
