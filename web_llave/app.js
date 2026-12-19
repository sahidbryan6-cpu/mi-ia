/* Mi IA — página de la llave.
 * - Revisa cada 15 s si la llave (tu PC) está conectada: GET /salud.
 * - Conversa con POST /api/conversar y lee la respuesta en streaming (SSE sobre fetch, porque necesita el token).
 * - Contesta las preguntas de permiso (POST /api/permiso); fuera de casa, lo peligroso pide PIN.
 * Las funciones puras (leerSSE, describirLlave, cabeceras) se exportan para probarlas con node --test.
 */
"use strict";

function leerSSE(buffer) {
  // Devuelve {eventos: [{evento, datos}], resto} a partir de texto acumulado.
  const eventos = [];
  const bloques = buffer.split("\n\n");
  const resto = bloques.pop();
  for (const bloque of bloques) {
    let evento = "message";
    const datos = [];
    for (const linea of bloque.split("\n")) {
      if (linea.startsWith("event:")) evento = linea.slice(6).trim();
      else if (linea.startsWith("data:")) datos.push(linea.slice(5).trimStart());
    }
    if (!datos.length) continue;
    let valor;
    try { valor = JSON.parse(datos.join("\n")); } catch (e) { valor = { texto: datos.join("\n") }; }
    eventos.push({ evento, datos: valor });
  }
  return { eventos, resto };
}

function describirLlave(salud) {
  if (!salud || salud.llave !== "conectada") {
    return { clase: "desconectada", texto: "Llave desconectada: tu PC está apagada, dormida o sin internet." };
  }
  return salud.ollama
    ? { clase: "conectada", texto: "Llave conectada" }
    : { clase: "conectada", texto: "Llave conectada (Ollama no responde: ábrelo en la PC)" };
}

function cabeceras(token) {
  const h = { "Content-Type": "application/json" };
  if (token) h.Authorization = "Bearer " + token;
  return h;
}

function base(url) {
  return (url || "").replace(/\/+$/, "");
}

if (typeof module === "object" && module.exports) {
  module.exports = { leerSSE, describirLlave, cabeceras, base };
}

