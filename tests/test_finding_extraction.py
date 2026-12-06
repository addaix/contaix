"""The default reader (PDF/Office text) and the cloud-stub rules of ``find_documents``.

Tiny PDF and docx files are generated in the test; the converter-backed tests skip when
their library is not installed (the reader's contract is that a kind without a converter
stays ``extraction_empty``), and the rest use fake converters and a fake ``stat``.
"""

import io
import json
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from contaix.cloudstubs import (
    DFLT_CLOUD_STUB_RULES,
    SF_DATALESS,
    read_pointer,
    rule_for,
    stub_name_hits,
)
from contaix.finding import document_reader, find_documents


def tiny_pdf(text: str) -> bytes:
    """A one-page PDF whose only content is ``text`` (valid xref, no fonts beyond Helvetica)."""
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref)
    )
    return out.getvalue()


def tiny_docx(text: str) -> bytes:
    """A minimal Word document with one paragraph."""
    files = {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return out.getvalue()


def only_searcher(*paths):
    return lambda topic, roots, *, noise_dirs: [str(p) for p in paths]


NO_STUBS = dict(cloud_stub_rules=())


# --------------------------------------------------------------------------- the reader


def test_the_reader_extracts_pdf_and_docx_text_so_they_can_be_ranked(tmp_path):
    pytest.importorskip("pypdf")
    pytest.importorskip("mammoth")
    (tmp_path / "paper.pdf").write_bytes(tiny_pdf("Whale songs and the sonar term"))
    (tmp_path / "memo.docx").write_bytes(tiny_docx("A whale appears, nothing else"))
    manifest = find_documents(
        "whale",
        [tmp_path],
        hints=["sonar"],
        searcher=only_searcher(tmp_path / "paper.pdf", tmp_path / "memo.docx"),
        **NO_STUBS,
    )
    by_kind = {e["kind"]: e for e in manifest}
    assert (by_kind["pdf"]["ring"], by_kind["pdf"]["extraction_empty"]) == (
        "core",
        False,
    )
    assert (by_kind["docx"]["ring"], by_kind["docx"]["extraction_empty"]) == (
        "related",
        False,
    )


def test_a_kind_without_a_converter_stays_extraction_empty_not_ranked_on_its_raw_bytes(
    tmp_path,
):
    (tmp_path / "paper.pdf").write_bytes(
        tiny_pdf("whale")
    )  # plain ASCII inside: raw syntax mentions the topic
    (entry,) = find_documents(
        "whale", [tmp_path], searcher=only_searcher(tmp_path / "paper.pdf"),
        read_text=document_reader(converters={}), **NO_STUBS,
    )  # fmt: skip
    assert (entry["ring"], entry["extraction_empty"], entry["kind"]) == (
        "doubtful",
        True,
        "pdf",
    )


def test_converters_are_chosen_by_suffix_and_a_failing_one_reads_as_empty(
    tmp_path, caplog
):
    seen = []

    def boom(data):
        seen.append(data)
        raise RuntimeError("corrupt")

    read = document_reader(
        converters={"pdf": boom, "doc": lambda b: "converted " + b.decode()}
    )
    (tmp_path / "a.pdf").write_bytes(b"%PDF plain ascii that must not be returned")
    (tmp_path / "b.DOC").write_bytes(b"text")
    (tmp_path / "c.md").write_text("plain whale")
    with caplog.at_level("WARNING"):
        assert (
            read(tmp_path / "a.pdf") == ""
        )  # never the raw bytes of a format that has a converter
    assert seen and "cannot convert" in caplog.text
    assert read(tmp_path / "b.DOC") == "converted text"  # suffix match ignores case
    assert read(tmp_path / "c.md") == "plain whale"  # no converter: plain text


def test_a_file_over_the_conversion_limit_is_not_converted(tmp_path):
    calls = []
    read = document_reader(
        converters={"pdf": lambda b: calls.append(1) or "x"}, max_convert_bytes=3
    )
    (tmp_path / "big.pdf").write_bytes(b"123456")
    assert read(tmp_path / "big.pdf") == "" and not calls


def test_the_default_pdf_converter_never_engages_ocr(monkeypatch):
    pytest.importorskip("pypdf")
    from dn import src

    from contaix.finding import _default_converters

    def forbidden(*args, **kwargs):
        raise AssertionError("OCR was engaged")

    monkeypatch.setattr(src, "ocr_is_available", forbidden)
    monkeypatch.setattr(src, "ocr_pdf_pages", forbidden)
    blank_page = tiny_pdf("")  # no text: 'auto' would OCR it
    _default_converters()["pdf"](blank_page)  # does not raise


def test_the_default_converters_are_the_in_process_ones_not_pandoc_or_calibre():
    from contaix.finding import DFLT_CONVERTED_SUFFIXES, _default_converters

    table = _default_converters()
    assert set(table) <= set(DFLT_CONVERTED_SUFFIXES)
    assert not {"epub", "odt", "rtf", "mobi", "html"} & set(table)
    assert set(_default_converters(["epub"])) <= {"epub"}  # opt in by naming the suffix


def test_converted_text_is_cut_and_marked_truncated_like_plain_text(tmp_path):
    (tmp_path / "long.pdf").write_bytes(b"x")
    (tmp_path / "plain.md").write_text("whale " * 100)
    read = document_reader(converters={"pdf": lambda b: "whale " * 100}, max_bytes=50)
    (a, b) = find_documents(
        "whale", [tmp_path], searcher=only_searcher(tmp_path / "long.pdf", tmp_path / "plain.md"),
        read_text=read, max_read_bytes=50, **NO_STUBS,
    )  # fmt: skip
    assert a["truncated"] and b["truncated"]
    (short,) = find_documents(
        "whale", [tmp_path], searcher=only_searcher(tmp_path / "long.pdf"),
        read_text=document_reader(converters={"pdf": lambda b: "whale"}), **NO_STUBS,
    )  # fmt: skip
    assert not short[
        "truncated"
    ]  # a 1 KB PDF read whole is not truncated whatever its size


# --------------------------------------------------------------------------- cloud stubs


def flags(value):
    return lambda path: SimpleNamespace(st_flags=value)


def test_the_default_rules_name_google_pointers_icloud_placeholders_and_dataless_files():
    names = [r["name"] for r in DFLT_CLOUD_STUB_RULES]
    assert names == ["google-docs-pointer", "icloud-placeholder", "dataless"]
    assert rule_for("/x/Plan.GDOC", stat=flags(0))["name"] == "google-docs-pointer"
    assert rule_for("/x/.Plan.pdf.icloud", stat=flags(0))["real"] == "Plan.pdf"
    assert rule_for("/x/big.pdf", stat=flags(SF_DATALESS))["name"] == "dataless"
    assert rule_for("/x/big.pdf", stat=flags(0)) is None


def test_a_file_that_cannot_be_stated_is_not_a_stub():
    def gone(path):
        raise FileNotFoundError(path)

    assert rule_for("/x/a.pdf", stat=gone) is None


def test_rules_are_data_a_caller_can_extend():
    rules = (*DFLT_CLOUD_STUB_RULES, dict(name="onedrive", suffixes=(".url",)))
    assert rule_for("/x/a.url", rules=rules, stat=flags(0))["name"] == "onedrive"
    assert rule_for("/x/a.url", stat=flags(0)) is None


def test_a_pointer_gives_its_doc_id_and_nothing_else(tmp_path):
    pointer = tmp_path / "Plan.gdoc"
    pointer.write_text(
        json.dumps(
            {
                "doc_id": "abc123",
                "url": "https://docs.google.com/document/d/abc123/edit?authuser=someone@example.org",
                "resource_key": "k",
                "email": "someone@example.org",
            }
        )
    )
    assert read_pointer(pointer) == {"doc_id": "abc123"}
    (tmp_path / "bad.gdoc").write_text("not json")
    assert (
        read_pointer(tmp_path / "bad.gdoc")
        == read_pointer(tmp_path / "none.gdoc")
        == {}
    )


def test_stubs_are_catalogued_by_name_never_read_or_hashed(tmp_path):
    pointer = tmp_path / "Whale plan.gdoc"
    pointer.write_text(json.dumps({"doc_id": "abc123", "email": "someone@example.org"}))
    dataless = tmp_path / "whale-report.pdf"
    dataless.write_bytes(b"x" * 10)
    opened = []

    def stat(path):
        return SimpleNamespace(
            st_flags=SF_DATALESS if path.endswith("whale-report.pdf") else 0, st_size=10
        )

    def spy(path):
        opened.append(path)
        return "whale"

    manifest = find_documents(
        "whale",
        [tmp_path],
        searcher=only_searcher(pointer, dataless),
        read_text=spy,
        stat=stat,
    )
    assert opened == []  # no stub was read
    assert {e["cloud_stub"]["rule"] for e in manifest} == {
        "google-docs-pointer",
        "dataless",
    }
    gdoc = next(e for e in manifest if e["kind"] == "gdoc")
    assert gdoc["cloud_stub"] == {"rule": "google-docs-pointer", "doc_id": "abc123"}
    assert "someone@example.org" not in json.dumps(gdoc)
    assert all(
        e["sha256"] is None and e["ring"] == "doubtful" and e["extraction_empty"]
        for e in manifest
    )


def test_a_stub_is_found_by_its_file_name_when_no_searcher_can_see_it(tmp_path):
    (tmp_path / ".Whale deck.key.icloud").write_text("plist")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "whale.gdoc").write_text("{}")
    (tmp_path / "other.gdoc").write_text("{}")
    (tmp_path / "whale.md").write_text("a plain file named for the topic")
    stat = flags(0)
    hits = stub_name_hits(
        "WHALE", [tmp_path], skip=lambda d: d == "node_modules", stat=stat
    )
    assert [os.path.basename(h) for h in hits] == [".Whale deck.key.icloud"]
    (entry,) = find_documents("whale", [tmp_path], searcher=only_searcher(), stat=stat)
    assert entry["cloud_stub"] == {
        "rule": "icloud-placeholder",
        "real_name": "Whale deck.key",
    }


