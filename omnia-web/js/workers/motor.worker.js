// js/workers/motor.worker.js
import { servirWorker } from "../protocolo.js";
import { LectorPesos, prepararTalla } from "../motor/pesos.js";
import { MotorWebGPU } from "../motor/webgpu.js";
import { MotorCPU } from "../motor/cpu.js";
import { Tokenizador } from "../motor/tokenizador.js";
import { Generador } from "../motor/generador.js";

let generador = null;
let tokenizador = null;
let info = null;

servirWorker({
  async iniciar({ talla, urlModelos = "../../modelos", preferirGPU = true }, ctx) {
    tokenizador = await Tokenizador.cargar(`${urlModelos}/tokenizador.json`);
    // Paso 31: la versión que se abre ya está completa y verificada; una versión nueva se baja
    // en segundo plano y solo se activa (para la próxima carga) si termina bien.
    const { version } = await prepararTalla(urlModelos, talla, {
      alProgreso: (p) => ctx.parcial({ mensaje: `Descargando el modelo (una sola vez)… ${p.porcentaje}%` }),
      alAviso: (mensaje) => ctx.parcial({ mensaje }),
    });
    const lector = await LectorPesos.abrir(talla, version);
    let motor;
    if (preferirGPU && (await MotorWebGPU.disponible())) {
      try {
        motor = new MotorWebGPU();
        await motor.iniciar(lector, { alProgreso: (p) => ctx.parcial(p) });
      } catch (e) {
        ctx.parcial({ mensaje: "La aceleración gráfica falló; uso el modo CPU." });
        motor = null;
        console.warn(e);
      }
    }
    if (!motor) {
      motor = new MotorCPU();
      await motor.iniciar(lector, { alProgreso: (p) => ctx.parcial(p) });
    }
    generador = new Generador(motor, tokenizador);
    info = { talla: lector.cabecera.version, gpu: motor instanceof MotorWebGPU, contexto: motor.config.contexto };
    return info;
  },

  async contar({ texto }) {
    return { tokens: tokenizador.codificar(texto).length };
  },

  async generar({ sistema, turnos, opciones = {} }, ctx) {
    if (!generador) throw new Error("El modelo no está listo");
    const ids = tokenizador.plantilla({ sistema, turnos });
    let texto = "";
    for await (const trozo of generador.generar(ids, { ...opciones, cancelado: ctx.cancelado })) {
      texto += trozo;
      ctx.parcial({ token: trozo });
    }
    return { texto, tokensEntrada: ids.length };
  },

  async info() {
    return info;
  },
});
