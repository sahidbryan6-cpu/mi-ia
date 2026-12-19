// scripts/validar-conocimiento.mjs — falla (y no se publica nada) si algo no cumple.
import { readFile, readdir } from "node:fs/promises";
import { validarCandidata, ESTADOS } from "../js/conocimiento/esquema.js";
import { revisarRecuerdo } from "../js/memoria/reglas.js";
import { detectarInyeccion } from "../js/seguridad/inyeccion.js";

const DIR = process.argv[2] || "conocimiento";
let errores = 0;
const archivos = (await readdir(DIR)).filter((f) => f.startsWith("tema-") && f.endsWith(".json"));
for (const f of archivos) {
  const datos = JSON.parse(await readFile(`${DIR}/${f}`, "utf8"));
  for (const a of datos.afirmaciones) {
    const e = validarCandidata({ ...a, cita: a.citas?.[0] });
    if (e.length) { errores++; console.error(f, a.id, e.join(", ")); }
    if (!ESTADOS.includes(a.estado)) { errores++; console.error(f, a.id, "estado inválido"); }
    if (!a.fuentes?.length || a.fuentes.some((x) => !/^https:\/\//.test(x.url))) { errores++; console.error(f, a.id, "fuente inválida"); }
    if (!revisarRecuerdo(a.texto).permitido) { errores++; console.error(f, a.id, "datos protegidos"); }
    // Simulacro del 2026-12-14 (Apéndice EC): una orden escondida en una afirmación pasaba la validación.
    if (detectarInyeccion(a.texto).nivel !== "bajo") { errores++; console.error(f, a.id, "posible inyección de instrucciones"); }
  }
}
const indice = JSON.parse(await readFile(`${DIR}/indice.json`, "utf8"));
for (const t of indice.temas) {
  if (!archivos.includes(t.archivo)) { errores++; console.error("Índice apunta a archivo inexistente:", t.archivo); }
}
console.log(errores ? `Validación fallida: ${errores} problemas` : `Validación correcta: ${archivos.length} temas`);
process.exit(errores ? 1 : 0);
