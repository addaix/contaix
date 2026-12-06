"""``find_documents`` on a synthetic tree built in the test; nothing outside tmp is read."""

import json
import os
import shutil
from pathlib import Path

import pytest

from contaix.finding import (
    DFLT_NOISE_DIRS,
    default_searcher,
    find_documents,
    judge_sample,
    mdfind_searcher,
    rg_searcher,
)


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "docs"
    (root / "node_modules").mkdir(parents=True)
    (root / "a").mkdir()
    (root / "a" / "core.md").write_text("Whale songs and the sonar term.")
    (root / "a" / "copy.md").write_text(
        "Whale songs and the sonar term."
    )  # same content
    (root / "a" / "related.md").write_text("A whale appears, nothing else.")
    (root / "a" / "partial.md").write_text("whalers and whalebone only")
    (root / "a" / "binary.bin").write_bytes(b"whale\0\1\2")
    (root / "node_modules" / "noise.md").write_text("whale in a vendored folder")
    (root / "a" / "other.md").write_text("nothing about it")
    return root


def fake_searcher(paths):
    return lambda topic, roots, *, noise_dirs: list(paths)


def test_rings_and_dedupe_on_a_real_tree(tree, tmp_path):
    if not shutil.which("rg"):
        pytest.skip("ripgrep is not installed")
    manifest = find_documents(
        "whale",
        [tree],
        hints=["sonar"],
        searcher=rg_searcher,
        manifest_path=tmp_path / "out" / "manifest.jsonl",
        log_path=tmp_path / "out" / "log.jsonl",
    )
    by_name = {q.rsplit("/", 1)[-1]: e for e in manifest for q in e["paths"]}
    assert by_name["core.md"]["ring"] == "core"
    assert sorted(p.rsplit("/", 1)[-1] for p in by_name["core.md"]["paths"]) == [
        "copy.md",
        "core.md",
    ]  # one entry, every path
    assert by_name["related.md"]["ring"] == "related"
    assert by_name["partial.md"]["ring"] == "doubtful"  # "whalers" is not the word
    assert "binary.bin" not in by_name  # rg does not search binary files
    assert "noise.md" not in by_name and "other.md" not in by_name
    assert [e["ring"] for e in manifest] == sorted(
        (e["ring"] for e in manifest), key=("core", "related", "doubtful").index
    )
    written = [
        json.loads(l)
        for l in (tmp_path / "out" / "manifest.jsonl").read_text().splitlines()
    ]
    assert written == manifest
    (log,) = [
        json.loads(l) for l in (tmp_path / "out" / "log.jsonl").read_text().splitlines()
    ]
    assert log["rings"] == {"core": 1, "related": 1, "doubtful": 1}
    assert log["recall_hits"] == 4


def test_without_hints_a_whole_word_match_is_core(tree):
    paths = [tree / "a" / "related.md"]
    (entry,) = find_documents("whale", [tree], searcher=fake_searcher(paths))
    assert entry["ring"] == "core"


def test_a_file_that_cannot_be_read_as_text_is_doubtful_and_flagged(tree):
    (entry,) = find_documents(
        "whale", [tree], searcher=fake_searcher([tree / "a" / "binary.bin"])
    )
    assert (entry["ring"], entry["extraction_empty"], entry["kind"]) == (
        "doubtful",
        True,
        "bin",
    )


def test_a_searcher_naming_a_missing_file_is_tolerated(tree):
    assert (
        find_documents("whale", [tree], searcher=fake_searcher([tree / "gone.md"]))
        == []
    )


def test_an_empty_topic_is_refused(tree):
    with pytest.raises(ValueError, match="topic"):
        find_documents("  ", [tree], searcher=fake_searcher([]))


def test_rg_searcher_builds_its_command_and_reads_its_exit_codes():
    calls = []

    class Done:
        def __init__(self, code, out=""):
            self.returncode, self.stdout, self.stderr = code, out, "boom"

    def run(command, **kw):
        calls.append(command)
        return Done(0, "./a.md\n./b.md\n")

    assert rg_searcher("t", ["/x"], run=run, skip_rules=()) == [
        os.path.join("/x", "a.md"),
        os.path.join("/x", "b.md"),
    ]
    command = calls[0]
    assert (
        command[0] == "rg" and "--fixed-strings" in command and "--no-ignore" in command
    )
    assert all(f"!**/{d}/**" in command for d in DFLT_NOISE_DIRS)
    assert command[-3:] == ["--", "t", "."]
    assert (
        rg_searcher("t", ["/x"], run=lambda c, **k: Done(1), skip_rules=()) == []
    )  # no match
    with pytest.raises(RuntimeError, match="boom"):
        rg_searcher("t", ["/x"], run=lambda c, **k: Done(2), skip_rules=())


