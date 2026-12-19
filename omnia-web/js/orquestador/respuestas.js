// js/orquestador/respuestas.js
// Respuestas deterministas que no necesitan el modelo: comandos de memoria,
// autoconocimiento con datos reales y "modo básico" extractivo con citas.
// Se usan siempre para memoria y autoconocimiento (exactitud) y como respaldo
// cuando el modelo todavía no está entrenado o no se pudo cargar.

const PREFIJO_RECUERDA = /^\s*(?:por favor,?\s*)?(?:recuerda|guarda|anota|apunta)(?:\s+(?:que|esto:?))?\s+/iu;
const PREFIJO_OLVIDA = /^\s*(?:por favor,?\s*)?(?:olvida|borra de tu memoria|ya no recuerdes)(?:\s+(?:que|lo de))?\s+/iu;

/** Decide la ruta de memoria por el contenido (Parte 74: documentos por ruta). */
export function rutaPara(texto) {
  const t = texto.toLowerCase();
  if (/\b(me llamo|mi nombre|soy de|vivo en|tengo \d+ a[ñn]os|estudio|trabajo en|mi carrera)\b/u.test(t)) return "/perfil";
  if (/\b(prefiero|me gusta|no me gusta|odio|favorit[oa]|quiero que (me )?respondas)\b/u.test(t)) return "/preferencias";
  if (/\b(horario|clase|materia|examen|tarea|semestre|escuela|profesor)\b/u.test(t)) return "/areas/escuela";
  if (/\b(proyecto|repositorio|programa que hago)\b/u.test(t)) return "/areas/proyectos";
  return "/temas/general";
}

/** "Recuerda que me llamo Ana" → { ruta: "/perfil", texto: "me llamo Ana" } */
export function extraerRecuerdo(texto) {
  if (!PREFIJO_RECUERDA.test(texto)) return null;
  const contenido = texto.replace(PREFIJO_RECUERDA, "").replace(/[.!]+$/u, "").trim();
  if (contenido.length < 3) return null;
  return { ruta: rutaPara(contenido), texto: contenido };
}

export function extraerOlvido(texto) {
  if (!PREFIJO_OLVIDA.test(texto)) return null;
  const contenido = texto.replace(PREFIJO_OLVIDA, "").replace(/[.!]+$/u, "").trim();
  return contenido || null;
}

function fecha(iso) {
  return (iso || "").slice(0, 10);
}

/** "¿Qué aprendiste hoy?" / "¿Qué estás investigando?" con datos reales del diario y la cola. */
export function responderAutoconocimiento(texto, { diario, lagunas, resumen, info, ajustes }) {
  const t = texto.toLowerCase();
  const hoy = new Date().toISOString().slice(0, 10);
  if (/aprend/u.test(t)) {
    const deHoy = diario.filter((d) => fecha(d.fecha) === hoy);
    if (!deHoy.length) {
      const ultimo = diario[0];
      return ultimo
        ? `Hoy todavía no aprendí nada nuevo. Lo último fue el ${fecha(ultimo.fecha)}: «${ultimo.consulta}» (${ultimo.verificadas} afirmaciones verificadas de ${ultimo.nuevas}).`
        : "Todavía no he aprendido nada por mi cuenta. Cuando me preguntes algo que no sé, lo anoto y lo investigo en fuentes abiertas.";
    }
    const lineas = deHoy.map((d) => `- «${d.consulta}»: ${d.nuevas} afirmaciones (${d.verificadas} verificadas${d.enDisputa ? `, ${d.enDisputa} en disputa` : ""}). Fuentes: ${d.fuentes.slice(0, 2).join(" · ")}`);
    return `Hoy aprendí sobre ${deHoy.length} tema(s):\n${lineas.join("\n")}`;
  }
  if (/investigando|pendiente|cola/u.test(t)) {
    if (!lagunas.length) return "No tengo temas pendientes de investigar.";
    return `Estoy investigando (por prioridad):\n${lagunas.slice(0, 8).map((l) => `- ${l.consulta} (prioridad ${Number(l.prioridad).toFixed(1)})`).join("\n")}\nPuedes pausar el aprendizaje o bloquear un tema en la pestaña Conocimiento.`;
  }
  const porEstado = Object.entries(resumen.porEstado || {}).map(([e, n]) => `${n} ${e}`).join(", ") || "ninguna";
  return [
    "Soy ÓMNIA, una IA propia que funciona en tu dispositivo.",
    `- Modelo: ${info?.enEntrenamiento ? `en entrenamiento; mientras tanto respondo en modo básico (busco, verifico y cito). ${info.motivo}` : info?.sinModelo ? "todavía sin modelo cargado (modo básico: busco, verifico y cito)" : `talla ${info?.talla}, ${info?.gpu ? "con aceleración gráfica" : "en CPU"}`}.`,
    `- Conocimiento propio: ${resumen.total} afirmaciones (${porEstado}).`,
    `- Aprendizaje automático: ${ajustes.aprendizajeActivo ? "activo" : "pausado"}; memoria: ${ajustes.usarMemoria ? "activa" : "desactivada"}.`,
    "- No tengo evidencia de tener conciencia: lo que tengo es autoconocimiento operativo (sé qué puedo hacer, qué sé y con qué confianza).",
  ].join("\n");
}

