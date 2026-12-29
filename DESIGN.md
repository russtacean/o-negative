# o-negative (`oneg`) — Design & Validation Spec

**Repository:** `o-negative`
**Binary / Package / Namespace:** `oneg`
**Config File:** `oneg.toml` (or `.oneg.toml`)
**Target Toolchain:** Blood `0.0.25+` (`toolchain: "0.0.25"` pinned in `package.blood`)
**Implementation Language:** Blood (`std` + first-party `toml` and `walk` packages)

---

## 1. Goals, Principles & Non-Goals

### Goals
1. **Fast, standalone code-health gate:** Catch structural rot, architectural boundary violations, effect leaks, test reward-hacking, zero-RC traps, and concurrency bugs in milliseconds with zero subprocess dependencies.
2. **Actionable diagnostics:** Every finding includes a concise *why* and a concrete *write this instead* hint (plus `oneg rules` and `oneg explain <CODE>`) so humans and coding agents resolve issues in a single pass.
3. **Complementary to built-in Blood tooling:** Avoid duplicating checks owned by `blood lint` (`needless_clone`, `unused_fails`, `unmarked_copy`, `bool_param_flag`, `banned_knob_name`, `silent_catch`, `assertless_test`, `unwired_export`, `remove_front_in_loop`, `--dead`) or `blood rewrite`.
4. **Progressive adoption & context hygiene:** Support layered `oneg.toml` configuration (`extend`, `[per-file-ignores]`, `[[boundaries]]`), `--diff <git-ref>` regression gating, and `--max-findings N`.

### Design Principles
- **Zero filler:** Every rule must catch a real bug, perf/caching cliff, architectural violation, or test-gaming shortcut.
- **Definite fixes over subjective advice:** Avoid vague style or arbitrary line-count warnings that provoke pointless refactoring.
- **Fail closed on unknown types:** Type-sensitive rules (`ON301`, `ON303`) only fire when intra-function local type tracking proves the receiver type.

### Non-Goals (v0.1)
- **Not a typechecker or compiler replacement:** Operates on tokens, structural AST, an intra-function local type table, and a cross-file project index.
- **Not a formatter or style cop:** Whitespace formatting, naming nitpicks, arbitrary file-line limits, and temporary syntax-migration lints are out of scope.

---

## 2. Architecture

### 2.1 Package Layout & Distribution

```text
o-negative/
├── package.blood                 # Package { name: "oneg", version: "0.1.0", entry: "oneg.main", toolchain: "0.0.25" }
├── oneg.toml                     # Self-dogfooding config + purity [[boundaries]]
├── src/
│   ├── main.blood                # CLI (@derive(cli.Command)): check, rules, explain, --completions
│   ├── diagnostic.blood          # RuleId, RuleGroup, RuleSpec, Finding, Severity, Span, RuleMeta
│   ├── *_tests.blood             # cli_tests, diagnostic_tests, verify_tests (property fuzzing)
│   ├── syntax/
│   │   ├── token.blood           # TokenKind, Keyword, Token, TokenRange, DelimDepth, Comment, LexResult
│   │   ├── token_scan.blood      # Shared delimiter, dotted-chain, generic, provide-block, and const helpers
│   │   ├── lexer.blood           # Full Blood lexer (tokens, spans, // and /// comments)
│   │   ├── ast.blood             # FileAst, Item, FnItem, TestItem, DeclItem, Attr, Param
│   │   ├── parser.blood          # Structural Blood AST parser
│   │   ├── local_types.blood     # Intra-function fail-closed local type tracker
│   │   └── *_tests.blood         # Sibling lexer, parser, and local_types tests
│   ├── config/
│   │   ├── config.blood          # Layered oneg.toml loader, extend chain, boundary rules
│   │   ├── glob.blood            # Pure glob matcher
│   │   ├── config_tests.blood    # Layered config and boundary tests
│   │   └── glob_tests.blood      # Glob matcher tests
│   ├── engine/
│   │   ├── walk.blood            # .blood file discovery (via walk with safe subtree pruning) + git --diff
│   │   ├── suppress.blood        # Inline `// oneg: allow(...)` & `allow-file(...)` (ON201–ON203)
│   │   ├── pipeline.blood        # End-to-end analysis pipeline, policy filtering, and report state
│   │   ├── report.blood          # Compact terminal + versioned --json + --max-findings cap
│   │   └── *_tests.blood         # Sibling pipeline_tests, report_tests, suppress_tests, and walk_tests
│   └── rules/
│       ├── complexity.blood      # ON101–ON102
│       ├── duplicates.blood      # Cross-file duplicate function index (ON103)
│       ├── matchable_if.blood    # ON104
│       ├── matchable_or.blood    # ON105
│       ├── tmp_paths.blood       # ON204
│       ├── verify_calls.blood    # ON205–ON206
│       ├── ownership.blood       # ON301–ON304
│       ├── effects.blood         # ON401–ON403
│       ├── boundaries.blood      # ON501
│       ├── concurrency.blood     # ON502–ON503
│       └── *_tests.blood         # Sibling per-rule positive & negative fixtures
```

Built as a standalone native binary (`blood build --release -o ~/.local/bin/oneg`) so any Blood workspace can invoke `oneg` without adding it as a package dependency.

### 2.2 Analysis Pipeline

```text
CLI args (`oneg check` | `oneg rules` | `oneg explain <CODE>`)
  │
  ▼
