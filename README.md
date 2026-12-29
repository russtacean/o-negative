<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/wordmark-dark.svg">
    <img alt="o-negative" src="docs/assets/wordmark-light.svg" width="420">
  </picture>
</p>

# o-negative

[![CI](https://github.com/russtacean/o-negative/actions/workflows/ci.yml/badge.svg)](https://github.com/russtacean/o-negative/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-o--negative-a61c28?style=flat-square)](https://o-negative.rgunther30.workers.dev/)
[![License: MIT](https://img.shields.io/badge/license-MIT-a61c28?style=flat-square)](LICENSE)
[![Blood 0.0.26+](https://img.shields.io/badge/blood-0.0.26%2B-a61c28?style=flat-square)](package.blood)

o-negative (`oneg`) is a companion linter for `blood lint`, written in Blood. It checks Blood codebases for patterns
that the compiler's own linter leaves out — including [complex functions](docs/rules/ON101.md),
[unannotated `str` slices](docs/rules/ON301.md), [overly broad capabilities](docs/rules/ON401.md),
[module boundary violations](docs/rules/ON501.md), and [blocking calls inside a lock](docs/rules/ON601.md).

`oneg` prints diagnostics with actionable hints and never modifies source files. It analyzes `.blood` files in
parallel (~0.64s across Blood's own 4.7M-line, 6,661-file repository on a 10-core Apple M1 Pro) — run it over the
whole repository, including tests, so cross-file duplicate detection ([`ON103`](docs/rules/ON103.md)) sees every
function even when `--diff` limits output to changed files. Choose rules, thresholds, per-file ignores, and module
boundaries in `oneg.toml`.

## Install

Requires Blood `0.0.26` or later. Build and install the standalone binary from this repository:

```bash
blood build --release -o ~/.local/bin/oneg
```

## Quick start

Run it from the repository root:

```bash
oneg check .
```

## Links

- [Documentation site](https://o-negative.rgunther30.workers.dev/)
- [Getting started](docs/tutorial/getting-started.md)
- [How-to guides](docs/how-to/index.md)
- [Rule reference](docs/rules/index.md)
- [Configuration](docs/configuration.md)
- [CLI reference](docs/cli.md)
- [Changelog](CHANGELOG.md)
- [CONTRIBUTING.md](CONTRIBUTING.md): repository layout and development commands
