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
import secrets
from collections.abc import Callable, Collection
from html.parser import HTMLParser
from urllib.parse import urlsplit

from scraped.html_markdown import (
    HTML_TO_MARKDOWN_DEFAULTS,
    html_to_markdown_str,
    narrow_text_escape,
)

__all__ = [
    "html_to_clean_markdown",
    "sanitize_html",
    "html5lib_normalize",
    "hidden_classes_from_css",
    "hidden_classes_from_html",
]

#: nesting depth beyond which tags are unwrapped (their content stays)
DFLT_MAX_DEPTH = 100
#: ceiling for ``colspan`` / ``rowspan``
DFLT_MAX_SPAN = 100
#: most attributes one tag may carry in :func:`sanitize_html`: a real tag has a handful
DFLT_MAX_ATTRS = 1000
#: longest html (in characters) :func:`sanitize_html` takes by default: about 20 MB
DFLT_MAX_CHARS = 20_000_000
#: most linked stylesheets :func:`hidden_classes_from_html` asks its loader for
DFLT_MAX_STYLESHEETS = 32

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
_HIDING_VALUES = {
    "display": re.compile(r"none"),
    "visibility": re.compile(r"hidden"),
    "font-size": re.compile(r"0(?:\.0+)?(?:px|pt|em|rem|%)?"),
    "opacity": re.compile(r"0(?:\.0+)?%?"),
}
_IMPORTANT = re.compile(r"\s*!\s*important\s*$", re.IGNORECASE)
_CSS_WIDE = r"inherit|initial|unset|revert|revert-layer"
_CSS_FUNCTION = r"(?:var|calc|clamp|min|max|env|attr)\(.*\)"
_LENGTH = r"[+-]?(?:[0-9]*\.)?[0-9]+(?:e[+-]?[0-9]+)?(?:[a-z]+|%)?"
_DISPLAY_WORDS = frozenset(
    "none contents block inline run-in flow flow-root table flex grid ruby list-item inline-block "
    "inline-table inline-flex inline-grid table-row-group table-header-group table-footer-group "
    "table-row table-cell table-column-group table-column table-caption ruby-base ruby-text "
    "ruby-base-container ruby-text-container -webkit-box -webkit-inline-box -moz-box".split()
)
#: what a browser accepts for each property: a value it does not accept is dropped, so it
#: never overrides an earlier one (``display:none;display:blockx`` hides)
_VALID_VALUES = {
    "display": lambda v: (
        bool(re.fullmatch(rf"{_CSS_WIDE}|{_CSS_FUNCTION}", v))
        or (0 < len(v.split()) <= 3 and set(v.split()) <= _DISPLAY_WORDS)
    ),
    "visibility": lambda v: bool(
        re.fullmatch(rf"visible|hidden|collapse|{_CSS_WIDE}|{_CSS_FUNCTION}", v)
    ),
    "font-size": lambda v: bool(
        re.fullmatch(
            rf"{_LENGTH}|(?:xx?x?-)?(?:small|large)|medium|smaller|larger|math|{_CSS_WIDE}|{_CSS_FUNCTION}",
            v,
        )
    ),
    "opacity": lambda v: bool(
        re.fullmatch(rf"{_LENGTH}|{_CSS_WIDE}|{_CSS_FUNCTION}", v)
    ),
}


def _declarations(text: str) -> list[str]:
    """``text`` split at the ``;`` that end declarations, not those inside a string or parentheses."""
    out, start, quote, depth = [], 0, "", 0
    for i, ch in enumerate(text):
        if quote:
            quote = "" if ch == quote and text[i - 1] != "\\" else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
        elif ch == ";" and not depth:
            out.append(text[start:i])
            start = i + 1
    return [*out, text[start:]]


