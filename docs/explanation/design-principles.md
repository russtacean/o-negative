# Design principles

`oneg` is a standalone companion linter for Blood `0.0.28+`. Five design choices shape what it checks, how it runs, and where its rules come from.

## Complementing blood lint and blood rewrite

`oneg` does not duplicate checks that already live in the Blood toolchain. `blood lint` has full type, ownership, and effect resolution from the compiler, so semantic checks such as `needless_clone`, `unused_fails`, `unmarked_copy`, `silent_catch`, `assertless_test`, and `--dead` belong there. `blood rewrite` handles mechanical syntax upgrades.

`oneg` covers six complementary rule groups:

- **`ON1xx` — Structure & control flow** (`ON101`–`ON105`): cognitive complexity, nesting depth, cross-file duplication, and matchable chains.
- **`ON2xx` — Suppressions & tests** (`ON201`–`ON206`): inline suppression audits and deterministic test checks.
- **`ON3xx` — Ownership & visibility** (`ON301`–`ON304`): borrowed string slices, borrowed collection keys, pure-safe string clearing, and explicit item visibility.
- **`ON4xx` — Effects & capabilities** (`ON401`–`ON407`): narrow service requirements, mockable test layers, `provide` scoping hygiene, effect-row size, and ambient `dbg` calls.
- **`ON5xx` — Boundaries** (`ON501`): declarative `[[boundaries]]` architectural constraints.
- **`ON6xx` — Concurrency** (`ON601`–`ON605`): blocking calls inside mutex locks or `defer`/`errdefer`, nested mutex locks, split atomic RMW sequences, and busy-wait sleep loops.

See [oneg and blood lint](oneg-and-blood-lint.md) for the exact division of responsibility.

## Conservative on unknown types

Without a full typechecker, guessing a variable's type produces false positives that teach developers to ignore linter output. Every type-sensitive rule in `oneg` stays quiet whenever a variable's type cannot be established locally within the enclosing function or test.

