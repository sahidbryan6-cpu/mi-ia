---
name: documento-word
description: Crear documentos de Word (.docx) terminados y revisados: informes escolares, reportes, cartas, manuales, ensayos. Úsala cuando pidan un documento, informe, reporte o carta en Word o .docx.
palabras: [word, docx, informe, reporte, documento de word, carta formal, manual, ensayo en word, trabajo escrito]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Documento de Word

Un documento terminado es uno que **abre bien, tiene todo lo pedido y se ve profesional**. No basta con guardarlo: hay que revisarlo.

## Cuándo usar esta habilidad

- Piden un informe, reporte, práctica, ensayo, carta, manual o documento "en Word" o ".docx".
- Piden "hazme un documento" y lo van a entregar o imprimir.
- Si piden **editar un .docx que ya existe con control de cambios** o rellenar una plantilla compleja, usa también `usar_habilidad("docx")` (la habilidad avanzada).

## Pasos

1. **Entender.** ¿Para quién es (maestro, cliente, jefe)? ¿Qué largo? ¿Necesita portada, índice, referencias APA? Si falta un dato que cambia mucho el resultado (por ejemplo, la materia o el tema exacto), pregúntalo en una sola pregunta. Si no, decide y dilo.
2. **Juntar el contenido primero.** Investiga, lee los archivos del usuario o calcula lo necesario *antes* de pensar en el formato. Un documento bonito con contenido pobre no sirve.
3. **Esquema.** Escribe los títulos (nivel 1 y 2) en orden lógico: Introducción → Desarrollo (secciones) → Conclusiones → Referencias.
4. **Redactar por secciones** (ver la habilidad `redactar-documentos`): párrafos de 3 a 6 oraciones, una idea por párrafo, sin relleno.
5. **Construir** con `crear_word(ruta, descripcion)`.
6. **Revisar** con `revisar_archivo(ruta, {"texto": ["Introducción", "Conclusiones"], "tablas": N})`. Si dice "con problemas", corrige la descripción y vuelve a crear.
7. **Entregar**: di dónde quedó el archivo, cuántas páginas aproximadas y qué no pudiste comprobar.

## Formato de la descripción para `crear_word`

```json
{"titulo": "Práctica 3: Subredes", "subtitulo": "Redes de computadoras", "autor": "Nombre del alumno",
 "institucion": "ITSEJEMPLO", "fecha": "auto", "portada": true, "indice": true,
 "encabezado": "Redes de computadoras", "numerar_paginas": true,
 "fuente": "Calibri", "tamano": 11, "interlineado": 1.15, "margenes_cm": 2.5,
 "bloques": [
   {"tipo": "titulo", "texto": "Introducción", "nivel": 1},
   {"tipo": "parrafo", "texto": "…", "alineacion": "justificado"},
   {"tipo": "lista", "elementos": ["…", "…"], "numerada": false},
   {"tipo": "tabla", "titulo": "Tabla 1. …", "encabezados": ["A", "B"], "filas": [["1", "2"]], "fuente": "Elaboración propia"},
   {"tipo": "imagen", "ruta": "grafica.png", "ancho_cm": 14, "pie": "Figura 1. …"},
   {"tipo": "codigo", "texto": "ping 10.0.0.1"},
   {"tipo": "cita", "texto": "…"},
   {"tipo": "salto_pagina"},
   {"tipo": "referencias", "elementos": ["Apellido, A. (2024). Título. Editorial."]}]}
```

Reglas del formato:
- Cada fila de una tabla debe tener **tantas celdas como encabezados**.
- Las imágenes deben existir antes (créalas con `ejecutar_python` si son gráficas).
- `fecha: "auto"` pone la fecha de hoy.
- No escribas números de página ni el índice a mano: se generan solos.

## Reglas de un documento profesional

- Letra de 11 o 12 puntos, márgenes de 2.5 cm, interlineado 1.15 (ya vienen por defecto).
- Títulos con nivel real (1, 2, 3): así el índice funciona.
- Toda tabla y figura con número y título ("Tabla 1. …", "Figura 1. …") y mencionada en el texto.
- Referencias en APA 7 si es escolar: Apellido, Inicial. (Año). *Título*. Editorial o sitio. URL.
- Nunca inventes referencias: si no tienes la fuente real, no la pongas.

## Nivel experto (lo que separa un informe de un borrador)

- **Extensión:** si no dicen cuánto, un informe escolar o profesional lleva **de 1,200 a 2,000 palabras** (unas 4 a 6
  páginas). Menos de 800 palabras es un borrador: no lo entregues así.
- **"N secciones"** son N títulos de nivel 1 con contenido (Referencias, Índice y Anexos no cuentan). Cada sección
  con 3 a 5 párrafos y, cuando ayude, un subtítulo de nivel 2, una lista o una tabla con datos reales.
- **Fuentes:** al menos 3 fuentes serias (organismos, artículos, libros, sitios oficiales). Wikipedia sirve para
  orientarte, no como referencia final. Cita en el texto (Apellido, año) lo que viene de cada fuente.
- **Autor:** el nombre del usuario si lo sabes por su memoria; si no, deja "Nombre del alumno" para que lo cambie.
  Nunca pongas "Asistente de IA" como autor.
- **Índice:** con 3 o más secciones, `"indice": true`.

## Comprobación (cuándo está terminado)

- [ ] `revisar_archivo` dice "bien".
- [ ] Aparecen todos los títulos del esquema.
- [ ] El largo es el pedido (unas 400–500 palabras por página con letra de 11).
- [ ] Datos, fechas y nombres revisados contra la fuente.
- [ ] Si se pidió índice: avisa que en Word se actualiza con clic derecho → "Actualizar campos".

## Errores comunes

| Error | Cómo evitarlo |
|---|---|
| Filas de tabla con celdas de más o de menos | Cuenta los encabezados antes de escribir las filas |
| Imagen que no existe | Crea la imagen primero y usa su ruta exacta |
| Párrafos de una línea o gigantes | 3 a 6 oraciones por párrafo |
| Relleno ("hoy en día", "cabe mencionar", "en conclusión podemos decir") | Quítalo: cada oración debe decir algo |
| Decir "listo" sin revisar | Siempre `revisar_archivo` antes de entregar |
