// Umschalter für die Deck-Vorschau und die Terminal-Befehle.
document.querySelectorAll("[data-ansicht]").forEach(function (box) {
  var tabs = box.querySelector("[role=tablist]");
  var knoepfe = Array.prototype.slice.call(box.querySelectorAll("[role=tab]"));
  if (!tabs || !knoepfe.length) return;
  function zeige(k, fokus) {
    knoepfe.forEach(function (b) {
      var an = b === k;
      b.setAttribute("aria-selected", an ? "true" : "false");
      b.tabIndex = an ? 0 : -1;
      document.getElementById(b.getAttribute("aria-controls")).hidden = !an;
    });
    if (fokus) k.focus({ preventScroll: true });
    if (tabs.scrollWidth > tabs.clientWidth) {
      var leiste = tabs.getBoundingClientRect();
      var knopf = k.getBoundingClientRect();
      if (knopf.left < leiste.left + 4) tabs.scrollLeft += knopf.left - leiste.left - 4;
      if (knopf.right > leiste.right - 4) tabs.scrollLeft += knopf.right - leiste.right + 4;
    }
  }
  function verlinkterTab() {
    return knoepfe.find(function (knopf) {
      return "#" + knopf.getAttribute("aria-controls") === window.location.hash;
    });
  }
  var folgtFragment = box.hasAttribute("data-tab-fragment");
  function zeigeFragment() {
    var knopf = verlinkterTab();
    if (!knopf) return;
    zeige(knopf, false);
    box.scrollIntoView();
  }
  tabs.hidden = false;
  if (box.id === "demo") {
    function updateTabEdge() {
      tabs.toggleAttribute("data-more-right", tabs.scrollWidth - tabs.clientWidth - tabs.scrollLeft > 1);
    }
    tabs.addEventListener("scroll", updateTabEdge, { passive: true });
    new ResizeObserver(updateTabEdge).observe(tabs);
    document.fonts.ready.then(updateTabEdge);
    updateTabEdge();
  }
  zeige((folgtFragment && verlinkterTab()) || knoepfe[0], false);
  if (folgtFragment) {
    if (verlinkterTab()) requestAnimationFrame(zeigeFragment);
    window.addEventListener("hashchange", zeigeFragment);
  }
  // Die Bilder der anderen Reiter laden, sobald die Vorschau in die Nähe kommt, damit der Wechsel ohne Warten klappt.
  var bilder = box.querySelectorAll("img[loading=lazy]");
  function vorladen() {
    Array.prototype.forEach.call(bilder, function (bild) { bild.loading = "eager"; });
  }
  var sparen = navigator.connection && navigator.connection.saveData;
  if (bilder.length && !sparen) {
    if ("IntersectionObserver" in window) {
      var beobachter = new IntersectionObserver(function (eintraege) {
        if (!eintraege[0].isIntersecting) return;
        beobachter.disconnect();
        vorladen();
      }, { rootMargin: "800px 0px" });
      beobachter.observe(box);
    } else {
      window.addEventListener("load", vorladen);
    }
  }
  knoepfe.forEach(function (b, i) {
    b.addEventListener("click", function () { zeige(b, false); });
    b.addEventListener("keydown", function (e) {
      var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? knoepfe.length - 1 : null;
      if (j === null) return;
      e.preventDefault();
      zeige(knoepfe[(j + knoepfe.length) % knoepfe.length], true);
    });
  });
});

var heroInstall = document.querySelector(".home-hero .btns");
var homeHeader = document.querySelector(".home-page .top");
if (heroInstall && homeHeader && "IntersectionObserver" in window) {
  new IntersectionObserver(function (entries) {
    homeHeader.toggleAttribute("data-install-visible", entries[0].boundingClientRect.bottom <= 0);
  }).observe(heroInstall);
}
