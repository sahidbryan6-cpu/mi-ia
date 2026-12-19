// js/autoconocimiento.js
// Registro operativo de ÓMNIA sobre sí misma. No es conciencia: es información
// medible sobre su modelo, su dispositivo, su conocimiento y su calibración.

export function construirAutoconocimiento({ info, dispositivo, resumen, calibracion, cola, ajustes }) {
  return {
    identidad: { nombre: "ÓMNIA", edicion: "web gratuita", version_modelo: info?.talla ?? "sin modelo" },
    capacidades: {
      contexto_tokens: info?.contexto ?? 0,
      aceleracion_grafica: Boolean(info?.gpu),
      investigacion_en_linea: navigator.onLine,
      memoria_activa: ajustes.usarMemoria,
      aprendizaje_activo: ajustes.aprendizajeActivo,
    },
    dispositivo: {
      webgpu: dispositivo.webgpu,
      memoria_gb: dispositivo.memoriaDispositivoGb,
      almacenamiento: dispositivo.almacenamiento,
    },
    conocimiento: {
      total_afirmaciones: resumen.total,
      por_estado: resumen.porEstado,
      temas_principales: resumen.temasPrincipales.map(([t, n]) => `${t} (${n})`),
    },
    investigando: cola.slice(0, 5).map((l) => l.consulta),
    calibracion: calibracion ?? { medida: false },
    limites_declarados: [
      "Modelo pequeño: menor capacidad de razonamiento que modelos grandes.",
      "Contexto limitado: documentos largos se leen por partes.",
      "Sin conexión no puede verificar datos actuales.",
      "Con la página cerrada solo corre la investigación pública programada.",
      "No tiene evidencia de tener conciencia.",
    ],
  };
}

// Calibración: compara la confianza declarada con el acierto real en un banco
// de preguntas con respuesta conocida. Error esperado de calibración (ECE).
export function errorCalibracion(respuestas, contenedores = 10) {
  const cajas = Array.from({ length: contenedores }, () => ({ n: 0, conf: 0, aciertos: 0 }));
  for (const r of respuestas) {
    const i = Math.min(contenedores - 1, Math.floor(r.confianza * contenedores));
    cajas[i].n++;
    cajas[i].conf += r.confianza;
    cajas[i].aciertos += r.correcta ? 1 : 0;
  }
  const total = respuestas.length || 1;
  let ece = 0;
  for (const c of cajas) {
    if (!c.n) continue;
    ece += (c.n / total) * Math.abs(c.aciertos / c.n - c.conf / c.n);
  }
  return Math.round(ece * 1000) / 1000;
}
