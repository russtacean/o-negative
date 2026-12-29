"""Verify rule registry parity, rule documentation structure, and oneg.toml schema examples."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from html.parser import HTMLParser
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
_FENCE_TITLE_RE: Final[re.Pattern[str]] = re.compile(r'\btitle=(?:"([^"]*)"|\'([^\']*)\')')
_LAZY_STUB_RE: Final[re.Pattern[str]] = re.compile(r"^\s*\.\.\.\s*$", re.MULTILINE)
_CASE_TAG_START_RE: Final[re.Pattern[str]] = re.compile(r"^[ \t]*<(details|div)\b", re.IGNORECASE)
_SUMMARY_RE: Final[re.Pattern[str]] = re.compile(r"<summary\b[^>]*>(.*?)</summary>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE: Final[re.Pattern[str]] = re.compile(r"<[^>]+>")
_RULES_TABLE_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"<!-- RULES_TABLE_START -->\n?(.*?)\n?<!-- RULES_TABLE_END -->",
    re.DOTALL,
)


@dataclass(frozen=True)
class _Fence:
    line: int
    lang: str
    info: str
    body: str


@dataclass(frozen=True)
class _RuleCase:
    line: int
    label: str
    expected_reported: bool
    toml_files: dict[Path, str]
    blood_files: dict[Path, str]
    cli_args: tuple[str, ...] = ()


class _StartTagParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tag: str | None = None
        self.attrs: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.tag is None:
            self.tag = tag.lower()
            self.attrs = {k.lower(): (v or "") for k, v in attrs}


def _parse_start_tag(tag_html: str) -> tuple[str | None, dict[str, str]]:
    parser = _StartTagParser()
    parser.feed(tag_html)
    parser.close()
    return parser.tag, parser.attrs


def _update_fence_state(
    line: str,
    in_fence: tuple[str, int] | None,
) -> tuple[tuple[str, int] | None, bool]:
    m = _FENCE_OPEN_RE.match(line)
    if m is None:
        return in_fence, False
    delim = m.group(2)
    rest = m.group(3)
    if in_fence is None:
        return (delim[0], len(delim)), True
    if delim[0] == in_fence[0] and len(delim) >= in_fence[1] and not rest.strip():
        return None, True
    return in_fence, False


def _find_example_bounds(lines: list[str]) -> tuple[int, int | None, int, int] | None:
    """Locate `## Example`, `Use instead:`, `Preferred` end (next `### ` or `## `), and section end."""
    in_fence: tuple[str, int] | None = None
    ex_start: int | None = None
    section_end = len(lines)

    for idx, line in enumerate(lines):
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            continue
        if line.startswith("## "):
            if ex_start is None and line.strip() == "## Example":
                ex_start = idx
            elif ex_start is not None:
                section_end = idx
                break

    if ex_start is None:
        return None

    marker: int | None = None
    in_fence = None
    for idx in range(ex_start + 1, section_end):
        in_fence, toggled = _update_fence_state(lines[idx], in_fence)
        if toggled or in_fence is not None:
            continue
        if lines[idx].strip() == "Use instead:":
            marker = idx
            break

    if marker is None:
        return ex_start, None, section_end, section_end

    preferred_end = section_end
    in_fence = None
    for idx in range(marker + 1, section_end):
        in_fence, toggled = _update_fence_state(lines[idx], in_fence)
        if toggled or in_fence is not None:
            continue
        if lines[idx].startswith("## ") or lines[idx].startswith("### "):
            preferred_end = idx
            break

    return ex_start, marker, preferred_end, section_end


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


def _expected_static_rules_table(rules: list[RuleEntry]) -> str:
    rows = [
        "| Code | Name | Group | Checks | Default | Cross-file |",
        "| --- | --- | --- | --- | --- | :---: |",
    ]
    for rule in rules:
        summary = rule["summary"].replace("|", r"\|")
        scope = "✓" if rule["cross_file"] else "—"
        rows.append(
            f"| [{rule['code']}]({rule['code']}.md) | `{rule['slug']}` | `{rule['group']}` "
            f"| {summary} | {rule['default_severity']} | {scope} |"
        )
    return "\n".join(rows)


def _check_rules_index(rules: list[RuleEntry]) -> list[str]:
    index_path = DOCS_DIR / "rules" / "index.md"
    if not index_path.is_file():
        return ["missing rules index page: docs/rules/index.md"]

    text = index_path.read_text(encoding="utf-8")
    match = _RULES_TABLE_BLOCK_RE.search(text)
    if match is None:
        return ["docs/rules/index.md: missing <!-- RULES_TABLE_START -->...<!-- RULES_TABLE_END --> block"]

    actual = match.group(1).strip()
    expected = _expected_static_rules_table(rules).strip()
    if actual != expected:
        return [
            "docs/rules/index.md: static rules table between <!-- RULES_TABLE_START --> and "
            "<!-- RULES_TABLE_END --> is out of sync with src/diagnostic.blood"
        ]

    print(f"ok: rules index (docs/rules/index.md static table matches {len(rules)} rules)")
    return []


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
        bounds = _find_example_bounds(lines)
        assert bounds is not None
        ex_start, marker, preferred_end, _ = bounds
        if marker is None:
            errors.append(f"{rel}: '## Example' section missing standalone 'Use instead:' divider")
        else:
            before = "\n".join(lines[ex_start + 1 : marker]).strip()
            after = "\n".join(lines[marker + 1 : preferred_end]).strip()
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


def _strip_indent(line: str, prefix: str) -> str:
    if not prefix:
        return line
    if line.startswith(prefix):
        return line[len(prefix) :]
    stripped_len = len(line) - len(line.lstrip(" \t"))
    return line[min(len(prefix), stripped_len) :]


def _extract_fences(lines: list[str], *, base_line: int) -> list[_Fence]:
    fences: list[_Fence] = []
    idx = 0
    while idx < len(lines):
        m = _FENCE_OPEN_RE.match(lines[idx])
        if m is None:
            idx += 1
            continue
        prefix, delim, rest = m.groups()
        info = rest.strip()
        start_line = base_line + idx
        idx += 1
        body: list[str] = []
        while idx < len(lines):
            close = _FENCE_OPEN_RE.match(lines[idx])
            if (
                close is not None
                and close.group(2)[0] == delim[0]
                and len(close.group(2)) >= len(delim)
                and not close.group(3).strip()
            ):
                idx += 1
                break
            body.append(_strip_indent(lines[idx], prefix))
            idx += 1
        words = info.split()
        lang = words[0].lower() if words else ""
        fences.append(_Fence(line=start_line, lang=lang, info=info, body="\n".join(body)))
    return fences


def _fence_title(info: str) -> str | None:
    match = _FENCE_TITLE_RE.search(info)
    if match is None:
        return None
    raw = match.group(1) if match.group(1) is not None else match.group(2)
    return raw.strip() if raw is not None else None


def _safe_rel_path(raw: str) -> Path | None:
    cleaned = raw.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/"):
        return None
    rel = Path(cleaned)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        return None
    return rel


def _build_case_files(
    rel: str,
    case_line: int,
    label: str,
    fences: list[_Fence],
    *,
    inherited_toml: dict[Path, str] | None = None,
) -> tuple[dict[Path, str], dict[Path, str], list[str]]:
    toml_files: dict[Path, str] = {}
    blood_files: dict[Path, str] = {}
    errors: list[str] = []
    untitled_blood_idx = 0

    for fence in fences:
        title = _fence_title(fence.info)
        if fence.lang == "toml":
            if title and title.endswith(".toml"):
                dest = _safe_rel_path(title)
                if dest is None:
                    errors.append(f"{rel}:{fence.line}: {label}: unsafe TOML title path {title!r}")
                    continue
            else:
                dest = Path("oneg.toml")
            if dest in toml_files:
                errors.append(f"{rel}:{fence.line}: {label}: duplicate TOML file path {dest.as_posix()!r}")
                continue
            toml_files[dest] = fence.body
        elif fence.lang == "blood":
            stub_match = _LAZY_STUB_RE.search(fence.body)
            if stub_match is not None:
                stub_offset = fence.body[: stub_match.start()].count("\n")
                stub_line = fence.line + 1 + stub_offset
                errors.append(
                    f"{rel}:{stub_line}: {label}: lazy '...' stub line in blood example; "
                    "replace with real executable Blood code"
                )
            if title and title.endswith(".blood"):
                dest = _safe_rel_path(title)
                if dest is None:
                    errors.append(f"{rel}:{fence.line}: {label}: unsafe Blood title path {title!r}")
                    continue
                if dest in blood_files:
                    errors.append(f"{rel}:{fence.line}: {label}: duplicate Blood file path {dest.as_posix()!r}")
                    continue
            else:
                while True:
                    untitled_blood_idx += 1
                    candidate = (
                        Path("src/example.blood")
                        if untitled_blood_idx == 1
                        else Path(f"src/example_{untitled_blood_idx}.blood")
                    )
                    if candidate not in blood_files:
                        dest = candidate
                        break
            blood_files[dest] = fence.body

    if not toml_files and inherited_toml:
        toml_files = dict(inherited_toml)

    if not blood_files:
        errors.append(f"{rel}:{case_line}: {label}: expected at least one ```blood example block")

    return toml_files, blood_files, errors


def _extract_summary_label(block_text: str, *, fallback: str) -> str:
    match = _SUMMARY_RE.search(block_text)
    if match is None:
        return fallback
    cleaned = " ".join(html.unescape(_HTML_TAG_RE.sub("", match.group(1))).split())
    return cleaned or fallback


def _extract_html_case_blocks(rel: str, lines: list[str]) -> tuple[list[_RuleCase], list[str]]:
    cases: list[_RuleCase] = []
    errors: list[str] = []
    in_fence: tuple[str, int] | None = None
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            idx += 1
            continue

        start_match = _CASE_TAG_START_RE.match(line)
        if start_match is None:
            idx += 1
            continue

        start_line = idx + 1
        tag_chunks = [line]
        while ">" not in tag_chunks[-1] and idx + 1 < len(lines):
            idx += 1
            tag_chunks.append(lines[idx])
        joined_open = "\n".join(tag_chunks)
        gt_pos = joined_open.find(">")
        if gt_pos == -1:
            errors.append(f"{rel}:{start_line}: malformed opening HTML tag")
            idx += 1
            continue

        open_tag_html = joined_open[: gt_pos + 1]
        remainder = joined_open[gt_pos + 1 :]
        tag, attrs = _parse_start_tag(open_tag_html)
        classes = set(attrs.get("class", "").split())

        is_details_case = tag == "details" and "oneg-case" in classes
        is_config_case = tag == "div" and "oneg-config-case" in classes
        if not is_details_case and not is_config_case:
            idx += 1
            continue

        has_reported = "reported" in classes
        has_accepted = "accepted" in classes
        if has_reported and has_accepted:
            errors.append(f"{rel}:{start_line}: <{tag}> case cannot have both 'reported' and 'accepted' classes")
            idx += 1
            continue
        if is_details_case and not (has_reported or has_accepted):
            errors.append(f"{rel}:{start_line}: <details class='oneg-case'> must include 'reported' or 'accepted'")
            idx += 1
            continue
        if is_config_case and not (has_reported or has_accepted):
            idx += 1
            continue

        expected_reported = has_reported
        open_re = re.compile(rf"<{tag}\b", re.IGNORECASE)
        close_re = re.compile(rf"</{tag}\s*>", re.IGNORECASE)
        token_re = re.compile(rf"<{tag}\b|</{tag}\s*>", re.IGNORECASE)

        depth = 1
        block_lines: list[str] = []
        block_base_line = idx + 1

        # Inspect any content on the same line after the opening tag.
        if remainder:
            closed_on_open_line = False
            for tok in token_re.finditer(remainder):
                if open_re.match(tok.group(0)):
                    depth += 1
                elif close_re.match(tok.group(0)):
                    depth -= 1
                    if depth == 0:
                        block_lines.append(remainder[: tok.start()])
                        closed_on_open_line = True
                        break
            if not closed_on_open_line:
                block_lines.append(remainder)
        else:
            block_base_line = idx + 2

        idx += 1
        inner_fence: tuple[str, int] | None = None
        while depth > 0 and idx < len(lines):
            cur = lines[idx]
            inner_fence, inner_toggled = _update_fence_state(cur, inner_fence)
            if inner_toggled or inner_fence is not None:
                block_lines.append(cur)
                idx += 1
                continue
            closed = False
            for tok in token_re.finditer(cur):
                if open_re.match(tok.group(0)):
                    depth += 1
                elif close_re.match(tok.group(0)):
                    depth -= 1
                    if depth == 0:
                        prefix = cur[: tok.start()]
                        if prefix.strip():
                            block_lines.append(prefix)
                        closed = True
                        break
            if not closed:
                block_lines.append(cur)
            idx += 1

        if depth != 0:
            errors.append(f"{rel}:{start_line}: unclosed <{tag}> case block")
            continue

        raw_cli_args = attrs.get("data-cli-args", "").strip()
        cli_args: tuple[str, ...] = ()
        if raw_cli_args:
            try:
                cli_args = tuple(shlex.split(raw_cli_args))
            except ValueError as exc:
                errors.append(f"{rel}:{start_line}: invalid data-cli-args {raw_cli_args!r}: {exc}")
                continue

        kind_word = "reported" if expected_reported else "accepted"
        if is_details_case:
            label = _extract_summary_label("\n".join(block_lines), fallback=f"details.oneg-case ({kind_word})")
        else:
            label = f"div.oneg-config-case ({kind_word})"

        fences = _extract_fences(block_lines, base_line=block_base_line)
        toml_files, blood_files, file_errors = _build_case_files(rel, start_line, label, fences)
        errors.extend(file_errors)
        if not file_errors:
            cases.append(
                _RuleCase(
                    line=start_line,
                    label=label,
                    expected_reported=expected_reported,
                    toml_files=toml_files,
                    blood_files=blood_files,
                    cli_args=cli_args,
                )
            )

    return cases, errors


def _extract_rule_cases(path: Path) -> tuple[list[_RuleCase], list[str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    rel = path.relative_to(REPO_ROOT).as_posix()
    cases: list[_RuleCase] = []
    errors: list[str] = []

    bounds = _find_example_bounds(lines)
    if bounds is not None:
        ex_start, marker, preferred_end, _ = bounds
        if marker is not None:
            flagged_lines = lines[ex_start + 1 : marker]
            flagged_fences = _extract_fences(flagged_lines, base_line=ex_start + 2)
            flagged_toml, flagged_blood, flagged_errors = _build_case_files(
                rel,
                ex_start + 1,
                "## Example (Flagged)",
                flagged_fences,
            )
            errors.extend(flagged_errors)
            if not flagged_errors:
                cases.append(
                    _RuleCase(
                        line=ex_start + 1,
                        label="## Example (Flagged)",
                        expected_reported=True,
                        toml_files=flagged_toml,
                        blood_files=flagged_blood,
                    )
                )

            preferred_lines = lines[marker + 1 : preferred_end]
            preferred_fences = _extract_fences(preferred_lines, base_line=marker + 2)
            preferred_toml, preferred_blood, preferred_errors = _build_case_files(
                rel,
                marker + 1,
                "## Example (Preferred)",
                preferred_fences,
                inherited_toml=flagged_toml,
            )
            errors.extend(preferred_errors)
            if not preferred_errors:
                cases.append(
                    _RuleCase(
                        line=marker + 1,
                        label="## Example (Preferred)",
                        expected_reported=False,
                        toml_files=preferred_toml,
                        blood_files=preferred_blood,
                    )
                )

    html_cases, html_errors = _extract_html_case_blocks(rel, lines)
    cases.extend(html_cases)
    errors.extend(html_errors)
    return cases, errors


def _run_rule_case(binary: Path, rule_code: str, rel: str, case: _RuleCase) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="oneg-doc-case-") as tmp_str:
        tmp_dir = Path(tmp_str).resolve()
        # Anchor upward config discovery at tmp_dir so parent configs never leak in.
        (tmp_dir / ".git").mkdir()

        for file_rel, content in (*case.toml_files.items(), *case.blood_files.items()):
            dest = tmp_dir / file_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content if content.endswith("\n") else f"{content}\n", encoding="utf-8")

        env = {**os.environ, "HOME": str(tmp_dir), "PWD": str(tmp_dir)}
        cmd = [str(binary), "check", "--json", *case.cli_args, "."]
        proc = subprocess.run(cmd, cwd=tmp_dir, env=env, capture_output=True, text=True, check=False)

    if proc.returncode not in (0, 1):
        stderr = proc.stderr.strip() or proc.stdout.strip()
        return [
            f"{rel}:{case.line}: {case.label}: {binary.name} exited {proc.returncode}: {stderr}"
        ]

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return [f"{rel}:{case.line}: {case.label}: {binary.name} emitted invalid JSON: {exc}"]

    findings = payload.get("findings")
    if not isinstance(findings, list):
        return [f"{rel}:{case.line}: {case.label}: {binary.name} JSON missing 'findings' list"]

    matching = [f for f in findings if isinstance(f, dict) and f.get("code") == rule_code]
    if case.expected_reported and not matching:
        actual = (
            ", ".join(
                f"{f.get('code')} ({f.get('file')}:{f.get('line')}: {f.get('message')})"
                for f in findings
                if isinstance(f, dict)
            )
            or "none"
        )
        return [
            f"{rel}:{case.line}: {case.label}: expected {rule_code} to be reported, "
            f"but got none (actual findings: {actual})"
        ]
    if not case.expected_reported and matching:
        unexpected = "; ".join(
            f"{f.get('file')}:{f.get('line')}: {f.get('message')}" for f in matching
        )
        return [
            f"{rel}:{case.line}: {case.label}: expected {rule_code} NOT to be reported, "
            f"but got: {unexpected}"
        ]
    return []


def _check_rule_examples(rules: list[RuleEntry], binary: Path, *, required: bool = False) -> list[str]:
    if not binary.exists():
        if required:
            return [f"binary not found: {binary}"]
        print(f"skip: executable rule examples ({binary} not built)")
        return []

    resolved_binary = binary.resolve()
    rules_dir = DOCS_DIR / "rules"
    if not rules_dir.is_dir():
        return [f"missing rules directory: {rules_dir}"]

    errors: list[str] = []
    total_cases = 0
    pages_checked = 0

    for rule in rules:
        code = rule["code"]
        path = rules_dir / f"{code}.md"
        if not path.is_file():
            continue
        pages_checked += 1
        rel = path.relative_to(REPO_ROOT).as_posix()
        cases, extract_errors = _extract_rule_cases(path)
        errors.extend(extract_errors)
        for case in cases:
            total_cases += 1
            errors.extend(_run_rule_case(resolved_binary, code, rel, case))

    if not errors:
        print(
            f"ok: executable rule examples ({total_cases} cases across {pages_checked} rule pages "
            f"verified with {binary.name})"
        )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate o-negative docs, rule pages, and JSON Schema.")
    parser.add_argument(
        "--binary",
        type=Path,
        default=None,
        help="Path to compiled oneg binary for parity and executable example checks (defaults to ./oneg if present).",
    )
    parser.add_argument(
        "--skip-examples",
        action="store_true",
        help="Skip executing rule page examples against the oneg binary.",
    )
    args = parser.parse_args()

    rules = rule_entries(REPO_ROOT)
    binary = args.binary if args.binary is not None else REPO_ROOT / "oneg"

    errors: list[str] = []
    errors.extend(_check_binary_parity(rules, binary, required=args.binary is not None))
    errors.extend(_check_rule_pages(rules))
    errors.extend(_check_rules_index(rules))
    validator, schema_errors = _load_and_check_schema(rules)
    errors.extend(schema_errors)
    if validator is not None:
        errors.extend(_check_toml_configs(validator))
    if args.skip_examples:
        print("skip: executable rule examples (--skip-examples)")
    elif binary.exists() or args.binary is None:
        errors.extend(_check_rule_examples(rules, binary, required=args.binary is not None))

    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
