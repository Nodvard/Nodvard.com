"use strict";

function normalizeSearch(text) {
  return text.toLowerCase().replace(/ß/g, "ss").normalize("NFKD")
    .replace(/\p{M}/gu, "").replace(/[^a-z0-9]+/g, " ").trim();
}

function searchMatcher(query) {
  const normalized = normalizeSearch(query);
  const words = normalized.split(" ").filter(Boolean);
  const plain = (word) => word.replace(/(a|o|u)e/g, "$1");
  const compact = plain(words.join(""));
  return (index) => {
    if (!words.length) return true;
    if (words.every((word) => index.includes(word))) return true;
    const alternate = plain(index);
    return words.every((word) => index.includes(word) || alternate.includes(plain(word)))
      || alternate.replaceAll(" ", "").includes(compact);
  };
}

function compareEntries(locale) {
  const compare = new Intl.Collator(locale, { sensitivity: "base", numeric: true }).compare;
  return (a, b) => compare(a.name, b.name) || compare(a.id, b.id);
}

function setIcon(element, category) {
  element.querySelector("use").setAttribute("href", "/assets/script-icons.svg#" + category);
}

function entryRanker(query) {
  const ports = new Set();
  let text = query.replace(/(?:^|\s)ports?:\s*(\d+)\b/gi, (_, port) => {
    ports.add(Number(port));
    return " ";
  });
  text = text.replace(/(?:^|\s)(\d+)(?=\s|$)/g, (_, port) => {
    ports.add(Number(port));
    return " ";
  });
  const normalized = normalizeSearch(text);
  const matches = searchMatcher(text);
  const requiredPorts = [...ports];
  return (entry) => {
    if (requiredPorts.some((port) => !entry.portNumbers.includes(port)) || !matches(entry.search)) return -1;
    if (!normalized) return 0;
    if (entry.nameSearch === normalized) return 6;
    if (entry.nameSearch.startsWith(normalized)) return 5;
    if (matches(entry.nameSearch)) return 4;
    if (entry.aliasSearch.includes(normalized)) return 3;
    if (entry.aliasSearch.some(matches)) return 2;
    return 1;
  };
}

function catalogResults(entries, state, byName) {
  const rank = entryRanker(state.query);
  const categories = new Map();
  const kinds = new Map();
  let tested = 0;
  const hits = [];
  const increment = (counts, key) => counts.set(key, (counts.get(key) ?? 0) + 1);
  for (const entry of entries) {
    const score = rank(entry);
    if (score < 0) continue;
    const categoryMatch = !state.categories.length || state.categories.includes(entry.category);
    const kindMatch = !state.kinds.length || state.kinds.includes(entry.kind);
    const testMatch = !state.tested || Boolean(entry.tested);
    if (kindMatch && testMatch) increment(categories, entry.category);
    if (categoryMatch && testMatch) increment(kinds, entry.kind);
    if (categoryMatch && kindMatch && entry.tested) tested += 1;
    if (categoryMatch && kindMatch && testMatch) hits.push({ entry, score });
  }
  hits.sort((a, b) => {
    const key = state.sort === "newest" ? "added" : state.sort;
    const primary = key === "tested" || key === "updated" || key === "added"
      ? (b.entry[key] || "").localeCompare(a.entry[key] || "")
      : key === "name" ? 0 : b.score - a.score;
    return primary || byName(a.entry, b.entry);
  });
  return { results: hits.map(({ entry }) => entry), categories, kinds, tested };
}

