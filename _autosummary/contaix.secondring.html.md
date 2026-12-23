# contaix.secondring

The second ring: files that never contain the topic but share its vocabulary.

`find_documents()` ranks the files that *mention* the topic. A person’s notes on a
topic often do not (a slide deck on “sonar pings” for a project called “whale”). Those
files are found from the first ring itself: terms that many core files share and that are
rare in the rest of the folder tree are the topic’s vocabulary, and a file that holds
several of them is *adjacent*.

[`second_ring()`](#contaix.secondring.second_ring) takes the manifest of [`find_documents()`](contaix.finding.html.md#contaix.finding.find_documents) and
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

| [`DFLT_STOPWORDS`](#contaix.secondring.DFLT_STOPWORDS)   | Words that carry no topic; data, so a caller can extend it (other languages).   |
|-------------------------------------------------------------------|---------------------------------------------------------------------------------|

### Functions

| [`second_ring`](#contaix.secondring.second_ring)(manifest, topic, roots, \*[, ...])   | `(entries, report)`: the adjacent files and how they were chosen.                                                                                                                             |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`walk_files`](#contaix.secondring.walk_files)(roots, \*[, noise_dirs, ...])         | The default `list_files`: files below `roots` (not in `noise_dirs`, not matched by a `skip_rules` rule, which are files that reading would download), at most `max_files`, in a stable order. |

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
(`roots, *, noise_dirs, max_files -> paths`) defaults to [`walk_files()`](#contaix.secondring.walk_files).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### contaix.secondring.walk_files(roots, \*, noise_dirs=(), skip_rules=(), stat=<built-in function stat>, max_files=5000)

The default `list_files`: files below `roots` (not in `noise_dirs`, not matched
by a `skip_rules` rule, which are files that reading would download), at most
`max_files`, in a stable order.
