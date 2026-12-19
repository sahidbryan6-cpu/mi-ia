// js/ui/estudio-figuras.js
// Herramienta «Figuras» del Estudio: el generador propio de imágenes simples (formas, colores,
// tamaños, posiciones y fondos). Solo se activa si modelos/instalado.json lo permite
// (decidirImagen: exactitud de color ≥ 0.6). Cada imagen lleva una marca invisible de "generada".
import { el, descargar, salida } from "./estudio-comun.js";
import { leerInstalado, decidirImagen } from "../seleccion-modelo.js";
import { insertarMarca, CARGA } from "../imagen/marca-agua.js";

const LADO_VISTA = 256;
const CLAVE_MARCA = "omnia-figuras";
const PALABRAS = "formas (círculo, cuadrado, triángulo, rombo), colores (rojo, verde, azul, amarillo, naranja, morado, rosa, café), "
  + "tamaños (pequeño, grande), posiciones (izquierda, derecha, arriba, abajo, centro) y fondos (claro, oscuro)";

// Escala sin suavizar (las figuras son de 64 px) y agrega la marca invisible.
function aLienzo(lienzo, imagen) {
  const chico = new OffscreenCanvas(imagen.width, imagen.height);
  chico.getContext("2d").putImageData(new ImageData(imagen.data, imagen.width, imagen.height), 0, 0);
  const ctx = lienzo.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(chico, 0, 0, LADO_VISTA, LADO_VISTA);
  const datos = ctx.getImageData(0, 0, LADO_VISTA, LADO_VISTA);
  try {
    const marcada = insertarMarca(datos, { clave: CLAVE_MARCA, carga: CARGA.generada });
    ctx.putImageData(new ImageData(marcada.data, marcada.width, marcada.height), 0, 0);
    return true;
  } catch {
    return false;
  }
}

export function herramientaFiguras() {
  const texto = el("input", { id: "figuras-texto", type: "text", value: "un círculo rojo grande sobre fondo claro" });
  const lienzo = el("canvas", { class: "lienzo", width: String(LADO_VISTA), height: String(LADO_VISTA), "aria-label": "Figura generada" });
  const res = salida("figuras-salida");
  const generar = el("button", { type: "button", class: "boton", texto: "Generar", disabled: "" });
  const bajar = el("button", { type: "button", class: "boton secundario", texto: "Descargar PNG", disabled: "" });
  let trabajador = null;

  leerInstalado(new URL("../../modelos/instalado.json", import.meta.url).href).then((instalado) => {
    const d = decidirImagen(instalado);
    res.textContent = d.activo ? `${d.motivo} Entiendo ${PALABRAS}.` : `Generador desactivado: ${d.motivo}`;
    generar.disabled = !d.activo;
  });

  generar.addEventListener("click", () => {
    trabajador ??= new Worker(new URL("../workers/figuras.worker.js", import.meta.url), { type: "module", name: "figuras" });
    generar.disabled = true;
    res.textContent = "Generando…";
    const id = Date.now();
    trabajador.onmessage = ({ data }) => {
      if (data.id !== id) return;
      if (data.progreso) {
        res.textContent = `Generando… paso ${data.progreso.paso} de ${data.progreso.de}`;
        return;
      }
      generar.disabled = false;
      if (data.error) {
        res.textContent = `No pude generar la figura: ${data.error}`;
        return;
      }
      const conMarca = aLienzo(lienzo, data.imagen);
      bajar.disabled = false;
      const aviso = data.desconocidas.length ? ` No conozco: ${data.desconocidas.join(", ")}; solo entiendo ${PALABRAS}.` : "";
      res.textContent = `Listo (imagen generada con IA${conMarca ? ", con marca invisible" : ""}).${aviso}`;
    };
    trabajador.postMessage({ id, texto: texto.value });
  });
  bajar.addEventListener("click", () => lienzo.toBlob((b) => b && descargar(b, "figura-generada-con-ia.png"), "image/png"));

  return el("section", { class: "tarjeta herramienta" },
    el("h3", { texto: "Figuras (generador propio)" }),
    el("label", { for: "figuras-texto", texto: "Describe la figura" }), texto, generar, lienzo, bajar, res);
}
