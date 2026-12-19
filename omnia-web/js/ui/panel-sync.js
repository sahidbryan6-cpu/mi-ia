// js/ui/panel-sync.js
import { t } from "./textos.js";
import { SyncGitHub } from "../memoria/sync-github.js";
import { SyncDrive, autorizar } from "../memoria/sync-drive.js";
import { Sincronizador } from "../memoria/sync.js";
import { cifrarConClave, descifrarConClave, claveLocal } from "../memoria/cifrado.js";
import { obtener, poner, borrar } from "../datos/almacen.js";

function campo(etiqueta, tipo, id, ayuda = "") {
  const envoltura = document.createElement("div");
  const l = document.createElement("label");
  l.htmlFor = id;
  l.textContent = etiqueta;
  const i = document.createElement("input");
  i.type = tipo;
  i.id = id;
  i.autocomplete = "off";
  envoltura.append(l, i);
  if (ayuda) {
    const p = document.createElement("p");
    p.className = "ayuda";
    p.id = `${id}-ayuda`;
    p.textContent = ayuda;
    i.setAttribute("aria-describedby", p.id);
    envoltura.append(p);
  }
  return { envoltura, input: i };
}

async function guardarToken(servicio, datos) {
  const clave = await claveLocal();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const sobre = await cifrarConClave(clave, datos, { sal: iv, iteraciones: 0 });
  await poner("tokens_cifrados", { servicio, sobre });
}

async function leerToken(servicio) {
  const registro = await obtener("tokens_cifrados", servicio);
  if (!registro) return null;
  return descifrarConClave(await claveLocal(), registro.sobre);
}

export async function pintarSync({ contenedor, memoria, idClienteNube }) {
  contenedor.replaceChildren();
  const titulo = document.createElement("h3");
  titulo.textContent = t("sync.titulo");
  const estado = document.createElement("p");
  estado.setAttribute("role", "status");
  estado.textContent = t("sync.ninguna");
  contenedor.append(titulo, estado);

  const opciones = document.createElement("div");
  opciones.className = "controles";
  const botonRepo = document.createElement("button");
  botonRepo.type = "button";
  botonRepo.className = "boton secundario";
  botonRepo.textContent = t("sync.repositorio");
  const botonNube = document.createElement("button");
  botonNube.type = "button";
  botonNube.className = "boton secundario";
  botonNube.textContent = t("sync.nube");
  opciones.append(botonRepo, botonNube);
  contenedor.append(opciones);

  const formulario = document.createElement("form");
  formulario.hidden = true;
  const frase = campo(t("sync.frase"), "password", "sync-frase", t("sync.frase_ayuda"));
  const propietario = campo("Usuario dueño del repositorio", "text", "sync-propietario");
  const repositorio = campo("Nombre del repositorio privado", "text", "sync-repo");
  const token = campo("Token de acceso (solo contenido de ese repositorio)", "password", "sync-token");
  const enviar = document.createElement("button");
  enviar.className = "boton";
  enviar.textContent = "Conectar";
  formulario.append(frase.envoltura, propietario.envoltura, repositorio.envoltura, token.envoltura, enviar);
  contenedor.append(formulario);

  let modo = null;
  const alEstado = (e) => {
    if (e.estado === "sincronizado") estado.textContent = t("sync.estado.sincronizado", { fecha: e.fecha.toLocaleString() });
    else if (e.estado === "sincronizando") estado.textContent = t("sync.estado.sincronizando");
    else if (e.estado === "error") estado.textContent = t("sync.estado.error", { mensaje: e.mensaje });
    else if (e.estado === "sin_conexion") estado.textContent = t("estado.sin_conexion");
  };

  botonRepo.addEventListener("click", () => {
    modo = "repositorio";
    formulario.hidden = false;
    propietario.envoltura.hidden = false;
    repositorio.envoltura.hidden = false;
    token.envoltura.hidden = false;
    frase.input.focus();
  });
  botonNube.addEventListener("click", () => {
    modo = "nube";
    formulario.hidden = false;
    propietario.envoltura.hidden = true;
    repositorio.envoltura.hidden = true;
    token.envoltura.hidden = true;
    frase.input.focus();
  });

  formulario.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (frase.input.value.length < 12) {
      estado.textContent = "La frase debe tener al menos 12 caracteres.";
      return;
    }
    try {
      let adaptador;
      if (modo === "repositorio") {
        adaptador = new SyncGitHub({ token: token.input.value.trim(), propietario: propietario.input.value.trim(), repositorio: repositorio.input.value.trim() });
        await adaptador.probar();
        await guardarToken("repositorio", { token: token.input.value.trim(), propietario: propietario.input.value.trim(), repositorio: repositorio.input.value.trim() });
      } else {
        const r = await autorizar({ idCliente: idClienteNube, redireccion: new URL("./autorizado.html", location.href).href });
        adaptador = new SyncDrive({ token: r.token });
        await guardarToken("nube", r);
      }
      const sincronizador = new Sincronizador({ memoria, adaptador, alEstado });
      await sincronizador.desbloquear(frase.input.value);
      frase.input.value = "";
      token.input.value = "";
      formulario.hidden = true;
      memoria.alCambiar = () => sincronizador.programar();
      await sincronizador.sincronizar();
      agregarDesconectar(contenedor, modo, estado);
    } catch (error) {
      estado.textContent = t("sync.estado.error", { mensaje: error.message });
    }
  });

  if (await leerToken("repositorio") || await leerToken("nube")) {
    estado.textContent = "Conectado. Escribe tu frase para desbloquear la sincronización en esta sesión.";
  }
}

function agregarDesconectar(contenedor, servicio, estado) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "boton peligro";
  b.textContent = t("sync.desconectar");
  b.addEventListener("click", async () => {
    await borrar("tokens_cifrados", servicio);
    estado.textContent = t("sync.ninguna");
    b.remove();
  });
  contenedor.append(b);
}
