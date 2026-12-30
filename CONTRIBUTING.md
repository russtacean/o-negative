# Contributing to o-negative

o-negative (`oneg`) is a standalone Blood binary declared in [package.blood](package.blood) targeting toolchain
`0.0.28`, with Blood dependencies `toml` and `walk` and test dependency `verify`.

## Repository layout

- `src/` holds the linter, split into four layers with sibling `*_tests.blood` test files next to each module:
  - `src/syntax/` — Blood lexer, lightweight parser, token scanning helpers, and fail-closed local type tracking (`local_types.blood`).
  - `src/config/` — `oneg.toml` discovery, `extend` inheritance, strict validation, and glob matching.
  - `src/engine/` — directory discovery (`walk.blood`), parallel pipeline (`pipeline.blood`), inline suppressions (`suppress.blood`), and text/JSON reporting (`report.blood`).
  - `src/rules/` — rule implementations grouped by concern (`complexity`, `duplicates`, `matchable_if`, `matchable_or`, `tmp_paths`, `verify_calls`, `ownership`, `effects`, `provide_hygiene`, `boundaries`, `concurrency`).
  - `src/diagnostic.blood` — canonical rule registry (`RuleId` `ON101`–`ON605`, `RuleGroup` `ON1xx`–`ON6xx`, `RuleMeta`, summaries, rationales, and examples).
  - `src/main.blood` — CLI argument parsing (`@derive(cli.Command)`), parallel execution, and exit-code dispatch.
- `docs/` and [mkdocs.yml](mkdocs.yml) hold the [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/) documentation site structured around Diátaxis (`tutorial/`, `how-to/`, `explanation/`, reference pages, and per-rule Markdown pages in `docs/rules/`).
- `oneg.schema.json` is the Draft-07 JSON Schema for `oneg.toml` (6 rule groups and 62 `RuleSelector` values: 6 groups, 28 codes, and 28 slugs).

## How a run works

A run resolves configuration once, discovers all `.blood` files, analyzes files in parallel, and merges cross-file state sequentially so diagnostics and errors are deterministic.

| Concept | What it is |
| --- | --- |
| **Config** | Effective `oneg.toml` resolved via `--config`, upward discovery (stopping at `workspace.blood` or `.git`), `extend` inheritance, or `~/.config/oneg/oneg.toml`, plus CLI overrides. |
| **File discovery** | Recursive `walk` scan over target paths that skips `.git/` and `.blood/`, prunes safe directory-only exclude globs, and returns sorted `.blood` paths. |
| **Diff set** | Optional set of changed and untracked files from `git diff` and `git ls-files` when `--diff <REF>` is passed. |
| **Per-file analyzer** | Parallel `std.tasks.par_map_dynamic` pass that reads, lexes, parses, fingerprints functions, parses inline suppressions, runs per-file rules, and drops the full AST immediately. |
| **Cross-file merge** | Sequential pass that joins all `ON103` function fingerprints, applies config allow/deny policies, evaluates inline suppressions (emitting `ON203` for unused selectors), and sorts findings. |
| **Report** | Renders sorted findings (capped by `--max-findings` after sorting) as compact text or `schema_version: 1` JSON and selects exit code `0`, `1`, or `2`. |

```mermaid
flowchart LR
    paths["① paths & CLI"] --> config["② config resolution"]
    config --> discover["③ walk discovery<br/>+ optional --diff"]
    discover --> parallel["④ par_map_dynamic:<br/>read, lex, parse,<br/>fingerprint & rules"]
    parallel --> merge["⑤ sequential ON103 merge,<br/>policy, suppressions & sort"]
    merge --> report["⑥ text or JSON report"]
    classDef blue fill:#3578c72e,stroke:#3578c7,stroke-width:1.5px
    classDef yellow fill:#c26d0c2e,stroke:#b86b0e,stroke-width:1.5px
    classDef green fill:#1c8f4b2e,stroke:#1c8f4b,stroke-width:1.5px
    classDef teal fill:#11857c2e,stroke:#11857c,stroke-width:1.5px
    classDef orange fill:#c449272e,stroke:#c44927,stroke-width:1.5px
    class paths,config blue
    class discover yellow
    class parallel green
    class merge orange
    class report teal
```

### Example

Consider a repository where `src/a.blood` is unchanged and `src/b.blood` is modified to add a function whose normalized body matches one in `src/a.blood`, checked with `oneg check --diff main .`:

1. `load_effective_config` finds `oneg.toml` at the repository root and merges any `extend` chain and CLI overrides.
2. `discover_blood_files` collects both `src/a.blood` and `src/b.blood` in deterministic sorted order; `git_changed_files` records that only `src/b.blood` changed relative to `main`.
3. `std.tasks.par_map_dynamic` runs `analyze_disk_file` on both files concurrently. For `src/a.blood` (`include = false`), `analyze_file_ast` extracts its `ON103` function fingerprints and skips per-file rules; for `src/b.blood` (`include = true`), it extracts fingerprints, parses suppressions, and runs all per-file rules. Both files drop their `FileAst` before returning `AnalyzedFile`.
4. `finalize_analyzed_files` checks per-file read results in discovery order (so I/O or UTF-8 failures always report the first failing file deterministically), indexes fingerprints from both files for `ON103`, attaches findings to `src/b.blood`, applies config policy and inline suppressions, and discards `src/a.blood`'s findings.
5. `build_report_state` sorts warnings ahead of advice (then by path, span, code, and message) and writes text or JSON output.

