"""Copia a Mi IA las habilidades (skills) de Claude Code instaladas en esta PC que le sirven para trabajar.

- Las que traen licencia libre (MIT o Apache 2.0) van a `habilidades_claude/` (se pueden publicar en el repositorio),
  cada una con su archivo LICENSE.txt original.
- Las que no traen licencia van solo a tu carpeta privada `%USERPROFILE%\\.mi_ia\\habilidades` (uso personal: sin
  licencia no hay permiso para redistribuirlas, así que nunca van al repositorio público).
- A cada una se le agrega descripción y palabras en español (INDICE_ES.json) para que Mi IA la encuentre cuando le
  escribes en español. Los archivos originales no se modifican.

Uso:  python herramientas\\instalar_habilidades.py          (copia o actualiza)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CLAUDE = Path.home() / ".claude"
PLUGINS = CLAUDE / "plugins" / "marketplaces"
PUBLICAS = RAIZ / "habilidades_claude"
PRIVADAS = Path.home() / ".mi_ia" / "habilidades"
IGNORAR = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "node_modules", ".DS_Store")

# nombre: (carpeta de origen, licencia del repositorio si la carpeta no la trae, descripción en español, palabras)
LIBRES = {
    "prompt-master": (CLAUDE / "skills/prompt-master", None,
                      "Escribir y mejorar prompts para otras IAs (ChatGPT, generadores de imágenes, agentes de código).",
                      ["prompt", "prompts", "instrucciones para una ia", "mejorar prompt", "prompt para midjourney"]),
    "vibesec": (CLAUDE / "skills/vibesec", None,
                "Programar páginas web seguras: login, permisos, bases de datos, subida de archivos, XSS e inyección SQL.",
                ["seguridad web", "seguro", "login", "contraseñas", "inyeccion sql", "xss", "vulnerabilidad", "permisos",
                 "subir archivos", "autenticacion"]),
    "systematic-debugging": (PLUGINS / "superpowers-dev/skills/systematic-debugging", PLUGINS / "superpowers-dev/LICENSE",
                             "Encontrar la causa real de un error paso a paso antes de cambiar código (no adivinar).",
                             ["error", "falla", "no funciona", "bug", "depurar", "arreglar error", "traceback",
                              "excepcion", "se rompe", "por que falla"]),
    "writing-plans": (PLUGINS / "superpowers-dev/skills/writing-plans", PLUGINS / "superpowers-dev/LICENSE",
                      "Escribir un plan de implementación detallado, con pasos chicos y cómo probar cada uno.",
                      ["plan", "planear", "planificar", "pasos", "plan de trabajo", "como hacerlo", "organizar proyecto"]),
    "executing-plans": (PLUGINS / "superpowers-dev/skills/executing-plans", PLUGINS / "superpowers-dev/LICENSE",
                        "Seguir un plan escrito paso por paso, comprobando cada uno antes de pasar al siguiente.",
                        ["seguir el plan", "ejecutar plan", "continuar proyecto", "siguiente paso"]),
    "verification-before-completion": (PLUGINS / "superpowers-dev/skills/verification-before-completion",
                                       PLUGINS / "superpowers-dev/LICENSE",
                                       "Comprobar de verdad (correr, probar, medir) antes de decir que algo quedó terminado.",
                                       ["comprobar", "verificar", "terminado", "probar que funciona", "revisar resultado"]),
    "test-driven-development": (PLUGINS / "superpowers-dev/skills/test-driven-development", PLUGINS / "superpowers-dev/LICENSE",
                                "Programar con pruebas primero: escribir la prueba, verla fallar, hacer el código y mejorarlo.",
                                ["pruebas", "prueba unitaria", "pytest", "tdd", "test", "tests", "probar codigo"]),
    "brainstorming": (PLUGINS / "superpowers-dev/skills/brainstorming", PLUGINS / "superpowers-dev/LICENSE",
                      "Convertir una idea vaga en un diseño claro haciendo preguntas y comparando opciones antes de construir.",
                      ["idea", "lluvia de ideas", "que puedo hacer", "opciones", "disenar idea", "propuesta"]),
    "design-taste-frontend": (PLUGINS / "taste-skill/skills/taste-skill", PLUGINS / "taste-skill/LICENSE",
                              "Diseñar páginas web y landing pages con buen gusto, que no parezcan plantilla genérica.",
                              ["pagina web bonita", "landing", "landing page", "diseno web", "portafolio", "que se vea profesional",
                               "sitio web", "interfaz"]),
    "redesign-existing-projects": (PLUGINS / "taste-skill/skills/redesign-skill", PLUGINS / "taste-skill/LICENSE",
                                   "Mejorar el diseño de una página o app que ya existe sin romper lo que funciona.",
                                   ["redisenar", "mejorar diseno", "se ve feo", "hacerla mas bonita", "renovar pagina"]),
    "minimalist-ui": (PLUGINS / "taste-skill/skills/minimalist-skill", PLUGINS / "taste-skill/LICENSE",
                      "Interfaces limpias y minimalistas estilo editorial.",
                      ["minimalista", "limpio", "sencillo", "elegante", "editorial"]),
    "full-output-enforcement": (PLUGINS / "taste-skill/skills/output-skill", PLUGINS / "taste-skill/LICENSE",
                                "Entregar el código completo, sin recortes ni '... resto igual'.",
                                ["codigo completo", "archivo completo", "sin recortar", "todo el codigo", "completo"]),
    "ui-ux-pro-max": (PLUGINS / "ui-ux-pro-max-skill/.claude/skills/ui-ux-pro-max", PLUGINS / "ui-ux-pro-max-skill/LICENSE",
                      "Guía grande de diseño de interfaces: estilos, paletas, tipografías, accesibilidad y gráficas.",
                      ["paleta de colores", "tipografia", "colores", "ux", "ui", "accesibilidad", "diseno de app",
                       "interfaz de usuario", "dashboard"]),
    "micro-interaction": (PLUGINS / "web-animation-skills/skills/micro-interaction", PLUGINS / "web-animation-skills/LICENSE",
                          "Microanimaciones para botones, formularios y avisos en páginas web.",
                          ["animacion", "animar boton", "microinteraccion", "efecto hover", "animaciones web"]),
    "60fps-animation": (PLUGINS / "web-animation-skills/skills/60fps-animation", PLUGINS / "web-animation-skills/LICENSE",
                        "Animaciones web fluidas a 60 cuadros por segundo, sin trabones.",
                        ["animacion fluida", "se traba", "lento", "60fps", "rendimiento animacion"]),
    "accessible-animation": (PLUGINS / "web-animation-skills/skills/accessible-animation", PLUGINS / "web-animation-skills/LICENSE",
                             "Animaciones que respetan a quien prefiere menos movimiento (accesibilidad).",
                             ["accesible", "accesibilidad", "reducir movimiento", "animacion accesible"]),
}

# Sin licencia: solo para la carpeta privada del usuario.
PRIVADAS_LISTA = {
    "api-and-interface-design": ("Diseñar APIs y la forma en que se hablan las partes de un programa.",
                                 ["api", "endpoint", "rest", "interfaz entre modulos", "contrato", "rutas del servidor"]),
    "code-review-and-quality": ("Revisar código como un experto: correcto, legible, seguro y fácil de mantener.",
                                ["revisar codigo", "revision de codigo", "calidad", "code review", "esta bien mi codigo"]),
    "code-simplification": ("Simplificar código que ya funciona para que sea más claro, sin cambiar lo que hace.",
                            ["simplificar", "limpiar codigo", "refactorizar", "codigo enredado", "mas claro"]),
    "debugging-and-error-recovery": ("Depurar con método: reproducir, aislar la causa, arreglar y comprobar.",
                                     ["depurar", "error", "bug", "falla", "no funciona", "se cae"]),
    "documentation-and-adrs": ("Documentar decisiones y el uso de un proyecto (README, por qué se eligió algo).",
                               ["documentacion", "documentar", "readme", "manual", "decision tecnica"]),
    "doubt-driven-development": ("Revisar con desconfianza cada decisión importante antes de darla por buena.",
                                 ["dudar", "revisar decision", "seguro que esta bien", "riesgo"]),
    "incremental-implementation": ("Construir en pasos chicos que se prueban uno por uno.",
                                   ["poco a poco", "por partes", "incremental", "paso a paso", "proyecto grande"]),
    "planning-and-task-breakdown": ("Partir un trabajo grande en tareas ordenadas y medibles.",
                                    ["dividir tareas", "plan", "tareas", "organizar", "por donde empiezo"]),
    "spec-driven-development": ("Escribir primero qué debe hacer el programa (especificación) y luego construirlo.",
                                ["especificacion", "requisitos", "que debe hacer", "alcance", "requerimientos"]),
    "security-and-hardening": ("Proteger un programa: validar entradas, guardar contraseñas bien, permisos y secretos.",
                               ["seguridad", "hackeo", "proteger", "contrasenas", "vulnerabilidades", "secretos"]),
    "performance-optimization": ("Hacer más rápido un programa o página midiendo primero dónde se tarda.",
                                 ["lento", "rapido", "optimizar", "rendimiento", "tarda mucho", "velocidad"]),
    "frontend-ui-engineering": ("Construir interfaces web accesibles, adaptables al celular y de calidad profesional.",
                                ["frontend", "html", "css", "react", "interfaz", "responsive", "celular"]),
    "git-workflow-and-versioning": ("Usar git bien: ramas, commits claros, versiones y conflictos.",
                                    ["git", "commit", "rama", "github", "versiones", "conflicto"]),
    "idea-refine": ("Pulir una idea en bruto hasta volverla un concepto claro y realizable.",
                    ["idea", "mejorar idea", "concepto", "proyecto nuevo"]),
    "source-driven-development": ("Basar cada decisión técnica en la documentación oficial, citándola.",
                                  ["documentacion oficial", "fuente", "como se usa", "libreria"]),
    "ci-cd-and-automation": ("Automatizar pruebas y publicación (integración continua, GitHub Actions).",
                             ["github actions", "ci", "automatizar", "despliegue", "pipeline"]),
    "observability-and-instrumentation": ("Agregar registros y métricas para saber qué pasa dentro de un programa.",
                                          ["logs", "registro", "metricas", "monitorear"]),
    "shipping-and-launch": ("Preparar un proyecto para publicarlo: lista de revisión, monitoreo y plan de regreso.",
                            ["publicar", "lanzar", "subir a produccion", "desplegar", "entregar proyecto"]),
    "constraint-driven-development": ("Fijar por escrito el nivel de calidad del proyecto y no bajarlo.",
                                      ["calidad", "reglas del proyecto", "estandares"]),
    "break-ui": ("Probar una pantalla con datos extremos (nombres largos, vacíos, emojis) para encontrar fallas.",
                 ["probar interfaz", "casos extremos", "datos raros", "se rompe la pagina"]),
    "mobile-native": ("Que una página web se sienta como app en el celular.",
                      ["celular", "movil", "app", "pwa", "pantalla del telefono"]),
    "emil-design-eng": ("Detalles finos de interfaces y animaciones que hacen que algo se sienta de calidad.",
                        ["detalles", "pulir interfaz", "componente", "animacion"]),
    "apple-design": ("Diseño y movimiento estilo Apple para la web: gestos, resortes y tipografía.",
                     ["estilo apple", "animacion fluida", "gestos", "deslizar"]),
    "animate": ("Crear una animación desde cero tomando las decisiones en el orden correcto.",
                ["animar", "animacion", "transicion", "movimiento"]),
    "pick-ui-library": ("Elegir la librería de componentes adecuada para una app web.",
                        ["libreria de componentes", "shadcn", "material ui", "que libreria uso"]),
    "manga-pro": ("Manga y cómic profesional: guion, viñetas, globos y onomatopeyas.",
                  ["manga", "comic", "vinetas", "historieta", "novela grafica"]),
}


def _copiar(origen: Path, destino: Path, licencia: Path | None = None) -> bool:
    if not (origen / "SKILL.md").exists():
        print(f"  (no está instalada: {origen})")
        return False
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(origen, destino, ignore=IGNORAR, symlinks=False)
    tiene = any(p.name.lower().startswith("licen") for p in destino.iterdir())
    if not tiene and licencia is not None and licencia.exists():
        shutil.copy2(licencia, destino / "LICENSE.txt")
    return True


def _indice(carpeta: Path, datos: dict[str, tuple[str, list[str]]]) -> None:
    archivo = carpeta / "INDICE_ES.json"
    indice = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    for nombre, (desc, palabras) in datos.items():
        if (carpeta / nombre / "SKILL.md").exists():
            indice[nombre] = {"descripcion_es": desc, "palabras": palabras}
    archivo.write_text(json.dumps(indice, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _nombre_real(carpeta: Path, nombre: str) -> str:
    """El nombre que declara el SKILL.md (Mi IA indexa por ese nombre)."""
    for linea in (carpeta / "SKILL.md").read_text(encoding="utf-8", errors="replace").splitlines()[:15]:
        if linea.startswith("name:"):
            return linea.split(":", 1)[1].strip().strip("'\"") or nombre
    return nombre


def main() -> int:
    copiadas_pub, copiadas_priv = {}, {}
    print("Habilidades con licencia libre ->", PUBLICAS)
    for nombre, (origen, licencia, desc, palabras) in LIBRES.items():
        if _copiar(origen, PUBLICAS / nombre, licencia):
            copiadas_pub[_nombre_real(PUBLICAS / nombre, nombre)] = (desc, palabras)
            if _nombre_real(PUBLICAS / nombre, nombre) != nombre:   # que la carpeta y el nombre coincidan
                real = _nombre_real(PUBLICAS / nombre, nombre)
                if (PUBLICAS / real).exists():
                    shutil.rmtree(PUBLICAS / real)
                (PUBLICAS / nombre).rename(PUBLICAS / real)
            print("  +", nombre)
    _indice(PUBLICAS, copiadas_pub)
    print("Habilidades sin licencia (solo en tu PC) ->", PRIVADAS)
    PRIVADAS.mkdir(parents=True, exist_ok=True)
    for nombre, (desc, palabras) in PRIVADAS_LISTA.items():
        if _copiar(CLAUDE / "skills" / nombre, PRIVADAS / nombre):
            copiadas_priv[_nombre_real(PRIVADAS / nombre, nombre)] = (desc, palabras)
            print("  +", nombre)
    _indice(PRIVADAS, copiadas_priv)
    print(f"Listo: {len(copiadas_pub)} en el repositorio y {len(copiadas_priv)} privadas. Reinicia Mi IA para que las vea.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
