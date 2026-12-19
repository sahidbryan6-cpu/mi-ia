// pruebas/archivos.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { crc32, leerZip, escribirZip } from "../js/herramientas/archivos/zip.js";
import { columna } from "../js/herramientas/archivos/xlsx.js";
import { leerSubtitulos, escribirSrt, desplazar } from "../js/herramientas/medios/subtitulos.js";

test("crc32 conocido", () => {
  assert.equal(crc32(new TextEncoder().encode("123456789")), 0xcbf43926);
});

test("zip ida y vuelta", async () => {
  const blob = escribirZip({ "a.txt": "hola", "carpeta/b.txt": "mundo" });
  const archivos = await leerZip(await blob.arrayBuffer());
  assert.equal(new TextDecoder().decode(archivos["a.txt"]), "hola");
  assert.equal(new TextDecoder().decode(archivos["carpeta/b.txt"]), "mundo");
});

test("nombres de columna", () => {
  assert.equal(columna(0), "A");
  assert.equal(columna(25), "Z");
  assert.equal(columna(26), "AA");
  assert.equal(columna(701), "ZZ");
});

test("subtítulos SRT ida y vuelta y desplazamiento", () => {
  const srt = "1\n00:00:01,000 --> 00:00:02,500\nHola\n\n2\n00:00:03,000 --> 00:00:04,000\nMundo\n";
  const subs = leerSubtitulos(srt);
  assert.equal(subs.length, 2);
  assert.equal(escribirSrt(subs), srt);
  assert.equal(desplazar(subs, 500)[0].inicio, 1500);
});
