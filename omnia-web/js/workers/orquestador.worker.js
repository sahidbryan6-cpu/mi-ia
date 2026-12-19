// js/workers/orquestador.worker.js
import { servirWorker, CanalWorker } from "../protocolo.js";
import { clasificar, necesitaInvestigar } from "../orquestador/clasificar.js";
import { seccionesPara, presupuesto, armarSistema, recortarATokens, recortarHistorial } from "../orquestador/contexto.js";
import { Memoria } from "../memoria/memoria.js";
import { redactarParaConsulta } from "../memoria/reglas.js";
import { BaseConocimiento } from "../conocimiento/base.js";
import { ColaLagunas } from "../conocimiento/lagunas.js";
import { CicloAprendizaje } from "../conocimiento/aprendizaje.js";
import { ClienteFuentes } from "../investigacion/cliente.js";
import { investigar, seleccionarEvidencia } from "../investigacion/investigar.js";
import * as almacen from "../datos/almacen.js";
import { envolverComoDato } from "../seguridad/inyeccion.js";
import { ejecutarJS } from "../herramientas/codigo-js.js";
import { leerAdjunto } from "../herramientas/archivos/adjuntos.js";
import { cargarIndice, elegirSkills, cargarSkill } from "../skills/cargador.js";
import { construirAutoconocimiento } from "../autoconocimiento.js";
import { leerInstalado, decidirModo, elegirRespuesta } from "../seleccion-modelo.js";
import {
  extraerRecuerdo, extraerOlvido, responderAutoconocimiento, respuestaExtractiva, consultaParaBuscar,
  terminosClave, relevancia,
} from "../orquestador/respuestas.js";

const estado = {
  motor: null,
  memoria: new Memoria(),
  base: new BaseConocimiento(),
  cola: new ColaLagunas(),
  cliente: null,
  ciclo: null,
  historial: [],
  prompts: { nucleo: "", secciones: {} },
  ajustes: { usarMemoria: true, guardarMemoria: true, aprendizajeActivo: true, consultasDiarias: 60 },
  info: null,
  dispositivo: null,
  skills: [],
};

const hayModelo = () => Boolean(estado.motor) && !estado.info?.sinModelo;

async function cargarPrompts() {
  const indice = await (await fetch("../../prompts/indice.json")).json();
  estado.prompts.nucleo = await (await fetch(`../../prompts/${indice.nucleo}`)).text();
  for (const s of indice.secciones) {
    estado.prompts.secciones[s.nombre] = await (await fetch(`../../prompts/${s.archivo}`)).text();
  }
}

function generarConModelo(peticion, opciones = {}) {
  return new Promise((resolver, rechazar) => {
    const s = estado.motor.solicitar("generar", { ...peticion, opciones }, { tiempoMaximoMs: 5 * 60 * 1000 });
    s.promesa.then((r) => resolver(r.texto), rechazar);
  });
}

function fuentesDe(evidencia, conocimiento) {
  const lista = [];
  for (const e of evidencia) lista.push({ titulo: e.titulo, url: e.url, fecha: e.fecha });
  for (const a of conocimiento) for (const f of a.fuentes.slice(0, 1)) lista.push({ titulo: f.titulo || f.url, url: f.url, fecha: f.fecha });
  return lista.filter((f, i) => f.url && lista.findIndex((x) => x.url === f.url) === i).slice(0, 8);
}

// La talla pedida solo si existe en modelos/manifiesto.json; si no, la mayor disponible
// que no la supere (un equipo con GPU puede pedir "pequeno" cuando solo hay "diminuto").
const ORDEN_TALLAS = ["diminuto", "pequeno", "mediano"];
// Un modelo con pérdida de validación mayor que esta todavía escribe sin sentido: responder
// con él sería peor que el modo básico con citas. Solo se usa si la persona lo pide en Ajustes.
// Si existe modelos/instalado.json (lo escribe instalar_modelo.py tras verificar el motor contra
// PyTorch), esa es la única fuente de verdad: decidirModo() de seleccion-modelo.js.
const PERDIDA_MAXIMA_UTIL = 3.5;

