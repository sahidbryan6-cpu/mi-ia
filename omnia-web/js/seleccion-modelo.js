// js/seleccion-modelo.js
// Decide si ÓMNIA redacta con su propio modelo o se queda en "modo básico" (responder citando
// fuentes). Existe porque un modelo poco entrenado escribe sin sentido y, si se usa sin control,
// tapa al modo básico, que sí funciona. Hay dos compuertas:
//   1. Al instalar (instalado.json): el modelo solo se activa si su pérdida de validación es
//      ≤ 3.5 y si el motor de la página reproduce a PyTorch.
//   2. En cada respuesta (calidadRespuesta): si el texto sale repetitivo o vacío, se usa la
//      respuesta del modo básico y se dice por qué.

export const UMBRAL_PERDIDA = 3.5;
export const UMBRAL_EXACTITUD_IMAGEN = 0.6;

export async function leerInstalado(url = "modelos/instalado.json") {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    return await r.json();
  } catch {
    return null;
  }
}

export function decidirModo(instalado, { umbral = UMBRAL_PERDIDA } = {}) {
  if (!instalado) return { modo: "basico", motivo: "No hay un modelo propio instalado." };
  const L = instalado.lenguaje ?? {};
  if (!instalado.activacion?.lenguaje) {
    return { modo: "basico", motivo: instalado.motivos?.lenguaje ?? "El modelo propio no está activado." };
  }
  if (typeof L.validacion_final !== "number" || !(L.validacion_final <= umbral)) {
    return { modo: "basico", motivo: `La pérdida de validación (${L.validacion_final}) no llega a ${umbral}.` };
  }
  return { modo: "propio", motivo: `Modelo propio activo (validación ${L.validacion_final}).` };
}

export function decidirImagen(instalado, { umbral = UMBRAL_EXACTITUD_IMAGEN } = {}) {
  if (!instalado?.activacion?.imagen) {
    return { activo: false, motivo: instalado?.motivos?.imagen ?? "El generador de figuras no está instalado." };
  }
  const e = instalado.imagen?.exactitud_de_color;
  if (typeof e !== "number" || e < umbral) return { activo: false, motivo: `Exactitud de color ${e} menor que ${umbral}.` };
  return { activo: true, motivo: `Generador de figuras activo (exactitud de color ${e}).` };
}

// Misma regla que calidad_texto() en instalar/instalar_modelo.py (las pruebas comparan ambas).
export function calidadRespuesta(texto) {
  const t = String(texto ?? "").trim();
  const motivos = [];
  const palabras = t.toLowerCase().split(/\s+/).filter(Boolean);
  if (t.length < 20 || palabras.length < 4) motivos.push("muy corta");
  const letras = Array.from(t).filter((c) => /\p{L}/u.test(c)).length;
  if (t.length > 0 && letras / t.length < 0.6) motivos.push("pocas letras");
  let distinto2 = 1;
  if (palabras.length >= 3) {
    const pares = [];
    for (let i = 0; i < palabras.length - 1; i++) pares.push(palabras[i] + " " + palabras[i + 1]);
    distinto2 = new Set(pares).size / pares.length;
    if (distinto2 < 0.5) motivos.push("repetitiva");
  }
  let racha = 1;
  for (let i = 1; i < palabras.length; i++) {
    racha = palabras[i] === palabras[i - 1] ? racha + 1 : 1;
    if (racha > 3) {
      motivos.push("palabra repetida seguida");
      break;
    }
  }
  return { ok: motivos.length === 0, motivos, distinto2: Math.round(distinto2 * 1000) / 1000 };
}

export function elegirRespuesta({ propia, basica }) {
  const c = calidadRespuesta(propia);
  if (c.ok) return { texto: propia, origen: "propio", motivos: [] };
  return { texto: basica, origen: "basico", motivos: c.motivos };
}