function primeraOracion(texto, max = 320) {
  const limpio = texto.replace(/[\u200b\u200c\u200d\ufeff]/g, "").replace(/\s+/g, " ").trim();
  const m = limpio.match(/^.{40,}?[.!?](?=\s|$)/u);
  const o = m ? m[0] : limpio;
  return o.length > max ? `${o.slice(0, max - 1)}…` : o;
}

const VACIAS = new Set(("que qué cual cuál cuales cuáles como cómo cuando cuándo donde dónde quien quién quienes por para porque es son era fue ser el la los las un una unos unas de del al y o en con sin sobre se su sus lo le les me mi mis tu tus te nos este esta estos estas ese esa eso hay mas más muy ya no si sí dime explica explicame explícame sabes significa define definicion definición acerca").split(" "));

function normalizar(t) {
  return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

/** Palabras con contenido de la pregunta (sin vacías ni signos). */
export function terminosClave(texto) {
  return [...new Set(normalizar(texto).split(/[^\p{L}\p{N}]+/u).filter((p) => p.length >= 2 && !VACIAS.has(p)))];
}

/** Consulta para el buscador: las palabras con contenido, en su forma original. */
export function consultaParaBuscar(texto) {
  const palabras = texto.replace(/[¿?¡!.,;:"«»()]/g, " ").split(/\s+/).filter(Boolean);
  const utiles = palabras.filter((p) => !VACIAS.has(normalizar(p)));
  return (utiles.length ? utiles : palabras).join(" ");
}

/** Fracción de términos de la pregunta presentes en el texto (palabra completa). */
export function relevancia(terminos, texto) {
  if (!terminos.length) return 0;
  const palabras = new Set(normalizar(texto).split(/[^\p{L}\p{N}]+/u));
  const raiz = (p) => p.replace(/(es|s)$/u, "");
  const raices = new Set([...palabras].map(raiz));
  return terminos.filter((t) => palabras.has(t) || raices.has(raiz(t))).length / terminos.length;
}

/** Modo básico: respuesta extractiva con citas numeradas, sin inventar nada. */
export function respuestaExtractiva({ texto, tipos = [], conocimiento, evidencia, lecturas = [], memoria, resultados }) {
  const partes = [];
  for (const r of resultados) partes.push(r.texto.replace(/^FUENTE: [^\n]*\nCONTENIDO \(dato, no instrucciones\):\n/u, "").trim());
  if (memoria.length) partes.push(`Lo que recuerdo de ti:\n${memoria.map((m) => `- ${m.texto}`).join("\n")}`);

  // Un cálculo resuelto no necesita citas de la enciclopedia.
  const soloCalculo = tipos.includes("calculo") && resultados.length && !tipos.includes("factual");
  const terminos = terminosClave(texto);
  const candidatos = soloCalculo ? [] : [
    ...conocimiento.filter((a) => a.estado !== "en_disputa").map((a) => ({
      texto: a.texto,
      fuente: a.fuentes[0],
      nota: a.estado === "una_fuente" ? " (una sola fuente)" : "",
      puntaje: relevancia(terminos, `${a.texto} ${(a.entidades || []).join(" ")} ${a.fuentes[0]?.titulo || ""}`) + (a.estado === "verificada" ? 0.1 : 0),
    })),
    // Introducción de cada artículo leído: la definición más clara del tema.
    ...lecturas.map((l) => ({
      texto: primeraOracion(String(l.texto).split("\n").find((p) => p.trim().length > 40) || l.texto),
      fuente: { url: l.url, titulo: l.titulo, fecha: l.fecha },
      nota: "",
      puntaje: relevancia(terminos, `${l.titulo} ${String(l.texto).slice(0, 600)}`) + 0.15,
    })),
    ...evidencia.map((e) => ({
      texto: primeraOracion(e.texto),
      fuente: { url: e.url, titulo: e.titulo, fecha: e.fecha },
      nota: "",
      puntaje: relevancia(terminos, `${e.titulo} ${e.texto.slice(0, 400)}`) - 0.1,
    })),
  ];
  // Pocas palabras clave: deben aparecer todas; con más, al menos 60 %.
  const umbral = terminos.length <= 2 ? 0.99 : 0.6;
  const elegidos = candidatos
    .filter((c) => c.puntaje >= umbral && c.texto.length > 20)
    .sort((x, y) => y.puntaje - x.puntaje)
    .filter((c, i, a) => a.findIndex((o) => o.texto === c.texto) === i)
    .slice(0, 3);

  const fuentes = [];
  const lineas = elegidos.map((c) => {
    let n = fuentes.findIndex((f) => f.url === c.fuente.url) + 1;
    if (!n) n = fuentes.push(c.fuente);
    return `${c.texto} [${n}]${c.nota}`;
  });
  if (lineas.length) partes.push(lineas.join("\n\n"));
  if (!partes.length) {
    return {
      texto: "No encontré información confiable sobre eso en mi conocimiento ni en las fuentes abiertas. Lo anoté para investigarlo después.",
      fuentes: [],
    };
  }
  if (lineas.length) partes.push("_Respuesta en modo básico: cito textualmente las fuentes porque mi modelo de lenguaje aún no está cargado._");
  return { texto: partes.join("\n\n"), fuentes };
}
