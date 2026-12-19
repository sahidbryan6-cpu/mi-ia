// pruebas/verificar.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { verificarTodo } from "../js/conocimiento/verificar.js";

if (!globalThis.crypto) globalThis.crypto = webcrypto;

function af(texto, url, tipo = "enciclopedia", cita = texto) {
  return { id: crypto.randomUUID(), texto, tipo: "hecho_estable", tema: "geografia", entidades: ["Hidalgo"], fuentes: [{ url, tipo }], citas: [cita] };
}

test("dos fuentes independientes que coinciden: verificada", () => {
  const r = verificarTodo([
    af("La capital del estado de Hidalgo es Pachuca de Soto.", "https://es.wikipedia.org/wiki/Hidalgo", "enciclopedia", "capital Pachuca de Soto"),
    af("La capital del estado de Hidalgo es Pachuca de Soto.", "https://www.wikidata.org/wiki/Q80903", "datos_estructurados", "P36 Pachuca"),
  ]);
  assert.equal(r.length, 1);
  assert.equal(r[0].estado, "verificada");
});

test("una sola fuente: una_fuente", () => {
  const r = verificarTodo([af("La capital del estado de Hidalgo es Pachuca de Soto.", "https://es.wikipedia.org/wiki/Hidalgo")]);
  assert.equal(r[0].estado, "una_fuente");
});

test("cifras distintas: en_disputa", () => {
  const r = verificarTodo([
    af("El municipio tiene 50000 habitantes según el censo.", "https://a.ejemplo/1"),
    af("El municipio tiene 65000 habitantes según el censo.", "https://b.ejemplo/2"),
  ]);
  assert.ok(r.some((x) => x.estado === "en_disputa"));
});
