// scripts/informe-conocimiento.mjs — Paso 33: informe mensual del conocimiento público.
// Escribe docs/estado-conocimiento.md con el estado por tema, los errores por fuente del
// diario, las afirmaciones en disputa, las que caducan pronto y la rotación de la cola.
//   node scripts/informe-conocimiento.mjs
import { readFile, readdir, writeFile, mkdir } from "node:fs/promises";

const DIR = "conocimiento";
const DIAS_CADUCIDAD = 60;

const leer = async (ruta, porDefecto) => {
  try { return JSON.parse(await readFile(ruta, "utf8")); } catch { return porDefecto; }
};

const archivos = (await readdir(DIR)).filter((f) => f.startsWith("tema-") && f.endsWith(".json")).sort();
const temas = [];
const enDisputa = [];
const porCaducar = [];
const limite = Date.now() + DIAS_CADUCIDAD * 86400000;
for (const f of archivos) {
  const { tema, afirmaciones } = await leer(`${DIR}/${f}`, { tema: f, afirmaciones: [] });
  const estados = {};
  for (const a of afirmaciones) {
    estados[a.estado] = (estados[a.estado] || 0) + 1;
    if (a.estado === "en_disputa") enDisputa.push({ tema, texto: a.texto, fuentes: a.fuentes.map((x) => x.url) });
    if (Date.parse(a.caduca) < limite) porCaducar.push({ tema, texto: a.texto, caduca: a.caduca.slice(0, 10) });
  }
  temas.push({ tema, total: afirmaciones.length, estados });
}

const diario = await leer(`${DIR}/diario.json`, []);
const cola = await leer(`${DIR}/cola-publica.json`, { lagunas: [] });
const mesAtras = Date.now() - 31 * 86400000;
const recientes = diario.filter((d) => Date.parse(d.fecha) >= mesAtras);
const erroresPorFuente = {};
for (const d of recientes) {
  for (const e of d.errores || []) {
    const fuente = (/https?:\/\/([^/]+)/.exec(e.error) || [])[1] || "otra causa";
    erroresPorFuente[fuente] = (erroresPorFuente[fuente] || 0) + 1;
  }
}
const atascadas = cola.lagunas.filter((l) => (l.intentos || 0) >= 2);
const total = temas.reduce((s, t) => s + t.total, 0);
const fecha = new Date().toISOString().slice(0, 10);

const tabla = (filas, cab) => [`| ${cab.join(" | ")} |`, `|${cab.map(() => "---").join("|")}|`, ...filas.map((f) => `| ${f.join(" | ")} |`)].join("\n");
const md = `# Estado del conocimiento público — ${fecha}

Informe mensual (Paso 33). Se genera con \`node scripts/informe-conocimiento.mjs\`.

## Resumen
- Afirmaciones: **${total}** en **${temas.length}** temas.
- Ejecuciones de la investigación en los últimos 31 días: **${recientes.length}** (${recientes.reduce((s, d) => s + (d.nuevas || 0), 0)} afirmaciones nuevas).
- Lagunas pendientes en la cola pública: **${cola.lagunas.length}**${atascadas.length ? `; ${atascadas.length} con dos o más intentos fallidos` : ""}.

## Por tema
${tabla(temas.map((t) => [t.tema, t.total, t.estados.verificada || 0, t.estados.una_fuente || 0, t.estados.en_disputa || 0]), ["Tema", "Total", "Verificadas", "Una fuente", "En disputa"])}

## Errores por fuente (últimos 31 días)
${Object.keys(erroresPorFuente).length ? tabla(Object.entries(erroresPorFuente).sort((a, b) => b[1] - a[1]), ["Fuente", "Errores"]) : "Sin errores registrados."}

## Afirmaciones en disputa (revisar primero)
${enDisputa.length ? enDisputa.map((a) => `- **${a.tema}**: ${a.texto.slice(0, 180)}${a.texto.length > 180 ? "…" : ""}\n  Fuentes: ${a.fuentes.join(", ")}`).join("\n") : "Ninguna."}

## Caducan en los próximos ${DIAS_CADUCIDAD} días
${porCaducar.length ? porCaducar.map((a) => `- ${a.caduca} · ${a.tema}: ${a.texto.slice(0, 120)}`).join("\n") : "Ninguna."}

## Rotación de la cola
${atascadas.length ? `Retirar o reformular estas lagunas que fallan una y otra vez:\n${atascadas.map((l) => `- «${l.consulta}» (${l.intentos} intentos)`).join("\n")}` : "No hay lagunas atascadas."}
${cola.lagunas.length < 20 ? "\nLa cola tiene menos de 20 temas: agregar temas nuevos en `conocimiento/cola-publica.json`." : ""}

## Afirmaciones retiradas
Una afirmación reportada con fuente se retira borrándola de su archivo \`tema-*.json\` en un commit que cite el reporte;
la validación (\`scripts/validar-conocimiento.mjs\`) debe seguir pasando.
`;

await mkdir("docs", { recursive: true });
await writeFile("docs/estado-conocimiento.md", md);
console.log(`Informe escrito: docs/estado-conocimiento.md (${total} afirmaciones, ${temas.length} temas)`);
