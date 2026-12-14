"use strict";

const fs = require("node:fs");
const { isAlias, isPair, isScalar, parseDocument, stringify, visit } = require("yaml");

function lesen(text) {
  const doc = parseDocument(text, { version: "1.2", schema: "core", uniqueKeys: true });
  if (doc.errors.length || doc.warnings.length) throw new Error("Ungültiges YAML oder doppelte Schlüssel.");
  if (doc.directives.yaml.explicit && doc.directives.yaml.version !== "1.2") {
    throw new Error("Compose braucht YAML 1.2.");
  }
  visit(doc, (_key, node) => {
    if (isAlias(node) || node.anchor !== undefined || node.tag !== undefined) {
      throw new Error("YAML-Aliase, Anker und explizite Tags sind unzulässig.");
    }
    if (isPair(node) && (!isScalar(node.key) || typeof node.key.value !== "string")) {
      throw new Error("Compose braucht Textschlüssel.");
    }
  });
  return JSON.stringify(doc.toJS({ maxAliasCount: 0 }));
}

try {
  const inhalt = fs.readFileSync(0, "utf8");
  process.stdout.write(process.argv[2] === "lesen" ? lesen(inhalt)
    : stringify(JSON.parse(inhalt), { lineWidth: 0 }));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
