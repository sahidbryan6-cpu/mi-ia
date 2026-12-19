// js/ui/estudio.js
// Pestaña Estudio (Partes 80, 81 y 73): código aislado, documentos, imagen, audio,
// video y animación, subtítulos y SQL. Todo se procesa en el dispositivo; nada se sube a internet.
import { ejecutarJS } from "../herramientas/codigo-js.js";
import { ejecutarPython } from "../herramientas/codigo-python.js";
import { mostrarVistaPrevia } from "../herramientas/vista-previa.js";
import { crearDocx } from "../herramientas/archivos/docx.js";
import { crearXlsx } from "../herramientas/archivos/xlsx.js";
import { parsearCSV } from "../herramientas/archivos/leer.js";
import { leerAdjunto } from "../herramientas/archivos/adjuntos.js";
import { EditorImagen } from "../herramientas/medios/imagen.js";
import { sonoridadIntegrada, picoMuestra, normalizar, aWav } from "../herramientas/medios/audio.js";
import { leerSubtitulos, escribirSrt, escribirVtt, desplazar } from "../herramientas/medios/subtitulos.js";
import { consultarCSV } from "../herramientas/sql.js";
import { el, descargar, campoTexto, salida } from "./estudio-comun.js";
import { herramientaVideo } from "./estudio-video.js";
import { herramientaFiguras } from "./estudio-figuras.js";

// ---------- Código ----------
function herramientaCodigo() {
  const [lc, codigo] = campoTexto("estudio-codigo", "Código", 10, "// JavaScript aislado: sin red y con tiempo máximo.\nconst xs = [3, 1, 4, 1, 5, 9, 2, 6];\nreturn { suma: xs.reduce((a, b) => a + b, 0), ordenados: [...xs].sort((a, b) => a - b) };");
  const lenguaje = el("select", { id: "estudio-lenguaje" },
    el("option", { value: "js", texto: "JavaScript" }),
    el("option", { value: "py", texto: "Python (WebAssembly)" }),
    el("option", { value: "html", texto: "HTML (vista previa aislada)" }));
  const res = salida("estudio-codigo-salida");
  const vista = el("div", { class: "vista-previa" });
  const ejecutar = async () => {
    res.textContent = "Ejecutando…";
    vista.replaceChildren();
    if (lenguaje.value === "html") {
      mostrarVistaPrevia(vista, codigo.value);
      res.textContent = "Vista previa en un iframe aislado (sin acceso a tus datos).";
      return;
    }
    const r = lenguaje.value === "js"
      ? await ejecutarJS(codigo.value, { tiempoMaximoMs: 5000 })
      : await ejecutarPython(codigo.value).catch((e) => ({ ok: false, error: `Python no está disponible: ${e.message}. Ejecuta scripts/descargar-vendor.mjs para alojarlo en el sitio.` }));
    res.textContent = r.ok
      ? [r.salida, r.valor !== undefined && r.valor !== null ? JSON.stringify(r.valor, (_, v) => (typeof v === "bigint" ? v.toString() : v), 2) : ""].filter(Boolean).join("\n") || "(sin salida)"
      : `Error: ${r.error}`;
  };
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Código" }), el("label", { for: "estudio-lenguaje", texto: "Lenguaje" }), lenguaje, lc, codigo,
    el("button", { type: "button", class: "boton", onclick: ejecutar, texto: "Ejecutar" }), res, vista);
}

// ---------- Documentos ----------
function bloquesDesdeMarkdown(texto) {
  const bloques = [];
  let lista = null;
  for (const linea of texto.split("\n")) {
    const l = linea.trim();
    if (!l) { lista = null; continue; }
    if (/^[-*] /.test(l)) {
      if (!lista) { lista = { tipo: "lista", elementos: [] }; bloques.push(lista); }
      lista.elementos.push(l.slice(2));
      continue;
    }
    lista = null;
    if (l.startsWith("# ")) bloques.push({ tipo: bloques.length ? "h1" : "titulo", texto: l.slice(2) });
    else if (l.startsWith("## ")) bloques.push({ tipo: "h2", texto: l.slice(3) });
    else bloques.push({ tipo: "p", texto: l });
  }
  return bloques;
}

