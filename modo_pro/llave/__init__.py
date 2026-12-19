"""La llave y la caja: usar Mi IA desde cualquier lugar sin que el cerebro ni los datos salgan desprotegidos.

- La LLAVE es la PC del usuario: Ollama + Qwen + cerebro.py + modo profesional + la clave de cifrado.
- La CAJA son los datos (memoria, conversaciones, tareas, habilidades propias), cifrados con AES-256-GCM.
  Pueden vivir en una carpeta sincronizada (Google Drive, OneDrive, un repositorio privado): sin la llave
  son ilegibles.
- La PUERTA es un túnel (Tailscale o Cloudflare Tunnel) hacia el servidor de Mi IA, nunca hacia Ollama.

- cifrado.py   clave, cifrado autenticado, protección de la clave en Windows (DPAPI) y respaldo con frase
- caja.py      guardar y restaurar los datos cifrados, incremental y comprobado
- servidor.py  la página y la API con tokens, PIN para lo peligroso, límites y respuestas en streaming
- tunel.py     detectar y revisar Tailscale / Cloudflare Tunnel, y que Ollama no esté expuesto
- arranque.py  al encender la PC con internet: Ollama, servidor y túnel listos solos
"""