function readCatalogState(query, hash, options) {
  const categories = query.has("kategorie")
    ? query.getAll("kategorie").filter((key) => options.categories.includes(key))
    : [options.category].filter(Boolean);
  if (!query.has("kategorie") && options.categories.includes(hash)) categories.splice(0, 1, hash);
  const positiveInteger = (value) => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : 0;
  const sort = query.get("sortierung");
  const view = query.get("ansicht");
  return {
    query: query.get("suche") || "",
    categories: [...new Set(categories)],
    kinds: [...new Set(query.getAll("typ").filter((key) => options.kinds.includes(key)))],
    tested: query.get("echttest") === "1",
    sort: ["name", "updated", "tested", "newest"].includes(sort) ? sort : "",
    view: ["cards", "list"].includes(view) ? view : "",
    limit: positiveInteger(query.get("anzahl")) || (positiveInteger(query.get("seite")) || 1) * options.pageSize,
  };
}

function catalogQuery(state, { category, pageSize }) {
  const query = new URLSearchParams();
  if (state.query.trim()) query.set("suche", state.query.trim());
  if (state.categories.length !== 1 || state.categories[0] !== category) {
    for (const key of state.categories) query.append("kategorie", key);
    if (category && !state.categories.length) query.set("kategorie", "");
  }
  for (const key of state.kinds) query.append("typ", key);
  if (state.tested) query.set("echttest", "1");
  if (state.sort) query.set("sortierung", state.sort);
  if (state.view) query.set("ansicht", state.view);
  if (state.limit !== pageSize) query.set("anzahl", state.limit);
  return query;
}

