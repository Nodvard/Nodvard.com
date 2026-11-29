// Kopier-Knopf für Befehle. Ohne JavaScript bleibt der Befehl normal markierbar.
document.querySelectorAll("[data-copy]").forEach(function (button) {
  button.hidden = false;
  var label = button.textContent;
  var accessibleLabel = button.getAttribute("aria-label");
  var done = button.getAttribute("data-done") || "Kopiert";
  var status = button.parentElement.querySelector("[role=status]");
  var timer;
  button.addEventListener("click", function () {
    var code = document.getElementById(button.getAttribute("data-copy"));
    var text = code.textContent.replace(/\n$/, "");
    function show(ok) {
      clearTimeout(timer);
      button.textContent = ok ? done : label;
      if (accessibleLabel) button.setAttribute("aria-label", ok ? done : accessibleLabel);
      button.classList.toggle("copied", ok);
      if (status) status.textContent = ok ? done : "";
      if (ok) timer = setTimeout(function () { show(false); }, 2000);
    }
    function select() {
      var range = document.createRange();
      range.selectNodeContents(code);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      show(document.execCommand("copy"));
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { show(true); }, select);
    } else {
      select();
    }
  });
});

// Leerzeichen und Zeilenumbrüche des Befehls bleiben beim Kopieren erhalten.
document.querySelectorAll(".cmd pre code").forEach(function (code) {
  function formatLines() {
    var text = code.textContent;
    if (Array.from(code.children).every(function (child) { return child.className === "cmd-line"; })
        && code.firstElementChild) return;
    code.replaceChildren();
    text.split("\n").forEach(function (line, index) {
      if (index) code.append("\n");
      var span = document.createElement("span");
      span.className = "cmd-line";
      span.textContent = line;
      code.append(span);
    });
    code.classList.add("cmd-formatted");
  }
  formatLines();
  if (code.hasAttribute("data-live-command")) {
    new MutationObserver(formatLines).observe(code, { childList: true });
  }
});
