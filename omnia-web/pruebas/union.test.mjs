// pruebas/union.test.mjs — node --test pruebas/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { compararRelojes, unirLinea, unirConjuntos } from "../js/memoria/union.js";

const base = { id: "a", ruta: "/perfil", texto: "Vive en Hidalgo", borrado: false };

test("relojes: dominancia y concurrencia", () => {
  assert.equal(compararRelojes({ x: 2 }, { x: 1 }), 1);
  assert.equal(compararRelojes({ x: 1 }, { x: 2 }), -1);
  assert.equal(compararRelojes({ x: 1 }, { x: 1 }), 0);
  assert.equal(compararRelojes({ x: 2, y: 1 }, { x: 1, y: 2 }), null);
});

test("la versión más nueva gana sin conflicto", () => {
  const l = { ...base, reloj: { x: 1 }, actualizado: "2026-12-01" };
  const r = { ...base, texto: "Vive en Tula", reloj: { x: 2 }, actualizado: "2026-12-02" };
  assert.equal(unirLinea(l, r).texto, "Vive en Tula");
});

test("borrado concurrente gana", () => {
  const l = { ...base, reloj: { x: 2, y: 1 }, actualizado: "2026-12-05", dispositivo: "x" };
  const r = { ...base, texto: "", borrado: true, reloj: { x: 1, y: 2 }, actualizado: "2026-12-04", dispositivo: "y" };
  const u = unirLinea(l, r);
  assert.equal(u.borrado, true);
  assert.deepEqual(u.reloj, { x: 2, y: 2 });
});

test("unión de conjuntos converge en ambos sentidos", () => {
  const A = [{ ...base, reloj: { x: 1 }, actualizado: "1" }, { ...base, id: "b", reloj: { x: 1 }, actualizado: "1" }];
  const B = [{ ...base, texto: "cambio", reloj: { x: 1, y: 1 }, actualizado: "2" }, { ...base, id: "c", reloj: { y: 1 }, actualizado: "2" }];
  const ab = unirConjuntos(A, B).todas.sort((p, q) => p.id.localeCompare(q.id));
  const ba = unirConjuntos(B, A).todas.sort((p, q) => p.id.localeCompare(q.id));
  assert.deepEqual(ab, ba);
  assert.equal(ab.length, 3);
});
