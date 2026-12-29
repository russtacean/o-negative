# Configuration

`oneg` reads its settings from `oneg.toml` (or `.oneg.toml`). See [Design principles](explanation/design-principles.md) for why settings live outside `package.blood` and `workspace.blood`.

For task-oriented setup, see [Select rules](how-to/select-rules.md), [Suppress a report](how-to/suppress-a-report.md), and [Architectural boundaries](how-to/boundaries.md).

## Discovery and precedence

When `oneg check` starts, it resolves one effective configuration for the run and then applies command-line overrides on top:

```mermaid
flowchart TD
    start["Target path(s)"] --> cfg{"--config PATH?"}
    cfg -->|yes| explicit["Load PATH and<br/>extend chain (max depth 8)"]
    cfg -->|no| walk{"Walk up for oneg.toml<br/>or .oneg.toml?<br/>(stop after workspace.blood / .git)"}
    walk -->|found| project["Load file and<br/>extend chain (max depth 8)"]
    walk -->|none| home{"~/.config/oneg/oneg.toml<br/>exists?"}
    home -->|yes| user["Load user file and<br/>extend chain (no root_dir)"]
    home -->|no| defaults["Built-in defaults"]
    explicit --> cli["Apply CLI overrides<br/>(--max-complexity, --allow, --deny)"]
    project --> cli
    user --> cli
    defaults --> cli
    classDef blue fill:#9cc0e3,stroke:#1f4f7d,color:#062d59
    classDef yellow fill:#f2d27a,stroke:#6b5410,color:#062d59
    classDef green fill:#93cfa9,stroke:#1d5e3a,color:#0b2e1a
    class start blue
    class cfg,walk,home yellow
    class explicit,project,user,defaults,cli green
```

Details of each step:

- Starting directory: with no positional paths, discovery starts at `.`. If the first path is a file, discovery starts at its parent directory; if it is a directory, discovery starts at that directory. Relative starting directories are resolved against `PWD` before walking upward.
- Upward search: in each directory, `oneg` checks `oneg.toml` first and `.oneg.toml` second (`oneg.toml` wins if both exist). Search stops after checking a directory that contains `workspace.blood` or `.git`, or at the filesystem root. A workspace-root config is therefore loaded, while configs outside the repository boundary are ignored.
- Explicit `--config <PATH>`: bypasses upward search and the user fallback, loading `<PATH>` directly and resolving any `extend` chain declared inside it. Path globs in `[files]`, `[per-file-ignores]`, and `[[boundaries]]` match relative to `<PATH>`'s parent directory.
- User fallback: when upward search finds no project config and `HOME` is set and non-empty, `oneg` loads `$HOME/.config/oneg/oneg.toml` if it exists (including any `extend` chain). When loaded as a fallback, `root_dir` stays unset so relative globs match against the linted file paths directly rather than against `~/.config/oneg`.
- Built-in defaults: `cognitive_complexity = 20`, `nesting_depth = 5`, `duplicate_tokens = 40`, and empty rule, exclude, per-file-ignore, and boundary lists.
- CLI overrides: `--max-complexity` overrides `thresholds.cognitive_complexity`, `--allow` appends to `allow`, and `--deny` appends to a separate CLI-deny list that overrides all allow lists.

## Full example

