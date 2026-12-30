# How oneg works

Most `oneg` rules inspect a single `.blood` file on its own, while duplicate-body detection compares functions across every file in the run. Understanding how files are discovered, analyzed, and matched explains why findings appear where they do—and why `oneg` stays quiet when a type cannot be established locally.

## How a run works

```mermaid
flowchart LR
    discover["Discover files"] --> analyze["Analyze files<br/>in parallel"]
    analyze --> dups["Match cross-file<br/>duplicates"]
    dups --> policy["Apply config &<br/>suppressions"]
    policy --> report["Sort & report"]
    classDef blue fill:#3578c72e,stroke:#3578c7,stroke-width:1.5px
    classDef yellow fill:#c26d0c2e,stroke:#b86b0e,stroke-width:1.5px
    classDef teal fill:#11857c2e,stroke:#11857c,stroke-width:1.5px
    classDef green fill:#1c8f4b2e,stroke:#1c8f4b,stroke-width:1.5px
    class discover blue
    class analyze yellow
    class dups teal
    class policy,report green
```

Each `oneg check` run executes five stages:

1. **Discover files.** `oneg` walks the target paths, skips ignored and excluded directories, filters `.blood` files against `[files].exclude`, and sorts the normalized paths. When `--diff <REF>` is set, it also queries git for modified and untracked files.
2. **Analyze files in parallel.** Workers read and parse `.blood` files concurrently across available CPU cores (or the thread count set in `BLOOD_THREADS`). Each file is checked against single-file rules and indexed for cross-file duplicate detection, then its syntax tree is released immediately so memory stays bounded on large repositories.
3. **Match cross-file duplicates.** Per-file function fingerprints are combined in sorted path order to find duplicated logic across the run ([`ON103`](../rules/ON103.md)).
4. **Apply config and suppressions.** Policy from `oneg.toml` and CLI flags (`--allow`, `--deny`) filters or promotes findings before inline `// oneg: allow` and `// oneg: allow-file` directives are matched. Unmatched inline directives produce [`ON203`](../rules/ON203.md), which is then filtered through the same config policy.
5. **Sort and report.** Remaining findings are sorted into a total order (warnings before advice, then by file path, span, rule code, and message) and formatted as text or JSON.

Because cross-file matching and error checks always consume per-file results in sorted path order, output and error reporting are deterministic regardless of CPU core count or `BLOOD_THREADS`. On a 10-core Apple M1 Pro, a full run over Blood's own ~4.7M-line repository (6,661 `.blood` files, including cross-file `ON103` matching) finishes in ~0.64s (~0.66s with `--json`).

## Cross-file rules

[`ON103`](../rules/ON103.md) (`duplicate_function_body`) is `oneg`'s cross-file rule. Editing a function in one file can create or resolve a finding in another, so checking the full repository gives the complete picture.

### Which functions are compared

A function body is indexed for duplicate detection only when it clears four size and signal filters:

- Its raw body has at least `thresholds.duplicate_tokens` tokens (default `40`).
- Its body spans at least `5` lines (or `6` lines for `@export` and `@c_fn` functions).
- It is not a single plain struct literal with no operators or control flow, which excludes constant tables and configuration palettes.
- At least `20` tokens are structural code (excluding punctuation, literals, and struct field names), making up at least half of its non-punctuation tokens.

### What matches and what stays distinct

Before comparing two functions, `oneg` normalizes away local naming differences and expression constants while keeping control flow, calls, and types intact:

| Category | How `ON103` treats it |
| --- | --- |
| Local variables and parameters | Matched structurally by position of first appearance, regardless of spelling |
| Literals in ordinary expressions | Matched by literal kind (integer, float, string, or char), regardless of value |
| Parameter count and `simd<...>` types | Kept distinct so functions with different arities or SIMD lane widths never collide |
| Free-function calls and dotted methods or fields | Kept distinct verbatim (`clamp(...)` does not match `scale(...)`) |
| Types, variants, constants, and services | Kept distinct verbatim: primitive types and Uppercase-initial names (types, variants, constants, services) |
| Keywords, operators, and punctuation | Kept distinct verbatim |
| Struct literal field names (`field: value`) | Kept distinct verbatim |
| Literals in `match` patterns and array repeat lengths (`[0; N]`) | Kept distinct verbatim |

For example, these two functions live in different modules, rename every parameter and local variable, and use different numeric constants:

```blood title="src/http/retry.blood"
namespace http.retry

pub fn retry_delay_ms(attempt: u64, priority: u64) -> u64 {
    let bounded: u64 = clamp(attempt, 1, 8)
    if bounded == 0 {
        return 0
    }
    let wait_ms: u64 = bounded * 100
    match priority {
        0 => wait_ms
        1 => wait_ms + 250
        other => wait_ms + other
    }
}
```

```blood title="src/jobs/backoff.blood"
namespace jobs.backoff

pub fn backoff_delay_ms(retries: u64, tier: u64) -> u64 {
    let capped: u64 = clamp(retries, 1, 12)
    if capped == 0 {
        return 0
    }
    let delay: u64 = capped * 250
    match tier {
        0 => delay
        1 => delay + 500
        level => delay + level
    }
}
```

`ON103` reports both functions as duplicates: they have the same arity, call the same `clamp` helper, preserve the same `u64` types and `match` arm patterns (`0` and `1`), and follow the exact same control flow. Changing `clamp` to another function, changing the `1` match arm to `2`, or adding a third parameter makes them distinct.

### Test scoping and `--diff` mode

