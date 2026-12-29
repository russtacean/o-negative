# Rule Reference

`oneg` ships **21 built-in rules** across five groups (`ON1xx`–`ON5xx`), targeting structural rot, test integrity, Blood zero-RC and visibility traps, capability hygiene, architectural boundaries, and concurrency safety.

`oneg` complements the built-in Blood toolchain without duplicating it:

- **`blood lint`** owns compiler-backed semantic, type-, and ownership-aware checks (`needless_clone`, `unused_fails`, `unmarked_copy`, `bool_param_flag`, `silent_catch`, `assertless_test`, `unwired_export`, `remove_front_in_loop`, `--dead`, and `lexicon`).
- **`blood rewrite`** owns mechanical syntax migrations.
- **`oneg`** owns fast, standalone structural, architectural, effect-hygiene, zero-RC, concurrency, and test-integrity checks.

> **Severities:** `warn` findings cause `oneg check` to exit `1`. `advice` findings exit `0` unless `--strict` is passed or the rule/group is promoted via `[rules].deny` or `--deny`. See [Configuration](configuration.md) for rule selectors, thresholds, `[per-file-ignores]`, and `[[boundaries]]`, and [Architecture](architecture.md) for how parsing, local type tracking, and cross-file indexing work.

### Offline CLI Inspection

Every rule's metadata, rationale, and examples are compiled into the binary:

```sh
oneg rules                 # List all 21 rules with severity and summary
oneg rules --json          # Machine-readable catalog (schema_version: 1)
oneg explain ON101         # Detailed rationale, Bad/Good examples, and suppression syntax
oneg explain deep_nesting  # Accepts either code (ON102) or slug (deep_nesting)
```

---

## Summary of Rules

