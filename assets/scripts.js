"use strict";

function normalizeSearch(text) {
  return text.toLowerCase().replace(/ß/g, "ss").normalize("NFKD")
    .replace(/\p{M}/gu, "").replace(/[^a-z0-9]+/g, " ").trim();
}

function searchMatcher(query) {
  const normalized = normalizeSearch(query);
  const words = normalized.split(" ").filter(Boolean);
  const plain = (word) => word.replace(/(a|o|u)e/g, "$1");
  return (index) => {
    if (!words.length) return true;
    const alternate = plain(index);
    return words.every((word) => index.includes(word) || alternate.includes(plain(word)))
      || alternate.replaceAll(" ", "").includes(plain(words.join("")));
  };
}

function compareEntries(locale) {
  const compare = new Intl.Collator(locale, { sensitivity: "base", numeric: true }).compare;
  return (a, b) => compare(a.name, b.name) || compare(a.id, b.id);
}

function setIcon(element, category) {
  element.querySelector("use").setAttribute("href", "/assets/script-icons.svg#" + category);
}

function initCatalog(data) {
  const grid = document.querySelector("[data-skripte]");
  if (!grid) return;

  const tools = document.querySelector("[data-werkzeuge]");
  const search = document.getElementById("skripte-suche");
  const category = document.getElementById("skripte-kategorie");
  const type = document.getElementById("skripte-typ");
  const sort = document.getElementById("skripte-sortierung");
  const tested = document.getElementById("skripte-test");
  const count = document.getElementById("skripte-zahl");
  const highlights = document.querySelector(".script-highlights");
  const empty = document.querySelector(".script-empty");
  const more = document.querySelector("[data-more]");
  const template = document.getElementById("script-card-template");
  const views = Array.from(document.querySelectorAll("[data-view]"));
  const storageKey = "nodvard-scripts-view";

  const byName = compareEntries(document.documentElement.lang);
  const ordered = new Map([["", [...data.entries].sort(byName)]]);
  const params = { suche: search, kategorie: category, typ: type, sortierung: sort };
  let view = "cards";
  let pages = 1;
  let editingSearch = false;
  let shown = 0;
  try {
    if (localStorage.getItem(storageKey) === "list") view = "list";
  } catch {
    // Die Ansicht bleibt auch ohne lokalen Speicher umschaltbar.
  }

  function showView(value) {
    view = value;
    grid.dataset.view = value;
    for (const button of views) {
      button.setAttribute("aria-pressed", String(button.dataset.view === value));
    }
  }

  function card(entry) {
    const node = template.content.firstElementChild.cloneNode(true);
    for (const field of node.querySelectorAll("[data-card]")) {
      const key = field.dataset.card;
      field.textContent = (key === "category" ? data.categories[entry.category] : entry[key]) || "—";
    }
    setIcon(node, entry.category);
    const link = node.querySelector("a");
    link.href = entry.id + ".html";
    link.setAttribute("aria-label", link.textContent.trim().replace(/ →$/, "") + " – " + entry.name);
    return node;
  }

  function render() {
    const key = sort.value;
    if (!ordered.has(key)) {
      ordered.set(key, [...ordered.get("")].sort((a, b) =>
        (b[key] || "").localeCompare(a[key] || "") || byName(a, b)));
    }
    const matches = searchMatcher(search.value);
    highlights.hidden = !!(search.value.trim() || category.value || type.value || tested.checked);
    const totals = new Map();
    const results = [];
    let all = 0;
    for (const entry of ordered.get(key)) {
      if ((type.value && entry.kind !== type.value) || (tested.checked && !entry.tested) || !matches(entry.search)) continue;
      all += 1;
      totals.set(entry.category, (totals.get(entry.category) || 0) + 1);
      if (!category.value || category.value === entry.category) results.push(entry);
    }
    for (const option of category.options) {
      const amount = option.value ? totals.get(option.value) || 0 : all;
      option.textContent = option.dataset.label + " (" + amount + ")";
    }

    pages = Math.min(pages, Math.max(1, Math.ceil(results.length / data.pageSize)));
    shown = Math.min(results.length, pages * data.pageSize);
    grid.replaceChildren(...results.slice(0, shown).map(card));
    count.textContent = (shown < results.length ? count.dataset.partial : count.dataset.text)
      .replace("{n}", results.length).replace("{shown}", shown);
    empty.hidden = results.length !== 0;
    more.hidden = shown >= results.length;
  }

  function readUrl() {
    const query = new URLSearchParams(location.search);
    for (const [name, field] of Object.entries(params)) field.value = query.get(name) || "";
    for (const field of [category, type, sort]) if (field.selectedIndex < 0) field.value = "";
    if (!category.value && Object.hasOwn(data.categories, location.hash.slice(1))) {
      category.value = location.hash.slice(1);
    }
    tested.checked = query.get("echttest") === "1";
    const page = Number(query.get("seite"));
    pages = Number.isSafeInteger(page) && page > 0 ? page : 1;
    editingSearch = false;
    render();
  }

  function writeUrl(method) {
    const query = new URLSearchParams();
    for (const [name, field] of Object.entries(params)) if (field.value) query.set(name, field.value);
    if (tested.checked) query.set("echttest", "1");
    if (pages > 1) query.set("seite", pages);
    const next = location.pathname + (query.size ? "?" + query : "");
    if (next !== location.pathname + location.search + location.hash) history[method](null, "", next);
  }

  function filterChanged(method = "pushState") {
    pages = 1;
    render();
    writeUrl(method);
  }

  search.addEventListener("input", () => {
    filterChanged(editingSearch ? "replaceState" : "pushState");
    editingSearch = true;
  });
  search.addEventListener("blur", () => { editingSearch = false; });
  for (const field of [category, type, sort, tested]) {
    field.addEventListener("change", () => filterChanged());
  }
  empty.querySelector("[data-reset]").addEventListener("click", () => {
    for (const field of Object.values(params)) field.value = "";
    tested.checked = false;
    filterChanged();
    search.focus();
  });
  more.addEventListener("click", () => {
    const previous = shown;
    pages += 1;
    render();
    writeUrl("pushState");
    grid.children[previous]?.querySelector("a").focus();
  });
  for (const button of views) {
    button.addEventListener("click", () => {
      showView(button.dataset.view);
      try { localStorage.setItem(storageKey, view); } catch { /* Ansicht für diese Seite. */ }
    });
  }
  window.addEventListener("popstate", readUrl);
  showView(view);
  readUrl();
  tools.hidden = false;
  document.querySelector("[data-catalog-jump]").hidden = false;
  views[0].parentElement.hidden = false;
}

