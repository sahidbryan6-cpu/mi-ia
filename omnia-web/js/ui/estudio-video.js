// js/ui/estudio-video.js
// Herramienta «Video y animación» del Estudio (Partes 16, 17 y 73.5–73.6): recorta y une
// clips, aplica fundidos y color, anima títulos con keyframes, quema subtítulos y exporta
// MP4 (WebCodecs + multiplexor alojado) o SVG animado. Todo en el dispositivo.
import { el, descargar, campoTexto, salida } from "./estudio-comun.js";
import { Tiempo, LineaDeTiempo, exportarMp4 } from "../herramientas/medios/video.js";
import { estadoEn, pistasTitulo, aSvgAnimado } from "../herramientas/medios/animacion.js";
import { leerSubtitulos } from "../herramientas/medios/subtitulos.js";

const RESOLUCIONES = {
  "1280x720": "Horizontal 1280 × 720",
  "854x480": "Horizontal ligera 854 × 480",
  "1080x1920": "Vertical 1080 × 1920 (historias)",
  "1080x1080": "Cuadrada 1080 × 1080",
};
const POSICIONES = { centro: 0.5, inferior: 0.8, superior: 0.18 };
const FUNDIDO_S = 0.5;
const ESPERA_BUSQUEDA_MS = 5000;

function campo(id, etiqueta, atributos) {
  return [el("label", { for: id, texto: etiqueta }), el("input", { id, ...atributos })];
}

function opciones(id, etiqueta, valores, elegido) {
  const s = el("select", { id }, ...Object.entries(valores).map(([v, t]) => el("option", { value: v, texto: t })));
  s.value = elegido;
  return [el("label", { for: id, texto: etiqueta }), s];
}

async function cargarVideo(archivo) {
  const video = document.createElement("video");
  video.muted = true;
  video.preload = "auto";
  video.playsInline = true;
  video.src = URL.createObjectURL(archivo);
  await new Promise((ok, mal) => {
    video.onloadeddata = ok;
    video.onerror = () => mal(new Error(`No pude abrir ${archivo.name}: formato no compatible con este navegador.`));
  });
  return { video, nombre: archivo.name, duracion: video.duration };
}

// Lleva el video al instante t y espera a que el cuadro esté listo para dibujarse.
function buscar(video, t) {
  if (Math.abs(video.currentTime - t) < 1e-4 && video.readyState >= 2) return Promise.resolve();
  return new Promise((ok, mal) => {
    const plazo = setTimeout(() => mal(new Error(`El video no respondió al buscar el segundo ${t.toFixed(2)}.`)), ESPERA_BUSQUEDA_MS);
    video.addEventListener("seeked", () => { clearTimeout(plazo); ok(); }, { once: true });
    video.currentTime = t;
  });
}

// Arma la línea de tiempo: los clips van uno detrás de otro. Sin clips, un lienzo de color
// de la duración pedida (para animaciones de título).
export function construirLinea({ clips, fps, ancho, alto, fundido, duracionSola }) {
  const linea = new LineaDeTiempo({ ancho, alto, fps });
  let inicio = new Tiempo(0);
  const lista = clips.length ? clips : [{ fuente: null, entrada: 0, salida: duracionSola }];
  for (const c of lista) {
    if (!(c.salida > c.entrada)) throw new Error(`El recorte de ${c.nombre || "la animación"} debe terminar después de empezar.`);
    const entrada = Tiempo.deSegundos(c.entrada, fps);
    const salidaT = Tiempo.deSegundos(c.salida, fps);
    linea.agregarClip({ fuente: c.fuente, entrada, salida: salidaT, inicio, transicion: fundido && c.fuente ? { tipo: "fundido", duracion: FUNDIDO_S } : null });
    inicio = inicio.sumar(salidaT.restar(entrada));
  }
  return linea;
}

function dibujarContenido(ctx, video, ancho, alto) {
  const escala = Math.min(ancho / video.videoWidth, alto / video.videoHeight);
  const w = video.videoWidth * escala;
  const h = video.videoHeight * escala;
  ctx.drawImage(video, (ancho - w) / 2, (alto - h) / 2, w, h);
}