def _hides(declarations: str) -> bool:
    """Whether a declaration list (an inline style, a rule's own body) hides its element.

    Whole property names only (not ``--display`` or ``xdisplay``), the value that wins (the
    last one, unless an earlier one is ``!important``), and only values a browser applies.

    >>> [_hides(d) for d in ("display:none", "--display:none", "display:none;display:block",
    ...                      "display:none !important;display:block", "opacity:0 !important",
    ...                      "display:none;display:blockx", 'display:none;font-family:"a;display:block"')]
    [True, False, False, True, True, True, True]
    """
    winning: dict[str, tuple[bool, str]] = {}
    for declaration in _declarations(declarations):
        prop, colon, value = declaration.partition(":")
        if not colon:
            continue
        prop = prop.strip().lower()
        important = bool(_IMPORTANT.search(value))
        value = _IMPORTANT.sub("", value).strip().lower()
        if prop not in _HIDING_VALUES or not _VALID_VALUES[prop](value):
            continue  # a value the browser drops never wins
        if important or not winning.get(prop, (False,))[0]:
            winning[prop] = (important, value)
    return any(
        _HIDING_VALUES[prop].fullmatch(value) for prop, (_, value) in winning.items()
    )


#: elements whose content a browser reads as text (besides script and style, which the parser knows)
_STYLE_INERT_TAGS = frozenset(
    "xmp iframe noembed noframes textarea title plaintext".split()
)
#: the tags that may stand in a ``<head>``: any other one ends it (a browser does the same)
_HEAD_TAGS = frozenset("title meta link style script base noscript template".split())


try:  # the stdlib parser's own start-tag patterns, for the attribute cap's early exit
    from html.parser import attrfind_tolerant as _ATTRFIND
    from html.parser import tagfind_tolerant as _TAGFIND
except (
    ImportError
):  # pragma: no cover  (a Python that renamed them: the cap then counts after parsing)
    _ATTRFIND = _TAGFIND = None


def _visible(text: str) -> str:
    return _INVISIBLE.sub("", text)


def _first_attrs(attrs) -> dict:
    """The attributes of a tag as a browser reads them: of a repeated name, the first."""
    found: dict = {}
    for key, value in attrs:
        found.setdefault(key, value)
    return found


def _is_hidden(attrs, hidden_classes: Collection[str] = ()) -> bool:
    """Whether the attributes say a browser does not show the element.

    ``hidden``, ``aria-hidden``, an inline style, or (``hidden_classes``) a class the caller knows a
    stylesheet hides (:func:`hidden_classes_from_css`).
    """
    found = {k: (v or "") for k, v in _first_attrs(attrs).items()}
    return (
        "hidden" in found
        or found.get("aria-hidden", "").strip().lower() == "true"
        or _hides(found.get("style", ""))
        or (
            bool(hidden_classes)
            and not set(found.get("class", "").split()).isdisjoint(hidden_classes)
        )
    )


#: what must not be read as css syntax: an escape (kept as it is), a string, an unquoted url, a
#: comment, and the ``<!--`` ``-->`` css ignores. A string or comment left open runs to the end of its
#: line / of the sheet, which also keeps the scan linear.
_CSS_INERT = re.compile(
    r"""(?P<escape>\\.)|(?P<string>"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)"""
    r"""|(?P<url>url\(\s*(?!["'\s])[^)]*\)?)|/\*.*?(?:\*/|\Z)|<!--|-->""",
    re.DOTALL | re.IGNORECASE,
)
#: one simple class selector: ``.name`` or ``tag.name`` (no combinator, pseudo-class, attribute or id)
_SIMPLE_CLASS_SELECTOR = re.compile(r"^(?:[a-zA-Z][\w-]*)?\.(-?[_a-zA-Z][\w-]*)$")


