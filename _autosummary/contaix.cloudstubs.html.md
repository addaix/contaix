# contaix.cloudstubs

Cloud stubs: files that point at a document without holding it.

A Google `.gdoc` is a small JSON pointer, an iCloud placeholder is a `.name.icloud`
file, and a macOS “dataless” file has a name and a size but no bytes on disk until it is
opened (which downloads it). None of them can be searched or read for text, and reading a
dataless file would fetch it from the cloud. [`find_documents`](contaix.finding.html.md#contaix.finding.find_documents) therefore catalogues them **by name**, with the document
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

| [`SF_DATALESS`](#contaix.cloudstubs.SF_DATALESS)         | the file's data is not on this disk (it is fetched when read).                                     |
|----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`DFLT_DATALESS_RULES`](#contaix.cloudstubs.DFLT_DATALESS_RULES) | a file they match has no bytes on this disk, and a searcher that opens it makes macOS download it. |

### Functions

| [`read_pointer`](#contaix.cloudstubs.read_pointer)(path, \*[, max_bytes])              | The `doc_id` of a JSON pointer file (a `.gdoc`); `{}` when it has none or is not small JSON.   |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`rule_for`](#contaix.cloudstubs.rule_for)(path, \*[, rules, stat])                | The first rule `path` matches, with what the name told (`real`), or None.                      |
| [`stub_entry`](#contaix.cloudstubs.stub_entry)(path, rule, \*[, size, read_pointer]) | The manifest entry of a stub: found by name, never read (beyond a small pointer).              |
| [`stub_name_hits`](#contaix.cloudstubs.stub_name_hits)(topic, roots, \*[, skip, ...])    | Stubs whose **file name** contains `topic` (case-insensitive) under `roots`.                   |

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
