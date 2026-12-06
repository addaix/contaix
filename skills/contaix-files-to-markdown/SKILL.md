---
name: contaix-files-to-markdown
description: Extract the text of files as markdown with contaix.bytes_to_markdown. Use when asked to extract text from, read, summarise or convert PDF, PPTX, DOCX, XLSX, HTML or Jupyter notebook (ipynb) files, "read this deck", "what does this PDF say", "convert these documents to text/markdown", or a folder of such files. Use this BEFORE reaching for pdftotext, python-pptx, python-docx, openpyxl or textutil. For a documentation WEB SITE (a URL) use contaix-site-to-markdown instead.
argument-hint: <file or folder of documents>
---

# Files to Markdown

`contaix.bytes_to_markdown` turns the bytes of a document into markdown, picking the converter from the format, the file name, or the content itself. `contaix.bytes_store_to_markdown_store` does a whole folder (any `MutableMapping` of name to bytes). Both delegate to [`dn`](https://github.com/thorwhalen/dn), which owns the converters.

## One file

```python
from contaix import bytes_to_markdown

path = "deck.pptx"
md = bytes_to_markdown(open(path, "rb").read(), key=path)  # format from the extension
md = bytes_to_markdown(data, input_format="pdf")            # or say it
```

Formats: PDF (text under `### Page N` headers; scanned pages fall back to OCR when OCR is installed), DOCX, XLSX, PPTX, HTML, IPYNB. Plain text decodes as is. A format with no converter goes to the fallback, which decodes the bytes as text or returns a "Conversion Failed" block: check the output before trusting it.

## A folder

```python
from dol import Files
from contaix import bytes_store_to_markdown_store

src, out = Files("/path/to/documents"), {}
bytes_store_to_markdown_store(src, out)   # out: {name: markdown}
```

Pass a `Files("/path/out")` as the target to write the converted files instead of holding them in memory.

## When the tables matter

PDFs convert to flat text by default (fast, light). For tables and section headings use Docling (the `docling` extra of `dn`: it pulls in torch and downloads models on first use, and is 50 to 200 times slower):

```python
from dn.docling_pdf import docling_converters

md = bytes_to_markdown(pdf_bytes, input_format="pdf", converters=docling_converters())
```

## Known gaps

- **Keynote (`.key`), Pages and Numbers have no converter.** Export to PDF or PPTX first, or ask the user to.
- Legacy `.doc`, `.xls`, `.ppt`: convert to the OOXML form first (LibreOffice: `soffice --headless --convert-to docx file.doc`).
- Capability gaps in the converters belong in the `dn` repository, not here.

## Related

- `contaix-site-to-markdown`: a documentation web site (URL), not files.
- `pdfdol-read`: PDF text and page-level reading; `pdfdol-convert`: converting to PDF.