const networkFields = ["NS_IP", "NS_GATEWAY", "NS_DNS"];
const optionalFields = ["NS_CTID", "NS_STORAGE", "NS_TEMPLATE_STORAGE", "NS_DNS"];

// Die Formatmuster kommen aus der Seitenerzeugung. Die Subnetzregeln folgen lxc.sh.
function validateSettings(values, fields) {
  const errors = {};
  for (const { name, pattern, kind, min, max, exclude, value: consent } of fields) {
    const value = values[name] || "";
    if (kind === "consent") {
      if (value !== consent) errors[name] = "format";
    } else if (kind === "integer") {
      if (!/^[1-9][0-9]*$(?![\s\S])/.test(value) || +value < min || +value > max || (exclude || []).includes(+value)) {
        errors[name] = "format";
      }
    } else if (!value && !optionalFields.includes(name)) {
      errors[name] = "required";
    } else if (pattern && value && !pattern.test(value)) {
      errors[name] = "format";
    }
  }

  if (values.NS_IP && values.NS_GATEWAY && !errors.NS_IP && !errors.NS_GATEWAY) {
    const [address, prefix] = values.NS_IP.split("/");
    const ipv4 = (ip) => ip.split(".").reduce((n, octet) => 256 * n + Number(octet), 0);
    const host = ipv4(address);
    const router = ipv4(values.NS_GATEWAY);
    const size = 2 ** (32 - Number(prefix));
    if (host === router || Math.floor(host / size) !== Math.floor(router / size)) {
      errors.NS_GATEWAY = "subnet";
    } else if (size > 2) {
      for (const [key, number] of [["NS_IP", host], ["NS_GATEWAY", router]]) {
        if (number % size === 0 || number % size === size - 1) errors[key] = "host";
      }
    }
  }
  return errors;
}

