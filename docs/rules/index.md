# Rules

`oneg` includes 28 rules across six groups (`ON1xx`–`ON6xx`). Use the table to find a rule, read its examples, and check its default severity.

- Press `/` to search by code, name, group, or description, or narrow by group, default severity, or scope.
- Active filters are saved in the URL so you can share a filtered view.
- To silence or promote rules, see [Select rules](../how-to/select-rules.md).

<!-- RULES_TABLE_START -->
| Code | Name | Group | Checks | Default | Cross-file |
| --- | --- | --- | --- | --- | :---: |
| [ON101](ON101.md) | `cognitive_complexity` | `ON1xx` | Function or test exceeds the cognitive complexity threshold | warn | — |
| [ON102](ON102.md) | `deep_nesting` | `ON1xx` | Control-flow nesting depth exceeds the configured threshold | warn | — |
| [ON103](ON103.md) | `duplicate_function_body` | `ON1xx` | Two functions share an identical normalized body across the project | warn | ✓ |
| [ON104](ON104.md) | `matchable_if_chain` | `ON1xx` | Long if/else-if or sequential early-return chain compares one value against constants | warn | — |
| [ON105](ON105.md) | `matchable_or_chain` | `ON1xx` | Long \|\| chain compares one value against five or more constants | advice | — |
| [ON201](ON201.md) | `suppression_without_reason` | `ON2xx` | Inline suppression is missing a `-- <reason>` explanation | warn | — |
| [ON202](ON202.md) | `blanket_suppression` | `ON2xx` | Blanket suppression disables all rules without naming codes or groups | warn | — |
| [ON203](ON203.md) | `unused_suppression` | `ON2xx` | Inline suppression matches zero findings | warn | — |
| [ON204](ON204.md) | `hardcoded_tmp_path` | `ON2xx` | Test uses a hardcoded `/tmp/...` path literal with a host filesystem provider | warn | — |
| [ON205](ON205.md) | `unasserted_verify_call` | `ON2xx` | Verification call result is discarded without asserting its verdict | warn | — |
| [ON206](ON206.md) | `wall_clock_sleep_in_test` | `ON2xx` | Test calls `std.tasks.sleep` without `Tasks.Deterministic` | advice | — |
| [ON301](ON301.md) | `unannotated_str_slice` | `ON3xx` | String slice binding omits `: view str` annotation | warn | — |
| [ON302](ON302.md) | `clone_on_borrowed_key` | `ON3xx` | Unnecessary `.clone()` passed to a key-borrowing collection method | warn | — |
| [ON303](ON303.md) | `str_clear_in_pure` | `ON3xx` | Calling `.clear()` on a `str` demotes reachable tests out of `Pure` | advice | — |
| [ON304](ON304.md) | `bare_item_visibility` | `ON3xx` | Top-level item omits explicit `pub` or `priv` visibility | warn | — |
| [ON401](ON401.md) | `broad_host_effect` | `ON4xx` | Non-`main` function or layer requests the broad `std.sys.Host` capability bundle | warn | — |
| [ON402](ON402.md) | `raw_libc_effect` | `ON4xx` | Non-FFI function or layer depends on raw `std.os.Libc` | advice | — |
| [ON403](ON403.md) | `live_layer_in_test` | `ON4xx` | Unit test wires a live host layer (`Host`, `*.Live`, `PoolTasks`, `SystemFs`, `FsSys`, `Libc`) | advice | — |
| [ON404](ON404.md) | `live_layer_in_fn` | `ON4xx` | Non-`main` function wires a live host or `*.Live` layer in `provide` | warn | — |
| [ON405](ON405.md) | `shadowed_provide` | `ON4xx` | Nested `provide` re-provides the same layer or widens a sandboxed layer to `Host` | warn | — |
| [ON406](ON406.md) | `broad_effect_row` | `ON4xx` | Non-`main` function exceeds the configured `needs` capability threshold | advice | — |
| [ON407](ON407.md) | `ambient_dbg_call` | `ON4xx` | Non-test code calls ambient `dbg` outside tracked logging effects | advice | — |
| [ON501](ON501.md) | `boundary_violation` | `ON5xx` | File references a symbol forbidden by an architectural boundary rule | warn | — |
| [ON601](ON601.md) | `blocking_in_lock` | `ON6xx` | Blocking sleep, channel, or I/O call inside a mutex lock | warn | — |
| [ON602](ON602.md) | `blocking_in_defer` | `ON6xx` | Blocking sleep, channel, or network call inside `defer` or `errdefer` | warn | — |
| [ON603](ON603.md) | `nested_mutex_lock` | `ON6xx` | Acquiring a mutex inside another mutex lock closure risks deadlock | warn | — |
| [ON604](ON604.md) | `split_atomic_rmw` | `ON6xx` | Separate `Atomic.load` and `Atomic.store` on the same atomic risks lost updates | warn | — |
| [ON605](ON605.md) | `busy_wait_sleep` | `ON6xx` | Polling loop sleeps repeatedly with `std.tasks.sleep` instead of waiting on a signal | advice | — |
<!-- RULES_TABLE_END -->

See [Cross-file rules](../explanation/how-it-works.md#cross-file-rules) for how other files in the repository affect [`ON103`](ON103.md), and [Configuration](../configuration.md) for rule policy precedence.
