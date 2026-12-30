# Command line

```text
oneg <COMMAND> [OPTIONS]
```

Running `oneg` with no arguments prints top-level help and exits `0`. Settings that apply to every run belong in `oneg.toml`; see [Configuration](configuration.md).

## Subcommands

### `oneg check [PATH...]`

Checks one or more `.blood` files or directories. Defaults to `.` when no `PATH` is given. Pass `--` before positional paths that start with `-`.

| Option | Value | Default | Effect |
| --- | --- | --- | --- |
| `--json` | none | off | Emit structured JSON (`schema_version: 1`) instead of text |
| `--diff` | `<REF>` | none | Report findings only for files changed vs `<REF>` plus untracked non-ignored files |
| `--max-findings` | `<N>` | `0` | Cap emitted findings to `N` (`0` means unlimited); exit code uses all uncapped findings |
| `--strict` | none | off | Exit `1` (and set JSON `"ok": false`) on `advice` findings as well as `warn` |
| `--config` | `<PATH>` | auto | Load an explicit `oneg.toml`, bypassing upward discovery and user fallback |
| `--max-complexity` | `<N>` | config | Override `thresholds.cognitive_complexity` for [`ON101`](rules/ON101.md) |
| `--allow` | `<SPEC>` | none | Silence a rule code, slug, or group (`ON1xx`–`ON6xx`); repeatable |
| `--deny` | `<SPEC>` | none | Promote a rule code, slug, or group (`ON1xx`–`ON6xx`) to `warn`; repeatable; overrides config `allow`, `[per-file-ignores]`, and CLI `--allow` |

Value-taking flags accept both `--flag value` and `--flag=value`. Boolean flags (`--json`, `--strict`) reject `=true` or `=false` with exit code `2`.

### `oneg rules [--json]`

Lists all 28 built-in rules (`ON101`–`ON605`) in canonical code order.

