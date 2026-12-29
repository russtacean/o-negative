# Enforce boundaries

Use `[[boundaries]]` entries in `oneg.toml` to prevent files in one layer from referencing symbols in another. Violations are reported by [`ON501`](../rules/ON501.md) (`boundary_violation`, default `warn`).

## Declaring boundaries

Add one `[[boundaries]]` table per rule in `oneg.toml`. Every table requires `from`, `forbid`, and `reason`, and none of them may be empty:

```toml
[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"

[[boundaries]]
from = "src/billing/*.blood"
forbid = ["admin.*"]
reason = "billing logic must not depend on admin internals"
```

Suppose `src/domain/order.blood` queries the database directly:

```blood title="src/domain/order.blood"
namespace app.domain.order

pub fn load_order(id: u64) -> str {
    sql.query("SELECT payload FROM orders WHERE id = ?", id)
}
```

Running `oneg check .` reports the violation and prints `reason` as the `hint:` line:

```console
$ oneg check .
src/domain/order.blood:4:5: warn[ON501] boundary_violation: reference to `sql.query` violates architectural boundary for `src/domain/*.blood` (forbids `sql.*`)
  hint: domain layer must stay pure and I/O-free
```

## Exact prefixes and wildcards

Each string in `forbid` matches dotted symbol paths in one of two ways:

| Entry form | Matches | Does not match |
| --- | --- | --- |
| Exact prefix (`"std.sys.Fs"`) | `std.sys.Fs` and any member beneath it (`std.sys.Fs.read_text`) | `std.sys.FsError` or `std.sys` |
| Wildcard (`"sql.*"`) | Any descendant under `sql.` (`sql.query`, `sql.pool.open`) | Bare `sql` without a member |

File paths in `from` match relative to the directory containing `oneg.toml`, using the same `*`, `**`, and `?` glob syntax as `[files].exclude` and `[per-file-ignores]`. See [File exclusions](../configuration.md#file-exclusions).

## What is ignored

`ON501` checks dotted symbol references in each matching file and ignores two safe cases:

- `namespace` declarations at the top of a file.
- Dotted field or method chains whose leading identifier is a bound parameter or local variable in the enclosing function or test body.

For example, a local parameter named `sql` with `sql.len()` does not trigger a `forbid = ["sql.*"]` boundary.

## Inheriting boundaries with `extend`

When a child `oneg.toml` extends a parent configuration, its `[[boundaries]]` entries append to the parent's boundaries rather than replacing them:

```toml
extend = "../oneg.toml"

[[boundaries]]
from = "src/pricing/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net"]
reason = "pricing calculations must stay I/O-free"
```

All parent boundaries continue to apply alongside the child entries. See [Boundaries](../configuration.md#boundaries) for the full configuration reference.
