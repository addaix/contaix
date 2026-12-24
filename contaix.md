> built 2026-12-24 17:17 UTC from f94637e (main) · contaix 0.0.53. Details: build_info.json

# index.html.md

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


# api.html.md

# API reference

| [`contaix`](_autosummary/contaix.html.md#module-contaix)   | Tools to make contexts (knowledge bases for AI agents)   |
|---------------------------------------------------------------------------|----------------------------------------------------------|


# _autosummary/contaix.html.md

# contaix

Tools to make contexts (knowledge bases for AI agents)

### Examples

Download all articles from a markdown string and save them as PDF files:

```pycon
>>> download_articles(md_string)
```

Verify URLs in a markdown string by checking their status codes
(useful when trying to verify if AI hallucinated the urls)

```pycon
>>> verify_urls(md_string)
```

Make an md file with all the code in a directory:

```pycon
>>> md_string = code_aggregate(package_or_folder_or_github_url)
```

### Modules

| [`aggregation`](_autosummary/contaix.aggregation.html.md#module-contaix.aggregation)   | Tools for aggregating contexts                                                         |
|-------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`cloudstubs`](_autosummary/contaix.cloudstubs.html.md#module-contaix.cloudstubs)     | Cloud stubs: files that point at a document without holding it.                        |
| [`code`](_autosummary/contaix.code.html.md#module-contaix.code)                 | Tools to make AI contexts from code bases                                              |
| [`finding`](_autosummary/contaix.finding.html.md#module-contaix.finding)           | Find the local documents about a topic, and leave a catalogue a later step can read.   |
| [`htmlmd`](_autosummary/contaix.htmlmd.html.md#module-contaix.htmlmd)             | Light html -> markdown: no web-scraping stack, optional sanitising for untrusted html. |
| [`markdown`](_autosummary/contaix.markdown.html.md#module-contaix.markdown)         | Converting things to markdown                                                          |
| [`secondring`](_autosummary/contaix.secondring.html.md#module-contaix.secondring)     | The second ring: files that never contain the topic but share its vocabulary.          |
| [`skills`](_autosummary/contaix.skills.html.md#module-contaix.skills)             | Skill discovery and installation for the contaix ecosystem.                            |
| [`urls`](_autosummary/contaix.urls.html.md#module-contaix.urls)                 | Work with urls                                                                         |
| [`util`](_autosummary/contaix.util.html.md#module-contaix.util)                 | General utilities for contaix                                                          |
| [`web`](_autosummary/contaix.web.html.md#module-contaix.web)                   | Web content extraction and aggregation tools.                                          |


# _autosummary/contaix.aggregation.html.md

# contaix.aggregation

Tools for aggregating contexts

### Functions

| [`aggregate_store`](_autosummary/contaix.aggregation.html.md#contaix.aggregation.aggregate_store)(store, \*[, ...])   | Aggregates and processes text files from a store.   |
|--------------------------------------------------------------------------------------|-----------------------------------------------------|

### contaix.aggregation.aggregate_store(store, `*`, min_number_of_duplicated_lines=None, max_num_characters=None, exclude=None, chk_size=None, egress=None, \*\*store_aggregate_kwargs)

Aggregates and processes text files from a store.

* **Parameters:**
  * **store** ([`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)) – The source store (e.g., TextFiles instance)
  * **min_number_of_duplicated_lines** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – If not None, minimum block size for deduplication.
  * **max_num_characters** ([`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Maximum number of characters per file.
  * **exclude** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Set of filenames to exclude.
  * **chk_size** ([*int*](https://docs.python.org/3/builtins/functions.html#int)) – Chunk size for aggregation. If None, won’t chunk
  * **egress** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Template for output filenames or function to call on each chunk
  * **\*\*store_aggregate_kwargs** – Additional keyword arguments to pass to store_aggregate.


# _autosummary/contaix.cloudstubs.html.md

# contaix.cloudstubs

Cloud stubs: files that point at a document without holding it.

A Google `.gdoc` is a small JSON pointer, an iCloud placeholder is a `.name.icloud`
file, and a macOS “dataless” file has a name and a size but no bytes on disk until it is
opened (which downloads it). None of them can be searched or read for text, and reading a
dataless file would fetch it from the cloud. [`find_documents`](_autosummary/contaix.finding.html.md#contaix.finding.find_documents) therefore catalogues them **by name**, with the document
id when the pointer carries one, and never reads their content.

What counts as a stub is data: `DFLT_CLOUD_STUB_RULES` is a tuple of dicts, one per
kind, each with a `name` and any of

- `suffixes`: the file name ends with one of these (case-insensitive);
- `name_pattern`: a regex the file name must match (`real` names the placeholder’s real
  file);
- `stat_flags`: a bit mask; the file’s `st_flags` (macOS/BSD) must have one of its bits;
- `pointer`: the pointer file is small JSON; read it (at most
  `DFLT_MAX_POINTER_BYTES`) for its `doc_id`.

A file named like a pointer but holding real text is still catalogued as a stub (with no
`doc_id`): the name is the rule. The catalogue keeps the document id and nothing else
of a pointer (no URL, no account email, no resource key: older pointers carry them in
the query string).

```pycon
>>> rule_for("/x/Notes.gdoc", stat=lambda p: type("S", (), {"st_flags": 0})())["name"]
'google-docs-pointer'
>>> rule_for("/x/.Report.pdf.icloud", stat=lambda p: type("S", (), {"st_flags": 0})())["real"]
'Report.pdf'
>>> rule_for("/x/plain.md", stat=lambda p: type("S", (), {"st_flags": 0})()) is None
True
```

### Module Attributes

| [`SF_DATALESS`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.SF_DATALESS)         | the file's data is not on this disk (it is fetched when read).                                     |
|----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`DFLT_DATALESS_RULES`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.DFLT_DATALESS_RULES) | a file they match has no bytes on this disk, and a searcher that opens it makes macOS download it. |

### Functions

| [`read_pointer`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.read_pointer)(path, \*[, max_bytes])              | The `doc_id` of a JSON pointer file (a `.gdoc`); `{}` when it has none or is not small JSON.   |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`rule_for`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.rule_for)(path, \*[, rules, stat])                | The first rule `path` matches, with what the name told (`real`), or None.                      |
| [`stub_entry`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.stub_entry)(path, rule, \*[, size, read_pointer]) | The manifest entry of a stub: found by name, never read (beyond a small pointer).              |
| [`stub_name_hits`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.stub_name_hits)(topic, roots, \*[, skip, ...])    | Stubs whose **file name** contains `topic` (case-insensitive) under `roots`.                   |

### contaix.cloudstubs.DFLT_DATALESS_RULES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict), ...]* *= ({'name': 'dataless', 'stat_flags': 1073741824},)*

a file they match
has no bytes on this disk, and a searcher that opens it makes macOS download it.

* **Type:**
  The rules of `DFLT_CLOUD_STUB_RULES` that need the file’s flags

### contaix.cloudstubs.SF_DATALESS *= 1073741824*

the file’s data is not on this disk (it is fetched when read).

* **Type:**
  macOS `SF_DATALESS`

### contaix.cloudstubs.read_pointer(path, `*`, max_bytes=65536)

The `doc_id` of a JSON pointer file (a `.gdoc`); `{}` when it has none or is
not small JSON. Nothing else is kept: pointers also hold an account email and a URL
that may carry one, which a catalogue has no use for.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### contaix.cloudstubs.rule_for(path, \*, rules=({'name': 'google-docs-pointer', 'pointer': True, 'suffixes': ('.gdoc', '.gsheet', '.gslides', '.gdraw', '.gform', '.gmap', '.gsite')}, {'name': 'icloud-placeholder', 'name_pattern': '^\\\\.(?P<real>.+)\\\\.icloud$'}, {'name': 'dataless', 'stat_flags': 1073741824}), stat=<built-in function stat>)

The first rule `path` matches, with what the name told (`real`), or None.

`stat` is only called when a rule needs the file’s flags; a file that cannot be
stat’ed is not a stub.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### contaix.cloudstubs.stub_entry(path, rule, \*, size=0, read_pointer=<function read_pointer>)

The manifest entry of a stub: found by name, never read (beyond a small pointer).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### contaix.cloudstubs.stub_name_hits(topic, roots, \*, skip=<function <lambda>>, rules=({'name': 'google-docs-pointer', 'pointer': True, 'suffixes': ('.gdoc', '.gsheet', '.gslides', '.gdraw', '.gform', '.gmap', '.gsite')}, {'name': 'icloud-placeholder', 'name_pattern': '^\\\\.(?P<real>.+)\\\\.icloud$'}, {'name': 'dataless', 'stat_flags': 1073741824}), stat=<built-in function stat>)

Stubs whose **file name** contains `topic` (case-insensitive) under `roots`.

A stub has no text for a searcher to find, so the name is all the recall stage has.
A folder is not entered when `skip(path relative to its root, with ``/` separators)\`\` says so (the noise
folders); only files whose name already contains the topic are stat’ed. A folder
that cannot be listed is logged and skipped.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/contaix.code.html.md

# contaix.code

Tools to make AI contexts from code bases

### Module Attributes

| [`BINARY_SNIFF_BYTES`](_autosummary/contaix.code.html.md#contaix.code.BINARY_SNIFF_BYTES)              | How many leading bytes [`is_binary_file()`](_autosummary/contaix.code.html.md#contaix.code.is_binary_file) reads.                                                                                            |
|----------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_AGGREGATE_EXCLUDE_PATTERNS`](_autosummary/contaix.code.html.md#contaix.code.DFLT_AGGREGATE_EXCLUDE_PATTERNS) | Default regex patterns matching section paths that are (almost) never useful as AI context: vendored deps, VCS internals, build/cache outputs, lockfiles, and minified bundles/sourcemaps. |
| [`FENCE_LANGUAGES`](_autosummary/contaix.code.html.md#contaix.code.FENCE_LANGUAGES)                 | Code-fence language by file extension (the name GitHub's renderer knows); anything else gets a bare fence.                                                                                 |
| [`REPOMIX_SPEC`](_autosummary/contaix.code.html.md#contaix.code.REPOMIX_SPEC)                    | The repomix release [`repomix_packer()`](_autosummary/contaix.code.html.md#contaix.code.repomix_packer) runs (weighed in addaix/contaix#25).                                                                 |
| [`packers`](_autosummary/contaix.code.html.md#contaix.code.packers)                         | Named alternatives to the built-in walker for `code_aggregate(packer=...)`.                                                                                                                |

### Functions

| [`code_aggregate`](_autosummary/contaix.code.html.md#contaix.code.code_aggregate)(code_src, \*[, egress, ...])     | Aggregates all code segments from the given code source (folder, github url, store).                                                         |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| [`fence_language`](_autosummary/contaix.code.html.md#contaix.code.fence_language)(path)                            | The code-fence language for `path`, from its extension ('' when unknown).                                                                    |
| [`fenced_item`](_autosummary/contaix.code.html.md#contaix.code.fenced_item)(key, value)                         | One aggregate section: `## key` then the content in a fence of its language.                                                                 |
| [`git_tracked_files`](_autosummary/contaix.code.html.md#contaix.code.git_tracked_files)(rootdir)                      | The files under `rootdir` git would track, relative to it; None for no filtering.                                                            |
| [`is_binary_file`](_autosummary/contaix.code.html.md#contaix.code.is_binary_file)(path)                            | True when the first bytes of `path` hold a NUL (git's own heuristic).                                                                        |
| [`is_local_pkg_name`](_autosummary/contaix.code.html.md#contaix.code.is_local_pkg_name)(name)                         | Returns True if and only if name is the name of a local package.                                                                             |
| [`iter_pruned_aggregate_lines`](_autosummary/contaix.code.html.md#contaix.code.iter_pruned_aggregate_lines)(lines, \*[, ...])   | Stream `lines` of an aggregated-code markdown, yielding only the lines that belong to sections whose header path does *not* match `exclude`. |
| [`prune_code_aggregate`](_autosummary/contaix.code.html.md#contaix.code.prune_code_aggregate)(src, \*[, exclude, ...])   | Remove bloated sections (vendored deps, build output, lockfiles, minified bundles, ...) from an aggregated-code markdown.                    |
| [`repomix_packer`](_autosummary/contaix.code.html.md#contaix.code.repomix_packer)(rootdir, \*[, compress])         | Pack `rootdir` with [repomix](https://github.com/yamadashy/repomix) (MIT, Node).                                                             |
| [`resolve_code_source`](_autosummary/contaix.code.html.md#contaix.code.resolve_code_source)(code_src[, keys_filt, ...]) | Will resolve code_src to a Mapping whose values are the code strings                                                                         |
| [`resolve_code_source_dir_path`](_autosummary/contaix.code.html.md#contaix.code.resolve_code_source_dir_path)(code_src)          | Resolves code_src to a directory path string.                                                                                                |

### Classes

| [`PackageCodeContexts`](_autosummary/contaix.code.html.md#contaix.code.PackageCodeContexts)([save_folder])   | Manages aggregation and saves of the code of local packages   |
|---------------------------------------------------------------------------------------|---------------------------------------------------------------|

### contaix.code.BINARY_SNIFF_BYTES *= 8000*

How many leading bytes [`is_binary_file()`](_autosummary/contaix.code.html.md#contaix.code.is_binary_file) reads.

### contaix.code.DFLT_AGGREGATE_EXCLUDE_PATTERNS *= ('(^|/)node_modules/', '(^|/)\\\\.git/', '(^|/)bower_components/', '(^|/)(dist|build|out|target|\\\\.next|\\\\.nuxt|\\\\.turbo|\\\\.cache|\\\\.parcel-cache|coverage|_\_pycache_\_|\\\\.pytest_cache|\\\\.mypy_cache|\\\\.tox|\\\\.venv|venv|site-packages|vendor)/', '(^|/)(package-lock\\\\.json|yarn\\\\.lock|pnpm-lock\\\\.yaml|npm-shrinkwrap\\\\.json|poetry\\\\.lock|Pipfile\\\\.lock|Cargo\\\\.lock|composer\\\\.lock|Gemfile\\\\.lock|go\\\\.sum)$', '\\\\.min\\\\.(js|mjs|cjs|css)$', '\\\\.(js|mjs|cjs|css)\\\\.map$', '\\\\.map$')*

Default regex patterns matching section paths that are (almost) never useful as AI
context: vendored deps, VCS internals, build/cache outputs, lockfiles, and minified
bundles/sourcemaps. Patterns are matched (`re.search`) against each section’s path.

### contaix.code.FENCE_LANGUAGES *= {'.bash': 'bash', '.c': 'c', '.cfg': 'ini', '.cjs': 'javascript', '.cpp': 'cpp', '.css': 'css', '.go': 'go', '.h': 'c', '.hpp': 'cpp', '.html': 'html', '.ini': 'ini', '.ipynb': 'json', '.java': 'java', '.js': 'javascript', '.json': 'json', '.jsx': 'jsx', '.kt': 'kotlin', '.md': 'markdown', '.mjs': 'javascript', '.py': 'python', '.pyi': 'python', '.rb': 'ruby', '.rs': 'rust', '.rst': 'rst', '.scss': 'scss', '.sh': 'bash', '.sql': 'sql', '.swift': 'swift', '.toml': 'toml', '.ts': 'typescript', '.tsx': 'tsx', '.txt': 'text', '.yaml': 'yaml', '.yml': 'yaml', '.zsh': 'bash'}*

Code-fence language by file extension (the name GitHub’s renderer knows); anything
else gets a bare fence.

### *class* contaix.code.PackageCodeContexts(save_folder='.')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Manages aggregation and saves of the code of local packages

#### multiple_pkgs_code(name=None, pkgs=(), `*`, pkg_secion_marker='#', section_sepator='\\n\\n\\n')

Aggregates the code of multiple local packages in separate sections.
Saves the result to a file if a name is provided.

#### save_multiple_pkgs_code(name=None, pkgs=(), `*`, pkg_secion_marker='#', section_sepator='\\n\\n\\n')

Aggregates the code of multiple local packages in separate sections.
Saves the result to a file if a name is provided.

#### save_single(pkg)

Aggregates and saves the code of a single local package.

### Example

To save a single package’s code in a single file, in the current folder:

```pycon
>>> PackageCodeContexts().save_single('aix')
```

or, to save multiple package’s code in a single file, in a specific folder.

```pycon
>>> PackageCodeContexts('some/folder/path').save_multiple_pkgs_code(['aix', 'dol'])
```

### contaix.code.REPOMIX_SPEC *= 'repomix@1.19.0'*

The repomix release [`repomix_packer()`](_autosummary/contaix.code.html.md#contaix.code.repomix_packer) runs (weighed in addaix/contaix#25).

### contaix.code.code_aggregate(code_src, \*, egress=<function identity>, kv_to_item=<function fenced_item>, keys_filt='\\\\.py$', keys_exclude=None, include_readme=<function \_readme_from_parent_dir>, packer=None, \*\*store_aggregate_kwargs)

Aggregates all code segments from the given code source (folder, github url, store).

This is useful when you want to use AI to search and respond to questions about a
specific code base.

* **Parameters:**
  * **code_src** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – A dictionary where keys are references to the code (e.g., paths)
    and values are code snippets or content.
  * **egress** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – A function to apply to the aggregate before returning.
    If a string, the aggregate will be saved to the file.
  * **kv_to_item** (*Callable*) – A function that converts a key-value pairs to the
    items that should be aggregated.
  * **keys_filt** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – A function or regex string to filter the keys of the code store.
    If a string, it will be compiled to a regex pattern.
  * **keys_exclude** – Optional regex string, iterable of regex strings, or `path->bool`
    predicate identifying keys to *exclude* from the aggregate (applied
    after `keys_filt`). Use `DFLT_AGGREGATE_EXCLUDE_PATTERNS` to
    skip vendored deps, build outputs, lockfiles and minified bundles.
  * **include_readme** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)) – A function that takes the code_store as input and returns
    the content of a README file to include in the aggregate.
    If None, no README will be included.
  * **packer** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`None`](https://docs.python.org/3/builtins/constants.html#None), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – None (default) for the built-in walker, which honours `.gitignore`,
    skips binary files and fences each file in its language. `"repomix"`
    (a name in [`packers`](_autosummary/contaix.code.html.md#contaix.code.packers)) or any `folder -> str` callable packs the
    resolved folder instead; `keys_filt`, `keys_exclude`,
    `include_readme` and `kv_to_item` then do not apply, `egress` does.
  * **\*\*store_aggregate_kwargs** – Additional keyword arguments to pass to store_aggregate.
* **Return type:**
  [*Any*](https://docs.python.org/3/library/typing.html#typing.Any)

See dol.store_aggregate for more details.

* **Returns:**
  The aggregated code content, or the result of the egress function.
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### Example

```pycon
>>> code_src = {
...     'module1.py': 'def foo(): pass',
...     'module2.py': 'def bar(): pass',
...     'module3.py': 'class Baz: pass',
... }
>>> print(code_aggregate(code_src))
## module1.py
```

```python
def foo(): pass
```

<BLANKLINE>
## module2.py
<BLANKLINE>

```python
def bar(): pass
```

<BLANKLINE>
## module3.py
<BLANKLINE>

```python
class Baz: pass
```

Here, let’s input an imported (third party) package, and have the function save the
result to a temporary file

```pycon
>>> from tempfile import NamedTemporaryFile
>>> temp_file_name = NamedTemporaryFile().name
>>> import aix
>>> _  = code_aggregate(aix, egress=temp_file_name)
>>> print(open(temp_file_name).read(15))
## __init__.py
```

#### TIP
You can also import directly from the name (string) of the package by doing
`code_aggregate(__import__('aix'))` or more robustly,
`importlib.import_module('aix')`.

If you have hubcap installed, you can even get an aggregate of code from a GitHub
repository.

```pycon
>>> string = code_aggregate('https://github.com/thorwhalen/aix')
```

### contaix.code.fence_language(path)

The code-fence language for `path`, from its extension (’’ when unknown).

```pycon
>>> fence_language('pkg/mod.py'), fence_language('src/App.tsx'), fence_language('LICENSE')
('python', 'tsx', '')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.code.fenced_item(key, value)

One aggregate section: `## key` then the content in a fence of its language.

A fence longer than any backtick run in the content is used, so a Markdown file
that holds its own code blocks does not close the section early.

```pycon
>>> print(fenced_item('a.py', 'x = 1'))
## a.py
```

```python
x = 1
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.code.git_tracked_files(rootdir)

The files under `rootdir` git would track, relative to it; None for no filtering.

Untracked files count unless `.gitignore` (or `.git/info/exclude`, or the global
excludes file) ignores them, which is what a reader of the repo would see.

None (no filtering) outside a work tree, without git, and when `rootdir` is itself
ignored by the enclosing repo (a package in an in-repo `.venv`, a vendored tree):
the enclosing repo’s rules then say nothing about what is inside it, and applying
them would drop every file.

```pycon
>>> git_tracked_files('/') is None or isinstance(git_tracked_files('/'), frozenset)
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)]

### contaix.code.is_binary_file(path)

True when the first bytes of `path` hold a NUL (git’s own heuristic).

```pycon
>>> import tempfile, os
>>> with tempfile.NamedTemporaryFile(delete=False) as f:
...     _ = f.write(bytes([0x89, 0x50, 0, 0]))
>>> is_binary_file(f.name)
True
>>> os.unlink(f.name)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### contaix.code.is_local_pkg_name(name)

Returns True if and only if name is the name of a local package.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### contaix.code.iter_pruned_aggregate_lines(lines, `*`, exclude=('(^|/)node_modules/', '(^|/)\\\\.git/', '(^|/)bower_components/', '(^|/)(dist|build|out|target|\\\\.next|\\\\.nuxt|\\\\.turbo|\\\\.cache|\\\\.parcel-cache|coverage|_\_pycache_\_|\\\\.pytest_cache|\\\\.mypy_cache|\\\\.tox|\\\\.venv|venv|site-packages|vendor)/', '(^|/)(package-lock\\\\.json|yarn\\\\.lock|pnpm-lock\\\\.yaml|npm-shrinkwrap\\\\.json|poetry\\\\.lock|Pipfile\\\\.lock|Cargo\\\\.lock|composer\\\\.lock|Gemfile\\\\.lock|go\\\\.sum)$', '\\\\.min\\\\.(js|mjs|cjs|css)$', '\\\\.(js|mjs|cjs|css)\\\\.map$', '\\\\.map$'), header_prefix='## ', fence='\`\`\`', on_drop=None)

Stream `lines` of an aggregated-code markdown, yielding only the lines that
belong to sections whose header path does *not* match `exclude`.

A section header is detected *structurally*: a `header_prefix` line whose remainder
looks like a file path **and** whose next non-blank line opens a code fence. This is
deliberately not a simple “toggle on every fence” scheme – file *content* in these
aggregates routinely contains stray `` lines (vendored ``.md`/`.ts`/`.json`),
which corrupts fence-toggle state and lets bloat slip through. Requiring the
header-then-fence signature makes section boundaries robust to that.

Because it consumes and produces a line iterable, it works equally on a small
in-memory string (via `str.splitlines(keepends=True)`) and on a multi-gigabyte
file (by iterating the open file object), never holding more than a handful of lines.

* **Parameters:**
  * **lines** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Iterable of lines. Whatever line endings are present are preserved.
  * **exclude** – Regex string, iterable of regex strings, or `path->bool` predicate
    selecting sections to drop. Defaults to `DFLT_AGGREGATE_EXCLUDE_PATTERNS`.
  * **header_prefix** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Prefix marking a section header; the remainder is the path.
  * **fence** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Code-fence marker that opens a section’s content block.
  * **on_drop** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – Optional callback invoked with each dropped section’s path (useful for
    logging/counting what was removed).
* **Yields:**
  The lines to keep, in original order.
* **Return type:**
  [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### Example

```pycon
>>> md = '''## a.py
...
... ```python
... x = 1  # a heading-looking line: ## not a header
... ```
...
... ## node_modules/dep/index.js
...
... ```python
... huge minified bundle
... ```
... '''
>>> kept = ''.join(iter_pruned_aggregate_lines(md.splitlines(keepends=True)))
>>> '## a.py' in kept and 'x = 1' in kept
True
>>> 'node_modules' in kept
False
```

### contaix.code.packers *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)* *= {'repomix': <function repomix_packer>}*

Named alternatives to the built-in walker for `code_aggregate(packer=...)`. A packer
takes a folder and returns the packed text.

### contaix.code.prune_code_aggregate(src, \*, exclude=('(^|/)node_modules/', '(^|/)\\\\.git/', '(^|/)bower_components/', '(^|/)(dist|build|out|target|\\\\.next|\\\\.nuxt|\\\\.turbo|\\\\.cache|\\\\.parcel-cache|coverage|_\_pycache_\_|\\\\.pytest_cache|\\\\.mypy_cache|\\\\.tox|\\\\.venv|venv|site-packages|vendor)/', '(^|/)(package-lock\\\\.json|yarn\\\\.lock|pnpm-lock\\\\.yaml|npm-shrinkwrap\\\\.json|poetry\\\\.lock|Pipfile\\\\.lock|Cargo\\\\.lock|composer\\\\.lock|Gemfile\\\\.lock|go\\\\.sum)$', '\\\\.min\\\\.(js|mjs|cjs|css)$', '\\\\.(js|mjs|cjs|css)\\\\.map$', '\\\\.map$'), egress=<function identity>, header_prefix='## ', fence='\`\`\`', on_drop=None)

Remove bloated sections (vendored deps, build output, lockfiles, minified
bundles, …) from an aggregated-code markdown.

This is the post-hoc complement to `code_aggregate`’s `keys_exclude`: use it to
slim down an aggregate that was already generated (e.g. one that accidentally
included a `node_modules/` tree). It streams, so it handles arbitrarily large
files.

* **Parameters:**
  * **src** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – The aggregate as a markdown string, a path to a markdown file, or any
    iterable of lines.
  * **exclude** – Sections to drop (see `iter_pruned_aggregate_lines`).
  * **egress** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – What to do with the result. The default (`identity`) returns the
    pruned markdown as a string. Pass a filepath string to stream the result to
    that file (memory-safe for huge inputs) and return the filepath. It may
    be the file `src` names: it is written once all of `src` is read.
  * **header_prefix** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Aggregate format markers (see `iter_pruned_aggregate_lines`).
  * **fence** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Aggregate format markers (see `iter_pruned_aggregate_lines`).
  * **on_drop** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – Optional callback invoked with each dropped section’s path.
* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
* **Returns:**
  The pruned markdown string, or the output filepath when `egress` is a path.

### Example

```pycon
>>> md = "## keep.py\n\n```python\nok\n```\n## dist/bundle.js\n\n```python\nx\n```\n"
>>> "dist/bundle.js" in prune_code_aggregate(md)
False
```

### contaix.code.repomix_packer(rootdir, `*`, compress=False)

Pack `rootdir` with [repomix](https://github.com/yamadashy/repomix) (MIT, Node).

Adds what the built-in walker does not do: Secretlint’s secret scan and, with
`compress=True`, Tree-sitter compression of code. Runs `npx` (so it needs Node)
on the pinned [`REPOMIX_SPEC`](_autosummary/contaix.code.html.md#contaix.code.REPOMIX_SPEC).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.code.resolve_code_source(code_src, keys_filt=<function <lambda>>, \*, keys_exclude=None, respect_gitignore=True, skip_binary=True)

Will resolve code_src to a Mapping whose values are the code strings

* **Parameters:**
  * **code_src** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – The source of the code. Can be an explicit `Mapping`,
    a directory path string,
    a GitHub URL,
    or an imported package (must contain a \_\_path_\_ atribute)
  * **keys_filt** (*Callable*) – A function or regex string to filter the keys of the code store.
    If a string, it will be compiled to a regex pattern.
  * **keys_filt** – A function to filter the keys. Defaults to lambda x: x.endswith(‘.py’).
  * **keys_exclude** – Optional regex string, iterable of regex strings, or `path->bool`
    predicate identifying keys to *exclude* (e.g. vendored deps, build outputs).
    Applied on top of (after) `keys_filt`. Pass
    `DFLT_AGGREGATE_EXCLUDE_PATTERNS` to skip the usual bloat.
  * **respect_gitignore** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – For a folder inside a git work tree, keep only the files git
    would track (`git ls-files --cached --others --exclude-standard`), so

    ```
    ``
    ```

    .gitignore\`\`d build outputs and vendored trees never enter. A no-op outside
    a work tree or without git.
  * **skip_binary** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – For a folder, drop files whose first bytes hold a NUL (images,
    compiled files, archives).
* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

### contaix.code.resolve_code_source_dir_path(code_src)

Resolves code_src to a directory path string.
If the input is a package object or name, it will return the local path where
the package is located.
If the input is a github URL, this repository will be DOWNLOAD to a local
temporary directory and the path of that directory will be returned.

* **Parameters:**
  **code_src** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – The source of the code. Can be
  a directory path string,
  a GitHub URL,
  or an imported package (must contain a \_\_path_\_ atribute)
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The resolved directory path.
* **Raises:**
  [**AssertionError**](https://docs.python.org/3/builtins/exceptions.html#AssertionError) – If the resolved path is not a valid directory.


# _autosummary/contaix.finding.html.md

# contaix.finding

Find the local documents about a topic, and leave a catalogue a later step can read.

```pycon
>>> manifest = find_documents("topic", roots=["~/Documents"], hints=["term"])
```

The procedure, one seam per stage:

1. **Recall** (`searcher`): which files may mention the topic. The default is chosen by
   availability: Spotlight (`mdfind`, reaches text inside Office/PDF files) where it
   exists, else ripgrep (`rg`, plain-text files). Noise and cache folders are data
   (`DFLT_NOISE_DIRS`), not code.
2. **Precision** (`read_text`): whole-word matching of the topic and a list of
   co-occurring `hints`, giving each file a ring: `core` (whole word, hints
   present), `related` (whole word, hints missing) or `doubtful` (no whole word, or
   the text could not be read). The default reader ([`document_reader()`](_autosummary/contaix.finding.html.md#contaix.finding.document_reader)) extracts
   PDF, Office and notebook text with `contaix`’s own `bytes_to_markdown` converters.
3. **Dedupe** by sha256, keeping every path of identical content.
4. **Cloud stubs** ([`contaix.cloudstubs`](_autosummary/contaix.cloudstubs.html.md#module-contaix.cloudstubs)): `.gdoc` pointers and dataless
   placeholders are not read by this module (reading would download them), so they are
   catalogued by name, with their document id, in the `doubtful` ring. `rg_searcher`
   lists the files first and never hands `rg` a dataless one (on macOS; its
   `skip_rules`), so a search over an iCloud or Dropbox folder does not download what the
   person left in the cloud. A searcher of your own that opens files should do the same, or
   use `searcher=mdfind_searcher` (it queries the index) over such folders.
5. **Manifest and search log**, written as JSONL when paths are given.

[`judge_sample()`](_autosummary/contaix.finding.html.md#contaix.finding.judge_sample) measures precision: it draws `n` entries with a fixed seed, asks
a `judge` (a person or a model) whether each is relevant, and records the answer.

1. **Second ring** (`second_ring=True`, [`contaix.secondring`](_autosummary/contaix.secondring.html.md#module-contaix.secondring)): files that never
   contain the keyword but share the topic’s vocabulary, found from terms that co-occur in
   the core ring and are rare elsewhere; ring `second`.

```pycon
>>> _whole_word_count("The Topic is here; topical is not", "topic")
1
>>> _whole_word_count("鯨の歌", "鯨")
1
>>> _ring("a topic and a term", "topic", ["term"])
('core', 1)
>>> _ring("a topic alone", "topic", ["term"])
('related', 0)
>>> _ring("nothing", "topic", [])
('doubtful', 0)
```

### Module Attributes

| [`DFLT_NOISE_DIRS`](_autosummary/contaix.finding.html.md#contaix.finding.DFLT_NOISE_DIRS)         | Folders that hold no one's documents (build output, caches, vendored code).               |
|--------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`DFLT_RG_BATCH`](_autosummary/contaix.finding.html.md#contaix.finding.DFLT_RG_BATCH)           | How many files one `rg` call is handed when the files are listed first (argv is bounded). |
| [`Searcher`](_autosummary/contaix.finding.html.md#contaix.finding.Searcher)                | the recall stage.                                                                         |
| [`TextReader`](_autosummary/contaix.finding.html.md#contaix.finding.TextReader)              | `path -> text` ("" when the file cannot be read as text).                                 |
| [`DFLT_BINARY_SUFFIXES`](_autosummary/contaix.finding.html.md#contaix.finding.DFLT_BINARY_SUFFIXES)    | without a converter they read as "" (`extraction_empty`), never as their raw syntax.      |
| [`DFLT_CONVERTED_SUFFIXES`](_autosummary/contaix.finding.html.md#contaix.finding.DFLT_CONVERTED_SUFFIXES) | those that run in this process.                                                           |

### Functions

| [`default_searcher`](_autosummary/contaix.finding.html.md#contaix.finding.default_searcher)(\*[, system, which])             | The strongest available searcher: on macOS `mdfind` (it reads inside Office and PDF files) together with `rg` (which reaches what Spotlight does not index); else `rg`.                                                                                  |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`document_reader`](_autosummary/contaix.finding.html.md#contaix.finding.document_reader)(\*[, converters, max_bytes, ...]) | The default `read_text`: plain text as [`read_text_file()`](_autosummary/contaix.finding.html.md#contaix.finding.read_text_file) does, and for a suffix that `converters` knows (PDF, Word, Excel, PowerPoint, notebooks) the converted Markdown, cut to `max_bytes` characters. |
| [`find_documents`](_autosummary/contaix.finding.html.md#contaix.finding.find_documents)(topic, roots, \*[, hints, ...])    | Catalogue the files under `roots` that are about `topic`.                                                                                                                                                                                                |
| [`judge_sample`](_autosummary/contaix.finding.html.md#contaix.finding.judge_sample)(manifest, judge, \*[, n, seed, ...]) | Measure precision: draw `n` entries of the given `rings` (fixed `seed`, so the same sample is drawn again), ask `judge(entry) -> relevant` and record it.                                                                                                |
| [`mdfind_searcher`](_autosummary/contaix.finding.html.md#contaix.finding.mdfind_searcher)(topic, roots, \*[, ...])          | Recall with Spotlight (macOS): `kMDItemTextContent`, which reaches text inside Office, PDF and Keynote files.                                                                                                                                            |
| [`read_text_file`](_autosummary/contaix.finding.html.md#contaix.finding.read_text_file)(path, \*[, max_bytes])             | The start of `path` (at most `max_bytes`) decoded as text; "" for a binary file (PDF, Office...: pass a `read_text` that extracts their text) or an unreadable one.                                                                                      |
| [`rg_searcher`](_autosummary/contaix.finding.html.md#contaix.finding.rg_searcher)(topic, roots, \*[, noise_dirs, ...])  | Recall with ripgrep: files whose text contains `topic` (case-insensitive, literal) under each root, skipping `noise_dirs` below the root and ignoring `.gitignore`-style files (an ignored file is still the person's document).                         |
| [`union_searcher`](_autosummary/contaix.finding.html.md#contaix.finding.union_searcher)(\*searchers)                       | A searcher returning every path any of `searchers` finds (over-reporting is fine at the recall stage; the precision stage prunes).                                                                                                                       |

### contaix.finding.DFLT_BINARY_SUFFIXES *= frozenset({'doc', 'docx', 'epub', 'key', 'numbers', 'odp', 'ods', 'odt', 'pages', 'pdf', 'ppt', 'pptx', 'rtf', 'xls', 'xlsx', 'zip'})*

without a
converter they read as “” (`extraction_empty`), never as their raw syntax.

* **Type:**
  Formats whose bytes are not text even when they happen to hold no NUL

### contaix.finding.DFLT_CONVERTED_SUFFIXES *= ('pdf', 'docx', 'xlsx', 'pptx', 'ipynb')*

those that run in this process. `bytes_to_markdown`
also converts e-books, ODT, RTF and HTML by running `pandoc` or `calibre` with no
time limit, which a ranking pass over a whole home folder must not do unasked: pass
`converters=` to opt in.

* **Type:**
  The converters used by default

### contaix.finding.DFLT_NOISE_DIRS *= ('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo')*

Folders that hold no one’s documents (build output, caches, vendored code).

### contaix.finding.DFLT_RG_BATCH *= 500*

How many files one `rg` call is handed when the files are listed first (argv is bounded).

### contaix.finding.Searcher

the recall stage. Over-reporting is fine
(the precision stage prunes); missing files is not.

* **Type:**
  `(topic, roots, *, noise_dirs) -> paths`

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[…], [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### contaix.finding.TextReader

`path -> text` (”” when the file cannot be read as text).

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.finding.default_searcher(\*, system=None, which=<function which>)

The strongest available searcher: on macOS `mdfind` (it reads inside Office and
PDF files) together with `rg` (which reaches what Spotlight does not index); else
`rg`.

```pycon
>>> default_searcher(system="Linux", which=lambda c: "/x/" + c) is rg_searcher
True
>>> default_searcher(system="Darwin", which=lambda c: "/x/" + c).__name__
'mdfind_searcher+rg_searcher'
>>> default_searcher(system="Darwin", which=lambda c: c == "mdfind") is mdfind_searcher
True
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### contaix.finding.document_reader(`*`, converters=None, max_bytes=2000000, max_convert_bytes=50000000, binary_suffixes=frozenset({'doc', 'docx', 'epub', 'key', 'numbers', 'odp', 'ods', 'odt', 'pages', 'pdf', 'ppt', 'pptx', 'rtf', 'xls', 'xlsx', 'zip'}))

The default `read_text`: plain text as [`read_text_file()`](_autosummary/contaix.finding.html.md#contaix.finding.read_text_file) does, and for a
suffix that `converters` knows (PDF, Word, Excel, PowerPoint, notebooks) the
converted Markdown, cut to `max_bytes` characters.

`converters` maps a suffix (no dot) to `bytes -> str`; the default is the
in-process subset of `dn.src.dflt_converters` (what `contaix.bytes_to_markdown`
uses; [`DFLT_CONVERTED_SUFFIXES`](_autosummary/contaix.finding.html.md#contaix.finding.DFLT_CONVERTED_SUFFIXES)) with PDF OCR off. There is no time limit on a
conversion: a pathological file (a zip bomb under `max_convert_bytes`) can be slow. A converter whose library is not installed is simply absent, so that kind (any of
`binary_suffixes`) stays `extraction_empty` and its raw bytes are never ranked (no
new dependency). A conversion that raises, or a file over
`max_convert_bytes`, reads as `""` and is logged, never raised: one bad file must
not stop a search.

```pycon
>>> read = document_reader(converters={"x": lambda b: b.decode().upper()})
>>> import tempfile, pathlib
>>> f = pathlib.Path(tempfile.mkdtemp()) / "a.x"; _ = f.write_bytes(b"hello")
>>> read(f)
'HELLO'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.finding.find_documents(topic, roots, \*, hints=(), searcher=None, noise_dirs=('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo'), read_text=None, max_read_bytes=2000000, cloud_stub_rules=({'name': 'google-docs-pointer', 'pointer': True, 'suffixes': ('.gdoc', '.gsheet', '.gslides', '.gdraw', '.gform', '.gmap', '.gsite')}, {'name': 'icloud-placeholder', 'name_pattern': '^\\\\.(?P<real>.+)\\\\.icloud$'}, {'name': 'dataless', 'stat_flags': 1073741824}), stat=<built-in function stat>, second_ring=False, manifest_path=None, log_path=None)

Catalogue the files under `roots` that are about `topic`.

Returns the manifest: one dict per distinct content (sha256), sorted by ring
(core first) then path, with `paths` (every absolute, symlink-resolved path of
that content), `sha256`, `kind` (suffix), `size`, `ring`,
`hints_present`, `extraction_empty` (the text could not be read, so the ring is
only the recall stage’s guess) and `truncated` (the text reached
`max_read_bytes`, so a topic further in was not seen).

`read_text` (`path -> text`) is the precision stage’s reader: the default is
[`document_reader()`](_autosummary/contaix.finding.html.md#contaix.finding.document_reader) (plain text, and PDF/Office/notebook text through
`bytes_to_markdown`’s converters that are installed); a kind without a converter
stays `extraction_empty`. `cloud_stub_rules` (data, see [`contaix.cloudstubs`](_autosummary/contaix.cloudstubs.html.md#module-contaix.cloudstubs);
`()` turns them off) say which files are pointers or placeholders: those are never
read or hashed, are found by file name as well as by the searcher, and enter the
`doubtful` ring with a `cloud_stub` entry (`rule`, and `doc_id`/`url` or
`real_name` when known). `stat` is the seam for their flags. A file
that cannot be hashed (unreadable, or gone since the search) is skipped and listed
under `skipped` in the search log.

`second_ring` (`True`, or a dict of [`contaix.secondring.second_ring()`](_autosummary/contaix.secondring.html.md#contaix.secondring.second_ring)’s keyword
arguments) adds the files that share the core ring’s vocabulary without mentioning the
topic, with ring `second`, `vocabulary_hits` and `terms`; the vocabulary is in the
search log.

`manifest_path` (overwritten) and `log_path` (appended, so a search log keeps
its history) are JSONL; the log holds the query, scope, hit counts per stage and
per ring.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### contaix.finding.judge_sample(manifest, judge, `*`, n=20, seed=0, rings=('core',), log_path=None)

Measure precision: draw `n` entries of the given `rings` (fixed `seed`, so
the same sample is drawn again), ask `judge(entry) -> relevant` and record it.

Returns `dict(rings, sample_size, relevant, precision, judgments)`; precision is
`None` for an empty sample. Appended to `log_path` (JSONL) when given.

```pycon
>>> manifest = [dict(paths=[f"/f{i}"], ring="core") for i in range(4)]
>>> r = judge_sample(manifest, lambda e: e["paths"][0] != "/f0", n=10)
>>> r["sample_size"], r["relevant"], r["precision"]
(4, 3, 0.75)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### contaix.finding.mdfind_searcher(topic, roots, \*, noise_dirs=('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo'), run=<function run>, mdfind='mdfind')

Recall with Spotlight (macOS): `kMDItemTextContent`, which reaches text inside
Office, PDF and Keynote files. Paths under a noise folder (below the root) are
dropped afterwards. Spotlight silently returns nothing for places it does not
index, so on a Mac prefer [`default_searcher()`](_autosummary/contaix.finding.html.md#contaix.finding.default_searcher), which also runs `rg`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.finding.read_text_file(path, `*`, max_bytes=2000000)

The start of `path` (at most `max_bytes`) decoded as text; “” for a binary
file (PDF, Office…: pass a `read_text` that extracts their text) or an
unreadable one.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.finding.rg_searcher(topic, roots, \*, noise_dirs=('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo'), run=<function run>, rg='rg', skip_rules=None, stat=<built-in function stat>, batch_size=500, system=None)

Recall with ripgrep: files whose text contains `topic` (case-insensitive,
literal) under each root, skipping `noise_dirs` below the root and ignoring
`.gitignore`-style files (an ignored file is still the person’s document).
Binary files are not searched. `run` is the subprocess seam.

`rg` opens every file it searches, and opening a *dataless* file (an iCloud or
Dropbox online-only file) makes macOS download it. So where `skip_rules` is not
empty (default: [`DFLT_DATALESS_RULES`](_autosummary/contaix.cloudstubs.html.md#contaix.cloudstubs.DFLT_DATALESS_RULES) on macOS, none
elsewhere) the files are listed first (`rg --files`), those a rule matches (by
`stat`) are dropped, and `rg` searches the rest as an explicit list, `batch_size`
at a time. Dropped files have no text to find; `find_documents` catalogues them by
name.

A root that errors (permission denied on some file) still yields what `rg` found;
the error is logged and only a run that found nothing and failed raises.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.finding.union_searcher(\*searchers)

A searcher returning every path any of `searchers` finds (over-reporting is
fine at the recall stage; the precision stage prunes).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]


# _autosummary/contaix.htmlmd.html.md

# contaix.htmlmd

Light html -> markdown: no web-scraping stack, optional sanitising for untrusted html.

`import contaix.htmlmd` costs only `scraped.html_markdown` (`markdownify` and
`bs4`): no pandas, numpy, requests or notebook tooling. [`contaix.web`](_autosummary/contaix.web.html.md#module-contaix.web) re-exports
[`html_to_clean_markdown()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.html_to_clean_markdown), so existing imports keep working.

```pycon
>>> html_to_clean_markdown("<h1>Hi</h1><p>a <b>b</b></p>")
'# Hi\n\na **b**'
```

For html you do not trust, `sanitize=True` keeps only structure and words:

```pycon
>>> html_to_clean_markdown('<p onclick="x()">a</p><script>x()</script>', sanitize=True)
'a'
```

### Functions

| [`html_to_clean_markdown`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.html_to_clean_markdown)(html, \*[, ...])     | Convert HTML to clean markdown (via `markdownify`, MIT-licensed).                                                                                          |
|----------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`sanitize_html`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.sanitize_html)(text, \*[, rewrite_src, ...]) | The content of an html page as a safe fragment: structure and words, nothing live.                                                                         |
| [`html5lib_normalize`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.html5lib_normalize)(text, \*[, max_chars])   | Re-read `text` the way a browser does (the HTML5 tokenizer and tree builder of `html5lib`) and write it back as html the stdlib parser reads the same way. |
| [`hidden_classes_from_css`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.hidden_classes_from_css)(css)                | The class names a stylesheet hides outright, for `sanitize_html(hidden_classes=...)`.                                                                      |
| [`hidden_classes_from_html`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.hidden_classes_from_html)(page, \*[, ...])   | The classes a page's own css hides: pass it as `sanitize_html(hidden_classes=...)`.                                                                        |

### contaix.htmlmd.hidden_classes_from_css(css)

The class names a stylesheet hides outright, for `sanitize_html(hidden_classes=...)`.

A class-based `display: none` cannot be seen from the element, only from the page’s css, which
[`sanitize_html()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.sanitize_html) drops. This reads that css (a `<style>` body the caller extracted, or a
fetched sheet) and returns the classes of its top-level rules that hide with the same declarations
an inline style is judged by. Only a selector that is one class (`.promo`, `div.promo`) counts: a
descendant, pseudo-class or attribute selector does not hide every element of the class, and rules
inside a top-level at-rule (`@media print`) are not read. Nested rules count as rules of their own
(`.w { .promo {...} }`, `.promo { & {...} }`, `.promo { @media all {...} }`): a class hidden
somewhere is treated as hidden, the safe side for text an agent will read. Regex over text, no css parser.

```pycon
>>> sorted(hidden_classes_from_css(".sr, div.promo {display:none} .keep {color:red} p .x {display:none}"))
['promo', 'sr']
>>> hidden_classes_from_css("@media print { .only-print { display: none } }")
frozenset()
>>> sorted(hidden_classes_from_css(".w { .a { display:none } } .b { &{display:none} } .c { @media all { display:none } }"))
['a', 'b', 'c']
```

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.htmlmd.hidden_classes_from_html(page, \*, load_stylesheet=<function <lambda>>, max_stylesheets=32, max_chars=20000000, max_attrs=1000)

The classes a page’s own css hides: pass it as `sanitize_html(hidden_classes=...)`.

Reads the page’s `<style>` bodies that apply to the screen (not `media="print"`, nor
one inside `<template>` or `<noscript>`) with [`hidden_classes_from_css()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.hidden_classes_from_css). Linked
stylesheets are **not fetched**: `load_stylesheet(href)` returns a sheet’s text or
`None` (the default), and is the place for your own fetching policy (an untrusted page
chooses `href`), asked at most `max_stylesheets` times.

This is best effort, not a browser: the cascade is not modelled, so a class counts as
hidden when *any* top-level single-class rule hides it, even if another rule shows it
again. A utility pair such as `class="hidden md:block"` is therefore dropped, although
a wide screen shows it. Rules inside an at-rule are not read, and css can hide text in
ways that no class list captures (positioning, colour, ids).

```pycon
>>> page = "<style>.sr{display:none}</style><p>seen</p><p class='sr'>unseen</p>"
>>> sorted(hidden_classes_from_html(page))
['sr']
>>> sanitize_html(page, hidden_classes=hidden_classes_from_html)
'<p>seen</p>'
```

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.htmlmd.html5lib_normalize(text, `*`, max_chars=100000)

Re-read `text` the way a browser does (the HTML5 tokenizer and tree builder of
`html5lib`) and write it back as html the stdlib parser reads the same way.

The stdlib tokenizer behind [`sanitize_html()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.sanitize_html) differs from a browser’s in raw-text
elements, double-escaped scripts and `title`/`textarea` handling (and between Python
patch releases). This closes the class: elements `DROPPED_TAGS` names (script,
style, svg, …) and comments are removed *from the tree*, and the text of `xmp`,
`plaintext` and `textarea` becomes plain text, so no raw-text element
reaches the stdlib parser, whose reading of one could differ. `html5lib` is optional
(the `html5` extra of this package): without it this raises `ImportError`. Pass it
as `sanitize_html(text, normalize=html5lib_normalize)`.

The spec’s rules apply, so some content a plain pass keeps is gone (a `frameset`
page has no body, `<select>` keeps only options) and some it dropped stays (an HTML
element after an `<svg>` start tag breaks out of it, as in a browser).

Limits: html5lib costs far more than the stdlib parser, so a page over `max_chars`
(default `DFLT_NORMALIZE_MAX_CHARS`, `None` for no limit) raises `ValueError`,
as does a page too deeply nested for the parser. The attribute cap (`max_attrs`) of
`sanitize_html` runs on the pass *after* this one, so a tag with a huge attribute
list is still built by html5lib first (`max_chars` bounds it).

```pycon
>>> html5lib_normalize("<p>a</p><script>x()</script><b>b")
'<html><head></head><body><p>a</p><b>b</b></body></html>'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.htmlmd.html_to_clean_markdown(html, `*`, body_width=0, ignore_images=True, include_links=True, sanitize=False, normalize=None, hidden_classes=(), \*\*markdownify_options)

Convert HTML to clean markdown (via `markdownify`, MIT-licensed).

A thin wrapper over `scraped.html_markdown.html_to_markdown_str()` (with the
`lxml` parser and no trailing newline), which owns the cleaning passes.

* **Parameters:**
  * **html** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Raw HTML content.
  * **body_width** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Kept for backward compatibility. Only `0` (no wrapping, the default)
    is supported; any other value raises `ValueError`.
  * **ignore_images** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to skip image tags.
  * **include_links** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to include hyperlinks in output (`False` keeps the link text only).
  * **sanitize** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pass the html through [`sanitize_html()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.sanitize_html) first: use it for untrusted html.
    Remote images become their alt text, and only `http(s)`/`mailto` links stay.
    Text is also escaped, so text that merely *displays* `<script>` or
    `[x](javascript:..)` stays literal text in the markdown: by `scraped`’s
    `narrow_text_escape()` (only `\ < > [ ] & ~` and the
    backtick, so prose keeps its `= + | -`), unless you pass `text_escape` (your
    own function) or `escape_misc` (markdownify’s wider escaping). The escape runs on
    the tree that is converted, outside code, and the line starts that no text escape
    can cover (lists, headings, fences, tables) are escaped by `scraped` as well.
  * **normalize** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – With `sanitize=True`: `html -> html` run before the allow-list, e.g.
    [`html5lib_normalize()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.html5lib_normalize) (a browser-grade tokenizer; needs `html5lib`).
  * **hidden_classes** ([`Collection`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Collection)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Collection`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Collection)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – With `sanitize=True`: classes a stylesheet hides, dropped like an inline
    `display:none`; or `page -> classes`, e.g. [`hidden_classes_from_html()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.hidden_classes_from_html).
  * **\*\*markdownify_options** – Options for `markdownify.MarkdownConverter`, overriding
    `HTML_TO_MARKDOWN_DEFAULTS`. Unknown names raise `TypeError`
    (`MarkdownConverter` would silently ignore them), in particular the
    `html2text` options this function accepted before (`ignore_links`,
    `unicode_snob`, …).
  * **href='u'>c</a></p>"****)** ( *>>> html_to_clean_markdown* *(* *"<h1>Hi</h1><p>a <b>b</b> <a*)
  * **[****c****]****(****u****)****'** ( *'# Hinna b*)
  * **href='u'>c</a></p>"** ( *>>> html_to_clean_markdown* *(* *"<p>a <a*)
  * **include_links=False****)**
  * **c'** ( *'a*)
  * **href='javascript** ( *>>> html_to_clean_markdown* *(* *"<p>a <a*)
  * **c'**
  * **html_to_clean_markdown****(****'<p>&lt;script&gt;x****(****)****&lt;/script&gt;</p>'** ( *>>>*)
  * **sanitize=True****)**
  * **'\\<script\\>x****(****)****\\</script\\>'**
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.htmlmd.sanitize_html(text, \*, rewrite_src=<function <lambda>>, rewrite_href=None, max_depth=100, max_span=100, max_chars=20000000, max_attrs=1000, normalize=None, hidden_classes=())

The content of an html page as a safe fragment: structure and words, nothing live.

A page longer than `max_chars` (default `DFLT_MAX_CHARS`; `None` for no limit)
raises `ValueError` before anything is parsed: the cost of parsing untrusted html grows
with its size (a tag with a million attributes cost 800 MB), so the limit is the caller’s
to set, not a silent truncation. For the same reason a tag with more than `max_attrs`
attributes (default `DFLT_MAX_ATTRS`; `None` for no limit) raises `ValueError`,
before the page is parsed: the memory the parser spends on one tag grows with its
attribute list (a million attributes cost about half a gigabyte), whatever the size
of the page.

`normalize` (`html -> html`, default none) runs first, after the size limit: pass
[`html5lib_normalize()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.html5lib_normalize) to have a browser-grade tokenizer read the page before the
allow-list does, which closes the differences between the stdlib tokenizer and a
browser’s (needs the optional `html5lib`).

`hidden_classes` (default none) names classes a stylesheet hides: an element carrying one is
dropped with its content, as one with an inline `display:none` is. The html alone cannot say,
so the caller supplies them: a collection (e.g. `hidden_classes_from_css(css)`), or a function
of the page that returns one, such as [`hidden_classes_from_html()`](_autosummary/contaix.htmlmd.html.md#contaix.htmlmd.hidden_classes_from_html) (the page’s own style).
The function is called with the page only: it keeps its own limits, so to lift `max_chars` or
`max_attrs` for both, pass `functools.partial(hidden_classes_from_html, max_chars=None)`.

Only `ALLOWED_TAGS` survive, with a few plain attributes (`KEEP_ATTRS`):
no script, style, frame, form, event handler, `class` or `id`. A link keeps only an
`http(s)` or `mailto` address, which `rewrite_href(href)`, when given, may change
or refuse (`None`: the link keeps its words and loses its address).
`rewrite_src(src)` decides each image: the url to show it from, or `None` for its alt
text instead (by default every remote image becomes its alt text). Nesting deeper than
`max_depth` is unwrapped, spans are capped at `max_span`, and unbalanced tags are
closed so the fragment can never swallow what is joined after it.

```pycon
>>> sanitize_html('<body><script>x()</script><h1 onclick="x()">Hi</h1><a href="javascript:x()">y</a></body>')
'<h1>Hi</h1><a>y</a>'
>>> sanitize_html("<div><p>unclosed")
'<div><p>unclosed</p></div>'
>>> sanitize_html('<img src="http://e/x.png" alt="a cat">')
'a cat'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/contaix.markdown.html.md

# contaix.markdown

Converting things to markdown

This module provides tools to convert various file formats (PDF, Word, Excel, PowerPoint, HTML)
to markdown format. It includes:

- Default converters for common file formats
- Functions to convert bytes to markdown
- Store-based converters for processing multiple files


# _autosummary/contaix.secondring.html.md

# contaix.secondring

The second ring: files that never contain the topic but share its vocabulary.

`find_documents()` ranks the files that *mention* the topic. A person’s notes on a
topic often do not (a slide deck on “sonar pings” for a project called “whale”). Those
files are found from the first ring itself: terms that many core files share and that are
rare in the rest of the folder tree are the topic’s vocabulary, and a file that holds
several of them is *adjacent*.

[`second_ring()`](_autosummary/contaix.secondring.html.md#contaix.secondring.second_ring) takes the manifest of [`find_documents()`](_autosummary/contaix.finding.html.md#contaix.finding.find_documents) and
returns new entries with `ring="second"`; `find_documents(..., second_ring=True)`
appends them. Every stage is a keyword seam (`list_files`, `read_text`, `tokenize`,
the thresholds), the vocabulary is returned with the entries’ log row so a person can read
why a file was chosen.

```pycon
>>> sorted(_terms("The sonar PING, the sonar echo!", min_len=4))
['echo', 'ping', 'sonar']
>>> _lift(core_df=4, n_core=4, pool_df=0, n_pool=9)
10.0
```

### Module Attributes

| [`DFLT_STOPWORDS`](_autosummary/contaix.secondring.html.md#contaix.secondring.DFLT_STOPWORDS)   | Words that carry no topic; data, so a caller can extend it (other languages).   |
|-------------------------------------------------------------------|---------------------------------------------------------------------------------|

### Functions

| [`second_ring`](_autosummary/contaix.secondring.html.md#contaix.secondring.second_ring)(manifest, topic, roots, \*[, ...])   | `(entries, report)`: the adjacent files and how they were chosen.                                                                                                                             |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`walk_files`](_autosummary/contaix.secondring.html.md#contaix.secondring.walk_files)(roots, \*[, noise_dirs, ...])         | The default `list_files`: files below `roots` (not in `noise_dirs`, not matched by a `skip_rules` rule, which are files that reading would download), at most `max_files`, in a stable order. |

### contaix.secondring.DFLT_STOPWORDS *= frozenset({'about', 'above', 'after', 'again', 'also', 'another', 'because', 'been', 'before', 'being', 'between', 'both', 'could', 'does', 'doing', 'done', 'down', 'during', 'each', 'from', 'have', 'having', 'here', 'into', 'just', 'like', 'made', 'make', 'many', 'more', 'most', 'much', 'must', 'only', 'other', 'over', 'same', 'should', 'since', 'some', 'such', 'than', 'that', 'their', 'them', 'then', 'there', 'these', 'they', 'this', 'those', 'through', 'under', 'until', 'very', 'were', 'what', 'when', 'where', 'which', 'while', 'will', 'with', 'without', 'would', 'your'})*

Words that carry no topic; data, so a caller can extend it (other languages).

### contaix.secondring.second_ring(manifest, topic, roots, `*`, read_text=None, list_files=None, noise_dirs=(), tokenize=None, stopwords=frozenset({'about', 'above', 'after', 'again', 'also', 'another', 'because', 'been', 'before', 'being', 'between', 'both', 'could', 'does', 'doing', 'done', 'down', 'during', 'each', 'from', 'have', 'having', 'here', 'into', 'just', 'like', 'made', 'make', 'many', 'more', 'most', 'much', 'must', 'only', 'other', 'over', 'same', 'should', 'since', 'some', 'such', 'than', 'that', 'their', 'them', 'then', 'there', 'these', 'they', 'this', 'those', 'through', 'under', 'until', 'very', 'were', 'what', 'when', 'where', 'which', 'while', 'will', 'with', 'without', 'would', 'your'}), top_terms=25, min_core_fraction=0.5, min_core_files=2, min_lift=3.0, min_terms=3, max_files=5000, skip_rules=({'name': 'dataless', 'stat_flags': 1073741824},))

`(entries, report)`: the adjacent files and how they were chosen.

The vocabulary is the `top_terms` terms (by lift) that occur in at least
`min_core_fraction` of the core files and are `min_lift` times as common there as
in the candidate files (the other readable files below `roots`, at most
`max_files`). A candidate that never mentions `topic` and holds at least
`min_terms` of them is an entry: `ring="second"`, `vocabulary_hits` (how many) and
`terms` (which). Files already in `manifest` (any ring) are not candidates, and
content identical to a manifest entry is added to that entry’s paths, not repeated.
With fewer than `min_core_files` core files there is nothing to learn from: no
entries, and the report says why.

`tokenize` (`text -> set of terms`) defaults to lower-cased words of 4+ letters
without `stopwords`; for scripts written without spaces pass your own. `list_files`
(`roots, *, noise_dirs, max_files -> paths`) defaults to [`walk_files()`](_autosummary/contaix.secondring.html.md#contaix.secondring.walk_files).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### contaix.secondring.walk_files(roots, \*, noise_dirs=(), skip_rules=(), stat=<built-in function stat>, max_files=5000)

The default `list_files`: files below `roots` (not in `noise_dirs`, not matched
by a `skip_rules` rule, which are files that reading would download), at most
`max_files`, in a stable order.


# _autosummary/contaix.skills.html.md

# contaix.skills

Skill discovery and installation for the contaix ecosystem.

Claude Code skills are stored in `~/.claude/skills/` as folders containing
`SKILL.md` files. When packages are pip-installed, their skills live in
`<package>/data/skills/` and need to be symlinked into the global directory.

This module discovers skills from installed packages and creates those symlinks.

Usage:

```default
# From the command line:
python -m contaix.skills

# From Python:
from contaix.skills import install_skills
install_skills()

# List available skills without installing:
from contaix.skills import discover_skills
for name, path in discover_skills().items():
    print(f"  {name}: {path}")
```

### Functions

| [`discover_skills`](_autosummary/contaix.skills.html.md#contaix.skills.discover_skills)([packages])                | Discover skills from installed ecosystem packages.                                            |
|---------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| [`install_skills`](_autosummary/contaix.skills.html.md#contaix.skills.install_skills)([packages, force, verbose]) | Create symlinks in `~/.claude/skills/` for discovered skills.                                 |
| [`main`](_autosummary/contaix.skills.html.md#contaix.skills.main)()                                     | CLI entry point: discover and install skills.                                                 |
| [`uninstall_skills`](_autosummary/contaix.skills.html.md#contaix.skills.uninstall_skills)([packages, verbose])      | Remove symlinks created by [`install_skills()`](_autosummary/contaix.skills.html.md#contaix.skills.install_skills). |

### contaix.skills.discover_skills(packages=('contaix', 'dn', 'pdfdol'))

Discover skills from installed ecosystem packages.

Scans each package’s `data/skills/` directory for folders containing
a `SKILL.md` file.

* **Parameters:**
  **packages** ([*tuple*](https://docs.python.org/3/builtins/stdtypes.html#tuple) *of* [*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Package names to scan.
* **Returns:**
  Mapping of skill name to its `Path` in the installed package.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### contaix.skills.install_skills(packages=('contaix', 'dn', 'pdfdol'), `*`, force=False, verbose=True)

Create symlinks in `~/.claude/skills/` for discovered skills.

* **Parameters:**
  * **packages** ([*tuple*](https://docs.python.org/3/builtins/stdtypes.html#tuple) *of* [*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Package names to scan for skills.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, replace existing symlinks (but not regular directories).
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print progress.

### contaix.skills.main()

CLI entry point: discover and install skills.

### contaix.skills.uninstall_skills(packages=('contaix', 'dn', 'pdfdol'), `*`, verbose=True)

Remove symlinks created by [`install_skills()`](_autosummary/contaix.skills.html.md#contaix.skills.install_skills).

Only removes symlinks (not regular directories) to avoid data loss.

* **Parameters:**
  * **packages** ([*tuple*](https://docs.python.org/3/builtins/stdtypes.html#tuple) *of* [*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Package names whose skills should be removed.
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print progress.


# _autosummary/contaix.urls.html.md

# contaix.urls

Work with urls

### Functions

| [`download_articles`](_autosummary/contaix.urls.html.md#contaix.urls.download_articles)([md_string, save_dir, ...])     | Download PDF articles from markdown text.                          |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`download_articles_by_section`](_autosummary/contaix.urls.html.md#contaix.urls.download_articles_by_section)([md_string, ...])    | Download articles by markdown section.                             |
| [`extract_html_links`](_autosummary/contaix.urls.html.md#contaix.urls.extract_html_links)([markdown])                    | Extract URLs from HTML anchor tags.                                |
| [`extract_markdown_links`](_autosummary/contaix.urls.html.md#contaix.urls.extract_markdown_links)([markdown, pattern])       | Extract markdown links from a string.                              |
| [`extract_urls`](_autosummary/contaix.urls.html.md#contaix.urls.extract_urls)([markdown, pattern, extractor])      | Extract URLs and their context from a markdown string.             |
| [`extract_urls_only`](_autosummary/contaix.urls.html.md#contaix.urls.extract_urls_only)([markdown])                     | Extract URLs with empty context.                                   |
| [`extract_with_surrounding_context`](_autosummary/contaix.urls.html.md#contaix.urls.extract_with_surrounding_context)([markdown, ...]) | Extract URLs with surrounding text as context.                     |
| `get_from_clipboard`()                                                                             |                                                                    |
| [`remove_hyperlink_crap`](_autosummary/contaix.urls.html.md#contaix.urls.remove_hyperlink_crap)([string, ...])              | Remove unwanted hyperlinks and citations from a string.            |
| [`verify_urls`](_autosummary/contaix.urls.html.md#contaix.urls.verify_urls)([src])                                | Verifies URLs in a markdown string by checking their status codes. |

### contaix.urls.download_articles(md_string=None, save_dir='/home/runner/Downloads', `*`, save_non_pdf=False, verbose=True)

Download PDF articles from markdown text. Wrapper around `pdfdol.download`.

If `md_string` is None, reads from clipboard (requires pyperclip).
See `pdfdol.download.download_articles` for full documentation.

### contaix.urls.download_articles_by_section(md_string=None, rootdir=None, save_non_pdf=False, `*`, section_marker='###')

Download articles by markdown section. Wrapper around `pdfdol.download`.

If `md_string` is None, reads from clipboard (requires pyperclip).
See `pdfdol.download.download_articles_by_section` for full documentation.

### contaix.urls.extract_html_links(markdown=None)

Extract URLs from HTML anchor tags.

* **Parameters:**
  **markdown** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The markdown or HTML string to process
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Iterator of (anchor_text, url) pairs

### contaix.urls.extract_markdown_links(markdown=None, pattern=None)

Extract markdown links from a string.

#### NOTE
By default this also extracts bare `http(s)://...` URLs found in the
text. For those, the returned context/name is the URL itself.

* **Parameters:**
  * **markdown** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The markdown string to process
  * **pattern** ([`Pattern`](https://docs.python.org/3/library/re.html#re.Pattern) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A compiled regex pattern to match markdown links
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Iterator of (context, url) pairs

```pycon
>>> text = "[Google](https://google.com) and https://github.com"
>>> list(extract_markdown_links(text))
[('Google', 'https://google.com'), ('https://github.com', 'https://github.com')]
```

### contaix.urls.extract_urls(markdown=None, pattern=None, extractor=None)

Extract URLs and their context from a markdown string.

* **Parameters:**
  * **markdown** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The markdown string to process
  * **pattern** ([`Pattern`](https://docs.python.org/3/library/re.html#re.Pattern) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A compiled regex pattern to match URLs and their context.
    Defaults to matching both markdown hyperlinks `[context](url)`
    and bare `http(s)://...` URLs.
  * **extractor** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Match`](https://docs.python.org/3/library/re.html#re.Match)], [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – 

    A function that extracts `(context, url)` from a match.
    Defaults to:
    - `(context, url)` for markdown hyperlinks
    - `(url, url)` for bare URLs
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Iterator of (context, url) pairs

```pycon
>>> text = "[Google](https://google.com) and https://github.com"
>>> list(extract_urls(text))
[('Google', 'https://google.com'), ('https://github.com', 'https://github.com')]
```

### contaix.urls.extract_urls_only(markdown=None)

Extract URLs with empty context.

* **Parameters:**
  **markdown** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – String containing markdown text
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Iterator of tuples with empty string and extracted URLs

```pycon
>>> list(extract_urls_only("Check [this link](https://example.com) and https://github.com/user/repo)"))
[('', 'https://example.com'), ('', 'https://github.com/user/repo')]
```

### contaix.urls.extract_with_surrounding_context(markdown=None, context_chars=30)

Extract URLs with surrounding text as context.

* **Parameters:**
  * **markdown** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The markdown string to process
  * **context_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of characters to include before and after URL
* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Iterator of (context, url) pairs

```pycon
>>> text = "Check this link: [Google](https://google.com) and [GitHub](https://github.com)"
>>> list(extract_with_surrounding_context(text, context_chars=5))
[('gle](https://google.com) and', 'https://google.com)'), ('Hub](https://github.com)', 'https://github.com)')]
```

### contaix.urls.remove_hyperlink_crap(string=None, copy_to_clipboard=True)

Remove unwanted hyperlinks and citations from a string.

Typically used to clean up text copied from ChatGPT or Claude.
Delegates to `dn.repair.remove_hyperlink_crap` for the pure transform,
adding clipboard integration on top.

If no string is specified, reads from clipboard (requires pyperclip).

### contaix.urls.verify_urls(src=None)

Verifies URLs in a markdown string by checking their status codes.

* **Parameters:**
  **src** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The markdown string or list containing URLs.
  A string that is a JSON list of strings is taken as the list of URLs.
  From any other string, URLs are extracted as from markdown text.
* **Returns:**
  A dictionary with URLs as keys and their status codes as values.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

```pycon
>>> verify_urls(['https://example.com'])
{'https://example.com': 200}
```


# _autosummary/contaix.util.html.md

# contaix.util

General utilities for contaix

This module provides core utility functions used throughout the contaix package, including:

- File path handling (fullpath)
- URL detection and content retrieval (is_url, url_to_contents)
- File saving utilities (save_to_file_and_return_file)
- Basic helper functions (identity)

### Functions

| [`fullpath`](_autosummary/contaix.util.html.md#contaix.util.fullpath)(path)                                    | Returns the full path of the given path.                                                                                                                                                           |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`identity`](_autosummary/contaix.util.html.md#contaix.util.identity)(x)                                       | Returns the input unchanged.                                                                                                                                                                       |
| [`is_url`](_autosummary/contaix.util.html.md#contaix.util.is_url)(path)                                      | Check if the given path is a URL.                                                                                                                                                                  |
| [`remove_improperly_double_newlines`](_autosummary/contaix.util.html.md#contaix.util.remove_improperly_double_newlines)(string, \*)     | Remove improperly double newlines from a string.                                                                                                                                                   |
| [`save_to_file_and_return_file`](_autosummary/contaix.util.html.md#contaix.util.save_to_file_and_return_file)([obj, encoder, key]) | Save `encoder(obj)` to a file using a random name in `rootdir` (or a temp directory if not provided).                                                                                              |
| [`source_first_arg_from_clipboard_if_none`](_autosummary/contaix.util.html.md#contaix.util.source_first_arg_from_clipboard_if_none)(func)     | Decorator that sources a `string` argument from the clipboard when it's None and copies the function's return value back to the clipboard when the keyword argument `copy_to_clipboard` is truthy. |
| [`url_to_contents`](_autosummary/contaix.util.html.md#contaix.util.url_to_contents)(url, \*[, kind, timeout])         | Fetch the content from a URL.                                                                                                                                                                      |

### contaix.util.fullpath(path)

Returns the full path of the given path.

* **Parameters:**
  **path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The path to convert to a full path.
* **Returns:**
  The full path.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### Example

```pycon
>>> fullpath('~/Downloads')
'/home/user/Downloads'
```

```pycon
>>> fullpath('.')
'/home/user/python_projects/aix/aix'
```

### contaix.util.identity(x)

Returns the input unchanged.

* **Parameters:**
  **x** – Any input
* **Returns:**
  The input unchanged

### contaix.util.is_url(path)

Check if the given path is a URL.

* **Parameters:**
  **path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to check
* **Returns:**
  True if the path is a URL, False otherwise
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### contaix.util.remove_improperly_double_newlines(string, `*`, copy_to_clipboard=True)

Remove improperly double newlines from a string.

Delegates to `dn.repair.remove_improperly_double_newlines` for the pure
transform, adding clipboard integration via the decorator.

* **Parameters:**
  **string** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The input string.
* **Returns:**
  The string with improperly double newlines removed.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### Example

```pycon
>>> text = "This is a test.\n\nThis should be one newline.\n  \nThis too."
>>> result = remove_improperly_double_newlines(text, copy_to_clipboard=False)
>>> assert result == 'This is a test.\n\nThis should be one newline.\nThis too.'
```

### contaix.util.save_to_file_and_return_file(obj=None, \*, encoder=<function identity>, key=None)

Save `encoder(obj)` to a file using a random name in `rootdir` (or a temp directory if not provided).
Returns the full path to the saved file.
If `obj` is None, returns a partial function with preconfigured `encoder` and
`rootdir`.

* **Parameters:**
  * **obj** – The object to save. If None, return a partial function.
  * **encoder** – A function to encode the object into text or bytes. Defaults to identity.
  * **key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)) – The key (by default, filepath) to write to.
    If None, a temporary file is created.
    If a string starting with ‘\*’, the ‘\*’ is replaced with a unique temporary filename.
    If a string that has a ‘\*’ somewhere in the middle, what’s on the left of if is used as a directory
    and the ‘\*’ is replaced with a unique temporary filename. For example
    ‘/tmp/\*_file.ext’ would be replaced with ‘/tmp/oiu8fj9873_file.ext’.
    If a callable, it will be called with obj as input to get the key. One use case
    is to use a function that generates a key based on the object.
* **Returns:**
  Full path to the saved file, or a partial function if `obj` is None.
* **Return type:**
  [*str*](https://docs.python.org/3/builtins/stdtypes.html#str)

### Examples

```pycon
>>> from pathlib import Path
>>> filepath = save_to_file_and_return_file("hello world")
>>> import os
>>> Path(filepath).read_text()
'hello world'
```

The default encoder is identity, so you can save binary data as well:

```pycon
>>> filepath = save_to_file_and_return_file(b"binary data", encoder=lambda x: x)
>>> Path(filepath).read_bytes()
b'binary data'
```

### contaix.util.source_first_arg_from_clipboard_if_none(func)

Decorator that sources a `string` argument from the clipboard when it’s
None and copies the function’s return value back to the clipboard when the
keyword argument `copy_to_clipboard` is truthy.

The wrapped function must accept a parameter named `string`. It may also
accept a keyword-only parameter named `copy_to_clipboard` (default True).

### contaix.util.url_to_contents(url, `*`, kind='binary', timeout=10)

Fetch the content from a URL.

* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The URL to fetch.
  * **kind** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – The kind of content to fetch (‘text’, ‘binary’, or ‘response’). Defaults to ‘binary’.
  * **timeout** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Timeout for the request in seconds. Default is 10 seconds.
* **Returns:**
  The content of the URL if successful, None otherwise.
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]


# _autosummary/contaix.web.html.md

# contaix.web

Web content extraction and aggregation tools.

Functions for extracting structured content from websites and converting to markdown,
with support for navigation discovery, caching, and content aggregation.

Main entry points:

> site_to_markdown(url)  # Full pipeline: discover nav, fetch pages, aggregate
> extract_site_nav(url)  # Get ordered navigation structure from a doc site
> fetch_page(url)        # Fetch a single page’s HTML with optional caching

Example:

```default
>>> md = site_to_markdown(
...     'https://platform.claude.com/docs/en/home',
...     cache_dir='/tmp/claude_docs_cache',
...     output_file='~/Downloads/claude_docs.md',
... )
```

### Functions

| [`extract_rsc_page_content`](_autosummary/contaix.web.html.md#contaix.web.extract_rsc_page_content)(rsc_text)                 | Extract page content from RSC flight data.                              |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`extract_site_nav`](_autosummary/contaix.web.html.md#contaix.web.extract_site_nav)(url, \*[, html])                  | Extract navigation structure from a documentation site.                 |
| [`fetch_llms_full`](_autosummary/contaix.web.html.md#contaix.web.fetch_llms_full)(url, \*[, timeout])                | Fetch a publisher-provided single-doc bundle if available.              |
| [`fetch_nextjs_rsc`](_autosummary/contaix.web.html.md#contaix.web.fetch_nextjs_rsc)(url, \*[, cache_dir, force, ...]) | Fetch page content via Next.js RSC flight endpoint.                     |
| [`fetch_page`](_autosummary/contaix.web.html.md#contaix.web.fetch_page)(url, \*[, cache_dir, force, timeout])   | Fetch a page's HTML content, with optional disk caching.                |
| [`fetch_pages`](_autosummary/contaix.web.html.md#contaix.web.fetch_pages)(urls, \*[, cache_dir, force, verbose]) | Fetch multiple pages with caching.                                      |
| [`find_llms_full_url`](_autosummary/contaix.web.html.md#contaix.web.find_llms_full_url)(url, \*[, timeout])             | Probe for a publisher-provided single-doc bundle.                       |
| [`is_nextjs_site`](_autosummary/contaix.web.html.md#contaix.web.is_nextjs_site)(html)                               | Detect if a page is served by Next.js (App Router).                     |
| [`list_site_pages`](_autosummary/contaix.web.html.md#contaix.web.list_site_pages)(url)                               | List all pages found in a documentation site's navigation.              |
| [`parse_rsc_flight`](_autosummary/contaix.web.html.md#contaix.web.parse_rsc_flight)(rsc_text)                         | Parse RSC flight data into a dict mapping keys to parsed JSON data.     |
| [`rsc_tree_to_markdown`](_autosummary/contaix.web.html.md#contaix.web.rsc_tree_to_markdown)(node, \*[, \_registry, ...])  | Recursively extract markdown from a React Server Component tree node.   |
| [`site_to_markdown`](_autosummary/contaix.web.html.md#contaix.web.site_to_markdown)(url, \*[, cache_dir, ...])        | Download a documentation site and produce a single aggregated markdown. |
| [`url_to_cache_key`](_autosummary/contaix.web.html.md#contaix.web.url_to_cache_key)(url)                              | Convert a URL to a filesystem-safe cache key.                           |

### contaix.web.extract_rsc_page_content(rsc_text)

Extract page content from RSC flight data.

Works on both:

- RSC flight endpoint responses (`text/x-component`)
- Inline RSC payloads extracted from HTML

Returns markdown text if content was found, None otherwise.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### contaix.web.extract_site_nav(url, `*`, html=None)

Extract navigation structure from a documentation site.

Returns a dict with keys:

> - `base_url`: The base URL of the site
> - `tabs`: List of tab dicts, each with `label` and `groups`
> - `pages`: Flat ordered list of `{path, title}` dicts (all tabs)

Tries, in order:

> 1. Next.js RSC payload (embedded in SSR HTML)
> 2. HTML `<a>` link extraction with path-based grouping, relative links
>    (Sphinx, MkDocs) included
* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The documentation site URL (e.g. a homepage or any page on the site).
  * **html** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Pre-fetched HTML. If None, fetches from `url`. `url` is then where its
    relative links start from: give the address after any redirect.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### contaix.web.fetch_llms_full(url, `*`, timeout=30)

Fetch a publisher-provided single-doc bundle if available.

See [`find_llms_full_url()`](_autosummary/contaix.web.html.md#contaix.web.find_llms_full_url) for how the URL is discovered.

Returns the markdown text, or `None` if no bundle was found.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### contaix.web.fetch_nextjs_rsc(url, `*`, cache_dir=None, force=False, timeout=30)

Fetch page content via Next.js RSC flight endpoint.

Next.js App Router sites serve React Server Component payloads when the
`RSC: 1` header is present. These contain the full page content that
would otherwise require JavaScript rendering.

* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The page URL.
  * **cache_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Directory to cache RSC responses.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Re-fetch even if cached.
  * **timeout** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Request timeout.
* **Returns:**
  The RSC flight data as text.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.web.fetch_page(url, `*`, cache_dir=None, force=False, timeout=30)

Fetch a page’s HTML content, with optional disk caching.

* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The URL to fetch.
  * **cache_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Directory to cache HTML files. If None, no caching.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, re-fetch even if cached.
  * **timeout** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Request timeout in seconds.
* **Returns:**
  The page’s HTML content.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.web.fetch_pages(urls, `*`, cache_dir=None, force=False, verbose=False)

Fetch multiple pages with caching.

Returns a dict mapping URL -> HTML content.
Pages that fail to fetch are skipped with a warning.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.web.find_llms_full_url(url, `*`, timeout=30)

Probe for a publisher-provided single-doc bundle.

Many documentation generators (Mintlify, Docusaurus, Fern, etc.) expose
the entire docs as a single markdown file at `/llms-full.txt` (or
`/llms.txt` for an index). When present, this is far better than
scraping page-by-page.

Tries, in order:

1. Same path as the input URL with the doc-root replaced (e.g.
   `https://site.com/docs/foo` -> `https://site.com/docs/llms-full.txt`).
2. Site root (e.g. `https://site.com/llms-full.txt`).

* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Any URL on the documentation site.
  * **timeout** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – HEAD request timeout.
* **Returns:**
  The first URL that returns HTTP 200 with non-trivial content, or
  `None` if none of the candidates exist.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### contaix.web.is_nextjs_site(html)

Detect if a page is served by Next.js (App Router).

Looks for `self.__next_f.push` in the HTML, which is the RSC
streaming payload signature.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### contaix.web.list_site_pages(url)

List all pages found in a documentation site’s navigation.

Returns a list of dicts with keys: path, title, url, group, tab.

```pycon
>>> pages = list_site_pages('https://platform.claude.com/docs/en/home')
>>> len(pages)
89
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### contaix.web.parse_rsc_flight(rsc_text)

Parse RSC flight data into a dict mapping keys to parsed JSON data.

Each RSC record starts with `<hex_key>:<payload>`. Records come in three
flavors:

- `I[...]`: module import descriptors (skipped here).
- `T<hex_size>,<bytes>`: a raw text chunk whose payload occupies exactly
  `hex_size` bytes (often markdown, code, or compiled MDX). The payload
  may contain newlines, so we read by byte count rather than splitting on
  `\n`.
- Anything else: a JSON value terminated by the next record header
  (`\n<hex>:`) or end-of-text.

* **Parameters:**
  **rsc_text** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Raw RSC flight response text (`text/x-component`).
* **Returns:**
  Mapping of hex keys to their parsed payloads.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### contaix.web.rsc_tree_to_markdown(node, `*`, \_registry=None, \_depth=0)

Recursively extract markdown from a React Server Component tree node.

The RSC tree uses the format:

```default
["$", "tagName", key, {"children": ..., "className": ...}]
```

or plain strings for text nodes. Component references like `"$L2a"`
are resolved via `_registry` (from [`parse_rsc_flight()`](_autosummary/contaix.web.html.md#contaix.web.parse_rsc_flight)).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.web.site_to_markdown(url, `*`, cache_dir=None, output_file=None, tab_filter=None, page_fetcher=None, content_extractor=None, section_separator='\\n\\n---\\n\\n', collapse_blank_lines=True, use_llms_full=True, force=False, verbose=False)

Download a documentation site and produce a single aggregated markdown.

* **Parameters:**
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The documentation site’s root URL.
  * **cache_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Directory for caching fetched HTML. Defaults to `~/.cache/contaix/web`.
  * **output_file** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to save the markdown file. If None, returns the string.
  * **tab_filter** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)) – If a string, only include pages from tabs whose label contains this
    string (case-insensitive). If a callable, `tab_filter(tab_label) -> bool`.
  * **page_fetcher** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)) – Custom `(url) -> html` function. Defaults to `fetch_page`.
  * **content_extractor** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)) – Custom `(html) -> markdown` function. Defaults to auto-detection.
  * **section_separator** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Separator between page sections in the output.
  * **use_llms_full** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), first try to find a publisher-provided
    `/llms-full.txt` bundle (Mintlify, Docusaurus, etc. ship these).
    When found, returns it directly instead of scraping page-by-page.
    Disable to force the scraping pipeline. Skipped automatically when
    `page_fetcher` or `tab_filter` is set, since those imply the
    caller wants the scraping path.
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, fetch every page again, even if cached, and cache what comes back.
    Cached pages have no age limit, so this is how a site is refreshed.
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print progress information.
* **Returns:**
  If `output_file` is None, returns the markdown string.
  Otherwise, returns the output file path.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.web.url_to_cache_key(url)

Convert a URL to a filesystem-safe cache key.

```pycon
>>> url_to_cache_key('https://example.com/docs/en/foo')
'example.com__docs__en__foo.html'
```

Where that name leaves out a part of the address (its query, for one), could stand
for another path or is too long, a digest of the address keeps the two apart:

```pycon
>>> url_to_cache_key('https://example.com/docs?page=2')
'example.com__docs~69f58c98e21a.html'
```

The scheme, a trailing slash and the `#fragment` make no difference.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# ai-agents.html.md

# For AI agents

`contaix` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `contaix-acquire-docs`

Acquire a tool’s documentation as a single agent-ready markdown bundle, plus any machine-readable specs (OpenAPI, MCP, AsyncAPI, GraphQL). Use whenever the user provides one or more URLs (or a tool/product name) and wants the docs / manual / API reference as a context bundle for an AI agent. Triggers on “acquire the docs”, “get me the docs”, “bundle this manual”, “make a context for tool X”, “download the API reference”, “give me everything as one md”, “fetch the OpenAPI spec”, “grab the MCP spec”, or any URL pointing at a documentation / developer / API / manual site. Tries cheapest paths first — GitHub source, llms.txt, raw-markdown variants of doc URLs — and only falls back to HTML scraping (via contaix-site-to-markdown / contaix-web-aggregate) when nothing better is available.

```bash
gh skill install addaix/contaix contaix-acquire-docs --agent claude-code
```

Source: [`skills/contaix-acquire-docs`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-acquire-docs).

### `contaix-files-to-markdown`

Extract the text of files as markdown with contaix.bytes_to_markdown. Use when asked to extract text from, read, summarise or convert PDF, PPTX, DOCX, XLSX, HTML or Jupyter notebook (ipynb) files, “read this deck”, “what does this PDF say”, “convert these documents to text/markdown”, or a folder of such files. Use this BEFORE reaching for pdftotext, python-pptx, python-docx, openpyxl or textutil. For a documentation WEB SITE (a URL) use contaix-site-to-markdown instead.

```bash
gh skill install addaix/contaix contaix-files-to-markdown --agent claude-code
```

Source: [`skills/contaix-files-to-markdown`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-files-to-markdown).

### `contaix-site-to-markdown`

Convert a documentation WEB SITE (a URL) into a single, clean markdown file; for files on disk (PDF, PPTX, DOCX, XLSX, notebooks) use contaix-files-to-markdown instead. Use when the user provides a documentation URL and wants it as markdown, or says “get me the docs”, “download documentation”, “make a markdown of this site”, “aggregate these docs”, or gives a URL to a docs site. Also use for converting API reference sites, developer guides, product documentation, or knowledge bases.

```bash
gh skill install addaix/contaix contaix-site-to-markdown --agent claude-code
```

Source: [`skills/contaix-site-to-markdown`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-site-to-markdown).

### `contaix-web-aggregate`

Aggregate web content from multiple pages into structured markdown. Use when the user wants to aggregate a non-documentation website (company info, product pages), when contaix-site-to-markdown doesn’t work for a specific site, when the user wants manual control over which pages to include, or when dealing with JavaScript-rendered sites that need WebFetch.

```bash
gh skill install addaix/contaix contaix-web-aggregate --agent claude-code
```

Source: [`skills/contaix-web-aggregate`](https://github.com/addaix/contaix/tree/HEAD/skills/contaix-web-aggregate).

## Instruction files

Files agents read before working in this repository.

- [`.claude/CLAUDE.md`](https://github.com/addaix/contaix/tree/HEAD/.claude/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://addaix.github.io/contaix/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`contaix.md`](https://addaix.github.io/contaix/contaix.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://addaix.github.io/contaix/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-24 17:17 UTC** from commit f94637e on branch main, for **contaix 0.0.53** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.53) is behind the latest release on PyPI (0.0.54): `pip install contaix` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | f94637e8960f607227b3c68c4f59321bdd83dce4 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/contaix        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/contaix                                                                |
| Run          | 51632306708                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | f94637e8960f607227b3c68c4f59321bdd83dce4 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #8c325d                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.0.54, newer than the documented version (0.0.53).

## Reproduce

```bash
git clone https://github.com/addaix/contaix && cd contaix
git checkout f94637e8960f607227b3c68c4f59321bdd83dce4
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


