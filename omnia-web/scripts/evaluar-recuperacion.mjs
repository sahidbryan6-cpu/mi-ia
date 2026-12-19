// scripts/evaluar-recuperacion.mjs — mide la búsqueda híbrida de memoria sin navegador.
import { readFile } from "node:fs/promises";
import { IndiceBM25, vectorHashing, coseno, fusionarRangos } from "../js/memoria/vectores.js";

const banco = JSON.parse(await readFile("evaluacion/recuperacion.json", "utf8"));
const indice = new IndiceBM25();
const vectores = new Map();
for (const r of banco.recuerdos) {
  indice.agregar(r.id, r.texto);
  vectores.set(r.id, vectorHashing(r.texto));
}
let aciertos = 0;
const fallos = [];
for (const c of banco.consultas) {
  const lexico = indice.buscar(c.texto, 30);
  const v = vectorHashing(c.texto);
  const vectorial = [...vectores.entries()].map(([id, x]) => ({ id, puntaje: coseno(v, x) })).sort((a, b) => b.puntaje - a.puntaje).slice(0, 30);
  const top = fusionarRangos([lexico, vectorial], 60, 3).map((r) => r.id);
  if (top.includes(c.esperado)) aciertos++;
  else fallos.push(`${c.texto} → esperado ${c.esperado}, obtuvo ${top.join(",")}`);
}
const tasa = aciertos / banco.consultas.length;
console.log(`Recuperación (top 3): ${(tasa * 100).toFixed(0)}% (${aciertos}/${banco.consultas.length})`);
fallos.forEach((f) => console.log("  ", f));
process.exit(tasa >= 0.9 ? 0 : 1);
