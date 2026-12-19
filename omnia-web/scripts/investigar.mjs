// scripts/investigar.mjs — corre en Node 22 dentro de la automatización gratuita.
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { webcrypto } from "node:crypto";
import { ClienteFuentes } from "../js/investigacion/cliente.js";
import { investigar } from "../js/investigacion/investigar.js";
import { CONECTORES } from "../js/investigacion/conectores/indice.js";
import { afirmacionesDeEntidad, afirmacionesSinModelo } from "../js/conocimiento/extraer.js";
import { verificarTodo } from "../js/conocimiento/verificar.js";
import { revisarRecuerdo } from "../js/memoria/reglas.js";

if (!globalThis.crypto) globalThis.crypto = webcrypto;

const DIR = "conocimiento";
const MAX = Number(process.env.OMNIA_MAX_LAGUNAS || 10);
const TEMAS_PROHIBIDOS = /\b(armas?|explosiv|veneno|drogas? sint[ée]tic|autolesi|suicid|hackeo|malware)\w*/i;

async function leerJSON(ruta, defecto) {
  try {
    return JSON.parse(await readFile(ruta, "utf8"));
  } catch {
    return defecto;
  }
}

function archivoTema(tema) {
  const limpio = tema.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `tema-${limpio || "general"}.json`;
}

// Afirmaciones sin modelo (mismo código que la página): js/conocimiento/extraer.js
const afirmacionesDeExtracto = (pagina, tema) => afirmacionesSinModelo(pagina, tema, "investigacion_programada");

async function main() {
  await mkdir(DIR, { recursive: true });
  const cola = await leerJSON(`${DIR}/cola-publica.json`, { lagunas: [] });
  const indice = await leerJSON(`${DIR}/indice.json`, { version: 0, temas: [] });
  const cliente = new ClienteFuentes({ esNode: true });
  const resumen = { fecha: new Date().toISOString(), investigadas: 0, nuevas: 0, errores: [] };

  const pendientes = cola.lagunas
    .filter((l) => !TEMAS_PROHIBIDOS.test(l.consulta) && (l.intentos || 0) < 3)
    .sort((a, b) => (b.prioridad || 0) - (a.prioridad || 0))
    .slice(0, MAX);

  for (const laguna of pendientes) {
    try {
      const inv = await investigar({
        cliente,
        consulta: laguna.consulta,
        opciones: { leer: 2, correo: process.env.OMNIA_CORREO_CONTACTO, clave: process.env.OMNIA_CLAVE_CATALOGO },
      });
      const candidatas = [];
      for (const pagina of inv.lecturas) candidatas.push(...afirmacionesDeExtracto(pagina, laguna.tema));
      for (const r of inv.resultados.filter((x) => x.idEntidad).slice(0, 2)) {
        const e = await CONECTORES.datos_estructurados.entidad(cliente, r.idEntidad);
        if (e) candidatas.push(...afirmacionesDeEntidad(e, { url: r.url, titulo: e.etiqueta, tipo: "datos_estructurados", licencia: "CC0" }, laguna.tema));
      }
      const archivo = archivoTema(laguna.tema);
      const existente = await leerJSON(`${DIR}/${archivo}`, { tema: laguna.tema, afirmaciones: [] });
      const verificadas = verificarTodo([...existente.afirmaciones, ...candidatas]);
      resumen.nuevas += Math.max(0, verificadas.length - existente.afirmaciones.length);
      await writeFile(`${DIR}/${archivo}`, JSON.stringify({ tema: laguna.tema, afirmaciones: verificadas }, null, 1));
      const entrada = indice.temas.find((t) => t.archivo === archivo);
      if (entrada) entrada.version++;
      else indice.temas.push({ tema: laguna.tema, archivo, version: 1 });
      laguna.resuelta = true;
      resumen.investigadas++;
    } catch (e) {
      laguna.intentos = (laguna.intentos || 0) + 1;
      resumen.errores.push({ consulta: laguna.consulta, error: e.message });
    }
  }

  cola.lagunas = cola.lagunas.filter((l) => !l.resuelta);
  indice.version++;
  indice.actualizado = resumen.fecha;
  await writeFile(`${DIR}/cola-publica.json`, JSON.stringify(cola, null, 1));
  await writeFile(`${DIR}/indice.json`, JSON.stringify(indice, null, 1));
  const diario = await leerJSON(`${DIR}/diario.json`, []);
  diario.push(resumen);
  await writeFile(`${DIR}/diario.json`, JSON.stringify(diario.slice(-200), null, 1));
  console.log(JSON.stringify(resumen, null, 2));
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
