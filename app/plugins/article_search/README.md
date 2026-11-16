# Article Search (Scientific Literature)

A searchable shelf tool that finds papers by topic using **open, legal metadata
APIs**, merges the results, deduplicates them, ranks them against your topic
keywords, and exports a citation list. It ships with a ready-made preset for
*«Блестящее серебрение на роданистом электролите: режимы, температуры, состав,
блескообразующие добавки»*.

## Sources

| Source | What it contributes | Notes |
| --- | --- | --- |
| Crossref | DOI registry, journal metadata, publisher links | Fuzzy matching: many irrelevant hits, filtered by ranking |
| OpenAlex | Titles, abstracts, citation counts, OA locations | Free tier has a per-IP daily budget; 429/503 are retried. Optional API key |
| CyberLeninka | Russian-language OA articles, abstracts + OCR snippets | Unofficial JSON endpoint behind the site search; may change. No DOI for most records |
| CORE | Repository full texts + direct OA PDF links | Very broad OR-style matching, noisy, rate-limits aggressively (429) |
| arXiv | Preprints (off by default) | Rarely relevant to electroplating |

The tool **does not** contact Sci-Hub or any other paywall-bypass service. It
returns DOI/publisher pages plus links to legal open-access copies. For
paywalled records: use the DOI, your institution's subscription, interlibrary
loan, an author-request copy, or the Unpaywall check in the tool.

## GUI

1. Open `Article Search (Scientific Literature)` from the shelf.
2. The silver-thiocyanate preset is loaded on first start (or press **Load preset**).
3. Edit queries — one per line. Use **short** queries: CyberLeninka uses AND-style
   matching, so `блестящее серебрение роданистый электролит` returns 0 while
   `роданистый электролит серебрения` returns relevant papers. Mix Russian and
   English variants.
4. Edit keyword groups: groups separated by `;` or newlines, synonyms by `|`,
   optional `:weight` (e.g. `silver|серебр;thiocyanate|роданист:2`).
   The **first two groups are the core topic** — both must be present for a
   `High` relevance label.
5. Press **Search**. Double-click a row to open its page; use **Open OA PDF**,
   **Copy DOI**, **Check OA (Unpaywall)** (requires your email).
6. Press **Resolve legal PDFs (High)** to look for a legal full text for every
   `High` result. The **Full text** column then shows `direct PDF`,
   `OA copy (page)` or `DOI / publisher page`, and **Open OA PDF** follows the
   resolved link. Exports also write a `<name>_reading_list.md` beside the
   report.
7. **Export report** saves Markdown / CSV / JSON. **Also search in browser**
   opens Google Scholar, CyberLeninka, eLIBRARY.RU, dissertations, patents, etc.

Settings (queries, keys, email, sources, limit) persist to
`app_data/article_search_config.json`.

## CLI

Headless entrypoint, useful for agents and repeatable literature sweeps:

```powershell
.\.venv\Scripts\python.exe -m app.plugins.article_search.cli --list-presets

.\.venv\Scripts\python.exe -m app.plugins.article_search.cli `
  --preset silver_thiocyanate --limit 12 `
  --output output\report.md --output output\report.csv --output output\report.json

.\.venv\Scripts\python.exe -m app.plugins.article_search.cli `
  -q "thiocyanate silver plating brightener" -q "роданистый электролит серебрения" `
  --keywords "silver|серебр;thiocyanate|роданист;electrolyte|электролит" `
  --sources crossref,openalex,cyberleninka --limit 10 --format table --max-rows 25

# Resolve full texts from a saved report, WITHOUT re-querying the providers:
.\.venv\Scripts\python.exe -m app.plugins.article_search.cli `
  --from-json output\article_search_silver_thiocyanate.json `
  --resolve 50 --resolve-all --email you@example.org `
  --reading-list output\article_search_legal_reading_list.md `
  --output output\article_search_silver_thiocyanate.md `
  --output output\article_search_silver_thiocyanate.csv `
  --output output\article_search_silver_thiocyanate.json
