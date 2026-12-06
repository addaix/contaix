"""The second ring: files that never contain the topic but share its vocabulary.

:func:`find_documents` ranks the files that *mention* the topic. A person's notes on a
topic often do not (a slide deck on "sonar pings" for a project called "whale"). Those
files are found from the first ring itself: terms that many core files share and that are
rare in the rest of the folder tree are the topic's vocabulary, and a file that holds
several of them is *adjacent*.

:func:`second_ring` takes the manifest of :func:`~contaix.finding.find_documents` and
returns new entries with ``ring="second"``; ``find_documents(..., second_ring=True)``
appends them. Every stage is a keyword seam (``list_files``, ``read_text``, ``tokenize``,
the thresholds), the vocabulary is returned with the entries' log row so a person can read
why a file was chosen.

>>> sorted(_terms("The sonar PING, the sonar echo!", min_len=4))
['echo', 'ping', 'sonar']
>>> _lift(core_df=4, n_core=4, pool_df=0, n_pool=9)
10.0
"""

import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import re

from contaix.cloudstubs import DFLT_DATALESS_RULES, rule_for

DFLT_TOP_TERMS = 25
DFLT_MIN_CORE_FRACTION = (
    0.5  # a vocabulary term occurs in at least this share of core files
)
DFLT_MIN_CORE_FILES = (
    2  # a vocabulary needs at least this many core files to be learned from
)
DFLT_MIN_LIFT = 3.0  # ... and is at least this many times as common there as elsewhere
DFLT_MIN_TERMS = 3  # a file is adjacent when it holds this many vocabulary terms
DFLT_MIN_TERM_LENGTH = 4
DFLT_MAX_FILES = 5000  # candidate files read per search (a bound, not a target)
#: Words that carry no topic; data, so a caller can extend it (other languages).
DFLT_STOPWORDS = frozenset(
    """
    about above after again also another because been before being between both could
    does doing done down during each from have having here into just like made make
    many more most much must only other over same should since some such than that
    their them then there these they this those through under until very were what when
    where which while will with without would your
    """.split()
)

TokenizeFn = Callable[[str], set]
ListFiles = Callable[..., Iterable[str]]
_WORD = re.compile(r"\w+")


def _terms(text: str, *, min_len: int = DFLT_MIN_TERM_LENGTH) -> set[str]:
    return {
        w for w in _WORD.findall(text.lower()) if len(w) >= min_len and not w.isdigit()
    }


def _lift(*, core_df: int, n_core: int, pool_df: int, n_pool: int) -> float:
    """How many times likelier a term is in a core file than in the rest (the pool's
    share is smoothed, so a term absent from the pool has a finite lift)."""
    return (core_df / n_core) / ((pool_df + 1) / (n_pool + 1))


def walk_files(
    roots, *, noise_dirs=(), skip_rules=(), stat=os.stat, max_files=DFLT_MAX_FILES
):
    """The default ``list_files``: files below ``roots`` (not in ``noise_dirs``, not matched
    by a ``skip_rules`` rule, which are files that reading would download), at most
    ``max_files``, in a stable order."""
    noise = set(noise_dirs)
    out: list[str] = []
    for root in roots:
        for here, dirs, names in os.walk(os.path.expanduser(str(root))):
            dirs[:] = sorted(d for d in dirs if d not in noise)
            for name in sorted(names):
                path = os.path.join(here, name)
                if skip_rules and rule_for(path, rules=skip_rules, stat=stat):
                    continue
                out.append(path)
                if len(out) >= max_files:
                    return out
    return out


