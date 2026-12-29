<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/wordmark-dark.svg">
    <img alt="o-negative" src="docs/assets/wordmark-light.svg" width="420">
  </picture>
</p>

# o-negative

[![License: MIT](https://img.shields.io/badge/license-MIT-a61c28?style=flat-square)](LICENSE)
[![Blood 0.0.25+](https://img.shields.io/badge/blood-0.0.25%2B-a61c28?style=flat-square)](package.blood)

o-negative (`oneg`) is a companion linter for `blood lint`, written in Blood. It checks Blood codebases for patterns
that `blood lint` leaves out, such as [overly complex functions](docs/rules/ON101.md),
[hardcoded `/tmp` paths in host-FS tests](docs/rules/ON204.md),
[unannotated `str` slices that silently allocate](docs/rules/ON301.md), and
[violations of architectural `[[boundaries]]`](docs/rules/ON501.md).

Configure thresholds, rule selectors, per-file ignores, and module boundaries in `oneg.toml`. Run `oneg` over the whole
repository, including tests, so cross-file duplicate detection ([`ON103`](docs/rules/ON103.md)) sees every function even
when `--diff` filters reported findings to changed files.

## Install

Requires Blood `0.0.25` or later. Build and install the standalone binary from this repository:

```bash
blood build --release -o ~/.local/bin/oneg
```

## Quick start

Run it from the repository root:

```bash
oneg check .
```

## Links

- [Getting started](docs/tutorial/getting-started.md)
- [How-to guides](docs/how-to/index.md)
- [Rule reference](docs/rules.md)
- [Configuration](docs/configuration.md)
- [CLI reference](docs/cli.md)
- [Changelog](CHANGELOG.md)
- [CONTRIBUTING.md](CONTRIBUTING.md): repository layout and development commands
