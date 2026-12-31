// Silvestergruß: ab 03.01.2027 00:00 Uhr (Europe/Berlin) verschwindet der Hinweis, die Grußseite leitet zur Startseite.
(function () {
  var ende = Date.UTC(2027, 0, 2, 23, 0, 0);
  if (Date.now() < ende) return;
  var band = document.getElementById("gruss-band");
  if (band) band.hidden = true;
  if (document.querySelector("[data-gruss-seite]")) location.replace("./");
})();
