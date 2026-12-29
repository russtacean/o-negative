---
title: o-negative
hide:
  - navigation
  - toc
---

<section class="oneg-hero" markdown="1">

<img class="oneg-hero-logo" src="assets/logo.svg" alt="" width="200" height="200">

<p class="oneg-hero-title">Blood code that is <span>easier to read and maintain</span>.</p>

<p class="oneg-hero-tagline">A companion linter for <code>blood lint</code>, written in Blood, covering structural complexity, test integrity, zero-RC traps, capability hygiene, and architectural boundaries.</p>

<div class="oneg-hero-actions" markdown="1">
[Get started](tutorial/getting-started.md){ .md-button .md-button--primary }
[Browse the rules](rules.md){ .md-button }
[GitHub](https://github.com/russtacean/o-negative){ .md-button }
</div>

</section>

<div class="grid cards" markdown>

-   **Rules**

    ---

    Flag [overly complex functions](rules/ON101.md), [hardcoded `/tmp` paths](rules/ON204.md), [unannotated `str` slices](rules/ON301.md), or [architectural boundary violations](rules/ON501.md). Choose the thresholds and selectors that fit your project.

-   **Cross-file checks**

    ---

    Index every function across the repository for duplicate body detection ([`ON103`](rules/ON103.md)), even when `--diff` restricts reported findings to changed files.

-   **Layered configuration**

    ---

    Discover the nearest `oneg.toml` (or `.oneg.toml`), inherit parent configs with `extend`, configure `[per-file-ignores]` and `[[boundaries]]`, and validate against `oneg.schema.json`.

-   **Pure & parallel**

    ---

    Fan out per-file lexing, parsing, fingerprinting, and rule checks across CPU cores with `std.tasks.par_map_dynamic`, then merge and sort findings deterministically.

</div>

For example, checking a repository with an overly complex function in `src/parser.blood`:

```console
$ oneg check .
src/parser.blood:42:1: warn[ON101] cognitive_complexity: `parse_stmt` has cognitive complexity 26 (max 20)
  hint: flatten nested branches with `let ... else` guard clauses or extract the `match` branch at line 58 into a helper
```

## Documentation

<div class="grid cards" markdown>

-   **Tutorial**

    ---

    Build `oneg` and run your first check on a Blood project.

    [Getting started →](tutorial/getting-started.md)

-   **How-to guides**

    ---

    Select rules, suppress a finding with a reason, enforce module boundaries, or pair with `blood lint`.

    [How-to guides →](how-to/index.md)

-   **Reference**

    ---

    Look up a rule, `oneg.toml` setting, CLI flag, or JSON report field.

    [Rule reference →](rules.md)

-   **Explanation**

    ---

    Read how the parallel pipeline, cross-file duplicate indexing, and fail-closed type tracking work.

    [How it works →](explanation/how-it-works.md)

</div>