Config Resolver (defaults → user config → extend chain → nearest oneg.toml → CLI overrides)
  │
  ▼
File Walker (`walk` honoring .gitignore + config `exclude`)
  + Optional Git Diff Set (`--diff <ref>` records changed files; does NOT skip `ON103` indexing)
  │
  ▼
Parallel Streaming Per-File Pass (`std.tasks.par_map_dynamic` on `PoolTasks`; preserves file order):
  Each worker (per file, works even before a file typechecks):
    Read source ─► Lexer + Structural Parser (`FileAst`: namespace, items, bodies, tokens, comments)
                     ├─► Normalized whole-fn fingerprints (`ON103`, always extracted even under `--diff`)
                     └─► If included (not excluded by `--diff`):
                           ├─► Suppression Parser (`// oneg: allow(...)` / `allow-file(...)`, `ON201`–`ON202`)
                           └─► Per-File Rules (`ON101`–`ON102`, `ON104`–`ON105`, `ON204`–`ON503`, using Local Type Table)
                     └─► Retain lightweight `AnalyzedFile` & immediately drop source text + `FileAst`
  │
  ▼
Sequential Cross-File Finalize Pass (deterministic file order):
  First per-file read/UTF-8 error (if any) fails fast in sorted file order
  ─► Cross-File `ON103` Merge across all extracted `FnFingerprint`s
  ─► Per-File Policy (`allow`/`deny`/`per-file-ignores`) ─► Suppression Filtering & `ON203` ─► Post-Suppression Policy
  ─► `--diff <ref>` Filter (skip findings/suppressions for unchanged files)
  ─► Sort (`warn` before `advice`, then file:line) & apply `--max-findings N`
  │
  ▼
