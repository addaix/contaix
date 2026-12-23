"""contaix.code pure helpers (addaix/contaix#31): pruning, exclusion predicates, section detection, fences."""

import os
import subprocess
import sys

import pytest

from contaix.code import (
    _exclude_predicate,
    _looks_like_section_path,
    fence_language,
    fenced_item,
    is_local_pkg_name,
    iter_pruned_aggregate_lines,
    prune_code_aggregate,
)

AGG = "\n\n".join(
    [
        "## pkg/mod.py\n\n```python\nx = 1\n```",
        "## node_modules/lib/index.js\n\n```javascript\nvar a;\n```\n",
        "## pkg/README.md\n\n````markdown\n## Overview\n```\nstray\n```\n````",
    ]
)


def test_is_local_pkg_name():
    assert is_local_pkg_name("os")
    assert not is_local_pkg_name("definitely_not_a_module_xyz")


@pytest.mark.parametrize(
    "exclude,path,dropped",
    [
        (None, "a.py", False),
        ("^vendor/", "vendor/x.py", True),
        (["\\.lock$", "^dist/"], "dist/a.js", True),
        (["\\.lock$"], "a.py", False),
        (lambda p: p.endswith(".js"), "a.js", True),
    ],
)
def test_exclude_predicate(exclude, path, dropped):
    assert _exclude_predicate(exclude)(path) is dropped


@pytest.mark.parametrize(
    "path,expected",
    [("pkg/mod.py", True), ("setup.py", True), ("Overview", False), ("Some heading text", False)],
)
def test_looks_like_section_path(path, expected):
    assert _looks_like_section_path(path) is expected


def test_prune_drops_excluded_section_only():
    dropped = []
    out = prune_code_aggregate(AGG, exclude=["^node_modules/"], on_drop=dropped.append)
    assert "node_modules" not in out and "var a" not in out
    assert "x = 1" in out
    assert dropped and "node_modules" in dropped[0]


def test_prune_keeps_stray_fences_and_in_content_headings():
    out = prune_code_aggregate(AGG, exclude=["^node_modules/"])
    assert "## Overview" in out and "stray" in out


def test_prune_no_exclusion_is_identity():
    out = "".join(iter_pruned_aggregate_lines(AGG.splitlines(keepends=True), exclude=None))
    assert out == AGG


def test_prune_writes_to_filepath(tmp_path):
    target = tmp_path / "out.md"
    prune_code_aggregate(AGG, exclude=["^node_modules/"], egress=str(target))
    assert "x = 1" in target.read_text() and "var a" not in target.read_text()


def test_fence_language_and_fenced_item_longer_fence():
    assert fence_language("a/b.py") == "python"
    assert fence_language("LICENSE") == ""
    item = fenced_item("doc.md", "```py\nx\n```")
    assert item.splitlines()[2].startswith("````")


def _pruned():
    return prune_code_aggregate(AGG, exclude=["^node_modules/"])


@pytest.mark.parametrize("as_open_file", [False, True])
def test_prune_a_file_onto_itself(tmp_path, as_open_file):
    target = tmp_path / "agg.md"
    target.write_text(AGG)
    if as_open_file:
        with open(target) as src:
            out = prune_code_aggregate(src, exclude=["^node_modules/"], egress=str(target))
    else:
        out = prune_code_aggregate(str(target), exclude=["^node_modules/"], egress=str(target))
    assert out == str(target)
    assert target.read_text() == _pruned()
    assert [p.name for p in tmp_path.iterdir()] == ["agg.md"]


def test_prune_that_stops_midway_leaves_the_output_as_it_was(tmp_path):
    target = tmp_path / "out.md"
    target.write_text("earlier")

    def lines():
        yield "## pkg/mod.py\n"
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError, match="stop"):
        prune_code_aggregate(lines(), egress=str(target))
    assert target.read_text() == "earlier"
    assert [p.name for p in tmp_path.iterdir()] == ["out.md"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes and links")
def test_prune_writes_into_the_output_it_is_given(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    real, hard, link = folder / "real.md", folder / "hard.md", folder / "link.md"
    real.write_text(AGG)
    real.chmod(0o640)
    hard.hardlink_to(real)
    link.symlink_to(real)
    folder.chmod(0o500)  # nothing can be added to the folder
    try:
        prune_code_aggregate(str(link), exclude=["^node_modules/"], egress=str(link))
    finally:
        folder.chmod(0o700)
    assert link.is_symlink() and real.read_text() == hard.read_text() == _pruned()
    assert real.stat().st_mode & 0o777 == 0o640


@pytest.mark.skipif(
    os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0,
    reason="POSIX file modes, which do not bind root",
)
def test_prune_does_not_write_a_read_only_output(tmp_path):
    target = tmp_path / "out.md"
    target.write_text("earlier")
    target.chmod(0o444)
    with pytest.raises(PermissionError):
        prune_code_aggregate(AGG, egress=str(target))
    assert target.read_text() == "earlier"


@pytest.mark.skipif(not os.path.exists("/dev/stdout"), reason="no /dev/stdout")
@pytest.mark.parametrize("piped", [True, False])
def test_prune_writes_to_standard_output(tmp_path, piped):
    code = (
        "from contaix.code import prune_code_aggregate as p; "
        "p('## a.py\\n\\n```python\\nx\\n```\\n', egress='/dev/stdout')"
    )
    out = tmp_path / "out.txt"
    with open(out, "wb") as f:
        r = subprocess.run(
            [sys.executable, "-c", code], stdout=subprocess.PIPE if piped else f, check=True
        )
    assert (r.stdout if piped else out.read_bytes()) == b"## a.py\n\n```python\nx\n```\n"
