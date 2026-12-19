# Aviso de licencia y de cambios

Las carpetas de este directorio son **habilidades publicadas por Anthropic, PBC con licencia Apache 2.0**.
Cada carpeta conserva su archivo `LICENSE.txt` original con el texto completo de la licencia.

## Qué se copió

| Habilidad | Estado |
|---|---|
| algorithmic-art, canvas-design, docx, financial-calculator, frontend-design, internal-comms, learn, mcp-builder, paint, pdf, pptx, skill-creator, theme-factory, web-artifacts-builder, xlsx | Copiadas **sin modificar** (se comprobó con huellas SHA-256 que cada archivo es idéntico al original; solo se quitaron carpetas `__pycache__`, que son temporales de Python) |

Las fuentes tipográficas dentro de `canvas-design/canvas-fonts` traen su propia licencia SIL Open Font License (archivos `*-OFL.txt`).

## Qué se agregó (fuera de las carpetas de las habilidades)

- `INDICE_ES.json`: descripción en español y palabras clave de cada habilidad, para que Mi IA las encuentre cuando el usuario escribe en español. No cambia ningún archivo original.
- `NOTICE.md`: este aviso.

## Qué NO se copió y por qué

- Habilidades marcadas como propiedad de Anthropic con todos los derechos reservados (por ejemplo, lectura de archivos, lectura de PDF, video, navegadores, uso de la computadora, widgets): no se pueden redistribuir. Mi IA trae versiones propias, escritas desde cero en español, en `habilidades_es/`.
- Habilidades sin licencia (por ejemplo, investigación profunda, coautoría de documentos, estilo de escritura): sin licencia no hay permiso para copiarlas. También tienen versión propia en `habilidades_es/`.
- Habilidades que solo sirven con servicios de Claude (reembolsos, llamadas, compras, pedidos de comida, recetas médicas, devoluciones, contratación de servicios, cancelaciones, GIF para Slack, la marca de Anthropic): no se instalan porque no funcionarían.

## Cómo leerlas en Mi IA

Estas habilidades se escribieron para Claude. Cuando mencionan algo que Mi IA no tiene, se usa el equivalente:

| Dice la habilidad | En Mi IA |
|---|---|
| "artifact" / "claude.ai" | un archivo HTML o el archivo terminado que se entrega al usuario |
| `present_files` / "share the file" | entregar el archivo (decir dónde quedó guardado) |
| "view tool" / "Read tool" | la herramienta `leer_archivo` |
| "Claude" | Mi IA |
| `/mnt/user-data/...` o `/mnt/skills/...` | la carpeta del proyecto y la carpeta de la habilidad (`leer_archivo_habilidad`) |

Los scripts de las habilidades (por ejemplo `docx/scripts`, `pptx/scripts`, `xlsx/scripts`) se ejecutan con
`ejecutar_script_habilidad`, que siempre pide permiso. Algunos necesitan programas gratuitos instalados:
LibreOffice (convertir y recalcular), Pandoc, Node.js y bibliotecas de Python como python-docx, openpyxl,
python-pptx, pypdf y pdfplumber. `/instalar` los instala pidiendo permiso.

Apache License 2.0: http://www.apache.org/licenses/LICENSE-2.0

## Agregadas el 2026-12-19 (licencias MIT y Apache 2.0)

Copiadas **sin modificar** con `herramientas/instalar_habilidades.py`; cada carpeta lleva el `LICENSE` de su autor
(si la carpeta original no lo traía, se copió el `LICENSE` de la raíz de su repositorio como `LICENSE.txt`):

| Habilidad | Autor / repositorio | Licencia |
|---|---|---|
| prompt-master | Nidhin Joseph Nelson | MIT |
| vibesec | (ver su LICENSE) | Apache 2.0 |
| systematic-debugging, writing-plans, executing-plans, verification-before-completion, test-driven-development, brainstorming | superpowers (Jesse Vincent y colaboradores) | MIT |
| design-taste-frontend, redesign-existing-projects, minimalist-ui, full-output-enforcement | taste-skill | MIT |
| ui-ux-pro-max | ui-ux-pro-max-skill | MIT |
| micro-interaction, 60fps-animation, accessible-animation | web-animation-skills | MIT |

Las habilidades sin licencia que el usuario tiene instaladas se copian solo a su carpeta privada
(`%USERPROFILE%\.mi_ia\habilidades`) y nunca se suben al repositorio.
