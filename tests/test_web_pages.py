"""contaix.web against a local server: which page the cache returns, and which links a menu gives."""

import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

import pytest

from contaix.web import (
    extract_site_nav,
    fetch_nextjs_rsc,
    fetch_page,
    site_to_markdown,
    url_to_cache_key,
)

WORDS = "word " * 40  # enough text for the main content to be recognised


def _page(title, body=""):
    return f"<html><body><main><h1>{title}</h1><p>{WORDS}</p>{body}</main></body></html>"


@pytest.fixture
def site():
    """A local site: ``site.pages`` maps a request target to html, or to ``("redirect", target)``."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.hits[self.path] += 1
            found = self.server.pages.get(self.path)
            if isinstance(found, tuple):
                self.send_response(302)
                self.send_header("Location", found[1])
                self.end_headers()
                return
            self.send_response(200 if found else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((found or "missing").encode())

        def do_HEAD(self):
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.pages, server.hits = {}, Counter()
    server.url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


# --- the page cache ---------------------------------------------------------


@pytest.mark.parametrize("fetch", [fetch_page, fetch_nextjs_rsc])
def test_pages_that_differ_in_their_query_are_cached_apart(site, tmp_path, fetch):
    site.pages = {"/doc?id=1": "one", "/doc?id=2": "two", "/doc": "none"}
    for _ in range(2):  # the second round comes from the cache
        got = [
            fetch(site.url + target, cache_dir=str(tmp_path)) for target in site.pages
        ]
        assert got == ["one", "two", "none"]
    assert set(site.hits.values()) == {1}


@pytest.mark.parametrize(
    "one, other",
    [
        ("https://e.org/a?x=1", "https://e.org/a?x=2"),
        ("https://e.org/a?x=1", "https://e.org/a"),
        ("https://e.org/a;v=1", "https://e.org/a;v=2"),
        ("https://e.org/a/b", "https://e.org/a__b"),
        ("https://e.org/a_/b", "https://e.org/a/_b"),
        ("https://e.org/a:b", "https://e.org/a_b"),
    ],
)
def test_different_addresses_have_different_cache_keys(one, other):
    assert url_to_cache_key(one) != url_to_cache_key(other)


def test_a_cache_key_is_a_file_name_whatever_the_query():
    key = url_to_cache_key("https://e.org/a?next=/b/../c&q=" + "x" * 500)
    assert "/" not in key and "?" not in key
    assert key.startswith("e.org__a") and key.endswith(".html")
    assert len(key) < 100


def test_plain_addresses_keep_the_cache_key_they_had():
    assert url_to_cache_key("https://e.org/docs/a_b#part") == "e.org__docs__a_b.html"
    assert url_to_cache_key("http://h:8080/a/") == "h_8080__a.html"


def test_site_to_markdown_reads_the_cache_unless_forced(site, tmp_path):
    kwargs = dict(cache_dir=str(tmp_path), use_llms_full=False)
    site.pages = {
        "/docs/home": '<a href="/docs/a">A</a>',
        "/docs/a": _page("A", "<p>first text</p>"),
    }
    assert "first text" in site_to_markdown(site.url + "/docs/home", **kwargs)
    site.pages["/docs/a"] = _page("A", "<p>second text</p>")
    assert "first text" in site_to_markdown(site.url + "/docs/home", **kwargs)
    forced = site_to_markdown(site.url + "/docs/home", force=True, **kwargs)
    assert "second text" in forced and "first text" not in forced
    # what was fetched again is what the cache now holds
    assert "second text" in site_to_markdown(site.url + "/docs/home", **kwargs)


# --- the links of a menu ----------------------------------------------------


def _urls(start_url, html):
    return [p["url"] for p in extract_site_nav(start_url, html=html)["pages"]]


def test_relative_links_are_resolved_against_the_page():
    html = """
    <a href="install.html">Install</a> <a href="./use/">Use</a>
    <a href="../en/api.html#top">API</a> <a href="//e.org/docs/en/x">X</a>
    """
    assert _urls("https://e.org/docs/en/index.html", html) == [
        "https://e.org/docs/en/install.html",
        "https://e.org/docs/en/use/",
        "https://e.org/docs/en/api.html",
        "https://e.org/docs/en/x",
    ]


def test_relative_links_out_of_the_docs_or_the_site_are_left_out():
    html = """
    <a href="../fr/a.html">French</a> <a href="//other.org/docs/en/a">Other</a>
    <a href="mailto:a@e.org">Mail</a> <a href="javascript:void(0)">Menu</a>
    <a href="tel:123">Call</a> <a href="a.html">A</a>
    """
    assert _urls("https://e.org/docs/en/index.html", html) == [
        "https://e.org/docs/en/a.html"
    ]


def test_links_within_the_page_are_not_pages():
    html = '<a href="#content">Skip to content</a> <a href="">Here</a> <a href="?theme=dark">Dark</a>'
    assert _urls("https://e.org/docs/index.html", html) == []


def test_a_base_element_sets_where_relative_links_start():
    html = '<head><base href="/docs/v2/"></head><a href="a.html">A</a>'
    assert _urls("https://e.org/docs/index.html", html) == [
        "https://e.org/docs/v2/a.html"
    ]


def test_a_link_without_words_does_not_hide_the_one_that_has_them():
    html = '<a href="a.html"><img src="logo.png"></a> <a href="a.html">A</a>'
    pages = extract_site_nav("https://e.org/index.html", html=html)["pages"]
    assert [p["title"] for p in pages] == ["A"]


def test_the_page_sources_sphinx_links_to_are_not_pages():
    html = '<a href="a.html">A</a> <a href="_sources/index.rst.txt">Page source</a>'
    assert _urls("https://e.org/en/index.html", html) == ["https://e.org/en/a.html"]


def test_relative_links_follow_the_address_a_redirect_leads_to(site):
    site.pages = {
        "/": ("redirect", "/en/latest/"),
        "/en/latest/": '<a href="a.html">A</a> <a href="/about">About</a>',
    }
    pages = extract_site_nav(site.url + "/")["pages"]
    assert [p["path"] for p in pages] == ["/en/latest/a.html", "/about"]


def test_docs_that_moved_are_read_where_they_are_now(site):
    site.pages = {
        "/old/home": ("redirect", "/new/home"),
        "/new/home": '<a href="a.html">A</a> <a href="/about">About</a>',
    }
    pages = extract_site_nav(site.url + "/old/home")["pages"]
    assert [p["path"] for p in pages] == ["/new/a.html"]


def test_a_site_with_relative_links_becomes_markdown(site, tmp_path):
    site.pages = {
        "/docs/index.html": '<a href="a.html">A</a> <a href="sub/b.html">B</a>',
        "/docs/a.html": _page("A", "<p>text of a</p>"),
        "/docs/sub/b.html": _page("B", "<p>text of b</p>"),
    }
    md = site_to_markdown(site.url + "/docs/index.html", cache_dir=str(tmp_path))
    assert "text of a" in md and "text of b" in md


def test_a_nextjs_menu_path_without_a_leading_slash_is_an_address():
    data = (
        r'{\"navigationData\":{\"tabs\":[{\"label\":\"T\",\"groups\":[{\"label\":\"G\",'
        r'\"pages\":[{\"path\":\"docs/a\",\"pageTitle\":\"A\"},'
        r'{\"path\":\"/docs/b\",\"pageTitle\":\"B\"}]}]}]}}'
    )
    html = f'<script>self.__next_f.push([1,"{data}"])</script>'
    assert _urls("https://e.org/docs/home", html) == [
        "https://e.org/docs/a",
        "https://e.org/docs/b",
    ]