function dibujarTexto(ctx, texto, { x, y, escala = 1, opacidad = 1, tamano, ancho }) {
  if (opacidad <= 0 || !texto) return;
  ctx.save();
  ctx.globalAlpha = Math.max(0, Math.min(1, opacidad));
  ctx.translate(x, y);
  ctx.scale(escala, escala);
  ctx.font = `700 ${tamano}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.shadowColor = "rgba(0,0,0,0.7)";
  ctx.shadowBlur = tamano / 6;
  ctx.fillStyle = "#ffffff";
  const lineas = texto.split("\n");
  lineas.forEach((l, i) => ctx.fillText(l, 0, (i - (lineas.length - 1) / 2) * tamano * 1.2, ancho * 0.9));
  ctx.restore();
}

function dibujarSubtitulo(ctx, texto, ancho, alto) {
  const tamano = Math.round(Math.min(ancho, alto) * 0.045);
  ctx.save();
  ctx.font = `600 ${tamano}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const lineas = texto.split("\n");
  const anchoCaja = Math.min(ancho * 0.92, Math.max(...lineas.map((l) => ctx.measureText(l).width)) + tamano);
  const altoCaja = lineas.length * tamano * 1.25 + tamano * 0.4;
  const y = alto * 0.93 - altoCaja / 2;
  ctx.fillStyle = "rgba(0,0,0,0.65)";
  ctx.fillRect((ancho - anchoCaja) / 2, y - altoCaja / 2, anchoCaja, altoCaja);
  ctx.fillStyle = "#ffffff";
  lineas.forEach((l, i) => ctx.fillText(l, ancho / 2, y + (i - (lineas.length - 1) / 2) * tamano * 1.25, ancho * 0.9));
  ctx.restore();
}

function crearDibujante({ linea, fondo, filtro, titulo, subtitulos }) {
  const { ancho, alto, fps } = linea;
  const tamanoTitulo = Math.round(Math.min(ancho, alto) * 0.08);
  return async (ctx, n, capas) => {
    const t = n / fps;
    ctx.globalAlpha = 1;
    ctx.filter = "none";
    ctx.fillStyle = fondo;
    ctx.fillRect(0, 0, ancho, alto);
    for (const capa of capas) {
      const video = capa.clip.fuente;
      if (!video) continue;
      await buscar(video, capa.tiempoFuente);
      ctx.globalAlpha = capa.opacidad;
      ctx.filter = filtro;
      dibujarContenido(ctx, video, ancho, alto);
    }
    ctx.globalAlpha = 1;
    ctx.filter = "none";
    if (titulo && t >= titulo.inicio && t < titulo.inicio + titulo.duracion) {
      const e = estadoEn(titulo.pistas, t - titulo.inicio);
      dibujarTexto(ctx, titulo.texto, { x: e.x * ancho, y: e.y * alto, escala: e.escala, opacidad: e.opacidad, tamano: tamanoTitulo, ancho });
    }
    const ms = t * 1000;
    const sub = subtitulos.find((s) => ms >= s.inicio && ms < s.fin);
    if (sub) dibujarSubtitulo(ctx, sub.texto, ancho, alto);
  };
}

async function duracionReal(blob) {
  const v = document.createElement("video");
  v.muted = true;
  v.src = URL.createObjectURL(blob);
  await new Promise((ok, mal) => { v.onloadedmetadata = ok; v.onerror = () => mal(new Error("El MP4 exportado no se pudo leer.")); });
  return { segundos: v.duration, url: v.src };
}

