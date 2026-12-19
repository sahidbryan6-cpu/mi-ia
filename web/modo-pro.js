// modo-pro.js — avance y permisos del modo profesional en la interfaz de Mi IA (E5 de la entrega).
const ESPERA_MS = 1500;

export async function trabajarConModoPro(comando, { alNota, preguntar, senal }) {
  const r = await fetch('/modo_pro/iniciar', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ comando }),
  });
  const inicio = await r.json();
  if (!r.ok) throw new Error(inicio.error ?? `Error ${r.status}`);
  const { id_tarea } = inicio;
  let desde = 0;
  const contestadas = new Set();
  for (;;) {
    if (senal?.aborted) throw new DOMException('Detenido', 'AbortError');
    const e = await (await fetch(`/modo_pro/estado/${id_tarea}?desde=${desde}`)).json();
    if (e.error && !e.id_tarea) throw new Error(e.error);
    e.notas.forEach(alNota);
    desde = e.total_notas;
    for (const p of e.preguntas) {
      if (contestadas.has(p.id)) continue;
      contestadas.add(p.id);
      const { si, confirmacion } = await preguntar(p);
      await fetch('/modo_pro/responder', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_tarea, id_pregunta: p.id, si, confirmacion }),
      });
    }
    if (e.terminado) return e.error ? `⚠️ Error: ${e.error}` : e.informe;
    await new Promise((ok) => setTimeout(ok, ESPERA_MS));
  }
}

const RIESGOS = {
  LECTURA: 'solo lee', ESCRITURA: 'cambia archivos (con respaldo)', EJECUCION: 'ejecuta un programa',
  RED: 'lee de internet', EXTERNO: 'instala, publica o envía algo fuera de tu PC', IRREVERSIBLE: 'no se puede deshacer',
};

// Diálogo accesible: título con acción y riesgo, detalle con scroll, foco inicial en «No autorizar»,
// Esc = No autorizar, y escribir «SI» para lo irreversible.
export function preguntarPermiso(p) {
  const dialogo = document.getElementById('permiso');
  const titulo = document.getElementById('permiso-titulo');
  const detalle = document.getElementById('permiso-detalle');
  const fila = document.getElementById('permiso-fila-si');
  const campo = document.getElementById('permiso-si');
  const autorizar = document.getElementById('permiso-autorizar');
  const negar = document.getElementById('permiso-negar');
  titulo.textContent = `¿Autorizas: ${p.accion}? (${RIESGOS[p.riesgo] ?? p.riesgo})`;
  detalle.textContent = p.detalle || '(sin detalle)';
  fila.hidden = !p.confirmar_con_si;
  campo.value = '';
  autorizar.disabled = Boolean(p.confirmar_con_si);
  campo.oninput = () => { autorizar.disabled = campo.value.trim() !== 'SI'; };
  return new Promise((resolver) => {
    const cerrar = (si) => {
      dialogo.close();
      resolver({ si, confirmacion: campo.value.trim() });
    };
    autorizar.onclick = () => cerrar(true);
    negar.onclick = () => cerrar(false);
    dialogo.oncancel = (e) => { e.preventDefault(); cerrar(false); };
    dialogo.showModal();
    negar.focus();
  });
}
