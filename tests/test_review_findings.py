"""Failing tests for the sanitiser review (contaix tests/test_htmlmd.py)."""
import time
import pytest
from contaix.htmlmd import html_to_clean_markdown, sanitize_html

LIVE = ("<script", "<img", 'href="javascript')  # (the word onerror shown inside a code span is text)


def _renders(md):
    """The markdown rendered by markdown-it (CommonMark + tables, raw html on) and python-markdown."""
    mdit = pytest.importorskip("markdown_it").MarkdownIt("commonmark", {"html": True}).enable("table")
    markdown = pytest.importorskip("markdown")
    return {"markdown-it": mdit.render(md), "python-markdown": markdown.markdown(md, extensions=["fenced_code", "tables"])}


def _assert_inert(html):
    md = html_to_clean_markdown(html, sanitize=True)
    for name, shown in _renders(md).items():
        hits = [p for p in LIVE if p in shown.replace("&lt;", "")]
        assert not hits, (name, html, md, shown)


@pytest.mark.parametrize("wrapper", ["a href='http://a/'", "b", "strong", "i", "em", "s", "del"])
def test_a_pre_inside_an_inline_tag_keeps_its_fence(wrapper):
    name = wrapper.split()[0]
    _assert_inert(f"<{wrapper}><pre>&lt;script&gt;alert(1)&lt;/script&gt;</pre></{name}>")


def test_nested_strikethrough_cannot_open_a_tilde_fence():
    _assert_inert("<p><s><s>x</s></s></p><pre>~~~~\n&lt;script&gt;alert(1)&lt;/script&gt;\n</pre>")


def test_adjacent_code_spans_cannot_merge_their_backticks():
    _assert_inert("<p><code>a</code><code>`&lt;img src=x onerror=alert(1)&gt;`</code></p>")


def test_an_apostrophe_in_href_and_title_cannot_end_the_title():
    _assert_inert("<a href=\"http://a/'\" title=\"' ) [z](javascript:alert(1)) '\">t</a>")


@pytest.mark.xfail(strict=True, reason="python-markdown's fenced_code does not nest in list items; markdown-it and pandoc read it right")
def test_a_pre_inside_a_list_item_stays_code_in_python_markdown():
    _assert_inert("<ul><li><pre>&lt;script&gt;alert(1)&lt;/script&gt;</pre></li></ul>")


def test_escape_misc_false_does_not_switch_off_the_escape():
    md = html_to_clean_markdown("<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>", sanitize=True, escape_misc=False)
    assert "<script" not in md.replace("\\<", "")


@pytest.mark.parametrize("raw", ["script", "style", "title", "template", "noscript", "iframe"])
def test_a_self_closed_raw_text_element_still_hides_its_content(raw):
    assert "HIDDEN" not in sanitize_html(f"<p>a</p><{raw}/>HIDDEN</{raw}><p>b</p>")


@pytest.mark.parametrize("html", [
    "<div hidden>HIDDEN</div>", '<div style="display:none">HIDDEN</div>', '<span aria-hidden="true">HIDDEN</span>',
    "<noembed>HIDDEN</noembed>", "<noframes>HIDDEN</noframes>",
    "<script><!--<script></script>HIDDEN--></script>",
])
def test_text_a_browser_does_not_show_is_dropped(html):
    assert "HIDDEN" not in html_to_clean_markdown(html, sanitize=True)


def test_invisible_and_control_characters_are_removed():
    md = html_to_clean_markdown("<p>a​b‮c⁦d\x1b]8;;http://e\x07f\x1b[2J</p>", sanitize=True)
    assert not any(ch in md for ch in "​‮⁦\x1b\x07"), repr(md)


def test_rewrite_src_and_alt_cannot_break_out_of_the_image():
    from scraped.html_markdown import html_to_markdown_str, narrow_text_escape
    html = sanitize_html('<img src="http://x/a.png) [y](javascript:alert(1)" alt="a">', rewrite_src=lambda s: s)
    html += sanitize_html('<img src="http://x/b.png" alt="x\n\n# h">', rewrite_src=lambda s: s)
    md = html_to_markdown_str(html, parser="lxml", text_escape=narrow_text_escape)
    for shown in _renders(md).values():
        assert 'href="javascript' not in shown and "<h1" not in shown, (md, shown)


def test_rewrite_href_returning_a_non_string_is_refused_not_a_crash():
    assert sanitize_html('<a href="http://a">t</a>', rewrite_href=lambda h: 5) == "<a>t</a>"


@pytest.mark.parametrize("shape", [
    lambda n: "<p>" + "[<br>" * n + "</p>",                       # text escape: one replace per sibling
    lambda n: "<p>" + "- x<br>" * n + "</p>",                     # line-start escape
    lambda n: "<div>" + "<div><div><p>x</p></div></div>" * n + "</div>",  # wrapper-chain unwrap
    lambda n: "<ul><li>a</li></ul>text" * n,                     # inline content after a list
])
def test_sibling_heavy_pages_convert_in_linear_time(shape):
    """Four times the page costs about four times, not sixteen: a ratio, so a slow machine cannot fail it."""

    def seconds(n):
        html = shape(n)
        t = time.perf_counter()
        html_to_clean_markdown(html, sanitize=True)
        return time.perf_counter() - t

    small, large = min(seconds(3000), seconds(3000)), min(seconds(12000), seconds(12000))
    assert large < 9 * max(small, 0.05), (small, large)


def test_untrusted_html_over_the_size_limit_is_refused_before_it_is_parsed():
    big = "<p>" + "x" * 1000 + "</p>"
    with pytest.raises(ValueError, match="over the limit"):
        sanitize_html(big, max_chars=500)
    assert sanitize_html(big, max_chars=None).startswith("<p>")  # lifted by the caller
    assert sanitize_html(big).startswith("<p>")  # the default limit is far above a page
    from contaix.htmlmd import DFLT_MAX_CHARS

    with pytest.raises(ValueError):
        sanitize_html("a" * (DFLT_MAX_CHARS + 1))


def test_a_head_without_its_end_tag_does_not_swallow_the_page():
    assert "BODY" in sanitize_html("<head><title>t</title><p>BODY</p>")
