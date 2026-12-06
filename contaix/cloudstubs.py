"""Cloud stubs: files that point at a document without holding it.

A Google ``.gdoc`` is a small JSON pointer, an iCloud placeholder is a ``.name.icloud``
file, and a macOS "dataless" file has a name and a size but no bytes on disk until it is
opened (which downloads it). None of them can be searched or read for text, and reading a
dataless file would fetch it from the cloud. :func:`find_documents
<contaix.finding.find_documents>` therefore catalogues them **by name**, with the document
id when the pointer carries one, and never reads their content.

What counts as a stub is data: :data:`DFLT_CLOUD_STUB_RULES` is a tuple of dicts, one per
kind, each with a ``name`` and any of

- ``suffixes``: the file name ends with one of these (case-insensitive);
- ``name_pattern``: a regex the file name must match (``real`` names the placeholder's real
  file);
- ``stat_flags``: a bit mask; the file's ``st_flags`` (macOS/BSD) must have one of its bits;
- ``pointer``: the pointer file is small JSON; read it (at most
  :data:`DFLT_MAX_POINTER_BYTES`) for its ``doc_id``.

A file named like a pointer but holding real text is still catalogued as a stub (with no
``doc_id``): the name is the rule. The catalogue keeps the document id and nothing else
of a pointer (no URL, no account email, no resource key: older pointers carry them in
the query string).

>>> rule_for("/x/Notes.gdoc", stat=lambda p: type("S", (), {"st_flags": 0})())["name"]
'google-docs-pointer'
>>> rule_for("/x/.Report.pdf.icloud", stat=lambda p: type("S", (), {"st_flags": 0})())["real"]
'Report.pdf'
>>> rule_for("/x/plain.md", stat=lambda p: type("S", (), {"st_flags": 0})()) is None
True
"""

import json
import logging
import os
import re
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

_log = logging.getLogger(__name__)

#: macOS ``SF_DATALESS``: the file's data is not on this disk (it is fetched when read).
SF_DATALESS = 0x40000000
DFLT_MAX_POINTER_BYTES = 65_536

DFLT_CLOUD_STUB_RULES: tuple[dict, ...] = (
    dict(
        name="google-docs-pointer",
        suffixes=(
            ".gdoc",
            ".gsheet",
            ".gslides",
            ".gdraw",
            ".gform",
            ".gmap",
            ".gsite",
        ),
        pointer=True,
    ),
    dict(name="icloud-placeholder", name_pattern=r"^\.(?P<real>.+)\.icloud$"),
    dict(name="dataless", stat_flags=SF_DATALESS),
)

#: The rules of :data:`DFLT_CLOUD_STUB_RULES` that need the file's flags: a file they match
#: has no bytes on this disk, and a searcher that opens it makes macOS download it.
DFLT_DATALESS_RULES: tuple[dict, ...] = tuple(
    rule for rule in DFLT_CLOUD_STUB_RULES if rule.get("stat_flags")
)

StatFn = Callable[[str], object]


def _matches(rule: dict, name: str, flags: int) -> dict | None:
    """The rule's findings for a file called ``name`` with ``st_flags`` ``flags``, or None."""
    if any(name.lower().endswith(s) for s in rule.get("suffixes", ())):
        return {}
    if pattern := rule.get("name_pattern"):
        if m := re.match(pattern, name):
            return m.groupdict()
    if mask := rule.get("stat_flags"):
        if flags & mask:
            return {}
    return None


def rule_for(
    path: str | Path,
    *,
    rules: Sequence[dict] = DFLT_CLOUD_STUB_RULES,
    stat: StatFn = os.stat,
) -> dict | None:
    """The first rule ``path`` matches, with what the name told (``real``), or None.

    ``stat`` is only called when a rule needs the file's flags; a file that cannot be
    stat'ed is not a stub.
    """
    name = Path(path).name
    flags: int | None = None
    for rule in rules:
        if rule.get("stat_flags") and flags is None:
            try:
                flags = getattr(stat(str(path)), "st_flags", 0)
            except OSError:
                flags = 0
        found = _matches(rule, name, flags or 0)
        if found is not None:
            return {**rule, **found}
    return None


def read_pointer(path: str | Path, *, max_bytes: int = DFLT_MAX_POINTER_BYTES) -> dict:
    """The ``doc_id`` of a JSON pointer file (a ``.gdoc``); ``{}`` when it has none or is
    not small JSON. Nothing else is kept: pointers also hold an account email and a URL
    that may carry one, which a catalogue has no use for."""
    try:
        with open(path, "rb") as file:
            data = json.loads(file.read(max_bytes))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    doc_id = data.get("doc_id")
    return {"doc_id": doc_id} if isinstance(doc_id, str) and doc_id else {}


def stub_entry(
    path: str | Path,
    rule: dict,
    *,
    size: int = 0,
    read_pointer=read_pointer,
) -> dict:
    """The manifest entry of a stub: found by name, never read (beyond a small pointer)."""
    stub = {"rule": rule["name"]}
    if real := rule.get("real"):
        stub["real_name"] = real
    if rule.get("pointer"):
        stub.update(read_pointer(path))
    return dict(
        paths=[str(path)],
        sha256=None,
        kind=Path(path).suffix.lower().lstrip("."),
        size=size,
        ring="doubtful",
        hints_present=0,
        extraction_empty=True,
        truncated=False,
        cloud_stub=stub,
    )


def stub_name_hits(
    topic: str,
    roots: Iterable[str | Path],
    *,
    skip: Callable[[str], bool] = lambda relative_dir: False,
    rules: Sequence[dict] = DFLT_CLOUD_STUB_RULES,
    stat: StatFn = os.stat,
) -> list[str]:
    """Stubs whose **file name** contains ``topic`` (case-insensitive) under ``roots``.

    A stub has no text for a searcher to find, so the name is all the recall stage has.
    A folder is not entered when ``skip(path relative to its root, with ``/`` separators)`` says so (the noise
    folders); only files whose name already contains the topic are stat'ed. A folder
    that cannot be listed is logged and skipped.
    """
    needle = topic.casefold()
    found: list[str] = []
    for root in roots:
        root = os.path.expanduser(str(root))
        for folder, dirs, files in os.walk(root, onerror=_warn_unlistable):
            relative = os.path.relpath(folder, root).replace(os.sep, "/")
            dirs[:] = [
                d for d in dirs if not skip(d if relative == "." else f"{relative}/{d}")
            ]
            for name in files:
                if needle in name.casefold():
                    path = os.path.join(folder, name)
                    if rule_for(path, rules=rules, stat=stat) is not None:
                        found.append(path)
    return found


def _warn_unlistable(error: OSError) -> None:
    _log.warning("cannot list %s: %s", error.filename, error.strerror)
