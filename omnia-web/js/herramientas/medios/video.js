// js/herramientas/medios/video.js
// Tiempos racionales (numerador/denominador) para evitar errores de redondeo.

export class Tiempo {
  constructor(num, den = 1) {
    const g = Tiempo.mcd(Math.abs(num), Math.abs(den)) || 1;
    this.num = num / g;
    this.den = den / g;
  }
  static mcd(a, b) { return b ? Tiempo.mcd(b, a % b) : a; }
  static deSegundos(s, fps = 30) { return new Tiempo(Math.round(s * fps), fps); }
  sumar(o) { return new Tiempo(this.num * o.den + o.num * this.den, this.den * o.den); }
  restar(o) { return new Tiempo(this.num * o.den - o.num * this.den, this.den * o.den); }
  aSegundos() { return this.num / this.den; }
  aMicrosegundos() { return Math.round((this.num * 1e6) / this.den); }
  cuadro(fps) { return Math.round((this.num * fps) / this.den); }
}

export class LineaDeTiempo {
  constructor({ ancho = 1280, alto = 720, fps = 30 } = {}) {
    Object.assign(this, { ancho, alto, fps });
    this.clips = [];
    this.titulos = [];
  }

  agregarClip({ fuente, entrada, salida, inicio, transicion = null }) {
    this.clips.push({ fuente, entrada, salida, inicio, transicion });
    this.clips.sort((a, b) => a.inicio.aSegundos() - b.inicio.aSegundos());
  }

  agregarTitulo({ texto, inicio, duracion, posicion = "inferior" }) {
    this.titulos.push({ texto, inicio, duracion, posicion });
  }

  duracion() {
    return this.clips.reduce((m, c) => Math.max(m, c.inicio.sumar(c.salida.restar(c.entrada)).aSegundos()), 0);
  }

  // Devuelve qué clips componen el cuadro n y con qué opacidad.
  capasEnCuadro(n) {
    const t = n / this.fps;
    const capas = [];
    for (const c of this.clips) {
      const ini = c.inicio.aSegundos();
      const fin = ini + c.salida.aSegundos() - c.entrada.aSegundos();
      if (t < ini || t >= fin) continue;
      let opacidad = 1;
      if (c.transicion?.tipo === "fundido") {
        const d = c.transicion.duracion;
        if (t < ini + d) opacidad = (t - ini) / d;
        if (t > fin - d) opacidad = Math.min(opacidad, (fin - t) / d);
      }
      capas.push({ clip: c, tiempoFuente: c.entrada.aSegundos() + (t - ini), opacidad });
    }
    return capas;
  }
}

// Codifica la línea de tiempo cuadro por cuadro con WebCodecs (H.264).
// alTrozo(trozo, meta) recibe cada trozo codificado (para multiplexar); senal permite cancelar.
export async function codificar({ linea, dibujarCuadro, alProgreso = () => {}, alTrozo = null, senal = null }) {
  if (typeof VideoEncoder === "undefined") throw new Error("Este navegador no tiene WebCodecs; prueba con otro navegador.");
  const configuracion = {
    codec: "avc1.42E01F",
    width: linea.ancho,
    height: linea.alto,
    bitrate: 4_000_000,
    framerate: linea.fps,
  };
  const soporte = await VideoEncoder.isConfigSupported(configuracion);
  if (!soporte.supported) throw new Error("El códec H.264 no está disponible para codificar aquí.");

  const trozos = [];
  let descripcion = null;
  let fallo = null;
  const codificador = new VideoEncoder({
    output: (trozo, meta) => {
      if (meta?.decoderConfig?.description) descripcion = meta.decoderConfig.description;
      if (alTrozo) return alTrozo(trozo, meta);
      const datos = new Uint8Array(trozo.byteLength);
      trozo.copyTo(datos);
      trozos.push({ datos, tiempo: trozo.timestamp, clave: trozo.type === "key" });
    },
    // Un error aquí ocurre fuera de este bucle: se guarda y se lanza en el siguiente cuadro.
    error: (e) => { fallo = e; },
  });
  codificador.configure(configuracion);

  const lienzo = new OffscreenCanvas(linea.ancho, linea.alto);
  const ctx = lienzo.getContext("2d");
  const total = cuadrosTotales(linea);
  try {
    for (let n = 0; n < total; n++) {
      if (senal?.aborted) throw new DOMException("Exportación cancelada.", "AbortError");
      if (fallo) throw fallo;
      await dibujarCuadro(ctx, n, linea.capasEnCuadro(n));
      const cuadro = new VideoFrame(lienzo, { timestamp: Math.round((n * 1e6) / linea.fps), duration: Math.round(1e6 / linea.fps) });
      codificador.encode(cuadro, { keyFrame: n % (linea.fps * 2) === 0 });
      cuadro.close();
      if (codificador.encodeQueueSize > 10) await new Promise((r) => setTimeout(r, 0));
      if (n % 15 === 0) alProgreso(Math.round((100 * n) / total));
    }
    await codificador.flush();
    if (fallo) throw fallo;
  } finally {
    if (codificador.state !== "closed") codificador.close();
  }
  alProgreso(100);
  return { trozos, descripcion, configuracion, cuadros: total };
}

// Número exacto de cuadros: la duración se cuenta en tiempo racional para no perder ni sumar
// un cuadro por redondeo (criterio del Paso 23: recorte exacto ± 1 cuadro).
export function cuadrosTotales(linea) {
  return Math.round(linea.duracion() * linea.fps);
}

// Codifica y empaqueta en MP4 con el multiplexor alojado en el sitio (vendor/mp4/).
export async function exportarMp4({ linea, dibujarCuadro, alProgreso, senal }) {
  const { Muxer, ArrayBufferTarget } = await import("../../../vendor/mp4/mp4-muxer.mjs");
  const destino = new ArrayBufferTarget();
  const muxer = new Muxer({
    target: destino,
    video: { codec: "avc", width: linea.ancho, height: linea.alto, frameRate: linea.fps },
    fastStart: "in-memory",
  });
  const r = await codificar({ linea, dibujarCuadro, alProgreso, senal, alTrozo: (trozo, meta) => muxer.addVideoChunk(trozo, meta) });
  muxer.finalize();
  return { blob: new Blob([destino.buffer], { type: "video/mp4" }), cuadros: r.cuadros, segundos: r.cuadros / linea.fps };
}
