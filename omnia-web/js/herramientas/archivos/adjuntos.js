// js/herramientas/archivos/adjuntos.js
// Convierte un archivo adjunto en texto legible para el contexto (Parte 81):
// texto, CSV (con estadísticas), JSON, DOCX y XLSX. Todo en el dispositivo.
import { detectarTipo, parsearCSV, resumenTabla, textoDeDocx } from "./leer.js";
import { leerZip } from "./zip.js";
import { cargarPdfjs, leerPdf } from "../../pdf/leer-pdf.js";

const MAX_CARACTERES = 20000;

function recortar(texto) {
  return texto.length > MAX_CARACTERES ? `${texto.slice(0, MAX_CARACTERES)}\n[… recortado: ${texto.length} caracteres en total]` : texto;
}

function textoDeTabla(resumen) {
  const lineas = [`${resumen.filas} filas, ${resumen.columnas.length} columnas.`];
  for (const c of resumen.columnas) {
    if (c.tipo === "numero") {
      lineas.push(`- ${c.nombre}: numérica; mínimo ${c.minimo}, máximo ${c.maximo}, media ${c.media.toFixed(2)}, mediana ${c.mediana}${c.vacios ? `, ${c.vacios} vacíos` : ""}`);
    } else {
      lineas.push(`- ${c.nombre}: texto; ${c.distintos} valores distintos; más frecuentes: ${c.frecuentes.map(([v, n]) => `${v} (${n})`).join(", ")}`);
    }
  }
  return lineas.join("\n");
}

// XLSX mínimo: cadenas compartidas + primera hoja → filas de texto.
async function filasDeXlsx(datos) {
  const archivos = await leerZip(datos);
  const dec = new TextDecoder();
  const compartidas = archivos["xl/sharedStrings.xml"]
    ? [...dec.decode(archivos["xl/sharedStrings.xml"]).matchAll(/<si>([\s\S]*?)<\/si>/g)].map((m) => m[1].replace(/<[^>]+>/g, ""))
    : [];
  const hoja = archivos["xl/worksheets/sheet1.xml"];
  if (!hoja) return [];
  return [...dec.decode(hoja).matchAll(/<row[^>]*>([\s\S]*?)<\/row>/g)].map((fila) =>
    [...fila[1].matchAll(/<c([^>]*)>(?:<f>[^<]*<\/f>)?(?:<v>([^<]*)<\/v>|<is><t>([^<]*)<\/t><\/is>)?<\/c>/g)].map((c) => {
      if (/t="s"/.test(c[1])) return compartidas[Number(c[2])] ?? "";
      return c[2] ?? c[3] ?? "";
    }));
}

export async function leerAdjunto({ nombre, tipo: mime = "", datos }) {
  const tipo = detectarTipo(nombre, mime);
  try {
    if (tipo === "texto" || tipo === "json") {
      return { tipo, nombre, texto: recortar(new TextDecoder().decode(datos)) };
    }
    if (tipo === "csv") {
      const tabla = parsearCSV(new TextDecoder().decode(datos));
      return { tipo, nombre, texto: textoDeTabla(resumenTabla(tabla)), tabla };
    }
    if (tipo === "docx") {
      return { tipo, nombre, texto: recortar(await textoDeDocx(datos, leerZip)) };
    }
    if (tipo === "xlsx") {
      const filas = await filasDeXlsx(datos);
      if (!filas.length) return { tipo, nombre, texto: "La hoja está vacía." };
      const tabla = { encabezado: filas[0], filas: filas.slice(1) };
      return { tipo, nombre, texto: textoDeTabla(resumenTabla(tabla)), tabla };
    }
    if (tipo === "pdf") {
      // PDF.js alojado en vendor/pdfjs (Apache 2.0): el PDF nunca sale del dispositivo.
      const pdfjs = await cargarPdfjs(new URL("../../../vendor/pdfjs", import.meta.url).href);
      const r = await leerPdf(pdfjs, datos);
      if (!r.ok) return { tipo, nombre, texto: r.motivo + (r.necesitaContrasena ? " Quítale la contraseña y vuelve a adjuntarlo." : "") };
      const avisos = r.avisos.length ? `\n\nAvisos:\n- ${r.avisos.join("\n- ")}` : "";
      return { tipo, nombre, texto: recortar(r.texto || "No encontré texto en el PDF.") + avisos };
    }
    return { tipo, nombre, texto: `Archivo ${tipo} de ${(datos.byteLength / 1024).toFixed(0)} KB. Ábrelo en la pestaña Estudio para editarlo.` };
  } catch (e) {
    return { tipo, nombre, texto: `No pude leer el archivo: ${e.message}` };
  }
}
