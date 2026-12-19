"""Llave y caja: cifrado, respaldo con frase, caja incremental y restaurable, servidor con tokens/PIN/SSE,
túnel y arranque."""
import json
import platform
import threading
import time
import urllib.error
import urllib.request

import pytest

from modo_pro.llave import arranque, tunel
from modo_pro.llave.caja import Caja
from modo_pro.llave.cifrado import (ErrorCaja, cargar_clave, cargar_o_crear, cifrar, descifrar, exportar_respaldo,
                                    generar_clave, guardar_clave, huella, importar_respaldo)
from modo_pro.llave.servidor import Fichas, ServidorLlave


# ---------------------------------------------------------------------------- cifrado
def test_cifrar_descifrar_y_detectar_alteraciones():
    clave = generar_clave()
    blob = cifrar(clave, b"memoria de Ana", b"archivo1")
    assert blob.startswith(b"MIACAJA1") and b"Ana" not in blob
    assert descifrar(clave, blob, b"archivo1") == b"memoria de Ana"
    alterado = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(ErrorCaja, match="alterado"):
        descifrar(clave, alterado, b"archivo1")
    with pytest.raises(ErrorCaja):
        descifrar(generar_clave(), blob, b"archivo1")
    with pytest.raises(ErrorCaja):
        descifrar(clave, blob, b"otro-nombre")       # no se puede cambiar un blob por otro
    assert cifrar(clave, b"x") != cifrar(clave, b"x")   # nonce distinto cada vez


def test_respaldo_con_frase():
    clave = generar_clave()
    texto = exportar_respaldo(clave, "caballo correcto batería grapa")
    assert texto.startswith("MIA-LLAVE-1:")
    assert importar_respaldo(texto, "caballo correcto batería grapa") == clave
    with pytest.raises(ErrorCaja, match="frase no es la correcta"):
        importar_respaldo(texto, "otra frase cualquiera larga")
    with pytest.raises(ErrorCaja, match="al menos 12"):
        exportar_respaldo(clave, "corta")


def test_guardar_y_cargar_clave(tmp_path):
    clave, nueva = cargar_o_crear(tmp_path / "llave" / "llave.bin")
    assert nueva and len(clave) == 32
    assert cargar_o_crear(tmp_path / "llave" / "llave.bin") == (clave, False)
    if platform.system() == "Windows":
        # En Windows la llave se protege con DPAPI (cifrada con la cuenta del usuario), no con permisos 600
        assert (tmp_path / "llave" / "llave.bin").read_bytes().startswith(b"DPAPI")
    else:
        assert oct((tmp_path / "llave" / "llave.bin").stat().st_mode)[-3:] == "600"
    (tmp_path / "rota.bin").write_bytes(b"basura")
    with pytest.raises(ErrorCaja):
        cargar_clave(tmp_path / "rota.bin")
    assert huella(clave) == huella(clave) and huella(clave) != huella(generar_clave())


# ---------------------------------------------------------------------------- caja
def _datos(base):
    (base / "conversaciones").mkdir(parents=True)
    (base / "personal.json").write_text('{"hechos": [{"texto": "Estudia en el ITSEJEMPLO"}]}', encoding="utf-8")
    (base / "conversaciones" / "principal.json").write_text('{"mensajes": []}', encoding="utf-8")
    (base / "llave").mkdir()
    (base / "llave" / "llave.bin").write_bytes(b"secreto")
    (base / "respaldos").mkdir()
    (base / "respaldos" / "x.py").write_text("viejo", encoding="utf-8")


def test_caja_guarda_cifrado_incremental_y_sin_la_llave(tmp_path):
    datos, carpeta = tmp_path / "datos", tmp_path / "Drive" / "caja"
    _datos(datos)
    clave = generar_clave()
    c = Caja(datos, carpeta, clave)
    r = c.guardar()
    assert (r.copiados, r.version) == (2, 1)
    todo = b"".join(p.read_bytes() for p in carpeta.rglob("*") if p.is_file())
    assert b"ITSEJEMPLO" not in todo and b"secreto" not in todo and b"principal.json" not in todo
    assert json.loads((carpeta / "caja.json").read_text())["llave"] == huella(clave)
    r = c.guardar()
    assert (r.copiados, r.sin_cambio, r.version) == (0, 2, 1)
    (datos / "personal.json").write_text('{"hechos": []}', encoding="utf-8")
    (datos / "conversaciones" / "principal.json").unlink()
    r = c.guardar()
    assert (r.copiados, r.borrados, r.version) == (1, 1, 2)
    assert len(list((carpeta / "objetos").iterdir())) == 1   # los blobs viejos se borran


