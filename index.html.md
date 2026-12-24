# contaix

Tools to make contexts (knowledge bases) for AI.

contaix turns diverse sources — code repos, documentation sites, file
collections — into clean markdown contexts for AI agents to consume.

```bash
pip install contaix
```

## Skills

This package ships agent skills you can install into any agent host with
[`gh skill`](https://cli.github.com/manual/gh_skill) (don’t have it?
[install gh](https://cli.github.com/)):

```bash
gh skill install thorwhalen/contaix contaix-acquire-docs --agent claude-code
gh skill install thorwhalen/contaix contaix-site-to-markdown
gh skill install thorwhalen/contaix contaix-files-to-markdown
gh skill install thorwhalen/contaix contaix-web-aggregate
```

| Skill                       | Use it when…                                                                                                       |
|-----------------------------|--------------------------------------------------------------------------------------------------------------------|
| `contaix-acquire-docs`      | acquiring a tool’s docs (plus OpenAPI/MCP/GraphQL specs) as one agent-ready markdown bundle, cheapest source first |
| `contaix-site-to-markdown`  | converting a documentation website (a URL) into a single clean markdown file                                       |
| `contaix-files-to-markdown` | extracting text from PDF, PPTX, DOCX, XLSX, HTML and notebook files (or a folder of them) with `bytes_to_markdown` |
| `contaix-web-aggregate`     | aggregating arbitrary (non-docs) web pages into structured markdown, with manual control                           |

`contaix-site-to-markdown` was `contaix-docs-to-markdown` (and, until 2026-11, `contaix_docs_to_markdown`), renamed because “docs” read as “documents” to an agent asked about files; `contaix-web-aggregate` was `contaix_web_aggregate`: skill names must be lowercase and hyphenated. A copy installed under an old name keeps working; reinstall it under the new name to get updates.

## Quick Start

### Documentation site → single markdown file

```python
from contaix.web import site_to_markdown

site_to_markdown(
    "https://fal.ai/docs/documentation",
    output_file="~/Downloads/fal_ai_docs.md",
    verbose=True,
)
```

`site_to_markdown` first probes the site for a publisher-provided
`/llms-full.txt` bundle (Mintlify, Docusaurus, Fern, and others ship one).
If found, it returns that directly — one HTTP request, clean markdown, no
scraping. Otherwise it falls back to discovering navigation, fetching every
page (with caching), and aggregating. Cached pages never expire: pass
`force=True` to fetch them again.

To bypass the fast path or grab the bundle yourself:

```python
from contaix.web import find_llms_full_url, fetch_llms_full

bundle_url = find_llms_full_url("https://fal.ai/docs")  # str or None
markdown = fetch_llms_full("https://fal.ai/docs")  # str or None
```

### Code base → single markdown file

```python
from contaix import code_aggregate

# A local package
md = code_aggregate("contaix")

# A directory
md = code_aggregate("/path/to/project")

# A GitHub repo (downloaded via hubcap)
md = code_aggregate("https://github.com/addaix/contaix")

# Save instead of return
code_aggregate("contaix", egress="/tmp/contaix_code.md")
```

### Files → markdown

```python
from contaix import bytes_to_markdown, bytes_store_to_markdown_store
from dol import Files

# Single file (auto-detects format)
md = bytes_to_markdown(open("report.pdf", "rb").read(), input_format="pdf")

# A whole folder
src = Files("/path/to/documents")
target = {}
bytes_store_to_markdown_store(src, target)
```

Markdown conversion is delegated to [`dn.src`](https://github.com/thorwhalen/dn)
and supports PDF, DOCX, XLSX, PPTX, HTML, IPYNB, and more.

PDFs convert to flat text under `### Page N` headers by default: fast and light. When the tables and section headings matter, pass Docling as the PDF converter (`pip install 'dn[docling]'`; it installs torch and downloads models on first use, and is 50 to 200 times slower):

```python
from dn.docling_pdf import docling_converters

md = bytes_to_markdown(pdf_bytes, input_format="pdf", converters=docling_converters())
bytes_store_to_markdown_store(src, target, converters=docling_converters())
```

markitdown was weighed for the same job and not adopted: it was no better than `dn` on these formats and turned two-column PDF prose into false tables.

### Cleanup of messy markdown (e.g. ChatGPT exports)

```python
from contaix import remove_hyperlink_crap, remove_improperly_double_newlines

# Reads from clipboard if no arg, copies result back
clean = remove_hyperlink_crap()
```

Pure transforms live in [`dn.repair`](https://github.com/thorwhalen/dn);
the contaix wrappers add clipboard integration.

### URLs in prose → article PDFs

```python
from contaix import extract_urls, download_articles, verify_urls

# Inspect what URLs are in a string
list(extract_urls("[OpenAI](https://openai.com) and https://anthropic.com"))
# -> [('OpenAI', 'https://openai.com'), ('https://anthropic.com', 'https://anthropic.com')]

# Verify they resolve
verify_urls(["https://openai.com", "https://anthropic.com"])
# -> {'https://openai.com': 200, 'https://anthropic.com': 200}

# Download as PDFs (delegates to pdfdol)
download_articles(some_md_string, save_dir="~/Downloads/articles")
```

### Local documents about a topic → manifest

```python
from contaix import find_documents
from contaix.finding import judge_sample

manifest = find_documents(
    "topic",
    roots=["~/Documents"],
    hints=["term"],
    manifest_path="manifest.jsonl",
    log_path="search_log.jsonl",
)
judge_sample(manifest, judge=lambda entry: True, n=20)  # precision of the core ring
```

Recall by `mdfind` plus `rg` on macOS, else `rg` (pass `searcher=` for another); the default reader (`document_reader`) handles plain text and extracts PDF, Word, Excel, PowerPoint and notebook text with `bytes_to_markdown`’s in-process converters that are installed (a kind without one stays `extraction_empty`; e-books, ODT, RTF and HTML run `pandoc`/`calibre` without a time limit, so they are opt-in through `document_reader(converters=...)`); whole-word and hint matching give each file a ring (`core`, `related`, `doubtful`; with `second_ring=True` a fourth, `second`: files that never mention the topic but hold several terms that are common in the core files and rare elsewhere, see `contaix.secondring`); identical content is kept once with all its paths. Cloud stubs (a `.gdoc` pointer, an iCloud `.name.icloud` placeholder, a macOS dataless file) are not read by `find_documents`, since reading would download them: they are found by file name, kept in the `doubtful` ring with a `cloud_stub` entry (`rule`, and the document id when the pointer has one), and the rules are data (`cloud_stub_rules=`, see `contaix.cloudstubs`). Limit: `rg` opens every file it searches, so over an iCloud or Dropbox folder on macOS use `searcher=mdfind_searcher` or put the folder in `noise_dirs`.

## Package Map

```default
contaix/
  web.py           # site_to_markdown, find_llms_full_url, RSC extraction
  code.py          # code_aggregate, PackageCodeContexts, GitHub fetch
  markdown.py      # bytes_to_markdown (delegates to dn.src)
  urls.py          # extract_urls, verify_urls, download_articles
  finding.py       # find_documents, judge_sample (local files about a topic)
  secondring.py    # second_ring: files sharing the core ring's vocabulary
  cloudstubs.py    # rules for pointer/placeholder files found by name, never read
  aggregation.py   # aggregate_store with deduplication and chunking
  util.py          # markdown_of_site, scrape utilities, clipboard helpers
  skills.py        # discover/install OTHER ecosystem packages' skills
```

contaix’s own agent skills live at the repo root in `skills/` (gh-distributed —
see the Skills section above), symlinked into `.claude/skills/`.

## Architecture

- Functions are the primary interface; classes are reserved for stateful
  workflows (e.g. `PackageCodeContexts`).
- `dol` store abstractions for file/data access throughout.
- Smart defaults with keyword-only configurability — out of the box for
  common cases, fully parameterizable when needed.
- Pure transforms live in domain packages (`dn`, `pdfdol`); contaix is the
  orchestration and UX layer.

## Optional dependencies

- `pdfdol` — for `download_articles` and PDF round-trips
  (`pip install contaix[pdf]`)
- `dn[all]` — for the full set of file-format converters
  (`pip install contaix[all]`)

## Related packages

- [`dn`](https://github.com/thorwhalen/dn) — pure markdown conversion and repair
- [`pdfdol`](https://github.com/thorwhalen/pdfdol) — PDF reading, writing, and
  format conversion
- [`dol`](https://github.com/i2mint/dol) — store abstractions used everywhere
- [`scraped`](https://github.com/thorwhalen/scraped) — scraping primitives
- [`hubcap`](https://github.com/thorwhalen/hubcap) — GitHub repo access
