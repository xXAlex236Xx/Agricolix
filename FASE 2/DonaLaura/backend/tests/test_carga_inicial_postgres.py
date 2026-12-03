"""Entorno de desarrollador con PostgreSQL real: clave, permisos y avance (la carga se simula)."""
import pytest

import carga_inicial
from database import conectar_bd

# Misma base temporal y mismas cuentas de ejemplo que las demás pruebas de integración.
from test_postgres import base_temporal, bd  # noqa: F401
from test_seguridad_profunda import CLAVE, clientes, entrar, usuarios  # noqa: F401

pytestmark = pytest.mark.integration

CLAVE_DESARROLLADOR = "1490"
RUTA = "/importacion/entorno-desarrollador"


@pytest.fixture
def carga(clientes, monkeypatch):
    """Cuentas de ejemplo, sin intentos previos y con la carga real sustituida por una anotación."""
    with conectar_bd() as c:
        c.execute("DELETE FROM intentos_login")
    iniciadas = []
    monkeypatch.setattr(carga_inicial, "_estado", {"estado": "inactivo", "mensaje": ""})
    monkeypatch.setattr(carga_inicial, "iniciar", lambda: iniciadas.append(True) or True)
    return clientes, iniciadas


def test_clave_incorrecta_no_inicia_nada(carga):
    clientes, iniciadas = carga
    assert clientes["administrador"].post(RUTA + "/clave", json={"clave": "0000"}).status_code == 403
    assert clientes["administrador"].post(RUTA, json={"clave": "0000"}).status_code == 403
    assert iniciadas == []


@pytest.mark.parametrize("rol", ["encargado", "consulta"])
def test_solo_el_administrador_puede_usarlo(carga, rol):
    clientes, iniciadas = carga
    assert clientes[rol].post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR}).status_code == 403
    assert clientes[rol].post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 403
    assert clientes[rol].get(RUTA + "/estado").status_code == 403
    assert iniciadas == []


def test_demasiados_intentos_se_bloquean(carga):
    clientes, iniciadas = carga
    for _ in range(5):
        assert clientes["administrador"].post(RUTA + "/clave", json={"clave": "0000"}).status_code == 403
    assert clientes["administrador"].post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 429
    assert iniciadas == []


def test_comprobar_la_clave_no_inicia_nada(carga):
    clientes, iniciadas = carga
    r = clientes["administrador"].post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR})
    assert r.status_code == 200 and r.json() == {"clave_correcta": True, "disponible": True}
    assert iniciadas == []


def test_con_la_clave_correcta_se_inicia_y_se_consulta_el_avance(carga):
    clientes, iniciadas = carga
    r = clientes["administrador"].post(RUTA, json={"clave": CLAVE_DESARROLLADOR})
    assert r.status_code == 200
    assert iniciadas == [True]
    assert clientes["administrador"].get(RUTA + "/estado").json()["estado"] == "inactivo"


def test_si_los_datos_ya_estan_cargados_no_se_repite(carga, monkeypatch):
    clientes, iniciadas = carga
    monkeypatch.setattr(carga_inicial, "ya_cargado", lambda: True)
    r = clientes["administrador"].post(RUTA + "/clave", json={"clave": CLAVE_DESARROLLADOR})
    assert r.json()["disponible"] is False
    assert clientes["administrador"].post(RUTA, json={"clave": CLAVE_DESARROLLADOR}).status_code == 409
    assert iniciadas == []


@pytest.fixture
def copia_rotulada(clientes):
    """Base con un entorno de demostración rotulado como lo deja demo.py."""
    with conectar_bd() as c:
        c.execute("""CREATE TABLE entorno_demostracion (id INTEGER PRIMARY KEY CHECK(id=1),
            identificador UUID NOT NULL, desde DATE NOT NULL, hasta DATE NOT NULL, creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
        c.execute("INSERT INTO entorno_demostracion(id,identificador,desde,hasta) VALUES (1, gen_random_uuid(), '2024-11-06', '2026-11-05')")
        c.execute("INSERT INTO trabajadores(nombre,apellido) VALUES ('Ana','Rojas [DEMO]')")
        c.execute("""INSERT INTO clientes(nombre,contacto,email,notas) VALUES
            ('Agrícola Horizonte [DEMO]','Contacto ficticio 1','c@example.invalid','Empresa completamente ficticia. No contactar ni facturar.')""")
        c.execute("""INSERT INTO faenas(id_cliente,nombre,predio,cultivo,fecha_inicio,precio_kg,estado,notas)
            SELECT id_cliente,'Cosecha 2026-01 · Equipo 1 [DEMO]','Predio Horizonte [DEMO]','Palta','2026-01-01',100,'Activa',
            'Acuerdo sintético; no corresponde a un contrato real.' FROM clientes""")
        c.execute("INSERT INTO sectores(nombre,descripcion) VALUES ('Norte A','Sector ficticio de demostración')")
        c.execute("UPDATE usuarios SET usuario='demo.admin', nombre='Administración DEMO' WHERE usuario='administrador'")
        c.execute("INSERT INTO auditoria(id_usuario,accion,detalle) SELECT id_usuario,'Registro de jornada','SIMULADO · Equipo 1' FROM usuarios WHERE usuario='demo.admin'")
        c.execute("INSERT INTO auditoria(id_usuario,accion,detalle) SELECT id_usuario,'Abono recibido de cliente','Cobro 1 · CLP 1598445 · DEMO-CLIENTE-75' FROM usuarios WHERE usuario='demo.admin'")
    yield
    with conectar_bd() as c:
        c.execute("DROP TABLE entorno_demostracion")


def textos_con_rotulos():
    """Cualquier texto de la base que todavía diga demo, simulado, ficticio o sintético."""
    encontrados = []
    with conectar_bd() as c:
        columnas = c.execute("""SELECT table_name, column_name FROM information_schema.columns
            WHERE table_schema='public' AND data_type IN ('text','character varying') AND table_name <> 'entorno_demostracion'""").fetchall()
        for tabla, columna in columnas:
            n = c.execute(f'SELECT COUNT(*) FROM "{tabla}" WHERE "{columna}" ~* %s', ("demo|simulad|ficticio|sint[eé]tic|invalid",)).fetchone()[0]
            if n:
                encontrados.append((tabla, columna, n))
    return encontrados


def test_quitar_los_rotulos_deja_la_copia_sin_aviso_ni_marcas(copia_rotulada):
    import demo_sin_rotulos
    from entorno import describir_entorno
    assert describir_entorno()["demostracion"] is True
    assert textos_con_rotulos(), "la copia de prueba debía partir con rótulos"
    with conectar_bd() as c:
        demo_sin_rotulos.limpiar(c)
    assert describir_entorno() == {"demostracion": False}
    assert textos_con_rotulos() == []
    with conectar_bd() as c:
        assert c.execute("SELECT apellido FROM trabajadores WHERE nombre='Ana'").fetchone()[0] == "Rojas"
        assert c.execute("SELECT nombre FROM clientes").fetchone()[0] == "Agrícola Horizonte"
        contacto, email = c.execute("SELECT contacto, email FROM clientes").fetchone()
        assert contacto == "Rodrigo Pérez" and email == "contacto@agricolahorizonte.cl"
        assert c.execute("SELECT usuario, nombre FROM usuarios WHERE nombre='Administración'").fetchone()[0] == "administracion"


def test_quitar_los_rotulos_se_puede_repetir(copia_rotulada):
    import demo_sin_rotulos
    with conectar_bd() as c:
        demo_sin_rotulos.limpiar(c)
        demo_sin_rotulos.limpiar(c)
    assert textos_con_rotulos() == []
