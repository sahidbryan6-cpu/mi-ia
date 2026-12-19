// js/motor/pesos.js
// Descarga fragmentos, verifica SHA-256, guarda en OPFS y lee tensores por rango.

async function sha256Hex(buffer) {
  const hash = await crypto.subtle.digest("SHA-256", buffer);
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

// Disposición en OPFS (Paso 31, actualización segura):
//   modelos/<talla>/activa.json        → { version, anterior }
//   modelos/<talla>/<version>/...      → cabecera.json, verificados.json y fragmentos
// Cada versión vive en su propia carpeta: descargar una nueva nunca toca la que está en uso.
let raizPruebas = null;
export function usarRaizParaPruebas(raiz) { raizPruebas = raiz; }

async function carpetaModelos() {
  const raiz = raizPruebas || (await navigator.storage.getDirectory());
  return raiz.getDirectoryHandle("modelos", { create: true });
}

async function carpetaTalla(talla) {
  return (await carpetaModelos()).getDirectoryHandle(talla, { create: true });
}

const nombreSeguro = (version) => String(version).replace(/[^\w.-]/g, "_");

async function carpetaVersion(talla, version) {
  return (await carpetaTalla(talla)).getDirectoryHandle(nombreSeguro(version), { create: true });
}

async function existeConTamano(carpeta, nombre, bytes) {
  try {
    const manejador = await carpeta.getFileHandle(nombre);
    const archivo = await manejador.getFile();
    return archivo.size === bytes;
  } catch {
    return false;
  }
}

async function leerJSON(carpeta, nombre, porDefecto) {
  try {
    const m = await carpeta.getFileHandle(nombre);
    return JSON.parse(await (await m.getFile()).text());
  } catch {
    return porDefecto;
  }
}

const leerVerificados = (carpeta) => leerJSON(carpeta, "verificados.json", {});

async function escribirArchivo(carpeta, nombre, datos) {
  const manejador = await carpeta.getFileHandle(nombre, { create: true });
  const escritor = await manejador.createWritable();
  await escritor.write(datos);
  await escritor.close();
}

export async function leerActiva(talla) {
  return leerJSON(await carpetaTalla(talla), "activa.json", null);
}

async function escribirActiva(talla, activa) {
  await escribirArchivo(await carpetaTalla(talla), "activa.json", JSON.stringify(activa));
}

// Descarga (o completa) una versión en su carpeta. Reanuda: lo ya verificado no se baja otra vez.
async function descargarVersion(urlBase, talla, cabecera, { alProgreso = () => {}, senal, fetchFn = fetch } = {}) {
  const carpeta = await carpetaVersion(talla, cabecera.version);
  const verificados = await leerVerificados(carpeta);
  const total = cabecera.fragmentos.reduce((s, f) => s + f.bytes, 0);
  let listos = 0;

  for (const frag of cabecera.fragmentos) {
    const yaEsta = verificados[frag.archivo] === frag.sha256 && (await existeConTamano(carpeta, frag.archivo, frag.bytes));
    if (!yaEsta) {
      let intentos = 0;
      for (;;) {
        try {
          const r = await fetchFn(`${urlBase}/${talla}/${frag.archivo}`, { signal: senal, cache: "no-store" });
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const datos = await r.arrayBuffer();
          if (datos.byteLength !== frag.bytes) throw new Error("Tamaño incorrecto");
          const hash = await sha256Hex(datos);
          if (hash !== frag.sha256) throw new Error("Hash incorrecto: archivo dañado");
          await escribirArchivo(carpeta, frag.archivo, datos);
          verificados[frag.archivo] = frag.sha256;
          await escribirArchivo(carpeta, "verificados.json", JSON.stringify(verificados));
          break;
        } catch (e) {
          if (senal?.aborted) throw e;
          intentos++;
          if (intentos >= REINTENTOS) throw new Error(`No pude descargar ${frag.archivo}: ${e.message}`);
          await new Promise((res) => setTimeout(res, ESPERA_BASE_MS * 2 ** intentos));
        }
      }
    }
    listos += frag.bytes;
    alProgreso({ listos, total, porcentaje: Math.round((100 * listos) / total) });
  }
  // La cabecera se escribe al final: su presencia indica que la versión está completa.
  await escribirArchivo(carpeta, "cabecera.json", JSON.stringify(cabecera));
}

let REINTENTOS = 4;
let ESPERA_BASE_MS = 1000;
export function ajustarReintentosParaPruebas(reintentos, esperaMs) { REINTENTOS = reintentos; ESPERA_BASE_MS = esperaMs; }

// Prueba rápida local: la versión abre, cada tensor se puede leer y las escalas son finitas.
async function pruebaRapida(talla, version) {
  const lector = await LectorPesos.abrir(talla, version);
  for (const nombre of lector.indice.keys()) {
    const t = await lector.tensor(nombre);
    if (t.datos.byteLength !== t.bytes) return false;
    if (t.escalas && !t.escalas.every(Number.isFinite)) return false;
  }
  return true;
}

async function limpiarVersiones(talla, conservar) {
  const carpeta = await carpetaTalla(talla);
  const mantener = new Set([...conservar.filter(Boolean).map(nombreSeguro), "activa.json"]);
  const borrar = [];
  for await (const [nombre] of carpeta.entries()) if (!mantener.has(nombre)) borrar.push(nombre);
  for (const nombre of borrar) await carpeta.removeEntry(nombre, { recursive: true });
}

async function instalar(urlBase, talla, cabecera, activa, opciones) {
  await descargarVersion(urlBase, talla, cabecera, opciones);
  if (!(await pruebaRapida(talla, cabecera.version))) throw new Error("la nueva versión no pasó la prueba rápida");
  await escribirActiva(talla, { version: cabecera.version, anterior: activa?.version ?? null });
  await limpiarVersiones(talla, [cabecera.version, activa?.version]);
  return cabecera.version;
}

// Deja lista una versión para usar ya y, si hay una nueva, la baja en segundo plano.
// Devuelve { version, actualizacion }: `version` se puede abrir ahora; `actualizacion` (o null)
// es la promesa de la descarga de fondo, que solo activa la nueva versión si termina completa
// y verificada. Si se corta la conexión, la versión anterior sigue intacta.
export async function prepararTalla(urlBase, talla, { alProgreso, alAviso = () => {}, senal, fetchFn = fetch } = {}) {
  const activa = await leerActiva(talla);
  let remota;
  try {
    const r = await fetchFn(`${urlBase}/${talla}/cabecera.json`, { signal: senal, cache: "no-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    remota = await r.json();
  } catch (e) {
    if (activa) {
      alAviso(`Sin conexión con el servidor de modelos: uso la versión guardada ${activa.version}.`);
      return { version: activa.version, actualizacion: null };
    }
    throw new Error(`No encontré la cabecera del modelo ${talla}: ${e.message}`);
  }
  if (activa?.version === remota.version) return { version: activa.version, actualizacion: null };
  const opciones = { alProgreso, senal, fetchFn };
  if (!activa) return { version: await instalar(urlBase, talla, remota, null, opciones), actualizacion: null };
  alAviso(`Hay una versión nueva (${remota.version}); la descargo en segundo plano y la usaré al recargar.`);
  const actualizacion = instalar(urlBase, talla, remota, activa, opciones).catch((e) => {
    alAviso(`La actualización a ${remota.version} quedó pendiente (${e.message}); sigo con ${activa.version}.`);
    return null;
  });
  return { version: activa.version, actualizacion };
}

// Compatibilidad: descarga e instala y devuelve la cabecera de la versión activa.
export async function descargarTalla(urlBase, talla, opciones = {}) {
  const { version } = await prepararTalla(urlBase, talla, opciones);
  return (await LectorPesos.abrir(talla, version)).cabecera;
}

// Ajustes → «Volver a la versión anterior del modelo».
export async function volverAVersionAnterior(talla) {
  const activa = await leerActiva(talla);
  if (!activa?.anterior) throw new Error("No hay una versión anterior guardada en este dispositivo.");
  await escribirActiva(talla, { version: activa.anterior, anterior: activa.version });
  return activa.anterior;
}

export class LectorPesos {
  constructor(carpeta, cabecera) {
    this.carpeta = carpeta;
    this.cabecera = cabecera;
    this.indice = new Map(cabecera.tensores.map((t) => [t.nombre, t]));
    this.inicios = [];
    let acumulado = 0;
    for (const f of cabecera.fragmentos) {
      this.inicios.push(acumulado);
      acumulado += f.bytes;
    }
    this.archivos = new Map();
  }

  static async abrir(talla, version = null) {
    const elegida = version || (await leerActiva(talla))?.version;
    if (!elegida) throw new Error(`No hay ninguna versión del modelo ${talla} instalada.`);
    const carpeta = await carpetaVersion(talla, elegida);
    const m = await carpeta.getFileHandle("cabecera.json");
    const cabecera = JSON.parse(await (await m.getFile()).text());
    return new LectorPesos(carpeta, cabecera);
  }

  async #archivo(i) {
    if (!this.archivos.has(i)) {
      const m = await this.carpeta.getFileHandle(this.cabecera.fragmentos[i].archivo);
      this.archivos.set(i, await m.getFile());
    }
    return this.archivos.get(i);
  }

  async leerRango(desp, bytes) {
    const salida = new Uint8Array(bytes);
    let escrito = 0;
    for (let i = 0; i < this.cabecera.fragmentos.length && escrito < bytes; i++) {
      const inicio = this.inicios[i];
      const fin = inicio + this.cabecera.fragmentos[i].bytes;
      const a = desp + escrito;
      if (a >= fin || a < inicio) continue;
      const hasta = Math.min(fin, desp + bytes);
      const archivo = await this.#archivo(i);
      const trozo = await archivo.slice(a - inicio, hasta - inicio).arrayBuffer();
      salida.set(new Uint8Array(trozo), escrito);
      escrito += trozo.byteLength;
    }
    if (escrito !== bytes) throw new Error("Lectura incompleta de pesos");
    return salida.buffer;
  }

  async tensor(nombre) {
    const t = this.indice.get(nombre);
    if (!t) throw new Error(`Tensor inexistente: ${nombre}`);
    const datos = await this.leerRango(t.desp, t.bytes);
    let escalas = null;
    if (t.tipo === "int8") {
      escalas = new Float32Array(await this.leerRango(t.desp_escala, t.bytes_escala));
    }
    return { ...t, datos, escalas };
  }
}

export async function borrarTalla(talla) {
  await (await carpetaModelos()).removeEntry(talla, { recursive: true });
}
