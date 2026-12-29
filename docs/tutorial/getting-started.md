# Getting started

## Install

`oneg` requires Blood `0.0.25` or later. Clone the `o-negative` repository, build a release binary, and verify that it runs:

```sh
blood build --release -o ~/.local/bin/oneg
oneg --help
```

Make sure `~/.local/bin` is on your `PATH`.

## Check a project

Run `oneg check` from the project root:

```sh
oneg check .
```

> **Important:** Check the whole project, tests included. [`ON103`](../rules/ON103.md) compares normalized function bodies across every file in the run, so checking a single file misses duplicates elsewhere in the repository.

With no paths, `oneg check` checks `.`. Under a directory, it walks `.blood` files, honors `.gitignore`, and always skips `.git/` and `.blood/` directories inside the walked root. Non-`.blood` files are ignored.

When a check finds nothing, standard output is empty. A run exits with `0` when no warnings remain (advice-only findings still exit `0` unless you pass `--strict`), `1` when warnings remain, or `2` on a configuration, CLI, or I/O error.

## Read a report

Each report prints the file, line, column, severity, rule code, rule slug, and message, followed by an indented `hint:` line. For example, a function in `src/parser.blood` whose cognitive complexity exceeds the default limit of `20` produces:

```console
$ oneg check .
src/parser.blood:142:1: warn[ON101] cognitive_complexity: `parse_expr` has cognitive complexity 24 (max 20)
  hint: flatten nested branches with `let ... else` guard clauses or extract the `match` branch at line 158 into a helper
```

Run `oneg explain` with a rule code or slug to print the rule's rationale, bad and good Blood examples, and inline suppression template:

```console
$ oneg explain ON101
ON101 (cognitive_complexity)
Group: ON1xx | Default: warn

Summary:
  Function or test exceeds the cognitive complexity threshold
...
```

Each rule also has a page in the [Rules reference](../rules.md), such as [`ON101`](../rules/ON101.md).

## Turn a rule off

To disable a rule for the project, add an `oneg.toml` file at the project root and list the rule under `[rules].allow`. This example disables [`ON304`](../rules/ON304.md) (`bare_item_visibility`):

```toml
[rules]
allow = ["ON304"]
```

Run `oneg check .` again. Findings for `ON304` disappear while the remaining rules stay active.

## Next steps

- [Select rules](../how-to/select-rules.md) explains how to allow, deny, or scope rules per file.
- [Suppress a report](../how-to/suppress-a-report.md) shows how to silence a single finding inline and record why.
- [Architectural boundaries](../how-to/boundaries.md) explains how to forbid cross-layer dependencies with `[[boundaries]]`.
- [Pair with blood lint](../how-to/pair-with-blood-lint.md) covers running `oneg` alongside `blood check` and `blood lint` in CI.
- [Rules reference](../rules.md) documents all 21 rules (`ON101`–`ON503`).
- [Configuration](../configuration.md) and [Command line](../cli.md) document every setting, flag, and output schema.
