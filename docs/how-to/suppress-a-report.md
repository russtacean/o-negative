# Suppress a report

Inline suppressions silence a specific finding in a `.blood` file and record why the waiver exists. Directives use regular `//` line comments and require both explicit rule selectors and a `-- <reason>` explanation.

## Line-scoped suppressions

Write `// oneg: allow(SPEC[, ...]) -- <reason>` on the line immediately above the reported construct or as a trailing comment on the same line:

```blood title="src/orders.blood"
namespace app.orders

priv fn status_priority(status: str) -> u64 {
    // oneg: allow(ON104) -- legacy priority mapping during status migration
    if status == "urgent" {
        return 1
    } else if status == "express" {
        return 2
    } else if status == "standard" {
        return 3
    } else if status == "deferred" {
        return 4
    }
    0
}

pub fn currency_code(invoice_id: str) -> str {
    let code = invoice_id[0..3] // oneg: allow(ON301) -- caller stores an owned code
    code
}
```

Placement determines which line the directive targets:

- When code appears on the same line as the comment, the directive applies to findings starting on that line.
- When the comment stands on its own line, the directive applies to the start line of the next code token, skipping blank lines and intervening comments.

## File-scoped suppressions

Write `// oneg: allow-file(SPEC[, ...]) -- <reason>` to silence matching findings on any line in the file:

```blood title="src/generated/routes.blood"
// oneg: allow-file(ON103) -- generated route dispatchers
namespace app.generated.routes
```

`allow-file(...)` applies to the entire file regardless of where it appears. Place it at the top of the file so reviewers see file-wide waivers first.

## Directives at a glance

| Directive | Selectors | Scope |
| --- | --- | --- |
| `// oneg: allow(SPEC[, ...]) -- <reason>` | Rule code, slug, or group (`ON1xx`–`ON6xx`) | Same line (trailing) or next code token line (standalone) |
| `// oneg: allow-file(SPEC[, ...]) -- <reason>` | Rule code, slug, or group (`ON1xx`–`ON6xx`) | Entire file |

`///` doc comments are ignored by the suppression parser. A line such as `/// oneg: allow(ON101) -- reason` is treated as documentation, not a directive.

## Suppression rules (`ON201`–`ON203`)

Three built-in `warn` rules keep suppressions explicit and current:

- [`ON201`](../rules/ON201.md) (`suppression_without_reason`) reports directives missing a `-- <reason>` explanation. If the selector list is valid, the directive still silences its target so `ON203` does not also fire.
- [`ON202`](../rules/ON202.md) (`blanket_suppression`) reports blanket or malformed directives: missing parentheses (`// oneg: allow -- reason`), an unclosed `(`, an empty list (`allow()`), or a wildcard (`allow(*)` or `allow-file(*)`). A directive that triggers `ON202` is ignored and silences no findings.
- [`ON203`](../rules/ON203.md) (`unused_suppression`) tracks each selector individually. If `// oneg: allow(ON301, ON102) -- reason` silences only `ON301`, `ON203` reports only `(ON102)`. Unknown selectors such as `ON999` never match a finding and are reported by `ON203` as well.

This file exercises all three rules side by side:

```blood title="src/tokens.blood"
namespace app.tokens

pub fn extract_prefix(token: str) -> str {
    let head = token[0..4] // oneg: allow(ON301)
    head
}

pub fn extract_region(token: str) -> str {
    let region = token[0..2] // oneg: allow(*) -- skip checks here
    region
}

pub fn extract_tenant(token: str) -> str {
    // oneg: allow(ON301, ON102) -- caller needs an owned tenant ID
    let tenant = token[0..6]
    tenant
}
```

Running `oneg check src/tokens.blood` shows each rule's behavior:

- Line 4 reports `ON201`, while the valid `ON301` selector still silences the slice finding.
- Line 9 reports `ON202` and ignores the blanket directive, so `ON301` still fires on `let region = token[0..2]`.
- Line 14 silences `ON301` on line 15 and reports `ON203` only for the unused `(ON102)` selector.

```console
$ oneg check src/tokens.blood
src/tokens.blood:4:28: warn[ON201] suppression_without_reason: inline suppression is missing a `-- <reason>` explanation
  hint: append `-- <reason>` explaining why this suppression is necessary
src/tokens.blood:9:5: warn[ON301] unannotated_str_slice: `region` slices `token` without a `: view str` annotation
  hint: add explicit `: view str` (`let region: view str = token[...]`) for a zero-alloc borrowed slice
src/tokens.blood:9:30: warn[ON202] blanket_suppression: blanket suppression disables all rules without naming explicit codes or groups
  hint: specify explicit rule codes, slugs, or groups such as `allow(ON101)`
src/tokens.blood:14:5: warn[ON203] unused_suppression: inline suppression `(ON102)` matches zero findings
  hint: remove this unused suppression directive
```

## Suppression rules cannot be suppressed inline

The suppression rules (`ON201`–`ON203`) are exempt from inline suppression matching. Adding `// oneg: allow-file(ON2xx) -- skip suppression checks` leaves all three active and emits an extra `ON203` if no other `ON2xx` rule fires in the file.

Because configuration policy runs before inline suppression matching, suppressing a rule already silenced in `oneg.toml` also triggers `ON203`. If a project intentionally disables `ON201`–`ON203`, configure it in `oneg.toml` under `[rules].allow` or `[per-file-ignores]` rather than inline. See [Select rules](select-rules.md).