def second_ring(
    manifest: Sequence[dict],
    topic: str,
    roots: Iterable[str | Path],
    *,
    read_text: Callable[[Path], str] | None = None,
    list_files: ListFiles | None = None,
    noise_dirs: Sequence[str] = (),
    tokenize: TokenizeFn | None = None,
    stopwords: Iterable[str] = DFLT_STOPWORDS,
    top_terms: int = DFLT_TOP_TERMS,
    min_core_fraction: float = DFLT_MIN_CORE_FRACTION,
    min_core_files: int = DFLT_MIN_CORE_FILES,
    min_lift: float = DFLT_MIN_LIFT,
    min_terms: int = DFLT_MIN_TERMS,
    max_files: int = DFLT_MAX_FILES,
    skip_rules: Sequence[dict] = DFLT_DATALESS_RULES,
) -> tuple[list[dict], dict]:
    """``(entries, report)``: the adjacent files and how they were chosen.

    The vocabulary is the ``top_terms`` terms (by lift) that occur in at least
    ``min_core_fraction`` of the core files and are ``min_lift`` times as common there as
    in the candidate files (the other readable files below ``roots``, at most
    ``max_files``). A candidate that never mentions ``topic`` and holds at least
    ``min_terms`` of them is an entry: ``ring="second"``, ``vocabulary_hits`` (how many) and
    ``terms`` (which). Files already in ``manifest`` (any ring) are not candidates, and
    content identical to a manifest entry is added to that entry's paths, not repeated.
    With fewer than ``min_core_files`` core files there is nothing to learn from: no
    entries, and the report says why.

    ``tokenize`` (``text -> set of terms``) defaults to lower-cased words of 4+ letters
    without ``stopwords``; for scripts written without spaces pass your own. ``list_files``
    (``roots, *, noise_dirs, max_files -> paths``) defaults to :func:`walk_files`.
    """
    from contaix.finding import (
        DFLT_MAX_READ_BYTES,
        _sha256,
        _whole_word_count,
        document_reader,
    )

    read_text = read_text or document_reader(max_bytes=DFLT_MAX_READ_BYTES)
    stop = frozenset(stopwords)
    tokenize = tokenize or (lambda text: _terms(text) - stop)
    topic_terms = tokenize(topic) | {topic.lower()}
    core = [e for e in manifest if e["ring"] == "core" and "cloud_stub" not in e]
    report: dict = dict(
        stage="second_ring", core_files=len(core), vocabulary=[], entries=0
    )
    if len(core) < min_core_files:
        report["reason"] = f"fewer than {min_core_files} core files to learn from"
        return [], report

    core_terms = [tokenize(read_text(Path(e["paths"][0]))) for e in core]
    known = {p for e in manifest for p in e["paths"]}
    listing = (list_files or walk_files)(
        [str(r) for r in roots],
        noise_dirs=noise_dirs,
        max_files=max_files,
        **({} if list_files else dict(skip_rules=skip_rules)),
    )
    pool: list[tuple[str, set]] = []
    for name in listing:
        resolved = str(Path(name).resolve())
        if resolved in known:
            continue
        try:
            text = read_text(Path(resolved))
        except OSError:
            continue
        if text:
            pool.append((resolved, tokenize(text), _whole_word_count(text, topic)))
    pool = [
        (p, t, hits) for p, t, hits in pool if not hits
    ]  # a mention is recall's, not ours
    n_core, n_pool = len(core), len(pool)
    counts: dict[str, int] = {}
    for terms in core_terms:
        for term in terms - topic_terms:
            counts[term] = counts.get(term, 0) + 1
    scored = []
    for term, core_df in counts.items():
        if core_df / n_core < min_core_fraction:
            continue
        pool_df = sum(term in terms for _, terms, _ in pool)
        lift = _lift(core_df=core_df, n_core=n_core, pool_df=pool_df, n_pool=n_pool)
        if lift >= min_lift:
            scored.append((-lift, -core_df, term))
    vocabulary = [term for *_, term in sorted(scored)[:top_terms]]
    report["vocabulary"] = vocabulary
    report["candidates"] = n_pool
    vocab = set(vocabulary)
    by_hash = {e["sha256"]: e for e in manifest if e.get("sha256")}
    entries: list[dict] = []
    for path, terms, _ in pool:
        present = sorted(vocab & terms)
        if len(present) < min_terms:
            continue
        try:
            digest = _sha256(Path(path))
            size = Path(path).stat().st_size
        except OSError:
            continue
        twin = by_hash.get(digest)
        if twin is not None:
            twin["paths"].append(path)
            continue
        entry = dict(
            paths=[path],
            sha256=digest,
            kind=Path(path).suffix.lower().lstrip("."),
            size=size,
            ring="second",
            hints_present=0,
            vocabulary_hits=len(present),
            terms=present,
            extraction_empty=False,
            truncated=False,
        )
        by_hash[digest] = entry
        entries.append(entry)
    entries.sort(key=lambda e: (-e["vocabulary_hits"], e["paths"][0]))
    report["entries"] = len(entries)
    return entries, report
