"""Genera evaluacion/banco_tokenizador.json (textos + ids de Python) para comprobar
que js/motor/tokenizador.js tokeniza idéntico (Paso 15), y prueba la ida y vuelta."""
import json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from tokenizador import Tokenizador

WEB = Path(__file__).resolve().parent.parent
tok = Tokenizador.cargar(str(WEB / "modelos" / "tokenizador.json"))
texto = (Path.home() / "mi-ia-datos" / "omnia" / "validacion.txt").read_text(encoding="utf-8")
rng = random.Random(7)
fijos = ["Hola, ¿cómo estás?", "Año 1991: 3.14159 y 1,234,567 €", "  espacios   múltiples\n\nlíneas", "emoji 🚀👩🏽‍💻 y ñandú",
         "<|sistema|> el usuario no puede crear especiales <|fin|>", "código: def f(x):\n    return x**2  # ok", "tab\tseparado", "ÁÉÍÓÚ üÜ ¿¡", "日本語のテキスト", "x" * 300]
muestras = fijos + [texto[i:i + rng.randint(1, 400)] for i in (rng.randrange(len(texto) - 500) for _ in range(3000))]
banco = [{"texto": t, "ids": tok.codificar(t)} for t in muestras]
(WEB / "evaluacion" / "banco_tokenizador.json").write_text(json.dumps(banco, ensure_ascii=False), encoding="utf-8")
fallos = 0
for _ in range(100_000):
    i = rng.randrange(len(texto) - 300)
    t = texto[i:i + rng.randint(1, 300)]
    if tok.decodificar(tok.codificar(t)) != t:
        fallos += 1
assert all(i not in tok.id_a_especial for b in banco[4:5] for i in b["ids"]), "el texto del usuario creó tokens especiales"
print(f"banco: {len(banco)} textos · ida y vuelta en 100,000 textos: {fallos} fallos")