def test_restaurar_en_otra_pc_y_conservar_cambios_locales(tmp_path):
    datos, carpeta = tmp_path / "datos", tmp_path / "caja"
    _datos(datos)
    clave = generar_clave()
    Caja(datos, carpeta, clave).guardar()
    nueva_pc = tmp_path / "nueva"
    r = Caja(nueva_pc, carpeta, clave).restaurar()
    assert r.copiados == 2 and "ITSEJEMPLO" in (nueva_pc / "personal.json").read_text(encoding="utf-8")
    time.sleep(0.01)
    (nueva_pc / "personal.json").write_text('{"hechos": ["más nuevo"]}', encoding="utf-8")
    r = Caja(nueva_pc, carpeta, clave).restaurar()
    assert r.conflictos and (nueva_pc / r.conflictos[0]).read_text(encoding="utf-8") == '{"hechos": ["más nuevo"]}'
    with pytest.raises(ErrorCaja, match="otra llave"):
        Caja(nueva_pc, carpeta, generar_clave()).restaurar()


# ---------------------------------------------------------------------------- servidor
class _AsistenteFalso:
    def __init__(self, pedir_permiso=False, riesgo="EJECUCION"):
        self.pedir, self.riesgo, self.respuestas = pedir_permiso, riesgo, []

    def responder(self, mensaje, conversacion, al_evento, permitir, remoto, cancelar):
        al_evento("estado", {"texto": "pensando"})
        for t in ("Hola ", "desde ", "la llave."):
            al_evento("texto", {"t": t})
        if self.pedir:
            self.respuestas.append(permitir({"texto": "ejecutar: python -m pytest", "riesgo": self.riesgo}))
        return f"Hola desde la llave. remoto={remoto}"


def _pedir(url, ruta, token=None, cuerpo=None, origen=None):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode()
    req = urllib.request.Request(url + ruta, data=datos, method="POST" if datos is not None else "GET")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if origen:
        req.add_header("Origin", origen)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def _eventos(texto):
    salida = []
    for bloque in texto.strip().split("\n\n"):
        lineas = dict(l.split(": ", 1) for l in bloque.splitlines())
        salida.append((lineas["event"], json.loads(lineas["data"])))
    return salida


