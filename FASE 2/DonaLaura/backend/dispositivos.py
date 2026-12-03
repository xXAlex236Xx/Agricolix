# ==========================================================
# AGRICOLIX - CELULARES VINCULADOS POR QR (FUNCIÓN EXPERIMENTAL)
# Abre un túnel seguro de Cloudflare hacia el PC y genera un código
# de un solo uso. El celular escanea el QR, canjea el código y abre
# su propia sesión: misma base de datos y mismos permisos que el PC.
# Solo existe con el modo desarrollador activo.
# ==========================================================
import atexit
import hashlib
import hmac
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.request

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

import seguridad
from database import conectar_bd
from seguridad import COOKIE

router = APIRouter(tags=["Funciones experimentales"])
MINUTOS_CODIGO = 3
DIAS_SESION_CELULAR = 30
MAX_FALLOS = 20
CLAVE_DESARROLLADOR = "1490"
MAX_FALLOS_CLAVE = 5
URL_CLOUDFLARED = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
PUERTO_TUNEL = 5174  # lo atiende servidor_web.py solo mientras el modo desarrollador está activo
URL_TUNEL = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")


# ==========================================================
# TÚNEL
# ==========================================================
class Tunel:
    """Mantiene un único proceso cloudflared. Estados: apagado, descargando, iniciando, listo, error."""

    def __init__(self):
        self.bloqueo = threading.Lock()
        self.estado = "apagado"
        self.url = None
        self.mensaje = ""
        self.proceso = None

    def ejecutable(self):
        return seguridad.carpeta_local() / "cloudflared.exe"

    def vivo(self):
        return self.proceso is not None and self.proceso.poll() is None

    def describir(self):
        if self.estado == "listo" and not self.vivo():
            self.estado, self.url, self.mensaje = "error", None, "La conexión se cerró. Vuelve a intentarlo."
            seguridad.olvidar_origenes_externos()
        return {"estado": self.estado, "url": self.url, "mensaje": self.mensaje}

    def iniciar(self):
        with self.bloqueo:
            if self.estado in ("descargando", "iniciando") or (self.estado == "listo" and self.vivo()):
                return
            self.estado, self.url, self.mensaje = "descargando", None, ""
        threading.Thread(target=self._levantar, daemon=True).start()

    def detener(self):
        self.estado, self.url, self.mensaje = "apagado", None, ""
        seguridad.olvidar_origenes_externos()
        if self.vivo():
            self.proceso.terminate()
        self.proceso = None

    def _descargar(self, destino):
        destino.parent.mkdir(parents=True, exist_ok=True)
        parte = destino.with_suffix(".parte")
        with urllib.request.urlopen(URL_CLOUDFLARED, timeout=60) as origen, open(parte, "wb") as salida:
            while bloque := origen.read(1 << 16):
                salida.write(bloque)
        if parte.stat().st_size < 5_000_000:
            parte.unlink(missing_ok=True)
            raise OSError("descarga incompleta")
        os.replace(parte, destino)

    def _levantar(self):
        try:
            exe = self.ejecutable()
            if not exe.is_file():
                self._descargar(exe)
        except (OSError, ValueError):
            self.estado, self.mensaje = "error", "No se pudo descargar el componente de conexión. Revisa la conexión a internet del PC."
            return
        self.estado = "iniciando"
        try:
            self.proceso = subprocess.Popen(
                [str(exe), "tunnel", "--url", f"http://127.0.0.1:{PUERTO_TUNEL}", "--no-autoupdate"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            self.estado, self.mensaje = "error", "No se pudo iniciar la conexión segura."
            return
        proceso = self.proceso
        threading.Thread(target=self._leer, args=(proceso,), daemon=True).start()
        limite = time.time() + 60
        while time.time() < limite and self.estado == "iniciando":
            time.sleep(0.4)
        if self.estado == "iniciando":
            self.estado, self.mensaje = "error", "La conexión segura tardó demasiado. Inténtalo de nuevo."
            proceso.terminate()

    def _leer(self, proceso):
        # cloudflared informa la dirección pública por su salida de errores; hay que seguir leyendo
        # hasta que termine para que el proceso no se bloquee.
        for linea in proceso.stderr:
            if self.url is None and proceso is self.proceso:
                m = URL_TUNEL.search(linea)
                if m and seguridad.permitir_origen_externo(m.group(0)):
                    self.url, self.estado = m.group(0), "listo"
        if proceso is self.proceso and self.estado in ("listo", "iniciando"):
            self.estado, self.url, self.mensaje = "error", None, "La conexión se cerró. Vuelve a intentarlo."
            seguridad.olvidar_origenes_externos()


TUNEL = Tunel()
atexit.register(TUNEL.detener)


def _exigir_modo_desarrollador():
    # Con el modo apagado la función no existe: se responde como una ruta desconocida.
    if not seguridad.modo_desarrollador():
        TUNEL.detener()
        raise HTTPException(404, "Not Found")


def _hash(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


# ==========================================================
# MODO DESARROLLADOR
# ==========================================================
class ClaveDesarrollador(BaseModel):
    clave: str = Field(min_length=1, max_length=40)


@router.get("/desarrollador")
def estado_desarrollador():
    return {"activo": seguridad.modo_desarrollador()}


def verificar_clave_desarrollador(clave: str, request: Request):
    """Comprueba la clave de desarrollador; tras varios fallos seguidos bloquea el origen 15 minutos."""
    origen = seguridad.ip_cliente(request)
    with conectar_bd() as conexion:
        conexion.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"desarrollador:{origen}",))
        conexion.execute("DELETE FROM intentos_login WHERE creado_en < NOW() - INTERVAL '15 minutes'")
        fallos = conexion.execute("SELECT COUNT(*) FROM intentos_login WHERE usuario='(desarrollador)' AND origen=%s", (origen,)).fetchone()[0]
        if fallos >= MAX_FALLOS_CLAVE:
            raise HTTPException(429, "Demasiados intentos. Espera 15 minutos antes de volver a intentar.")
        if not hmac.compare_digest(clave.encode(), CLAVE_DESARROLLADOR.encode()):
            conexion.execute("INSERT INTO intentos_login(usuario, origen) VALUES ('(desarrollador)', %s)", (origen,))
            conexion.commit()
            raise HTTPException(403, "Clave incorrecta")
        conexion.execute("DELETE FROM intentos_login WHERE usuario='(desarrollador)' AND origen=%s", (origen,))


@router.post("/desarrollador/activar")
def activar_desarrollador(datos: ClaveDesarrollador, request: Request):
    verificar_clave_desarrollador(datos.clave, request)
    carpeta = seguridad.carpeta_local()
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "desarrollador").write_text("1", encoding="utf-8")
    return {"activo": True}


