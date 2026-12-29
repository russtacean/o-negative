"""Derive rule metadata directly from src/diagnostic.blood for Sphinx and docs checks."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Final, TypedDict

_ROOT: Final[Path] = Path(__file__).resolve().parents[1]

GROUPS: Final[dict[str, tuple[str, str]]] = {
    "ON1xx": ("Structure & control flow", "Structure & control flow"),
    "ON2xx": ("Suppressions & tests", "Suppressions & tests"),
    "ON3xx": ("Ownership & visibility", "Ownership & visibility"),
    "ON4xx": ("Effects & capabilities", "Effects & capabilities"),
    "ON5xx": ("Boundaries", "Boundaries"),
    "ON6xx": ("Concurrency", "Concurrency"),
}

_CROSS_FILE_RULES: Final[frozenset[str]] = frozenset({"ON103"})

_SEVERITY_MAP: Final[dict[str, str]] = {
    "Warn": "warn",
    "Advice": "advice",
}

_ALL_IDS_RE: Final[re.Pattern[str]] = re.compile(
    r"priv fn all_rule_ids\(\) -> Vec<RuleId> \{\s*\[(.*?)\]\s*\}",
    re.DOTALL,
)

_RULE_INFO_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"priv fn rule_info\(id: RuleId\) -> RuleInfo \{\s*match id \{(.*?)\n    \}\n\}",
    re.DOTALL,
)

_RULE_INFO_ROW_RE: Final[re.Pattern[str]] = re.compile(
    r"""
    \.(?P<id>ON\d{3})\s*=>\s*RuleInfo\s*\{
    \s*code:\s*"(?P<code>ON\d{3})",
    \s*slug:\s*"(?P<slug>[a-z0-9_]+)",
    \s*group:\s*\.(?P<group>ON\dxx),
    \s*default_severity:\s*\.(?P<severity>Warn|Advice)\s*
    \}
    """,
    re.VERBOSE,
)

_RULE_DOCS_START_RE: Final[re.Pattern[str]] = re.compile(
    r"priv fn rule_docs\(id: RuleId\) -> \(str, str, str, str\) \{\s*match id \{",
)

_RULE_ARM_RE: Final[re.Pattern[str]] = re.compile(r"\.(ON\d{3})\s*=>\s*\(")

_ESCAPES: Final[dict[str, str]] = {
    '"': '"',
    "'": "'",
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "0": "\0",
}


class RuleEntry(TypedDict):
    code: str
    slug: str
    group: str
    family: str
    group_title: str
    short_group: str
    default_severity: str
    cross_file: bool
    summary: str
    rationale: str
    bad_example: str
    good_example: str


def _parse_all_rule_ids(source: str) -> list[str]:
    match = _ALL_IDS_RE.search(source)
    if match is None:
        msg = "src/diagnostic.blood: could not locate all_rule_ids()"
        raise ValueError(msg)
    ids = re.findall(r"\.(ON\d{3})\b", match.group(1))
    if not ids:
        msg = "src/diagnostic.blood: all_rule_ids() returned no rule identifiers"
        raise ValueError(msg)
    return ids


def _parse_rule_info(source: str) -> dict[str, tuple[str, str, str, str]]:
    block = _RULE_INFO_BLOCK_RE.search(source)
    if block is None:
        msg = "src/diagnostic.blood: could not locate rule_info()"
        raise ValueError(msg)
    info: dict[str, tuple[str, str, str, str]] = {}
    for line in block.group(1).splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        row = _RULE_INFO_ROW_RE.fullmatch(stripped)
        if row is None:
            msg = f"src/diagnostic.blood: unrecognized rule_info arm: {stripped!r}"
            raise ValueError(msg)
        rule_id = row.group("id")
        code = row.group("code")
        if rule_id != code:
            msg = f"src/diagnostic.blood: rule_info key {rule_id} disagrees with code {code}"
            raise ValueError(msg)
        info[rule_id] = (
            code,
            row.group("slug"),
            row.group("group"),
            _SEVERITY_MAP[row.group("severity")],
        )
    return info


def _scan_string_literal(text: str, pos: int) -> tuple[str, int]:
    if pos >= len(text) or text[pos] != '"':
        msg = f"expected string literal at offset {pos}"
        raise ValueError(msg)
    pos += 1
    chars: list[str] = []
    while pos < len(text):
        ch = text[pos]
        if ch == '"':
            return "".join(chars), pos + 1
        if ch == "\\":
            pos += 1
            if pos >= len(text):
                msg = "unterminated escape sequence in string literal"
                raise ValueError(msg)
            esc = text[pos]
            if esc not in _ESCAPES:
                msg = f"unsupported escape sequence \\{esc} in rule_docs()"
                raise ValueError(msg)
            chars.append(_ESCAPES[esc])
            pos += 1
            continue
        chars.append(ch)
        pos += 1
    msg = "unterminated string literal in rule_docs()"
    raise ValueError(msg)


def _skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos] in " \t\r\n":
        pos += 1
    return pos


def _parse_rule_docs(source: str) -> dict[str, tuple[str, str, str, str]]:
    start_match = _RULE_DOCS_START_RE.search(source)
    if start_match is None:
        msg = "src/diagnostic.blood: could not locate rule_docs()"
        raise ValueError(msg)
    pos = start_match.end()
    docs: dict[str, tuple[str, str, str, str]] = {}
    while pos < len(source):
        pos = _skip_ws(source, pos)
        if pos >= len(source) or source[pos] == "}":
            break
        arm = _RULE_ARM_RE.match(source, pos)
        if arm is None:
            snippet = source[pos : pos + 40]
            msg = f"src/diagnostic.blood: unexpected token in rule_docs(): {snippet!r}"
            raise ValueError(msg)
        rule_id = arm.group(1)
        pos = arm.end()
        fields: list[str] = []
        for idx in range(4):
            pos = _skip_ws(source, pos)
            value, pos = _scan_string_literal(source, pos)
            fields.append(value)
            pos = _skip_ws(source, pos)
            if idx < 3:
                if pos >= len(source) or source[pos] != ",":
                    msg = f"src/diagnostic.blood: expected ',' after field {idx} of {rule_id}"
                    raise ValueError(msg)
                pos += 1
        pos = _skip_ws(source, pos)
        if pos >= len(source) or source[pos] != ")":
            msg = f"src/diagnostic.blood: expected ')' closing rule_docs arm for {rule_id}"
            raise ValueError(msg)
        pos += 1
        docs[rule_id] = (fields[0], fields[1], fields[2], fields[3])
    return docs


def rule_entries(root: Path = _ROOT) -> list[RuleEntry]:
    """Return all built-in rules parsed from src/diagnostic.blood in canonical code order."""
    diagnostic = (root / "src" / "diagnostic.blood").read_text(encoding="utf-8")
    ordered_ids = _parse_all_rule_ids(diagnostic)
    info_map = _parse_rule_info(diagnostic)
    docs_map = _parse_rule_docs(diagnostic)

    id_set = set(ordered_ids)
    if set(info_map) != id_set:
        msg = f"rule_info() keys {sorted(info_map)} do not match all_rule_ids() {sorted(id_set)}"
        raise ValueError(msg)
    if set(docs_map) != id_set:
        msg = f"rule_docs() keys {sorted(docs_map)} do not match all_rule_ids() {sorted(id_set)}"
        raise ValueError(msg)

    entries: list[RuleEntry] = []
    for rule_id in ordered_ids:
        code, slug, group, default_severity = info_map[rule_id]
        if group not in GROUPS:
            msg = f"unknown rule group {group!r} for {code}"
            raise ValueError(msg)
        group_title, short_group = GROUPS[group]
        summary, rationale, bad_example, good_example = docs_map[rule_id]
        entries.append(
            RuleEntry(
                code=code,
                slug=slug,
                group=group,
                family=group.lower(),
                group_title=group_title,
                short_group=short_group,
                default_severity=default_severity,
                cross_file=code in _CROSS_FILE_RULES,
                summary=summary,
                rationale=rationale,
                bad_example=bad_example,
                good_example=good_example,
            )
        )
    return entries


def main() -> None:
    sys.stdout.write(f"{json.dumps(rule_entries(), indent=2)}\n")


__all__ = ["GROUPS", "RuleEntry", "main", "rule_entries"]

if __name__ == "__main__":
    main()