Reporter (compact text or `--json` schema_version: 1) ─► Exit code (0 | 1 | 2)
```

### 2.3 Parsing & Precision Strategy

- **Hand-written lexer + structural recursive-descent parser:** Blood has no preprocessor, no imports, no `/* */` block comments, one statement per line, and explicit braces on blocks. A dedicated parser yields exact byte/line/column spans, runs on code that does not yet typecheck, and resyncs at the next top-level item on unfamiliar constructs. Because `src/syntax/` is isolated behind `FileAst`, `lexer.blood` and `parser.blood` can be swapped for `pkg/tree_sitter` once upstream ships a compiled Blood `.bstb` grammar table and pure-Blood external scanner.
- **Intra-function local type tracking (`local_types.blood`):** Tracks `local_name -> KnownType` (`Str`, `Bytes`, `Vec`, `Map`, `Unknown`) from parameter annotations, explicit `let` annotations, string literals, and unambiguous `std` constructors (`Bytes.new()`, `.to_str()`, `.trim()`, `.read_text()`). **Fail-closed:** when receiver type is `Unknown`, `ON301` and `ON303` do not fire.

---

## 3. Layered Configuration (`oneg.toml`)

### 3.1 Precedence (Highest → Lowest)
1. **CLI flags** (`--max-complexity`, `--max-findings`, `--allow`, `--deny`, `--strict`, `--config`)
2. **Nearest `oneg.toml`** (or `.oneg.toml`) walking upward from each linted path, stopping at `workspace.blood`, `.git`, or filesystem root
3. **Extended parent config(s)** via `extend = "<relative-or-abs-path>"` (cycle-checked; max depth 8)
4. **User-global fallback** (`~/.config/oneg/oneg.toml`), used only when no project config is found (or referenced via `extend`)
5. **Built-in defaults**

Explicit `--config <path>` bypasses directory discovery and loads `<path>` (still honoring its `extend` chain if present).

### 3.2 Schema & Merge Semantics

```toml
extend = "../oneg.toml"         # optional

[thresholds]
cognitive_complexity = 20       # ON101
nesting_depth = 5               # ON102
duplicate_tokens = 40           # ON103 (minimum normalized tokens to trigger)

[rules]
allow = []                      # replaces parent allow list (codes, slugs, or groups like "ON3xx")
extend_allow = []               # appends to parent allow list
deny = []                       # promotes advice rules to warn (replaces parent)
extend_deny = []                # appends to parent deny list

[files]
exclude = []                    # glob patterns (replaces parent)
extend_exclude = []             # appends to parent exclude list

[per-file-ignores]
"*_tests.blood" = ["ON304"]
"pkg/generated/*.blood" = ["ON1xx"]

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

- **Strict validation:** Unknown top-level tables, unknown keys, invalid rule codes/groups, or `extend` cycles fail closed with exit code `2` and a clear diagnostic pointing to the offending file and key.
- **Selectors:** Rule lists accept individual codes (`"ON101"`), slugs (`"cognitive_complexity"`), or group prefixes (`"ON1xx"`–`"ON5xx"`).
- **Boundary inheritance:** Child `[[boundaries]]` entries append to inherited parent `[[boundaries]]` entries.

---

## 4. Inline Suppressions

```blood
// oneg: allow-file(ON103) -- generated state tables

// oneg: allow(ON101) -- flat parser dispatch table
// oneg: allow(ON101, ON102) -- generated state machine
```

- `allow(...)` applies to the **immediately following non-comment line or item** (or inline at the end of a statement line).
- `allow-file(...)` must appear before the first item (above or immediately after `namespace`) and applies to the entire file.
- **Mandatory reason (`ON201`):** Missing `-- <non-empty reason>` is a `warn`.
- **No blanket ignores (`ON202`):** `// oneg: allow` or `allow(*)` without explicit codes/groups is a `warn`.
- **No stale ignores (`ON203`):** Any suppression matching zero findings is a `warn`.

---

## 5. v0.1 Rule Catalog (21 Rules)

### `ON1xx` — Structural Rot
| Code | Slug | Default | Specification & Exclusions |
|---|---|---|---|
| `ON101` | `cognitive_complexity` | `warn` (`> 20`) | G. Ann Campbell cognitive complexity per `fn`/`test`: `+1` for `if`/`else if`/`match`/`for`/`while`/`loop`/`catch`, `+nesting` for each nested control structure, `+1` for `else`, `+1` for boolean operator switches (`&&` ↔ `\|\|`), `+1` for direct recursion. `provide { ... }` and `try { ... }` wrappers do **not** increment nesting depth. Hint identifies the deepest branch and suggests guard clauses (`let ... else`) or helper extraction. |
| `ON102` | `deep_nesting` | `warn` (`> 5`) | Max control-flow nesting depth (`if`/`match`/`for`/`while`/`loop`) inside a `fn`/`test`. `provide`/`try` excluded. |
| `ON103` | `duplicate_function_body` | `warn` (`>= 40` tokens) | Whole-function body duplicate detection across the full indexed project — alpha-renames local identifiers and normalizes literals into a canonical token fingerprint, flagging identical bodies (excluding `test` blocks unless configured). |
| `ON104` | `matchable_if_chain` | `warn` (`>= 4` branches) | Flat `if`/`else if` chains or sequential early-return `if` ladders comparing the same pure scrutinee against 4 or more matchable constants (int/char/non-interpolated string/bool/unit enum variant literals). Excludes floats, interpolated/byte strings, `is` patterns, and side-effecting calls. |
| `ON105` | `matchable_or_chain` | `advice` (`>= 5` checks) | Chained `x == C1 \|\| x == C2 \|\| ...` expressions comparing the same pure scrutinee against 5 or more matchable constants. Suggests `match x { ... => true, _ => false }` or `x is C1 \| C2 \| ...`. |

