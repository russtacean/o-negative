"""MkDocs hooks for Blood syntax highlighting, rule pages, rules table, changelog, and llms.txt."""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from typing import Any, Final

import pygments.lexers
from mkdocs.utils import get_relative_url
from pygments.lexer import RegexLexer, bygroups, include, words
from pygments.token import (
    Comment,
    Keyword,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Text,
    Whitespace,
)

DOCS_DIR: Final[Path] = Path(__file__).resolve().parent
REPO_ROOT: Final[Path] = DOCS_DIR.parent

if str(DOCS_DIR) not in sys.path:
    sys.path.insert(0, str(DOCS_DIR))

from rules_data import GROUPS, RuleEntry, rule_entries

_CODE_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"`([^`]+)`")
_RULE_SRC_RE: Final[re.Pattern[str]] = re.compile(r"^rules/(ON\d{3})\.md$")
_RULES_TABLE_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"<!-- RULES_TABLE_START -->.*?<!-- RULES_TABLE_END -->",
    re.DOTALL,
)
_FENCE_LINE_RE: Final[re.Pattern[str]] = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
_LINENUMS_ATTR_RE: Final[re.Pattern[str]] = re.compile(r"(?:^|\s)linenums=")
_COLLAPSIBLE_CASE_RE: Final[re.Pattern[str]] = re.compile(
    r'<details\b[^>]*\bclass=["\'][^"\']*\boneg-case\b',
    re.IGNORECASE,
)

_RULES_CACHE: list[RuleEntry] | None = None


