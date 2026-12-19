// js/imagen/cpu/ops.js
// Operaciones de imagen en CPU. Lote 1. Acumuladores en doble precisión.

export function tensor(c, h, w, datos = null) {
  return { c, h, w, d: datos ?? new Float32Array(c * h * w) };
}

export function conv2d(x, peso, sesgo, { paso = 1, relleno = 0 } = {}) {
  const [cout, cin, kh, kw] = peso.forma;
  if (cin !== x.c) throw new Error(`conv2d: se esperaban ${cin} canales y llegaron ${x.c}`);
  const ho = Math.floor((x.h + 2 * relleno - kh) / paso) + 1;
  const wo = Math.floor((x.w + 2 * relleno - kw) / paso) + 1;
  const y = tensor(cout, ho, wo);
  const W = peso.datos;
  for (let o = 0; o < cout; o++) {
    const b = sesgo ? sesgo.datos[o] : 0;
    for (let i = 0; i < ho; i++) {
      for (let j = 0; j < wo; j++) {
        let s = b;
        for (let ci = 0; ci < cin; ci++) {
          const baseW = ((o * cin + ci) * kh) * kw;
          const baseX = ci * x.h * x.w;
          for (let a = 0; a < kh; a++) {
            const yy = i * paso - relleno + a;
            if (yy < 0 || yy >= x.h) continue;
            for (let bb = 0; bb < kw; bb++) {
              const xx = j * paso - relleno + bb;
              if (xx < 0 || xx >= x.w) continue;
              s += W[baseW + a * kw + bb] * x.d[baseX + yy * x.w + xx];
            }
          }
        }
        y.d[(o * ho + i) * wo + j] = s;
      }
    }
  }
  return y;
}

export function groupNorm(x, grupos, peso, sesgo, eps = 1e-5) {
  const y = tensor(x.c, x.h, x.w);
  const porGrupo = x.c / grupos;
  const area = x.h * x.w;
  for (let g = 0; g < grupos; g++) {
    let suma = 0;
    let suma2 = 0;
    const ini = g * porGrupo * area;
    const fin = (g + 1) * porGrupo * area;
    for (let i = ini; i < fin; i++) {
      suma += x.d[i];
      suma2 += x.d[i] * x.d[i];
    }
    const n = fin - ini;
    const media = suma / n;
    const varianza = suma2 / n - media * media;
    const inv = 1 / Math.sqrt(varianza + eps);
    for (let c = g * porGrupo; c < (g + 1) * porGrupo; c++) {
      const a = peso.datos[c] * inv;
      const b = sesgo.datos[c] - media * a;
      for (let k = 0; k < area; k++) y.d[c * area + k] = x.d[c * area + k] * a + b;
    }
  }
  return y;
}

export function silu(x) {
  const y = { ...x, d: new Float32Array(x.d.length) };
  for (let i = 0; i < x.d.length; i++) y.d[i] = x.d[i] / (1 + Math.exp(-x.d[i]));
  return y;
}

export function sumar(a, b) {
  const y = { ...a, d: new Float32Array(a.d.length) };
  for (let i = 0; i < a.d.length; i++) y.d[i] = a.d[i] + b.d[i];
  return y;
}

export function sumarPorCanal(x, v) {
  const y = tensor(x.c, x.h, x.w);
  const area = x.h * x.w;
  for (let c = 0; c < x.c; c++) for (let k = 0; k < area; k++) y.d[c * area + k] = x.d[c * area + k] + v[c];
  return y;
}

export function subir2x(x) {
  const y = tensor(x.c, x.h * 2, x.w * 2);
  for (let c = 0; c < x.c; c++) {
    for (let i = 0; i < y.h; i++) {
      for (let j = 0; j < y.w; j++) {
        y.d[(c * y.h + i) * y.w + j] = x.d[(c * x.h + (i >> 1)) * x.w + (j >> 1)];
      }
    }
  }
  return y;
}

export function concatCanales(a, b) {
  const y = tensor(a.c + b.c, a.h, a.w);
  y.d.set(a.d, 0);
  y.d.set(b.d, a.d.length);
  return y;
}

// Secuencias: { n, dim, d } con fila por posición.
export function lineal(x, peso, sesgo) {
  const [salida, entrada] = peso.forma;
  if (entrada !== x.dim) throw new Error(`lineal: ${entrada} ≠ ${x.dim}`);
  const y = { n: x.n, dim: salida, d: new Float32Array(x.n * salida) };
  for (let p = 0; p < x.n; p++) {
    for (let o = 0; o < salida; o++) {
      let s = sesgo ? sesgo.datos[o] : 0;
      const base = o * entrada;
      for (let i = 0; i < entrada; i++) s += peso.datos[base + i] * x.d[p * entrada + i];
      y.d[p * salida + o] = s;
    }
  }
  return y;
}

