"""contaix.web against a local server: which page the cache returns, and which links a menu gives."""

import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

import pytest
import requests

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


@pytest.mark.parametrize("query", ["", "?q=1"])
def test_a_long_address_still_has_a_file_name(tmp_path, query):
    keys = {url_to_cache_key(f"https://e.org/{'é' * 200}{end}{query}") for end in "ab"}
    assert len(keys) == 2
    for key in keys:
        (tmp_path / key).write_text("x")
    longest_plain = "x" * (255 - len("e.org__.html"))
    assert url_to_cache_key(f"https://e.org/{longest_plain}") == f"e.org__{longest_plain}.html"


def test_an_rsc_page_is_cached_under_its_own_name(site, tmp_path):
    site.pages = {"/x.html": "html", "/x.html/y": "other"}
    for target in site.pages:
        fetch_nextjs_rsc(site.url + target, cache_dir=str(tmp_path))
    names = sorted(p.name.partition("__")[2] for p in tmp_path.iterdir())
    assert names == ["x.html.rsc", "x.html__y.rsc"]


def test_plain_addresses_keep_the_cache_key_they_had():
    assert url_to_cache_key("https://e.org/docs/a_b#part") == "e.org__docs__a_b.html"
    assert url_to_cache_key("http://h:8080/a/") == "h_8080__a.html"


@pytest.mark.parametrize("kind", ["html", "nextjs"])
def test_site_to_markdown_reads_the_cache_unless_forced(site, tmp_path, kind):
    def publish(edition):
        for name in "ab":
            text = f"{edition} text of {name}"
            page = _page(name, f"<p>{text}</p>")
            if kind == "nextjs":
                page = f'1:["$","article",null,{{"children":["$","p",null,{{"children":"{text} {WORDS}"}}]}}]'
                page += '\n2:"self.__next_f.push"'
            site.pages[f"/docs/{name}"] = page

    def read(**kwargs):
        url = site.url + "/docs/home"
        md = site_to_markdown(url, cache_dir=str(tmp_path), use_llms_full=False, **kwargs)
        return [e for e in ("first", "second") for n in "ab" if f"{e} text of {n}" in md]

    site.pages = {"/docs/home": '<a href="/docs/a">A</a> <a href="/docs/b">B</a>'}
    publish("first")
    assert read() == ["first", "first"]
    publish("second")
    assert read() == ["first", "first"]
    assert read(force=True) == ["second", "second"]
    publish("third")
    assert read() == ["second", "second"]  # what was fetched again is cached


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


@pytest.mark.parametrize(
    "href",
    [
        "_sources/index.rst.txt",
        "_static/a.html",
        "_images/a.html",
        "_downloads/1f/a.py",
        "_modules/pkg/a.html",
        "genindex.html",
        "py-modindex.html",
        "assets/Slides.PDF",
        "/en/shot.png",
        "examples.tar.gz",
    ],
)
def test_files_and_generated_indexes_are_not_pages(href):
    html = f'<a href="a.html">A</a> <a href="{href}">Other</a>'
    assert _urls("https://e.org/en/index.html", html) == ["https://e.org/en/a.html"]


@pytest.mark.parametrize("name", ["v1.2", "node.js", "package.json", "pdf", "images/", "search.html"])
def test_pages_named_like_a_file_are_pages(name):
    html = f'<a href="{name}">A</a>'
    assert _urls("https://e.org/en/index.html", html) == [f"https://e.org/en/{name}"]


def test_the_title_of_a_sphinx_page_is_not_next():
    html = """
    <div class="related" role="navigation"><ul><li><a href="install.html" accesskey="N">next</a></li></ul></div>
    <div class="toctree-wrapper"><a href="install.html">Installation</a></div>
    """
    pages = extract_site_nav("https://e.org/index.html", html=html)["pages"]
    assert [p["title"] for p in pages] == ["Installation"]


def test_other_menus_of_the_class_related_are_read():
    html = '''
    <nav class="docs-nav related"><a href="a.html">A</a></nav>
    <div class="related"><h2>Related articles</h2><a href="b.html">B</a></div>
    '''
    assert _urls("https://e.org/index.html", html) == [
        "https://e.org/a.html",
        "https://e.org/b.html",
    ]


def test_docs_in_a_folder_named_like_those_of_sphinx_are_pages():
    html = '<a href="a.html">A</a> <a href="_static/b.html">B</a>'
    assert _urls("https://e.org/_static/docs/index.html", html) == [
        "https://e.org/_static/docs/a.html"
    ]