### `ON2xx` — Anti-Gaming & Test Integrity
| Code | Slug | Default | Specification & Exclusions |
|---|---|---|---|
| `ON201` | `suppression_without_reason` | `warn` | `// oneg: allow(...)` or `allow-file(...)` without `-- <reason>`. |
| `ON202` | `blanket_suppression` | `warn` | `// oneg: allow` or `allow(*)` without explicit rule codes. |
| `ON203` | `unused_suppression` | `warn` | Inline suppression matching zero findings. |
| `ON204` | `hardcoded_tmp_path` | `warn` | String literal starting with `"/tmp/"` inside a `test` block that wires a host-FS provider (`Host`, `Fs.Live`, etc.; pure and `MemFs`-backed tests are excluded) — hints `std.r#test.TempDir.with_prefix(...)` + `defer close_quiet`. |
| `ON205` | `unasserted_verify_call` | `warn` | `verify.simulate(...)`, `verify.campaign(...)`, or `*.try_explore`/`try_liveness`/`try_conform`/`try_linearizable` inside a `test` block whose result is discarded without `.assert_ok()` or `.assert_proved()`. |
| `ON206` | `wall_clock_sleep_in_test` | `advice` | `std.tasks.sleep(...)` inside a `test` block without `provide { ... Tasks.Deterministic ... }` (excluding `@tag("integration")` tests). |

### `ON3xx` — Zero-RC & Visibility Traps
| Code | Slug | Default | Specification & Exclusions |
|---|---|---|---|
| `ON301` | `unannotated_str_slice` | `warn` | `let name = expr[a..b]` (or `[a..]`, `[..b]`) without an explicit `: view str` annotation when `local_types` knows `expr` is `Str` (silently allocates heap `str` for slices `> 23` bytes). Fails closed when type is `Unknown`. |
| `ON302` | `clone_on_borrowed_key` | `warn` | `.contains(x.clone())`, `.contains_str(x.clone())`, `.remove(x.clone())`, `.shift_remove(x.clone())` — these methods borrow their key argument. |
| `ON303` | `str_clear_in_pure` | `advice` | `.clear()` called when `local_types` knows the receiver is `Str` (never fires on `Bytes`/`Vec`) — `std.text.clear` demotes reachable `Pure` tests to uncacheable `HostEffectful`; suggests `s = ""` or `std.bytes.Bytes`. |
| `ON304` | `bare_item_visibility` | `warn` | Top-level `fn`, `struct`, `enum`, `const`, `type`, `trait`, or `service` with neither `pub` nor `priv` (bare items are currently public). |

