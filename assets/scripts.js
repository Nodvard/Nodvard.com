// Suche und Kategorien der Skript-Übersicht. Ohne JavaScript sind alle Karten sichtbar.
(function () {
  var grid = document.querySelector("[data-skripte]");
  if (!grid) return;
  var cards = Array.prototype.slice.call(grid.querySelectorAll("[data-kat]"));
  var search = document.getElementById("skripte-suche");
  var buttons = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var count = document.getElementById("skripte-zahl");
  var empty = document.getElementById("skripte-leer");
  var tools = document.querySelector("[data-werkzeuge]");
  if (tools) tools.hidden = false;
  var kat = "alle";

  function apply() {
    var q = search ? search.value.trim().toLowerCase() : "";
    var shown = 0;
    cards.forEach(function (card) {
      var ok = (kat === "alle" || card.getAttribute("data-kat") === kat) && (!q || card.getAttribute("data-suche").indexOf(q) !== -1);
      card.hidden = !ok;
      if (ok) shown += 1;
    });
    if (count) count.textContent = count.getAttribute("data-text").replace("{n}", shown);
    if (empty) empty.hidden = shown !== 0;
    buttons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-filter") === kat)); });
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      kat = b.getAttribute("data-filter");
      try { history.replaceState(null, "", kat === "alle" ? location.pathname : "#" + kat); } catch (e) { /* ohne Verlauf */ }
      apply();
    });
  });
  if (search) search.addEventListener("input", apply);
  var start = location.hash.replace("#", "");
  if (start && buttons.some(function (b) { return b.getAttribute("data-filter") === start; })) kat = start;
  apply();
})();
