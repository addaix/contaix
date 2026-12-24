# About this build

This documentation was built on **2026-12-24 17:03 UTC** from commit 3393b75 on branch main, for **contaix 0.0.52** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.52) is behind the latest release on PyPI (0.0.53): `pip install contaix` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3393b75dee986bd2c83b77f4a97fc389843927ab |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/contaix        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/contaix                                                                |
| Run          | 51629865689                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 3393b75dee986bd2c83b77f4a97fc389843927ab (in the history of the built commit) |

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

Latest release: 0.0.53, newer than the documented version (0.0.52).

## Reproduce

```bash
git clone https://github.com/addaix/contaix && cd contaix
git checkout 3393b75dee986bd2c83b77f4a97fc389843927ab
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
