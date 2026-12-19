// Paso 27: español por defecto e inglés como segundo idioma.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolverIdioma } from "../js/ui/textos.js";

const es = JSON.parse(readFileSync("i18n/es-MX.json", "utf8"));
const en = JSON.parse(readFileSync("i18n/en.json", "utf8"));

test("los dos idiomas tienen exactamente las mismas claves", () => {
  assert.deepEqual(Object.keys(en).sort(), Object.keys(es).sort());
});

test("las variables {x} coinciden en cada traducción", () => {
  const vars = (s) => (s.match(/\{\w+\}/g) || []).sort();
  for (const clave of Object.keys(es)) assert.deepEqual(vars(en[clave]), vars(es[clave]), clave);
});

test("todo texto marcado en index.html existe en el archivo de idioma", () => {
  const html = readFileSync("index.html", "utf8");
  for (const [, clave] of html.matchAll(/data-i18n(?:-placeholder|-aria)?="([^"]+)"/g)) assert.ok(clave in es, clave);
});

test("elige el idioma: preferencia, luego navegador, luego español", () => {
  assert.equal(resolverIdioma("en", "es-MX"), "en");
  assert.equal(resolverIdioma("auto", "en-US"), "en");
  assert.equal(resolverIdioma("auto", "es-AR"), "es-MX");
  assert.equal(resolverIdioma(null, "fr-FR"), "es-MX");
  assert.equal(resolverIdioma("klingon", "en-GB"), "en");
});
