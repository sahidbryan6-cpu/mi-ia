"""Archivos terminados: Word, Excel y PowerPoint que abren bien y se ven bien.

El modelo no escribe XML de Office (se equivocaría): describe el documento en JSON y estos módulos lo
construyen con python-docx, openpyxl y python-pptx. Después se comprueba: se vuelve a abrir, se revisa
que el contenido esté, y si hay LibreOffice se convierte a PDF (y a imágenes) para revisarlo a la vista.

- word.py        documentos: portada, índice, títulos, párrafos, listas, tablas, imágenes, referencias
- excel.py       hojas: datos, fórmulas, formatos, totales, filtros, gráficas; recálculo con LibreOffice
- powerpoint.py  presentaciones: tema de colores, títulos, viñetas, imágenes, tablas, notas del orador
- verificar.py   abrir, extraer texto, contar elementos, convertir a PDF/PNG y detectar errores
"""