if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  const almacen = {
    leer(clave) { try { return localStorage.getItem(clave) || sessionStorage.getItem(clave) || ""; } catch (e) { return ""; } },
    guardar(clave, valor, recordar) {
      try {
        (recordar ? localStorage : sessionStorage).setItem(clave, valor);
        (recordar ? sessionStorage : localStorage).removeItem(clave);
      } catch (e) { /* almacenamiento no disponible: se usa solo en memoria */ }
    },
  };
  const estado = { url: almacen.leer("mia_url"), token: almacen.leer("mia_token"), conectada: false, control: null };

  function agregar(clase, texto, antesDe) {
    const div = document.createElement("div");
    div.className = "mensaje " + clase;
    div.textContent = texto;
    // los avisos (habilidad, herramienta, estado) van antes de la respuesta, en el orden en que pasan
    if (antesDe && antesDe.parentNode) $("conversacion").insertBefore(div, antesDe);
    else $("conversacion").appendChild(div);
    div.scrollIntoView({ block: "end" });
    return div;
  }

  async function revisarLlave() {
    let salud = null;
    try {
      const r = await fetch(base(estado.url) + "/salud", { cache: "no-store" });
      if (r.ok) salud = await r.json();
    } catch (e) { salud = null; }
    const d = describirLlave(salud);
    estado.conectada = d.clase === "conectada";
    const p = $("estado-llave");
    p.className = "llave " + d.clase;
    p.textContent = d.texto;
    $("enviar").disabled = !estado.conectada;
  }

  function pedirPermiso(datos) {
    return new Promise((resolver) => {
      const dialogo = $("permiso");
      $("texto-permiso").textContent = datos.texto;
      $("riesgo-permiso").textContent = "Tipo de acción: " + datos.riesgo + ". Si no contestas en " + Math.round(datos.segundos / 60) + " minutos, la respuesta es NO.";
      $("caja-pin").hidden = !datos.necesita_pin;
      $("pin").value = "";
      $("error-permiso").textContent = "";
      const contestar = async (si) => {
        const r = await fetch(base(estado.url) + "/api/permiso", {
          method: "POST", headers: cabeceras(estado.token),
          body: JSON.stringify({ id: datos.id, si, pin: $("pin").value }),
        });
        if (!r.ok) {
          const e = await r.json().catch(() => ({}));
          $("error-permiso").textContent = e.error || "No se pudo enviar la respuesta.";
          return false;
        }
        dialogo.close();
        resolver(si);
        return true;
      };
      $("permiso-si").onclick = (ev) => { ev.preventDefault(); contestar(true); };
      $("permiso-no").onclick = (ev) => { ev.preventDefault(); contestar(false); };
      dialogo.showModal();
      (datos.necesita_pin ? $("pin") : $("permiso-no")).focus();
    });
  }

  async function conversar(texto) {
    agregar("usuario", texto);
    const salida = agregar("ia", "");
    estado.control = new AbortController();
    $("detener").hidden = false;
    $("enviar").disabled = true;
    try {
      const r = await fetch(base(estado.url) + "/api/conversar", {
        method: "POST", headers: cabeceras(estado.token), body: JSON.stringify({ mensaje: texto }),
        signal: estado.control.signal,
      });
      if (!r.ok) {
        const e = await r.json().catch(() => ({}));
        salida.remove();
        agregar("error", e.error || ("Error " + r.status));
        if (r.status === 401) $("ajustes").showModal();
        return;
      }
      const lector = r.body.getReader();
      const decodificador = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await lector.read();
        if (done) break;
        buffer += decodificador.decode(value, { stream: true });
        const { eventos, resto } = leerSSE(buffer);
        buffer = resto;
        for (const { evento, datos } of eventos) {
          if (evento === "texto") salida.textContent += datos.t || "";
          else if (evento === "estado" || evento === "herramienta" || evento === "habilidad") agregar("aviso", datos.texto || ("Usando " + (datos.nombre || "")), salida);
          else if (evento === "permiso") await pedirPermiso(datos);
          else if (evento === "plan" || evento === "paso") agregar("aviso", (evento === "plan" ? "Plan de trabajo:\n" : "Avance:\n") + (datos.texto || ""), salida);
          else if (evento === "revision") agregar("aviso", datos.texto || "");   // la revisión va después
          else if (evento === "reemplazar" && datos.texto) salida.textContent = datos.texto;
          else if (evento === "error") agregar("error", datos.error);
          else if (evento === "fin" && datos.texto) salida.textContent = datos.texto;   // el texto final manda
        }
      }
    } catch (e) {
      if (e.name !== "AbortError") agregar("error", "Se perdió la conexión con la llave.");
    } finally {
      $("detener").hidden = true;
      $("enviar").disabled = !estado.conectada;
      estado.control = null;
    }
  }

  $("formulario").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const texto = $("mensaje").value.trim();
    if (!texto || !estado.conectada) return;
    if (!estado.token) { $("ajustes").showModal(); return; }
    $("mensaje").value = "";
    conversar(texto);
  });
  $("mensaje").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("formulario").requestSubmit(); }
  });
  $("detener").addEventListener("click", () => estado.control && estado.control.abort());
  $("abrir-ajustes").addEventListener("click", () => {
    $("url").value = estado.url;
    $("token").value = "";
    $("ajustes").showModal();
  });
  $("guardar-ajustes").addEventListener("click", () => {
    estado.url = $("url").value.trim();
    if ($("token").value.trim()) estado.token = $("token").value.trim();
    const recordar = $("recordar").checked;
    almacen.guardar("mia_url", estado.url, recordar);
    almacen.guardar("mia_token", estado.token, recordar);
    revisarLlave();
  });

  revisarLlave();
  setInterval(revisarLlave, 15000);
}
