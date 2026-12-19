// js/main.js
import { CanalWorker } from "./protocolo.js";
import { iniciarChat } from "./ui/chat.js";
import { detectarDispositivo } from "./dispositivo.js";
import { cargarTextos, aplicarTextos, t } from "./ui/textos.js";
import { pintarMemoria, conectarControlesMemoria } from "./ui/panel-memoria.js";
import { pintarConocimiento } from "./ui/panel-conocimiento.js";
import { pintarAjustes } from "./ui/panel-ajustes.js";
import { pintarSync } from "./ui/panel-sync.js";
import { iniciarEstudio } from "./ui/estudio.js";
import { Memoria } from "./memoria/memoria.js";

const estadoGlobal = document.getElementById("estado-global");
const ID_CLIENTE_NUBE = document.querySelector('meta[name="omnia-drive-client-id"]')?.content || "";

function anunciar(texto) {
  estadoGlobal.textContent = texto;
}

// Cada sección se pinta al abrirla, para mostrar siempre datos actuales.
const alAbrir = {};

function activarNavegacion() {
  const botones = document.querySelectorAll(".navegacion button");
  botones.forEach((boton) => {
    boton.addEventListener("click", () => {
      botones.forEach((b) => b.removeAttribute("aria-current"));
      boton.setAttribute("aria-current", "page");
      document.querySelectorAll(".seccion").forEach((s) => { s.hidden = true; });
      const seccion = document.getElementById(`seccion-${boton.dataset.seccion}`);
      seccion.hidden = false;
      seccion.querySelector("h2")?.focus?.();
      alAbrir[boton.dataset.seccion]?.().catch?.((e) => console.error(e));
    });
  });
}

async function registrarServiceWorker() {
  if (!("serviceWorker" in navigator)) return;
  try {
    await navigator.serviceWorker.register("./sw.js", { scope: "./" });
  } catch (e) {
    console.warn("No se pudo registrar el Service Worker:", e);
  }
}

async function mostrarBienvenidaSiHaceFalta(dispositivo) {
  if (localStorage.getItem("omnia.bienvenida") === "vista") return;
  const dialogo = document.getElementById("bienvenida");
  document.getElementById("info-dispositivo").textContent =
    dispositivo.webgpu
      ? t("bienvenida.gpu", { talla: dispositivo.tallaRecomendada })
      : t("bienvenida.sin_gpu");
  dialogo.showModal();
  dialogo.addEventListener("close", () => localStorage.setItem("omnia.bienvenida", "vista"), { once: true });
}

// Pestaña Investigación: las fuentes consultadas en esta sesión.
function conectarInvestigacion() {
  const caja = document.getElementById("fuentes");
  const vacia = document.createElement("p");
  vacia.className = "ayuda";
  vacia.textContent = t("investigacion.vacia");
  caja.append(vacia);
  document.addEventListener("omnia:respuesta", ({ detail }) => {
    if (!detail.fuentes?.length) return;
    vacia.remove();
    const tarjeta = document.createElement("section");
    tarjeta.className = "tarjeta";
    const h = document.createElement("h3");
    h.textContent = detail.pregunta;
    const lista = document.createElement("ul");
    for (const f of detail.fuentes) {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = f.url;
      a.textContent = f.titulo || f.url;
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      li.append(a, f.fecha ? ` (${f.fecha})` : "");
      lista.append(li);
    }
    tarjeta.append(h, lista);
    caja.prepend(tarjeta);
  });
}

// Buscador de la pestaña Conocimiento: afirmaciones con estado, confianza y fuente.
function conectarBusquedaConocimiento(orquestador) {
  const formulario = document.getElementById("buscar-conocimiento");
  const resultados = document.createElement("ul");
  resultados.className = "resultados-conocimiento";
  resultados.setAttribute("aria-live", "polite");
  formulario.after(resultados);
  formulario.addEventListener("submit", async (e) => {
    e.preventDefault();
    const consulta = document.getElementById("consulta-conocimiento").value.trim();
    if (!consulta) return;
    const lista = await orquestador.solicitar("buscarConocimiento", { consulta }).promesa;
    resultados.replaceChildren();
    if (!lista.length) {
      const li = document.createElement("li");
      li.textContent = t("conocimiento.sin_resultados");
      resultados.append(li);
    }
    for (const a of lista) {
      const li = document.createElement("li");
      const fuente = a.fuentes?.[0];
      li.textContent = `${a.texto} — ${t(`conocimiento.estado.${a.estado}`)}, ${t("conocimiento.confianza")} ${a.confianza} `;
      if (fuente) {
        const enlace = document.createElement("a");
        enlace.href = fuente.url;
        enlace.textContent = fuente.titulo || "fuente";
        enlace.rel = "noopener noreferrer";
        enlace.target = "_blank";
        li.append(enlace);
      }
      resultados.append(li);
    }
  });
}

async function iniciar() {
  activarNavegacion();
  registrarServiceWorker();
  await cargarTextos().catch(() => {});
  aplicarTextos();
  const dispositivo = await detectarDispositivo();
  await mostrarBienvenidaSiHaceFalta(dispositivo);

  const orquestador = new CanalWorker(new URL("./workers/orquestador.worker.js", import.meta.url), "orquestador");
  anunciar(t("estado.cargando"));
  const carga = orquestador.solicitar("iniciar", { dispositivo }, {
    alParcial: (p) => p.mensaje && anunciar(p.mensaje),
    tiempoMaximoMs: 30 * 60 * 1000,
  });
  let info = null;
  try {
    info = await carga.promesa;
    anunciar(info.sinModelo
      ? (info.enEntrenamiento
        ? t("estado.lista_entrenando")
        : t("estado.lista_sin_modelo"))
      : t("estado.lista_modelo", { talla: info.talla, donde: t(info.gpu ? "estado.con_gpu" : "estado.en_cpu") }));
  } catch (e) {
    anunciar(t("estado.error_modelo"));
    console.error(e);
  }
  iniciarChat({ orquestador, anunciar });
  conectarInvestigacion();
  conectarControlesMemoria({ orquestador });
  iniciarEstudio(document.getElementById("seccion-estudio"));

  const memoriaLocal = new Memoria();
  alAbrir.memoria = async () => {
    await orquestador.solicitar("memoriaRecargar").promesa;
    await pintarMemoria({ orquestador, contenedor: document.getElementById("lista-memoria") });
    await memoriaLocal.cargar();
    await pintarSync({ contenedor: document.getElementById("estado-sync"), memoria: memoriaLocal, idClienteNube: ID_CLIENTE_NUBE });
  };
  alAbrir.conocimiento = () => pintarConocimiento({ orquestador });
  conectarBusquedaConocimiento(orquestador);
  alAbrir.ajustes = async () => {
    const ajustes = await orquestador.solicitar("obtenerAjustes").promesa;
    await pintarAjustes({ orquestador, contenedor: document.getElementById("ajustes"), ajustes });
  };
}

iniciar();
