// pruebas/cifrado.test.mjs — Node 22 tiene Web Crypto en globalThis.crypto.
import { test } from "node:test";
import assert from "node:assert/strict";

// En Node, btoa/atob existen globalmente desde la v16.
const { cifrarConFrase, descifrarConFrase, deBase64, aBase64 } = await import("../js/memoria/cifrado.js");

test("ida y vuelta con la frase correcta", async () => {
  const datos = { lineas: [{ id: "1", texto: "prefiere respuestas cortas" }] };
  const sobre = await cifrarConFrase("frase de prueba larga", datos);
  assert.deepEqual(await descifrarConFrase("frase de prueba larga", sobre), datos);
});

test("frase incorrecta falla", async () => {
  const sobre = await cifrarConFrase("correcta", { a: 1 });
  await assert.rejects(() => descifrarConFrase("incorrecta", sobre), /No se pudo descifrar/);
});

test("alterar un byte falla", async () => {
  const sobre = await cifrarConFrase("frase", { a: 1 });
  const datos = deBase64(sobre.datos);
  datos[0] ^= 1;
  await assert.rejects(() => descifrarConFrase("frase", { ...sobre, datos: aBase64(datos) }));
});

test("dos cifrados del mismo contenido son distintos", async () => {
  const a = await cifrarConFrase("frase", { x: "igual" });
  const b = await cifrarConFrase("frase", { x: "igual" });
  assert.notEqual(a.datos, b.datos);
  assert.notEqual(a.iv, b.iv);
});

test("el sobre no contiene el texto en claro", async () => {
  const sobre = await cifrarConFrase("frase", { texto: "vive en Hidalgo" });
  assert.ok(!JSON.stringify(sobre).includes("Hidalgo"));
});
