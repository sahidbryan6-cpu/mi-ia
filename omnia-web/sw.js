// sw.js — instalación, modo sin conexión y actualizaciones.
// Nunca guarda en caché respuestas de APIs externas ni datos del usuario.

const VERSION = "omnia-2026.12.6";
const CACHE_APP = `app-${VERSION}`;
const ARCHIVOS_APP = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/app.css",
  "./js/main.js",
  "./js/protocolo.js",
  "./js/ui/chat.js",
  "./js/workers/orquestador.worker.js",
  "./js/workers/motor.worker.js",
  "./iconos/icono-192.png",
  "./iconos/icono-512.png",
  "./prompts/indice.json",
  "./skills/indice.json",
  "./i18n/es-MX.json",
  "./i18n/en.json"
];

self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches.open(CACHE_APP).then((cache) => cache.addAll(ARCHIVOS_APP)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil((async () => {
    const nombres = await caches.keys();
    await Promise.all(
      nombres.filter((n) => n.startsWith("app-") && n !== CACHE_APP).map((n) => caches.delete(n))
    );
    await self.clients.claim();
  })());
});

function esMismoOrigen(url) {
  return new URL(url).origin === self.location.origin;
}

self.addEventListener("fetch", (evento) => {
  const peticion = evento.request;
  if (peticion.method !== "GET" || !esMismoOrigen(peticion.url)) {
    return; // las APIs externas van directo a la red
  }
  const url = new URL(peticion.url);
  if (url.pathname.includes("/modelos/")) {
    return; // los pesos se gestionan en OPFS por el motor, no aquí
  }
  evento.respondWith((async () => {
    const cache = await caches.open(CACHE_APP);
    const guardada = await cache.match(peticion);
    const red = fetch(peticion, { cache: "no-cache" }).then((respuesta) => {
      if (respuesta.ok && respuesta.type === "basic") {
        cache.put(peticion, respuesta.clone());
      }
      return respuesta;
    }).catch(() => undefined);
    // Red primero (siempre la versión más nueva); si no hay conexión o tarda más de
    // 4 s, la copia guardada. Así la página funciona sin conexión y nunca queda vieja.
    const plazo = new Promise((r) => setTimeout(() => r(undefined), 4000));
    const respuesta = await Promise.race([red, plazo]);
    return respuesta || guardada || (await red) || new Response("Sin conexión", { status: 503 });
  })());
});

self.addEventListener("message", (evento) => {
  if (evento.data && evento.data.tipo === "ACTIVAR_YA") {
    self.skipWaiting();
  }
});
