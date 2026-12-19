// scripts/probar-motor-cpu.mjs — Paso 18: el motor CPU de la página (js/motor/cpu.js)
// debe dar los mismos logits que PyTorch con los mismos pesos cuantizados.
//   node scripts/probar-motor-cpu.mjs <carpeta-modelo> <referencia_logits.json> [tolerancia]
// La carpeta OPFS del navegador se simula con archivos del disco.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { LectorPesos } from "../js/motor/pesos.js";
import { MotorCPU } from "../js/motor/cpu.js";
import { compararConReferencia } from "./comparar-motores.mjs";

const [carpeta = "modelos/diminuto", referencia = "evaluacion/referencia_logits.json", tol = "0.05"] = process.argv.slice(2);

const carpetaFalsa = {
  async getFileHandle(nombre) {
    const datos = readFileSync(join(carpeta, nombre));
    return { getFile: async () => new Blob([datos]) };
  },
};

const cabecera = JSON.parse(readFileSync(join(carpeta, "cabecera.json"), "utf8"));
const motor = new MotorCPU();
const t0 = performance.now();
await motor.iniciar(new LectorPesos(carpetaFalsa, cabecera));
console.log(`Motor listo en ${((performance.now() - t0) / 1000).toFixed(1)} s · ${cabecera.config.n_capas} capas, d=${cabecera.config.d_modelo}`);

const t1 = performance.now();
const resultados = await compararConReferencia(motor, referencia, Number(tol));
const tokens = JSON.parse(readFileSync(referencia, "utf8")).reduce((s, c) => s + c.tokens.length, 0);
for (const r of resultados) console.log(`dif. máxima ${r.dif.toExponential(2)} · mismo argmax: ${r.argmax} · ${r.ok ? "OK" : "FALLA"}`);
console.log(`${(tokens / ((performance.now() - t1) / 1000)).toFixed(1)} tokens/s en CPU (Node, un hilo)`);
const fallos = resultados.filter((r) => !r.ok || !r.argmax).length;
console.log(fallos ? `FALLAN ${fallos} de ${resultados.length}` : `OK: ${resultados.length} casos dentro de la tolerancia ${tol}`);
process.exit(fallos ? 1 : 0);
