// js/memoria/union.js
// Une dos conjuntos de líneas de memoria. Determinista: el mismo par de entradas
// produce el mismo resultado en cualquier dispositivo.

export function compararRelojes(a = {}, b = {}) {
  let aMayor = false;
  let bMayor = false;
  const claves = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of claves) {
    const x = a[k] || 0;
    const y = b[k] || 0;
    if (x > y) aMayor = true;
    if (y > x) bMayor = true;
  }
  if (aMayor && !bMayor) return 1;
  if (bMayor && !aMayor) return -1;
  if (!aMayor && !bMayor) return 0;
  return null; // concurrentes
}

export function unirRelojes(a = {}, b = {}) {
  const r = { ...a };
  for (const [k, v] of Object.entries(b)) r[k] = Math.max(r[k] || 0, v);
  return r;
}

function desempatar(a, b) {
  // Ante cambios concurrentes: el borrado gana (privacidad primero);
  // después, la fecha más reciente; después, el id de dispositivo mayor.
  if (a.borrado !== b.borrado) return a.borrado ? a : b;
  if (a.actualizado !== b.actualizado) return a.actualizado > b.actualizado ? a : b;
  return (a.dispositivo || "") > (b.dispositivo || "") ? a : b;
}

export function unirLinea(local, remota) {
  if (!local) return remota;
  if (!remota) return local;
  const c = compararRelojes(local.reloj, remota.reloj);
  let ganadora;
  if (c === 1 || c === 0) ganadora = local;
  else if (c === -1) ganadora = remota;
  else ganadora = desempatar(local, remota);
  return { ...ganadora, reloj: unirRelojes(local.reloj, remota.reloj) };
}

export function unirConjuntos(locales, remotas) {
  const porId = new Map(locales.map((l) => [l.id, l]));
  const cambiosLocales = [];
  for (const r of remotas) {
    const l = porId.get(r.id);
    const unida = unirLinea(l, r);
    if (!l || JSON.stringify(unida) !== JSON.stringify(l)) cambiosLocales.push(unida);
    porId.set(r.id, unida);
  }
  return { todas: [...porId.values()], cambiosLocales };
}

// Las lápidas se eliminan del todo pasados 90 días, cuando ya se propagaron.
export function limpiarLapidas(lineas, dias = 90) {
  const limite = new Date(Date.now() - dias * 86400000).toISOString();
  return lineas.filter((l) => !(l.borrado && l.actualizado < limite));
}
