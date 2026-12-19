// js/ui/panel-conocimiento.js
import { t } from "./textos.js";

function li(texto, extra) {
  const e = document.createElement("li");
  e.textContent = texto;
  if (extra) e.append(extra);
  return e;
}

export async function pintarConocimiento({ orquestador }) {
  const [diario, lagunas, resumen] = await Promise.all([
    orquestador.solicitar("diario", { limite: 10 }).promesa,
    orquestador.solicitar("lagunas").promesa,
    orquestador.solicitar("conocimientoResumen").promesa,
  ]);

  const hoy = new Date().toISOString().slice(0, 10);
  const listaHoy = document.getElementById("aprendido-hoy");
  listaHoy.replaceChildren();
  const deHoy = diario.filter((d) => d.fecha.startsWith(hoy));
  if (!deHoy.length) listaHoy.append(li("Hoy todavía no he aprendido nada nuevo."));
  for (const d of deHoy) {
    const fuentes = document.createElement("small");
    fuentes.textContent = ` · ${d.verificadas} verificadas de ${d.nuevas} · ${d.fuentes.length} fuentes`;
    listaHoy.append(li(d.consulta, fuentes));
  }

  const cola = document.getElementById("cola-lagunas");
  cola.replaceChildren();
  if (!lagunas.length) cola.append(li("No tengo temas pendientes."));
  for (const l of lagunas) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "boton secundario";
    boton.textContent = t("conocimiento.no_investigar");
    boton.addEventListener("click", async () => {
      await orquestador.solicitar("bloquearTema", { tema: l.tema }).promesa.catch(() => {});
      boton.closest("li").remove();
    });
    cola.append(li(`${l.consulta} `, boton));
  }

  const encabezado = document.querySelector("#seccion-conocimiento h2");
  encabezado.textContent = `${t("conocimiento.titulo")} · ${resumen.total} afirmaciones`;
}
