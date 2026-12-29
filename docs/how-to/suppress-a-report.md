# Suppress a report

Inline suppressions silence a specific finding in a `.blood` file and record why the waiver exists. Directives use regular `//` line comments and require both explicit rule selectors and a `-- <reason>` explanation.

## Line-scoped suppressions

Write `// oneg: allow(SPEC[, ...]) -- <reason>` either on the line immediately above the reported construct or as a trailing comment on the same line:

```blood
// oneg: allow(ON101, deep_nesting) -- flat parser dispatch table
priv fn dispatch(tok: Token) -> u64 {
    ...
}

pub fn slice_owned(s: str) -> str {
    let sub = s[0..2] // oneg: allow(ON301) -- caller needs an owned copy
    sub
}
```

How `oneg` resolves the target line depends on placement:

- When any code token appears on the same line as the comment, the directive applies to findings starting on that line.
- When the comment stands on its own line, the directive applies to the start line of the next non-EOF code token, skipping blank lines and intervening comments.

## File-scoped suppressions

Write `// oneg: allow-file(SPEC[, ...]) -- <reason>` to silence matching findings on any line in the file:

```blood
// oneg: allow-file(ON103) -- generated state tables
namespace generated
```

The parser scans every regular `//` comment in the file, so `allow-file(...)` applies to the whole file regardless of position. Place it at the top of the file so reviewers see file-wide waivers first.

## Directives at a glance

| Directive | Selectors | Scope |
| --- | --- | --- |
| `// oneg: allow(SPEC[, ...]) -- <reason>` | Rule code, slug, or group (`ON1xx`–`ON5xx`) | Same line (trailing) or next code token line (standalone) |
| `// oneg: allow-file(SPEC[, ...]) -- <reason>` | Rule code, slug, or group (`ON1xx`–`ON5xx`) | Entire file |

`///` doc comments are ignored by the suppression parser. A line such as `/// oneg: allow(ON101) -- reason` is treated as documentation, not a directive.

## Suppression hygiene rules

Three built-in `warn` rules keep suppressions explicit and current:

- [`ON201`](../rules/ON201.md) (`suppression_without_reason`) fires when `-- <reason>` is missing or blank. If the selector list is valid, the directive still silences its target so `ON203` does not also fire.
- [`ON202`](../rules/ON202.md) (`blanket_suppression`) fires on blanket or malformed directives: missing parentheses (`// oneg: allow -- reason`), an unclosed `(`, an empty list (`allow()`), or a wildcard (`allow(*)` or `allow-file(*)`). A directive that triggers `ON202` is ignored and silences no findings.
- [`ON203`](../rules/ON203.md) (`unused_suppression`) tracks each selector individually. If `// oneg: allow(ON101, ON102) -- reason` silences only `ON101`, `ON203` reports only `(ON102)`. Unknown selectors such as `ON999` never match a finding and are reported by `ON203` as well.

```console
$ oneg check src/util/suppressions.blood
src/util/suppressions.blood:9:1: warn[ON203] unused_suppression: inline suppression `(ON101)` matches zero findings
  hint: remove this unused suppression directive
```

## Meta-rules cannot be suppressed inline

`ON201`, `ON202`, and `ON203` are exempt from inline suppression matching. Adding `// oneg: allow-file(ON2xx) -- ...` leaves all three active and emits an extra `ON203` if no other `ON2xx` rule fires in the file.

Because configuration policy runs before inline suppression matching, suppressing a rule already silenced in `oneg.toml` also triggers `ON203`. If a project intentionally disables `ON201`–`ON203`, it must do so in `oneg.toml` under `[rules].allow` or `[per-file-ignores]` rather than inline. See [Select rules](select-rules.md).