For example, [`ON301`](../rules/ON301.md) reports an unannotated `let sub = s[a..b]` slice only when `s` is locally known to be `str` or `view str`, never on `Vec`, `Bytes`, or an unknown expression. [`ON303`](../rules/ON303.md) reports `x.clear()` only when `x` is locally known to be `str`. A missed finding on an opaque helper return value is preferable to a spurious warning on `Vec.clear()`. See [Local type tracking](how-it-works.md#local-type-tracking).

## Pre-typecheck analysis

`oneg` ships its own Blood lexer and structural parser rather than invoking the compiler front end. Running before type checking has two practical consequences:

- `oneg` works on files mid-edit, even while a package has type errors or unresolved imports elsewhere.
- When the parser encounters an unexpected top-level token sequence, it recovers to the next top-level item and continues analyzing the rest of the file. Syntax errors themselves remain the job of `blood check`.

## Dedicated configuration in oneg.toml

`oneg` reads `oneg.toml` (or `.oneg.toml`) instead of adding keys to `package.blood` or `workspace.blood`. Blood package and workspace manifests are typed Blood structs (`Package { ... }`, `Workspace { ... }`) with closed field sets that reject unknown keys. The Blood toolchain follows the same separation: `blood lint` keeps its settings in `blood-lint.json`.

A dedicated TOML file also allows strict schema validation: typos, unknown rule selectors, invalid types, or incomplete boundary entries stop the run immediately with exit code `2`. See [Configuration](../configuration.md).

## Read-only diagnostics

`oneg` never modifies source files. Every finding prints a location, explanation, and `hint:` describing the change to make, leaving edits to the developer.

Most `oneg` rules diagnose design or structural choices that have no single mechanical rewrite: splitting a complex function ([`ON101`](../rules/ON101.md)), parameterizing duplicated logic ([`ON103`](../rules/ON103.md)), decoupling a module from host I/O ([`ON501`](../rules/ON501.md)), or releasing a mutex before blocking ([`ON601`](../rules/ON601.md)). Mechanical source rewrites belong in `blood rewrite`.

## Inspiration and prior art

`oneg`'s rules draw on established ideas from static analysis, capability systems, deterministic testing, and structured concurrency.

### Companion linters and rule craft

The companion-linter model comes from [`simplint`](https://github.com/gaborbernat/simplint): strict non-overlap with the primary linter, required justifications and staleness checks for inline suppressions ([`ON201`](../rules/ON201.md)–[`ON203`](../rules/ON203.md)), cross-file duplicate body detection ([`ON103`](../rules/ON103.md)), and cognitive complexity ([`ON101`](../rules/ON101.md), based on SonarSource's metric for human comprehension rather than raw branch counts). Rule-code organization, configuration ergonomics, and diagnostic phrasing also take cues from [Ruff](https://docs.astral.sh/ruff/) and [Rust Clippy](https://doc.rust-lang.org/clippy/).

### Algebraic effects and capability-based design

In mainstream languages such as Python, Go, or Rust, any function can implicitly open files, talk to the network, or read environment variables; tests then rely on monkey-patching or dependency-injection frameworks to intercept I/O. Blood instead declares side effects in function signatures with `needs { ... }` and binds implementations lexically with `provide { ... }` layers. That model delivers two guarantees: **least authority** (a signature alone proves a parser cannot touch the network) and **deterministic test substitution** (swapping `std.sys.Fs` for `std.sys.MemFs` without changing production code). Those guarantees hold only when functions request narrow capabilities instead of the umbrella `std.sys.Host` bundle ([`ON401`](../rules/ON401.md)), avoid bypassing layers through raw `std.os.Libc` ([`ON402`](../rules/ON402.md)), keep live OS layers out of unit tests and helper functions ([`ON403`](../rules/ON403.md), [`ON404`](../rules/ON404.md)), avoid shadowing or widening sandboxed providers ([`ON405`](../rules/ON405.md)), keep effect rows focused ([`ON406`](../rules/ON406.md)), and route logging through `std.Log` instead of ambient `dbg` ([`ON407`](../rules/ON407.md)). This builds on the principle of least authority in object-capability systems (such as Pony's `AmbientAuth` and WASI capabilities), fine-grained effect rows in Koka, Effekt, and OCaml 5, and layer-based service substitution in ZIO (`ZLayer`).

### Deterministic simulation testing

The test-reliability checks ([`ON204`](../rules/ON204.md)–[`ON206`](../rules/ON206.md)) reflect the deterministic simulation testing approach popularized by FoundationDB and TigerBeetle. Rather than sleeping on a wall clock ([`ON206`](../rules/ON206.md)) or writing to shared `/tmp` paths ([`ON204`](../rules/ON204.md)), tests run against virtual time (`std.tasks.Tasks.Deterministic`) and isolated temporary or in-memory filesystems (`TempDir`, `MemFs`), keeping concurrent schedules reproducible and ensuring that simulation and model-checking verdicts are always asserted ([`ON205`](../rules/ON205.md)).

### Architectural boundaries and structured concurrency

Declarative layering constraints ([`ON501`](../rules/ON501.md)) follow static architecture checkers such as Python's `import-linter` and `tach`, Go's `depguard`, and the JVM's ArchUnit. The concurrency checks follow Rust Clippy's `await_holding_lock`—holding a mutex across blocking I/O, sleep, or channel waits risks deadlock and lock contention ([`ON601`](../rules/ON601.md))—structured-concurrency cancellation rules from Trio, Kotlin coroutines, and Swift concurrency where cleanup handlers like `defer` and `errdefer` must complete without blocking on channels or sockets ([`ON602`](../rules/ON602.md)), lock-order detectors like ThreadSanitizer and Linux lockdep ([`ON603`](../rules/ON603.md)), race detectors warning on non-atomic load-modify-store sequences ([`ON604`](../rules/ON604.md)), and condition-variable guidance against sleep-polling loops ([`ON605`](../rules/ON605.md)).
