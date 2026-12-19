// js/medir.js — utilidades de medición que escriben en la consola y en el diario de rendimiento.
export function cronometro(nombre) {
  const inicio = performance.now();
  return (extra = {}) => {
    const ms = Math.round(performance.now() - inicio);
    console.info(`[rendimiento] ${nombre}: ${ms} ms`, extra);
    return { nombre, ms, ...extra };
  };
}

export async function medirGeneracion(generador, ids, opciones = {}) {
  const t0 = performance.now();
  let primero = null;
  let tokens = 0;
  for await (const trozo of generador.generar(ids, opciones)) {
    if (primero === null) primero = performance.now() - t0;
    if (trozo) tokens++;
  }
  const total = performance.now() - t0;
  return {
    primerTokenMs: Math.round(primero ?? total),
    tokens,
    tokensPorSegundo: tokens ? Math.round((tokens / ((total - (primero ?? 0)) / 1000)) * 10) / 10 : 0,
    totalMs: Math.round(total),
  };
}