- Default text output prints fixed-width columns: `code`, `default_severity`, `slug`, and `summary`.
- `--json` emits a `schema_version: 1` JSON catalog; see [JSON output](#json-output).

```console
$ oneg rules
ON101  warn    cognitive_complexity        Function or test exceeds the cognitive complexity threshold
ON102  warn    deep_nesting                Control-flow nesting depth exceeds the configured threshold
...
ON501  warn    boundary_violation          File references a symbol forbidden by an architectural boundary rule
ON601  warn    blocking_in_lock            Blocking sleep, channel, or I/O call inside a mutex lock
ON602  warn    blocking_in_defer           Blocking sleep, channel, or network call inside `defer` or `errdefer`
ON603  warn    nested_mutex_lock           Acquiring a mutex inside another mutex lock closure risks deadlock
ON604  warn    split_atomic_rmw            Separate `Atomic.load` and `Atomic.store` on the same atomic risks lost updates
ON605  advice  busy_wait_sleep             Polling loop sleeps repeatedly with `std.tasks.sleep` instead of waiting on a signal
```

### `oneg explain <CODE|SLUG>`

Prints full documentation for one rule given its exact code (`ON101`) or slug (`cognitive_complexity`), including group, default severity, summary, rationale, bad and good Blood examples, and inline suppression template. Unknown rule names exit `2`.

### Help, version, and completions

| Invocation | Effect |
| --- | --- |
| `oneg help`, `oneg -h`, `oneg --help` | Print top-level usage and exit `0` |
| `oneg help <check\|rules\|explain>` | Print subcommand usage (same as `oneg <subcommand> --help`) and exit `0` |
| `oneg --version`, `oneg -V` | Print `oneg 0.1.0` and exit `0` |
| `oneg --completions <bash\|zsh\|fish>` | Print shell completion script to stdout and exit `0` |

## Diff mode

`oneg check --diff <REF>` limits emitted findings and inline suppression counts to files changed relative to `<REF>`, plus untracked non-ignored files in the working tree.

- `oneg` still walks and parses every discovered `.blood` file so [`ON103`](rules/ON103.md) indexes unchanged functions across the repository.
- `<REF>` must be non-empty and must not start with `-`; invalid values fail with exit code `2`.
- When the first positional `PATH` is absolute, git runs in that path's directory (or its parent directory if `PATH` is a file). Otherwise git runs in `.`.

To compute the changed set, `oneg` runs four git commands:

```text
git -C <dir> rev-parse --show-toplevel
git -C <dir> rev-parse --show-prefix
git -C <repo_root> -c core.quotepath=false -c diff.relative=false diff --name-only <REF> --
git -C <repo_root> -c core.quotepath=false ls-files --full-name --others --exclude-standard
```

Any non-zero git exit fails the run with exit code `2`.

## Parallelism and piping

`oneg check` analyzes files in parallel across available CPU cores. Output order and error reporting are deterministic and match single-threaded runs identically, always reporting the first file-read or UTF-8 error in sorted path order. Set `BLOOD_THREADS` to control worker count:

```sh
BLOOD_THREADS=1 oneg check .
```

On startup, `oneg` ignores `SIGPIPE` and treats stdout `BrokenPipe` as a clean stop. Piping output into commands that close early (such as `oneg check . | head -n 20`) exits with `oneg`'s normal check status without printing an error. Other stdout write failures (such as a full disk) exit `2`.

## Output format

Both text and JSON reports sort findings deterministically in this order:

1. Severity (`warn` before `advice`)
2. File path (lexicographical byte order)
3. Start line, start column, end line, end column
4. Rule code (byte order)
5. Message (byte order)

`--max-findings <N>` truncates after sorting, so warnings always appear ahead of advice.

### Text output

When zero findings remain, stdout is empty. Otherwise, each finding prints one diagnostic line followed by an indented `hint:` line when non-empty:

```console
$ oneg check .
src/parser.blood:142:1: warn[ON101] cognitive_complexity: `parse_expr` has cognitive complexity 24 (max 20)
  hint: flatten nested branches with `let ... else` guard clauses or extract the `match` branch at line 158 into a helper
src/worker.blood:64:9: warn[ON601] blocking_in_lock: blocking call `std.tasks.sleep` inside mutex lock in `flush_batch`
  hint: release the lock before performing blocking I/O, sleep, or channel waits
```

When `--max-findings <N>` omits findings (`truncated > 0`), `oneg` appends a footer line:

```text
... (showing 20 of 37 findings; pass --max-findings 0 to show all)
```

## JSON output

### `oneg check --json`

Pretty-printed (2-space indent) JSON with `schema_version: 1`:

```json
{
  "schema_version": 1,
  "ok": false,
  "summary": {
    "files": 14,
    "warnings": 2,
    "advice": 3,
    "suppressed": 1,
    "shown": 1,
    "truncated": 4
  },
  "findings": [
    {
      "code": "ON101",
      "slug": "cognitive_complexity",
      "severity": "warn",
      "file": "src/parser.blood",
      "line": 142,
      "col": 1,
      "end_line": 210,
      "end_col": 1,
      "symbol": "parse_expr",
      "message": "`parse_expr` has cognitive complexity 24 (max 20)",
      "hint": "flatten nested branches with `let ... else` guard clauses or extract the `match` branch at line 158 into a helper"
    }
  ]
}
```

Top-level fields:

| Field | Type | Description |
| --- | --- | --- |
| `schema_version` | `integer` | Output schema version (`1`) |
| `ok` | `boolean` | `true` when `warnings == 0` (or `warnings == 0 && advice == 0` under `--strict`) |
| `summary` | `object` | Aggregate counts across the full uncapped run |
| `findings` | `array` | Sorted findings, capped to `--max-findings` when non-zero |

`summary` fields:

| Field | Type | Description |
| --- | --- | --- |
| `files` | `integer` | Total discovered `.blood` files scanned or indexed |
| `warnings` | `integer` | Total uncapped `warn` findings |
| `advice` | `integer` | Total uncapped `advice` findings |
| `suppressed` | `integer` | Findings silenced by inline `// oneg: allow` or `allow-file` directives |
| `shown` | `integer` | Number of entries present in `findings` |
| `truncated` | `integer` | Number of findings omitted by `--max-findings` (`0` when uncapped) |

`findings[]` fields:

| Field | Type | Description |
| --- | --- | --- |
| `code` | `string` | Rule code (`"ON101"`–`"ON605"`) |
| `slug` | `string` | Rule slug (such as `"cognitive_complexity"`) |
| `severity` | `string` | `"warn"` or `"advice"` |
| `file` | `string` | Normalized source file path |
| `line` | `integer` | 1-indexed start line |
| `col` | `integer` | 1-indexed start column |
| `end_line` | `integer` | 1-indexed end line |
| `end_col` | `integer` | 1-indexed end column |
| `symbol` | `string` | Enclosing function, test, or declaration name (`""` when unscoped, as for `ON201`–`ON203`) |
| `message` | `string` | Diagnostic message |
| `hint` | `string` | Remediation guidance (or `[[boundaries]].reason` for `ON501`) |

### `oneg rules --json`

```json
{
  "schema_version": 1,
  "rules": [
    {
      "code": "ON101",
      "slug": "cognitive_complexity",
      "group": "ON1xx",
      "default_severity": "warn",
      "summary": "Function or test exceeds the cognitive complexity threshold"
    },
    {
      "code": "ON601",
      "slug": "blocking_in_lock",
      "group": "ON6xx",
      "default_severity": "warn",
      "summary": "Blocking sleep, channel, or I/O call inside a mutex lock"
    }
  ]
}
```

Each entry in `rules` contains `code`, `slug`, `group` (`"ON1xx"`–`"ON6xx"`), `default_severity` (`"warn"` or `"advice"`), and `summary`.

## Exit codes

| Code | Meaning |
| ---: | --- |
| `0` | Clean check, or `advice`-only findings without `--strict` (also returned by `rules`, valid `explain`, `help`, `--help`, `--version`, and `--completions`) |
| `1` | One or more `warn` findings, or one or more `advice` findings under `--strict` (always evaluated on the full uncapped result) |
| `2` | Invalid `oneg.toml`, CLI usage error, unknown rule in `explain`, invalid `--diff` ref or git failure, missing or invalid target path, directory traversal error, unreadable or non-UTF-8 source file, or non-`BrokenPipe` stdout error (diagnostics go to `stderr`) |
