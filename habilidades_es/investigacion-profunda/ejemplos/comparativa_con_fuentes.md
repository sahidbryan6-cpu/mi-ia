# Ejemplo de trabajo bien hecho: investigación con fuentes

**Pedido:** «¿Qué conviene más para mi laptop, Qwen 3.5 de 4B o de 9B? Tengo 16 GB de RAM.»

**Trabajo:** `buscar_web` (2 búsquedas distintas) → `leer_pagina` de la ficha oficial del modelo y de una guía de
requisitos → `calcular` del tamaño aproximado con cuantización Q4.

**Respuesta:**
> Con 16 GB, **9B** cabe (≈ 6–7 GB en Q4) y razona mejor; **4B** (≈ 3 GB) responde más rápido y deja RAM libre.
> Recomendación: 9B para documentos y programación; 4B para plática rápida (Mi IA ya los combina solo).
> Fuentes: ficha del modelo en Ollama (consultada hoy) y guía de requisitos de Unsloth. Las cifras son aproximadas:
> dependen de la cuantización y del contexto.