function herramientaDocumentos() {
  const [lt, texto] = campoTexto("estudio-doc", "Contenido (Markdown sencillo: # título, ## sección, - lista)", 8,
    "# Reporte de Sistemas Operativos\n## Introducción\nUn sistema operativo gestiona los recursos del hardware.\n## Puntos clave\n- Procesos\n- Memoria\n- Archivos");
  const [lc, csv] = campoTexto("estudio-csv", "Tabla CSV (para Excel; usa =FÓRMULA en inglés, por ejemplo =SUM(B2:B4))", 5,
    "Concepto,Monto\nTransporte,600\nComida,1200\nInternet,350\nTotal,=SUM(B2:B4)");
  const archivo = el("input", { type: "file", id: "estudio-abrir", accept: ".txt,.md,.csv,.json,.docx,.xlsx" });
  const res = salida("estudio-doc-salida");
  archivo.addEventListener("change", async () => {
    const f = archivo.files[0];
    if (!f) return;
    const l = await leerAdjunto({ nombre: f.name, tipo: f.type, datos: await f.arrayBuffer() });
    res.textContent = `${l.nombre} (${l.tipo})\n\n${l.texto}`;
  });
  const aXlsx = () => {
    const { encabezado, filas } = parsearCSV(csv.value);
    const convertir = (v) => (String(v).startsWith("=") ? { formula: v } : (Number.isFinite(Number(v)) && v !== "" ? Number(v) : v));
    descargar(crearXlsx({ Hoja1: [encabezado, ...filas.map((f) => f.map(convertir))] }), "tabla.xlsx");
    res.textContent = "Excel creado con fórmulas (tabla.xlsx).";
  };
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Documentos" }),
    el("label", { for: "estudio-abrir", texto: "Abrir y leer un archivo (TXT, CSV, JSON, DOCX, XLSX)" }), archivo,
    lt, texto,
    el("button", { type: "button", class: "boton", texto: "Crear Word (.docx)", onclick: () => { descargar(crearDocx(bloquesDesdeMarkdown(texto.value)), "documento.docx"); res.textContent = "Word creado (documento.docx)."; } }),
    el("button", { type: "button", class: "boton secundario", texto: "Descargar Markdown", onclick: () => descargar(new Blob([texto.value], { type: "text/markdown" }), "documento.md") }),
    lc, csv,
    el("button", { type: "button", class: "boton", texto: "Crear Excel (.xlsx)", onclick: aXlsx }),
    res);
}

// ---------- Imagen ----------
function herramientaImagen() {
  const lienzo = el("canvas", { class: "lienzo", width: "640", height: "400", "aria-label": "Imagen en edición" });
  const archivo = el("input", { type: "file", id: "estudio-imagen", accept: "image/*" });
  const res = salida("estudio-imagen-salida");
  let editor = null;
  const controles = [
    ["exposicion", "Exposición", -2, 2, 0.05], ["contraste", "Contraste", -1, 1, 0.05],
    ["saturacion", "Saturación", -1, 1, 0.05], ["temperatura", "Temperatura", -1, 1, 0.05], ["vineta", "Viñeta", 0, 1, 0.05],
  ].map(([clave, nombre, min, max, paso]) => {
    const id = `img-${clave}`;
    const r = el("input", { type: "range", id, min: String(min), max: String(max), step: String(paso), value: "0" });
    r.addEventListener("change", () => editor?.ajustar({ [clave]: Number(r.value) }));
    return el("div", { class: "control" }, el("label", { for: id, texto: nombre }), r);
  });
  archivo.addEventListener("change", async () => {
    const f = archivo.files[0];
    if (!f) return;
    try {
      editor = editor || new EditorImagen(lienzo);
      await editor.cargar(f);
      res.textContent = `${f.name}: ${lienzo.width}×${lienzo.height} px. Los ajustes no destruyen el original; usa Deshacer.`;
    } catch (e) {
      res.textContent = `No pude abrir la imagen: ${e.message}`;
    }
  });
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Imagen" }), el("label", { for: "estudio-imagen", texto: "Abrir imagen" }), archivo, lienzo, ...controles,
    el("button", { type: "button", class: "boton secundario", texto: "Deshacer", onclick: () => editor?.deshacer() }),
    el("button", { type: "button", class: "boton", texto: "Exportar JPG (sin GPS)", onclick: async () => editor && descargar(await editor.exportar(), "imagen-editada.jpg") }),
    res);
}

