"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { entryRanker, catalogResults, readCatalogState, catalogQuery, catalogView } = require("../../assets/scripts.js");

const root = join(__dirname, "../..");
const catalog = (prefix) => runInNewContext(
  readFileSync(join(root, prefix, "scripts/index-data.js"), "utf8") + "\nnodvardScripts;"
);
const data = catalog("");
const options = { categories: Object.keys(data.categories), kinds: ["lxc", "docker"], pageSize: data.pageSize, category: "" };
const state = (query = "", category = "", hash = "") =>
  readCatalogState(new URLSearchParams(query), hash, { ...options, category });
const byName = (a, b) => a.name.localeCompare(b.name, "de");
const find = (query, entries = data.entries) =>
  catalogResults(entries, state(query), byName);

test("names and aliases rank above descriptions in both languages", () => {
  for (const [prefix, task] of [["", "Medienserver"], ["en", "Media server"]]) {
    const { entries } = catalog(prefix);
    const jellyfin = entries.find(entry => entry.id === "jellyfin");
    assert.ok(jellyfin.aliasSearch.includes(task.toLowerCase()));
    const descriptionOnly = { ...jellyfin, id: "text", name: "A", nameSearch: "a", aliasSearch: [] };
    const nameMatch = { ...jellyfin, id: "name", name: task, nameSearch: task.toLowerCase(), aliasSearch: [] };
    const results = find("suche=" + encodeURIComponent(task), [descriptionOnly, jellyfin, nameMatch]);
    assert.deepEqual(results.results.map(entry => entry.id), ["name", "jellyfin", "text"]);
    assert.equal(find("suche=" + encodeURIComponent(task) + "&sortierung=name", [jellyfin, descriptionOnly]).results[0].id, "text");
  }
  assert.equal(find("suche=Werbeblocker").results.some(entry => entry.id === "pihole"), true);
});

test("numeric searches require an exact port, alone or combined with app terms", () => {
  const jellyfin = data.entries.find(entry => entry.id === "jellyfin");
  for (const query of ["8096", "port:8096", "jelly port:8096", "Jellyfin 8096"]) {
    assert.ok(entryRanker(query)(jellyfin) >= 0, query);
  }
  for (const query of ["809", "96", "9000", "jelly 8096 8080"]) {
    assert.equal(entryRanker(query)(jellyfin), -1, query);
  }
  assert.deepEqual(find("suche=port%3A8096").results.map(entry => entry.id), ["jellyfin"]);
});

test("OR within filter groups, AND across groups and with real-world test status", () => {
  const sampleIds = ["adguard-home", "deck-compose", "deck-lxc", "dock-compose", "jellyfin", "pihole"];
  const sample = data.entries.filter(entry => sampleIds.includes(entry.id));
  sample.push({ ...sample[0], id: "untested", tested: null });
  const result = find("kategorie=netzwerk&kategorie=nodvard&typ=docker&typ=lxc&echttest=1", sample);
  assert.deepEqual(result.results.map(entry => entry.id).sort(), ["adguard-home", "deck-compose", "deck-lxc", "dock-compose", "pihole"]);
  assert.equal(result.categories.get("nodvard"), 3);
  assert.equal(result.kinds.get("docker"), 2);
  assert.equal(result.kinds.get("lxc"), 3);
  assert.equal(result.tested, 5);
  assert.equal(find("kategorie=netzwerk&typ=docker", sample).results.length, 0);
  assert.equal(find("kategorie=netzwerk&typ=docker", sample).kinds.get("lxc"), 3);
});

test("URL round-trip retains query, repeated facets, sort, view and loaded count", () => {
  const query = "suche=Pi-hole+53&kategorie=netzwerk&kategorie=medien&typ=lxc&typ=docker&echttest=1&sortierung=tested&ansicht=list&anzahl=31";
  const selected = state(query);
  assert.equal(catalogQuery(selected, options).toString(), query);
  assert.deepEqual(state(catalogQuery(selected, options)), selected);
});

test("category defaults, clearing a preset, old URLs and malformed URL parameters", () => {
  const category = { ...options, category: "medien" };
  assert.deepEqual(state("", "medien").categories, ["medien"]);
  assert.equal(catalogQuery(state("kategorie=", "medien"), category).toString(), "kategorie=");
  assert.deepEqual(state("kategorie=netzwerk&kategorie=netzwerk", "medien").categories, ["netzwerk"]);
  assert.deepEqual(state("", "", "netzwerk").categories, ["netzwerk"]);
  assert.equal(state("seite=2").limit, 48);
  assert.deepEqual(state("typ=bad&sortierung=__proto__&ansicht=abc&anzahl=-3&echttest=yes"), state());
});

test("catalog starts in grid and keeps grouping distinct from sorting and category scope", () => {
  assert.equal(catalogView(options, state(), false), "cards");
  assert.equal(catalogView(options, state(), true), "cards");
  assert.equal(catalogView(options, state("suche=pihole"), true), "list");
  assert.equal(catalogView(options, state("ansicht=liste"), false), "list");
  const grouped = state("ansicht=grouped&sortierung=tested&suche=pihole");
  assert.equal(catalogView(options, grouped, true), "grouped");
  assert.deepEqual(state(catalogQuery(grouped, options)), grouped);
  assert.equal(catalogView({ ...options, category: "medien" }, { ...grouped, query: "" }, false), "cards");
});