| Code | Slug | Group | Default | Summary |
|---|---|---|---|---|
| [`ON101`](#on101--cognitive_complexity) | `cognitive_complexity` | `ON1xx` | `warn` | Function or test exceeds the cognitive complexity threshold (`> 20`) |
| [`ON102`](#on102--deep_nesting) | `deep_nesting` | `ON1xx` | `warn` | Control-flow nesting depth exceeds the configured threshold (`> 5`) |
| [`ON103`](#on103--duplicate_function_body) | `duplicate_function_body` | `ON1xx` | `warn` | Two functions share an identical normalized body across the project (`>= 40` tokens) |
| [`ON104`](#on104--matchable_if_chain) | `matchable_if_chain` | `ON1xx` | `warn` | Long `if`/`else if` or early-return chain compares one value against constants (`>= 4`) |
| [`ON105`](#on105--matchable_or_chain) | `matchable_or_chain` | `ON1xx` | `advice` | Long `\|\|` chain compares one value against five or more constants (`>= 5`) |
| [`ON201`](#on201--suppression_without_reason) | `suppression_without_reason` | `ON2xx` | `warn` | Inline suppression is missing a `-- <reason>` explanation |
| [`ON202`](#on202--blanket_suppression) | `blanket_suppression` | `ON2xx` | `warn` | Blanket suppression disables all rules without naming codes or groups |
| [`ON203`](#on203--unused_suppression) | `unused_suppression` | `ON2xx` | `warn` | Inline suppression matches zero findings |
| [`ON204`](#on204--hardcoded_tmp_path) | `hardcoded_tmp_path` | `ON2xx` | `warn` | Test uses a hardcoded `/tmp/...` path literal with a host filesystem provider |
| [`ON205`](#on205--unasserted_verify_call) | `unasserted_verify_call` | `ON2xx` | `warn` | Verification call result is discarded without asserting its verdict |
| [`ON206`](#on206--wall_clock_sleep_in_test) | `wall_clock_sleep_in_test` | `ON2xx` | `advice` | Test calls `std.tasks.sleep` without `Tasks.Deterministic` |
| [`ON301`](#on301--unannotated_str_slice) | `unannotated_str_slice` | `ON3xx` | `warn` | String slice binding omits `: view str` annotation |
| [`ON302`](#on302--clone_on_borrowed_key) | `clone_on_borrowed_key` | `ON3xx` | `warn` | Unnecessary `.clone()` passed to a key-borrowing collection method |
| [`ON303`](#on303--str_clear_in_pure) | `str_clear_in_pure` | `ON3xx` | `advice` | Calling `.clear()` on a `str` demotes reachable tests out of `Pure` |
| [`ON304`](#on304--bare_item_visibility) | `bare_item_visibility` | `ON3xx` | `warn` | Top-level item omits explicit `pub` or `priv` visibility |
| [`ON401`](#on401--broad_host_effect) | `broad_host_effect` | `ON4xx` | `warn` | Non-`main` function requests the broad `std.sys.Host` capability bundle |
| [`ON402`](#on402--raw_libc_effect) | `raw_libc_effect` | `ON4xx` | `advice` | Non-FFI function depends on raw `std.os.Libc` |
| [`ON403`](#on403--live_layer_in_test) | `live_layer_in_test` | `ON4xx` | `advice` | Unit test wires `std.sys.Host` or a `*.Live` layer |
| [`ON501`](#on501--boundary_violation) | `boundary_violation` | `ON5xx` | `warn` | File references a symbol forbidden by an architectural boundary rule |
| [`ON502`](#on502--blocking_in_lock) | `blocking_in_lock` | `ON5xx` | `warn` | Blocking sleep, channel, or I/O call inside a mutex lock |
| [`ON503`](#on503--blocking_in_defer) | `blocking_in_defer` | `ON5xx` | `warn` | Blocking channel or network call inside `defer` or `errdefer` |

---

## ON1xx — Structural Rot

### ON101 — `cognitive_complexity`

- **Default severity:** `warn`
- **Threshold:** `> 20` — configurable via `[thresholds].cognitive_complexity` in `oneg.toml` or `--max-complexity <N>` on the CLI.

**What it catches & why it matters**
Scores every `fn` and `test` body using G. Ann Campbell cognitive complexity: `+1 + nesting` for `if`, `match`, `for`, `while`, `loop`, and `catch`; `+1` for `else` / `else if` (including `let ... else`); `+1` for each switch in boolean operator sequences (`&&` ↔ `||`); and `+1` (counted once per function) for direct recursion (`f(...)`, `self.f(...)`, or `Owner.f(...)`). High cognitive complexity signals control flow that is difficult to trace and maintain; the diagnostic hint points to the highest-scoring branch line.

**Exclusions**
- `provide { ... } { ... }` and `try { ... }` wrappers do not add complexity or increment nesting depth.
- Boolean operators inside `assert` expressions do not add boolean-switch increments.
- `for`/`if` clauses inside list comprehensions (`[... for x in xs if ...]`) do not push a nesting level.

**Bad**
```blood
pub fn check(a: bool, b: bool, xs: Vec<u64>) -> u64 {
    if a {
        for x in xs {
            if b && x > 0 || x == 42 { return x }
        }
    }
    0
}
```

**Good**
```blood
pub fn check(a: bool, b: bool, xs: Vec<u64>) -> u64 {
    if !a { return 0 }
    find_matching(b, xs)
}
```

---

### ON102 — `deep_nesting`

- **Default severity:** `warn`
- **Threshold:** `> 5` — configurable via `[thresholds].nesting_depth` in `oneg.toml`.

**What it catches & why it matters**
Measures maximum control-flow nesting depth (`if`, `else`/`else if`, `match`, `for`, `while`, `loop`, and `catch`) inside each `fn` and `test` body. Deeply nested blocks obscure the happy path; flatten them with early returns, `let ... else` guard clauses, or extracted helpers. The hint identifies the deepest nested line.

**Exclusions**
- `provide { ... } { ... }` and `try { ... }` wrappers are excluded from nesting depth.
- Neutral `{ ... }` blocks, struct literals in conditions, and comprehension `for`/`if` inside `[...]` do not increment nesting depth.

**Bad**
```blood
pub fn process(a: bool, b: bool, c: bool, xs: Vec<Option<u64>>) {
    if a {
        if b {
            for item in xs {
                match item {
                    .Some(v) => {
                        if c {
                            if v > 0 { handle(v) }
                        }
                    }
                    .None => ()
                }
            }
        }
    }
}
```

**Good**
```blood
pub fn process(a: bool, b: bool, c: bool, xs: Vec<Option<u64>>) {
    if !a || !b || !c { return }
    for item in xs {
        handle_item(item)
    }
}
```

---

### ON103 — `duplicate_function_body`

- **Default severity:** `warn`
- **Threshold:** `>= 40` normalized tokens — configurable via `[thresholds].duplicate_tokens` in `oneg.toml`.

**What it catches & why it matters**
Detects copy-pasted function bodies across the entire indexed project (including against unchanged files when running with `--diff`). Each eligible function body is normalized into a canonical token fingerprint by alpha-renaming local identifiers and normalizing non-pattern literals, while preserving keywords, primitive types, uppercase type/variant names, call targets, dotted member accesses, struct field names, match-pattern literals, and array repeat lengths (`[val; N]`). Duplicate bodies diverge over time and multiply bug-fix effort.

**Exclusions**
- Excludes `test` blocks (only `fn` items are indexed).
- Excludes short bodies: requires at least `5` lines, or at least `6` lines for `@export` and `@c_fn` wrappers so short FFI shims are skipped.
- Excludes pure constant/palette struct literal bodies containing no logic operators or control-flow keywords.
- Requires at least `20` semantic tokens (excluding punctuation, literals, and struct field names) accounting for `>= 50%` of non-punctuation tokens.
- Includes parameter count and any `simd<...>` parameter/return types in the fingerprint key, so distinct `simd<...>` specializations are not flagged as duplicates.
- Scopes functions in `*_tests.blood` files to their parent directory, avoiding false matches across independent test helpers in separate directories.

**Bad**
```blood
pub fn parse_a(s: str) -> u64 { ... }
pub fn parse_b(s: str) -> u64 { ... }
```

**Good**
```blood
priv fn parse_common(s: str, tag: str) -> u64 { ... }
pub fn parse_a(s: str) -> u64 { parse_common(s, "a") }
pub fn parse_b(s: str) -> u64 { parse_common(s, "b") }
```

---

### ON104 — `matchable_if_chain`

- **Default severity:** `warn`
- **Threshold:** `>= 4` branches (fixed).

**What it catches & why it matters**
Flags flat `if`/`else if` chains or sequential early-exit `if` ladders (branches exiting unconditionally via `return`, `break`, `continue`, or `fail`) that compare the same pure scrutinee (`x` or `x.field`) against 4 or more matchable constants (including `||` alternatives on the same scrutinee and trailing `&&` guard clauses). Long flat equality chains evade `ON101`, obscure dispatch tables, and forfeit `match` exhaustiveness checking and switch lowering.

**Exclusions**
- Requires a pure local or dotted-field scrutinee (`ident` or `ident.field1.field2`); excludes side-effecting function/method calls, indexing, and generics.
- Accepts only `match`-compatible constants: plain/multiline/raw strings, chars, integers (including negative ints), `true`/`false`, `.Variant` shorthands, and qualified UpperCamel unit variants (`Enum.Variant`).
- Excludes float literals, interpolated strings (`"$x"`, `"${e}"`), byte strings (`b"..."`), `ALL_CAPS` constants, payload-carrying variant constructors, negated (`!`) conditions, and `is` pattern checks.

**Bad**
```blood
if kind == "warn" {
    handle_warn()
} else if kind == "advice" {
    handle_advice()
} else if kind == "error" {
    handle_error()
} else if kind == "off" {
    handle_off()
}
```

**Good**
```blood
match kind {
    "warn" => handle_warn()
    "advice" => handle_advice()
    "error" => handle_error()
    "off" => handle_off()
    _ => ()
}
```

---

### ON105 — `matchable_or_chain`

- **Default severity:** `advice`
- **Threshold:** `>= 5` comparisons (fixed).

**What it catches & why it matters**
Flags chained `x == C1 || x == C2 || ...` expressions comparing the same pure scrutinee against 5 or more matchable constants. Writing `x is C1 | C2 | ...` or `match x { C1 | C2 | ... => true, _ => false }` removes repetition and makes membership checks easier to scan.

**Exclusions**
- Uses the same pure-scrutinee and matchable-constant rules as `ON104`: excludes floats, interpolated strings, byte strings (`b"..."`), `ALL_CAPS` constants, variant constructors, `is` patterns, and side-effecting calls/indexing.
- Excludes `||` chains bound directly to surrounding higher-precedence or adjacent operators (such as `&&`, `==`, `?`, or ranges) where rewriting only the chain would alter precedence.

**Bad**
```blood
if k == .Plus || k == .Minus || k == .Star || k == .Slash || k == .Percent {
    handle_arith()
}
```

**Good**
```blood
if k is .Plus | .Minus | .Star | .Slash | .Percent {
    handle_arith()
}
```

---

## ON2xx — Anti-Gaming & Test Integrity

### ON201 — `suppression_without_reason`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags any `// oneg: allow(...)` or `// oneg: allow-file(...)` comment that omits a non-empty `-- <reason>` explanation. Requiring an explicit rationale keeps suppressions auditable and makes stale waivers easy to identify during review.

**Exclusions**
- Inspects regular `//` comments only (`///` doc comments are ignored).
- Meta-rule: cannot be silenced via inline `// oneg: allow(...)` directives.

**Bad**
```blood
// oneg: allow(ON101)
pub fn dispatch() { ... }
```

**Good**
```blood
// oneg: allow(ON101) -- flat parser dispatch table
pub fn dispatch() { ... }
```

---

### ON202 — `blanket_suppression`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags unscoped or malformed suppression directives — `// oneg: allow` or `// oneg: allow-file` without a parenthesized selector list, empty `()`, unclosed `(`, or wildcard `allow(*)`. Blanket suppressions would hide unrelated future regressions, so `oneg` refuses to apply them and emits `ON202`.

**Exclusions**
- Inspects regular `//` comments only (`///` doc comments are ignored).
- Meta-rule: cannot be silenced via inline `// oneg: allow(...)` directives.

**Bad**
```blood
// oneg: allow(*) -- skip lints
pub fn f() { ... }
```

**Good**
```blood
// oneg: allow(ON101) -- generated state machine
pub fn f() { ... }
```

---

### ON203 — `unused_suppression`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags every rule selector inside `// oneg: allow(...)` or `// oneg: allow-file(...)` that matches zero findings on its target line (or file for `allow-file`), including unknown or misspelled selectors. Removing stale suppressions prevents future regressions from being silently masked.

**Exclusions**
- Meta-rule: cannot be silenced via inline `// oneg: allow(...)` directives (policy overrides must come from `oneg.toml` or CLI flags).
- Evaluated after config `[rules].allow` and `[per-file-ignores]`, so an inline suppression for a rule already disabled in `oneg.toml` is reported as unused.

**Bad**
```blood
// oneg: allow(ON101) -- old complexity waiver
pub fn tiny() -> u64 { 1 }
```

**Good**
```blood
pub fn tiny() -> u64 { 1 }
```

---

### ON204 — `hardcoded_tmp_path`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags string literals starting with `"/tmp/"` inside `test` blocks when a host filesystem provider is active. Hardcoded `/tmp/` paths race across parallel test runs and leak state across invocations; allocate an isolated directory with `std.r#test.TempDir.with_prefix(...)` and clean it up via `defer`.

**Exclusions**
- Only fires inside `test` blocks within an active host-FS `provide` scope (`Host`, `SystemFs`, `FsSys`, or `Libc`) that is not shadowed or co-provided with a mock-FS layer (`MemFs`, `SimFs`, `DenyAllFs`, or `Empty`). Pure tests and `MemFs`-backed tests are excluded.
- Excludes byte strings (`b"/tmp/..."`).
- Excludes dot-segment path-normalization fixtures (`"/tmp/."`, `"/tmp/.."`, or literals containing `"/../"` or `"/./"`).
- Excludes inspection and assertion comparisons (`==`, `!=`, `.starts_with(...)`, `.ends_with(...)`, `.contains(...)`, and `io_of(...)`).

**Bad**
```blood
test "writes file" {
    provide { std.sys.Host } {
        let p = "/tmp/oneg_test.txt"
        std.sys.write_text(p, "ok")?
    }
}
```

**Good**
```blood
test "writes file" {
    provide { std.sys.Host } {
        let dir = std.r#test.TempDir.with_prefix("oneg")?
        defer std.r#test.TempDir.close_quiet(move dir)
    }
}
```

---

### ON205 — `unasserted_verify_call`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags `verify.simulate(...)`, `verify.campaign(...)`, and `.try_explore(...)`, `.try_liveness(...)`, `.try_conform(...)`, or `.try_linearizable(...)` calls inside `test` blocks when their return value is discarded (bare expression or bound to `_`) without checking the verdict. Unasserted verification runs let failing models pass silently.

**Exclusions**
- Only runs inside `test` blocks.
- Excludes results (chained directly or via a named `let` binding) that are checked with `.assert_ok()`, `.assert_proved()`, `.assert_violated()`, `.assert_caught()`, passed to an `assert_*` / `verify.breaks` / `verify.assert_all_break` / `format_proof` / `render_statechart` call, nested inside a call argument or list literal, or consumed by `assert`, `let assert`, `match`, or `if ... is`.

**Bad**
```blood
test "model holds" {
    let _ = verify.simulate(cfg)
}
```

**Good**
```blood
test "model holds" {
    verify.simulate(cfg).assert_ok()
}
```

---

### ON206 — `wall_clock_sleep_in_test`

- **Default severity:** `advice`

**What it catches & why it matters**
Flags calls to `std.tasks.sleep(...)` inside `test` blocks that are not enclosed by `provide { ... Tasks.Deterministic ... } { ... }`. Real wall-clock sleeps slow down test suites and cause timing-sensitive flakiness.

**Exclusions**
- Only runs inside `test` blocks.
- Excludes tests tagged with `@tag("integration")`.
- Excludes calls inside a `provide` block supplying `Tasks.Deterministic` (e.g., `std.tasks.Tasks.Deterministic`).

**Bad**
```blood
test "retries" {
    std.tasks.sleep(100)
}
```

**Good**
```blood
test "retries" {
    provide { std.tasks.Tasks.Deterministic } {
        std.tasks.sleep(100)
    }
}
```

---

## ON3xx — Zero-RC & Visibility Traps

### ON301 — `unannotated_str_slice`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags unannotated `let name = s[a..b]` (and `[a..]`, `[..b]`, `[a..=b]`) bindings when `s` is statically known to be `str` or `view str`. Without an explicit `: view str` annotation, slicing a `str` produces an owned `str` and allocates on the heap whenever the slice exceeds 23 bytes.

**Exclusions / fail-closed behavior**
- **Fail-closed on `Unknown` local types:** fires only when intra-function local type tracking proves the base identifier is `Str` or `ViewStr` (via parameter annotations, `let` annotations, non-byte string literals, `.read_text()`, `.to_str()`, or `.trim()`). Unknown expressions, conflicting rebindings, destructuring lets, and `for`/`loop`/`is`/closure binders resolve to `Unknown` and never fire.
- Excludes single-index reads (`s[i]` without `..`/`..=`), annotated bindings (`let tail: view str = s[a..b]`), and chained calls such as `let n = s[a..b].len()`.

**Bad**
```blood
let tail = s[a..b]
```

**Good**
```blood
let tail: view str = s[a..b]
```

---

### ON302 — `clone_on_borrowed_key`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags passing a `.clone()` argument to key-borrowing lookup and removal methods: `.contains`, `.contains_str`, `.remove`, `.shift_remove`, `.get`, `.lookup`, `.get_view`, and `.get_cloned`. Because these methods borrow their key parameter, cloning allocates unnecessarily.

**Exclusions**
- Only checks single-argument calls.
- Excludes type-qualified static calls (uppercase receivers such as `Config.get(...)`).
- Excludes receivers statically tracked as `str`, `view str`, or `Bytes`, and excludes `Vec.remove(...)` (which takes a `u64` index).

**Bad**
```blood
if seen.contains(key.clone()) { return }
```

**Good**
```blood
if seen.contains(key) { return }
```

---

### ON303 — `str_clear_in_pure`

- **Default severity:** `advice`

**What it catches & why it matters**
Flags calling `s.clear()` on a local known to be `str`, as well as explicit `std.text.clear(...)` calls. `std.text.clear` marks callers as host-effectful and demotes reachable `Pure` tests to uncacheable `HostEffectful`. Reassign `s = ""` or accumulate in `std.bytes.Bytes` (whose `.clear()` stays pure) instead.

**Exclusions / fail-closed behavior**
- **Fail-closed on `Unknown` local types:** `x.clear()` only fires when intra-function local type tracking proves `x` is `Str`. Never fires on `Bytes`, `Vec`, `Map`, `Set`, or `Unknown` receivers.
- Always flags direct qualified `std.text.clear(...)` calls.

**Bad**
```blood
let buf: str = "abc"
buf.clear()
```

**Good**
```blood
let buf: str = "abc"
buf = ""
```

---

### ON304 — `bare_item_visibility`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags top-level `fn`, `struct`, `enum`, `const`, `type`, `trait`, `service`, and `bundle` declarations that omit both `pub` and `priv`. Bare top-level declarations are currently public and will flip under future visibility rules; mark exports `pub` and internal items `priv`.

**Exclusions**
- Excludes methods inside `impl`, `trait`, and `service` blocks.
- Excludes `test`, `impl`, `layer`, and `extern service` declarations.

**Bad**
```blood
fn helper(x: u64) -> u64 { x + 1 }
```

**Good**
```blood
priv fn helper(x: u64) -> u64 { x + 1 }
```

---

## ON4xx — Effect & Capability Hygiene

### ON401 — `broad_host_effect`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags non-`main` functions declaring `needs { std.sys.Host }` (or `Host` inside `std.sys*` namespaces, or `sys.Host` inside `std`). Requesting the entire `Host` bundle violates least-privilege capabilities and forces every caller and test to wire all host services; request only the specific services needed (`std.sys.Fs`, `std.sys.Clock`, `std.sys.Stdio`, `std.sys.Env`, etc.).

**Exclusions**
- Excludes `main` and companion `*.main` entry points.
- Does not apply to `test` blocks (see [`ON403`](#on403--live_layer_in_test)).

**Bad**
```blood
pub fn load(p: str) -> str needs { std.sys.Host } fails { std.sys.IoError, std.Malformed } {
    std.sys.Fs.read_text(p)?
}
```

**Good**
```blood
pub fn load(p: str) -> str needs { std.sys.Fs } fails { std.sys.IoError, std.Malformed } {
    std.sys.Fs.read_text(p)?
}
```

---

### ON402 — `raw_libc_effect`

- **Default severity:** `advice`

**What it catches & why it matters**
Flags non-FFI functions declaring `needs { std.os.Libc }` (or `Libc` inside `std.os*` namespaces). `std.os.Libc` sits outside `Host` and cannot be mocked in tests; prefer `std.sys.Stdio`, `std.sys.Fs`, `std.sys.Env`, or returning `u8` from `main`.

**Exclusions**
- Excludes `extern` functions and functions annotated with `@extern`, `@c_fn`, or `@export`.

**Bad**
```blood
pub fn greet() needs { std.os.Libc } fails { std.os.Errno } {
    std.os.print("hi")?
}
```

**Good**
```blood
pub fn greet() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("hi")?
}
```

---

### ON403 — `live_layer_in_test`

- **Default severity:** `advice`

**What it catches & why it matters**
Flags `provide { std.sys.Host }` or `provide { ... *.Live ... }` inside `test` blocks. Providing live OS layers demotes tests to non-deterministic, uncacheable `HostEffectful`; wire deterministic test layers (`MemFs`, `Clock.Fixed` / `Clock.Test`, `Env.Test`, `Stdio.Capture`, or `Tasks.Deterministic`) instead.

**Exclusions**
- Only runs inside `test` blocks.
- Excludes tests tagged with `@tag("integration")`.

**Bad**
```blood
test "reads config" {
    provide { std.sys.Host } { ... }
}
```

**Good**
```blood
test "reads config" {
    provide { std.sys.MemFs } { ... }
}
```

---

## ON5xx — Architectural Boundaries & Concurrency Safety

### ON501 — `boundary_violation`

- **Default severity:** `warn`
- **Configuration:** Defined by `[[boundaries]]` entries (`from`, `forbid`, `reason`) in `oneg.toml` (see [Configuration](configuration.md)). Produces no findings unless a `[[boundaries]]` rule matches the file.

**What it catches & why it matters**
Flags any qualified dotted symbol reference inside a file matching a `[[boundaries]]` `from` glob that matches a `forbid` entry, reporting the configured `reason` as the hint. Exact entries (e.g., `"std.sys.Fs"`) forbid that symbol and all members beneath it (`"std.sys.Fs.read_text"`); prefix wildcards ending in `".*"` (e.g., `"sql.*"`) forbid any descendant under that prefix.

**Exclusions**
- Ignores the file's `namespace ...` declaration.
- Ignores dotted chains whose root identifier is a bound parameter or local variable in the enclosing `fn`/`test` body (so local field or method accesses do not collide with package prefixes).

**Configuration (`oneg.toml`)**
```toml
[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

**Bad**
```blood
// in src/domain/order.blood
pub fn load_order(p: str) -> str needs { std.sys.Fs } fails { std.sys.IoError, std.Malformed } {
    std.sys.Fs.read_text(p)?
}
```

**Good**
```blood
// in src/domain/order.blood — pass already-read text from the I/O layer
pub fn parse_order(raw: str) -> Order fails { OrderError } {
    ...
}
```

---

### ON502 — `blocking_in_lock`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags blocking calls — `std.tasks.sleep(...)`, `Channel.send(...)` / `Channel.recv(...)`, `.send(...)` / `.recv(...)`, `std.sys.write_text(...)`, `std.sys.Net.*(...)`, and `std.sys.Fs.*(...)` — inside a mutex lock closure (`Mutex.with`, `*.with_mutex`, or `*.with` taking a parameterized closure). Holding a mutex across sleep, channel waits, or I/O risks deadlocks and severe lock contention; copy or snapshot what you need, release the lock, then perform blocking work.

**Exclusions**
- Only flags call sites (followed by `(` after optional generics) directly inside the lock closure; does not trace transitively into separate helper functions.
- For generic `.with` calls (other than `Mutex.with` or `.with_mutex`), requires a parameterized closure (`{ state => ... }`) so non-lock builder methods named `.with(...)` are not falsely matched.

**Bad**
```blood
shared.with_mutex { state =>
    std.tasks.sleep(10)
}
```

**Good**
```blood
let snap = shared.with_mutex { state => state.snapshot() }
std.tasks.sleep(10)
```

---

### ON503 — `blocking_in_defer`

- **Default severity:** `warn`

**What it catches & why it matters**
Flags blocking channel or network calls — `Channel.send(...)` / `Channel.recv(...)`, `.send(...)` / `.recv(...)`, and `std.sys.Net.*(...)` — inside `defer` or `errdefer` statements or blocks. Cancellation does not wake socket or channel waits inside `defer`/`errdefer`, which can hang shutdown indefinitely. Close handles non-blockingly, use `try_send`/`try_recv`, or flush before exiting.

**Exclusions**
- Excludes non-blocking cleanup and try operations under `std.sys.Net.*` ending in `.close`, `.close_quiet`, `.release`, `.try_send`, or `.try_recv`, as well as `.try_send(...)` / `.try_recv(...)` method calls.
- Does not flag filesystem cleanup calls (such as `defer std.r#test.TempDir.close_quiet(move dir)`).

**Bad**
```blood
defer chan.send(done)
```

**Good**
```blood
defer {
    let _ = chan.try_send(done)
}
```

---

## See Also

- [README](../README.md) — installation, quickstart, CLI usage, and exit codes
- [Configuration](configuration.md) — `oneg.toml` schema, `extend` inheritance, thresholds, `[per-file-ignores]`, inline suppressions, and `[[boundaries]]`
- [Architecture](architecture.md) — syntax pipeline, intra-function fail-closed local type tracking, and cross-file indexing