@pytest.fixture
def servidor(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>Mi IA</h1>", encoding="utf-8")
    fichas = Fichas(tmp_path / "fichas.json")
    srv = ServidorLlave(_AsistenteFalso(), fichas, web, puerto=0, origenes=["https://ana.github.io"], ollama_vivo=lambda: True,
                        segundos_permiso=5, limite_por_minuto=30)
    srv.iniciar()
    yield srv, fichas
    srv.detener()


def test_salud_sin_token_y_pagina_con_cabeceras(servidor):
    srv, _ = servidor
    codigo, cab, cuerpo = _pedir(srv.url, "/salud")
    assert codigo == 200 and json.loads(cuerpo) == {"llave": "conectada", "version": "9.0", "ollama": True}
    codigo, cab, cuerpo = _pedir(srv.url, "/")
    assert codigo == 200 and "<h1>Mi IA</h1>" in cuerpo and "frame-ancestors 'none'" in cab["Content-Security-Policy"]
    assert cab["X-Content-Type-Options"] == "nosniff"
    assert _pedir(srv.url, "/../fichas.json")[0] == 404


def test_sin_token_no_hay_conversacion(servidor):
    srv, fichas = servidor
    assert _pedir(srv.url, "/api/conversar", cuerpo={"mensaje": "hola"})[0] == 401
    assert _pedir(srv.url, "/api/conversar", token="inventado", cuerpo={"mensaje": "hola"})[0] == 401
    assert _pedir(srv.url, "/api/estado", token="inventado")[0] == 401


def test_conversar_en_streaming(servidor):
    srv, fichas = servidor
    token = fichas.crear_token("local")
    codigo, cab, cuerpo = _pedir(srv.url, "/api/conversar", token=token, cuerpo={"mensaje": "hola"})
    assert codigo == 200 and cab["Content-Type"].startswith("text/event-stream")
    ev = _eventos(cuerpo)
    assert [e for e, _ in ev] == ["estado", "texto", "texto", "texto", "fin"]
    assert "".join(d["t"] for e, d in ev if e == "texto") == "Hola desde la llave."
    assert ev[-1][1]["texto"].endswith("remoto=False")
    assert json.loads(_pedir(srv.url, "/api/estado", token=token)[2])["acceso"] == "local"


def test_cors_solo_para_paginas_permitidas(servidor):
    srv, _ = servidor
    _, cab, _ = _pedir(srv.url, "/salud", origen="https://ana.github.io")
    assert cab.get("Access-Control-Allow-Origin") == "https://ana.github.io"
    _, cab, _ = _pedir(srv.url, "/salud", origen="https://malo.example")
    assert "Access-Control-Allow-Origin" not in cab


def _conversar_en_hilo(url, token):
    salida = {}
    hilo = threading.Thread(target=lambda: salida.setdefault("r", _pedir(url, "/api/conversar", token=token, cuerpo={"mensaje": "corre pruebas"})))
    hilo.start()
    return hilo, salida


def _esperar_pendiente(srv):
    for _ in range(100):
        if srv.pendientes:
            return next(iter(srv.pendientes))
        time.sleep(0.05)
    raise AssertionError("no apareció la pregunta de permiso")


def test_permiso_remoto_pide_pin_y_bloquea_tras_intentos(servidor):
    srv, fichas = servidor
    srv.asistente = _AsistenteFalso(pedir_permiso=True)
    fichas.poner_pin("4321")
    token = fichas.crear_token("remoto")
    hilo, salida = _conversar_en_hilo(srv.url, token)
    id_ = _esperar_pendiente(srv)
    assert srv.pendientes[id_].necesita_pin
    assert _pedir(srv.url, "/api/permiso", token=token, cuerpo={"id": id_, "si": True, "pin": "0000"})[0] == 403
    assert _pedir(srv.url, "/api/permiso", token=token, cuerpo={"id": id_, "si": True, "pin": "4321"})[0] == 200
    hilo.join(10)
    assert srv.asistente.respuestas == [True]
    eventos = _eventos(salida["r"][2])
    permiso = [d for e, d in eventos if e == "permiso"][0]
    assert permiso["necesita_pin"] and permiso["riesgo"] == "EJECUCION" and eventos[-1][1]["texto"].endswith("remoto=True")
    for _ in range(5):
        fichas.verificar_pin("9999")
    ok, motivo = fichas.verificar_pin("4321")
    assert not ok and "bloqueado" in motivo


def test_permiso_local_no_pide_pin_y_sin_respuesta_es_no(servidor):
    srv, fichas = servidor
    srv.asistente = _AsistenteFalso(pedir_permiso=True)
    srv.segundos_permiso = 0.5
    token = fichas.crear_token("local")
    hilo, salida = _conversar_en_hilo(srv.url, token)
    id_ = _esperar_pendiente(srv)
    assert not srv.pendientes[id_].necesita_pin
    hilo.join(10)
    assert srv.asistente.respuestas == [False]
    assert _pedir(srv.url, "/api/permiso", token=token, cuerpo={"id": id_, "si": True})[0] == 404


def test_limite_de_peticiones(servidor):
    srv, fichas = servidor
    srv.limite = 3
    token = fichas.crear_token("local")
    codigos = [_pedir(srv.url, "/api/estado", token=token)[0] for _ in range(5)]
    assert codigos == [200, 200, 200, 429, 429]


def test_cuerpo_demasiado_grande_y_json_roto(servidor):
    srv, fichas = servidor
    token = fichas.crear_token("local")
    assert _pedir(srv.url, "/api/conversar", token=token, cuerpo={"mensaje": "x" * 300000})[0] == 413
    req = urllib.request.Request(srv.url + "/api/conversar", data=b"{no json", method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=5)
    assert e.value.code == 400


def test_pin_y_tokens_validos():
    import tempfile
    f = Fichas(tempfile.mkdtemp() + "/f.json")
    with pytest.raises(ValueError):
        f.poner_pin("12ab")
    assert f.verificar_pin("1234")[1].startswith("Todavía no hay PIN")
    t1 = f.crear_token("remoto")
    t2 = f.crear_token("remoto")
    assert f.tipo_de(t1) is None and f.tipo_de(t2) == "remoto"   # el token anterior deja de servir
    assert t2 not in open(f.archivo).read()   # solo se guarda la huella, nunca el token


# ---------------------------------------------------------------------------- túnel y arranque
def test_estado_tailscale_y_cloudflared():
    activo = tunel.estado_tailscale(json.dumps({"BackendState": "Running", "Self": {"DNSName": "laptop-ana.tail1234.ts.net.",
                                                                                     "TailscaleIPs": ["100.64.0.5"], "Online": True}}))
    assert activo.activo and activo.direccion == "https://laptop-ana.tail1234.ts.net"
    assert tunel.comando_tailscale_serve() == ["tailscale", "serve", "--bg", "8765"]
    texto = tunel.instrucciones({"tailscale": "C:/tailscale.exe"})
    assert "tailscale serve --bg 8765" in texto and "Nunca uses 'tailscale funnel'" in texto
    assert not tunel.estado_tailscale(json.dumps({"BackendState": "Stopped"})).activo
    assert tunel.direccion_cloudflared("INF |  https://raro-gato-azul.trycloudflare.com  |") == "https://raro-gato-azul.trycloudflare.com"
    assert tunel.comando_cloudflared()[-1] == "http://127.0.0.1:8765"


@pytest.mark.parametrize("host,seguro", [("", True), ("127.0.0.1:11434", True), ("localhost", True), ("0.0.0.0", False),
                                         ("0.0.0.0:11434", False), ("192.168.1.20", False)])
def test_ollama_nunca_expuesto(host, seguro):
    ok, aviso = tunel.revisar_ollama_expuesto({"OLLAMA_HOST": host})
    assert ok is seguro and (ok or "PELIGRO" in aviso)


def test_arranque():
    assert arranque.hay_internet(lambda d, t: object())
    assert not arranque.hay_internet(lambda d, t: (_ for _ in ()).throw(OSError()))
    llamadas = []
    assert not arranque.esperar_internet(20, 10, conectar=lambda d, t: (_ for _ in ()).throw(OSError()), dormir=llamadas.append)
    s = arranque.script_inicio(r"C:\Python\python.exe", r"C:\MiIA", origenes=["https://ana.github.io"], usar_cloudflared=True)
    assert r"C:\Python\pythonw.exe" in s and "--origen https://ana.github.io" in s and "Test-Connection" in s and "cloudflared" in s
    assert "0.0.0.0" not in s
    assert arranque.comando_no_suspender() == ["powercfg", "/change", "standby-timeout-ac", "0"]


def test_caja_guardar_como_tarea_programada(tmp_path):
    from modo_pro.nucleo.config import Config
    from modo_pro.programador import Programador, TareaProgramada
    config = Config(datos=str(tmp_path / "datos"), carpeta_caja=str(tmp_path / "caja"))
    p = Programador(config, comandos=None, sistema="Linux")
    tareas = {"respaldo-caja": TareaProgramada("respaldo-caja", "diario 23:00", "/caja guardar", str(tmp_path))}
    p._guardar(tareas)
    assert "Todavía no hay llave" in p.correr("respaldo-caja")
    (tmp_path / "datos" / "personal.json").write_text('{"hechos": []}', encoding="utf-8")
    cargar_o_crear(config.ruta("llave", "llave.bin"))
    assert "archivos copiados" in p.correr("respaldo-caja")
    assert p.listar()[0].resultado == "éxito" and list((tmp_path / "datos" / "informes").glob("respaldo-caja-*.md"))


class _AsistenteLento:
    def __init__(self):
        self.activos, self.maximo = 0, 0
        self.candado = threading.Lock()

    def responder(self, mensaje, conversacion, al_evento, permitir, remoto, cancelar):
        with self.candado:
            self.activos += 1
            self.maximo = max(self.maximo, self.activos)
        time.sleep(0.4)
        with self.candado:
            self.activos -= 1
        return f"listo {mensaje}"


def test_dos_pedidos_a_la_vez_se_atienden_en_orden(servidor):
    srv, fichas = servidor
    srv.asistente = _AsistenteLento()
    token = fichas.crear_token("local")
    salidas = [None, None]

    def pedir(i):
        salidas[i] = _pedir(srv.url, "/api/conversar", token=token, cuerpo={"mensaje": str(i)})

    hilos = [threading.Thread(target=pedir, args=(i,)) for i in range(2)]
    for h in hilos:
        h.start()
        time.sleep(0.05)
    for h in hilos:
        h.join(10)
    assert srv.asistente.maximo == 1
    assert all(s[0] == 200 and "listo" in s[2] for s in salidas)
    assert "terminando otro pedido" in salidas[1][2]


def test_arranque_crea_el_script_y_el_registro(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert arranque.main(["--crear", "--carpeta", str(tmp_path)]) == 0
    script = (tmp_path / "iniciar_mi_ia.ps1").read_text(encoding="utf-8-sig")
    assert "modo_pro.llave.servidor" in script and "Test-Connection" in script
    salida = capsys.readouterr().out
    assert "Register-ScheduledTask -TaskPath '\\MiIA\\' -TaskName 'arranque'" in salida and "-AtLogOn" in salida
    assert "powercfg /change standby-timeout-ac 0" in salida