def test_mdfind_searcher_queries_text_content_and_drops_noise():
    seen = []

    class Done:
        returncode, stderr = 0, ""
        stdout = "/r/a.pdf\n/r/node_modules/x.pdf\n"

    def run(command, **kw):
        seen.append(command)
        return Done()

    assert mdfind_searcher('say "hi"', ["/r"], run=run) == ["/r/a.pdf"]
    assert seen[0][:3] == ["mdfind", "-onlyin", "/r"]
    assert seen[0][3] == 'kMDItemTextContent == "*say \\"hi\\"*"cd'


def test_rg_keeps_gitignored_files_and_matches_noise_below_the_root_only(tmp_path):
    if not shutil.which("rg"):
        pytest.skip("ripgrep is not installed")
    root = (
        tmp_path / "node_modules" / "proj"
    )  # the root itself sits inside a noise name
    (root / "sub").mkdir(parents=True)
    (root / ".gitignore").write_text("ignored.md\n")
    (root / "ignored.md").write_text("whale")
    (root / "sub" / "kept.md").write_text("whale")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "noise.md").write_text("whale")
    found = {p.rsplit("/", 1)[-1] for p in rg_searcher("whale", [root])}
    assert found == {"ignored.md", "kept.md"}


def test_rg_exit_2_keeps_what_was_found_and_raises_only_when_nothing_was():
    class Done:
        def __init__(self, code, out):
            self.returncode, self.stdout, self.stderr = code, out, "denied"

    assert rg_searcher(
        "t", ["/"], run=lambda c, **k: Done(2, "./a.md\n"), skip_rules=()
    ) == [os.path.join("/", "a.md")]
    with pytest.raises(RuntimeError, match="denied"):
        rg_searcher("t", ["/"], run=lambda c, **k: Done(2, ""), skip_rules=())


def test_a_root_that_is_not_a_folder_is_refused(tree):
    with pytest.raises(NotADirectoryError):
        find_documents("whale", [tree / "missing"], searcher=fake_searcher([]))
    with pytest.raises(NotADirectoryError):
        find_documents("whale", [tree / "a" / "core.md"], searcher=fake_searcher([]))


def test_an_unreadable_file_is_skipped_and_logged_not_fatal(tree, tmp_path):
    good, gone = tree / "a" / "core.md", tree / "a" / "vanished.md"
    log = tmp_path / "log.jsonl"
    manifest = find_documents(
        "whale", [tree], searcher=fake_searcher([good, gone]), log_path=log
    )
    assert [e["paths"] for e in manifest] == [[str(good)]]


def test_paths_are_absolute_and_symlinks_resolve_to_one_file(tree):
    link = tree / "link.md"
    link.symlink_to(tree / "a" / "core.md")
    manifest = find_documents(
        "whale", [tree], searcher=fake_searcher([link, tree / "a" / "core.md"])
    )
    assert len(manifest) == 1 and manifest[0]["paths"] == [str(tree / "a" / "core.md")]