@router.post("/desarrollador/desactivar")
def desactivar_desarrollador():
    (seguridad.carpeta_local() / "desarrollador").unlink(missing_ok=True)
    TUNEL.detener()
    with conectar_bd() as conexion:
        conexion.execute("DELETE FROM sesiones WHERE token_hash IN (SELECT token_hash FROM dispositivos)")
    return {"activo": False, "mensaje": "Modo desarrollador desactivado. Los celulares se desvincularon."}


# ==========================================================
# CELULARES
# ==========================================================
class Emparejar(BaseModel):
    codigo: str = Field(min_length=10, max_length=120)
    nombre: str = Field(default="Celular", max_length=80)


@router.get("/dispositivos/conexion")
def estado_conexion():
    _exigir_modo_desarrollador()
    return TUNEL.describir()


@router.post("/dispositivos/conexion", status_code=202)
def abrir_conexion():
    """Prepara la conexión segura con internet. Puede tardar si es la primera vez (descarga ~40 MB)."""
    _exigir_modo_desarrollador()
    TUNEL.iniciar()
    return TUNEL.describir()


@router.post("/dispositivos/codigo", status_code=201)
def crear_codigo(request: Request):
    """Crea un código de emparejamiento para la cuenta que lo pide."""
    _exigir_modo_desarrollador()
    conexion_tunel = TUNEL.describir()
    if conexion_tunel["estado"] != "listo":
        raise HTTPException(409, "La conexión segura todavía no está lista.")
    codigo = secrets.token_urlsafe(24)
    with conectar_bd() as conexion:
        conexion.execute("DELETE FROM codigos_emparejamiento WHERE vence_en < NOW() - INTERVAL '1 day'")
        conexion.execute(
            "INSERT INTO codigos_emparejamiento(codigo_hash, id_usuario, vence_en) VALUES (%s, %s, NOW() + %s * INTERVAL '1 minute')",
            (_hash(codigo), request.state.usuario["id"], MINUTOS_CODIGO))
    return {"codigo": codigo, "vence_en_segundos": MINUTOS_CODIGO * 60, "url": conexion_tunel["url"]}


