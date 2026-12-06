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
   the text could not be read).
3. **Dedupe** by sha256, keeping every path of identical content.
4. **Manifest and search log**, written as JSONL when paths are given.

[`judge_sample()`](#contaix.finding.judge_sample) measures precision: it draws `n` entries with a fixed seed, asks
a `judge` (a person or a model) whether each is relevant, and records the answer.

Not here yet: the “second ring” (files that never contain the keyword but share the
topic’s vocabulary, found from terms co-occurring in the first ring).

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

| [`DFLT_NOISE_DIRS`](#contaix.finding.DFLT_NOISE_DIRS)   | Folders that hold no one's documents (build output, caches, vendored code).   |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`Searcher`](#contaix.finding.Searcher)          | the recall stage.                                                             |
| [`TextReader`](#contaix.finding.TextReader)        | `path -> text` ("" when the file cannot be read as text).                     |

### Functions

| [`default_searcher`](#contaix.finding.default_searcher)(\*[, system, which])             | The strongest available searcher: on macOS `mdfind` (it reads inside Office and PDF files) together with `rg` (which reaches what Spotlight does not index); else `rg`.                                                          |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`find_documents`](#contaix.finding.find_documents)(topic, roots, \*[, hints, ...])    | Catalogue the files under `roots` that are about `topic`.                                                                                                                                                                        |
| [`judge_sample`](#contaix.finding.judge_sample)(manifest, judge, \*[, n, seed, ...]) | Measure precision: draw `n` entries of the given `rings` (fixed `seed`, so the same sample is drawn again), ask `judge(entry) -> relevant` and record it.                                                                        |
| [`mdfind_searcher`](#contaix.finding.mdfind_searcher)(topic, roots, \*[, ...])          | Recall with Spotlight (macOS): `kMDItemTextContent`, which reaches text inside Office, PDF and Keynote files.                                                                                                                    |
| [`read_text_file`](#contaix.finding.read_text_file)(path, \*[, max_bytes])             | The start of `path` (at most `max_bytes`) decoded as text; "" for a binary file (PDF, Office...: pass a `read_text` that extracts their text) or an unreadable one.                                                              |
| [`rg_searcher`](#contaix.finding.rg_searcher)(topic, roots, \*[, noise_dirs, ...])  | Recall with ripgrep: files whose text contains `topic` (case-insensitive, literal) under each root, skipping `noise_dirs` below the root and ignoring `.gitignore`-style files (an ignored file is still the person's document). |
| [`union_searcher`](#contaix.finding.union_searcher)(\*searchers)                       | A searcher returning every path any of `searchers` finds (over-reporting is fine at the recall stage; the precision stage prunes).                                                                                               |

### contaix.finding.DFLT_NOISE_DIRS *= ('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo')*

Folders that hold no one’s documents (build output, caches, vendored code).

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

### contaix.finding.find_documents(topic, roots, , hints=(), searcher=None, noise_dirs=('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo'), read_text=None, max_read_bytes=2000000, manifest_path=None, log_path=None)

Catalogue the files under `roots` that are about `topic`.

Returns the manifest: one dict per distinct content (sha256), sorted by ring
(core first) then path, with `paths` (every absolute, symlink-resolved path of
that content), `sha256`, `kind` (suffix), `size`, `ring`,
`hints_present`, `extraction_empty` (the text could not be read, so the ring is
only the recall stage’s guess) and `truncated` (the file is longer than
`max_read_bytes`, so a topic further in was not seen).

`read_text` (`path -> text`) is the precision stage’s reader: the default reads
plain text; pass one that extracts PDF/Office text to rank those files too. A file
that cannot be hashed (unreadable, or gone since the search) is skipped and listed
under `skipped` in the search log.

`manifest_path` (overwritten) and `log_path` (appended, so a search log keeps
its history) are JSONL; the log holds the query, scope, hit counts per stage and
per ring.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### contaix.finding.judge_sample(manifest, judge, , n=20, seed=0, rings=('core',), log_path=None)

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

### contaix.finding.read_text_file(path, , max_bytes=2000000)

The start of `path` (at most `max_bytes`) decoded as text; “” for a binary
file (PDF, Office…: pass a `read_text` that extracts their text) or an
unreadable one.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.finding.rg_searcher(topic, roots, \*, noise_dirs=('.git', 'node_modules', '_\_pycache_\_', '.venv', 'venv', '.cache', '.Trash', 'site-packages', 'Library/Caches', '.npm', '.cargo'), run=<function run>, rg='rg')

Recall with ripgrep: files whose text contains `topic` (case-insensitive,
literal) under each root, skipping `noise_dirs` below the root and ignoring
`.gitignore`-style files (an ignored file is still the person’s document).
Binary files are not searched. `run` is the subprocess seam.

A root that errors (permission denied on some file) still yields what `rg` found;
the error is logged and only a run that found nothing and failed raises.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.finding.union_searcher(\*searchers)

A searcher returning every path any of `searchers` finds (over-reporting is
fine at the recall stage; the precision stage prunes).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
