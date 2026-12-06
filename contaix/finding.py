"""Find the local documents about a topic, and leave a catalogue a later step can read.

>>> manifest = find_documents("topic", roots=["~/Documents"], hints=["term"])  # doctest: +SKIP

The procedure, one seam per stage:

1. **Recall** (``searcher``): which files may mention the topic. The default is chosen by
   availability: Spotlight (``mdfind``, reaches text inside Office/PDF files) where it
   exists, else ripgrep (``rg``, plain-text files). Noise and cache folders are data
   (``DFLT_NOISE_DIRS``), not code.
2. **Precision** (``read_text``): whole-word matching of the topic and a list of
   co-occurring ``hints``, giving each file a ring: ``core`` (whole word, hints
   present), ``related`` (whole word, hints missing) or ``doubtful`` (no whole word, or
   the text could not be read). The default reader (:func:`document_reader`) extracts
   PDF, Office and notebook text with ``contaix``'s own ``bytes_to_markdown`` converters.
3. **Dedupe** by sha256, keeping every path of identical content.
4. **Cloud stubs** (:mod:`contaix.cloudstubs`): ``.gdoc`` pointers and dataless
   placeholders are not read by this module (reading would download them), so they are
   catalogued by name, with their document id, in the ``doubtful`` ring. ``rg_searcher``
   lists the files first and never hands ``rg`` a dataless one (on macOS; its
   ``skip_rules``), so a search over an iCloud or Dropbox folder does not download what the
   person left in the cloud. A searcher of your own that opens files should do the same, or
   use ``searcher=mdfind_searcher`` (it queries the index) over such folders.
5. **Manifest and search log**, written as JSONL when paths are given.

:func:`judge_sample` measures precision: it draws ``n`` entries with a fixed seed, asks
a ``judge`` (a person or a model) whether each is relevant, and records the answer.

6. **Second ring** (``second_ring=True``, :mod:`contaix.secondring`): files that never
   contain the keyword but share the topic's vocabulary, found from terms that co-occur in
   the core ring and are rare elsewhere; ring ``second``.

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
"""

import functools
import hashlib
import json
import logging
import os
import platform
import posixpath
import random
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from contaix.cloudstubs import (
    DFLT_DATALESS_RULES,
    DFLT_CLOUD_STUB_RULES,
    rule_for,
    stub_entry,
    stub_name_hits,
)

_log = logging.getLogger(__name__)

#: Folders that hold no one's documents (build output, caches, vendored code).
DFLT_NOISE_DIRS = (
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".cache",
    ".Trash",
    "site-packages",
    "Library/Caches",
    ".npm",
    ".cargo",
)
DFLT_MAX_READ_BYTES = 2_000_000  # of each file, for the precision stage
#: How many files one ``rg`` call is handed when the files are listed first (argv is bounded).
DFLT_RG_BATCH = 500
DFLT_SAMPLE_SIZE = 20
DFLT_SEED = 0
RINGS = ("core", "related", "second", "doubtful")

#: ``(topic, roots, *, noise_dirs) -> paths``: the recall stage. Over-reporting is fine
#: (the precision stage prunes); missing files is not.
Searcher = Callable[..., Iterable[str]]
#: ``path -> text`` ("" when the file cannot be read as text).
TextReader = Callable[[Path], str]


def _expand(roots: Iterable[str | Path]) -> list[str]:
    return [os.path.expanduser(str(r)) for r in roots]