class BloodLexer(RegexLexer):
    """Pygments lexer for Blood 0.0.28+ source code."""

    name = "Blood"
    aliases = ["blood"]
    filenames = ["*.blood"]
    mimetypes = ["text/x-blood"]

    tokens = {
        "root": [
            (r"\s+", Whitespace),
            # Doc comments and line comments
            (r"///(?!/).*$", Comment.Special),
            (r"//.*$", Comment.Single),
            # Raw strings (before r# raw identifiers)
            (r'r###"[\s\S]*?"###', String.Other),
            (r'r##"[\s\S]*?"##', String.Other),
            (r'r#"[\s\S]*?"#', String.Other),
            (r'r"[^"]*"', String.Other),
            # Byte strings
            (r'b"', String.Affix, "byte_string"),
            # Multiline and regular interpolated strings
            (r'"""', String.Double, "multiline_string"),
            (r'"', String.Double, "string"),
            # Character literals
            (r"'\\.'", String.Char),
            (r"'[^'\\\n]'", String.Char),
            # Attributes (@derive, @tag, @cli.Command)
            (r"@[A-Za-z_][A-Za-z0-9_.]*", Name.Decorator),
            # Raw identifiers (e.g., r#test, r#match)
            (r"r#[A-Za-z_][A-Za-z0-9_]*", Name),
            # Function declarations
            (
                r"\b(fn)(\s+)([A-Za-z_][A-Za-z0-9_]*)",
                bygroups(Keyword.Declaration, Whitespace, Name.Function),
            ),
            # Shorthand enum variants (.Some, .None, .Warn, .ON101)
            (
                r"(?<![A-Za-z0-9_)\]])(\.)([A-Z][A-Za-z0-9_]*)",
                bygroups(Punctuation, Name.Constant),
            ),
            # Declaration keywords
            (
                words(
                    (
                        "namespace",
                        "pub",
                        "priv",
                        "fn",
                        "test",
                        "struct",
                        "enum",
                        "const",
                        "type",
                        "trait",
                        "service",
                        "shareable",
                        "extern",
                        "layer",
                        "impl",
                        "bundle",
                        "linear",
                        "let",
                        "mut",
                        "move",
                        "view",
                    ),
                    prefix=r"\b",
                    suffix=r"\b",
                ),
                Keyword.Declaration,
            ),
            # Control-flow, effect, and concurrency keywords
            (
                words(
                    (
                        "if",
                        "else",
                        "match",
                        "for",
                        "in",
                        "while",
                        "loop",
                        "return",
                        "break",
                        "continue",
                        "fail",
                        "try",
                        "catch",
                        "provide",
                        "needs",
                        "fails",
                        "defer",
                        "errdefer",
                        "is",
                        "assert",
                        "requires",
                        "ensures",
                        "from",
                        "where",
                        "scope",
                        "fork",
                        "all",
                        "race",
                    ),
                    prefix=r"\b",
                    suffix=r"\b",
                ),
                Keyword,
            ),
            (words(("true", "false"), prefix=r"\b", suffix=r"\b"), Keyword.Constant),
            # Built-in types
            (
                words(
                    (
                        "str",
                        "bool",
                        "u8",
                        "u16",
                        "u32",
                        "u64",
                        "i8",
                        "i16",
                        "i32",
                        "i64",
                        "f32",
                        "f64",
                        "Vec",
                        "Map",
                        "OrderedMap",
                        "SecureMap",
                        "Set",
                        "Option",
                        "Result",
                        "Bytes",
                        "Self",
                    ),
                    prefix=r"\b",
                    suffix=r"\b",
                ),
                Keyword.Type,
            ),
            # Numeric literals
            (r"0[xX][0-9a-fA-F_]+(?:[ui](?:8|16|32|64))?", Number.Hex),
            (r"0[bB][01_]+(?:[ui](?:8|16|32|64))?", Number.Bin),
            (r"0[oO][0-7_]+(?:[ui](?:8|16|32|64))?", Number.Oct),
            (r"[0-9][0-9_]*\.[0-9][0-9_]*(?:[eE][+-]?[0-9_]+)?(?:f32|f64)?", Number.Float),
            (r"[0-9][0-9_]*[eE][+-]?[0-9_]+(?:f32|f64)?", Number.Float),
            (r"[0-9][0-9_]*(?:[ui](?:8|16|32|64)|f32|f64)?", Number.Integer),
            # PascalCase type and variant names
            (r"\b[A-Z][A-Za-z0-9_]*\b", Name.Class),
            # Identifiers
            (r"[A-Za-z_][A-Za-z0-9_]*", Name),
            # Operators and punctuation
            (r"\.\.=|\.\.|=>|->|\?\?|==|!=|<=|>=|&&|\|\||<<=|>>=|<<|>>", Operator),
            (r"[+\-*/%&|^]=|[+\-*/%&|^~!<>?=]", Operator),
            (r"[()[\]{}.,;:]", Punctuation),
            # Safe fallback so pseudo-code never emits Pygments errors
            (r".", Text),
        ],
        "string": [
            (r'"', String.Double, "#pop"),
            (r"\\.", String.Escape),
            (r"\$\$", String.Escape),
            (r"\$\{", String.Interpol, "interp"),
            (r"\$[A-Za-z_][A-Za-z0-9_]*", String.Interpol),
            (r'[^"\\$]+', String.Double),
            (r"\$", String.Double),
        ],
        "multiline_string": [
            (r'"""', String.Double, "#pop"),
            (r"\\.", String.Escape),
            (r"\$\$", String.Escape),
            (r"\$\{", String.Interpol, "interp"),
            (r"\$[A-Za-z_][A-Za-z0-9_]*", String.Interpol),
            (r'[^"\\$]+', String.Double),
            (r'["$]', String.Double),
        ],
        "byte_string": [
            (r'"', String.Double, "#pop"),
            (r"\\.", String.Escape),
            (r'[^"\\]+', String.Double),
        ],
        "interp": [
            (r"\}", String.Interpol, "#pop"),
            (r"\{", Punctuation, "interp_brace"),
            include("root"),
        ],
        "interp_brace": [
            (r"\}", Punctuation, "#pop"),
            (r"\{", Punctuation, "#push"),
            include("root"),
        ],
    }


def _register_blood_lexer() -> None:
    """Register BloodLexer in Pygments' lookup tables so ```blood fences highlight cleanly."""
    pygments.lexers._lexer_cache[BloodLexer.name] = BloodLexer
    pygments.lexers.LEXERS["BloodLexer"] = (
        BloodLexer.__module__,
        BloodLexer.name,
        tuple(BloodLexer.aliases),
        tuple(BloodLexer.filenames),
        tuple(BloodLexer.mimetypes),
    )


def _get_rules() -> list[RuleEntry]:
    global _RULES_CACHE
    if _RULES_CACHE is None:
        _RULES_CACHE = rule_entries(REPO_ROOT)
    return _RULES_CACHE


