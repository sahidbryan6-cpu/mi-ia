// js/orquestador/validar-llamada.js
// Valida cada llamada que propone el modelo contra prompts/herramientas.json.

export function validarLlamada(esquema, llamada) {
  if (!llamada || typeof llamada !== "object") return ["La llamada no es un objeto"];
  const h = esquema.herramientas.find((x) => x.nombre === llamada.herramienta);
  if (!h) return [`Herramienta desconocida: ${llamada.herramienta}`];
  const args = llamada.argumentos || {};
  const errores = [];
  for (const [nombre, def] of Object.entries(h.argumentos)) {
    const v = args[nombre];
    if (v === undefined) {
      if (def.requerido) errores.push(`Falta el argumento ${nombre}`);
      continue;
    }
    if (def.tipo === "texto" && typeof v !== "string") errores.push(`${nombre} debe ser texto`);
    if (def.tipo === "entero" && !Number.isInteger(v)) errores.push(`${nombre} debe ser entero`);
    if (def.tipo === "lista" && !Array.isArray(v)) errores.push(`${nombre} debe ser lista`);
    if (def.tipo === "objeto" && (typeof v !== "object" || Array.isArray(v) || v === null)) errores.push(`${nombre} debe ser objeto`);
    if (def.tipo === "opcion" && !def.opciones.includes(v)) errores.push(`${nombre} no es una opción válida`);
    if (def.maximo !== undefined && typeof v === "string" && v.length > def.maximo) errores.push(`${nombre} es demasiado largo`);
    if (def.maximo !== undefined && typeof v === "number" && v > def.maximo) errores.push(`${nombre} excede el máximo`);
    if (def.patron && typeof v === "string" && !new RegExp(def.patron).test(v)) errores.push(`${nombre} no cumple el formato`);
  }
  for (const nombre of Object.keys(args)) {
    if (!(nombre in h.argumentos)) errores.push(`Argumento no permitido: ${nombre}`);
  }
  return errores;
}

export function requiereConfirmacion(esquema, nombre) {
  return Boolean(esquema.herramientas.find((x) => x.nombre === nombre)?.requiere_confirmacion);
}

// Extrae llamadas del texto generado: <|llamada|>{...}<|fin_llamada|> ya decodificado
// por el generador como marcadores especiales.
export function extraerLlamadas(texto) {
  const salida = [];
  const re = /<\|llamada\|>([\s\S]*?)<\|fin_llamada\|>/g;
  for (const m of texto.matchAll(re)) {
    try {
      salida.push(JSON.parse(m[1]));
    } catch {
      salida.push({ invalida: true, texto: m[1].slice(0, 200) });
    }
  }
  return salida;
}
