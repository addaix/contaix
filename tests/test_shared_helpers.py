"""The helpers contaix takes from dn and scraped: same names, same results, light import."""

import subprocess
import sys
from pathlib import Path

import pytest

import contaix
from contaix.htmlmd import html_to_clean_markdown


def test_importing_contaix_does_not_import_dn():
    code = "import sys, contaix, contaix.util; print('dn' in sys.modules)"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"


def test_the_helpers_of_dn_keep_their_names_in_contaix():
    import dn.util
    from contaix import save_to_file_and_return_file
    from contaix.util import is_url

    assert save_to_file_and_return_file is dn.util.save_to_file_and_return_file
    assert is_url is dn.util.is_url
    assert "save_to_file_and_return_file" in dir(contaix)
    assert {"is_url", "save_to_file_and_return_file"} <= set(dir(contaix.util))
    assert is_url("https://e.org") and not is_url("e.org")


@pytest.mark.parametrize("content", ["hello world", b"binary data"])
def test_save_to_file_and_return_file(content, tmp_path):
    path = Path(contaix.save_to_file_and_return_file(content, key=str(tmp_path / "x")))
    read = path.read_bytes if isinstance(content, bytes) else path.read_text
    assert read() == content


@pytest.mark.parametrize(
    "html, markdown",
    [
        ("<p>*</p>", "\\*"),
        ("<p>a <b>*</b> b</p>", "a **\\*** b"),
        ("<p>a <i>_ *</i> b</p>", "a *\\_ \\** b"),
        ("<p>a * b</p>", "a * b"),
        ("<p>[x]</p>", "\\[x\\]"),
    ],
)
def test_text_of_emphasis_marks_is_escaped_once(html, markdown):
    assert html_to_clean_markdown(html, sanitize=True) == markdown
