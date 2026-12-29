# How oneg works

`oneg` runs a parallel streaming pipeline over `.blood` files, keeps only compact per-file summaries in memory across the project, and merges cross-file results deterministically at the end.

## Parallel streaming pipeline

```mermaid
flowchart LR
    walk["walk.Walk<br/>(sorted .blood paths)"] --> fan["par_map_dynamic on PoolTasks<br/>(chunk 4 if >= 256 files, else 1)"]
    fan --> worker["Per file: read UTF-8,<br/>lex + parse FileAst,<br/>ON103 fingerprints + rules"]
    worker --> drop["Drop FileAst immediately;<br/>keep compact AnalyzedFile"]
    drop --> merge["Sequential unwrap,<br/>ON103 cross-file merge,<br/>policy + suppressions + sort"]
    merge --> out["Text or JSON report"]
    classDef blue fill:#9cc0e3,stroke:#1f4f7d,color:#062d59
    classDef yellow fill:#f2d27a,stroke:#6b5410,color:#062d59
    classDef teal fill:#8ccbc3,stroke:#145c55,color:#072b28
    classDef green fill:#93cfa9,stroke:#1d5e3a,color:#0b2e1a
    class walk blue
    class fan yellow
    class worker,drop teal
    class merge,out green
```

Each run executes four stages:

1. File discovery walks the target paths, prunes ignored subtrees, filters against `[files].exclude`, and sorts the normalized `.blood` paths.
2. When `--diff <REF>` is set, `oneg` resolves the set of changed and untracked files via git before analysis begins.
3. `std.tasks.par_map_dynamic` fans file analysis across Blood's `PoolTasks` worker pool with chunk length `4` for runs of 256 or more files and `1` for smaller runs. Each worker reads a file, builds `FileAst`, extracts [`ON103`](../rules/ON103.md) fingerprints, runs suppression parsing and all per-file rule packs (skipped for unchanged files under `--diff`), and immediately drops `FileAst` before returning a small `AnalyzedFile`.
4. The main thread unwraps results in sorted path order, merges `ON103` fingerprints across all files, applies configuration policy, evaluates inline suppressions, applies post-suppression policy to [`ON203`](../rules/ON203.md), and sorts all remaining findings into a total order before formatting.

Because `par_map_dynamic` preserves input slot order and every cross-file merge and error check happens sequentially on that ordered slice, output and error reporting are identical under `PoolTasks`, `BLOOD_THREADS=1`, and `Tasks.Deterministic`. Dropping each `FileAst` inside the worker bounds peak memory to the active workers plus the retained `AnalyzedFile` summaries.

## Cross-file rules

[`ON103`](../rules/ON103.md) (`duplicate_function_body`) is `oneg`'s cross-file rule. Every eligible function body in the run is normalized into a token fingerprint, grouped across files in deterministic order, and reported whenever two or more functions share the same key.

### Eligibility

A function body is indexed only if it passes four filters:

- Raw body token count is at least `thresholds.duplicate_tokens` (default `40`).
- Body spans at least `5` lines (or `6` lines for `@export` and `@c_fn` functions).
- Body is not a pure struct literal without logic operators or control-flow keywords (filtering out constant tables and palettes).
- Body contains at least `20` semantic tokens (excluding punctuation, literals, and struct literal field names) making up at least `50%` of its non-punctuation tokens.

### Normalization

Normalization alpha-renames local identifiers and non-pattern literals while keeping structure and calls intact:

| Token category | Treatment |
| --- | --- |
| Local variables and parameters | Alpha-renamed in order of first appearance (`$$id0`, `$$id1`, …) |
| Literals outside `match` patterns and array repeat lengths | Replaced by `$$INT`, `$$FLT`, `$$STR`, or `$$CHR` |
| Expression keywords (`if`, `match`, `for`, `let`, `try`, `defer`, `provide`, …) | Preserved verbatim |
| Primitive types (`u8`–`u64`, `i8`–`i64`, `f32`, `f64`, `bool`, `str`, `view`) | Preserved verbatim |
| Uppercase-initial names (types, variants, constants, services) | Preserved verbatim |
| Dotted member or method names (preceded by `.`) | Preserved verbatim |
| Free-function call targets (`f(...)`, `f<...>(...)`) | Preserved verbatim |
| Struct literal field names (`field:` inside `{ ... }`) | Preserved verbatim |
| Literals inside `match` patterns and array repeat lengths (`[0; N]`) | Preserved verbatim |
| Operators and punctuation | Preserved verbatim |

For example, these two functions live in different modules with renamed parameters, renamed locals, and different numeric constants:

```blood title="src/billing/tax.blood"
namespace billing.tax

pub fn compute_tax(amount: u64, tier: u64) -> u64 {
    let base: u64 = clamp(amount, 10, 500)
    if base == 0 {
        return 0
    }
    let scaled: u64 = base + 5
    match tier {
        0 => scaled
        1 => scaled + 25
        other => scaled + other
    }
}
```

```blood title="src/shipping/fee.blood"
namespace shipping.fee

pub fn compute_fee(weight: u64, zone: u64) -> u64 {
    let raw: u64 = clamp(weight, 1, 999)
    if raw == 0 {
        return 0
    }
    let adjusted: u64 = raw + 9
    match zone {
        0 => adjusted
        1 => adjusted + 75
        extra => adjusted + extra
    }
}
```

Both produce the exact same fingerprint key:

```text
params=2|let $$id0 : u64 = clamp ( $$id1 , $$INT , $$INT ) if $$id0 == $$INT { return $$INT } let $$id2 : u64 = $$id0 + $$INT match $$id3 { 0 => $$id2 1 => $$id2 + $$INT $$id4 => $$id2 + $$id4 }
```

