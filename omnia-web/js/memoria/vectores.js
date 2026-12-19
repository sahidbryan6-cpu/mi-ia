// js/memoria/vectores.js
// Mientras el modelo no exponga embeddings, se usa un vector de rasgos por hashing
// (n-gramas de caracteres). Cuando el modelo los ofrezca, se reemplaza la función.

const DIM = 512;

function normalizar(texto) {
  return texto
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9ñ\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function hash32(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function vectorHashing(texto) {
  const v = new Float32Array(DIM);
  const t = ` ${normalizar(texto)} `;
  for (let n = 3; n <= 4; n++) {
    for (let i = 0; i + n <= t.length; i++) {
      const h = hash32(t.slice(i, i + n));
      v[h % DIM] += (h & 1) ? 1 : -1;
    }
  }
  for (const palabra of t.trim().split(" ")) {
    if (palabra.length > 2) {
      const h = hash32(`p:${palabra}`);
      v[h % DIM] += (h & 1) ? 2 : -2;
    }
  }
  let norma = 0;
  for (let i = 0; i < DIM; i++) norma += v[i] * v[i];
  norma = Math.sqrt(norma) || 1;
  for (let i = 0; i < DIM; i++) v[i] /= norma;
  return v;
}

export function coseno(a, b) {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i] * b[i];
  return s;
}

export function palabras(texto) {
  const vacias = new Set(["el", "la", "los", "las", "de", "del", "y", "o", "a", "en", "que", "un", "una", "por", "para", "con", "se", "es", "mi", "me", "su", "al", "lo"]);
  return normalizar(texto).split(" ").filter((p) => p.length > 1 && !vacias.has(p));
}

// BM25 sobre una colección pequeña en memoria.
export class IndiceBM25 {
  constructor({ k1 = 1.2, b = 0.75 } = {}) {
    this.k1 = k1;
    this.b = b;
    this.docs = new Map();
    this.df = new Map();
    this.longitudTotal = 0;
  }

  agregar(id, texto) {
    this.quitar(id);
    const terminos = palabras(texto);
    const tf = new Map();
    for (const t of terminos) tf.set(t, (tf.get(t) || 0) + 1);
    for (const t of tf.keys()) this.df.set(t, (this.df.get(t) || 0) + 1);
    this.docs.set(id, { tf, largo: terminos.length });
    this.longitudTotal += terminos.length;
  }

  quitar(id) {
    const d = this.docs.get(id);
    if (!d) return;
    for (const t of d.tf.keys()) {
      const n = this.df.get(t) - 1;
      if (n <= 0) this.df.delete(t);
      else this.df.set(t, n);
    }
    this.longitudTotal -= d.largo;
    this.docs.delete(id);
  }

  buscar(consulta, limite = 10) {
    const N = this.docs.size || 1;
    const promedio = this.longitudTotal / N || 1;
    const terminos = [...new Set(palabras(consulta))];
    const puntajes = [];
    for (const [id, d] of this.docs) {
      let s = 0;
      for (const t of terminos) {
        const f = d.tf.get(t);
        if (!f) continue;
        const df = this.df.get(t) || 0;
        const idf = Math.log(1 + (N - df + 0.5) / (df + 0.5));
        s += (idf * f * (this.k1 + 1)) / (f + this.k1 * (1 - this.b + (this.b * d.largo) / promedio));
      }
      if (s > 0) puntajes.push({ id, puntaje: s });
    }
    return puntajes.sort((a, b) => b.puntaje - a.puntaje).slice(0, limite);
  }
}

// Fusión de rangos recíprocos (RRF) para combinar léxico y vectorial.
export function fusionarRangos(listas, k = 60, limite = 10) {
  const total = new Map();
  for (const lista of listas) {
    lista.forEach((r, i) => total.set(r.id, (total.get(r.id) || 0) + 1 / (k + i + 1)));
  }
  return [...total.entries()]
    .map(([id, puntaje]) => ({ id, puntaje }))
    .sort((a, b) => b.puntaje - a.puntaje)
    .slice(0, limite);
}