```

Flags: `--sources`, `--limit`, `--min-score`, `--email`, `--openalex-key`,
`--core-key`, `--pause`, `--timeout`, `--retries`, `--format`, `--output`
(repeatable), `--max-rows`, `--from-json`, `--resolve N`, `--resolve-all`,
`--reading-list`. No third-party packages are needed — the engine is pure
Python standard library.

`--from-json` rebuilds a `SearchReport` from an exported JSON report (138
records here, with relevance scores intact) so resolution and re-export are
offline with respect to the metadata sources. Combined with `--keywords` it
also re-scores the loaded records against new synonym groups.

## Legal full-text resolver

`app/plugins/article_search/fulltext.py` looks for an **openly accessible**
copy of each paper, in this order:

1. A direct PDF link already harvested from Crossref / OpenAlex / CORE.
2. CyberLeninka's `citation_pdf_url` / `<article-url>/pdf` for Russian papers
   (most of them have no DOI at all — this is the only route to their PDF).
3. Unpaywall (needs your email), CORE v3 and OpenAIRE for records with a DOI.

Every PDF candidate is checked with a `Range: bytes=0-15` request: only the
first bytes are read, and a `%PDF` signature (or `application/pdf` on a
non-HTML body) counts as verified. **No full PDF is downloaded.** Repeating
remote resolver failures (e.g. CORE's keyless `429`) disable that resolver for
the rest of the batch instead of multiplying the runtime.

Status values:

| Status | Meaning | What to do |
| --- | --- | --- |
| `direct PDF` | Verified legal OA PDF | Open it directly |
| `OA copy (page)` | Legal OA landing page (often a DOI link to a preprint) | Open, then click through to the PDF |
| `DOI / publisher page` | No legal OA copy found | Library subscription, interlibrary loan, or an author-request copy |

**The resolver never contacts Sci-Hub or any other paywall-bypass service.**
`https://www.sci-hub.box/` and `https://sci-hub.box/` were probed read-only
in November 2026: both answer `HTTP 200` with `<title>Sci-Hub</title>`, but
we do not authenticate, submit DOIs, solve captchas or download from them —
they circumvent publisher access controls, so they are deliberately out of
scope. This resolver is the tested alternative.

## Why not the Sci-Hub "APIs"

Measured in November 2026 against the live services:

| Claim | Reality |
| --- | --- |
| `zaytoun/scihub.py` is a "search API" | Its `search()` scrapes Google Scholar HTML and is explicitly captcha-limited. Its `download()` needs a DOI/PMID/URL — it is a **fetcher, not a discovery engine**. Last commit pushed **2021-11-25**, 23 open issues, MIT, 1075 stars. |
| Mirror discovery works | The constructor fetches `https://sci-hub.now.sh/` to build its mirror list and then indexes `[0]`. Both `sci-hub.now.sh` and its hardcoded `sci-hub.io` are unreachable here (502), so the library fails at construction. `verify=False` and captcha heuristics date from 2016–2021. |
| PyPI package `scihub` | `scihub==0.0.1`, released **2018-09-01**, and it is a *different* project (`alejandrogallo/python-scihub`), not zaytoun/scihub.py. |
| `SciDownl` | `scidownl==1.0.2`, last release **2023-04-02**; its whole design is a SQLite DB of working Sci-Hub mirrors plus crawler/domain-generation, i.e. it constantly chases blocked domains. |
| Zotero/Papis plugins | They only resolve `mirror + DOI` for a paper you already have. They cannot find papers on a topic. |
| `https://www.sci-hub.box/` is a usable "API" | Both `www.sci-hub.box` and `sci-hub.box` answered `HTTP 200` with `<title>Sci-Hub</title>` in November 2026, so the mirror is reachable. That only proves the landing page loads. It is not an API, its status as an official/trusted mirror could not be verified, and submitting DOIs / downloading PDFs from it circumvents publisher access controls. We probed it read-only and did not integrate it. |

Beyond being unmaintained and fragile, these tools obtain paywalled full texts
without publisher authorisation, which is copyright infringement in most
jurisdictions and is blocked on many networks. For this task — *finding*
literature on a narrow Russian electrochemistry topic — they are also the wrong
tool: Sci-Hub has no subject index, and most of the relevant Russian journal
articles have no DOI at all. Use metadata indexes + legal OA repositories
instead; that is what this plugin does.

## Known limitations

- OpenAlex free tier shares a small daily budget per IP: expect occasional
  `429`/`503`. The tool retries with backoff; add a free API key in the
  **OpenAlex key** field for a dedicated quota. `filter=default.search:` is used
  because the plain `search=` parameter now fails on the keyless tier.
- Semantic Scholar's keyless API returned `403` from this network, so it is not
  wired in; use its web-search handoff instead.
- CORE returns duplicates and very loosely related records; ranking and
  deduplication clean most of it up, but always skim the `Low` band. On the
  keyless tier it returned `429` for the whole bulk run; after two consecutive
  failures the tool skips that source for the remaining queries instead of
  burning time on retries.
- CyberLeninka has no official public API. The plugin uses an undocumented
  `POST /api/search {"mode":"articles","q":...,"size":N,"from":0}` endpoint.
  It is public and unauthenticated today, but it can disappear or change.