function shellValue(value) {
  return "'" + value.replaceAll("'", "'\\''") + "'";
}

function generateCommands(entry, values) {
  const commands = { ...entry.commands };
  if (!entry.configurable) return commands;
  const assignments = Object.entries(values)
    .filter(([name, value]) => value && name !== "NS_DRY_RUN")
    .map(([name, value]) => name + "=" + shellValue(value));
  const start = [...assignments, commands.start].join(" ");
  commands.dry = "NS_DRY_RUN=1 " + start;
  commands.start = values.NS_DRY_RUN ? commands.dry : start;
  return commands;
}

function initGenerator(data) {
  const form = document.querySelector("[data-generator]");
  if (!form) return;

  const picker = document.querySelector("[data-picker]");
  const search = document.getElementById("generator-search");
  const popup = document.getElementById("generator-suggestions");
  const status = document.getElementById("generator-matches");
  const category = document.getElementById("generator-category");
  const categoryEntry = document.getElementById("generator-option");
  const layout = document.querySelector("[data-generator-layout]");
  const ipMode = document.getElementById("generator-ip-mode");
  const staticFields = form.querySelector("[data-static]");
  const appContainer = form.querySelector("[data-app-fields]");
  const steps = Array.from(layout.querySelectorAll("[data-step]"));
  const share = layout.querySelector("[data-share]");
  const entries = [...data.entries].sort(compareEntries(document.documentElement.lang));
  const byId = new Map(entries.map((entry) => [entry.id, entry]));
  const baseFields = Array.from(form.querySelectorAll("[name]")).map((input) => ({
    name: input.name, input, pattern: input.dataset.pattern ? new RegExp("^(?:" + input.dataset.pattern + ")$(?![\\s\\S])") : null
  }));
  let fields = baseFields;
  let selected = null;
  let options = [];
  let current = -1;

  function closeSuggestions() {
    popup.hidden = true;
    status.classList.add("sr");
    search.setAttribute("aria-expanded", "false");
    search.removeAttribute("aria-activedescendant");
    current = -1;
  }

  function openSuggestions(query) {
    const matches = searchMatcher(query);
    const start = normalizeSearch(query);
    const results = entries.filter((entry) => matches(entry.search));
    if (start) {
      const rank = (entry) => entry.nameSearch.startsWith(start) ? 0 : matches(entry.nameSearch) ? 1 : 2;
      results.sort((a, b) => rank(a) - rank(b));
    }
    const groups = new Map();
    for (const entry of results.slice(0, 8)) {
      if (!groups.has(entry.category)) groups.set(entry.category, []);
      groups.get(entry.category).push(entry);
    }
    options = [];
    current = -1;
    search.removeAttribute("aria-activedescendant");
    const fragment = document.createDocumentFragment();
    for (const [key, matchesInCategory] of groups) {
      const group = document.createElement("div");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", data.categories[key]);
      const heading = document.createElement("div");
      heading.className = "script-suggestion-heading";
      heading.setAttribute("aria-hidden", "true");
      heading.textContent = data.categories[key];
      group.append(heading);
      for (const entry of matchesInCategory) {
        const option = document.createElement("div");
        option.id = "suggestion-" + entry.id;
        option.dataset.id = entry.id;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        const label = document.createElement("span");
        label.textContent = entry.name;
        const typeBadge = document.createElement("span");
        typeBadge.className = "script-badge";
        typeBadge.textContent = entry.type;
        option.append(label, typeBadge);
        group.append(option);
        options.push(option);
      }
      fragment.append(group);
    }
    popup.replaceChildren(fragment);
    popup.hidden = !options.length;
    search.setAttribute("aria-expanded", String(!!options.length));
    status.textContent = options.length ? status.dataset.matches.replace("{n}", options.length) : status.dataset.noMatches;
    status.classList.toggle("sr", !!options.length);
  }

  function setCurrent(index) {
    options[current]?.setAttribute("aria-selected", "false");
    current = index;
    const option = options[index];
    option.setAttribute("aria-selected", "true");
    search.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({ block: "nearest" });
  }

  function populateCategory() {
    categoryEntry.options.length = 1;
    for (const entry of entries) {
      if (entry.category === category.value) categoryEntry.add(new Option(entry.name, entry.id));
    }
    categoryEntry.disabled = !category.value;
  }

  function appField(field) {
    const item = document.createElement("div");
    item.className = "script-field";
    const label = document.createElement("label");
    const input = document.createElement("input");
    const help = document.createElement("small");
    const error = document.createElement("small");
    const consent = field.kind === "consent";
    input.name = field.name;
    input.id = field.name;
    label.htmlFor = input.id;
    label.textContent = field.label;
    input.type = consent ? "checkbox" : "text";
    if (consent) {
      label.className = "script-check";
      label.prepend(input);
      input.value = field.value;
    } else {
      input.inputMode = "numeric";
    }

    help.id = input.id + "-help";
    error.id = input.id + "-error";
    error.className = "script-error";
    error.setAttribute("aria-live", "polite");
    input.setAttribute("aria-describedby", help.id + " " + error.id);
    help.textContent = field.help;
    if (field.url) {
      const link = document.createElement("a");
      link.href = field.url;
      link.textContent = field.link;
      help.replaceChildren(link);
    }
    item.append(label);
    if (!consent) item.append(input);
    item.append(help, error);
    appContainer.append(item);
    return { ...field, input };
  }

  function valueOf(input) {
    return input.type === "checkbox" ? input.checked ? input.value : "" : input.value;
  }

  function defaults(field) {
    return selected.defaults[field.name] ?? field.default ?? "";
  }

  function setDefaults(query = new URLSearchParams()) {
    for (const field of fields) {
      const { input, name, kind } = field;
      const value = kind === "consent" ? "" : query.get(name) ?? defaults(field);
      if (input.type === "checkbox") input.checked = value === input.value;
      else input.value = value;
      if (input.tagName === "SELECT" && input.selectedIndex < 0) input.selectedIndex = 0;
    }
    ipMode.value = query.get("netz") === "static" || form.elements.namedItem("NS_IP").value ? "static" : "dhcp";
  }

  function update(method) {
    const staticIP = ipMode.value === "static";
    staticFields.hidden = !staticIP;
    const values = {};
    const active = selected.configurable ? fields.filter(({ name }) => staticIP || !networkFields.includes(name)) : [];
    for (const { name, input } of active) values[name] = valueOf(input);
    const errors = validateSettings(values, active.filter(({ input }) => input.type !== "checkbox" || input.name !== "NS_DRY_RUN")
      .filter(({ input }) => input.tagName !== "SELECT"));
    for (const { name, input, help } of fields) {
      const issue = errors[name];
      if (issue) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
      const error = document.getElementById(name + "-error");
      if (error) {
        const hint = form.dataset[issue] || help || document.getElementById(name + "-help").textContent;
        const message = issue ? hint : "";
        if (error.textContent !== message) error.textContent = message;
      }
    }
    const hasErrors = Object.keys(errors).length > 0;
    const commands = generateCommands(selected, values);
    for (const item of steps) {
      const step = item.dataset.step;
      const text = hasErrors && (step === "start" || step === "dry") ? "" : commands[step];
      item.hidden = !text;
      const code = item.querySelector("code");
      if (code.textContent !== text) code.textContent = text;
      if (step === "start") {
        const title = item.querySelector(".cmd-head > span");
        const regular = item.dataset.startLabel;
        title.textContent = values.NS_DRY_RUN ? item.dataset.dryLabel : regular;
      }
    }
    layout.querySelector("[data-invalid-command]").hidden = !hasErrors;
    let ports = selected.ports;
    for (const field of active) {
      if (field.replacesPort && values[field.name] && !errors[field.name]) {
        ports = ports.replace(new RegExp("\\b" + field.replacesPort + "\\b", "g"), values[field.name]);
      }
    }
    layout.querySelector('[data-selected="ports"]').textContent = ports || "—";

    const query = new URLSearchParams({ skript: selected.id });
    if (selected.configurable && staticIP) query.set("netz", "static");
    for (const field of active) {
      if (field.kind !== "consent" && values[field.name] !== defaults(field) && !errors[field.name]) {
        query.set(field.name, values[field.name]);
      }
    }
    share.href = "?" + query;
    const url = location.pathname + "?" + query;
    if (method && url !== location.pathname + location.search) history[method](null, "", url);
  }

  function select(entry, query = new URLSearchParams(), method) {
    selected = entry;
    closeSuggestions();
    search.value = entry.name;
    category.value = entry.category;
    populateCategory();
    categoryEntry.value = entry.id;
    appContainer.replaceChildren();
    fields = [...baseFields, ...entry.fields.map(appField)];
    setDefaults(query);
    setIcon(layout, entry.category);
    for (const field of layout.querySelectorAll("[data-selected]")) {
      const key = field.dataset.selected;
      field.textContent = (key === "category" ? data.categories[entry.category] : entry[key]) || "—";
    }
    layout.querySelector("[data-generator-detail]").href = entry.id + ".html";
    layout.querySelector("[data-generator-source]").href = entry.source;
    layout.querySelector("[data-standard]").hidden = entry.configurable;
    layout.querySelector("[data-docker]").hidden = entry.kind !== "docker";
    layout.querySelector("[data-proxmox]").hidden = entry.kind === "docker";
    form.hidden = !entry.configurable;
    layout.hidden = false;
    update(method);
  }

  function readUrl() {
    const query = new URLSearchParams(location.search);
    const entry = byId.get(query.get("skript"));
    if (entry) {
      select(entry, query);
    } else {
      selected = null;
      closeSuggestions();
      search.value = "";
      status.textContent = "";
      category.value = "";
      populateCategory();
      layout.hidden = true;
    }
  }

  const startStep = steps.find((step) => step.dataset.step === "start");
  startStep.dataset.startLabel = startStep.querySelector(".cmd-head > span").textContent;
  for (const [key, label] of Object.entries(data.categories)) category.add(new Option(label, key));
  category.addEventListener("change", populateCategory);
  categoryEntry.addEventListener("change", () => {
    if (byId.has(categoryEntry.value)) select(byId.get(categoryEntry.value), undefined, "pushState");
  });
  search.addEventListener("input", () => openSuggestions(search.value));
  search.addEventListener("click", () => {
    if (popup.hidden) openSuggestions(search.value === selected?.name ? "" : search.value);
  });
  search.addEventListener("blur", () => {
    closeSuggestions();
    if (selected) search.value = selected.name;
  });
  search.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (popup.hidden) openSuggestions(search.value === selected?.name ? "" : search.value);
      if (options.length) {
        const step = event.key === "ArrowDown" ? 1 : -1;
        const index = current === -1 ? (step === 1 ? 0 : options.length - 1) : current + step;
        setCurrent(Math.min(options.length - 1, Math.max(0, index)));
      }
    } else if (event.key === "Enter" && !popup.hidden) {
      event.preventDefault();
      select(byId.get(options[Math.max(0, current)].dataset.id), undefined, "pushState");
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeSuggestions();
      search.value = selected?.name || "";
    }
  });
  popup.addEventListener("pointerdown", (event) => {
    if (event.target.closest("[data-id]")) event.preventDefault();
  });
  popup.addEventListener("click", (event) => {
    const option = event.target.closest("[data-id]");
    if (option) select(byId.get(option.dataset.id), undefined, "pushState");
  });
  form.addEventListener("input", () => update("replaceState"));
  form.addEventListener("submit", (event) => event.preventDefault());
  form.querySelector("[data-generator-reset]").addEventListener("click", () => {
    setDefaults();
    update("replaceState");
  });
  window.addEventListener("popstate", readUrl);
  readUrl();
  picker.hidden = false;
}

if (typeof module !== "undefined") {
  module.exports = { normalizeSearch, searchMatcher, validateSettings, generateCommands };
} else if (typeof nodvardScripts !== "undefined") {
  initCatalog(nodvardScripts);
  initGenerator(nodvardScripts);
}