function initCatalog(data, updateStar) {
  const catalog = document.querySelector(".script-catalog");
  if (!catalog) return;

  const grid = catalog.querySelector("[data-skripte]");
  const list = catalog.querySelector("[data-list]");
  const table = list.closest("table");
  const tools = catalog.querySelector("[data-werkzeuge]");
  const search = document.getElementById("skripte-suche");
  const filters = document.getElementById("skripte-filter");
  const filterToggle = tools.querySelector("[data-filter-toggle]");
  const filterLabel = filterToggle.querySelector("[data-filter-label]");
  const sortButtons = [...tools.querySelectorAll("[data-sort]")];
  const tested = document.getElementById("skripte-test");
  const count = document.getElementById("skripte-zahl");
  const facets = [...tools.querySelectorAll("input[name]")].map((input) => {
    const counter = input.parentElement.querySelector("[data-facet-count]");
    return { input, counter, label: counter.parentElement.firstChild.textContent.trim() };
  });
  const active = tools.querySelector("[data-active]");
  const chips = active.querySelector("[data-chips]");
  const reset = active.querySelector("[data-reset]");
  const groups = catalog.querySelector("[data-groups]");
  const preview = catalog.querySelector("[data-preview]");
  const categoryOrder = Object.keys(data.categories);
  const empty = catalog.querySelector(".script-empty");
  const more = catalog.querySelector("[data-more]");
  const template = document.getElementById("script-card-template");
  const rowTemplate = document.getElementById("script-row-template");
  const views = [...catalog.querySelectorAll("[data-view]")];
  const byName = compareEntries(document.documentElement.lang);
  const mobile = window.matchMedia("(max-width: 670px)");
  const options = {
    category: catalog.dataset.category, categories: Object.keys(data.categories),
    kinds: facets.filter(({ input }) => input.name === "typ").map(({ input }) => input.value),
    pageSize: data.pageSize,
  };
  const prefix = catalog.dataset.base;
  let state;
  let shown = 0;
  let total = 0;
  let editingSearch = false;
  let returnTo = "";

  const group = (input) => input.name === "kategorie" ? "categories" : "kinds";

  function listItem(entry, compact) {
    const source = compact ? rowTemplate : template;
    const node = source.content.firstElementChild.cloneNode(true);
    const link = node.querySelector("a");
    link.href = prefix + entry.id + ".html";
    link.dataset.entry = entry.id;
    link.textContent = entry.name;
    updateStar(node.querySelector("[data-favorite]"), entry.id);
    setEntryLogo(node, entry);
    if (compact) {
      for (const cell of node.querySelectorAll("[data-cell]")) {
        cell.querySelector("[data-value]").textContent = entry[cell.dataset.cell] || "—";
      }
    } else {
      for (const field of node.querySelectorAll("[data-card]")) {
        field.textContent = entry[field.dataset.card];
        if (field.dataset.card === "measurement") field.hidden = !entry.measurement;
      }
    }
    return node;
  }

  function render() {
    const result = catalogResults(data.entries, state, byName);
    const hasQuery = Boolean(state.query.trim());
    const categoryPage = Boolean(options.category && state.categories.length === 1 && state.categories[0] === options.category);
    const defaultBrowse = !state.sort && !hasQuery && !state.kinds.length && !state.tested;
    const grouped = defaultBrowse && !options.category && !state.categories.length;
    const view = state.view || (mobile.matches && hasQuery ? "list" : "cards");
    for (const button of sortButtons) button.setAttribute("aria-pressed", String(state.sort === button.dataset.sort));

    const selected = [];
    for (const { input, label, counter } of facets) {
      const key = group(input);
      input.checked = state[key].includes(input.value);
      const amount = result[key].get(input.value) ?? 0;
      counter.textContent = "(" + amount + ")";
      if (input.checked) selected.push({ label, amount, input });
    }
    tested.checked = state.tested;
    if (state.tested) {
      selected.push({ label: tested.parentElement.textContent.trim(), amount: result.tested, input: tested });
    }
    const filterCount = selected.length;
    filterLabel.textContent = filterCount ? "Filter (" + filterCount + ")" : "Filter";
    chips.replaceChildren(...selected.map(({ label, amount, input }) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "scripts-action";
      button.dataset.facet = input.value;
      button.textContent = label + " (" + amount + ") ×";
      button.setAttribute("aria-label", chips.dataset.remove + " – " + label + " (" + amount + ")");
      button.addEventListener("click", () => {
        const index = [...chips.children].indexOf(item);
        input.checked = false;
        changeFilter(input);
        (chips.children[Math.min(index, chips.children.length - 1)]?.firstElementChild
          || (active.hidden ? search : reset)).focus();
      });
      item.append(button);
      return item;
    }));
    active.hidden = !selected.length && !hasQuery;

    for (const button of views) button.setAttribute("aria-pressed", String(button.dataset.view === view));
    const compact = view === "list";
    const groupedCards = grouped && !compact;
    groups.hidden = !groupedCards;
    preview.hidden = !groupedCards;
    grid.hidden = compact || groupedCards;
    table.hidden = !compact || !result.results.length;
    total = result.results.length;
    const categoryComparison = (a, b) => categoryOrder.indexOf(a.category) - categoryOrder.indexOf(b.category);
    const ordered = grouped && compact ? result.results.sort(categoryComparison) : result.results;
    shown = groupedCards || (categoryPage && defaultBrowse) ? total : Math.min(total, state.limit);
    const items = groupedCards ? [] : ordered.slice(0, shown).map((entry) => listItem(entry, compact));
    grid.replaceChildren(...(compact ? [] : items));
    list.replaceChildren(...(compact ? items : []));
    const countText = groupedCards || (categoryPage && defaultBrowse) ? count.dataset.initial :
      (shown < total ? count.dataset.partial : total === 1 ? count.dataset.one : count.dataset.many)
        .replace("{n}", total).replace("{shown}", shown);
    if (count.textContent !== countText) count.textContent = countText;
    empty.hidden = total !== 0;
    more.hidden = shown >= total;
  }

  function readUrl() {
    const saved = history.state;
    state = readCatalogState(new URLSearchParams(location.search), location.hash.slice(1), options);
    search.value = state.query;
    editingSearch = false;
    returnTo = saved?.entry || "";
    render();
    if (saved?.scroll !== undefined) {
      if (returnTo) {
        const links = catalog.querySelectorAll('[data-entry="' + CSS.escape(returnTo) + '"]');
        [...links].find((link) => link.getClientRects().length)?.focus({ preventScroll: true });
      }
      window.scrollTo({ top: saved.scroll, behavior: "instant" });
    }
  }

  function change(update, method = "pushState", resetLimit = true) {
    const scroll = window.scrollY;
    const nextState = { ...state, ...update };
    if (resetLimit) nextState.limit = data.pageSize;
    const query = catalogQuery(nextState, options);
    const url = location.pathname + (query.size ? "?" + query : "");
    if (url !== location.pathname + location.search + location.hash) {
      if (method === "pushState") saveScroll();
      history[method]({ scroll }, "", url);
    }
    returnTo = "";
    state = nextState;
    render();
  }

  function saveScroll() {
    history.replaceState({ scroll: window.scrollY, entry: returnTo }, "");
  }

  function changeFilter(input) {
    if (input === tested) {
      change({ tested: tested.checked });
    } else {
      const key = group(input);
      change({ [key]: facets.map(({ input }) => input)
        .filter((field) => group(field) === key && field.checked).map((field) => field.value) });
    }
  }

  filterToggle.addEventListener("click", () => {
    if (!filters.open) {
      filters.showModal();
      filterToggle.setAttribute("aria-expanded", "true");
    }
  });
  filters.addEventListener("close", () => {
    filterToggle.setAttribute("aria-expanded", "false");
    filterToggle.focus();
  });
  tools.addEventListener("change", (event) => {
    if (event.target.matches("#skripte-test, input[name]")) changeFilter(event.target);
  });
  for (const button of sortButtons) {
    button.addEventListener("click", () => change({ sort: button.dataset.sort }));
  }
  search.addEventListener("input", () => {
    change({ query: search.value }, editingSearch ? "replaceState" : "pushState");
    editingSearch = true;
  });
  search.addEventListener("blur", () => { editingSearch = false; });
  reset.addEventListener("click", () => {
    search.value = "";
    change({ query: "", categories: [], kinds: [], tested: false });
    search.focus();
  });
  more.addEventListener("click", () => {
    const previous = shown;
    change({ limit: Math.min(total, shown + data.pageSize) }, "pushState", false);
    (table.hidden ? grid : list).children[previous]?.querySelector("a").focus();
  });
  for (const button of views) {
    button.addEventListener("click", () => change({ view: button.dataset.view }, "pushState", false));
  }
  catalog.addEventListener("click", (event) => {
    const link = event.target.closest("[data-entry]");
    if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      returnTo = link.dataset.entry;
      saveScroll();
    }
  });
  window.addEventListener("pagehide", saveScroll);
  window.addEventListener("popstate", readUrl);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) readUrl();
  });
  mobile.addEventListener("change", render);
  history.scrollRestoration = "manual";
  tools.hidden = false;
  count.dataset.initial = count.textContent;
  readUrl();
}

