# Ficha de datos de entrenamiento — modelo «diminuto»

## Resumen
Modelo decodificador de 18.9 M de parámetros (8 capas, d=384, 6 cabezas, 2 cabezas KV,
SwiGLU 1024, RoPE, RMSNorm), entrenado desde cero en CPU (i7-13620H) con PyTorch.
Tokenizador BPE de bytes propio, vocabulario 16 384 (16 117 fusiones + 256 bytes + 11 especiales).

## Fuentes
| Fuente | Licencia | Tamaño usado |
|---|---|---|
| Wikipedia en español, volcado 2023-11-01 (dataset `wikimedia/wikipedia`, `20231101.es`) | CC BY-SA 4.0 | 40 MB de texto (26 349 artículos), 9.6 M de tokens |

Validación: 1 MB del final del corpus (596 artículos, 240 121 tokens), nunca vistos al entrenar.

## Filtros
- Artículos de al menos 200 caracteres.
- Texto ya limpiado por `scripts/preparar.py` de Mi IA (sin marcado wiki).

## Datos de post-entrenamiento
Ninguno todavía. No se usaron salidas de otras IAs.

## Limitaciones conocidas
- Corpus pequeño y enciclopédico: el modelo escribe estilo enciclopedia y no sigue
  instrucciones; por eso ÓMNIA cita fuentes y verifica.
- Conocimiento hasta noviembre de 2023.