def _page_href(files: Any, src_path: str, current_url: str, fragment: str = "") -> str:
    target = files.get_file_from_path(src_path)
    if target is None:
        msg = f"docs/hooks.py: target page not found in MkDocs files: {src_path}"
        raise ValueError(msg)
    href = get_relative_url(target.url, current_url)
    return f"{href}#{fragment}" if fragment else href


def _render_rules_table(rules: list[RuleEntry], page: Any, files: Any) -> str:
    options = "".join(
        f'<option value="{group_code.lower()}">{html.escape(group_code)} · {html.escape(title)}</option>'
        for group_code, (title, _) in GROUPS.items()
    )
    cross_file_href = _page_href(files, "explanation/how-it-works.md", page.url, "cross-file-rules")

    rows: list[str] = []
    for group_code, (title, _) in GROUPS.items():
        family = group_code.lower()
        rows.append(
            f'<tr class="group-row" data-group="{family}">'
            f'<td colspan="5">{html.escape(group_code)} · {html.escape(title)}</td></tr>'
        )
        for rule in rules:
            if rule["family"] != family:
                continue
            rule_href = _page_href(files, f"rules/{rule['code']}.md", page.url)
            sev = rule["default_severity"]
            sev_badge = f'<span class="oneg-badge severity-{sev}">{sev}</span>'
            searchable = html.escape(
                f"{rule['code']} {rule['slug']} {rule['group']} {rule['group_title']} {rule['summary']}".lower(),
                quote=True,
            )
            summary = _CODE_SPAN_RE.sub(r"<code>\1</code>", html.escape(rule["summary"]))
            slug_plain = html.escape(rule["slug"])
            slug_wrapped = slug_plain.replace("_", "_<wbr>")
            scope = "cross-file" if rule["cross_file"] else "single-file"
            scope_mark = "✓" if rule["cross_file"] else "—"
            rows.append(
                f'<tr class="rule-row" id="{rule["slug"]}" data-group="{family}"'
                f' data-severity="{sev}" data-scope="{scope}" data-text="{searchable}">'
                f'<td class="rule-code" id="{rule["code"]}">'
                f'<a href="{html.escape(rule_href, quote=True)}">{rule["code"]}</a></td>'
                f'<td class="rule-name">{slug_wrapped}</td>'
                f'<td class="rule-summary">{summary}'
                f'<span class="rule-name-mobile">{slug_plain}</span></td>'
                f'<td class="rule-severity">{sev_badge}</td>'
                f'<td class="rule-scope">{scope_mark}</td></tr>'
            )

    search_chars = max(len(rule["slug"]) for rule in rules)
    body = "\n".join(rows)
    return (
        '<div class="rule-filter">'
        '<input id="rule-search" type="search" placeholder="Filter rules (press /)" aria-label="Filter rules"'
        f' style="--rule-search-chars: {search_chars}">'
        f'<select id="rule-group" aria-label="Group"><option value="">All groups</option>{options}</select>'
        '<select id="rule-severity" aria-label="Default severity"><option value="">Any severity</option>'
        '<option value="warn">Warn</option><option value="advice">Advice</option></select>'
        '<select id="rule-scope" aria-label="Files read"><option value="">All scopes</option>'
        '<option value="cross-file">Cross-file only</option>'
        '<option value="single-file">Single-file only</option></select>'
        f'<span id="rule-count" class="rule-count">{len(rules)} rules</span></div>\n'
        '<div class="oneg-rules-wrap">\n'
        '<table class="oneg-rules"><thead><tr>'
        '<th class="rule-code">Code</th>'
        '<th class="rule-name">Name</th>'
        '<th class="rule-summary">Checks</th>'
        '<th class="rule-severity">Default</th>'
        f'<th class="rule-scope"><a href="{html.escape(cross_file_href, quote=True)}"'
        ' title="Other files of the run can change what the rule reports">Cross-file</a></th>'
        f"</tr></thead><tbody>\n{body}\n</tbody></table>\n"
        "</div>\n"
        '<p id="rule-empty" class="rule-empty" hidden>No rule matches these filters.</p>'
    )


