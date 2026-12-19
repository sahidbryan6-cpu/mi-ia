// js/conocimiento/esquema.js
export const TIPOS = ["hecho_estable", "dato_cambiante", "definicion", "relacion", "cifra", "evento", "procedimiento"];
export const ESTADOS = ["verificada", "una_fuente", "en_disputa", "caducada", "retirada"];

export const CADUCIDAD_DIAS = {
  hecho_estable: 3650,
  definicion: 3650,
  procedimiento: 730,
  relacion: 365,
  evento: 3650,
  cifra: 180,
  dato_cambiante: 30,
};

export function validarCandidata(obj) {
  const errores = [];
  if (typeof obj !== "object" || obj === null) return ["no es un objeto"];
  if (typeof obj.texto !== "string" || obj.texto.length < 8 || obj.texto.length > 400) errores.push("texto inválido");
  if (!TIPOS.includes(obj.tipo)) errores.push("tipo inválido");
  if (!Array.isArray(obj.entidades) || obj.entidades.length === 0 || obj.entidades.length > 6) errores.push("entidades inválidas");
  if (obj.entidades?.some((e) => typeof e !== "string" || e.length > 120)) errores.push("entidad inválida");
  if (obj.fecha_hecho !== undefined && obj.fecha_hecho !== null && !/^\d{4}(-\d{2}(-\d{2})?)?$/.test(obj.fecha_hecho)) errores.push("fecha inválida");
  if (obj.cita !== undefined && (typeof obj.cita !== "string" || obj.cita.length > 300)) errores.push("cita inválida");
  return errores;
}

export function nuevaAfirmacion({ texto, tipo, entidades, tema, fecha_hecho = null, fuente, cita = "" }) {
  const ahora = new Date().toISOString();
  return {
    id: crypto.randomUUID(),
    texto,
    tipo,
    tema,
    entidades,
    fecha_hecho,
    fuentes: [fuente],
    citas: cita ? [cita] : [],
    confianza: 0,
    estado: "una_fuente",
    creada: ahora,
    revisada: ahora,
    caduca: new Date(Date.now() + CADUCIDAD_DIAS[tipo] * 86400000).toISOString(),
    origen: "investigacion",
    version: 1,
  };
}