- Ranking is lexical (keyword groups), not semantic. Russian morphology is
  handled by the source engines (well by CyberLeninka, poorly by Crossref).
- No full-text download of paywalled material, by design.

## Evaluation on the silver-thiocyanate topic

Measured run, November 2026: the built-in preset (8 RU/EN queries, 12 hits per
query, 4 sources) finished in ~52 s and produced **138 unique records** after
deduplication: **15 High**, 62 Medium, 61 Low relevance; 103 with a DOI;
41 with a direct OA PDF link; years 1931–2026.

Provider behaviour in that run:

| Source | Raw hits | Result |
| --- | --- | --- |
| Crossref | 96 | Worked, but very fuzzy — needs the ranking/dedupe pass |
| OpenAlex | 48 | Worked after retries; 0 hits for Russian-language queries |
| CyberLeninka | 36 | The only source that surfaced the Russian journal papers |
| CORE | 0 | `429 Too Many Requests` on the keyless tier; the tool skipped it after two failures |

Best hits (the actual answer to "what does it find"):

- *Особенности процесса электроосаждения серебра из дицианоаргентатнороданистого электролита в присутствии наноуглеродных добавок* (2014, КиберЛенинка, OA) — directly about the thiocyanate electrolyte + additives.
- *Роль роданида калия в дицианоаргентатном электролите* (2012, КиберЛенинка, OA).
- *The reasons for decreasing the quality of coating in galvanic baths dicyanoargentate thiocyanate electrolyte of silver plating* (2026, DOI 10.31044/1684-2499-2026-0-4-2-14).
- *Electrodeposition of Silver from Thiocyanate-cyanide Electrolytes investigated by Cyclic Voltammetry* (2002, DOI 10.1080/00202967.2002.11871420).
- *A cyclic voltammetric study of ferrocyanide-thiocyanate silver electrodeposition electrolyte* (2001, DOI 10.1023/a:1017943327755).
- *Surface roughness of thin silver films pulse-plated using silver cyanide-thiocyanate electrolyte* (2008, DOI 10.1007/s10800-008-9612-5).
- *Mirror-bright silver plating from a cyanide-free bath* (1998), *Bright Silver Plating from the Cyanide Bath* (1931), *Analysis of a selenium brightener in a silver plating solution* (2000), *Развитие теории блескообразования* (2016) — brighteners / modes / theory.
- Plus the whole cluster of SSRN / Transactions of the IMF / Journal of Applied Electrochemistry papers on thiocyanate–tartrate and ferrocyanide–thiocyanate silver electrolytes (1986–2023), which is where composition, temperature and current-density data actually live.

Unpaywall spot-check of five key DOIs: four are paywalled with no legal OA
copy, only the SSRN preprint is openly available. So the tool is genuinely
useful for **discovery and bibliographies**, but for full texts of the
paywalled Western papers you still need a library subscription / ILL / author
copy. The Russian articles are free on КиберЛенинка.

### Legal full-text resolution, measured

An offline pass over the saved 138-record report resolved the top 50 records
(15 `High` + 35 next-best) in ~1 m 40 s:

| Outcome | Count | Where it came from |
| --- | --- | --- |
| `direct PDF` | **14** | 11 КиберЛенинка article PDFs (no DOI at all) + 3 repository/publisher OA PDFs |
| `OA copy (page)` | **12** | Unpaywall OA landing pages / preprints |
| `DOI / publisher page` | **24** | No legal OA copy: library subscription, ILL or author copy |

All 14 `direct PDF` links were independently re-probed and returned a `%PDF`
signature (14/14). CORE disabled itself after two consecutive keyless `429`s;
Unpaywall and OpenAIRE stayed reachable with the polite-pool email. Re-running
the resolver on an already-resolved report is idempotent — provenance and
`pdf_url` are preserved.

Concretely, the two most on-topic Russian papers — *Особенности процесса
электроосаждения серебра из дицианоаргентатнороданистого электролита в
присутствии наноуглеродных добавок* (2014) and *Роль роданида калия в
дицианоаргентатном электролите* (2012) — now have **working, legal direct PDF
links**. The Western *Transactions of the IMF* / *Journal of Applied
Electrochemistry* cluster (2001–2008) remains paywalled: the resolver honestly
reports `DOI / publisher page` rather than inventing a copy.

Reports:
`output/article_search_silver_thiocyanate.md`, `.csv`, `.json`,
`output/article_search_legal_reading_list.md`,
`output/article_search_resolve_log.txt`.