def _rule_badges_html(
    rule: RuleEntry,
    page: Any,
    files: Any,
    *,
    has_collapsible_examples: bool = False,
) -> str:
    sev = rule["default_severity"]
    sev_label = "Warn" if sev == "warn" else "Advice"
    all_rules_href = _page_href(files, "rules/index.md", page.url)
    cross_file = ""
    if rule["cross_file"]:
        cf_href = _page_href(files, "explanation/how-it-works.md", page.url, "cross-file-rules")
        cross_file = (
            f'<a class="oneg-badge cross-file" href="{html.escape(cf_href, quote=True)}"'
            ' title="Other files of the run can change what this rule reports">Cross-file</a>'
        )
    switch = ""
    if has_collapsible_examples:
        switch = (
            '<button type="button" class="oneg-badge example-switch" aria-expanded="false">'
            "Expand all examples</button>"
        )
    return (
        f'<div class="oneg-badges">'
        f'<span class="oneg-badge code">{rule["code"]}</span>'
        f'<span class="oneg-badge severity-{sev}">Default: {sev_label}</span>'
        f'<span class="oneg-badge">{html.escape(rule["group_title"])}</span>'
        f"{cross_file}"
        f'<a class="oneg-badge" href="{html.escape(all_rules_href, quote=True)}">All rules</a>'
        f"{switch}"
        f"</div>"
    )


def _update_fence_state(
    line: str,
    in_fence: tuple[str, int] | None,
) -> tuple[tuple[str, int] | None, bool]:
    match = _FENCE_LINE_RE.match(line)
    if match is None:
        return in_fence, False
    delim = match.group(2)
    rest = match.group(3)
    if in_fence is None:
        return (delim[0], len(delim)), True
    if delim[0] == in_fence[0] and len(delim) >= in_fence[1] and not rest.strip():
        return None, True
    return in_fence, False


def _has_collapsible_examples(lines: list[str]) -> bool:
    in_fence: tuple[str, int] | None = None
    non_fence_lines: list[str] = []
    for line in lines:
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            continue
        non_fence_lines.append(line)
    return _COLLAPSIBLE_CASE_RE.search("\n".join(non_fence_lines)) is not None


def _add_blood_linenums(lines: list[str]) -> list[str]:
    result: list[str] = []
    in_fence: tuple[str, int] | None = None
    for line in lines:
        match = _FENCE_LINE_RE.match(line)
        if match is not None:
            indent, delim, rest = match.groups()
            if in_fence is None:
                in_fence = (delim[0], len(delim))
                info = rest.strip()
                tokens = info.split()
                if tokens and tokens[0].lower() == "blood" and not _LINENUMS_ATTR_RE.search(info):
                    line = f'{indent}{delim}{info} linenums="1"'
            elif delim[0] == in_fence[0] and len(delim) >= in_fence[1] and not rest.strip():
                in_fence = None
        result.append(line)
    return result


def _wrap_example_cards(lines: list[str]) -> list[str]:
    in_fence: tuple[str, int] | None = None
    example_start: int | None = None
    section_end = len(lines)

    for idx, line in enumerate(lines):
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            continue
        if line.startswith("## "):
            if example_start is None and line.strip() == "## Example":
                example_start = idx
            elif example_start is not None:
                section_end = idx
                break

    if example_start is None:
        return lines

    marker: int | None = None
    in_fence = None
    for idx in range(example_start + 1, section_end):
        line = lines[idx]
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            continue
        if line.strip() == "Use instead:":
            marker = idx
            break

    if marker is None:
        return lines

    preferred_end = section_end
    in_fence = None
    for idx in range(marker + 1, section_end):
        line = lines[idx]
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            continue
        if line.startswith("## ") or line.startswith("### "):
            preferred_end = idx
            break

    flagged = "\n".join(_add_blood_linenums(lines[example_start + 1 : marker])).strip()
    preferred = "\n".join(_add_blood_linenums(lines[marker + 1 : preferred_end])).strip()
    if not flagged or not preferred:
        return lines

    cards = [
        "",
        '<div class="oneg-example-grid" markdown="1">',
        '<div class="oneg-example-card bad" markdown="1">',
        '<p class="oneg-example-label">Flagged</p>',
        "",
        flagged,
        "",
        "</div>",
        '<div class="oneg-example-card good" markdown="1">',
        '<p class="oneg-example-label">Preferred</p>',
        "",
        preferred,
        "",
        "</div>",
        "</div>",
        "",
    ]
    return [*lines[: example_start + 1], *cards, *lines[preferred_end:]]