def test_stub_rules_can_be_turned_off(tmp_path):
    pointer = tmp_path / "Whale.gdoc"
    pointer.write_text("whale")
    (entry,) = find_documents(
        "whale", [tmp_path], searcher=only_searcher(pointer), cloud_stub_rules=()
    )
    assert "cloud_stub" not in entry and entry["sha256"]


def test_the_search_log_counts_the_stubs(tmp_path):
    pointer = tmp_path / "Whale.gdoc"
    pointer.write_text("{}")
    log = tmp_path / "log.jsonl"
    find_documents(
        "whale",
        [tmp_path],
        searcher=only_searcher(pointer),
        stat=flags(0),
        log_path=log,
    )
    assert json.loads(log.read_text())["cloud_stubs"] == 1


def test_noise_folders_given_as_paths_are_pruned_in_the_stub_walk(tmp_path):
    (tmp_path / "Library" / "Caches").mkdir(parents=True)
    (tmp_path / "Library" / "Caches" / "whale.gdoc").write_text("{}")
    (tmp_path / "Library" / "keep").mkdir()
    (tmp_path / "Library" / "keep" / "whale.gdoc").write_text("{}")
    manifest = find_documents(
        "whale",
        [tmp_path],
        searcher=only_searcher(),
        stat=flags(0),
        noise_dirs=["Library/Caches"],
    )
    assert [Path(e["paths"][0]).relative_to(tmp_path).as_posix() for e in manifest] == [
        "Library/keep/whale.gdoc"
    ]


def test_an_unlistable_folder_is_logged_not_fatal(tmp_path, caplog):
    root = tmp_path / "r"
    root.mkdir()
    (root / "whale.gdoc").write_text("{}")
    missing = tmp_path / "gone"
    with caplog.at_level("WARNING"):
        hits = stub_name_hits("whale", [missing, root], stat=flags(0))
    assert [os.path.basename(h) for h in hits] == ["whale.gdoc"]
    assert "cannot list" in caplog.text
