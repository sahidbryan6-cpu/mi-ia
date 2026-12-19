// js/conocimiento/aprendizaje.js
import { investigar } from "../investigacion/investigar.js";
import { extraerAfirmaciones, afirmacionesDeEntidad, afirmacionesSinModelo } from "./extraer.js";
import { CONECTORES } from "../investigacion/conectores/indice.js";
import { poner } from "../datos/almacen.js";

export class CicloAprendizaje {
  constructor({ base, cola, cliente, generar, ajustes, alEvento = () => {} }) {
    this.base = base;
    this.cola = cola;
    this.cliente = cliente;
    this.generar = generar;
    this.ajustes = ajustes;
    this.alEvento = alEvento;
    this.activo = false;
    this.usuarioEsperando = false;
    this.presupuestoDiario = { fecha: "", consultas: 0 };
  }

  async #puedeTrabajar() {
    if (!this.activo || !this.ajustes.aprendizajeActivo) return false;
    if (this.usuarioEsperando) return false;
    if (!navigator.onLine) return false;
    if (navigator.connection?.saveData) return false;
    if (typeof navigator.getBattery === "function") {
      try {
        const b = await navigator.getBattery();
        if (!b.charging && b.level < 0.3) return false;
      } catch { /* sin información de batería */ }
    }
    const hoy = new Date().toDateString();
    if (this.presupuestoDiario.fecha !== hoy) this.presupuestoDiario = { fecha: hoy, consultas: 0 };
    return this.presupuestoDiario.consultas < (this.ajustes.consultasDiarias ?? 60);
  }

  iniciar() {
    if (this.activo) return;
    this.activo = true;
    this.#bucle();
  }

  detener() {
    this.activo = false;
  }

  async #bucle() {
    while (this.activo) {
      if (await this.#puedeTrabajar()) {
        const [laguna] = await this.cola.siguientes(1);
        if (laguna) await this.aprender(laguna);
      }
      await new Promise((r) => setTimeout(r, this.ajustes.pausaMs ?? 60000));
    }
  }

  async aprender(laguna) {
    this.alEvento({ tipo: "inicio", laguna });
    this.presupuestoDiario.consultas++;
    try {
      const inv = await investigar({ cliente: this.cliente, consulta: laguna.consulta, opciones: { leer: 2 } });
      const candidatas = [];
      for (const lectura of inv.lecturas) {
        if (!this.generar) {
          // Sin modelo cargado: extracción por reglas (definiciones citadas textualmente).
          candidatas.push(...afirmacionesSinModelo({ ...lectura, fuente: lectura.fuente }, laguna.tema));
          continue;
        }
        for (const fragmento of lectura.fragmentos.slice(0, 4)) {
          const { afirmaciones } = await extraerAfirmaciones({
            generar: this.generar,
            fragmento,
            tema: laguna.tema,
            fuente: { url: lectura.url, titulo: lectura.titulo, tipo: lectura.fuente, fecha: lectura.fecha, licencia: lectura.licencia },
          });
          candidatas.push(...afirmaciones);
        }
      }
      for (const r of inv.resultados.filter((x) => x.idEntidad).slice(0, 2)) {
        const e = await CONECTORES.datos_estructurados.entidad(this.cliente, r.idEntidad);
        if (e) candidatas.push(...afirmacionesDeEntidad(e, { url: r.url, titulo: e.etiqueta, tipo: "datos_estructurados", licencia: "CC0" }, laguna.tema));
      }
      if (!candidatas.length) {
        await this.cola.fallo(laguna);
        this.alEvento({ tipo: "sin_resultados", laguna });
        return [];
      }
      const integradas = await this.base.integrar(candidatas);
      await this.cola.resolver(laguna.id);
      await poner("diario", {
        fecha: new Date().toISOString(),
        consulta: laguna.consulta,
        tema: laguna.tema,
        nuevas: integradas.length,
        verificadas: integradas.filter((a) => a.estado === "verificada").length,
        enDisputa: integradas.filter((a) => a.estado === "en_disputa").length,
        fuentes: [...new Set(integradas.flatMap((a) => a.fuentes.map((f) => f.url)))].slice(0, 10),
      });
      this.alEvento({ tipo: "aprendido", laguna, integradas });
      return integradas;
    } catch (e) {
      await this.cola.fallo(laguna);
      this.alEvento({ tipo: "error", laguna, mensaje: e.message });
      return [];
    }
  }
}
