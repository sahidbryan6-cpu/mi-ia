// js/conocimiento/lagunas.js
import { poner, todos, borrar } from "../datos/almacen.js";

// Prioridad = demanda × (1 - cobertura) × urgencia, con preferencias del usuario.
export function prioridad({ vecesPedido = 1, cobertura = 0, caducada = false, temaFavorito = false }) {
  let p = Math.log2(1 + vecesPedido) * (1 - cobertura);
  if (caducada) p += 1;
  if (temaFavorito) p *= 1.5;
  return Math.round(p * 100) / 100;
}

export class ColaLagunas {
  constructor({ temasBloqueados = [] } = {}) {
    this.bloqueados = new Set(temasBloqueados.map((t) => t.toLowerCase()));
  }

  async registrar({ consulta, tema, cobertura = 0, motivo = "pregunta sin respuesta suficiente" }) {
    if (this.bloqueados.has(tema.toLowerCase())) return null;
    const existentes = await todos("cola_lagunas");
    const igual = existentes.find((l) => l.consulta.toLowerCase() === consulta.toLowerCase());
    if (igual) {
      igual.vecesPedido++;
      igual.prioridad = prioridad({ vecesPedido: igual.vecesPedido, cobertura });
      igual.actualizado = new Date().toISOString();
      await poner("cola_lagunas", igual);
      return igual;
    }
    const nueva = {
      id: crypto.randomUUID(),
      consulta,
      tema,
      motivo,
      vecesPedido: 1,
      cobertura,
      prioridad: prioridad({ cobertura }),
      intentos: 0,
      creado: new Date().toISOString(),
      actualizado: new Date().toISOString(),
    };
    await poner("cola_lagunas", nueva);
    return nueva;
  }

  async siguientes(n = 3) {
    const lista = await todos("cola_lagunas");
    return lista.filter((l) => l.intentos < 3).sort((a, b) => b.prioridad - a.prioridad).slice(0, n);
  }

  async resolver(id) {
    await borrar("cola_lagunas", id);
  }

  async fallo(laguna) {
    laguna.intentos++;
    laguna.prioridad = Math.max(0, laguna.prioridad - 0.5);
    await poner("cola_lagunas", laguna);
  }

  bloquearTema(tema) {
    this.bloqueados.add(tema.toLowerCase());
  }
}
