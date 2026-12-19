# Mi IA

Asistente personal en español que trabaja como profesional: entiende el pedido, define qué es "terminado", usa
herramientas reales (archivos, Word, Excel, PowerPoint, internet, diseño, video), comprueba lo que hace y reporta con
honestidad lo que comprobó, lo que supuso y lo que no pudo.

Este repositorio es **público** y contiene solo el código, las habilidades y la forma de trabajar. **No contiene
datos personales**: la memoria, las conversaciones y los proyectos del dueño viven cifrados en un repositorio privado
aparte, y una revisión automática bloquea cualquier push que traiga datos personales o secretos.

## Cómo funciona

| Dónde | Qué |
|---|---|
| Tu PC (el "cascarón") | la ventana o la terminal de Mi IA y sus herramientas ligeras; ningún modelo cargado en la RAM |
| OpenRouter | el modelo que piensa (solo modelos gratis, con límite diario; GitHub Models se retiró en julio de 2026) |
| Este repositorio (público) | código, habilidades, forma de trabajar y pruebas automáticas |
| Repositorio privado `*-datos` | la caja cifrada con tus datos (ni GitHub puede leerla: la llave nunca sale de tu PC) |

## Instalar el cascarón en Windows

1. Instala Python 3.11 o más nuevo (marca "Add python.exe to PATH").
2. Descarga este repositorio (botón **Code → Download ZIP**) y descomprímelo.
3. Crea una cuenta gratis en openrouter.ai y una llave en openrouter.ai/settings/keys.
4. En PowerShell: `setx MI_IA_OPENROUTER_KEY "tu_llave"` y abre una terminal nueva. **Nunca la pegues en el chat.**
   Para guardar tus datos en tus repositorios, inicia sesión una vez con `gh auth login` (GitHub CLI).
5. Ejecuta `cascaron\instalar_cascaron.ps1` y luego abre **Mi IA.bat**.

## Pruebas

Cada push corre las pruebas en GitHub Actions (gratis en repositorios públicos) y una revisión de privacidad.

## Uso de los servicios de GitHub

GitHub Actions y Codespaces se usan solo para **desarrollar y probar** este proyecto, como piden los términos de
GitHub. El asistente no corre en los servidores de GitHub: corre en tu PC y le pregunta a GitHub Models.