export function herramientaVideo() {
  const [la, archivo] = campo("estudio-video", "Abrir videos (se unen en orden)", { type: "file", accept: "video/*", multiple: "" });
  const listaClips = el("div", { class: "lista-clips", "aria-live": "polite" });
  const [ld, duracionSola] = campo("estudio-video-duracion", "Duración sin video (segundos, para animar solo el título)", { type: "number", min: "0.5", max: "60", step: "0.5", value: "4" });
  const [lfo, fondo] = campo("estudio-video-fondo", "Color de fondo", { type: "color", value: "#0f1115" });
  const [lr, resolucion] = opciones("estudio-video-resolucion", "Formato", RESOLUCIONES, "854x480");
  const [lf, fps] = opciones("estudio-video-fps", "Cuadros por segundo", { 24: "24", 30: "30", 60: "60" }, "30");
  const fundido = el("input", { type: "checkbox", id: "estudio-video-fundido" });
  const [lb, brillo] = campo("estudio-video-brillo", "Brillo (%)", { type: "range", min: "50", max: "150", value: "100" });
  const [lc, contraste] = campo("estudio-video-contraste", "Contraste (%)", { type: "range", min: "50", max: "150", value: "100" });
  const [ls, saturacion] = campo("estudio-video-saturacion", "Saturación (%)", { type: "range", min: "0", max: "200", value: "100" });
  const [lt, tituloTexto] = campo("estudio-video-titulo", "Título (opcional)", { type: "text", value: "" });
  const [le, efecto] = opciones("estudio-video-efecto", "Animación del título", { aparecer: "Aparecer", subir: "Subir", deslizar: "Deslizar", escala: "Crecer con rebote" }, "escala");
  const [lp, posicion] = opciones("estudio-video-posicion", "Posición del título", { centro: "Centro", inferior: "Abajo", superior: "Arriba" }, "centro");
  const [lti, tituloInicio] = campo("estudio-video-titulo-inicio", "El título aparece en el segundo", { type: "number", min: "0", step: "0.5", value: "0" });
  const [ltd, tituloDuracion] = campo("estudio-video-titulo-duracion", "Duración del título (s)", { type: "number", min: "0.5", step: "0.5", value: "3" });
  const [lsu, srt] = campoTexto("estudio-video-srt", "Subtítulos para quemar en el video (SRT o VTT, opcional)", 4, "");
  const res = salida("estudio-video-salida");
  const vista = el("video", { controls: "", class: "vista-video", "aria-label": "Vista previa del video exportado" });
  vista.hidden = true;

  let clips = [];
  let control = null;

  archivo.addEventListener("change", async () => {
    clips.forEach((c) => URL.revokeObjectURL(c.fuente.src));
    clips = [];
    listaClips.replaceChildren();
    try {
      for (const f of archivo.files) {
        const v = await cargarVideo(f);
        const i = clips.length;
        const entrada = el("input", { type: "number", id: `clip-${i}-entrada`, min: "0", step: "0.1", value: "0" });
        const fin = el("input", { type: "number", id: `clip-${i}-salida`, min: "0", step: "0.1", value: v.duracion.toFixed(2) });
        clips.push({ fuente: v.video, nombre: v.nombre, campoEntrada: entrada, campoSalida: fin, duracion: v.duracion });
        listaClips.append(el("fieldset", { class: "clip" },
          el("legend", { texto: `${i + 1}. ${v.nombre} (${v.duracion.toFixed(2)} s)` }),
          el("label", { for: entrada.id, texto: "Desde (s)" }), entrada,
          el("label", { for: fin.id, texto: "Hasta (s)" }), fin));
      }
      res.textContent = clips.length ? `${clips.length} video(s) listo(s). Ajusta el recorte de cada uno.` : "";
    } catch (e) {
      res.textContent = e.message;
    }
  });

  const leerOpciones = () => {
    const [ancho, alto] = resolucion.value.split("x").map(Number);
    const cps = Number(fps.value);
    const recortes = clips.map((c) => ({
      fuente: c.fuente, nombre: c.nombre,
      entrada: Math.max(0, Number(c.campoEntrada.value) || 0),
      salida: Math.min(c.duracion, Number(c.campoSalida.value) || c.duracion),
    }));
    const linea = construirLinea({ clips: recortes, fps: cps, ancho, alto, fundido: fundido.checked, duracionSola: Number(duracionSola.value) || 4 });
    const texto = tituloTexto.value.trim();
    const durTitulo = Math.max(0.5, Number(tituloDuracion.value) || 3);
    const titulo = texto ? {
      texto, inicio: Math.max(0, Number(tituloInicio.value) || 0), duracion: durTitulo,
      pistas: pistasTitulo(efecto.value, durTitulo, { y: POSICIONES[posicion.value] }),
    } : null;
    const subtitulos = srt.value.trim() ? leerSubtitulos(srt.value) : [];
    const filtro = `brightness(${brillo.value}%) contrast(${contraste.value}%) saturate(${saturacion.value}%)`;
    return { linea, titulo, subtitulos, filtro, fondo: fondo.value, ancho, alto };
  };

  const exportar = async () => {
    if (control) return;
    let o;
    try {
      o = leerOpciones();
    } catch (e) {
      res.textContent = e.message;
      return;
    }
    control = new AbortController();
    const pedido = o.linea.duracion();
    res.textContent = `Codificando ${pedido.toFixed(2)} s…`;
    try {
      const r = await exportarMp4({
        linea: o.linea,
        dibujarCuadro: crearDibujante(o),
        alProgreso: (p) => { res.textContent = `Codificando ${pedido.toFixed(2)} s… ${p} %`; },
        senal: control.signal,
      });
      const real = await duracionReal(r.blob);
      vista.src = real.url;
      vista.hidden = false;
      const diferencia = Math.abs(real.segundos - r.segundos) * o.linea.fps;
      res.textContent = `Listo: ${r.cuadros} cuadros a ${o.linea.fps} cps = ${r.segundos.toFixed(3)} s (pedido ${pedido.toFixed(3)} s). `
        + `El archivo mide ${real.segundos.toFixed(3)} s${diferencia <= 1 ? " ✓" : " ⚠ difiere más de un cuadro"}. ${(r.blob.size / 1e6).toFixed(2)} MB.`;
      descargar(r.blob, "omnia-video.mp4");
    } catch (e) {
      res.textContent = e.name === "AbortError" ? "Exportación cancelada." : `No pude exportar: ${e.message}`;
    } finally {
      control = null;
    }
  };

  const exportarSvg = () => {
    try {
      const o = leerOpciones();
      if (!o.titulo) { res.textContent = "Escribe un título para exportar la animación en SVG."; return; }
      const svg = aSvgAnimado({ ancho: o.ancho, alto: o.alto, fondo: o.fondo, texto: o.titulo.texto, pistas: o.titulo.pistas, duracion: o.titulo.duracion, tamano: Math.round(Math.min(o.ancho, o.alto) * 0.08) });
      descargar(new Blob([svg], { type: "image/svg+xml" }), "omnia-animacion.svg");
      res.textContent = `SVG animado exportado (${(svg.length / 1024).toFixed(1)} KB). Se reproduce en bucle en cualquier navegador.`;
    } catch (e) {
      res.textContent = e.message;
    }
  };

  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Video y animación" }),
    el("p", { class: "ayuda", texto: "Recorta y une videos, agrega fundidos, color, un título animado y subtítulos. Sin video, crea una animación de título." }),
    la, archivo, listaClips, ld, duracionSola, lfo, fondo, lr, resolucion, lf, fps,
    el("label", {}, fundido, " Fundido al entrar y salir de cada clip"),
    lb, brillo, lc, contraste, ls, saturacion,
    lt, tituloTexto, le, efecto, lp, posicion, lti, tituloInicio, ltd, tituloDuracion,
    lsu, srt,
    el("div", { class: "acciones-herramienta" },
      el("button", { type: "button", class: "boton", texto: "Exportar MP4", onclick: exportar }),
      el("button", { type: "button", class: "boton secundario", texto: "Exportar SVG animado", onclick: exportarSvg }),
      el("button", { type: "button", class: "boton secundario", texto: "Cancelar", onclick: () => control?.abort() })),
    res, vista);
}
