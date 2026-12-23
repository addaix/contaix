# contaix.htmlmd

Light html -> markdown: no web-scraping stack, optional sanitising for untrusted html.

`import contaix.htmlmd` costs only `scraped.html_markdown` (`markdownify` and
`bs4`): no pandas, numpy, requests or notebook tooling. [`contaix.web`](contaix.web.html.md#module-contaix.web) re-exports
[`html_to_clean_markdown()`](#contaix.htmlmd.html_to_clean_markdown), so existing imports keep working.

```pycon
>>> html_to_clean_markdown("<h1>Hi</h1><p>a <b>b</b></p>")
'# Hi\n\na **b**'
```

For html you do not trust, `sanitize=True` keeps only structure and words:

```pycon
>>> html_to_clean_markdown('<p onclick="x()">a</p><script>x()</script>', sanitize=True)
'a'
```

### Functions

| [`html_to_clean_markdown`](#contaix.htmlmd.html_to_clean_markdown)(html, \*[, ...])     | Convert HTML to clean markdown (via `markdownify`, MIT-licensed).                                                                                          |
|----------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`sanitize_html`](#contaix.htmlmd.sanitize_html)(text, \*[, rewrite_src, ...]) | The content of an html page as a safe fragment: structure and words, nothing live.                                                                         |
| [`html5lib_normalize`](#contaix.htmlmd.html5lib_normalize)(text, \*[, max_chars])   | Re-read `text` the way a browser does (the HTML5 tokenizer and tree builder of `html5lib`) and write it back as html the stdlib parser reads the same way. |
| [`hidden_classes_from_css`](#contaix.htmlmd.hidden_classes_from_css)(css)                | The class names a stylesheet hides outright, for `sanitize_html(hidden_classes=...)`.                                                                      |
| [`hidden_classes_from_html`](#contaix.htmlmd.hidden_classes_from_html)(page, \*[, ...])   | The classes a page's own css hides: pass it as `sanitize_html(hidden_classes=...)`.                                                                        |

### contaix.htmlmd.hidden_classes_from_css(css)

The class names a stylesheet hides outright, for `sanitize_html(hidden_classes=...)`.

A class-based `display: none` cannot be seen from the element, only from the page’s css, which
[`sanitize_html()`](#contaix.htmlmd.sanitize_html) drops. This reads that css (a `<style>` body the caller extracted, or a
fetched sheet) and returns the classes of its top-level rules that hide with the same declarations
an inline style is judged by. Only a selector that is one class (`.promo`, `div.promo`) counts: a
descendant, pseudo-class or attribute selector does not hide every element of the class, and rules
inside a top-level at-rule (`@media print`) are not read. Nested rules count as rules of their own
(`.w { .promo {...} }`, `.promo { & {...} }`, `.promo { @media all {...} }`): a class hidden
somewhere is treated as hidden, the safe side for text an agent will read. Regex over text, no css parser.

```pycon
>>> sorted(hidden_classes_from_css(".sr, div.promo {display:none} .keep {color:red} p .x {display:none}"))
['promo', 'sr']
>>> hidden_classes_from_css("@media print { .only-print { display: none } }")
frozenset()
>>> sorted(hidden_classes_from_css(".w { .a { display:none } } .b { &{display:none} } .c { @media all { display:none } }"))
['a', 'b', 'c']
```

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.htmlmd.hidden_classes_from_html(page, \*, load_stylesheet=<function <lambda>>, max_stylesheets=32, max_chars=20000000, max_attrs=1000)

The classes a page’s own css hides: pass it as `sanitize_html(hidden_classes=...)`.

Reads the page’s `<style>` bodies that apply to the screen (not `media="print"`, nor
one inside `<template>` or `<noscript>`) with [`hidden_classes_from_css()`](#contaix.htmlmd.hidden_classes_from_css). Linked
stylesheets are **not fetched**: `load_stylesheet(href)` returns a sheet’s text or
`None` (the default), and is the place for your own fetching policy (an untrusted page
chooses `href`), asked at most `max_stylesheets` times.

This is best effort, not a browser: the cascade is not modelled, so a class counts as
hidden when *any* top-level single-class rule hides it, even if another rule shows it
again. A utility pair such as `class="hidden md:block"` is therefore dropped, although
a wide screen shows it. Rules inside an at-rule are not read, and css can hide text in
ways that no class list captures (positioning, colour, ids).

```pycon
>>> page = "<style>.sr{display:none}</style><p>seen</p><p class='sr'>unseen</p>"
>>> sorted(hidden_classes_from_html(page))
['sr']
>>> sanitize_html(page, hidden_classes=hidden_classes_from_html)
'<p>seen</p>'
```

* **Return type:**
  [`frozenset`](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### contaix.htmlmd.html5lib_normalize(text, `*`, max_chars=100000)

Re-read `text` the way a browser does (the HTML5 tokenizer and tree builder of
`html5lib`) and write it back as html the stdlib parser reads the same way.

The stdlib tokenizer behind [`sanitize_html()`](#contaix.htmlmd.sanitize_html) differs from a browser’s in raw-text
elements, double-escaped scripts and `title`/`textarea` handling (and between Python
patch releases). This closes the class: elements `DROPPED_TAGS` names (script,
style, svg, …) and comments are removed *from the tree*, and the text of `xmp`,
`plaintext` and `textarea` becomes plain text, so no raw-text element
reaches the stdlib parser, whose reading of one could differ. `html5lib` is optional
(the `html5` extra of this package): without it this raises `ImportError`. Pass it
as `sanitize_html(text, normalize=html5lib_normalize)`.

The spec’s rules apply, so some content a plain pass keeps is gone (a `frameset`
page has no body, `<select>` keeps only options) and some it dropped stays (an HTML
element after an `<svg>` start tag breaks out of it, as in a browser).

Limits: html5lib costs far more than the stdlib parser, so a page over `max_chars`
(default `DFLT_NORMALIZE_MAX_CHARS`, `None` for no limit) raises `ValueError`,
as does a page too deeply nested for the parser. The attribute cap (`max_attrs`) of
`sanitize_html` runs on the pass *after* this one, so a tag with a huge attribute
list is still built by html5lib first (`max_chars` bounds it).

```pycon
>>> html5lib_normalize("<p>a</p><script>x()</script><b>b")
'<html><head></head><body><p>a</p><b>b</b></body></html>'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.htmlmd.html_to_clean_markdown(html, `*`, body_width=0, ignore_images=True, include_links=True, sanitize=False, normalize=None, hidden_classes=(), \*\*markdownify_options)

Convert HTML to clean markdown (via `markdownify`, MIT-licensed).

A thin wrapper over `scraped.html_markdown.html_to_markdown_str()` (with the
`lxml` parser and no trailing newline), which owns the cleaning passes.

* **Parameters:**
  * **html** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Raw HTML content.
  * **body_width** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Kept for backward compatibility. Only `0` (no wrapping, the default)
    is supported; any other value raises `ValueError`.
  * **ignore_images** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to skip image tags.
  * **include_links** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to include hyperlinks in output (`False` keeps the link text only).
  * **sanitize** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pass the html through [`sanitize_html()`](#contaix.htmlmd.sanitize_html) first: use it for untrusted html.
    Remote images become their alt text, and only `http(s)`/`mailto` links stay.
    Text is also escaped, so text that merely *displays* `<script>` or
    `[x](javascript:..)` stays literal text in the markdown: by `scraped`’s
    `narrow_text_escape()` (only `\ < > [ ] & ~` and the
    backtick, so prose keeps its `= + | -`), unless you pass `text_escape` (your
    own function) or `escape_misc` (markdownify’s wider escaping). The escape runs on
    the tree that is converted, outside code, and the line starts that no text escape
    can cover (lists, headings, fences, tables) are escaped by `scraped` as well.
  * **normalize** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – With `sanitize=True`: `html -> html` run before the allow-list, e.g.
    [`html5lib_normalize()`](#contaix.htmlmd.html5lib_normalize) (a browser-grade tokenizer; needs `html5lib`).
  * **hidden_classes** ([`Collection`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Collection)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Collection`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Collection)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – With `sanitize=True`: classes a stylesheet hides, dropped like an inline
    `display:none`; or `page -> classes`, e.g. [`hidden_classes_from_html()`](#contaix.htmlmd.hidden_classes_from_html).
  * **\*\*markdownify_options** – Options for `markdownify.MarkdownConverter`, overriding
    `HTML_TO_MARKDOWN_DEFAULTS`. Unknown names raise `TypeError`
    (`MarkdownConverter` would silently ignore them), in particular the
    `html2text` options this function accepted before (`ignore_links`,
    `unicode_snob`, …).
  * **href='u'>c</a></p>"****)** ( *>>> html_to_clean_markdown* *(* *"<h1>Hi</h1><p>a <b>b</b> <a*)
  * **[****c****]****(****u****)****'** ( *'# Hinna b*)
  * **href='u'>c</a></p>"** ( *>>> html_to_clean_markdown* *(* *"<p>a <a*)
  * **include_links=False****)**
  * **c'** ( *'a*)
  * **href='javascript** ( *>>> html_to_clean_markdown* *(* *"<p>a <a*)
  * **c'**
  * **html_to_clean_markdown****(****'<p>&lt;script&gt;x****(****)****&lt;/script&gt;</p>'** ( *>>>*)
  * **sanitize=True****)**
  * **'\\<script\\>x****(****)****\\</script\\>'**
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### contaix.htmlmd.sanitize_html(text, \*, rewrite_src=<function <lambda>>, rewrite_href=None, max_depth=100, max_span=100, max_chars=20000000, max_attrs=1000, normalize=None, hidden_classes=())

The content of an html page as a safe fragment: structure and words, nothing live.

A page longer than `max_chars` (default `DFLT_MAX_CHARS`; `None` for no limit)
raises `ValueError` before anything is parsed: the cost of parsing untrusted html grows
with its size (a tag with a million attributes cost 800 MB), so the limit is the caller’s
to set, not a silent truncation. For the same reason a tag with more than `max_attrs`
attributes (default `DFLT_MAX_ATTRS`; `None` for no limit) raises `ValueError`,
before the page is parsed: the memory the parser spends on one tag grows with its
attribute list (a million attributes cost about half a gigabyte), whatever the size
of the page.

`normalize` (`html -> html`, default none) runs first, after the size limit: pass
[`html5lib_normalize()`](#contaix.htmlmd.html5lib_normalize) to have a browser-grade tokenizer read the page before the
allow-list does, which closes the differences between the stdlib tokenizer and a
browser’s (needs the optional `html5lib`).

`hidden_classes` (default none) names classes a stylesheet hides: an element carrying one is
dropped with its content, as one with an inline `display:none` is. The html alone cannot say,
so the caller supplies them: a collection (e.g. `hidden_classes_from_css(css)`), or a function
of the page that returns one, such as [`hidden_classes_from_html()`](#contaix.htmlmd.hidden_classes_from_html) (the page’s own style).
The function is called with the page only: it keeps its own limits, so to lift `max_chars` or
`max_attrs` for both, pass `functools.partial(hidden_classes_from_html, max_chars=None)`.

Only `ALLOWED_TAGS` survive, with a few plain attributes (`KEEP_ATTRS`):
no script, style, frame, form, event handler, `class` or `id`. A link keeps only an
`http(s)` or `mailto` address, which `rewrite_href(href)`, when given, may change
or refuse (`None`: the link keeps its words and loses its address).
`rewrite_src(src)` decides each image: the url to show it from, or `None` for its alt
text instead (by default every remote image becomes its alt text). Nesting deeper than
`max_depth` is unwrapped, spans are capped at `max_span`, and unbalanced tags are
closed so the fragment can never swallow what is joined after it.

```pycon
>>> sanitize_html('<body><script>x()</script><h1 onclick="x()">Hi</h1><a href="javascript:x()">y</a></body>')
'<h1>Hi</h1><a>y</a>'
>>> sanitize_html("<div><p>unclosed")
'<div><p>unclosed</p></div>'
>>> sanitize_html('<img src="http://e/x.png" alt="a cat">')
'a cat'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
