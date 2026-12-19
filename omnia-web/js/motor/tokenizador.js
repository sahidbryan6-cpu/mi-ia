// js/motor/tokenizador.js
// Implementación idéntica a entrenamiento/tokenizador.py.

const ESPECIALES = [
  "<|relleno|>", "<|inicio|>", "<|fin|>", "<|sistema|>", "<|usuario|>",
  "<|asistente|>", "<|herramienta|>", "<|dato|>", "<|fin_dato|>",
  "<|llamada|>", "<|fin_llamada|>",
];

// Equivalente en JS del patrón de Python (con banderas Unicode).
const PATRON = /'(?:[sdmt]|ll|ve|re)| ?[\p{L}\p{Nl}\p{No}]+| ?\p{Nd}{1,3}| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+/gu;

const codificadorUtf8 = new TextEncoder();
const decodificadorUtf8 = new TextDecoder("utf-8", { fatal: false });

export class Tokenizador {
  constructor(datos) {
    if (JSON.stringify(datos.especiales) !== JSON.stringify(ESPECIALES)) {
      throw new Error("Tokenizador incompatible: especiales distintos");
    }
    this.version = datos.version;
    this.base = 256 + ESPECIALES.length;
    this.rango = new Map();
    datos.fusiones.forEach(([a, b], i) => this.rango.set(a * 1_000_003 + b, i));
    this.especialAId = new Map(ESPECIALES.map((t, i) => [t, 256 + i]));
    this.idAEspecial = new Map(ESPECIALES.map((t, i) => [256 + i, t]));
    this.vocab = new Array(this.base + datos.fusiones.length);
    for (let i = 0; i < 256; i++) this.vocab[i] = Uint8Array.of(i);
    datos.fusiones.forEach(([a, b], i) => {
      const x = this.vocab[a];
      const y = this.vocab[b];
      const unido = new Uint8Array(x.length + y.length);
      unido.set(x, 0);
      unido.set(y, x.length);
      this.vocab[this.base + i] = unido;
    });
    this.cache = new Map();
  }

  static async cargar(url) {
    const respuesta = await fetch(url);
    if (!respuesta.ok) throw new Error(`No se pudo cargar el tokenizador (${respuesta.status})`);
    return new Tokenizador(await respuesta.json());
  }

  get tamVocab() {
    return this.vocab.length;
  }

  #codificarFragmento(frag) {
    const enCache = this.cache.get(frag);
    if (enCache) return enCache;
    let ids = Array.from(codificadorUtf8.encode(frag));
    while (ids.length >= 2) {
      let mejor = -1;
      let mejorRango = Infinity;
      for (let k = 0; k < ids.length - 1; k++) {
        const r = this.rango.get(ids[k] * 1_000_003 + ids[k + 1]);
        if (r !== undefined && r < mejorRango) {
          mejorRango = r;
          mejor = k;
        }
      }
      if (mejor < 0) break;
      const a = ids[mejor];
      const b = ids[mejor + 1];
      const nuevo = this.base + mejorRango;
      const salida = [];
      for (let k = 0; k < ids.length; k++) {
        if (k < ids.length - 1 && ids[k] === a && ids[k + 1] === b) {
          salida.push(nuevo);
          k++;
        } else {
          salida.push(ids[k]);
        }
      }
      ids = salida;
    }
    if (this.cache.size < 100_000) this.cache.set(frag, ids);
    return ids;
  }

  // Texto del usuario o de fuentes: los especiales NO se reconocen.
  codificar(texto) {
    const salida = [];
    for (const m of texto.matchAll(PATRON)) {
      for (const id of this.#codificarFragmento(m[0])) salida.push(id);
    }
    return salida;
  }

  especial(nombre) {
    const id = this.especialAId.get(nombre);
    if (id === undefined) throw new Error(`Especial desconocido: ${nombre}`);
    return id;
  }

  esEspecial(id) {
    return this.idAEspecial.has(id);
  }

  decodificar(ids) {
    const partes = [];
    let total = 0;
    for (const id of ids) {
      if (this.idAEspecial.has(id)) continue;
      const b = this.vocab[id];
      if (!b) continue;
      partes.push(b);
      total += b.length;
    }
    const unido = new Uint8Array(total);
    let o = 0;
    for (const p of partes) {
      unido.set(p, o);
      o += p.length;
    }
    return decodificadorUtf8.decode(unido);
  }

  // Decodificación incremental para transmitir token a token sin romper
  // caracteres multibyte.
  crearDecodificadorIncremental() {
    const decodificador = new TextDecoder("utf-8", { fatal: false });
    return (id) => {
      if (this.idAEspecial.has(id)) {
        // Las marcas de llamada se emiten como texto para que el orquestador las detecte.
        const nombre = this.idAEspecial.get(id);
        return nombre === "<|llamada|>" || nombre === "<|fin_llamada|>" ? nombre : "";
      }
      const b = this.vocab[id];
      return b ? decodificador.decode(b, { stream: true }) : "";
    };
  }

  // Construye la secuencia de una conversación con los especiales en su lugar.
  plantilla({ sistema, turnos }) {
    const ids = [this.especial("<|inicio|>")];
    if (sistema) {
      ids.push(this.especial("<|sistema|>"), ...this.codificar(sistema), this.especial("<|fin|>"));
    }
    for (const t of turnos) {
      if (t.rol === "usuario") {
        ids.push(this.especial("<|usuario|>"), ...this.codificar(t.texto), this.especial("<|fin|>"));
      } else if (t.rol === "asistente") {
        ids.push(this.especial("<|asistente|>"), ...this.codificar(t.texto), this.especial("<|fin|>"));
      } else if (t.rol === "herramienta") {
        ids.push(
          this.especial("<|herramienta|>"),
          this.especial("<|dato|>"),
          ...this.codificar(t.texto),
          this.especial("<|fin_dato|>"),
          this.especial("<|fin|>"),
        );
      }
    }
    ids.push(this.especial("<|asistente|>"));
    return ids;
  }
}
