# ÓMNIA — IA propia en tu navegador

ÓMNIA funciona dentro de tu navegador. Su modelo de lenguaje se entrena desde cero en este
proyecto. Responde en tu dispositivo, investiga en fuentes abiertas citando de dónde saca
cada dato, recuerda lo que le pidas (con privacidad) y aprende por su cuenta de forma
verificable. Es la edición web gratuita (versión 3.0) del documento ÓMNIA y forma parte de
**Mi IA**.

**Ábrela así:**
- Con Mi IA encendida (`iniciar.bat`): <http://localhost:8765/omnia/>
- Sola, con un servidor ligero: `python servir.py` → <http://localhost:8770/>

## Qué hace
- **Conversa** con un modelo propio (talla «diminuto», 18.9 M de parámetros) que corre en
  tu dispositivo con WebGPU o, si no hay, en CPU. Mientras no haya modelo publicado
  funciona en **modo básico**: busca, verifica y cita textualmente, sin inventar.
- **Investiga** en fuentes abiertas (Wikipedia y Wikidata, metadatos científicos,
  preimpresiones, repositorios de código) y cita título, enlace y fecha.
- **Recuerda** lo que le pidas («recuerda que…», «¿qué sabes de mí?», «olvida…»). Nunca
  guarda tarjetas, cuentas, identificaciones ni contraseñas. Puede sincronizar tu memoria
  **cifrada** en tu propio repositorio privado o en tu nube.
- **Aprende sola**: anota lo que no supo, lo investiga, lo compara entre fuentes y te
  muestra lo aprendido con su estado (verificada, una sola fuente, en disputa).
- **Estudio**: ejecuta JavaScript y Python aislados, consultas SQL sobre CSV, lee
  TXT/CSV/JSON/DOCX/XLSX, crea Word y Excel (con fórmulas), edita imágenes, normaliza
  audio a −16 LUFS y convierte subtítulos.
- **Skills**: 19 guías por tipo de tarea (gráficas, documentos, depuración, pruebas,
  seguridad, diseño…) que se cargan solas según lo que pidas. Mi IA usa las mismas.

## Estado del modelo
- Publicado: `diminuto-20261214-p200`, con 200 de 3000 pasos y una pérdida de validación de 5.90.
  Todavía escribe sin sentido.
- ÓMNIA solo usa el modelo cuando la pérdida de validación es **3.5 o menos**. Mientras tanto
  responde en modo básico y lo dice en la barra de estado. Para probarlo de todos modos, activa
  la casilla «Usar el modelo aunque siga en entrenamiento» en **Ajustes**.
- Entrenarlo en esta laptop la traba (no tiene GPU NVIDIA). Se entrena gratis en Google Colab con
  el paquete de la entrega «Mi IA y OMNIA» (~40 minutos):
  1. En <https://colab.research.google.com> abre `Descargas\omnia_colab.ipynb` y elige **GPU T4**.
  2. Ejecuta las 4 celdas; en la segunda sube `Descargas\omnia_colab.zip` (sin descomprimir).
  3. Al final se descarga `omnia_entrenado.pt`. Dile a tu IA: **«instala el modelo»**. Ella corre
     `instalar/instalar_modelo.py` del paquete, que respalda `modelos/`, comprueba con Node que el
     motor de esta página reproduce a PyTorch y escribe `modelos/instalado.json`.
  - `modelos/instalado.json` es la única fuente de verdad: `js/seleccion-modelo.js` solo activa el
    modelo si la validación es ≤ 3.5 y, en cada respuesta, vuelve al modo básico si el texto sale
    vacío o repetitivo. Sin ese archivo se usa `modelos/manifiesto.json` como antes.
  - Para continuar otro día: sube también el `.pt` anterior renombrado como `omnia_anterior.pt`.
- **Actualizaciones seguras:** cada versión del modelo se guarda en su propia carpeta. Una versión
  nueva se descarga en segundo plano y solo se activa si llega completa y pasa una prueba rápida.
  Si se corta la conexión, sigue la anterior. En **Ajustes → Versión del modelo** se puede volver
  a la versión anterior.

## Qué no hace
- No es tan capaz como los modelos grandes de las empresas: es un modelo pequeño y puede
  equivocarse. Por eso cita y verifica.
- No envía tus mensajes a ningún servidor.
- No lee PDF todavía en el navegador (Mi IA sí).
- No afirma tener conciencia: tiene autoconocimiento operativo (sabe qué puede hacer,
  qué sabe y con qué confianza).

## Cuánto cuesta
Nada. Solo usa tu dispositivo y fuentes abiertas gratuitas. Ver `docs/servicios.json`.

## Cómo funciona
- Página estática con Service Worker (red primero; sin conexión usa la copia guardada).
- Workers separados para el orquestador, el motor y el código del usuario.
- Modelo cuantizado int8 en fragmentos de menos de 20 MiB verificados con SHA-256,
  guardado en OPFS. El motor CPU coincide con PyTorch (diferencia máxima ~1e-6 en logits).
- Memoria en IndexedDB; sincronización opcional cifrada con AES-GCM (PBKDF2, 600 000 iteraciones).
- Conocimiento como afirmaciones con fuentes, confianza y caducidad (`conocimiento/`).

## Para quien la construye
```bash
node --test pruebas/*.test.mjs                 # pruebas unitarias
node scripts/probar-tokenizador.mjs            # tokenizador JS idéntico al de Python
node scripts/probar-motor-cpu.mjs              # motor CPU contra la referencia de PyTorch
node scripts/investigar.mjs                    # investigación pública (conocimiento/)
node scripts/validar-conocimiento.mjs          # nada se publica si esto falla
node scripts/evaluar.mjs                       # casos automáticos del banco v3 (evaluacion/banco-v3.json)
node scripts/informe-conocimiento.mjs          # informe mensual → docs/estado-conocimiento.md
npx -p @playwright/test playwright test        # pruebas de punta a punta (navegador)
node scripts/descargar-vendor.mjs              # Python y SQLite en WebAssembly → vendor/
python entrenamiento/entrenar_local.py todo    # corpus → tokenizador → datos → entrenar → exportar
```
El entrenamiento usa el corpus que Mi IA ya descargó y deja los archivos pesados en
`~/mi-ia-datos/omnia` (fuera de OneDrive). Se puede parar y reanudar.

Lee PDF en el navegador con PDF.js alojado en `vendor/pdfjs` (las páginas escaneadas se mandan a `/ocr`
de Mi IA). El Estudio tiene un generador propio de **Figuras** (formas, colores, posiciones), que se
activa solo cuando `instalado.json` lo permite y marca cada imagen como generada.

La interfaz está en español de México y en inglés (**Ajustes → Idioma**). Por ahora, el conocimiento
y las respuestas están en español.

## Más
[Decisiones](docs/decisiones/README.md) · [Incidentes](docs/incidentes.md) · [Estado del conocimiento](docs/estado-conocimiento.md) ·
[PRIVACIDAD.md](PRIVACIDAD.md) · [CONTRIBUIR.md](CONTRIBUIR.md) · [CREDITOS.md](CREDITOS.md) · [ficha de datos](entrenamiento/ficha_datos.md)
