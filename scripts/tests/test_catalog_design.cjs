"use strict";

const assert = require("node:assert/strict");
const { test } = require("node:test");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const { readIds, writeIds, rememberScript, toggleFavorite, importFavorites,
  exportFavorites, quickMatches, catalogResults, readCatalogState } = require("../../assets/scripts.js");

test("favorites persist and toggle through storage, with a fallback for corrupt or blocked storage", () => {
  const values = new Map();
  const storage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) };
  assert.deepEqual(readIds(storage, "favorites"), []);
  writeIds(storage, "favorites", toggleFavorite([], "jellyfin"));
  assert.deepEqual(readIds(storage, "favorites"), ["jellyfin"]);
  assert.deepEqual(toggleFavorite(readIds(storage, "favorites"), "jellyfin"), []);
  storage.setItem("favorites", '["jellyfin","jellyfin","../scripts",null]');
  assert.deepEqual(readIds(storage, "favorites"), ["jellyfin"]);
  storage.setItem("favorites", "{broken");
  assert.deepEqual(readIds(storage, "favorites"), []);
  assert.deepEqual(readIds(null, "favorites"), []);
  assert.doesNotThrow(() => writeIds(null, "favorites", []));
});

test("favorites export is versioned and import merges, validates and deduplicates", () => {
  const file = exportFavorites(["pihole", "kopia", "pihole"]);
  assert.deepEqual(importFavorites(file, ["jellyfin", "pihole"]), ["jellyfin", "pihole", "kopia"]);
  assert.throws(() => importFavorites("{}", []), /Invalid favorites/);
  assert.throws(() => importFavorites(file.replace('"version": 1', '"version": 2'), []), /Invalid favorites/);
  assert.throws(() => importFavorites(file.replace('"kopia"', '"../kopia"'), []), /Invalid favorites/);
});

test("recent scripts move to the front once per ID and retain the eight newest", () => {
  const opened = ["a", "b", "c", "d", "e", "f", "g", "h", "i"].reduce(rememberScript, []);
  assert.deepEqual(opened, ["i", "h", "g", "f", "e", "d", "c", "b"]);
  assert.deepEqual(rememberScript(opened, "e"), ["e", "i", "h", "g", "f", "d", "c", "b"]);
});

for (const [prefix, alias] of [["", "Medienserver"], ["en", "Media server"]]) {
  const data = runInNewContext(readFileSync(join(__dirname, "../..", prefix, "scripts/index-data.js"), "utf8") + "\nnodvardScripts");
  const byName = (a, b) => a.name.localeCompare(b.name);
  test("quick search ranks aliases and exact ports in " + (prefix || "de"), () => {
    const hits = term => Array.from(quickMatches(data.entries, term, byName), entry => entry.id);
    assert.equal(hits(alias)[0], "jellyfin");
    assert.deepEqual(hits("Jellyfin port:8096"), ["jellyfin"]);
    assert.deepEqual(hits("port:809"), []);
    assert.equal(hits("").length, 8);
  });
  test("newest uses date added, independently of modification date in " + (prefix || "de"), () => {
    const [first, second] = data.entries;
    const entries = [{ ...first, added: "2026-01-01", updated: "2026-04-01" },
      { ...second, added: "2026-02-01", updated: "2026-03-01" }];
    const options = { category: "", categories: Object.keys(data.categories), kinds: ["lxc"], pageSize: data.pageSize };
    const sort = kind => catalogResults(entries, readCatalogState(
      new URLSearchParams({ sortierung: kind }), "", options), byName).results[0].id;
    assert.equal(sort("newest"), second.id);
    assert.equal(sort("updated"), first.id);
  });
}
