# ==========================================================
# AGRICOLIX - ENTORNO DE DESARROLLADOR: CARGA DE DATOS
# Prepara la base de demostración (demo.py --crear), la activa
# (demo.py --activar), le suma sus cobros (demo_cobros.py), le quita
# los rótulos de demostración (demo_sin_rotulos.py) y hace que el
# sistema en marcha la use.
# La preparación tarda unos minutos y corre en segundo plano; la
# base original se conserva y se puede recuperar con demo.py --original.
# ==========================================================
import os
import subprocess
import sys
import threading

import demo
from database import BASE_DIR

MINUTOS_MAXIMOS = 60
MENSAJE_ERROR = "No se pudo importar los datos. Inténtalo de nuevo o contacta con soporte."

_bloqueo = threading.Lock()
_estado = {"estado": "inactivo", "mensaje": ""}


def ya_cargado() -> bool:
    """True si el sistema ya está usando la base preparada (se reconoce por el nombre de la base)."""
    return os.environ.get("DB_NAME", "").startswith("agricolix_demo_")


def estado() -> dict:
    return dict(_estado)


def iniciar() -> bool:
    """Arranca la carga en segundo plano. Devuelve False si ya hay una en curso."""
    with _bloqueo:
        if _estado["estado"] == "cargando":
            return False
        _estado.update(estado="cargando", mensaje="")
    threading.Thread(target=_cargar, daemon=True).start()
    return True


def _ejecutar(archivo: str, *argumentos: str):
    # En otro proceso: demo.py cambia DB_NAME mientras genera y no debe afectar a las demás peticiones.
    resultado = subprocess.run(
        [sys.executable, archivo, *argumentos], cwd=BASE_DIR, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=MINUTOS_MAXIMOS * 60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if resultado.returncode != 0:
        print(f"ERROR EN {archivo} {' '.join(argumentos)}: {resultado.stderr[-800:]}")
        raise RuntimeError(f"{archivo} terminó con código {resultado.returncode}")


def _cargar():
    activada = False
    try:
        if not demo.ESTADO.is_file():
            _ejecutar("demo.py", "--crear")
        _ejecutar("demo.py", "--activar")
        activada = True
        try:
            _ejecutar("demo_cobros.py")
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass  # los cobros de ejemplo son un complemento: sin ellos la carga sigue siendo válida
        _ejecutar("demo_sin_rotulos.py")
        # El sistema en marcha pasa a la base nueva sin reiniciarse.
        os.environ["DB_NAME"] = demo.leer_estado()["demo"]
        _estado.update(estado="listo", mensaje="")
    except (OSError, RuntimeError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f"ERROR EN LA CARGA DEL ENTORNO: {type(error).__name__}: {error}")
        if activada:
            try:
                _ejecutar("demo.py", "--original")  # deja la configuración como estaba
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass
        _estado.update(estado="error", mensaje=MENSAJE_ERROR)