@router.post("/auth/emparejar")
def canjear_codigo(datos: Emparejar, request: Request, response: Response):
    """Canjea el código del QR por una sesión de celular. No requiere sesión previa."""
    _exigir_modo_desarrollador()
    origen = seguridad.ip_cliente(request)
    with conectar_bd() as conexion:
        conexion.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"emparejar:{origen}",))
        conexion.execute("DELETE FROM intentos_login WHERE creado_en < NOW() - INTERVAL '15 minutes'")
        fallos = conexion.execute("SELECT COUNT(*) FROM intentos_login WHERE usuario='(emparejar)' AND origen=%s", (origen,)).fetchone()[0]
        if fallos >= MAX_FALLOS:
            raise HTTPException(429, "Demasiados intentos. Espera 15 minutos antes de volver a intentar.")
        fila = conexion.execute("""
            UPDATE codigos_emparejamiento c SET usado = TRUE
            FROM usuarios u
            WHERE c.codigo_hash = %s AND NOT c.usado AND c.vence_en > NOW()
              AND u.id_usuario = c.id_usuario AND u.activo
            RETURNING u.id_usuario, u.usuario, u.nombre, u.rol
        """, (_hash(datos.codigo),)).fetchone()
        if not fila:
            conexion.execute("INSERT INTO intentos_login(usuario, origen) VALUES ('(emparejar)', %s)", (origen,))
            conexion.commit()
            raise HTTPException(400, "El código no es válido o ya venció. Genera uno nuevo en el PC.")
        token = secrets.token_urlsafe(48)
        conexion.execute("DELETE FROM sesiones WHERE vence_en <= NOW()")
        conexion.execute("INSERT INTO sesiones(token_hash, id_usuario, vence_en) VALUES (%s, %s, NOW() + %s * INTERVAL '1 day')",
                         (_hash(token), fila[0], DIAS_SESION_CELULAR))
        conexion.execute("INSERT INTO dispositivos(token_hash, id_usuario, nombre) VALUES (%s, %s, %s)",
                         (_hash(token), fila[0], datos.nombre.strip() or "Celular"))
        conexion.execute("INSERT INTO auditoria(id_usuario, accion) VALUES (%s, 'Celular vinculado')", (fila[0],))
    por_https = request.headers.get("origin", "").startswith("https://")
    response.set_cookie(COOKIE, token, max_age=DIAS_SESION_CELULAR * 86400, httponly=True,
                        secure=por_https or os.getenv("COOKIE_SECURE", "false").lower() == "true", samesite="strict")
    return dict(zip(("id", "usuario", "nombre", "rol"), fila))


@router.get("/dispositivos")
def listar_dispositivos(request: Request):
    """El administrador ve todos los celulares; los demás perfiles, solo los suyos."""
    _exigir_modo_desarrollador()
    usuario = request.state.usuario
    with conectar_bd() as conexion:
        filas = conexion.execute("""
            SELECT d.id_dispositivo, d.nombre, u.nombre, d.creado_en, s.vence_en, d.token_hash = %s
            FROM dispositivos d
            JOIN sesiones s USING(token_hash) JOIN usuarios u ON u.id_usuario = d.id_usuario
            WHERE s.vence_en > NOW() AND (%s OR d.id_usuario = %s)
            ORDER BY d.creado_en DESC
        """, (_hash(request.cookies.get(COOKIE, "")), usuario["rol"] == "administrador", usuario["id"])).fetchall()
    return [dict(zip(("id", "nombre", "persona", "vinculado_en", "vence_en", "es_este"), f)) for f in filas]


@router.delete("/dispositivos/{id_dispositivo}")
def revocar_dispositivo(id_dispositivo: int, request: Request):
    _exigir_modo_desarrollador()
    usuario = request.state.usuario
    with conectar_bd() as conexion:
        fila = conexion.execute("SELECT token_hash, id_usuario FROM dispositivos WHERE id_dispositivo = %s", (id_dispositivo,)).fetchone()
        if not fila or (usuario["rol"] != "administrador" and fila[1] != usuario["id"]):
            raise HTTPException(404, "Dispositivo no encontrado")
        conexion.execute("DELETE FROM sesiones WHERE token_hash = %s", (fila[0],))
    return {"mensaje": "Celular desvinculado"}