def hidden_classes_from_css(css: str) -> frozenset[str]:
    """The class names a stylesheet hides outright, for ``sanitize_html(hidden_classes=...)``.

    A class-based ``display: none`` cannot be seen from the element, only from the page's css, which
    :func:`sanitize_html` drops. This reads that css (a ``<style>`` body the caller extracted, or a
    fetched sheet) and returns the classes of its top-level rules that hide with the same declarations
    an inline style is judged by. Only a selector that is one class (``.promo``, ``div.promo``) counts: a
    descendant, pseudo-class or attribute selector does not hide every element of the class, and rules
    inside a top-level at-rule (``@media print``) are not read. Nested rules count as rules of their own
    (``.w { .promo {...} }``, ``.promo { & {...} }``, ``.promo { @media all {...} }``): a class hidden
    somewhere is treated as hidden, the safe side for text an agent will read. Regex over text, no css parser.

    >>> sorted(hidden_classes_from_css(".sr, div.promo {display:none} .keep {color:red} p .x {display:none}"))
    ['promo', 'sr']
    >>> hidden_classes_from_css("@media print { .only-print { display: none } }")
    frozenset()
    >>> sorted(hidden_classes_from_css(".w { .a { display:none } } .b { &{display:none} } .c { @media all { display:none } }"))
    ['a', 'b', 'c']
    """

    # a "/*" or a brace inside a string is text: strings are emptied before rules are read
    def blank(found):
        if found["escape"]:  # never syntax: a selector or value holding one is not read
            return "\x01"
        if found["string"] is not None:
            return '""'
        return "url()" if found["url"] else " "

    text = _CSS_INERT.sub(blank, css)
    found: set[str] = set()
    # One frame per open block: its prelude, the selector its declarations apply to (None for
    # what says nothing about the screen), and its own declarations. A nested rule (``.a{ .b{} }``,
    # ``&{}``) is a rule of its own; ``@media screen``/``all``, ``@supports`` and ``@layer`` pass the
    # selector around them through when nested in a rule; a top-level at-rule, or any other, is not read.
    frames: list[tuple[str | None, list[str]]] = []
    start, nest = 0, 0

    def applies_to(prelude: str) -> str | None:
        outer = frames[-1][0] if frames else ""
        if frames and outer is None:
            return None
        if prelude.startswith("@"):
            if (
                not frames
            ):  # a top-level at-rule's rules are not read (as before nesting)
                return None
            name, _, query = prelude[1:].partition(" ")
            name = name.lower()
            if name == "media":
                return outer if _for_screen({"media": query}) else None
            return (
                outer if name in ("supports", "layer", "container", "scope") else None
            )
        if "&" in prelude:
            return prelude.replace("&", outer.split(",")[0].strip() if outer else "")
        return prelude

    for i, ch in enumerate(text):
        if ch in "([":  # a brace inside brackets or parentheses is not a block
            nest += 1
        elif ch in ")]" and nest:
            nest -= 1
        elif nest:
            pass
        elif ch == "{":
            frames.append((applies_to(text[start:i].strip()), []))
            start = i + 1
        elif ch == "}" and frames:
            selector, own = frames.pop()
            own.append(text[start:i])
            start = i + 1
            if not selector or not _hides(";".join(own)):
                continue
            for one in selector.split(","):
                if m := _SIMPLE_CLASS_SELECTOR.match(one.strip()):
                    found.add(m.group(1))
        elif ch == ";":
            if frames:  # a declaration ends here
                frames[-1][1].append(text[start:i])
                start = i + 1
            elif text[start:i].lstrip().startswith("@"):
                start = (
                    i + 1
                )  # an at-rule without a block (@import ...) ends here; elsewhere a top-level ; is prelude
    return frozenset(found)


def _refuse_attr_flood(raw: str, i: int, name_at: int, max_attrs: int | None) -> None:
    """Count the attributes of the tag at ``i`` with the stdlib parser's own patterns,
    stopping at the limit, *before* the parser builds them: its memory (and its regex's)
    grows with a tag's attributes, so the limit cannot wait for ``handle_starttag``.
    Called only for real tags (no comment, script or style content), and the patterns end
    where the parser ends the tag."""
    if max_attrs is None or _TAGFIND is None:
        return
    near = raw[i : i + 2 * max_attrs + 2]  # a tag this short cannot have too many
    end = near.find(">")
    if end >= 0 and '"' not in near[:end] and "'" not in near[:end]:
        return
    found = _TAGFIND.match(raw, name_at)
    if not found:
        return
    k, n = found.end(), 0
    while (attr := _ATTRFIND.match(raw, k)) and attr.end() > k:
        n += 1
        if n > max_attrs:
            raise ValueError(
                f"a <{found.group(1).lower()}> tag has more than "
                f"{max_attrs:,} attributes (max_attrs=None lifts it)"
            )
        k = attr.end()


class _CappedParser(HTMLParser):
    """The stdlib parser, refusing a tag with more than ``max_attrs`` attributes."""

    def __init__(self, *, max_attrs: int | None = DFLT_MAX_ATTRS):
        super().__init__(convert_charrefs=True)
        self.max_attrs = max_attrs

    def parse_starttag(self, i):
        _refuse_attr_flood(self.rawdata, i, i + 1, self.max_attrs)
        return super().parse_starttag(i)

    def parse_endtag(self, i):  # the parser tokenizes an end tag's attributes too
        _refuse_attr_flood(self.rawdata, i, i + 2, self.max_attrs)
        return super().parse_endtag(i)


