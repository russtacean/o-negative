# Getting started

## Install

`oneg` requires Blood `0.0.28` or later. Clone the `o-negative` repository, build a release binary, and check that it runs:

```sh
git clone https://github.com/russtacean/o-negative.git && cd o-negative
blood build --release -o ~/.local/bin/oneg
oneg --help
```

Make sure `~/.local/bin` is on your `PATH`.

## Check a project

Run `oneg check` from the project root:

```sh
oneg check .
```

!!! important
    Check the whole project, tests included. [`ON103`](../rules/ON103.md) compares normalized function bodies across every file in the run, so checking a single file misses duplicates elsewhere in the repository.

With no paths, `oneg check` checks the current directory. Under a directory, it walks `.blood` files, honors `.gitignore`, and skips `.git/` and `.blood/` directories. Non-`.blood` files are ignored.

When a check finds nothing, standard output is empty. A run exits with `0` when no warnings remain (`advice` findings still exit `0` unless you pass `--strict`), `1` when warnings remain, or `2` on a configuration, CLI, or I/O error.

## Read a report

Each report prints the file, line, column, severity, rule code, rule name, and message, followed by an indented `hint:` line.

Suppose `src/headers.blood` defines a helper with a bare `fn` declaration and an unannotated string slice:

```blood title="src/headers.blood"
namespace app.headers

fn is_host_header(line: str, sep: u64) -> bool {
    let key = line[0..sep]
    key == "Host"
}
```

Running `oneg check .` reports both findings and exits with `1`:

```console
$ oneg check .
src/headers.blood:3:1: warn[ON304] bare_item_visibility: top-level `fn is_host_header` omits explicit `pub` or `priv` visibility
  hint: mark exports `pub` and internal items `priv` (bare items are currently public)
src/headers.blood:4:5: warn[ON301] unannotated_str_slice: `key` slices `line` without a `: view str` annotation
  hint: add explicit `: view str` (`let key: view str = line[...]`) for a zero-alloc borrowed slice
```

Run `oneg explain` with a rule code or name to print its rationale, examples, and inline suppression comment:

```console
$ oneg explain ON301
ON301 (unannotated_str_slice)
Group: ON3xx | Default: warn

Summary:
  String slice binding omits `: view str` annotation

Rationale:
  Without an explicit `: view str` annotation, slicing a known `str` synthesizes an owned `str` and allocates on the heap whenever the slice exceeds 23 bytes.

Bad:
  let tail = s[a..b]

Good:
  let tail: view str = s[a..b]

Suppress inline:
  // oneg: allow(ON301) -- <reason>
```

Each rule also has a full reference page in the [Rules reference](../rules/index.md), including [`ON301`](../rules/ON301.md) and [`ON304`](../rules/ON304.md).

## Fix the report

`oneg` reports issues without modifying your files. Update `src/headers.blood` to make visibility explicit and borrow the slice as `view str`:

```blood title="src/headers.blood"
namespace app.headers

priv fn is_host_header(line: str, sep: u64) -> bool {
    let key: view str = line[0..sep]
    key == "Host"
}
```

Re-run `oneg check .`:

```console
$ oneg check .
```

Standard output is empty and the exit code is `0`.

## Turn a rule off

To silence a rule across a project — for example, deferring [`ON304`](../rules/ON304.md) during a visibility migration — add an `oneg.toml` file at the project root and list the rule under `[rules].allow`:

```toml title="oneg.toml"
[rules]
allow = ["ON304"]
```

On the original `src/headers.blood` above, `oneg check .` drops `ON304` while keeping `ON301` and every other rule active:

```console
$ oneg check .
src/headers.blood:4:5: warn[ON301] unannotated_str_slice: `key` slices `line` without a `: view str` annotation
  hint: add explicit `: view str` (`let key: view str = line[...]`) for a zero-alloc borrowed slice
```

## Next steps

- [Select rules](../how-to/select-rules.md) changes which rules run, warn, or apply to specific files.
- [Suppress a report](../how-to/suppress-a-report.md) silences one finding inline and records why.
- [Enforce boundaries](../how-to/boundaries.md) prevents modules in one layer from referencing another with `[[boundaries]]`.
- [Pair with blood lint](../how-to/pair-with-blood-lint.md) combines `blood check`, `blood lint`, and `oneg` locally and in CI.
- [Rules reference](../rules/index.md) documents all 21 rules (`ON101`–`ON602`).
- [Configuration](../configuration.md) and [Command line](../cli.md) document every setting, flag, and JSON field.
