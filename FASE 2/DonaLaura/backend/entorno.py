"""Identificación explícita de copias con datos sintéticos."""
from fastapi import APIRouter
from database import conectar_bd

router = APIRouter(tags=["Entorno de trabajo"])


def entorno_rotulado(conexion):
    """Fila (desde, hasta) si la base es una copia de demostración que debe rotularse como tal.
    Una copia marcada con visible = FALSE conserva su identificación interna pero no se rotula."""
    if not conexion.execute("SELECT to_regclass('public.entorno_demostracion')").fetchone()[0]:
        return None
    return conexion.execute("""SELECT desde,hasta FROM entorno_demostracion e
        WHERE id=1 AND COALESCE((to_jsonb(e)->>'visible')::boolean, TRUE)""").fetchone()


def describir_entorno():
    with conectar_bd() as conexion:
        fila = entorno_rotulado(conexion)
    if not fila:
        return {"demostracion": False}
    return {"demostracion": True, "desde": fila[0].isoformat(), "hasta": fila[1].isoformat(),
            "aviso": "Datos ficticios para explorar la aplicación. No representan actividad real de Doña Laura."}


@router.get("/entorno")
def entorno_actual():
    return describir_entorno()