_DETAILS_OPEN_RE: Final[re.Pattern[str]] = re.compile(
    r'^([ \t]*)<details\b[^>]*\bclass="([^"]*\boneg-case\b[^"]*)"[^>]*>\s*$'
)
_DETAILS_CLOSE_RE: Final[re.Pattern[str]] = re.compile(r"^[ \t]*</details>\s*$")
_SUMMARY_RE: Final[re.Pattern[str]] = re.compile(r"^[ \t]*<summary>(.*?)</summary>\s*$")


def _convert_collapsible_cases(lines: list[str]) -> list[str]:
    """Convert GitHub-friendly `<details class="oneg-case ...">` blocks to `pymdownx.details`."""
    out: list[str] = []
    in_fence: tuple[str, int] | None = None
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        in_fence, toggled = _update_fence_state(line, in_fence)
        if toggled or in_fence is not None:
            out.append(line)
            idx += 1
            continue

        open_match = _DETAILS_OPEN_RE.match(line)
        if open_match is None:
            out.append(line)
            idx += 1
            continue

        base_indent = len(open_match.group(1).expandtabs(4))
        classes = " ".join(open_match.group(2).split())
        idx += 1

        raw_inner: list[str] = []
        inner_fence: tuple[str, int] | None = None
        closed = False
        while idx < len(lines):
            inner_line = lines[idx]
            inner_fence, inner_toggled = _update_fence_state(inner_line, inner_fence)
            if not inner_toggled and inner_fence is None and _DETAILS_CLOSE_RE.match(inner_line):
                idx += 1
                closed = True
                break
            raw_inner.append(inner_line)
            idx += 1

        if not closed:
            out.append(line)
            out.extend(raw_inner)
            continue

        title = "Example"
        body_start = 0
        for j, inner_line in enumerate(raw_inner):
            if not inner_line.strip():
                continue
            sum_match = _SUMMARY_RE.match(inner_line)
            if sum_match is not None:
                title = sum_match.group(1).strip()
                body_start = j + 1
            break

        # Nest inside the enclosing Markdown list item when originally indented.
        block_indent = "    " if base_indent > 0 else ""
        content_indent = block_indent + "    "
        escaped_title = title.replace("\\", "\\\\").replace('"', '\\"')
        out.append(f'{block_indent}??? {classes} "{escaped_title}"')
        out.append("")
        for raw in raw_inner[body_start:]:
            if not raw.strip():
                out.append("")
                continue
            expanded = raw.expandtabs(4)
            lead = len(expanded) - len(expanded.lstrip(" "))
            dedented = expanded[min(base_indent, lead) :]
            out.append(f"{content_indent}{dedented}")
        out.append("")

    return out


def _enrich_rule_markdown(markdown: str, rule: RuleEntry, page: Any, files: Any) -> str:
    lines = markdown.splitlines()
    title_idx = next((idx for idx, line in enumerate(lines) if line.startswith("# ")), None)
    if title_idx is None:
        return markdown
    body_lines = lines[title_idx + 1 :]
    badges = _rule_badges_html(
        rule,
        page,
        files,
        has_collapsible_examples=_has_collapsible_examples(body_lines),
    )
    rest = _convert_collapsible_cases(_wrap_example_cards(body_lines))
    return "\n".join([*lines[: title_idx + 1], "", badges, *rest]) + "\n"


def on_config(config: Any) -> Any:
    global _RULES_CACHE
    _RULES_CACHE = rule_entries(REPO_ROOT)
    _register_blood_lexer()
    return config


def on_page_markdown(markdown: str, *, page: Any, config: Any, files: Any) -> str:
    del config
    src_path = page.file.src_path.replace("\\", "/")

    if src_path == "rules/index.md" and _RULES_TABLE_BLOCK_RE.search(markdown):
        return _RULES_TABLE_BLOCK_RE.sub(
            lambda _: _render_rules_table(_get_rules(), page, files),
            markdown,
            count=1,
        )

    if src_path == "changelog.md" and "<!-- CHANGELOG -->" in markdown:
        changelog_text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8").strip()
        return markdown.replace("<!-- CHANGELOG -->", changelog_text)

    match = _RULE_SRC_RE.match(src_path)
    if match is not None:
        code = match.group(1)
        by_code = {rule["code"]: rule for rule in _get_rules()}
        if code in by_code:
            return _enrich_rule_markdown(markdown, by_code[code], page, files)

    return markdown


