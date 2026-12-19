---
name: tareas-programadas
description: Programar tareas para que Mi IA trabaje sola a cierta hora (diario, semanal, cada N horas o una vez) con el Programador de tareas de Windows, de forma segura. Úsala cuando pidan 'todos los días a las…', 'recuérdame', 'cada lunes revisa…'.
palabras: [todos los dias, cada semana, cada lunes, programa una tarea, recuerdame, a las 8, automaticamente, cuando no estoy]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Tareas programadas

Mi IA puede trabajar aunque el usuario no esté: a la hora indicada, Windows la abre, hace el pedido y deja un informe.

## Cómo se programa

Con `programar_tarea(nombre, cuando, pedido)`:

| `cuando` | Significa |
|---|---|
| `diario 08:00` | Todos los días a las 8 |
| `semanal lunes 18:30` | Cada lunes a las 6:30 p. m. |
| `cada 3 horas` | Cada 3 horas desde ahora |
| `una vez 2026-12-20 09:00` | Solo esa vez |
| `al iniciar sesion` | Cada vez que el usuario entra a Windows |

Ejemplo: `programar_tarea("resumen-tareas", "diario 07:30", "Revisa mi carpeta Escuela y dime qué entregas tengo esta semana")`.

Comandos para el usuario:
- `/programadas` muestra las tareas.
- `/quitar_programada nombre` borra una.

## Reglas de seguridad (las aplica el programa)

- Una tarea programada **no puede** borrar, publicar, enviar correos ni instalar: no hay nadie para autorizarlo. Si el pedido lo necesita, la tarea deja preparado el trabajo y el informe dice qué falta autorizar.
- Solo trabaja en las carpetas permitidas.
- Cada ejecución deja un informe en `.mi_ia\informes\` y queda en `/tareas`.

## Pasos

1. Confirma con el usuario: **qué**, **cuándo** y **qué hacer con el resultado** (solo informe, archivo o resumen al abrir Mi IA).
2. Programa la tarea y muestra la confirmación con la próxima hora de ejecución.
3. Recuerda: la PC debe estar encendida a esa hora (o la tarea corre al encenderla, si así se configuró).
