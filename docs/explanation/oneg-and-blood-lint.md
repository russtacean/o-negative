# oneg and blood lint

Blood's toolchain and `oneg` split static analysis along the compiler boundary: checks that require full type, ownership, or control-flow resolution live in `blood check` and `blood lint`, mechanical source migrations live in `blood rewrite`, and pre-typecheck structural, architectural, capability, and concurrency checks live in `oneg`.

## Division of responsibility

| Tool | Scope |
| --- | --- |
| `blood check` | Syntax errors, type checking, borrow and ownership verification, effect and `fails` checking |
| `blood lint` | Compiler-integrated semantic lints: `needless_clone`, `unused_fails`, `unmarked_copy`, `bool_param_flag`, `silent_catch`, `assertless_test`, `unwired_export`, `remove_front_in_loop`, `--dead`, and `lexicon` (configured via `blood-lint.json`) |
| `blood rewrite` | Mechanical syntax migrations and automatic source edits |
| `oneg` | Pre-typecheck companion checks across six groups: structure & control flow (`ON101`–`ON105`), suppressions & tests (`ON201`–`ON206`), ownership & visibility (`ON301`–`ON304`), effects & capabilities (`ON401`–`ON407`), boundaries (`ON501`), and concurrency (`ON601`–`ON605`) |

Syntax errors remain `blood check`'s responsibility: when `oneg` encounters malformed top-level syntax, it recovers to the next declaration and checks the rest of the file. Both `blood lint` and `oneg` can report separate findings on the same function or line when they detect distinct issues.

See [Pair with blood lint](../how-to/pair-with-blood-lint.md) for how to run these tools together locally and in CI.

## Where they sit side by side

Three `oneg` rules cover territory adjacent to compiler lints or language rules without duplicating them.

### `ON302` (`clone_on_borrowed_key`) and `needless_clone`

`blood lint`'s `needless_clone` uses full ownership analysis to flag clones of `Copy` types or values whose original binding is never used again. If a function uses `key` both in `seen.contains(key.clone())` and on a later line, `key` is still live, so `needless_clone` does not flag the clone:

```blood title="src/dedup.blood"
priv fn record_unique(mut seen: Set<str>, mut log: Vec<str>, move key: str) {
    if !seen.contains(key.clone()) { // ON302 fires; needless_clone stays quiet
        let _ = seen.insert(key.clone())
        log.push(move key)           // `key` stays live after `.contains(...)`
    }
}
```

[`ON302`](../rules/ON302.md) catches that exact case: `.clone()` passed to key-borrowing collection methods (`contains`, `contains_str`, `remove`, `shift_remove`, `get`, `lookup`, `get_view`, `get_cloned`), where the method borrows its key and cloning is always unnecessary even when `key` stays live afterward—while leaving owning calls like `seen.insert(key.clone())` alone.

### `ON205` (`unasserted_verify_call`) and `assertless_test`

`blood lint`'s `assertless_test` checks whether a `test` block contains at least one `assert`. A test that asserts on setup state passes `assertless_test` even if it silently drops the result of `verify.simulate(...)`, `verify.campaign(...)`, or `.try_explore()` / `.try_liveness()` / `.try_conform()` / `.try_linearizable()`:

```blood title="src/queue_tests.blood"
test "queue invariants hold under fault injection" {
    let cfg = make_fault_config()
    assert cfg.max_steps > 0      // satisfies blood lint's assertless_test
    assert cfg.workers >= 2
    let _ = verify.simulate(cfg)  // ON205 fires: verdict is discarded
}
```

[`ON205`](../rules/ON205.md) inspects each `pkg/verify` call individually and requires its verdict to be asserted or consumed (via `.assert_ok()`, `.assert_proved()`, `.assert_violated()`, `.assert_caught()`, `assert`, `match`, `if ... is`, `let assert`, or a consuming verify helper).

### `ON304` (`bare_item_visibility`) and future visibility defaults

In Blood `0.0.28`, a top-level declaration without `pub` or `priv` is currently public, and future language visibility rules are set to flip bare defaults. `blood check` and `blood lint` accept bare top-level items today.

[`ON304`](../rules/ON304.md) enforces explicit `pub` or `priv` on top-level `fn`, `struct`, `enum`, `const`, `type`, `trait`, `service`, and `bundle` declarations now, while leaving `impl`, `layer`, `extern service`, and member functions alone.
