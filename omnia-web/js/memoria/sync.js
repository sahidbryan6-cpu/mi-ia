// js/memoria/sync.js
import { cifrarConClave, descifrarConClave, derivarClave, deBase64 } from "./cifrado.js";
import { unirConjuntos, limpiarLapidas } from "./union.js";

const ESPERA_BASE_MS = 2000;

export class Sincronizador {
  constructor({ memoria, adaptador, alEstado = () => {} }) {
    this.memoria = memoria;
    this.adaptador = adaptador;
    this.alEstado = alEstado;
    this.clave = null;
    this.sal = null;
    this.iteraciones = 600000;
    this.ocupado = false;
    this.pendiente = false;
    this.ultima = null;
  }

  async desbloquear(frase) {
    const { sobre } = await this.adaptador.descargar();
    if (sobre) {
      this.sal = deBase64(sobre.sal);
      this.iteraciones = sobre.it;
      this.clave = await derivarClave(frase, this.sal, this.iteraciones);
      await descifrarConClave(this.clave, sobre); // valida la frase
    } else {
      this.sal = crypto.getRandomValues(new Uint8Array(16));
      this.clave = await derivarClave(frase, this.sal, this.iteraciones);
    }
    return true;
  }

  programar() {
    clearTimeout(this.temporizador);
    this.temporizador = setTimeout(() => this.sincronizar(), 3000);
  }

  async sincronizar(intento = 0) {
    if (!this.clave) return { ok: false, motivo: "bloqueado" };
    if (this.ocupado) {
      this.pendiente = true;
      return { ok: false, motivo: "ocupado" };
    }
    if (!navigator.onLine) {
      this.alEstado({ estado: "sin_conexion" });
      return { ok: false, motivo: "sin_conexion" };
    }
    this.ocupado = true;
    this.alEstado({ estado: "sincronizando" });
    try {
      const { sobre, version } = await this.adaptador.descargar();
      const remotas = sobre ? (await descifrarConClave(this.clave, sobre)).lineas : [];
      const locales = await this.memoria.paraSincronizar();
      const { todas, cambiosLocales } = unirConjuntos(locales, remotas);
      if (cambiosLocales.length) await this.memoria.aplicarRemotas(cambiosLocales);
      const limpias = limpiarLapidas(todas);
      const nuevoSobre = await cifrarConClave(this.clave, { lineas: limpias, generado: new Date().toISOString() }, {
        sal: this.sal,
        iteraciones: this.iteraciones,
      });
      const r = await this.adaptador.subir(nuevoSobre, version);
      if (r.conflicto) {
        this.ocupado = false;
        if (intento >= 5) throw new Error("Demasiados conflictos seguidos; intenta más tarde.");
        await new Promise((res) => setTimeout(res, ESPERA_BASE_MS * 2 ** intento));
        return this.sincronizar(intento + 1);
      }
      this.ultima = new Date();
      this.alEstado({ estado: "sincronizado", fecha: this.ultima, lineas: limpias.filter((l) => !l.borrado).length });
      return { ok: true };
    } catch (e) {
      this.alEstado({ estado: "error", mensaje: e.message });
      return { ok: false, motivo: e.message };
    } finally {
      this.ocupado = false;
      if (this.pendiente) {
        this.pendiente = false;
        this.programar();
      }
    }
  }

  bloquear() {
    this.clave = null;
  }
}
