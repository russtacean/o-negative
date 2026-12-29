# Configuration & CLI Reference

Complete reference for configuring `o-negative` (`oneg`) via `oneg.toml`, suppressing findings inline, running the CLI, and consuming its text and JSON outputs.

See also: [README](../README.md) · [Rules](rules.md) · [Architecture](architecture.md)

---

## Configuration Discovery & Precedence

`oneg` stores its configuration in a dedicated `oneg.toml` (or `.oneg.toml`) file rather than inside `package.blood` or `workspace.blood`. Blood package and workspace manifests are closed Blood structs that do not accept arbitrary third-party tables—even `blood lint` keeps its settings in a separate `blood-lint.json` file.

### Precedence Order (Highest to Lowest)

1. **CLI flags** on `oneg check` (`--config`, `--max-complexity`, `--allow`, `--deny`, `--max-findings`, `--strict`).
2. **Nearest project `oneg.toml` or `.oneg.toml`** discovered by walking upward from the target path.
3. **Inherited parent configs** resolved through the `extend` chain (parent-first, cycle-checked, max depth `8`).
4. **User-global fallback** (`~/.config/oneg/oneg.toml`), loaded only when no project config is found (unless referenced explicitly via `extend`).
5. **Built-in defaults** (`cognitive_complexity = 20`, `nesting_depth = 5`, `duplicate_tokens = 40`, all rule, exclude, ignore, and boundary lists empty).

### Upward Discovery

When `--config` is not passed, `oneg check` determines a starting directory from its first target path:

- If no path is given, discovery starts from `.`.
- If the first path is a file, discovery starts from that file's parent directory.
- If the first path is a directory, discovery starts from that directory.
- Relative starting directories are resolved against `PWD` so upward traversal can inspect ancestor directories.

In each directory, `oneg` checks for `oneg.toml` first and then `.oneg.toml` (`oneg.toml` wins if both exist in the same directory). Discovery stops **after checking** a directory that contains either `workspace.blood` or `.git`, or upon reaching the filesystem root. This ensures a workspace- or repository-root config is loaded while configs outside the repository boundary are never picked up implicitly.

### Explicit `--config <PATH>`

Passing `--config <PATH>` bypasses upward directory discovery and the user-global fallback, loading `<PATH>` directly. Any `extend` chain declared inside `<PATH>` is still resolved normally, and path globs in `[files]`, `[per-file-ignores]`, and `[[boundaries]]` are relativized against `<PATH>`'s parent directory.

### User-Global Fallback

If upward discovery finds neither `oneg.toml` nor `.oneg.toml`, `oneg` checks `$HOME/.config/oneg/oneg.toml` (skipped when `HOME` is unset or empty). When loaded as the fallback, relative globs match against the linted file paths directly rather than relativizing against `~/.config/oneg`.

---

## `oneg.toml` Schema & Merge Semantics

