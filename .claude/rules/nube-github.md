---
paths:
  - "modo_pro/nube/**"
  - "mi_ia/nube_web.py"
  - "plantilla_repo/**"
  - "cascaron/**"
---

# Modo nube (OpenRouter) y GitHub

- El modelo piensa en OpenRouter, solo con modelos gratis (`:free`); el asistente y las herramientas corren en la PC.
  Los proveedores están en `modo_pro/nube/proveedores.py`. GitHub Models fue retirado: `"github"` queda solo para
  configuraciones viejas y pruebas.
- La página de chat usa la nube a través de `mi_ia/nube_web.py`; si el mensaje trae secretos, no hay internet o se
  acaban las consultas, avisa; el modelo de la PC solo contesta si el usuario activó `/nube respaldo si`.
- Límites gratis (20 por minuto, 50 al día por cuenta): por eso existen las cadenas (`catalogo.py`) y el rotativo. No
  los "evites" con trucos (varias cuentas, llaves ajenas) y nunca actives nada de pago.
- Respaldo legítimo: Groq, NVIDIA NIM, Gemini y Mistral (`nube/extras.py`), cada uno con la cuenta gratis del propio usuario
  (`MI_IA_GROQ_KEY`, `MI_IA_NVIDIA_KEY`, `MI_IA_GEMINI_KEY`, `MI_IA_MISTRAL_KEY`, guardadas con `herramientas/guardar_llave.ps1`). Orden: OpenRouter →
  Groq → NVIDIA → Gemini → Mistral; la PC solo con `respaldo_local` (apagado por defecto: la laptop se congelaba). Los modelos se leen de `/models` de cada proveedor; nada de nombres inventados.
- Nunca sugerir pagar (créditos, Copilot Pro, planes): las opciones que se ofrecen son todas gratis. Gemini 3 exige
  devolver `extra_content` (firma de pensamiento) en las llamadas a herramientas: no lo quites de `a_formato_openai`.
- Reparto por tarea: `EQUIPO` y `MotorRotativo.para(tarea)`; el asistente fija la tarea según el área (`TAREA_DE_AREA`)
  y usa "planificar" para planes y diseños de proyectos. Cohere también es extra (llave de prueba, uso personal).
- La revisión de entregas usa `MotorRotativo.segunda_opinion()` (otro proveedor que el que trabajó).
- Cada petición debe caber en el tope de tokens (`contexto.py`); si agregas algo al mensaje de sistema, mide su tamaño.
- Repositorio público = código, habilidades, plantilla. Repositorio privado = solo la caja cifrada (`boveda.py`).
  Para GitHub se usa `MI_IA_GITHUB_TOKEN` si existe; si no, la sesión de `gh auth login`.
- Actions y Codespaces: solo pruebas y desarrollo de este proyecto. Las acciones usan `permissions: contents: read`,
  sin secretos y sin `pull_request_target`.
- Las pruebas de esta parte usan `pruebas_modo_pro/github_falso.py` y `test_openrouter.py`: mantenlos al día.
