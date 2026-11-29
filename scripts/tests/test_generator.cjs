"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { normalizeSearch, searchMatcher, validateSettings, generateCommands, maintenanceCommand } = require("../../assets/scripts.js");
const root = path.join(__dirname, "../..");
const read = (filename) => fs.readFileSync(path.join(root, filename), "utf8");
const data = runInNewContext(read("scripts/index-data.js") + "\nnodvardScripts;");
const entries = new Map(data.entries.map((entry) => [entry.id, entry]));
const html = read("scripts/generator.html");
const fields = Array.from(html.matchAll(/name="(NS_[A-Z_]+)" inputmode="[^"]+" data-pattern="([^"]+)"/g),
  ([, name, pattern]) => ({ name, pattern: new RegExp("^(?:" + pattern + ")$(?![\\s\\S])") }));
const basic = fields.filter(({ name }) => !["NS_IP", "NS_GATEWAY", "NS_DNS"].includes(name));
const defaults = entries.get("pihole").defaults;
const ip = { NS_IP: "192.0.2.10/24", NS_GATEWAY: "192.0.2.1" };

test("shell-compatible field formats, including optional node defaults", () => {
  assert.deepEqual(validateSettings(defaults, basic), {});
  assert.deepEqual(validateSettings({ ...defaults, NS_CTID: "100", NS_STORAGE: "local-lvm", NS_TEMPLATE_STORAGE: "local" }, basic), {});
  for (const [name, value] of [
    ["NS_CTID", "99"], ["NS_CTID", "0100"], ["NS_CTID", "1000000000"],
    ["NS_HOSTNAME", "-host"], ["NS_HOSTNAME", "host."], ["NS_HOSTNAME", "a".repeat(64)],
    ["NS_HOSTNAME", "host\n"], ["NS_HOSTNAME", "bad host"], ["NS_HOSTNAME", "a..b"],
    ["NS_CORES", "01"], ["NS_MEMORY", "-1"], ["NS_DISK", "1.5"],
    ["NS_BRIDGE", "0vmbr"], ["NS_BRIDGE", "a".repeat(16)], ["NS_STORAGE", "local,lvm"],
  ]) {
    assert.equal(validateSettings({ ...defaults, [name]: value }, basic)[name], "format", name + "=" + value);
  }
  assert.equal(validateSettings({ ...defaults, NS_CORES: "" }, basic).NS_CORES, "required");
  assert.deepEqual(validateSettings({ ...defaults, NS_HOSTNAME: "test-app.lan" }, basic), {});
});

test("static IPv4 rules from the LXC tests and address range checks", () => {
  const check = (values) => validateSettings({ ...defaults, ...values }, fields);
  assert.deepEqual(check({ ...ip, NS_DNS: "198.51.100.53" }), {});
  assert.deepEqual(check({ NS_IP: "192.0.2.10/31", NS_GATEWAY: "192.0.2.11" }), {});
  for (const address of [
    "192.0.2.10", "192.0.2.10/0", "192.0.2.10/32", "192.0.2.10/99",
    "192.000.2.10/24", "192.0.256.10/24", "224.0.2.10/24", "127.0.0.2/24", "0.0.0.2/24",
    "192.0.2.10/24,firewall=0", "192.0.2.10/24\n", "2001:db8::1/64",
  ]) {
    assert.equal(check({ ...ip, NS_IP: address }).NS_IP, "format", address);
  }
  assert.equal(check({ NS_IP: ip.NS_IP }).NS_GATEWAY, "required");
  assert.equal(check({ ...ip, NS_GATEWAY: "192.0.2.1,type=veth" }).NS_GATEWAY, "format");
  assert.equal(check({ ...ip, NS_GATEWAY: "192.0.2.10" }).NS_GATEWAY, "subnet");
  assert.equal(check({ ...ip, NS_GATEWAY: "192.0.3.1" }).NS_GATEWAY, "subnet");
  assert.equal(check({ ...ip, NS_IP: "192.0.2.0/24" }).NS_IP, "host");
  assert.equal(check({ ...ip, NS_GATEWAY: "192.0.2.255" }).NS_GATEWAY, "host");
  assert.equal(check({ ...ip, NS_DNS: "192.0.2.53 192.0.2.54" }).NS_DNS, "format");
  assert.equal(check({ ...ip, NS_DNS: "127.0.0.1" }).NS_DNS, "format");
});

test("app variables come from the generated catalog and use installer constraints", () => {
  const [eula] = entries.get("minecraft").fields;
  for (const value of ["", "TRUE", "false", "1"]) {
    assert.equal(validateSettings({ [eula.name]: value }, [eula])[eula.name], "format");
  }
  assert.deepEqual(validateSettings({ [eula.name]: "true" }, [eula]), {});
  const [port] = entries.get("qbittorrent").fields;
  for (const value of ["0", "08080", "6881", "65536", "8080:8080"]) {
    assert.equal(validateSettings({ [port.name]: value }, [port])[port.name], "format");
  }
  for (const value of ["1", "9080", "65535"]) {
    assert.deepEqual(validateSettings({ [port.name]: value }, [port]), {});
  }
});

test("commands retain the download and review steps and quote the configuration", () => {
  const entry = entries.get("pihole");
  const values = { ...defaults, ...ip, NS_REMOVE_ON_ERROR: "0", NS_CTID: "" };
  const commands = generateCommands(entry, values);
  assert.equal(commands.download, entry.commands.download);
  assert.equal(commands.review, "less pihole.sh");
  assert.doesNotMatch(commands.start, /NS_CTID=/);
  assert.match(commands.start, /NS_IP='192\.0\.2\.10\/24'/);
  assert.match(commands.start, /NS_REMOVE_ON_ERROR='0' bash pihole\.sh$/);
  assert.equal(commands.dry, "NS_DRY_RUN=1 " + commands.start);
  assert.equal(generateCommands(entry, { ...values, NS_DRY_RUN: "1" }).start, commands.dry);
  assert.equal(generateCommands(entries.get("deck-lxc"), {}).dry, "DECK_DRY_RUN=1 bash install-deck-lxc.sh");
  assert.equal(generateCommands(entries.get("deck-compose"), {}).dry, "docker compose config");
});

test("search tolerates casing, diacritics, hyphens, partial words and ports", () => {
  const matches = (id, query) => searchMatcher(query)(entries.get(id).search);
  assert.equal(normalizeSearch("  ÜBERWACHUNG—Pi-hole  "), "uberwachung pi hole");
  for (const query of ["PIHOLE", "pi hole", "Pi-HOLE", "pihole/pihole", "Pi-hol 53"]) {
    assert.ok(matches("pihole", query), query);
  }
  for (const query of ["überwaCH", "Ueberwach", "uberwach", "prometh 9090"]) {
    assert.ok(matches("prometheus", query), query);
  }
  assert.equal(matches("pihole", "jellyfin"), false);
});

test("generator verification uses the catalog SHA-256 and local filename in both languages", () => {
  const catalog = JSON.parse(read("scripts/katalog.json"));
  const checksums = new Map(catalog.skripte.map(entry => [entry.id, entry.sha256]));
  const english = runInNewContext(read("en/scripts/index-data.js") + "\nnodvardScripts;");
  for (const { entries } of [data, english]) {
    for (const entry of entries) {
      const checksum = checksums.get(entry.id);
      const filename = entry.commands.review.split(" ").at(-1);
      assert.match(checksum, /^[a-f0-9]{64}$/, entry.id);
      assert.equal(entry.commands.checksum, checksum, entry.id);
      assert.equal(entry.commands.verify,
        "printf '%s\\n' '" + checksum + "  " + filename + "' | sha256sum --check --strict",
        entry.id);
    }
  }
});

test("maintenance commands verify the script and require a valid CT and backup storage", () => {
  const pihole = entries.get("pihole");
  for (const ctid of ["", "99", "0123", "123\n", "123; echo test"]) {
    assert.equal(maintenanceCommand(pihole, "update", ctid), "");
  }
  assert.equal(maintenanceCommand(pihole, "sichern", "123", ".invalid"), "");
  assert.equal(maintenanceCommand(pihole, "sichern", "123"), "");
  assert.equal(maintenanceCommand(entries.get("deck-lxc"), "update", "123"), "");
  const prefix = pihole.commands.download + " &&\n" + pihole.commands.verify + " &&\n";
  assert.equal(maintenanceCommand(pihole, "update", "123"), prefix + "NS_AKTION=update NS_CTID='123' bash pihole.sh");
  assert.equal(maintenanceCommand(pihole, "sichern", "123", "pbs-1"),
    prefix + "NS_AKTION=sichern NS_CTID='123' NS_BACKUP_STORAGE='pbs-1' bash pihole.sh");
  assert.equal(maintenanceCommand(pihole, "entfernen", "123"), prefix + "NS_AKTION=entfernen NS_CTID='123' bash pihole.sh");
});
