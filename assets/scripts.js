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
    const categoryMatch = !state.categories.length || state.categories.some((key) => matchesCategory(entry, key));
    const kindMatch = !state.kinds.length || state.kinds.includes(entry.kind);
    const testMatch = !state.tested || Boolean(entry.tested);
    if (kindMatch && testMatch) {
      increment(categories, entry.category);
      if (entry.group && entry.group !== entry.category) increment(categories, entry.group);
    }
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

function matchesCategory(entry, key) {
  return entry.category === key || entry.group === key;
}

function readCatalogState(query, hash, options) {
  const categories = query.has("kategorie")
    ? query.getAll("kategorie").filter((key) => options.categories.includes(key))
    : [options.category].filter(Boolean);
  if (!query.has("kategorie") && options.categories.includes(hash)) categories.splice(0, 1, hash);
  const positiveInteger = (value) => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : 0;
  const legacyPage = positiveInteger(query.get("seite"));
  const sort = query.get("sortierung");
  const view = query.get("ansicht");
  return {
    query: query.get("suche") || "",
    categories: [...new Set(categories)],
    kinds: [...new Set(query.getAll("typ").filter((key) => options.kinds.includes(key)))],
    tested: query.get("echttest") === "1",
    sort: ["name", "updated", "tested", "newest"].includes(sort) ? sort : "",
    view: view === "liste" ? "list" : ["cards", "list", "grouped"].includes(view) ? view : "",
    // Older links counted pages of 24 entries.
    limit: positiveInteger(query.get("anzahl")) || (legacyPage ? legacyPage * 24 : options.pageSize),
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

function catalogView(options, state, narrow) {
  const view = state.view;
  if (view && (view !== "grouped" || !options.category)) return view;
  return narrow && state.query.trim() ? "list" : "cards";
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
  const sort = document.getElementById("skripte-sort");
  const viewSelect = document.getElementById("skripte-ansicht");
  const categorySelect = document.getElementById("skripte-kategorie");
  const categoryDefault = [...categorySelect.options].find((option) => option.defaultSelected) || categorySelect.options[0];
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
  const groupPreview = groups.querySelector("[data-group-preview]");
  const previewSize = Number(groups.dataset.previewSize);
  const groupSections = [...groups.querySelectorAll("[data-category-group]")];
  const resultsHeading = catalog.querySelector("[data-results-heading]");
  const empty = catalog.querySelector(".script-empty");
  const more = catalog.querySelector("[data-more]");
  const template = document.getElementById("script-card-template");
  const rowTemplate = document.getElementById("script-row-template");
  const byName = compareEntries(document.documentElement.lang);
  const mobile = window.matchMedia("(max-width: 670px)");
  if (search.dataset.mobilePlaceholder) {
    const narrow = window.matchMedia("(max-width: 600px)");
    const fullPlaceholder = search.placeholder;
    const updatePlaceholder = () => {
      search.placeholder = narrow.matches ? search.dataset.mobilePlaceholder : fullPlaceholder;
    };
    narrow.addEventListener("change", updatePlaceholder);
    updatePlaceholder();
  }
  const options = {
    category: catalog.dataset.category, categories: Object.keys({ ...data.categories, ...data.groups }),
    kinds: facets.filter(({ input }) => input.name === "typ").map(({ input }) => input.value),
    pageSize: data.pageSize,
  };
  const prefix = catalog.dataset.base;
  const entries = options.category ? data.entries.filter((entry) => matchesCategory(entry, options.category)) : data.entries;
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
      node.querySelector("[data-row-category]").textContent = entry.categoryLabel;
      node.querySelector("[data-row-kind]").textContent = entry.kindLabel;
      node.querySelector("[data-row-specs]").textContent = entry.cardSpecs;
      for (const cell of node.querySelectorAll("[data-cell]")) {
        cell.querySelector("[data-value]").textContent = entry[cell.dataset.cell] || "—";
      }
    } else {
      for (const field of node.querySelectorAll("[data-card]")) {
        field.textContent = entry[field.dataset.card];
      }
    }
    node.toggleAttribute("data-nodvard", entry.category === "nodvard");
    return node;
  }

  function render() {
    const result = catalogResults(entries, state, byName);
    const hasQuery = Boolean(state.query.trim());
    const view = catalogView(options, state, mobile.matches);
    sort.value = state.sort;
    viewSelect.value = view;

    const selected = [];
    for (const { input, label, counter } of facets) {
      const key = group(input);
      input.checked = state[key].includes(input.value);
      const amount = result[key].get(input.value) ?? 0;
      counter.textContent = "(" + amount + ")";
      input.disabled = amount === 0 && !input.checked;
      if (input.checked) selected.push({ key: input.value, label, amount, remove: () => {
        input.checked = false;
        changeFilter(input);
      } });
    }
    tested.checked = state.tested;
    if (state.tested) {
      selected.push({ key: tested.value, label: tested.parentElement.textContent.trim(), amount: result.tested,
        remove: () => change({ tested: false }) });
    }
    for (const key of state.categories) {
      if (key === options.category || data.groups[key]) continue;
      selected.push({ key, label: data.categories[key], amount: result.categories.get(key) ?? 0,
        remove: () => change({ categories: state.categories.filter((category) => category !== key) }) });
    }
    const filterCount = selected.length;
    filterLabel.textContent = filterCount ? "Filter (" + filterCount + ")" : "Filter";
    chips.replaceChildren(...selected.map(({ key, label, amount, remove }) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "scripts-action";
      button.dataset.facet = key;
      button.textContent = label + " (" + amount + ") ×";
      button.setAttribute("aria-label", chips.dataset.remove + " – " + label + " (" + amount + ")");
      button.addEventListener("click", () => {
        const index = [...chips.children].indexOf(item);
        remove();
        (chips.children[Math.min(index, chips.children.length - 1)]?.firstElementChild
          || (active.hidden ? search : reset)).focus();
      });
      item.append(button);
      return item;
    }));
    active.hidden = !filterCount && !hasQuery;
    const news = catalog.querySelector("[data-neuheiten]");
    if (news) news.hidden = Boolean(filterCount || hasQuery);

    const compact = view === "list";
    const grouped = view === "grouped";
    groups.hidden = !grouped;
    grid.hidden = compact || grouped;
    table.hidden = !compact || !result.results.length;
    total = result.results.length;
    shown = Math.min(total, state.limit);
    let items = [];
    if (grouped) {
      const byCategory = new Map(groupSections.map((section) => [section.dataset.categoryGroup, []]));
      for (const entry of result.results) byCategory.get(entry.group)?.push(entry);
      shown = 0;
      let truncated = false;
      for (const section of groupSections) {
        const matches = byCategory.get(section.dataset.categoryGroup);
        const groupItems = matches.slice(0, previewSize);
        const all = section.querySelector("[data-group-more]");
        all.hidden = matches.length <= groupItems.length;
        all.firstElementChild.textContent = groups.dataset.all + " " + matches.length;
        truncated ||= !all.hidden;
        section.hidden = !groupItems.length;
        section.querySelector("ul").replaceChildren(...groupItems.map((entry) => listItem(entry, false)));
        shown += groupItems.length;
      }
      groupPreview.hidden = !truncated;
    } else {
      items = result.results.slice(0, shown).map((entry) => listItem(entry, compact));
    }
    grid.replaceChildren(...(compact ? [] : items));
    list.replaceChildren(...(compact ? items : []));
    resultsHeading.hidden = !filterCount && !hasQuery && shown === total;
    const countText = (shown < total ? count.dataset.partial : total === 1 ? count.dataset.one : count.dataset.many)
        .replace("{n}", total).replace("{shown}", shown);
    if (count.textContent !== countText) count.textContent = countText;
    empty.hidden = total !== 0;
    more.hidden = grouped || shown >= total;
  }

  function readUrl() {
    const saved = history.state;
    categorySelect.value = categoryDefault.value;
    state = readCatalogState(new URLSearchParams(location.search), location.hash.slice(1), options);
    if (options.category) state.categories = [options.category];
    if (tested.parentElement.hidden) state.tested = false;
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
      const current = state[key].filter((value) => value !== input.value);
      change({ [key]: input.checked ? [...current, input.value] : current });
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
  sort.addEventListener("change", () => change({ sort: sort.value }));
  categorySelect.addEventListener("change", () => {
    // Nur Ziele auf dieser Seite öffnen, keine fremden oder Skript-Adressen.
    const target = new URL(categorySelect.value, location.href);
    if (target.origin === location.origin) location.href = target.href;
  });
  search.addEventListener("input", () => {
    change({ query: search.value }, editingSearch ? "replaceState" : "pushState");
    editingSearch = true;
  });
  search.addEventListener("blur", () => { editingSearch = false; });
  reset.addEventListener("click", () => {
    search.value = "";
    change({ query: "", categories: [options.category].filter(Boolean), kinds: [], tested: false });
    search.focus();
  });
  more.addEventListener("click", () => {
    const previous = shown;
    change({ limit: Math.min(total, shown + data.pageSize) }, "pushState", false);
    const container = !groups.hidden ? groups : !table.hidden ? list : grid;
    container.querySelectorAll("[data-entry]")[previous]?.focus();
  });
  viewSelect.addEventListener("change", () => change({ view: viewSelect.value }, "pushState", false));
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      search.focus();
    }
  });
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
  frame.querySelector("img")?.remove();
  frame.querySelector(".script-logo-initials").textContent = entry.initials;
  if (!entry.logo) return;
  const img = document.createElement("img");
  img.width = img.height = 40;
  img.alt = "";
  img.src = entry.logo;
  frame.append(img);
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
  const triggers = document.querySelectorAll("[data-quick-open]");
  if (!modal || !triggers.length || typeof modal.showModal !== "function") return;
  const input = modal.querySelector("input");
  const results = modal.querySelector("[data-quick-results]");
  const empty = modal.querySelector("[data-quick-empty]");
  const status = modal.querySelector("[data-quick-status]");
  const byName = compareEntries(document.documentElement.lang);
  const index = new Map(data.entries.map((entry) => [entry.id, entry]));
  const startingPoints = (data.startingPoints || []).map((id) => index.get(id)).filter(Boolean);
  let previousFocus;
  const apple = /Mac|iP(?:ad|hone)/.test(navigator.platform);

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
  for (const trigger of triggers) {
    if (apple) trigger.querySelector("[data-shortcut]").textContent = "⌘ K";
    trigger.addEventListener("click", open);
    trigger.hidden = false;
  }
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      open();
    }
  });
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
    if (active === "recent" && !lists.recent.length) active = "";
    for (const button of library.querySelectorAll("[data-library-tab]")) {
      const key = button.dataset.libraryTab;
      button.hidden = key === "recent" && !lists.recent.length;
      button.setAttribute("aria-pressed", String(key === active));
      const count = button.querySelector("[data-library-count]");
      count.hidden = !lists[key].length;
      count.textContent = lists[key].length;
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

const generatorVariables = new Set([
  "NS_CTID", "NS_HOSTNAME", "NS_CORES", "NS_MEMORY", "NS_DISK", "NS_BRIDGE",
  "NS_STORAGE", "NS_TEMPLATE_STORAGE", "NS_IP", "NS_GATEWAY", "NS_DNS", "NS_REMOVE_ON_ERROR",
]);
const appVariables = new Map([
  ["minecraft", "NS_MINECRAFT_EULA"], ["qbittorrent", "NS_QBITTORRENT_WEBUI_PORT"],
]);

function starterCommand(entry) {
  if (!/^[a-f0-9]{40}$(?![\s\S])/.test(entry.releaseCommit)
      || !/^[a-z0-9]+(?:-[a-z0-9]+)*$(?![\s\S])/.test(entry.id)) return "";
  return "NS_RELEASE_COMMIT=" + entry.releaseCommit + " bash /usr/local/lib/nodvard-scripts/start.sh " + entry.id;
}

function generateCommands(entry, values) {
  const starter = starterCommand(entry);
  if (!starter) return { start: "", dry: "" };
  const assignments = Object.entries(entry.configurable ? values : {})
    .filter(([name, value]) => typeof value === "string" && value
      && (generatorVariables.has(name) || appVariables.get(entry.id) === name))
    .map(([name, value]) => name + "=" + shellValue(value));
  const start = [...assignments, starter].join(" ");
  const dry = "NS_DRY_RUN=1 " + start;
  return { start: values.NS_DRY_RUN === "1" ? dry : start, dry };
}

function terminalCommand(text) {
  const continuation = " \\\n  ";
  return text.replace(/^(curl -fsSL -o \S+) /gm, "$1 \\\n")
    .replace(/^(?:(?:NS|DECK)_[A-Z0-9_]+=(?:'[^'\n]*'(?:\\''[^'\n]*')*|"[^"\n]*"|[^ '"\n]+) )+/gm,
      (assignments) => assignments.replace(/((?:NS|DECK)_[A-Z0-9_]+=(?:'[^'\n]*'(?:\\''[^'\n]*')*|"[^"\n]*"|[^ '"\n]+)) /g,
        "$1" + continuation));
}

function maintenanceCommand(entry, action, ctid = "", storage = "") {
  const starter = starterCommand(entry);
  if (!starter || !entry.configurable || !["update", "sichern", "entfernen"].includes(action)
      || !/^[1-9][0-9]{2,8}$(?![\s\S])/.test(ctid)) return "";
  let options = "NS_CTID=" + shellValue(ctid);
  if (action === "sichern") {
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_.-]*$(?![\s\S])/.test(storage)) return "";
    options += " NS_BACKUP_STORAGE=" + shellValue(storage);
  }
  return options + " " + starter + " " + action;
}