Functions in `*_tests.blood` files are scoped to their containing directory. Duplicated helpers in the same test directory are still reported, while test files in separate packages never collide with each other or with production code.

Under `oneg check --diff <REF>`, unchanged files skip single-file rules but are still indexed for `ON103`. Adding or editing a function that duplicates an unchanged function elsewhere in the repository is still caught, while findings on unchanged files are omitted.

!!! note
    `ON103` only compares files included in the current run. Run `oneg check .` across the repository rather than on a single subdirectory when checking for cross-package duplicates.

## Local type tracking

Because `oneg` runs before type checking, rules that depend on a variable's type infer a small set of types locally inside each function or test body: `str`, `view str`, `Bytes`, `Vec`, `Map` (including `OrderedMap` and `SecureMap`), `Set`, `Atomic`, and `Mutex`.

`oneg` learns these types from four local sources:

1. **Parameter annotations** such as `raw: str`, `slice: view str`, `buf: std.bytes.Bytes`, `items: Vec<str>`, `index: Map<str, u64>`, `seen: Set<str>`, `hits: std.sync.Atomic<u64>`, or `lock: Mutex<State>` (including `view Atomic` and `view Mutex`).
2. **Explicit `let` annotations** matching the same types (for example, `let out: Bytes = ...`).
3. **String literals** (`"..."`, raw strings, and multiline strings infer `str`; byte literals `b"..."` remain unknown).
4. **Recognized constructors and string-returning calls**: `Bytes.{new,with_capacity,zeroed}`, `Vec.{new,with_capacity}`, `Map.new`, `OrderedMap.new`, `SecureMap.new`, `Set.new`, `Atomic.new`, and `Mutex.new` (with optional `std.` prefixes and trailing `?`), plus method chains ending in `.read_text(...)` or zero-argument `.to_str()` / `.trim()` (with optional `?`, excluding chains starting with `try` or containing arithmetic, comparison, boolean, or `is` operators).

### Staying conservative on uncertain bindings

Whenever a variable's type cannot be established unambiguously inside the enclosing body, `oneg` treats it as unknown and lets type-sensitive rules skip it rather than risk a false positive. A local becomes unknown when:

- It is rebound later in the same body with a different type.
- It comes from a destructuring `let` pattern (`let (a, b) = ...`, `let Entry { key, .. } = ...`).
- It is bound by a `for` loop, `loop (...)` initializer, `is Variant(x)` pattern capture, or closure parameter (`{ x => ... }`).
- It holds the unannotated result of an ordinary function or method call.

In the example below, the first three bindings have locally tracked types, while the shadowed, destructured, and loop-bound names stay unknown:

```blood title="src/headers.blood"
namespace http.headers

priv fn parse_header(raw: str, entry: (str, u64), values: Vec<str>) {
    let prefix = "X-"                   // tracked as str (string literal)
    let trimmed = raw.trim()            // tracked as str (zero-arg .trim())
    let out = std.bytes.Bytes.new()     // tracked as Bytes (constructor)

    let tag = "v1"
    let tag: u64 = 42                   // unknown: rebound with a different type
    let (name, _) = entry               // unknown: destructuring pattern
    for val in values {                 // unknown: loop variable
        let _ = val
    }
}
```

Eight rules consult local type tracking:

| Rule | How it uses local types |
| --- | --- |
| [`ON301`](../rules/ON301.md) | Reports an unannotated `let x = s[a..b]` slice only when `s` is known to be `str` or `view str` |
| [`ON302`](../rules/ON302.md) | Skips key-borrowing checks on receivers known to be `str`, `view str`, or `Bytes`, and skips `.remove(...)` on `Vec` |
| [`ON303`](../rules/ON303.md) | Reports `s.clear()` only when `s` is known to be `str` (always reports explicit `std.text.clear(...)`) |
| [`ON501`](../rules/ON501.md) | Ignores dotted chains whose leading name is a bound local or parameter in the enclosing body |
| [`ON601`](../rules/ON601.md) | Requires a statically known `Mutex` receiver for unqualified `.with` closures (excluding lock-free `Shared.with` and non-mutex builders) |
| [`ON603`](../rules/ON603.md) | Requires a statically known `Mutex` receiver for unqualified `.with` closures (excluding lock-free `Shared.with` and non-mutex builders) |
| [`ON604`](../rules/ON604.md) | Reports split load-then-store updates only on receivers statically known to be `Atomic` |
| [`ON605`](../rules/ON605.md) | Recognizes `.load(...)` in polling conditions when the receiver is known to be `Atomic` (or an ordering argument is passed) |

## Excluded directories

During file discovery, `oneg` always skips `.git/` and `.blood/` directories beneath the scanned root without descending into them. Only path segments inside the walked root are checked, so checking out a repository inside an ancestor `.blood/` directory still scans normally.

Directory-only patterns in `[files].exclude` skip matching subtrees directly during traversal rather than visiting every file inside them:

- **Unanchored subtree globs** of the form `**/dir/**` (where `dir` is a single literal directory name such as `**/vendor/**`) skip `dir/` at any depth.
- **Root-relative subtree globs** of the form `dir/**` or `a/b/**` (such as `gen/**` or `third_party/generated/**`) skip that subtree when `oneg check` walks the single root directory matching `oneg.toml` (or `.` when no project config is loaded). When you check a subdirectory or pass multiple roots, `oneg` falls back to per-file glob matching so identically named nested directories are never skipped accidentally.
- **All other patterns** (such as `*_gen.blood` or `pkg/*/generated/**`) are checked individually against each discovered `.blood` file.
