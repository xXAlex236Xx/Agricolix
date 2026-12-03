"""Carga inicial de planillas con PostgreSQL real: clave, permisos, sistema vacío y resultado."""
import pytest

import carga_inicial
from database import conectar_bd

# Misma base temporal y mismas cuentas de ejemplo que las demás pruebas de integración.
from test_postgres import base_temporal, bd  # noqa: F401
from test_seguridad_profunda import CLAVE, clientes, entrar, usuarios  # noqa: F401

pytestmark = pytest.mark.integration

CLAVE_DESARROLLADOR = "1490"
RUTA = "/importacion/entorno-desarrollador"


def contar(tabla):
    with conectar_bd() as c:
        return c.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]


@pytest.fixture
def vacio(clientes):
    """Sistema sin información de trabajo, pero con las cuentas de ejemplo."""
    with conectar_bd() as c:
        c.execute("TRUNCATE trabajadores, jornadas, sectores, labores, tarifas RESTART IDENTITY CASCADE")
        c.execute("DELETE FROM intentos_login")
    return clientes


def test_clave_incorrecta_no_carga_nada(vacio):
    assert vacio["administrador"].post(RUTA + "/clave", json={"clave": "0000"}).status_code == 403
    assert vacio["administrador"].post(RUTA, json={"clave": "0000"}).status_code == 403
    assert contar("trabajadores") == 0 and contar("produccion") == 0


@pytest.mark.parametrize("rol", ["encargado", "consulta"])
def test_solo_el_administrador_puede_usarlo(vacio, rol):
    assert vacio[rol].post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR}).status_code == 403
    assert vacio[rol].post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 403
    assert contar("produccion") == 0


def test_demasiados_intentos_se_bloquean(vacio):
    for _ in range(5):
        assert vacio["administrador"].post(RUTA + "/clave", json={"clave": "0000"}).status_code == 403
    assert vacio["administrador"].post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 429
    assert contar("produccion") == 0


def test_comprobar_la_clave_no_carga_nada(vacio):
    r = vacio["administrador"].post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR})
    assert r.status_code == 200 and r.json() == {"clave_correcta": True, "sistema_vacio": True}
    assert contar("produccion") == 0


def test_carga_completa_y_no_se_repite(vacio):
    admin = vacio["administrador"]
    r = admin.post(RUTA, json={"clave": CLAVE_DESARROLLADOR})
    assert r.status_code == 200, r.text
    datos = r.json()
    lote = carga_inicial.construir_lote(carga_inicial.leer_planillas(), list(range(1, 11)))
    assert datos["registros_excel"] == len(lote["registros"])
    assert contar("produccion") == len(lote["registros"])
    assert contar("sectores") == len(carga_inicial.SECTORES)
    assert contar("tarifas") == len(carga_inicial.TARIFAS)
    assert contar("trabajadores") == datos["trabajadores_creados"] > 30
    with conectar_bd() as c:
        assert c.execute("SELECT COUNT(*) FROM produccion WHERE horas_trabajadas IS NULL OR horas_trabajadas <= 0").fetchone()[0] == 0
        assert round(float(c.execute("SELECT SUM(cantidad_kg) FROM produccion").fetchone()[0]), 2) == round(datos["total_kilos"], 2)
    # Con información ya cargada, ni la comprobación ni la carga la repiten.
    assert admin.post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR}).json()["sistema_vacio"] is False
    r2 = admin.post(RUTA, json={"clave": CLAVE_DESARROLLADOR})
    assert r2.status_code == 409
    assert contar("produccion") == len(lote["registros"])


def test_no_se_carga_sobre_un_sistema_con_datos(bd, usuarios):
    cliente, r = entrar("administrador")
    assert r.status_code == 200
    antes = contar("produccion")
    assert cliente.post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 409
    assert contar("produccion") == antes
