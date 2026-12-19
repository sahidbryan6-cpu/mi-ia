"""Biblioteca de habilidades: recetas paso a paso para cada tipo de trabajo.

Una habilidad es una carpeta con un SKILL.md (encabezado con `name` y `description`, y las instrucciones),
y a veces scripts, plantillas o referencias. Es el mismo formato que usan las habilidades de Claude, así que
las que tienen licencia libre se pueden instalar tal cual.

- cargador.py  descubre habilidades, elige la adecuada para cada pedido y carga solo lo que cabe
- instalar.py  instala, valida y desinstala habilidades (carpetas, .zip o .skill)
"""