def on_page_context(
    context: dict[str, Any],
    *,
    page: Any,
    config: Any,
    nav: Any,
) -> dict[str, Any]:
    del nav
    src_path = page.file.src_path.replace("\\", "/")
    if src_path == "changelog.md":
        repo_url = str(config.get("repo_url") or "https://github.com/russtacean/o-negative").rstrip("/")
        page.edit_url = f"{repo_url}/edit/main/CHANGELOG.md"
    return context


def _llms_url(base: str, src_path: str, *, use_directory_urls: bool) -> str:
    if src_path == "index.md":
        rel = ""
    elif src_path.endswith("/index.md"):
        rel = src_path.removesuffix("index.md") if use_directory_urls else src_path.removesuffix(".md") + ".html"
    elif use_directory_urls:
        rel = src_path.removesuffix(".md") + "/"
    else:
        rel = src_path.removesuffix(".md") + ".html"
    if base:
        return f"{base.rstrip('/')}/{rel}"
    return rel or "./"


def on_post_build(*, config: Any) -> None:
    """Emit site/llms.txt summarizing the documentation structure and every rule."""
    site_dir = Path(config["site_dir"])
    base = str(config.get("site_url") or "")
    use_dir = bool(config.get("use_directory_urls", True))
    rules = _get_rules()

    def link(src_path: str) -> str:
        return _llms_url(base, src_path, use_directory_urls=use_dir)

    lines: list[str] = [
        "# o-negative",
        "",
        "> Companion static analysis linter (`oneg`) for Blood 0.0.28+, written in Blood.",
        f"> {len(rules)} rules across six groups: structure & control flow, suppressions & tests,",
        "> ownership & visibility, effects & capabilities, boundaries, and concurrency.",
        "",
        "## Getting started",
        "",
        f"- [Home]({link('index.md')}): Overview, installation, and quick start.",
        f"- [Getting started]({link('tutorial/getting-started.md')}): Build `oneg`, run your first check, and configure `oneg.toml`.",
        "",
        "## How-to guides",
        "",
        f"- [How-to guides]({link('how-to/index.md')}): Task-oriented guides for configuring and running `oneg`.",
        f"- [Select rules]({link('how-to/select-rules.md')}): Enable, silence, or promote rules in `oneg.toml` and on the CLI.",
        f"- [Suppress a report]({link('how-to/suppress-a-report.md')}): Inline `// oneg: allow(...) -- <reason>` directives and `[per-file-ignores]`.",
        f"- [Enforce boundaries]({link('how-to/boundaries.md')}): Restrict module imports and host services with `[[boundaries]]` (`ON501`).",
        f"- [Pair with blood lint]({link('how-to/pair-with-blood-lint.md')}): Run `oneg` alongside `blood lint` in CI and local edit loops.",
        "",
        "## Reference",
        "",
        f"- [Rules]({link('rules/index.md')}): Filterable index of all {len(rules)} rules.",
        f"- [Configuration]({link('configuration.md')}): `oneg.toml` discovery, `extend` inheritance, schema, and merge semantics.",
        f"- [CLI reference]({link('cli.md')}): Subcommands, flags, exit codes, and `schema_version: 1` JSON output.",
        f"- [Changelog]({link('changelog.md')}): Release history.",
        "",
        "## Explanation",
        "",
        f"- [Design principles]({link('explanation/design-principles.md')}): Scope boundaries, conservative type tracking, and determinism.",
        f"- [How it works]({link('explanation/how-it-works.md')}): Parallel streaming pipeline, cross-file `ON103`, and local type tracking.",
        f"- [o-negative and blood lint]({link('explanation/oneg-and-blood-lint.md')}): Division of responsibility between `oneg` and the compiler's `blood lint`.",
        "",
        "## Rules",
        "",
    ]

    for group_code, (title, _) in GROUPS.items():
        lines.append(f"### {group_code} · {title}")
        lines.append("")
        for rule in rules:
            if rule["group"] != group_code:
                continue
            scope_note = ", cross-file" if rule["cross_file"] else ""
            rule_path = f"rules/{rule['code']}.md"
            lines.append(
                f"- [{rule['code']} ({rule['slug']})]({link(rule_path)}) "
                f"[{rule['default_severity']}{scope_note}]: {rule['summary']}"
            )
        lines.append("")

    (site_dir / "llms.txt").write_text("\n".join(lines), encoding="utf-8")
