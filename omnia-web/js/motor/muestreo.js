// js/motor/muestreo.js
// Muestreo reproducible: temperatura, top-k, top-p y penalización de repetición.

export function crearAleatorio(semilla = 1) {
  let s = semilla >>> 0 || 1;
  return () => {
    s ^= s << 13; s >>>= 0;
    s ^= s >>> 17;
    s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
}

export function muestrear(logits, {
  temperatura = 0.7,
  topK = 50,
  topP = 0.9,
  penalizacion = 1.1,
  recientes = [],
  prohibidos = [],
  aleatorio = Math.random,
} = {}) {
  const n = logits.length;
  const l = new Float32Array(logits);
  for (const id of new Set(recientes)) {
    if (id < n) l[id] = l[id] > 0 ? l[id] / penalizacion : l[id] * penalizacion;
  }
  for (const id of prohibidos) if (id < n) l[id] = -Infinity;

  if (temperatura <= 0) {
    let mejor = 0;
    for (let i = 1; i < n; i++) if (l[i] > l[mejor]) mejor = i;
    return mejor;
  }

  const k = Math.min(topK, n);
  const candidatos = [];
  for (let i = 0; i < n; i++) {
    const v = l[i] / temperatura;
    if (!Number.isFinite(v)) continue;
    if (candidatos.length < k) {
      candidatos.push([i, v]);
      if (candidatos.length === k) candidatos.sort((a, b) => a[1] - b[1]);
    } else if (v > candidatos[0][1]) {
      candidatos[0] = [i, v];
      let j = 0;
      while (j + 1 < k && candidatos[j][1] > candidatos[j + 1][1]) {
        [candidatos[j], candidatos[j + 1]] = [candidatos[j + 1], candidatos[j]];
        j++;
      }
    }
  }
  candidatos.sort((a, b) => b[1] - a[1]);
  const maximo = candidatos[0][1];
  let suma = 0;
  const probs = candidatos.map(([i, v]) => {
    const e = Math.exp(v - maximo);
    suma += e;
    return [i, e];
  });
  let acumulada = 0;
  const nucleo = [];
  for (const [i, e] of probs) {
    const p = e / suma;
    nucleo.push([i, p]);
    acumulada += p;
    if (acumulada >= topP) break;
  }
  const totalNucleo = nucleo.reduce((s, [, p]) => s + p, 0);
  let r = aleatorio() * totalNucleo;
  for (const [i, p] of nucleo) {
    r -= p;
    if (r <= 0) return i;
  }
  return nucleo[nucleo.length - 1][0];
}