def rg_searcher(
    topic,
    roots,
    *,
    noise_dirs=DFLT_NOISE_DIRS,
    run=subprocess.run,
    rg="rg",
    skip_rules: Sequence[dict] | None = None,
    stat=os.stat,
    batch_size: int = DFLT_RG_BATCH,
    system=None,
) -> list[str]:
    """Recall with ripgrep: files whose text contains ``topic`` (case-insensitive,
    literal) under each root, skipping ``noise_dirs`` below the root and ignoring
    ``.gitignore``-style files (an ignored file is still the person's document).
    Binary files are not searched. ``run`` is the subprocess seam.

    ``rg`` opens every file it searches, and opening a *dataless* file (an iCloud or
    Dropbox online-only file) makes macOS download it. So where ``skip_rules`` is not
    empty (default: :data:`~contaix.cloudstubs.DFLT_DATALESS_RULES` on macOS, none
    elsewhere) the files are listed first (``rg --files``), those a rule matches (by
    ``stat``) are dropped, and ``rg`` searches the rest as an explicit list, ``batch_size``
    at a time. Dropped files have no text to find; ``find_documents`` catalogues them by
    name.

    A root that errors (permission denied on some file) still yields what ``rg`` found;
    the error is logged and only a run that found nothing and failed raises."""
    if skip_rules is None:
        on_mac = (system or platform.system()) == "Darwin"
        skip_rules = DFLT_DATALESS_RULES if on_mac else ()
    base = [
        rg, "--ignore-case", "--fixed-strings", "--no-ignore", "--hidden",
    ]  # fmt: skip
    for name in noise_dirs:
        base += ["--glob", f"!**/{name}/**"]
    found: list[str] = []
    for root in _expand(roots):
        if skip_rules:
            candidates = _readable_files(
                root, base, run=run, skip_rules=skip_rules, stat=stat
            )
            chunks = [
                candidates[i : i + batch_size]
                for i in range(0, len(candidates), batch_size)
            ]
        else:
            chunks = [["."]]
        for chunk in chunks:
            command = [*base, "--files-with-matches", "--", topic, *chunk]
            done = run(command, capture_output=True, text=True, cwd=root)
            lines = [line for line in done.stdout.splitlines() if line]
            if done.returncode not in (0, 1) and not lines:  # 1 means "no match"
                raise RuntimeError(
                    f"rg failed ({done.returncode}): {done.stderr.strip()}"
                )
            if done.returncode == 2:
                _log.warning(
                    "rg reported errors under %s: %s", root, done.stderr.strip()[:200]
                )
            found += [os.path.join(root, line.removeprefix("./")) for line in lines]
    return found


def _readable_files(root, base, *, run, skip_rules, stat) -> list[str]:
    """The files under ``root`` (relative paths) that no ``skip_rules`` rule matches.

    Listed by ``rg --files`` with the same globs the search uses, so the two agree on
    what is below ``root``; nothing here opens a file (``stat`` does not download).
    """
    done = run([*base, "--files"], capture_output=True, text=True, cwd=root)
    names = [line for line in done.stdout.splitlines() if line]
    if done.returncode not in (0, 1) and not names:
        raise RuntimeError(f"rg failed ({done.returncode}): {done.stderr.strip()}")
    return [
        name
        for name in names
        if rule_for(os.path.join(root, name), rules=skip_rules, stat=stat) is None
    ]


