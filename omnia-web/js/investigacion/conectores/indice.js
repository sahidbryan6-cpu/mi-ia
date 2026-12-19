// js/investigacion/conectores/indice.js
import { enciclopedia } from "./enciclopedia.js";
import { datosEstructurados } from "./datos-estructurados.js";
import { metadatosCientificos } from "./metadatos-cientificos.js";
import { catalogoCientifico } from "./catalogo-cientifico.js";
import { preimpresiones } from "./preimpresiones.js";
import { repositoriosCodigo, foroTecnico } from "./codigo.js";

export const CONECTORES = {
  enciclopedia,
  datos_estructurados: datosEstructurados,
  metadatos_cientificos: metadatosCientificos,
  catalogo_cientifico: catalogoCientifico,
  preimpresiones,
  repositorios_codigo: repositoriosCodigo,
  foro_tecnico: foroTecnico,
};

// Qué fuentes consultar según el tipo de pregunta.
export const RUTAS_POR_TIPO = {
  general: ["enciclopedia", "datos_estructurados"],
  ciencia: ["catalogo_cientifico", "metadatos_cientificos", "enciclopedia", "preimpresiones"],
  programacion: ["foro_tecnico", "repositorios_codigo", "enciclopedia"],
  dato_estructurado: ["datos_estructurados", "enciclopedia"],
  actualidad: ["enciclopedia"],
};

export function conectoresDisponibles({ hayProxy }) {
  return Object.values(CONECTORES).filter((c) => !c.requiereProxy || hayProxy);
}
