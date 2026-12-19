// node --test instalar/pruebas/pagina.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { Vocabulario, sinAcentos } from "../js/imagen/vocabulario.js";
import { decidirModo, decidirImagen, calidadRespuesta, elegirRespuesta } from "../js/seleccion-modelo.js";

const PALABRAS = ["<relleno>", "<inicio>", "un", "una", "sobre", "fondo", "a", "la", "en", "el", "circulo", "rojo", "izquierda", "claro"];

test("sinAcentos quita tildes y ñ", () => {
  assert.equal(sinAcentos("Círculo PEQUEÑO café"), "circulo pequeno cafe");
});

test("Vocabulario ignora palabras desconocidas y rellena", () => {
  const v = new Vocabulario({ palabras: PALABRAS, largo: 8 });
  assert.deepEqual(v.codificar("Un círculo ROJO, gigante, a la izquierda"), [2, 10, 11, 6, 7, 12]);
  const e = v.entrada("un círculo rojo");
  assert.deepEqual(e.ids, [1, 2, 10, 11, 0, 0, 0, 0]);
  assert.deepEqual(e.mascara, [true, true, true, true, false, false, false, false]);
  assert.deepEqual(v.desconocidas("un círculo gigante"), ["gigante"]);
});

test("Vocabulario recorta al largo", () => {
  const v = new Vocabulario({ palabras: PALABRAS, largo: 3 });
  assert.deepEqual(v.entrada("un circulo rojo claro").ids, [1, 2, 10]);
});

test("Vocabulario rechaza un vocab.json incompatible", () => {
  assert.throws(() => new Vocabulario({ palabras: ["a", "b", "c"] }));
});

test("decidirModo respeta la compuerta", () => {
  assert.equal(decidirModo(null).modo, "basico");
  assert.equal(decidirModo({ activacion: { lenguaje: false }, motivos: { lenguaje: "x" } }).motivo, "x");
  assert.equal(decidirModo({ activacion: { lenguaje: true }, lenguaje: { validacion_final: 3.9 } }).modo, "basico");
  assert.equal(decidirModo({ activacion: { lenguaje: true }, lenguaje: { validacion_final: 3.4 } }).modo, "propio");
  assert.equal(decidirModo({ activacion: { lenguaje: true }, lenguaje: { validacion_final: 3.5 } }).modo, "propio");
});

test("decidirImagen exige exactitud", () => {
  assert.equal(decidirImagen({ activacion: { imagen: true }, imagen: { exactitud_de_color: 0.8 } }).activo, true);
  assert.equal(decidirImagen({ activacion: { imagen: true }, imagen: { exactitud_de_color: 0.4 } }).activo, false);
});

test("calidadRespuesta detecta basura y acepta texto normal", () => {
  assert.equal(calidadRespuesta("La fotosíntesis es el proceso con el que las plantas producen su alimento.").ok, true);
  assert.deepEqual(calidadRespuesta("de de de de de la la").motivos.includes("palabra repetida seguida"), true);
  assert.equal(calidadRespuesta("hola").ok, false);
  assert.equal(calidadRespuesta("1234 5678 9012 3456 7890 1234").motivos.includes("pocas letras"), true);
  const r = elegirRespuesta({ propia: "el el el el el el", basica: "Según Wikipedia…" });
  assert.equal(r.origen, "basico");
});

test("Python y JavaScript califican igual (casos compartidos)", async () => {
  const casos = JSON.parse(await readFile(new URL("./casos_calidad.json", import.meta.url), "utf8"));
  for (const c of casos) assert.deepEqual(calidadRespuesta(c.texto).ok, c.ok, c.texto);
});
