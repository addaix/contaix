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
   the text could not be read). The default reader ([`document_reader()`](#contaix.finding.document_reader)) extracts
   PDF, Office and notebook text with `contaix`’s own `bytes_to_markdown` converters.
3. **Dedupe** by sha256, keeping every path of identical content.
4. **Cloud stubs** ([`contaix.cloudstubs`](contaix.cloudstubs.html.md#module-contaix.cloudstubs)): `.gdoc` pointers and dataless
   placeholders are not read by this module (reading would download them), so they are
   catalogued by name, with their document id, in the `doubtful` ring. `rg_searcher`
   lists the files first and never hands `rg` a dataless one (on macOS; its
   `skip_rules`), so a search over an iCloud or Dropbox folder does not download what the
   person left in the cloud. A searcher of your own that opens files should do the same, or
   use `searcher=mdfind_searcher` (it queries the index) over such folders.
5. **Manifest and search log**, written as JSONL when paths are given.

[`judge_sample()`](#contaix.finding.judge_sample) measures precision: it draws `n` entries with a fixed seed, asks
a `judge` (a person or a model) whether each is relevant, and records the answer.

1. **Second ring** (`second_ring=True`, [`contaix.secondring`](contaix.secondring.html.md#module-contaix.secondring)): files that never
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

| [`DFLT_NOISE_DIRS`](#contaix.finding.DFLT_NOISE_DIRS)         | Folders that hold no one's documents (build output, caches, vendored code).               |
|--------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`DFLT_RG_BATCH`](#contaix.finding.DFLT_RG_BATCH)           | How many files one `rg` call is handed when the files are listed first (argv is bounded). |
| [`Searcher`](#contaix.finding.Searcher)                | the recall stage.                                                                         |
| [`TextReader`](#contaix.finding.TextReader)              | `path -> text` ("" when the file cannot be read as text).                                 |
| [`DFLT_BINARY_SUFFIXES`](#contaix.finding.DFLT_BINARY_SUFFIXES)    | without a converter they read as "" (`extraction_empty`), never as their raw syntax.      |
| [`DFLT_CONVERTED_SUFFIXES`](#contaix.finding.DFLT_CONVERTED_SUFFIXES) | those that run in this process.                                                           |

### Functions

| [`default_searcher`](#contaix.finding.default_searcher)(\*[, system, which])             | The strongest available searcher: on macOS `mdfind` (it reads inside Office and PDF files) together with `rg` (which reaches what Spotlight does not index); else `rg`.                                                                                  |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`document_reader`](#contaix.finding.document_reader)(\*[, converters, max_bytes, ...]) | The default `read_text`: plain text as [`read_text_file()`](#contaix.finding.read_text_file) does, and for a suffix that `converters` knows (PDF, Word, Excel, PowerPoint, notebooks) the converted Markdown, cut to `max_bytes` characters. |
| [`find_documents`](#contaix.finding.find_documents)(topic, roots, \*[, hints, ...])    | Catalogue the files under `roots` that are about `topic`.                                                                                                                                                                                                |
| [`judge_sample`](#contaix.finding.judge_sample)(manifest, judge, \*[, n, seed, ...]) | Measure precision: draw `n` entries of the given `rings` (fixed `seed`, so the same sample is drawn again), ask `judge(entry) -> relevant` and record it.                                                                                                |
| [`mdfind_searcher`](#contaix.finding.mdfind_searcher)(topic, roots, \*[, ...])          | Recall with Spotlight (macOS): `kMDItemTextContent`, which reaches text inside Office, PDF and Keynote files.                                                                                                                                            |
| [`read_text_file`](#contaix.finding.read_text_file)(path, \*[, max_bytes])             | The start of `path` (at most `max_bytes`) decoded as text; "" for a binary file (PDF, Office...: pass a `read_text` that extracts their text) or an unreadable one.                                                                                      |
| [`rg_searcher`](#contaix.finding.rg_searcher)(topic, roots, \*[, noise_dirs, ...])  | Recall with ripgrep: files whose text contains `topic` (case-insensitive, literal) under each root, skipping `noise_dirs` below the root and ignoring `.gitignore`-style files (an ignored file is still the person's document).                         |
| [`union_searcher`](#contaix.finding.union_searcher)(\*searchers)                       | A searcher returning every path any of `searchers` finds (over-reporting is fine at the recall stage; the precision stage prunes).                                                                                                                       |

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

The default `read_text`: plain text as [`read_text_file()`](#contaix.finding.read_text_file) does, and for a
suffix that `converters` knows (PDF, Word, Excel, PowerPoint, notebooks) the
converted Markdown, cut to `max_bytes` characters.

`converters` maps a suffix (no dot) to `bytes -> str`; the default is the
in-process subset of `dn.src.dflt_converters` (what `contaix.bytes_to_markdown`
uses; [`DFLT_CONVERTED_SUFFIXES`](#contaix.finding.DFLT_CONVERTED_SUFFIXES)) with PDF OCR off. There is no time limit on a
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
[`document_reader()`](#contaix.finding.document_reader) (plain text, and PDF/Office/notebook text through
`bytes_to_markdown`’s converters that are installed); a kind without a converter
stays `extraction_empty`. `cloud_stub_rules` (data, see [`contaix.cloudstubs`](contaix.cloudstubs.html.md#module-contaix.cloudstubs);
`()` turns them off) say which files are pointers or placeholders: those are never
read or hashed, are found by file name as well as by the searcher, and enter the
`doubtful` ring with a `cloud_stub` entry (`rule`, and `doc_id`/`url` or
`real_name` when known). `stat` is the seam for their flags. A file
that cannot be hashed (unreadable, or gone since the search) is skipped and listed
under `skipped` in the search log.

`second_ring` (`True`, or a dict of [`contaix.secondring.second_ring()`](contaix.secondring.html.md#contaix.secondring.second_ring)’s keyword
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
index, so on a Mac prefer [`default_searcher()`](#contaix.finding.default_searcher), which also runs `rg`.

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
empty (default: [`DFLT_DATALESS_RULES`](contaix.cloudstubs.html.md#contaix.cloudstubs.DFLT_DATALESS_RULES) on macOS, none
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
