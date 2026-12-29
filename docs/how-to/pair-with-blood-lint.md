# Pair with blood lint

`oneg` checks structural, architectural, and test-hygiene rules that sit alongside the Blood compiler's own checks. See [oneg and blood lint](../explanation/oneg-and-blood-lint.md) for how responsibilities divide between the tools.

## Recommended command order

Run the compiler checks first, then `oneg`:

```sh
blood check
blood lint --dead --entry myapp.main
oneg check .
```

1. `blood check` catches syntax, type, ownership, and effect errors.
2. `blood lint --dead --entry myapp.main` runs type- and ownership-aware lints plus dead-code analysis (reading `blood-lint.json` when present).
3. `oneg check .` checks structural complexity, duplication, architectural boundaries, suppression hygiene, zero-RC patterns, and concurrency safety.

Use the package's entry point from `package.blood` for `--entry`. On `oneg` itself, the command is `blood lint --dead --entry oneg.main`.

## CI and pull request gating

On an existing repository, use `--diff` to gate only files touched in a branch or pull request:

```sh
oneg check --diff main .
```

`--diff main` still walks and parses every discovered `.blood` file so cross-file duplicate detection ([`ON103`](../rules/ON103.md)) indexes unchanged functions across the repository. Findings and suppression counts are emitted only for files reported by `git diff --name-only main --` plus untracked non-ignored files. See [Diff mode](../cli.md#diff-mode) for git ref validation and path handling.

To fail CI on `advice` findings as well as `warn` findings, add `--strict`:

```sh
oneg check --strict --diff main .
```

## Automated edit loops

For editors, scripts, or coding agents, emit structured JSON and cap the number of returned findings:

```sh
oneg check --json --max-findings 20 .
```

Findings are sorted with `warn` before `advice` before `--max-findings` truncates the list. The `ok` field, the `summary` counts, and the process exit code always reflect the full uncapped run. Add `--strict` when `advice` findings should also set `"ok": false` and exit `1`. See [JSON output](../cli.md#json-output) for the `schema_version: 1` schema.

## Tuning concurrency

`oneg check` analyzes files in parallel across available CPU cores using Blood's `PoolTasks` runtime. Output order and error reporting are deterministic regardless of thread count.

Set `BLOOD_THREADS` to cap worker concurrency on shared CI runners or force single-threaded execution:

```sh
BLOOD_THREADS=1 oneg check .
```
