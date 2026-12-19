// Pruebas de las funciones puras de la página: node --test web/pruebas
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { leerSSE, describirLlave, cabeceras, base } = require("../app.js");

test("leerSSE separa eventos completos y guarda el resto", () => {
  const texto = 'event: texto\ndata: {"t":"Hola "}\n\nevent: texto\ndata: {"t":"Ana"}\n\nevent: fin\ndata: {"tex';
  const r = leerSSE(texto);
  assert.deepStrictEqual(r.eventos.map((e) => e.evento), ["texto", "texto"]);
  assert.strictEqual(r.eventos.map((e) => e.datos.t).join(""), "Hola Ana");
  assert.strictEqual(r.resto, 'event: fin\ndata: {"tex');
  const r2 = leerSSE(r.resto + 'to":"Hola Ana"}\n\n');
  assert.deepStrictEqual(r2.eventos, [{ evento: "fin", datos: { texto: "Hola Ana" } }]);
});

test("leerSSE tolera datos que no son JSON y bloques vacíos", () => {
  const r = leerSSE("data: hola\n\n: comentario\n\n");
  assert.deepStrictEqual(r.eventos, [{ evento: "message", datos: { texto: "hola" } }]);
});

test("describirLlave", () => {
  assert.strictEqual(describirLlave(null).clase, "desconectada");
  assert.match(describirLlave({ llave: "conectada", ollama: false }).texto, /Ollama no responde/);
  assert.deepStrictEqual(describirLlave({ llave: "conectada", ollama: true }), { clase: "conectada", texto: "Llave conectada" });
});

test("cabeceras y base", () => {
  assert.deepStrictEqual(cabeceras(""), { "Content-Type": "application/json" });
  assert.strictEqual(cabeceras("abc").Authorization, "Bearer abc");
  assert.strictEqual(base("https://laptop.ts.net:8765///"), "https://laptop.ts.net:8765");
});
