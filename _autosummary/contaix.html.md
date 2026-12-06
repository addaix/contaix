# contaix

Tools to make contexts (knowledge bases for AI agents)

### Examples

Download all articles from a markdown string and save them as PDF files:

```pycon
>>> download_articles(md_string)
```

Verify URLs in a markdown string by checking their status codes
(useful when trying to verify if AI hallucinated the urls)

```pycon
>>> verify_urls(md_string)
```

Make an md file with all the code in a directory:

```pycon
>>> md_string = code_aggregate(package_or_folder_or_github_url)
```

### Modules

| [`aggregation`](contaix.aggregation.html.md#module-contaix.aggregation)   | Tools for aggregating contexts                                                         |
|-------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`cloudstubs`](contaix.cloudstubs.html.md#module-contaix.cloudstubs)     | Cloud stubs: files that point at a document without holding it.                        |
| [`code`](contaix.code.html.md#module-contaix.code)                 | Tools to make AI contexts from code bases                                              |
| [`finding`](contaix.finding.html.md#module-contaix.finding)           | Find the local documents about a topic, and leave a catalogue a later step can read.   |
| [`htmlmd`](contaix.htmlmd.html.md#module-contaix.htmlmd)             | Light html -> markdown: no web-scraping stack, optional sanitising for untrusted html. |
| [`markdown`](contaix.markdown.html.md#module-contaix.markdown)         | Converting things to markdown                                                          |
| [`secondring`](contaix.secondring.html.md#module-contaix.secondring)     | The second ring: files that never contain the topic but share its vocabulary.          |
| [`skills`](contaix.skills.html.md#module-contaix.skills)             | Skill discovery and installation for the contaix ecosystem.                            |
| [`urls`](contaix.urls.html.md#module-contaix.urls)                 | Work with urls                                                                         |
| [`util`](contaix.util.html.md#module-contaix.util)                 | General utilities for contaix                                                          |
| [`web`](contaix.web.html.md#module-contaix.web)                   | Web content extraction and aggregation tools.                                          |
