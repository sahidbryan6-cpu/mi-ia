---
nombre: crear-skill
descripcion: Crear una skill nueva del usuario.
origen: adaptada de anthropic-skills:skill-creator
---

# Crear una skill

Adaptada de la skill skill-creator.

1. Entrevista breve: ¿qué tarea repite el usuario?, ¿con qué palabras la pide?, ¿cómo se ve un resultado bueno y uno malo?
2. Escribe la skill en Markdown con encabezado:
   ---
   nombre: (minúsculas-con-guiones)
   descripcion: (una línea: qué hace y cuándo usarla)
   ---
3. Cuerpo: pasos numerados, concretos y verificables. Incluye un ejemplo de entrada y salida esperada. Máximo unas 60 líneas.
4. Disparadores: 3 a 8 frases con las que el usuario lo pediría (con y sin acentos).
5. La skill del usuario se guarda solo en su dispositivo (IndexedDB) y se puede exportar como .md.
6. Prueba: genera dos peticiones de ejemplo y confirma que la skill se carga y cambia la respuesta.
7. Nunca incluyas en una skill contraseñas, claves ni datos personales.
