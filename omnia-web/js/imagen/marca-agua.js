// js/imagen/marca-agua.js
// Marca de agua invisible por espectro ensanchado en la DCT 8×8 de la luminancia.
// Funciona con objetos { width, height, data: Uint8ClampedArray RGBA } (ImageData).

const N = 8;
const ZIGZAG = [
  0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5,
  12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
  35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
  58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63,
];
const POSICIONES = ZIGZAG.slice(6, 18);
const BITS = 32;
const BITS_SINCRONIA = 24;
export const UMBRAL_Z = 5;

// Matriz DCT-II ortonormal.
const C = new Float64Array(N * N);
for (let k = 0; k < N; k++) {
  for (let n = 0; n < N; n++) {
    const a = k === 0 ? Math.sqrt(1 / N) : Math.sqrt(2 / N);
    C[k * N + n] = a * Math.cos(((2 * n + 1) * k * Math.PI) / (2 * N));
  }
}

function dct2(bloque, salida) {
  const tmp = new Float64Array(64);
  for (let k = 0; k < N; k++) {
    for (let x = 0; x < N; x++) {
      let s = 0;
      for (let n = 0; n < N; n++) s += C[k * N + n] * bloque[n * N + x];
      tmp[k * N + x] = s;
    }
  }
  for (let k = 0; k < N; k++) {
    for (let l = 0; l < N; l++) {
      let s = 0;
      for (let n = 0; n < N; n++) s += tmp[k * N + n] * C[l * N + n];
      salida[k * N + l] = s;
    }
  }
}

function idct2(coef, salida) {
  const tmp = new Float64Array(64);
  for (let n = 0; n < N; n++) {
    for (let l = 0; l < N; l++) {
      let s = 0;
      for (let k = 0; k < N; k++) s += C[k * N + n] * coef[k * N + l];
      tmp[n * N + l] = s;
    }
  }
  for (let n = 0; n < N; n++) {
    for (let m = 0; m < N; m++) {
      let s = 0;
      for (let l = 0; l < N; l++) s += tmp[n * N + l] * C[l * N + m];
      salida[n * N + m] = s;
    }
  }
}

export function hashTexto(texto) {
  let h = 2166136261;
  for (let i = 0; i < texto.length; i++) {
    h ^= texto.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function mulberry32(semilla) {
  let a = semilla >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function patronDeBloque(claveHash, indice) {
  const r = mulberry32((claveHash ^ Math.imul(indice + 1, 0x9e3779b1)) >>> 0);
  return POSICIONES.map(() => (r() < 0.5 ? -1 : 1));
}

function asignacionDeBits(claveHash, totalBloques) {
  const orden = Array.from({ length: totalBloques }, (_, i) => i);
  const r = mulberry32(claveHash ^ 0xa5a5a5a5);
  for (let i = orden.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [orden[i], orden[j]] = [orden[j], orden[i]];
  }
  const bitDe = new Int32Array(totalBloques);
  orden.forEach((bloque, posicion) => { bitDe[bloque] = posicion % BITS; });
  return bitDe;
}

export function sincroniaDeClave(claveHash) {
  const r = mulberry32(claveHash ^ 0x5bd1e995);
  return Array.from({ length: BITS_SINCRONIA }, () => (r() < 0.5 ? 0 : 1));
}

export const CARGA = { generada: 0b00000001, editada: 0b00000010 };

export function construirMensaje(claveHash, carga) {
  const bits = sincroniaDeClave(claveHash);
  for (let i = 7; i >= 0; i--) bits.push((carga >> i) & 1);
  return bits;
}

function luminancia(data, i) {
  return 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
}

export function insertarMarca(imagen, { clave, carga, alfa = 3 }) {
  const { width, height } = imagen;
  const data = new Uint8ClampedArray(imagen.data);
  const bx = Math.floor(width / N);
  const by = Math.floor(height / N);
  const total = bx * by;
  if (total < BITS * 4) throw new Error("Imagen demasiado pequeña para la marca de agua");
  const claveHash = hashTexto(clave);
  const mensaje = construirMensaje(claveHash, carga);
  const bitDe = asignacionDeBits(claveHash, total);
  const bloque = new Float64Array(64);
  const coef = new Float64Array(64);
  const delta = new Float64Array(64);
  for (let b = 0; b < total; b++) {
    const ox = (b % bx) * N;
    const oy = Math.floor(b / bx) * N;
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) {
        bloque[y * N + x] = luminancia(data, ((oy + y) * width + ox + x) * 4);
      }
    }
    dct2(bloque, coef);
    const signo = mensaje[bitDe[b]] ? 1 : -1;
    const patron = patronDeBloque(claveHash, b);
    coef.fill(0);
    POSICIONES.forEach((p, k) => { coef[p] = alfa * signo * patron[k]; });
    idct2(coef, delta);
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) {
        const i = ((oy + y) * width + ox + x) * 4;
        const d = delta[y * N + x];
        data[i] = data[i] + d;
        data[i + 1] = data[i + 1] + d;
        data[i + 2] = data[i + 2] + d;
      }
    }
  }
  return { width, height, data };
}