```toml
# Optional parent config (relative to this file or absolute)
extend = "../oneg.toml"

[thresholds]
cognitive_complexity = 20       # ON101 (warn when > 20)
nesting_depth = 5               # ON102 (warn when > 5)
duplicate_tokens = 40           # ON103 (minimum body tokens >= 40)

[rules]
allow = []                      # replaces parent allow list
extend_allow = []               # appends to allow list
deny = []                       # promotes advice rules to warn (replaces parent)
extend_deny = []                # appends to deny list

[files]
exclude = []                    # glob patterns (replaces parent)
extend_exclude = []             # appends to exclude list

[per-file-ignores]
"*_tests.blood" = ["ON304"]
"pkg/generated/*.blood" = ["ON1xx"]

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

### `extend`

Optional non-empty string pointing to a parent config file.

- Relative paths are resolved against the directory containing the extending `oneg.toml`; absolute paths are normalized and used as-is.
- Chains are evaluated parent-first onto built-in defaults, then each child layer is merged on top.
- `extend` chains are cycle-checked and capped at a maximum depth of `8` hops. Cycles or deeper chains fail closed with exit code `2`.

### `[thresholds]`

Non-negative integers (`u64`) controlling the structural rules in `ON1xx`:

| Key | Default | Rule | Trigger |
|---|---:|---|---|
| `cognitive_complexity` | `20` | `ON101` | Fires when function/test complexity is `> cognitive_complexity` |
| `nesting_depth` | `5` | `ON102` | Fires when max control-flow nesting depth is `> nesting_depth` |
| `duplicate_tokens` | `40` | `ON103` | Minimum raw body token count (`>= duplicate_tokens`) to index a function |

Thresholds merge per key: any key omitted in a child config inherits the parent value (or the built-in default). `--max-complexity <N>` on the CLI overrides `thresholds.cognitive_complexity`.

### `[rules]`

Controls which rules are silenced (`allow`) or promoted from `advice` to `warn` (`deny`):

- **Replace vs. append:** `allow` and `deny` replace the corresponding list inherited from a parent config; `extend_allow` and `extend_deny` append to it. If both `allow` and `extend_allow` (or `deny` and `extend_deny`) appear in the same file, the replace key is applied first and the `extend_*` entries are appended after it.
- **Accepted selectors (case-sensitive):**
  - Rule code: `"ON101"`, `"ON304"`, `"ON501"`, …
  - Rule slug: `"cognitive_complexity"`, `"str_clear_in_pure"`, `"bare_item_visibility"`, …
  - Rule group: `"ON1xx"`, `"ON2xx"`, `"ON3xx"`, `"ON4xx"`, `"ON5xx"`

#### Rule Policy Precedence

When a finding is evaluated against config and CLI rule lists, `oneg` applies policies in this exact order:

1. **CLI `--deny`:** Forces severity to `warn` and keeps the finding. **Overrides** `rules.allow`, `[per-file-ignores]`, and CLI `--allow`.
2. **Effective `allow` (`rules.allow` + `rules.extend_allow` + CLI `--allow`) and `[per-file-ignores]`:** Drops (silences) the finding if any selector matches. Within `oneg.toml`, `allow` and `[per-file-ignores]` take precedence over config `rules.deny`.
3. **Config `rules.deny` (`rules.deny` + `rules.extend_deny`):** Promotes `advice` findings to `warn` (causing `oneg check` to exit `1` even without `--strict`).

Config policy runs before inline suppression matching (so an inline suppression for a rule already silenced in `oneg.toml` will trigger `ON203`), and `ON203` findings emitted after suppression evaluation are also filtered through the same policy (so `rules.allow = ["ON203"]` silences `ON203`, while CLI `--deny ON203` overrides it).

### `[files]`

Excludes `.blood` files matching glob patterns from discovery and analysis:

- `exclude` replaces the inherited parent exclude list; `extend_exclude` appends to it.
- Patterns support `*` (zero or more non-`/` characters), `**` (cross-segment wildcard; `**/` matches zero or more leading directories), and `?` (single non-`/` character). Leading `./` is stripped from both patterns and paths.
- Patterns without `/` match against either the full path or the file basename (for example, `"*_gen.blood"` matches `"src/schema_gen.blood"`). Patterns containing `/` match against the path relativized to `oneg.toml`'s directory.
- Explicitly passed `.blood` file arguments on the command line are still filtered by `[files].exclude`; non-`.blood` files are ignored.

#### Always-Skipped Directories & Subtree Pruning

- `.git/` and `.blood/` directories inside the walked target are **always** skipped. (A checkout that itself lives under an ancestor `.blood/` directory is still scanned normally because only relative path segments under the walked root are checked.)
- To avoid descending into large excluded trees during directory walking, `oneg` promotes safe directory-only globs from `[files].exclude` directly into walker prunes:
  - **Unanchored subtree patterns** of the form `**/dir/**` (with a literal single directory segment, e.g., `**/vendor/**` or `**/gen/**`) prune matching directories at any depth.
  - **Anchored subtree patterns** of the form `dir/**`, `./dir/**`, or `a/b/**` (literal path segments ending in `/**`, e.g., `gen/**` or `third_party/gen/**`) prune at the root whenever `oneg check` walks a single directory root matching `oneg.toml`'s directory (or `.` when no project config is present).
  - All other globs (such as `*.gen.blood` or `foo/*/bar/**`) are applied as per-file filters on discovered `.blood` files.

### `[per-file-ignores]`

Maps glob patterns to lists of rule selectors (codes, slugs, or groups) silenced only for matching files:

```toml
[per-file-ignores]
"*_tests.blood" = ["ON304", "ON403"]
"src/generated/*.blood" = ["ON1xx"]
```

- File paths inside `oneg.toml`'s directory are relativized to `oneg.toml`'s parent directory before glob matching. Patterns without `/` match against either the relativized path or the basename.
- **Merge semantics:** Child `[per-file-ignores]` entries append to inherited parent entries.
- CLI `--deny` overrides `[per-file-ignores]`.

### `[[boundaries]]`

Declares architectural boundaries enforced by `ON501` (`boundary_violation`, default `warn`). Each entry requires all three non-empty fields:

| Key | Type | Meaning |
|---|---|---|
| `from` | non-empty `string` | Glob pattern selecting source files to constrain (relativized to `oneg.toml`'s directory) |
| `forbid` | non-empty `string[]` | Qualified dotted symbol paths or wildcard prefixes forbidden in matching files |
| `reason` | non-empty `string` | Explanation emitted as the finding's `hint` when `ON501` fires |

Matching behavior for `forbid`:

- An entry ending in `.*` (e.g., `"sql.*"`) matches any descendant reference under that prefix (`sql.query`, `sql.pool.open`).
- An exact entry (e.g., `"std.sys.Fs"`) matches both the exact path (`std.sys.Fs`) and any member beneath it (`std.sys.Fs.read_text`).
- `namespace` declarations and dotted field/method chains rooted at bound local variables or function parameters are ignored.
- **Merge semantics:** Child `[[boundaries]]` entries append to inherited parent boundaries.

Example (adapted from `oneg`'s own `oneg.toml`):

```toml
[[boundaries]]
from = "src/rules/*.blood"
forbid = ["std.sys.Host", "std.sys.Fs", "std.sys.Net", "std.sys.Process", "std.sys.Stdio", "std.sys.Env", "std.sys.Clock", "std.os.Libc"]
reason = "rule modules must stay pure and I/O-free"

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

### Merge Semantics Summary

| Section / Key | Child Behavior When Extending a Parent |
|---|---|
| `[thresholds].*` | Per-key scalar override (omitted keys inherit parent) |
| `[rules].allow` / `[rules].deny` | Replaces parent list |
| `[rules].extend_allow` / `[rules].extend_deny` | Appends to parent list (or to same-file `allow`/`deny`) |
| `[files].exclude` | Replaces parent list |
| `[files].extend_exclude` | Appends to parent list (or to same-file `exclude`) |
| `[per-file-ignores]` | Appends to parent entries |
| `[[boundaries]]` | Appends to parent entries |

### Strict Validation

`oneg.toml` validation fails closed with exit code `2` and an `error: config error in '<path>': ...` diagnostic on `stderr` for any of the following:

- Unreadable config file, invalid UTF-8, or TOML syntax error (reported with `line:col`).
- Unknown top-level keys/tables, or unknown keys inside `[thresholds]`, `[rules]`, `[files]`, or `[[boundaries]]`.
- Wrong value types (for example, non-integer threshold or non-string array element).
- Negative integers in `[thresholds]`.
- Invalid rule codes, slugs, or group selectors in `[rules]` or `[per-file-ignores]`.
- Empty `extend` string, empty glob key in `[per-file-ignores]`, missing `from`/`forbid`/`reason` in `[[boundaries]]`, empty `forbid = []`, or empty string entries inside `[[boundaries]]`.
- `extend` cycles or chains exceeding depth `8`.

---

## Inline Suppressions

Inline suppressions use regular `//` line comments (`///` doc comments are ignored). Both line-scoped and file-scoped directives accept comma-separated rule codes, slugs, or group prefixes (`ON1xx`–`ON5xx`), and **must** include a `-- <reason>` explanation.

### Line-Scoped: `// oneg: allow(CODE[, ...]) -- <reason>`

```blood
// oneg: allow(ON101, deep_nesting) -- flat parser dispatch table
priv fn dispatch(tok: Token) -> u64 {
    ...
}

pub fn slice_owned(s: str) -> str {
    let sub = s[0..2] // oneg: allow(ON301) -- intentional owned copy
    sub
}
```

- **Trailing end-of-line comment:** If any code token appears on the same line as the comment, the suppression targets findings starting on that line.
- **Standalone comment line:** Otherwise, the suppression targets the line of the next non-EOF code token (skipping blank lines and intervening comments).

### File-Scoped: `// oneg: allow-file(CODE[, ...]) -- <reason>`

```blood
// oneg: allow-file(ON103) -- generated state tables
namespace generated
```

- Silences matching findings on **any** line in the file.
- In `oneg`'s suppression parser, every non-doc `//` comment in the file is scanned and an `allow-file(...)` directive applies to the entire file regardless of where it appears. Placing `allow-file(...)` at the top of the file (above or immediately after `namespace`) is recommended so reviewers see file-wide waivers immediately.

### Suppression Hygiene Meta-Rules (`ON201`–`ON203`)

Three built-in `warn` rules enforce suppression hygiene:

- **`ON201` (`suppression_without_reason`):** Fires when `-- <non-empty reason>` is missing or blank after `allow(...)` or `allow-file(...)`. If the rule selector list itself is valid, the suppression still silences matching findings so `ON203` does not also fire spuriously.
- **`ON202` (`blanket_suppression`):** Fires on blanket or malformed directives—missing parentheses (`// oneg: allow -- reason`), unclosed `(`, empty `allow()`, or wildcard `allow(*)` / `allow-file(*)`. A directive triggering `ON202` is ignored and does **not** silence any findings.
- **`ON203` (`unused_suppression`):** Tracked **per selector** in each directive. If `// oneg: allow(ON101, ON102) -- reason` only silences `ON101`, `ON203` flags only `(ON102)`. Unrecognized selectors (such as `ON999` in `allow(ON101, ON999)`) never match a finding and are also flagged by `ON203`.

> **Meta-rules cannot be suppressed inline:** `ON201`, `ON202`, and `ON203` are exempt from inline suppression matching—even `// oneg: allow-file(ON2xx) -- ...` will not hide them (and will emit an additional `ON203` if nothing else in `ON2xx` matches).

---

## CLI Reference

```text
oneg <COMMAND> [OPTIONS]
```

Running `oneg` with no arguments prints top-level help and exits `0`.

### `oneg check [PATH...]`

Runs static analysis across one or more `.blood` files or directories (defaults to `.` when `PATH` is omitted). Use `--` before positional paths that start with `-`.

| Flag | Value | Default | Description |
|---|---|---|---|
| `--json` | *(none)* | off | Emit structured JSON (`schema_version: 1`) instead of compact text |
| `--diff` | `<REF>` | *(none)* | Report findings only for files changed vs `<REF>` plus untracked non-ignored files |
| `--max-findings` | `<N>` | `0` | Cap emitted findings to `N` (`0` = unlimited); exit code reflects all uncapped findings |
| `--strict` | *(none)* | off | Exit `1` (and set JSON `"ok": false`) on `advice` findings as well as `warn` |
| `--config` | `<PATH>` | *(auto)* | Load an explicit `oneg.toml`, bypassing upward discovery and user fallback |
| `--max-complexity` | `<N>` | config | Override `thresholds.cognitive_complexity` (`ON101`) |
| `--allow` | `<SPEC>` | *(none)* | Silence a rule code, slug, or group (`ON1xx`–`ON5xx`); repeatable |
| `--deny` | `<SPEC>` | *(none)* | Promote a rule code, slug, or group to `warn`; repeatable; overrides config `allow`, `[per-file-ignores]`, and CLI `--allow` |

Value-taking flags accept both `--flag value` and `--flag=value`. Boolean flags (`--json`, `--strict`) do not accept `=true`/`=false`.

#### `--diff <REF>` Behavior

- `oneg` still walks and parses **all** discovered `.blood` files so cross-file duplicate detection (`ON103`) indexes unchanged functions across the repository.
- Findings and inline suppression counts are emitted **only** for files reported by `git diff --name-only <REF> --` plus untracked non-ignored working-tree files from `git ls-files --full-name --others --exclude-standard`.
- `<REF>` must be non-empty and must not start with `-` (otherwise `oneg` fails fast with exit code `2`).
- When the first positional `PATH` is absolute, git runs against that path's directory; otherwise git runs against `.`.

### `oneg rules [--json]`

Lists all 21 built-in rules (`ON101`–`ON503`) in canonical code order:

- Default text format prints fixed-width columns: `code`, `default_severity`, `slug`, and `summary`.
- `--json` emits a `schema_version: 1` JSON object containing `rules`.

### `oneg explain <CODE|SLUG>`

Prints full documentation for a single rule identified by exact code (e.g., `ON101`) or slug (e.g., `cognitive_complexity`), including its group, default severity, summary, rationale, bad/good Blood examples, and inline suppression template. Unknown rule names exit `2`.

### Help, Version & Shell Completions

| Invocation | Description |
|---|---|
| `oneg help` / `oneg -h` / `oneg --help` | Print top-level usage and exit `0` |
| `oneg help <check\|rules\|explain>` | Print subcommand help (equivalent to `oneg <subcommand> --help`) and exit `0` |
| `oneg --version` / `oneg -V` | Print `oneg 0.1.0` and exit `0` |
| `oneg --completions <bash\|zsh\|fish>` | Print shell completion script to stdout and exit `0` |

### Threading & Piping

- **Parallel execution (`BLOOD_THREADS`):** `oneg check` analyzes files concurrently using Blood's `PoolTasks` runtime, defaulting to available CPU cores while producing deterministic output ordered identically to single-threaded execution (and reporting the first file-read or UTF-8 error in sorted path order). Set `BLOOD_THREADS` to control concurrency:

  ```sh
  BLOOD_THREADS=1 oneg check .
  ```

- **Clean `BrokenPipe` handling:** `oneg` ignores `SIGPIPE` on startup and treats stdout `BrokenPipe` cleanly, so piping into commands that close early (such as `oneg check . | head -n 20`) terminates cleanly with `oneg`'s normal exit status instead of crashing or printing an error. Other stdout write failures (such as disk full) exit `2`.

---

## Output Formats & Exit Codes

### Finding Sort Order

Both text and JSON reports sort findings deterministically in this order:

1. Severity: `warn` before `advice`
2. File path (lexicographical byte order)
3. Start line, start column, end line, end column
4. Rule code
5. Message

Truncation via `--max-findings <N>` happens **after** sorting, so warnings are always prioritized ahead of advice.

### Compact Text Format (Default)

When a run produces zero findings, stdout is empty. Otherwise, each finding prints one diagnostic line followed by an indented `hint:` line (omitted if empty):

```text
src/parser.blood:142:1: warn[ON101] cognitive_complexity: `parse_expr` has cognitive complexity 24 (max 20)
  hint: flatten nested branches with `let ... else` guard clauses or extract the `match` branch at line 158 into a helper
```

When `--max-findings <N>` omits findings (`truncated > 0`), a summary footer is appended:

```text
... (showing 20 of 37 findings; pass --max-findings 0 to show all)
```

### Structured JSON (`oneg check --json`)

Pretty-printed (2-space indent) JSON with `schema_version: 1` (example from `oneg check --json --max-findings 1`):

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

#### Top-Level Fields

| Field | Type | Description |
|---|---|---|
| `schema_version` | `integer` | Output schema version (`1`) |
| `ok` | `boolean` | `true` when the run passes (`warnings == 0`, or `warnings == 0 && advice == 0` under `--strict`) |
| `summary` | `object` | Aggregate counts across the full uncapped run |
| `findings` | `array` | Sorted findings (capped to `--max-findings` if non-zero) |

#### `summary` Fields

| Field | Type | Description |
|---|---|---|
| `files` | `integer` | Total discovered `.blood` files scanned/indexed |
| `warnings` | `integer` | Total uncapped `warn` findings |
| `advice` | `integer` | Total uncapped `advice` findings |
| `suppressed` | `integer` | Findings silenced by inline `// oneg: allow` / `allow-file` directives |
| `shown` | `integer` | Number of findings present in `findings` |
| `truncated` | `integer` | Number of findings omitted by `--max-findings` (`0` when uncapped) |

#### `findings[]` Fields

| Field | Type | Description |
|---|---|---|
| `code` | `string` | Rule code (e.g., `"ON101"`) |
| `slug` | `string` | Rule slug (e.g., `"cognitive_complexity"`) |
| `severity` | `string` | `"warn"` or `"advice"` |
| `file` | `string` | Normalized source file path |
| `line` | `integer` | 1-indexed start line |
| `col` | `integer` | 1-indexed start column |
| `end_line` | `integer` | 1-indexed end line |
| `end_col` | `integer` | 1-indexed end column |
| `symbol` | `string` | Enclosing function, test, or declaration name (`""` when not scoped to a symbol, e.g., `ON201`–`ON203`) |
| `message` | `string` | Diagnostic description |
| `hint` | `string` | Remediation suggestion (or `[[boundaries]].reason` for `ON501`) |

#### `oneg rules --json` Schema

`oneg rules --json` also emits `schema_version: 1`:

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
    }
  ]
}
```

### Exit Codes

| Code | Meaning |
|---:|---|
| `0` | Clean run, or `advice`-only findings without `--strict` (also returned by `rules`, valid `explain`, `help`, `--version`, and `--completions`) |
| `1` | One or more `warn` findings, or one or more `advice` findings under `--strict` (always based on the full uncapped result) |
| `2` | Invalid `oneg.toml`, CLI usage error, unknown rule in `explain`, invalid `--diff` ref or git failure, missing/invalid target path, or file/UTF-8/stdout I/O error (diagnostics written to `stderr`) |

---

## Further Reading

- [Rules](rules.md) — Specifications, exclusions, and examples for all 21 rules (`ON101`–`ON503`)
- [Architecture](architecture.md) — Parallel pipeline, local type tracking, and purity boundaries
- [README](../README.md) — Project overview, installation, and quick start
