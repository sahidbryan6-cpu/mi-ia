// scripts/comparar-motores.mjs
// Compara los logits del motor CPU con los de referencia generados por PyTorch
// (evaluacion/referencia_logits.json: [{ tokens: [...], logits_finales: [...] }]).
import { readFile } from "node:fs/promises";

export function diferenciaMaxima(a, b) {
  let m = 0;
  for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i]));
  return m;
}

export function mismoArgmax(a, b) {
  let ia = 0;
  let ib = 0;
  for (let i = 1; i < a.length; i++) {
    if (a[i] > a[ia]) ia = i;
    if (b[i] > b[ib]) ib = i;
  }
  return ia === ib;
}

export async function compararConReferencia(motor, ruta, tolerancia = 0.05) {
  const casos = JSON.parse(await readFile(ruta, "utf8"));
  const resultados = [];
  for (const caso of casos) {
    let logits = null;
    for (let i = 0; i < caso.tokens.length; i++) {
      logits = await motor.paso(caso.tokens[i], i, { leer: i === caso.tokens.length - 1 });
    }
    const dif = diferenciaMaxima(logits, caso.logits_finales);
    resultados.push({ dif, argmax: mismoArgmax(logits, caso.logits_finales), ok: dif <= tolerancia });
  }
  return resultados;
}