function errorEnEntrenamiento(mensaje) {
  const e = new Error(mensaje);
  e.enEntrenamiento = true;
  return e;
}

async function elegirTalla(preferida, { experimental = false } = {}) {
  const r = await fetch("../../modelos/manifiesto.json", { cache: "no-cache" });
  if (!r.ok) throw new Error("Todavía no hay un modelo entrenado publicado (falta modelos/manifiesto.json).");
  const tallas = (await r.json()).tallas || {};
  const disponibles = Object.keys(tallas);
  if (!disponibles.length) throw new Error("El manifiesto no lista ninguna talla.");
  const tope = ORDEN_TALLAS.indexOf(preferida);
  const menores = disponibles.filter((t) => ORDEN_TALLAS.indexOf(t) <= tope).sort((a, b) => ORDEN_TALLAS.indexOf(b) - ORDEN_TALLAS.indexOf(a));
  const talla = disponibles.includes(preferida) ? preferida : menores[0] || disponibles[0];
  const instalado = await leerInstalado(new URL("../../modelos/instalado.json", import.meta.url).href);
  if (instalado) {
    const decision = decidirModo(instalado, { umbral: PERDIDA_MAXIMA_UTIL });
    console.info("[ÓMNIA] modelo:", decision.modo, "-", decision.motivo);
    if (decision.modo !== "propio" && !experimental) throw errorEnEntrenamiento(decision.motivo);
    return instalado.lenguaje?.talla || talla;
  }
  const perdida = tallas[talla]?.perdida_validacion;
  if (!experimental && typeof perdida === "number" && perdida > PERDIDA_MAXIMA_UTIL) {
    throw errorEnEntrenamiento(`El modelo ${tallas[talla].version} sigue en entrenamiento (pérdida de validación ${perdida}; útil desde ${PERDIDA_MAXIMA_UTIL}).`);
  }
  return talla;
}

async function registroPropio() {
  return construirAutoconocimiento({
    info: estado.info,
    dispositivo: estado.dispositivo || {},
    resumen: estado.base.resumen(),
    calibracion: null,
    cola: await estado.cola.siguientes(5),
    ajustes: estado.ajustes,
  });
}

async function respuestaDirecta(texto, tipos) {
  if (tipos.includes("memoria_guardar")) {
    const r = extraerRecuerdo(texto);
    if (r) {
      if (!estado.ajustes.guardarMemoria) return { texto: "La memoria está en pausa: no guardé nada. Puedes activarla en la pestaña Memoria." };
      const res = await estado.memoria.guardar(r);
      return { texto: res.guardado ? `Listo, lo recordaré (${r.ruta}): «${r.texto}».` : res.mensaje };
    }
  }
  if (tipos.includes("memoria_olvidar")) {
    const que = extraerOlvido(texto);
    if (que && /^(todo|todo lo que sabes de m[íi])$/iu.test(que)) {
      await estado.memoria.olvidarTodo();
      return { texto: "Borré toda tu memoria de este dispositivo." };
    }
    if (que) {
      const [linea] = await estado.memoria.buscar(que, 1);
      if (!linea) return { texto: "No encontré nada parecido en tu memoria." };
      await estado.memoria.olvidar(linea.id);
      return { texto: `Olvidé: «${linea.texto}».` };
    }
  }
  if (tipos.includes("sobre_usuario") && /qu[ée] sabes de m[íi]/iu.test(texto)) {
    const datos = await estado.memoria.exportar();
    const lineas = Object.entries(datos.documentos).flatMap(([ruta, ls]) => ls.map((l) => `- ${l.texto} (${ruta})`));
    return { texto: lineas.length ? `Esto es lo que recuerdo de ti:\n${lineas.join("\n")}` : "Todavía no sé nada de ti. Dime «recuerda que…» y lo guardo solo en este dispositivo." };
  }
  if (tipos.includes("autoconocimiento")) {
    const [diario, lagunas] = await Promise.all([almacen.todos("diario"), estado.cola.siguientes(10)]);
    return {
      texto: responderAutoconocimiento(texto, {
        diario: diario.slice(-50).reverse(), lagunas, resumen: estado.base.resumen(), info: estado.info, ajustes: estado.ajustes,
      }),
    };
  }
  return null;
}

