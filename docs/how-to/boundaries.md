# Architectural boundaries

Use `[[boundaries]]` entries in `oneg.toml` to forbid files in one layer from referencing symbols in another. Violations are reported by [`ON501`](../rules/ON501.md) (`boundary_violation`, default `warn`).

## Declaring boundaries

Add one `[[boundaries]]` table per rule in `oneg.toml`. Every table requires `from`, `forbid`, and `reason`, and none of them may be empty:

```toml
[[boundaries]]
from = "src/rules/*.blood"
forbid = [
    "std.sys.Host",
    "std.sys.Fs",
    "std.sys.Net",
    "std.sys.Process",
    "std.sys.Stdio",
    "std.sys.Env",
    "std.sys.Clock",
    "std.os.Libc",
]
reason = "rule modules must stay pure and I/O-free"

[[boundaries]]
from = "src/domain/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net", "sql.*", "http.*"]
reason = "domain layer must stay pure and I/O-free"
```

The first table comes from `oneg`'s own `oneg.toml`, which keeps every rule module free of host I/O dependencies.

When a matching file references a forbidden path, `ON501` prints the violation with `reason` as the `hint:` line:

```console
$ oneg check .
src/domain/order.blood:12:13: warn[ON501] boundary_violation: reference to `std.sys.Fs.read_text` violates architectural boundary for `src/domain/*.blood` (forbids `std.sys.Fs`)
  hint: domain layer must stay pure and I/O-free
```

## Exact prefixes and wildcards

Each string in `forbid` matches dotted symbol paths in one of two ways:

| Entry form | Matches | Does not match |
| --- | --- | --- |
| Exact prefix (`"std.sys.Fs"`) | `std.sys.Fs` and any member beneath it (`std.sys.Fs.read_text`) | `std.sys.FsError` or `std.sys` |
| Wildcard (`"sql.*"`) | Any descendant under `sql.` (`sql.query`, `sql.pool.open`) | Bare `sql` without a member |

File paths in `from` are matched relative to the directory containing `oneg.toml`, using the same `*`, `**`, and `?` glob syntax as `[files].exclude` and `[per-file-ignores]`. See [File exclusions](../configuration.md#file-exclusions).

## What is ignored

`ON501` scans dotted chains in each matching file and skips two safe cases:

- `namespace` declarations at the top of a file.
- Dotted field or method chains whose leading identifier is a bound parameter or local variable in the enclosing function or test body.

For example, a local parameter named `sql` with `sql.len()` does not trigger a `forbid = ["sql.*"]` boundary.

## Inheriting boundaries with `extend`

When a child `oneg.toml` extends a parent configuration, its `[[boundaries]]` entries append to the parent's boundaries rather than replacing them:

```toml
extend = "../oneg.toml"

[[boundaries]]
from = "src/pure/*.blood"
forbid = ["std.sys.Fs", "std.sys.Net"]
reason = "pure subpackage must stay I/O-free"
```

All parent boundaries continue to apply alongside the child entries. See [Boundaries](../configuration.md#boundaries) for the full configuration reference.