function initDetailLinks() {
  const detail = document.querySelector("[data-detail]");
  if (!detail) return;
  const tabs = detail.querySelectorAll(".scripts-detail-tabs a");
  function reveal(hash) {
    for (const tab of tabs) {
      if (tab.hash === hash) tab.setAttribute("aria-current", "location");
      else tab.removeAttribute("aria-current");
    }
    const target = hash && document.getElementById(hash.slice(1));
    if (!target || !detail.contains(target)) return;
    for (let section = target.closest("details"); section; section = section.parentElement.closest("details")) {
      section.open = true;
    }
  }
  detail.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (link) reveal(link.hash);
  });
  window.addEventListener("hashchange", () => reveal(location.hash));
  reveal(location.hash);
}

function initGenerator(data) {
  const form = document.querySelector("[data-generator]");
  if (!form) return;

  const picker = document.querySelector("[data-picker]");
  const examples = document.querySelector("[data-generator-examples]");
  const search = document.getElementById("generator-search");
  const clearSearch = document.querySelector("[data-generator-clear]");
  const popup = document.getElementById("generator-suggestions");
  const status = document.getElementById("generator-matches");
  const category = document.getElementById("generator-category");
  const categoryEntry = document.getElementById("generator-option");
  const layout = document.querySelector("[data-generator-layout]");
  const ipMode = document.getElementById("generator-ip-mode");
  const staticFields = form.querySelector("[data-static]");
  const appContainer = form.querySelector("[data-app-fields]");
  const steps = Array.from(layout.querySelectorAll("[data-step]"));
  const share = layout.querySelector("[data-settings-share]");
  const copySettings = share.querySelector("[data-copy-settings]");
  const shareStatus = share.querySelector("[role=status]");
  const settings = document.getElementById("generator-einstellungen");
  const output = document.getElementById("generator-befehle");
  const switcher = layout.querySelector(".script-mobile-switch");
  const actionTabs = layout.querySelector("[data-action-tabs]");
  const actionButtons = [...actionTabs.querySelectorAll("[data-aktion]")];
  const maintenance = layout.querySelector("[data-maintenance]");
  const ctid = document.getElementById("maintenance-ctid");
  const storage = document.getElementById("maintenance-storage");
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
    const command = maintenance.querySelector("[data-maintenance-command]");
    const text = maintenanceCommand(selected, action, ctid.value, storage.value);
    command.querySelector("code").textContent = terminalCommand(text);
    command.hidden = !text;
  }

  function selectAction(key) {
    const active = actionButtons.find((button) => button.dataset.aktion === key && selected.configurable);
    action = active ? key : "install";
    const installing = action === "install";
    for (const button of actionButtons) button.setAttribute("aria-pressed", String(button.dataset.aktion === action));
    actionTabs.hidden = !selected.configurable;
    settings.hidden = !selected.configurable || !installing;
    for (const field of layout.querySelectorAll("[data-setting-summary]")) {
      field.hidden = !selected.configurable || !installing;
    }
    output.hidden = !installing;
    switcher.hidden = !selected.configurable || !installing;
    maintenance.hidden = installing;
    maintenance.querySelector("[data-action-title]").textContent = active?.textContent || "";
    maintenance.querySelector("[data-backup-field]").hidden = action !== "sichern";
    for (const note of maintenance.querySelectorAll("[data-wartung]")) note.hidden = note.dataset.wartung !== action;
    updateMaintenance();
  }

  function activatePanel(key) {
    layout.dataset.panel = key;
    for (const button of switcher.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.panel === key));
    }
    if (key === "settings") settings.open = true;
  }

  switcher.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-panel]");
    if (button) activatePanel(button.dataset.panel);
  });
  form.querySelector("[data-to-commands]").addEventListener("click", () => {
    activatePanel("commands");
    output.focus();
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
      if (!groups.has(entry.group)) groups.set(entry.group, []);
      groups.get(entry.group).push(entry);
    }
    options = [];
    current = -1;
    search.removeAttribute("aria-activedescendant");
    const fragment = document.createDocumentFragment();
    for (const [key, matchesInCategory] of groups) {
      const group = document.createElement("div");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", data.groups[key]);
      const heading = document.createElement("div");
      heading.className = "script-suggestion-heading";
      heading.setAttribute("aria-hidden", "true");
      heading.textContent = data.groups[key];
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
      if (entry.group === category.value) categoryEntry.add(new Option(entry.name, entry.id));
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
    if (field.name === "NS_MINECRAFT_EULA" && field.url === "https://www.minecraft.net/eula") {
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
        const fieldHelp = document.getElementById(name + "-help");
        const hint = form.dataset[issue] || help || fieldHelp.dataset.hint || fieldHelp.textContent;
        const message = issue ? hint : "";
        if (error.textContent !== message) error.textContent = message;
      }
    }
    const hasErrors = Object.keys(errors).length > 0;
    const commands = generateCommands(selected, values);
    for (const item of steps) {
      const step = item.dataset.step;
      const text = hasErrors && (step === "start" || step === "dry") ? "" : terminalCommand(commands[step] || "");
      item.hidden = !text;
      const code = document.getElementById("cmd-generator-" + step);
      if (code.textContent !== text) code.textContent = text;
    }
    layout.querySelector("[data-invalid-command]").hidden = !hasErrors;
    let ports = selected.ports;
    for (const field of active) {
      if (field.replacesPort && values[field.name] && !errors[field.name]) {
        ports = ports.replace(new RegExp("\\b" + field.replacesPort + "\\b", "g"), values[field.name]);
      }
    }
    layout.querySelector('[data-selected="ports"]').textContent = ports || "—";
    if (selected.configurable) {
      const node = form.dataset.onNode;
      const coreLabel = form.querySelector('label[for="NS_CORES"]').textContent;
      const value = (name, fallback = "—") => !errors[name] && values[name] || fallback;
      const ram = value("NS_MEMORY", "");
      const memory = ram ? (Number(ram) / 1024).toLocaleString(document.documentElement.lang, { maximumFractionDigits: 3 }) + " GiB" : "";
      const disk = value("NS_DISK", "");
      form.querySelector("[data-ram-value]").textContent = memory;
      layout.querySelector('[data-selected="resource"]').textContent =
        [value("NS_CORES") + " " + coreLabel, memory ? memory + " RAM" : "—",
          disk ? disk + " GiB " + form.dataset.diskLabel : "—"].join(" · ");
      layout.querySelector("[data-settings-host]").textContent =
        [value("NS_HOSTNAME"), value("NS_CTID", node)].join(" · ");
      layout.querySelector("[data-settings-network]").textContent =
        [value("NS_BRIDGE"), staticIP ? value("NS_IP") : "DHCP", staticIP && values.NS_GATEWAY && value("NS_GATEWAY"),
          staticIP && values.NS_DNS && value("NS_DNS")].filter(Boolean).join(" · ");
      const stores = [value("NS_STORAGE", ""), value("NS_TEMPLATE_STORAGE", "")];
      layout.querySelector("[data-settings-storage]").textContent =
        stores.some(Boolean) ? stores.map((storage) => storage || node).join(" / ") : form.dataset.automaticStorage;
    }

    const query = new URLSearchParams({ skript: selected.id });
    if (action !== "install") query.set("aktion", action);
    if (selected.configurable && staticIP) query.set("netz", "static");
    for (const field of active) {
      if (field.kind !== "consent" && values[field.name] !== defaults(field) && !errors[field.name]) {
        query.set(field.name, values[field.name]);
      }
    }
    copySettings.value = "?" + query;
    shareStatus.textContent = "";
    const url = location.pathname + "?" + query;
    if (method && url !== location.pathname + location.search) history[method](null, "", url);
  }

  function select(entry, query = new URLSearchParams(), method) {
    if (selected?.id !== entry.id) {
      ctid.value = "";
      storage.value = "";
      activatePanel("commands");
      settings.open = true;
      layout.querySelector(".script-selection-details").open = false;
      output.querySelector(".script-command-steps").open = false;
      for (const part of settings.querySelectorAll("details")) part.open = false;
    }
    selected = entry;
    closeSuggestions();
    search.value = entry.name;
    clearSearch.hidden = false;
    category.value = entry.group;
    populateCategory();
    categoryEntry.value = entry.id;
    appContainer.replaceChildren();
    const allowed = entry.fields.filter((field) => appVariables.get(entry.id) === field.name);
    fields = [...baseFields, ...allowed.slice(0, 1).map(appField)];
    setDefaults(query);
    setEntryLogo(layout, entry);
    for (const field of layout.querySelectorAll("[data-selected]")) {
      field.textContent = entry[field.dataset.selected] || "—";
    }
    layout.querySelector("[data-generator-detail]").href = entry.id + ".html";
    layout.querySelector("[data-generator-setup]").href = entry.id + ".html#starter-einrichten";
    layout.querySelector("[data-generator-starter-check]").href = entry.id + ".html#starter-pruefen";
    layout.querySelector("[data-generator-source]").href = entry.id + ".html#details";
    for (const prompt of output.querySelectorAll(".scripts-prompt")) {
      prompt.textContent = entry.kind === "docker" ? "$" : "root@pve:~#";
    }
    const hasRelease = Boolean(starterCommand(entry));
    const unavailable = layout.querySelector("[data-release-unavailable]");
    if (!unavailable.dataset.defaultText) unavailable.dataset.defaultText = unavailable.textContent;
    unavailable.textContent = unavailable.dataset.defaultText;
    const english = document.documentElement.lang === "en";
    const published = {
      "deck-compose": english ? "get-started.html#befehl" : "loslegen.html#befehl",
      "dock-compose": english ? "dock.html#install" : "dock.html#installieren",
    }[entry.id];
    if (published) {
      const link = document.createElement("a");
      link.href = (english ? "/en/" : "/") + published;
      link.textContent = english ? "Open installation instructions" : "Zur Installationsanleitung";
      unavailable.textContent = english ? "Follow the published installation instructions. " : "Nutze die veröffentlichte Installationsanleitung. ";
      unavailable.append(link);
    }
    if (entry.id === "deck-lxc") {
      const link = document.createElement("a");
      link.href = "deck-lxc.html#install";
      link.textContent = english ? "Go to commands" : "Zum Befehl";
      unavailable.replaceChildren(link);
    }
    unavailable.hidden = hasRelease;
    layout.querySelector("[data-release-ready]").hidden = !hasRelease;
    layout.querySelector("[data-release-commands]").hidden = !hasRelease;
    layout.querySelector("[data-maintenance-unavailable]").hidden = hasRelease;
    layout.querySelector("[data-standard]").hidden = entry.configurable;
    for (const field of layout.querySelectorAll("[data-proof]")) {
      const key = field.dataset.proof;
      field.textContent = entry.proof[key];
      field.closest("dd").parentElement.hidden = !entry.proof[key];
      if (key === "status") field.dataset.tested = String(entry.proof.tested);
    }
    for (const prompt of output.querySelectorAll(".scripts-prompt")) {
      prompt.textContent = entry.kind === "docker" ? "root@docker:~#" : "root@pve:~#";
    }
    layout.querySelector("[data-docker]").hidden = entry.kind !== "docker";
    layout.querySelector("[data-proxmox]").hidden = entry.kind === "docker";
    form.querySelector("[data-app-settings]").hidden = !allowed.length;
    settings.hidden = !entry.configurable;
    switcher.hidden = !entry.configurable;
    examples.hidden = true;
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
      clearSearch.hidden = true;
      status.textContent = "";
      category.value = "";
      populateCategory();
      layout.hidden = true;
      examples.hidden = false;
    }
  }

  for (const [key, label] of Object.entries(data.groups)) category.add(new Option(label, key));
  copySettings.addEventListener("click", async () => {
    const url = new URL(copySettings.value, location.href).href;
    try {
      await navigator.clipboard.writeText(url);
      shareStatus.textContent = copySettings.dataset.copied;
    } catch {
      window.prompt(copySettings.textContent.trim(), url);
    }
  });
  category.addEventListener("change", populateCategory);
  categoryEntry.addEventListener("change", () => {
    if (byId.has(categoryEntry.value)) select(byId.get(categoryEntry.value), undefined, "pushState");
  });
  examples.addEventListener("click", (event) => {
    const link = event.target.closest("[data-generator-example]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    select(byId.get(link.dataset.generatorExample), undefined, "pushState");
    search.focus({ preventScroll: true });
  });
  search.addEventListener("input", () => {
    clearSearch.hidden = !search.value;
    openSuggestions(search.value);
  });
  clearSearch.addEventListener("click", () => {
    if (selected) history.pushState(null, "", location.pathname);
    readUrl();
    search.focus();
    openSuggestions("");
  });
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

function initDocs() {
  const links = [...document.querySelectorAll(".scripts-doc-toc a[href^='#']")];
  if (!links.length) return;
  const sections = links.map((link) => document.getElementById(link.hash.slice(1)));
  let scheduled = false;
  function markSection() {
    scheduled = false;
    const inset = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
    const readingLine = Math.max(88, inset + 32);
    let active = 0;
    for (let i = 1; i < sections.length && sections[i].getBoundingClientRect().top <= readingLine; i++) active = i;
    for (const [index, link] of links.entries()) {
      if (active === index) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  function schedule() {
    if (!scheduled) requestAnimationFrame(markSection);
    scheduled = true;
  }
  function openVariable() {
    const target = document.getElementById(location.hash.slice(1));
    if (target?.matches(".script-variable")) target.open = true;
    schedule();
  }
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  window.addEventListener("hashchange", openVariable);
  openVariable();
}

if (typeof module !== "undefined") {
  module.exports = { normalizeSearch, searchMatcher, entryRanker, catalogResults, readCatalogState, catalogQuery, catalogView,
    validateSettings, generateCommands, terminalCommand, maintenanceCommand, readIds, writeIds, rememberScript, toggleFavorite,
    exportFavorites, importFavorites, quickMatches };
} else {
  document.addEventListener("error", (event) => {
    if (event.target.matches?.(".script-app-logo img")) event.target.remove();
  }, true);
  for (const image of document.querySelectorAll(".script-app-logo img")) {
    if (image.complete && !image.naturalWidth) image.remove();
  }
  initCatalogReturn();
  if (typeof nodvardScripts !== "undefined") {
    const updateStar = initLibrary(nodvardScripts);
    initCatalog(nodvardScripts, updateStar);
    initQuickSearch(nodvardScripts);
    initGenerator(nodvardScripts);
    initShare();
    initDetailLinks();
  }
  initDocs();
}