servirWorker({
  async iniciar({ dispositivo }, ctx) {
    await cargarPrompts();
    const ajustesGuardados = await almacen.obtener("ajustes", "preferencias_omnia");
    if (ajustesGuardados) Object.assign(estado.ajustes, ajustesGuardados.valor);
    estado.cliente = new ClienteFuentes({ almacen, proxy: estado.ajustes.proxy || null });
    ctx.parcial({ mensaje: "Cargando memoria y conocimiento…" });
    await estado.memoria.cargar();
    await estado.base.cargar();
    try {
      const nuevas = await estado.base.sincronizarPublico("../../conocimiento");
      if (nuevas) ctx.parcial({ mensaje: `Conocimiento público actualizado (+${nuevas}).` });
    } catch { /* sin conexión: se usa lo local */ }

    estado.dispositivo = dispositivo;
    estado.skills = await cargarIndice().catch(() => []);
    try {
      const talla = await elegirTalla(estado.ajustes.talla || dispositivo.tallaRecomendada, { experimental: Boolean(estado.ajustes.modeloExperimental) });
      estado.motor = new CanalWorker(new URL("./motor.worker.js", import.meta.url), "motor");
      const s = estado.motor.solicitar("iniciar", { talla }, {
        alParcial: (p) => ctx.parcial(p),
        tiempoMaximoMs: 30 * 60 * 1000,
      });
      estado.info = await s.promesa;
    } catch (e) {
      // Sin modelo (aún no entrenado o no cabe): modo básico con búsqueda, verificación y citas.
      estado.motor?.terminar?.();
      estado.motor = null;
      estado.info = { talla: "sin modelo", contexto: 4096, gpu: false, sinModelo: true, enEntrenamiento: Boolean(e?.enEntrenamiento), motivo: String(e?.message || e) };
      ctx.parcial({ mensaje: "Modo básico: busco en fuentes abiertas, verifico y cito." });
    }

    estado.ciclo = new CicloAprendizaje({
      base: estado.base,
      cola: estado.cola,
      cliente: estado.cliente,
      generar: hayModelo() ? generarConModelo : null,
      ajustes: estado.ajustes,
    });
    if (estado.ajustes.aprendizajeActivo) estado.ciclo.iniciar();
    return estado.info;
  },

  async mensaje({ texto, archivos = [] }, ctx) {
    estado.ciclo && (estado.ciclo.usuarioEsperando = true);
    try {
      const tipos = clasificar(texto, { adjuntos: archivos });
      const pres = presupuesto(estado.info?.contexto ?? 4096);

      // 0. Comandos exactos: memoria y autoconocimiento se responden con datos reales.
      const directa = await respuestaDirecta(texto, tipos);
      if (directa) {
        estado.historial.push({ rol: "usuario", texto }, { rol: "asistente", texto: directa.texto });
        return { fuentes: [], ...directa };
      }

      // 1. Memoria
      let memoriaTexto = "";
      if (estado.ajustes.usarMemoria && !tipos.includes("saludo")) {
        ctx.parcial({ paso: "memoria" });
        const recuerdos = await estado.memoria.buscar(texto, 6);
        memoriaTexto = recuerdos.map((r) => `- ${r.ruta}: ${r.texto}`).join("\n");
      }

      // 2. Conocimiento propio
      ctx.parcial({ paso: "conocimiento" });
      // Solo lo que de verdad trata del tema: al menos la mitad de las palabras clave.
      const clave = terminosClave(texto);
      const conocimiento = estado.base.recuperar(texto, { limite: 8 })
        .filter((a) => clave.length && relevancia(clave, `${a.texto} ${(a.entidades || []).join(" ")}`) >= 0.5);
      const cobertura = Math.min(1, conocimiento.filter((a) => a.vigente && a.estado === "verificada").length / 3);

      // 3. Investigación en vivo si hace falta
      let evidencia = [];
      let lecturas = [];
      if (necesitaInvestigar(tipos, cobertura) && navigator.onLine) {
        const consulta = consultaParaBuscar(redactarParaConsulta(texto));
        const inv = await investigar({ cliente: estado.cliente, consulta, alPaso: (p) => ctx.parcial(p) });
        evidencia = seleccionarEvidencia(inv, consulta, pres.evidencia * 3);
        lecturas = inv.lecturas;
        if (!evidencia.length) await estado.cola.registrar({ consulta, tema: inv.tipo, cobertura });
      } else if (cobertura < 0.3 && tipos.includes("factual")) {
        await estado.cola.registrar({ consulta: redactarParaConsulta(texto), tema: "general", cobertura });
      }

      // 4. Cálculos deterministas
      const resultadosHerramientas = [];
      if (tipos.includes("calculo")) {
        ctx.parcial({ paso: "calculando" });
        const expresion = (texto.match(/[\d\s.+\-*/^%()]{3,}/) || [""])[0].replace(/\^/g, "**").trim();
        if (expresion && /^[\d\s.+\-*/%()*]+$/.test(expresion)) {
          const r = await ejecutarJS(`return (${expresion});`, { tiempoMaximoMs: 2000 });
          resultadosHerramientas.push(envolverComoDato(`${expresion} = ${r.valor}`, { fuente: "calculadora" }));
        }
      }

      // 4a. Archivos adjuntos: se leen en el dispositivo y entran como DATO.
      const lecturasArchivos = [];
      for (const a of archivos) {
        ctx.parcial({ paso: "leyendo" });
        const l = await leerAdjunto(a);
        lecturasArchivos.push(l);
        resultadosHerramientas.push(envolverComoDato(`ARCHIVO ${l.nombre} (${l.tipo}):\n${l.texto}`, { fuente: l.nombre }));
      }

      // 4b. Skills: instrucciones por tipo de tarea, cargadas bajo demanda.
      const skillsUsadas = elegirSkills(estado.skills, texto, tipos);
      let textoSkills = "";
      for (const sk of skillsUsadas) {
        try {
          textoSkills += `\n\n[SKILL ${sk.nombre}]\n${await cargarSkill(sk)}`;
        } catch { /* una skill que no carga no detiene la respuesta */ }
      }
      if (skillsUsadas.length) ctx.parcial({ paso: "skills", skills: skillsUsadas.map((x) => x.nombre) });

      // 4c. Sin modelo: respuesta extractiva con citas (nunca inventa).
      const recuerdosBasico = memoriaTexto && tipos.includes("sobre_usuario") ? await estado.memoria.buscar(texto, 4) : [];
      const respuestaBasica = () => respuestaExtractiva({
        texto, tipos, conocimiento: conocimiento.filter((a) => a.vigente), evidencia, lecturas,
        memoria: recuerdosBasico, resultados: resultadosHerramientas,
      });
      if (!hayModelo()) {
        const salida = respuestaBasica();
        if (!salida.fuentes.length && !resultadosHerramientas.length && tipos.some((t) => t === "factual" || t === "actual")) {
          await estado.cola.registrar({ consulta: redactarParaConsulta(texto), tema: "general", cobertura: 0 });
        }
        estado.historial.push({ rol: "usuario", texto }, { rol: "asistente", texto: salida.texto });
        return { texto: salida.texto, fuentes: salida.fuentes, skills: skillsUsadas.map((x) => x.nombre), modo: "basico" };
      }

      // 5. Armar el prompt
      const sistema = recortarATokens(armarSistema({
        nucleo: estado.prompts.nucleo,
        secciones: seccionesPara(tipos),
        textos: estado.prompts.secciones,
        variables: {
          FECHA: new Date().toISOString().slice(0, 10),
          CAPACIDADES: estado.info?.gpu ? "aceleración gráfica activa" : "modo CPU",
          RESUMEN_CONOCIMIENTO: JSON.stringify(estado.base.resumen()),
        },
      }) + textoSkills, pres.sistema);

      const turnos = recortarHistorial(estado.historial, pres.historial);
      if (memoriaTexto) turnos.push({ rol: "herramienta", texto: recortarATokens(`MEMORIA DEL USUARIO:\n${memoriaTexto}`, pres.memoria) });
      if (conocimiento.length) turnos.push(envolverComoDato(estado.base.formatearParaContexto(conocimiento), { fuente: "conocimiento propio" }));
      for (const e of evidencia) turnos.push(envolverComoDato(e.texto, { fuente: e.titulo, url: e.url }));
      turnos.push(...resultadosHerramientas);
      turnos.push({ rol: "usuario", texto });

      // 6. Generar
      ctx.parcial({ paso: "generando" });
      const s = estado.motor.solicitar("generar", { sistema, turnos, opciones: { maxTokens: pres.respuesta } }, {
        alParcial: (p) => ctx.parcial(p),
        tiempoMaximoMs: 10 * 60 * 1000,
      });
      const vigilante = setInterval(() => { if (ctx.cancelado()) s.cancelar(); }, 200);
      let respuesta;
      try {
        respuesta = await s.promesa;
      } finally {
        clearInterval(vigilante);
      }

      // 6b. Segunda compuerta (seleccion-modelo.js): si el texto propio sale vacío o repetitivo,
      // se responde con el modo básico y se dice por qué.
      const basica = respuestaBasica();
      const elegida = elegirRespuesta({ propia: respuesta.texto, basica: basica.texto });
      if (elegida.origen === "basico") {
        const aviso = `\n\n(Mi modelo propio dio una respuesta ${elegida.motivos.join(", ")}; te respondo con lo que encontré en fuentes.)`;
        estado.historial.push({ rol: "usuario", texto }, { rol: "asistente", texto: basica.texto });
        return { texto: basica.texto + aviso, fuentes: basica.fuentes, skills: skillsUsadas.map((x) => x.nombre), modo: "basico" };
      }

      // 7. Registrar
      estado.historial.push({ rol: "usuario", texto }, { rol: "asistente", texto: respuesta.texto });
      if (estado.historial.length > 40) estado.historial.splice(0, estado.historial.length - 40);
      return { texto: respuesta.texto, fuentes: fuentesDe(evidencia, conocimiento.filter((a) => a.vigente)), skills: skillsUsadas.map((x) => x.nombre) };
    } finally {
      estado.ciclo && (estado.ciclo.usuarioEsperando = false);
    }
  },

  async memoriaGuardar({ ruta, texto }) {
    if (!estado.ajustes.guardarMemoria) return { guardado: false, mensaje: "La memoria está en pausa." };
    return estado.memoria.guardar({ ruta, texto });
  },

  async memoriaOlvidarTodo() {
    await estado.memoria.olvidarTodo();
    return { ok: true };
  },

  async memoriaRecargar() {
    estado.memoria = new Memoria();
    await estado.memoria.cargar();
    return { ok: true };
  },

  async bloquearTema({ tema }) {
    estado.cola.bloquearTema(tema);
    const bloqueados = new Set([...(estado.ajustes.temasBloqueados || []), tema.toLowerCase()]);
    estado.ajustes.temasBloqueados = [...bloqueados];
    await almacen.poner("ajustes", { clave: "preferencias_omnia", valor: estado.ajustes });
    return { ok: true };
  },

  async autoconocimiento() {
    return registroPropio();
  },

  async obtenerAjustes() {
    return estado.ajustes;
  },

  async buscarConocimiento({ consulta }) {
    return estado.base.recuperar(String(consulta || "").slice(0, 300), { limite: 12 });
  },

  async listaSkills() {
    return estado.skills;
  },

  async memoriaOlvidar({ id }) {
    return { ok: await estado.memoria.olvidar(id) };
  },

  async memoriaExportar() {
    return estado.memoria.exportar();
  },

  async conocimientoResumen() {
    return estado.base.resumen();
  },

  async diario({ limite = 20 }) {
    const entradas = await almacen.todos("diario");
    return entradas.slice(-limite).reverse();
  },

  async lagunas() {
    return estado.cola.siguientes(20);
  },

  async ajustes({ cambios }) {
    Object.assign(estado.ajustes, cambios);
    await almacen.poner("ajustes", { clave: "preferencias_omnia", valor: estado.ajustes });
    if (estado.ajustes.aprendizajeActivo) estado.ciclo?.iniciar();
    else estado.ciclo?.detener();
    return estado.ajustes;
  },
});
