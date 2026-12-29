// Interactive rule-table filters for docs/rules/index.md with URL query sync and "/" keyboard shortcut.
// Compatible with Material for MkDocs navigation.instant (document$) and standard full-page loads.

const RULE_FILTERS = ["q", "group", "severity", "scope"];

if (RULE_FILTERS.some((key) => new URLSearchParams(window.location.search).get(key))) {
  document.documentElement.classList.add("rules-filtering");
}

function setupRulesTable(table) {
  if (!table || table.dataset.onegBound === "1") {
    return;
  }
  const search = document.getElementById("rule-search");
  const group = document.getElementById("rule-group");
  const severity = document.getElementById("rule-severity");
  const scope = document.getElementById("rule-scope");
  const count = document.getElementById("rule-count");
  const empty = document.getElementById("rule-empty");
  if (!search || !group || !severity || !scope || !count || !empty) {
    return;
  }
  table.dataset.onegBound = "1";

  const rows = [...table.querySelectorAll("tr.rule-row")];
  const groupRows = [...table.querySelectorAll("tr.group-row")];
  const params = new URLSearchParams(window.location.search);
  search.value = params.get("q") ?? "";
  group.value = params.get("group") ?? "";
  severity.value = params.get("severity") ?? "";
  scope.value = params.get("scope") ?? "";

  const fit = () => {
    search.style.removeProperty("width");
    if (search.scrollWidth > search.clientWidth) {
      search.style.width = `${search.scrollWidth + search.offsetWidth - search.clientWidth}px`;
    }
  };
  fit();

  const apply = () => {
    fit();
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const row of rows) {
      const visible =
        words.every((word) => (row.dataset.text || "").includes(word)) &&
        (!group.value || row.dataset.group === group.value) &&
        (!severity.value || row.dataset.severity === severity.value) &&
        (!scope.value || row.dataset.scope === scope.value);
      row.hidden = !visible;
      shown += visible ? 1 : 0;
    }
    for (const header of groupRows) {
      header.hidden = !rows.some((row) => !row.hidden && row.dataset.group === header.dataset.group);
    }
    count.textContent = shown === rows.length ? `${rows.length} rules` : `${shown} of ${rows.length} rules`;
    empty.hidden = shown !== 0;

    const state = new URLSearchParams();
    const values = [search.value, group.value, severity.value, scope.value];
    for (const [key, value] of RULE_FILTERS.map((k, index) => [k, values[index]])) {
      if (value) {
        state.set(key, value);
      }
    }
    const query = state.toString();
    history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
  };

  for (const control of [search, group, severity, scope]) {
    control.addEventListener("input", apply);
    control.addEventListener("change", apply);
  }

  const tbody = table.tBodies[0];
  if (tbody) {
    tbody.addEventListener("click", (event) => {
      if (event.defaultPrevented || event.button !== 0 || event.shiftKey || event.altKey) {
        return;
      }
      const target = event.target instanceof Element ? event.target : event.target?.parentElement;
      if (!target || target.closest("a")) {
        return;
      }
      const row = target.closest("tr.rule-row");
      if (!row || window.getSelection()?.toString()) {
        return;
      }
      const link = row.querySelector("td.rule-code a");
      if (!link) {
        return;
      }
      if (event.metaKey || event.ctrlKey) {
        window.open(link.href, "_blank", "noopener");
        return;
      }
      link.click();
    });
  }

  if (search.value || group.value || severity.value || scope.value) {
    apply();
  }
  document.documentElement.classList.remove("rules-filtering");
}

function initRulesPage() {
  const table = document.querySelector("table.oneg-rules");
  if (table) {
    setupRulesTable(table);
  } else {
    document.documentElement.classList.remove("rules-filtering");
  }
}

function setupExampleSwitch() {
  const button = document.querySelector(".example-switch");
  if (!button || button.dataset.onegBound === "1") {
    return;
  }
  const cases = [...document.querySelectorAll("details.oneg-case")];
  if (cases.length === 0) {
    return;
  }
  button.dataset.onegBound = "1";

  const sync = () => {
    const allOpen = cases.every((item) => item.open);
    button.textContent = allOpen ? "Collapse all examples" : "Expand all examples";
    button.setAttribute("aria-expanded", String(allOpen));
  };

  button.addEventListener("click", () => {
    const shouldOpen = !cases.every((item) => item.open);
    for (const item of cases) {
      item.open = shouldOpen;
    }
    sync();
  });

  for (const item of cases) {
    item.addEventListener("toggle", sync);
  }

  sync();
}

function initPage() {
  initRulesPage();
  setupExampleSwitch();
}

// Single document-level "/" shortcut that only acts when the rules filter exists on the active page.
const _TYPING_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);
document.addEventListener("keydown", (event) => {
  if (event.key !== "/" || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
    return;
  }
  if (_TYPING_TAGS.has(event.target.tagName) || event.target.isContentEditable) {
    return;
  }
  const search = document.getElementById("rule-search");
  if (!search) {
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  search.focus();
  search.select();
}, true);

if (typeof document$ !== "undefined" && typeof document$.subscribe === "function") {
  document$.subscribe(initPage);
} else if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initPage);
} else {
  initPage();
}
