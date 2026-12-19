# Ejemplo de trabajo bien hecho: exposición completa (carril proyecto)

**Pedido:** «Prepara mi exposición de modelo OSI: un Word con 4 secciones y una presentación de 6 diapositivas con notas.»

**Criterios que se definieron:** Word (.docx) con 4 secciones; presentación (.pptx) de 6 diapositivas; notas del orador.

**Plan mostrado al usuario:**
1. Crear el Word con las 4 secciones — comprobación: abre y tiene los 4 títulos.
2. Crear la presentación — comprobación: 6 diapositivas con notas.
3. Revisar los dos archivos contra lo pedido.

**Trabajo:**
- `marcar_paso(1, "en_curso")` → `crear_word("modelo_osi.docx", …)` → «modelo_osi.docx: bien. 4 títulos, 2 páginas».
- `marcar_paso(1, "hecho", "2 páginas")`, `marcar_paso(2, "en_curso")` → `crear_presentacion("modelo_osi.pptx", …)`
  → «6 diapositivas, 6 con notas».
- `marcar_paso(3, "en_curso")` → `revisar_archivo` de ambos → bien → `marcar_paso(3, "hecho")`.

**Respuesta final:**

> Tu exposición del modelo OSI está lista:
> - **modelo_osi.docx**: 4 secciones (Introducción, Las siete capas, Relación con TCP/IP, Conclusiones), 2 páginas.
> - **modelo_osi.pptx**: 6 diapositivas con notas del orador (qué decir en cada una).
>
> ✓ Comprobado: los dos archivos abren; el Word tiene los 4 títulos y la presentación las 6 diapositivas con notas.
> Supuse: un ejemplo de diagnóstico por capas en la diapositiva 5; quítalo si tu profesor pidió solo teoría.

**Por qué está bien:** criterios medidos, plan visible, cada paso comprobado, respuesta corta con el dato clave y una
suposición declarada.
