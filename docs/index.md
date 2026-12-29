---
title: Companion linter for Blood
hide:
  - navigation
  - toc
---

# o-negative

<section class="oneg-hero" markdown="1">
<img class="oneg-hero-logo" src="assets/logo.svg" alt="" width="200" height="200">

<p class="oneg-hero-title">Blood code that is <span>easier to read and maintain</span>.</p>

<p class="oneg-hero-tagline">A companion linter for <code>blood lint</code>, written in Blood, that checks structure, tests, ownership, effects, boundaries, and concurrency.</p>

<div class="oneg-hero-actions" markdown="1">
[Get started](tutorial/getting-started.md){ .md-button .md-button--primary }
[Browse the rules](rules/index.md){ .md-button }
[GitHub](https://github.com/russtacean/o-negative){ .md-button }
</div>

</section>

<div class="grid cards" markdown>

-   **Rules**

    ---

    Catch [complex functions](rules/ON101.md), [unannotated `str` slices](rules/ON301.md), [broad `Host` capabilities](rules/ON401.md), [module boundary violations](rules/ON501.md), and [blocking calls inside a lock](rules/ON601.md). Choose the rules and thresholds that fit your project.

-   **Cross-file checks**

    ---

    Scan the whole repository, tests included, so duplicate detection ([`ON103`](rules/ON103.md)) sees every function — even when `--diff` limits output to changed files.

-   **Project configuration**

    ---

    Set thresholds, rule selectors, `[per-file-ignores]`, and `[[boundaries]]` in `oneg.toml`. Share settings across packages in a workspace with `extend`.

-   **Fast and deterministic**

    ---

    Analyzes `.blood` files in parallel across CPU cores and prints diagnostics in a deterministic order for local checks, CI, and JSON tooling. Checks Blood's own ~4.7M-line repository (6,661 files) in ~0.64s on a 10-core Apple M1 Pro.

</div>

For example, checking `src/cache.blood` where `reload_cache` reads a file while holding a mutex lock:

```console
$ oneg check .
src/cache.blood:5:22: warn[ON601] blocking_in_lock: blocking call `std.sys.Fs.read_text` inside mutex lock in `reload_cache`
  hint: release the lock before performing blocking I/O, sleep, or channel waits
```

## Documentation

<div class="grid cards" markdown>

-   **Tutorial**

    ---

    Build `oneg` and run your first check on a Blood project.

    [Getting started →](tutorial/getting-started.md)

-   **How-to guides**

    ---

    Select rules, suppress a report with a reason, enforce module boundaries, or pair with `blood lint`.

    [How-to guides →](how-to/index.md)

-   **Reference**

    ---

    Look up a rule, `oneg.toml` setting, CLI flag, or JSON report field.

    [Rule reference →](rules/index.md)

-   **Explanation**

    ---

    Read how parallel analysis, cross-file duplicate checks, and local type tracking work.

    [How it works →](explanation/how-it-works.md)

</div>
