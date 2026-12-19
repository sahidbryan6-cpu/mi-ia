// js/herramientas/archivos/leer.js
// Texto, CSV y JSON nativos. DOCX/XLSX/PPTX son ZIP con XML: se usa un
// descompresor de ZIP alojado en el propio sitio (vendor/zip/).

export function detectarTipo(nombre, mime = "") {
  const ext = nombre.toLowerCase().split(".").pop();
  if (["txt", "md", "log"].includes(ext) || mime.startsWith("text/plain")) return "texto";
  if (ext === "csv" || mime === "text/csv") return "csv";
  if (ext === "json") return "json";
  if (ext === "docx") return "docx";
  if (ext === "xlsx") return "xlsx";
  if (ext === "pptx") return "pptx";
  if (ext === "pdf") return "pdf";
  if (mime.startsWith("image/")) return "imagen";
  if (mime.startsWith("audio/")) return "audio";
  if (mime.startsWith("video/")) return "video";
  return "binario";
}

export function parsearCSV(texto, separador = null) {
  const sep = separador ?? (texto.split("\n")[0].split(";").length > texto.split("\n")[0].split(",").length ? ";" : ",");
  const filas = [];
  let fila = [];
  let campo = "";
  let comillas = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (comillas) {
      if (c === "\"" && texto[i + 1] === "\"") { campo += "\""; i++; }
      else if (c === "\"") comillas = false;
      else campo += c;
    } else if (c === "\"") comillas = true;
    else if (c === sep) { fila.push(campo); campo = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && texto[i + 1] === "\n") i++;
      fila.push(campo);
      filas.push(fila);
      fila = [];
      campo = "";
    } else campo += c;
  }
  if (campo !== "" || fila.length) { fila.push(campo); filas.push(fila); }
  const [encabezado = [], ...datos] = filas.filter((f) => f.some((x) => x !== ""));
  return { encabezado, filas: datos, separador: sep };
}

export function resumenTabla({ encabezado, filas }) {
  const columnas = encabezado.map((nombre, j) => {
    const valores = filas.map((f) => f[j]).filter((v) => v !== undefined && v !== "");
    const numeros = valores.map((v) => Number(String(v).replace(",", "."))).filter(Number.isFinite);
    const esNumerica = numeros.length >= valores.length * 0.9 && valores.length > 0;
    const info = { nombre, vacios: filas.length - valores.length, tipo: esNumerica ? "numero" : "texto" };
    if (esNumerica) {
      const orden = [...numeros].sort((a, b) => a - b);
      const suma = numeros.reduce((s, x) => s + x, 0);
      Object.assign(info, {
        minimo: orden[0],
        maximo: orden[orden.length - 1],
        media: suma / numeros.length,
        mediana: orden.length % 2 ? orden[(orden.length - 1) / 2] : (orden[orden.length / 2 - 1] + orden[orden.length / 2]) / 2,
      });
    } else {
      const conteo = new Map();
      for (const v of valores) conteo.set(v, (conteo.get(v) || 0) + 1);
      info.distintos = conteo.size;
      info.frecuentes = [...conteo.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5);
    }
    return info;
  });
  return { filas: filas.length, columnas };
}

export async function textoDeDocx(bytes, descomprimir) {
  const archivos = await descomprimir(bytes);
  const xml = new TextDecoder().decode(archivos["word/document.xml"]);
  return xml
    .replace(/<w:tab\/>/g, "\t")
    .replace(/<\/w:p>/g, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&").replace(/&quot;/g, "\"")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}
