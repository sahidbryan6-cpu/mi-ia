import { test } from "node:test";
import assert from "node:assert/strict";
import { afirmacionesSinModelo, afirmacionesDeEntidad, valorLegible } from "../js/conocimiento/extraer.js";

const pagina = (texto) => ({ titulo: "Grito de Dolores", url: "https://es.wikipedia.org/wiki/x", texto });

test("descarta oraciones que dependen de la anterior", () => {
  const textos = afirmacionesSinModelo(pagina(
    "El Grito de Dolores fue el llamado a la rebelión en 1810. Esta fecha del Grito de Dolores marca el inicio. Es por ello que el Grito de Dolores se recuerda.",
  ), "historia").map((a) => a.texto);
  assert.deepEqual(textos, ["El Grito de Dolores fue el llamado a la rebelión en 1810."]);
});

test("conserva oraciones que nombran la entidad", () => {
  const textos = afirmacionesSinModelo(pagina(
    "El Grito de Dolores fue el llamado a la rebelión en 1810. El Grito de Dolores se conmemora cada 15 de septiembre por la noche.",
  ), "historia").map((a) => a.texto);
  assert.equal(textos.length, 2);
});

test("las fechas de Wikidata se leen en español", () => {
  assert.equal(valorLegible("+1991-09-17T00:00:00Z"), "17 de septiembre de 1991");
});

test("omite valores que son otra entidad sin etiqueta", () => {
  const entidad = { etiqueta: "Hidalgo", afirmaciones: [{ propiedad: "P36", valor: "Q160750", rango: "normal" }] };
  assert.deepEqual(afirmacionesDeEntidad(entidad, { url: "u", titulo: "Hidalgo", tipo: "datos_estructurados" }, "geografia"), []);
});

test("con un valor preferido se ignoran los históricos (censos viejos)", () => {
  const entidad = { etiqueta: "Hidalgo", afirmaciones: [
    { propiedad: "P1082", valor: "404207", rango: "normal" },
    { propiedad: "P1082", valor: "3082841", rango: "preferred" },
    { propiedad: "P1082", valor: "605051", rango: "normal" },
  ] };
  const textos = afirmacionesDeEntidad(entidad, { url: "u", titulo: "Hidalgo", tipo: "datos_estructurados" }, "geografia").map((a) => a.texto);
  assert.equal(textos.length, 1);
  assert.match(textos[0], /3082841/);
});
