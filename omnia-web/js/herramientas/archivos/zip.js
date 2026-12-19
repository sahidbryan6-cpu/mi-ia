// js/herramientas/archivos/zip.js
// Lee ZIP (almacenado y deflate) con DecompressionStream; escribe ZIP almacenado
// (sin compresión), suficiente para DOCX/XLSX/PPTX válidos.

const TABLA_CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

export function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = TABLA_CRC[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

async function inflarCrudo(bytes) {
  const flujo = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new Uint8Array(await new Response(flujo).arrayBuffer());
}

export async function leerZip(buffer) {
  const b = new Uint8Array(buffer);
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  let fin = -1;
  for (let i = b.length - 22; i >= Math.max(0, b.length - 65557); i--) {
    if (v.getUint32(i, true) === 0x06054b50) { fin = i; break; }
  }
  if (fin < 0) throw new Error("No es un archivo ZIP válido");
  const total = v.getUint16(fin + 10, true);
  let p = v.getUint32(fin + 16, true);
  const archivos = {};
  const decodificador = new TextDecoder();
  for (let n = 0; n < total; n++) {
    if (v.getUint32(p, true) !== 0x02014b50) throw new Error("Directorio central dañado");
    const metodo = v.getUint16(p + 10, true);
    const tamComprimido = v.getUint32(p + 20, true);
    const largoNombre = v.getUint16(p + 28, true);
    const largoExtra = v.getUint16(p + 30, true);
    const largoComentario = v.getUint16(p + 32, true);
    const despLocal = v.getUint32(p + 42, true);
    const nombre = decodificador.decode(b.subarray(p + 46, p + 46 + largoNombre));
    const ln = v.getUint16(despLocal + 26, true);
    const le = v.getUint16(despLocal + 28, true);
    const inicio = despLocal + 30 + ln + le;
    const datos = b.subarray(inicio, inicio + tamComprimido);
    if (nombre.includes("..") || nombre.startsWith("/")) throw new Error("Ruta peligrosa dentro del ZIP");
    if (!nombre.endsWith("/")) {
      if (metodo === 0) archivos[nombre] = datos.slice();
      else if (metodo === 8) archivos[nombre] = await inflarCrudo(datos);
      else throw new Error(`Método de compresión no soportado: ${metodo}`);
    }
    p += 46 + largoNombre + largoExtra + largoComentario;
  }
  return archivos;
}

export function escribirZip(archivos) {
  const codificador = new TextEncoder();
  const locales = [];
  const centrales = [];
  let desp = 0;
  for (const [nombre, contenido] of Object.entries(archivos)) {
    const datos = typeof contenido === "string" ? codificador.encode(contenido) : contenido;
    const n = codificador.encode(nombre);
    const crc = crc32(datos);
    const local = new Uint8Array(30 + n.length);
    const vl = new DataView(local.buffer);
    vl.setUint32(0, 0x04034b50, true);
    vl.setUint16(4, 20, true);
    vl.setUint16(6, 0x0800, true);
    vl.setUint16(8, 0, true);
    vl.setUint32(14, crc, true);
    vl.setUint32(18, datos.length, true);
    vl.setUint32(22, datos.length, true);
    vl.setUint16(26, n.length, true);
    local.set(n, 30);
    locales.push(local, datos);
    const central = new Uint8Array(46 + n.length);
    const vc = new DataView(central.buffer);
    vc.setUint32(0, 0x02014b50, true);
    vc.setUint16(4, 20, true);
    vc.setUint16(6, 20, true);
    vc.setUint16(8, 0x0800, true);
    vc.setUint16(10, 0, true);
    vc.setUint32(16, crc, true);
    vc.setUint32(20, datos.length, true);
    vc.setUint32(24, datos.length, true);
    vc.setUint16(28, n.length, true);
    vc.setUint32(42, desp, true);
    central.set(n, 46);
    centrales.push(central);
    desp += local.length + datos.length;
  }
  const tamCentral = centrales.reduce((s, c) => s + c.length, 0);
  const finCentral = new Uint8Array(22);
  const vf = new DataView(finCentral.buffer);
  vf.setUint32(0, 0x06054b50, true);
  vf.setUint16(8, centrales.length, true);
  vf.setUint16(10, centrales.length, true);
  vf.setUint32(12, tamCentral, true);
  vf.setUint32(16, desp, true);
  return new Blob([...locales, ...centrales, finCentral]);
}