def _refuse_long(text: str, max_chars: int | None) -> None:
    if max_chars is not None and len(text) > max_chars:
        raise ValueError(
            f"the html is {len(text):,} characters, over the limit of {max_chars:,} "
            "(max_chars=None lifts it): untrusted html is not parsed past it"
        )


def _for_screen(attrs: dict) -> bool:
    """Whether a ``<style>`` or ``<link>`` with these attributes applies to the screen as it loads."""
    media = (attrs.get("media") or "").strip().lower()
    kind = (attrs.get("type") or "").strip().lower()
    return kind in ("", "text/css") and (
        not media or any(m.strip() in ("all", "screen") for m in media.split(","))
    )


def hidden_classes_from_html(
    page: str,
    *,
    load_stylesheet: Callable[[str], str | None] = lambda href: None,
    max_stylesheets: int = DFLT_MAX_STYLESHEETS,
    max_chars: int | None = DFLT_MAX_CHARS,
    max_attrs: int | None = DFLT_MAX_ATTRS,
) -> frozenset[str]:
    """The classes a page's own css hides: pass it as ``sanitize_html(hidden_classes=...)``.

    Reads the page's ``<style>`` bodies that apply to the screen (not ``media="print"``, nor
    one inside ``<template>`` or ``<noscript>``) with :func:`hidden_classes_from_css`. Linked
    stylesheets are **not fetched**: ``load_stylesheet(href)`` returns a sheet's text or
    ``None`` (the default), and is the place for your own fetching policy (an untrusted page
    chooses ``href``), asked at most ``max_stylesheets`` times.

    This is best effort, not a browser: the cascade is not modelled, so a class counts as
    hidden when *any* top-level single-class rule hides it, even if another rule shows it
    again. A utility pair such as ``class="hidden md:block"`` is therefore dropped, although
    a wide screen shows it. Rules inside an at-rule are not read, and css can hide text in
    ways that no class list captures (positioning, colour, ids).

    >>> page = "<style>.sr{display:none}</style><p>seen</p><p class='sr'>unseen</p>"
    >>> sorted(hidden_classes_from_html(page))
    ['sr']
    >>> sanitize_html(page, hidden_classes=hidden_classes_from_html)
    '<p>seen</p>'
    """
    _refuse_long(page, max_chars)
    sheets: list[str] = []
    hrefs: list[str] = []

    class StyleCollector(_CappedParser):
        templates = 0  # depth inside <template>
        noscript = False  # a browser with scripts on reads its content as text
        body: list[str] | None = None  # of the <style> being read

        def handle_starttag(self, tag, attrs):
            found = _first_attrs(attrs)
            if self.noscript:
                return
            if (
                tag in _STYLE_INERT_TAGS
            ):  # a browser reads what follows as text, up to the end tag
                self.set_cdata_mode(tag)
            elif tag == "noscript":
                self.noscript = True
            elif tag == "template":
                self.templates += 1
            elif self.templates:
                return
            elif tag == "style" and _for_screen(found):
                self.body = []
            elif tag == "link" and _for_screen(found) and "disabled" not in found:
                rel = (found.get("rel") or "").lower().split()
                href = found.get("href")
                if "stylesheet" in rel and "alternate" not in rel and href:
                    if href not in hrefs and len(hrefs) < max_stylesheets:
                        hrefs.append(href)

        def handle_startendtag(self, tag, attrs):
            self.handle_starttag(tag, attrs)  # a browser ignores the slash of <style/>

        def handle_endtag(self, tag):
            if tag == "noscript":
                self.noscript = False
            elif self.noscript:
                return
            elif tag == "template" and self.templates:
                self.templates -= 1
            elif tag == "style":
                self.flush()

        def handle_data(self, data):
            if self.body is not None:
                self.body.append(data)

        def flush(self):
            if self.body is not None:
                sheets.append("".join(self.body))
                self.body = None

    collector = StyleCollector(max_attrs=max_attrs)
    collector.feed(page)
    collector.close()
    collector.flush()  # a <style> left open runs to the end of the page
    for href, sheet in zip(hrefs, map(load_stylesheet, hrefs)):
        if not sheet:
            continue
        # refused, not cut: a rule past the cut could hide text the reader would then be shown
        if max_chars is not None and len(sheet) > max_chars:
            raise ValueError(
                f"the stylesheet {href!r} is {len(sheet):,} characters, over the limit of "
                f"{max_chars:,} (max_chars=None lifts it): its rules cannot all be read"
            )
        sheets.append(sheet)
    # each sheet on its own: a brace or comment left open in one cannot swallow the next
    return frozenset().union(*map(hidden_classes_from_css, sheets))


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


