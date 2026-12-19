// js/imagen/vocabulario.js
// Convierte la descripción que escribe la persona ("un círculo rojo a la izquierda") en los
// identificadores que entiende el generador de figuras. Es el espejo exacto de
// omnia/colab/figuras.py (Vocabulario y CargadorFiguras.ids): la lista de palabras no se
// repite aquí, se lee de modelos/imagen/vocab.json, que escribe el instalador.

export const ID_RELLENO = 0;
export const ID_INICIO = 1;

// Igual que figuras.sin_acentos: minúsculas, sin marcas diacríticas y ñ → n.
export function sinAcentos(texto) {
  return String(texto)
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Mn}/gu, "")
    .replaceAll("ñ", "n");
}

export class Vocabulario {
  constructor({ palabras, largo = 16 }) {
    if (!Array.isArray(palabras) || palabras.length < 3) throw new Error("vocab.json no trae palabras");
    if (palabras[ID_RELLENO] !== "<relleno>" || palabras[ID_INICIO] !== "<inicio>") {
      throw new Error("vocab.json incompatible: los dos primeros deben ser <relleno> e <inicio>");
    }
    this.palabras = palabras;
    this.largo = largo;
    this.ids = new Map(palabras.map((p, i) => [p, i]));
  }

  static async cargar(url = "modelos/imagen/vocab.json") {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(`No encontré el vocabulario del generador (${r.status})`);
    return new Vocabulario(await r.json());
  }

  // Palabras conocidas, en orden; las desconocidas se ignoran (igual que en Python).
  codificar(texto) {
    const limpio = Array.from(sinAcentos(texto), (c) => (/[\p{L}\p{N}]/u.test(c) ? c : " ")).join("");
    const salida = [];
    for (const p of limpio.split(/\s+/)) {
      if (p && this.ids.has(p)) salida.push(this.ids.get(p));
    }
    return salida;
  }

  // Lo que recibe el modelo: <inicio> + palabras, rellenado hasta `largo`, con su máscara.
  entrada(texto) {
    const ids = [ID_INICIO, ...this.codificar(texto).slice(0, this.largo - 1)];
    const mascara = ids.map(() => true);
    while (ids.length < this.largo) {
      ids.push(ID_RELLENO);
      mascara.push(false);
    }
    return { ids, mascara };
  }

  // Palabras de la descripción que el generador no conoce: sirve para avisar a la persona.
  desconocidas(texto) {
    const limpio = Array.from(sinAcentos(texto), (c) => (/[\p{L}\p{N}]/u.test(c) ? c : " ")).join("");
    return limpio.split(/\s+/).filter((p) => p && !this.ids.has(p));
  }
}
