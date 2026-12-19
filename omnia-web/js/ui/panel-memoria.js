// js/ui/panel-memoria.js
import { t } from "./textos.js";

function elemento(etiqueta, atributos = {}, ...hijos) {
  const e = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "texto") e.textContent = v;
    else e.setAttribute(k, v);
  }
  e.append(...hijos);
  return e;
}

export async function pintarMemoria({ orquestador, contenedor }) {
  const { promesa } = orquestador.solicitar("memoriaExportar");
  const datos = await promesa;
  contenedor.replaceChildren();
  const rutas = Object.keys(datos.documentos).sort();
  if (!rutas.length) {
    contenedor.append(elemento("p", { class: "ayuda", texto: t("memoria.vacia") }));
    return;
  }
  for (const ruta of rutas) {
    const lista = elemento("ul", { class: "lista-memoria" });
    for (const linea of datos.documentos[ruta]) {
      lista.append(elemento("li", {}, elemento("span", { texto: linea.texto })));
    }
    contenedor.append(elemento("section", { class: "tarjeta" }, elemento("h3", { texto: ruta }), lista));
  }
}

export function conectarControlesMemoria({ orquestador }) {
  document.getElementById("usar-memoria").addEventListener("change", (e) => {
    orquestador.solicitar("ajustes", { cambios: { usarMemoria: e.target.checked } });
  });
  document.getElementById("guardar-memoria").addEventListener("change", (e) => {
    orquestador.solicitar("ajustes", { cambios: { guardarMemoria: e.target.checked } });
  });
  document.getElementById("exportar-memoria").addEventListener("click", async () => {
    const datos = await orquestador.solicitar("memoriaExportar").promesa;
    const blob = new Blob([JSON.stringify(datos, null, 2)], { type: "application/json" });
    const a = elemento("a", { href: URL.createObjectURL(blob), download: "omnia-memoria.json" });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  document.getElementById("borrar-memoria").addEventListener("click", async () => {
    const dialogo = elemento("dialog", {},
      elemento("p", { texto: t("memoria.confirmar_borrar") }),
      elemento("form", { method: "dialog" },
        elemento("button", { class: "boton secundario", value: "no", texto: "Cancelar" }),
        elemento("button", { class: "boton peligro", value: "si", texto: t("memoria.borrar_todo") })));
    document.body.append(dialogo);
    dialogo.showModal();
    dialogo.addEventListener("close", async () => {
      if (dialogo.returnValue === "si") await orquestador.solicitar("memoriaOlvidarTodo").promesa.catch(() => {});
      dialogo.remove();
    }, { once: true });
  });
}
