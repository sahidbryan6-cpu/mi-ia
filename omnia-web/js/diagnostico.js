// js/diagnostico.js
import { detectarDispositivo } from "./dispositivo.js";

const filas = document.getElementById("filas");
const resultados = [];

function fila(nombre, ok, explicacion) {
  resultados.push({ nombre, ok, explicacion });
  const tr = document.createElement("tr");
  for (const texto of [nombre, ok ? "Disponible" : "No disponible", explicacion]) {
    const td = document.createElement("td");
    td.textContent = texto;
    tr.append(td);
  }
  filas.append(tr);
}

const d = await detectarDispositivo();
fila("Aceleración gráfica (WebGPU)", d.webgpu, d.webgpu ? "El modelo puede correr rápido." : "Se usará el modo CPU, más lento.");
fila("Almacenamiento de archivos (OPFS)", Boolean(navigator.storage?.getDirectory), "Necesario para guardar el modelo.");
fila("Base de datos (IndexedDB)", "indexedDB" in self, "Necesaria para memoria y conocimiento.");
fila("Cifrado (Web Crypto)", Boolean(crypto?.subtle), "Necesario para sincronizar la memoria.");
fila("Trabajo sin conexión (Service Worker)", "serviceWorker" in navigator, "Permite abrir ÓMNIA sin internet.");
fila("Video (WebCodecs)", typeof VideoEncoder !== "undefined", "Necesario para exportar video.");
fila("Gráficos (WebGL2)", Boolean(document.createElement("canvas").getContext("webgl2")), "Necesario para editar imágenes.");
fila("Almacenamiento persistente", d.persistente, d.persistente ? "El navegador no borrará los datos sin avisar." : "Instala la página como aplicación o acepta el permiso para evitar borrados.");

const espacio = d.almacenamiento ? `${d.almacenamiento.usadoMb} MB usados de ${d.almacenamiento.cuotaMb} MB disponibles` : "sin información";
const recomendacion = document.getElementById("recomendacion");
recomendacion.textContent = `Talla recomendada: ${d.tallaRecomendada}. Espacio: ${espacio}. Núcleos: ${d.nucleos}. Memoria aproximada: ${d.memoriaDispositivoGb ?? "desconocida"} GB.`;

document.getElementById("copiar").addEventListener("click", async () => {
  const texto = [
    `Navegador: ${navigator.userAgent}`,
    ...resultados.map((r) => `${r.nombre}: ${r.ok ? "sí" : "no"}`),
    recomendacion.textContent,
    d.limites ? `Límites GPU: ${JSON.stringify(d.limites)}` : "Sin GPU",
  ].join("\n");
  await navigator.clipboard.writeText(texto);
});