def test_a_long_list_with_unclosed_items_is_read_quickly():
    html = "<ul>" + "".join(f'<li><a href="p{i}.html">P{i}</a>' for i in range(4000))
    start = time.perf_counter()
    assert len(_urls("https://e.org/index.html", html)) == 4000
    assert time.perf_counter() - start < 5


def test_what_is_no_address_is_left_out():
    html = '<base href="http://[x"><a href="http://[y">Y</a> <a href="a.html">A</a>'
    assert _urls("https://e.org/index.html", html) == ["https://e.org/a.html"]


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


def test_links_next_to_either_end_of_a_redirect_are_taken(site):
    other_host = site.url.replace("127.0.0.1", "localhost")
    site.pages = {
        "/guide/home": ("redirect", other_host + "/en/guide/home"),
        "/en/guide/home": f"""
            <a href="/guide/a">A</a> <a href="b">B</a> <a href="{site.url}/guide/c/d">C</a>
            <a href="/en/blog">Blog</a>
        """,
    }
    pages = extract_site_nav(site.url + "/guide/home")["pages"]
    assert [(p["url"], p["group"]) for p in pages] == [
        (other_host + "/guide/a", ""),
        (other_host + "/en/guide/b", ""),
        (site.url + "/guide/c/d", "C"),
    ]


def test_a_site_with_relative_links_becomes_markdown(site, tmp_path):
    site.pages = {
        "/docs/index.html": '<a href="a.html">A</a> <a href="sub/b.html">B</a>',
        "/docs/a.html": _page("A", "<p>text of a</p>"),
        "/docs/sub/b.html": _page("B", "<p>text of b</p>"),
    }
    md = site_to_markdown(site.url + "/docs/index.html", cache_dir=str(tmp_path))
    assert "text of a" in md and "text of b" in md


def test_a_dead_first_link_does_not_stop_the_site(site, tmp_path):
    site.pages = {
        "/docs/index.html": '<a href="gone.html">Gone</a> <a href="b.html">B</a>',
        "/docs/b.html": _page("B", "<p>text of b</p>"),
    }
    md = site_to_markdown(site.url + "/docs/index.html", cache_dir=str(tmp_path))
    assert "text of b" in md and "missing" not in md
    assert [p.name.partition("__")[2] for p in tmp_path.iterdir()] == ["docs__b.html.html"]


def test_a_dead_first_link_does_not_hide_a_nextjs_site(site, tmp_path):
    content = f'1:["$","article",null,{{"children":["$","p",null,{{"children":"text of b {WORDS}"}}]}}]'
    site.pages = {
        "/docs/home": '<a href="gone">Gone</a> <a href="b">B</a>',
        "/docs/b": content + '\n2:"self.__next_f.push"',
    }
    md = site_to_markdown(site.url + "/docs/home", cache_dir=str(tmp_path))
    assert "text of b" in md and "$" not in md


def test_a_site_with_no_page_to_read_leaves_the_file_there_was(site, tmp_path):
    site.pages = {"/docs/home": '<a href="a">A</a> <a href="b">B</a>'}
    copy = tmp_path / "copy.md"
    copy.write_text("an earlier copy")
    with pytest.raises(requests.HTTPError, match="/docs/a"):
        site_to_markdown(
            site.url + "/docs/home", output_file=str(copy), cache_dir=str(tmp_path)
        )
    assert copy.read_text() == "an earlier copy"


def _nextjs_menu():
    data = (
        r'{\"navigationData\":{\"tabs\":[{\"label\":\"T\",\"groups\":[{\"label\":\"G\",'
        r'\"pages\":[{\"path\":\"docs/a\",\"pageTitle\":\"A\"},'
        r'{\"path\":\"/docs/b\",\"pageTitle\":\"B\"}]}]}]}}'
    )
    return f'<script>self.__next_f.push([1,"{data}"])</script>'


def test_a_nextjs_menu_path_without_a_leading_slash_is_an_address():
    assert _urls("https://e.org/docs/home", _nextjs_menu()) == [
        "https://e.org/docs/a",
        "https://e.org/docs/b",
    ]


def test_a_nextjs_menu_follows_a_redirect_to_another_host(site):
    other_host = site.url.replace("127.0.0.1", "localhost")
    site.pages = {
        "/home": ("redirect", other_host + "/docs/home"),
        "/docs/home": _nextjs_menu(),
    }
    pages = extract_site_nav(site.url + "/home")["pages"]
    assert [p["url"] for p in pages] == [other_host + "/docs/a", other_host + "/docs/b"]


def test_spaces_around_an_address_are_no_part_of_it():
    assert _urls("https://e.org/index.html", '<a href=" a.html\n">A</a>') == [
        "https://e.org/a.html"
    ]
