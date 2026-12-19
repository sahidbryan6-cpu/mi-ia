---
name: crear-habilidad
description: Crear una habilidad nueva para Mi IA (una receta reutilizable) a partir de un trabajo que se repite: estructura de SKILL.md, descripción que se active bien, pasos, comprobación y prueba. Úsala cuando el usuario quiera enseñarle a Mi IA a hacer algo siempre igual.
palabras: [crea una habilidad, nueva habilidad, enseñale a hacer, receta, siempre haz esto asi, skill]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Crear una habilidad

Una habilidad es una carpeta con un `SKILL.md`. Sirve para lo que se repite: "mis reportes de Sistemas Operativos siempre llevan esta estructura", "los videos para mis clientes siempre van así".

## Estructura

```
mi-habilidad/
  SKILL.md        (obligatorio)
  plantilla.docx  (opcional)
  scripts/        (opcional, se ejecutan con permiso)
```

`SKILL.md`:

```markdown
---
name: reporte-sistemas-operativos
description: Hacer los reportes de la materia Sistemas Operativos con la estructura que pide el profesor. Úsala cuando pida un reporte de Sistemas Operativos, un tema de la materia o una práctica de Debian.
palabras: [reporte de sistemas operativos, practica de debian, tema v, tema vi]
license: Propia
---

# Reporte de Sistemas Operativos

## Estructura que pide el profesor
1. Portada con …
## Pasos
## Comprobación
```

## Cómo escribir una buena descripción

La descripción decide **cuándo** se usa la habilidad. Debe decir qué hace y en qué pedidos aplica, con las palabras que el usuario realmente usa. Agrega `palabras` con frases en español.

## Pasos

1. Pide al usuario un ejemplo de un trabajo que salió bien y lo que siempre corrige.
2. Escribe el `SKILL.md`:
   - pasos concretos;
   - formato exacto;
   - lista de comprobación;
   - errores comunes.
3. Instálala: `/habilidad instalar <carpeta>` la valida y la copia a `.mi_ia\habilidades`.
4. Pruébala con un pedido real y mira si se activó (Mi IA dice qué habilidad usó).
5. Mejórala con lo que salió mal.

Para crear habilidades más avanzadas (con evaluaciones), usa `usar_habilidad("skill-creator")`.