### `ON4xx` — Effect & Capability Hygiene
| Code | Slug | Default | Specification & Exclusions |
|---|---|---|---|
| `ON401` | `broad_host_effect` | `warn` | `needs { std.sys.Host }` on non-`main` functions — violates least-privilege capabilities and forces callers/tests to wire the full host. Hint: declare only minimal services (`std.sys.Fs`, `std.sys.Clock`, `std.sys.Stdio`, etc.). |
| `ON402` | `raw_libc_effect` | `advice` | `needs { std.os.Libc }` in non-FFI code (`Libc` is outside `Host` and unmockable). Hint: prefer `std.sys.Stdio`, `std.sys.Fs`, `std.sys.Env`, or returning `u8` from `main`. |
| `ON403` | `live_layer_in_test` | `advice` | `provide { std.sys.Host }` or `provide { ... *.Live ... }` inside `test` blocks (excluding `@tag("integration")` tests). Demotes tests to non-deterministic, uncacheable `HostEffectful`; hint `MemFs`, `Clock.Fixed`/`Clock.Test`, `Env.Test`, `Stdio.Capture`, or `Tasks.Deterministic`. |

### `ON5xx` — Architectural Boundaries & Concurrency Safety
| Code | Slug | Default | Specification & Exclusions |
|---|---|---|---|
| `ON501` | `boundary_violation` | `warn` | File matches a `[[boundaries]]` `from` glob in `oneg.toml` and references a qualified path matching `forbid` — emits the configured `reason`. |
| `ON502` | `blocking_in_lock` | `warn` | Calling `std.tasks.sleep`, `Channel.send`/`recv`, or `std.sys.{Net,Fs}` inside `Mutex.with { ... }` or `Shared.with_mutex { ... }` — prevents deadlocks and lock contention. |
| `ON503` | `blocking_in_defer` | `warn` | Calling `Channel.send`/`recv` or `std.sys.Net` waits inside `defer` / `errdefer` — cancellation does not wake socket waits inside `defer`, risking permanent shutdown hangs. |

---

## 6. CLI, Output Formats & Exit Codes

### 6.1 Subcommands & Flags
- `oneg check [PATH...]`
  - `--json` — Emit structured JSON (`schema_version: 1`).
  - `--diff <ref>` — Index the full project, emit findings only for files/functions changed against `<ref>`.
  - `--max-findings <N>` — Cap emitted findings (sorted `warn` before `advice`) and report the truncated count in the summary. Exit code reflects the full uncapped result.
  - `--strict` — Exit `1` on `advice` findings as well as `warn`.
  - `--config <path>`, `--max-complexity <N>`, `--allow <SPEC>`, `--deny <SPEC>`.
- `oneg rules [--json]` — List all rules with code, slug, default severity, and summary.
- `oneg explain <CODE|SLUG>` — Print rationale, bad/good Blood examples, exclusions, and config keys.
- `oneg --completions <bash|zsh|fish>` — Emit shell completion scripts via Blood's built-in `std/cli`.

### 6.2 Compact Text (default)
```text
src/parser.blood:142:1: warn[ON101] cognitive_complexity: `parse_expr` has cognitive complexity 24 (max 20)
  hint: flatten nested branches with `let ... else` guard clauses or extract the `match` arm at line 158 into a helper
... (showing 20 of 37 findings; pass --max-findings 0 to show all)
```

### 6.3 Structured JSON (`--json`)
```json
{
  "schema_version": 1,
  "ok": false,
  "summary": { "files": 14, "warnings": 2, "advice": 3, "suppressed": 1, "shown": 5, "truncated": 0 },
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
      "hint": "flatten nested branches with `let ... else` guard clauses or extract the `match` arm at line 158 into a helper"
    }
  ]
}
```

### 6.4 Exit Codes
- `0`: Clean, or `advice`-only findings (unless `--strict`)
- `1`: One or more `warn` findings (or `advice` under `--strict`)
- `2`: Invalid `oneg.toml`, unknown CLI flag, missing target path, or I/O error

---

## 7. Validation Strategy

