"""Carga del entorno de desarrollador: orden de los pasos, estado y errores (sin base de datos)."""
import os
import subprocess

import pytest

import carga_inicial


@pytest.fixture
def pasos(monkeypatch, tmp_path):
    """Sustituye demo.py por una lista de llamadas y deja un archivo de estado temporal."""
    llamadas = []
    estado = tmp_path / "demostracion.json"
    monkeypatch.setattr(carga_inicial.demo, "ESTADO", estado)
    monkeypatch.setattr(carga_inicial.demo, "leer_estado", lambda: {"demo": "agricolix_demo_prueba"})
    monkeypatch.setattr(carga_inicial, "_estado", {"estado": "cargando", "mensaje": ""})
    monkeypatch.setenv("DB_NAME", "base_original")

    def falso(archivo, *argumentos):
        llamadas.append(" ".join((archivo, *argumentos)))
        if "--crear" in argumentos:
            estado.write_text("{}")

    monkeypatch.setattr(carga_inicial, "_ejecutar", falso)
    return llamadas, estado


def test_se_crea_se_activa_se_suman_cobros_y_se_quitan_los_rotulos(pasos):
    llamadas, _ = pasos
    carga_inicial._cargar()
    assert llamadas == ["demo.py --crear", "demo.py --activar", "demo_cobros.py", "demo_sin_rotulos.py"]
    assert carga_inicial.estado()["estado"] == "listo"


def test_si_la_demostracion_ya_existe_solo_se_activa(pasos):
    llamadas, estado = pasos
    estado.write_text("{}")
    carga_inicial._cargar()
    assert llamadas == ["demo.py --activar", "demo_cobros.py", "demo_sin_rotulos.py"]


def test_el_sistema_en_marcha_pasa_a_la_base_nueva(pasos):
    carga_inicial._cargar()
    assert os.environ["DB_NAME"] == "agricolix_demo_prueba"


def test_sin_los_cobros_de_ejemplo_la_carga_sigue_siendo_valida(pasos, monkeypatch):
    def sin_cobros(archivo, *argumentos):
        if archivo == "demo_cobros.py":
            raise RuntimeError("falló")

    monkeypatch.setattr(carga_inicial, "_ejecutar", sin_cobros)
    pasos[1].write_text("{}")
    carga_inicial._cargar()
    assert carga_inicial.estado()["estado"] == "listo"
    assert os.environ["DB_NAME"] == "agricolix_demo_prueba"


def test_si_falla_quitar_los_rotulos_se_vuelve_a_la_base_original(pasos, monkeypatch):
    llamadas, estado = pasos
    estado.write_text("{}")

    def falla_al_final(archivo, *argumentos):
        llamadas.append(" ".join((archivo, *argumentos)))
        if archivo == "demo_sin_rotulos.py":
            raise RuntimeError("falló")

    monkeypatch.setattr(carga_inicial, "_ejecutar", falla_al_final)
    carga_inicial._cargar()
    assert llamadas[-1] == "demo.py --original"
    assert os.environ["DB_NAME"] == "base_original"
    assert carga_inicial.estado()["estado"] == "error"


def test_se_reconoce_la_base_ya_cargada_por_su_nombre(monkeypatch):
    monkeypatch.setenv("DB_NAME", "dona_laura_db")
    assert carga_inicial.ya_cargado() is False
    monkeypatch.setenv("DB_NAME", "agricolix_demo_20261202_abc123")
    assert carga_inicial.ya_cargado() is True


def test_un_fallo_deja_la_base_original_y_avisa(pasos, monkeypatch):
    def falla(archivo, *argumentos):
        raise RuntimeError("falló")

    monkeypatch.setattr(carga_inicial, "_ejecutar", falla)
    carga_inicial._cargar()
    assert os.environ["DB_NAME"] == "base_original"
    estado = carga_inicial.estado()
    assert estado["estado"] == "error" and estado["mensaje"] == carga_inicial.MENSAJE_ERROR


def test_un_tiempo_agotado_se_informa_como_error(pasos, monkeypatch):
    def tarda(archivo, *argumentos):
        raise subprocess.TimeoutExpired("demo.py", 1)

    monkeypatch.setattr(carga_inicial, "_ejecutar", tarda)
    carga_inicial._cargar()
    assert carga_inicial.estado()["estado"] == "error"


def test_no_se_inicia_dos_veces_a_la_vez(monkeypatch):
    monkeypatch.setattr(carga_inicial, "_estado", {"estado": "cargando", "mensaje": ""})
    assert carga_inicial.iniciar() is False


def test_iniciar_lanza_la_carga_en_segundo_plano(monkeypatch):
    monkeypatch.setattr(carga_inicial, "_estado", {"estado": "inactivo", "mensaje": ""})
    lanzado = []
    monkeypatch.setattr(carga_inicial, "_cargar", lambda: lanzado.append(True))
    assert carga_inicial.iniciar() is True
    assert carga_inicial.estado()["estado"] == "cargando"
