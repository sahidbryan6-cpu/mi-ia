---
nombre: extension-web
descripcion: Extensiones de navegador Manifest V3.
origen: adaptada de chrome-extension-builder
---

# Extensiones de navegador (Manifest V3)

Adaptada de las skills chrome-extension-builder.

1. Pregunta qué debe hacer y en qué sitios. Pide solo los permisos imprescindibles; prefiere activeTab y host_permissions acotados a "<all_urls>".
2. Elige el contexto correcto: service worker (eventos, sin DOM, puede dormirse), content script (lee la página, mundo aislado), popup o panel lateral (interfaz), página de opciones.
3. El service worker no guarda estado en variables globales: usa chrome.storage.
4. Mensajes tipados entre contextos ({ tipo, datos }) y valida todo lo que llega desde la página: es contenido no confiable.
5. Sin código remoto: todo el JavaScript va empaquetado. CSP por defecto de MV3; sin eval.
6. Entrega una carpeta lista para "Cargar descomprimida": manifest.json, iconos 16/48/128, archivos JS y HTML, y un README con los pasos para probarla.
7. Verifica: carga la extensión, recorre el flujo principal, reinicia el navegador y comprueba que el estado sigue.