function initCatalogReturn() {
  const link = document.querySelector("[data-catalog-back]");
  if (!link || !document.referrer) return;
  const from = new URL(document.referrer);
  if (from.origin !== location.origin ||
      !/^\/(?:en\/)?scripts\/(?:index\.html|kategorie\/[a-z-]+\.html)?$/.test(from.pathname)) return;
  link.href = from.href;
  link.addEventListener("click", (event) => {
    if (history.length > 1 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      history.back();
    }
  });
}

const favoritesKey = "nodvard-scripts.favorites";
const recentKey = "nodvard-scripts.recent";
const favoritesFormat = "nodvard-scripts-favorites";
const recentLimit = 8;

function storedIds(value) {
  if (!Array.isArray(value)) return [];
  return [...new Set(value.filter((id) => typeof id === "string" && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id)))];
}

function readIds(storage, key) {
  try {
    return storedIds(JSON.parse(storage.getItem(key)));
  } catch {
    return [];
  }
}

function writeIds(storage, key, ids) {
  try {
    storage.setItem(key, JSON.stringify(ids));
  } catch {
    // Keep the current page usable with blocked or full browser storage.
  }
}

function browserStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function rememberScript(ids, id) {
  return storedIds([id, ...ids]).slice(0, recentLimit);
}