Notice what the normalizer keeps vs. canonicalizes:

- `clamp` (free-function call target), `u64` (primitive type), keywords (`let`, `if`, `return`, `match`), and the `0` and `1` literals inside `match` patterns stay verbatim.
- Local and parameter names (`base`/`raw` -> `$$id0`, `amount`/`weight` -> `$$id1`, `scaled`/`adjusted` -> `$$id2`, `tier`/`zone` -> `$$id3`, `other`/`extra` -> `$$id4`) and expression literals (`10`/`1`, `500`/`999`, `0`, `5`/`9`, `25`/`75` -> `$$INT`) collapse to canonical placeholders.

### Scoping and `--diff`

The full lookup key combines the normalized body with the parameter count (`params=N`) and any `simd<...>` parameter or return type annotations so distinct SIMD lane specializations do not collide.

Files whose path ends in `_tests.blood` prepend `testdir=<parent_dir>|` to their key. Test helpers in separate packages or directories do not collide with each other or with production functions, while duplicated helpers in the same test directory still report.

Under `--diff <REF>`, unchanged files are marked `include: false`: workers skip per-file rule packs on them but still run `extract_file_fingerprints`. A new or edited function that copies an unchanged function elsewhere in the repository is still caught by `ON103`, while findings on unchanged files are omitted.

## Local type tracking

`collect_local_types` builds an intra-function map from local variable names to one of seven `KnownType` values:

`Str`, `ViewStr`, `Bytes`, `Vec`, `Map`, `Set`, and `Unknown`.

Types come from four local sources inside a function or test body:

1. Parameter type annotations (`str`, `view str`, `Bytes` / `std.bytes.Bytes`, `Vec<...>` / `std.Vec<...>`, `Map` / `OrderedMap` / `SecureMap` and `std.*` forms, `Set<...>` / `std.Set<...>`).
2. Explicit `let name: Type = ...` annotations matching the same types.
3. Unannotated non-byte string literals (`"..."`, raw strings, multiline strings -> `Str`; `b"..."` stays `Unknown`).
4. Recognized constructors (`Bytes.{new,with_capacity,zeroed}`, `Vec.{new,with_capacity}`, `Map.new`, `OrderedMap.new`, `SecureMap.new`, `Set.new` and `std.*` forms, with optional `?`) and string-returning method chains ending in `.read_text(...)` or zero-argument `.to_str()` / `.trim()` (with optional `?`, excluding chains starting with `try` or containing binary/comparison/`is` operators).

Shadowing and opaque bindings fail closed by poisoning the variable name to `Unknown`:

- Rebinding the same name with a different `KnownType` sets it to `Unknown`.
- Destructuring `let` patterns (`let (a, b) = ...`, `let Foo { x, .. } = ...`) poison bound identifiers to `Unknown`.
- `for x in ...` loop variables, `loop (x = ...)` binders, `is Variant(x)` pattern captures, and closure parameters (`{ x => ... }`) poison those names to `Unknown`.

In the function below, the first four locals retain precise `KnownType` entries while the shadowed, destructured, and loop-bound names fail closed to `Unknown`:

```blood title="src/inspect.blood"
namespace demo.inspect

priv fn inspect(header: str, pair: (str, u64), items: Vec<str>) {
    let prefix = "X-"           // Str (string literal)
    let trimmed = header.trim() // Str (zero-arg .trim() chain)
    let buf = Bytes.new()       // Bytes (recognized constructor)

    let tag = "v1"
    let tag = 42                // Unknown (rebound with conflicting type)
    let (first, _) = pair       // Unknown (destructuring let pattern)
    for item in items {         // Unknown (for-loop binder)
        let _ = item
    }
}
```

Four rules consult `LocalTypes`:

| Rule | How it uses `LocalTypes` |
| --- | --- |
| [`ON301`](../rules/ON301.md) | Fires on `let x = base[a..b]` only when `base` is `Str` or `ViewStr` |
| [`ON302`](../rules/ON302.md) | Skips `.contains(...)`, `.remove(...)`, etc. when receiver is `Str`, `ViewStr`, `Bytes`, or (`Vec` for `.remove`) |
| [`ON303`](../rules/ON303.md) | Fires on `x.clear()` only when `x` is `Str` (always fires on explicit `std.text.clear(...)`) |
| [`ON501`](../rules/ON501.md) | Ignores dotted chains whose root name is present in the enclosing body's `LocalTypes` map (even if `Unknown`) |

## Safe walker subtree pruning

Directory discovery uses Blood's `walk` package with `enter_git = false` and always appends `.git/` and `.blood/` to `walk.Options.excludes`. Relative path segment checks only inspect segments beneath the walked root, so a repository checked out inside an ancestor `.blood/` directory is still scanned normally.

To avoid descending into excluded trees such as `vendor/` or generated output directories, `push_safe_walk_excludes` promotes safe directory-only globs from `[files].exclude` directly into `walk.Options.excludes`:

- Unanchored subtree globs of the form `**/dir/**` (where `dir` is a single literal segment containing no glob metacharacters `/ * ? [ ] { } ! \` and is not `.` or `..`) become `dir/`, pruning matching directories at any depth.
- Anchored subtree globs of the form `prefix/**` or `./prefix/**` (literal slash-separated segments ending in `/**`) become `/prefix/`, but only when `oneg check` walks a single directory root that matches `oneg.toml`'s directory (resolved via `PWD` when relative), or `.` when no project config is loaded. Walking a subdirectory or multiple roots disables anchored pruning so nested directories with the same name are never over-pruned.
- All other patterns (such as `*.gen.blood`, `**/a/b/**`, or `foo/*/bar/**`) remain per-file filters checked on each discovered `.blood` file.