// ---------- Audio ----------
function herramientaAudio() {
  const archivo = el("input", { type: "file", id: "estudio-audio", accept: "audio/*" });
  const res = salida("estudio-audio-salida");
  let actual = null;
  archivo.addEventListener("change", async () => {
    const f = archivo.files[0];
    if (!f) return;
    try {
      const ctx = new OfflineAudioContext(1, 1, 48000);
      const buf = await ctx.decodeAudioData(await f.arrayBuffer());
      const canales = Array.from({ length: buf.numberOfChannels }, (_, i) => buf.getChannelData(i));
      actual = { canales, fs: buf.sampleRate, nombre: f.name };
      res.textContent = `${f.name}: ${buf.duration.toFixed(2)} s, ${buf.numberOfChannels} canal(es), ${buf.sampleRate} Hz\nSonoridad: ${sonoridadIntegrada(canales, buf.sampleRate).toFixed(1)} LUFS · Pico: ${picoMuestra(canales).toFixed(1)} dBFS`;
    } catch (e) {
      res.textContent = `No pude decodificar el audio: ${e.message}`;
    }
  });
  const normalizarYExportar = () => {
    if (!actual) return;
    const r = normalizar(actual.canales, actual.fs, -16, -1);
    res.textContent += `\nNormalizado: ${r.antes.toFixed(1)} → ${r.despues.toFixed(1)} LUFS (ganancia ${r.gananciaDb.toFixed(1)} dB).`;
    descargar(aWav(r.canales, actual.fs), actual.nombre.replace(/\.[^.]+$/, "") + "-16lufs.wav");
  };
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Audio" }), el("label", { for: "estudio-audio", texto: "Abrir audio" }), archivo,
    el("button", { type: "button", class: "boton", texto: "Normalizar a −16 LUFS y exportar WAV", onclick: normalizarYExportar }), res);
}

// ---------- Subtítulos ----------
function herramientaSubtitulos() {
  const [ls, texto] = campoTexto("estudio-subs", "Subtítulos SRT o VTT", 6, "1\n00:00:01,000 --> 00:00:03,500\nHola, soy ÓMNIA.\n\n2\n00:00:04,000 --> 00:00:06,000\nFunciono en tu dispositivo.");
  const ms = el("input", { type: "number", id: "estudio-subs-ms", value: "500", step: "100" });
  const res = salida("estudio-subs-salida");
  const convertir = (formato) => {
    try {
      const subs = desplazar(leerSubtitulos(texto.value), Number(ms.value) || 0);
      const contenido = formato === "srt" ? escribirSrt(subs) : escribirVtt(subs);
      res.textContent = contenido;
      descargar(new Blob([contenido], { type: "text/plain" }), `subtitulos.${formato}`);
    } catch (e) {
      res.textContent = `Formato no válido: ${e.message}`;
    }
  };
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Subtítulos" }), ls, texto,
    el("label", { for: "estudio-subs-ms", texto: "Desplazar (milisegundos, negativo = antes)" }), ms,
    el("button", { type: "button", class: "boton", texto: "Exportar SRT", onclick: () => convertir("srt") }),
    el("button", { type: "button", class: "boton secundario", texto: "Exportar VTT", onclick: () => convertir("vtt") }), res);
}

// ---------- SQL sobre CSV ----------
function herramientaSQL() {
  const [lc, csv] = campoTexto("estudio-sql-csv", "Tabla «datos» en CSV", 5, "materia,calificacion\nRedes,9\nSistemas Operativos,8.5\nBases de Datos,9.5");
  const [lq, consulta] = campoTexto("estudio-sql", "Consulta SQL (solo lectura)", 2, "SELECT AVG(calificacion) AS promedio FROM datos;");
  const res = salida("estudio-sql-salida");
  const correr = async () => {
    res.textContent = "Consultando…";
    try {
      const r = await consultarCSV({ tablas: [{ nombre: "datos", texto: csv.value }], consulta: consulta.value });
      res.textContent = JSON.stringify(r, null, 2);
    } catch (e) {
      res.textContent = `SQL no disponible o consulta inválida: ${e.message}. Ejecuta scripts/descargar-vendor.mjs para alojar SQLite en el sitio.`;
    }
  };
  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "SQL" }), lc, csv, lq, consulta, el("button", { type: "button", class: "boton", texto: "Consultar", onclick: correr }), res);
}

export function iniciarEstudio(contenedor) {
  const herramientas = [herramientaCodigo, herramientaDocumentos, herramientaImagen, herramientaAudio, herramientaVideo, herramientaFiguras, herramientaSubtitulos, herramientaSQL];
  const rejilla = el("div", { class: "estudio" });
  for (const crear of herramientas) {
    try {
      rejilla.append(crear());
    } catch (e) {
      rejilla.append(el("p", { class: "ayuda", texto: `Una herramienta no se pudo iniciar: ${e.message}` }));
    }
  }
  contenedor.append(rejilla);
}