export function vector(v) {
  return { n: 1, dim: v.length, d: Float32Array.from(v) };
}

export function layerNorm(x, peso, sesgo, eps = 1e-5) {
  const y = { ...x, d: new Float32Array(x.d.length) };
  for (let p = 0; p < x.n; p++) {
    let s = 0;
    let s2 = 0;
    for (let i = 0; i < x.dim; i++) {
      const v = x.d[p * x.dim + i];
      s += v;
      s2 += v * v;
    }
    const media = s / x.dim;
    const inv = 1 / Math.sqrt(s2 / x.dim - media * media + eps);
    for (let i = 0; i < x.dim; i++) {
      y.d[p * x.dim + i] = (x.d[p * x.dim + i] - media) * inv * peso.datos[i] + sesgo.datos[i];
    }
  }
  return y;
}

export function gelu(x) {
  const y = { ...x, d: new Float32Array(x.d.length) };
  const k = Math.sqrt(2 / Math.PI);
  for (let i = 0; i < x.d.length; i++) {
    const v = x.d[i];
    y.d[i] = 0.5 * v * (1 + Math.tanh(k * (v + 0.044715 * v * v * v)));
  }
  return y;
}

export function siluSecuencia(x) {
  const y = { ...x, d: new Float32Array(x.d.length) };
  for (let i = 0; i < x.d.length; i++) y.d[i] = x.d[i] / (1 + Math.exp(-x.d[i]));
  return y;
}

export function sumarSecuencias(a, b) {
  const y = { ...a, d: new Float32Array(a.d.length) };
  for (let i = 0; i < a.d.length; i++) y.d[i] = a.d[i] + b.d[i];
  return y;
}

// q: (Lq, C), k y v: (Lk, C). mascara: arreglo de booleanos de largo Lk o null.
export function atencion(q, k, v, cabezas, mascara = null) {
  const C = q.dim;
  const d = C / cabezas;
  const y = { n: q.n, dim: C, d: new Float32Array(q.n * C) };
  const escala = 1 / Math.sqrt(d);
  const pesos = new Float64Array(k.n);
  for (let h = 0; h < cabezas; h++) {
    for (let i = 0; i < q.n; i++) {
      let maximo = -Infinity;
      for (let j = 0; j < k.n; j++) {
        if (mascara && !mascara[j]) { pesos[j] = -Infinity; continue; }
        let s = 0;
        for (let t = 0; t < d; t++) s += q.d[i * C + h * d + t] * k.d[j * C + h * d + t];
        pesos[j] = s * escala;
        if (pesos[j] > maximo) maximo = pesos[j];
      }
      let suma = 0;
      for (let j = 0; j < k.n; j++) {
        pesos[j] = pesos[j] === -Infinity ? 0 : Math.exp(pesos[j] - maximo);
        suma += pesos[j];
      }
      for (let t = 0; t < d; t++) {
        let acc = 0;
        for (let j = 0; j < k.n; j++) acc += pesos[j] * v.d[j * C + h * d + t];
        y.d[i * C + h * d + t] = acc / suma;
      }
    }
  }
  return y;
}

// Imagen (C, H, W) ↔ secuencia (H·W, C)
export function aSecuencia(x) {
  const n = x.h * x.w;
  const y = { n, dim: x.c, d: new Float32Array(n * x.c) };
  for (let c = 0; c < x.c; c++) for (let p = 0; p < n; p++) y.d[p * x.c + c] = x.d[c * n + p];
  return y;
}

export function aImagen(s, h, w) {
  const y = tensor(s.dim, h, w);
  const n = h * w;
  for (let c = 0; c < s.dim; c++) for (let p = 0; p < n; p++) y.d[c * n + p] = s.d[p * s.dim + c];
  return y;
}

export function embeddingTiempo(t, dim) {
  const mitad = dim / 2;
  const salida = new Float32Array(dim);
  for (let i = 0; i < mitad; i++) {
    const f = Math.exp((-Math.log(10000) * i) / mitad);
    const a = t * 1000 * f;
    salida[i] = Math.cos(a);
    salida[mitad + i] = Math.sin(a);
  }
  return salida;
}
