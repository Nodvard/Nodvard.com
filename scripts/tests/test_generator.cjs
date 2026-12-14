"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const { spawnSync } = require("node:child_process");
const path = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { normalizeSearch, searchMatcher, validateSettings, generateCommands, terminalCommand,
  maintenanceCommand } = require("../../assets/scripts.js");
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

const commit = "a".repeat(40);
const signed = (id) => ({ ...entries.get(id), releaseCommit: commit });

test("generator uses the starter and limits shell assignments to supported variables", () => {
  const entry = signed("pihole");
  const values = { ...defaults, ...ip, NS_REMOVE_ON_ERROR: "0", NS_CTID: "" };
  const commands = generateCommands(entry, { ...values, "NS_DUMMY; echo": "bad", NS_LXC_LIB: "/tmp/lib",
    NS_RELEASE_COMMIT: "bad", NS_MINECRAFT_EULA: "true" });
  assert.deepEqual(commands, generateCommands(entry, values));
  assert.equal(generateCommands({ ...entry, id: "invalid; command" }, values).start, "");
  assert.equal(generateCommands({ ...entry, releaseCommit: commit + "\n" }, values).start, "");
  assert.doesNotMatch(commands.start, /NS_CTID=/);
  assert.match(commands.start, /NS_IP='192\.0\.2\.10\/24'/);
  assert.ok(commands.start.endsWith("NS_REMOVE_ON_ERROR='0' NS_RELEASE_COMMIT=" + commit + " bash /usr/local/lib/nodvard-scripts/start.sh pihole"));
  assert.equal(commands.dry, "NS_DRY_RUN=1 " + commands.start);
  assert.equal(generateCommands(entry, { ...values, NS_DRY_RUN: "1" }).start, commands.dry);
  assert.equal(generateCommands(signed("deck-compose"), {}).dry,
    "NS_DRY_RUN=1 NS_RELEASE_COMMIT=" + commit + " bash /usr/local/lib/nodvard-scripts/start.sh deck-compose");
  assert.match(generateCommands(signed("minecraft"), { NS_MINECRAFT_EULA: "true" }).start, /^NS_MINECRAFT_EULA='true' /);
});

test("copied terminal commands preserve starter arguments and shell values", () => {
  for (const id of ["pihole", "deck-lxc", "deck-compose", "dock-compose"]) {
    const entry = signed(id);
    const hostname = "node's pve";
    for (const dry of [false, true]) {
      const commands = generateCommands(entry, { NS_HOSTNAME: hostname });
      const command = terminalCommand(dry ? commands.dry : commands.start);
      assert.match(command, /\\\n/);
      assert.doesNotMatch(command, /\bcurl\b|sha256sum/);
      const stub = 'bash() { printf "%s\\n" "$NS_RELEASE_COMMIT" "$@" "${NS_HOSTNAME-}" "${NS_DRY_RUN-}"; }';
      const result = spawnSync(process.env.NODVARD_BASH || "bash", ["--noprofile", "--norc"], {
        input: stub + "\n" + command + "\n",
        encoding: "utf8",
      });
      assert.ifError(result.error);
      assert.equal(result.status, 0, result.stderr);
      assert.deepEqual(result.stdout.split(/\r?\n/), [
        commit, "/usr/local/lib/nodvard-scripts/start.sh", id, entry.configurable ? hostname : "", dry ? "1" : "", "",
      ]);
    }
  }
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

test("unsigned detail pages offer plain source and keep start commands disabled", () => {
  const english = runInNewContext(read("en/scripts/index-data.js") + "\nnodvardScripts;");
  for (const [prefix, catalog] of [["", data], ["en/", english]]) {
    assert.match(read(prefix + "scripts/generator.html"), /data-release-unavailable/);
    for (const entry of catalog.entries) {
      const page = read(prefix + "scripts/" + entry.id + ".html");
      assert.match(page, /Quelltext ansehen|View source/);
      assert.doesNotMatch(page.replace(/<code id="cmd-[\w-]+-setup">[\s\S]*?<\/code>/, ""),
        /sha256sum --check --strict|docker compose --env-file/);
      assert.deepEqual(generateCommands({ ...entry, releaseCommit: null }, {}), { start: "", dry: "" });
    }
  }
});

test("maintenance uses the starter and requires a valid CT and backup storage", () => {
  const pihole = signed("pihole");
  for (const ctid of ["", "99", "0123", "123\n", "123; echo test"]) {
    assert.equal(maintenanceCommand(pihole, "update", ctid), "");
  }
  assert.equal(maintenanceCommand(pihole, "sichern", "123", ".invalid"), "");
  assert.equal(maintenanceCommand(pihole, "sichern", "123"), "");
  assert.equal(maintenanceCommand(signed("deck-lxc"), "update", "123"), "");
  const starter = " NS_RELEASE_COMMIT=" + commit + " bash /usr/local/lib/nodvard-scripts/start.sh pihole ";
  assert.equal(maintenanceCommand(pihole, "update", "123"), "NS_CTID='123'" + starter + "update");
  assert.equal(maintenanceCommand(pihole, "sichern", "123", "pbs-1"),
    "NS_CTID='123' NS_BACKUP_STORAGE='pbs-1'" + starter + "sichern");
  assert.equal(maintenanceCommand(pihole, "entfernen", "123"), "NS_CTID='123'" + starter + "entfernen");
});