#: elements whose content the HTML5 serializer escapes but the stdlib parser reads as raw
#: text: their text is spliced into the page as plain text instead
_RAW_TEXT_TAGS = frozenset("xmp plaintext textarea".split())
#: html5lib's cost grows faster than the input on mis-nested markup (about 2 s for 60 KB of
#: hostile input, roughly quadratic), so the normalizer has its own, much lower, size limit
DFLT_NORMALIZE_MAX_CHARS = 100_000


def html5lib_normalize(
    text: str, *, max_chars: int | None = DFLT_NORMALIZE_MAX_CHARS
) -> str:
    """Re-read ``text`` the way a browser does (the HTML5 tokenizer and tree builder of
    ``html5lib``) and write it back as html the stdlib parser reads the same way.

    The stdlib tokenizer behind :func:`sanitize_html` differs from a browser's in raw-text
    elements, double-escaped scripts and ``title``/``textarea`` handling (and between Python
    patch releases). This closes the class: elements :data:`DROPPED_TAGS` names (script,
    style, svg, ...) and comments are removed *from the tree*, and the text of ``xmp``,
    ``plaintext`` and ``textarea`` becomes plain text, so no raw-text element
    reaches the stdlib parser, whose reading of one could differ. ``html5lib`` is optional
    (the ``html5`` extra of this package): without it this raises ``ImportError``. Pass it
    as ``sanitize_html(text, normalize=html5lib_normalize)``.

    The spec's rules apply, so some content a plain pass keeps is gone (a ``frameset``
    page has no body, ``<select>`` keeps only options) and some it dropped stays (an HTML
    element after an ``<svg>`` start tag breaks out of it, as in a browser).

    Limits: html5lib costs far more than the stdlib parser, so a page over ``max_chars``
    (default :data:`DFLT_NORMALIZE_MAX_CHARS`, ``None`` for no limit) raises ``ValueError``,
    as does a page too deeply nested for the parser. The attribute cap (``max_attrs``) of
    ``sanitize_html`` runs on the pass *after* this one, so a tag with a huge attribute
    list is still built by html5lib first (``max_chars`` bounds it).

    >>> html5lib_normalize("<p>a</p><script>x()</script><b>b")  # doctest: +SKIP
    '<html><head></head><body><p>a</p><b>b</b></body></html>'
    """
    try:
        import html5lib
    except ImportError as error:
        raise ImportError(
            "html5lib_normalize needs html5lib (the html5 extra of contaix)"
        ) from error
    if max_chars is not None and len(text) > max_chars:
        raise ValueError(
            f"the html is {len(text):,} characters, over html5lib_normalize's limit of "
            f"{max_chars:,} (max_chars=None lifts it)"
        )
    try:
        root = html5lib.parse(
            text, treebuilder="etree", namespaceHTMLElements=False, scripting=True
        )  # scripting on: <noscript> is raw text, as in the browser that runs scripts
        _drop_in_tree(root)
        return html5lib.serialize(
            root,
            tree="etree",
            omit_optional_tags=False,
            quote_attr_values="always",
            minimize_boolean_attributes=False,
        )
    except RecursionError as error:
        raise ValueError(
            "the html is nested too deeply for html5lib_normalize"
        ) from error


