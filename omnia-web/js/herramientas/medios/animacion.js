// js/herramientas/medios/animacion.js
// Motor de keyframes y easing (Partes 17 y 73.6). Lógica pura: sirve igual para dibujar
// cuadros de video en un canvas que para exportar un SVG animado.

// Curvas de easing: reciben un avance de 0 a 1 y devuelven el avance suavizado.
export const EASINGS = {
  lineal: (x) => x,
  entrada: (x) => x * x * x,
  salida: (x) => 1 - (1 - x) ** 3,
  "entrada-salida": (x) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2),
  // Se pasa un poco del destino y regresa: da sensación de rebote suave.
  rebote: (x) => {
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
  },
};

function interpolar(a, b, f) {
  if (Array.isArray(a)) return a.map((v, i) => interpolar(v, b[i], f));
  return a + (b - a) * f;
}

// keyframes: [{ t: segundos, valor: número o arreglo, easing: nombre }]. El easing de un
// keyframe controla el tramo que llega a él. Fuera del rango se mantiene el valor extremo.
export function valorEn(keyframes, t) {
  if (!keyframes?.length) throw new Error("Una pista de animación necesita al menos un keyframe.");
  const k = [...keyframes].sort((a, b) => a.t - b.t);
  if (t <= k[0].t) return k[0].valor;
  const ultimo = k[k.length - 1];
  if (t >= ultimo.t) return ultimo.valor;
  const i = k.findIndex((x) => x.t > t);
  const [desde, hasta] = [k[i - 1], k[i]];
  const curva = EASINGS[hasta.easing || "lineal"];
  if (!curva) throw new Error(`Easing desconocido: ${hasta.easing}`);
  const avance = (t - desde.t) / (hasta.t - desde.t);
  return interpolar(desde.valor, hasta.valor, curva(avance));
}

// pistas: { opacidad: [...keyframes], x: [...], escala: [...] } → { opacidad, x, escala } en t.
export function estadoEn(pistas, t) {
  return Object.fromEntries(Object.entries(pistas).map(([nombre, k]) => [nombre, valorEn(k, t)]));
}

// Plantillas de entrada y salida para títulos (Apéndice O.3). x e y van de 0 a 1 (fracción del cuadro).
export function pistasTitulo(efecto, duracion, { y = 0.82 } = {}) {
  const entra = Math.min(0.6, duracion / 4);
  const sale = Math.max(entra, duracion - Math.min(0.5, duracion / 4));
  const opacidad = [
    { t: 0, valor: 0 }, { t: entra, valor: 1, easing: "salida" },
    { t: sale, valor: 1 }, { t: duracion, valor: 0, easing: "entrada" },
  ];
  const fijo = (valor) => [{ t: 0, valor }];
  switch (efecto) {
    case "deslizar":
      return { opacidad, x: [{ t: 0, valor: 0.35 }, { t: entra, valor: 0.5, easing: "salida" }], y: fijo(y), escala: fijo(1) };
    case "escala":
      return { opacidad, x: fijo(0.5), y: fijo(y), escala: [{ t: 0, valor: 0.6 }, { t: entra, valor: 1, easing: "rebote" }] };
    case "subir":
      return { opacidad, x: fijo(0.5), y: [{ t: 0, valor: y + 0.08 }, { t: entra, valor: y, easing: "salida" }], escala: fijo(1) };
    case "aparecer":
      return { opacidad, x: fijo(0.5), y: fijo(y), escala: fijo(1) };
    default:
      throw new Error(`Efecto de título desconocido: ${efecto}`);
  }
}

const escaparXml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// SVG animado con SMIL: muestrea las pistas a `muestras` puntos por segundo y escribe
// <animate>/<animateTransform> con keyTimes. Se reproduce en cualquier navegador.
export function aSvgAnimado({ ancho, alto, fondo = "#0f1115", color = "#ffffff", texto, pistas, duracion, muestras = 20, tamano = 56 }) {
  const n = Math.max(2, Math.ceil(duracion * muestras) + 1);
  const tiempos = Array.from({ length: n }, (_, i) => (duracion * i) / (n - 1));
  const estados = tiempos.map((t) => estadoEn(pistas, t));
  const keyTimes = tiempos.map((t) => (t / duracion).toFixed(4)).join(";");
  const valores = (f) => estados.map(f).join(";");
  const dur = `${duracion}s`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${ancho}" height="${alto}" viewBox="0 0 ${ancho} ${alto}">
  <rect width="100%" height="100%" fill="${escaparXml(fondo)}"/>
  <g>
    <animateTransform attributeName="transform" type="translate" dur="${dur}" repeatCount="indefinite" keyTimes="${keyTimes}"
      values="${valores((e) => `${(e.x * ancho).toFixed(1)} ${(e.y * alto).toFixed(1)}`)}"/>
    <g>
      <animateTransform attributeName="transform" type="scale" dur="${dur}" repeatCount="indefinite" keyTimes="${keyTimes}"
        values="${valores((e) => e.escala.toFixed(3))}"/>
      <text x="0" y="0" text-anchor="middle" dominant-baseline="middle" font-family="system-ui, sans-serif" font-weight="700"
        font-size="${tamano}" fill="${escaparXml(color)}" opacity="0">${escaparXml(texto)}
        <animate attributeName="opacity" dur="${dur}" repeatCount="indefinite" keyTimes="${keyTimes}" values="${valores((e) => e.opacidad.toFixed(3))}"/>
      </text>
    </g>
  </g>
</svg>`;
}