def mdfind_searcher(
    topic, roots, *, noise_dirs=DFLT_NOISE_DIRS, run=subprocess.run, mdfind="mdfind"
) -> list[str]:
    """Recall with Spotlight (macOS): ``kMDItemTextContent``, which reaches text inside
    Office, PDF and Keynote files. Paths under a noise folder (below the root) are
    dropped afterwards. Spotlight silently returns nothing for places it does not
    index, so on a Mac prefer :func:`default_searcher`, which also runs ``rg``."""
    safe = topic.replace("\\", "\\\\").replace('"', '\\"')
    found: list[str] = []
    for root in _expand(roots):
        query = f'kMDItemTextContent == "*{safe}*"cd'
        done = run([mdfind, "-onlyin", root, query], capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(
                f"mdfind failed ({done.returncode}): {done.stderr.strip()}"
            )
        found += [
            line
            for line in done.stdout.splitlines()
            if line and not _in_noise(posixpath.relpath(line, root), noise_dirs)
        ]
    return found


def _in_noise(path: str, noise_dirs: Iterable[str]) -> bool:
    padded = f"/{path.strip('/')}/"  # ``path`` is relative to the search root
    return any(f"/{name.strip('/')}/" in padded for name in noise_dirs)


def union_searcher(*searchers: Searcher) -> Searcher:
    """A searcher returning every path any of ``searchers`` finds (over-reporting is
    fine at the recall stage; the precision stage prunes)."""

    def union(topic, roots, **kwargs) -> list[str]:
        found: dict[str, None] = {}
        for searcher in searchers:
            found.update(dict.fromkeys(searcher(topic, roots, **kwargs)))
        return list(found)

    union.__name__ = "+".join(getattr(s, "__name__", "searcher") for s in searchers)
    return union


def default_searcher(*, system=None, which=shutil.which) -> Searcher:
    """The strongest available searcher: on macOS ``mdfind`` (it reads inside Office and
    PDF files) together with ``rg`` (which reaches what Spotlight does not index); else
    ``rg``.

    >>> default_searcher(system="Linux", which=lambda c: "/x/" + c) is rg_searcher
    True
    >>> default_searcher(system="Darwin", which=lambda c: "/x/" + c).__name__
    'mdfind_searcher+rg_searcher'
    >>> default_searcher(system="Darwin", which=lambda c: c == "mdfind") is mdfind_searcher
    True
    """
    system = system or platform.system()
    spotlight = system == "Darwin" and which("mdfind")
    ripgrep = which("rg")
    if spotlight and ripgrep:
        return union_searcher(mdfind_searcher, rg_searcher)
    if spotlight:
        return mdfind_searcher
    if ripgrep:
        return rg_searcher
    raise RuntimeError(
        "find_documents needs a searcher: install ripgrep (rg), or pass searcher=..."
    )


def read_text_file(path: Path, *, max_bytes: int = DFLT_MAX_READ_BYTES) -> str:
    """The start of ``path`` (at most ``max_bytes``) decoded as text; "" for a binary
    file (PDF, Office...: pass a ``read_text`` that extracts their text) or an
    unreadable one."""
    try:
        with open(path, "rb") as file:
            data = file.read(max_bytes)
    except OSError:
        return ""
    if b"\0" in data:
        return ""
    return data.decode("utf-8", errors="replace")


DFLT_MAX_CONVERT_BYTES = (
    50_000_000  # a file larger than this is not converted for ranking
)
#: Formats whose bytes are not text even when they happen to hold no NUL: without a
#: converter they read as "" (``extraction_empty``), never as their raw syntax.
DFLT_BINARY_SUFFIXES = frozenset(
    "pdf doc docx xls xlsx ppt pptx odt ods odp epub rtf key pages numbers zip".split()
)


#: The converters used by default: those that run in this process. ``bytes_to_markdown``
#: also converts e-books, ODT, RTF and HTML by running ``pandoc`` or ``calibre`` with no
#: time limit, which a ranking pass over a whole home folder must not do unasked: pass
#: ``converters=`` to opt in.
DFLT_CONVERTED_SUFFIXES = ("pdf", "docx", "xlsx", "pptx", "ipynb")


def _default_converters(
    suffixes: Iterable[str] = DFLT_CONVERTED_SUFFIXES,
) -> dict[str, Callable[[bytes], str]]:
    """``bytes_to_markdown``'s converters for ``suffixes`` (those whose libraries are
    installed), with PDF OCR off: ranking a folder is not the place to OCR every scanned
    page."""
    try:
        from dn import src
    except ImportError:  # pragma: no cover - dn is a dependency
        return {}
    converters = {k: v for k, v in src.dflt_converters.items() if k in set(suffixes)}
    if "pdf" in converters and hasattr(src, "pdf_to_markdown"):
        converters["pdf"] = functools.partial(src.pdf_to_markdown, ocr=False)
    return converters


def document_reader(
    *,
    converters: dict[str, Callable[[bytes], str]] | None = None,
    max_bytes: int = DFLT_MAX_READ_BYTES,
    max_convert_bytes: int = DFLT_MAX_CONVERT_BYTES,
    binary_suffixes: Iterable[str] = DFLT_BINARY_SUFFIXES,
) -> TextReader:
    """The default ``read_text``: plain text as :func:`read_text_file` does, and for a
    suffix that ``converters`` knows (PDF, Word, Excel, PowerPoint, notebooks) the
    converted Markdown, cut to ``max_bytes`` characters.

    ``converters`` maps a suffix (no dot) to ``bytes -> str``; the default is the
    in-process subset of ``dn.src.dflt_converters`` (what ``contaix.bytes_to_markdown``
    uses; :data:`DFLT_CONVERTED_SUFFIXES`) with PDF OCR off. There is no time limit on a
    conversion: a pathological file (a zip bomb under ``max_convert_bytes``) can be slow. A converter whose library is not installed is simply absent, so that kind (any of
    ``binary_suffixes``) stays ``extraction_empty`` and its raw bytes are never ranked (no
    new dependency). A conversion that raises, or a file over
    ``max_convert_bytes``, reads as ``""`` and is logged, never raised: one bad file must
    not stop a search.

    >>> read = document_reader(converters={"x": lambda b: b.decode().upper()})
    >>> import tempfile, pathlib
    >>> f = pathlib.Path(tempfile.mkdtemp()) / "a.x"; _ = f.write_bytes(b"hello")
    >>> read(f)
    'HELLO'
    """
    table = converters
    binary = frozenset(binary_suffixes)

    def read(path: Path) -> str:
        nonlocal table
        if table is None:
            table = _default_converters()
        suffix = Path(path).suffix.lower().lstrip(".")
        convert = table.get(suffix)
        if convert is None and suffix in binary:
            return ""
        if convert is not None:
            try:
                if Path(path).stat().st_size <= max_convert_bytes:
                    text = convert(Path(path).read_bytes())
                    if text:
                        return text[:max_bytes]
            except Exception as error:  # noqa: BLE001 - a converter is foreign code
                _log.warning(
                    "cannot convert %s: %s: %s", path, type(error).__name__, error
                )
            return ""  # never the raw bytes of a format that has a converter
        return read_text_file(path, max_bytes=max_bytes)

    return read


_UNSPACED_SCRIPTS = re.compile("[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")


def _whole_word_count(text: str, word: str) -> int:
    """Occurrences of ``word`` not inside a longer word; scripts written without
    spaces (Chinese, Japanese) have no word boundary, so there any occurrence counts."""
    pattern = re.escape(word)
    if not _UNSPACED_SCRIPTS.search(word):
        pattern = rf"(?<!\w){pattern}(?!\w)"
    return len(re.findall(pattern, text, flags=re.IGNORECASE))


def _ring(text: str, topic: str, hints: Sequence[str]) -> tuple[str, int]:
    """``(ring, number of hints present)`` for a file's text."""
    if not _whole_word_count(text, topic):
        return "doubtful", 0
    present = sum(1 for h in hints if _whole_word_count(text, h))
    if not hints or present:
        return "core", present
    return "related", present


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_jsonl(path, rows, *, append: bool = False) -> None:
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a" if append else "w") as file:
        file.writelines(json.dumps(row, sort_keys=True) + "\n" for row in rows)


def find_documents(
    topic: str,
    roots: Iterable[str | Path],
    *,
    hints: Sequence[str] = (),
    searcher: Searcher | None = None,
    noise_dirs: Sequence[str] = DFLT_NOISE_DIRS,
    read_text: TextReader | None = None,
    max_read_bytes: int = DFLT_MAX_READ_BYTES,
    cloud_stub_rules: Sequence[dict] = DFLT_CLOUD_STUB_RULES,
    stat: Callable[[str], object] = os.stat,
    second_ring: bool | dict = False,
    manifest_path: str | Path | None = None,
    log_path: str | Path | None = None,
) -> list[dict]:
    """Catalogue the files under ``roots`` that are about ``topic``.

    Returns the manifest: one dict per distinct content (sha256), sorted by ring
    (core first) then path, with ``paths`` (every absolute, symlink-resolved path of
    that content), ``sha256``, ``kind`` (suffix), ``size``, ``ring``,
    ``hints_present``, ``extraction_empty`` (the text could not be read, so the ring is
    only the recall stage's guess) and ``truncated`` (the text reached
    ``max_read_bytes``, so a topic further in was not seen).

    ``read_text`` (``path -> text``) is the precision stage's reader: the default is
    :func:`document_reader` (plain text, and PDF/Office/notebook text through
    ``bytes_to_markdown``'s converters that are installed); a kind without a converter
    stays ``extraction_empty``. ``cloud_stub_rules`` (data, see :mod:`contaix.cloudstubs`;
    ``()`` turns them off) say which files are pointers or placeholders: those are never
    read or hashed, are found by file name as well as by the searcher, and enter the
    ``doubtful`` ring with a ``cloud_stub`` entry (``rule``, and ``doc_id``/``url`` or
    ``real_name`` when known). ``stat`` is the seam for their flags. A file
    that cannot be hashed (unreadable, or gone since the search) is skipped and listed
    under ``skipped`` in the search log.

    ``second_ring`` (``True``, or a dict of :func:`contaix.secondring.second_ring`'s keyword
    arguments) adds the files that share the core ring's vocabulary without mentioning the
    topic, with ring ``second``, ``vocabulary_hits`` and ``terms``; the vocabulary is in the
    search log.

    ``manifest_path`` (overwritten) and ``log_path`` (appended, so a search log keeps
    its history) are JSONL; the log holds the query, scope, hit counts per stage and
    per ring.
    """
    topic = topic.strip()
    if not topic:
        raise ValueError("topic must not be empty")
    roots = list(roots)
    for root in _expand(roots):
        if not Path(root).is_dir():
            raise NotADirectoryError(f"root is not a folder: {root}")
    searcher = searcher or default_searcher()
    read_text = read_text or document_reader(max_bytes=max_read_bytes)
    found = list(searcher(topic, roots, noise_dirs=noise_dirs))
    if cloud_stub_rules:
        found += stub_name_hits(
            topic,
            roots,
            skip=lambda directory: _in_noise(directory, noise_dirs),
            rules=cloud_stub_rules,
            stat=stat,
        )
    hits = sorted({str(Path(p).resolve()) for p in found})
    by_hash: dict[str, dict] = {}
    skipped: list[dict] = []
    for hit in hits:
        path = Path(hit)
        try:
            if not path.is_file():
                continue
            if rule := rule_for(path, rules=cloud_stub_rules, stat=stat):
                by_hash[f"stub:{hit}"] = stub_entry(
                    path, rule, size=path.stat().st_size
                )
                continue
            digest = _sha256(path)
            size = path.stat().st_size
        except OSError as error:
            skipped.append(dict(path=hit, reason=str(error)))
            continue
        entry = by_hash.get(digest)
        if entry is not None:
            entry["paths"].append(hit)
            continue
        text = read_text(path)
        ring, present = _ring(text, topic, hints)
        by_hash[digest] = dict(
            paths=[hit],
            sha256=digest,
            kind=path.suffix.lower().lstrip("."),
            size=size,
            ring=ring,
            hints_present=present,
            extraction_empty=not text,
            truncated=len(text.encode("utf-8", "replace")) >= max_read_bytes,
        )
    manifest = sorted(
        by_hash.values(), key=lambda e: (RINGS.index(e["ring"]), e["paths"][0])
    )
    ring_log = []
    if second_ring:
        from contaix.secondring import second_ring as _second_ring

        options = dict(read_text=read_text, noise_dirs=noise_dirs)
        if isinstance(second_ring, dict):
            options.update(second_ring)
        extra, report = _second_ring(manifest, topic, roots, **options)
        manifest = sorted(
            manifest + extra, key=lambda e: (RINGS.index(e["ring"]), e["paths"][0])
        )
        ring_log = [report]
    log = [
        dict(
            stage="search",
            topic=topic,
            hints=list(hints),
            roots=[str(r) for r in roots],
            searcher=getattr(searcher, "__name__", type(searcher).__name__),
            recall_hits=len(hits),
            distinct_contents=len(manifest),
            cloud_stubs=sum("cloud_stub" in e for e in manifest),
            rings={
                r: sum(e["ring"] == r for e in manifest)
                for r in RINGS
                if second_ring or r != "second"
            },
            skipped=skipped,
        ),
        *ring_log,
    ]
    if manifest_path is not None:
        _write_jsonl(manifest_path, manifest)
    if log_path is not None:
        _write_jsonl(log_path, log, append=True)
    return manifest


def judge_sample(
    manifest: Sequence[dict],
    judge: Callable[[dict], bool],
    *,
    n: int = DFLT_SAMPLE_SIZE,
    seed: int = DFLT_SEED,
    rings: Sequence[str] = ("core",),
    log_path: str | Path | None = None,
) -> dict:
    """Measure precision: draw ``n`` entries of the given ``rings`` (fixed ``seed``, so
    the same sample is drawn again), ask ``judge(entry) -> relevant`` and record it.

    Returns ``dict(rings, sample_size, relevant, precision, judgments)``; precision is
    ``None`` for an empty sample. Appended to ``log_path`` (JSONL) when given.

    >>> manifest = [dict(paths=[f"/f{i}"], ring="core") for i in range(4)]
    >>> r = judge_sample(manifest, lambda e: e["paths"][0] != "/f0", n=10)
    >>> r["sample_size"], r["relevant"], r["precision"]
    (4, 3, 0.75)
    """
    pool = [e for e in manifest if e["ring"] in rings]
    sample = random.Random(seed).sample(pool, min(n, len(pool)))
    judgments = [
        dict(paths=e["paths"], sha256=e.get("sha256"), relevant=bool(judge(e)))
        for e in sample
    ]
    relevant = sum(j["relevant"] for j in judgments)
    result = dict(
        stage="judged_sample",
        rings=list(rings),
        seed=seed,
        sample_size=len(sample),
        relevant=relevant,
        precision=(relevant / len(sample)) if sample else None,
        judgments=judgments,
    )
    if log_path is not None:
        path = Path(log_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as file:
            file.write(json.dumps(result, sort_keys=True) + "\n")
    return result