```toml
extend = "../oneg.toml"

[thresholds]
cognitive_complexity = 20
nesting_depth = 5
duplicate_tokens = 40

[rules]
allow = []
extend_allow = []
deny = []
extend_deny = []

[files]
exclude = []
extend_exclude = []

[per-file-ignores]
"*_tests.blood" = ["ON304"]
"pkg/generated/*.blood" = ["ON1xx"]

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

## Extending a parent config

`extend` is an optional non-empty string naming a parent `oneg.toml` file.

- Relative paths resolve against the directory containing the extending `oneg.toml`; absolute paths are normalized and used directly.
- Chains apply parent-first onto built-in defaults, then merge each child layer in order.
- Cycles and chains deeper than `8` hops fail closed with exit code `2`.

## Thresholds

The `[thresholds]` table accepts non-negative integers (`u64`) for structural rules in `ON1xx`:

| Key | Default | Rule | Trigger |
| --- | ---: | --- | --- |
| `cognitive_complexity` | `20` | [`ON101`](rules/ON101.md) | Fires when function or test complexity is `> cognitive_complexity` |
| `nesting_depth` | `5` | [`ON102`](rules/ON102.md) | Fires when maximum control-flow nesting depth is `> nesting_depth` |
| `duplicate_tokens` | `40` | [`ON103`](rules/ON103.md) | Minimum raw body token count (`>= duplicate_tokens`) to index a function |

Thresholds merge per key: any key omitted in a child config inherits the parent value or built-in default. `--max-complexity <N>` on the command line overrides `thresholds.cognitive_complexity`.

## Rule policy

The `[rules]` table controls which rules are silenced (`allow`, `extend_allow`) or promoted from `advice` to `warn` (`deny`, `extend_deny`).

Every list accepts case-sensitive selectors in three forms:

- Rule code: `"ON101"`, `"ON304"`, `"ON501"`
- Rule slug: `"cognitive_complexity"`, `"str_clear_in_pure"`, `"bare_item_visibility"`
- Rule group: `"ON1xx"`, `"ON2xx"`, `"ON3xx"`, `"ON4xx"`, `"ON5xx"`

`allow` and `deny` replace the inherited parent list; `extend_allow` and `extend_deny` append to it. When both a replace key and its `extend_*` counterpart appear in the same file, the replace key applies first and the `extend_*` entries append after it.

Findings are evaluated in this order:

1. CLI `--deny` forces severity to `warn` and keeps the finding, overriding `rules.allow`, `rules.extend_allow`, `[per-file-ignores]`, and CLI `--allow`.
2. Effective `allow` (`rules.allow` + `rules.extend_allow` + CLI `--allow`) and `[per-file-ignores]` drop the finding, taking precedence over config `rules.deny` and `rules.extend_deny`.
3. Config `deny` (`rules.deny` + `rules.extend_deny`) promotes `advice` findings to `warn`.

Config policy runs before inline suppression matching, so an inline suppression targeting a rule silenced by `oneg.toml` matches nothing and produces [`ON203`](rules/ON203.md). Emitted `ON203` findings pass through the same policy afterward, so `rules.allow = ["ON203"]` silences them unless CLI `--deny ON203` overrides it.

## File exclusions

The `[files]` table excludes `.blood` files matching glob patterns from discovery and analysis:

- `exclude` replaces the inherited parent exclude list.
- `extend_exclude` appends to it.

Glob syntax used across `[files]`, `[per-file-ignores]`, and `[[boundaries]]`:

- `*` matches zero or more characters except `/`.
- `**` matches across path segments; `**/` matches zero or more leading directories.
- `?` matches any single character except `/`.
- Leading `./` is stripped from both patterns and paths before matching.
- Patterns without `/` match either the relative path or the file basename (for example, `"*_gen.blood"` matches `"src/schema_gen.blood"`).
- Patterns containing `/` match against the file path relativized to the directory containing `oneg.toml`.

Explicit `.blood` file paths passed on the command line are still checked against `[files].exclude`. Non-`.blood` files are skipped.

`.git/` and `.blood/` directories inside the walked root are always skipped, and safe directory-only patterns in `[files].exclude` (`**/dir/**` and root-matched `prefix/**`) are promoted directly into walker subtree prunes. See [How oneg works](explanation/how-it-works.md#safe-walker-subtree-pruning).

## Per-file ignores

The `[per-file-ignores]` table maps non-empty glob patterns to lists of rule selectors silenced only for matching files:

```toml
[per-file-ignores]
"*_tests.blood" = ["ON304", "ON403"]
"src/generated/*.blood" = ["ON1xx"]
```

Paths inside `oneg.toml`'s directory are relativized to that directory before glob matching. Child `[per-file-ignores]` entries append to inherited parent entries. CLI `--deny` overrides `[per-file-ignores]`.

## Boundaries

`[[boundaries]]` declares architectural constraints enforced by [`ON501`](rules/ON501.md) (`boundary_violation`, default `warn`). Each table requires all three non-empty fields:

| Key | Type | Meaning |
| --- | --- | --- |
| `from` | non-empty `string` | Glob pattern selecting files to check (relativized to `oneg.toml`'s directory) |
| `forbid` | non-empty `string[]` | Qualified dotted symbol paths or `.*` wildcard prefixes forbidden in matching files |
| `reason` | non-empty `string` | Explanation printed on the finding's `hint:` line |

An entry ending in `.*` (such as `"sql.*"`) matches any descendant under that prefix (`sql.query`, `sql.pool.open`). An exact entry (such as `"std.sys.Fs"`) matches both `std.sys.Fs` and any member beneath it (`std.sys.Fs.read_text`). `namespace` declarations and dotted chains rooted at bound local variables or parameters are ignored.

Child `[[boundaries]]` entries append to inherited parent entries. See [Architectural boundaries](how-to/boundaries.md) for examples.

## Merge semantics

| Section or key | Behavior when extending a parent config |
| --- | --- |
| `[thresholds].*` | Per-key scalar override (omitted keys inherit parent) |
| `[rules].allow`, `[rules].deny` | Replaces parent list |
| `[rules].extend_allow`, `[rules].extend_deny` | Appends to parent list (or same-file `allow`/`deny`) |
| `[files].exclude` | Replaces parent list |
| `[files].extend_exclude` | Appends to parent list (or same-file `exclude`) |
| `[per-file-ignores]` | Appends to parent entries |
| `[[boundaries]]` | Appends to parent entries |

## Strict validation

`oneg.toml` fails closed with exit code `2` and an `error: config error in '<path>': ...` message on `stderr` for:

- Unreadable config files, invalid UTF-8, or TOML syntax errors (reported with `line:col`).
- Unknown top-level keys or tables, or unknown keys inside `[thresholds]`, `[rules]`, `[files]`, or `[[boundaries]]`.
- Wrong value types (such as a non-integer threshold or a non-string list element).
- Negative integers in `[thresholds]`.
- Invalid rule codes, slugs, or groups in `[rules]` or `[per-file-ignores]`.
- Empty `extend` strings, empty glob keys in `[per-file-ignores]`, missing `from`/`forbid`/`reason` in `[[boundaries]]`, empty `forbid = []`, or empty string entries inside `[[boundaries]]`.
- `extend` cycles or chains deeper than `8` hops.

## Editor support

The repository's `oneg.schema.json` describes the `oneg.toml` schema for editors that support JSON Schema validation for TOML (such as Taplo or Even Better TOML), flagging unknown keys, bad value types, and invalid rule selectors while editing.
