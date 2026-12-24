"""contaix.urls: the address read from a text is the one written there (no network)."""

import json
from types import SimpleNamespace

import pytest

from contaix import urls
from contaix.urls import extract_urls, extract_urls_only, verify_urls

PYTHON = "https://en.wikipedia.org/wiki/Python_(programming_language)"


def _found(text):
    return [url for _, url in extract_urls(text)]


@pytest.fixture
def checked(monkeypatch):
    """The addresses ``verify_urls`` asks for, in order; each answers 200."""
    asked = []

    def head(url, **kwargs):
        asked.append(url)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(urls, "_get_head_with_headers", head)
    return asked


@pytest.mark.parametrize(
    "url",
    [
        PYTHON,
        PYTHON + "#History",
        "https://e.org/f_(a)_(b)/c",
        "https://e.org?q=1",
        "https://e.org?q=1&r=a/b",
        "https://e.org#part",
        "https://e.org:8080/a?b=(c)",
        "https://e.org/a?b=1;c=2#d",
    ],
)
@pytest.mark.parametrize(
    "text",
    [
        "{}",
        "See {}.",
        "(see {})",
        "(see {}).",
        "[a label]({})",
        "([a label]({})).",
        "<{}>",
        "**{}**",
        '"{}"',
        "'{}'",
        "`{}`",
        "| {}|x |",
        '<a href="{}">x</a>',
        "Have you read {}?",
    ],
)
def test_the_address_is_read_as_it_is_written(url, text):
    assert _found(text.format(url)) == [url]
    assert [u for _, u in extract_urls_only(text.format(url))] == [url]


@pytest.mark.parametrize(
    "url",
    [
        "https://e.org/a,b.html",
        "https://e.org/it's",
        "https://e.org/x[1].html",
        "https://e.org/wiki/Mr.",
        "https://e.org/{id}",
    ],
)
def test_the_target_of_a_markdown_link_is_taken_whole(url):
    assert list(extract_urls(f"[label]({url}), then.")) == [("label", url)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("https://a.org,https://b.org", ["https://a.org", "https://b.org"]),
        ("https://a.org/x, https://b.org/y.", ["https://a.org/x", "https://b.org/y"]),
        ("(https://a.org/x)(https://b.org/y)", ["https://a.org/x", "https://b.org/y"]),
        ("https://a.org/f(x", ["https://a.org/f"]),
        ("https://a.org/x)", ["https://a.org/x"]),
        ("https://a.org\\nnext", ["https://a.org"]),
        ("https://a.org...", ["https://a.org"]),
    ],
)
def test_what_follows_an_address_is_not_part_of_it(text, expected):
    assert _found(text) == expected


def test_verify_urls_checks_the_address_in_the_text(checked):
    assert verify_urls(f"See {PYTHON} and https://a.org?q=1.") == {
        PYTHON: 200,
        "https://a.org?q=1": 200,
    }
    assert checked == [PYTHON, "https://a.org?q=1"]


@pytest.mark.parametrize(
    "text",
    [
        "[A](https://a.org) and [B](https://b.org)",
        "[1] Smith, https://a.org\n[2] Jones, https://b.org",
        "['https://a.org', 'https://b.org']",
        '["https://a.org", "https://b.org"',
        '[{"url": "https://a.org"}, {"url": "https://b.org"}]',
        '["https://a.org", ["https://b.org"]]',
    ],
    ids=["links", "references", "python", "cut", "objects", "nested"],
)
def test_a_text_that_opens_with_a_bracket_is_read_like_any_other(checked, text):
    verify_urls(text)
    assert checked == ["https://a.org", "https://b.org"]


def test_a_json_list_of_urls_is_taken_as_it_is(checked):
    listed = ["https://a.org/x,y", "https://b.org/z."]
    assert list(verify_urls("  " + json.dumps(listed))) == listed
    assert verify_urls(listed) == dict.fromkeys(listed, 200)


@pytest.mark.parametrize("closing", ["", "]"])
def test_deep_brackets_are_not_a_list_of_urls(closing):
    assert urls._json_list_of_strings("[" * 100_000 + closing * 100_000) is None
