# Changelog

All notable changes to `o-negative` (`oneg`) are documented in this file.

## [0.1.0] - Unreleased

### Added

- 28 built-in static analysis rules across six groups (`ON1xx`–`ON6xx`):
  - `ON1xx` (Structure & control flow): `ON101` (`cognitive_complexity`), `ON102` (`deep_nesting`), `ON103` (`duplicate_function_body`), `ON104` (`matchable_if_chain`), `ON105` (`matchable_or_chain`).
  - `ON2xx` (Suppressions & tests): `ON201` (`suppression_without_reason`), `ON202` (`blanket_suppression`), `ON203` (`unused_suppression`), `ON204` (`hardcoded_tmp_path`), `ON205` (`unasserted_verify_call`), `ON206` (`wall_clock_sleep_in_test`).
  - `ON3xx` (Ownership & visibility): `ON301` (`unannotated_str_slice`), `ON302` (`clone_on_borrowed_key`), `ON303` (`str_clear_in_pure`), `ON304` (`bare_item_visibility`).
  - `ON4xx` (Effects & capabilities): `ON401` (`broad_host_effect`), `ON402` (`raw_libc_effect`), `ON403` (`live_layer_in_test`), `ON404` (`live_layer_in_fn`), `ON405` (`shadowed_provide`), `ON406` (`broad_effect_row`), `ON407` (`ambient_dbg_call`).
  - `ON5xx` (Boundaries): `ON501` (`boundary_violation`).
  - `ON6xx` (Concurrency): `ON601` (`blocking_in_lock`), `ON602` (`blocking_in_defer`), `ON603` (`nested_mutex_lock`), `ON604` (`split_atomic_rmw`), `ON605` (`busy_wait_sleep`).
- Parallel per-file analysis across CPU cores with deterministic cross-file `ON103` duplicate detection, finding sort order, and error ordering.
- Layered `oneg.toml` (and `.oneg.toml`) configuration with upward discovery to `workspace.blood` or `.git`, `extend` inheritance (cycle- and depth-checked), `[thresholds]` (including `max_needs` for `ON406`), `[rules]`, `[files]`, `[per-file-ignores]`, declarative `[[boundaries]]`, user-global fallback (`~/.config/oneg/oneg.toml`), and Draft-07 JSON Schema (`oneg.schema.json`, covering all 62 `RuleSelector` values across 6 groups, 28 codes, and 28 slugs).
- Standalone CLI (`oneg check`, `oneg rules`, `oneg explain`, `oneg help`, `--version`, `--completions`) with `--json` (`schema_version: 1`), `--diff <REF>`, `--max-findings`, `--strict`, `--config`, `--max-complexity`, `--allow`, `--deny`, and clean `BrokenPipe` handling.
- Mandatory-reason inline suppressions (`// oneg: allow(...) -- <reason>` and `// oneg: allow-file(...) -- <reason>`) enforced by suppression rules `ON201`–`ON203`.
