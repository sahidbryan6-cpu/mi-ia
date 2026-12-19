// js/ui/chat.js
import { t } from "./textos.js";
const ETIQUETAS_PASO = {
  memoria: "Revisando lo que sé de ti…",
  conocimiento: "Revisando lo que sé del tema…",
  investigando: "Buscando en fuentes abiertas…",
  leyendo: "Leyendo fuentes…",
  calculando: "Calculando…",
  verificando: "Verificando…",
  generando: "",
  skills: "",
};

// Botones de cada respuesta: copiar y regenerar (Paso 3).
function agregarAcciones(li, { texto, alRegenerar }) {
  const barra = document.createElement("div");
  barra.className = "acciones-mensaje";
  const copiar = document.createElement("button");
  copiar.type = "button";
  copiar.className = "boton secundario pequeno";
  copiar.textContent = t("chat.copiar");
  copiar.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(texto);
      copiar.textContent = t("chat.copiado");
    } catch {
      copiar.textContent = t("chat.no_copiado");
    }
    setTimeout(() => { copiar.textContent = t("chat.copiar"); }, 1500);
  });
  const regenerar = document.createElement("button");
  regenerar.type = "button";
  regenerar.className = "boton secundario pequeno";
  regenerar.textContent = t("chat.regenerar");
  regenerar.addEventListener("click", alRegenerar);
  barra.append(copiar, regenerar);
  li.append(barra);
}

function crearMensaje(rol, texto = "") {
  const li = document.createElement("li");
  li.className = `mensaje ${rol}`;
  const cuerpo = document.createElement("div");
  cuerpo.className = "cuerpo";
  cuerpo.textContent = texto;
  li.append(cuerpo);
  return li;
}

function mostrarFuentes(li, fuentes) {
  if (!fuentes?.length) return;
  const caja = document.createElement("div");
  caja.className = "fuentes";
  const titulo = document.createElement("strong");
  titulo.textContent = `${t("chat.fuentes")}: `;
  caja.append(titulo);
  fuentes.forEach((f, i) => {
    const a = document.createElement("a");
    a.href = f.url;
    a.textContent = f.titulo || f.url;
    a.rel = "noopener noreferrer";
    a.target = "_blank";
    caja.append(a);
    if (f.fecha) caja.append(` (${f.fecha})`);
    if (i < fuentes.length - 1) caja.append(" · ");
  });
  li.append(caja);
}

export function iniciarChat({ orquestador, anunciar }) {
  const lista = document.getElementById("mensajes");
  const formulario = document.getElementById("formulario-chat");
  const texto = document.getElementById("texto");
  const adjuntos = document.getElementById("adjuntos");
  const detener = document.getElementById("detener");
  let solicitudActual = null;

  texto.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formulario.requestSubmit();
    }
  });

  detener.addEventListener("click", () => {
    solicitudActual?.cancelar();
  });

  const enviar = (t) => formulario.dispatchEvent(new CustomEvent("enviar", { detail: { texto: t } }));
  formulario.addEventListener("submit", (e) => {
    e.preventDefault();
    formulario.dispatchEvent(new CustomEvent("enviar", { detail: { texto: texto.value } }));
  });
  formulario.addEventListener("enviar", async (e) => {
    const contenido = (e.detail?.texto ?? texto.value).trim();
    if (!contenido || solicitudActual) return;
    texto.value = "";

    lista.append(crearMensaje("usuario", contenido));
    const respuesta = crearMensaje("asistente");
    const paso = document.createElement("div");
    paso.className = "estado-paso";
    respuesta.prepend(paso);
    lista.append(respuesta);
    respuesta.scrollIntoView({ block: "end" });

    const archivos = [];
    for (const archivo of adjuntos.files) {
      archivos.push({ nombre: archivo.name, tipo: archivo.type, datos: await archivo.arrayBuffer() });
    }
    adjuntos.value = "";

    detener.hidden = false;
    const cuerpo = respuesta.querySelector(".cuerpo");
    solicitudActual = orquestador.solicitar("mensaje", { texto: contenido, archivos }, {
      transferir: archivos.map((a) => a.datos),
      tiempoMaximoMs: 10 * 60 * 1000,
      alParcial: (p) => {
        if (p.paso === "skills" && p.skills?.length) paso.textContent = `Usando la skill: ${p.skills.join(", ")}…`;
        else if (p.paso) paso.textContent = ETIQUETAS_PASO[p.paso] ?? "";
        if (p.token) cuerpo.textContent += p.token;
      },
    });
    try {
      const final = await solicitudActual.promesa;
      paso.remove();
      cuerpo.textContent = final.texto;
      mostrarFuentes(respuesta, final.fuentes);
      if (final.skills?.length) {
        const nota = document.createElement("small");
        nota.className = "nota-skills";
        nota.textContent = `Skill usada: ${final.skills.join(", ")}`;
        respuesta.append(nota);
      }
      agregarAcciones(respuesta, {
        texto: final.texto,
        alRegenerar: () => enviar(contenido),
      });
      document.dispatchEvent(new CustomEvent("omnia:respuesta", { detail: { pregunta: contenido, ...final } }));
    } catch (error) {
      paso.textContent = "";
      cuerpo.textContent += cuerpo.textContent
        ? "\n\n(Respuesta detenida.)"
        : `No pude completar la respuesta: ${error.message}`;
    } finally {
      detener.hidden = true;
      solicitudActual = null;
      anunciar("Lista");
    }
  });
}
