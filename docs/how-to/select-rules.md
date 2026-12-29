# Select rules

All 21 built-in rules run by default, each with a default severity of `warn` or `advice`. You control which rules stay silent and which promote to `warn` in `oneg.toml` or on the command line.

## Allowing and promoting rules

Rule lists live under `[rules]` in `oneg.toml`:

```toml
[rules]
allow = ["ON304"]
extend_allow = []
deny = ["ON206", "str_clear_in_pure"]
extend_deny = []
```

| Key | Effect |
| --- | --- |
| `allow` | Silences matching rules. Replaces any `allow` list inherited through `extend`. |
| `extend_allow` | Appends matching rules to the effective `allow` list. |
| `deny` | Promotes matching `advice` rules to `warn`. Replaces any `deny` list inherited through `extend`. |
| `extend_deny` | Appends matching rules to the effective `deny` list. |

If both `allow` and `extend_allow` appear in the same file, `allow` replaces the parent list first and `extend_allow` appends to it. `deny` and `extend_deny` behave the same way.

Every entry is case-sensitive and accepts three selector forms:

- A rule code, such as `"ON101"` or `"ON304"`.
- A rule slug, such as `"cognitive_complexity"` or `"str_clear_in_pure"`.
- A rule group, from `"ON1xx"` through `"ON5xx"`.

An unrecognized selector or unknown key stops the run with exit code `2`.

## Ignoring rules in specific files

Use `[per-file-ignores]` to silence rules only in files matching a glob pattern:

```toml
[per-file-ignores]
"*_tests.blood" = ["ON304", "ON403"]
"pkg/generated/*.blood" = ["ON1xx"]
```

File paths inside `oneg.toml`'s directory are matched relative to that directory. A pattern without `/` matches either the relative path or the file basename. See [File exclusions](../configuration.md#file-exclusions) for glob syntax.

## Command-line overrides

`oneg check` accepts repeatable `--allow` and `--deny` flags along with `--strict`:

```sh
oneg check --allow ON304 --deny ON206 --deny str_clear_in_pure .
oneg check --strict .
```

- `--allow <SPEC>` appends to `allow` for that run.
- `--deny <SPEC>` promotes matching rules to `warn` and overrides any allow list.
- `--strict` leaves severities unchanged in the output, but exits `1` (and sets `"ok": false` in JSON) whenever any `advice` finding remains.

## Policy precedence

For every finding, `oneg` checks rule policies in this order:

1. CLI `--deny` forces the severity to `warn` and keeps the finding. It overrides `[rules].allow`, `[rules].extend_allow`, `[per-file-ignores]`, and CLI `--allow`.
2. Effective `allow` (`[rules].allow`, `[rules].extend_allow`, and CLI `--allow`) and `[per-file-ignores]` drop the finding. Within `oneg.toml`, `allow` and `[per-file-ignores]` win over `[rules].deny`.
3. Config `deny` (`[rules].deny` and `[rules].extend_deny`) promotes `advice` findings to `warn`, causing `oneg check` to exit `1` without `--strict`.

Config policies run before inline suppression matching. If a rule is already silenced in `oneg.toml`, an inline `// oneg: allow(...)` comment for that rule matches nothing and triggers [`ON203`](../rules/ON203.md). `ON203` findings emitted after suppression matching pass through the same policy, so `[rules].allow = ["ON203"]` silences them while CLI `--deny ON203` keeps them active.

## Inheriting a workspace config

A package inside a workspace can inherit the root `oneg.toml` with `extend` and add package-specific rules without repeating parent lists:

```toml
extend = "../../oneg.toml"

[thresholds]
cognitive_complexity = 25

[rules]
extend_allow = ["ON102"]
extend_deny = ["ON403"]

[per-file-ignores]
"fixtures/*.blood" = ["ON1xx"]
```

`extend_allow`, `extend_deny`, `[per-file-ignores]`, and `[[boundaries]]` append to the parent configuration. `allow` and `deny` replace the parent lists. See [Configuration](../configuration.md) for full discovery and merge rules.
