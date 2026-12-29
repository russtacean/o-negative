# Changelog

All notable changes to `o-negative` (`oneg`) are documented in this file.

## [0.1.0] - Unreleased

### Added

- 21 built-in static analysis rules across five families:
  - `ON1xx` (structural rot): `ON101` (`cognitive_complexity`), `ON102` (`deep_nesting`), `ON103` (`duplicate_function_body`), `ON104` (`matchable_if_chain`), `ON105` (`matchable_or_chain`).
  - `ON2xx` (anti-gaming & test integrity): `ON201` (`suppression_without_reason`), `ON202` (`blanket_suppression`), `ON203` (`unused_suppression`), `ON204` (`hardcoded_tmp_path`), `ON205` (`unasserted_verify_call`), `ON206` (`wall_clock_sleep_in_test`).
  - `ON3xx` (zero-RC & visibility traps): `ON301` (`unannotated_str_slice`), `ON302` (`clone_on_borrowed_key`), `ON303` (`str_clear_in_pure`), `ON304` (`bare_item_visibility`).
  - `ON4xx` (effect & capability hygiene): `ON401` (`broad_host_effect`), `ON402` (`raw_libc_effect`), `ON403` (`live_layer_in_test`).
  - `ON5xx` (boundaries & concurrency): `ON501` (`boundary_violation`), `ON502` (`blocking_in_lock`), `ON503` (`blocking_in_defer`).
- Parallel per-file analysis using `std.tasks.par_map_dynamic` with deterministic cross-file `ON103` duplicate detection, finding sort order, and error ordering.
- Layered `oneg.toml` (and `.oneg.toml`) configuration with upward discovery to `workspace.blood` or `.git`, `extend` inheritance (cycle- and depth-checked), `[thresholds]`, `[rules]`, `[files]`, `[per-file-ignores]`, declarative `[[boundaries]]`, user-global fallback (`~/.config/oneg/oneg.toml`), and Draft-07 JSON Schema (`oneg.schema.json`).
- Standalone CLI (`oneg check`, `oneg rules`, `oneg explain`, `oneg help`, `--version`, `--completions`) with `--json` (`schema_version: 1`), `--diff <REF>`, `--max-findings`, `--strict`, `--config`, `--max-complexity`, `--allow`, `--deny`, and clean `BrokenPipe` handling.
- Mandatory-reason inline suppressions (`// oneg: allow(...) -- <reason>` and `// oneg: allow-file(...) -- <reason>`) enforced by meta-rules `ON201`–`ON203`.
