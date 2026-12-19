// scripts/revisar-costos.mjs — falla si algo pondría en riesgo el nivel gratuito.
import { readdir, stat, readFile } from "node:fs/promises";
import { join } from "node:path";

const LIMITE_ARCHIVO = 20 * 1024 * 1024;
const LIMITE_SITIO = 900 * 1024 * 1024;
const LIMITE_ARCHIVOS = 19000;
const IGNORAR = new Set([".git", "node_modules", "entrenamiento", "pruebas-e2e"]);

async function recorrer(dir, lista = []) {
  for (const e of await readdir(dir, { withFileTypes: true })) {
    if (IGNORAR.has(e.name)) continue;
    const ruta = join(dir, e.name);
    if (e.isDirectory()) await recorrer(ruta, lista);
    else lista.push({ ruta, bytes: (await stat(ruta)).size });
  }
  return lista;
}

const archivos = await recorrer(".");
const problemas = [];
const total = archivos.reduce((s, a) => s + a.bytes, 0);
for (const a of archivos) if (a.bytes > LIMITE_ARCHIVO) problemas.push(`Archivo demasiado grande: ${a.ruta} (${(a.bytes / 1e6).toFixed(1)} MB)`);
if (total > LIMITE_SITIO) problemas.push(`Sitio demasiado grande: ${(total / 1e6).toFixed(0)} MB`);
if (archivos.length > LIMITE_ARCHIVOS) problemas.push(`Demasiados archivos: ${archivos.length}`);

const html = await readFile("index.html", "utf8");
for (const m of html.matchAll(/<script[^>]+src="([^"]+)"/g)) {
  if (/^https?:\/\//.test(m[1])) problemas.push(`Script externo en tiempo de ejecución: ${m[1]}`);
}
for (const a of archivos.filter((x) => x.ruta.endsWith(".js"))) {
  const codigo = await readFile(a.ruta, "utf8");
  for (const m of codigo.matchAll(/import\s[^;]*?from\s+["'](https?:\/\/[^"']+)["']/g)) {
    problemas.push(`Importación externa en ${a.ruta}: ${m[1]}`);
  }
}

const servicios = JSON.parse(await readFile("docs/servicios.json", "utf8"));
for (const s of servicios) {
  if (s.requiere_tarjeta !== false) problemas.push(`Servicio que podría requerir tarjeta: ${s.nombre}`);
  for (const campo of ["limite", "verificado", "alternativa"]) if (!s[campo]) problemas.push(`Falta "${campo}" en ${s.nombre}`);
}

console.log(`Archivos: ${archivos.length} · Tamaño: ${(total / 1e6).toFixed(1)} MB · Servicios: ${servicios.length}`);
if (problemas.length) {
  for (const p of problemas) console.error(`✗ ${p}`);
  process.exit(1);
}
console.log("✓ Dentro de los límites gratuitos");