def test_the_read_cap_is_reported_and_unspaced_scripts_match(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    big = root / "big.md"
    big.write_text("x" * 50 + " whale")  # the topic lies beyond a 20-byte read
    cjk = root / "cjk.md"
    cjk.write_text("鯨の歌")
    manifest = find_documents(
        "鯨", [root], searcher=fake_searcher([cjk]), max_read_bytes=20
    )
    assert manifest[0]["ring"] == "core"
    (entry,) = find_documents(
        "whale", [root], searcher=fake_searcher([big]), max_read_bytes=20
    )
    assert (entry["ring"], entry["truncated"], entry["extraction_empty"]) == (
        "doubtful",
        True,
        False,
    )


def test_the_search_log_is_appended_so_it_keeps_its_history(tree, tmp_path):
    log = tmp_path / "log.jsonl"
    for _ in range(2):
        find_documents(" whale ", [tree], searcher=fake_searcher([]), log_path=log)
    rows = [json.loads(l) for l in log.read_text().splitlines()]
    assert len(rows) == 2 and rows[0]["topic"] == "whale"


def test_the_default_searcher_on_a_mac_combines_spotlight_and_rg():
    found = default_searcher(system="Darwin", which=lambda c: "/x/" + c)
    assert found.__name__ == "mdfind_searcher+rg_searcher"
    assert (
        default_searcher(system="Darwin", which=lambda c: c == "mdfind")
        is mdfind_searcher
    )
    assert default_searcher(system="Linux", which=lambda c: "/x/" + c) is rg_searcher
    from contaix.finding import union_searcher

    one = lambda t, r, **k: ["/a", "/b"]
    two = lambda t, r, **k: ["/b", "/c"]
    assert union_searcher(one, two)("t", []) == ["/a", "/b", "/c"]


def test_default_searcher_without_any_tool_says_what_to_install():
    with pytest.raises(RuntimeError, match="ripgrep"):
        default_searcher(system="Linux", which=lambda c: None)


def test_judge_sample_is_reproducible_and_logged(tmp_path):
    manifest = [dict(paths=[f"/f{i}"], ring="core") for i in range(30)]
    manifest += [dict(paths=["/d"], ring="doubtful")]
    judge = lambda e: int(e["paths"][0][2:] or 0) % 2 == 0
    log = tmp_path / "j.jsonl"
    one = judge_sample(manifest, judge, n=10, seed=3, log_path=log)
    two = judge_sample(manifest, judge, n=10, seed=3)
    assert one["judgments"] == two["judgments"]  # fixed seed, same draw
    assert one["sample_size"] == 10 and 0 <= one["precision"] <= 1
    assert all(j["paths"] != ["/d"] for j in one["judgments"])  # only the core ring
    assert json.loads(log.read_text())["relevant"] == one["relevant"]
    assert judge_sample([], judge)["precision"] is None


# --- rg never opens a dataless file (contaix#51) ---


class _Done:
    def __init__(self, out="", code=0):
        self.returncode, self.stdout, self.stderr = code, out, ""


def _spy_rg(files, matches):
    """A fake ``rg``: ``--files`` lists ``files``; a search answers the listed files in ``matches``."""
    calls = []

    def run(command, **kw):
        calls.append(command)
        if "--files" in command:
            return _Done("\n".join(files))
        searched = command[command.index("--") + 2 :]
        return _Done("\n".join(f for f in searched if f in matches), 0)

    return run, calls


def _stat_with(flags_by_name):
    def stat(path):
        return type(
            "S", (), {"st_flags": flags_by_name.get(os.path.basename(path), 0)}
        )()

    return stat


def test_rg_is_never_handed_a_dataless_file():
    from contaix.cloudstubs import DFLT_DATALESS_RULES, SF_DATALESS

    run, calls = _spy_rg(
        ["here.md", "cloud.md", "sub/also.md"], {"here.md", "cloud.md", "sub/also.md"}
    )
    found = rg_searcher(
        "t",
        ["/x"],
        run=run,
        skip_rules=DFLT_DATALESS_RULES,
        stat=_stat_with({"cloud.md": SF_DATALESS}),
    )
    assert sorted(found) == [
        os.path.join("/x", "here.md"),
        os.path.join("/x", "sub/also.md"),
    ]
    searched = [a for c in calls if "--files" not in c for a in c[c.index("--") + 2 :]]
    assert "cloud.md" not in searched and "." not in searched, (
        "an explicit list, without the stub"
    )


def test_the_listing_is_searched_in_batches():
    from contaix.cloudstubs import DFLT_DATALESS_RULES

    names = [f"f{i}.md" for i in range(5)]
    run, calls = _spy_rg(names, set(names))
    found = rg_searcher(
        "t",
        ["/x"],
        run=run,
        skip_rules=DFLT_DATALESS_RULES,
        stat=_stat_with({}),
        batch_size=2,
    )
    assert len(found) == 5
    assert len([c for c in calls if "--files" not in c]) == 3


def test_without_rules_rg_walks_the_tree_itself_as_before():
    run, calls = _spy_rg([], set())
    rg_searcher("t", ["/x"], run=run, skip_rules=())
    assert len(calls) == 1 and calls[0][-1] == "."


def test_the_default_skips_dataless_files_on_macos_only():
    run, calls = _spy_rg(["a.md"], {"a.md"})
    rg_searcher("t", ["/x"], run=run, system="Linux")
    assert len(calls) == 1 and calls[0][-1] == "."
    run, calls = _spy_rg(["a.md"], {"a.md"})
    rg_searcher("t", ["/x"], run=run, system="Darwin", stat=_stat_with({}))
    assert any("--files" in c for c in calls)


@pytest.mark.skipif(shutil.which("rg") is None, reason="needs ripgrep")
def test_with_the_real_rg_a_dataless_file_is_left_out_and_noise_still_is(tmp_path):
    from contaix.cloudstubs import DFLT_DATALESS_RULES, SF_DATALESS

    (tmp_path / "sub").mkdir()
    (tmp_path / ".git").mkdir()
    for name in ("a.md", "sub/b.md", "cloud.md", ".git/x"):
        (tmp_path / name).write_text("whale")
    stat = _stat_with({"cloud.md": SF_DATALESS})
    found = rg_searcher(
        "whale", [str(tmp_path)], skip_rules=DFLT_DATALESS_RULES, stat=stat
    )
    assert sorted(os.path.relpath(p, tmp_path) for p in found) == ["a.md", "sub/b.md"]


def test_second_ring_finds_files_sharing_the_vocabulary(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    for i in range(
        3
    ):  # the core ring: each mentions the topic and the shared vocabulary
        (root / f"core{i}.md").write_text(
            f"whale project {i}: sonar pings, hydrophone arrays and acoustic tagging"
        )
    (root / "adjacent.md").write_text(
        "slides: sonar pings recorded by the hydrophone array"
    )
    (root / "adjacent_copy.md").write_text(
        "slides: sonar pings recorded by the hydrophone array"
    )
    (root / "weak.md").write_text("a sonar mention and groceries, nothing else")
    for i in range(14):  # the background the vocabulary must be rare in
        (root / f"other{i}.md").write_text(
            f"groceries and invoices number {i}, banana bread"
        )
    searcher = fake_searcher(root / f"core{i}.md" for i in range(3))
    manifest = find_documents(
        "whale",
        [root],
        searcher=searcher,
        second_ring=True,
        log_path=tmp_path / "log.jsonl",
    )
    second = [e for e in manifest if e["ring"] == "second"]
    assert len(second) == 1  # the two identical adjacent files are one content
    assert Path({p).name for p in second[0]["paths"]} == {
        "adjacent.md",
        "adjacent_copy.md",
    }
    assert second[0]["vocabulary_hits"] >= 3 and "sonar" in second[0]["terms"]
    assert [e["ring"] for e in manifest] == ["core"] * 3 + ["second"]
    log = [
        json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()
    ]
    assert "sonar" in log[1]["vocabulary"] and log[1]["entries"] == 1


def test_second_ring_off_by_default_and_needs_core_files(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "one.md").write_text("whale sonar pings hydrophone")
    (root / "two.md").write_text("sonar pings hydrophone")
    searcher = fake_searcher([root / "one.md"])
    assert [e["ring"] for e in find_documents("whale", [root], searcher=searcher)] == [
        "core"
    ]
    from contaix.secondring import second_ring

    manifest = find_documents("whale", [root], searcher=searcher)
    entries, report = second_ring(manifest, "whale", [root])
    assert entries == [] and "fewer than" in report["reason"]


def test_second_ring_skips_noise_dirs_and_takes_seams(tmp_path):
    from contaix.secondring import second_ring

    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.md").write_text("sonar pings hydrophone")
    manifest = [dict(paths=[str(tmp_path / f"c{i}.md")], ring="core") for i in range(2)]
    texts = {
        str(tmp_path / f"c{i}.md"): "whale sonar pings hydrophone" for i in range(2)
    }
    texts[str(tmp_path / "far.md")] = "sonar pings hydrophone only"
    for i in range(4):
        texts[str(tmp_path / f"o{i}.md")] = "banana bread"
    (tmp_path / "far.md").write_text("x")
    entries, report = second_ring(
        manifest,
        "whale",
        [tmp_path],
        read_text=lambda p: texts.get(str(p), ""),
        list_files=lambda roots, *, noise_dirs, max_files: list(texts),
        min_terms=2,
    )
    assert Path([e["paths"][0]).name for e in entries] == ["far.md"]
    assert set(report["vocabulary"]) == {"sonar", "pings", "hydrophone"}
