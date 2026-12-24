# About this build

This documentation was built on **2026-12-24 17:17 UTC** from commit f94637e on branch main, for **contaix 0.0.53** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.53) is behind the latest release on PyPI (0.0.54): `pip install contaix` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | f94637e8960f607227b3c68c4f59321bdd83dce4 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/contaix        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/contaix                                                                |
| Run          | 51632306708                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | f94637e8960f607227b3c68c4f59321bdd83dce4 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #8c325d                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.0.54, newer than the documented version (0.0.53).

## Reproduce

```bash
git clone https://github.com/addaix/contaix && cd contaix
git checkout f94637e8960f607227b3c68c4f59321bdd83dce4
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