### Layer 1: Deterministic Unit & Fixture Suite (`blood test`)
- **Lexer & Parser coverage:** Golden tests covering Blood `0.0.25` syntax (namespaces, `pub`/`priv`, attributes, structs with defaults/`..base`, enums & Rule P/P′ variants, traits, services, layers, `provide`, `try`/`catch`/`??`, `loop (state)`/`continue(..)`, brace & legacy pipe closures, raw/multiline/interpolated strings, `r#` identifiers, `///` docs).
- **Per-rule positive & negative fixtures:** Every rule (`ON101`–`ON503`) has at least 2 positive fixtures (asserting exact `code`, `severity`, `line`, non-empty `hint`) and at least 2 negative fixtures (asserting zero false positives on tricky lookalikes such as `provide`/`try` nesting, `Bytes.clear()`/`Vec.clear()`, `[u8]` slices, `Unknown` locals, `main` with `Host`, `@tag("integration")` tests, and `try_explore().verdict.assert_proved()`).
- **Config, `--diff`, `--max-findings`, & Suppression matrix:** Tests covering 5-level precedence, `extend` chaining, cycle detection (exit `2`), unknown-key rejection (exit `2`), `allow` vs. `extend_allow`, group selectors, `[per-file-ignores]`, `[[boundaries]]` inheritance, `--diff` cross-file indexing, `--max-findings` sorting & truncation count, and `ON201`–`ON203` suppression lifecycle.

### Layer 2: Self-Dogfooding Gate
```sh
blood check && blood test && blood lint && oneg check .
```
`oneg` must pass its own default ruleset with **0 warnings** and **0 unexplained suppressions**.

### Layer 3: Real-World Blood Repository Audit & Calibration
Run `oneg check --json` across real-world Blood repositories and measure:
- **Parser reliability:** `0` crashes or panics across all scanned `.blood` files.
- **Precision:** `< 5%` false-positive rate on `warn` rules upon manual review (any `warn` rule above 5% is narrowed or demoted to `advice`).
- **Threshold calibration:** Check p50/p90/p95 distributions of `cognitive_complexity` and `nesting_depth` to ensure defaults (`20` / `5`) flag genuine outliers rather than idiomatic Blood.
- **Performance:** Full standalone scan completes in `< 500ms` on a ~50-file Blood repository.

### Layer 4: Agent-Loop End-to-End Verification
Run `oneg check --json --max-findings 20` on a deliberately messy Blood fixture (complexity, zero-RC traps, effect leaks, boundary violation, unasserted `verify` call) and feed the output to a fresh coding agent with no prior context on `oneg`.
- **Pass criterion:** All `warn` findings resolved in `<= 2` iterations using only the diagnostics, hints, and `oneg explain`, without unjustified suppressions, while `blood check && blood test` continues to pass.

---

## 8. Milestones & Roadmap

| Milestone | Deliverable | Exit Gate |
|---|---|---|
| **M1 — Foundation** | `package.blood`, `lexer.blood`, `parser.blood`, `local_types.blood`, `diagnostic.blood` | `blood test` passes lexer, structural parser, and local-type golden suite |
| **M2 — Engine & Config** | `config.blood` (layered TOML + `[[boundaries]]`), `walk.blood` (+ `--diff`), `suppress.blood`, `report.blood` (+ `--max-findings`), `main.blood` (`check`, `rules`, `explain`) | Config precedence/cycle tests + `--json` schema + truncation + exit-code tests pass |
| **M3 — Rule Packs** | `rules/{complexity,duplicates,matchable_if,matchable_or,tmp_paths,verify_calls,ownership,effects,boundaries,concurrency}.blood` | All 21 rules pass positive & negative fixture suites; `oneg` passes on itself |
| **M4 — Real-World Audit** | Run against external Blood repos; calibrate thresholds & eliminate false positives | `< 5%` warn false-positive rate, `< 500ms` scan time, zero parser crashes |

### v0.2 / v0.3 Roadmap
- **v0.2 — Compiler-Backed `blood map` Gates:** Opt-in `--with-blood-map` pass gating `cycles`, `shallow`, `one_caller_wrappers`, and `wrapper_ratio` from `blood --json map --smells --deps`.
- **v0.2 — Safe `--fix` / `--fix --dry-run`:** Mechanical autofixes for `ON302` and `ON304`.
- **v0.3 — Extended Checks:** Sub-function sliding-window clone detection, `silent_clone_lookup` (`get` → `get_view`), signed-to-unsigned cast clamping, and unbounded recursion analysis.
