"""El motor de Mi IA: todo lo que conecta a Qwen (en Ollama) con el resto del programa.

- ollama.py        conversación en streaming, herramientas nativas, razonamiento, capacidades, embeddings
- nube.py          modelos grandes de GitHub Models (gratis con límite) con filtro de privacidad y cuota
- herramientas.py  registro de herramientas y el bucle "el modelo pide → el programa ejecuta → el modelo sigue"
- conversacion.py  memoria de la plática: cabe en el contexto y resume lo viejo sola
- enrutador.py     elige qué modelo atiende cada pedido (rápido, general, código, visión, nube)
- servidor_falso.py un Ollama de mentira para probar todo sin descargar modelos
"""
