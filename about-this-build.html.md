# About this build

This documentation was built on **2026-12-23 06:30 UTC** from commit 3855dd2 on branch main, for **contaix 0.0.51** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.51) is behind the latest release on PyPI (0.0.52): `pip install contaix` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3855dd2b65ccf9f47956cb4b6775bc294e43782f |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/contaix        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/contaix                                                                |
| Run          | 51265954355                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 3855dd2b65ccf9f47956cb4b6775bc294e43782f (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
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

Latest release: 0.0.52, newer than the documented version (0.0.51).

## Reproduce

```bash
git clone https://github.com/addaix/contaix && cd contaix
git checkout 3855dd2b65ccf9f47956cb4b6775bc294e43782f
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
