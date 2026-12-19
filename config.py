"""Configuración central de Mi IA. Todos los datos pesados van fuera de OneDrive."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = Path.home() / "mi-ia-datos"

# Datos de Wikipedia (texto libre, no es una IA)
WIKI_DIR = DATOS / "wikipedia"
WIKI_URL = "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/20231101.es/train-{:05d}-of-00013.parquet"
WIKI_PARTES = 13

# Corpus preparado
PASAJES = DATOS / "pasajes.jsonl"          # fragmentos para el buscador
TEXTO_GPT = DATOS / "texto_gpt.txt"        # texto para entrenar el cerebro
PALABRAS_POR_PASAJE = 80
PASAJES_POR_ARTICULO = 4
MB_TEXTO_GPT = 80                          # tamaño del texto de entrenamiento del GPT

# Buscador
INDICE_DIR = DATOS / "indice"

# Tokenizador BPE y cerebro GPT
TOKENIZADOR = DATOS / "bpe.json"
VOCAB_BPE = 8000
MB_TEXTO_BPE = 8
TOKENS_GPT = DATOS / "tokens_gpt.npy"
MODELO_GPT = DATOS / "gpt.pt"
# Medido en esta PC (i7-13620H, solo CPU): ~1 900 tokens/s con este tamaño (6.8 M de parámetros).
GPT = dict(capas=6, cabezas=8, dim=256, contexto=128, dropout=0.1)
GPT_LOTE = 48
GPT_HILOS = 8

# Intenciones (charla)
INTENCIONES_JSON = RAIZ / "datos" / "intenciones.json"
MODELO_INTENCIONES = DATOS / "intenciones.npz"

# Visión (red convolucional propia entrenada con CIFAR-10)
VISION_DIR = DATOS / "vision"
MODELO_VISION = DATOS / "vision.pt"

# Archivos subidos y creados (imágenes, documentos)
ARCHIVOS = DATOS / "archivos"
MAX_SUBIDA_MB = 4096  # sin límite práctico (uso personal)

# Memoria persistente: lo que el usuario pide recordar (solo en esta PC)
MEMORIA = DATOS / "memoria.json"

# Cerebro conversacional local (Ollama): gratis, sin internet, sin límites de uso
OLLAMA_URL = "http://127.0.0.1:11434"
MODELOS_LLM = ["qwen3.5:9b", "qwen3.5:4b", "qwen2.5:7b", "qwen3.5:2b", "qwen2.5:3b"]   # preferencia; se usa el primero que quepa en la RAM
MODELOS_VISION_LLM = ["qwen3.5:9b", "qwen3.5:4b", "gemma3:4b"]           # describir fotos con detalle (el primero instalado)

# Versión 7 (modo_pro.asistente): herramientas, plan, criterios medidos, revisión e informe para todo pedido de trabajo.
# Ponlo en False para volver al comportamiento anterior sin tocar nada más.
USAR_V7 = True
LLM_MANTENER = "10m"                        # minutos que el modelo queda en RAM tras responder (luego la libera)
LLM_CONTEXTO = 8192                           # memoria de la conversación (tokens que el modelo lee de una vez)

# Servidor
PUERTO = 8765
