"""Vinculación de celulares con PostgreSQL real: modo desarrollador, código QR y sesiones de celular."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import dispositivos
import main
from database import conectar_bd

# Misma base temporal y mismas cuentas de ejemplo que las demás pruebas de integración.
from test_postgres import base_temporal, bd  # noqa: F401
from test_seguridad_profunda import CLAVE, clientes, entrar, usuarios  # noqa: F401

pytestmark = pytest.mark.integration

CLAVE_DESARROLLADOR = "1490"


@pytest.fixture
def modo(clientes, monkeypatch, tmp_path):
    """Carpeta local temporal y modo desarrollador activado por el administrador."""
    monkeypatch.setenv("AGRICOLIX_LOCAL", str(tmp_path))
    r = clientes["administrador"].post("/desarrollador/activar", json={"clave": CLAVE_DESARROLLADOR})
    assert r.status_code == 200 and r.json() == {"activo": True}
    # Túnel simulado y ya listo: estas pruebas no usan internet ni descargan cloudflared.
    monkeypatch.setattr(dispositivos.TUNEL, "estado", "listo")
    monkeypatch.setattr(dispositivos.TUNEL, "url", "https://rapido-verde-lago-azul.trycloudflare.com")
    monkeypatch.setattr(dispositivos.TUNEL, "proceso", SimpleNamespace(poll=lambda: None, terminate=lambda: None))
    return tmp_path


def vincular(clientes, rol="administrador", nombre="Pixel de prueba"):
    codigo = clientes[rol].post("/dispositivos/codigo").json()["codigo"]
    celular = TestClient(main.app, raise_server_exceptions=False)
    return celular, codigo, celular.post("/auth/emparejar", json={"codigo": codigo, "nombre": nombre})


def test_clave_incorrecta_se_rechaza_y_el_modo_sigue_apagado(clientes, monkeypatch, tmp_path):
    monkeypatch.setenv("AGRICOLIX_LOCAL", str(tmp_path))
    r = clientes["administrador"].post("/desarrollador/activar", json={"clave": "0000"})
    assert r.status_code == 403
    assert clientes["administrador"].get("/desarrollador").json() == {"activo": False}
    assert clientes["administrador"].post("/dispositivos/codigo").status_code == 404


@pytest.mark.parametrize("rol", ["encargado", "consulta"])
def test_solo_el_administrador_activa_el_modo(clientes, monkeypatch, tmp_path, rol):
    monkeypatch.setenv("AGRICOLIX_LOCAL", str(tmp_path))
    assert clientes[rol].post("/desarrollador/activar", json={"clave": CLAVE_DESARROLLADOR}).status_code == 403
    assert not (tmp_path / "desarrollador").exists()


def test_demasiados_intentos_de_clave_se_bloquean(clientes, monkeypatch, tmp_path):
    monkeypatch.setenv("AGRICOLIX_LOCAL", str(tmp_path))
    for _ in range(5):
        assert clientes["administrador"].post("/desarrollador/activar", json={"clave": "0000"}).status_code == 403
    # Con el límite alcanzado ni la clave correcta pasa.
    assert clientes["administrador"].post("/desarrollador/activar", json={"clave": CLAVE_DESARROLLADOR}).status_code == 429


def test_codigo_canjeado_da_sesion_del_mismo_usuario_y_funciona_una_sola_vez(clientes, modo):
    celular, codigo, r = vincular(clientes, "encargado")
    assert r.status_code == 200 and r.json()["usuario"] == "encargado" and r.json()["rol"] == "encargado"
    assert celular.get("/auth/session").json()["usuario"] == "encargado"
    # El celular tiene los permisos de su cuenta, no más.
    assert celular.get("/usuarios").status_code == 403
    otro = TestClient(main.app, raise_server_exceptions=False)
    assert otro.post("/auth/emparejar", json={"codigo": codigo}).status_code == 400


def test_codigo_vencido_o_inventado_se_rechaza(clientes, modo):
    codigo = clientes["administrador"].post("/dispositivos/codigo").json()["codigo"]
    with conectar_bd() as c:
        c.execute("UPDATE codigos_emparejamiento SET vence_en = NOW() - INTERVAL '1 minute'")
    celular = TestClient(main.app, raise_server_exceptions=False)
    assert celular.post("/auth/emparejar", json={"codigo": codigo}).status_code == 400
    assert celular.post("/auth/emparejar", json={"codigo": "inventado" * 4}).status_code == 400
    assert celular.get("/auth/session").status_code == 401


def test_usuario_desactivado_no_puede_canjear(clientes, modo):
    codigo = clientes["consulta"].post("/dispositivos/codigo").json()["codigo"]
    with conectar_bd() as c:
        c.execute("UPDATE usuarios SET activo = FALSE WHERE usuario = 'consulta'")
    celular = TestClient(main.app, raise_server_exceptions=False)
    assert celular.post("/auth/emparejar", json={"codigo": codigo}).status_code == 400


def test_el_codigo_no_queda_guardado_en_claro(clientes, modo):
    codigo = clientes["administrador"].post("/dispositivos/codigo").json()["codigo"]
    with conectar_bd() as c:
        guardados = [f[0] for f in c.execute("SELECT codigo_hash FROM codigos_emparejamiento").fetchall()]
    assert guardados and codigo not in guardados


def test_lista_y_revocacion_por_perfil(clientes, modo):
    celular_admin, _, _ = vincular(clientes, "administrador", "Celular del administrador")
    celular_cons, _, _ = vincular(clientes, "consulta", "Celular de consulta")
    # El administrador ve los dos; el perfil de consulta solo el suyo.
    assert {d["nombre"] for d in clientes["administrador"].get("/dispositivos").json()} == {"Celular del administrador", "Celular de consulta"}
    propios = clientes["consulta"].get("/dispositivos").json()
    assert [d["nombre"] for d in propios] == ["Celular de consulta"]
    id_admin = next(d["id"] for d in clientes["administrador"].get("/dispositivos").json() if d["nombre"] == "Celular del administrador")
    # Consulta no puede desvincular el celular de otra persona.
    assert clientes["consulta"].delete(f"/dispositivos/{id_admin}").status_code == 404
    assert celular_admin.get("/auth/session").status_code == 200
    # Cada quien desvincula el suyo, y la sesión del celular deja de valer.
    assert clientes["consulta"].delete(f"/dispositivos/{propios[0]['id']}").status_code == 200
    assert celular_cons.get("/auth/session").status_code == 401
    # El administrador puede desvincular cualquiera.
    assert clientes["administrador"].delete(f"/dispositivos/{id_admin}").status_code == 200
    assert celular_admin.get("/auth/session").status_code == 401


def test_desactivar_el_modo_desvincula_celulares_y_oculta_la_funcion(clientes, modo):
    celular, _, _ = vincular(clientes)
    assert celular.get("/auth/session").status_code == 200
    assert clientes["administrador"].post("/desarrollador/desactivar").status_code == 200
    assert celular.get("/auth/session").status_code == 401
    assert clientes["administrador"].get("/dispositivos").status_code == 404
    assert not (modo / "desarrollador").exists()


def test_cerrar_sesion_en_el_celular_lo_quita_de_la_lista(clientes, modo):
    celular, _, _ = vincular(clientes)
    assert len(clientes["administrador"].get("/dispositivos").json()) == 1
    assert celular.post("/auth/logout").status_code == 200
    assert clientes["administrador"].get("/dispositivos").json() == []


def test_la_activacion_y_el_vinculo_quedan_en_auditoria(clientes, modo):
    vincular(clientes)
    acciones = [a["accion"] for a in clientes["administrador"].get("/auditoria").json()]
    assert "Modo desarrollador activado" in acciones
    assert "Código para vincular celular" in acciones
    assert "Celular vinculado" in acciones
