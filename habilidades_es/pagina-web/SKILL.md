---
name: pagina-web
description: Crear o mejorar páginas web (HTML, CSS, JavaScript): landing pages, la página de un negocio, formularios, portafolios. Incluye accesibilidad, diseño adaptable y revisión visual. Úsala cuando pidan una página, sitio o interfaz web.
palabras: [pagina web, sitio web, landing, html, css, pagina del gimnasio, formulario web, portafolio, rediseña la pagina]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Página web

## Cuándo

Una página nueva, un rediseño o una sección (por ejemplo, la página de precios de un gimnasio). Para la parte de diseño visual, carga también `usar_habilidad("frontend-design")`.

## Pasos

1. **Contenido primero**: qué secciones, qué texto real, qué acciones (llamar, inscribirse, ver horarios). Pide al usuario datos reales (precios, horarios); nunca inventes precios.
2. **Estructura HTML semántica**: `header`, `nav`, `main`, `section`, `footer`, un solo `h1`, títulos en orden.
3. **Estilos**: variables CSS para colores y tipografía, diseño "móvil primero" con `@media (min-width: …)`.
4. **Accesibilidad**:
   - contraste de al menos 4.5:1 en texto normal;
   - botones y enlaces de al menos 44×44 px;
   - `alt` en las imágenes;
   - formularios con `label`;
   - que todo funcione con el teclado.
5. **Escribir los archivos** con `escribir_archivo` (o `reemplazar_en_archivo` si ya existen).
6. **Revisar**: el modo profesional tiene revisión de diseño (captura con navegador, contraste, tamaño de botones). Úsala.
7. **Probar en móvil**: captura a 390 px de ancho.

## Plantilla mínima

```html
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Gimnasio — Precios</title>
  <link rel="stylesheet" href="estilo.css">
</head>
<body>
  <header><nav aria-label="Principal">…</nav></header>
  <main>
    <h1>Planes y precios</h1>
    <section aria-labelledby="t-planes"><h2 id="t-planes">Planes</h2>…</section>
  </main>
  <footer>…</footer>
</body>
</html>
```

## Comprobación

- [ ] Abre sin errores en la consola.
- [ ] Se ve bien a 390 px y a 1280 px.
- [ ] Contraste y tamaño de botones revisados.
- [ ] Todos los enlaces funcionan; no hay datos inventados.