def _drop_in_tree(root) -> None:
    """Remove comments and :data:`DROPPED_TAGS` elements below ``root`` (keeping the text
    after each), and turn raw-text elements into text. Iterative: depth is not a limit."""
    stack = [root]
    while stack:
        parent = stack.pop()
        kept: list = []
        text = parent.text or ""
        for child in list(parent):
            name = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else None
            if name is None or name in DROPPED_TAGS or name in _RAW_TEXT_TAGS:
                inner = "".join(child.itertext()) if name in _RAW_TEXT_TAGS else ""
                tail = inner + (child.tail or "")
                if kept:
                    kept[-1].tail = (kept[-1].tail or "") + tail
                else:
                    text += tail
                parent.remove(child)
            else:
                kept.append(child)
        parent.text = text or None
        stack.extend(kept)


def sanitize_html(
    text: str,
    *,
    rewrite_src: Callable[[str], str | None] = lambda src: None,
    rewrite_href: Callable[[str], str | None] | None = None,
    max_depth: int = DFLT_MAX_DEPTH,
    max_span: int = DFLT_MAX_SPAN,
    max_chars: int | None = DFLT_MAX_CHARS,
    max_attrs: int | None = DFLT_MAX_ATTRS,
    normalize: Callable[[str], str] | None = None,
    hidden_classes: Collection[str] | Callable[[str], Collection[str]] = (),
) -> str:
    """The content of an html page as a safe fragment: structure and words, nothing live.

    A page longer than ``max_chars`` (default :data:`DFLT_MAX_CHARS`; ``None`` for no limit)
    raises ``ValueError`` before anything is parsed: the cost of parsing untrusted html grows
    with its size (a tag with a million attributes cost 800 MB), so the limit is the caller's
    to set, not a silent truncation. For the same reason a tag with more than ``max_attrs``
    attributes (default :data:`DFLT_MAX_ATTRS`; ``None`` for no limit) raises ``ValueError``,
    before the page is parsed: the memory the parser spends on one tag grows with its
    attribute list (a million attributes cost about half a gigabyte), whatever the size
    of the page.

    ``normalize`` (``html -> html``, default none) runs first, after the size limit: pass
    :func:`html5lib_normalize` to have a browser-grade tokenizer read the page before the
    allow-list does, which closes the differences between the stdlib tokenizer and a
    browser's (needs the optional ``html5lib``).

    ``hidden_classes`` (default none) names classes a stylesheet hides: an element carrying one is
    dropped with its content, as one with an inline ``display:none`` is. The html alone cannot say,
    so the caller supplies them: a collection (e.g. ``hidden_classes_from_css(css)``), or a function
    of the page that returns one, such as :func:`hidden_classes_from_html` (the page's own style).
    The function is called with the page only: it keeps its own limits, so to lift ``max_chars`` or
    ``max_attrs`` for both, pass ``functools.partial(hidden_classes_from_html, max_chars=None)``.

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
    _refuse_long(text, max_chars)
    if callable(hidden_classes):  # before ``normalize``: it reads the page as given
        hidden_classes = hidden_classes(text)
    if normalize is not None:
        text = normalize(text)
    out: list[str] = []
    open_tags: list[str] = []
    skip: list[str] = []  # the dropped elements we are inside
    double_escaped: list[
        int
    ] = []  # `<!--<script>` seen inside a dropped script: one end tag to ignore

    class Cleaner(_CappedParser):
        def handle_starttag(self, tag, attrs):
            if max_attrs is not None and len(attrs) > max_attrs:  # the backstop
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
            if tag in DROPPED_TAGS or _is_hidden(attrs, hidden_classes):
                if tag not in VOID_TAGS:
                    skip.append(tag)
                return
            if tag not in ALLOWED_TAGS or len(open_tags) >= max_depth:
                return  # unwrapped: its content stays
            if (tag in ("td", "th") and "tr" not in open_tags) or (
                tag in ("tr", "thead", "tbody", "tfoot") and "table" not in open_tags
            ):
                return  # a stray cell or row: the parser would not build the table around it
            kept = _first_attrs(attrs)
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

    cleaner = Cleaner(max_attrs=max_attrs)
    cleaner.feed(text)
    cleaner.close()
    while open_tags:
        out.append(f"</{open_tags.pop()}>")
    return "".join(out).strip()


def _stash_list_code(html: str) -> tuple[str, dict[str, str]]:
    """Replace each ``<pre>`` inside a list item with a paragraph holding a random token.

    Returns the html and ``{token: code text}``. The token is unguessable (so page text
    cannot forge one) and plain letters and digits (so no escaping touches it);
    :func:`_restore_list_code` puts the code back as an indented block. Html without a
    ``<pre>`` in a list is returned as it came.
    """
    if not re.search(r"<pre\b", html, re.I) or not re.search(r"<li\b", html, re.I):
        return html, {}
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    stash: dict[str, str] = {}
    for pre in soup.find_all("pre"):
        if pre.find_parent("li") is None:
            continue
        token = "codeblock" + secrets.token_hex(12)
        stash[token] = pre.get_text()
        holder = soup.new_tag("p")
        holder.string = token
        pre.replace_with(holder)
    return (str(soup), stash) if stash else (html, {})


def _restore_list_code(markdown: str, stash: dict[str, str]) -> str:
    """Write each stashed code text where its token stands, as an indented code block.

    python-markdown's ``fenced_code`` does not nest in lists (markdown-it and pandoc do),
    so a fence there shows as text; an indented block reads as code everywhere.
    python-markdown reads a list item's content only when it is indented by a multiple
    of four, so the code is indented to the next multiple of four at or past four beyond
    its item's content (eight for a top-level item): a CommonMark parser then keeps one
    or two leading spaces in the code, which are harmless. Only the lines holding a
    token are touched, so nothing the page wrote can open or close a block. A token in
    a quote or on a list marker's own line keeps a fenced block there.

    >>> t = "codeblock" + "0" * 24
    >>> print(_restore_list_code(f"* a\\n\\n  {t}\\n* b", {t: "x = 1\\n\\ny"}))
    * a
    <BLANKLINE>
            x = 1
    <BLANKLINE>
            y
    <BLANKLINE>
    * b
    """
    if not stash:
        return markdown
    token = re.compile(
        r"^(?P<prefix>[ >]*)(?P<marker>(?:[*+-]|\d+[.)]) +)?(?P<t>codeblock[0-9a-f]{24}) *$"
    )
    lines = markdown.split("\n")
    out: list[str] = []
    for n, line in enumerate(lines):
        m = token.match(line)
        code = stash.get(m["t"]) if m else None
        if code is None:
            out.append(line)
            continue
        code_lines = code.replace("\r\n", "\n").strip("\n").split("\n")
        prefix = m["prefix"]
        if m["marker"] or ">" in prefix:  # keep a fence where an indent cannot say it
            width = len(prefix) + len(m["marker"] or "")
            pad = (
                prefix + " " * len(m["marker"] or "") if ">" in prefix else " " * width
            )
            fence = "`" * max(
                3,
                1
                + max(
                    (len(r) for c in code_lines for r in re.findall("`+", c)), default=0
                ),
            )
            first = prefix + m["marker"] if m["marker"] else pad
            out += [
                f"{first}{fence}",
                *[f"{pad}{c}" for c in code_lines],
                f"{pad}{fence}",
            ]
        else:
            pad = " " * (4 * -(-(len(prefix) + 4) // 4))
            out += [f"{pad}{c}" if c.strip() else "" for c in code_lines]
        if n + 1 < len(lines) and lines[n + 1].strip():
            out.append("")  # python-markdown ends the block only at a blank line
    restored = "\n".join(out)
    for (
        token_,
        code,
    ) in stash.items():  # a token no line held (a table cell, a link): as text
        if token_ in restored:
            restored = restored.replace(
                token_, narrow_text_escape(" ".join(code.split()))
            )
    return restored


#: text made only of ``*``, ``_`` and spaces: next to the converter's own markers it would fuse
#: into a rule or into emphasis (``<b>*</b>`` is ``*****``)
_EMPHASIS_ONLY = re.compile(r"[\s*_]*[*_][\s*_]*")


def _text_escape(text: str) -> str:
    # TODO: drop this wrapper when scraped fixes the double escape (thorwhalen/scraped#49)
    """:func:`scraped.html_markdown.narrow_text_escape`, with a lone ``*`` or ``_`` escaped once.

    ``narrow_text_escape`` escapes such text and then escapes the backslash it just wrote,
    which leaves a visible backslash and a live ``*``. Everything else is its own work.

    >>> _text_escape("*"), _text_escape(" _ * "), _text_escape("a * b")
    ('\\\\*', ' \\\\_ \\\\* ', 'a * b')
    >>> _text_escape("[x]")
    '\\\\[x\\\\]'
    """
    if _EMPHASIS_ONLY.fullmatch(text):
        return re.sub(r"[*_]", r"\\\g<0>", text)
    return narrow_text_escape(text)


_FENCE = re.compile(r"(?P<mark>`{3,}|~{3,})(?P<info>.*)")
_LIST_MARKER = re.compile(r"(?:[-*+]|\d{1,9}[.)])[ \t]")


def _split_prefix(line: str) -> tuple[str, str]:
    """``(prefix, rest)``: the quote and list markers a line opens with, then the rest.

    Scanned by hand, one pass, so no input can make it backtrack (a regex over the same
    shape is exponential on nested quotes).
    """
    i, n = 0, len(line)
    while i < n:
        j = i
        while j < n and line[j] in " \t":
            j += 1
        if line.startswith(">", j):
            i = j + 1
            if i < n and line[i] in " \t":
                i += 1
        elif (m := _LIST_MARKER.match(line, j)) is not None:
            i = m.end()
            while i < n and line[i] in " \t":
                i += 1
        else:
            i = j
            break
    return line[:i], line[i:]


def _escape_hash_starts(markdown: str) -> str:
    """Escape a ``#`` that starts a line and is glued to its word (``#hashtag``), outside fences.

    python-markdown reads ``#hashtag`` as a heading, CommonMark does not. A heading the
    converter writes is ``# Title`` with a space, so only text is touched. Fences are
    tracked on what follows the quote and list markers, and a backtick fence's info
    string holds no backtick (so inline code that starts a line is not a fence).

    >>> print(_escape_hash_starts("#tag one\\n\\n# Title\\n\\n- ##two"))
    \\#tag one
    <BLANKLINE>
    # Title
    <BLANKLINE>
    - \\##two
    >>> print(_escape_hash_starts("```\\n#!/bin/sh\\n```"))
    ```
    #!/bin/sh
    ```
    >>> print(_escape_hash_starts("```x``` y\\n#tag"))
    ```x``` y
    \\#tag
    """
    out, fence = [], ""
    for line in markdown.split("\n"):
        prefix, rest = _split_prefix(line)
        opening = _FENCE.fullmatch(rest.rstrip("\r"))
        if fence:
            if (
                opening
                and opening["mark"][0] == fence[0]
                and len(opening["mark"]) >= len(fence)
                and not opening["info"].strip()
            ):
                fence = ""
        elif opening and not (opening["mark"][0] == "`" and "`" in opening["info"]):
            fence = opening["mark"]
        elif rest.startswith("#"):
            hashes = len(rest) - len(rest.lstrip("#"))
            if hashes <= 6 and len(rest) > hashes and not rest[hashes].isspace():
                line = f"{prefix}\\{rest}"
        out.append(line)
    return "\n".join(out)


def html_to_clean_markdown(
    html: str,
    *,
    body_width: int = 0,
    ignore_images: bool = True,
    include_links: bool = True,
    sanitize: bool = False,
    normalize: Callable[[str], str] | None = None,
    hidden_classes: Collection[str] | Callable[[str], Collection[str]] = (),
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
    normalize : callable, optional
        With ``sanitize=True``: ``html -> html`` run before the allow-list, e.g.
        :func:`html5lib_normalize` (a browser-grade tokenizer; needs ``html5lib``).
    hidden_classes : collection of str or callable, optional
        With ``sanitize=True``: classes a stylesheet hides, dropped like an inline
        ``display:none``; or ``page -> classes``, e.g. :func:`hidden_classes_from_html`.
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
        html = sanitize_html(html, normalize=normalize, hidden_classes=hidden_classes)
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
            markdownify_options["text_escape"] = _text_escape
    html, list_code = _stash_list_code(html)
    markdown = html_to_markdown_str(
        html,
        ignore_images=ignore_images,
        include_links=include_links,
        parser="lxml",
        **markdownify_options,
    )
    if (
        sanitize
    ):  # page text must not become a heading in a renderer that allows ``#tag``
        markdown = _escape_hash_starts(markdown)
    return _restore_list_code(markdown, list_code).strip()
