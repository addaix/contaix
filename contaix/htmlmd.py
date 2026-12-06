"""Light html -> markdown: no web-scraping stack, optional sanitising for untrusted html.

``import contaix.htmlmd`` costs only ``scraped.html_markdown`` (``markdownify`` and
``bs4``): no pandas, numpy, requests or notebook tooling. :mod:`contaix.web` re-exports
:func:`html_to_clean_markdown`, so existing imports keep working.

>>> html_to_clean_markdown("<h1>Hi</h1><p>a <b>b</b></p>")
'# Hi\\n\\na **b**'

For html you do not trust, ``sanitize=True`` keeps only structure and words:

>>> html_to_clean_markdown('<p onclick="x()">a</p><script>x()</script>', sanitize=True)
'a'
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from html.parser import HTMLParser
from urllib.parse import urlsplit

from scraped.html_markdown import (
    HTML_TO_MARKDOWN_DEFAULTS,
    html_to_markdown_str,
    narrow_text_escape,
)

__all__ = ["html_to_clean_markdown", "sanitize_html"]

#: nesting depth beyond which tags are unwrapped (their content stays)
DFLT_MAX_DEPTH = 100
#: ceiling for ``colspan`` / ``rowspan``
DFLT_MAX_SPAN = 100
#: most attributes one tag may carry in :func:`sanitize_html`: a real tag has a handful
DFLT_MAX_ATTRS = 1000
#: longest html (in characters) :func:`sanitize_html` takes by default: about 20 MB
DFLT_MAX_CHARS = 20_000_000

ALLOWED_TAGS = frozenset(
    "a abbr article aside b blockquote br caption cite code dd del details div dl dt em "
    "figcaption figure footer h1 h2 h3 h4 h5 h6 header hr i img ins kbd li main mark nav "
    "ol p pre q s section small span strong sub summary sup table tbody td tfoot th thead "
    "time tr u ul".split()
)
VOID_TAGS = frozenset(
    "br hr img embed frame input source track wbr area col link meta base param".split()
)
#: elements dropped together with everything inside them
DROPPED_TAGS = frozenset(
    "script style head title noscript template iframe object embed svg math "
    "canvas audio video applet frame frameset noembed noframes".split()
)
SAFE_LINK_SCHEMES = ("http", "https", "mailto")
KEEP_ATTRS = {
    "a": ("href", "title"),
    "img": ("alt", "title"),
    "td": ("colspan", "rowspan"),
    "th": ("colspan", "rowspan"),
}


#: characters that never belong in a kept address: they can end a markdown paragraph or
#: open html / an autolink once the address is written into markdown
_UNSAFE_URL_CHARS = re.compile(r"[\x00-\x20\x7f<>\"`\\]")


#: characters nobody means to show a reader and an agent should not be handed: control
#: characters (but a tab and a line end), zero-width and bidi-control characters, the byte
#: order mark, and the invisible "tag" characters (U+E0000 block, which can carry a hidden
#: message). The zero-width joiner and non-joiner stay: some scripts need them.
_INVISIBLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f­؜᠎​‎‏‪-‮⁠-⁤⁦-⁯﻿\U000e0000-\U000e007f]")
#: elements a browser does not show whatever their tag
_HIDING_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|pt|em|rem|%)?\s*(?:;|$)"
    r"|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)",
    re.IGNORECASE,
)
#: the tags that may stand in a ``<head>``: any other one ends it (a browser does the same)
_HEAD_TAGS = frozenset("title meta link style script base noscript template".split())


#: a tag with ``n`` attributes is at least ``2n`` characters long
_LONG_TAG = re.compile(r"<[A-Za-z][^<>]{2000,}")


def _refuse_attribute_floods(text: str, max_attrs: int) -> None:
    """Raise ``ValueError`` for a tag that cannot have fewer than about ``max_attrs`` attributes.

    The stdlib parser builds the whole attribute list of a tag (and spends memory in its
    regex on the way) before anything can count it, so the limit has to be applied to the
    raw text, before parsing. Only a run too long to be an ordinary tag is looked at; its
    separators (spaces, tabs, line ends) are counted generously, at ten per attribute, so
    that a long ``title`` or ``alt`` is not taken for a flood. The exact count is checked
    again, on the parsed tag, by :func:`sanitize_html`.

    >>> _refuse_attribute_floods("<p " + " ".join("a" * 5000) + ">", 100)
    Traceback (most recent call last):
    ...
    ValueError: a <p> tag has far more attributes than the limit of 100 (max_attrs=None lifts it)
    >>> _refuse_attribute_floods("<p title='" + "word " * 500 + "'>", 100)
    """
    for m in _LONG_TAG.finditer(text):
        run = m.group()
        if sum(map(run.count, " \t\n\r\f")) > 10 * max_attrs:
            tag = re.match(r"<([A-Za-z][^\s/]*)", run)[1].lower()
            raise ValueError(
                f"a <{tag}> tag has far more attributes than the limit of {max_attrs:,} "
                "(max_attrs=None lifts it)"
            )


def _visible(text: str) -> str:
    return _INVISIBLE.sub("", text)


def _is_hidden(attrs) -> bool:
    """Whether the attributes say a browser does not show the element (``hidden``, ``aria-hidden``, an inline style)."""
    found = {k: (v or "") for k, v in attrs}
    return (
        "hidden" in found
        or found.get("aria-hidden", "").strip().lower() == "true"
        or bool(_HIDING_STYLE.search(found.get("style", "")))
    )


def _plain(value: str) -> str:
    """Text for a place inside markdown syntax (a title, alt text): one line, nothing that opens or closes anything."""
    return " ".join(re.sub(r'[<>\\"\[\]]', "", _visible(value)).split())


def _safe_link(value: str | None) -> bool:
    if not value or not isinstance(value, str):
        return False
    value = value.strip()
    if _UNSAFE_URL_CHARS.search(value):
        return False
    try:
        return urlsplit(value).scheme in SAFE_LINK_SCHEMES
    except ValueError:  # e.g. "http://[x": one hostile link must not abort the page
        return False


def sanitize_html(
    text: str,
    *,
    rewrite_src: Callable[[str], str | None] = lambda src: None,
    rewrite_href: Callable[[str], str | None] | None = None,
    max_depth: int = DFLT_MAX_DEPTH,
    max_span: int = DFLT_MAX_SPAN,
    max_chars: int | None = DFLT_MAX_CHARS,
    max_attrs: int | None = DFLT_MAX_ATTRS,
) -> str:
    """The content of an html page as a safe fragment: structure and words, nothing live.

    A page longer than ``max_chars`` (default :data:`DFLT_MAX_CHARS`; ``None`` for no limit)
    raises ``ValueError`` before anything is parsed: the cost of parsing untrusted html grows
    with its size (a tag with a million attributes cost 800 MB), so the limit is the caller's
    to set, not a silent truncation. For the same reason a tag with more than ``max_attrs``
    attributes (default :data:`DFLT_MAX_ATTRS`; ``None`` for no limit) raises ``ValueError``:
    the memory the parser and the cleaner spend on one tag grows with its attribute list
    (a million attributes cost about half a gigabyte), whatever the page's total size.

    Only :data:`ALLOWED_TAGS` survive, with a few plain attributes (:data:`KEEP_ATTRS`):
    no script, style, frame, form, event handler, ``class`` or ``id``. A link keeps only an
    ``http(s)`` or ``mailto`` address, which ``rewrite_href(href)``, when given, may change
    or refuse (``None``: the link keeps its words and loses its address).
    ``rewrite_src(src)`` decides each image: the url to show it from, or ``None`` for its alt
    text instead (by default every remote image becomes its alt text). Nesting deeper than
    ``max_depth`` is unwrapped, spans are capped at ``max_span``, and unbalanced tags are
    closed so the fragment can never swallow what is joined after it.

    >>> sanitize_html('<body><script>x()</script><h1 onclick="x()">Hi</h1><a href="javascript:x()">y</a></body>')
    '<h1>Hi</h1><a>y</a>'
    >>> sanitize_html("<div><p>unclosed")
    '<div><p>unclosed</p></div>'
    >>> sanitize_html('<img src="http://e/x.png" alt="a cat">')
    'a cat'
    """
    if max_chars is not None and len(text) > max_chars:
        raise ValueError(
            f"the html is {len(text):,} characters, over the limit of {max_chars:,} "
            "(max_chars=None lifts it): untrusted html is not parsed past it"
        )
    out: list[str] = []
    open_tags: list[str] = []
    skip: list[str] = []  # the dropped elements we are inside
    double_escaped: list[
        int
    ] = []  # `<!--<script>` seen inside a dropped script: one end tag to ignore

    class Cleaner(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if max_attrs is not None and len(attrs) > max_attrs:
                raise ValueError(
                    f"a <{tag}> tag has {len(attrs):,} attributes, over the limit of "
                    f"{max_attrs:,} (max_attrs=None lifts it)"
                )
            if tag == "body" and skip and skip[0] in ("head", "title"):
                skip.clear()  # </head> or </title> was left out: the body starts here
            if skip and skip[0] == "head" and tag not in _HEAD_TAGS:
                skip.clear()  # an element of the body ends a head that was left open
            if skip:
                if tag == skip[-1]:
                    skip.append(tag)
                return
            if tag in DROPPED_TAGS or _is_hidden(attrs):
                if tag not in VOID_TAGS:
                    skip.append(tag)
                return
            if tag not in ALLOWED_TAGS or len(open_tags) >= max_depth:
                return  # unwrapped: its content stays
            if (tag in ("td", "th") and "tr" not in open_tags) or (
                tag in ("tr", "thead", "tbody", "tfoot") and "table" not in open_tags
            ):
                return  # a stray cell or row: the parser would not build the table around it
            kept = dict(attrs)
            parts = [tag]
            for attr in KEEP_ATTRS.get(tag, ()):
                value = kept.get(attr)
                if attr == "href":
                    if not _safe_link(value):
                        continue
                    if rewrite_href is not None:
                        value = rewrite_href(value)
                        if not _safe_link(value):
                            continue
                if attr in ("colspan", "rowspan"):
                    if not (value or "").strip().isdigit():
                        continue
                    value = str(min(int(value.strip()), max_span))
                if attr in ("title", "alt") and value is not None:
                    # a blank line would end the markdown paragraph; <> could open html; a
                    # backslash or a quote would end a title early in a renderer that does not
                    # read the converter's \" escape (python-markdown does not); [] end alt text
                    value = _plain(value)
                if value is not None:
                    parts.append(f'{attr}="{html.escape(value, quote=True)}"')
            if tag == "img":
                shown = rewrite_src(kept.get("src") or "")
                if shown is None or not isinstance(shown, str) or not shown.strip():
                    out.append(html.escape(_visible(kept.get("alt") or "")))
                    return
                # the address is written into ![alt](src): nothing in it may end it early
                shown = re.sub(
                    r"[ ()'\"<>`\\\x00-\x20\x7f]",
                    lambda m: f"%{ord(m.group()):02X}",
                    shown.strip(),
                )
                parts.append(f'src="{html.escape(shown, quote=True)}"')
            out.append(f"<{' '.join(parts)}>")
            if tag not in VOID_TAGS:
                open_tags.append(tag)

        def handle_endtag(self, tag):
            if skip:
                if tag == skip[-1]:
                    if tag == "script" and double_escaped:
                        double_escaped.pop()  # `<!--<script>` in a script: this end tag does not close it
                    else:
                        skip.pop()
                return
            if tag in ALLOWED_TAGS and tag not in VOID_TAGS and tag in open_tags:
                while open_tags:
                    top = open_tags.pop()
                    out.append(f"</{top}>")
                    if top == tag:
                        break

        def handle_data(self, data):
            if skip:
                # a browser reads `<!--<script>` inside a script as the start of a nested one:
                # its next `</script>` does not end the element; the stdlib parser's does
                if skip[-1] == "script" and re.search(
                    r"<!--[\s\S]*<script", data, re.I
                ):
                    double_escaped.append(1)
                return
            out.append(html.escape(_visible(data), quote=False))

        def handle_startendtag(self, tag, attrs):
            # a browser ignores the slash of `<script/>` or `<b/>`: it is a start tag
            # (only void elements and svg/math close themselves)
            self.handle_starttag(tag, attrs)
            if tag in VOID_TAGS or tag in ("svg", "math"):
                self.handle_endtag(tag)

    if max_attrs is not None:
        _refuse_attribute_floods(text, max_attrs)
    cleaner = Cleaner(convert_charrefs=True)
    cleaner.feed(text)
    cleaner.close()
    while open_tags:
        out.append(f"</{open_tags.pop()}>")
    return "".join(out).strip()


_LIST_FENCE = re.compile(r"^(?P<indent> +)(?P<fence>`{3,}|~{3,})[^`]*$")


def _indent_fences_in_lists(markdown: str) -> str:
    """Turn a fenced code block that sits inside a list item into an indented one.

    python-markdown's ``fenced_code`` does not nest fences in lists (markdown-it and
    pandoc do), so the fence markers would show as text there; an indented code block
    reads as code everywhere. python-markdown reads a list item's content only when it is
    indented by a multiple of four, so the block is indented to the next multiple of four
    at or past four beyond the fence (eight for a top-level item): a CommonMark parser
    then keeps one or two leading spaces in the code, which are harmless. A fence at the
    left margin is left alone.

    >>> print(_indent_fences_in_lists("* a\\n\\n  ```\\n  x = 1\\n  ```\\n* b"))
    * a
    <BLANKLINE>
          x = 1
    <BLANKLINE>
    * b
    >>> print(_indent_fences_in_lists("```\\nx\\n```"))
    ```
    x
    ```
    """
    out: list[str] = []
    closing = None  # the fence line that ends the block being rewritten
    indent = code_indent = ""
    just_closed = False  # python-markdown ends the block only at a blank line
    for line in markdown.split("\n"):
        if closing is None:
            if just_closed and line.strip():
                out.append("")
            just_closed = False
            m = _LIST_FENCE.match(line)
            if m:
                indent, closing = m["indent"], m["fence"]
                code_indent = " " * (4 * -(-(len(indent) + 4) // 4))  # ceil to 4
                continue
            out.append(line)
        elif line.strip() == closing or (
            line.strip() and set(line.strip()) == {closing[0]} and len(line.strip()) >= len(closing)
        ):
            closing, just_closed = None, True
        else:
            out.append(f"{code_indent}{line[len(indent):]}" if line.strip() else "")
    return "\n".join(out)


def html_to_clean_markdown(
    html: str,
    *,
    body_width: int = 0,
    ignore_images: bool = True,
    include_links: bool = True,
    sanitize: bool = False,
    **markdownify_options,
) -> str:
    """Convert HTML to clean markdown (via ``markdownify``, MIT-licensed).

    A thin wrapper over :func:`scraped.html_markdown.html_to_markdown_str` (with the
    ``lxml`` parser and no trailing newline), which owns the cleaning passes.

    Parameters
    ----------
    html : str
        Raw HTML content.
    body_width : int
        Kept for backward compatibility. Only ``0`` (no wrapping, the default)
        is supported; any other value raises ``ValueError``.
    ignore_images : bool
        Whether to skip image tags.
    include_links : bool
        Whether to include hyperlinks in output (``False`` keeps the link text only).
    sanitize : bool
        Pass the html through :func:`sanitize_html` first: use it for untrusted html.
        Remote images become their alt text, and only ``http(s)``/``mailto`` links stay.
        Text is also escaped, so text that merely *displays* ``<script>`` or
        ``[x](javascript:..)`` stays literal text in the markdown: by ``scraped``'s
        :func:`~scraped.html_markdown.narrow_text_escape` (only ``\\ < > [ ] & ~`` and the
        backtick, so prose keeps its ``= + | -``), unless you pass ``text_escape`` (your
        own function) or ``escape_misc`` (markdownify's wider escaping). The escape runs on
        the tree that is converted, outside code, and the line starts that no text escape
        can cover (lists, headings, fences, tables) are escaped by ``scraped`` as well.
    **markdownify_options
        Options for ``markdownify.MarkdownConverter``, overriding
        :data:`HTML_TO_MARKDOWN_DEFAULTS`. Unknown names raise ``TypeError``
        (``MarkdownConverter`` would silently ignore them), in particular the
        ``html2text`` options this function accepted before (``ignore_links``,
        ``unicode_snob``, ...).

    >>> html_to_clean_markdown("<h1>Hi</h1><p>a <b>b</b> <a href='u'>c</a></p>")
    '# Hi\\n\\na **b** [c](u)'
    >>> html_to_clean_markdown("<p>a <a href='u'>c</a></p>", include_links=False)
    'a c'
    >>> html_to_clean_markdown("<p>a <a href='javascript:x()'>c</a></p>", sanitize=True)
    'a c'
    >>> html_to_clean_markdown('<p>&lt;script&gt;x()&lt;/script&gt;</p>', sanitize=True)
    '\\\\<script\\\\>x()\\\\</script\\\\>'
    """
    if body_width:
        raise ValueError(
            "body_width is not supported: markdownify never wraps lines. "
            "Pass body_width=0 (the default)."
        )
    if sanitize:
        html = sanitize_html(html)
        # Text nodes are decoded to plain text by the converter: escape their markdown and
        # html syntax so entity-escaped tags and ``[x](javascript:..)`` stay literal text.
        # Whoever passes escape_misc or their own text_escape owns the escaping.
        if markdownify_options.get("clean") is False:
            # the narrow escape needs scraped's cleaning passes: without them, the wide one
            markdownify_options.setdefault("escape_misc", True)
        # Only a real choice replaces the narrow escape: a truthy ``escape_misc`` or a
        # function as ``text_escape``. ``escape_misc=False`` or ``text_escape=None`` mean
        # "not that one", never "no escaping" on html that cannot be trusted.
        if not markdownify_options.get("escape_misc") and not callable(
            markdownify_options.get("text_escape")
        ):
            markdownify_options.pop("escape_misc", None)
            markdownify_options["text_escape"] = narrow_text_escape
    markdown = html_to_markdown_str(
        html,
        ignore_images=ignore_images,
        include_links=include_links,
        parser="lxml",
        **markdownify_options,
    )
    return _indent_fences_in_lists(markdown).strip()
