# Design principles

`oneg` is a standalone companion linter for Blood `0.0.25+`. Five design decisions shape what it checks and how it runs.

## Complementing blood lint and blood rewrite

`oneg` does not duplicate checks that already live in the Blood toolchain. `blood lint` has full type, ownership, and effect resolution from the compiler, so semantic checks such as `needless_clone`, `unused_fails`, `unmarked_copy`, `silent_catch`, `assertless_test`, and `--dead` belong there. `blood rewrite` handles mechanical syntax upgrades.

`oneg` covers the remaining code-health surface: structural complexity and cross-file duplication (`ON1xx`), suppression hygiene and test integrity (`ON2xx`), zero-RC allocation and visibility traps (`ON3xx`), capability scope (`ON4xx`), and architectural boundaries and blocking calls (`ON5xx`). See [oneg and blood lint](oneg-and-blood-lint.md) for the exact split.

## Fail-closed on unknown types

Without a full typechecker, guessing the type of a variable produces false positives that teach developers to ignore linter output. Every `oneg` rule that depends on a variable's type fails closed to `Unknown` whenever the type cannot be established locally within the enclosing function or test.

For example, [`ON301`](../rules/ON301.md) reports an unannotated `let sub = s[a..b]` slice only when `s` is proven to be `str` or `view str`, never on `Vec`, `Bytes`, or an unknown expression. [`ON303`](../rules/ON303.md) reports `x.clear()` only when `x` is proven to be `str`. A missed finding on an opaque helper return value is preferable to a spurious warning on `Vec.clear()`. See [Local type tracking](how-it-works.md#local-type-tracking).

## Pre-typecheck analysis

`oneg` ships its own Blood lexer and structural parser rather than invoking the compiler front end. Each file is lexed into tokens and comments, then parsed into top-level functions, tests, and declarations (`FileAst`).

Running pre-typecheck has two practical effects:

- `oneg` works on files mid-edit, even while a package has type errors or unresolved imports elsewhere.
- When the structural parser encounters an unexpected top-level token sequence, it recovers to the next top-level item starter and continues analyzing the rest of the file. Syntax errors themselves remain the job of `blood check`.

## Configuration in oneg.toml

`oneg` reads `oneg.toml` (or `.oneg.toml`) instead of adding keys to `package.blood` or `workspace.blood`. Blood package and workspace manifests are typed Blood structs (`Package { ... }`, `Workspace { ... }`) with closed field sets that reject unknown keys. The Blood toolchain follows the same separation: `blood lint` keeps its own settings in `blood-lint.json`.

Using a dedicated TOML file also lets `oneg` validate every key strictly and fail closed with exit code `2` on typos, unknown rule selectors, or invalid boundary definitions. See [Configuration](../configuration.md).

## Read-only diagnostics

`oneg` never modifies source files. Every finding prints a location, explanation, and `hint:` describing the change to make, and leaves edits to the developer or caller.

Most `oneg` rules diagnose design or structural choices that have no single safe mechanical edit: splitting a complex function ([`ON101`](../rules/ON101.md)), parameterizing duplicated logic ([`ON103`](../rules/ON103.md)), decoupling a module from host I/O ([`ON501`](../rules/ON501.md)), or releasing a mutex before blocking ([`ON502`](../rules/ON502.md)). Mechanical source rewrites belong in `blood rewrite`.
