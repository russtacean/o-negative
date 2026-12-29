# Architecture

`o-negative` (`oneg`) is a standalone, parallel static-analysis linter for [Blood](https://blood-lang.org), written in Blood (`toolchain: "0.0.25"`). This document describes its design principles, package layout, parallel streaming pipeline, parsing and local type-tracking strategy, enforced purity boundaries, and test architecture.

See also: [README](../README.md) · [Rules](rules.md) · [Configuration](configuration.md)

---

## 1. Design Principles & Scope

- **Standalone native binary:** Compiled with `blood build --release`, `oneg` ships as a single native executable with zero external subprocess dependencies in normal operation. The only optional subprocess is `git`, invoked via `std.sys.Process` when `--diff <ref>` is requested.
- **Complementary to built-in Blood tooling:** `oneg` avoids duplicating checks owned by `blood lint` (`needless_clone`, `unused_fails`, `unmarked_copy`, `bool_param_flag`, `silent_catch`, `assertless_test`, `unwired_export`, `remove_front_in_loop`, `--dead`, `lexicon`) or mechanical syntax migrations owned by `blood rewrite`. It focuses on 21 high-signal checks across five rule groups:
  - `ON1xx` — structural rot (cognitive complexity, deep nesting, cross-file whole-function duplication, matchable `if` / `||` chains)
  - `ON2xx` — anti-gaming & test integrity (suppression hygiene, hardcoded `/tmp/` under host-FS providers, unasserted `pkg/verify` calls, wall-clock sleeps in unit tests)
  - `ON3xx` — zero-RC & visibility traps (unannotated `str` slices, cloning borrowed keys, `str.clear()` in pure code, bare top-level visibility)
  - `ON4xx` — effect & capability hygiene (`std.sys.Host` on non-`main`, raw `std.os.Libc`, `*.Live` layers in unit tests)
  - `ON5xx` — architectural `[[boundaries]]` and concurrency safety (blocking inside locks or `defer`/`errdefer`)
- **Actionable, non-subjective diagnostics:** Rules target concrete bugs, performance/caching cliffs, architectural violations, and test-gaming shortcuts rather than whitespace or naming style. Every finding carries a concrete fix hint and maps to `oneg explain <CODE|SLUG>`.
- **Fail-closed on unknown types:** Type-sensitive rules (`ON301`, `ON303`) fire only when intra-function local type tracking proves the receiver type (or on explicit `std.text.clear(...)` calls for `ON303`). Unknown locals never trigger false positives.
- **Pre-typecheck operation:** Analysis operates on tokens, a structural AST, an intra-function local type map, and normalized function fingerprints, so `oneg` runs cleanly even on files that do not yet typecheck.

---

## 2. Package Layout

All source files share `namespace oneg`, with `oneg.main` as the sole binary entry point (`package.blood`).

```text
o-negative/
├── package.blood                    # Package metadata, deps (toml, walk), test_deps (verify)
├── package.lock                     # Locked dependency graph
├── oneg.toml                        # Self-dogfooding thresholds and purity [[boundaries]]
├── blood-lint.json                  # Blood toolchain lint config ({"lexicon": true})
├── README.md
├── docs/
│   ├── architecture.md              # This document
│   ├── configuration.md             # Config schema, precedence, suppressions, CLI, JSON schema
│   └── rules.md                     # Rule specifications, exclusions, and examples
└── src/
    ├── main.blood                   # CLI (@derive(cli.Command)), parallel dispatch, stdout I/O
    ├── diagnostic.blood             # RuleId, RuleGroup, RuleSpec, Severity, Span, Finding, RuleMeta
    ├── cli_tests.blood              # Pure in-memory run_cli + PoolTasks parity/error-order tests
    ├── diagnostic_tests.blood       # Rule registry, selector parsing, and metadata tests
    ├── verify_tests.blood           # 8 seeded property-based tests (pkg/verify)
    ├── syntax/
    │   ├── token.blood              # TokenKind, Keyword, Token, TokenRange, DelimDepth, Comment, LexResult
    │   ├── token_scan.blood         # Shared delimiter, dotted-path, generic, provide, and const helpers
    │   ├── lexer.blood              # Single-pass Blood lexer (tokens, byte/line/col spans, comments)
    │   ├── ast.blood                # FileAst, Item, FnItem, TestItem, DeclItem, Attr, Param, Visibility
    │   ├── parser.blood             # Error-resilient structural parser
    │   ├── local_types.blood        # Intra-function fail-closed local type tracker
    │   └── *_tests.blood            # lexer_tests, parser_tests, local_types_tests
    ├── config/
    │   ├── config.blood             # Layered oneg.toml loader, extend chains (max depth 8), [[boundaries]]
    │   ├── glob.blood               # Iterative DP glob matcher (*, **, ?, basename fallback)
    │   └── *_tests.blood            # config_tests, glob_tests (incl. 3 pkg/verify oracle/law tests)
    ├── engine/
    │   ├── walk.blood               # .blood file discovery (walk + subtree pruning) & git --diff
    │   ├── suppress.blood           # Inline allow(...) / allow-file(...) parser & ON201–ON203 engine
    │   ├── pipeline.blood           # Per-file analysis, cross-file ON103 merge, policy, report state
    │   ├── report.blood             # Deterministic finding sort, Bytes text & pretty JSON formatters
    │   └── *_tests.blood            # walk_tests, suppress_tests, pipeline_tests, report_tests
    └── rules/
        ├── complexity.blood         # ON101–ON102
        ├── duplicates.blood         # ON103 normalized fingerprinting & cross-file grouping
        ├── matchable_if.blood       # ON104
        ├── matchable_or.blood       # ON105
        ├── tmp_paths.blood          # ON204
        ├── verify_calls.blood       # ON205–ON206
        ├── ownership.blood          # ON301–ON304
        ├── effects.blood            # ON401–ON403
        ├── boundaries.blood         # ON501
        ├── concurrency.blood        # ON502–ON503
        └── *_tests.blood            # Sibling positive/negative test suite per rule module
```

### Dependencies (`package.blood`)

| Kind | Package | Purpose |
|---|---|---|
| `deps` | `toml` | Strict parsing of `oneg.toml` configuration layers |
| `deps` | `walk` (`caps: [.Env, .Fs]`, `allow_ffi: true`) | Fast directory traversal honoring `.gitignore` and exclude globs |
| `test_deps` | `verify` | Seeded property-based and oracle-comparison tests (excluded from release builds) |

---

## 3. Parallel Streaming Analysis Pipeline

`oneg check` splits analysis into two phases: a **parallel streaming per-file pass** that immediately discards full ASTs and source text after each file finishes, followed by a **sequential cross-file finalize pass** that guarantees identical output and error ordering regardless of thread scheduling.

```text
CLI (`@derive(cli.Command)` in `src/main.blood`: `check` | `rules` | `explain` | `--completions`)
  │  `main()` provides `{ std.sys.Host, std.tasks.PoolTasks }` + `Process.ignore_sigpipe()`
  ▼
Config Resolver (`src/config/config.blood`)
  │  defaults ─► user fallback (`~/.config/oneg/oneg.toml`) ─► `extend` chain ─► nearest `oneg.toml` ─► CLI overrides
  ▼
File Walker (`src/engine/walk.blood`)
  │  `walk.Walk` (`enter_git = false`) prunes `.git/`, `.blood/`, and safe `exclude` subtrees ─► sorted `.blood` paths
  │  Optional `--diff <ref>`: `git` collects tracked diffs + untracked non-ignored files (full repo still indexed)
  ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Parallel Streaming Per-File Pass (`std.tasks.par_map_dynamic` on `PoolTasks`)                   │
│ Preserves sorted file order; dynamic chunk size = 4 for >= 256 files, 1 otherwise               │
│                                                                                                 │
│   Read UTF-8 source (`Fs.read_text`) ─► Lex + Parse (`FileAst`)                                 │
│     ├─► Extract `ON103` `FnFingerprint`s (always, even for files excluded by `--diff`)          │
│     └─► If included under `--diff`:                                                             │
│           ├─► Parse inline suppressions (`ON201`–`ON202`)                                       │
│           └─► Run per-file rule packs (`ON101`–`ON102`, `ON104`–`ON105`, `ON204`–`ON503`)        │
│     └─► Return lightweight `AnalyzedFile` and drop source text + `FileAst` immediately          │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Sequential Cross-File Finalize Pass (deterministic sorted file order)                           │
│                                                                                                 │
│   1. Unwrap `Vec<Result<AnalyzedFile, CliError>>` in file order (first read/UTF-8 error fails)  │
│   2. Cross-file `ON103` duplicate merge (`find_duplicate_findings`) indexed by file             │
│   3. For each included file:                                                                    │
│        merge `ON103` ─► `apply_config_policy` ─► `apply_suppressions` (`ON203`)                 │
│        ─► `apply_post_suppression_policy` (applies config policy to emitted `ON203`)            │
│   4. `sort_findings`: `warn` before `advice`, then file / start span / end span / code / msg    │
│   5. Compute uncapped `summary` & `ok` (`--strict`), then apply `--max-findings` cap            │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘
  │
  ▼
Formatter (`src/engine/report.blood`) ─► `Stdio.write_out_or_broken_pipe` ─► Exit `0` | `1` | `2`
  • Text: direct `std.bytes.Bytes` builder (`format_text_report`)
  • JSON: `std.json.encode_pretty_into` (`schema_version: 1`, 2-space indent)
```

### Key Pipeline Properties

- **Safe subtree pruning in `walk.blood`:** Before descending into directories, `push_safe_walk_excludes` registers `.git/`, `.blood/`, and provably safe directory patterns from `[files].exclude` with `walk.Options.excludes`: unanchored `**/dir/**` globs always prune `dir/`, and anchored `prefix/**` globs prune `/prefix/` whenever the walk root matches the config root. All other glob patterns are evaluated against normalized file paths after traversal.
- **Bounded memory footprint:** Each worker returns an `AnalyzedFile` containing only `path`, `include`, `findings`, `suppressions`, and `fingerprints`. Raw file text, tokens, comments, and AST items are dropped inside `analyze_file_ast` before the worker moves on to the next file, avoiding whole-repository AST retention.
- **Complete `ON103` under `--diff`:** When `--diff <ref>` is active, unchanged files still undergo lexing, structural parsing, and `ON103` fingerprint extraction so duplicates introduced against unchanged code are detected, while suppression parsing and all per-file rule packs are skipped for excluded files.
- **Deterministic errors and output:** `par_map_dynamic` returns results in the exact order of the sorted input file list. `unwrap_analyzed_file` scans that vector sequentially, so concurrent read or invalid UTF-8 failures always report the first failing path in sorted order. `find_duplicate_findings` groups fingerprints in file/item insertion order, and `sort_findings` imposes a strict total order before applying `--max-findings`.
- **Clean broken-pipe handling:** `main()` calls `std.sys.Process.ignore_sigpipe()` and `write_stdout` writes through `std.sys.Stdio.write_out_or_broken_pipe`. Piping output into `head` or `jq` exits cleanly without crashing on `SIGPIPE`, whereas non-pipe stdout errors (such as a full disk) return `CliError` and exit `2`.

---

## 4. Parsing & Fail-Closed Local Type Tracking

### Lexer & Structural Parser (`src/syntax/`)

`oneg` implements a dedicated single-pass lexer (`lexer.blood`) and error-resilient structural parser (`parser.blood`), backed by shared token-navigation helpers (`token_scan.blood`). Because Blood has no preprocessor, no `/* */` block comments, and explicit braces on blocks, the parser recovers full structural metadata without invoking the compiler:

- **Exact locations:** Every `Token` and `Comment` records byte offsets (`byte_start`, `byte_end`) alongside 1-indexed `Span` coordinates (`start_line`, `start_col`, `end_line`, `end_col`), and `lexer.blood` classifies keywords directly on identifiers (respecting `r#` raw identifiers, doc comments `///`, raw/multiline/byte/interpolated strings).
- **Structural extraction:** `parse_file` extracts the file's `namespace`, leading attributes (`@derive`, `@tag`, `@budget`, etc.), visibility (`Pub`, `Priv`, `Bare`), top-level declarations (`struct`, `enum`, `const`, `type`, `trait`, `service`, `shareable service`, `extern service`, `layer`, `impl`, `bundle`, including `linear` modifiers), `fn` and `test` headers (parameters, return types, `needs`/`fails` clauses, `extern` and `= @intrinsic(...)` forms), member functions inside `impl`/`layer`/`trait`/`service` blocks, and token ranges (`TokenRange`) for item bodies.
- **Error resilience:** Unrecognized or incomplete constructs never abort parsing; the parser skips ahead to the next top-level starter token (`is_top_level_starter`) and continues analyzing subsequent items, so `oneg` works reliably on work-in-progress files that do not yet compile.

The entire syntax frontend in `src/syntax/` is isolated behind `FileAst` (`ast.blood`). All engine stages and rule modules consume only `FileAst` and `Token` streams without depending on lexer or parser internals, leaving a clean swap boundary to adopt `pkg/tree_sitter` once upstream ships a compiled Blood `.bstb` grammar table and pure-Blood external scanner.

### Intra-Function Local Type Tracking (`src/syntax/local_types.blood`)

`collect_local_types` performs a single-pass intra-function scan over a function or test's parameters and body tokens to build a `LocalTypes` map (`Map<str, KnownType>`). It tracks seven variants:

`Str` · `ViewStr` · `Bytes` · `Vec` · `Map` · `Set` · `Unknown`

Type facts are derived from four unambiguous sources:
1. **Parameter annotations** (`infer_type_text`): `str`, `view str`, `Bytes` / `std.bytes.Bytes`, `Vec` / `std.Vec`, `Map` / `OrderedMap` / `SecureMap` (and `std.*` forms), and `Set` / `std.Set` (stripping generic arguments).
2. **Explicit `let` annotations:** `let x: Type = ...`.
3. **String literals:** Plain/raw/multiline/interpolated `StrLit` initializers (excluding `b"..."` byte strings) map to `Str`.
4. **Unambiguous `std` constructors and chains:**
   - Constructors: `Bytes.{new,with_capacity,zeroed}`, `Vec.{new,with_capacity}`, `{Map,OrderedMap,SecureMap}.new`, `Set.new` (bare or `std.`-qualified).
   - Method chains ending in `.read_text(...)`, `.to_str()`, or `.trim()` (excluding chains prefixed by `try` or containing top-level binary/comparison/`is` operators).

**Fail-closed shadowing rules:** Whenever a local name is rebound with a conflicting `KnownType` — or shadowed by a destructuring `let`, `for x in ...`, `loop (x = ...)`, `is Variant(x)` pattern, or `{ x => ... }` closure parameter — its entry is poisoned to `Unknown`.

- `ON301` (`unannotated_str_slice`) fires only when the sliced receiver is known to be `Str` or `ViewStr`.
- `ON303` (`str_clear_in_pure`) fires on `.clear()` only when the receiver is known to be `Str` (never on `Bytes`, `Vec`, or `Unknown`), plus explicit `std.text.clear(...)` calls.
- `ON302` (`clone_on_borrowed_key`) additionally uses `LocalTypes` to exclude non-map receivers (`Str`, `ViewStr`, `Bytes`, and `Vec.remove`) where `.clone()` semantics differ.

---

## 5. Enforced Purity Boundaries & Self-Dogfooding

`oneg` enforces its own architectural layering via `[[boundaries]]` (`ON501`) in [oneg.toml](../oneg.toml). Seven boundary rules forbid referencing `std.sys.Host`, `std.sys.Fs`, `std.sys.Net`, `std.sys.Process`, `std.sys.Stdio`, `std.sys.Env`, `std.sys.Clock`, and `std.os.Libc` across the entire pure core:

| Enforced Pure Surface (`oneg.toml`) | Responsibility |
|---|---|
| `src/rules/*.blood` | All 10 rule packs (`ON101`–`ON503`) |
| `src/syntax/*.blood` | Lexer, parser, AST, token scanner, local type tracker |
| `src/diagnostic.blood` | Rule registry, selectors, and finding types |
| `src/config/glob.blood` | Glob matcher |
| `src/engine/pipeline.blood` | Per-file orchestration, cross-file merge, policy, report state |
| `src/engine/suppress.blood` | Inline suppression parsing and filtering (`ON201`–`ON203`) |
| `src/engine/report.blood` | Finding comparator and text/JSON formatters |

Host capabilities are confined strictly to three outer-shell modules:
- `src/main.blood` — CLI entry, `Fs` file reads, `Env` lookup, `Stdio` output, `Process.ignore_sigpipe()`, and `PoolTasks` parallel dispatch.
- `src/config/config.blood` — `Fs` reading and upward discovery of `oneg.toml` and `extend` chains.
- `src/engine/walk.blood` — `Fs` stat / `walk` directory traversal and `Process` execution of `git` for `--diff`.

Because the core is provably I/O-free, every rule, parser, suppression, policy, and formatter stage is pure, deterministic, and directly testable without mocks.

### Local Verification Gate

`blood-lint.json` enables `{"lexicon": true}` for Blood's lexicon checks. Every change is verified against the full four-step self-dogfooding gate:

```sh
blood check
blood test
blood lint --dead --entry oneg.main
blood build --release -o ./oneg && ./oneg check --strict .
```

`oneg` passes its own `--strict` check with zero warnings, zero advice findings, and zero unexplained suppressions.

---

## 6. Testing & Determinism

The test suite contains **312 tests** across 22 sibling `*_tests.blood` modules co-located with the code they test:

- **Pure in-memory end-to-end CLI tests (`src/cli_tests.blood`):** Exercise `run_cli` and `dispatch_cli` end-to-end with zero host filesystem or process side effects by providing Blood's in-memory effect layers:
  - `std.sys.MemFs`, `std.sys.Env.Test`, `std.sys.Process.Test`
  - `std.sys.Stdio.Capture` (capturing stdout/stderr for text and JSON assertions)
  - `std.sys.Stdio.BrokenPipe` (verifying clean exit on broken stdout pipes)
  - `std.sys.Stdio.Full` (verifying `CliError` on non-pipe stdout write failures)
  - `std.tasks.Tasks.Deterministic` (deterministic single-threaded task execution)
- **Native `PoolTasks` concurrency parity & error-order tests (`src/cli_tests.blood`):**
  - Runs a 20-file multi-rule fixture (`ON103`, `ON104`, `ON203`, `ON303`, `ON304`, plus active suppressions) under both `Tasks.Deterministic` and native multi-threaded `PoolTasks`, asserting byte-for-byte identical JSON reports and exit codes.
  - Runs invalid UTF-8 files (`a_bad.blood` and `z_bad.blood`) under `PoolTasks` to verify that the sequential unwrap pass deterministically reports the earliest failing file in sorted path order.
- **Glob reference oracle tests (`src/config/glob_tests.blood`):** Compares the iterative DP implementation (`glob_matches`) against an independent recursive memoized reference oracle (`ref_glob_matches`) using `verify.compare`, alongside unit tests and algebraic laws for `./` normalization, reflexivity, wildcard/slash scoping, and basename fallback.
- **Syntax, local-type, and `@budget(max_heap_allocs: 0)` parser checks (`src/syntax/*_tests.blood`):** Golden tests covering Blood `0.0.25` constructs, attribute parsing including `@budget(max_heap_allocs: 0)` on functions and tests, malformed-input error recovery, and fail-closed `local_types` inference/shadowing cases.
- **Per-rule positive and negative fixture suites (`src/rules/*_tests.blood`):** Every rule (`ON101`–`ON503`) has dedicated positive fixtures (verifying rule code, severity, line/span, and hint) and negative fixtures covering edge cases and exclusions.
- **11 seeded algebraic property-based tests via `pkg/verify`:**
  - **8 tests in `src/verify_tests.blood`** (`verify.property` with `(seed: u64)`):
    1. Lexer totality, UTF-8 char boundaries, exact source-slice fidelity, keyword classification, line counts, and monotonic spans.
    2. `parse_file` and `check_sources` totality, AST body invariants, finding metadata validity, and determinism on randomized Blood token soups.
    3. `format_json_report` lossless round-trip via `std.json.Cursor` across control characters and multi-byte UTF-8.
    4. `sort_findings` total-order axioms (reflexivity, antisymmetry, transitivity), `warn`-before-`advice` partitioning, permutation preservation, and idempotence.
    5. `build_report_state` severity accounting, `--max-findings` truncation, and `--strict` pass/fail semantics.
    6. `apply_suppressions` model equivalence, meta-rule (`ON201`–`ON203`) immunity, and `ON203` unused-selector reporting.
    7. `apply_config_policy` precedence (`cli_deny` > `allow`/`per-file-ignores` > `deny`), `root_dir` relativization, monotonicity, and idempotence.
    8. `ON103` fingerprint alpha-equivalence under identifier/literal renaming, contrast sensitivity on match-pattern literals and method names, and duplicate-group symmetry.
  - **3 tests in `src/config/glob_tests.blood`**: the `verify.compare` oracle test plus 2 `verify.property` algebraic-law tests.