### Fail-closed local type tracking

Rules such as `ON301`, `ON302`, `ON303`, `ON501`, `ON601`, `ON603`, `ON604`, and `ON605` rely on `src/syntax/local_types.blood` to distinguish known types (`Str`, `ViewStr`, `Bytes`, `Vec`, `Map`, `Set`, `Atomic`, `Mutex`) from arbitrary values without a full compiler typechecker. Any ambiguity, reassignment to a different type, or shadowing binding in destructuring `let`, `for`, `loop`, `is` patterns, or closure parameters poisons that name to `KnownType.Unknown`, so rules skip uncertain sites instead of emitting false positives.

### Purity boundaries

The repository dogfoods `oneg` with its own [oneg.toml](oneg.toml). Seven `[[boundaries]]` entries enforce via `ON501` that `src/rules/*.blood`, `src/syntax/*.blood`, `src/diagnostic.blood`, `src/config/glob.blood`, `src/engine/pipeline.blood`, `src/engine/suppress.blood`, and `src/engine/report.blood` never reference host I/O services (`std.sys.*` or `std.os.Libc`). All filesystem, environment, process, and stdio interaction stays isolated at the edges (`src/config/config.blood`, `src/engine/walk.blood`, and `src/main.blood`).

## Development commands

Run the standard Blood verification loop from the repository root:

```bash
blood check
blood test
blood test -k PoolTasks --engine native
blood lint --dead --entry oneg.main
blood build --release -o ./oneg
./oneg check --strict .
```

## Adding a rule

1. Register the rule in [src/diagnostic.blood](src/diagnostic.blood): add its variant to `RuleId` and `all_rule_ids()`, its code/slug/group/default severity in `rule_info()`, and its summary, rationale, and bad/good examples in `rule_docs()`.
2. Implement the check in the matching module under `src/rules/` (or add a new file in `src/rules/`). Keep rule modules pure and I/O-free so `oneg.toml`'s `[[boundaries]]` stay green.
3. Wire the rule entry point into `run_file_rules()` in [src/engine/pipeline.blood](src/engine/pipeline.blood) (or into `finalize_analyzed_files()` if the rule is cross-file).
4. Add positive, negative, and edge-case tests in the rule's sibling `*_tests.blood` file, and update [src/diagnostic_tests.blood](src/diagnostic_tests.blood) if rule counts or lookup assertions change.
5. Add a rule reference page at `docs/rules/<CODE>.md` containing `## Why is this bad?`, `## Example` (with a standalone `Use instead:` divider), and `## What it does`, and add it under the matching rule group (`ON1xx`–`ON6xx`: Structure & control flow, Suppressions & tests, Ownership & visibility, Effects & capabilities, Boundaries, Concurrency) in [mkdocs.yml](mkdocs.yml).
6. Add the new rule code and slug (and group if new) to `definitions.RuleSelector.enum` in [oneg.schema.json](oneg.schema.json) (currently 62 values: 6 groups, 28 codes, and 28 slugs).
7. Record the new rule in [CHANGELOG.md](CHANGELOG.md).

## Tests

Most of the suite runs purely in memory without touching the host filesystem or spawning external processes:

- Unit and CLI tests in `src/cli_tests.blood` and sibling `*_tests.blood` files inject Blood's deterministic test layers (`std.sys.MemFs`, `std.sys.Env.Test`, `std.sys.Process.Test`, `std.sys.Stdio.Capture`, `std.sys.Stdio.BrokenPipe`, `std.sys.Stdio.Full`, and `std.tasks.Tasks.Deterministic`).
- Parallel runtime tests (`blood test -k PoolTasks --engine native`) verify that `std.tasks.PoolTasks` produces byte-identical JSON output to `Tasks.Deterministic` and reports the first failing file deterministically when multiple files fail to read.
- Eleven seeded `pkg/verify` property-based and oracle tests — eight in `src/verify_tests.blood` (covering lexing totality and spans, parser/pipeline determinism on token soups, JSON round-tripping, finding sort totality/idempotence, report accounting, suppression invariants, config policy precedence, and `ON103` alpha-equivalence) and three in `src/config/glob_tests.blood` (checking `glob_matches` against a reference oracle and algebraic laws) — exercise invariants across generated inputs.

## Documentation & schema

[docs/rules_data.py](docs/rules_data.py) parses [src/diagnostic.blood](src/diagnostic.blood) directly so MkDocs can build the site without compiling Blood. [docs/hooks.py](docs/hooks.py) registers a custom Pygments `BloodLexer`, renders the interactive rules table on `docs/rules/index.md`, enriches `docs/rules/ON*.md` in memory with pill badges and Flagged/Preferred cards, includes `CHANGELOG.md`, and emits `site/llms.txt`.

Build the static site in strict mode or preview it locally with live reload:

```bash
uv run --with-requirements docs/requirements.txt mkdocs build --strict
uv run --with-requirements docs/requirements.txt mkdocs serve
```

Pushes to `main` touching documentation or `src/diagnostic.blood` automatically build and deploy the site to GitHub Pages via [.github/workflows/docs.yml](.github/workflows/docs.yml).

Verify rule-registry parity against `./oneg rules --json`, required sections in every `docs/rules/ON*.md` page, `oneg.schema.json` selector completeness, and every `oneg.toml` example across the repository and `docs/`:

```bash
uv run --with-requirements docs/requirements.txt python docs/check_docs.py
```