function toggleFavorite(ids, id) {
  return ids.includes(id) ? ids.filter((item) => item !== id) : storedIds([...ids, id]);
}

function exportFavorites(ids) {
  return JSON.stringify({ format: favoritesFormat, version: 1, ids: storedIds(ids) }, null, 2) + "\n";
}

function importFavorites(text, ids) {
  const file = JSON.parse(text);
  if (file?.format !== favoritesFormat || file.version !== 1 || !Array.isArray(file.ids)
      || file.ids.some((id) => storedIds([id]).length !== 1)) {
    throw new Error("Invalid favorites file");
  }
  return storedIds([...ids, ...file.ids]);
}

function quickMatches(entries, query, byName, limit = 8) {
  const rank = entryRanker(query);
  return entries.map((entry) => ({ entry, score: rank(entry) }))
    .filter(({ score }) => score >= 0)
    .sort((a, b) => b.score - a.score || byName(a.entry, b.entry))
    .slice(0, limit).map(({ entry }) => entry);
}

function setEntryLogo(container, entry) {
  const frame = container.querySelector(".script-app-logo");
  setIcon(frame, entry.category);
  if (!entry.logo) return;
  const img = document.createElement("img");
  img.src = entry.logo;
  img.width = img.height = 40;
  img.alt = "";
  img.loading = "lazy";
  img.decoding = "async";
  frame.prepend(img);
}

function buildScriptLink(entry, prefix, setEntry = false) {
  const item = document.createElement("li");
  const link = document.createElement("a");
  link.href = prefix + entry.id + ".html";
  if (setEntry) link.dataset.entry = entry.id;
  const info = document.createElement("span");
  const title = document.createElement("strong");
  title.textContent = entry.name;
  const type = document.createElement("small");
  type.textContent = entry.kindLabel;
  info.append(title, type);
  link.append(info);
  item.append(link);
  return item;
}

function initQuickSearch(data) {
  const modal = document.getElementById("scripts-quick-search");
  const trigger = document.querySelector("[data-quick-open]");
  if (!modal || !trigger || typeof modal.showModal !== "function") return;
  const input = modal.querySelector("input");
  const results = modal.querySelector("[data-quick-results]");
  const empty = modal.querySelector("[data-quick-empty]");
  const status = modal.querySelector("[data-quick-status]");
  const byName = compareEntries(document.documentElement.lang);
  const index = new Map(data.entries.map((entry) => [entry.id, entry]));
  const startingPoints = (data.startingPoints || []).map((id) => index.get(id)).filter(Boolean);
  let previousFocus;
  if (/Mac|iP(?:ad|hone)/.test(navigator.platform)) {
    trigger.querySelector("[data-shortcut]").textContent = "⌘ K";
  }

  function render() {
    const hits = !input.value.trim() && startingPoints.length
      ? startingPoints : quickMatches(data.entries, input.value, byName);
    results.replaceChildren(...hits.map((entry) => buildScriptLink(entry, modal.dataset.prefix)));
    empty.hidden = hits.length > 0;
    empty.textContent = empty.hidden ? "" : modal.dataset.empty;
    status.textContent = modal.dataset.count.replace("{n}", hits.length);
  }

  function open() {
    if (modal.open) {
      input.focus();
      input.select();
      return;
    }
    previousFocus = document.activeElement;
    input.value = "";
    render();
    modal.showModal();
    input.focus();
  }

  modal.addEventListener("close", () => {
    if (previousFocus?.isConnected) previousFocus.focus();
  });
  modal.addEventListener("click", (event) => {
    if (event.target === modal) {
      const rect = modal.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) modal.close();
    }
  });
  modal.addEventListener("keydown", (event) => {
    const links = [...results.querySelectorAll("a")];
    if (!links.length) return;
    const position = links.indexOf(document.activeElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      (links[position + 1] || input).focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      (position < 0 ? links.at(-1) : links[position - 1] || input).focus();
    } else if (event.key === "Enter" && event.target === input && !event.isComposing) {
      event.preventDefault();
      links[0].click();
    }
  });
  input.addEventListener("input", render);
  trigger.addEventListener("click", open);
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      open();
    }
  });
  trigger.hidden = false;
}

