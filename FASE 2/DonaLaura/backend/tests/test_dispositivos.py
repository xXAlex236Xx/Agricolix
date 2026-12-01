"""Pruebas del modo desarrollador y de la vinculación de celulares (sin base de datos ni internet)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import dispositivos
import main
import seguridad

pytestmark = pytest.mark.seguridad

TUNEL = "https://rapido-verde-lago-azul.trycloudflare.com"
IMITACIONES = [
    "http://rapido-verde-lago-azul.trycloudflare.com",           # sin HTTPS
    "https://rapido-verde-lago-azul.trycloudflare.com.evil.invalid",
    "https://evil.invalid/rapido-verde.trycloudflare.com",
    "https://api.trycloudflare.com",                              # sin la forma palabra-palabra
    "https://rapido-verde.example.com",
    "https://rapido-verde-lago.trycloudflare.com:8443",
]


@pytest.fixture
def modo(monkeypatch, tmp_path):
    """Carpeta local temporal para que la prueba no toque la del equipo."""
    monkeypatch.setenv("AGRICOLIX_LOCAL", str(tmp_path))
    seguridad.olvidar_origenes_externos()
    yield tmp_path
    seguridad.olvidar_origenes_externos()


def _activar(modo_dir):
    (modo_dir / "desarrollador").write_text("1")


def test_el_propio_pc_siempre_esta_permitido(modo):
    assert seguridad.origen_permitido("http://127.0.0.1:5173")
    assert seguridad.origen_permitido("http://localhost:5173")


def test_el_tunel_solo_se_acepta_registrado_y_con_el_modo_activo(modo):
    assert not seguridad.origen_permitido(TUNEL)
    assert seguridad.permitir_origen_externo(TUNEL)
    assert not seguridad.origen_permitido(TUNEL)  # falta el modo desarrollador
    _activar(modo)
    assert seguridad.origen_permitido(TUNEL)
    seguridad.olvidar_origenes_externos()
    assert not seguridad.origen_permitido(TUNEL)


@pytest.mark.parametrize("origen", IMITACIONES)
def test_direcciones_que_no_son_del_tunel_no_se_registran(modo, origen):
    _activar(modo)
    assert not seguridad.permitir_origen_externo(origen)
    assert not seguridad.origen_permitido(origen)


def test_otro_tunel_de_cloudflare_no_queda_permitido(modo):
    _activar(modo)
    seguridad.permitir_origen_externo(TUNEL)
    assert not seguridad.origen_permitido("https://otra-persona-tunel-ajeno.trycloudflare.com")


def test_ip_cliente_solo_confia_en_la_cabecera_si_viene_del_propio_pc():
    def pedido(host, cabecera=None):
        return SimpleNamespace(client=SimpleNamespace(host=host), headers={"x-agricolix-ip": cabecera} if cabecera else {})
    assert seguridad.ip_cliente(pedido("127.0.0.1", "203.0.113.9")) == "203.0.113.9"
    assert seguridad.ip_cliente(pedido("127.0.0.1")) == "127.0.0.1"
    # Desde otra máquina la cabecera no vale: no se puede falsear la IP.
    assert seguridad.ip_cliente(pedido("198.51.100.4", "203.0.113.9")) == "198.51.100.4"


@pytest.mark.parametrize("rol", ["administrador", "encargado", "consulta"])
@pytest.mark.parametrize("metodo,ruta", [("POST", "/dispositivos/codigo"), ("POST", "/dispositivos/conexion"),
                                         ("GET", "/dispositivos/conexion"), ("GET", "/dispositivos"), ("DELETE", "/dispositivos/3")])
def test_todos_los_perfiles_gestionan_sus_celulares(rol, metodo, ruta):
    assert seguridad.puede_acceder(rol, metodo, ruta)


@pytest.mark.parametrize("rol", ["encargado", "consulta"])
@pytest.mark.parametrize("ruta", ["/desarrollador/activar", "/desarrollador/desactivar"])
def test_solo_el_administrador_cambia_el_modo_desarrollador(rol, ruta):
    assert not seguridad.puede_acceder(rol, "POST", ruta)
    assert seguridad.puede_acceder("administrador", "POST", ruta)


def _como_administrador(monkeypatch):
    monkeypatch.setattr(seguridad, "usuario_de_sesion", lambda token: {"id": 1, "usuario": "a", "nombre": "A", "rol": "administrador"})
    return TestClient(main.app, raise_server_exceptions=False)


def test_con_el_modo_apagado_las_rutas_de_celulares_no_existen(modo, monkeypatch):
    cliente = _como_administrador(monkeypatch)
    assert cliente.get("/dispositivos").status_code == 404
    assert cliente.get("/dispositivos/conexion").status_code == 404
    assert cliente.post("/dispositivos/conexion").status_code == 404
    assert cliente.post("/dispositivos/codigo").status_code == 404
    assert cliente.delete("/dispositivos/1").status_code == 404
    assert cliente.post("/auth/emparejar", json={"codigo": "x" * 20}).status_code == 404
    assert cliente.get("/desarrollador").json() == {"activo": False}


def test_sin_conexion_segura_no_se_genera_codigo(modo, monkeypatch):
    _activar(modo)
    monkeypatch.setattr(dispositivos.TUNEL, "estado", "apagado")
    assert _como_administrador(monkeypatch).post("/dispositivos/codigo").status_code == 409


def test_canjear_con_origen_ajeno_se_rechaza(modo):
    _activar(modo)
    seguridad.permitir_origen_externo(TUNEL)
    cliente = TestClient(main.app, raise_server_exceptions=False)
    r = cliente.post("/auth/emparejar", json={"codigo": "x" * 20}, headers={"Origin": "https://sitio-malo.invalid"})
    assert r.status_code == 403


def test_codigo_demasiado_corto_se_rechaza_sin_tocar_la_base():
    cliente = TestClient(main.app, raise_server_exceptions=False)
    assert cliente.post("/auth/emparejar", json={"codigo": "corto"}).status_code == 422


class _Proceso:
    """Imita a cloudflared: su salida de errores trae líneas de registro y la dirección pública."""
    def __init__(self, lineas):
        self.stderr = iter(lineas)


def test_el_tunel_lee_la_direccion_publica_de_cloudflared(modo, monkeypatch):
    registro = []
    monkeypatch.setattr(seguridad, "permitir_origen_externo", lambda origen: registro.append(origen) or True)
    tunel = dispositivos.Tunel()
    tunel.estado = "iniciando"
    tunel.proceso = _Proceso(["INF Requesting new quick Tunnel on trycloudflare.com...\n",
                              "INF Registered at https://api.trycloudflare.com/tunnel\n",
                              f"INF |  {TUNEL}  |\n", "INF Connection registered\n"])
    tunel._leer(tunel.proceso)
    # Se ignora la dirección de la API de Cloudflare y se toma solo la del túnel.
    assert registro == [TUNEL]


def test_si_cloudflared_termina_el_tunel_queda_en_error_y_se_olvida_el_origen(modo):
    _activar(modo)
    tunel = dispositivos.Tunel()
    tunel.estado = "iniciando"
    tunel.proceso = _Proceso([f"INF |  {TUNEL}  |\n"])
    tunel._leer(tunel.proceso)
    assert tunel.estado == "error" and tunel.url is None
    assert not seguridad.origen_permitido(TUNEL)
