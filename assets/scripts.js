// Die Übersicht und der Generator lesen ihre Daten aus dem erzeugten HTML.
function initCatalog() {
  const grid = document.querySelector("[data-skripte]");
  if (!grid) return;

  const cards = Array.from(grid.children);
  const tools = document.querySelector("[data-werkzeuge]");
  const search = document.getElementById("skripte-suche");
  const type = document.getElementById("skripte-typ");
  const sort = document.getElementById("skripte-sortierung");
  const buttons = Array.from(tools.querySelectorAll("[data-filter]"));
  const count = document.getElementById("skripte-zahl");
  const empty = document.getElementById("skripte-leer");
  const locale = document.documentElement.lang;
  const byName = new Intl.Collator(locale, { sensitivity: "base", numeric: true }).compare;
  const normalize = (text) => text.toLocaleLowerCase(locale).normalize("NFD").replace(/\p{M}/gu, "");
  const searchTexts = cards.map((card) => normalize(card.dataset.suche));
  let category = "alle";

  function orderCards() {
    const key = sort.value;
    grid.append(...[...cards].sort((a, b) => {
      const dates = key === "name" ? 0 : b.dataset[key].localeCompare(a.dataset[key]);
      return dates || byName(a.dataset.name, b.dataset.name);
    }));
  }

  function filterCards() {
    const words = normalize(search.value.trim()).split(/\s+/).filter(Boolean);
    let shown = 0;
    cards.forEach((card, index) => {
      const matches = (category === "alle" || card.dataset.kat === category)
        && (type.value === "alle" || card.dataset.typ === type.value)
        && words.every((word) => searchTexts[index].includes(word));
      card.hidden = !matches;
      if (matches) shown += 1;
    });
    count.textContent = (shown === 1 ? count.dataset.singular : count.dataset.text).replace("{n}", shown);
    empty.hidden = shown !== 0;
    buttons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.filter === category));
    });
  }

  function readCategory() {
    const hash = location.hash.slice(1);
    category = buttons.some((button) => button.dataset.filter === hash) ? hash : "alle";
    filterCards();
  }

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      category = button.dataset.filter;
      const hash = category === "alle" ? "" : "#" + category;
      history.replaceState(null, "", location.pathname + location.search + hash);
      filterCards();
    });
  });
  empty.querySelector("[data-reset]").addEventListener("click", () => {
    search.value = "";
    type.value = "alle";
    buttons[0].click();
    search.focus();
  });
  search.addEventListener("input", filterCards);
  type.addEventListener("change", filterCards);
  sort.addEventListener("change", orderCards);
  window.addEventListener("hashchange", readCategory);
  orderCards();
  readCategory();
  grid.dataset.enhanced = "";
  tools.hidden = false;
}

function initGenerator() {
  const form = document.querySelector("[data-generator]");
  if (!form) return;

  const select = document.getElementById("generator-skript");
  const detail = form.querySelector("[data-generator-detail]");
  const fields = Array.from(form.querySelectorAll("input[name]"));
  const network = form.querySelector("[data-network]");
  const ip = form.elements.namedItem("NS_IP");
  const gateway = form.elements.namedItem("NS_GATEWAY");
  const dns = form.elements.namedItem("NS_DNS");
  const output = document.querySelector("[data-generator-output]");
  const code = document.getElementById("generator-command");
  let previous = {};

  function ipv4Number(address) {
    return address.split(".").reduce((value, octet) => value * 256 + Number(octet), 0);
  }

  function validateNetwork() {
    ip.setCustomValidity("");
    gateway.setCustomValidity("");
    gateway.required = ip.value !== "";
    if (!ip.value) {
      if (gateway.value || dns.value) ip.setCustomValidity(network.dataset.ipMissing);
      return;
    }
    if (!ip.validity.valid || !gateway.validity.valid) return;

    const [address, prefix] = ip.value.split("/");
    const host = ipv4Number(address);
    const router = ipv4Number(gateway.value);
    const subnetSize = 2 ** (32 - Number(prefix));
    if (host === router || Math.floor(host / subnetSize) !== Math.floor(router / subnetSize)) {
      gateway.setCustomValidity(network.dataset.gatewaySubnet);
      return;
    }
    if (subnetSize > 2) {
      for (const [field, value] of [[ip, host], [gateway, router]]) {
        const offset = value % subnetSize;
        if (offset === 0 || offset === subnetSize - 1) {
          field.setCustomValidity(network.dataset.hostAddress);
        }
      }
    }
  }

  function updateDefaults() {
    const option = select.selectedOptions[0];
    const defaults = {
      NS_HOSTNAME: option.value,
      NS_CORES: option.dataset.cores,
      NS_MEMORY: option.dataset.memory,
      NS_DISK: option.dataset.disk,
      NS_BRIDGE: "vmbr0"
    };
    for (const [name, value] of Object.entries(defaults)) {
      const field = form.elements.namedItem(name);
      if (field.value === "" || field.value === previous[name]) {
        field.value = value;
        field.removeAttribute("aria-invalid");
      }
    }
    previous = defaults;
    detail.href = option.value + ".html";
  }

  const requested = new URLSearchParams(location.search).get("skript");
  if (Array.from(select.options).some((option) => option.value === requested)) {
    select.value = requested;
  }
  if (!select.selectedOptions.length) return;

  form.addEventListener("invalid", (event) => {
    event.target.setAttribute("aria-invalid", "true");
  }, true);
  form.addEventListener("input", () => {
    validateNetwork();
    for (const field of fields) {
      if (field.validity.valid) field.removeAttribute("aria-invalid");
    }
    output.hidden = true;
    code.textContent = "";
  });
  select.addEventListener("change", updateDefaults);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const option = select.selectedOptions[0];
    const filename = option.value + ".sh";
    // Die Eingabemuster erlauben nur die in lxc.sh zugelassenen Zeichen.
    const assignments = fields.filter((field) => field.value !== "")
      .map((field) => field.name + "='" + field.value + "'");
    code.textContent = [
      "curl -fsSL -o " + filename + " " + option.dataset.url + " &&",
      "less " + filename + " &&",
      assignments.join(" ") + " bash " + filename
    ].join("\n");
    output.hidden = false;
    output.querySelector("h2").focus();
  });
  updateDefaults();
  validateNetwork();
  form.hidden = false;
}

initCatalog();
initGenerator();