function initLibrary(data) {
  const storage = browserStorage();
  const index = new Map(data.entries.map((entry) => [entry.id, entry]));
  const catalog = document.querySelector(".script-catalog");
  const detail = document.querySelector("[data-detail]");
  const library = document.querySelector("[data-library]");
  let favorites = readIds(storage, favoritesKey);
  let recent = readIds(storage, recentKey);
  let active = "";
  function trackDetail() {
    if (!detail) return;
    recent = rememberScript(recent, detail.dataset.detail);
    writeIds(storage, recentKey, recent);
  }
  trackDetail();

  function updateStar(button, id = button.dataset.favorite) {
    const saved = favorites.includes(id);
    button.dataset.favorite = id;
    button.setAttribute("aria-pressed", String(saved));
    const action = saved ? button.dataset.remove : button.dataset.label;
    button.title = action;
    button.setAttribute("aria-label", action + " · " + index.get(id).name);
    button.hidden = false;
  }

  const renderStars = () => {
    for (const button of document.querySelectorAll("[data-favorite]")) {
      if (index.has(button.dataset.favorite)) updateStar(button);
    }
  };

  function renderLibrary() {
    if (!library) return;
    const lists = { recent: recent.filter((id) => index.has(id)), favorites: favorites.filter((id) => index.has(id)) };
    for (const button of library.querySelectorAll("[data-library-tab]")) {
      const key = button.dataset.libraryTab;
      button.setAttribute("aria-pressed", String(key === active));
      button.querySelector("[data-library-count]").textContent = lists[key].length;
    }
    const panel = library.querySelector("#scripts-library-panel");
    panel.hidden = !active;
    if (!active) return;
    const items = panel.querySelector("[data-library-items]");
    items.replaceChildren(...lists[active].map((id) => buildScriptLink(index.get(id), catalog.dataset.base, true)));
    panel.querySelector("[data-favorite-transfer]").hidden = active !== "favorites";
    panel.querySelector("[data-library-status]").textContent = lists[active].length ? "" : library.dataset[
      active === "favorites" ? "favoriteEmpty" : "recentEmpty"
    ];
  }

  function saveFavorites(ids) {
    favorites = ids;
    writeIds(storage, favoritesKey, favorites);
    renderStars();
    renderLibrary();
  }

  function reload() {
    if (!storage) return;
    favorites = readIds(storage, favoritesKey);
    recent = readIds(storage, recentKey);
    renderStars();
    renderLibrary();
  }

  document.addEventListener("click", (event) => {
    const star = event.target.closest("[data-favorite]");
    if (star && index.has(star.dataset.favorite)) saveFavorites(toggleFavorite(favorites, star.dataset.favorite));
  });

  if (library) {
    for (const tab of library.querySelectorAll("[data-library-tab]")) {
      tab.addEventListener("click", () => {
        active = active === tab.dataset.libraryTab ? "" : tab.dataset.libraryTab;
        renderLibrary();
      });
    }
    const fileInput = library.querySelector("[data-import-file]");
    library.querySelector("[data-import]").addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
      const file = fileInput.files[0];
      if (!file) return;
      const status = library.querySelector("[data-library-status]");
      try {
        if (file.size > 65536) throw new Error("Invalid favorites file");
        saveFavorites(importFavorites(await file.text(), favorites));
        status.textContent = library.dataset.imported;
      } catch {
        status.textContent = library.dataset.invalid;
      } finally {
        fileInput.value = "";
      }
    });
    library.querySelector("[data-export]").addEventListener("click", () => {
      const url = URL.createObjectURL(new Blob([exportFavorites(favorites)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "nodvard-scripts-favorites.json";
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    library.hidden = false;
    renderLibrary();
  }

  window.addEventListener("storage", (event) => {
    if (event.key === favoritesKey || event.key === recentKey || event.key === null) reload();
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      reload();
      trackDetail();
    }
  });
  renderStars();
  return updateStar;
}

function initShare() {
  const button = document.querySelector("[data-share]");
  if (!button) return;
  const status = document.querySelector("[data-share-status]");
  const url = document.querySelector('link[rel="canonical"]').href;

  button.addEventListener("click", async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: document.title, url });
        return;
      } catch (error) {
        if (error?.name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      status.textContent = button.dataset.copied;
    } catch {
      window.prompt(button.getAttribute("aria-label"), url);
    }
  });
  button.hidden = false;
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

