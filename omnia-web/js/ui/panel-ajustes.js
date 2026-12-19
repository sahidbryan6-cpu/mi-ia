// js/ui/panel-ajustes.js
import { t, IDIOMAS, preferenciaIdioma, guardarPreferenciaIdioma } from "./textos.js";
import { leerActiva, volverAVersionAnterior } from "../motor/pesos.js";

const DEFINICION = [
  { clave: "aprendizajeActivo", tipo: "casilla", etiqueta: "ajustes.aprendizaje" },
  { clave: "consultasDiarias", tipo: "numero", etiqueta: "ajustes.consultas_diarias", min: 0, max: 500, paso: 10 },
  { clave: "talla", tipo: "opcion", etiqueta: "ajustes.modelo", opciones: ["diminuto", "pequeno", "mediano"] },
  { clave: "modeloExperimental", tipo: "casilla", etiqueta: "ajustes.modelo_experimental" },
  { clave: "proxy", tipo: "texto", etiqueta: "ajustes.proxy" },
];

export async function pintarAjustes({ orquestador, contenedor, ajustes }) {
  contenedor.replaceChildren();
  const formulario = document.createElement("form");
  for (const d of DEFINICION) {
    const fila = document.createElement("div");
    fila.className = "tarjeta";
    const id = `ajuste-${d.clave}`;
    const etiqueta = document.createElement("label");
    etiqueta.htmlFor = id;
    etiqueta.textContent = d.etiqueta.includes(".") ? t(d.etiqueta) : d.etiqueta;
    let control;
    if (d.tipo === "casilla") {
      control = document.createElement("input");
      control.type = "checkbox";
      control.checked = Boolean(ajustes[d.clave]);
    } else if (d.tipo === "numero") {
      control = document.createElement("input");
      control.type = "number";
      Object.assign(control, { min: d.min, max: d.max, step: d.paso, value: ajustes[d.clave] ?? d.min });
    } else if (d.tipo === "opcion") {
      control = document.createElement("select");
      for (const o of d.opciones) {
        const op = document.createElement("option");
        op.value = o;
        op.textContent = o;
        op.selected = ajustes[d.clave] === o;
        control.append(op);
      }
    } else {
      control = document.createElement("input");
      control.type = "url";
      control.placeholder = "https://";
      control.value = ajustes[d.clave] || "";
    }
    control.id = id;
    control.addEventListener("change", async () => {
      let valor = control.type === "checkbox" ? control.checked : control.value;
      if (d.tipo === "numero") valor = Math.max(d.min, Math.min(d.max, Number(valor) || 0));
      if (d.tipo === "texto" && valor && !/^https:\/\//.test(valor)) {
        control.setCustomValidity("Debe empezar con https://");
        control.reportValidity();
        return;
      }
      control.setCustomValidity("");
      await orquestador.solicitar("ajustes", { cambios: { [d.clave]: valor } }).promesa;
    });
    fila.append(etiqueta, control);
    formulario.append(fila);
  }
  const privacidad = document.createElement("section");
  privacidad.className = "tarjeta";
  const h = document.createElement("h3");
  h.textContent = t("ajustes.privacidad");
  const p = document.createElement("p");
  p.textContent = t("privacidad.resumen");
  privacidad.append(h, p);
  contenedor.append(formulario, filaIdioma(), await tarjetaVersionModelo(ajustes.talla || "diminuto"), privacidad);
}

// Idioma de la interfaz: se guarda en este navegador y se aplica al recargar.
function filaIdioma() {
  const fila = document.createElement("div");
  fila.className = "tarjeta";
  const etiqueta = document.createElement("label");
  etiqueta.htmlFor = "ajuste-idioma";
  etiqueta.textContent = t("ajustes.idioma");
  const control = document.createElement("select");
  control.id = "ajuste-idioma";
  for (const [valor, nombre] of [["auto", t("ajustes.idioma.auto")], ...Object.entries(IDIOMAS)]) {
    const op = document.createElement("option");
    op.value = valor;
    op.textContent = nombre;
    op.selected = preferenciaIdioma() === valor;
    control.append(op);
  }
  control.addEventListener("change", () => {
    guardarPreferenciaIdioma(control.value);
    location.reload();
  });
  fila.append(etiqueta, control);
  return fila;
}

// Paso 31: volver a la versión anterior del modelo guardada en este dispositivo.
async function tarjetaVersionModelo(talla) {
  const tarjeta = document.createElement("section");
  tarjeta.className = "tarjeta";
  const h = document.createElement("h3");
  h.textContent = t("ajustes.version_modelo");
  const estado = document.createElement("p");
  estado.setAttribute("role", "status");
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "boton secundario";
  boton.textContent = t("ajustes.volver_version");
  const pintar = (activa) => {
    estado.textContent = activa
      ? `${t("ajustes.version_en_uso", { version: activa.version })} ${activa.anterior ? t("ajustes.version_anterior", { version: activa.anterior }) : t("ajustes.sin_anterior")}`
      : t("ajustes.sin_modelo");
    boton.disabled = !activa?.anterior;
  };
  pintar(await leerActiva(talla).catch(() => null));
  boton.addEventListener("click", async () => {
    try {
      const version = await volverAVersionAnterior(talla);
      pintar(await leerActiva(talla));
      estado.textContent += ` ${t("ajustes.se_usara", { version })}`;
    } catch (e) {
      estado.textContent = e.message;
    }
  });
  tarjeta.append(h, estado, boton);
  return tarjeta;
}
