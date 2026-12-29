"""Verify rule registry parity, rule documentation structure, and oneg.toml schema examples."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Final

from jsonschema import Draft7Validator

DOCS_DIR: Final[Path] = Path(__file__).resolve().parent
REPO_ROOT: Final[Path] = DOCS_DIR.parent

if str(DOCS_DIR) not in sys.path:
    sys.path.insert(0, str(DOCS_DIR))

from rules_data import GROUPS, RuleEntry, rule_entries

REQUIRED_HEADINGS: Final[tuple[str, ...]] = (
    "## Why is this bad?",
    "## Example",
    "## What it does",
)

NON_ONEG_TOML_ROOTS: Final[frozenset[str]] = frozenset(
    {"project", "tool", "build-system", "package", "dependencies", "workspace"}
)

SKIP_DIRS: Final[frozenset[str]] = frozenset({"_build", ".venv", "_derived", "groups", "__pycache__"})

_FENCE_OPEN_RE: Final[re.Pattern[str]] = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
_RST_TOML_RE: Final[re.Pattern[str]] = re.compile(r"^([ \t]*)\.\.\s+code-block::\s+toml\b(.*)$")


def _check_binary_parity(rules: list[RuleEntry], binary: Path, *, required: bool) -> list[str]:
    if not binary.exists():
        if required:
            return [f"binary not found: {binary}"]
        print(f"skip: binary parity check ({binary} not built)")
        return []

    proc = subprocess.run(
        [str(binary), "rules", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return [f"{binary} rules --json exited {proc.returncode}: {proc.stderr.strip()}"]

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return [f"{binary} rules --json emitted invalid JSON: {exc}"]

    errors: list[str] = []
    if payload.get("schema_version") != 1:
        errors.append(f"unexpected rules JSON schema_version: {payload.get('schema_version')!r}")

    cli_rules = payload.get("rules")
    if not isinstance(cli_rules, list):
        return [*errors, "rules JSON missing 'rules' array"]

    expected = [
        {
            "code": r["code"],
            "slug": r["slug"],
            "group": r["group"],
            "default_severity": r["default_severity"],
            "summary": r["summary"],
        }
        for r in rules
    ]
    if len(cli_rules) != len(expected):
        errors.append(f"rule count mismatch: rules_data.py has {len(expected)}, binary has {len(cli_rules)}")
        return errors

    for idx, (doc_rule, cli_rule) in enumerate(zip(expected, cli_rules, strict=True)):
        for field in ("code", "slug", "group", "default_severity", "summary"):
            if doc_rule[field] != cli_rule.get(field):
                errors.append(
                    f"rule[{idx}] ({doc_rule['code']}) field '{field}' mismatch: "
                    f"rules_data.py={doc_rule[field]!r} vs binary={cli_rule.get(field)!r}"
                )
    if not errors:
        print(f"ok: binary parity ({len(expected)} rules match {binary.name} rules --json)")
    return errors


def _check_rule_pages(rules: list[RuleEntry]) -> list[str]:
    rules_dir = DOCS_DIR / "rules"
    if not rules_dir.is_dir():
        return [f"missing rules directory: {rules_dir}"]

    errors: list[str] = []
    expected_files = {f"{r['code']}.md" for r in rules}
    actual_files = {p.name for p in rules_dir.glob("ON*.md")}

    for missing in sorted(expected_files - actual_files):
        errors.append(f"missing rule page: docs/rules/{missing}")
    for extra in sorted(actual_files - expected_files):
        errors.append(f"unexpected rule page not in src/diagnostic.blood: docs/rules/{extra}")

    for rule in rules:
        path = rules_dir / f"{rule['code']}.md"
        if not path.is_file():
            continue
        errors.extend(_check_single_rule_page(path))

    if not errors:
        print(f"ok: rule pages ({len(rules)} files verified)")
    return errors


def _check_single_rule_page(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    rel = path.relative_to(REPO_ROOT).as_posix()
    errors: list[str] = []

    headings: dict[str, int] = {}
    heading_order: list[tuple[str, int]] = []
    in_fence: tuple[str, int] | None = None

    for idx, line in enumerate(lines):
        m = _FENCE_OPEN_RE.match(line)
        if m is not None:
            delim = m.group(2)
            if in_fence is None:
                in_fence = (delim[0], len(delim))
            elif delim[0] == in_fence[0] and len(delim) >= in_fence[1] and not m.group(3).strip():
                in_fence = None
            continue
        if in_fence is None and line.startswith("## "):
            heading = line.strip()
            headings.setdefault(heading, idx)
            heading_order.append((heading, idx))

    for required in REQUIRED_HEADINGS:
        if required not in headings:
            errors.append(f"{rel}: missing required heading '{required}'")

    if "## Example" in headings:
        ex_start = headings["## Example"]
        ex_end = next((idx for _, idx in heading_order if idx > ex_start), len(lines))
        marker: int | None = None
        in_fence = None
        for idx in range(ex_start + 1, ex_end):
            line = lines[idx]
            m = _FENCE_OPEN_RE.match(line)
            if m is not None:
                delim = m.group(2)
                if in_fence is None:
                    in_fence = (delim[0], len(delim))
                elif delim[0] == in_fence[0] and len(delim) >= in_fence[1] and not m.group(3).strip():
                    in_fence = None
                continue
            if in_fence is None and line.strip() == "Use instead:":
                marker = idx
                break
        if marker is None:
            errors.append(f"{rel}: '## Example' section missing standalone 'Use instead:' divider")
        else:
            before = "\n".join(lines[ex_start + 1 : marker]).strip()
            after = "\n".join(lines[marker + 1 : ex_end]).strip()
            if not before:
                errors.append(f"{rel}: '## Example' has no content before 'Use instead:'")
            if not after:
                errors.append(f"{rel}: '## Example' has no content after 'Use instead:'")

    return errors


def _load_and_check_schema(rules: list[RuleEntry]) -> tuple[Draft7Validator | None, list[str]]:
    schema_path = REPO_ROOT / "oneg.schema.json"
    if not schema_path.is_file():
        return None, ["missing oneg.schema.json"]

    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [f"oneg.schema.json is invalid JSON: {exc}"]

    try:
        Draft7Validator.check_schema(schema)
    except Exception as exc:  # noqa: BLE001
        return None, [f"oneg.schema.json failed Draft-07 schema check: {exc}"]

    errors: list[str] = []
    enum_vals = schema.get("definitions", {}).get("RuleSelector", {}).get("enum")
    if not isinstance(enum_vals, list):
        errors.append("oneg.schema.json missing definitions.RuleSelector.enum list")
    else:
        if len(enum_vals) != len(set(enum_vals)):
            errors.append("oneg.schema.json definitions.RuleSelector.enum contains duplicates")
        expected_selectors = set(GROUPS) | {r["code"] for r in rules} | {r["slug"] for r in rules}
        actual_selectors = set(enum_vals)
        missing = sorted(expected_selectors - actual_selectors)
        extra = sorted(actual_selectors - expected_selectors)
        if missing:
            errors.append(f"oneg.schema.json RuleSelector missing selectors: {missing}")
        if extra:
            errors.append(f"oneg.schema.json RuleSelector has unknown selectors: {extra}")

    validator = Draft7Validator(schema)
    if not errors:
        print(f"ok: oneg.schema.json ({len(expected_selectors)} RuleSelector values)")
    return validator, errors


def _validate_toml_doc(validator: Draft7Validator, label: str, text: str) -> list[str]:
    try:
        parsed = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return [f"{label}: invalid TOML: {exc}"]

    errors: list[str] = []
    for err in sorted(validator.iter_errors(parsed), key=lambda e: list(e.absolute_path)):
        path_str = ".".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"{label}: schema error at {path_str}: {err.message}")
    return errors


def _extract_markdown_toml_blocks(path: Path) -> list[tuple[int, str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[tuple[int, str, str]] = []
    idx = 0
    while idx < len(lines):
        m = _FENCE_OPEN_RE.match(lines[idx])
        if m is None:
            idx += 1
            continue
        indent = len(m.group(1))
        delim = m.group(2)
        info = m.group(3).strip()
        start_line = idx + 1
        idx += 1
        body: list[str] = []
        while idx < len(lines):
            close = _FENCE_OPEN_RE.match(lines[idx])
            if close is not None and close.group(2)[0] == delim[0] and len(close.group(2)) >= len(delim) and not close.group(3).strip():
                idx += 1
                break
            line = lines[idx]
            body.append(line[min(indent, len(line) - len(line.lstrip(" "))) :])
            idx += 1
        words = info.split()
        if words and words[0].lower() == "toml":
            blocks.append((start_line, info, "\n".join(body)))
    return blocks


def _extract_rst_toml_blocks(path: Path) -> list[tuple[int, str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks: list[tuple[int, str, str]] = []
    idx = 0
    while idx < len(lines):
        m = _RST_TOML_RE.match(lines[idx])
        if m is None:
            idx += 1
            continue
        base_indent = len(m.group(1))
        start_line = idx + 1
        idx += 1
        # Skip directive options like :caption:
        while idx < len(lines) and lines[idx].strip().startswith(":"):
            idx += 1
        while idx < len(lines) and not lines[idx].strip():
            idx += 1
        body: list[str] = []
        block_indent: int | None = None
        while idx < len(lines):
            line = lines[idx]
            if not line.strip():
                body.append("")
                idx += 1
                continue
            cur_indent = len(line) - len(line.lstrip(" "))
            if cur_indent <= base_indent:
                break
            if block_indent is None:
                block_indent = cur_indent
            body.append(line[min(block_indent, cur_indent) :])
            idx += 1
        blocks.append((start_line, "toml", "\n".join(body).strip()))
    return blocks


def _should_skip_toml_block(info: str, body: str) -> bool:
    tokens = {tok.lower() for tok in info.split()}
    if "invalid" in tokens or "no-validate" in tokens:
        return True
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(("# invalid", "# skip-schema")):
            return True
        break
    return False


def _check_toml_configs(validator: Draft7Validator) -> list[str]:
    errors: list[str] = []

    repo_cfg = REPO_ROOT / "oneg.toml"
    if not repo_cfg.is_file():
        errors.append("missing root oneg.toml")
    else:
        errors.extend(_validate_toml_doc(validator, "oneg.toml", repo_cfg.read_text(encoding="utf-8")))

    validated_snippets = 0
    for path in sorted(DOCS_DIR.rglob("*")):
        if not path.is_file() or path.suffix not in {".md", ".rst"}:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(DOCS_DIR).parts):
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        blocks = _extract_markdown_toml_blocks(path) if path.suffix == ".md" else _extract_rst_toml_blocks(path)
        for line_no, info, body in blocks:
            if not body.strip() or _should_skip_toml_block(info, body):
                continue
            try:
                parsed = tomllib.loads(body)
            except tomllib.TOMLDecodeError as exc:
                errors.append(f"{rel}:{line_no}: invalid TOML snippet: {exc}")
                continue
            if not parsed or (set(parsed) & NON_ONEG_TOML_ROOTS):
                continue
            validated_snippets += 1
            errors.extend(_validate_toml_doc(validator, f"{rel}:{line_no}", body))

    if not errors:
        print(f"ok: schema validation (oneg.toml + {validated_snippets} docs TOML snippets)")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate o-negative docs, rule pages, and JSON Schema.")
    parser.add_argument(
        "--binary",
        type=Path,
        default=None,
        help="Path to compiled oneg binary for rules --json parity check (defaults to ./oneg if present).",
    )
    args = parser.parse_args()

    rules = rule_entries(REPO_ROOT)
    binary = args.binary if args.binary is not None else REPO_ROOT / "oneg"

    errors: list[str] = []
    errors.extend(_check_binary_parity(rules, binary, required=args.binary is not None))
    errors.extend(_check_rule_pages(rules))
    validator, schema_errors = _load_and_check_schema(rules)
    errors.extend(schema_errors)
    if validator is not None:
        errors.extend(_check_toml_configs(validator))

    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