export function correlaciones(imagen, clave) {
  const { width, height, data } = imagen;
  const bx = Math.floor(width / N);
  const by = Math.floor(height / N);
  const total = bx * by;
  const claveHash = hashTexto(clave);
  const bitDe = asignacionDeBits(claveHash, total);
  const bloque = new Float64Array(64);
  const coef = new Float64Array(64);
  const corr = new Float64Array(total);
  for (let b = 0; b < total; b++) {
    const ox = (b % bx) * N;
    const oy = Math.floor(b / bx) * N;
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) {
        bloque[y * N + x] = luminancia(data, ((oy + y) * width + ox + x) * 4);
      }
    }
    dct2(bloque, coef);
    const patron = patronDeBloque(claveHash, b);
    let s = 0;
    POSICIONES.forEach((p, k) => { s += coef[p] * patron[k]; });
    corr[b] = s;
  }
  return { corr, bitDe, claveHash };
}

export function detectarMarca(imagen, { clave }) {
  const { corr, bitDe, claveHash } = correlaciones(imagen, clave);
  const sincronia = sincroniaDeClave(claveHash);
  let num = 0;
  let den = 0;
  const sumaPorBit = new Float64Array(BITS);
  for (let b = 0; b < corr.length; b++) {
    const bit = bitDe[b];
    sumaPorBit[bit] += corr[b];
    if (bit < BITS_SINCRONIA) {
      const s = sincronia[bit] ? 1 : -1;
      num += s * corr[b];
      den += corr[b] * corr[b];
    }
  }
  const z = den > 0 ? num / Math.sqrt(den) : 0;
  let carga = 0;
  for (let i = 0; i < 8; i++) carga = (carga << 1) | (sumaPorBit[BITS_SINCRONIA + i] > 0 ? 1 : 0);
  const presente = z >= UMBRAL_Z;
  return {
    presente,
    z: Math.round(z * 100) / 100,
    carga: presente ? carga : null,
    tipo: presente ? ((carga & CARGA.editada) ? "editada" : (carga & CARGA.generada) ? "generada" : "desconocido") : null,
  };
}

export function psnr(a, b) {
  let se = 0;
  let n = 0;
  for (let i = 0; i < a.data.length; i += 4) {
    for (let c = 0; c < 3; c++) {
      const d = a.data[i + c] - b.data[i + c];
      se += d * d;
      n++;
    }
  }
  const mse = se / n;
  return mse === 0 ? Infinity : 10 * Math.log10((255 * 255) / mse);
}

// Simulación de compresión tipo JPEG sobre la luminancia (para pruebas sin códec):
// cuantiza los coeficientes DCT con la tabla estándar escalada por calidad.
const TABLA_LUMA = [
  16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55,
  14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
  18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
  49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99,
];

export function simularJPEG(imagen, calidad = 85) {
  const escala = calidad < 50 ? 5000 / calidad : 200 - 2 * calidad;
  const q = TABLA_LUMA.map((v) => Math.max(1, Math.floor((v * escala + 50) / 100)));
  const { width, height } = imagen;
  const data = new Uint8ClampedArray(imagen.data);
  const bx = Math.floor(width / N);
  const by = Math.floor(height / N);
  const bloque = new Float64Array(64);
  const coef = new Float64Array(64);
  const rec = new Float64Array(64);
  for (let b = 0; b < bx * by; b++) {
    const ox = (b % bx) * N;
    const oy = Math.floor(b / bx) * N;
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) bloque[y * N + x] = luminancia(data, ((oy + y) * width + ox + x) * 4) - 128;
    }
    dct2(bloque, coef);
    // La DCT de JPEG, (1/4)·C(u)·C(v)·ΣΣ, coincide con la DCT ortonormal 8×8,
    // así que la tabla se aplica directamente.
    for (let k = 0; k < 64; k++) {
      coef[k] = Math.round(coef[k] / q[k]) * q[k];
    }
    idct2(coef, rec);
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) {
        const i = ((oy + y) * width + ox + x) * 4;
        const original = luminancia(data, i);
        const d = rec[y * N + x] + 128 - original;
        data[i] += d;
        data[i + 1] += d;
        data[i + 2] += d;
      }
    }
  }
  return { width, height, data };
}
