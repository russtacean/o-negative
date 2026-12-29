# o-negative (`oneg`)

**A fast, standalone code-health linter for [Blood](https://blood-lang.org), written in Blood.**

`oneg` complements `blood lint` and `blood rewrite` with a tight, zero-fluff set of 21 high-signal checks covering structural rot, architectural boundaries, effect hygiene, zero-RC traps, concurrency safety, and test integrity — built for CI and AI coding-agent edit loops.

See [DESIGN.md](DESIGN.md) for the full architecture, rule specifications, and validation plan.

---

## Scope

`oneg` avoids duplicating checks already built into the Blood toolchain:

- **`blood lint`** owns semantic, type- and ownership-aware checks (`needless_clone`, `unused_fails`, `unmarked_copy`, `bool_param_flag`, `silent_catch`, `assertless_test`, `unwired_export`, `remove_front_in_loop`, `--dead`, and `lexicon`).
- **`blood rewrite`** owns mechanical syntax migrations.
- **`oneg`** owns:
  - **Structural rot:** cognitive complexity, deep nesting, whole-function duplication, and matchable `if`/`||` chains.
  - **Anti-gaming & test integrity:** mandatory-reason suppressions, hardcoded `/tmp` (in tests with a host-FS provider), unasserted `pkg/verify` calls, and wall-clock sleeps in unit tests.
  - **Zero-RC & visibility traps:** unannotated `str` slices, cloning borrowed keys, `str.clear()` in pure code, and bare top-level visibility.
  - **Effect, boundary & concurrency safety:** `needs { std.sys.Host }`, raw `std.os.Libc`, `*.Live` layers in unit tests, declarative `[[boundaries]]`, and blocking inside locks or `defer`.

---

## CLI Usage

```sh
# Build and install (Blood 0.0.25+)
blood build --release -o ~/.local/bin/oneg

# Check a workspace or directory
oneg check .

# Gate only files/functions changed against main (indexes full repo for cross-file rules)
oneg check --diff main

# Structured JSON output, capped to protect agent context windows
oneg check --json --max-findings 20

# Treat advice-level findings as failures
oneg check --strict

# Inspect rules, examples, or generate shell completions
oneg rules
oneg explain ON101
oneg --completions zsh
```

**Exit codes** (matching `blood lint`):
- `0` — Clean, or `advice`-only findings (unless `--strict`)
- `1` — One or more `warn` findings (or `advice` under `--strict`)
- `2` — Invalid config, CLI usage error, or I/O failure

---

## Configuration (`oneg.toml`)

`oneg` supports layered TOML configuration with `extend` inheritance, `[per-file-ignores]`, rule-group selectors, and declarative `[[boundaries]]`:

```toml
# oneg.toml (workspace root)
[thresholds]
cognitive_complexity = 20
nesting_depth = 5
duplicate_tokens = 40

[rules]
allow = []
deny = []

[files]
exclude = []

[per-file-ignores]
"*_tests.blood" = ["ON304"]
"pkg/generated/*.blood" = ["ON1xx"]

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

Child packages can inherit and selectively override:

```toml
# pkg/parser/oneg.toml
extend = "../../oneg.toml"

[thresholds]
cognitive_complexity = 25   # recursive-descent parser dispatch

[rules]
extend_allow = ["ON102"]
```

Inline suppressions require explicit rule codes **and** a reason:

```blood
// oneg: allow-file(ON103) -- generated state tables

// oneg: allow(ON101) -- flat state-machine dispatch table
priv fn step(state: State, tok: Token) -> State { ... }
```

---

## Rule Groups (21 Rules)

| Group | Focus | Rules |
|---|---|---|
| **`ON1xx`** | Structural rot | `ON101` cognitive complexity, `ON102` deep nesting, `ON103` duplicate function body, `ON104` matchable `if` chain, `ON105` matchable `\|\|` chain (`advice`) |
| **`ON2xx`** | Anti-gaming & test integrity | `ON201`–`ON203` suppression hygiene, `ON204` hardcoded `/tmp` (requires host-FS provider), `ON205` unasserted `verify` call, `ON206` wall-clock `sleep` in unit test |
| **`ON3xx`** | Zero-RC & visibility traps | `ON301` unannotated `let x = s[a..b]` slice, `ON302` clone on borrowed key, `ON303` `str.clear()` in pure code, `ON304` bare visibility |
| **`ON4xx`** | Effect & capability hygiene | `ON401` `needs { std.sys.Host }`, `ON402` raw `std.os.Libc` (`advice`), `ON403` `*.Live` layer in unit tests |
| **`ON5xx`** | Boundaries & concurrency | `ON501` `[[boundaries]]` violation, `ON502` blocking in `Mutex.with`, `ON503` blocking in `defer` |
