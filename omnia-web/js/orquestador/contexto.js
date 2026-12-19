// js/orquestador/contexto.js
const SECCIONES_POR_TIPO = {
  saludo: [],
  conversacion: ["idioma_y_estilo"],
  factual: ["investigacion", "conocimiento", "verificacion"],
  actual: ["investigacion", "conocimiento", "verificacion"],
  calculo: ["codigo", "verificacion"],
  programacion: ["programacion", "codigo", "skills"],
  archivo: ["archivos"],
  medios: ["medios"],
  memoria_guardar: ["memoria", "privacidad"],
  memoria_olvidar: ["memoria"],
  sobre_usuario: ["memoria", "privacidad"],
  autoconocimiento: ["autoconocimiento", "autoaprendizaje"],
  sensible: ["bienestar", "seguridad"],
};

export function seccionesPara(tipos) {
  const s = new Set();
  for (const t of tipos) for (const x of SECCIONES_POR_TIPO[t] || []) s.add(x);
  return [...s];
}

// Reparte el contexto: núcleo + secciones ≤ 30%; memoria 10%; conocimiento/evidencia 30%;
// historial 20%; reserva de respuesta 10%.
export function presupuesto(contexto) {
  return {
    sistema: Math.floor(contexto * 0.3),
    memoria: Math.floor(contexto * 0.1),
    evidencia: Math.floor(contexto * 0.3),
    historial: Math.floor(contexto * 0.2),
    respuesta: Math.floor(contexto * 0.1),
  };
}

export function recortarATokens(texto, maxTokens, contarAprox = (t) => Math.ceil(t.length / 3.5)) {
  if (contarAprox(texto) <= maxTokens) return texto;
  const maxCaracteres = Math.floor(maxTokens * 3.5);
  return `${texto.slice(0, maxCaracteres)}\n[…recortado]`;
}

export function armarSistema({ nucleo, secciones, textos, variables }) {
  let s = nucleo;
  for (const nombre of secciones) if (textos[nombre]) s += `\n\n${textos[nombre]}`;
  for (const [k, v] of Object.entries(variables)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

export function recortarHistorial(turnos, maxTokens, contar = (t) => Math.ceil(t.length / 3.5)) {
  const salida = [];
  let usado = 0;
  for (let i = turnos.length - 1; i >= 0; i--) {
    const costo = contar(turnos[i].texto);
    if (usado + costo > maxTokens) break;
    salida.unshift(turnos[i]);
    usado += costo;
  }
  return salida;
}
