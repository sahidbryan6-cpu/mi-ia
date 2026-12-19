---
name: leer-pdf
description: Leer PDF: texto, tablas, PDF escaneados (con OCR) y PDF con contraseña. Úsala cuando el usuario comparta un PDF o pida resumir, buscar o sacar datos de uno.
palabras: [pdf, lee el pdf, resume el pdf, pdf escaneado, tablas del pdf, extraer del pdf]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Leer PDF

## Pasos

1. `leer_pdf(ruta)` devuelve el texto por página y avisa qué páginas **no tienen texto** (escaneadas).
2. Para las páginas escaneadas, `leer_pdf` usa OCR (Tesseract en español e inglés) y da la confianza. Si la confianza es menor a 70 %, dilo: puede haber errores.
3. Para **tablas**, usa `ejecutar_python` con pdfplumber:

```python
import pdfplumber
with pdfplumber.open("archivo.pdf") as pdf:
    for i, pagina in enumerate(pdf.pages, 1):
        for tabla in pagina.extract_tables():
            print(i, tabla[:5])
```

4. Si el PDF es largo (más de 30 páginas), no lo leas todo de golpe: lee el índice o la primera página, decide qué partes importan y lee esas.
5. Si tiene contraseña, pide que el usuario la escriba él en la página de permisos (nunca la guardes en la memoria).

## Al responder

- Cita la página: "(pág. 12)".
- Si resumes, sigue la estructura real del documento, no la inventes.
- Si algo no se pudo leer (página dañada, OCR malo), dilo.

## Más funciones

Unir, dividir, rotar, marcas de agua, llenar formularios: usa `usar_habilidad("pdf")` (la habilidad avanzada con scripts).