function maintenanceCommand(entry, action, ctid = "", storage = "") {
  if (!entry.configurable || !["update", "sichern", "entfernen"].includes(action)
      || !/^[1-9][0-9]{2,8}$(?![\s\S])/.test(ctid)) return "";
  let options = "NS_AKTION=" + action + " NS_CTID=" + shellValue(ctid);
  if (action === "sichern") {
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_.-]*$(?![\s\S])/.test(storage)) return "";
    options += " NS_BACKUP_STORAGE=" + shellValue(storage);
  }
  const { download, verify, start } = entry.commands;
  return download + " &&\n" + verify + " &&\n" + options + " " + start;
}

function initDetailActions() {
  const tabs = [...document.querySelectorAll("[data-detail-tab]")];
  if (tabs.length < 2) return;
  const sections = [...document.querySelectorAll("[data-detail-action]")];
  let active = "#install";
  function activate(hash) {
    if (tabs.some((tab) => tab.hash === hash)) active = hash;
    for (const tab of tabs) {
      if (tab.hash === active) tab.setAttribute("aria-current", "true");
      else tab.removeAttribute("aria-current");
    }
    for (const section of sections) section.hidden = "#" + section.id !== active;
  }
  for (const tab of tabs) tab.addEventListener("click", () => activate(tab.hash));
  window.addEventListener("hashchange", () => activate(location.hash));
  activate(location.hash);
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
  const output = layout.querySelector(".script-output");
  const switcher = layout.querySelector(".script-mobile-switch");
  const actionTabs = layout.querySelector("[data-action-tabs]");
  const actionButtons = [...actionTabs.querySelectorAll("[data-aktion]")];
  const maintenance = layout.querySelector("[data-maintenance]");
  const ctid = document.getElementById("maintenance-ctid");
  const storage = document.getElementById("maintenance-storage");
  const panels = { settings: form, commands: output };
  const panelScroll = new Map();
  const byName = compareEntries(document.documentElement.lang);
  const entries = [...data.entries].sort(byName);
  const byId = new Map(entries.map((entry) => [entry.id, entry]));
  const baseFields = Array.from(form.querySelectorAll("[name]")).map((input) => ({
    name: input.name, input, pattern: input.dataset.pattern ? new RegExp("^(?:" + input.dataset.pattern + ")$(?![\\s\\S])") : null
  }));
  let fields = baseFields;
  let selected = null;
  let options = [];
  let current = -1;
  let action = "install";

  function updateMaintenance() {
    const output = maintenance.querySelector("[data-maintenance-command]");
    const text = maintenanceCommand(selected, action, ctid.value, storage.value);
    output.querySelector("code").textContent = text;
    output.hidden = !text;
  }

  function selectAction(key) {
    const active = actionButtons.find((button) => button.dataset.aktion === key && selected.configurable);
    action = active ? key : "install";
    const installing = action === "install";
    for (const button of actionButtons) button.setAttribute("aria-pressed", String(button.dataset.aktion === action));
    actionTabs.hidden = !selected.configurable;
    form.hidden = !selected.configurable || !installing;
    output.hidden = !installing;
    switcher.hidden = !selected.configurable || !installing;
    maintenance.hidden = installing;
    maintenance.querySelector("[data-action-title]").textContent = active?.textContent || "";
    maintenance.querySelector("[data-backup-field]").hidden = action !== "sichern";
    for (const note of maintenance.querySelectorAll("[data-wartung]")) note.hidden = note.dataset.wartung !== action;
    updateMaintenance();
  }

  function activatePanel(key) {
    const previous = layout.dataset.panel;
    if (key === previous) return;
    panelScroll.set(previous, window.scrollY);
    layout.dataset.panel = key;
    for (const button of switcher.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.panel === key));
    }
    panels[key].focus({ preventScroll: true });
    if (panelScroll.has(key)) {
      window.scrollTo({ top: panelScroll.get(key), behavior: "instant" });
    } else {
      panels[key].scrollIntoView({ block: "start", behavior: "instant" });
    }
  }

  switcher.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-panel]");
    if (button) activatePanel(button.dataset.panel);
  });

  function closeSuggestions() {
    popup.hidden = true;
    status.classList.add("sr");
    search.setAttribute("aria-expanded", "false");
    search.removeAttribute("aria-activedescendant");
    current = -1;
  }

  function openSuggestions(query) {
    const { results } = catalogResults(entries, {
      query, categories: [], kinds: [], tested: false, sort: "",
    }, byName);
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
    if (options.length === 1) status.textContent = status.dataset.one;
    else status.textContent = options.length ? status.dataset.many.replace("{n}", options.length) : status.dataset.noMatches;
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
    const docs = document.createElement("small");
    const docsLink = document.createElement("a");
    docsLink.href = "docs/#" + field.name;
    docsLink.textContent = layout.dataset.docLabel;
    docs.append(docsLink);
    item.append(docs);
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
    if (commands.prepare) commands.download = commands.prepare + " &&\n" + commands.download;
    for (const item of steps) {
      const step = item.dataset.step;
      const text = hasErrors && (step === "start" || step === "dry") ? "" : commands[step] || "";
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
    if (action !== "install") query.set("aktion", action);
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
    if (selected?.id !== entry.id) {
      ctid.value = "";
      storage.value = "";
      panelScroll.clear();
      layout.dataset.panel = "settings";
      for (const button of switcher.querySelectorAll("button")) {
        button.setAttribute("aria-pressed", String(button.dataset.panel === "settings"));
      }
    }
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
    layout.querySelector("[data-expected-checksum]").textContent = entry.commands.checksum;
    layout.querySelector("[data-standard]").hidden = entry.configurable;
    layout.querySelector("[data-docker]").hidden = entry.kind !== "docker";
    layout.querySelector("[data-proxmox]").hidden = entry.kind === "docker";
    const hint = form.querySelector("[data-ram-hint]");
    hint.textContent = entry.ramHint;
    hint.hidden = !entry.ramHint;
    selectAction(query.get("aktion"));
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
  maintenance.addEventListener("input", updateMaintenance);
  for (const button of actionButtons) {
    button.addEventListener("click", () => {
      selectAction(button.dataset.aktion);
      update("pushState");
    });
  }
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
  module.exports = { normalizeSearch, searchMatcher, entryRanker, catalogResults, readCatalogState, catalogQuery,
    validateSettings, generateCommands, maintenanceCommand, readIds, writeIds, rememberScript, toggleFavorite,
    exportFavorites, importFavorites, quickMatches };
} else {
  initCatalogReturn();
  if (typeof nodvardScripts !== "undefined") {
    const updateStar = initLibrary(nodvardScripts);
    initCatalog(nodvardScripts, updateStar);
    initQuickSearch(nodvardScripts);
    initGenerator(nodvardScripts);
    initShare();
    initDetailActions();
  }
}
