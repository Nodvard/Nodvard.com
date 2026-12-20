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
    var text = code.textContent;
    function show(ok) {
      clearTimeout(timer);
      button.textContent = ok ? done : label;
      if (accessibleLabel) button.setAttribute("aria-label", ok ? done : accessibleLabel);
      button.classList.toggle("copied", ok);
      if (status) status.textContent = ok ? done : "";
      if (ok) timer = setTimeout(function () { show(false); }, 2000);
    }
    function select() {
      function copyText(event) {
        event.clipboardData.setData("text/plain", text);
        event.preventDefault();
      }
      var range = document.createRange();
      range.selectNodeContents(code);
      var sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      document.addEventListener("copy", copyText);
      try {
        show(document.execCommand("copy"));
      } finally {
        document.removeEventListener("copy", copyText);
      }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { show(true); }, select);
    } else {
      select();
    }
  });
});

document.querySelectorAll(".cmd pre").forEach(function (pre) {
  var frame = document.createElement("div");
  frame.className = "cmd-scroll";
  pre.before(frame);
  frame.append(pre);
  var indicator;
  if (frame.closest(".get-started .steps, .scripts-terminal, .install, .cta, body:not(.scripts-app) .prose")) {
    indicator = document.createElement("span");
    indicator.className = "cmd-scroll-indicator";
    indicator.setAttribute("aria-hidden", "true");
    frame.append(indicator);
  }

  function updateEdges() {
    var width = pre.scrollWidth;
    var visible = pre.clientWidth;
    var offset = pre.scrollLeft;
    frame.toggleAttribute("data-more-left", offset > 1);
    frame.toggleAttribute("data-more-right", width - visible - offset > 1);
    if (indicator && width > visible) {
      indicator.style.setProperty("--cmd-thumb-start", 100 * offset / width + "%");
      indicator.style.setProperty("--cmd-thumb-width", 100 * visible / width + "%");
    }
  }
  pre.addEventListener("scroll", updateEdges, { passive: true });
  new ResizeObserver(updateEdges).observe(pre);
  new MutationObserver(updateEdges).observe(pre, { childList: true, subtree: true, characterData: true });
  document.fonts.ready.then(updateEdges);
  updateEdges();
});

// Leerzeichen und Zeilenumbrüche des Befehls bleiben beim Kopieren erhalten.
document.querySelectorAll(".cmd pre code").forEach(function (code) {
  if (code.closest(".scripts-terminal")) {
    function highlightVariables() {
      // Generator updates replace the whole command. Changes made here keep its text intact.
      if (code.children.length) return;
      var text = code.textContent;
      var pattern = /(?<!\S)((?:NS|DECK)_[A-Z0-9_]+)(?==)(=[a-f0-9]{40}(?=\s|$))?/g;
      var parts = [];
      var end = 0;
      for (var match of text.matchAll(pattern)) {
        var variable = document.createElement("span");
        variable.className = "scripts-command-variable";
        variable.textContent = match[1];
        parts.push(text.slice(end, match.index));
        if (match[2]) {
          var assignment = document.createElement("span");
          assignment.className = "scripts-command-assignment";
          assignment.append(variable, match[2]);
          parts.push(assignment);
        } else {
          parts.push(variable);
        }
        end = match.index + match[0].length;
      }
      if (parts.length) code.replaceChildren(...parts, text.slice(end));
    }
    highlightVariables();
    if (code.hasAttribute("data-live-command")) {
      new MutationObserver(highlightVariables).observe(code, { childList: true });
    }
    return;
  }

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
