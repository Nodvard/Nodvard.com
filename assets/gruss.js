// Weihnachtsgruß: ab 27.12.2026 00:00 Uhr (Europe/Berlin) verschwindet der Hinweis, die Grußseite leitet zur Startseite.
(function () {
  var ende = Date.UTC(2026, 11, 26, 23, 0, 0);
  if (Date.now() < ende) return;
  var band = document.getElementById("gruss-band");
  if (band) band.hidden = true;
  if (document.querySelector("[data-gruss-seite]")) location.replace("./");
})();
