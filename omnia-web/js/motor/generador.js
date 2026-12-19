// js/motor/generador.js
import { muestrear, crearAleatorio } from "./muestreo.js";

export class Generador {
  constructor(motor, tokenizador) {
    this.motor = motor;
    this.tok = tokenizador;
    this.cachePrefijo = null; // { ids, longitud }
    this.posicion = 0;
    this.historial = [];
  }

  // Reutiliza la caché KV si la nueva secuencia comparte prefijo con la anterior.
  #prefijoComun(ids) {
    let n = 0;
    while (n < ids.length && n < this.historial.length && ids[n] === this.historial[n]) n++;
    return n;
  }

  async *generar(ids, {
    maxTokens = 512,
    temperatura = 0.7,
    topP = 0.9,
    topK = 50,
    semilla = Date.now() & 0xffffffff,
    parada = ["<|fin|>"],
    cancelado = () => false,
  } = {}) {
    const limite = this.motor.config.contexto;
    if (ids.length >= limite) throw new Error("El mensaje es demasiado largo para mi contexto");
    const aleatorio = crearAleatorio(semilla);
    const idsParada = new Set(parada.map((p) => this.tok.especial(p)));
    const decodificar = this.tok.crearDecodificadorIncremental();

    let comun = this.#prefijoComun(ids);
    if (comun === ids.length) comun = ids.length - 1;
    this.historial = ids.slice(0, comun);

    let logits = null;
    for (let i = comun; i < ids.length; i++) {
      if (cancelado()) return;
      const ultimo = i === ids.length - 1;
      logits = await this.motor.paso(ids[i], i, { leer: ultimo });
      this.historial.push(ids[i]);
    }

    for (let n = 0; n < maxTokens; n++) {
      if (cancelado()) return;
      const siguiente = muestrear(logits, {
        temperatura, topP, topK, aleatorio,
        recientes: this.historial.slice(-64),
      });
      if (idsParada.has(siguiente)) return;
      const texto = decodificar(siguiente);
      if (texto) yield texto;
      const pos = this.historial.length;
      this.historial.push(siguiente);
      if (pos + 1 >= limite) return;
      logits = await this.motor.paso(siguiente, pos);
    }
  }
}
